# ERP Manajemen Produksi & Inventaris | FORA x Lumans Bliss

Sistem web untuk Lumans Bliss: inventaris, produksi berbasis BOM (auto-deduction stok), stock opname dengan
persetujuan, audit trail hanya-baca, RBAC 3 peran, dan prediksi kebutuhan bahan baku (time series).

**Stack (semua open-source):** Python 3.12 + Flask, PyJWT, NumPy, SQLite (mode WAL), HTML/CSS/JavaScript
(tanpa framework, dilayani langsung oleh Flask), Gunicorn, Docker, Caddy (HTTPS), GitHub Actions.

## Jalankan di komputer sendiri
```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -c "from app import create_app; create_app().run(port=8000)"
# buka http://localhost:8000
```
Akun demo (hanya tampil di localhost, kata sandi `Lumans1234`):
`manager@`, `gudang@`, `produksi@` + `lumansbliss.com`.

Uji otomatis: `python -m unittest discover -s tests -v`

## Struktur
```
app/__init__.py   pabrik aplikasi, /health         app/db.py        skema 7 tabel, trigger audit, data demo
app/api.py        endpoint REST (/api/...)         app/services.py  logika bisnis: mutasi, produksi BOM, opname, audit
app/security.py   JWT + RBAC (auth_required)       app/forecast.py  model time series + backtest MAE/MAPE
app/static/       antarmuka (index.html, app.js, style.css)
tests/            13 uji otomatis                  scripts/         benchmark, matriks RBAC, statistik, backup, buat akun
Dockerfile, docker-compose.yml, Caddyfile, .github/workflows/ci-cd.yml
```

## Hak akses (RBAC)
| Fitur | Manajer | Staf Gudang | Staf Produksi |
|---|---|---|---|
| Lihat inventaris, produksi, opname, riwayat | ya | ya | ya |
| Prediksi AI | ya | ya | tidak |
| Barang masuk/keluar, tambah barang, mulai opname | ya | ya | tidak |
| Ubah BOM, setujui/tolak opname | ya | tidak | tidak |
| Buat production order | ya | tidak | ya |

## Deploy ke VPS (Ubuntu, 2 vCPU / 4 GB)
1. Arahkan domain (A record) ke IP VPS. Pasang Docker: `curl -fsSL https://get.docker.com | sh`
2. `git clone <repo> /opt/fora-erp && cd /opt/fora-erp && cp .env.example .env`
3. Edit `.env`: `SECRET_KEY` (acak panjang, mis. `openssl rand -hex 32`), `DOMAIN`, `SEED_DEMO=0`.
4. `docker compose up -d --build`
5. Buat akun nyata: `docker compose exec app python scripts/create_user.py manager@... "Nama" manager`
6. Backup harian (cron): `0 2 * * * cd /opt/fora-erp && docker compose exec -T app python scripts/backup.py`
7. CI/CD: di GitHub > Settings > Secrets, isi `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY` (kunci privat khusus deploy).
   Setiap push ke `main`: test, build, deploy otomatis, cek `/health`.

## Endpoint (prefix /api)
`POST /auth/login` · `GET /auth/me` · `GET/POST /inventory` · `POST /inventory/mutation` · `GET/POST /bom` ·
`GET/POST /production` · `GET/POST /stock-opname` · `POST /stock-opname/{id}/decision` ·
`GET /activity-logs` · `GET /dashboard` · `GET /forecast?horizon=30`

## Catatan penting (kejujuran teknis)
- **Data demo** (bahan, resep BOM, stok, pemakaian 30 hari) adalah CONTOH. Ganti dengan data & resep riil Lumans Bliss
  sebelum UAT. Riwayat pemakaian demo ditandai `simulated=1` dan dashboard AI menampilkan persentase data simulasi.
- Model AI: rata-rata 14 hari + tren linear teredam; evaluasi backtest 7 hari (MAE/MAPE). Sederhana & transparan;
  akurasi baru bermakna setelah data riil terkumpul.
- SQLite cukup untuk satu usaha dengan beberapa pengguna. Jika tumbuh, pindah ke PostgreSQL (ubah `db.py`).
- Belum ada pembatasan percobaan login (rate limit), reset kata sandi, dan manajemen pengguna di antarmuka. Tambahkan bila diperlukan.
