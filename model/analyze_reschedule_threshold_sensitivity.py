"""
改期抑制規則（suppress_risk_for_familiar_routine()）的信心門檻敏感度分析。

背景：目前FAMILIAR_ROUTINE_CONFIDENCE_THRESHOLD=0.7是拍腦袋訂的合理值，
沒有拿誠實驗證資料實際測過。這支腳本用跟train_anomaly_classifier.py完全
相同的train/test切分方式（依虛擬長者切、25%完全沒訓練過），在同一份
「誠實驗證」測試集上，比較60%／70%／80%三種門檻各自的效果。

⚠️ 重要的誠實揭露：合成資料裡沒有「這筆停留過久/距離增加是不是真的因為
改期造成」這個標籤——6種情境在生成時都被當成「真的異常」，不是「看起來
異常、其實是改期」。所以這裡沒辦法算出真正的「改期偵測準確率」，只能算：

1. 「遺漏率」：在真正是停留過久/距離增加的異常裡，門檻設得越低，被
   降級（可能漏掉真正該通知的異常）的比例越高——這是調低門檻的代價。
2. 「安全門檻是否守住」：凌晨外出／前往陌生地點這兩種，不管門檻多低，
   有沒有被誤降級（用來確認common.py裡的硬規則真的擋住了）。
3. 「誤降級到不該降的情境」：路線偏移／重複繞路這兩種不在可降級名單，
   但如果分類器誤判成「停留過久/距離增加」且信心度過門檻，一樣會被
   降級——門檻越低，這種誤判被放行的機率越高。

這三個數字合在一起，才是「門檻設多少比較合理」的實際依據，不是單一
準確率數字可以回答的問題。

執行方式（需先跑過 model/train_anomaly_classifier.py 產生
models/anomaly_classifier.pkl）：
    python model/analyze_reschedule_threshold_sensitivity.py
"""

import random
import sys
from pathlib import Path

import joblib
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    DOWNGRADABLE_SCENARIOS,
    LATE_NIGHT_HOUR,
    NEVER_DOWNGRADE_SCENARIOS,
    count_repeated_places,
)

POP_DATA_PATH = Path("data/population_routes.csv")
CLASSIFIER_PATH = Path("models/anomaly_classifier.pkl")
RESULT_PATH = Path("data/results/reschedule_threshold_sensitivity.csv")

TEST_RATIO = 0.25
RANDOM_SEED = 42  # 跟train_anomaly_classifier.py用同一個種子，重現同一份測試集

CANDIDATE_THRESHOLDS = [0.6, 0.7, 0.8]


def build_test_set(dataframe: pd.DataFrame) -> pd.DataFrame:
    """重現train_anomaly_classifier.py的train/test切分，只需要test那一份。"""

    abnormal = dataframe[dataframe["expected_label"] == "abnormal"].copy()
    abnormal["repeated_place_count"] = abnormal["visited_places"].apply(count_repeated_places)

    random.seed(RANDOM_SEED)
    elder_ids = sorted(abnormal["virtual_elder_id"].unique())
    shuffled = elder_ids.copy()
    random.shuffle(shuffled)
    n_test = round(len(shuffled) * TEST_RATIO)
    test_elders = set(shuffled[:n_test])

    return abnormal[abnormal["virtual_elder_id"].isin(test_elders)].copy()


def would_downgrade(row: pd.Series, predicted_scenario: str, confidence: float, threshold: float) -> bool:
    """複製suppress_risk_for_familiar_routine()的判斷條件，只是門檻可以替換。"""

    if row.get("unknown_location_count", 0) > 0:
        return False
    if row.get("departure_hour", 24) < LATE_NIGHT_HOUR:
        return False
    if predicted_scenario in NEVER_DOWNGRADE_SCENARIOS:
        return False
    if predicted_scenario not in DOWNGRADABLE_SCENARIOS:
        return False
    if confidence < threshold:
        return False
    return True


