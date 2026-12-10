"""帳號系統測試（註冊／登入／Session／CSRF／授權／邀請碼／解除綁定／頻率限制／Demo 分離）。
使用臨時資料庫副本（已套用 001_accounts），不動正式資料。  python test_auth.py"""
import shutil, sqlite3, sys, tempfile, re
sys.dont_write_bytecode = True
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent.parent / "database_design" / "migrations"))
from apply_migration import apply as migrate
from seed_demo_accounts import seed, DEMO_EMAILS
from app import create_app
import accounts as A

PW = "Test-Only-Pw-9981"
tmp = Path(tempfile.mkdtemp()) / "cares_web_test.db"
shutil.copy(HERE / "data" / "cares_web.db", tmp)
r_ = migrate(str(tmp)); assert r_["integrity"] == "ok"
seed(str(tmp), PW, reset=True)
ok = 0
def chk(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond)
    if not cond: sys.exit(1)

def mk(mode="demo"):
    a = create_app(tmp, mode=mode); return a, a.test_client()
app, c = mk()
lim = app.extensions["limiter"]
def L(email, pw=PW, cli=None, reset=True):
    if reset: lim.reset()
    return (cli or c).post("/api/auth/login", json={"email": email, "password": pw})
def H(r): return {"X-CSRF-Token": r.json["csrf_token"]}
REG = {"name": "測試新家屬", "email": "new.user@carepath.example", "password": "Abcd-1234-xyz", "confirm_password": "Abcd-1234-xyz", "agree_terms": True}

# ---- 註冊 ----
r = c.post("/api/auth/register", json=REG)
chk("新帳號成功註冊 201", r.status_code == 201)
chk("重複 Email 註冊 409（不分大小寫）", c.post("/api/auth/register", json={**REG, "email": "NEW.user@carepath.example"}).status_code == 409)
chk("Email 格式錯誤 400", c.post("/api/auth/register", json={**REG, "email": "abc"}).status_code == 400)
chk("密碼太短 400", c.post("/api/auth/register", json={**REG, "email": "a1@carepath.example", "password": "1234", "confirm_password": "1234"}).status_code == 400)
chk("常見弱密碼 400", c.post("/api/auth/register", json={**REG, "email": "a2@carepath.example", "password": "password", "confirm_password": "password"}).status_code == 400)
chk("確認密碼不一致 400", c.post("/api/auth/register", json={**REG, "email": "a3@carepath.example", "confirm_password": "x"}).json["field"] == "confirm_password")
chk("未勾選條款 400", c.post("/api/auth/register", json={**REG, "email": "a4@carepath.example", "agree_terms": False}).status_code == 400)
chk("姓名必填 400", c.post("/api/auth/register", json={**REG, "email": "a5@carepath.example", "name": " "}).status_code == 400)
chk("超長密碼（128 字元）可註冊", c.post("/api/auth/register", json={**REG, "email": "long@carepath.example", "password": "aB3-" * 32, "confirm_password": "aB3-" * 32}).status_code == 201)
chk("非 JSON 請求被拒 415", c.post("/api/auth/register", data="x", content_type="text/plain").status_code == 415)
cx = sqlite3.connect(tmp)
row = cx.execute("select password_hash,email_verified,status,notify_channel from member where email='new.user@carepath.example'").fetchone()
chk("資料庫不存明文密碼（scrypt 雜湊）", row[0].startswith("scrypt:") and "Abcd-1234-xyz" not in row[0])
chk("整個資料庫找不到明文密碼", not any("Abcd-1234-xyz" in str(v) or PW in str(v) for t in ("member", "auth_session") for rr in cx.execute(f"select * from {t}") for v in rr))
chk("新註冊帳號預設為家屬、未驗證 Email", row[1] == 0 and row[2] == "使用中")
chk("註冊不會建立長者或關聯", cx.execute("select count(*) from family f join member m using(member_id) where m.email='new.user@carepath.example'").fetchone()[0] == 0)
cx.close()

