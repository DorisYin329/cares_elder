"""
每天冷啟動依序比對範圍——真的從DB讀資料的版本（2026-09-17新增）。

背景：`demo_intake_priority_range_check.py`原本的寫法是「同一次執行裡，
剛呼叫`_mock_classify()`分類完，馬上拿記憶體裡的`type_priority`去跑
`check_against_type_priority_ranges()`」——這只能證明比對邏輯本身合不
合理，沒辦法證明「登記當天存的資料，之後真的能被另一次獨立執行拿出來
用」，因為兩件事根本沒有真的分開過。

這支檔案刻意不呼叫`intake_interview.py`裡任何LLM／mock分類函式，**只**
用`cold_start_type_db.get_type_priority()`從DB讀資料——這樣才能證明
「登記那天存進去的東西，換一支完全獨立的程式、完全不知道當初怎麼分類的，
也能讀出來正確使用」，而不是假裝分開、其實還是同一個Python變數在傳。

⚠️ 執行順序有依賴：這支檔案假設`intake_interview.py`已經先執行過至少
一次（會把E003／E006／E002這3個demo elder_id的分類結果存進
`data/elder_type_profile.db`）。如果還沒跑過，這裡查到的會是None，會
印出「查無資料」，不會是程式錯誤。

⚠️ 2026-09-23更新：elder_id改用真實E系列（跟`elderly_routes.csv`裡累積
GPS資料的長者是同一批人，見`intake_interview.py`的DEMO_INTERVIEWS說明），
不再是跟`elderly_routes.csv`完全對不上的D001~D003假id。

執行方式（注意順序）：
    python model/intake_interview.py           # 先產生並存入DB
    python model/daily_cold_start_check.py      # 再從DB讀出來比對
"""

import json

from cold_start_type_db import get_type_priority
from common import check_against_type_priority_ranges
from population_profiles import POPULATION_RANGES

# ⚠️ 2026-09-23更新：對應intake_interview.py demo裡改用真實E系列長者後
# （E003／E006／E002，見intake_interview.py的DEMO_INTERVIEWS說明），這裡
# 的elder_id同步改掉，跟demo_intake_priority_range_check.py同一組情境
# （清楚match／疑似第6型態卡邊界／平手改套第2順位）的行為特徵數字沒有變，
# 只是換掉對應的elder_id，方便對照兩支demo的結果是不是一致。
DEMO_DAY_FEATURES = {
    "E003": {
        "label": "清楚對應市場採買型，當天行程也確實落在範圍內",
        "features": {
            "departure_hour": 8.5,
            "total_distance_km": 3.2,
            "max_stay_minutes": 60,
            "route_deviation_m": 100,
            "outdoor_duration_minutes": 150,
        },
    },
    "E006": {
        "label": "疑似第6型態，當天行程卡在範圍邊緣",
        "features": {
            "departure_hour": 6.5,
            "total_distance_km": 2.0,
            "max_stay_minutes": 75,
            "route_deviation_m": 100,
            "outdoor_duration_minutes": 150,
        },
    },
    "E002": {
        "label": "平手情況，行程只吻合第2順位型態",
        "features": {
            "departure_hour": 6.0,
            "total_distance_km": 2.0,
            "max_stay_minutes": 40,
            "route_deviation_m": 100,
            "outdoor_duration_minutes": 150,
        },
    },
}


def check_one_elder(elder_id: str, day_features: dict) -> None:
    profile = get_type_priority(elder_id)

    if profile is None:
        print(f"elder_id：{elder_id} → DB裡查無型態優先序，這位長者可能還沒完成入住訪談，或elder_id打錯，無法比對。")
        return

    print(f"從DB讀到的資料（elder_id：{elder_id}，更新時間：{profile['updated_at']}）：")
    print(
        json.dumps(
            {
                "type_profile": profile["type_profile"],
                "is_new_type_candidate": profile["is_new_type_candidate"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    # 這一步就是先前釐清過的重點：是否放寬容忍度，是「用DB裡已經存好的
    # is_new_type_candidate直接決定」，不是先比對失敗才回頭檢查、再重試——
    # 從DB讀出來的當下就已經知道答案了。
    widen_tolerance = profile["is_new_type_candidate"]

    in_range, reason = check_against_type_priority_ranges(
        day_features,
        profile["type_profile"],
        POPULATION_RANGES,
        widen_tolerance=widen_tolerance,
    )

    print(f"\n當天行程特徵：{day_features}")
    print(
        f"is_new_type_candidate={widen_tolerance}，"
        f"{'會' if widen_tolerance else '不會'}套用放寬容忍度\n"
        f"比對結果：{'合理範圍內' if in_range else '超出範圍'}（{reason}）"
    )


def main() -> None:
    print("⚠️ 這支程式完全沒有呼叫LLM或_mock_classify()，type_priority／")
    print("is_new_type_candidate都是從data/elder_type_profile.db讀出來的，")
    print("證明登記當天存的資料，真的能被另一次獨立執行拿出來用。\n")

    for elder_id, case in DEMO_DAY_FEATURES.items():
        print("=" * 70)
        print(f"{elder_id}：{case['label']}")
        print("=" * 70)
        check_one_elder(elder_id, case["features"])
        print()


if __name__ == "__main__":
    main()
