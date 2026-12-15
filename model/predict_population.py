"""
用族群模型（單一混合GMM）判斷新長者的資料——給冷啟動期間（還沒有自己的個人
模型之前）暫用。

⚠️ 版本更新1：這支程式原本是把5個型態的獨立模型串起來、用投票邏輯合併判斷，
後來發現這個做法會讓召回率變差（詳見README「族群模型架構轉換」章節），已經
改成`model/train_population.py`直接訓練「一個」混合GMM，不用再分型態、不用
投票——這支程式現在只是示範怎麼載入那一個模型、拿新長者的資料去打分數。

⚠️ 版本更新2：模型現在除了6個行為特徵，還多吃了年齡區間、性別（見
`model/population_profiles.py`跟`model/train_population.py`），所以新長者的
資料除了行為數字，也要附上`age_bracket`（65-74歲／75-84歲／85歲以上）跟
`gender`（男／女），才能組成模型看得懂的完整輸入。

執行方式（在專案根目錄，需先跑過 model/train_population.py）：
    python model/predict_population.py
示範一會從data/elderly_routes.csv真實累積的資料裡，挑一筆標記正常、一筆標記
異常的真實紀錄，示範族群模型怎麼判斷（2026-09-22改用真實資料，不再手造
假數字）。示範二則是刻意設計的對照實驗：同一套行為數字、只換年齡區間，看
判斷結果會不會不同——這種「同一組數字套在不同年齡上」的情境在真實資料裡
不存在（沒有人可以同時是65歲又是85歲），本質上是控制變因的假設性比較，
不是拿demo假資料充當真實案例，這部分維持手造設計。
"""

import sys
from pathlib import Path

import joblib
import pandas as pd
from db_access import DB_PATH, load_daily_dataframe  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FEATURE_COLUMNS  # noqa: E402
from train_population import encode_demographics  # noqa: E402

MODEL_PATH = Path("models/population_model.pkl")
ELDERLY_ROUTES_PATH = DB_PATH  # 每日特徵與模擬答案改放 cares.db


def load_population_model() -> dict:
    """載入族群模型（單一混合GMM），回傳模型內容（model／scaler／threshold等）。"""

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"找不到{MODEL_PATH}（請先跑 python model/train_population.py）"
        )

    return joblib.load(MODEL_PATH)


def classify_with_population_model(features_dataframe: pd.DataFrame, bundle: dict) -> pd.DataFrame:
    """
    拿新長者的資料，用族群模型判斷正常或異常——不用先知道這位長者屬於哪個型態。

    features_dataframe：一筆或多筆資料，欄位需包含6個行為特徵
    （FEATURE_COLUMNS）＋`age_bracket`＋`gender`。
    回傳：原始資料 + 異常分數(anomaly_score) + 最終判定結果(predicted_label)。
    """


    supported_brackets = {
        "65-74歲",
        "75-84歲",
        "85歲以上",
    }

    if "age_bracket" not in features_dataframe.columns:
        raise ValueError("缺少年齡區間欄位")

    unsupported = ~features_dataframe["age_bracket"].isin(
        supported_brackets
    )

    if unsupported.any():
        raise ValueError(
            "目前族群模型僅適用於65歲以上照護對象，"
            "其他年齡區間需使用個人化分析流程"
        )

    result = features_dataframe.copy()
    encoded = encode_demographics(features_dataframe)
    
    scaled = bundle["scaler"].transform(encoded[bundle["feature_columns"]])
    scores = bundle["model"].score_samples(scaled)

    result["anomaly_score"] = scores
    result["predicted_label"] = ["normal" if s >= bundle["threshold"] else "abnormal" for s in scores]

    return result


