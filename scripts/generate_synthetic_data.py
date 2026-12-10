"""
產生模擬長者移動資料（放大版）。

人物設定跟單日產生邏輯搬到 model/persona_profiles.py 了（跟每日自動排程
scripts/run_daily_ingestion.py 共用同一套，不會兩邊定義不一致）。這支程式只負責
「一次產生120天份的歷史資料」，給 model/train.py 訓練模型用。

異常比例維持20%不變，異常情境維持原本六種輪流出現。

執行方式（在專案根目錄）：
    python scripts/generate_synthetic_data.py
會覆寫 data/llm_output.json，之後要接著跑：
    python convert.py
    python model/train.py
"""

import json
import random
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "model"))

from persona_profiles import (  # noqa: E402
    ANOMALY_TYPES,
    PERSONAS,
    abnormal_record,
    normal_record,
)


DAYS_PER_PERSONA = 120
ABNORMAL_RATIO = 0.2  # 跟原本150筆版本一致

OUTPUT_PATH = PROJECT_ROOT / "data" / "llm_output.json"

random.seed(42)


def make_dates(n=120, start="2026-07-01"):
    import datetime

    d0 = datetime.date.fromisoformat(start)
    return [(d0 + datetime.timedelta(days=i)).isoformat() for i in range(n)]


def main() -> None:
    dates = make_dates(DAYS_PER_PERSONA)

    all_records = []

    for uid in PERSONAS:
        day_indices = list(range(DAYS_PER_PERSONA))
        n_abnormal = round(DAYS_PER_PERSONA * ABNORMAL_RATIO)
        abnormal_days = sorted(random.sample(day_indices, n_abnormal))

        types_pool = ANOMALY_TYPES[:]
        random.shuffle(types_pool)
        repeats = (n_abnormal // len(types_pool)) + 1
        chosen_types = (types_pool * repeats)[:n_abnormal]
        random.shuffle(chosen_types)

        type_map = dict(zip(abnormal_days, chosen_types))

        for i, date in enumerate(dates):
            if i in abnormal_days:
                rec = abnormal_record(uid, date, type_map[i])
            else:
                rec = normal_record(uid, date)
            all_records.append(rec)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(all_records, f, ensure_ascii=False, indent=2)

    normal_count = sum(1 for r in all_records if r["expected_label"] == "normal")
    abnormal_count = len(all_records) - normal_count

    print(f"共產生 {len(all_records)} 筆資料（{len(PERSONAS)}人 x {DAYS_PER_PERSONA}天）")
    print(f"已寫入：{OUTPUT_PATH.resolve()}")
    print(f"正常：{normal_count} 筆／異常：{abnormal_count} 筆")
    print(f"平均每人正常資料：{normal_count / len(PERSONAS):.0f} 筆")


if __name__ == "__main__":
    main()
