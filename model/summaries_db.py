"""把每日狀況摘要寫入資料庫（daily_summaries、llm_call_log）。

預設只用 llm_daily_summary 裡的樣板式替代文字（mock），不呼叫任何外部 LLM，
也不需要金鑰；摘要開頭會標明「mock摘要，非真實LLM生成」，llm_call_log 的
is_mock 記為 1。要改用真正的 LLM，執行時加 --use-llm（需自行設定金鑰，
金鑰不放在本倉庫）。

用法（在專案根目錄）：
    python model/summaries_db.py                 # 讀 data/results/training_results_v2.csv，寫入全部日期
    python model/summaries_db.py --replace       # 已有摘要的日期也覆蓋
    python model/summaries_db.py --use-llm       # 改用真正的 LLM（會產生費用）
"""

import argparse
import sys
from pathlib import Path

import joblib
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from common import haversine_km  # noqa: E402
from db_access import _elder_uuid, _now, _uuid7, connect, load_realtime_alerts, load_registered_reschedules  # noqa: E402
from llm_daily_summary import (  # noqa: E402
    FALLBACK_MODEL_NAME, MOCK_MODEL_NAME, PROMPT_VERSION, build_day_context, generate_daily_summary,
)

RESULTS_PATH = Path("data/results/training_results_v2.csv")
CLASSIFIER_PATH = Path("models/anomaly_classifier.pkl")
PERSONAL_MODEL_DIR = Path("models")
LLM_MODEL_NAME = "gpt-4o-mini"
FEATURE_NAME = "每日狀況摘要"


def _fetch_extras(conn, elder_uuid: str, code: str, date: str, registered: dict) -> dict:
    """從資料庫收集摘要需要的補充資訊；查不到的一律是 unknown／None，不會被當成正常或成功。"""
    extra = {"registered_info": registered.get((code, date)), "analysis_completed": True}

    # 通知狀態：只看「即時」通知（對應即時警示）。沒有送達證據，所以最多是 sent（已發送＝系統已送出）
    statuses = [r[0] for r in conn.execute("SELECT status FROM notifications WHERE elder_id=? AND date=? AND source='即時'", (elder_uuid, date))]
    if not statuses:
        extra["notification_status"] = "none"
    elif "已發送" in statuses:
        extra["notification_status"] = "sent"
    elif "發送失敗" in statuses:
        extra["notification_status"] = "failed"
    else:
        extra["notification_status"] = "suppressed"
    corr = conn.execute("SELECT count(*) FROM notifications WHERE elder_id=? AND date=? AND correction_of IS NOT NULL", (elder_uuid, date)).fetchone()[0]
    extra["correction_status"] = "issued" if corr else "none"

    alert = conn.execute("SELECT tier, registration_check FROM realtime_alerts WHERE elder_id=? AND date=? ORDER BY alert_time DESC LIMIT 1", (elder_uuid, date)).fetchone()
    if alert:
        extra["realtime_alert_detail"] = {"tier": alert[0], "registration_check": alert[1]}

    # 資料品質：沒有 GPS 紀錄（例如歷史模擬資料）→ unknown，不可當成完整
    pts = conn.execute("SELECT lat, lng FROM gps_points WHERE elder_id=? AND substr(recorded_at,1,10)=? ORDER BY recorded_at", (elder_uuid, date)).fetchall()
    if not pts:
        extra["data_quality_status"] = "unknown"
    else:
        # 以「當天第一個定位點（出門前在家）」當參考，最後一點沒回到附近＝尚未回家或訊號中斷。
        # 不用 elders.home_lat/lng：目前該欄位與模擬 GPS 使用的示範座標不一致（見 docs/每日摘要優化報告）。
        if len(pts) < 6:
            extra["data_quality_status"] = "insufficient"
        elif haversine_km(pts[-1][0], pts[-1][1], pts[0][0], pts[0][1]) > 0.3:
            extra["data_quality_status"] = "interrupted"
        else:
            extra["data_quality_status"] = "complete"
    return extra


