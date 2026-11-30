"""Ukur waktu respons API (target proposal: <= 3 detik per transaksi).
Pakai:  python scripts/benchmark.py http://localhost:8000 [jumlah_request]
Jalankan di server/VPS yang akan dipakai, pada DATA UJI (skrip ini menulis data)."""
import statistics as st
import sys
import time

import requests

base = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
n = int(sys.argv[2]) if len(sys.argv) > 2 else 30
r = requests.post(base + "/api/auth/login", json={"username": "manager@lumansbliss.com", "password": "Lumans1234"}, timeout=10)
h = {"Authorization": "Bearer " + r.json()["token"]}
items = requests.get(base + "/api/inventory", headers=h).json()
prod = next(i for i in items if i["code"] == "PJ-005")["id"]
mat = next(i for i in items if i["code"] == "BB-006")["id"]
tests = [
    ("POST /auth/login", "post", "/api/auth/login", {"username": "manager@lumansbliss.com", "password": "Lumans1234"}, None),
    ("GET /inventory", "get", "/api/inventory", None, h),
    ("GET /dashboard", "get", "/api/dashboard", None, h),
    ("GET /activity-logs", "get", "/api/activity-logs", None, h),
    ("GET /forecast (AI)", "get", "/api/forecast?horizon=30", None, h),
    ("POST /inventory/mutation", "post", "/api/inventory/mutation", {"item_id": mat, "type": "in", "qty": 1}, h),
    ("POST /production (BOM)", "post", "/api/production", {"product_id": prod, "qty": 1}, h),
]
print(f"Target: {base} | {n} request per endpoint\n")
print("| Endpoint | Rata-rata (dtk) | P95 (dtk) | Maks (dtk) | Hasil (<= 3 dtk) |\n|---|---|---|---|---|")
bad = False
for name, m, path, js, hd in tests:
    t = []
    for _ in range(n):
        s = time.perf_counter()
        getattr(requests, m)(base + path, json=js, headers=hd, timeout=15)
        t.append(time.perf_counter() - s)
    p95 = sorted(t)[int(0.95 * (len(t) - 1))]
    ok = max(t) <= 3
    bad |= not ok
    print(f"| {name} | {st.mean(t):.3f} | {p95:.3f} | {max(t):.3f} | {'LULUS' if ok else 'GAGAL'} |")
sys.exit(1 if bad else 0)
