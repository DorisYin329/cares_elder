"""
實驗：門檻收縮（shrinkage）能不能讓「族群→個人」的切換真的變好？

背景（見 model/experiment_coldstart_days.py 的驗證結論）：個人模型的門檻是
拿這位長者自己少少幾筆正常資料的第5百分位數估出來的，天數少時（例如10天只有
8筆正常資料）這個估計值本身就很抖，容易抓太緊、誤報變多——這是正確率/精確率/F1
在測試天數範圍內始終追不上族群模型的主要原因。

做法：不要只看「這一天的分數，在個人模型自己的訓練分數裡排第幾百分位」，
改成把這個百分位排名，跟「這一天的分數，在族群模型的正常分數分布裡排第幾
百分位」做加權平均——天數越少，越倚重族群模型的排名（因為族群模型是用
18000筆資料校準出來的，統計上穩定很多）；天數越多，越倚重個人模型自己的排名。
權重公式：w_personal = n_days / (n_days + K)，K是「要多少天personal才佔一半
權重」的常數，這裡試K=15/30/60三種，不只挑一個看起來最漂亮的。

⚠️ 誠實揭露：這裡的K沒有另外切一份驗證資料去選，是直接在跟
experiment_coldstart_days.py同一份測試資料上比較K=15/30/60，比較像是
「先看看這個方向有沒有搞頭」的探索性實驗，不是嚴謹的超參數選擇——如果
結果顯示這個方向真的有效，之後要選一個K正式採用，應該要另外切驗證資料選，
不能直接拿這裡測試集上表現最好的K去報告最終數字。

執行方式（在專案根目錄，需先跑過 convert.py 和 model/train_population.py）：
    python model/experiment_shrinkage_switchover.py
會產生：
    data/results/shrinkage_switchover_experiment.csv
"""

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from db_access import DB_PATH, load_daily_dataframe  # noqa: E402
from sklearn.metrics import classification_report
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FEATURE_COLUMNS  # noqa: E402
from predict_population import classify_with_population_model, load_population_model  # noqa: E402

DATA_PATH = DB_PATH  # 每日特徵與模擬答案改放 cares.db
POPULATION_DATA_PATH = Path("data/population_routes.csv")
RESULT_PATH = Path("data/results/shrinkage_switchover_experiment.csv")

THRESHOLD_PERCENTILE = 5
GMM_MAX_COMPONENTS = 3
TEST_RATIO = 0.2
DAY_COUNTS = [10, 15, 20, 30, 45, 60, 75, 96]
K_CANDIDATES = [15, 30, 60]

POPULATION_BASELINE = {
    "accuracy": 0.9113,
    "abnormal_recall": 0.8767,
    "abnormal_precision": 0.7326,
}
POPULATION_BASELINE["abnormal_f1"] = (
    2
    * POPULATION_BASELINE["abnormal_precision"]
    * POPULATION_BASELINE["abnormal_recall"]
    / (POPULATION_BASELINE["abnormal_precision"] + POPULATION_BASELINE["abnormal_recall"])
)


