import argparse
import json
import sqlite3

from datetime import date, datetime, timezone, timedelta
from pathlib import Path

from gps_feature_extractor import (
    clean_points,
    parse_time,
    extract_features,
    parse_known_places
)

from gps_route_learner import (
    classify_points,
    build_route_segments
)


TZ = timezone(timedelta(hours=8))


def confirm_route(
    db_path,
    elder_code,
    target_date,
    member_id,
    note=None,
    apply=False
):

    day = date.fromisoformat(target_date)

    if day >= datetime.now(TZ).date():
        raise ValueError("只能確認已結束日期的歷史路線")

    path = Path(db_path).resolve(strict=True)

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
            SELECT *
            FROM elders
            WHERE display_code = ?
              AND status = '使用中'
        """, (elder_code,)).fetchone()

        if elder is None:
            raise ValueError("找不到使用中的長者")

        # 僅允許主要聯絡人確認
        permission = conn.execute("""
            SELECT 1
            FROM family
            WHERE elder_id = ?
              AND member_id = ?
              AND is_primary = 1
        """, (
            elder["elder_id"],
            member_id
        )).fetchone()

        if permission is None:
            raise PermissionError("沒有歷史路線確認權限")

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

        day_rows = []

        for row in rows:

            try:
                recorded_date = parse_time(
                    row["recorded_at"]
                ).date()

            except (ValueError, TypeError):
                continue

            if recorded_date == day:
                day_rows.append(row)

        features = extract_features(
            day_rows,
            home,
            known_places
        )

        points = classify_points(
            clean_points(day_rows),
            home
        )

        segments = build_route_segments(points)

        reasons = []

        if not features.get("full_day_observed", False):
            reasons.append("全天觀測條件不足")

        if not segments:
            reasons.append("沒有有效歷史路線")

        if features.get("gap_count", 0) > 0:
            reasons.append("存在定位中斷")

        if features.get("speed_jump_count", 0) > 0:
            reasons.append("存在異常速度跳點")

        result = {
            "elder_code": elder_code,
            "date": target_date,
            "raw_points": len(day_rows),
            "valid_points": len(points),
            "reference_segments": len(segments),
            "full_day_observed": features.get(
                "full_day_observed", False
            ),
            "quality_status": features["quality_status"],
            "quality_passed": not reasons,
            "reasons": reasons,
            "written": False,
            "normal_day_approved": False,
            "training_eligible": False
        }

        if reasons:

            result["status"] = "rejected"

            if apply:
                conn.rollback()

            return result

        existing = conn.execute("""
            SELECT status
            FROM gps_route_confirmations
            WHERE elder_id = ?
              AND date = ?
        """, (
            elder["elder_id"],
            target_date
        )).fetchone()

        if existing is not None:

            result["status"] = "already_exists"
            result["existing_status"] = existing["status"]

            if apply:
                conn.rollback()

            return result

        if not apply:

            result["status"] = "preview"
            return result

        if not note or not note.strip():
            raise ValueError("正式確認必須填寫確認備註")

        conn.execute("""
            INSERT INTO gps_route_confirmations (
                elder_id,
                date,
                confirmed_by,
                confirmed_at,
                status,
                note
            )
            VALUES (?, ?, ?, ?, '已確認', ?)
        """, (
            elder["elder_id"],
            target_date,
            member_id,
            datetime.now(TZ).isoformat(timespec="seconds"),
            note.strip()
        ))

        conn.commit()

        result["status"] = "saved"
        result["written"] = True

        return result

    except Exception:

        if apply:
            conn.rollback()

        raise

    finally:
        conn.close()


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--db", required=True)
    parser.add_argument("--elder", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--member", required=True)
    parser.add_argument("--note")
    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    result = confirm_route(
        args.db,
        args.elder,
        args.date,
        args.member,
        args.note,
        args.apply
    )

    print(json.dumps(
        result,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    main()