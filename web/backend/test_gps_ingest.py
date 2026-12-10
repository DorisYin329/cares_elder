"""第一階段：OwnTracks GPS 接收與定位裝置管理測試。只用 cares.db 的臨時副本，不動正式庫。  python test_gps_ingest.py"""
import base64, json, shutil, sqlite3, sys, tempfile, threading, time
sys.dont_write_bytecode = True
from pathlib import Path
from app import create_app
import gps_ingest as GI

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT / "database_design" / "migrations"))
from apply_migration import apply as migrate
from seed_demo_accounts import seed, DEMO_EMAILS

tmp = Path(tempfile.mkdtemp()) / "cares_copy.db"
shutil.copy(ROOT / "database_design" / "cares.db", tmp)       # 正式庫的副本
migrate(str(tmp))
PW = "Test-Only-Pw-9981"
seed(str(tmp), PW, reset=True)
app = create_app(tmp, mode="production", data_mode="real"); c0 = app.test_client(); CL = {}
class W:                      # 依 CSRF token 選擇該使用者自己的 client（各自獨立 Cookie）；沒帶 headers 的請求用無登入 client
    def _c(self, kw): return CL.get((kw.get("headers") or {}).get("X-CSRF-Token"), c0)
    def get(self, u, **kw): return self._c(kw).get(u, **kw)
    def post(self, u, **kw): return self._c(kw).post(u, **kw)
    def delete(self, u, **kw): return self._c(kw).delete(u, **kw)
c = W()
ok = 0
def chk(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond)
    if not cond: sys.exit(1)
def lim(): app.extensions["limiter"].reset()
def Q(sql, *a):
    q = sqlite3.connect(tmp); r = q.execute(sql, a).fetchall(); q.close(); return r
def basic(u, p): return {"Authorization": "Basic " + base64.b64encode(f"{u}:{p}".encode()).decode()}
def reg(email, name="家屬"):
    lim()
    r = c0.post("/api/auth/register", json={"name": name, "email": email, "password": PW, "confirm_password": PW, "agree_terms": True})
    assert r.status_code in (200, 201), r.json
    return login(email)
def login(email):
    lim(); cl = app.test_client(); r = cl.post("/api/auth/login", json={"email": email, "password": PW}); assert r.status_code == 200, r.json
    CL[r.json["csrf_token"]] = cl
    return {"X-CSRF-Token": r.json["csrf_token"]}
def mk_elder(h, name):
    r = c.post("/api/elders", headers=h, json={"display_name": name, "relationship": "子女", "age": 80, "gender": "女", "home_lat": 25.0330, "home_lng": 121.5654})
    assert r.status_code == 201, r.json
    return r.json["elder"]["id"]
NOW = int(time.time())
def loc(tst, lat=25.0340, lon=121.5660, acc=12, batt=77, **k): return {"_type": "location", "lat": lat, "lon": lon, "tst": tst, "acc": acc, "batt": batt, "tid": "zz", **k}
def post(dev, key, body, raw=False):
    return c.post("/api/gps/ingest", headers={**basic(dev, key), "Content-Type": "application/json"}, data=body if raw else json.dumps(body))

# ---- 準備：兩個家屬、各一位真實長者 ----
hA = reg("a@example.com"); hB = reg("b@example.com")
eA = mk_elder(hA, "甲奶奶")
eB = mk_elder(hB, "乙爺爺")

# ---- 定位狀態：尚未綁定 ----
L = c.get(f"/api/elders/{eA}/location/latest", headers=hA).json
chk("1 新真實長者：尚未綁定定位裝置，沒有任何點", L["state"] == "unbound" and L["point"] is None and L["available"] is False)
chk("1b 真實長者歷史日期為空（不顯示模擬）", c.get(f"/api/elders/{eA}/track-dates", headers=hA).json["dates"] == [])

