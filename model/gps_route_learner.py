import argparse
import json
import math
import sqlite3

from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from gps_feature_extractor import (
    clean_points,
    parse_time,
    distance_m,
    minutes_between,
    extract_features,
    parse_known_places,
    HOME_RADIUS_M,
    MAX_SPEED_KMH,
    MAX_GAP_MINUTES,
)

# 真實 GPS 路線特徵版本
ROUTE_FEATURE_VERSION = "gps_polyline_v1"

# 舊群體模型尚未使用此版本完成校準
POPULATION_CALIBRATED = False


# 歷史路線學習參數
LOOKBACK_DAYS = 30
MIN_REFERENCE_DAYS = 3

# 路線線段使用較嚴格的時間間隔
MAX_ROUTE_GAP_MINUTES = 5

# 最少有效外出點數
MIN_OUTDOOR_POINTS = 10

EARTH_RADIUS_M = 6371000


def classify_points(points, home):
    """沿用既有的住家／外出判斷規則。"""

    for p in points:
        d = distance_m(p["coord"], home)
        acc = p["accuracy"]

        if d + acc <= HOME_RADIUS_M:
            p["state"] = "home"

        elif d - acc > HOME_RADIUS_M:
            p["state"] = "outdoor"

        else:
            p["state"] = "uncertain"

    return points


def project_xy(coord, origin):
    """將經緯度轉換為局部平面公尺座標。"""

    lat, lng = coord
    lat0, lng0 = origin

    x = (
        EARTH_RADIUS_M
        * math.radians(lng - lng0)
        * math.cos(math.radians(lat0))
    )

    y = (
        EARTH_RADIUS_M
        * math.radians(lat - lat0)
    )

    return x, y


def point_to_segment_m(point, start, end):
    """計算 GPS 點到歷史線段的最短距離。"""

    px, py = project_xy(point, start)
    bx, by = project_xy(end, start)

    length_squared = bx * bx + by * by

    if length_squared == 0:
        return distance_m(point, start)

    t = (
        px * bx + py * by
    ) / length_squared

    t = max(0, min(1, t))

    nearest_x = t * bx
    nearest_y = t * by

    return math.hypot(
        px - nearest_x,
        py - nearest_y
    )


def build_route_segments(points):
    """建立有連續 GPS 紀錄支持的歷史路線。"""

    segments = []

    for a, b in zip(points, points[1:]):

        mins = minutes_between(a, b)

        if (
            mins <= 0
            or mins > MAX_ROUTE_GAP_MINUTES
        ):
            continue

        if (
            a["state"] != "outdoor"
            or b["state"] != "outdoor"
        ):
            continue

        dist = distance_m(
            a["coord"], b["coord"]
        )

        speed = dist / 1000 / (mins / 60)

        if speed > MAX_SPEED_KMH:
            continue

        segments.append((
            a["coord"],
            b["coord"]
        ))

    return segments


def percentile(values, p):
    """計算百分位數。"""

    if not values:
        return None

    values = sorted(values)

    index = (len(values) - 1) * p

    low = math.floor(index)
    high = math.ceil(index)

    if low == high:
        return values[low]

    weight = index - low

    return (
        values[low] * (1 - weight)
        + values[high] * weight
    )


def calculate_route_deviation(points, segments):
    """計算當日外出點相對歷史路線的偏移。"""

    outdoor_points = [
        p for p in points
        if p["state"] == "outdoor"
    ]

    result = {
        "observed_route_deviation_m": None,
        "max_route_deviation_m": None,
        "p95_route_deviation_m": None,
        "median_route_deviation_m": None,
        "outdoor_points": len(outdoor_points),
        "reference_segments": len(segments),
    }

    if (
        len(outdoor_points) < MIN_OUTDOOR_POINTS
        or not segments
    ):
        return result

    deviations = []

    for p in outdoor_points:

        nearest_distance = min(
            point_to_segment_m(
                p["coord"], a, b
            )
            for a, b in segments
        )

        deviations.append(nearest_distance)

    result["observed_route_deviation_m"] = round(
        sum(deviations) / len(deviations), 1
    )

    result["max_route_deviation_m"] = round(
        max(deviations), 1
    )

    result["p95_route_deviation_m"] = round(
        percentile(deviations, 0.95), 1
    )

    result["median_route_deviation_m"] = round(
        percentile(deviations, 0.5), 1
    )

    return result


