"""
示範：通知分級上線後，家屬實際上會收到哪些通知（逐日即時通知 + 每週摘要）。

model/simulate_notification_tiers.py 只算「通知次數變化」這個數字；
這支腳本補上「文字實際上長什麼樣子」——把 data/results/validation_results.csv
（誠實驗證期，5位長者共24天）依「通知分級」規則重播一次，照時間序印出
家屬會收到的每一則通知：
    - 高風險：當天就收到一則逐日通知（沿用原本的 build_notification_text）
    - 中/低風險：先累積，等到週末才收到一則「本週摘要」（新的
      build_digest_notification_text，只列每天最主要的原因標籤，不重複
      講完整數字）

執行方式（在專案根目錄，需先跑過 model/train.py 產生 validation_results.csv）：
    python model/demo_notification_digest.py
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    build_digest_notification_text,
    should_notify_immediately,
)

DATA_PATH = Path("data/results/validation_results.csv")


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"找不到{DATA_PATH}（請先跑 python model/train.py）")

    dataframe = pd.read_csv(DATA_PATH)
    abnormal = dataframe[dataframe["predicted_label"] == "abnormal"].copy()
    abnormal["parsed_date"] = pd.to_datetime(abnormal["date"])
    abnormal["week"] = abnormal["parsed_date"].dt.isocalendar().week

    total_old = 0
    total_new = 0

    for elder_id, group in abnormal.groupby("elder_id"):
        group = group.sort_values("parsed_date")

        print("\n" + "=" * 70)
        print(f"長者：{elder_id}　驗證期共{len(group)}筆異常判定")
        print("=" * 70)

        immediate_mask = group["risk_level"].apply(should_notify_immediately)
        immediate_rows = group[immediate_mask]
        digest_rows = group[~immediate_mask]

        total_old += len(group)
        total_new += len(immediate_rows) + digest_rows["week"].nunique()

        # 按時間序把「逐日高風險通知」跟「每週摘要」交錯印出，
        # 才是家屬實際收到通知的順序，不是先列完一種再列另一種
        timeline = []

        for _, row in immediate_rows.iterrows():
            timeline.append((row["parsed_date"], "即時通知", row["notification_text"]))

        for week, week_group in digest_rows.groupby("week"):
            week_events = [
                {"date": row["date"], "reason": row["reason"]}
                for _, row in week_group.iterrows()
            ]
            digest_text = build_digest_notification_text(elder_id, week_events)
            # 摘要的「發送時間」算在這週最後一天
            timeline.append((week_group["parsed_date"].max(), "週摘要", digest_text))

        timeline.sort(key=lambda item: item[0])

        for _, kind, text in timeline:
            print(f"\n【{kind}】{text}")

        print(
            f"\n→ {elder_id} 舊制{len(group)}則，新制"
            f"{len(immediate_rows) + digest_rows['week'].nunique()}則"
            f"（即時{len(immediate_rows)}則 + 週摘要{digest_rows['week'].nunique()}則）"
        )

    print("\n" + "=" * 70)
    print(
        f"全部5位長者合計：舊制{total_old}則 → 新制{total_new}則"
        f"（減少{1 - total_new / total_old:.1%}）"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()
