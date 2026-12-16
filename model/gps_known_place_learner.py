import argparse
import json

from collections import defaultdict
from datetime import date, timedelta

from gps_feature_extractor import run, distance_m


# 熟悉地點學習參數
LOOKBACK_DAYS = 30
CLUSTER_RADIUS_M = 150
MIN_VISIT_DAYS = 3
MIN_STAY_MINUTES = 10


def cluster_places(visits):
    clusters = []

    for visit in visits:
        coord = (visit["lat"], visit["lng"])

        matched = None
        nearest_distance = float("inf")

        # 尋找距離最近的既有地點群組
        for cluster in clusters:
            dist = distance_m(
                coord, cluster["center"]
            )

            # 避免群組中心持續漂移
            within_cluster = all(
                distance_m(coord, old_coord)
                <= CLUSTER_RADIUS_M
                for old_coord in cluster["coords"]
            )

            if (
                dist <= CLUSTER_RADIUS_M
                and within_cluster
                and dist < nearest_distance
            ):
                matched = cluster
                nearest_distance = dist

        # 尚未有相同地點，建立新群組
        if matched is None:
            matched = {
                "center": coord,
                "coords": [],
                "visits": [],
                "dates": set()
            }

            clusters.append(matched)

        matched["coords"].append(coord)
        matched["visits"].append(visit)
        matched["dates"].add(visit["date"])

        # 更新地點中心座標
        coords = matched["coords"]

        matched["center"] = (
            sum(p[0] for p in coords) / len(coords),
            sum(p[1] for p in coords) / len(coords)
        )

    return clusters


def learn_known_places(
    db_path,
    as_of_date,
    approved_normal_dates=None
):
    approved_normal_dates = set(
        approved_normal_dates or []
    )

    end_date = date.fromisoformat(as_of_date)

    start_date = end_date - timedelta(
        days=LOOKBACK_DAYS
    )

    # 共用既有 GPS 特徵轉換程式
    daily_results = run(db_path)

    elder_visits = defaultdict(list)

    for daily in daily_results:
        elder_code = daily["elder_code"]
        daily_date = date.fromisoformat(
            daily["date"]
        )

        # 只使用分析日期以前的歷史資料
        if not start_date <= daily_date < end_date:
            continue

        elder_visits.setdefault(elder_code, [])

        if daily["quality_status"] == "insufficient_data":
            continue

        for place in daily.get("visited_places") or []:

            # 已經是熟悉地點，不需重新學習
            if place["type"] == "熟悉地點":
                continue

            if place["stay_minutes"] < MIN_STAY_MINUTES:
                continue

            elder_visits[elder_code].append({
                "date": daily["date"],
                "lat": place["lat"],
                "lng": place["lng"],
                "stay_minutes": place["stay_minutes"],
                "start_time": place["start_time"],
                "end_time": place["end_time"],

                # 正常日必須另外經過確認
                "normal_verified": (
                    f"{elder_code}:{daily['date']}"
                    in approved_normal_dates
                    and daily.get("full_day_observed", False)
                )
            })

    results = []

    for elder_code, visits in elder_visits.items():
        clusters = cluster_places(visits)

        places = []

        for cluster in clusters:
            visit_days = len(cluster["dates"])
            visit_count = len(cluster["visits"])

            total_minutes = sum(
                v["stay_minutes"]
                for v in cluster["visits"]
            )

            verified_dates = {
                v["date"]
                for v in cluster["visits"]
                if v["normal_verified"]
            }

            verified_days = len(verified_dates)

            if verified_days >= MIN_VISIT_DAYS:
                status = "候選熟悉地點_待確認"

            elif visit_days >= MIN_VISIT_DAYS:
                status = "重複拜訪地點_待驗證"

            else:
                status = "持續觀察"

            places.append({
                "lat": round(cluster["center"][0], 6),
                "lng": round(cluster["center"][1], 6),
                "visit_days": visit_days,
                "visit_count": visit_count,
                "visit_dates": sorted(cluster["dates"]),
                "verified_normal_days": verified_days,
                "total_stay_minutes": round(
                    total_minutes, 1
                ),
                "average_stay_minutes": round(
                    total_minutes / visit_count, 1
                ),
                "status": status,
                "source": "auto",
                "requires_confirmation": True,
                "visits": [
                    {
                        "date": v["date"],
                        "start_time": v["start_time"],
                        "end_time": v["end_time"],
                        "stay_minutes": v["stay_minutes"]
                    }
                    for v in cluster["visits"]
                ]
            })

        # 優先顯示拜訪天數最多的地點
        places.sort(
            key=lambda p: (
                p["visit_days"],
                p["total_stay_minutes"]
            ),
            reverse=True
        )

        for i, place in enumerate(places, start=1):
            place["name"] = f"學習地點 {i}"

        results.append({
            "elder_code": elder_code,
            "analysis_date": as_of_date,
            "lookback_days": LOOKBACK_DAYS,
            "detected_places": len(places),

            "repeated_places": sum(
                p["visit_days"] >= MIN_VISIT_DAYS
                for p in places
            ),

            "candidate_count": sum(
                p["status"] == "候選熟悉地點_待確認"
                for p in places
            ),

            "places": places
        })

    return results


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--db",
        required=True
    )

    parser.add_argument(
        "--as-of",
        required=True
    )

    parser.add_argument(
        "--normal-date",
        action="append",
        default=[],
        help="已確認正常日，例如 E001:2026-12-15"
    )

    args = parser.parse_args()

    results = learn_known_places(
        args.db,
        args.as_of,
        args.normal_date
    )

    print(json.dumps(
        results,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()