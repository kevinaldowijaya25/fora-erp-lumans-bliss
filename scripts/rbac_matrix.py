"""Uji akses berbasis peran (RBAC). Hasilnya dipakai untuk slide 'hasil uji akses'.
Pakai:  python scripts/rbac_matrix.py http://localhost:8000   (jalankan pada data uji)"""
import sys

import requests

base = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
PW = "Lumans1234"
roles = {"Manajer": "manager", "Staf Gudang": "gudang", "Staf Produksi": "produksi"}
tok = {}
for label, u in roles.items():
    tok[label] = {"Authorization": "Bearer " + requests.post(base + "/api/auth/login", json={"username": f"{u}@lumansbliss.com", "password": PW}).json()["token"]}
items = requests.get(base + "/api/inventory", headers=tok["Manajer"]).json()
pid = next(i for i in items if i["code"] == "PJ-005")["id"]
mid = next(i for i in items if i["code"] == "BB-006")["id"]
# (fitur, metode, path, payload, boleh: Manajer, Gudang, Produksi)
cases = [
    ("Lihat inventaris", "get", "/api/inventory", None, (1, 1, 1)),
    ("Lihat riwayat aktivitas", "get", "/api/activity-logs", None, (1, 1, 1)),
    ("Lihat prediksi AI", "get", "/api/forecast", None, (1, 1, 0)),
    ("Catat stok masuk/keluar", "post", "/api/inventory/mutation", {"item_id": mid, "type": "in", "qty": 1}, (1, 1, 0)),
    ("Ubah BOM", "post", "/api/bom", {"product_id": pid, "materials": [{"material_id": mid, "qty": 0.05}]}, (1, 0, 0)),
    ("Buat production order", "post", "/api/production", {"product_id": pid, "qty": 1}, (1, 0, 1)),
    ("Mulai stock opname", "post", "/api/stock-opname", {"item_id": mid, "physical_qty": 9999}, (1, 1, 0)),
    ("Setujui opname", "post", "/api/stock-opname/999999/decision", {"approve": True}, (1, 0, 0)),
]
print("| Fitur | " + " | ".join(roles) + " |\n|---|---|---|---|")
fail = 0
for name, m, path, js, allow in cases:
    row = []
    for (label, h), a in zip(tok.items(), allow):
        code = getattr(requests, m)(base + path, json=js, headers=h).status_code
        allowed = code not in (401, 403)           # 404/409 dll berarti lolos otorisasi
        good = allowed == bool(a)
        fail += not good
        row.append(f"{'diizinkan' if allowed else 'ditolak'} ({code}) {'OK' if good else 'SALAH'}")
    print(f"| {name} | " + " | ".join(row) + " |")
print("\nTanpa token:", requests.get(base + "/api/inventory").status_code, "(harus 401)")
print("Ketidaksesuaian:", fail)
sys.exit(1 if fail else 0)