def write_daily_summaries(df: pd.DataFrame, use_llm: bool = False, replace: bool = False,
                          path: Path | None = None, chat=None) -> dict:
    """依每日判斷結果產生摘要並寫入 daily_summaries；每次 LLM 嘗試另寫一筆 llm_call_log。

    摘要的外鍵指向 daily_results，所以要先有 daily_results（train.py 會寫）。
    daily_summaries.llm_model 記錄來源：gpt-4o-mini（真 LLM 且通過驗證）／rule-fallback（正式規則式備援）／
    mock-template（開發用，沒呼叫 API）。llm_call_log：status 成功／格式錯誤（含驗證失敗）／呼叫失敗，
    rule_violation 放驗證失敗原因；is_mock 只有真的沒呼叫 API 才為 1。
    單筆摘要失敗只會記錄並略過（回傳 失敗 計數），不影響其他筆，也不影響判斷與通知。
    chat：測試用，可注入假的 LLM 呼叫函式。
    回傳 {"寫入": n, "略過_已有摘要": n, "略過_無判斷結果": n, "LLM": n, "Fallback": n, "Mock": n, "失敗": n}。
    """
    classifier = joblib.load(CLASSIFIER_PATH) if CLASSIFIER_PATH.exists() else None
    realtime_alerts = load_realtime_alerts(path)
    registered = load_registered_reschedules(path)
    stats_cache: dict[str, dict | None] = {}
    counts = {"寫入": 0, "略過_已有摘要": 0, "略過_無判斷結果": 0, "LLM": 0, "Fallback": 0, "Mock": 0, "失敗": 0}

    conn = connect(path)
    try:
        for _, row in df.iterrows():
            code, date = str(row["elder_id"]), str(row["date"])
            elder_uuid = _elder_uuid(conn, code)

            if conn.execute("SELECT 1 FROM daily_results WHERE elder_id=? AND date=?", (elder_uuid, date)).fetchone() is None:
                counts["略過_無判斷結果"] += 1
                continue
            if conn.execute("SELECT 1 FROM daily_summaries WHERE elder_id=? AND date=?", (elder_uuid, date)).fetchone() and not replace:
                counts["略過_已有摘要"] += 1
                continue

            try:
                if code not in stats_cache:   # 每位長者用自己的個人基準；沒有個人模型就不做「與平常比較」
                    model_path = PERSONAL_MODEL_DIR / f"{code}_model.pkl"
                    stats_cache[code] = joblib.load(model_path)["normal_stats"] if model_path.exists() else None
                extra = _fetch_extras(conn, elder_uuid, code, date, registered)
                context = build_day_context(row, stats_cache[code], classifier, realtime_alerts, extra)
                result = generate_daily_summary(context, use_llm=use_llm, chat=chat)
            except Exception as error:  # noqa: BLE001 - 摘要失敗不可影響其他流程
                import traceback
                print(f"⚠️ {code} {date} 摘要產生失敗（已略過，資料庫維持原樣）：{type(error).__name__}: {str(error)[:200]}")
                if counts["失敗"] == 0:   # 只印第一筆的完整追蹤，避免洗版
                    traceback.print_exc(limit=4)
                counts["失敗"] += 1
                continue

            now = _now()
            with conn:
                conn.execute(
                    "INSERT OR REPLACE INTO daily_summaries (elder_id, date, summary_text, llm_model, generated_at) VALUES (?,?,?,?,?)",
                    (elder_uuid, date, result["summary"], result["model_name"], now))
                is_mock = 1 if result["source"] == "mock" else 0
                attempts = result["attempts"] or [{"status": "成功", "violations": [], "input_tokens": None, "output_tokens": None}]
                for a in attempts:
                    conn.execute(
                        "INSERT INTO llm_call_log (call_id, called_at, feature, elder_id, model, is_mock, input_tokens, output_tokens, status, rule_violation) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (_uuid7(), now, FEATURE_NAME, elder_uuid, LLM_MODEL_NAME if not is_mock else MOCK_MODEL_NAME, is_mock,
                         a["input_tokens"], a["output_tokens"], a["status"], "；".join(a["violations"])[:500] or None))
            counts["寫入"] += 1
            counts[{"llm": "LLM", "fallback": "Fallback", "mock": "Mock"}[result["source"]]] += 1
    finally:
        conn.close()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="把每日狀況摘要寫入資料庫")
    parser.add_argument("--results", default=str(RESULTS_PATH), help="每日判斷結果 CSV")
    parser.add_argument("--use-llm", action="store_true", help="改用真正的 LLM（預設只用 mock 樣板）")
    parser.add_argument("--replace", action="store_true", help="已有摘要的日期也覆蓋")
    args = parser.parse_args()

    df = pd.read_csv(args.results)
    stats = write_daily_summaries(df, use_llm=args.use_llm, replace=args.replace)
    print(f"每日摘要：{stats}")


if __name__ == "__main__":
    main()
