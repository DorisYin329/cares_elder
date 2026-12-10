import json
from pathlib import Path

import pandas as pd


INPUT_PATH = Path("data/llm_output.json")
OUTPUT_PATH = Path("data/elderly_routes.csv")

REQUIRED_FIELDS = [
    "elder_id",
    "persona_type",
    "date",
    "departure_hour",
    "total_distance_km",
    "max_stay_minutes",
    "route_deviation_m",
    "unknown_location_count",
    "outdoor_duration_minutes",
    "visited_places",
    "scenario",
    "expected_label",
]

NUMERIC_FIELDS = [
    "departure_hour",
    "total_distance_km",
    "max_stay_minutes",
    "route_deviation_m",
    "unknown_location_count",
    "outdoor_duration_minutes",
]


def validate_record(record: dict, index: int) -> list[str]:
    errors = []

    missing_fields = [
        field for field in REQUIRED_FIELDS if field not in record
    ]

    if missing_fields:
        errors.append(f"第 {index + 1} 筆缺少欄位：{missing_fields}")
        return errors

    for field in NUMERIC_FIELDS:
        if not isinstance(record[field], (int, float)):
            errors.append(
                f"第 {index + 1} 筆的 {field} 必須是數字"
            )

    if not isinstance(record["visited_places"], list):
        errors.append(
            f"第 {index + 1} 筆的 visited_places 必須是陣列"
        )

    if record["expected_label"] not in ["normal", "abnormal"]:
        errors.append(
            f"第 {index + 1} 筆的 expected_label "
            "只能是 normal 或 abnormal"
        )

    if not 0 <= record["departure_hour"] < 24:
        errors.append(
            f"第 {index + 1} 筆的 departure_hour 必須介於0到24"
        )

    if record["total_distance_km"] < 0:
        errors.append(
            f"第 {index + 1} 筆的 total_distance_km 不可小於0"
        )

    if record["max_stay_minutes"] < 0:
        errors.append(
            f"第 {index + 1} 筆的 max_stay_minutes 不可小於0"
        )

    return errors


def main() -> None:
    if not INPUT_PATH.exists():
        raise FileNotFoundError(
            f"找不到檔案：{INPUT_PATH}"
        )

    with INPUT_PATH.open("r", encoding="utf-8") as file:
        records = json.load(file)

    if not isinstance(records, list):
        raise ValueError("JSON最外層必須是陣列")

    all_errors = []

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            all_errors.append(
                f"第 {index + 1} 筆不是JSON物件"
            )
            continue

        all_errors.extend(validate_record(record, index))

    if all_errors:
        print("資料驗證失敗：")

        for error in all_errors:
            print(f"- {error}")

        return

    dataframe = pd.DataFrame(records)

    # 陣列無法直接漂亮存進CSV，所以轉成文字
    dataframe["visited_places"] = dataframe[
        "visited_places"
    ].apply(lambda places: " → ".join(places))

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    dataframe.to_csv(
        OUTPUT_PATH,
        index=False,
        encoding="utf-8-sig",
    )

    print("資料驗證成功")
    print(f"資料筆數：{len(dataframe)}")
    print(f"長者人數：{dataframe['elder_id'].nunique()}")
    print("\n正常與異常數量：")
    print(dataframe["expected_label"].value_counts())
    print(f"\nCSV已產生：{OUTPUT_PATH.resolve()}")


if __name__ == "__main__":
    main()