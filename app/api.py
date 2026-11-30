from datetime import datetime, timedelta, timezone

from flask import Blueprint, g, jsonify, request
from werkzeug.security import check_password_hash

from . import services as svc
from .db import get_db
from .forecast import build_forecast
from .security import auth_required, make_token

bp = Blueprint("api", __name__, url_prefix="/api")
MGR, WH, PRD = "manager", "warehouse", "production"


@bp.errorhandler(svc.ApiError)
def api_error(e):
    return jsonify({"error": e.msg, **e.extra}), e.status


def body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def pub(u):
    return {"id": u["id"], "username": u["username"], "full_name": u["full_name"], "role": u["role"]}


def status_of(r):
    return "Habis" if r["stock"] <= 0 else ("Stok Menipis" if r["stock"] <= r["min_stock"] else "Tersedia")


# ---------- Auth ----------
@bp.post("/auth/login")
def login():
    d = body()
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE username=?", (str(d.get("username", "")).strip().lower(),)).fetchone()
    if not u or not check_password_hash(u["password_hash"], str(d.get("password", ""))):
        raise svc.ApiError("Username atau kata sandi salah", 401)
    svc.log(db, u, "Login", note="Berhasil masuk")
    return jsonify(token=make_token(u), user=pub(u))


@bp.get("/auth/me")
@auth_required()
def me():
    return jsonify(pub(g.user))


# ---------- Inventaris ----------
@bp.get("/inventory")
@auth_required()
def inventory():
    kind, q, st = request.args.get("kind"), request.args.get("q", "").strip(), request.args.get("status")
    sql, args = "SELECT * FROM items WHERE 1=1", []
    if kind in ("material", "product"):
        sql += " AND kind=?"; args.append(kind)
    if q:
        sql += " AND (name LIKE ? OR code LIKE ?)"; args += [f"%{q}%"] * 2
    out = []
    for r in get_db().execute(sql + " ORDER BY kind, name", args):
        d = dict(r); d["status"] = status_of(r)
        if not st or d["status"] == st:
            out.append(d)
    return jsonify(out)


@bp.post("/inventory")
@auth_required(MGR, WH)
def inventory_add():
    new_id = svc.create_item(get_db(), g.user, body())
    return jsonify(id=new_id), 201


@bp.post("/inventory/mutation")
@auth_required(MGR, WH)
def inventory_mutation():
    d = body()
    after = svc.mutation(get_db(), g.user, d.get("item_id"), d.get("type"), d.get("qty"), str(d.get("note", ""))[:200])
    return jsonify(stock=after)


# ---------- BOM ----------
@bp.get("/bom")
@auth_required()
def bom_list():
    db, out = get_db(), []
    for p in db.execute("SELECT * FROM items WHERE kind='product' ORDER BY name"):
        mats = db.execute("SELECT i.id material_id, i.name, i.unit, b.qty_per_unit FROM bom b JOIN items i ON i.id=b.material_id "
                          "WHERE b.product_id=? ORDER BY i.name", (p["id"],)).fetchall()
        out.append({"product_id": p["id"], "product_name": p["name"], "materials": [dict(m) for m in mats]})
    return jsonify(out)


@bp.post("/bom")
@auth_required(MGR)
def bom_set():
    d = body()
    svc.set_bom(get_db(), g.user, d.get("product_id"), d.get("materials") or [])
    return jsonify(ok=True)


# ---------- Produksi ----------
@bp.get("/production")
@auth_required()
def production_list():
    rows = get_db().execute(
        "SELECT o.*, i.name product_name, u.full_name created_by_name FROM production_orders o "
        "JOIN items i ON i.id=o.product_id JOIN users u ON u.id=o.created_by ORDER BY o.id DESC").fetchall()
    return jsonify([dict(r) for r in rows])


@bp.post("/production")
@auth_required(MGR, PRD)
def production_create():
    d = body()
    res = svc.produce(get_db(), g.user, d.get("product_id"), d.get("qty"))
    if res["status"] == "failed":
        return jsonify(error="Stok bahan tidak cukup", **res), 409
    return jsonify(res), 201


# ---------- Stock opname ----------
@bp.get("/stock-opname")
@auth_required()
def opname_list():
    rows = get_db().execute(
        "SELECT o.*, i.name item_name, i.code item_code, i.unit, u.full_name created_by_name FROM opnames o "
        "JOIN items i ON i.id=o.item_id JOIN users u ON u.id=o.created_by ORDER BY o.id DESC").fetchall()
    return jsonify([dict(r) for r in rows])


@bp.post("/stock-opname")
@auth_required(MGR, WH)
def opname_create():
    d = body()
    oid, st = svc.start_opname(get_db(), g.user, d.get("item_id"), d.get("physical_qty"), str(d.get("note", ""))[:200])
    return jsonify(id=oid, status=st), 201


@bp.post("/stock-opname/<int:oid>/decision")
@auth_required(MGR)
def opname_decision(oid):
    svc.decide_opname(get_db(), g.user, oid, bool(body().get("approve")))
    return jsonify(ok=True)


# ---------- Audit trail ----------
@bp.get("/activity-logs")
@auth_required()
def activity_logs():
    q, action = request.args.get("q", "").strip(), request.args.get("action", "").strip()
    try:
        limit = max(1, min(int(request.args.get("limit", 200)), 1000))
    except ValueError:
        limit = 200
    sql, args = "SELECT * FROM activity_logs WHERE 1=1", []
    if action:
        sql += " AND action=?"; args.append(action)
    if q:
        sql += " AND (item_name LIKE ? OR username LIKE ? OR note LIKE ?)"; args += [f"%{q}%"] * 3
    return jsonify([dict(r) for r in get_db().execute(sql + " ORDER BY id DESC LIMIT ?", args + [limit])])


# ---------- Dashboard & Prediksi ----------
@bp.get("/dashboard")
@auth_required()
def dashboard():
    db = get_db()
    one = lambda s, a=(): db.execute(s, a).fetchone()[0]
    since = (datetime.now(timezone.utc) - timedelta(days=13)).strftime("%Y-%m-%d")
    perday = {r["d"]: r["n"] for r in db.execute(
        "SELECT date(created_at) d, COUNT(*) n FROM production_orders WHERE status='done' AND date(created_at)>=? GROUP BY d", (since,))}
    days = [(datetime.now(timezone.utc).date() - timedelta(days=13 - i)).isoformat() for i in range(14)]
    mats = db.execute("SELECT * FROM items WHERE kind='material' ORDER BY name").fetchall()
    low = [dict(r, status=status_of(r)) for r in mats if r["stock"] <= r["min_stock"]]
    return jsonify({
        "total_material_kg": round(one("SELECT COALESCE(SUM(stock),0) FROM items WHERE kind='material' AND unit='kg'"), 2),
        "total_product": one("SELECT COALESCE(SUM(stock),0) FROM items WHERE kind='product'"),
        "batches_done": one("SELECT COUNT(*) FROM production_orders WHERE status='done'"),
        "low_count": len(low), "low_stock": low,
        "production_per_day": [{"date": d, "count": perday.get(d, 0)} for d in days],
        "stock_vs_min": [{"name": r["name"], "pct": round(r["stock"] / r["min_stock"] * 100) if r["min_stock"] else None} for r in mats if r["unit"] == "kg"],
        "recent": [dict(r) for r in db.execute("SELECT * FROM activity_logs WHERE action!='Login' ORDER BY id DESC LIMIT 6")],
    })


@bp.get("/forecast")
@auth_required(MGR, WH)
def forecast():
    return jsonify(build_forecast(get_db(), request.args.get("horizon", 30)))
