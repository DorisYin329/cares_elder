import argparse
import json
import sqlite3

from pathlib import Path
from datetime import date, datetime, timezone, timedelta

from gps_daily_pipeline import run
from gps_daily_writer import validate_daily

from gps_normal_days import (
    get_normal_day_status,
    load_verified_normal_days
)

from gps_model_engine import (
    prepare_daily_dataframe,
    fit_personal_model,
    score_personal_model,
    score_cold_start
)

from gps_route_learner import (
    ROUTE_FEATURE_VERSION,
    POPULATION_CALIBRATED
)

from db_access import (
    get_type_priority,
    load_registered_reschedules,
    load_realtime_alerts
)

from population_profiles import POPULATION_RANGES


MIN_NORMAL_DAYS = 20

TZ = timezone(timedelta(hours=8))

SUPPORTED_BRACKETS = {
    "65-74歲",
    "75-84歲",
    "85歲以上"
}


def analyze_daily(
    db_path,
    target_date,
    reference_dates=None,
    experimental=False,
    daily_items=None
):

    path = Path(db_path).resolve(strict=True)

    target = date.fromisoformat(target_date)

    if daily_items is None:
        daily_items = run(
            path,
            target_date,
            reference_dates or [],
            [],
            experimental
        )

    conn = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    results = []

    try:

        for item in daily_items:

            elder_code = item["elder_code"]

            elder = conn.execute("""
                SELECT elder_id, age, age_bracket
                FROM elders
                WHERE display_code = ?
                  AND status = '使用中'
            """, (elder_code,)).fetchone()

            if elder is None:
                continue

            profile = get_type_priority(
                elder_code,
                path=path
            )

            primary_type = (
                profile.get(
                    "type_profile", {}
                ).get("primary_type")
                if profile else None
            )

            normal_status = get_normal_day_status(
                path,
                elder_code,
                target_date
            )

            normal_days = normal_status[
                "verified_normal_days"
            ]

            reasons = validate_daily(item)

            if target >= datetime.now(TZ).date():
                reasons.append("分析日期尚未結束")

            population_supported = (
                65 <= elder["age"] <= 95
                and elder["age_bracket"] in SUPPORTED_BRACKETS
                and primary_type in POPULATION_RANGES
            )

            population_ready = (
                population_supported
                and POPULATION_CALIBRATED
            )

            personal_ready = (
                normal_days >= MIN_NORMAL_DAYS
            )

            planned_path = (
                "personal_gmm"
                if personal_ready
                else "cold_start_type_priority"
                if population_ready
                else "observation"
            )

            result = {
                "elder_code": elder_code,
                "date": target_date,
                "age": elder["age"],
                "age_bracket": elder["age_bracket"],
                "primary_type": primary_type,

                "type_profile": (
                    profile["type_profile"]
                    if profile else None
                ),

                "feature_version": item.get(
                    "feature_version"
                ),

                "verified_normal_days": normal_days,
                "required_normal_days": MIN_NORMAL_DAYS,

                "remaining_normal_days": normal_status[
                    "remaining_days"
                ],

                "normal_dates": normal_status[
                    "normal_dates"
                ],

                "minimum_days_reached": personal_ready,

                "population_supported": population_supported,
                "population_calibrated": POPULATION_CALIBRATED,
                "population_ready": population_ready,

                "planned_model_path": planned_path,

                "features": item["features"],
                "observed_features": item["observed_features"],
                "visited_places": item.get("visited_places") or [],

                "analysis_status": "observing",
                "analysis_path": None,

                "predicted_label": None,
                "risk_level": None,
                "model_result": None,
                "anomaly_score": None,

                "model_eligible": False,
                "training_eligible": False,

                "model_train_days": None,
                "model_trained_through": None,

                "model_output": None,
                "reasons": reasons
            }

            # 特徵不足，不執行模型
            if reasons:

                result["analysis_status"] = (
                    "insufficient_data"
                )

                results.append(result)
                continue

            # 尚未具備適用的模型
            if not personal_ready and not population_ready:

                if not population_supported:

                    result["reasons"].append(
                        "尚無適用的群體生活型態基準"
                    )

                elif not POPULATION_CALIBRATED:

                    result["reasons"].append(
                        "真實GPS特徵與群體基準尚未完成校準"
                    )

                results.append(result)
                continue

            # 正式模型分析
            try:

                dataframe = prepare_daily_dataframe(item)

                if personal_ready:

                    history = load_verified_normal_days(
                        path,
                        elder_code,
                        target_date
                    )

                    bundle = fit_personal_model(
                        elder_code,
                        history,
                        target_date
                    )

                    registered_reschedules = (
                        load_registered_reschedules(
                            path=path
                        )
                    )

                    realtime_alerts = (
                        load_realtime_alerts(
                            path=path
                        )
                    )

                    scored = score_personal_model(
                        elder_code,
                        dataframe,
                        bundle,
                        registered_reschedules=registered_reschedules,
                        realtime_alerts=realtime_alerts
                    )

                    result["model_train_days"] = (
                        bundle["train_days"]
                    )

                    result["model_trained_through"] = (
                        bundle["trained_through"]
                    )

                    result["analysis_path"] = "personal_gmm"

                else:

                    scored = score_cold_start(
                        elder_code,
                        dataframe,
                        elder["age_bracket"],
                        profile
                    )

                    result["analysis_path"] = (
                        "cold_start_type_priority"
                    )

                if len(scored) != 1:
                    raise ValueError("每日模型輸出筆數不正確")

                model_output = json.loads(
                    scored.to_json(
                        orient="records",
                        force_ascii=False,
                        date_format="iso"
                    )
                )[0]

                if model_output.get("predicted_label") not in (
                    "normal",
                    "abnormal"
                ):
                    raise ValueError("模型預測標籤無效")

                result["model_output"] = model_output

                result["predicted_label"] = model_output.get(
                    "predicted_label"
                )

                result["risk_level"] = model_output.get(
                    "risk_level"
                )

                result["model_result"] = model_output.get(
                    "model_result"
                )

                result["anomaly_score"] = model_output.get(
                    "anomaly_score"
                )

                result["analysis_status"] = "completed"
                result["model_eligible"] = True

            except Exception as exc:

                result["analysis_status"] = "observing"
                result["analysis_path"] = None
                result["model_eligible"] = False

                result["reasons"].append(
                    f"模型執行失敗：{type(exc).__name__}: {exc}"
                )

            results.append(result)

    finally:
        conn.close()

    return results


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--db", required=True)
    parser.add_argument("--date", required=True)

    parser.add_argument(
        "--reference-date",
        action="append",
        default=[]
    )

    parser.add_argument(
        "--experimental",
        action="store_true"
    )

    args = parser.parse_args()

    results = analyze_daily(
        args.db,
        args.date,
        args.reference_date,
        args.experimental
    )

    print(json.dumps(
        results,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()