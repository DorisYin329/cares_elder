"""把現有的每日判斷結果 CSV 寫進 cares.db 的 daily_results（不重訓、不動模型檔）。

用法（在專案根目錄）：
    python model/load_results_to_db.py                       # 預設讀 data/results/training_results_v2.csv
    python model/load_results_to_db.py 其他結果.csv

用途：train.py 重新訓練時會自動寫入 daily_results；這支程式是「不重訓、只把磁碟上現有結果存進資料庫」。
同一位長者同一天已有紀錄時覆蓋，可重複執行。
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db_access import DB_PATH, save_daily_results  # noqa: E402

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/results/training_results_v2.csv")
df = pd.read_csv(path)
n = save_daily_results(df)
print(f"已把 {path} 的 {n} 筆每日判斷結果寫入 {DB_PATH} 的 daily_results")
