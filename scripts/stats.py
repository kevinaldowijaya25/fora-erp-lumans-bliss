"""Hitung skala sistem untuk slide 'Kompleksitas Modul': tabel, endpoint, halaman."""
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app  # noqa: E402

app = create_app({"DATABASE_PATH": "/tmp/stats.db", "TESTING": True})
con = sqlite3.connect("/tmp/stats.db")
tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
rules = [r for r in app.url_map.iter_rules() if r.rule.startswith("/api")]
endpoints = sorted({f"{m} {r.rule}" for r in rules for m in r.methods if m not in ("HEAD", "OPTIONS")})
js = open(os.path.join(os.path.dirname(__file__), "..", "app", "static", "app.js"), encoding="utf-8").read()
pages = re.findall(r"^  (\w+): \{label:", js, re.M)
print(f"Tabel database : {len(tables)} -> {', '.join(tables)}")
print(f"Endpoint API   : {len(endpoints)}")
for e in endpoints:
    print("   ", e)
print(f"Halaman        : {len(pages) + 1} (login + {', '.join(pages)})")
