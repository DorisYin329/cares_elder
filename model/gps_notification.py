import argparse
import json
import sqlite3

from pathlib import Path
from datetime import date, datetime, timezone, timedelta

import pandas as pd

from gps_daily_analysis import analyze_daily

from gps_route_learner import ROUTE_FEATURE_VERSION

from notify_db import (
    write_batch_notifications,
    write_realtime_notifications
)


TZ = timezone(timedelta(hours=8))


def notify_daily(
    db_path,
    results,
    apply=False
):

    path = Path(db_path).resolve(strict=True)

    conn = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    rows = []
    skipped = []

    try:

        for item in results:

            elder_code = item["elder_code"]
            day = item["date"]

            reason = None

            if date.fromisoformat(day) >= datetime.now(TZ).date():

                reason = "分析日期尚未結束"

            elif item["analysis_status"] != "completed":

                reason = "尚未完成正式模型分析"

            elif not item.get("model_eligible"):

                reason = "模型分析尚未通過"

            elif item.get("feature_version") != ROUTE_FEATURE_VERSION:

                reason = "特徵版本不一致"

            if reason:

                skipped.append({
                    "elder_code": elder_code,
                    "date": day,
                    "reason": reason
                })

                continue

            stored = conn.execute("""
                SELECT
                    r.*,
                    f.feature_version
                FROM daily_results AS r

                JOIN elders AS e
                    ON e.elder_id = r.elder_id

                JOIN daily_features AS f
                    ON f.elder_id = r.elder_id
                    AND f.date = r.date

                WHERE e.display_code = ?
                  AND e.status = '使用中'
                  AND r.date = ?
                  AND r.analysis_status = 'completed'
                  AND f.feature_version = ?
            """, (
                elder_code,
                day,
                ROUTE_FEATURE_VERSION
            )).fetchone()

            if stored is None:

                skipped.append({
                    "elder_code": elder_code,
                    "date": day,
                    "reason": "尚無已儲存的正式分析結果"
                })

                continue

            model = item.get("model_output") or {}

            compare_fields = (
                "predicted_label",
                "risk_level",
                "notification_text",
                "registered_reschedule",
                "realtime_alert_merged"
            )

            if (
                stored["analysis_path"] != item["analysis_path"]
                or any(
                    stored[key] != model.get(key)
                    for key in compare_fields
                )
            ):

                skipped.append({
                    "elder_code": elder_code,
                    "date": day,
                    "reason": "本次分析與已儲存結果不一致"
                })

                continue

            row = dict(stored)

            row["elder_id"] = elder_code

            # 保留原本家屬登記抑制所需欄位
            row["suppressed_risk_level"] = model.get(
                "suppressed_risk_level"
            )

            row["suppressed_notification_text"] = model.get(
                "suppressed_notification_text"
            )

            if (
                row["registered_reschedule"]
                and row["risk_level"] == "正常"
                and row["predicted_label"] == "abnormal"
                and not row["suppressed_risk_level"]
            ):

                skipped.append({
                    "elder_code": elder_code,
                    "date": day,
                    "reason": "缺少登記抑制通知資訊"
                })

                continue

            rows.append(row)

    finally:
        conn.close()

    output = {
        "mode": "apply" if apply else "preview",
        "eligible_count": len(rows),
        "skipped_count": len(skipped),
        "skipped": skipped,
        "notification_stats": None
    }

    if not apply or not rows:

        return output

    dataframe = pd.DataFrame(rows)

    output["notification_stats"] = (
        write_batch_notifications(
            dataframe,
            path=path,
            replace=False,
            include_realtime=False
        )
    )

    return output


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--db", required=True)
    parser.add_argument("--date")

    parser.add_argument(
        "--realtime-only",
        action="store_true"
    )

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    path = Path(args.db).resolve(strict=True)

    if args.realtime_only:

        if args.date:
            parser.error(
                "--realtime-only 不需指定日期"
            )

        if args.apply:

            result = write_realtime_notifications(
                path=path
            )

        else:

            result = {
                "mode": "preview",
                "written": False,
                "message": "即時通知尚未執行"
            }

    else:

        if not args.date:
            parser.error("批次分析必須指定日期")

        results = analyze_daily(
            path,
            args.date,
            experimental=False
        )

        result = notify_daily(
            path,
            results,
            apply=args.apply
        )

    print(json.dumps(
        result,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()