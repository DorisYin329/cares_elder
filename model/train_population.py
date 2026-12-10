"""
訓練「族群模型」：給新長者冷啟動期間（還沒有自己的個人模型之前）暫用的判斷模型。

⚠️ 版本更新：這個檔案原本是「5種型態各自訓練一個模型（IsolationForest/LOF），
新長者資料進來後5個模型都問一次，有任何一個型態同意就算正常」，實測發現這個
「人為切分5型態＋投票」的做法，跟個人模型當初「一人多型態」踩到的坑是同一個
問題——用GMM把5種型態的正常資料「全部混在一起」訓練「一個」模型，不用人為切
分型態邊界，讓演算法自己找出資料裡有幾群、群跟群怎麼重疊，準確率跟召回率都
大幅超越原本「5模型＋投票」的做法（誠實驗證：正確率84.89%→95.96%，異常召回率
65.33%→99.89%，見README紀錄）。現在改成這個做法。

驗證方式（誠實驗證，三層切分避免「用測試資料選超參數」的偷看問題）：
1. 每個型態的虛擬長者先切一次：留 TEST_RATIO 的人完全不碰，只留到最後驗證用。
2. 剩下的人再切一次：留 VAL_RATIO 的人當「內部驗證用」，只用來挑GMM要分幾群
   （n_components），不會拿去正式訓練，也不會拿來算最後要報告的數字。
3. 用「訓練＋內部驗證」兩批人的正常資料，以選出來的n_components重新訓練最終模型，
   最後只在完全沒碰過的測試長者身上算一次數字，這才是報告用的誠實驗證結果。

執行方式（在專案根目錄，需先跑過 scripts/generate_population_data.py）：
    python model/train_population.py
"""

import random
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FEATURE_COLUMNS  # noqa: E402
from population_profiles import AGE_BRACKETS, GENDER_OPTIONS  # noqa: E402

DATA_PATH = Path("data/population_routes.csv")
MODEL_DIR = Path("models")
MODEL_PATH = MODEL_DIR / "population_model.pkl"
RESULT_PATH = Path("data/results/population_validation_results.csv")

TEST_RATIO = 0.25  # 每個型態留25%的虛擬長者完全不碰，最後驗證用
VAL_RATIO = 0.2  # 剩下的人裡，再留20%當「內部驗證」，只用來選n_components
THRESHOLD_PERCENTILE = 5
RANDOM_SEED = 42

# 候選的GMM群數，上限訂在3群（1主要習慣+2次要習慣），對應business上比較好
# 理解的「大部分時候做主要型態、偶爾混雜1~2種其他習慣」，不無限上調群數
# 換取驗證分數——即使更多群在驗證集上F1更高，也不採用（見README紀錄）。
CANDIDATE_N_COMPONENTS = [1, 2, 3]

# 年齡區間／性別是類別型欄位，轉成one-hot數值欄位才能跟6個行為特徵一起
# 餵給GMM——欄位名稱固定用population_profiles.py裡定義好的清單，不用
# pd.get_dummies現場產生，避免不同資料切分剛好缺某個類別時欄位對不齊。
AGE_BRACKET_LABELS = [label for _lo, _hi, label in AGE_BRACKETS]
GENDER_LABELS = list(GENDER_OPTIONS)

DEMOGRAPHIC_COLUMNS = [f"age_{label}" for label in AGE_BRACKET_LABELS] + [
    f"gender_{label}" for label in GENDER_LABELS
]
EXTENDED_FEATURE_COLUMNS = FEATURE_COLUMNS + DEMOGRAPHIC_COLUMNS


def encode_demographics(dataframe: pd.DataFrame) -> pd.DataFrame:
    """把年齡區間、性別轉成one-hot數值欄位，跟6個行為特徵一起餵給GMM。"""

    encoded = dataframe.copy()

    for label in AGE_BRACKET_LABELS:
        encoded[f"age_{label}"] = (dataframe["age_bracket"] == label).astype(int)

    for label in GENDER_LABELS:
        encoded[f"gender_{label}"] = (dataframe["gender"] == label).astype(int)

    return encoded


