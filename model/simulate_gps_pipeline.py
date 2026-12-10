"""模擬 GPS → 即時判斷 → 警示與通知寫入資料庫（整條即時流程順一次）。

用法（在 training_data 根目錄）：
    python model/simulate_gps_pipeline.py --db <資料庫路徑> --date 2026-10-29

做的事：
1. 為 5 位長者各產生一條模擬 GPS 軌跡（每 5 分鐘一點，加小幅雜訊，source='模擬'）寫入 gps_points。
2. 從資料庫讀回這些點，依序餵給既有的即時判斷（demo_realtime_location_check 的
   check_realtime_location / confirm_registration_before_trigger，不改動其邏輯）。
3. 觀察中／推播警示寫入 realtime_alerts（trigger_point_id 指向觸發的 GPS 點），
   再用 notify_db.write_realtime_notifications 為推播警示產生即時通知。
4. 該日已有 GPS 資料時拒絕重跑（避免重複）。不需要任何金鑰。
情境：E001／E004 依各自日常基準走一整天的例行外出（逛熟悉地點、中間久坐、回家）；E002 走到陌生地點久留（觀察中→警示）後回家；
E003 很快到很遠處（快速通道）後被接回家；E005 去市場途中訊號中斷（只有前 20 分鐘的點，不會被當成完整的一天）。
軌跡每 5 分鐘一點，位置誤差用緩慢飄移的雜訊模擬（source='模擬'）。
--replace：先刪除該日已模擬的 GPS、警示與其即時通知再重跑。
"""
import argparse
import os
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True)
ap.add_argument("--date", default="2026-10-29")
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--replace", action="store_true")
args = ap.parse_args()
os.environ["CARES_DB"] = args.db
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import joblib  # noqa: E402
import db_access as dba  # noqa: E402
import demo_realtime_location_check as D  # noqa: E402
from common import HOME_COORDS, get_place_coord, haversine_km, personalize_far_distance_km  # noqa: E402
from notify_db import write_realtime_notifications  # noqa: E402
from population_profiles import POPULATION_RANGES  # noqa: E402

random.seed(args.seed)
DATE = args.date


STOPS = ["市場", "公園", "診所", "超商"]


def walk_min(a, b):
    return max(3, round(haversine_km(*a, *b) / 4 * 60))   # 步行約 4 公里/小時


def routine(eid, stats):
    """依這位長者的日常基準（平均距離／在外時間／單點最長停留）排出一整天例行外出。"""
    home = HOME_COORDS[eid]; m = stats["mean"]
    stops = [get_place_coord(eid, p) for p in STOPS if p in D.PLACE_OFFSETS or True]
    target_km, outdoor, long_stay = float(m["total_distance_km"]) * 0.72, float(m["outdoor_duration_minutes"]), float(m["max_stay_minutes"])
    route, km, prev, i = [], 0.0, home, 0
    while km < target_km - haversine_km(*prev, *home):
        nxt = stops[i % len(stops)]; route.append(nxt); km += haversine_km(*prev, *nxt); prev = nxt; i += 1
    km += haversine_km(*prev, *home)
    walk = sum(walk_min(a, b) for a, b in zip([home] + route, route + [home]))
    dwell = max(10.0, outdoor - walk)
    long_ = min(long_stay, dwell * 0.7); rest = (dwell - long_) / max(1, len(route) - 1)
    wps = [(home, 0)]
    for k, c in enumerate(route):
        wps.append((c, walk_min(wps[-1][0], c)))
        wps.append((c, max(1, round(long_ if k == 0 else rest))))
    wps.append((home, walk_min(wps[-1][0], home)))
    return wps


def scenarios(eid, stats):
    home = HOME_COORDS[eid]
    if eid in ("E001", "E004"):
        return {"E001": 8.2, "E004": 9.9}[eid], routine(eid, stats)
    if eid == "E002":
        far = (home[0], home[1] - 0.02)
        return 8.5, [(home, 0), (far, 50), (far, 50), (home, 50)]
    if eid == "E003":
        far = (home[0] + 0.050, home[1] + 0.045)
        return 9.0, [(home, 0), (far, 15), (far, 10), (home, 30)]   # 被載去遠處、再被接回
    return 12.0, [(home, 0), (get_place_coord(eid, "市場"), 20)]     # E005：訊號中斷，軌跡只到第 20 分鐘


conn = dba.connect()
if args.replace:
    with conn:
        conn.execute("DELETE FROM notifications WHERE source='即時' AND alert_id IN (SELECT alert_id FROM realtime_alerts WHERE date=?)", (DATE,))
        conn.execute("DELETE FROM realtime_alerts WHERE date=?", (DATE,))
        conn.execute("DELETE FROM gps_points WHERE substr(recorded_at,1,10)=?", (DATE,))
    print(f"（--replace：已清除 {DATE} 先前模擬的 GPS、警示與即時通知）")
