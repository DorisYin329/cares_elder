"""每日批次判斷結果 -> 通知紀錄（notifications）。

把 train.py 產生的每日判斷結果，依「長者的家屬」逐人寫成通知紀錄（一位收件者一列）：

1. 風險等級不是「正常」：每位使用中的家屬各一列。
   - 家屬的通知偏好是「全部」→ 已發送；「只收高風險」且這天不是高風險 → 已抑制（只留紀錄）。
2. 家屬登記改期、內容一致、被完全抑制（風險「正常」）：
   - 登記的那位家屬 → 已抑制（留一列，不發訊息）。
   - 其他家屬 → 照常通知，內容附註「某某已登記今天為改期」。
3. 風險「正常」且沒有被登記抑制 → 不產生通知。

⚠️ 「已發送」目前代表「已產生通知、交給發送程式」；真實發送管道（Email／App 推播／LINE／簡訊）
尚未接上，所以還沒有真的送出任何訊息。
4. 即時警示（推播警示）：write_realtime_notifications() 依警示為每位家屬寫一列「即時」通知（高風險）。
   晚上批次判斷若這天整體是「正常」（虛驚一場），對「已收到即時通知」的家屬各補發一則更正通知
   （風險正常、correction_of 指向原即時通知）；批次仍異常時則維持原本的「接續即時通知」做法，不另發更正。

同一位長者同一天的批次通知已存在時：replace=False 略過；replace=True 先刪掉舊的再重寫
（已有家屬回饋指向的通知不刪，該天維持原狀）。
"""
import notify_phrases as _notify_phrases
import sqlite3
from pathlib import Path

import pandas as pd

from db_access import _uuid7, connect
import math

_NOW_SQL = "strftime('%Y-%m-%d %H:%M:%S', 'now', '+8 hours')"

_INSERT_SQL = f"""
INSERT INTO notifications
    (notification_id, elder_id, member_id, date, source, alert_id, reschedule_id,
     risk_level, status, message, created_at, sent_at)
SELECT
    uuid7(), f.elder_id, f.member_id, :date, '批次', :alert_id, :reschedule_id, :risk_level,
    CASE WHEN f.member_id = :suppress_member THEN '已抑制'
         WHEN f.notify_level = '全部' OR :risk_level = '高風險' THEN '已發送'
         ELSE '已抑制' END,
    CASE WHEN f.member_id = :suppress_member THEN NULL
         WHEN f.notify_level = '全部' OR :risk_level = '高風險' THEN :message END,
    {_NOW_SQL},
    CASE WHEN f.member_id <> COALESCE(:suppress_member, '')
              AND (f.notify_level = '全部' OR :risk_level = '高風險') THEN {_NOW_SQL} END
FROM family AS f
JOIN member AS m ON m.member_id = f.member_id
WHERE f.elder_id = :elder_id AND m.status = '使用中'
"""

_DELETE_SQL = """
DELETE FROM notifications
WHERE source = '批次' AND elder_id = ? AND date = ?
  AND notification_id NOT IN (SELECT notification_id FROM family_feedback WHERE notification_id IS NOT NULL)
  AND notification_id NOT IN (SELECT correction_of FROM notifications WHERE correction_of IS NOT NULL)
"""


_RT_INSERT_SQL = f"""
INSERT INTO notifications
    (notification_id, elder_id, member_id, date, source, triggered_at, alert_id, reschedule_id,
     risk_level, status, message, created_at, sent_at)
SELECT
    uuid7(), f.elder_id, f.member_id, :date, '即時', :alert_time, :alert_id, :reschedule_id, '高風險',
    CASE WHEN f.member_id = :suppress_member THEN '已抑制' ELSE '已發送' END,
    CASE WHEN f.member_id = :suppress_member THEN NULL ELSE :message END,
    :alert_time,
    CASE WHEN f.member_id = :suppress_member THEN NULL ELSE :alert_time END
FROM family AS f
JOIN member AS m ON m.member_id = f.member_id
WHERE f.elder_id = :elder_id AND m.status = '使用中'
"""

_CORRECTION_SQL = f"""
INSERT INTO notifications
    (notification_id, elder_id, member_id, date, source, alert_id, risk_level, status, message,
     created_at, sent_at, correction_of)
SELECT uuid7(), n.elder_id, n.member_id, n.date, '批次', n.alert_id, '正常', '已發送', :message,
       {_NOW_SQL}, {_NOW_SQL}, n.notification_id
FROM notifications AS n
WHERE n.source = '即時' AND n.elder_id = :elder_id AND n.date = :date AND n.status = '已發送'
"""