# ---- 登入 ----
chk("未登入存取長者 API 401", c.get("/api/elders").status_code == 401 and c.get("/api/elders/E003/dashboard").status_code == 401)
r = L("new.user@carepath.example", "wrong-password")
chk("錯誤密碼 401 + 統一訊息", r.status_code == 401 and r.json["error"] == "帳號或密碼錯誤")
r2 = L("nobody@carepath.example", PW)
chk("不存在帳號回應與錯誤密碼相同（不洩漏帳號是否存在）", r2.status_code == 401 and r2.json == r.json)
_t2 = Path(tempfile.mkdtemp()) / "cares_web_t2.db"; shutil.copy(HERE / "data" / "cares_web.db", _t2); migrate(str(_t2))
_c2 = create_app(_t2, mode="production").test_client()
_cx = sqlite3.connect(_t2); _cx.execute("update member set email='legacy@carepath.example' where name='王小華'"); _cx.commit(); _cx.close()
chk("舊模擬帳號未設密碼前不可密碼登入（含空密碼）", all(_c2.post("/api/auth/login", json={"email": "legacy@carepath.example", "password": p_}).status_code == 401 for p_ in ("", "x", PW)))
shutil.rmtree(_t2.parent)
r = L("new.user@carepath.example", REG["password"])
chk("正確登入 200，回傳 CSRF 但不含 password_hash", r.status_code == 200 and "password_hash" not in str(r.json) and r.json["csrf_token"])
sc = r.headers.get("Set-Cookie", "")
chk("Cookie 為 HttpOnly + SameSite=Lax", "HttpOnly" in sc and "SameSite=Lax" in sc and "carepath_session=" in sc)
hn = H(r)
chk("登入後 /me 可用，重新整理仍維持登入", c.get("/api/auth/me").json["member"]["email"] == "new.user@carepath.example")
chk("新帳號 /me/elders 為空（不顯示他人長者）", c.get("/api/me/elders").json["elders"] == [])
chk("新帳號 /api/elders 為空", c.get("/api/elders").json["elders"] == [])
chk("資料庫只存 Session 雜湊，不存原始 token", (lambda raw: sqlite3.connect(tmp).execute("select count(*) from auth_session where session_id=?", (raw,)).fetchone()[0] == 0)(re.search(r"carepath_session=([^;]+)", sc).group(1)))
chk("last_login_at 已更新", sqlite3.connect(tmp).execute("select last_login_at from member where email='new.user@carepath.example'").fetchone()[0])

# ---- CSRF / 登出 ----
chk("缺 CSRF 的寫入被擋 403", c.put("/api/settings/me", json={"name": "x"}).status_code == 403)
chk("錯誤 CSRF 被擋 403", c.put("/api/settings/me", json={"name": "x"}, headers={"X-CSRF-Token": "bad"}).status_code == 403)
chk("正確 CSRF 可寫入（改姓名）", c.put("/api/settings/me", json={"name": "新姓名"}, headers=hn).json["name"] == "新姓名")
raw_cookie = c.get_cookie("carepath_session").value
chk("登出成功", c.post("/api/auth/logout", headers=hn).status_code == 200)
chk("登出後受保護 API 401", c.get("/api/auth/me").status_code == 401)
c2 = app.test_client(); c2.set_cookie("carepath_session", raw_cookie)
chk("登出後舊 Cookie 在伺服器端已失效", c2.get("/api/auth/me").status_code == 401)

# ---- Session 過期 / 閒置 ----
r = L("new.user@carepath.example", REG["password"]); hn = H(r)
cx = sqlite3.connect(tmp); cx.execute("update auth_session set expires_at='2000-01-01T00:00:00+08:00' where member_id=(select member_id from member where email='new.user@carepath.example') and revoked_at is null"); cx.commit(); cx.close()
chk("Session 逾期 401", c.get("/api/auth/me").status_code == 401)
r = L("new.user@carepath.example", REG["password"]); hn = H(r)
cx = sqlite3.connect(tmp); cx.execute("update auth_session set last_seen_at='2000-01-01T00:00:00+08:00' where revoked_at is null and member_id=(select member_id from member where email='new.user@carepath.example')"); cx.commit(); cx.close()
chk("閒置逾時 401", c.get("/api/auth/me").status_code == 401)
r = L("new.user@carepath.example", REG["password"]); hn = H(r)
old = c.get_cookie("carepath_session").value
r = c.post("/api/auth/login", json={"email": "new.user@carepath.example", "password": REG["password"]})
chk("重新登入換新 Session，舊 Session 失效（防 fixation）", c.get_cookie("carepath_session").value != old and app.test_client().get("/api/auth/me").status_code == 401)
hn = H(r)