def run(
    db_path,
    target_date,
    reference_dates,
    experimental=False
):
    target = date.fromisoformat(target_date)

    earliest = target - timedelta(
        days=LOOKBACK_DAYS
    )

    reference_dates = set(reference_dates)

    for ref in reference_dates:
        ref_date = date.fromisoformat(ref)

        if not earliest <= ref_date < target:
            raise ValueError(
                f"基準日期 {ref} 必須位於"
                "分析日期以前的30天內"
            )

    path = Path(db_path).resolve(strict=True)

    # 唯讀連線
    conn = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    results = []

    try:
        elders = conn.execute("""
            SELECT
                elder_id,
                display_code,
                home_lat,
                home_lng,
                known_places
            FROM elders
            WHERE status = '使用中'
        """).fetchall()

        for elder in elders:

            confirmed_rows = conn.execute("""
                SELECT date
                FROM gps_route_confirmations
                WHERE elder_id = ?
                  AND status = '已確認'
                  AND date >= ?
                  AND date < ?
                ORDER BY date
            """, (
                elder["elder_id"],
                earliest.isoformat(),
                target_date
            )).fetchall()
        
            confirmed_dates = {
                row["date"]
                for row in confirmed_rows
            }

            if experimental:
                elder_reference_dates = (
                    reference_dates or confirmed_dates
                )
            else:
                elder_reference_dates = confirmed_dates

                if reference_dates:
                    elder_reference_dates = (
                        confirmed_dates & reference_dates
                    )

            home = (
                elder["home_lat"],
                elder["home_lng"]
            )

            known_places = parse_known_places(
                elder["known_places"]
            )

            rows = conn.execute("""
                SELECT
                    recorded_at,
                    lat,
                    lng,
                    accuracy_m
                FROM gps_points
                WHERE elder_id = ?
                  AND source = '手機'
                ORDER BY recorded_at
            """, (
                elder["elder_id"],
            )).fetchall()

            groups = defaultdict(list)

            for row in rows:

                try:
                    day = parse_time(
                        row["recorded_at"]
                    ).date().isoformat()

                except (ValueError, TypeError):
                    continue

                if (
                    day == target_date
                    or day in elder_reference_dates
                ):
                    groups[day].append(row)

            reference_segments = []
            accepted_dates = []
            rejected_dates = []

            # 建立歷史路線基準
            for day in sorted(elder_reference_dates):

                day_rows = groups.get(day, [])

                features = extract_features(
                    day_rows,
                    home,
                    known_places
                )

                if not features.get(
                    "full_day_observed", False
                ):
                    rejected_dates.append({
                        "date": day,
                        "reason": "全天觀測條件不足"
                    })
                    continue

                points = classify_points(
                    clean_points(day_rows),
                    home
                )

                segments = build_route_segments(
                    points
                )

                if not segments:
                    rejected_dates.append({
                        "date": day,
                        "reason": "沒有有效路線線段"
                    })
                    continue

                reference_segments.extend(segments)
                accepted_dates.append(day)

            target_rows = groups.get(
                target_date, []
            )

            target_features = extract_features(
                target_rows,
                home,
                known_places
            )

            target_points = classify_points(
                clean_points(target_rows),
                home
            )

            deviation = calculate_route_deviation(
                target_points,
                reference_segments
            )

            enough_reference = (
                len(accepted_dates)
                >= MIN_REFERENCE_DAYS
            )

            full_day = target_features.get(
                "full_day_observed", False
            )

            reference_verified = (
                not experimental
                and enough_reference
                and set(accepted_dates).issubset(
                    confirmed_dates
                )
            )

            route_feature_ready = (
                reference_verified
                and full_day
                and deviation[
                    "observed_route_deviation_m"
                ] is not None
            )

            # 暫時保留正式模型輸出的限制，
            # 待路線特徵校準完成後才啟用。
            route_deviation_m = (
                deviation["observed_route_deviation_m"]
                if route_feature_ready
                else None
            )

            if not accepted_dates:
                status = "缺少有效歷史路線"

            elif deviation[
                "observed_route_deviation_m"
            ] is None:
                status = "當日有效定位不足"

            elif experimental:
                status = "實驗性路線比對"

            elif not enough_reference:
                status = "歷史基準不足"

            elif not full_day:
                status = "當日資料尚不完整"

            elif not reference_verified:
                status = "歷史路線尚未確認"
            else:
                status = "路線特徵已就緒"

            results.append({
                "elder_code": elder["display_code"],
                "date": target_date,
                "reference_dates": accepted_dates,
                "reference_days": len(accepted_dates),
                "rejected_reference_dates": rejected_dates,
                "enough_reference": enough_reference,
                "confirmed_reference_dates": sorted(
                    confirmed_dates
                ),
                "reference_verified": reference_verified,
                "route_feature_ready": route_feature_ready,
                "full_day_observed": full_day,
                "quality_status": target_features[
                    "quality_status"
                ],
                "raw_points": len(target_rows),
                "valid_points": len(target_points),
                "route_deviation_m": route_deviation_m,
                "route_feature_version": ROUTE_FEATURE_VERSION,
                "population_calibrated": POPULATION_CALIBRATED,
                **deviation,
                "status": status,
                "training_eligible": False
            })

        return results

    finally:
        conn.close()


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
        "--experimental",
        action="store_true"
    )

    args = parser.parse_args()

    results = run(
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