def _split_elders(dataframe: pd.DataFrame) -> tuple[set, set, set]:
    """
    把每個「主要型態」的虛擬長者切成三批：test（完全不碰）、val（選超參數用）、
    fit（正式訓練用）。

    ⚠️ 一定要依`primary_type`（虛擬長者固定不變的屬性）分組，不能用`day_type`
    （每天實際抽到的型態，同一位虛擬長者的不同天可能是不同型態）——虛擬長者
    改成一人多型態之後，用`day_type`分組會讓同一位虛擬長者的資料因為不同天
    抽到不同型態，同時出現在不同組別裡，訓練跟測試資料就會混到同一個人，
    誠實驗證的數字就不誠實了。

    依主要型態各自切分（維持每個主要型態在三批裡都有一定比例的人），但最後
    把三批人彙整成跨型態的集合，訓練時不再區分型態——這就是這一版的核心
    改變：訓練資料混合5種型態，讓GMM自己找出正常資料裡有幾群，不用人為告訴
    它型態邊界。
    """

    test_elders, val_elders, fit_elders = set(), set(), set()

    for _primary_type, group in dataframe.groupby("primary_type"):
        elder_ids = sorted(group["virtual_elder_id"].unique())

        shuffled = elder_ids.copy()
        random.shuffle(shuffled)
        n_test = max(1, round(len(shuffled) * TEST_RATIO))
        type_test = shuffled[:n_test]
        remaining = shuffled[n_test:]

        remaining_shuffled = remaining.copy()
        random.shuffle(remaining_shuffled)
        n_val = max(1, round(len(remaining_shuffled) * VAL_RATIO))
        type_val = remaining_shuffled[:n_val]
        type_fit = remaining_shuffled[n_val:]

        test_elders.update(type_test)
        val_elders.update(type_val)
        fit_elders.update(type_fit)

    return fit_elders, val_elders, test_elders


def _fit_gmm(scaled_normal: np.ndarray, n_components: int) -> tuple[GaussianMixture, float]:
    model = GaussianMixture(n_components=n_components, random_state=RANDOM_SEED, reg_covar=1e-3)
    model.fit(scaled_normal)
    train_scores = model.score_samples(scaled_normal)
    threshold = np.percentile(train_scores, THRESHOLD_PERCENTILE)
    return model, threshold


def _evaluate(model: GaussianMixture, threshold: float, scaler: StandardScaler, eval_dataframe: pd.DataFrame) -> dict:
    scaled = scaler.transform(eval_dataframe[EXTENDED_FEATURE_COLUMNS])
    scores = model.score_samples(scaled)
    predicted = np.where(scores >= threshold, "normal", "abnormal")
    expected = eval_dataframe["expected_label"]

    accuracy = (expected == predicted).mean()
    report = classification_report(
        expected, predicted, labels=["normal", "abnormal"], zero_division=0, output_dict=True
    )

    return {
        "accuracy": accuracy,
        "abnormal_recall": report["abnormal"]["recall"],
        "abnormal_precision": report["abnormal"]["precision"],
        "abnormal_f1": report["abnormal"]["f1-score"],
        "predicted_label": predicted,
    }