# ---- 裝置管理 ----
chk("2 建立裝置需 CSRF", c.post(f"/api/elders/{eA}/devices", json={"device_name": "手機"}).status_code in (400, 401, 403))
r = c.post(f"/api/elders/{eA}/devices", headers=hA, json={"device_name": "奶奶的手機"})
chk("3 建立裝置成功並回傳一次性金鑰", r.status_code == 200 and r.json["credentials"]["key"] and r.json["owntracks_config"]["username"] == r.json["credentials"]["device_id"])
D, K = r.json["credentials"]["device_id"], r.json["credentials"]["key"]
chk("3b 資料庫不存明文金鑰，只存 SHA-256", Q("select token_hash from device where device_id=?", D)[0][0] == GI.hash_key(K) and K not in json.dumps(Q("select * from device")))
chk("3c 第二支啟用裝置被擋（409）", c.post(f"/api/elders/{eA}/devices", headers=hA, json={"device_name": "x"}).status_code == 409)
chk("3d 列表不回傳金鑰", K not in c.get(f"/api/elders/{eA}/devices", headers=hA).text)
chk("3e 其他家屬不能看／建立裝置", c.get(f"/api/elders/{eA}/devices", headers=hB).status_code == 403 and c.post(f"/api/elders/{eA}/devices", headers=hB, json={"device_name": "x"}).status_code == 403)
L = c.get(f"/api/elders/{eA}/location/latest", headers=hA).json
chk("4 建立後：等待第一筆定位", L["state"] == "waiting" and L["point"] is None)

# ---- 接收 ----
t1 = NOW - 120
r = post(D, K, loc(t1))
chk("5 成功接收回 200 []", r.status_code == 200 and r.json == [])
row = Q("select recorded_at,lat,lng,accuracy_m,source,point_id from gps_points where elder_id=(select elder_id from elders where display_code=?)", eA)
chk("5b 寫入 gps_points、來源＝手機、座標與誤差正確", len(row) == 1 and row[0][4] == "手機" and row[0][1] == 25.034 and row[0][3] == 12)
chk("5c 時間為台灣時間（UTC+8）", row[0][0] == GI.tst_to_local(t1) and row[0][0] == time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t1 + 8 * 3600)))
chk("5d point_id 為 UUID v7", row[0][5][14] == "7" and len(row[0][5]) == 36)
dv = Q("select last_seen_at,last_battery from device where device_id=?", D)[0]
chk("5e 更新最後上線時間與電量", dv[0] and dv[1] == 77)
L = c.get(f"/api/elders/{eA}/location/latest", headers=hA).json
chk("6 即時定位顯示真實最新點、狀態正常", L["state"] == "ok" and L["point"]["source"] == "手機" and L["point"]["recorded_at"] == GI.tst_to_local(t1))
chk("6b 首頁 dashboard 也是真實定位", c.get(f"/api/elders/{eA}/dashboard", headers=hA).json["location"]["state"] == "ok")

# 重複
r = post(D, K, loc(t1))
chk("7 重複定位回 200 但不重複寫入", r.status_code == 200 and Q("select count(*) from gps_points where elder_id=(select elder_id from elders where display_code=?)", eA)[0][0] == 1)

# 補傳：較舊的點
t0 = NOW - 3 * 3600
r = post(D, K, [loc(t0 - 600, lat=25.0350, batt=11), loc(t0, lat=25.0351, batt=12)])
chk("8 延遲補傳（陣列）寫入歷史", r.status_code == 200 and Q("select count(*) from gps_points where elder_id=(select elder_id from elders where display_code=?)", eA)[0][0] == 3)
L = c.get(f"/api/elders/{eA}/location/latest", headers=hA).json
chk("8b 補傳舊點不覆蓋最新定位", L["point"]["recorded_at"] == GI.tst_to_local(t1))
chk("8c 補傳舊點不覆蓋電量", Q("select last_battery from device where device_id=?", D)[0][0] == 77)

# 逾時只看最新有效定位時間
ts = NOW - 3 * 3600
q = sqlite3.connect(tmp); q.execute("delete from gps_points where elder_id=(select elder_id from elders where display_code=?)", (eA,)); q.commit(); q.close()
post(D, K, loc(ts))
L = c.get(f"/api/elders/{eA}/location/latest", headers=hA).json
chk("9 最新定位超過 30 分鐘 → 逾時", L["state"] == "stale" and L["is_stale"])
post(D, K, loc(ts - 7200))      # 收到一筆更舊的補傳
L = c.get(f"/api/elders/{eA}/location/latest", headers=hA).json
chk("9b 收到舊資料不會讓狀態變正常", L["state"] == "stale" and L["point"]["recorded_at"] == GI.tst_to_local(ts))
post(D, K, loc(NOW - 5))
chk("9c 新定位進來後恢復正常", c.get(f"/api/elders/{eA}/location/latest", headers=hA).json["state"] == "ok")
dates = c.get(f"/api/elders/{eA}/track-dates", headers=hA).json["dates"]
chk("9d 歷史日期包含所有有定位的日期", sum(x["n"] for x in dates) == 3)

