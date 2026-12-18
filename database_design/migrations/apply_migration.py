"""套用 001_accounts 到指定資料庫（可重複執行）。
用法：python database_design/migrations/apply_migration.py <db路徑> [--backup]
--backup：套用前先複製一份 <db>_backup_before_accounts_<時間>.db。
"""
import shutil, sqlite3, sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
NEW_MEMBER_COLUMNS = [
    ("password_hash", "TEXT"),                           # 密碼雜湊；NULL＝尚未設定密碼，不可密碼登入
    ("email_verified", "INTEGER NOT NULL DEFAULT 0"),    # Email 驗證狀態（目前無寄信服務，預留）
    ("last_login_at", "DATETIME"),
    ("updated_at", "DATETIME"),
]


def apply_analysis_status(conn: sqlite3.Connection) -> bool:
    """套用 Migration 004，已套用時自動跳過。"""

    columns = {
        r[1]
        for r in conn.execute(
            "PRAGMA table_info(daily_results)"
        )
    }

    required = {"analysis_status", "analysis_path"}

    if required.issubset(columns):
        return False

    if required.intersection(columns):
        raise RuntimeError("Migration 004 欄位狀態不完整")

    # 確認原始資料庫完整性
    if conn.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0] != "ok":
        raise RuntimeError("原始資料庫完整性檢查失敗")

    if conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall():
        raise RuntimeError("原始資料庫存在外鍵錯誤")

    conn.commit()

    # SQLite 重建資料表時暫時停用外鍵限制
    conn.execute("PRAGMA foreign_keys = OFF")

    try:
        before_results = conn.execute(
            "SELECT COUNT(*) FROM daily_results"
        ).fetchone()[0]

        before_summaries = conn.execute(
            "SELECT COUNT(*) FROM daily_summaries"
        ).fetchone()[0]

        sql = (
            HERE / "004_analysis_status.sql"
        ).read_text(encoding="utf-8")

        # 明確開啟交易，檢查完成後才提交
        conn.executescript("BEGIN IMMEDIATE;\n" + sql)

        after_results = conn.execute(
            "SELECT COUNT(*) FROM daily_results"
        ).fetchone()[0]

        after_summaries = conn.execute(
            "SELECT COUNT(*) FROM daily_summaries"
        ).fetchone()[0]

        if before_results != after_results:
            raise RuntimeError("每日分析結果筆數不一致")

        if before_summaries != after_summaries:
            raise RuntimeError("每日摘要筆數不一致")

        fk_errors = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if fk_errors:
            raise RuntimeError(
                f"外鍵檢查失敗：{fk_errors}"
            )

        integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                f"完整性檢查失敗：{integrity}"
            )

        conn.commit()

        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.execute("PRAGMA foreign_keys = ON")

def apply_gps_migrations(conn: sqlite3.Connection) -> list:

    applied = []

    try:
        sql = "\n".join(
            (HERE / filename).read_text(encoding="utf-8-sig")
            for filename in (
                "005_daily_normal_confirmations.sql",
                "006_gps_route_confirmations.sql",
                "009_gps_notification_places.sql"
            )
        )

        conn.executescript("BEGIN IMMEDIATE;\n" + sql)

        applied.extend(["005", "006", "009"])

        # 007：避免重複新增 feature_version
        columns = {
            r[1]
            for r in conn.execute(
                "PRAGMA table_info(daily_features)"
            )
        }

        if "feature_version" not in columns:

            conn.execute(
                (HERE / "007_daily_feature_version.sql")
                .read_text(encoding="utf-8-sig")
            )

            applied.append("007")

        # 008：GPS 每日觀測特徵
        conn.execute(
            (HERE / "008_gps_daily_observations.sql")
            .read_text(encoding="utf-8-sig")
        )

        applied.append("008")

        integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                f"資料庫完整性檢查失敗：{integrity}"
            )

        fk_errors = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if fk_errors:
            raise RuntimeError(
                f"資料庫外鍵檢查失敗：{fk_errors}"
            )

        conn.commit()

        return applied

    except Exception:
        conn.rollback()
        raise


def apply(db_path: str, backup: bool = False) -> dict:
    p = Path(db_path)
    if not p.exists():
        raise FileNotFoundError(db_path)
    bak = None
    if backup:
        bak = p.with_name(f"{p.stem}_backup_before_accounts_{datetime.now():%Y%m%d_%H%M%S}.db")
        shutil.copy(p, bak)
    conn = sqlite3.connect(p)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        have = {r[1] for r in conn.execute("PRAGMA table_info(member)")}
        added = []
        for name, typ in NEW_MEMBER_COLUMNS:
            if name not in have:
                conn.execute(f"ALTER TABLE member ADD COLUMN {name} {typ}")
                added.append(name)
        conn.executescript((HERE / "001_accounts.sql").read_text(encoding="utf-8"))
        conn.executescript((HERE / "002_weekly_summaries.sql").read_text(encoding="utf-8"))

        conn.executescript((HERE / "003_devices.sql").read_text(encoding="utf-8"))
        conn.commit()

        # Migration 004：每日分析狀態
        analysis_migrated = apply_analysis_status(conn)

        # Migration 005～009：真實 GPS 分析
        gps_migrations = apply_gps_migrations(conn)

        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        fk = conn.execute("PRAGMA foreign_key_check").fetchall()

    finally:
        conn.close()
    return {"added_columns": added, "analysis_migrated": analysis_migrated, "gps_migrations": gps_migrations, "integrity": integrity, "foreign_key_errors": fk, "backup": str(bak) if bak else None}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(apply(sys.argv[1], backup="--backup" in sys.argv))
