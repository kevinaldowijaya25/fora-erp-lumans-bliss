import os
import random
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from flask import current_app, g
from werkzeug.security import generate_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('manager','warehouse','production'))
);
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT '',
  unit TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('material','product')),
  stock REAL NOT NULL DEFAULT 0 CHECK (stock >= 0),
  min_stock REAL NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bom (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id INTEGER NOT NULL REFERENCES items(id),
  material_id INTEGER NOT NULL REFERENCES items(id),
  qty_per_unit REAL NOT NULL CHECK (qty_per_unit > 0),
  UNIQUE (product_id, material_id)
);
CREATE TABLE IF NOT EXISTS production_orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  product_id INTEGER NOT NULL REFERENCES items(id),
  qty REAL NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('done','failed')),
  note TEXT NOT NULL DEFAULT '',
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stock_movements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id INTEGER NOT NULL REFERENCES items(id),
  type TEXT NOT NULL,
  qty REAL NOT NULL,
  ref TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '',
  simulated INTEGER NOT NULL DEFAULT 0,
  user_id INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mov_item_date ON stock_movements(item_id, created_at);
CREATE TABLE IF NOT EXISTS opnames (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id INTEGER NOT NULL REFERENCES items(id),
  system_qty REAL NOT NULL,
  physical_qty REAL NOT NULL,
  diff REAL NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('ok','pending','approved','rejected')),
  note TEXT NOT NULL DEFAULT '',
  created_by INTEGER NOT NULL REFERENCES users(id),
  decided_by INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL,
  decided_at TEXT
);
CREATE TABLE IF NOT EXISTS activity_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER,
  username TEXT NOT NULL,
  action TEXT NOT NULL,
  item_id INTEGER,
  item_name TEXT NOT NULL DEFAULT '',
  before_qty REAL,
  after_qty REAL,
  change_qty REAL,
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS activity_logs_no_update BEFORE UPDATE ON activity_logs
BEGIN SELECT RAISE(ABORT, 'Audit trail bersifat hanya-baca'); END;
CREATE TRIGGER IF NOT EXISTS activity_logs_no_delete BEFORE DELETE ON activity_logs
BEGIN SELECT RAISE(ABORT, 'Audit trail bersifat hanya-baca'); END;
"""

TS = "%Y-%m-%d %H:%M:%S"


def now():
    return datetime.now(timezone.utc).strftime(TS)


def connect(path):
    con = sqlite3.connect(path, isolation_level=None, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    return con


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def tx(db):
    """Satu transaksi atomik: semua berhasil atau semua dibatalkan."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def init_db(path, seed=True):
    con = connect(path)
    try:
        con.executescript(SCHEMA)
        if seed and con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            seed_demo(con)
    finally:
        con.close()


# ---- Data demo (GANTI dengan data riil Lumans Bliss sebelum UAT) ----
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "Lumans1234")
USERS = [
    ("manager@lumansbliss.com", "Andini Kusuma", "manager"),
    ("gudang@lumansbliss.com", "Staf Gudang", "warehouse"),
    ("produksi@lumansbliss.com", "Citra Lestari", "production"),
]
# kode, nama, kategori, satuan, jenis, stok, stok minimum, rata-rata pemakaian harian (simulasi)
ITEMS = [
    ("BB-001", "Pala Kering", "Rempah", "kg", "material", 8, 10, 0.85),
    ("BB-002", "Cengkih", "Rempah", "kg", "material", 4, 5, 0.40),
    ("BB-003", "Kayu Manis", "Rempah", "kg", "material", 3, 5, 0.60),
    ("BB-004", "Rosella", "Bunga Kering", "kg", "material", 22, 10, 0.70),
    ("BB-005", "Bunga Telang", "Bunga Kering", "kg", "material", 15, 8, 0.50),
    ("BB-006", "Daun Teh Hijau", "Daun Teh", "kg", "material", 40, 15, 1.00),
    ("KM-001", "Botol 250 ml", "Kemasan", "pcs", "material", 0, 50, 12),
    ("KM-002", "Box Kemasan", "Kemasan", "pcs", "material", 420, 100, 14),
    ("KM-003", "Kantong Teh Celup", "Kemasan", "pcs", "material", 3200, 1000, 280),
    ("KM-004", "Plastic Shrink", "Kemasan", "lembar", "material", 380, 100, 13),
    ("PJ-001", "Butterfly Pea Tea Box", "Produk Jadi", "unit", "product", 58, 20, 0),
    ("PJ-002", "Rosella Bottle 250 ml", "Produk Jadi", "unit", "product", 50, 20, 0),
    ("PJ-003", "Rosella Blossom Box", "Produk Jadi", "unit", "product", 71, 20, 0),
    ("PJ-004", "Spice Warmth Box", "Produk Jadi", "unit", "product", 42, 20, 0),
    ("PJ-005", "Green Tea Box", "Produk Jadi", "unit", "product", 90, 20, 0),
]
# produk -> [(kode bahan, jumlah per 1 unit produk)]
BOMS = {
    "PJ-001": [("BB-005", 0.05), ("KM-003", 20), ("KM-002", 1), ("KM-004", 1)],
    "PJ-002": [("BB-004", 0.03), ("KM-001", 1)],
    "PJ-003": [("BB-004", 0.06), ("KM-003", 20), ("KM-002", 1), ("KM-004", 1)],
    "PJ-004": [("BB-003", 0.02), ("BB-002", 0.01), ("BB-001", 0.01), ("KM-003", 20), ("KM-002", 1), ("KM-004", 1)],
    "PJ-005": [("BB-006", 0.05), ("KM-003", 20), ("KM-002", 1), ("KM-004", 1)],
}


def seed_demo(con):
    t = now()
    ids = {}
    for u, name, role in USERS:
        con.execute("INSERT INTO users(username,password_hash,full_name,role) VALUES (?,?,?,?)",
                    (u, generate_password_hash(DEMO_PASSWORD, method="pbkdf2:sha256"), name, role))
    for code, name, cat, unit, kind, stock, mn, _ in ITEMS:
        cur = con.execute(
            "INSERT INTO items(code,name,category,unit,kind,stock,min_stock,updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (code, name, cat, unit, kind, stock, mn, t))
        ids[code] = cur.lastrowid
    for prod, mats in BOMS.items():
        for mcode, q in mats:
            con.execute("INSERT INTO bom(product_id,material_id,qty_per_unit) VALUES (?,?,?)", (ids[prod], ids[mcode], q))
    # Riwayat pemakaian 30 hari SIMULASI untuk demo AI (ditandai simulated=1)
    rng = random.Random(42)
    today = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0)
    for it in ITEMS:
        code, daily = it[0], it[7]
        if daily <= 0:
            continue
        for d in range(30, 0, -1):
            day = today - timedelta(days=d)
            f = rng.uniform(0.6, 1.4) * (0.5 if day.weekday() >= 5 else 1.0) * (1 + (30 - d) * 0.006)
            con.execute(
                "INSERT INTO stock_movements(item_id,type,qty,ref,note,simulated,created_at) VALUES (?,?,?,?,?,1,?)",
                (ids[code], "production_use", round(daily * f, 3), "SIMULASI", "Data simulasi 30 hari", day.strftime(TS)))
    con.execute("INSERT INTO activity_logs(username,action,note,created_at) VALUES ('Sistem','Data Demo Dimuat','Akun & data contoh dibuat otomatis',?)", (t,))