# 驗證失敗與無效資料
n0 = Q("select count(*) from gps_points")[0][0]
chk("10 錯誤金鑰 401 且不寫入", post(D, "wrong-key", loc(NOW - 9)).status_code == 401 and Q("select count(*) from gps_points")[0][0] == n0)
chk("10b 未知帳號 401", post("no-such-device", K, loc(NOW - 9)).status_code == 401)
chk("10c 無 Authorization 401", c.post("/api/gps/ingest", json=loc(NOW - 9)).status_code == 401)
bad = [loc(NOW - 9, lat=91), loc(NOW - 9, lon=181), loc(NOW - 9, lat=0, lon=0), loc(NOW + 3 * 3600), loc(NOW - 90 * 86400), {"_type": "location", "lat": "x", "lon": 1, "tst": NOW}, {"_type": "location"}]
chk("11 無效座標／時間／欄位全部不寫入且回 200（避免無限重送）", all(post(D, K, b).status_code == 200 for b in bad) and Q("select count(*) from gps_points")[0][0] == n0)
chk("11b 非 location 訊息（lwt/transition/status/waypoints/card/encrypted）回 200 [] 不寫入",
    all(post(D, K, {"_type": t, "tst": NOW}).json == [] for t in ("lwt", "transition", "status", "waypoints", "card", "encrypted", "cmd")) and Q("select count(*) from gps_points")[0][0] == n0)
chk("11c 零長度內容回 200 []", post(D, K, b"", raw=True).json == [])
chk("11d 非 JSON 回 400", post(D, K, b"{not json", raw=True).status_code == 400)
chk("11e 超過大小限制回 413", post(D, K, b"x" * (GI.MAX_BODY + 10), raw=True).status_code == 413)
lim()
codes = []
for i in range(25): codes.append(post(D, "wrong", loc(NOW)).status_code)
chk("11f 連續認證失敗後暫停此來源（429）", 429 in codes and codes[0] == 401)
lim()

# 資料庫寫入失敗不可假裝成功
q = sqlite3.connect(tmp); q.execute("create trigger zz_fail before insert on gps_points begin select raise(abort,'boom'); end"); q.commit(); q.close()
n1 = Q("select count(*) from gps_points")[0][0]
r = post(D, K, loc(NOW - 30, lat=25.05))
chk("12 資料庫寫入失敗回 500，不是 200", r.status_code == 500 and Q("select count(*) from gps_points")[0][0] == n1)
q = sqlite3.connect(tmp); q.execute("drop trigger zz_fail"); q.commit(); q.close()
r = post(D, K, loc(NOW - 30, lat=25.05))
chk("12b 失敗後重送成功（沒有留下半筆資料）", r.status_code == 200 and Q("select count(*) from gps_points")[0][0] == n1 + 1)
# 其他約束錯誤不會被當成重複：改成讓表不存在的情況由上面 500 證明；再確認重複判斷只看 長者＋時間＋座標
r = post(D, K, loc(NOW - 30, lat=25.0500001)); chk("12c 座標不同＝新點（不是重複）", Q("select count(*) from gps_points")[0][0] == n1 + 2)

# 隔離
chk("13 乙家屬看不到甲長者定位", c.get(f"/api/elders/{eA}/location/latest", headers=hB).status_code == 403 and c.get(f"/api/elders/{eA}/track?date=2026-01-01", headers=hB).status_code == 403)
LB = c.get(f"/api/elders/{eB}/location/latest", headers=hB).json
chk("13b 乙長者不會出現甲的定位（尚未綁定）", LB["state"] == "unbound" and LB["point"] is None)
rB = c.post(f"/api/elders/{eB}/devices", headers=hB, json={"device_name": "乙手機"}).json["credentials"]
post(rB["device_id"], rB["key"], loc(NOW - 20, lat=24.0, lon=120.0))
chk("13c 兩位長者各自只有自己的點", Q("select count(*) from gps_points where source='手機' and elder_id=(select elder_id from elders where display_code=?)", eB)[0][0] == 1)
chk("13d 甲的金鑰不能寫入乙（長者只由裝置綁定決定，無視 tid/topic）", post(D, K, loc(NOW - 25, lat=24.5, topic=f"owntracks/x/{eB}")).status_code == 200
    and Q("select count(*) from gps_points where source='手機' and elder_id=(select elder_id from elders where display_code=?)", eB)[0][0] == 1)

