import os
import sqlite3
import tempfile
import unittest

from app import create_app

PW = "Lumans1234"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "DATABASE_PATH": os.path.join(self.tmp.name, "t.db"), "SECRET_KEY": "test"})
        self.c = self.app.test_client()
        self.tok = {r: self.login(r) for r in ("manager", "gudang", "produksi")}

    def tearDown(self):
        self.tmp.cleanup()

    def login(self, who):
        r = self.c.post("/api/auth/login", json={"username": f"{who}@lumansbliss.com", "password": PW})
        return r.get_json()["token"]

    def req(self, method, path, who="manager", **kw):
        h = {"Authorization": f"Bearer {self.tok[who]}"} if who else {}
        return getattr(self.c, method)(path, headers=h, **kw)

    def item(self, code):
        return next(i for i in self.req("get", "/api/inventory").get_json() if i["code"] == code)


class TestAuth(Base):
    def test_login_salah(self):
        r = self.c.post("/api/auth/login", json={"username": "manager@lumansbliss.com", "password": "salah"})
        self.assertEqual(r.status_code, 401)

    def test_tanpa_token_ditolak(self):
        self.assertEqual(self.req("get", "/api/inventory", who=None).status_code, 401)

    def test_password_di_hash(self):
        con = sqlite3.connect(self.app.config["DATABASE_PATH"])
        h = con.execute("SELECT password_hash FROM users LIMIT 1").fetchone()[0]
        self.assertNotIn(PW, h)
        self.assertTrue(h.startswith(("scrypt:", "pbkdf2:")))


class TestRBAC(Base):
    def test_matriks_akses(self):
        pid = self.item("PJ-005")["id"]
        cases = [
            ("post", "/api/bom", "produksi", {"product_id": pid, "materials": []}, 403),
            ("post", "/api/bom", "gudang", {"product_id": pid, "materials": []}, 403),
            ("post", "/api/production", "gudang", {"product_id": pid, "qty": 1}, 403),
            ("post", "/api/inventory/mutation", "produksi", {"item_id": 1, "type": "in", "qty": 1}, 403),
            ("post", "/api/stock-opname/1/decision", "gudang", {"approve": True}, 403),
            ("get", "/api/forecast", "produksi", None, 403),
            ("post", "/api/production", "produksi", {"product_id": pid, "qty": 1}, 201),
            ("post", "/api/inventory/mutation", "gudang", {"item_id": 1, "type": "in", "qty": 1}, 200),
        ]
        for m, path, who, js, code in cases:
            r = self.req(m, path, who=who, json=js) if js is not None else self.req(m, path, who=who)
            self.assertEqual(r.status_code, code, f"{m} {path} oleh {who}")


class TestInventory(Base):
    def test_mutasi_masuk_keluar_dan_tidak_boleh_minus(self):
        it = self.item("BB-006"); s = it["stock"]
        self.assertEqual(self.req("post", "/api/inventory/mutation", who="gudang", json={"item_id": it["id"], "type": "in", "qty": 5}).get_json()["stock"], s + 5)
        r = self.req("post", "/api/inventory/mutation", who="gudang", json={"item_id": it["id"], "type": "out", "qty": 9999})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.item("BB-006")["stock"], s + 5)

    def test_validasi_jumlah(self):
        r = self.req("post", "/api/inventory/mutation", json={"item_id": 1, "type": "in", "qty": -3})
        self.assertEqual(r.status_code, 422)


