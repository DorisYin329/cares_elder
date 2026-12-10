"""在 cares.db 加上「模擬用答案表」simulation_labels，並從舊 CSV 填入。

這張表不屬於 18 張正式資料表，也不畫進 ERD：它只放模擬資料才有的「正確答案」
（哪天是異常、是哪種情境），訓練和驗證要拿它來對答案。真實上線時不會有答案，
這張表直接丟掉即可，其他 18 張表不受影響。

用法：python add_simulation_tables.py [資料庫路徑]    （預設 database_design/cares.db）
已有資料時拒絕重複寫入。
"""
import csv
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"

DDL = """
CREATE TABLE IF NOT EXISTS simulation_labels (
    elder_id TEXT NOT NULL,                        -- 長者編號
    date DATE NOT NULL,                            -- 日期
    expected_label TEXT NOT NULL CHECK (expected_label IN ('normal', 'abnormal')),  -- 正確答案
    scenario TEXT NOT NULL,                        -- 模擬情境（正常日、停留過久…）
    persona_type TEXT,                             -- 當天模擬所用的型態
    PRIMARY KEY (elder_id, date),
    FOREIGN KEY (elder_id, date) REFERENCES daily_features (elder_id, date)
);
"""


def iso_date(s: str) -> str:
    y, m, d = s.split("/")
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def main(db_path: Path):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(DDL)
    if conn.execute("SELECT count(*) FROM simulation_labels").fetchone()[0]:
        sys.exit("simulation_labels 已有資料，不重複寫入。")
    code2id = dict(conn.execute("SELECT display_code, elder_id FROM elders"))
    with open(DATA / "elderly_routes.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    with conn:
        conn.executemany(
            "INSERT INTO simulation_labels (elder_id,date,expected_label,scenario,persona_type) VALUES (?,?,?,?,?)",
            [(code2id[r["elder_id"]], iso_date(r["date"]), r["expected_label"], r["scenario"], r["persona_type"])
             for r in rows])
    print("寫入", conn.execute("SELECT count(*) FROM simulation_labels").fetchone()[0], "筆；外鍵檢查：",
          conn.execute("PRAGMA foreign_key_check").fetchall() or "無問題")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "cares.db")
