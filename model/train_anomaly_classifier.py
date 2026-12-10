"""
訓練「異常情境分類模型」：GMM判定一天是異常之後，再多判斷一次「這比較像哪一種
異常情境」（凌晨外出／路線偏移／停留過久／行走距離突然增加／前往陌生地點／
重複繞路），讓通知文字可以講得更具體，不用只靠z-score規則描述單一數字的偏離。

跟先前討論過、已經刪除的「長者型態問卷分類」不一樣：這裡分類的對象是「已經被
判定為異常的這一天」，不是「幫長者貼一個固定型態標籤」，不會踩到「一人多型態」
那個問題——一天的異常情境是相對客觀的事件分類，不是長者一輩子的固定樣子。

訓練資料：用族群模型的合成資料（data/population_routes.csv）裡的異常紀錄，
資料量大（3600筆，6種情境各600筆），每一筆生成時就已經記錄了真正的情境
（scenario欄位），不用另外標記。

驗證方式：
1. 誠實驗證：依虛擬長者切分train/test（75%訓練/25%測試，人不重複出現在兩邊）。
2. 跨資料來源測試：額外拿data/elderly_routes.csv（5位長者本人的資料，生成
   方式跟族群資料不同）的異常紀錄來測，確認模型不是只認得族群資料的生成方式。

執行方式（在專案根目錄，需先跑過 generate_population_data.py 產生
population_routes.csv，以及 convert.py 產生 elderly_routes.csv）：
    python model/train_anomaly_classifier.py
"""

import random
import sys
from pathlib import Path

import joblib
import pandas as pd
from db_access import DB_PATH, load_daily_dataframe  # noqa: E402
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FEATURE_COLUMNS, count_repeated_places  # noqa: E402

POP_DATA_PATH = Path("data/population_routes.csv")
ELDER_DATA_PATH = DB_PATH  # 每日特徵與模擬答案改放 cares.db
MODEL_PATH = Path("models/anomaly_classifier.pkl")
RESULT_PATH = Path("data/results/anomaly_classifier_validation.csv")

TEST_RATIO = 0.25
RANDOM_SEED = 42

# 6個原始特徵之外，額外加上「路線裡有幾個地點重複出現」，才分得清楚
# 「路線偏移」跟「重複繞路」這兩種數值上很像的情境
EXTENDED_COLUMNS = FEATURE_COLUMNS + ["repeated_place_count"]


def _add_repeated_place_feature(dataframe: pd.DataFrame) -> pd.DataFrame:
    dataframe = dataframe.copy()
    dataframe["repeated_place_count"] = dataframe["visited_places"].apply(count_repeated_places)
    return dataframe


def main() -> None:
    if not POP_DATA_PATH.exists():
        raise FileNotFoundError(
            f"找不到{POP_DATA_PATH}（請先跑 python scripts/generate_population_data.py）"
        )

    dataframe = pd.read_csv(POP_DATA_PATH, encoding="utf-8-sig")
    abnormal_dataframe = _add_repeated_place_feature(dataframe[dataframe["expected_label"] == "abnormal"])

    print(f"族群資料異常筆數：{len(abnormal_dataframe)}")
    print(abnormal_dataframe["scenario"].value_counts().to_string())

    # 依虛擬長者切分，避免同一人的資料同時出現在訓練跟測試
    random.seed(RANDOM_SEED)
    elder_ids = sorted(abnormal_dataframe["virtual_elder_id"].unique())
    shuffled = elder_ids.copy()
    random.shuffle(shuffled)
    n_test = round(len(shuffled) * TEST_RATIO)
    test_elders = set(shuffled[:n_test])

    train_dataframe = abnormal_dataframe[~abnormal_dataframe["virtual_elder_id"].isin(test_elders)]
    test_dataframe = abnormal_dataframe[abnormal_dataframe["virtual_elder_id"].isin(test_elders)]

    print(f"\n訓練筆數：{len(train_dataframe)}，測試筆數：{len(test_dataframe)}（{len(test_elders)}位完全沒訓練過的虛擬長者）")

    scaler = StandardScaler()
    scaled_train = scaler.fit_transform(train_dataframe[EXTENDED_COLUMNS])

    classifier = RandomForestClassifier(n_estimators=200, random_state=RANDOM_SEED)
    classifier.fit(scaled_train, train_dataframe["scenario"])

    scaled_test = scaler.transform(test_dataframe[EXTENDED_COLUMNS])
    predicted = classifier.predict(scaled_test)
    expected = test_dataframe["scenario"]

    print("\n" + "=" * 60)
    print("① 誠實驗證（族群資料，完全沒訓練過的虛擬長者）")
    print("=" * 60)
    report_text = classification_report(expected, predicted, zero_division=0)
    print(report_text)

    accuracy = (expected.values == predicted).mean()

    # -----------------------------------------------------
    # 跨資料來源測試：拿5位長者本人的資料（不同生成方式）驗證泛化能力
    # -----------------------------------------------------
    cross_source_report = None
    cross_source_accuracy = None

    if ELDER_DATA_PATH.exists():
        elder_dataframe = load_daily_dataframe()
        elder_abnormal = _add_repeated_place_feature(elder_dataframe[elder_dataframe["expected_label"] == "abnormal"])

        scaled_elder = scaler.transform(elder_abnormal[EXTENDED_COLUMNS])
        elder_predicted = classifier.predict(scaled_elder)
        elder_expected = elder_abnormal["scenario"]

        print("\n" + "=" * 60)
        print("② 跨資料來源測試（訓練用族群資料，測試用5位長者本人的elderly_routes.csv）")
        print("=" * 60)
        cross_source_report = classification_report(elder_expected, elder_predicted, zero_division=0)
        print(cross_source_report)
        cross_source_accuracy = (elder_expected.values == elder_predicted).mean()

    # -----------------------------------------------------
    # 存檔
    # -----------------------------------------------------
    Path("models").mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": classifier,
            "scaler": scaler,
            "feature_columns": EXTENDED_COLUMNS,
            "classes": list(classifier.classes_),
        },
        MODEL_PATH,
    )
    print(f"\n已儲存：{MODEL_PATH.resolve()}")

    result_dataframe = test_dataframe.copy()
    result_dataframe["predicted_scenario"] = predicted
    result_dataframe["prediction_correct"] = result_dataframe["scenario"] == result_dataframe["predicted_scenario"]

    save_columns = [c for c in result_dataframe.columns if c != "visited_places"]
    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    result_dataframe[save_columns].to_csv(RESULT_PATH, index=False, encoding="utf-8-sig")
    print(f"完整結果：{RESULT_PATH.resolve()}")

    print(f"\n族群資料誠實驗證正確率：{accuracy:.2%}")
    if cross_source_accuracy is not None:
        print(f"跨資料來源測試正確率：{cross_source_accuracy:.2%}")

    print(
        "\n提醒：這6種情境在合成資料裡是刻意生成得界線分明的，這個模型在真實資料上"
        "分不分得清楚，還沒有驗證過。"
    )


if __name__ == "__main__":
    main()
