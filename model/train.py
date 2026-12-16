import shutil
import sys
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from db_access import DB_PATH, load_daily_dataframe, register_model, save_daily_results  # noqa: E402
from notify_db import write_batch_notifications  # noqa: E402
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

from common import (
    FEATURE_COLUMNS,
    LATE_NIGHT_HOUR,
    build_notification_text,
    build_reasons,
    classify_risk,
    compute_consecutive_abnormal_days,
    compute_feature_zscores,
    compute_normal_stats,
    check_against_type_priority_ranges,
    count_repeated_places,
    detect_familiar_routine_signal,
    escalate_risk_for_streak,
    load_realtime_alerts,
    load_registered_reschedules,
    merge_notification_with_realtime_alert,
    suppress_risk_for_familiar_routine,
    suppress_risk_for_registered_reschedule,
)
from cold_start_type_db import get_type_priority
from population_profiles import POPULATION_RANGES


# =========================================================
# 路徑設定
# =========================================================

DATA_PATH = DB_PATH  # 每日特徵與模擬答案改放 cares.db
MODEL_DIR = Path("models")
RESULT_PATH = Path("data/results/training_results_v2.csv")
VALIDATION_RESULT_PATH = Path("data/results/validation_results.csv")

# 改期抑制規則（見common.suppress_risk_for_familiar_routine()）要接上這裡的
# 正式通知流程，需要異常情境分類模型——這支模型是train_anomaly_classifier.py
# 訓練出來的，依README的執行順序，train.py會先跑一次，這時候還沒有這個檔案，
# 是正常現象，不是bug；等train_anomaly_classifier.py跑完後，重新跑一次
# train.py，正式的通知文字就會套用改期抑制規則。
ANOMALY_CLASSIFIER_PATH = Path("models/anomaly_classifier.pkl")


# 用「訓練用的正常資料自己的分數分布」來校準門檻：
# 只有低於這個百分位數的分數才判定為異常，不用套件內建的判斷方式。
THRESHOLD_PERCENTILE = 5

# GMM要拆成幾群「正常樣子」——現在一人多型態之後，一個人自己的正常資料裡
# 本來就混著好幾種型態（例如主要是散步型，偶爾市場採買、偶爾在家），
# 用GMM抓出這幾群，比用單一群體的IsolationForest更準（實測召回率從
# 32%提升到100%，正確率77.5%→90%，見README紀錄）。
GMM_MAX_COMPONENTS = 3

# 驗證用：把每位長者的資料依日期切開，最後這個比例的天數完全不給模型看，
# 只拿來測試「沒看過的新資料」判斷得準不準，避免拿訓練時看過的資料自己考自己。
TEST_RATIO = 0.2

# 個人正常資料少於這個天數 → 走型態優先序冷啟動路徑，不訓練個人GMM
# （跟下方MIN_NORMAL_FOR_SPLIT及冷啟動天數實驗的20天一致）
COLD_START_MIN_NORMAL_DAYS = 20

# 用來訓練/校準門檻的最少「正常資料」筆數，測試切分後低於這個數字就不切分，
# 直接fallback回舊的「全部資料回測」方式，並印出警告
MIN_NORMAL_FOR_SPLIT = 20


def validate_dataframe(dataframe: pd.DataFrame) -> None:
    """檢查 CSV 是否包含必要欄位。"""

    required_columns = [
        "elder_id",
        "date",
        "expected_label",
        *FEATURE_COLUMNS,
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in dataframe.columns
    ]

    if missing_columns:
        raise ValueError(
            f"CSV 缺少必要欄位：{missing_columns}"
        )

    invalid_labels = dataframe[
        ~dataframe["expected_label"].isin(["normal", "abnormal"])
    ]

    if not invalid_labels.empty:
        raise ValueError(
            "expected_label 只能填 normal 或 abnormal"
        )

    for column in FEATURE_COLUMNS:
        dataframe[column] = pd.to_numeric(
            dataframe[column],
            errors="coerce",
        )

    missing_numeric = dataframe[FEATURE_COLUMNS].isnull().sum()

    if missing_numeric.sum() > 0:
        problem_columns = missing_numeric[
            missing_numeric > 0
        ].to_dict()

        raise ValueError(
            f"下列數值欄位有空值或非數字內容：{problem_columns}"
        )


