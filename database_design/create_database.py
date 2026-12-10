"""建立長照平台資料庫（空庫）。

用法：
    python create_database.py                 # 在本檔所在資料夾建立 care_platform.db
    python create_database.py 路徑/other.db   # 指定檔名

安全規則：目標檔案已存在時一律拒絕，不覆蓋（例如 data/elder_type_profile.db 不會被動到）。
"""
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA = HERE / "schema.sql"
DEFAULT_DB = HERE / "care_platform.db"
EXPECTED_TABLES = 18


def create(db_path: Path) -> None:
    if db_path.exists():
        sys.exit(f"已存在，不覆蓋：{db_path}\n（要重建請先自行改名或移走舊檔）")
    if sqlite3.sqlite_version_info < (3, 35, 0):
        sys.exit(f"SQLite 版本太舊：{sqlite3.sqlite_version}，需要 3.35 以上（RETURNING）")

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        conn.commit()

        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        indexes = conn.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'").fetchone()[0]
        bad_fk = conn.execute("PRAGMA foreign_key_check").fetchall()
        if len(tables) != EXPECTED_TABLES or bad_fk:
            raise RuntimeError(f"驗證失敗：資料表 {len(tables)} 張，外鍵問題 {bad_fk}")
    except Exception:
        conn.close()
        db_path.unlink(missing_ok=True)
        for ext in ("-wal", "-shm"):
            Path(str(db_path) + ext).unlink(missing_ok=True)
        raise
    conn.close()
    print(f"完成：{db_path}")
    print(f"資料表 {len(tables)} 張、索引 {indexes} 個、外鍵檢查無問題（SQLite {sqlite3.sqlite_version}）")
    for t in tables:
        print("  -", t)


if __name__ == "__main__":
    create(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_DB)
