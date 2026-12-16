import argparse
import json
import sqlite3

from pathlib import Path
from datetime import date, datetime, timezone, timedelta

import pandas as pd

from gps_model_engine import validate_features
from gps_route_learner import ROUTE_FEATURE_VERSION


TZ = timezone(timedelta(hours=8))


def confirm_normal_day(
    db_path,
    elder_code,
    target_date,
    member_id,
    status,
    note,
    apply=False
):

    if status not in ("正常", "異常"):
        raise ValueError("無效的確認狀態")

    if date.fromisoformat(target_date) >= datetime.now(TZ).date():
        raise ValueError("只能確認已結束的日期")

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
            SELECT elder_id
            FROM elders
            WHERE display_code = ?
              AND status = '使用中'
        """, (elder_code,)).fetchone()

        if elder is None:
            raise ValueError("找不到使用中的長者")

        elder_id = elder["elder_id"]

        permission = conn.execute("""
            SELECT 1
            FROM family
            WHERE elder_id = ?
              AND member_id = ?
              AND is_primary = 1
        """, (elder_id, member_id)).fetchone()

        if permission is None:
            raise PermissionError("沒有正常日確認權限")

        features = conn.execute("""
            SELECT *
            FROM daily_features
            WHERE elder_id = ?
              AND date = ?
        """, (elder_id, target_date)).fetchone()

        result = {
            "elder_code": elder_code,
            "date": target_date,
            "confirmation": status,
            "written": False,
            "status": "rejected",
            "reasons": []
        }

        if features is None:

            result["reasons"].append(
                "尚未建立完整每日特徵"
            )

            return result

        if features["feature_version"] != ROUTE_FEATURE_VERSION:

            result["reasons"].append(
                "每日特徵版本不符"
            )

            return result

        try:

            validate_features(
                pd.DataFrame([dict(features)])
            )

        except ValueError as exc:

            result["reasons"].append(str(exc))

            return result

        existing = conn.execute("""
            SELECT status
            FROM daily_normal_confirmations
            WHERE elder_id = ?
              AND date = ?
        """, (elder_id, target_date)).fetchone()

        if existing is not None:

            result["status"] = "already_exists"
            result["existing_status"] = existing["status"]

            return result

        if not apply:

            result["status"] = "preview"

            return result

        if not note or not note.strip():
            raise ValueError("必須填寫確認備註")

        conn.execute("""
            INSERT INTO daily_normal_confirmations (
                elder_id,
                date,
                confirmed_by,
                confirmed_at,
                status,
                note
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            elder_id,
            target_date,
            member_id,
            datetime.now(TZ).isoformat(
                timespec="seconds"
            ),
            status,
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

    parser.add_argument(
        "--status",
        choices=["正常", "異常"],
        required=True
    )

    parser.add_argument("--note")
    parser.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    result = confirm_normal_day(
        args.db,
        args.elder,
        args.date,
        args.member,
        args.status,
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