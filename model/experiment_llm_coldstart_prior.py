"""
實驗：LLM訪談估出來的個人化冷啟動輪廓，能不能取代族群模型，當「門檻收縮」
裡新長者一開始的比較對象？

背景（2026-08-31進度報告會議後的討論）：`model/intake_interview.py`判斷出來
的型態標籤，目前沒有地方可以用——族群模型現在是不分型態的單一混合GMM，
不管新長者是什麼型態，用的都是同一個模型，型態判斷結果目前只是「知道了」，
沒有後續動作。討論後決定：與其重新做型態分流（等於走回v1「5型態各自模型」
已經證實效果不好的老路），不如只留`intake_interview.py`裡的
`personal_cold_start_profile`（LLM依訪談內容估出來的個人化數字，例如「大概
幾點出門、走多遠」），把它當成這位長者的冷啟動起點，用跟
`experiment_shrinkage_switchover.py`完全一樣的權重公式
（`w_personal = n_days / (n_days + K)`）逐漸過渡到完全用真實資料判斷。

跟原本門檻收縮（族群模型 vs 個人模型）的差別：原本「另一邊」是族群模型，
拿18000筆虛擬長者資料，可以算出一個真正的分數分布，用`empirical_percentile`
算百分位排名；這裡LLM訪談只給「一個點估計」（例如「departure_hour大概9點」），
沒有一大群人的真實分布可以參考。做法是借用`data/population_routes.csv`
正常資料的整體標準差，當作「假設這個估計值附近，合理的日常波動大概多大」，
用`scipy.stats.multivariate_normal`模擬出一個以LLM估計值為中心的「假想
正常分布」，再用同一套`empirical_percentile`邏輯算百分位，跟個人模型自己
的百分位排名做加權平均——公式、K值候選都跟門檻收縮完全一樣，只換了
「另一邊」比較對象的來源。

⚠️ 誠實揭露這個實驗的限制：
- 這裡示範用的LLM估計值是手寫的假設輸入（模擬`intake_interview.py`理想情況
  下會估出來的樣子），沒有真的跑過LLM、也沒有真的訪談過家屬。
- 「合理日常波動」借用population_routes.csv的整體標準差（跨300位虛擬長者、
  不同型態混在一起算出來的），不是這位長者自己的變異程度，只是一個
  可以先跑起來的假設，之後有真實資料要重新校正。
- 沿用門檻收縮同一組K值（15/30/60）跟同樣的探索性限制：K沒有另外切
  驗證資料選過，這裡只是比較「LLM先驗 vs 族群模型先驗」這兩種做法哪個
  方向看起來有搞頭，不是要選出正式上線的最終參數。

執行方式（在專案根目錄，需先跑過 convert.py 和 model/train_population.py）：
    python model/experiment_llm_coldstart_prior.py
會產生：
    data/results/llm_coldstart_prior_experiment.csv
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from db_access import DB_PATH, load_daily_dataframe  # noqa: E402
from scipy.stats import multivariate_normal
from sklearn.metrics import classification_report
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FEATURE_COLUMNS  # noqa: E402
from predict_population import classify_with_population_model, load_population_model  # noqa: E402

DATA_PATH = DB_PATH  # 每日特徵與模擬答案改放 cares.db
POPULATION_DATA_PATH = Path("data/population_routes.csv")
RESULT_PATH = Path("data/results/llm_coldstart_prior_experiment.csv")

THRESHOLD_PERCENTILE = 5
GMM_MAX_COMPONENTS = 3
TEST_RATIO = 0.2
DAY_COUNTS = [10, 15, 20, 30, 45, 60, 75, 96]
K_CANDIDATES = [15, 30, 60]
N_SEED_SAMPLES = 2000  # 模擬「假想正常分布」的樣本數，只是拿來算empirical_percentile用

# ⚠️ 示範用的LLM估計輪廓：假裝這是intake_interview.py針對E001跑出來的
# personal_cold_start_profile，理想情況下數值會接近E001實際的市場採買型
# 習慣（真實跑LLM時，這組數字要換成call_llm_intake_classifier()的輸出）。
DEMO_LLM_PROFILE = {
    "departure_hour": 9.0,
    "total_distance_km": 3.0,
    "max_stay_minutes": 70,
    "route_deviation_m": 100,
    "outdoor_duration_minutes": 150,
}


def empirical_percentile(reference_scores: np.ndarray, value: float) -> float:
    """算value在reference_scores這個分布裡，大概排在第幾百分位（0~1之間）。"""

    return float(np.mean(reference_scores <= value))


def build_llm_seed_distribution(
    profile_estimates: dict, population_mean: pd.Series, population_std: pd.Series
) -> multivariate_normal:
    """把LLM估計值組成一個「假想正常分布」，估計值缺漏的維度用族群整體平均補上。

    協方差刻意用對角矩陣（假設各特徵獨立），因為LLM訪談沒辦法估出特徵間的
    相關性，這是簡化假設，之後有真實資料應該重新檢視特徵之間的相關性。
    """

    mean_vector = np.array(
        [
            profile_estimates.get(feature) if profile_estimates.get(feature) is not None
            else population_mean[feature]
            for feature in FEATURE_COLUMNS
        ]
    )
    # std為0時（例如unknown_location_count正常日永遠是0）避免共變異矩陣退化成
    # 奇異矩陣，用一個很小的值代替，跟common.compute_normal_stats同樣的處理方式
    std_vector = np.array(
        [max(population_std[feature], 1e-6) for feature in FEATURE_COLUMNS]
    )

    # allow_singular=True：unknown_location_count正常日std趨近0，共變異矩陣
    # 接近奇異，scipy預設的正定性檢查對這種極小特徵值太敏感，允許奇異矩陣
    # 才能算下去（數學上等同「這個維度幾乎不變動，密度集中在單一值附近」）。
    return multivariate_normal(mean=mean_vector, cov=np.diag(std_vector**2), allow_singular=True)


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"找不到{DATA_PATH}（請先跑 python convert.py）")

    if not POPULATION_DATA_PATH.exists():
        raise FileNotFoundError(
            f"找不到{POPULATION_DATA_PATH}（請先跑 python scripts/generate_population_data.py）"
        )

    dataframe = load_daily_dataframe()
    population_bundle = load_population_model()

    population_dataframe = pd.read_csv(POPULATION_DATA_PATH)
    population_normal = population_dataframe[population_dataframe["expected_label"] == "normal"]
    population_mean = population_normal[FEATURE_COLUMNS].mean()
    population_std = population_normal[FEATURE_COLUMNS].std()

    print("族群整體正常資料的平均／標準差（用來補LLM沒估到的維度、當作假想波動幅度）：")
    print(pd.DataFrame({"mean": population_mean, "std": population_std}).round(2))

    # 族群模型的「正常分數參考分布」，跟experiment_shrinkage_switchover.py同一套邏輯
    population_normal_scores = classify_with_population_model(
        population_normal, population_bundle
    )["anomaly_score"].to_numpy()

    # LLM先驗的「假想正常分布」：用DEMO_LLM_PROFILE模擬一次，所有長者demo共用
    # （正式使用時，每位長者的profile不一樣，要各自建一個）
    llm_seed_dist = build_llm_seed_distribution(DEMO_LLM_PROFILE, population_mean, population_std)
    llm_seed_samples = llm_seed_dist.rvs(size=N_SEED_SAMPLES, random_state=42)
    llm_seed_reference_scores = llm_seed_dist.logpdf(llm_seed_samples)

    print(f"\n族群模型正常分數參考分布：{len(population_normal_scores)}筆")
    print(f"LLM先驗假想正常分布：{N_SEED_SAMPLES}筆模擬樣本")

    all_rows = []

    for elder_id, user_dataframe in dataframe.groupby("elder_id"):
        user_dataframe = user_dataframe.sort_values("date").reset_index(drop=True)
        unique_dates = sorted(user_dataframe["date"].unique())

        cutoff_index = int(len(unique_dates) * (1 - TEST_RATIO))
        train_pool_dates = unique_dates[:cutoff_index]
        test_dates = set(unique_dates[cutoff_index:])
        test_dataframe = user_dataframe[user_dataframe["date"].isin(test_dates)].copy()

        # 族群模型百分位排名（跟原本門檻收縮一樣，當對照組）
        test_population_scores = classify_with_population_model(
            test_dataframe, population_bundle
        )["anomaly_score"].to_numpy()
        test_population_percentiles = np.array(
            [empirical_percentile(population_normal_scores, s) for s in test_population_scores]
        )

        # LLM先驗百分位排名：把測試期的真實特徵值，丟進「假想正常分布」算log密度
        test_llm_scores = llm_seed_dist.logpdf(test_dataframe[FEATURE_COLUMNS].to_numpy())
        test_llm_percentiles = np.array(
            [empirical_percentile(llm_seed_reference_scores, s) for s in test_llm_scores]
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

            for k in K_CANDIDATES:
                w_personal = n_days / (n_days + k)

                combined_population = (
                    w_personal * test_personal_percentiles
                    + (1 - w_personal) * test_population_percentiles
                )
                predicted_population_blend = np.where(
                    combined_population >= THRESHOLD_PERCENTILE / 100, "normal", "abnormal"
                )
                report_population_blend = classification_report(
                    expected, predicted_population_blend, labels=["normal", "abnormal"],
                    zero_division=0, output_dict=True,
                )

                combined_llm = (
                    w_personal * test_personal_percentiles
                    + (1 - w_personal) * test_llm_percentiles
                )
                predicted_llm_blend = np.where(
                    combined_llm >= THRESHOLD_PERCENTILE / 100, "normal", "abnormal"
                )
                report_llm_blend = classification_report(
                    expected, predicted_llm_blend, labels=["normal", "abnormal"],
                    zero_division=0, output_dict=True,
                )

                all_rows.append(
                    {
                        "elder_id": elder_id,
                        "n_days": n_days,
                        "k": k,
                        "w_personal": w_personal,
                        "accuracy_population_blend": (expected == predicted_population_blend).mean(),
                        "f1_population_blend": report_population_blend["abnormal"]["f1-score"],
                        "accuracy_llm_blend": (expected == predicted_llm_blend).mean(),
                        "f1_llm_blend": report_llm_blend["abnormal"]["f1-score"],
                    }
                )

    result_dataframe = pd.DataFrame(all_rows)

    print("\n跨5位長者平均（每個累積天數 x 每個K值）：族群先驗 vs LLM先驗")
    summary = result_dataframe.groupby(["k", "n_days"])[
        ["accuracy_population_blend", "f1_population_blend", "accuracy_llm_blend", "f1_llm_blend"]
    ].mean()
    print(summary.round(4))

    print("\n" + "=" * 70)
    print("結論：LLM訪談估出來的個人化輪廓，能不能當冷啟動起點？")
    print("=" * 70)

    for k in K_CANDIDATES:
        k_summary = summary.xs(k, level="k")
        max_f1_population = k_summary["f1_population_blend"].max()
        max_f1_llm = k_summary["f1_llm_blend"].max()
        print(
            f"K={k}：族群先驗最高F1 {max_f1_population:.4f}，"
            f"LLM先驗最高F1 {max_f1_llm:.4f}，"
            f"{'LLM先驗表現較好' if max_f1_llm > max_f1_population else 'LLM先驗表現較差或持平'}"
        )

    print(
        "\n⚠️ 這裡的DEMO_LLM_PROFILE是手寫的假設輸入，不是真的跑LLM訪談得到的結果，"
        "這個實驗只驗證「如果LLM估得夠準，這個做法在數學上行不行得通」，"
        "不代表接上真實LLM之後也會有一樣的效果——真實LLM估得準不準，取決於"
        "訪談內容夠不夠具體、家屬描述準不準確，這是另一個要驗證的問題。"
    )

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    result_dataframe.to_csv(RESULT_PATH, index=False, encoding="utf-8-sig")
    print(f"\n完整結果：{RESULT_PATH.resolve()}")


if __name__ == "__main__":
    main()