def main() -> None:
    random.seed(RANDOM_SEED)

    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"找不到檔案：{DATA_PATH.resolve()}（請先跑 python scripts/generate_population_data.py）"
        )

    dataframe = pd.read_csv(DATA_PATH, encoding="utf-8-sig")
    dataframe = encode_demographics(dataframe)

    fit_elders, val_elders, test_elders = _split_elders(dataframe)
    fit_dataframe = dataframe[dataframe["virtual_elder_id"].isin(fit_elders)]
    val_dataframe = dataframe[dataframe["virtual_elder_id"].isin(val_elders)]
    test_dataframe = dataframe[dataframe["virtual_elder_id"].isin(test_elders)]

    fit_normal = fit_dataframe[fit_dataframe["expected_label"] == "normal"]

    print(f"正式訓練用虛擬長者：{len(fit_elders)}位（正常資料{len(fit_normal)}筆，混合5種型態）")
    print(f"內部驗證用虛擬長者：{len(val_elders)}位（只用來選n_components，不會拿去訓練）")
    print(f"最終測試用虛擬長者：{len(test_elders)}位（完全沒碰過，才是報告用的數字）")

    # ------------------------------------------------------------
    # 第一步：只用fit資料訓練、只在val資料上評估，挑最好的n_components
    # ------------------------------------------------------------
    scaler_for_selection = StandardScaler()
    scaled_fit_normal = scaler_for_selection.fit_transform(fit_normal[EXTENDED_FEATURE_COLUMNS])

    print("\n" + "=" * 60)
    print("① 選超參數（在內部驗證集上比較，不碰最終測試長者）")
    print("=" * 60)

    selection_rows = []
    best_n_components = None
    best_val_f1 = -1

    for n_components in CANDIDATE_N_COMPONENTS:
        model, threshold = _fit_gmm(scaled_fit_normal, n_components)
        val_metrics = _evaluate(model, threshold, scaler_for_selection, val_dataframe)

        print(
            f"n_components={n_components}: 正確率={val_metrics['accuracy']:.2%}, "
            f"召回率={val_metrics['abnormal_recall']:.2%}, "
            f"精確率={val_metrics['abnormal_precision']:.2%}, "
            f"F1={val_metrics['abnormal_f1']:.3f}"
        )
        selection_rows.append({"n_components": n_components, **{k: v for k, v in val_metrics.items() if k != "predicted_label"}})

        if val_metrics["abnormal_f1"] > best_val_f1:
            best_val_f1 = val_metrics["abnormal_f1"]
            best_n_components = n_components

    print(f"\n→ 選用 n_components={best_n_components}（內部驗證集F1最高：{best_val_f1:.3f}）")

    # ------------------------------------------------------------
    # 第二步：用「訓練＋內部驗證」兩批人的正常資料，以選出的n_components重新訓練
    # ------------------------------------------------------------
    final_train_elders = fit_elders | val_elders
    final_train_dataframe = dataframe[dataframe["virtual_elder_id"].isin(final_train_elders)]
    final_train_normal = final_train_dataframe[final_train_dataframe["expected_label"] == "normal"]

    final_scaler = StandardScaler()
    scaled_final_train_normal = final_scaler.fit_transform(final_train_normal[EXTENDED_FEATURE_COLUMNS])
    final_model, final_threshold = _fit_gmm(scaled_final_train_normal, best_n_components)

    # ------------------------------------------------------------
    # 第三步：只在完全沒碰過的測試長者身上評估一次，這才是報告用的數字
    # ------------------------------------------------------------
    print("\n" + "=" * 60)
    print(f"② 誠實驗證（{len(test_elders)}位完全沒訓練過的虛擬長者，{len(test_dataframe)}筆資料）")
    print("=" * 60)

    test_metrics = _evaluate(final_model, final_threshold, final_scaler, test_dataframe)
    print(
        f"正確率：{test_metrics['accuracy']:.2%}，異常召回率：{test_metrics['abnormal_recall']:.2%}，"
        f"異常精確率：{test_metrics['abnormal_precision']:.2%}，F1：{test_metrics['abnormal_f1']:.3f}"
    )
    print(
        confusion_matrix(
            test_dataframe["expected_label"], test_metrics["predicted_label"], labels=["normal", "abnormal"]
        )
    )

    print("\n各型態分別來看（同一個模型，只是拆開統計，方便看有沒有哪個型態特別差）：")
    test_result = test_dataframe.copy()
    test_result["predicted_label"] = test_metrics["predicted_label"]
    test_result["prediction_correct"] = test_result["expected_label"] == test_result["predicted_label"]

    per_type_rows = []
    for day_type, group in test_result.groupby("day_type"):
        type_accuracy = group["prediction_correct"].mean()
        type_report = classification_report(
            group["expected_label"], group["predicted_label"],
            labels=["normal", "abnormal"], zero_division=0, output_dict=True,
        )
        per_type_rows.append(
            {
                "day_type": day_type,
                "n_test_elders": group["virtual_elder_id"].nunique(),
                "n_test_rows": len(group),
                "accuracy": type_accuracy,
                "abnormal_recall": type_report["abnormal"]["recall"],
                "abnormal_precision": type_report["abnormal"]["precision"],
                "abnormal_f1": type_report["abnormal"]["f1-score"],
            }
        )

    per_type_dataframe = pd.DataFrame(per_type_rows)
    print(per_type_dataframe.round(4).to_string(index=False))

    # ------------------------------------------------------------
    # 存檔
    # ------------------------------------------------------------
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "algorithm": "GMM",
            "n_components": best_n_components,
            "model": final_model,
            "scaler": final_scaler,
            "threshold": final_threshold,
            "feature_columns": EXTENDED_FEATURE_COLUMNS,
        },
        MODEL_PATH,
    )
    print(f"\n已儲存：{MODEL_PATH.resolve()}")

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    per_type_dataframe.to_csv(RESULT_PATH, index=False, encoding="utf-8-sig")
    print(f"完整結果（依型態拆開統計）：{RESULT_PATH.resolve()}")

    print(
        "\n提醒：這些數字是用合成資料（母體範圍、虛擬長者都是我們自己假設出來的）算出來的，"
        "只代表跟假設一致，還沒有真實長者資料驗證過。"
    )


if __name__ == "__main__":
    main()
