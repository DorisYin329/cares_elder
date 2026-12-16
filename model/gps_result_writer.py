import argparse
import json
import math
import sqlite3

from pathlib import Path
from datetime import date, datetime, timezone, timedelta

from gps_daily_analysis import analyze_daily
from gps_route_learner import ROUTE_FEATURE_VERSION


TZ = timezone(timedelta(hours=8))


def save_analysis_results(
    db_path,
    results,
    apply=False
):

    path = Path(db_path).resolve(strict=True)

    mode = "rw" if apply else "ro"

    conn = sqlite3.connect(
        path.as_uri() + f"?mode={mode}",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    outputs = []

    try:

        conn.execute("PRAGMA foreign_keys = ON")

        if apply:
            conn.execute("BEGIN IMMEDIATE")

        for item in results:

            elder_code = item["elder_code"]
            day = item["date"]

            output = {
                "elder_code": elder_code,
                "date": day,
                "analysis_status": item["analysis_status"],
                "written": False,
                "status": "skipped",
                "reasons": []
            }

            outputs.append(output)

            # 不寫入尚未結束的日期
            if date.fromisoformat(day) >= datetime.now(TZ).date():

                output["reasons"].append(
                    "分析日期尚未結束"
                )

                continue

            # 只寫入已完成的正式分析
            if (
                item["analysis_status"] != "completed"
                or not item.get("model_eligible")
            ):

                output["reasons"].append(
                    "尚未完成正式模型分析"
                )

                continue

            if item.get("feature_version") != ROUTE_FEATURE_VERSION:

                output["reasons"].append(
                    "特徵版本不一致"
                )

                continue

            elder = conn.execute("""
                SELECT elder_id
                FROM elders
                WHERE display_code = ?
                  AND status = '使用中'
            """, (elder_code,)).fetchone()

            if elder is None:

                output["reasons"].append(
                    "找不到使用中的長者"
                )

                continue

            elder_id = elder["elder_id"]

            # 確認每日特徵已存在
            features = conn.execute("""
                SELECT *
                FROM daily_features
                WHERE elder_id = ?
                  AND date = ?
            """, (elder_id, day)).fetchone()

            if features is None:

                output["reasons"].append(
                    "尚未寫入每日特徵"
                )

                continue

            if features["feature_version"] != ROUTE_FEATURE_VERSION:

                output["reasons"].append(
                    "DB 特徵版本不一致"
                )

                continue

            # 確認分析使用的特徵與 DB 一致
            matched = True

            for key, value in item["features"].items():

                stored = features[key]

                if (
                    stored is None
                    or value is None
                    or not math.isclose(
                        float(stored),
                        float(value),
                        rel_tol=1e-9,
                        abs_tol=1e-9
                    )
                ):

                    matched = False
                    break

            if not matched:

                output["reasons"].append(
                    "分析特徵與 DB 紀錄不一致"
                )

                continue

            # 不覆蓋既有分析
            existing = conn.execute("""
                SELECT 1
                FROM daily_results
                WHERE elder_id = ?
                  AND date = ?
            """, (elder_id, day)).fetchone()

            if existing is not None:

                output["status"] = "already_exists"

                continue

            model = item.get("model_output") or {}

            label = item.get("predicted_label")
            risk = item.get("risk_level")
            analysis_path = item.get("analysis_path")

            if label not in ("normal", "abnormal"):

                output["reasons"].append(
                    "模型預測標籤無效"
                )

                continue

            if not risk:

                output["reasons"].append(
                    "缺少風險等級"
                )

                continue

            if analysis_path not in (
                "personal_gmm",
                "cold_start_type_priority"
            ):

                output["reasons"].append(
                    "分析方法無效"
                )

                continue

            if not apply:

                output["status"] = "preview"

                continue

            conn.execute("""
                INSERT INTO daily_results (
                    elder_id,
                    date,
                    model_result,
                    predicted_label,
                    anomaly_score,
                    reason,
                    risk_level,
                    notification_text,
                    consecutive_abnormal_days,
                    predicted_scenario,
                    scenario_confidence,
                    familiar_routine_suspected,
                    registered_reschedule,
                    realtime_alert_merged,
                    analysis_status,
                    analysis_path
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?
                )
            """, (
                elder_id,
                day,
                model.get("model_result"),
                label,
                model.get("anomaly_score"),
                model.get("reason"),
                risk,
                model.get("notification_text"),
                int(
                    model.get(
                        "consecutive_abnormal_days"
                    ) or 0
                ),
                model.get("predicted_scenario"),
                model.get("scenario_confidence"),
                int(bool(
                    model.get("familiar_routine_suspected")
                )),
                int(bool(
                    model.get("registered_reschedule")
                )),
                int(bool(
                    model.get("realtime_alert_merged")
                )),
                "completed",
                analysis_path
            ))

            output["status"] = "saved"
            output["written"] = True

        if apply:
            conn.commit()

    except Exception:

        if apply:
            conn.rollback()

        raise

    finally:
        conn.close()

    return outputs


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--db", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    results = analyze_daily(
        args.db,
        args.date,
        experimental=False
    )

    outputs = save_analysis_results(
        args.db,
        results,
        apply=args.apply
    )

    print(json.dumps(
        outputs,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()