"""
示範：家屬登記改期（見common.suppress_risk_for_registered_reschedule()）能
補上單靠統計代理指標（suppress_risk_for_familiar_routine()）覆蓋不到的情況。

背景（2026-09-04討論）：主管原本的意思是「只要確定是改期，就完全不要用
通知打擾家屬」。單靠分類器信心度猜的統計代理指標，只覆蓋得到「停留過久／
行走距離突然增加」這兩種情境，且只降一級、不是完全不通知；如果改期後的
行為被分類器判成「路線偏移」（例如換了間分院），或本來就已經被降過一級、
但主管期待的是「完全不通知」而不是「降一級」，這兩種情況都沒有真正回答
主管的問題。前3個案例示範「家屬登記」補上的這兩個缺口，也示範安全硬規則
跟連續異常升級規則不會被登記蓋掉。

第4個案例是2026-09-10補上的「登記內容一致性比對」（見
common.check_reschedule_consistency()）：只判斷「今天有沒有登記」還不夠
嚴謹——如果家屬登記的內容（預期地點／預期時間）跟長者當天實際行為對不
起來，代表登記可能有誤（記錯日期、搞混行程等），這時不應該還是完全抑制
通知。這個案例展示登記內容跟實際行為對不起來時，系統改成只降一級、
仍然通知，而不是照舊完全消音。

執行方式（需先跑過model/train.py，且data/registered_reschedules.csv存在）：
    python model/demo_registered_reschedule.py
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import load_registered_reschedules  # noqa: E402

RESULT_PATH = Path("data/results/training_results_v2.csv")
REGISTERED_PATH = Path("data/registered_reschedules.csv")

# 對照案例：(elder_id, date, 這個案例想說明什麼)
DEMO_CASES = [
    (
        "E001",
        "2026-10-03",
        "統計代理指標覆蓋不到的情境（路線偏移）——單靠猜的做法會維持原風險等級、"
        "繼續通知；家屬登記後才能真正做到「完全不通知」。",
    ),
    (
        "E001",
        "2026-10-20",
        "統計代理指標本來就有猜到、但只降一級（中風險→仍是中風險或再降一級）；"
        "家屬登記後直接視為正常、完全不通知，比「降一級」更貼近主管的意思。",
    ),
    (
        "E004",
        "2026-09-22",
        "就算有登記，安全考量還是優先——這天連續異常已達3天，登記不能蓋掉"
        "「持續發生」這個訊號，維持高風險通知，證明登記不是無條件的免死金牌。",
    ),
    (
        "E001",
        "2026-10-26",
        "登記內容一致性比對（2026-09-10新增）——家屬有登記，但登記的預期地點"
        "（診所）／預期時間（12~18點）跟當天實際行為（去市場、9點多就出門）"
        "對不起來，代表登記可能有誤。系統不會照舊完全抑制，改成只降一級、"
        "仍然通知家屬確認，避免登記內容錯誤時被完全消音。",
    ),
]


def main() -> None:
    if not RESULT_PATH.exists():
        raise FileNotFoundError(f"找不到{RESULT_PATH}（請先跑 python model/train.py）")

    registered = load_registered_reschedules()
    print(f"家屬登記的改期紀錄，共{len(registered)}筆：")
    if REGISTERED_PATH.exists():
        print(pd.read_csv(REGISTERED_PATH).to_string(index=False))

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
        print(f"是否為家屬登記的改期：{bool(row['registered_reschedule'])}")

        notification_text = row["notification_text"]
        if pd.isna(notification_text) or notification_text == "":
            print("通知文字：（沒有產生通知，家屬不會被打擾）")
        else:
            print(f"通知文字：{notification_text}")

    print(
        "\n提醒：這4個案例都是從data/results/training_results_v2.csv裡真實跑出來的"
        "結果（不是手寫的示範文字），如果重新跑過model/train.py、資料有變動，"
        "上面的日期案例可能對不上、需要重新挑選。"
    )


if __name__ == "__main__":
    main()
