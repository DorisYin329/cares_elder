"""結束照護／恢復／永久刪除 的後端測試：用資料庫臨時副本，不動 data/cares_web.db。  python test_end_care.py"""
import shutil, sys, tempfile
sys.dont_write_bytecode = True
from pathlib import Path
from app import create_app

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "database_design" / "migrations"))
from apply_migration import apply as migrate
from seed_demo_accounts import seed, DEMO_EMAILS

tmp = Path(tempfile.mkdtemp()) / "cares_web_test.db"
shutil.copy(Path(__file__).parent / "data" / "cares_web.db", tmp)
migrate(str(tmp))
PW = "Test-Only-Pw-9981"            # 僅測試用，測試資料庫副本，不是正式密碼
seed(str(tmp), PW, reset=True)
app = create_app(tmp, mode="demo"); c = app.test_client()
ok = 0
def chk(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond)
    if not cond: sys.exit(1)

def login(n):
    app.extensions["limiter"].reset()
    r = c.post("/api/auth/login", json={"email": DEMO_EMAILS[n], "password": PW})
    assert r.status_code == 200, r.json
    return {"X-CSRF-Token": r.json["csrf_token"]}

# ---- 2026-12-04 結束照護／恢復／永久刪除 ----
import sqlite3 as _sq
def _count(code):
    q = _sq.connect(tmp); eid = q.execute("select elder_id from elders where display_code=?", (code,)).fetchone()
    if not eid: q.close(); return None
    tabs = [r[0] for r in q.execute("select name from sqlite_master where type='table' and name!='elders'") if any(x[1] == 'elder_id' for x in q.execute(f'pragma table_info("{r[0]}")'))]
    n = sum(q.execute(f'select count(*) from "{t}" where elder_id=?', (eid[0],)).fetchone()[0] for t in tabs); q.close(); return n
hz = login("黃志豪")      # E003/E004：E003 主要聯絡人；E004 非主要聯絡人
chk("非主要聯絡人不能結束照護", c.post("/api/elders/E004/deactivate", headers=hz).status_code == 403)
chk("非主要聯絡人不能永久刪除", c.delete("/api/elders/E004", headers=hz, json={"confirm_name": "x"}).status_code == 403)
chk("使用中不能直接永久刪除", c.delete("/api/elders/E003", headers=hz, json={"confirm_name": "王伯伯"}).status_code == 409)
chk("授權外長者不能結束照護", c.post("/api/elders/E001/deactivate", headers=hz).status_code == 403)
chk("結束照護需 CSRF", c.post("/api/elders/E003/deactivate").status_code in (400, 401, 403))
r = c.post("/api/elders/E003/deactivate", headers=hz)
chk("主要聯絡人結束照護 → 停用", r.status_code == 200 and c.get("/api/elders", headers=hz).json["elders"][0]["status"] == "停用")
chk("重複停用回 409", c.post("/api/elders/E003/deactivate", headers=hz).status_code == 409)
chk("停用後資料仍保留", (_count("E003") or 0) > 0)
chk("停用後不能做訪談", c.post("/api/elders/E003/intake", headers=hz, json={"answers": {}}).status_code in (409, 400))
chk("可恢復", c.post("/api/elders/E003/reactivate", headers=hz).status_code == 200 and c.post("/api/elders/E003/reactivate", headers=hz).status_code == 409)
c.post("/api/elders/E003/deactivate", headers=hz)
nm = c.get("/api/elders", headers=hz).json["elders"][0]["name"]
chk("稱呼不符不刪除", c.delete("/api/elders/E003", headers=hz, json={"confirm_name": nm + "x"}).status_code == 400 and (_count("E003") or 0) > 0)
chk("缺少確認不刪除", c.delete("/api/elders/E003", headers=hz, json={}).status_code == 400)
before_other = _count("E004")
r = c.delete("/api/elders/E003", headers=hz, json={"confirm_name": nm})
chk("永久刪除成功", r.status_code == 200 and _count("E003") is None)
chk("其他長者資料不受影響", _count("E004") == before_other)
chk("刪除後無法再存取", c.get("/api/elders/E003/dashboard", headers=hz).status_code == 403 and "E003" not in [e["id"] for e in c.get("/api/elders", headers=hz).json["elders"]])
shutil.rmtree(tmp.parent)
print(f"{ok} 項通過")
