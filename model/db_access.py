"""model/ 讀寫 cares.db 的入口（階段 3 第二輪）。

重點規則：
1. 程式裡的 `elder_id` 一律是顯示編號（E001…），資料庫裡的 elders.elder_id 是 UUID；
   這個模組負責在「資料庫邊界」做轉換，所以模型檔名（E001_model.pkl）、結果 CSV、
   各 demo 的輸出都不用跟著換成 UUID。
2. 日期一律 ISO 格式（2026-07-01），跟資料庫相同。
3. 型態登記在程式裡與資料庫同一種格式 `type_profile`（一個主要＋最多兩個次要型態，
   六個欄位 primary_* / secondary_*，見 type_profile.py），進出資料庫不再轉換。
4. 資料庫路徑預設 database_design/cares.db，可用環境變數 CARES_DB 改。
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from type_profile import PENDING_TYPE, classification_profile, profile_from_row  # noqa: F401

DB_PATH = Path(os.environ.get("CARES_DB", "database_design/cares.db"))
ROUTE_COLUMNS = [
    "elder_id", "persona_type", "age", "age_bracket", "gender", "date", "departure_hour",
    "total_distance_km", "max_stay_minutes", "route_deviation_m", "unknown_location_count",
    "outdoor_duration_minutes", "visited_places", "scenario", "expected_label",
]


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = Path(path) if path else DB_PATH
    if not p.exists():
        raise FileNotFoundError(f"找不到資料庫 {p.resolve()}（請先跑 database_design/create_database.py 和 load_simulated_data.py）")
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _now() -> str:
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")


def _elder_uuid(conn, code: str) -> str:
    row = conn.execute("SELECT elder_id FROM elders WHERE display_code = ?", (code,)).fetchone()
    if row is None:
        raise ValueError(f"資料庫查無長者 {code}，請先在 elders 登記這位長者")
    return row[0]


# ---------------------------------------------------------------- 每日特徵 + 模擬答案
def load_daily_dataframe(path: Path | None = None) -> pd.DataFrame:
    """取代 pd.read_csv('data/elderly_routes.csv')：欄位與舊 CSV 完全相同。"""
    conn = connect(path)
    df = pd.read_sql_query(
        """
        SELECT e.display_code AS elder_id, s.persona_type, e.age, e.age_bracket, e.gender,
               f.date, f.departure_hour, f.total_distance_km, f.max_stay_minutes, f.route_deviation_m,
               f.unknown_location_count, f.outdoor_duration_minutes, f.visited_places,
               s.scenario, s.expected_label
        FROM daily_features f
        JOIN elders e ON e.elder_id = f.elder_id
        JOIN simulation_labels s ON s.elder_id = f.elder_id AND s.date = f.date
        ORDER BY e.display_code, f.date
        """, conn)
    conn.close()
    # 資料庫的 REAL 欄位會讀成小數；全是整數值的欄位轉回整數，跟舊 CSV 讀進來的樣子一致
    for c in ("departure_hour", "total_distance_km", "max_stay_minutes", "route_deviation_m",
              "outdoor_duration_minutes"):
        if df[c].notna().all() and (df[c] % 1 == 0).all():
            df[c] = df[c].astype("int64")
    return df[ROUTE_COLUMNS]


# ---------------------------------------------------------------- 改期登記、即時警示
def load_registered_reschedules(path: Path | None = None) -> dict[tuple[str, str], dict]:
    conn = connect(path)
    out = {}
    for r in conn.execute(
            "SELECT e.display_code, x.date, x.note, x.expected_place, x.expected_time_window "
            "FROM reschedule_registrations x JOIN elders e ON e.elder_id = x.elder_id"):
        out[(r[0], r[1])] = {"note": r[2] or "", "expected_place": r[3] or "", "expected_time_window": r[4] or ""}
    conn.close()
    return out


def load_realtime_alerts(path: Path | None = None) -> dict[tuple[str, str], dict]:
    """同一天多筆時保留最後一筆（跟舊 CSV 版本行為相同）。alert_time 轉回 HH:MM。"""
    conn = connect(path)
    out = {}
    for r in conn.execute(
            "SELECT e.display_code, a.date, a.alert_time, a.distance_from_home_km, a.reason "
            "FROM realtime_alerts a JOIN elders e ON e.elder_id = a.elder_id ORDER BY a.alert_time"):
        out[(r[0], r[1])] = {"alert_time": r[2][11:16], "distance_from_home_km": str(r[3]), "reason": r[4]}
    conn.close()
    return out


# ---------------------------------------------------------------- 型態登記（一主兩次，格式見 type_profile.py）
def get_type_priority(elder_id: str, path: Path | None = None) -> dict | None:
    conn = connect(path)
    row = conn.execute(
        "SELECT p.*, e.display_code FROM elder_type_profile p JOIN elders e ON e.elder_id = p.elder_id "
        "WHERE e.display_code = ?", (elder_id,)).fetchone()
    conn.close()
    if row is None:
        return None
    return {
        "elder_id": row["display_code"],
        "type_profile": profile_from_row(row),
        "is_new_type_candidate": bool(row["is_new_type_candidate"]),
        "personal_cold_start_profile": json.loads(row["personal_cold_start_profile"])
        if row["personal_cold_start_profile"] else None,
        "new_type_observation": row["new_type_observation"],
        "updated_at": row["updated_at"],
    }


def save_type_priority(elder_id: str, classification: dict, path: Path | None = None) -> None:
    """同一位長者再存一次會覆蓋（created_at 保留第一次的時間）。長者必須已在 elders 登記。"""
    conn = connect(path)
    uid = _elder_uuid(conn, elder_id)
    f = classification_profile(classification)
    now = _now()
    profile = classification.get("personal_cold_start_profile")
    conn.execute(
        """
        INSERT INTO elder_type_profile (elder_id, primary_type, primary_weight, secondary_type_1, secondary_weight_1,
            secondary_type_2, secondary_weight_2, is_new_type_candidate, personal_cold_start_profile,
            new_type_observation, llm_model, created_at, updated_at)
        VALUES (:id,:primary_type,:primary_weight,:secondary_type_1,:secondary_weight_1,:secondary_type_2,
            :secondary_weight_2,:new,:profile,:obs,:model,:now,:now)
        ON CONFLICT(elder_id) DO UPDATE SET
            primary_type=excluded.primary_type, primary_weight=excluded.primary_weight,
            secondary_type_1=excluded.secondary_type_1, secondary_weight_1=excluded.secondary_weight_1,
            secondary_type_2=excluded.secondary_type_2, secondary_weight_2=excluded.secondary_weight_2,
            is_new_type_candidate=excluded.is_new_type_candidate,
            personal_cold_start_profile=excluded.personal_cold_start_profile,
            new_type_observation=excluded.new_type_observation, llm_model=excluded.llm_model,
            updated_at=excluded.updated_at
        """,
        {"id": uid, **f, "new": 1 if classification.get("is_new_type_candidate") else 0,
         "profile": json.dumps(profile, ensure_ascii=False) if profile is not None else None,
         "obs": classification.get("new_type_observation"),
         "model": classification.get("llm_model") or "mock", "now": now})
    conn.commit()
    conn.close()


# ---------------------------------------------------------------- 疑似新型態名單
def log_new_type_candidate(elder_id: str, date: str, classification: dict, path: Path | None = None) -> None:
    if not classification.get("is_new_type_candidate"):
        return
    conn = connect(path)
    uid = _elder_uuid(conn, elder_id)
    f = classification_profile(classification)
    conn.execute(
        """INSERT INTO new_type_candidates (candidate_id, elder_id, date, primary_type, primary_weight,
            secondary_type_1, secondary_weight_1, secondary_type_2, secondary_weight_2,
            candidate_type_name, new_type_observation, is_mock)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (_uuid7(), uid, date, f["primary_type"], f["primary_weight"], f["secondary_type_1"], f["secondary_weight_1"],
         f["secondary_type_2"], f["secondary_weight_2"], classification.get("candidate_type_name") or "未命名",
         classification.get("new_type_observation", ""), 1 if classification.get("is_mock", True) else 0))
    conn.commit()
    conn.close()



