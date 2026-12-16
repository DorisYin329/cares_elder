import argparse
import json
import math
import sqlite3

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path


# GPS 特徵計算參數
STATIONARY_GAP_RADIUS_M = 100
AREA_ACTIVITY_RADIUS_M = 500
MAX_ACCURACY_M = 100
HOME_RADIUS_M = 150
KNOWN_PLACE_RADIUS_M = 150
UNKNOWN_PLACE_RADIUS_M = 150
STOP_RADIUS_M = 120
MIN_STOP_MINUTES = 10
MAX_GAP_MINUTES = 30
MAX_SPEED_KMH = 180

TZ = timezone(timedelta(hours=8))


def parse_time(value):
    dt = datetime.fromisoformat(value)

    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)

    return dt.astimezone(TZ)


def distance_m(a, b):
    lat1, lng1 = map(math.radians, a)
    lat2, lng2 = map(math.radians, b)

    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin((lng2 - lng1) / 2) ** 2
    )

    return 6371000 * 2 * math.asin(
        math.sqrt(min(1, max(0, h)))
    )


def minutes_between(a, b):
    return (b["time"] - a["time"]).total_seconds() / 60


def clean_points(rows):
    points = []
    seen = set()

    for row in rows:
        acc = row["accuracy_m"]
        lat = row["lat"]
        lng = row["lng"]

        if acc is None or not 0 <= acc <= MAX_ACCURACY_M:
            continue

        if not -90 <= lat <= 90:
            continue

        if not -180 <= lng <= 180:
            continue

        try:
            dt = parse_time(row["recorded_at"])
        except (ValueError, TypeError):
            continue

        key = (dt, lat, lng)

        if key in seen:
            continue

        seen.add(key)

        points.append({
            "time": dt,
            "coord": (lat, lng),
            "accuracy": acc,
        })

    points.sort(
        key=lambda p: (p["time"], p["accuracy"])
    )

    # 同一時間只保留精度較好的點位
    unique = {}

    for p in points:
        unique.setdefault(p["time"], p)

    return list(unique.values())

def estimate_max_stay(points):
    anchor = None
    start = None
    max_minutes = 0

    for a, b in zip(points, points[1:]):
        mins = minutes_between(a, b)

        if (
            mins <= 0
            or a["state"] != "outdoor"
            or b["state"] != "outdoor"
        ):
            anchor = None
            start = None
            continue

        radius = (
            STATIONARY_GAP_RADIUS_M
            if mins > MAX_GAP_MINUTES
            else STOP_RADIUS_M
        )

        dist = distance_m(a["coord"], b["coord"])

        if dist > radius:
            anchor = None
            start = None
            continue

        if anchor is None:
            anchor = a["coord"]
            start = a["time"]

        if (
            distance_m(anchor, a["coord"]) > radius
            or distance_m(anchor, b["coord"]) > radius
        ):
            anchor = a["coord"]
            start = a["time"]

        duration = (
            b["time"] - start
        ).total_seconds() / 60

        if duration >= MIN_STOP_MINUTES:
            max_minutes = max(max_minutes, duration)

    return round(max_minutes, 1)

def parse_known_places(value):
    if not value:
        return None

    try:
        data = json.loads(value)
    except (ValueError, TypeError):
        return None

    if not isinstance(data, list):
        return None

    places = []

    for item in data:
        if not isinstance(item, dict):
            continue

        try:
            lat = float(item["lat"])
            lng = float(item["lng"])

            if not -90 <= lat <= 90:
                continue

            if not -180 <= lng <= 180:
                continue

            places.append({
                "name": item.get("name") or "熟悉地點",
                "coord": (lat, lng),
                "source": item.get("source")
            })

        except (KeyError, ValueError, TypeError):
            continue

    return places if places else None