_DELETE_CORRECTIONS_SQL = """
DELETE FROM notifications
WHERE source = '批次' AND correction_of IN (
        SELECT notification_id FROM notifications WHERE source = '即時' AND elder_id = ? AND date = ?)
  AND notification_id NOT IN (SELECT notification_id FROM family_feedback WHERE notification_id IS NOT NULL)
"""


def write_realtime_notifications(path: Path | None = None) -> dict:
    """為還沒有通知的「推播警示」寫入即時通知（每位使用中家屬一列，風險記為高風險）。

    警示的「登記確認結果」是「一致已抑制」時，只抑制登記者，其他家屬照常通知並加註。
    「觀察中」只顯示在家屬平台、不推播，不產生通知。已有通知的警示會略過（可重複執行）。
    """
    conn = connect(path)
    conn.create_function("uuid7", 0, _uuid7)
    stats = {"警示數": 0, "通知列數": 0, "略過_已存在": 0}
    try:
        for a in conn.execute("SELECT * FROM realtime_alerts WHERE tier = '推播警示' ORDER BY alert_time").fetchall():
            if conn.execute("SELECT count(*) FROM notifications WHERE source='即時' AND alert_id=?",
                            (a["alert_id"],)).fetchone()[0]:
                stats["略過_已存在"] += 1
                continue
            reg = conn.execute("SELECT reschedule_id, member_id FROM reschedule_registrations "
                               "WHERE elder_id=? AND date=?", (a["elder_id"], a["date"])).fetchone()
            suppress_member = reg["member_id"] if reg and a["registration_check"] == "一致已抑制" else None
            message = f"即時通知：{a['alert_time'][11:16]} {_notify_phrases.realtime_phrase(a['reason']) or a['reason']}（離家約 {a['distance_from_home_km']:g} 公里）"
            if suppress_member:
                who = conn.execute("SELECT name FROM member WHERE member_id=?", (suppress_member,)).fetchone()
                message += f"（{who[0] if who else '家屬'}已登記今天為改期，提供您參考）"
            with conn:
                before = conn.total_changes
                conn.execute(_RT_INSERT_SQL, {
                    "elder_id": a["elder_id"], "date": a["date"], "alert_time": a["alert_time"],
                    "alert_id": a["alert_id"], "message": message, "suppress_member": suppress_member,
                    "reschedule_id": reg["reschedule_id"] if reg and a["registration_check"] == "一致已抑制" else None})
                stats["通知列數"] += conn.total_changes - before
            stats["警示數"] += 1
    finally:
        conn.close()
    return stats


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and v != v) or v == ""

def save_notification_places(conn, elder_id, date, places):

    if not isinstance(places, list) or not places:
        return 0

    # 相同陌生地點只保留一筆
    unique_places = {}

    for place in places:

        if not isinstance(place, dict):
            continue

        if place.get("type") != "陌生地點":
            continue

        name = place.get("name")
        lat = place.get("lat")
        lng = place.get("lng")

        if not name:
            continue

        if (
            type(lat) not in (int, float)
            or type(lng) not in (int, float)
            or not math.isfinite(lat)
            or not math.isfinite(lng)
        ):
            continue

        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            continue

        if name not in unique_places:
            unique_places[name] = place

    notifications = conn.execute("""
        SELECT notification_id
        FROM notifications
        WHERE elder_id = ?
          AND date = ?
          AND source = '批次'
          AND status = '已發送'
          AND correction_of IS NULL
    """, (elder_id, date)).fetchall()

    count = 0

    for notification in notifications:

        for place in unique_places.values():

            conn.execute(f"""
                INSERT INTO gps_notification_places (
                    place_id,
                    notification_id,
                    place_name,
                    lat,
                    lng,
                    start_time,
                    end_time,
                    stay_minutes,
                    decision,
                    created_at
                )
                VALUES (
                    uuid7(), ?, ?, ?, ?, ?, ?, ?,
                    '待確認', {_NOW_SQL}
                )
            """, (
                notification["notification_id"],
                place["name"],
                place["lat"],
                place["lng"],
                place.get("start_time"),
                place.get("end_time"),
                place.get("stay_minutes")
            ))

            count += 1

    return count