if conn.execute("SELECT count(*) FROM gps_points WHERE substr(recorded_at,1,10)=?", (DATE,)).fetchone()[0]:
    sys.exit(f"{DATE} 已有 GPS 資料，不重複寫入（要重來請加 --replace）。")

# ---- 1. 產生並寫入 GPS 點 ----
points = {}
with conn:
    for eid in ["E001", "E002", "E003", "E004", "E005"]:
        stats = joblib.load(Path("models") / f"{eid}_model.pkl")["normal_stats"]
        dep, wps = scenarios(eid, stats)
        sd = float(stats["mean"]["route_deviation_m"]) * 1.2 / 111000   # 位置誤差標準差（度）
        ox = oy = 0.0
        uid = dba._elder_uuid(conn, eid)
        start = datetime.fromisoformat(DATE) + timedelta(hours=dep)
        points[eid] = []
        trace = D.interpolate_trace(wps); wps_total = trace[-1][0]
        for minute, lat, lng in trace:
            if minute % 5:
                continue
            t = (start + timedelta(minutes=minute)).strftime("%Y-%m-%d %H:%M:%S")
            ox = 0.85 * ox + random.gauss(0, sd * 0.5); oy = 0.85 * oy + random.gauss(0, sd * 0.5)   # 緩慢飄移，不是點點跳動
            if not (minute == wps_total and wps[-1][0] == HOME_COORDS[eid]):   # 回到家的最後一點不加誤差
                lat += ox; lng += oy
            pid = dba._uuid7()
            conn.execute("INSERT INTO gps_points(point_id,elder_id,recorded_at,lat,lng,accuracy_m,source) VALUES (?,?,?,?,?,?,?)",
                         (pid, uid, t, lat, lng, round(random.uniform(8, 25), 1), "模擬"))
            points[eid].append((pid, minute, t, lat, lng))
        print(f"{eid}：寫入 {len(points[eid])} 個 GPS 點")

# ---- 2. 從資料庫讀回，依序做即時判斷 ----
df = dba.load_daily_dataframe()
regs = dba.load_registered_reschedules()
summary = {}
for eid in points:
    dep = {"E001": 8.2, "E002": 8.5, "E003": 9.0, "E004": 9.9, "E005": 12.0}[eid]
    pm = Path("models") / f"{eid}_model.pkl"
    stats = joblib.load(pm)["normal_stats"] if pm.exists() else None
    fam = D.build_familiar_place_coords(eid, df)
    far_km, _ = personalize_far_distance_km(D.lookup_type_priority(eid), POPULATION_RANGES, D.compute_activity_radii_km(eid, df))
    uid = dba._elder_uuid(conn, eid)
    rows = conn.execute("SELECT point_id,recorded_at,lat,lng FROM gps_points WHERE elder_id=? AND substr(recorded_at,1,10)=? ORDER BY recorded_at", (uid, DATE)).fetchall()
    t0 = datetime.fromisoformat(rows[0]["recorded_at"]); home = HOME_COORDS[eid]
    watched = pushed = False; suppressed = False
    for r in rows:
        minute = int((datetime.fromisoformat(r["recorded_at"]) - t0).total_seconds() // 60)
        away = minute if haversine_km(r["lat"], r["lng"], *home) > D.FAMILIAR_PLACE_RADIUS_KM else 0
        res = D.check_realtime_location(eid, r["lat"], r["lng"], away, fam, stats, far_km)
        if res["tier"] == "watch" and not watched:
            watched = True
            dba.save_realtime_alert(eid, DATE, r["recorded_at"], "觀察中", res.get("distance_from_home_km", 0.0), res["status"], None, r["point_id"])
        if res["tier"] == "alert" and not pushed and not suppressed:
            gate = D.confirm_registration_before_trigger(eid, res, r["lat"], r["lng"], dep, regs.get((eid, DATE)))
            dba.save_realtime_alert(eid, DATE, r["recorded_at"], "推播警示", res.get("distance_from_home_km", 0.0), res["status"], gate["registration_check"], r["point_id"])
            pushed, suppressed = gate["should_notify"], not gate["should_notify"]
    summary[eid] = "推播警示" if pushed else "警示被抑制" if suppressed else "觀察中" if watched else "全程正常（或訊號中斷）"
    print(f"{eid}：{summary[eid]}")

# ---- 3. 警示 → 通知 ----
print("通知寫入：", write_realtime_notifications())
conn.close()
