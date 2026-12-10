"""把舊的模擬資料寫進 cares.db（階段 2）。

用法：
    python load_simulated_data.py                 # 寫入 database_design/cares.db
    python load_simulated_data.py 路徑/其他.db    # 指定資料庫

安全規則：資料庫裡已經有長者資料就拒絕執行（避免重跑產生第二批 ID）。
舊資料來源（只讀，不會被改動）：
    data/elderly_routes.csv            每日路線特徵   -> elders、daily_features
    data/elder_type_profile.db         舊型態登記     -> elder_type_profile（E002、E003）
    data/realtime_alerts.csv           即時警示       -> realtime_alerts
    data/registered_reschedules.csv    改期登記       -> reschedule_registrations
    data/new_type_candidates.csv       疑似新型態     -> new_type_candidates（只有 E002 能對上長者）
此外新增：家屬（member）與長者家屬關係（family），這些是新做的虛擬資料。
"""
import csv
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from family_db import uuid7  # noqa: E402  UUID v7（文字）

DATA = HERE.parent / "data"
DEFAULT_DB = HERE / "cares.db"
T0 = "2026-07-01 00:00:00"          # 模擬資料第一天，視為長者註冊時間

# ---- 新做的虛擬資料：長者的稱呼與住家座標（新北市各區的虛擬點，不是真實住址；座標與 common.HOME_COORDS 一致） ----
ELDER_INFO = {
    "E001": ("王伯伯", 25.0100, 121.4620),   # 板橋區
    "E002": ("林阿嬤", 25.0637, 121.5000),   # 三重區
    "E003": ("黃阿嬤", 24.9986, 121.4991),   # 中和區
    "E004": ("張阿公", 25.0359, 121.4324),   # 新莊區
    "E005": ("吳阿嬤", 24.9998, 121.5170),   # 永和區
}
# ---- 新做的虛擬資料：家屬（代號、姓名、通知方式） ----
MEMBERS = {
    "m1": ("王小華", "App 推播"), "m2": ("王小明", "簡訊"), "m3": ("林雅婷", "App 推播"),
    "m4": ("黃志豪", "Email"), "m5": ("張美玲", "簡訊"), "m6": ("吳家豪", "App 推播"),
}
# (長者, 家屬, 關係, 是否主要聯絡人, 通知等級)；m4 同時照顧 E003、E004 = 多對多
FAMILY = [
    ("E001", "m1", "女兒", 1, "全部"), ("E001", "m2", "兒子", 0, "只收高風險"),
    ("E002", "m3", "女兒", 1, "全部"),
    ("E003", "m4", "兒子", 1, "全部"),
    ("E004", "m5", "女兒", 1, "全部"), ("E004", "m4", "外甥", 0, "只收高風險"),
    ("E005", "m6", "孫子", 1, "全部"),
]


