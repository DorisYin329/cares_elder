"""GPS → 每日特徵 → 每日判斷 → 通知／摘要（不重新訓練，使用既有個人模型）。

用法（在 training_data 根目錄）：
    python model/run_daily_from_gps.py --db <資料庫路徑> --date 2026-10-29 [--use-llm]

1. 讀當天 gps_points，彙整成 daily_features（六個特徵＋走訪地點）。
   軌跡不完整（最後一點不在家附近＝尚未回家或訊號中斷）的長者不產生特徵、不判斷，
   網頁會顯示「尚未完成分析」，不會被當成正常。
2. 用 models/{長者}_model.pkl 既有模型打分，沿用 train.py 的 _score_dataframe（風險等級、原因、
   改期抑制、即時警示合併、連續異常天數），不重新訓練、不動既有模型。
3. 寫 daily_results、notifications（沿用 notify_db）、daily_summaries（預設 mock；--use-llm 用真的 LLM，
   需先設定 OPENAI_API_KEY）。simulation_labels 只放模擬答案（這是模擬資料才有的表）。
"""
import argparse
import math
import os
import sys
from datetime import datetime
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True)
ap.add_argument("--date", default="2026-10-29")
ap.add_argument("--use-llm", action="store_true")
args = ap.parse_args()
os.environ["CARES_DB"] = args.db
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import joblib  # noqa: E402
import pandas as pd  # noqa: E402
import db_access as dba  # noqa: E402
import train as T  # noqa: E402
from common import HOME_COORDS, PLACE_OFFSETS, get_place_coord, haversine_km, load_realtime_alerts, load_registered_reschedules  # noqa: E402
from notify_db import write_batch_notifications  # noqa: E402
from summaries_db import write_daily_summaries  # noqa: E402

DATE = args.date
HOME_R, STOP_R, RETURN_R = 0.15, 0.12, 0.30
SKIP_NAMES = {"家", "巷口", "信箱", "樓下", "陌生地點"}
EXPECTED = {"E001": "normal", "E002": "abnormal", "E003": "abnormal", "E004": "normal"}   # 模擬答案


def seg_dist_km(p, a, b):
    k = math.cos(math.radians(p[0]))
    ax, ay, bx, by, px, py = a[1] * k, a[0], b[1] * k, b[0], p[1] * k, p[0]
    dx, dy = bx - ax, by - ay
    t = 0 if dx == dy == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return haversine_km(p[0], p[1], ay + t * dy, (ax + t * dx) / k)


def features(eid, pts):
    """pts: [(datetime, lat, lng)]；回傳 dict 或 (None, 原因)。"""
    home = HOME_COORDS[eid]
    d = [haversine_km(la, ln, *home) for _, la, ln in pts]
    out = [i for i, x in enumerate(d) if x > HOME_R]
    if not out:
        return None, "沒有外出"
    if d[-1] > RETURN_R:
        return None, "軌跡不完整（最後一個定位點不在家附近：尚未回家或訊號中斷）"
    i0 = max(0, out[0] - 1)
    i1 = next((i for i in range(out[-1] + 1, len(pts)) if d[i] <= HOME_R), len(pts) - 1)
    seg = pts[i0:i1 + 1]
    dist = sum(haversine_km(a[1], a[2], b[1], b[2]) for a, b in zip(seg, seg[1:]))
    minutes = (seg[-1][0] - seg[0][0]).total_seconds() / 60
    outdoor = [p for p, di in zip(pts[i0:i1 + 1], d[i0:i1 + 1]) if di > HOME_R]
    # 單點最長停留：以某點為中心，往後連續落在 STOP_R 內的最長時間
    best = 0.0; i = 0
    while i < len(outdoor):
        j = i
        while j + 1 < len(outdoor) and haversine_km(outdoor[j + 1][1], outdoor[j + 1][2], outdoor[i][1], outdoor[i][2]) <= STOP_R:
            j += 1
        best = max(best, (outdoor[j][0] - outdoor[i][0]).total_seconds() / 60); i = j + 1
    # 走訪地點、陌生地點
    known = {n: get_place_coord(eid, n) for n in PLACE_OFFSETS if n not in SKIP_NAMES}
    names, unknown_seg, prev_unknown = [], 0, False
    for _, la, ln in outdoor:
        near = [n for n, c in known.items() if haversine_km(la, ln, *c) <= 0.2]
        if near:
            n = min(near, key=lambda x: haversine_km(la, ln, *known[x]))
            if not names or names[-1] != n: names.append(n)
            prev_unknown = False
        elif haversine_km(la, ln, *home) > 0.5:
            if not prev_unknown:
                unknown_seg += 1; names.append("陌生地點")
            prev_unknown = True
        else:
            prev_unknown = False
    # 路線偏移：外出點到「熟悉地點之間的直線路網」的平均距離（公尺）
    nodes = [home] + list(known.values())
    segs = [(a, b) for i, a in enumerate(nodes) for b in nodes[i + 1:]]
    dev = sum(min(seg_dist_km((la, ln), a, b) for a, b in segs) for _, la, ln in outdoor) / len(outdoor) * 1000
    return {"departure_hour": round(seg[0][0].hour + seg[0][0].minute / 60, 1), "total_distance_km": round(dist, 2),
            "max_stay_minutes": round(best), "route_deviation_m": round(dev), "unknown_location_count": unknown_seg,
            "outdoor_duration_minutes": round(minutes), "visited_places": " → ".join(["家"] + names + ["家"])}, None


