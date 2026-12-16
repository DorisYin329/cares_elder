import argparse
import json
import sqlite3

from pathlib import Path

from gps_known_place_learner import learn_known_places
from gps_feature_extractor import distance_m


MERGE_RADIUS_M = 150


def confirm_place(
    db_path,
    elder_code,
    as_of_date,
    candidate_name,
    place_name,
    apply=False
):
    place_name = place_name.strip()

    if not place_name:
        raise ValueError("地點名稱不可為空")

    path = Path(db_path).resolve(strict=True)

    # 取得自動學習結果
    learned = learn_known_places(
        path,
        as_of_date
    )

    elder_result = next(
        (
            item for item in learned
            if item["elder_code"] == elder_code
        ),
        None
    )

    if elder_result is None:
        raise ValueError("找不到長者學習紀錄")

    candidate = next(
        (
            p for p in elder_result["places"]
            if p["name"] == candidate_name
        ),
        None
    )

    if candidate is None:
        raise ValueError("找不到指定學習地點")

    new_place = {
        "name": place_name,
        "lat": candidate["lat"],
        "lng": candidate["lng"],
        "source": "auto"
    }

    mode = "rw" if apply else "ro"

    conn = sqlite3.connect(
        path.as_uri() + f"?mode={mode}",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    try:
        conn.execute("PRAGMA foreign_keys = ON")

        if apply:
            conn.execute("BEGIN IMMEDIATE")

        elder = conn.execute("""
            SELECT elder_id, known_places
            FROM elders
            WHERE display_code = ?
              AND status = '使用中'
        """, (elder_code,)).fetchone()

        if elder is None:
            raise ValueError("找不到使用中的長者")

        raw = elder["known_places"]

        places = json.loads(raw) if raw else []

        if not isinstance(places, list):
            raise ValueError("熟悉地點格式錯誤")

        # 防止相同位置重複新增
        for old in places:

            if not isinstance(old, dict):
                raise ValueError("既有地點格式錯誤")

            old_coord = (
                float(old["lat"]),
                float(old["lng"])
            )

            new_coord = (
                new_place["lat"],
                new_place["lng"]
            )

            if distance_m(
                old_coord,
                new_coord
            ) <= MERGE_RADIUS_M:

                if apply:
                    conn.rollback()

                return {
                    "elder_code": elder_code,
                    "status": "already_exists",
                    "existing_name": old.get("name"),
                    "place_count": len(places)
                }

        old_count = len(places)

        places.append(new_place)

        if apply:
            cursor = conn.execute("""
                UPDATE elders
                SET known_places = ?
                WHERE elder_id = ?
                  AND status = '使用中'
            """, (
                json.dumps(
                    places,
                    ensure_ascii=False
                ),
                elder["elder_id"]
            ))

            if cursor.rowcount != 1:
                raise RuntimeError("熟悉地點更新失敗")

            conn.commit()

        return {
            "elder_code": elder_code,
            "candidate_name": candidate_name,
            "confirmed_name": place_name,
            "visit_days": candidate["visit_days"],
            "verified_normal_days": candidate[
                "verified_normal_days"
            ],
            "old_place_count": old_count,
            "new_place_count": len(places),
            "status": "saved" if apply else "preview",
            "normal_day_approved": False
        }

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--db", required=True)
    parser.add_argument("--elder", required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--name", required=True)

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    result = confirm_place(
        args.db,
        args.elder,
        args.as_of,
        args.candidate,
        args.name,
        args.apply
    )

    print(json.dumps(
        result,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()