def detect_visited_places(points, known_places):
    visits = []
    unknown_coords = []
    anchor = None
    stop_points = []

    def save_stop():
        if len(stop_points) < 2:
            return

        start = stop_points[0]["time"]
        end = stop_points[-1]["time"]

        duration = (end - start).total_seconds() / 60

        if duration < MIN_STOP_MINUTES:
            return

        lat = sum(
            p["coord"][0] for p in stop_points
        ) / len(stop_points)

        lng = sum(
            p["coord"][1] for p in stop_points
        ) / len(stop_points)

        coord = (lat, lng)

        matched = None

        if known_places:
            nearest = min(
                known_places,
                key=lambda p: distance_m(
                    coord, p["coord"]
                )
            )

            if distance_m(
                coord, nearest["coord"]
            ) <= KNOWN_PLACE_RADIUS_M:
                matched = nearest

        if matched:
            name = matched["name"]
            place_type = "熟悉地點"

        elif known_places is None:
            name = "未分類地點"
            place_type = "未分類"

        else:
            place_type = "陌生地點"
            unknown_index = None

            for i, old_coord in enumerate(
                unknown_coords
            ):
                if distance_m(
                    coord, old_coord
                ) <= UNKNOWN_PLACE_RADIUS_M:
                    unknown_index = i
                    break

            if unknown_index is None:
                unknown_coords.append(coord)
                unknown_index = len(unknown_coords) - 1

            name = f"陌生地點 {unknown_index + 1}"

        visits.append({
            "name": name,
            "type": place_type,
            "lat": round(lat, 6),
            "lng": round(lng, 6),
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
            "stay_minutes": round(duration, 1)
        })

    for a, b in zip(points, points[1:]):
        mins = minutes_between(a, b)
        dist = distance_m(a["coord"], b["coord"])

        if (
            mins <= 0
            or mins > MAX_GAP_MINUTES
            or a["state"] != "outdoor"
            or b["state"] != "outdoor"
            or dist / 1000 / (mins / 60)
                > MAX_SPEED_KMH
        ):
            save_stop()
            anchor = None
            stop_points = []
            continue

        if anchor is None:
            anchor = a["coord"]
            stop_points = [a]

        if (
            distance_m(anchor, a["coord"])
                <= STOP_RADIUS_M
            and distance_m(anchor, b["coord"])
                <= STOP_RADIUS_M
        ):
            stop_points.append(b)

        else:
            save_stop()
            anchor = b["coord"]
            stop_points = [b]

    save_stop()

    unknown_count = (
        len(unknown_coords)
        if known_places is not None
        else None
    )

    return visits, unknown_count