def iso_date(s: str) -> str:
    y, m, d = s.split("/")
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def read_csv(name):
    with open(DATA / name, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def weights_from_routes(types):
    """沒有 LLM 登記的長者：用每天的 persona_type 次數推算一主兩次權重（和為 1）。"""
    top = Counter(types).most_common(3)
    total = sum(c for _, c in top)
    ws = [round(c / total, 2) for _, c in top]
    ws[-1] = round(1 - sum(ws[:-1]), 2)
    while len(ws) > 1 and ws[-1] > ws[-2]:           # 四捨五入造成次要比前一名重時微調
        ws[-2] += 0.01
        ws[-1] = round(ws[-1] - 0.01, 2)
    return [(t, w) for (t, _), w in zip(top, ws)]


def main(db_path: Path):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    if conn.execute("SELECT count(*) FROM elders").fetchone()[0]:
        sys.exit("elders 已經有資料，不重複寫入。要重來請先重建資料庫。")

    routes = read_csv("elderly_routes.csv")
    by_elder = defaultdict(list)
    for r in routes:
        by_elder[r["elder_id"]].append(r)

    eid = {code: uuid7() for code in ELDER_INFO}
    mid = {code: uuid7() for code in MEMBERS}
    report = {}

    with conn:  # 一個交易：全部成功才存檔
        # 1. 長者
        for code, (name, lat, lng) in ELDER_INFO.items():
            r = by_elder[code][0]
            conn.execute(
                "INSERT INTO elders (elder_id,display_code,display_name,age,age_bracket,gender,"
                "home_lat,home_lng,known_places,registered_at) VALUES (?,?,?,?,?,?,?,?,NULL,?)",
                (eid[code], code, name, int(r["age"]), r["age_bracket"], r["gender"], lat, lng, T0))
        # 2. 家屬與關係
        for code, (name, ch) in MEMBERS.items():
            conn.execute("INSERT INTO member (member_id,name,notify_channel,created_at) VALUES (?,?,?,?)",
                         (mid[code], name, ch, T0))
        for e, m, rel, prim, lvl in FAMILY:
            conn.execute("INSERT INTO family (elder_id,member_id,relationship,is_primary,notify_level,created_at)"
                         " VALUES (?,?,?,?,?,?)", (eid[e], mid[m], rel, prim, lvl, T0))
        # 3. 型態登記：E002、E003 用舊資料庫（含 LLM 訪談結果），其餘用路線資料推算
        old = sqlite3.connect(f"file:{DATA / 'elder_type_profile.db'}?mode=ro", uri=True)
        old_rows = {u: (tp, cs, ts) for u, tp, cs, ts in
                    old.execute("SELECT elder_id,type_priority,personal_cold_start_profile,updated_at "
                                "FROM elder_type_profile WHERE is_new_type_candidate=0")}
        for code in ELDER_INFO:
            if code in old_rows:
                tp, cs, ts = old_rows[code]
                pairs = [(x["type"], x["weight"]) for x in json.loads(tp)]
                model, upd = "舊資料庫匯入（模型未記錄）", ts
            else:
                pairs = weights_from_routes([r["persona_type"] for r in by_elder[code]])
                cs, model, upd = None, "依模擬資料推算（非 LLM）", T0
            pairs += [(None, None)] * (3 - len(pairs))
            (p, pw), (s1, w1), (s2, w2) = pairs
            conn.execute(
                "INSERT INTO elder_type_profile (elder_id,primary_type,primary_weight,secondary_type_1,"
                "secondary_weight_1,secondary_type_2,secondary_weight_2,personal_cold_start_profile,"
                "llm_model,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (eid[code], p, pw, s1, w1, s2, w2, cs, model, T0, upd))
        # 4. 每日特徵
        n = 0
        for r in routes:
            conn.execute(
                "INSERT INTO daily_features (elder_id,date,departure_hour,total_distance_km,max_stay_minutes,"
                "route_deviation_m,unknown_location_count,outdoor_duration_minutes,visited_places) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (eid[r["elder_id"]], iso_date(r["date"]), float(r["departure_hour"]), float(r["total_distance_km"]),
                 float(r["max_stay_minutes"]), float(r["route_deviation_m"]), int(r["unknown_location_count"]),
                 float(r["outdoor_duration_minutes"]), r["visited_places"]))
            n += 1
        report["daily_features"] = n
        # 5. 即時警示：realtime_alerts.csv 記的都是「已觸發推播警示」的紀錄（見 common.load_realtime_alerts）；
        #    快速通道原因 -> 略過登記檢查；其餘（停留過久）已經過登記確認、沒有登記才推播
        for r in read_csv("realtime_alerts.csv"):
            d = iso_date(r["date"])
            fast = "快速通道" in r["reason"]
            conn.execute(
                "INSERT INTO realtime_alerts (alert_id,elder_id,date,alert_time,tier,distance_from_home_km,"
                "reason,registration_check) VALUES (?,?,?,?,?,?,?,?)",
                (uuid7(), eid[r["elder_id"]], d, f"{d} {r['alert_time']}:00",
                 "推播警示", float(r["distance_from_home_km"]), r["reason"],
                 "快速通道略過" if fast else "無登記"))
        # 6. 改期登記：由該長者的主要聯絡人登記（登記時間是模擬值）
        primary = {e: m for e, m, _, p, _ in FAMILY if p}
        for r in read_csv("registered_reschedules.csv"):
            d = iso_date(r["date"])
            conn.execute(
                "INSERT INTO reschedule_registrations (reschedule_id,elder_id,date,note,expected_place,"
                "expected_time_window,member_id,registered_at) VALUES (?,?,?,?,?,?,?,?)",
                (uuid7(), eid[r["elder_id"]], d, r["note"], r["expected_place"] or None,
                 r["expected_time_window"] or None, mid[primary[r["elder_id"]]], f"{d} 08:00:00"))
        # 7. 疑似新型態：只有對得上長者的（E002）；E006 沒有路線資料也沒有長者資料，先略過；
        #    三筆內容相同的重複紀錄只留一筆。權重 0.333×3 加起來不是 1，改成 0.34/0.33/0.33。
        seen = set()
        for r in read_csv("new_type_candidates.csv"):
            if r["elder_id"] not in eid:
                continue
            pairs = [(x["type"], x["weight"]) for x in json.loads(r["type_priority"])]
            key = (r["elder_id"], r["candidate_type_name"], r["new_type_observation"])
            if key in seen:
                continue
            seen.add(key)
            if len(pairs) == 3 and abs(sum(w for _, w in pairs) - 1) >= 0.001:
                pairs = [(pairs[0][0], 0.34), (pairs[1][0], 0.33), (pairs[2][0], 0.33)]
            pairs += [(None, None)] * (3 - len(pairs))
            (p, pw), (s1, w1), (s2, w2) = pairs
            conn.execute(
                "INSERT INTO new_type_candidates (candidate_id,elder_id,date,primary_type,primary_weight,"
                "secondary_type_1,secondary_weight_1,secondary_type_2,secondary_weight_2,candidate_type_name,"
                "new_type_observation,is_mock) VALUES (?,?,?,?,?,?,?,?,?,?,?,1)",
                (uuid7(), eid[r["elder_id"]], iso_date(r["date"]), p, pw, s1, w1, s2, w2,
                 r["candidate_type_name"], r["new_type_observation"]))

    bad = conn.execute("PRAGMA foreign_key_check").fetchall()
    print("寫入完成，外鍵檢查：", "無問題" if not bad else bad)
    for t in ("elders", "member", "family", "elder_type_profile", "daily_features",
              "realtime_alerts", "reschedule_registrations", "new_type_candidates"):
        print(f"  {t}: {conn.execute(f'SELECT count(*) FROM {t}').fetchone()[0]}")
    conn.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_DB)