conn = dba.connect()
new_codes = []
for eid in ["E001", "E002", "E003", "E004", "E005"]:
    uid = dba._elder_uuid(conn, eid)
    rows = conn.execute("SELECT recorded_at,lat,lng FROM gps_points WHERE elder_id=? AND substr(recorded_at,1,10)=? ORDER BY recorded_at", (uid, DATE)).fetchall()
    if not rows:
        print(f"{eid}：當天沒有 GPS 資料，不判斷"); continue
    f, why = features(eid, [(datetime.fromisoformat(r[0]), r[1], r[2]) for r in rows])
    if f is None:
        print(f"{eid}：不產生每日特徵，也不判斷——{why}"); continue
    if conn.execute("SELECT 1 FROM daily_features WHERE elder_id=? AND date=?", (uid, DATE)).fetchone():
        print(f"{eid}：{DATE} 已有每日特徵，略過"); continue
    persona = conn.execute("SELECT persona_type FROM simulation_labels WHERE elder_id=? ORDER BY date DESC LIMIT 1", (uid,)).fetchone()[0]
    with conn:
        conn.execute("INSERT INTO daily_features VALUES (?,?,?,?,?,?,?,?,?)", (uid, DATE, f["departure_hour"], f["total_distance_km"],
            f["max_stay_minutes"], f["route_deviation_m"], f["unknown_location_count"], f["outdoor_duration_minutes"], f["visited_places"]))
        conn.execute("INSERT INTO simulation_labels VALUES (?,?,?,?,?)", (uid, DATE, EXPECTED[eid], "模擬GPS" + ("正常日" if EXPECTED[eid] == "normal" else "異常日"), persona))
    print(f"{eid}：每日特徵 {f}")
    new_codes.append(eid)
conn.close()
if not new_codes:
    sys.exit("沒有可判斷的長者。")

# ---- 每日判斷（既有模型，不重新訓練）----
df_all = dba.load_daily_dataframe()
cls = T.ANOMALY_CLASSIFIER_PATH
bundle_cls = joblib.load(cls) if cls.exists() else None
regs, alerts = load_registered_reschedules(), load_realtime_alerts()
out = []
for eid in new_codes:
    b = joblib.load(Path("models") / f"{eid}_model.pkl")
    u = df_all[df_all["elder_id"] == eid].sort_values("date").reset_index(drop=True)
    res = T._score_dataframe(eid, u, b["scaler"], b["model"], b["threshold"], b["normal_stats"], bundle_cls, regs, alerts)
    out.append(res[res["date"] == DATE])
new = pd.concat(out, ignore_index=True)
print(new[["elder_id", "predicted_label", "risk_level", "anomaly_score", "realtime_alert_merged"]].to_string(index=False))
print("寫入 daily_results：", dba.save_daily_results(new), "筆")
print("通知：", write_batch_notifications(new, replace=False))
print("摘要：", write_daily_summaries(new, use_llm=args.use_llm))
