"""
把 models/population_model.pkl 裡面的內容，轉成白話文字印出來看。

因為模型檔是joblib存的二進位檔，不能直接用文字編輯器打開，這支程式
負責載入、解讀，把GMM自動找出來的幾群「正常樣子」還原成看得懂的數字
（例如平常幾點出門、走幾公里），方便報告或討論時直接看。

執行方式（在專案根目錄，需先跑過 model/train_population.py）：
    python model/inspect_population_model.py
"""

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import FEATURE_COLUMNS, FEATURE_LABELS, FEATURE_UNITS  # noqa: E402

MODEL_PATH = Path("models/population_model.pkl")


def main() -> None:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"找不到{MODEL_PATH}（請先跑 python model/train_population.py）"
        )

    bundle = joblib.load(MODEL_PATH)
    model = bundle["model"]
    scaler = bundle["scaler"]

    print("=" * 60)
    print("族群模型（population_model.pkl）內容")
    print("=" * 60)
    print(f"演算法：{bundle['algorithm']}")
    print(f"分成幾群：{bundle['n_components']} 群")
    print(f"異常判斷門檻（分數低於這個值就算異常）：{bundle['threshold']:.3f}")
    print(f"用到的特徵：{'、'.join(FEATURE_LABELS.get(c, c) for c in bundle['feature_columns'])}")

    # GMM每一群的權重（這一群大概佔全部正常資料的比例）
    weights = model.weights_

    # 把GMM學到的「群中心」從標準化後的數值，還原成原始單位（例如小時、公里）
    # 這樣才看得懂「這一群大概幾點出門、走幾公里」，而不是一串標準化後的數字
    centers_original_scale = scaler.inverse_transform(model.means_)

    demographic_columns = [c for c in bundle["feature_columns"] if c not in FEATURE_COLUMNS]

    print("\n每一群「正常樣子」的中心值（還原成原始單位）：")
    for i in range(bundle["n_components"]):
        print(f"\n【第{i + 1}群】佔全部正常資料約 {weights[i]:.1%}")
        for feature, value in zip(FEATURE_COLUMNS, centers_original_scale[i]):
            label = FEATURE_LABELS.get(feature, feature)
            unit = FEATURE_UNITS.get(feature, "")

            if feature == "departure_hour":
                hour = int(value)
                minute = int(round((value - hour) * 60))
                print(f"  {label}：約 {hour:02d}:{minute:02d}")
            else:
                print(f"  {label}：約 {value:.1f}{unit}")

        # 年齡區間、性別是one-hot欄位（0或1），還原後的值可以當作
        # 「這一群裡，這個類別大概佔多少比例」來解讀，不是像小時、公里那樣的
        # 連續數值——例如0.7代表這一群裡大約7成是這個年齡區間/性別。
        if demographic_columns:
            print("  人口統計傾向（該類別在這一群裡的大致比例）：")
            for feature, value in zip(bundle["feature_columns"][len(FEATURE_COLUMNS):], centers_original_scale[i][len(FEATURE_COLUMNS):]):
                readable = feature.replace("age_", "年齡:").replace("gender_", "性別:")
                print(f"    {readable}：約 {max(0, value):.0%}")

    print(
        "\n提醒：這幾群是GMM從60x5位虛擬長者的合成資料裡自動找出來的，"
        "不是我們事先定義的型態名稱（模型本身也不知道「規律散步型」這種標籤）。"
    )


if __name__ == "__main__":
    main()
