"""
示範：加上異常情境分類模型之後，異常通知文字會變成什麼樣子。

拿幾筆真實（合成）的異常紀錄，示範「原本的通知文字」（只靠z-score規則描述
偏離最大的1~2個特徵）跟「加上情境分類之後的通知文字」（多了一句「疑似OO」）
放在一起比較。

執行方式（在專案根目錄，需先跑過 model/train.py 跟 model/train_anomaly_classifier.py）：
    python model/demo_enhanced_notification.py
"""

import sys
from pathlib import Path

import joblib
import pandas as pd
from db_access import DB_PATH, load_daily_dataframe  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    FEATURE_COLUMNS,
    build_notification_text,
    build_reasons,
    classify_risk,
    compute_feature_zscores,
    count_repeated_places,
)

DATA_PATH = DB_PATH  # 每日特徵與模擬答案改放 cares.db
PERSONAL_MODEL_DIR = Path("models")
CLASSIFIER_PATH = Path("models/anomaly_classifier.pkl")

EXTENDED_COLUMNS = FEATURE_COLUMNS + ["repeated_place_count"]


def build_enhanced_notification_text(
    elder_id: str,
    date: str,
    reasons: list[str],
    risk_level: str,
    predicted_scenario: str,
    confidence: float,
) -> str:
    """在原本的通知文字裡，多加一句分類模型判斷的情境（信心不夠高就不講死）。

    不能直接在base_text上做字串取代——build_notification_text在
    「z-score規則沒挑出明顯單一特徵」時，會走另一種「無單一指標特別突出」的
    文字版本，不含「偵測到異常」這幾個字，字串取代會直接失效、悄悄漏掉分類
    結果，所以這裡改成直接重新組字串，兩種情況都會帶上情境判斷。
    """

    scenario_note = f"，疑似「{predicted_scenario}」（信心{confidence:.0%}）" if confidence >= 0.5 else ""

    if not reasons:
        return (
            f"{elder_id} {date}：整體行為模式與平常不同{scenario_note}"
            f"（{risk_level}），無單一指標特別突出，建議留意。"
        )

    reason_text = "；".join(reasons)
    return f"{elder_id} {date}：偵測到異常{scenario_note}（{risk_level}）— {reason_text}"


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"找不到{DATA_PATH}（請先跑 python convert.py）")

    if not CLASSIFIER_PATH.exists():
        raise FileNotFoundError(
            f"找不到{CLASSIFIER_PATH}（請先跑 python model/train_anomaly_classifier.py）"
        )

    dataframe = load_daily_dataframe()
    classifier_bundle = joblib.load(CLASSIFIER_PATH)

    # 每個長者各挑2筆不同情境的異常紀錄來示範
    demo_rows = (
        dataframe[dataframe["expected_label"] == "abnormal"]
        .groupby("elder_id")
        .apply(lambda g: g.drop_duplicates("scenario").head(2))
        .reset_index(drop=True)
    )

    for elder_id, group in demo_rows.groupby("elder_id"):
        personal_model_path = PERSONAL_MODEL_DIR / f"{elder_id}_model.pkl"

        if not personal_model_path.exists():
            print(f"（找不到{elder_id}的個人模型，略過）")
            continue

        personal_bundle = joblib.load(personal_model_path)
        normal_stats = personal_bundle["normal_stats"]

        print("\n" + "=" * 70)
        print(f"長者：{elder_id}")
        print("=" * 70)

        for _, row in group.iterrows():
            features = row[FEATURE_COLUMNS]
            z_row = compute_feature_zscores(features.to_frame().T, normal_stats).iloc[0]

            reasons = build_reasons(row, z_row, normal_stats)
            risk_level = classify_risk(row, z_row)

            # 情境分類模型判斷
            extended_features = row[FEATURE_COLUMNS].copy()
            extended_features["repeated_place_count"] = count_repeated_places(row["visited_places"])
            scaled = classifier_bundle["scaler"].transform(
                extended_features[EXTENDED_COLUMNS].to_frame().T
            )
            predicted_scenario = classifier_bundle["model"].predict(scaled)[0]
            confidence = classifier_bundle["model"].predict_proba(scaled).max()

            old_text = build_notification_text(elder_id, row["date"], reasons, risk_level)
            new_text = build_enhanced_notification_text(
                elder_id, row["date"], reasons, risk_level, predicted_scenario, confidence
            )

            print(f"\n【真實情境：{row['scenario']}】（分類模型判斷：{predicted_scenario}，信心{confidence:.0%}）")
            print(f"原本的通知：{old_text}")
            print(f"加強後通知：{new_text}")


if __name__ == "__main__":
    main()
