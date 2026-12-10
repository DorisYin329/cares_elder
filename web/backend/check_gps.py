"""檢查 GPS 是否成功寫入資料庫（唯讀，不修改資料，不顯示座標與金鑰）。
用法：python check_gps.py [資料庫路徑] [--last N]
預設資料庫：環境變數 CARES_DB，否則 ..\\database_design\\cares.db"""
import os, sqlite3, sys
from pathlib import Path
args = [a for a in sys.argv[1:] if not a.startswith("--")]
last = int(sys.argv[sys.argv.index("--last") + 1]) if "--last" in sys.argv else 5
if "--last" in sys.argv and args and args[-1] == str(last): args = args[:-1]
db = args[0] if args else os.environ.get("CARES_DB") or str(Path(__file__).parent.parent.parent / "database_design" / "cares.db")
q = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
print("資料庫：", db)
print("\n【定位裝置】（device）")
for r in q.execute("select e.display_code,d.device_name,d.status,d.last_seen_at,d.last_battery,d.created_at from device d join elders e on e.elder_id=d.elder_id order by d.created_at desc"):
    print("  長者 %s｜%s｜%s｜最後上線 %s｜電量 %s｜建立 %s" % (r[0], r[1], r[2], r[3] or "—", ("%s%%" % r[4]) if r[4] is not None else "—", r[5]))
print("\n【各長者定位筆數】（gps_points，依來源）")
for r in q.execute("select e.display_code,g.source,count(*),min(g.recorded_at),max(g.recorded_at) from gps_points g join elders e on e.elder_id=g.elder_id group by 1,2 order by 1,2"):
    print("  %s｜%s｜%d 筆｜%s ～ %s" % r)
print("\n【最近 %d 筆真實定位時間】（不顯示座標）" % last)
for r in q.execute("select e.display_code,g.recorded_at,g.accuracy_m from gps_points g join elders e on e.elder_id=g.elder_id where g.source='手機' order by g.recorded_at desc limit ?", (last,)):
    print("  %s｜%s｜誤差 %s 公尺" % (r[0], r[1], "—" if r[2] is None else round(r[2])))
