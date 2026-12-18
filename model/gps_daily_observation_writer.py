import argparse
import json
import math
import sqlite3

from pathlib import Path
from datetime import datetime, timezone, timedelta

from gps_daily_pipeline import run, FEATURE_COLUMNS
from gps_daily_writer import validate_daily
from gps_route_learner import ROUTE_FEATURE_VERSION


TZ = timezone(timedelta(hours=8))


def valid_value(value):
    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    ):
        return value

    return None


def save_observations(db_path, results, apply=False):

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
                "written": False
            }

            if (
                item.get("experimental")
                or item.get("feature_version") != ROUTE_FEATURE_VERSION
            ):
                result["status"] = "skipped"
                result["reason"] = "實驗性資料或特徵版本不符"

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
                result["reason"] = "找不到使用中的長者"

                output.append(result)
                continue

            features = item.get("observed_features", {})
            quality = item.get("data_quality", {})

            values = {
                key: valid_value(features.get(key))
                for key in FEATURE_COLUMNS
            }

            departure = values["departure_hour"]

            if departure is not None and departure >= 24:
                values["departure_hour"] = None

            outdoor = values["outdoor_duration_minutes"]

            if outdoor is not None and outdoor > 1440:
                values["outdoor_duration_minutes"] = None

            unknown = values["unknown_location_count"]

            if unknown is not None:
                values["unknown_location_count"] = (
                    int(unknown) if float(unknown).is_integer()
                    else None
                )

            reasons = validate_daily(item)

            if not quality.get("full_day_observed"):
                reasons.append("全天 GPS 觀測不足")

            reasons = list(dict.fromkeys(reasons))

            now = datetime.now(TZ).isoformat(
                timespec="seconds"
            )

            record = {
                "elder_id": elder["elder_id"],
                "date": day,
                **values,

                "raw_points": quality.get("raw_points", 0),
                "valid_points": quality.get("valid_points", 0),

                "first_time": quality.get("first_time"),
                "last_time": quality.get("last_time"),

                "full_day_observed": int(
                    bool(quality.get("full_day_observed"))
                ),

                "quality_status": quality.get(
                    "quality_status", "unknown"
                ),

                "quality_passed": int(not reasons),

                "quality_reasons": json.dumps(
                    reasons, ensure_ascii=False
                ),

                "visited_places": json.dumps(
                    item.get("visited_places") or [],
                    ensure_ascii=False
                ),

                "feature_version": item["feature_version"],

                "created_at": now,
                "updated_at": now
            }

            existing = conn.execute("""
                SELECT full_day_observed
                FROM gps_daily_observations
                WHERE elder_id = ?
                  AND date = ?
            """, (record["elder_id"], day)).fetchone()

            if (
                existing
                and existing["full_day_observed"]
                and not record["full_day_observed"]
            ):
                result["status"] = "skipped"
                result["reason"] = "避免完整觀測被不完整資料覆蓋"

                output.append(result)
                continue

            columns = list(record.keys())

            placeholders = ", ".join(
                "?" for _ in columns
            )

            updates = ", ".join(
                f"{key} = excluded.{key}"
                for key in columns
                if key not in (
                    "elder_id", "date", "created_at"
                )
            )

            if apply:
                conn.execute(f"""
                    INSERT INTO gps_daily_observations (
                        {", ".join(columns)}
                    )
                    VALUES ({placeholders})

                    ON CONFLICT(elder_id, date)
                    DO UPDATE SET {updates}
                """, [record[key] for key in columns])

            result["status"] = (
                "saved" if apply else "preview"
            )

            result["written"] = apply
            result["features"] = values
            result["quality_status"] = record["quality_status"]
            result["quality_passed"] = bool(
                record["quality_passed"]
            )
            result["reasons"] = reasons

            output.append(result)

        if apply:
            conn.commit()

        return output

    except Exception:
        if apply:
            conn.rollback()

        raise

    finally:
        conn.close()


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--db", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    results = run(
        args.db,
        args.date,
        [],
        [],
        False
    )

    output = save_observations(
        args.db,
        results,
        args.apply
    )

    print(json.dumps(
        output,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()