def empirical_percentile(reference_scores: np.ndarray, value: float) -> float:
    """算value在reference_scores這個分布裡，大概排在第幾百分位（0~1之間）。

    百分位越低，代表分數比參考分布裡的大多數值都低（比較異常）。
    """

    return float(np.mean(reference_scores <= value))


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"找不到{DATA_PATH}（請先跑 python convert.py）")

    if not POPULATION_DATA_PATH.exists():
        raise FileNotFoundError(
            f"找不到{POPULATION_DATA_PATH}（請先跑 python scripts/generate_population_data.py）"
        )

    dataframe = load_daily_dataframe()
    population_bundle = load_population_model()

    # 族群模型的「正常分數參考分布」：只用族群合成資料裡正常日的分數，
    # 才跟個人模型「只拿正常日分數當參考」的邏輯一致
    population_dataframe = pd.read_csv(POPULATION_DATA_PATH)
    population_normal = population_dataframe[population_dataframe["expected_label"] == "normal"]
    population_normal_scores = classify_with_population_model(
        population_normal, population_bundle
    )["anomaly_score"].to_numpy()

    print(f"族群模型正常分數參考分布：{len(population_normal_scores)}筆")

    all_rows = []

    for elder_id, user_dataframe in dataframe.groupby("elder_id"):
        user_dataframe = user_dataframe.sort_values("date").reset_index(drop=True)
        unique_dates = sorted(user_dataframe["date"].unique())

        cutoff_index = int(len(unique_dates) * (1 - TEST_RATIO))
        train_pool_dates = unique_dates[:cutoff_index]
        test_dates = set(unique_dates[cutoff_index:])
        test_dataframe = user_dataframe[user_dataframe["date"].isin(test_dates)].copy()

        # 這位長者的測試期資料，用族群模型算一次分數＋百分位排名（跟n_days無關，只算一次）
        test_population_scores = classify_with_population_model(
            test_dataframe, population_bundle
        )["anomaly_score"].to_numpy()
        test_population_percentiles = np.array(
            [empirical_percentile(population_normal_scores, s) for s in test_population_scores]
        )

        for n_days in DAY_COUNTS:
            if n_days > len(train_pool_dates):
                continue

            train_dates = set(train_pool_dates[:n_days])
            train_dataframe = user_dataframe[user_dataframe["date"].isin(train_dates)]
            train_normal = train_dataframe[train_dataframe["expected_label"] == "normal"]

            if len(train_normal) < 3:
                continue

            scaler = StandardScaler()
            scaled_train = scaler.fit_transform(train_normal[FEATURE_COLUMNS])

            n_components = min(GMM_MAX_COMPONENTS, max(1, len(scaled_train) // 15))
            model = GaussianMixture(n_components=n_components, random_state=42, reg_covar=1e-3)
            model.fit(scaled_train)

            personal_train_scores = model.score_samples(scaled_train)

            scaled_test = scaler.transform(test_dataframe[FEATURE_COLUMNS])
            test_personal_scores = model.score_samples(scaled_test)
            test_personal_percentiles = np.array(
                [empirical_percentile(personal_train_scores, s) for s in test_personal_scores]
            )

            expected = test_dataframe["expected_label"].values

            # 基準：只用個人模型自己的百分位排名（等同原本的做法）
            predicted_personal_only = np.where(
                test_personal_percentiles >= THRESHOLD_PERCENTILE / 100, "normal", "abnormal"
            )
            report_personal_only = classification_report(
                expected, predicted_personal_only, labels=["normal", "abnormal"],
                zero_division=0, output_dict=True,
            )

            for k in K_CANDIDATES:
                w_personal = n_days / (n_days + k)
                combined_percentiles = (
                    w_personal * test_personal_percentiles
                    + (1 - w_personal) * test_population_percentiles
                )
                predicted_blended = np.where(
                    combined_percentiles >= THRESHOLD_PERCENTILE / 100, "normal", "abnormal"
                )
                report_blended = classification_report(
                    expected, predicted_blended, labels=["normal", "abnormal"],
                    zero_division=0, output_dict=True,
                )

                all_rows.append(
                    {
                        "elder_id": elder_id,
                        "n_days": n_days,
                        "k": k,
                        "w_personal": w_personal,
                        "accuracy_personal_only": (expected == predicted_personal_only).mean(),
                        "recall_personal_only": report_personal_only["abnormal"]["recall"],
                        "precision_personal_only": report_personal_only["abnormal"]["precision"],
                        "f1_personal_only": report_personal_only["abnormal"]["f1-score"],
                        "accuracy_blended": (expected == predicted_blended).mean(),
                        "recall_blended": report_blended["abnormal"]["recall"],
                        "precision_blended": report_blended["abnormal"]["precision"],
                        "f1_blended": report_blended["abnormal"]["f1-score"],
                    }
                )

    result_dataframe = pd.DataFrame(all_rows)

    print("\n跨5位長者平均（每個累積天數 x 每個K值）：")
    summary = result_dataframe.groupby(["k", "n_days"])[
        [
            "accuracy_personal_only", "f1_personal_only",
            "accuracy_blended", "f1_blended",
        ]
    ].mean()
    print(summary.round(4))

    print("\n" + "=" * 70)
    print("結論：門檻收縮，有沒有讓個人模型的F1真的追上族群模型基準？")
    print("=" * 70)
    print(f"族群模型基準 F1：{POPULATION_BASELINE['abnormal_f1']:.4f}")

    for k in K_CANDIDATES:
        k_summary = summary.xs(k, level="k")
        max_f1_blended = k_summary["f1_blended"].max()
        max_f1_day = k_summary["f1_blended"].idxmax()
        max_f1_personal = k_summary["f1_personal_only"].max()

        beats_baseline = max_f1_blended >= POPULATION_BASELINE["abnormal_f1"]
        print(
            f"K={k}：收縮後F1最高{max_f1_blended:.4f}（{max_f1_day}天），"
            f"原本個人模型自己F1最高{max_f1_personal:.4f}，"
            f"{'有追上族群模型基準' if beats_baseline else '仍未追上族群模型基準'}"
        )

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    result_dataframe.to_csv(RESULT_PATH, index=False, encoding="utf-8-sig")
    print(f"\n完整結果：{RESULT_PATH.resolve()}")


if __name__ == "__main__":
    main()