class TestProduksi(Base):
    def test_produksi_potong_bom_dan_tambah_stok_jadi(self):
        pid = self.item("PJ-005")["id"]
        before = {c: self.item(c)["stock"] for c in ("BB-006", "KM-003", "KM-002", "KM-004", "PJ-005")}
        r = self.req("post", "/api/production", who="produksi", json={"product_id": pid, "qty": 10})
        self.assertEqual(r.status_code, 201)
        self.assertAlmostEqual(self.item("BB-006")["stock"], before["BB-006"] - 0.5)
        self.assertEqual(self.item("KM-003")["stock"], before["KM-003"] - 200)
        self.assertEqual(self.item("KM-002")["stock"], before["KM-002"] - 10)
        self.assertEqual(self.item("PJ-005")["stock"], before["PJ-005"] + 10)

    def test_stok_kurang_tidak_mengubah_apa_pun(self):
        pid = self.item("PJ-002")["id"]  # Rosella Bottle: botol stok 0
        before = self.item("BB-004")["stock"]
        r = self.req("post", "/api/production", who="produksi", json={"product_id": pid, "qty": 5})
        self.assertEqual(r.status_code, 409)
        self.assertTrue(r.get_json()["shortages"])
        self.assertEqual(self.item("BB-004")["stock"], before)  # rollback: bahan lain tidak terpotong
        orders = self.req("get", "/api/production").get_json()
        self.assertEqual(orders[0]["status"], "failed")

    def test_bom_hanya_manajer(self):
        pid = self.item("PJ-005")["id"]; mid = self.item("BB-006")["id"]
        r = self.req("post", "/api/bom", json={"product_id": pid, "materials": [{"material_id": mid, "qty": 0.1}]})
        self.assertEqual(r.status_code, 200)
        bom = next(b for b in self.req("get", "/api/bom").get_json() if b["product_id"] == pid)
        self.assertEqual(len(bom["materials"]), 1)


class TestOpname(Base):
    def test_selisih_butuh_persetujuan_lalu_menyesuaikan(self):
        it = self.item("BB-004")
        r = self.req("post", "/api/stock-opname", who="gudang", json={"item_id": it["id"], "physical_qty": it["stock"] - 2})
        self.assertEqual(r.get_json()["status"], "pending")
        self.assertEqual(self.item("BB-004")["stock"], it["stock"])  # belum berubah
        self.req("post", f"/api/stock-opname/{r.get_json()['id']}/decision", json={"approve": True})
        self.assertEqual(self.item("BB-004")["stock"], it["stock"] - 2)

    def test_opname_sesuai_dan_ditolak(self):
        it = self.item("BB-005")
        ok = self.req("post", "/api/stock-opname", who="gudang", json={"item_id": it["id"], "physical_qty": it["stock"]})
        self.assertEqual(ok.get_json()["status"], "ok")
        r = self.req("post", "/api/stock-opname", who="gudang", json={"item_id": it["id"], "physical_qty": it["stock"] + 1})
        self.req("post", f"/api/stock-opname/{r.get_json()['id']}/decision", json={"approve": False})
        self.assertEqual(self.item("BB-005")["stock"], it["stock"])


class TestAudit(Base):
    def test_log_tercatat_dan_tidak_bisa_diubah(self):
        self.req("post", "/api/inventory/mutation", who="gudang", json={"item_id": 1, "type": "in", "qty": 2, "note": "uji"})
        logs = self.req("get", "/api/activity-logs").get_json()
        self.assertEqual(logs[0]["action"], "Barang Masuk")
        self.assertEqual(logs[0]["change_qty"], 2)
        con = sqlite3.connect(self.app.config["DATABASE_PATH"])
        with self.assertRaises(sqlite3.DatabaseError):
            con.execute("UPDATE activity_logs SET note='dipalsukan'")
        with self.assertRaises(sqlite3.DatabaseError):
            con.execute("DELETE FROM activity_logs")


class TestForecast(Base):
    def test_prediksi_dan_metrik(self):
        d = self.req("get", "/api/forecast?horizon=30").get_json()
        self.assertEqual(len(d["chart"]["forecast"]), 30)
        self.assertGreater(d["summary"]["simulated_share"], 0.9)  # data demo = simulasi (transparan)
        self.assertIsNotNone(d["summary"]["mape_avg"])
        kayu = next(i for i in d["items"] if i["name"] == "Kayu Manis")
        self.assertIn(kayu["status"], ("Habis", "Waspada"))


if __name__ == "__main__":
    unittest.main()