def load_new_type_candidates(path: Path | None = None) -> list[dict]:
    """取得每位長者目前有效且尚未審核的新型態候選。"""
    conn = connect(path)

    try:
        rows = conn.execute(
            """
            WITH latest_candidates AS (
                SELECT
                    c.*,
                    ROW_NUMBER() OVER (
                        PARTITION BY c.elder_id
                        ORDER BY c.date DESC, c.rowid DESC
                    ) AS rn
                FROM new_type_candidates c
                WHERE c.is_mock = 0
            )
            SELECT c.*, e.display_code
            FROM latest_candidates c
            JOIN elders e
                ON e.elder_id = c.elder_id
            JOIN elder_type_profile p
                ON p.elder_id = c.elder_id
            WHERE c.rn = 1
              AND p.is_new_type_candidate = 1
              AND c.review_status = '未審'
              AND c.candidate_type_name NOT IN ('', '未命名')
            ORDER BY c.date, c.elder_id
            """
        ).fetchall()

        return [
            {
                "elder_id": r["display_code"],
                "date": r["date"],
                "type_profile": profile_from_row(r),
                "candidate_type_name": r["candidate_type_name"],
                "new_type_observation": r["new_type_observation"] or ""
            }
            for r in rows
        ]
    finally:
        conn.close()



# ---------------------------------------------------------------- 模型版本（model_registry）
def register_model(elder_id: str, train_days: int, threshold: float, n_components: int | None,
                   file_path: str, validation_accuracy: float | None = None, path: Path | None = None) -> str:
    """登記一次訓練：新增一筆並設為使用中，同一位長者先前的版本改為非使用中（舊紀錄保留）。"""
    conn = connect(path)
    try:
        uid = _elder_uuid(conn, elder_id)
        model_id = _uuid7()
        with conn:
            conn.execute("UPDATE model_registry SET is_active = 0 WHERE elder_id = ?", (uid,))
            conn.execute(
                "INSERT INTO model_registry (model_id, elder_id, trained_at, train_days, threshold, n_components, "
                "file_path, is_active, validation_accuracy) VALUES (?,?,?,?,?,?,?,1,?)",
                (model_id, uid, _now(), int(train_days), float(threshold),
                 None if n_components is None else int(n_components), str(file_path),
                 None if validation_accuracy is None else round(float(validation_accuracy), 4)))
        return model_id
    finally:
        conn.close()