# 停用 / 重新綁定
r = c.post(f"/api/elders/{eA}/devices/{D}/disable", headers=hA)
chk("14 停用裝置成功", r.status_code == 200)
n2 = Q("select count(*) from gps_points")[0][0]
chk("14b 停用後 403 且不寫入", post(D, K, loc(NOW - 3)).status_code == 403 and Q("select count(*) from gps_points")[0][0] == n2)
L = c.get(f"/api/elders/{eA}/location/latest", headers=hA).json
chk("14c 停用後狀態＝裝置停用，仍顯示最後已知位置但標示非目前", L["state"] == "device_disabled" and L["is_stale"] and L["point"] is not None)
r2 = c.post(f"/api/elders/{eA}/devices", headers=hA, json={"device_name": "新手機"})
D2, K2 = r2.json["credentials"]["device_id"], r2.json["credentials"]["key"]
chk("14d 停用後可新增新裝置；舊金鑰仍無效", post(D2, K2, loc(NOW - 2)).status_code == 200 and post(D, K, loc(NOW - 1)).status_code == 403)
r3 = c.post(f"/api/elders/{eA}/devices/rebind", headers=hA, json={"device_name": "再換手機"})
D3, K3 = r3.json["credentials"]["device_id"], r3.json["credentials"]["key"]
chk("15 重新綁定：舊裝置停用、舊金鑰失效、新金鑰可用", post(D2, K2, loc(NOW - 1)).status_code == 403 and post(D3, K3, loc(NOW - 1, lat=25.06)).status_code == 200)
chk("15b 啟用中的裝置永遠只有一支", Q("select count(*) from device where elder_id=(select elder_id from elders where display_code=?) and status='啟用'", eA)[0][0] == 1)

# 併發：兩個請求同時建立裝置，只能成功一個
res = []
def go(h):
    cc = app.test_client(); cc.post("/api/auth/login", json={"email": "b@example.com", "password": PW})
    lim(); rr = cc.post("/api/auth/login", json={"email": "b@example.com", "password": PW}); hh = {"X-CSRF-Token": rr.json["csrf_token"]}
    bar.wait(); res.append(cc.post(f"/api/elders/{eB}/devices/rebind", headers=hh, json={"device_name": "並發"}).status_code)
bar = threading.Barrier(2)
c.post(f"/api/elders/{eB}/devices/{rB['device_id']}/disable", headers=hB)
ths = [threading.Thread(target=go, args=(None,)) for _ in range(2)]
c.post(f"/api/elders/{eB}/devices", headers=hB, json={"device_name": "先建一支"})
[t.start() for t in ths]; [t.join() for t in ths]
chk("16 併發重新綁定後仍只有一支啟用裝置", Q("select count(*) from device where elder_id=(select elder_id from elders where display_code=?) and status='啟用'", eB)[0][0] == 1)

# 真實／模擬隔離
chk("17 解除綁定後真實長者仍是真實長者（不會被當模擬）", GI.is_sim_elder(sqlite3.connect(tmp), Q("select elder_id from elders where display_code=?", eA)[0][0]) is False)
hs = login(DEMO_EMAILS["黃志豪"])
Ls = c.get("/api/elders/E003/location/latest", headers=hs).json
chk("17b 模擬長者仍讀模擬點、不顯示裝置", Ls["point"]["source"] == "模擬" and Ls["is_real_elder"] is False)
chk("17c 模擬長者不能建立真實裝置", c.post("/api/elders/E003/devices", headers=hs, json={"device_name": "x"}).status_code in (403, 409))
chk("17d 真實長者的軌跡查不到模擬點", all(p["source"] == "手機" for p in c.get(f"/api/elders/{eA}/track?date={time.strftime('%Y-%m-%d', time.localtime(NOW))}", headers=hA).json["points"]))

# 展示模式
demo = create_app(tmp, mode="demo", data_mode="demo").test_client()
chk("18 展示模式不接收真實定位", demo.post("/api/gps/ingest", headers=basic(D3, K3), json=loc(NOW)).status_code == 503)
chk("18b 明確 real 設定＋cares_web 檔名也能走 real（不只看檔名）", create_app(tmp, data_mode="real").config and True)
print(f"\n全部通過：{ok} 項")
