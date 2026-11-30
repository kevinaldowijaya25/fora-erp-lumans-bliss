"""Logika bisnis inti: mutasi stok, produksi berbasis BOM, stock opname, audit trail."""
import math

from .db import tx, now


class ApiError(Exception):
    def __init__(self, msg, status=400, extra=None):
        super().__init__(msg)
        self.msg, self.status, self.extra = msg, status, extra or {}


def positive(v, name):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ApiError(f"{name} harus berupa angka", 422)
    if not math.isfinite(x) or x <= 0:
        raise ApiError(f"{name} harus lebih dari 0", 422)
    return x


def log(db, user, action, item=None, before=None, after=None, note=""):
    """Audit trail. Tabel dilindungi trigger: tidak bisa diubah/dihapus."""
    change = None if before is None or after is None else round(after - before, 4)
    db.execute(
        "INSERT INTO activity_logs(user_id,username,action,item_id,item_name,before_qty,after_qty,change_qty,note,created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (user["id"] if user else None, user["full_name"] if user else "Sistem", action,
         item["id"] if item else None, item["name"] if item else "", before, after, change, note, now()))


def _adjust(db, user, item_id, delta, mtype, action, note="", ref=""):
    """Ubah stok + catat mutasi + audit trail. Harus dipanggil di dalam tx()."""
    item = db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if not item:
        raise ApiError("Barang tidak ditemukan", 404)
    before = item["stock"]
    after = round(before + delta, 4)
    if after < 0:
        raise ApiError(f"Stok {item['name']} tidak cukup (tersedia {before:g} {item['unit']})", 409)
    t = now()
    db.execute("UPDATE items SET stock=?, updated_at=? WHERE id=?", (after, t, item_id))
    db.execute("INSERT INTO stock_movements(item_id,type,qty,ref,note,user_id,created_at) VALUES (?,?,?,?,?,?,?)",
               (item_id, mtype, abs(delta), ref, note, user["id"], t))
    log(db, user, action, item, before, after, note)
    return after


def create_item(db, user, d):
    code = str(d.get("code", "")).strip().upper()
    name = str(d.get("name", "")).strip()
    unit = str(d.get("unit", "")).strip()
    kind = d.get("kind", "material")
    if not code or not name or not unit:
        raise ApiError("Kode, nama, dan satuan wajib diisi", 422)
    if kind not in ("material", "product"):
        raise ApiError("Jenis barang tidak valid", 422)
    try:
        opening = float(d.get("stock") or 0)
        min_stock = float(d.get("min_stock") or 0)
    except (TypeError, ValueError):
        raise ApiError("Stok harus berupa angka", 422)
    if opening < 0 or min_stock < 0:
        raise ApiError("Stok tidak boleh negatif", 422)
    with tx(db):
        if db.execute("SELECT 1 FROM items WHERE code=?", (code,)).fetchone():
            raise ApiError("Kode barang sudah dipakai", 409)
        cur = db.execute("INSERT INTO items(code,name,category,unit,kind,stock,min_stock,updated_at) VALUES (?,?,?,?,?,0,?,?)",
                         (code, name, str(d.get("category", "")).strip(), unit, kind, min_stock, now()))
        if opening > 0:
            _adjust(db, user, cur.lastrowid, opening, "in", "Barang Masuk", "Stok awal")
        else:
            log(db, user, "Tambah Barang", {"id": cur.lastrowid, "name": name}, 0, 0, "Barang baru didaftarkan")
        return cur.lastrowid


def mutation(db, user, item_id, mtype, qty, note=""):
    if mtype not in ("in", "out"):
        raise ApiError("Jenis mutasi harus 'in' atau 'out'", 422)
    qty = positive(qty, "Jumlah")
    with tx(db):
        return _adjust(db, user, item_id, qty if mtype == "in" else -qty, mtype,
                       "Barang Masuk" if mtype == "in" else "Barang Keluar", note)


def set_bom(db, user, product_id, materials):
    if not materials:
        raise ApiError("BOM minimal berisi satu bahan", 422)
    with tx(db):
        p = db.execute("SELECT * FROM items WHERE id=? AND kind='product'", (product_id,)).fetchone()
        if not p:
            raise ApiError("Produk tidak ditemukan", 404)
        rows, seen = [], set()
        for m in materials:
            q = positive(m.get("qty"), "Jumlah bahan per unit")
            mid = m.get("material_id")
            if mid in seen:
                raise ApiError("Bahan tidak boleh duplikat dalam satu BOM", 422)
            seen.add(mid)
            if not db.execute("SELECT 1 FROM items WHERE id=? AND kind='material'", (mid,)).fetchone():
                raise ApiError("Bahan baku tidak ditemukan", 404)
            rows.append((product_id, mid, q))
        db.execute("DELETE FROM bom WHERE product_id=?", (product_id,))
        db.executemany("INSERT INTO bom(product_id,material_id,qty_per_unit) VALUES (?,?,?)", rows)
        log(db, user, "Ubah BOM", p, p["stock"], p["stock"], f"{len(rows)} bahan")