# ---------------------------------------------------------------- 每日判斷結果（階段 4）
DAILY_RESULT_COLUMNS = [
    "model_result", "predicted_label", "anomaly_score", "reason", "risk_level", "notification_text",
    "consecutive_abnormal_days", "predicted_scenario", "scenario_confidence",
    "familiar_routine_suspected", "registered_reschedule", "realtime_alert_merged",
]


def _none_if_blank(v):
    """NaN、空字串 -> None（資料庫存 NULL）。"""
    if v is None or (isinstance(v, float) and v != v) or (isinstance(v, str) and v == ""):
        return None
    return v


def save_daily_results(df: pd.DataFrame, path: Path | None = None) -> int:
    """把每日判斷結果（train.py 產生的 DataFrame）寫進 daily_results，回傳寫入筆數。

    df 需有 elder_id（顯示編號）、date（ISO）與 DAILY_RESULT_COLUMNS 的欄位。
    同一位長者同一天已有紀錄時覆蓋（主鍵 elder_id + date）。每日特徵必須已在 daily_features。
    """
    conn = connect(path)
    code2id = dict(conn.execute("SELECT display_code, elder_id FROM elders"))
    rows = []
    for r in df.to_dict("records"):
        if r["elder_id"] not in code2id:
            raise ValueError(f"資料庫查無長者 {r['elder_id']}")
        v = {c: _none_if_blank(r.get(c)) for c in DAILY_RESULT_COLUMNS}
        for b in ("familiar_routine_suspected", "registered_reschedule", "realtime_alert_merged"):
            v[b] = 1 if v[b] in (True, 1, "True", "true") else 0
        v["consecutive_abnormal_days"] = int(v["consecutive_abnormal_days"] or 0)
        v["model_result"] = None if v["model_result"] is None else int(v["model_result"])
        rows.append({"elder_id": code2id[r["elder_id"]], "date": str(r["date"]), **v})
    try:
        with conn:
            conn.executemany(
                """
                INSERT INTO daily_results (elder_id, date, model_result, predicted_label, anomaly_score, reason,
                    risk_level, notification_text, consecutive_abnormal_days, predicted_scenario,
                    scenario_confidence, familiar_routine_suspected, registered_reschedule, realtime_alert_merged)
                VALUES (:elder_id,:date,:model_result,:predicted_label,:anomaly_score,:reason,:risk_level,
                    :notification_text,:consecutive_abnormal_days,:predicted_scenario,:scenario_confidence,
                    :familiar_routine_suspected,:registered_reschedule,:realtime_alert_merged)
                ON CONFLICT(elder_id, date) DO UPDATE SET
                    model_result=excluded.model_result, predicted_label=excluded.predicted_label,
                    anomaly_score=excluded.anomaly_score, reason=excluded.reason, risk_level=excluded.risk_level,
                    notification_text=excluded.notification_text,
                    consecutive_abnormal_days=excluded.consecutive_abnormal_days,
                    predicted_scenario=excluded.predicted_scenario, scenario_confidence=excluded.scenario_confidence,
                    familiar_routine_suspected=excluded.familiar_routine_suspected,
                    registered_reschedule=excluded.registered_reschedule,
                    realtime_alert_merged=excluded.realtime_alert_merged
                """, rows)
    finally:
        conn.close()
    return len(rows)


# ---------------------------------------------------------------- 即時警示寫入（階段 4）
def save_realtime_alert(elder_id: str, date: str, alert_time: str, tier: str, distance_from_home_km: float,
                        reason: str, registration_check: str | None = None,
                        trigger_point_id: str | None = None, path: Path | None = None) -> str:
    """寫入一筆即時警示，回傳 alert_id。

    tier：'觀察中' 或 '推播警示'；registration_check：無登記／一致已抑制／不一致仍通知／快速通道略過
    （觀察中不經登記確認，可為 None）；alert_time 格式 'YYYY-MM-DD HH:MM:SS'。
    """
    conn = connect(path)
    try:
        uid = _elder_uuid(conn, elder_id)
        alert_id = _uuid7()
        with conn:
            conn.execute(
                "INSERT INTO realtime_alerts (alert_id, elder_id, trigger_point_id, date, alert_time, tier, "
                "distance_from_home_km, reason, registration_check) VALUES (?,?,?,?,?,?,?,?,?)",
                (alert_id, uid, trigger_point_id, date, alert_time, tier, float(distance_from_home_km), reason,
                 registration_check))
    finally:
        conn.close()
    return alert_id


def _uuid7() -> str:
    """UUID v7；沿用 database_design/family_db.py 的實作。"""
    here = str(Path(__file__).resolve().parents[1] / "database_design")
    if here not in sys.path:
        sys.path.insert(0, here)
    from family_db import uuid7
    return uuid7()