def main() -> None:
    bundle = load_population_model()
    print(f"已載入族群模型（GMM，{bundle['n_components']}群，門檻={bundle['threshold']:.2f}）")

    # 示範一：從data/elderly_routes.csv真實累積的資料裡，挑一筆真實標記正常、
    # 一筆真實標記異常的紀錄，示範族群模型怎麼判斷剛加入、還沒有個人歷史資料
    # 的新長者——2026-09-22改用真實資料，不再手造假數字。這裡假裝這兩筆資料
    # 是「同一位新長者」冷啟動期間的兩天，藉此示範族群模型不用先知道這位
    # 長者屬於哪個型態，也能對新的一天資料判斷正不正常；實際上這兩筆是同一位
    # 真實虛擬長者（E001）在不同日期的真實紀錄，不是憑空編的數字。
    if not ELDERLY_ROUTES_PATH.exists():
        raise FileNotFoundError(f"找不到{ELDERLY_ROUTES_PATH}，無法示範一，請先確認資料夾完整")

    routes = load_daily_dataframe()

    demo_source_user = "E001"
    normal_candidates = routes[(routes["elder_id"] == demo_source_user) & (routes["expected_label"] == "normal")]
    abnormal_candidates = routes[
        (routes["elder_id"] == demo_source_user)
        & (routes["expected_label"] == "abnormal")
        & (routes["unknown_location_count"] > 0)
    ]

    demo_columns = ["age_bracket", "gender"] + FEATURE_COLUMNS
    demo_rows_list = []

    normal_row = normal_candidates.iloc[0]
    demo_rows_list.append(
        {
            "virtual_elder_id": f"{demo_source_user}（真實資料示範）",
            **normal_row[demo_columns].to_dict(),
            "說明": f"真實正常日紀錄（{normal_row['date']}，{normal_row['scenario']}）",
        }
    )

    abnormal_row = abnormal_candidates.iloc[0]
    demo_rows_list.append(
        {
            "virtual_elder_id": f"{demo_source_user}（真實資料示範）",
            **abnormal_row[demo_columns].to_dict(),
            "說明": f"真實異常日紀錄（{abnormal_row['date']}，{abnormal_row['scenario']}）",
        }
    )

    demo_rows = pd.DataFrame(demo_rows_list)

    result = classify_with_population_model(demo_rows, bundle)

    print(f"\n示範一：從data/elderly_routes.csv抽{demo_source_user}真實累積的兩筆資料（各一筆正常/異常），判斷結果：")
    print(result[["virtual_elder_id", "age_bracket", "gender", "說明", "anomaly_score", "predicted_label"]].to_string(index=False))

    # 示範二：同一套行為數字，換不同年齡區間，看判斷結果會不會不一樣
    same_behavior = {
        "virtual_elder_id": "年齡對照示範",
        "gender": "女",
        "departure_hour": 6.5,
        "total_distance_km": 3.8,
        "max_stay_minutes": 45,
        "route_deviation_m": 80,
        "unknown_location_count": 0,
        "outdoor_duration_minutes": 200,
    }

    age_comparison_rows = pd.DataFrame(
        [
            {**same_behavior, "age_bracket": "65-74歲"},
            {**same_behavior, "age_bracket": "75-84歲"},
            {**same_behavior, "age_bracket": "85歲以上"},
        ]
    )

    age_result = classify_with_population_model(age_comparison_rows, bundle)

    print("\n示範二：同樣的行為數字（走3.8公里、在外200分鐘），換不同年齡區間：")
    print(
        age_result[["age_bracket", "gender", "total_distance_km", "outdoor_duration_minutes", "anomaly_score", "predicted_label"]]
        .to_string(index=False)
    )
    print(
        "\n（同一套行為數字，年齡區間不同，判斷結果可能不一樣——實際印出的分數跟"
        "正常/異常結果，看上面表格為準，這裡不寫死結論，因為模型重新訓練後數字"
        "可能微調。重點是這個機制本身：同樣的行為，會依照這個人是誰，給出不同的"
        "正常/異常判斷。）"
    )

    print(
        "\n提醒：族群模型是給新長者冷啟動期間暫用的粗略基準，等長者累積夠自己的"
        "歷史資料後，仍要換成完全個人化的模型（見model/train.py）。年齡對行為範圍"
        "的調整倍率是我們自己假設的，還沒有真實資料驗證過。"
    )


if __name__ == "__main__":
    main()
