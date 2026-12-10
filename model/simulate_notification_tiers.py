"""
模擬「通知分級」上線後，通知次數會怎麼變化。

用 data/results/validation_results.csv（誠實驗證，模型完全沒看過的24天測試期，
5位長者共120筆）模擬：舊制是「只要判定異常就發一則通知」；新制是「高風險
立即通知，中低風險先累積，改成每天一則摘要」，比較兩種做法的通知次數差異。

執行方式（在專案根目錄，需先跑過 model/train.py 產生 validation_results.csv）：
    python model/simulate_notification_tiers.py
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import should_notify_immediately  # noqa: E402

DATA_PATH = Path("data/results/validation_results.csv")


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"找不到{DATA_PATH}（請先跑 python model/train.py）")

    dataframe = pd.read_csv(DATA_PATH)
    abnormal = dataframe[dataframe["predicted_label"] == "abnormal"].copy()

    print(f"驗證期總天數：{len(dataframe)}筆（5位長者 x 24天）")
    print(f"被判定異常的筆數：{len(abnormal)}")
    print("\n風險等級分布：")
    print(abnormal["risk_level"].value_counts().to_string())

    # 舊制：每一筆異常都是一則通知
    old_notification_count = len(abnormal)

    # 新制：高風險逐筆通知；中低風險累積成摘要
    immediate_mask = abnormal["risk_level"].apply(should_notify_immediately)
    immediate_rows = abnormal[immediate_mask]
    digest_rows = abnormal[~immediate_mask].copy()

    new_immediate_count = len(immediate_rows)

    # 先試「每天一則摘要」——但這份資料本來就是一天只算一次異常判斷，
    # 一天最多只有1筆，所以按天分組不會有任何實際壓縮效果（見下方印出的說明）
    digest_daily_count = digest_rows.groupby(["elder_id", "date"]).ngroups

    # 改成「每週一則摘要」才會看到真正的壓縮效果：把中低風險的異常，
    # 依長者+週次分組，同一週不管有幾筆中低風險，只發一則摘要
    digest_rows["date"] = pd.to_datetime(digest_rows["date"])
    digest_rows["week"] = digest_rows["date"].dt.isocalendar().week
    digest_weekly_count = digest_rows.groupby(["elder_id", "week"]).ngroups

    new_total_count_daily = new_immediate_count + digest_daily_count
    new_total_count_weekly = new_immediate_count + digest_weekly_count

    print("\n" + "=" * 60)
    print("通知次數比較")
    print("=" * 60)
    print(f"舊制（每次異常都通知）：{old_notification_count} 則")
    print(
        f"新制（每日摘要）：高風險 {new_immediate_count} 則 + 中低風險每日摘要 {digest_daily_count} 則"
        f" = {new_total_count_daily} 則（減少{1 - new_total_count_daily / old_notification_count:.1%}）"
    )
    print(
        f"新制（每週摘要）：高風險 {new_immediate_count} 則 + 中低風險每週摘要 {digest_weekly_count} 則"
        f" = {new_total_count_weekly} 則（減少{1 - new_total_count_weekly / old_notification_count:.1%}）"
    )
    print(
        "\n⚠️ 每日摘要幾乎沒有壓縮效果，因為這份資料本來就是一天只跑一次異常判斷，"
        "一天最多1筆中低風險事件，按天分組等於沒分組。真正要減少通知量，"
        "要拉長到「每週摘要」，同一週不管有幾筆中低風險，合併成一則才有意義。"
    )

    print("\n各長者細節（新制採每週摘要）：")
    for elder_id, group in abnormal.groupby("elder_id"):
        user_immediate = int(group["risk_level"].apply(should_notify_immediately).sum())
        user_digest = group[~group["risk_level"].apply(should_notify_immediately)].copy()
        user_digest["date"] = pd.to_datetime(user_digest["date"])
        user_digest_weeks = user_digest["date"].dt.isocalendar().week.nunique()
        print(
            f"  {elder_id}：舊制{len(group)}則 → 新制{user_immediate + user_digest_weeks}則"
            f"（高風險{user_immediate}則立即通知 + {user_digest_weeks}週摘要）"
        )


if __name__ == "__main__":
    main()
