from gps_route_learner import ROUTE_FEATURE_VERSION
import argparse
import json
import math

from datetime import date

from gps_feature_extractor import (
    run as extract_daily_features,
)

from gps_known_place_learner import (
    learn_known_places,
)

from gps_route_learner import (
    run as analyze_routes,
)


FEATURE_COLUMNS = [
    "departure_hour",
    "total_distance_km",
    "max_stay_minutes",
    "route_deviation_m",
    "unknown_location_count",
    "outdoor_duration_minutes",
]


def valid_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def check_feature_quality(features):
    """檢查六大特徵及每日資料品質。"""

    missing = [
        key
        for key in FEATURE_COLUMNS
        if not valid_number(features.get(key))
    ]

    reasons = []

    if not features.get("full_day_observed", False):
        reasons.append("全天 GPS 觀測不足")

    if missing:
        reasons.append(
            "每日特徵缺少有效數值："
            + ", ".join(missing)
        )

    if features.get("gap_count", 0) > 0:
        reasons.append("存在 GPS 定位中斷")

    if features.get("speed_jump_count", 0) > 0:
        reasons.append("存在異常速度跳點")

    if features.get("uncertain_segments", 0) > 0:
        reasons.append("存在不確定的住家邊界區段")

    return {
        "missing_features": missing,
        "feature_complete": not missing,
        "quality_reasons": reasons,
        "data_quality_passed": not reasons,
    }


def run(
    db_path,
    target_date,
    reference_dates=None,
    approved_normal_dates=None,
    experimental=False
):
    date.fromisoformat(target_date)

    reference_dates = reference_dates or []
    approved_normal_dates = approved_normal_dates or []

    # 1. 每日 GPS 特徵轉換
    daily_results = extract_daily_features(
        db_path,
        target_date
    )

    # 2. 歷史熟悉地點學習
    # 僅使用分析日期之前的資料
    learned_places = learn_known_places(
        db_path,
        target_date,
        approved_normal_dates
    )

    learned_map = {
        item["elder_code"]: item
        for item in learned_places
    }

    # 3. 歷史路線偏移計算
    route_results = analyze_routes(
        db_path,
        target_date,
        reference_dates,
        experimental
    )

    route_map = {
        item["elder_code"]: item
        for item in route_results
    }

    results = []

    for daily in daily_results:

        elder_code = daily["elder_code"]

        route = route_map.get(
            elder_code, {}
        )

        learned = learned_map.get(
            elder_code, {}
        )

        # 4. 整合正式六大特徵
        features = {
            key: daily.get(key)
            for key in FEATURE_COLUMNS
        }

        # 正式特徵只接受正式路線偏移
        # 不將實驗數值直接送入模型
        features["route_deviation_m"] = (
            route.get("route_deviation_m")
        )

        quality = check_feature_quality({
            **daily,
            **features
        })

        # 5. 判斷目前分析狀態
        if daily.get("quality_status") == "insufficient_data":
            analysis_status = "insufficient_data"

        else:
            analysis_status = "observing"

        # 本階段尚未串接正式模型
        model_eligible = False
        training_eligible = False

        # 6. 統一輸出
        results.append({
            "elder_code": elder_code,
            "date": target_date,

            "features": features,
            "feature_version": ROUTE_FEATURE_VERSION,

            "observed_features": {
                "departure_hour": daily.get(
                    "departure_hour"
                ),
                "total_distance_km": daily.get(
                    "total_distance_km"
                ),
                "max_stay_minutes": daily.get(
                    "max_stay_minutes"
                ),
                "route_deviation_m": route.get(
                    "observed_route_deviation_m"
                ),
                "unknown_location_count": daily.get(
                    "observed_unknown_location_count"
                ),
                "outdoor_duration_minutes": daily.get(
                    "observed_outdoor_minutes"
                ),
            },

            "data_quality": {
                "raw_points": daily.get("raw_points"),
                "valid_points": daily.get("valid_points"),
                "first_time": daily.get("first_time"),
                "last_time": daily.get("last_time"),
                "full_day_observed": daily.get(
                    "full_day_observed", False
                ),
                "quality_status": daily.get(
                    "quality_status"
                ),
                "gap_count": daily.get("gap_count"),
                "gap_minutes": daily.get("gap_minutes"),
                "speed_jump_count": daily.get(
                    "speed_jump_count"
                ),
                **quality,
            },

            "visited_places": daily.get(
                "visited_places"
            ),

            "known_place_learning": {
                "detected_places": learned.get(
                    "detected_places", 0
                ),
                "repeated_places": learned.get(
                    "repeated_places", 0
                ),
                "candidate_count": learned.get(
                    "candidate_count", 0
                ),
                "places": learned.get("places", []),
            },

            "route_learning": {
                "reference_dates": route.get(
                    "reference_dates", []
                ),
                "reference_days": route.get(
                    "reference_days", 0
                ),
                "reference_segments": route.get(
                    "reference_segments", 0
                ),
                "enough_reference": route.get(
                    "enough_reference", False
                ),
                "observed_route_deviation_m": route.get(
                    "observed_route_deviation_m"
                ),
                "max_route_deviation_m": route.get(
                    "max_route_deviation_m"
                ),
                "p95_route_deviation_m": route.get(
                    "p95_route_deviation_m"
                ),
                "median_route_deviation_m": route.get(
                    "median_route_deviation_m"
                ),
                "status": route.get("status"),
            },

            "analysis_status": analysis_status,
            "model_eligible": model_eligible,
            "training_eligible": training_eligible,
            "experimental": experimental,
        })

    return results


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--db",
        required=True
    )

    parser.add_argument(
        "--date",
        required=True
    )

    parser.add_argument(
        "--reference-date",
        action="append",
        default=[]
    )

    parser.add_argument(
        "--normal-date",
        action="append",
        default=[]
    )

    parser.add_argument(
        "--experimental",
        action="store_true"
    )

    args = parser.parse_args()

    results = run(
        args.db,
        args.date,
        args.reference_date,
        args.normal_date,
        args.experimental
    )

    print(json.dumps(
        results,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()