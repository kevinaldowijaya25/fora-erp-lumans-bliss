"""Buat akun pengguna (wajib di produksi karena SEED_DEMO=0).
Pakai: python scripts/create_user.py manager@lumansbliss.com "Nama Lengkap" manager
Peran: manager | warehouse | production. Kata sandi diminta saat dijalankan."""
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from werkzeug.security import generate_password_hash  # noqa: E402
from app.db import connect, init_db  # noqa: E402

if len(sys.argv) != 4 or sys.argv[3] not in ("manager", "warehouse", "production"):
    sys.exit(__doc__)
path = os.environ.get("DATABASE_PATH", "data/erp.db")
init_db(path, seed=False)
pw = getpass.getpass("Kata sandi (min. 8 karakter): ")
if len(pw) < 8:
    sys.exit("Kata sandi terlalu pendek")
con = connect(path)
con.execute("INSERT INTO users(username,password_hash,full_name,role) VALUES (?,?,?,?)",
            (sys.argv[1].strip().lower(), generate_password_hash(pw), sys.argv[2], sys.argv[3]))
print("Akun dibuat:", sys.argv[1])
