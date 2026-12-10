"""
示範：即時位置判斷的推播警示，跟晚上批次判斷產生的通知，怎麼合併/接續
（見common.merge_notification_with_realtime_alert()）。

背景（2026-09-14討論）：即時位置判斷（demo_realtime_location_check.py）
跟批次判斷是兩套獨立系統，各自運作在不同時間點——即時判斷在長者行程
進行中就可能觸發推播，批次判斷要等一整天資料彙總完才跑。這造成一個
實際問題：同一件事，家屬可能會先收到即時警示，晚上又收到一次批次判斷
產生的通知，兩次都各自合理，但對家屬來說就是同一件事被通知了兩次，
容易造成不必要的重複打擾。

這支腳本挑2個從`training_results_v2.csv`真實跑出來的案例，示範批次
產生通知文字的最後一步，怎麼查詢當天是否已有即時警示紀錄
（`data/realtime_alerts.csv`），並據此調整通知文字：

1. 批次這邊還是判斷異常、原本就會發通知——通知文字前面加註「接續稍早
   即時通知」的脈絡，不是當成新的一件事重講一次。
2. 批次這邊判斷是正常（稍早的即時警示看起來是誤報）——不會維持沉默，
   而是補發一則簡短的「後續澄清」訊息，把稍早的警示解釋清楚。

⚠️ 誠實揭露：`data/realtime_alerts.csv`目前是手動整理的2筆示範資料，
不是即時位置判斷自動寫入的——即時位置判斷（demo_realtime_location_
check.py）目前只是概念驗證，觸發tier="alert"時沒有真的把事件寫進任何
檔案或資料庫，這是正式上線前需要補上的串接。

執行方式（需先跑過model/train.py，且data/realtime_alerts.csv存在）：
    python model/demo_realtime_alert_followup.py
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import load_realtime_alerts  # noqa: E402

RESULT_PATH = Path("data/results/training_results_v2.csv")
REALTIME_ALERTS_PATH = Path("data/realtime_alerts.csv")

# 對照案例：(elder_id, date, 這個案例想說明什麼)
DEMO_CASES = [
    (
        "E001",
        "2026-10-15",
        "稍早即時位置判斷因為距離特別遠快速通道觸發過推播警示；晚上批次判斷"
        "也確認這天是「前往陌生地點」的高風險異常——兩邊結論一致，但通知"
        "文字改成「接續稍早的即時通知」，讓家屬知道這是同一件事的後續完整"
        "分析，不是又發生了一件新的事。",
    ),
    (
        "E001",
        "2026-10-10",
        "稍早即時位置判斷因為在不熟悉地點停留超過40分鐘觸發過推播警示；晚上"
        "批次判斷用一整天的彙總數字重新分析後，結論是正常——如果不做任何"
        "處理，家屬會收到警示後就沒有下文；這裡改成補發一則簡短的後續澄清"
        "訊息，把「虛驚一場」講清楚。",
    ),
]


def main() -> None:
    if not RESULT_PATH.exists():
        raise FileNotFoundError(f"找不到{RESULT_PATH}（請先跑 python model/train.py）")

    alerts = load_realtime_alerts()
    print(f"即時位置判斷的推播警示紀錄，共{len(alerts)}筆：")
    if REALTIME_ALERTS_PATH.exists():
        print(pd.read_csv(REALTIME_ALERTS_PATH).to_string(index=False))

    dataframe = pd.read_csv(RESULT_PATH)

    for elder_id, date, explanation in DEMO_CASES:
        matches = dataframe[(dataframe["elder_id"] == elder_id) & (dataframe["date"] == date)]

        if matches.empty:
            print(f"\n（找不到 {elder_id} {date} 這筆資料，可能是合成資料重新產生過、日期對不上了）")
            continue

        row = matches.iloc[0]

        print("\n" + "=" * 78)
        print(f"長者：{elder_id}　日期：{date}　真實情境：{row['scenario']}")
        print("=" * 78)
        print(f"說明：{explanation}")
        print(f"最終風險等級：{row['risk_level']}")
        print(f"是否合併了即時警示：{bool(row['realtime_alert_merged'])}")

        notification_text = row["notification_text"]
        if pd.isna(notification_text) or notification_text == "":
            print("通知文字：（沒有產生通知，家屬不會被打擾）")
        else:
            print(f"通知文字：{notification_text}")

    print(
        "\n提醒：這2個案例都是從data/results/training_results_v2.csv裡真實跑出來的"
        "結果（不是手寫的示範文字），如果重新跑過model/train.py、資料有變動，"
        "上面的日期案例可能對不上、需要重新挑選。"
    )


if __name__ == "__main__":
    main()