# ---- 修改密碼 ----
NEWPW = "Brand-New-Pw-5566"
chk("改密碼：原密碼錯誤 400", c.post("/api/auth/change-password", json={"current_password": "x", "new_password": NEWPW, "confirm_password": NEWPW}, headers=hn).status_code == 400)
chk("改密碼：新密碼太短 400", c.post("/api/auth/change-password", json={"current_password": REG["password"], "new_password": "123", "confirm_password": "123"}, headers=hn).status_code == 400)
chk("改密碼：確認不一致 400", c.post("/api/auth/change-password", json={"current_password": REG["password"], "new_password": NEWPW, "confirm_password": "zz"}, headers=hn).status_code == 400)
other = app.test_client(); ro = L("new.user@carepath.example", REG["password"], cli=other)    # 另一個裝置
r = c.post("/api/auth/change-password", json={"current_password": REG["password"], "new_password": NEWPW, "confirm_password": NEWPW}, headers=hn)
chk("改密碼成功", r.status_code == 200)
chk("改密碼後其他裝置被登出、本機仍登入", other.get("/api/auth/me").status_code == 401 and c.get("/api/auth/me").status_code == 200)
chk("舊密碼不能登入、新密碼可登入", L("new.user@carepath.example", REG["password"]).status_code == 401 and L("new.user@carepath.example", NEWPW).status_code == 200)
hn = H(L("new.user@carepath.example", NEWPW))

# ---- 新帳號 Onboarding：建立長者 ----
E1 = {"display_name": "測試奶奶", "age": 80, "gender": "女", "home_lat": 25.01, "home_lng": 121.46, "relationship": "孫女"}
chk("建立長者：年齡不足 400", c.post("/api/elders", json={**E1, "age": 30}, headers=hn).status_code == 400)
chk("建立長者：缺住家位置 400", c.post("/api/elders", json={**E1, "home_lat": None}, headers=hn).status_code == 400)
chk("建立長者：性別錯誤 400", c.post("/api/elders", json={**E1, "gender": "x"}, headers=hn).status_code == 400)
r = c.post("/api/elders", json=E1, headers=hn)
chk("建立長者成功並自動成為主要聯絡人", r.status_code == 201 and r.json["elder"]["is_primary"])
code = r.json["elder"]["id"]
chk("新長者編號不與既有重複（E006）", code == "E006")
chk("新增後 /me/elders 只含自己的長者", [e["id"] for e in c.get("/api/me/elders").json["elders"]] == [code])
d = c.get(f"/api/elders/{code}/dashboard").json
chk("新長者 Dashboard 不顯示正常（尚未完成分析）", d["status"] == "no_analysis" and d["status_label"] != "正常" and d["location"]["available"] is False)
chk("新長者摘要為空，不繼承他人資料", c.get(f"/api/elders/{code}/summaries").json["daily"] == [])
cx = sqlite3.connect(tmp); chk("新長者沒有個人型態／模型紀錄（走群體基準冷啟動）", cx.execute("select count(*) from elder_type_profile where elder_id=(select elder_id from elders where display_code=?)", (code,)).fetchone()[0] == 0); cx.close()

# ---- 授權：未授權長者 ----
chk("新家屬存取他人長者 GPS 403", c.get("/api/elders/E003/location/latest").status_code == 403 and c.get("/api/elders/E003/track?date=2026-10-29").status_code == 403)
chk("新家屬存取他人每日摘要 403", c.get("/api/elders/E003/summaries").status_code == 403)
chk("存取他人 dashboard／analytics／feedback／notifications 皆 403", all(c.get(f"/api/elders/E003/{p}").status_code == 403 for p in ("dashboard", "analytics", "feedback", "reschedules", "known-places", "family", "timeline")))
chk("寫入他人長者（回饋）403", c.post("/api/elders/E003/feedback", json={"date": "2026-10-01", "verdict": "誤報"}, headers=hn).status_code == 403)
chk("通知列表只含自己授權的長者", c.get("/api/notifications?elder_id=E003").json["items"] == [])
chk("竄改 elder_id 為不存在長者 403", c.get("/api/elders/E999/dashboard").status_code == 403)
chk("前端傳入 user_id／member_id 無效（以 Session 為準）", c.get("/api/elders?member_id=x&user_id=x").json["elders"][0]["id"] == code)

