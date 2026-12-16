from gps_route_learner import ROUTE_FEATURE_VERSION
import numpy as np
import pandas as pd

from common import (
    FEATURE_COLUMNS,
    compute_normal_stats
)

from train import (
    _fit_gmm,
    _score_dataframe,
    _score_cold_start,
    count_normal_days
)

from population_profiles import POPULATION_RANGES


MIN_NORMAL_DAYS = 20

SUPPORTED_BRACKETS = {
    "65-74歲",
    "75-84歲",
    "85歲以上"
}


def validate_features(dataframe):

    missing = [
        c for c in FEATURE_COLUMNS
        if c not in dataframe.columns
    ]

    if missing:
        raise ValueError(
            f"缺少必要特徵：{missing}"
        )

    numeric = dataframe[FEATURE_COLUMNS].apply(
        pd.to_numeric,
        errors="coerce"
    )

    if not np.isfinite(numeric).all().all():
        raise ValueError("特徵包含空值或無效數值")

    if (numeric < 0).any().any():
        raise ValueError("特徵不可為負數")

    if (numeric["departure_hour"] >= 24).any():
        raise ValueError("離家時間超出範圍")

    if (numeric["outdoor_duration_minutes"] > 1440).any():
        raise ValueError("在外時間超出範圍")

    if (
        numeric["unknown_location_count"] % 1 != 0
    ).any():
        raise ValueError("陌生地點數必須為整數")

    result = dataframe.copy()
    result[FEATURE_COLUMNS] = numeric

    return result


def prepare_daily_dataframe(item):

    row = {
        "elder_id": item["elder_code"],
        "date": item["date"],
        "feature_version": item["feature_version"],
        **item["features"]
    }

    names = [
        place.get("name", "")
        for place in item.get("visited_places", [])
        if place.get("name")
    ]

    row["visited_places"] = " → ".join(
        ["家", *names, "家"]
    )

    return validate_features(
        pd.DataFrame([row])
    )


def score_cold_start(
    elder_code,
    dataframe,
    age_bracket,
    profile
):

    dataframe = validate_features(dataframe)

    if age_bracket not in SUPPORTED_BRACKETS:
        raise ValueError("年齡不適用目前群體基準")

    if not profile:
        raise ValueError("尚未完成生活型態訪談")

    primary_type = profile.get(
        "type_profile", {}
    ).get("primary_type")

    if primary_type not in POPULATION_RANGES:
        raise ValueError(
            "主要生活型態尚無正式群體基準"
        )

    result = _score_cold_start(
        elder_code,
        dataframe,
        profile
    )

    return result


def fit_personal_model(
    elder_code,
    verified_history,
    target_date
):

    if "feature_version" not in verified_history.columns:
        raise ValueError("缺少訓練資料特徵版本")

    if not verified_history["feature_version"].eq(
        ROUTE_FEATURE_VERSION
    ).all():
        raise ValueError("訓練資料特徵版本不一致")

    history = validate_features(
        verified_history
    )

    required = {
        "elder_id",
        "date",
        "expected_label"
    }

    if not required.issubset(history.columns):
        raise ValueError("缺少正常日確認欄位")

    history["_date"] = pd.to_datetime(
        history["date"],
        errors="coerce"
    ).dt.normalize()

    target = pd.Timestamp(target_date).normalize()

    history = history[
        (history["elder_id"] == elder_code)
        & (history["expected_label"] == "normal")
        & history["_date"].notna()
        & (history["_date"] < target)
    ].copy()

    history = (
        history
        .sort_values("_date")
        .drop_duplicates("_date", keep="last")
    )

    normal_days = count_normal_days(history)

    if normal_days < MIN_NORMAL_DAYS:
        raise ValueError(
            f"有效正常日不足："
            f"{normal_days}/{MIN_NORMAL_DAYS}"
        )

    features = history[FEATURE_COLUMNS]

    scaler, model, threshold = _fit_gmm(
        features
    )

    return {
        "elder_id": elder_code,
        "feature_columns": list(FEATURE_COLUMNS),
        "feature_version": ROUTE_FEATURE_VERSION,
        "train_days": normal_days,
        "trained_through": history["_date"].max().date().isoformat(),
        "scaler": scaler,
        "model": model,
        "threshold": float(threshold),
        "normal_stats": compute_normal_stats(features)
    }


def score_personal_model(
    elder_code,
    dataframe,
    bundle,
    registered_reschedules=None,
    realtime_alerts=None
):

    dataframe = validate_features(dataframe)

    if bundle.get("feature_version") != ROUTE_FEATURE_VERSION:
        raise ValueError("模型特徵版本不一致")

    if "feature_version" not in dataframe.columns:
        raise ValueError("預測資料缺少特徵版本")

    if not dataframe["feature_version"].eq(
        ROUTE_FEATURE_VERSION
    ).all():
        raise ValueError("預測資料特徵版本不一致")

    if not dataframe["elder_id"].eq(elder_code).all():
        raise ValueError("預測資料與長者身分不一致")

    if bundle["elder_id"] != elder_code:
        raise ValueError("模型與長者身分不一致")

    if bundle["feature_columns"] != list(FEATURE_COLUMNS):
        raise ValueError("模型特徵版本不一致")

    if bundle["train_days"] < MIN_NORMAL_DAYS:
        raise ValueError("模型訓練日數不足")

    dates = pd.to_datetime(
        dataframe["date"],
        errors="raise"
    ).dt.normalize()

    if (
        dates <= pd.Timestamp(bundle["trained_through"])
    ).any():
        raise ValueError("預測日期不可包含模型訓練期")

    result = _score_dataframe(
        elder_code,
        dataframe,
        bundle["scaler"],
        bundle["model"],
        bundle["threshold"],
        bundle["normal_stats"],
        classifier_bundle=None,
        registered_reschedules=registered_reschedules,
        realtime_alerts=realtime_alerts
    )

    result["analysis_path"] = "personal_gmm"

    return result