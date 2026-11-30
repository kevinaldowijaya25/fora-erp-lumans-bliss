"""Peramalan kebutuhan bahan baku (time series).

Metode: rata-rata 14 hari terakhir (level) + tren linear teredam 50% dari 28 hari terakhir.
Evaluasi: backtest 7 hari terakhir -> MAE (satuan barang) dan MAPE (%).
Ini model sederhana & transparan, cocok untuk data UMKM yang masih sedikit.
"""
from datetime import datetime, timedelta, timezone

import numpy as np

HOLDOUT = 7


def predict(series, horizon):
    s = np.asarray(series, dtype=float)
    if s.size == 0 or s.sum() == 0:
        return [0.0] * horizon
    level = s[-14:].mean()
    k = min(s.size, 28)
    slope = float(np.polyfit(np.arange(k), s[-k:], 1)[0]) * 0.5 if k >= 3 else 0.0
    return [max(0.0, level + slope * (h + 1)) for h in range(horizon)]


def backtest(series):
    if len(series) < HOLDOUT + 14:
        return None
    act = np.asarray(series[-HOLDOUT:], dtype=float)
    pred = np.asarray(predict(series[:-HOLDOUT], HOLDOUT))
    err = np.abs(act - pred)
    mask = act > 0
    return {"mae": float(err.mean()), "mape": float((err[mask] / act[mask]).mean() * 100) if mask.any() else None}


def build_forecast(db, horizon=30, window=60):
    horizon = max(1, min(int(horizon), 180))
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=window)
    days = [(start + timedelta(days=i)) for i in range(window)]
    items = db.execute("SELECT * FROM items WHERE kind='material' ORDER BY name").fetchall()
    rows, kg_hist, kg_fc = [], np.zeros(window), np.zeros(horizon)
    total_mov = sim_mov = 0
    used_days = set()
    for it in items:
        m = db.execute(
            "SELECT date(created_at) d, SUM(qty) q, COUNT(*) n, SUM(simulated) s FROM stock_movements "
            "WHERE item_id=? AND type IN ('production_use','out') AND date(created_at)>=? GROUP BY d",
            (it["id"], start.isoformat())).fetchall()
        by = {r["d"]: r["q"] for r in m}
        for r in m:
            total_mov += r["n"]
            sim_mov += r["s"] or 0
            used_days.add(r["d"])
        series = [float(by.get(d.isoformat(), 0.0)) for d in days]
        pred = predict(series, horizon)
        need = float(sum(pred))
        cum, left = 0.0, None
        for i, v in enumerate(pred):
            cum += v
            if cum >= it["stock"]:
                left = i + 1
                break
        shortage = max(0.0, need - it["stock"])
        status = "Aman" if left is None else ("Habis" if left <= 7 else "Waspada")
        bt = backtest(series)
        if it["unit"] == "kg":
            kg_hist += np.asarray(series)
            kg_fc += np.asarray(pred)
        rows.append({
            "item_id": it["id"], "name": it["name"], "unit": it["unit"], "stock": it["stock"],
            "daily_avg": round(float(np.mean(series[-14:])), 3), "need": round(need, 2),
            "shortage": round(shortage, 2), "days_left": left, "status": status,
            "recommendation": f"Tambah ≥ {int(np.ceil(shortage))} {it['unit']}" if shortage > 0 else "Stok cukup",
            "mae": None if bt is None else round(bt["mae"], 3),
            "mape": None if bt is None or bt["mape"] is None else round(bt["mape"], 1),
        })
    mapes = [r["mape"] for r in rows if r["mape"] is not None]
    maes_kg = [r["mae"] for r in rows if r["mae"] is not None and r["unit"] == "kg"]
    kg = [r for r in rows if r["unit"] == "kg"]
    return {
        "horizon": horizon,
        "summary": {
            "total_need_kg": round(sum(r["need"] for r in kg), 2),
            "at_risk": [r["name"] for r in rows if r["status"] in ("Habis", "Waspada")],
            "recommended_purchase_kg": round(sum(r["shortage"] for r in kg), 2),
            "data_days": len(used_days),
            "simulated_share": round(sim_mov / total_mov, 2) if total_mov else 0,
            "mape_avg": round(sum(mapes) / len(mapes), 1) if mapes else None,
            "mae_kg_avg": round(sum(maes_kg) / len(maes_kg), 3) if maes_kg else None,
        },
        "chart": {"history": [round(float(x), 3) for x in kg_hist[-30:]], "forecast": [round(float(x), 3) for x in kg_fc]},
        "items": sorted(rows, key=lambda r: (r["days_left"] is None, r["days_left"] or 0)),
        "note": "Prediksi adalah estimasi pendukung keputusan dan perlu divalidasi manajemen. "
                "Akurasi bergantung pada kualitas dan jumlah data riil.",
    }