# ---- 邀請碼 ----
chk("非主要聯絡人不能建立邀請碼", (lambda cc: (L(DEMO_EMAILS["王小明"], cli=cc), cc.post("/api/elders/E001/invites", json={}, headers={"X-CSRF-Token": cc.get("/api/auth/me").json["csrf_token"]}).status_code)[1] == 403)(app.test_client()))
chk("未授權長者不能建立邀請碼", c.post("/api/elders/E003/invites", json={}, headers=hn).status_code == 403)
r = c.post(f"/api/elders/{code}/invites", json={"max_uses": 1, "ttl_hours": 24}, headers=hn)
chk("主要聯絡人建立邀請碼（明碼只回傳一次）", r.status_code == 201 and re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}", r.json["code"]))
inv = r.json["code"]
cx = sqlite3.connect(tmp)
chk("資料庫只存邀請碼雜湊", not any(inv.replace("-", "") in str(v) for rr in cx.execute("select * from elder_invite") for v in rr))
cx.close()
chk("邀請碼列表不含明碼", "code" not in str(c.get(f"/api/elders/{code}/invites").json["items"]).replace("code_hash", ""))
# 另一位家屬（黃志豪）綁定：一位家屬多位長者、一位長者多位家屬
cc = app.test_client(); hc = H(L(DEMO_EMAILS["黃志豪"], cli=cc))
chk("黃志豪原本有兩位長者", len(cc.get("/api/me/elders").json["elders"]) == 2)
chk("無效邀請碼 400", cc.post("/api/invites/redeem", json={"code": "AAAA-BBBB-CCCC", "relationship": "朋友"}, headers=hc).status_code == 400)
chk("格式不對的邀請碼 400", cc.post("/api/invites/redeem", json={"code": "123", "relationship": "朋友"}, headers=hc).status_code == 400)
chk("缺關係欄位 400", cc.post("/api/invites/redeem", json={"code": inv}, headers=hc).status_code == 400)
r = cc.post("/api/invites/redeem", json={"code": inv.lower().replace("-", " "), "relationship": "鄰居"}, headers=hc)
chk("有效邀請碼綁定成功（接受小寫與分隔符）", r.status_code == 200 and not r.json["elder"]["is_primary"])
chk("一位家屬綁定多位長者（現在 3 位）", sorted(e["id"] for e in cc.get("/api/me/elders").json["elders"]) == sorted(["E003", "E004", code]))
chk("一位長者有多位家屬", len(c.get(f"/api/elders/{code}/family").json["items"]) == 2)
chk("邀請碼用完後再使用 400", (lambda c3: (L(DEMO_EMAILS["吳家豪"], cli=c3), c3.post("/api/invites/redeem", json={"code": inv, "relationship": "x"}, headers={"X-CSRF-Token": c3.get("/api/auth/me").json["csrf_token"]}).status_code)[1] == 400)(app.test_client()))
r = c.post(f"/api/elders/{code}/invites", json={"max_uses": 2}, headers=hn); inv2 = r.json["code"]
rr = cc.post("/api/invites/redeem", json={"code": inv2, "relationship": "x"}, headers=hc)
chk("已綁定者再兌換 409 且不扣次數", rr.status_code == 409 and sqlite3.connect(tmp).execute("select used_count from elder_invite where code_hash=?", (A.hash_code(inv2),)).fetchone()[0] == 0)
iid = sqlite3.connect(tmp).execute("select invite_id from elder_invite where code_hash=?", (A.hash_code(inv2),)).fetchone()[0]
chk("撤銷邀請碼", c.delete(f"/api/elders/{code}/invites/{iid}", headers=hn).status_code == 200)
c3 = app.test_client(); h3 = H(L(DEMO_EMAILS["吳家豪"], cli=c3))
chk("撤銷後的邀請碼無法使用", c3.post("/api/invites/redeem", json={"code": inv2, "relationship": "x"}, headers=h3).status_code == 400)
r = c.post(f"/api/elders/{code}/invites", json={"ttl_hours": 1}, headers=hn); inv3 = r.json["code"]
cx = sqlite3.connect(tmp); cx.execute("update elder_invite set expires_at='2000-01-01T00:00:00+08:00'"); cx.commit(); cx.close()
chk("過期邀請碼 400", c3.post("/api/invites/redeem", json={"code": inv3, "relationship": "x"}, headers=h3).status_code == 400)
chk("邀請參數驗證（次數／時數）", c.post(f"/api/elders/{code}/invites", json={"max_uses": 99}, headers=hn).status_code == 400 and c.post(f"/api/elders/{code}/invites", json={"ttl_hours": 0}, headers=hn).status_code == 400)
# 暴力猜測
lim.reset(); n429 = 0
for i in range(15):
    rr = c3.post("/api/invites/redeem", json={"code": f"AAAA-BBBB-{i:04d}"[:14].replace("0", "C").replace("1", "D"), "relationship": "x"}, headers=h3)
    n429 += rr.status_code == 429