def produce(db, user, product_id, qty):
    """Satu production order = cek ketersediaan, potong semua bahan, tambah stok jadi, catat log
    dalam SATU transaksi. Jika ada bahan kurang, tidak ada stok yang berubah."""
    qty = positive(qty, "Jumlah produksi")
    with tx(db):
        p = db.execute("SELECT * FROM items WHERE id=? AND kind='product'", (product_id,)).fetchone()
        if not p:
            raise ApiError("Produk tidak ditemukan", 404)
        bom = db.execute("SELECT b.qty_per_unit, i.* FROM bom b JOIN items i ON i.id=b.material_id WHERE b.product_id=?",
                         (product_id,)).fetchall()
        if not bom:
            raise ApiError("BOM produk ini belum diatur", 422)
        needs = [(r, round(qty * r["qty_per_unit"], 4)) for r in bom]
        short = [{"material": r["name"], "unit": r["unit"], "need": need, "available": r["stock"],
                  "lack": round(need - r["stock"], 4)} for r, need in needs if r["stock"] < need]
        nid = db.execute("SELECT COALESCE(MAX(id),0)+1 FROM production_orders").fetchone()[0]
        code = f"PRD-{nid:03d}"
        t = now()
        if short:
            msg = "; ".join(f"{s['material']} kurang {s['lack']:g} {s['unit']}" for s in short)
            db.execute("INSERT INTO production_orders(code,product_id,qty,status,note,created_by,created_at) VALUES (?,?,?,?,?,?,?)",
                       (code, product_id, qty, "failed", "Stok tidak cukup: " + msg, user["id"], t))
            log(db, user, "Produksi Gagal", p, p["stock"], p["stock"], f"{code}: {msg}")
            return {"code": code, "status": "failed", "shortages": short}
        db.execute("INSERT INTO production_orders(code,product_id,qty,status,note,created_by,created_at) VALUES (?,?,?,?,?,?,?)",
                   (code, product_id, qty, "done", "", user["id"], t))
        consumed = []
        for r, need in needs:
            _adjust(db, user, r["id"], -need, "production_use", "Pemakaian Produksi", f"Batch {code}", ref=code)
            consumed.append({"material": r["name"], "qty": need, "unit": r["unit"]})
        _adjust(db, user, product_id, qty, "production_output", "Hasil Produksi", f"Batch {code}", ref=code)
        return {"code": code, "status": "done", "consumed": consumed}


def start_opname(db, user, item_id, physical, note=""):
    try:
        physical = float(physical)
    except (TypeError, ValueError):
        raise ApiError("Stok fisik harus berupa angka", 422)
    if physical < 0:
        raise ApiError("Stok fisik tidak boleh negatif", 422)
    with tx(db):
        item = db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        if not item:
            raise ApiError("Barang tidak ditemukan", 404)
        if db.execute("SELECT 1 FROM opnames WHERE item_id=? AND status='pending'", (item_id,)).fetchone():
            raise ApiError("Masih ada opname menunggu persetujuan untuk barang ini", 409)
        diff = round(physical - item["stock"], 4)
        status = "ok" if diff == 0 else "pending"
        cur = db.execute(
            "INSERT INTO opnames(item_id,system_qty,physical_qty,diff,status,note,created_by,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (item_id, item["stock"], physical, diff, status, note, user["id"], now()))
        log(db, user, "Stock Opname", item, item["stock"], item["stock"],
            f"Fisik {physical:g}, selisih {diff:+g} ({'sesuai' if status == 'ok' else 'menunggu persetujuan'})")
        return cur.lastrowid, status


def decide_opname(db, user, opname_id, approve):
    with tx(db):
        o = db.execute("SELECT * FROM opnames WHERE id=?", (opname_id,)).fetchone()
        if not o:
            raise ApiError("Opname tidak ditemukan", 404)
        if o["status"] != "pending":
            raise ApiError("Opname ini sudah diputuskan", 409)
        item = db.execute("SELECT * FROM items WHERE id=?", (o["item_id"],)).fetchone()
        if approve:
            _adjust(db, user, o["item_id"], round(o["physical_qty"] - item["stock"], 4),
                    "opname_adjust", "Penyesuaian Opname", f"Opname #{opname_id} disetujui")
        else:
            log(db, user, "Opname Ditolak", item, item["stock"], item["stock"], f"Opname #{opname_id} ditolak")
        db.execute("UPDATE opnames SET status=?, decided_by=?, decided_at=? WHERE id=?",
                   ("approved" if approve else "rejected", user["id"], now(), opname_id))
