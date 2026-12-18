import argparse
import json

from pathlib import Path
from datetime import date, datetime, timezone, timedelta

from gps_daily_pipeline import run
from gps_daily_observation_writer import save_observations
from gps_daily_writer import save_daily_features
from gps_daily_analysis import analyze_daily
from gps_result_writer import save_analysis_results
from gps_notification import notify_daily

TZ = timezone(timedelta(hours=8))


def run_daily_batch(db_path, target_date, apply=False):

    path = Path(db_path).resolve(strict=True)

    target = date.fromisoformat(target_date)

    if target >= datetime.now(TZ).date():
        raise ValueError("每日批次分析只能執行已結束的日期")

    # 1. GPS 特徵轉換
    daily_items = run(
        path, target_date, [], [], False
    )

    # 2. 寫入每日觀測資料
    observations = save_observations(
        path, daily_items, apply=apply
    )

    # 3. 寫入正式每日特徵
    official_features = save_daily_features(
        path, daily_items, apply=apply
    )

    # 4. AI 模型分析
    analysis = analyze_daily(
        path,
        target_date,
        experimental=False,
        daily_items=daily_items
    )

    # 5. 寫入每日分析結果
    analysis_results = save_analysis_results(
        path,
        analysis,
        apply=apply
    )

    # 6. 只有通過結果寫入檢查的資料才能進入通知
    allowed_status = (
        {"saved", "already_exists"}
        if apply
        else {"preview", "already_exists"}
    )

    eligible_keys = {
        (item["elder_code"], item["date"])
        for item in analysis_results
        if item["status"] in allowed_status
    }

    notification_items = [
        item for item in analysis
        if (
            item["elder_code"],
            item["date"]
        ) in eligible_keys
    ]

    notifications = notify_daily(
        path,
        notification_items,
        apply=apply
    )

    return {
        "date": target_date,
        "apply": apply,
        "processed_elders": len(daily_items),
        "observations": observations,
        "official_features": official_features,
        "analysis": analysis,
        "analysis_results": analysis_results,
        "notifications": notifications
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--db", required=True)
    parser.add_argument("--date", required=True)

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    result = run_daily_batch(
        args.db,
        args.date,
        args.apply
    )

    print(json.dumps(
        result,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()