def write_batch_notifications(df: pd.DataFrame, path: Path | None = None, replace: bool = False ,include_realtime: bool = True) -> dict:
    """依每日判斷結果寫入 notifications，回傳統計。df 欄位同 train.py 的結果表。"""
    stats = {
        "即時通知": (
            write_realtime_notifications(path)
            if include_realtime
            else {}
        )
    }      # 先確保即時警示的通知已存在，更正通知才有原通知可指
    conn = connect(path)
    conn.create_function("uuid7", 0, _uuid7)
    code2id = dict(conn.execute("SELECT display_code, elder_id FROM elders"))
    stats.update({"天數_通知": 0, "天數_登記抑制": 0, "通知列數": 0, "已發送": 0, "已抑制": 0,
                  "略過_已存在": 0, "略過_有回饋保留": 0, "更正通知": 0, "略過_更正無原通知": 0})
    stats["陌生地點列數"] = 0
    has_sup = "suppressed_risk_level" in df.columns
    try:
        for r in df.to_dict("records"):
            risk = r["risk_level"]
            sup_level = r.get("suppressed_risk_level") if has_sup else None
            if risk == "正常" and _blank(sup_level):
                if not _blank(r.get("notification_text")):    # 即時警示後的更正文字：補發給收過即時通知的家屬
                    elder_uuid, date = code2id[r["elder_id"]], str(r["date"])
                    originals = conn.execute("SELECT count(*) FROM notifications WHERE source='即時' AND elder_id=? "
                                             "AND date=? AND status='已發送'", (elder_uuid, date)).fetchone()[0]
                    if not originals:
                        stats["略過_更正無原通知"] += 1
                        continue
                    done = conn.execute("SELECT count(*) FROM notifications WHERE source='批次' AND correction_of IN "
                                        "(SELECT notification_id FROM notifications WHERE source='即時' "
                                        "AND elder_id=? AND date=?)", (elder_uuid, date)).fetchone()[0]
                    if done and not replace:
                        stats["略過_已存在"] += 1
                        continue
                    with conn:
                        if done:
                            conn.execute(_DELETE_CORRECTIONS_SQL, (elder_uuid, date))
                        before = conn.total_changes
                        conn.execute(_CORRECTION_SQL, {"elder_id": elder_uuid, "date": date,
                                                       "message": r["notification_text"]})
                        stats["更正通知"] += conn.total_changes - before
                continue
            elder_uuid, date = code2id[r["elder_id"]], str(r["date"])
            exists = conn.execute("SELECT count(*) FROM notifications WHERE source='批次' AND elder_id=? AND date=?",
                                  (elder_uuid, date)).fetchone()[0]
            if exists and not replace:
                stats["略過_已存在"] += 1
                continue
            with conn:
                if exists:
                    conn.execute(_DELETE_SQL, (elder_uuid, date))
                    if conn.execute("SELECT count(*) FROM notifications WHERE source='批次' AND elder_id=? AND date=?",
                                    (elder_uuid, date)).fetchone()[0]:
                        stats["略過_有回饋保留"] += 1
                        continue
                reg = conn.execute("SELECT reschedule_id, member_id FROM reschedule_registrations "
                                   "WHERE elder_id=? AND date=?", (elder_uuid, date)).fetchone()
                alert = conn.execute("SELECT alert_id FROM realtime_alerts WHERE elder_id=? AND date=? "
                                     "ORDER BY alert_time DESC LIMIT 1", (elder_uuid, date)).fetchone()
                suppress_member = None
                if risk != "正常":
                    level, message = risk, r["notification_text"]
                else:                                   # 登記一致、被完全抑制：只抑制登記者
                    level = sup_level
                    suppress_member = reg["member_id"] if reg else None
                    who = conn.execute("SELECT name FROM member WHERE member_id=?", (suppress_member,)).fetchone()
                    note = f"（{who[0] if who else '家屬'}已登記今天為改期，與實際活動一致，提供您參考）"
                    message = (r.get("suppressed_notification_text") or "") + note
                    stats["天數_登記抑制"] += 1
                before = conn.total_changes
                conn.execute(_INSERT_SQL, {
                    "elder_id": elder_uuid, "date": date, "risk_level": level, "message": message,
                    "alert_id": alert["alert_id"] if alert and r.get("realtime_alert_merged") else None,
                    "reschedule_id": reg["reschedule_id"] if reg and (r.get("registered_reschedule") in (True, 1, "True")) else None,
                    "suppress_member": suppress_member})

                stats["通知列數"] += conn.total_changes - before
                stats["天數_通知"] += 1

                stats["陌生地點列數"] += save_notification_places(
                    conn,
                    elder_uuid,
                    date,
                    r.get("unknown_places")
                )

        stats["已發送"] = conn.execute("SELECT count(*) FROM notifications WHERE source='批次' AND status='已發送'").fetchone()[0]
        stats["已抑制"] = conn.execute("SELECT count(*) FROM notifications WHERE source='批次' AND status='已抑制'").fetchone()[0]
    finally:
        conn.close()
    return stats
