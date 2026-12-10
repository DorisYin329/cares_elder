"""把全台警察據點（data/police_nationwide.csv，1,687 筆）寫進 cares.db 的 safety_landmarks。

用法（任何位置都可以執行）：
    python database_design/load_safety_landmarks.py                 # 寫入 database_design/cares.db
    python database_design/load_safety_landmarks.py 路徑/其他.db

安全規則：safety_landmarks 已經有資料就拒絕執行，不會重複寫入。
來源檔的座標已經是 WGS84 經緯度（原始公開資料為 TWD97，已事先轉換）。
地標編號依 CSV 順序從 1 開始。
"""
import csv
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSV_PATH = HERE.parent / "data" / "police_nationwide.csv"
CATEGORY = "警察服務據點"


def main(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    if conn.execute("SELECT count(*) FROM safety_landmarks").fetchone()[0]:
        sys.exit("safety_landmarks 已經有資料，不重複寫入。")
    with open(CSV_PATH, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    with conn:
        conn.executemany(
            "INSERT INTO safety_landmarks (landmark_id, name, category, lat, lng) VALUES (?,?,?,?,?)",
            [(i, r["name"], CATEGORY, float(r["lat"]), float(r["lng"])) for i, r in enumerate(rows, 1)])
    print("寫入", conn.execute("SELECT count(*) FROM safety_landmarks").fetchone()[0], "筆警察服務據點")
    conn.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "cares.db")