def _fit_gmm(normal_features: pd.DataFrame):
    """用「正常資料」訓練一個GMM，並用這批正常資料自己的分數分布校準門檻。

    GMM（高斯混合模型）會自己把正常資料拆成幾群「正常的樣子」，不用事先告訴它
    今天算哪個型態——這對「一人多型態」的資料特別重要，因為同一個人的正常資料
    裡本來就混著好幾種型態，用單一群體的方法（例如IsolationForest）容易把
    「只是換了一種正常型態」誤判成異常，GMM能個別認識每一種型態，判斷才準。
    """

    scaler = StandardScaler()
    scaled_normal_features = scaler.fit_transform(normal_features)

    # 群數不超過GMM_MAX_COMPONENTS，也不超過資料量能撐起的群數（避免資料太少時
    # 群數比資料還多，訓練不穩定）
    n_components = min(GMM_MAX_COMPONENTS, max(1, len(scaled_normal_features) // 15))

    model = GaussianMixture(
        n_components=n_components,
        random_state=42,
        reg_covar=1e-3,
    )
    model.fit(scaled_normal_features)

    train_scores = model.score_samples(scaled_normal_features)
    threshold = np.percentile(train_scores, THRESHOLD_PERCENTILE)

    return scaler, model, threshold


def _predict_scenario(row: pd.Series, classifier_bundle: dict) -> tuple[str | None, float | None]:
    """用異常情境分類模型判斷這筆異常比較像哪種情境，回傳(情境, 信心度)。"""

    base_columns = [c for c in classifier_bundle["feature_columns"] if c != "repeated_place_count"]
    extended_features = row[base_columns].copy()
    extended_features["repeated_place_count"] = count_repeated_places(row.get("visited_places", ""))
    scaled = classifier_bundle["scaler"].transform(
        extended_features[classifier_bundle["feature_columns"]].to_frame().T
    )
    predicted_scenario = classifier_bundle["model"].predict(scaled)[0]
    confidence = classifier_bundle["model"].predict_proba(scaled).max()
    return predicted_scenario, float(confidence)


def _score_dataframe(
    elder_id: str,
    dataframe: pd.DataFrame,
    scaler: StandardScaler,
    model: GaussianMixture,
    threshold: float,
    normal_stats: dict,
    classifier_bundle: dict | None = None,
    registered_reschedules: dict[tuple[str, str], dict] | None = None,
    realtime_alerts: dict[tuple[str, str], dict] | None = None,
) -> pd.DataFrame:
    """用已經訓練好的模型，對一批資料做判斷、算原因／風險等級／是否判對。

    classifier_bundle是異常情境分類模型（train_anomaly_classifier.py訓練出來
    的），有給的話，異常那天會多判斷一次情境、套用改期抑制規則（見
    common.suppress_risk_for_familiar_routine()）；沒有給（例如還沒訓練過）
    就跳過這一層，行為跟原本完全一樣，不影響其他判斷邏輯。

    registered_reschedules是家屬明確登記過的
    {(elder_id, date): {"note", "expected_place", "expected_time_window"}, ...}
    字典（見common.load_registered_reschedules()），有登記且沒踩安全硬規則
    的那天，會檢查登記內容跟實際行為是否一致（見
    common.check_reschedule_consistency()）：一致就直接完全抑制（不只降
    一級），比單靠分類器信心度猜的覆蓋率更完整；如果家屬有填結構化欄位
    但兜不起來，改成只降一級、仍會通知，避免登記內容本身有誤時被完全
    蓋掉；沒給、這天沒登記、或登記只有文字備註沒有結構化欄位，就維持
    原本行為不變。

    realtime_alerts是當天已經觸發過即時位置判斷推播警示的
    {(elder_id, date): {"alert_time", "distance_from_home_km", "reason"}, ...}
    字典（見common.load_realtime_alerts()）。有給且這天有紀錄時，最終的
    通知文字會套用common.merge_notification_with_realtime_alert()改寫，
    避免同一件事讓家屬收到「聽起來像獨立事件」的兩次通知；沒給或這天
    沒有即時警示紀錄，就維持原本行為不變。
    """

    features = dataframe[FEATURE_COLUMNS]
    scaled_features = scaler.transform(features)
    anomaly_scores = model.score_samples(scaled_features)

    # 分數（GMM的log-likelihood，越高越像正常）低於校準門檻才判定為異常
    predictions = np.where(anomaly_scores < threshold, -1, 1)

    result_dataframe = dataframe.copy()

    # 1 代表正常，-1 代表異常（我們自己定義的判斷結果，不是套件內建輸出）
    result_dataframe["model_result"] = predictions
    result_dataframe["predicted_label"] = result_dataframe["model_result"].map(
        {1: "normal", -1: "abnormal"}
    )
    result_dataframe["anomaly_score"] = anomaly_scores

    # 安全硬規則獨立於 GMM 預測結果
    safety_mask = (
     (result_dataframe["unknown_location_count"] > 0)
     | (
         result_dataframe["departure_hour"]
         < LATE_NIGHT_HOUR
     )
    )

    result_dataframe.loc[
        safety_mask, "predicted_label"
    ] = "abnormal"

    z_scores_all = compute_feature_zscores(
        features, normal_stats
    )

    # 連續異常天數：要用日期順序算「連續」，所以在這裡先算好，跟單日的
    # reason／risk_level分開處理——這一層只看predicted_label的連續模式，
    # 不管單日z-score多大多小。
    consecutive_days_series = compute_consecutive_abnormal_days(result_dataframe)

    reason_list = []
    risk_level_list = []
    notification_text_list = []
    consecutive_days_list = []
    # 這3欄是給llm_daily_summary.py用的：把「這天有沒有疑似熟悉例行模式」
    # 的判斷結果存下來，讓每日摘要能直接讀，不用自己重新跑一次分類模型，
    # 也才能講出「原本考慮降級」這種脈絡，即使最後被升級規則蓋掉也一樣。
    predicted_scenario_list = []
    scenario_confidence_list = []
    familiar_routine_suspected_list = []
    registered_reschedule_list = []
    realtime_alert_merged_list = []
    suppressed_level_list = []   # 登記完全抑制前原本的風險等級（給通知流程：其他家屬仍要通知）
    suppressed_text_list = []
    registered_reschedules = registered_reschedules or {}
    realtime_alerts = realtime_alerts or {}

    for row_index in result_dataframe.index:
        row = result_dataframe.loc[row_index]
        z_row = z_scores_all.loc[row_index]
        consecutive_days = int(consecutive_days_series.loc[row_index])

        predicted_scenario, confidence = None, None
        suppressed_level, suppressed_text = None, None
        familiar_routine_suspected = False
        reschedule_key = (str(row["elder_id"]), str(row["date"]))
        is_registered = reschedule_key in registered_reschedules
        registered_info = registered_reschedules.get(reschedule_key) if is_registered else None

        safety_reasons = []

        if (
            pd.notna(row["unknown_location_count"])
            and row["unknown_location_count"] > 0
        ):
            safety_reasons.append("出現陌生地點")

        if (
            pd.notna(row["departure_hour"])
            and row["departure_hour"] < LATE_NIGHT_HOUR
        ):
            safety_reasons.append("凌晨外出")

        if safety_reasons:

            reasons = safety_reasons
            risk_level = "高風險"

            notification_text = build_notification_text(
                elder_id,
                row["date"],
                reasons,
                risk_level,
                consecutive_days
            )

        elif row["predicted_label"] == "abnormal":
            reasons = build_reasons(row, z_row, normal_stats)
            risk_level = classify_risk(row, z_row)

            suppress_note = ""
            registered_override = False
            level_before_registered = None

            if classifier_bundle is not None:
                predicted_scenario, confidence = _predict_scenario(row, classifier_bundle)
                familiar_routine_suspected = detect_familiar_routine_signal(
                    row, predicted_scenario, confidence
                )
                risk_level, suppress_note = suppress_risk_for_familiar_routine(
                    row, risk_level, predicted_scenario, confidence
                )

            if is_registered:
                # 家屬明確登記過，比單靠分類器信心度猜的統計代理指標更有把握，
                # 不管上面統計代理指標有沒有出手，這裡都再檢查一次能不能完全
                # 抑制（覆蓋範圍比統計代理指標廣，不限「停留過久／距離增加」
                # 這兩種情境）。
                new_level, registered_note = suppress_risk_for_registered_reschedule(
                    row, risk_level, is_registered, registered_info
                )
                if new_level != risk_level:
                    level_before_registered = risk_level
                    risk_level = new_level
                    suppress_note = registered_note
                    registered_override = True

            level_before_escalation = risk_level
            risk_level = escalate_risk_for_streak(risk_level, consecutive_days)

            if suppress_note and risk_level != level_before_escalation:
                # 改期抑制（不管是統計猜測降級，還是家屬登記完全抑制）才剛
                # 調整完風險等級，馬上又被連續異常天數規則升級回去——持續
                # 發生的安全疑慮優先，原本的說明已經不準確，換成講清楚「為
                # 什麼原本要抑制又被升回來」，比原封不動印出舊說明更不容易
                # 誤導家屬。
                if registered_override:
                    suppress_note = f"（家屬已登記今天改期，但已連續{consecutive_days}天異常，仍維持{risk_level}）"
                else:
                    suppress_note = f"（疑似平常的例行活動，但已連續{consecutive_days}天異常，仍維持{risk_level}）"

            if registered_override and risk_level == "正常":
                # 完全抑制成功：家屬已經明確知情，不需要再附上原因說明，
                # 也不產生任何通知文字，跟真正的正常日待遇一致。
                suppressed_level = level_before_registered
                suppressed_text = build_notification_text(
                    elder_id, row["date"], reasons, level_before_registered, consecutive_days
                )
                reasons = []
                notification_text = ""
            else:
                notification_text = build_notification_text(
                    elder_id, row["date"], reasons, risk_level, consecutive_days
                ) + suppress_note
        else:
            reasons = []
            risk_level = "正常"
            notification_text = ""
            consecutive_days = 0

        realtime_alert = realtime_alerts.get(reschedule_key)
        if realtime_alert is not None:
            # 不管這天原本是不是異常、原本有沒有要發通知，只要稍早已經有
            # 即時位置判斷的推播警示紀錄，就在這裡統一做最後一層調整，
            # 避免同一件事讓家屬收到兩次「聽起來像獨立事件」的通知，也
            # 避免即時警示發出去之後完全沒有下文。
            notification_text = merge_notification_with_realtime_alert(
                notification_text, risk_level, realtime_alert
            )

        reason_list.append("；".join(reasons))
        risk_level_list.append(risk_level)
        notification_text_list.append(notification_text)
        consecutive_days_list.append(consecutive_days)
        predicted_scenario_list.append(predicted_scenario)
        scenario_confidence_list.append(confidence)
        familiar_routine_suspected_list.append(familiar_routine_suspected)
        registered_reschedule_list.append(is_registered)
        realtime_alert_merged_list.append(realtime_alert is not None)
        suppressed_level_list.append(suppressed_level)
        suppressed_text_list.append(suppressed_text)

    result_dataframe["reason"] = reason_list
    result_dataframe["risk_level"] = risk_level_list
    result_dataframe["notification_text"] = notification_text_list
    result_dataframe["consecutive_abnormal_days"] = consecutive_days_list
    result_dataframe["predicted_scenario"] = predicted_scenario_list
    result_dataframe["scenario_confidence"] = scenario_confidence_list
    result_dataframe["familiar_routine_suspected"] = familiar_routine_suspected_list
    result_dataframe["registered_reschedule"] = registered_reschedule_list
    result_dataframe["realtime_alert_merged"] = realtime_alert_merged_list
    result_dataframe["suppressed_risk_level"] = suppressed_level_list
    result_dataframe["suppressed_notification_text"] = suppressed_text_list

    if "expected_label" in result_dataframe.columns:
        result_dataframe["prediction_correct"] = (
            result_dataframe["expected_label"]
            == result_dataframe["predicted_label"]
        ).where(
            result_dataframe["expected_label"].notna()
        )
    else:
        result_dataframe["prediction_correct"] = pd.NA

    return result_dataframe


def _score_cold_start(elder_id: str, dataframe: pd.DataFrame, type_profile: dict) -> pd.DataFrame:
    """冷啟動路徑：個人資料不足以訓練GMM時，改用入住訪談LLM分類出的型態優先序，
    逐日比對族群範圍（check_against_type_priority_ranges，疑似第6型態自動放寬）。

    規則（第一版，門檻為暫定假設，待主管確認）：
    - 超出前3名型態的範圍 → predicted_label=abnormal，預設「低風險」
      （還沒有個人基準，只憑族群範圍，不宜一開始就大聲示警）；
    - 安全硬規則維持：有陌生地點或凌晨外出 → 高風險；
    - 連續異常達門檻 → 沿用escalate_risk_for_streak升為高風險；
    - 不套用改期抑制與即時警示合併（這些依賴個人基準／分類器，冷啟動期先不做）。
    """

    result = dataframe.assign(_d=pd.to_datetime(dataframe["date"])).sort_values("_d").drop(columns="_d").reset_index(drop=True)
    labels, reasons, risks, texts = [], [], [], []


    for _, row in result.iterrows():
    
     # 安全硬規則優先於族群範圍判斷
     safety_reasons = []

     if (
         pd.notna(row["unknown_location_count"])
          and row["unknown_location_count"] > 0
     ):
            safety_reasons.append("出現陌生地點")
    
     if (
            pd.notna(row["departure_hour"])
            and row["departure_hour"] < LATE_NIGHT_HOUR
     ):
            safety_reasons.append("凌晨外出")

     if safety_reasons:
         labels.append("abnormal")
         reasons.append("、".join(safety_reasons))
         continue

     # 保留原本的族群範圍判斷
     in_range, reason = check_against_type_priority_ranges(
         {key: row[key] for key in FEATURE_COLUMNS},
         type_profile["type_profile"],
         POPULATION_RANGES,
         widen_tolerance=bool(
             type_profile["is_new_type_candidate"]
         ),
     )

     labels.append("normal" if in_range else "abnormal")
     reasons.append("" if in_range else reason)


    result["predicted_label"] = labels
    result["consecutive_abnormal_days"] = compute_consecutive_abnormal_days(result)

    for (_, row), label, reason in zip(result.iterrows(), labels, reasons):
        if label == "normal":
            risks.append("正常")
            texts.append("")
            continue

        has_unknown_location = (
            pd.notna(row["unknown_location_count"])
            and row["unknown_location_count"] > 0
        )

        has_late_night_departure = (
            pd.notna(row["departure_hour"])
            and row["departure_hour"] < LATE_NIGHT_HOUR
        )

        if has_unknown_location or has_late_night_departure:
            risk = "高風險"
        else:
            risk = "低風險"
        
        risk = escalate_risk_for_streak(risk, int(row["consecutive_abnormal_days"]))
        risks.append(risk)
        texts.append(
            build_notification_text(
                elder_id, row["date"], [reason], risk, int(row["consecutive_abnormal_days"])
            )
        )

    result["risk_level"] = risks
    result["reason"] = reasons
    result["notification_text"] = texts
    result["analysis_path"] = "cold_start_type_priority"
    if "expected_label" in result.columns:
        result["prediction_correct"] = (
            result["expected_label"].notna()
            & (
                result["expected_label"]
                == result["predicted_label"]
            )
        ).where(result["expected_label"].notna())
    else:
        result["prediction_correct"] = pd.NA
    
    return result


def _print_metrics(label: str, result_dataframe: pd.DataFrame) -> None:
    accuracy = result_dataframe["prediction_correct"].mean()

    print(f"\n【{label}】正確率：{accuracy:.2%}（{len(result_dataframe)}筆）")
    print("混淆矩陣（列＝實際，欄＝AI判斷；順序 normal, abnormal）：")
    print(
        confusion_matrix(
            result_dataframe["expected_label"],
            result_dataframe["predicted_label"],
            labels=["normal", "abnormal"],
        )
    )
    print(
        classification_report(
            result_dataframe["expected_label"],
            result_dataframe["predicted_label"],
            labels=["normal", "abnormal"],
            zero_division=0,
        )
    )



def count_normal_days(dataframe: pd.DataFrame) -> int:
    """計算具有完整數值特徵的不同正常日期數量。"""

    normal = dataframe[
        dataframe["expected_label"] == "normal"
    ].copy()

    if normal.empty:
        return 0

    features = normal[FEATURE_COLUMNS].apply(
        pd.to_numeric, errors="coerce"
    )

    valid_features = np.isfinite(features).all(axis=1)

    dates = pd.to_datetime(
        normal["date"], errors="coerce"
    ).dt.normalize()

    return int(
        dates[valid_features].dropna().nunique()
    )


class ObservationPeriodError(ValueError):
    """尚未具備適用的分析基準，需繼續累積個人資料。"""
    pass

def train_user_model(
    elder_id: str,
    user_dataframe: pd.DataFrame,
    classifier_bundle: dict | None = None,
    registered_reschedules: dict[tuple[str, str], dict] | None = None,
    realtime_alerts: dict[tuple[str, str], dict] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame | None]:
    """
    為單一長者訓練模型，回傳 (正式回測結果, 驗證結果)。

    正式模型（存進 models/*.pkl 給網頁應用實際使用）用「全部正常資料」訓練，
    盡量學到最完整的個人日常基準；「正式回測結果」是拿這個模型對全部資料
    （含訓練時看過的正常資料）打分數，數字會偏樂觀，只能當參考。

    「驗證結果」才是誠實的準確率：把資料依日期切開，最後 TEST_RATIO 這一段
    完全不給模型看，另外訓練一個「驗證用模型」，只用來測沒看過的資料，
    這個數字才適合拿去跟正式模型的表現放在一起討論、報告給主管看。
    """

    print("\n" + "=" * 60)
    print(f"開始訓練長者：{elder_id}")
    print("=" * 60)

    user_dataframe = user_dataframe.sort_values("date").reset_index(drop=True)

    
    normal_dataframe = user_dataframe[
        user_dataframe["expected_label"] == "normal"
    ].copy()
    
    abnormal_dataframe = user_dataframe[
        user_dataframe["expected_label"] == "abnormal"
    ].copy()

    # 排除無效數值特徵
    numeric_features = normal_dataframe[FEATURE_COLUMNS].apply(
        pd.to_numeric, errors="coerce"
    )

    valid_mask = np.isfinite(numeric_features).all(axis=1)

    normal_dataframe = normal_dataframe.loc[valid_mask].copy()
    normal_dataframe[FEATURE_COLUMNS] = numeric_features.loc[valid_mask]

    # 排除無效日期
    normal_dataframe["_normal_date"] = pd.to_datetime(
        normal_dataframe["date"], errors="coerce"
    ).dt.normalize()

    normal_dataframe = normal_dataframe.dropna(
        subset=["_normal_date"]
    )

    # 同一天只保留一筆正常資料
    normal_dataframe = (
        normal_dataframe
        .drop_duplicates(subset=["_normal_date"], keep="last")
        .drop(columns=["_normal_date"])
    )

    normal_days = count_normal_days(normal_dataframe)


    print(f"全部資料：{len(user_dataframe)} 筆")
    print(f"正常資料：{len(normal_dataframe)} 筆")
    print(f"異常資料：{len(abnormal_dataframe)} 筆")

    
    print(f"有效正常日數：{normal_days} 天")

    if normal_days < COLD_START_MIN_NORMAL_DAYS:

        # 目前高齡族群基準不適用於40～64歲照護對象
        supported_brackets = {
            "65-74歲",
            "75-84歲",
            "85歲以上",
        }

        if (
            "age_bracket" not in user_dataframe.columns
            or not user_dataframe["age_bracket"]
            .isin(supported_brackets).all()
        ):
            raise ObservationPeriodError(
                f"目前累積 {normal_days}/"
                f"{COLD_START_MIN_NORMAL_DAYS} 個有效正常日，"
                "尚無適用的族群基準，繼續觀察生活習慣。"
            )

        type_profile = get_type_priority(elder_id)

        if type_profile is not None:
            from population_profiles import POPULATION_RANGES

            primary_type = type_profile.get("type_profile", {} ).get("primary_type")

            # 主要生活型態尚未建立正式族群基準
            if primary_type not in POPULATION_RANGES:
                raise ObservationPeriodError(
                    f"主要生活型態「{primary_type}」"
                    "尚無適用的族群基準，"
                    f"目前累積 {normal_days}/"
                    f"{COLD_START_MIN_NORMAL_DAYS} 個有效正常日，"
                    "繼續觀察生活習慣。"
                )

            return _score_cold_start(
                elder_id,
                user_dataframe,
                type_profile
            ), None

        raise ValueError(
            f"{elder_id} 目前只有 {normal_days} 個正常日，"
            "且尚未完成入住訪談，暫不訓練個人化 GMM。"
        )


    # -----------------------------------------------------
    # A. 驗證：依日期切成train/test，test是模型完全沒看過的資料
    # -----------------------------------------------------

    unique_dates = sorted(user_dataframe["date"].unique())
    cutoff_index = int(len(unique_dates) * (1 - TEST_RATIO))
    train_dates = set(unique_dates[:cutoff_index])
    test_dates = set(unique_dates[cutoff_index:])

    train_dataframe = user_dataframe[user_dataframe["date"].isin(train_dates)]
    test_dataframe = user_dataframe[user_dataframe["date"].isin(test_dates)]

    train_normal = normal_dataframe[normal_dataframe["date"].isin(train_dates)].copy()

    validation_result = None

    if len(train_normal) < MIN_NORMAL_FOR_SPLIT or test_dataframe.empty:
        print(
            f"警告：{elder_id} 訓練期的正常資料只有 {len(train_normal)} 筆，"
            "不足以另外切一份驗證用資料，這次跳過驗證、只看正式回測結果。"
        )
    else:
        val_normal_stats = compute_normal_stats(train_normal[FEATURE_COLUMNS])
        val_scaler, val_model, val_threshold = _fit_gmm(
            train_normal[FEATURE_COLUMNS]
        )

        print(
            f"驗證切分：{len(train_dates)}天訓練（正常{len(train_normal)}筆）／"
            f"{len(test_dates)}天完全沒看過的測試期"
        )

        validation_result = _score_dataframe(
            elder_id, test_dataframe, val_scaler, val_model, val_threshold, val_normal_stats,
            classifier_bundle, registered_reschedules, realtime_alerts,
        )
        _print_metrics("驗證（模型沒看過的測試期資料）", validation_result)

    # -----------------------------------------------------
    # B. 正式模型：用全部正常資料訓練，存檔給網頁應用實際使用
    # -----------------------------------------------------

    normal_stats = compute_normal_stats(normal_dataframe[FEATURE_COLUMNS])
    scaler, model, threshold = _fit_gmm(normal_dataframe[FEATURE_COLUMNS])

    print(
        f"\n正式模型門檻校準：以全部正常資料第 {THRESHOLD_PERCENTILE} 百分位數 "
        f"作為判斷門檻 -> {threshold:.6f}"
    )

    result_dataframe = _score_dataframe(
        elder_id, user_dataframe, scaler, model, threshold, normal_stats, classifier_bundle,
        registered_reschedules, realtime_alerts,
    )
    _print_metrics("正式回測（含訓練時看過的正常資料，僅供參考，數字會偏樂觀）", result_dataframe)

    print("\n異常通知範例（給家屬看的文字）：")
    abnormal_predicted = result_dataframe[result_dataframe["predicted_label"] == "abnormal"]

    if abnormal_predicted.empty:
        print("（本次沒有被判定為異常的資料）")
    else:
        for _, row in abnormal_predicted.iterrows():
            print(f"[{row['risk_level']}] {row['notification_text']}")

    # -----------------------------------------------------
    # C. 儲存該長者的正式模型
    # -----------------------------------------------------

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODEL_DIR / f"{elder_id}_model.pkl"

    joblib.dump(
        {
            "elder_id": elder_id,
            "model": model,
            "scaler": scaler,
            "feature_columns": FEATURE_COLUMNS,
            "threshold": threshold,
            "threshold_percentile": THRESHOLD_PERCENTILE,
            "normal_stats": normal_stats,
        },
        model_path,
    )

    print(f"模型已儲存：{model_path}")

    # 登記進 model_registry：留一份帶時間的版本檔，登記的路徑指向它（舊版本不被覆蓋）
    if "--no-db" not in sys.argv:
        versioned_path = MODEL_DIR / f"{elder_id}_model_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pkl"
        shutil.copy2(model_path, versioned_path)
        validation_accuracy = (
            validation_result["prediction_correct"].mean() if validation_result is not None else None
        )
        register_model(
            elder_id, len(normal_dataframe), threshold, getattr(model, "n_components", None),
            versioned_path.as_posix(), validation_accuracy,
        )
        print(f"模型版本已登記：{versioned_path.name}")

    print("\n模型判定最異常的 3 筆資料：")
    display_columns = ["date", *FEATURE_COLUMNS, "expected_label", "predicted_label", "anomaly_score"]
    print(
        result_dataframe.sort_values("anomaly_score")[display_columns]
        .head(3)
        .to_string(index=False)
    )

    return result_dataframe, validation_result


def main() -> None:
    """讀取五位長者資料，逐人訓練模型。"""

    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"找不到資料檔案：{DATA_PATH.resolve()}"
        )

    dataframe = load_daily_dataframe()

    validate_dataframe(dataframe)

    classifier_bundle = None
    if ANOMALY_CLASSIFIER_PATH.exists():
        classifier_bundle = joblib.load(ANOMALY_CLASSIFIER_PATH)
        print(f"已載入異常情境分類模型：{ANOMALY_CLASSIFIER_PATH}，正式通知文字會套用改期抑制規則")
    else:
        print(
            f"（找不到{ANOMALY_CLASSIFIER_PATH}，這次不會套用改期抑制規則——"
            "先跑 python model/train_anomaly_classifier.py 再重跑一次這支程式就會補上）"
        )

    registered_reschedules = load_registered_reschedules()
    if registered_reschedules:
        print(f"已載入家屬登記的改期紀錄：{len(registered_reschedules)}筆，符合條件的那幾天會完全抑制通知")
    else:
        print("（沒有家屬登記的改期紀錄，只靠統計代理指標當保底，見docs/reschedule_and_realtime.md）")

    realtime_alerts = load_realtime_alerts()
    if realtime_alerts:
        print(f"已載入即時位置判斷的推播警示紀錄：{len(realtime_alerts)}筆，符合的那幾天通知文字會改成接續即時警示的語氣")
    else:
        print("（沒有即時位置判斷的推播警示紀錄，批次通知照舊不做調整，見docs/reschedule_and_realtime.md）")

    elder_ids = dataframe["elder_id"].unique()

    print(f"讀取成功，共有 {len(dataframe)} 筆資料")
    print(f"長者人數：{len(elder_ids)}")
    print(f"長者編號：{list(elder_ids)}")

    all_results = []
    all_validation_results = []
    observing_elders = []
    failed_elders = []

    for elder_id, user_dataframe in dataframe.groupby(
        "elder_id"
    ):
        user_dataframe = user_dataframe.copy()

        try:
            result_dataframe, validation_result = train_user_model(
                str(elder_id),
                user_dataframe,
                classifier_bundle,
                registered_reschedules,
                realtime_alerts,
            )

            all_results.append(result_dataframe)

            if validation_result is not None:
                all_validation_results.append(validation_result)

        except ObservationPeriodError as error:
            observing_elders.append(str(elder_id))
            print(f"\n{elder_id} 生活習慣觀察中：{error}")
            continue

        except ValueError as error:
            failed_elders.append(str(elder_id))
            print(f"\n{elder_id} 訓練失敗：{error}")

    print("\n" + "=" * 60)
    print("本次分析執行統計")
    print("=" * 60)
    print(f"完成分析：{len(all_results)} 位")
    print(f"生活習慣觀察中：{len(observing_elders)} 位")
    print(f"訓練失敗：{len(failed_elders)} 位")

    if observing_elders:
        print(f"觀察中名單：{', '.join(observing_elders)}")

    if failed_elders:
        print(f"失敗名單：{', '.join(failed_elders)}")

    if not all_results:
        print("本次沒有可輸出的分析結果，保留既有模型及分析紀錄。")
        return

    combined_results = pd.concat(
        all_results,
        ignore_index=True,
    )

    RESULT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    combined_results.to_csv(
        RESULT_PATH,
        index=False,
        encoding="utf-8-sig",
    )

    # 每日判斷結果同步寫進資料庫 daily_results（加 --no-db 可只輸出 CSV）
    if "--no-db" not in sys.argv:
        n_saved = save_daily_results(combined_results)
        print(f"每日判斷結果已寫入資料庫 daily_results：{n_saved} 筆（{DB_PATH}）")
        # 依家屬寫入通知紀錄 notifications（加 --no-notify 可略過；已發送＝尚未接真實發送管道的模擬）
        if "--no-notify" not in sys.argv:
            stats = write_batch_notifications(combined_results, replace=True)
            print(f"通知紀錄已寫入 notifications：{stats}")

    total_accuracy = combined_results[
        "prediction_correct"
    ].mean()

    print("\n" + "=" * 60)
    print("所有長者模型訓練完成")
    print("=" * 60)
    print(f"總測試筆數：{len(combined_results)}")
    print(f"正式回測正確率（含訓練時看過的資料，僅供參考）：{total_accuracy:.2%}")
    print(f"分析結果：{RESULT_PATH.resolve()}")
    print(f"模型資料夾：{MODEL_DIR.resolve()}")

    if all_validation_results:
        combined_validation = pd.concat(all_validation_results, ignore_index=True)

        VALIDATION_RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
        combined_validation.to_csv(
            VALIDATION_RESULT_PATH,
            index=False,
            encoding="utf-8-sig",
        )

        validation_accuracy = combined_validation["prediction_correct"].mean()

        validation_report = classification_report(
            combined_validation["expected_label"],
            combined_validation["predicted_label"],
            labels=["normal", "abnormal"],
            zero_division=0,
            output_dict=True,
        )
        abnormal_recall = validation_report["abnormal"]["recall"]

        print("\n" + "=" * 60)
        print("★ 誠實驗證結果（完全沒給模型看過的測試期資料，這個數字才適合報告用）")
        print("=" * 60)
        print(f"驗證筆數：{len(combined_validation)}")
        print(f"驗證正確率：{validation_accuracy:.2%}")
        print(f"異常召回率（真的異常裡，AI有抓到幾成）：{abnormal_recall:.2%}")
        print(f"驗證明細：{VALIDATION_RESULT_PATH.resolve()}")
        print(
            "\n提醒：上面「正式回測正確率」跟這個「驗證正確率」如果差距很大，"
            "代表模型可能對訓練時看過的資料背答案（過度配適），驗證正確率才是"
            "比較接近長者未來真實情況的預期表現。"
        )
    else:
        print("\n（本次所有長者資料量都不足以切出驗證用測試期，沒有誠實驗證數字）")


if __name__ == "__main__":
    main()