"""Cadangan database harian (aman saat aplikasi berjalan). Simpan 14 cadangan terakhir.
Cron contoh:  0 2 * * * cd /opt/fora-erp && docker compose exec -T app python scripts/backup.py"""
import glob
import os
import sqlite3
from datetime import datetime

src = os.environ.get("DATABASE_PATH", "data/erp.db")
dst_dir = os.environ.get("BACKUP_DIR", os.path.join(os.path.dirname(src), "backups"))
os.makedirs(dst_dir, exist_ok=True)
dst = os.path.join(dst_dir, f"erp-{datetime.now():%Y%m%d-%H%M}.db")
a, b = sqlite3.connect(src), sqlite3.connect(dst)
a.backup(b)
a.close(); b.close()
for old in sorted(glob.glob(os.path.join(dst_dir, "erp-*.db")))[:-14]:
    os.remove(old)
print("Cadangan dibuat:", dst)
