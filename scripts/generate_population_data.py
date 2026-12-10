"""
產生「族群模型」用的合成資料：每種主要型態各自生出好幾位不同的虛擬長者，各自
一段時間的行走時間、距離等行為資料。

跟 scripts/generate_synthetic_data.py 的差異：那支是產生「5位長者本人」的資料
（型態混在一個人的120天裡，給個人模型用）；這支是「每種主要型態底下，好幾位
不同的人」的資料，專門給族群模型用——新長者還沒有自己的歷史資料之前，先套用
「這個型態的人大概都長怎樣」當作暫時基準。

⚠️ 版本更新：虛擬長者不再一輩子固定一種型態，而是像elderly_routes.csv一樣
「一人多型態」——每位虛擬長者有自己的型態出現比例，大部分時候做「主要型態」
（決定命名跟分組），偶爾混雜其他型態（詳見model/population_profiles.py）。

執行方式（在專案根目錄）：
    python scripts/generate_population_data.py
會產生：
    data/population_routes.csv
"""

import random
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "model"))

from population_profiles import (  # noqa: E402
    ABNORMAL_RATIO,
    ANOMALY_TYPES,
    TYPE_NAMES,
    generate_abnormal_day,
    generate_normal_day,
    make_virtual_elder,
)

ELDERS_PER_TYPE = 60
DAYS_PER_ELDER = 60
OUTPUT_PATH = PROJECT_ROOT / "data" / "population_routes.csv"

random.seed(42)


def make_dates(n, start="2026-01-01"):
    import datetime

    d0 = datetime.date.fromisoformat(start)
    return [(d0 + datetime.timedelta(days=i)).isoformat() for i in range(n)]


def main() -> None:
    dates = make_dates(DAYS_PER_ELDER)
    all_records = []

    for primary_type in TYPE_NAMES:
        for elder_index in range(1, ELDERS_PER_TYPE + 1):
            profile = make_virtual_elder(primary_type, elder_index)

            day_indices = list(range(DAYS_PER_ELDER))
            n_abnormal = round(DAYS_PER_ELDER * ABNORMAL_RATIO)
            abnormal_days = set(random.sample(day_indices, n_abnormal))

            types_pool = ANOMALY_TYPES[:]
            random.shuffle(types_pool)
            repeats = (n_abnormal // len(types_pool)) + 1
            chosen_types = (types_pool * repeats)[:n_abnormal]
            random.shuffle(chosen_types)
            type_map = dict(zip(sorted(abnormal_days), chosen_types))

            for i, date in enumerate(dates):
                if i in abnormal_days:
                    rec = generate_abnormal_day(profile, date, type_map[i])
                else:
                    rec = generate_normal_day(profile, date)
                all_records.append(rec)

    dataframe = pd.DataFrame(all_records)
    dataframe["visited_places"] = dataframe["visited_places"].apply(lambda places: " → ".join(places))

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    dataframe.to_csv(OUTPUT_PATH, index=False, encoding="utf-8-sig")

    normal_count = int((dataframe["expected_label"] == "normal").sum())
    abnormal_count = len(dataframe) - normal_count
    n_elders = dataframe["virtual_elder_id"].nunique()

    print(f"共產生 {len(dataframe)} 筆族群資料（5種主要型態 x {ELDERS_PER_TYPE}位虛擬長者 x {DAYS_PER_ELDER}天）")
    print(f"虛擬長者人數：{n_elders}")
    print(f"正常：{normal_count} 筆／異常：{abnormal_count} 筆")

    print("\n各主要型態虛擬長者人數：")
    print(dataframe.groupby("primary_type")["virtual_elder_id"].nunique())

    print("\n驗證是否真的一人多型態（隨機抽3位虛擬長者，看實際型態分布）：")
    sample_elders = dataframe["virtual_elder_id"].drop_duplicates().sample(3, random_state=42)
    for elder_id in sample_elders:
        elder_days = dataframe[(dataframe["virtual_elder_id"] == elder_id) & (dataframe["expected_label"] == "normal")]
        primary = elder_days["primary_type"].iloc[0]
        print(f"  {elder_id}（主要型態：{primary}）實際型態分布：")
        print(f"    {elder_days['day_type'].value_counts(normalize=True).round(2).to_dict()}")

    print(f"\n已寫入：{OUTPUT_PATH.resolve()}")
    print("\n提醒：母體範圍(POPULATION_RANGES)是假設出來的合成資料，尚未經真實資料驗證。")


if __name__ == "__main__":
    main()
