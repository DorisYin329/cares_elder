from gps_route_learner import ROUTE_FEATURE_VERSION
import argparse
import json
import math
import sqlite3

from pathlib import Path

from gps_daily_pipeline import run, FEATURE_COLUMNS


def validate_daily(item):
    """驗證是否符合正式每日特徵寫入條件。"""

    reasons = []

    if item.get("experimental"):
        reasons.append("實驗性分析不可寫入正式每日特徵")
    if item.get("feature_version") != ROUTE_FEATURE_VERSION:
        reasons.append("特徵版本不符或缺少版本資訊")
    quality = item.get("data_quality", {})
    if not quality.get("full_day_observed"):
        reasons.append("全天 GPS 觀測不足")

    if not quality.get("data_quality_passed"):
        reasons.extend(
            quality.get("quality_reasons", [])
        )
        reasons.append("資料品質尚未通過")

    features = item.get("features", {})

    for key in FEATURE_COLUMNS:
        value = features.get(key)

        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            or value < 0
        ):
            reasons.append(f"{key} 缺少有效數值")

    departure = features.get("departure_hour")

    if isinstance(departure, (int, float)):
        if not 0 <= departure < 24:
            reasons.append("出門時間超出有效範圍")

    unknown = features.get("unknown_location_count")

    if unknown is not None:
        if type(unknown) is not int:
            reasons.append("陌生地點數必須為整數")

    outdoor = features.get("outdoor_duration_minutes")

    if isinstance(outdoor, (int, float)):
        if outdoor > 1440:
            reasons.append("在外時間超過一天")

    return list(dict.fromkeys(reasons))


def format_visited_places(places):
    """沿用原本模型的地點路線文字格式。"""

    names = ["家"]

    for place in places or []:
        name = place.get("name")

        if name and name != names[-1]:
            names.append(name)

    names.append("家")

    return " → ".join(names)


def save_daily_features(
    db_path,
    results,
    apply=False,
    rollback_test=False
):
    if rollback_test and not apply:
        raise ValueError("回滾測試必須啟用 apply")
    

    path = Path(db_path).resolve(strict=True)

    mode = "rw" if apply else "ro"

    conn = sqlite3.connect(
        path.as_uri() + f"?mode={mode}",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    output = []

    try:
        conn.execute("PRAGMA foreign_keys = ON")

        if apply:
            conn.execute("BEGIN IMMEDIATE")

        for item in results:

            elder_code = item["elder_code"]
            day = item["date"]

            result = {
                "elder_code": elder_code,
                "date": day,
                "status": None,
                "written": False
            }

            reasons = validate_daily(item)

            if reasons:
                result["status"] = "skipped"
                result["reasons"] = reasons
                output.append(result)
                continue

            elder = conn.execute("""
                SELECT elder_id
                FROM elders
                WHERE display_code = ?
                  AND status = '使用中'
            """, (elder_code,)).fetchone()

            if elder is None:
                result["status"] = "skipped"
                result["reasons"] = [
                    "找不到使用中的長者"
                ]
                output.append(result)
                continue

            elder_id = elder["elder_id"]

            existing = conn.execute("""
                SELECT 1
                FROM daily_features
                WHERE elder_id = ?
                  AND date = ?
            """, (elder_id, day)).fetchone()

            # 避免覆蓋已經分析過的歷史資料
            if existing:
                result["status"] = "already_exists"
                output.append(result)
                continue

            features = item["features"]

            values = (
                elder_id,
                day,
                features["departure_hour"],
                features["total_distance_km"],
                features["max_stay_minutes"],
                features["route_deviation_m"],
                features["unknown_location_count"],
                features["outdoor_duration_minutes"],
                format_visited_places(
                    item.get("visited_places")
                ),
                item["feature_version"]
            )

            if apply:
                conn.execute("""
                    INSERT INTO daily_features (
                        elder_id,
                        date,
                        departure_hour,
                        total_distance_km,
                        max_stay_minutes,
                        route_deviation_m,
                        unknown_location_count,
                        outdoor_duration_minutes,
                        visited_places,
                        feature_version
                        
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, values)

            result["status"] = (
                "saved" if apply else "preview"
            )

            result["written"] = apply

            output.append(result)

        if apply:
            if rollback_test:
                conn.rollback()

                for item in output:
                    if item["status"] == "saved":
                        item["status"] = "rollback_test_passed"
                        item["written"] = False
                        item["insert_test_passed"] = True
            else:
                 conn.commit()

        return output

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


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
        "--normal-date",
        action="append",
        default=[]
    )

    parser.add_argument(
        "--experimental",
        action="store_true"
    )

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    daily_results = run(
        args.db,
        args.date,
        args.reference_date,
        args.normal_date,
        args.experimental
    )

    results = save_daily_features(
        args.db,
        daily_results,
        args.apply
    )

    print(json.dumps(
        results,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()