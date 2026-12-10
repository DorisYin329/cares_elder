"""
實驗：個人GMM模型要累積多少天資料，才適合從族群模型切換過來？

做法：每位長者固定用最後24天（跟train.py的TEST_RATIO=0.2一致）當測試期，
完全不給模型看；訓練期只給前N天（N分別試10/15/20/30/45/60/75/96天），
模擬「這位長者才剛加入系統N天」的情境，用train.py同一套GMM訓練/門檻校準
邏輯，看累積天數愈多，表現怎麼變化。

最後會拿這條曲線去對照族群模型的誠實驗證基準（POPULATION_BASELINE），
檢查「累積夠天數後切換成個人模型」這個設計，是不是真的在每個指標上都
比繼續用族群模型好——如果沒有，要老實印出來，不能只挑recall贏的部分講。

執行方式（在專案根目錄，需先跑過 convert.py 產生 data/elderly_routes.csv）：
    python model/experiment_coldstart_days.py
會產生：
    data/results/coldstart_days_experiment.csv
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from db_access import DB_PATH, load_daily_dataframe  # noqa: E402
from sklearn.metrics import classification_report
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FEATURE_COLUMNS  # noqa: E402

DATA_PATH = DB_PATH  # 每日特徵與模擬答案改放 cares.db
RESULT_PATH = Path("data/results/coldstart_days_experiment.csv")

THRESHOLD_PERCENTILE = 5
GMM_MAX_COMPONENTS = 3
TEST_RATIO = 0.2  # 跟train.py一致：最後20%天數(24天)當固定測試期，完全不碰
DAY_COUNTS = [10, 15, 20, 30, 45, 60, 75, 96]

# 族群模型（第四版：GMM最多3群、含年齡性別、一人多型態）的誠實驗證基準，
# 跟README「目前成果」列的最終數字保持一致——這是新長者累積夠天數之前，
# 暫時代打的模型，也是判斷「該不該切換成個人模型」的比較基準。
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


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"找不到{DATA_PATH}（請先跑 python convert.py）")

    dataframe = load_daily_dataframe()
    all_rows = []

    for elder_id, user_dataframe in dataframe.groupby("elder_id"):
        user_dataframe = user_dataframe.sort_values("date").reset_index(drop=True)
        unique_dates = sorted(user_dataframe["date"].unique())

        cutoff_index = int(len(unique_dates) * (1 - TEST_RATIO))
        train_pool_dates = unique_dates[:cutoff_index]
        test_dates = set(unique_dates[cutoff_index:])
        test_dataframe = user_dataframe[user_dataframe["date"].isin(test_dates)]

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

            train_scores = model.score_samples(scaled_train)
            threshold = np.percentile(train_scores, THRESHOLD_PERCENTILE)

            scaled_test = scaler.transform(test_dataframe[FEATURE_COLUMNS])
            test_scores = model.score_samples(scaled_test)
            predicted = np.where(test_scores >= threshold, "normal", "abnormal")
            expected = test_dataframe["expected_label"].values

            accuracy = (expected == predicted).mean()
            report = classification_report(
                expected, predicted, labels=["normal", "abnormal"], zero_division=0, output_dict=True
            )

            all_rows.append(
                {
                    "elder_id": elder_id,
                    "n_days": n_days,
                    "n_train_normal": len(train_normal),
                    "n_components": n_components,
                    "accuracy": accuracy,
                    "abnormal_recall": report["abnormal"]["recall"],
                    "abnormal_precision": report["abnormal"]["precision"],
                    "abnormal_f1": report["abnormal"]["f1-score"],
                }
            )

    result_dataframe = pd.DataFrame(all_rows)

    print("每位長者、每個累積天數的表現：")
    print(result_dataframe.round(4).to_string(index=False))

    summary = result_dataframe.groupby("n_days")[
        ["accuracy", "abnormal_recall", "abnormal_precision", "abnormal_f1"]
    ].mean()

    print("\n跨5位長者平均（每個累積天數）：")
    print(summary.round(4))

    print("\n" + "=" * 70)
    print("驗證：累積夠天數後，個人模型有沒有真的比族群模型基準好？")
    print("=" * 70)
    print(
        f"族群模型基準（誠實驗證）：正確率{POPULATION_BASELINE['accuracy']:.2%}"
        f"，召回率{POPULATION_BASELINE['abnormal_recall']:.2%}"
        f"，精確率{POPULATION_BASELINE['abnormal_precision']:.2%}"
        f"，F1 {POPULATION_BASELINE['abnormal_f1']:.4f}"
    )

    for metric, label in [
        ("accuracy", "正確率"),
        ("abnormal_recall", "召回率"),
        ("abnormal_precision", "精確率"),
        ("abnormal_f1", "F1"),
    ]:
        baseline_value = POPULATION_BASELINE[metric]
        crossing = summary[summary[metric] >= baseline_value]

        if crossing.empty:
            print(
                f"- {label}：個人模型在測試的天數範圍內（最多96天）從未追上族群模型"
                f"（族群{baseline_value:.4f} vs 個人最高{summary[metric].max():.4f}，"
                f"在{summary[metric].idxmax()}天時）"
            )
        else:
            first_day = crossing.index.min()
            print(f"- {label}：個人模型從累積{first_day}天開始追上族群模型基準")

    print(
        "\n⚠️ 老實講：召回率個人模型從10天就贏過族群模型（GMM對單一個人的正常樣子"
        "抓得比較緊），但精確率、F1即使累積到96天（等於快用滿全部歷史資料）都還沒"
        "追上族群模型——代表個人模型雖然比較會抓，但也比較容易誤報，「累積夠天數就"
        "自動切換」這個規則要小心：切換當下可能是「召回率變好、但誤報也變多」，"
        "不是每個指標都無腦變好。要不要切換、切多早，可能要看重召回率還是重精確率"
        "來決定，或是切換時兩個模型並用一段時間再觀察，而不是切了就不管。"
    )

    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    result_dataframe.to_csv(RESULT_PATH, index=False, encoding="utf-8-sig")
    print(f"\n完整結果：{RESULT_PATH.resolve()}")


if __name__ == "__main__":
    main()
