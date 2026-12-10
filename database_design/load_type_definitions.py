"""把 5 種既有型態與族群範圍寫入 cares.db 的 type_definitions。

範圍來自 model/population_profiles.py 的 POPULATION_RANGES，那是我們自己假設的
合成範圍，不是真實調查結果（source 欄位有標明）。表內已有資料時不會重複寫入。

用法（在專案根目錄）：
    python database_design/load_type_definitions.py
"""
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
from population_profiles import POPULATION_RANGES  # noqa: E402

DB_PATH = Path(os.environ.get("CARES_DB", "database_design/cares.db"))
SOURCE = "population_profiles.py（合成假設範圍，非真實調查）"
DESCRIPTIONS = {
    "規律散步型": "固定在清晨外出散步，常去公園與早餐店，之後回家。",
    "居家少外出型": "大部分時間在家，偶爾在住家附近短暫走動。",
    "市場採買型": "上午外出到市場採買，移動距離與停留時間都較長。",
    "經常就醫型": "定期往返診所或醫院，停留時間較長。",
    "社區活動型": "下午前往社區據點參加活動，停留與在外時間較長。",
}


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    if conn.execute("SELECT COUNT(*) FROM type_definitions").fetchone()[0]:
        print("type_definitions 已有資料，不重複寫入。")
        return
    now = datetime.now(timezone(timedelta(hours=8)))
    stamp, today = now.strftime("%Y-%m-%d %H:%M:%S"), now.strftime("%Y-%m-%d")
    with conn:
        for type_id, (name, r) in enumerate(POPULATION_RANGES.items(), start=1):
            conn.execute(
                "INSERT INTO type_definitions (type_id, type_name, status, description, departure_min, departure_max, "
                "distance_min, distance_max, max_stay_min, max_stay_max, deviation_min, deviation_max, outdoor_min, "
                "outdoor_max, source, version, valid_from, valid_to, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (type_id, name, "採用", DESCRIPTIONS.get(name), *r["departure"], *r["distance"], *r["max_stay"],
                 *r["deviation"], *r["outdoor"], SOURCE, 1, today, None, stamp, stamp))
    print(f"已寫入 type_definitions：{len(POPULATION_RANGES)} 筆")
    conn.close()


if __name__ == "__main__":
    main()
