"""
示範：LLM入住訪談的型態優先序（type_priority），怎麼用來判斷冷啟動早期
一天的行程有沒有超出範圍。

背景：2026-09-16跟主管討論後的設計（詳細原因見intake_interview.py開頭
說明、common.check_against_type_priority_ranges()的docstring）：
1. LLM訪談不再只選一個最像的型態，改成輸出前3名優先度排序（1主要+2次要）。
2. 判斷當天行程時，依優先序比對population_profiles.POPULATION_RANGES，
   套到就停：優先度最高的型態範圍套不上，才查第2、第3順位。
3. 疑似第6型態（is_new_type_candidate=True）時，還是用分數最高的型態range
   當基準，只放寬比對容忍度，不换成LLM自己估的數字（那組數字沒有實測資料
   佐證，可靠度不會比族群range更好）。

這支demo跑3種案例，對應intake_interview.DEMO_INTERVIEWS的3個範例：
- 案例一：清楚對應市場採買型，當天行程也確實落在市場採買型範圍內。
- 案例二：訪談內容模糊（疑似第6型態），當天行程剛好卡在範圍邊緣，展示
  「不放寬容忍度會被判超出範圍、放寬後才判定為合理」的差異。
- 案例三：訪談內容平手（市場採買型＝規律散步型），當天行程只吻合第2順位
  （規律散步型），展示「第1順位套不上，往下查第2順位」的依序比對邏輯。

⚠️ 這是獨立於train.py核心GMM密度判斷之外的另一層規則式檢查，目前還沒有
接進train.py正式的risk_level判斷流程，只驗證這一層本身的邏輯合不合理。

執行方式：
    python model/demo_intake_priority_range_check.py
"""

import json

from common import check_against_type_priority_ranges
from intake_interview import DEMO_INTERVIEWS, _mock_classify
from type_profile import normalize_classification
from population_profiles import POPULATION_RANGES


DEMO_CASES = [
    {
        "label": "案例一：清楚對應市場採買型，當天行程也確實落在範圍內",
        "interview_label": "範例一：市場採買型（訪談內容清楚對應既有型態）",
        "day_features": {
            "departure_hour": 8.5,
            "total_distance_km": 3.2,
            "max_stay_minutes": 60,
            "route_deviation_m": 100,
            "outdoor_duration_minutes": 150,
        },
        "note": "這組數字是刻意選在市場採買型範圍中間，預期第1順位就會match上。",
    },
    {
        "label": "案例二：疑似第6型態，當天行程卡在範圍邊緣",
        "interview_label": "範例二：訪談內容模糊，都不太像既有型態",
        "day_features": {
            "departure_hour": 6.5,
            "total_distance_km": 2.0,
            "max_stay_minutes": 75,
            "route_deviation_m": 100,
            "outdoor_duration_minutes": 150,
        },
        "note": "max_stay_minutes=75，剛好超過規律散步型range上限70一點點，"
        "刻意設計成「不放寬容忍度會判超出範圍、放寬後才判定合理」的邊界案例。",
    },
    {
        "label": "案例三：平手情況，行程只吻合第2順位型態",
        "interview_label": "範例三：同時符合多種型態，出現平手（type_priority權重相同）",
        "day_features": {
            "departure_hour": 6.0,
            "total_distance_km": 2.0,
            "max_stay_minutes": 40,
            "route_deviation_m": 100,
            "outdoor_duration_minutes": 150,
        },
        "note": "departure_hour=6.0、total_distance_km=2.0都不在市場採買型範圍內"
        "（市場採買型departure要7.5起、distance要2.5起），但都在規律散步型範圍內，"
        "預期第1順位（市場採買型）套不上，往下查第2順位（規律散步型）才match上。",
    },
]


def main() -> None:
    for case in DEMO_CASES:
        print("=" * 70)
        print(case["label"])
        print("=" * 70)

        # DEMO_INTERVIEWS 是清單，依「範例一／二／三」前綴對應
        qa_answers = next(d["qa_answers"] for d in DEMO_INTERVIEWS if d["label"][:3] == case["interview_label"][:3])
        classification = normalize_classification(_mock_classify(qa_answers))

        print("入住訪談分類結果：")
        print(
            json.dumps(
                {
                    "type_profile": classification["type_profile"],
                    "is_new_type_candidate": classification["is_new_type_candidate"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )

        print(f"\n當天行程特徵：{case['day_features']}")
        print(f"設計說明：{case['note']}\n")

        widen_tolerance = classification["is_new_type_candidate"]

        in_range_strict, reason_strict = check_against_type_priority_ranges(
            case["day_features"],
            classification["type_profile"],
            POPULATION_RANGES,
            widen_tolerance=False,
        )
        print(f"不放寬容忍度：{'合理範圍內' if in_range_strict else '超出範圍'}（{reason_strict}）")

        in_range_widened, reason_widened = check_against_type_priority_ranges(
            case["day_features"],
            classification["type_profile"],
            POPULATION_RANGES,
            widen_tolerance=True,
        )
        print(f"放寬容忍度後：{'合理範圍內' if in_range_widened else '超出範圍'}（{reason_widened}）")

        print(
            f"\n→ 這位長者is_new_type_candidate={widen_tolerance}，"
            f"實際判斷時{'會' if widen_tolerance else '不會'}套用放寬容忍度，"
            f"最終結果：{'合理範圍內' if (in_range_widened if widen_tolerance else in_range_strict) else '超出範圍'}"
        )
        print()


if __name__ == "__main__":
    main()