def extract_features(rows, home, known_places=None):
    pts = clean_points(rows)

    result = {
        "departure_hour": None,
        "total_distance_km": None,
        "max_stay_minutes": None,
        "route_deviation_m": None,
        "unknown_location_count": None,
        "outdoor_duration_minutes": None,
        "visited_places": None,
        "raw_points": len(rows),
        "valid_points": len(pts),
        "first_time": None,
        "last_time": None,
        "start_at_home": None,
        "end_at_home": None,
        "gap_count": 0,
        "gap_minutes": 0,
        "speed_jump_count": 0,
        "observed_outdoor_minutes": None,
        "quality_status": "insufficient_data",
        "training_eligible": False,
        "stationary_gap_count": 0,
        "stationary_gap_minutes": 0,
        "area_gap_count": 0,
        "area_gap_minutes": 0,
        "movement_gap_count": 0,
        "movement_gap_minutes": 0,
        "estimated_max_stay_minutes": None,
    }

    if len(pts) < 2:
        return result

    result["first_time"] = pts[0]["time"].isoformat()
    result["last_time"] = pts[-1]["time"].isoformat()

    for p in pts:
        d = distance_m(p["coord"], home)
        acc = p["accuracy"]

        # 考慮定位精度，避免邊界漂移
        if d + acc <= HOME_RADIUS_M:
            p["state"] = "home"
        elif d - acc > HOME_RADIUS_M:
            p["state"] = "outdoor"
        else:
            p["state"] = "uncertain"

    result["start_at_home"] = pts[0]["state"] == "home"
    result["end_at_home"] = pts[-1]["state"] == "home"

    total_distance = 0
    outdoor_minutes = 0
    max_stay = 0
    valid_segments = 0
    departure = None
    stop_anchor = None
    stop_start = None
    uncertain_segments = 0

    for a, b in zip(pts, pts[1:]):
        mins = minutes_between(a, b)

        if mins <= 0:
            continue

        if mins > MAX_GAP_MINUTES:
            result["gap_count"] += 1
            result["gap_minutes"] += mins

            dist = distance_m(a["coord"], b["coord"])

            if (
                   dist <= STATIONARY_GAP_RADIUS_M
                and a["state"] == b["state"]
                   and a["state"] != "uncertain"
            ):
                result["stationary_gap_count"] += 1
                result["stationary_gap_minutes"] += mins

            elif dist <= AREA_ACTIVITY_RADIUS_M:
                result["area_gap_count"] += 1
                result["area_gap_minutes"] += mins

            else:
                result["movement_gap_count"] += 1
                result["movement_gap_minutes"] += mins

            stop_anchor = None
            stop_start = None
            continue

        dist = distance_m(a["coord"], b["coord"])
        speed = dist / 1000 / (mins / 60)

        if speed > MAX_SPEED_KMH:
            result["speed_jump_count"] += 1
            stop_anchor = None
            stop_start = None
            continue

        valid_segments += 1

        # 避免將住家內 GPS 漂移算成移動距離
        if not (
            a["state"] == "home"
            and b["state"] == "home"
        ):
            if dist > a["accuracy"] + b["accuracy"]:
                total_distance += dist

        if "uncertain" in (a["state"], b["state"]):
            uncertain_segments += 1

        # 有觀測到住家 → 外出的轉換
        if (
            departure is None
            and a["state"] == "home"
            and b["state"] == "outdoor"
            and result["start_at_home"]
            and result["gap_count"] == 0
            and result["speed_jump_count"] == 0
            and uncertain_segments == 0
        ):
            departure = b["time"]

        # 只累計有連續定位支持的外出時間
        if (
            a["state"] == "outdoor"
            and b["state"] == "outdoor"
        ):
            outdoor_minutes += mins

            if stop_anchor is None:
                stop_anchor = a["coord"]
                stop_start = a["time"]

            if (
                distance_m(stop_anchor, a["coord"])
                <= STOP_RADIUS_M
                and distance_m(stop_anchor, b["coord"])
                <= STOP_RADIUS_M
            ):
                duration = (
                    b["time"] - stop_start
                ).total_seconds() / 60

                if duration >= MIN_STOP_MINUTES:
                    max_stay = max(max_stay, duration)

            else:
                stop_anchor = b["coord"]
                stop_start = b["time"]

        else:
            stop_anchor = None
            stop_start = None

    if valid_segments == 0:
        return result

    if departure is not None:
        result["departure_hour"] = round(
            departure.hour + departure.minute / 60
            + departure.second / 3600,
            3
        )

    result["total_distance_km"] = round(
        total_distance / 1000, 2
    )

    result["max_stay_minutes"] = round(max_stay, 1)

    result["observed_outdoor_minutes"] = round(
        outdoor_minutes, 1
    )

    result["gap_minutes"] = round(
        result["gap_minutes"], 1
    )

    result["uncertain_segments"] = uncertain_segments

    complete_window = (
        result["start_at_home"]
        and result["end_at_home"]
        and result["gap_count"] == 0
        and result["speed_jump_count"] == 0
        and uncertain_segments == 0
    )

    if complete_window:
        result["quality_status"] = "home_to_home_observed"
    else:
        result["quality_status"] = "partial"

    # 確認觀測範圍接近完整一天
    day_start = pts[0]["time"].replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    day_end = day_start + timedelta(days=1)

    start_offset = (
        pts[0]["time"] - day_start
    ).total_seconds() / 60

    end_offset = (
     day_end - pts[-1]["time"]
    ).total_seconds() / 60

    full_day_observed = (
        complete_window
        and 0 <= start_offset <= 30
        and 0 <= end_offset <= 30
    )

    result["full_day_observed"] = full_day_observed

    # 計算在外時間
    # 出入住家邊界區段採用中點推估
    if full_day_observed:
        daily_outdoor_minutes = outdoor_minutes

        for a, b in zip(pts, pts[1:]):
            if (
                {a["state"], b["state"]}
                == {"home", "outdoor"}
            ):
                daily_outdoor_minutes += (
                    minutes_between(a, b) / 2
               )

        result["outdoor_duration_minutes"] = round(
            daily_outdoor_minutes, 1
        )

    # 辨識有連續 GPS 支持的拜訪地點
    visits, unknown_count = detect_visited_places(
       pts, known_places
    )

    result["visited_places"] = visits

    # 保留部分資料的陌生地點觀測結果
    result["observed_unknown_location_count"] = (
        unknown_count
    )

    # 全天觀測條件符合才填入每日特徵
    if full_day_observed:
        result["unknown_location_count"] = (
            unknown_count
        )

    # 路線偏移仍需歷史正常路線
    # 暫不允許進入正式模型訓練

    # 完整全天在外時間仍待驗證
    # 路線偏移與陌生地點需要歷史基準
    # 初版一律不允許進入正式模型訓練

    result["estimated_max_stay_minutes"] = (
        estimate_max_stay(pts)
    )

    for key in (
        "stationary_gap_minutes",
        "area_gap_minutes",
        "movement_gap_minutes",
    ):
        result[key] = round(result[key], 1)

    return result


def run(db_path, target_date=None):
    path = Path(db_path).resolve(strict=True)

    # 唯讀連線，不修改原始資料庫
    conn = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    )

    conn.row_factory = sqlite3.Row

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

        results = []

        for elder in elders:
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
            """, (elder["elder_id"],)).fetchall()

            groups = defaultdict(list)

            for row in rows:
                day = parse_time(
                    row["recorded_at"]
                ).date().isoformat()

                if target_date and day != target_date:
                    continue

                groups[day].append(row)

            home = (
                elder["home_lat"],
                elder["home_lng"]
            )

            known_places = parse_known_places(
                elder["known_places"]
            )

            for day, day_rows in sorted(groups.items()):
                features = extract_features(
                    day_rows, home, known_places
                )

                results.append({
                    "elder_code": elder["display_code"],
                    "date": day,
                    **features
                })

        return results

    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--db", required=True)
    parser.add_argument("--date")

    args = parser.parse_args()

    results = run(args.db, args.date)

    print(json.dumps(
        results,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()