chk("邀請碼暴力猜測觸發頻率限制 429", n429 >= 1)

# ---- 切換帳號不殘留 ----
c.post("/api/auth/logout", headers=hn)
hc2 = H(L(DEMO_EMAILS["黃志豪"]))
ids = sorted(e["id"] for e in c.get("/api/me/elders").json["elders"])
chk("切換登入帳號後授權長者清單為新帳號的", ids == sorted(["E003", "E004", code]))
chk("授權長者的資料可正常讀取（既有 Dashboard）", c.get("/api/elders/E003/dashboard").json["status"] in ("ok", "insufficient", "no_analysis"))

# ---- 解除綁定 ----
chk("解除綁定：唯一照護者不可解除 409", (lambda cx_: (L(DEMO_EMAILS["吳家豪"], cli=cx_), cx_.delete("/api/elders/E005/family/me", headers={"X-CSRF-Token": cx_.get("/api/auth/me").json["csrf_token"]}).status_code)[1] == 409)(app.test_client()))
r = c.delete("/api/elders/E004/family/me", headers=hc2)
chk("解除綁定成功（E004 有另一位家屬）", r.status_code == 200)
chk("解除後不再有 E004 權限", c.get("/api/elders/E004/dashboard").status_code == 403)
cx = sqlite3.connect(tmp)
chk("解除綁定不刪長者、GPS、分析資料", cx.execute("select count(*) from elders where display_code='E004'").fetchone()[0] == 1 and cx.execute("select count(*) from daily_results where elder_id=(select elder_id from elders where display_code='E004')").fetchone()[0] > 0)
chk("E004 仍有主要聯絡人（轉移給剩下的家屬）", cx.execute("select count(*) from family where elder_id=(select elder_id from elders where display_code='E004') and is_primary=1").fetchone()[0] == 1)
cx.close()
cx = sqlite3.connect(tmp)
try:
    cx.execute("update family set is_primary=1 where elder_id=(select elder_id from elders where display_code='E006') and is_primary=0"); cx.commit(); _dup = False
except sqlite3.IntegrityError: _dup = True
chk("同一位長者只能有一位主要聯絡人（資料庫約束）", _dup or cx.execute("select count(*) from family where elder_id=(select elder_id from elders where display_code='E006') and is_primary=1").fetchone()[0] == 1)
cx.close()

# ---- 頻率限制 ----
lim.reset(); codes = []
for i in range(7): codes.append(c.post("/api/auth/login", json={"email": "someone@carepath.example", "password": "bad-password"}).status_code)
chk("登入頻率限制：同一 Email 連續失敗後 429", codes[:5] == [401] * 5 and 429 in codes[5:])
lim.reset(); n = [c.post("/api/auth/register", json={**REG, "email": f"x{i}@carepath.example"}).status_code for i in range(12)]
chk("註冊頻率限制 429", 429 in n)
lim.reset()

