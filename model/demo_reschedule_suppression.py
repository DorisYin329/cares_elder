"""
示範：改期抑制規則（批次版）套用前後，風險等級跟通知文字會有什麼變化。

背景見 common.py 裡 suppress_risk_for_familiar_routine() 上方的說明。這支
腳本拿幾筆不同情境的異常紀錄，示範「原本的風險等級」vs「套用改期抑制規則
後的風險等級」放在一起比較，特別挑了「停留過久」（會降級）跟「前往陌生
地點」（安全硬規則、不會降級，即使情境分類器信心很高）兩種情況，證明
安全門檻沒有被繞過。

執行方式（在專案根目錄，需先跑過 model/train.py 跟 model/train_anomaly_classifier.py）：
    python model/demo_reschedule_suppression.py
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
    suppress_risk_for_familiar_routine,
)

DATA_PATH = DB_PATH  # 每日特徵與模擬答案改放 cares.db
PERSONAL_MODEL_DIR = Path("models")
CLASSIFIER_PATH = Path("models/anomaly_classifier.pkl")

EXTENDED_COLUMNS = FEATURE_COLUMNS + ["repeated_place_count"]

# 每種情境示範一筆，特別把「前往陌生地點」放進來，證明安全硬規則不會被繞過
DEMO_SCENARIOS = ["停留過久", "行走距離突然增加", "路線偏移", "前往陌生地點", "凌晨外出"]


def main() -> None:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"找不到{DATA_PATH}（請先跑 python convert.py）")

    if not CLASSIFIER_PATH.exists():
        raise FileNotFoundError(
            f"找不到{CLASSIFIER_PATH}（請先跑 python model/train_anomaly_classifier.py）"
        )

    dataframe = load_daily_dataframe()
    classifier_bundle = joblib.load(CLASSIFIER_PATH)

    for elder_id, user_group in dataframe.groupby("elder_id"):
        personal_model_path = PERSONAL_MODEL_DIR / f"{elder_id}_model.pkl"

        if not personal_model_path.exists():
            continue

        normal_stats = joblib.load(personal_model_path)["normal_stats"]

        matched_rows = []
        for scenario in DEMO_SCENARIOS:
            matches = user_group[
                (user_group["scenario"] == scenario) & (user_group["expected_label"] == "abnormal")
            ]
            if not matches.empty:
                matched_rows.append(matches.iloc[0])

        if not matched_rows:
            continue

        print("\n" + "=" * 78)
        print(f"長者：{elder_id}")
        print("=" * 78)

        for row in matched_rows:
            features = row[FEATURE_COLUMNS]
            z_row = compute_feature_zscores(features.to_frame().T, normal_stats).iloc[0]

            reasons = build_reasons(row, z_row, normal_stats)
            original_risk = classify_risk(row, z_row)

            extended_features = row[FEATURE_COLUMNS].copy()
            extended_features["repeated_place_count"] = count_repeated_places(row["visited_places"])
            scaled = classifier_bundle["scaler"].transform(
                extended_features[EXTENDED_COLUMNS].to_frame().T
            )
            predicted_scenario = classifier_bundle["model"].predict(scaled)[0]
            confidence = classifier_bundle["model"].predict_proba(scaled).max()

            adjusted_risk, note = suppress_risk_for_familiar_routine(
                row, original_risk, predicted_scenario, confidence
            )

            original_text = build_notification_text(elder_id, row["date"], reasons, original_risk)
            adjusted_text = build_notification_text(elder_id, row["date"], reasons, adjusted_risk) + note

            print(f"\n【真實情境：{row['scenario']}】（分類模型判斷：{predicted_scenario}，信心{confidence:.0%}）")
            print(f"套用前：{original_text}")
            print(f"套用後：{adjusted_text}")
            print(f"→ {'有降級' if adjusted_risk != original_risk else '維持原風險等級（安全考量優先，不降級）'}")


if __name__ == "__main__":
    main()