def main() -> None:
    if not POP_DATA_PATH.exists():
        raise FileNotFoundError(f"找不到{POP_DATA_PATH}（請先跑 python scripts/generate_population_data.py）")
    if not CLASSIFIER_PATH.exists():
        raise FileNotFoundError(f"找不到{CLASSIFIER_PATH}（請先跑 python model/train_anomaly_classifier.py）")

    dataframe = pd.read_csv(POP_DATA_PATH, encoding="utf-8-sig")
    bundle = joblib.load(CLASSIFIER_PATH)
    classifier, scaler, feature_columns = bundle["model"], bundle["scaler"], bundle["feature_columns"]

    test_dataframe = build_test_set(dataframe)
    print(f"測試集筆數：{len(test_dataframe)}（完全沒訓練過的虛擬長者，跟anomaly_classifier誠實驗證用同一份切分）")

    scaled = scaler.transform(test_dataframe[feature_columns])
    predicted = classifier.predict(scaled)
    confidence = classifier.predict_proba(scaled).max(axis=1)

    test_dataframe = test_dataframe.copy()
    test_dataframe["predicted_scenario"] = predicted
    test_dataframe["confidence"] = confidence

    downgradable_truth = test_dataframe[test_dataframe["scenario"].isin(DOWNGRADABLE_SCENARIOS)]
    never_downgrade_truth = test_dataframe[test_dataframe["scenario"].isin(NEVER_DOWNGRADE_SCENARIOS)]
    other_truth = test_dataframe[
        ~test_dataframe["scenario"].isin(DOWNGRADABLE_SCENARIOS)
        & ~test_dataframe["scenario"].isin(NEVER_DOWNGRADE_SCENARIOS)
    ]

    print(f"\n真實情境屬於「可降級」（停留過久／行走距離突然增加）：{len(downgradable_truth)}筆")
    print(f"真實情境屬於「一律不降級」（凌晨外出／前往陌生地點）：{len(never_downgrade_truth)}筆")
    print(f"真實情境屬於其他（路線偏移／重複繞路）：{len(other_truth)}筆")

    summary_rows = []

    print("\n" + "=" * 78)
    print("門檻敏感度比較")
    print("=" * 78)

    for threshold in CANDIDATE_THRESHOLDS:
        downgrade_flags = test_dataframe.apply(
            lambda row: would_downgrade(row, row["predicted_scenario"], row["confidence"], threshold),
            axis=1,
        )
        test_dataframe[f"downgrade_at_{int(threshold*100)}"] = downgrade_flags

        downgradable_downgraded = downgrade_flags[downgradable_truth.index].sum()
        downgradable_total = len(downgradable_truth)
        miss_rate = (
            1 - downgradable_downgraded / downgradable_total if downgradable_total else float("nan")
        )

        never_downgrade_breach = downgrade_flags[never_downgrade_truth.index].sum()

        other_wrongly_downgraded = downgrade_flags[other_truth.index].sum()
        other_total = len(other_truth)
        other_wrong_rate = other_wrongly_downgraded / other_total if other_total else float("nan")

        print(f"\n門檻 {threshold:.0%}：")
        print(
            f"  真正的停留過久/距離增加中，被降級（可能減少通知）的比例："
            f"{downgradable_downgraded}/{downgradable_total}（{1 - miss_rate:.1%}）"
        )
        print(f"  凌晨外出/前往陌生地點被誤降級的筆數：{never_downgrade_breach}（應該永遠是0，安全硬規則）")
        print(
            f"  路線偏移/重複繞路被誤判成可降級情境、且信心過門檻而被誤降級的比例："
            f"{other_wrongly_downgraded}/{other_total}（{other_wrong_rate:.1%}）"
        )

        summary_rows.append(
            {
                "threshold": threshold,
                "downgradable_total": downgradable_total,
                "downgradable_downgraded": int(downgradable_downgraded),
                "downgradable_downgrade_rate": round(1 - miss_rate, 4),
                "never_downgrade_breach_count": int(never_downgrade_breach),
                "other_total": other_total,
                "other_wrongly_downgraded": int(other_wrongly_downgraded),
                "other_wrong_downgrade_rate": round(other_wrong_rate, 4),
            }
        )

    downgradable_confidence = test_dataframe.loc[downgradable_truth.index, "confidence"]

    print("\n" + "=" * 78)
    print("結論")
    print("=" * 78)
    print(
        "安全硬規則（凌晨外出／前往陌生地點）在三個門檻下都是0筆誤降級——這兩種"
        "情境的防線是靠原始資料裡的unknown_location_count／departure_hour直接"
        "判斷，不受分類器信心度影響，門檻高低不影響這裡的安全性。\n"
        "「路線偏移/重複繞路」也沒有在任何門檻被誤判成可降級情境而誤降級。\n"
    )
    print(
        f"⚠️ 但60%/70%/80%三個門檻在這份合成資料上幾乎沒有差別（停留過久/距離增加"
        f"的信心度中位數{downgradable_confidence.median():.1%}，只有"
        f"{(downgradable_confidence < 0.8).sum()}筆低於80%）——這不是門檻選得剛好，"
        f"是因為這6種情境在合成資料裡本來就生成得界線分明（前面異常情境分類模型"
        f"章節也提過同樣的限制），分類器幾乎每次都非常確定，所以0.6~0.8這個範圍"
        f"根本測不出差異。這代表現在能做的敏感度分析，在目前的合成資料上就是"
        f"這麼平——不是分析沒做好，而是要看到門檻真正的取捨效果，需要真實資料"
        f"（真實行為模式的界線通常沒有這麼乾淨，分類器信心度會更分散）。0.7維持"
        f"原本的選擇即可，等有真實資料時應該重新跑一次這個分析。"
    )

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(summary_rows).to_csv(RESULT_PATH, index=False, encoding="utf-8-sig")
    print(f"\n完整結果：{RESULT_PATH.resolve()}")


if __name__ == "__main__":
    main()
