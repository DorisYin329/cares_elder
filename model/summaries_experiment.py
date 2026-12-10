"""LLM 摘要實驗：在資料庫「副本」上重寫摘要，不動正式資料庫；確認後才用 --apply-to 套用。

步驟一（實驗，只寫副本；--use-llm 才呼叫 API 計費）：
    python model/summaries_experiment.py --elder E003 --from 2026-10-28 --to 2026-10-29 --use-llm
    python model/summaries_experiment.py --elder all --use-llm            # 全部長者、全部日期（約 600 次以上呼叫）
    加 --limit 20 可只跑前 20 筆試水溫。
步驟二（確認副本內容後套用；會先備份目標資料庫）：
    python model/summaries_experiment.py --apply-to database_design/cares.db
    只會把副本裡「不是 mock-template」的摘要（gpt-4o-mini／rule-fallback）覆蓋進目標庫，並追加 llm_call_log。
"""
import argparse
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--elder", default=None, help="E003 或 all")
ap.add_argument("--from", dest="d0", default="0000-00-00")
ap.add_argument("--to", dest="d1", default="9999-99-99")
ap.add_argument("--use-llm", action="store_true")
ap.add_argument("--limit", type=int, default=None)
ap.add_argument("--src", default="database_design/cares.db")
ap.add_argument("--dst", default="database_design/cares_llm_experiment.db")
ap.add_argument("--apply-to", default=None)
args = ap.parse_args()
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))


def apply_to(target: str, exp: str) -> None:
    backup = Path(target).with_name(f"{Path(target).stem}_backup_before_llm_summaries_{datetime.now():%Y%m%d_%H%M%S}.db")
    shutil.copy(target, backup)
    print(f"已備份 {target} → {backup}")
    conn = sqlite3.connect(target)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("ATTACH DATABASE ? AS exp", (exp,))
    with conn:
        n = conn.execute("INSERT OR REPLACE INTO daily_summaries SELECT * FROM exp.daily_summaries WHERE llm_model != 'mock-template'").rowcount
        # llm_call_log：只追加實驗副本裡「比目標庫更晚」的紀錄（以 call_id 去重）
        m = conn.execute("INSERT OR IGNORE INTO llm_call_log SELECT * FROM exp.llm_call_log WHERE is_mock = 0 AND call_id NOT IN (SELECT call_id FROM main.llm_call_log)").rowcount
    print(f"已套用摘要 {n} 筆、追加 llm_call_log {m} 筆；完整性檢查：", conn.execute("PRAGMA integrity_check").fetchone()[0],
          "｜外鍵檢查：", conn.execute("PRAGMA foreign_key_check").fetchall()[:3])
    conn.close()


if args.apply_to:
    apply_to(args.apply_to, args.dst)
    sys.exit(0)

if not args.elder:
    sys.exit("請用 --elder E003 或 --elder all，或用 --apply-to 套用已完成的實驗副本。")
shutil.copy(args.src, args.dst)
os.environ["CARES_DB"] = args.dst

import pandas as pd  # noqa: E402
import db_access as dba  # noqa: E402
from summaries_db import write_daily_summaries  # noqa: E402

conn = dba.connect()
sql = ("SELECT e.display_code AS elder_id, r.* FROM daily_results r JOIN elders e ON e.elder_id=r.elder_id "
       "WHERE r.date BETWEEN ? AND ?" + ("" if args.elder.lower() == "all" else " AND e.display_code=?") + " ORDER BY r.date, e.display_code")
params = [args.d0, args.d1] + ([] if args.elder.lower() == "all" else [args.elder])
res = pd.read_sql_query(sql, conn, params=params)
res = res.loc[:, ~res.columns.duplicated()]
df = res.merge(dba.load_daily_dataframe(), on=["elder_id", "date"], how="left")
if args.limit:
    df = df.head(args.limit)
old = {(r[0], r[1]): r[2] for r in conn.execute("SELECT e.display_code, s.date, s.summary_text FROM daily_summaries s JOIN elders e ON e.elder_id=s.elder_id")}
conn.close()
print(f"範圍內共 {len(df)} 天，{'將呼叫 LLM（計費；每天 1 次，驗證失敗會多 1 次）' if args.use_llm else 'mock 模式（不計費）'}")

total = {}
for i in range(0, len(df), 25):
    part = write_daily_summaries(df.iloc[i:i + 25], use_llm=args.use_llm, replace=True)
    for k, v in part.items():
        total[k] = total.get(k, 0) + v
    print(f"  進度 {min(i + 25, len(df))}/{len(df)}  {total}", flush=True)

conn = dba.connect()
logs = conn.execute("SELECT status, count(*), coalesce(sum(input_tokens),0), coalesce(sum(output_tokens),0) FROM llm_call_log WHERE rowid > (SELECT max(rowid) - ? FROM llm_call_log) GROUP BY 1",
                    (max(total.get("寫入", 0) * 2, 1),)).fetchall()
print("\n結果統計：", total)
if total.get("失敗"):
    print(f"❌ 有 {total['失敗']} 筆產生失敗，這些日期的摘要沒有被改寫（下面「現在」仍是舊內容）。請往上捲找「摘要產生失敗」那幾行的錯誤訊息。")
print("最近呼叫紀錄（狀態, 次數, 輸入token, 輸出token）：", [tuple(x) for x in logs])
shown = 0
for r in conn.execute("SELECT e.display_code, s.date, s.summary_text, s.llm_model FROM daily_summaries s JOIN elders e ON e.elder_id=s.elder_id "
                      "WHERE s.date BETWEEN ? AND ? ORDER BY s.date DESC, 1", (args.d0, args.d1)):
    if (r[0], r[1]) in old and shown < 8 and (args.elder.lower() == "all" or r[0] == args.elder):
        print(f"\n[{r[0]} {r[1]}] 原本：{old[(r[0], r[1])]}\n    現在（{r[3]}）：{r[2]}")
        shown += 1
print(f"\n副本：{args.dst}（正式資料庫未改動）。滿意後執行：python model/summaries_experiment.py --apply-to database_design/cares.db")
