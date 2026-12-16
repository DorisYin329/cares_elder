from gps_route_learner import ROUTE_FEATURE_VERSION
import sqlite3
from pathlib import Path

import pandas as pd

from gps_model_engine import validate_features


MIN_NORMAL_DAYS = 20


def load_verified_normal_days(
    db_path,
    elder_code,
    before_date
):

    path = Path(db_path).resolve(strict=True)

    conn = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        dataframe = pd.read_sql_query("""
            SELECT
                e.display_code AS elder_id,
                e.age,
                e.age_bracket,
                e.gender,
                f.date,
                f.departure_hour,
                f.total_distance_km,
                f.max_stay_minutes,
                f.route_deviation_m,
                f.unknown_location_count,
                f.outdoor_duration_minutes,
                f.visited_places,
                f.feature_version,
                c.confirmed_by,
                c.confirmed_at,
                'normal' AS expected_label

            FROM daily_normal_confirmations c

            JOIN daily_features f
              ON f.elder_id = c.elder_id
             AND f.date = c.date

            JOIN elders e
              ON e.elder_id = c.elder_id

            WHERE e.display_code = ?
              AND e.status = '使用中'
              AND c.status = '正常'
              AND f.date < ?
              AND f.feature_version = ?

            ORDER BY f.date

        """, conn, params=(
            elder_code,
            before_date,
            ROUTE_FEATURE_VERSION
        ))

    finally:
        conn.close()

    if dataframe.empty:
        return dataframe

    valid_rows = []

    for index in dataframe.index:

        try:
            valid = validate_features(
                dataframe.loc[[index]]
            )

            valid_rows.append(valid)

        except ValueError:
            continue

    if not valid_rows:
        return dataframe.iloc[0:0].copy()

    return (
        pd.concat(valid_rows, ignore_index=True)
        .drop_duplicates(subset=["date"])
        .sort_values("date")
        .reset_index(drop=True)
    )


def get_normal_day_status(
    db_path,
    elder_code,
    before_date
):

    history = load_verified_normal_days(
        db_path,
        elder_code,
        before_date
    )

    normal_days = int(
        history["date"].nunique()
    )

    return {
        "elder_code": elder_code,
        "verified_normal_days": normal_days,
        "required_normal_days": MIN_NORMAL_DAYS,
        "remaining_days": max(
            0,
            MIN_NORMAL_DAYS - normal_days
        ),
        "training_eligible": False,
        "minimum_days_reached": (
            normal_days >= MIN_NORMAL_DAYS
        ),
        "normal_dates": history["date"].tolist()
    }