# ---- Demo 分離 ----
chk("展示模式有快速登入", c.get("/api/auth/config").json["demo_quick_login"] is True and c.get("/api/auth/members").status_code == 200)
app2, c_prod = mk("production")
chk("正式模式：快速登入 API 不存在（404）", c_prod.get("/api/auth/members").status_code == 404 and c_prod.post("/api/auth/demo-login", json={"member_id": "x"}).status_code in (404, 405))
chk("正式模式 config 不提供快速登入", c_prod.get("/api/auth/config").json["demo_quick_login"] is False)
app3 = create_app(HERE / "data" / "cares_web.db", mode="demo"); chk("展示模式在展示副本上才啟用", app3.test_client().get("/api/auth/config").json["demo_quick_login"] is True)
real = Path(tempfile.mkdtemp()) / "cares.db"; shutil.copy(tmp, real)
app4 = create_app(real, mode="demo"); chk("展示模式遇到非展示資料庫時自動停用快速登入（404）", app4.test_client().get("/api/auth/members").status_code == 404)
app5 = create_app(tmp, mode="production", env="production"); c5 = app5.test_client()
chk("production 環境非 HTTPS 登入被拒", c5.post("/api/auth/login", json={"email": DEMO_EMAILS["黃志豪"], "password": PW}).status_code == 400)
r5 = c5.post("/api/auth/login", json={"email": DEMO_EMAILS["黃志豪"], "password": PW}, headers={"X-Forwarded-Proto": "https"})
chk("production 登入成功且 Cookie 帶 Secure", r5.status_code == 200 and "Secure" in r5.headers["Set-Cookie"])
chk("忘記密碼／Email 驗證回 501 並標示未啟用", all(c.post(f"/api/auth/{p}", json={}).status_code == 501 for p in ("forgot-password", "reset-password", "verify-email")))
chk("password_hash 不會出現在任何 auth 回應", "password_hash" not in str(c.get("/api/auth/config").json) and "password_hash" not in str(c.get("/api/settings/me").json))
# ---- 地址查詢（以假的 geocoder 測試，不連外）----
_calls = []
def _fake(q):
    _calls.append(q)
    if q == "壞掉了啦": raise RuntimeError("down")
    return [{"label": "測試路 1 號", "lat": 25.01, "lng": 121.46}]
ga = create_app(tmp, mode="production", geocoder=_fake); gc = ga.test_client()
chk("地址查詢需登入 401", gc.get("/api/geocode?q=測試路").status_code == 401)
gc.post("/api/auth/login", json={"email": DEMO_EMAILS["黃志豪"], "password": PW})
r = gc.get("/api/geocode?q=新北市板橋區測試路1號")
chk("地址查詢回傳候選座標", r.status_code == 200 and r.json["items"][0]["lat"] == 25.01)
chk("地址太短 400", gc.get("/api/geocode?q=ab").status_code == 400)
chk("查詢服務失敗回 502 且不洩漏細節", (lambda rr: rr.status_code == 502 and "down" not in str(rr.json))(gc.get("/api/geocode?q=壞掉了啦")))
ga.extensions["limiter"].reset(); n = [gc.get("/api/geocode?q=測試路一段").status_code for _ in range(22)]
chk("地址查詢頻率限制 429", 429 in n)
chk("地址不寫入資料庫", not any("測試路" in str(v) for t in ("elders", "member") for rr in sqlite3.connect(tmp).execute(f"select * from {t}") for v in rr))
off = create_app(tmp, mode="production"); os_env = __import__("os").environ; os_env["CAREPATH_GEOCODER"] = "off"
off2 = create_app(tmp, mode="production"); oc = off2.test_client(); oc.post("/api/auth/login", json={"email": DEMO_EMAILS["黃志豪"], "password": PW})
chk("可用環境變數關閉地址查詢（501）", oc.get("/api/geocode?q=測試路一段").status_code == 501); del os_env["CAREPATH_GEOCODER"]
shutil.rmtree(tmp.parent)
print(f"{ok} 項通過")
