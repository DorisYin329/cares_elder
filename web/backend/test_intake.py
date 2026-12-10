"""入住訪談測試：用資料庫臨時副本與假的 LLM（不會呼叫真正的 API、不需要金鑰）。  python test_intake.py"""
import json, shutil, sqlite3, sys, tempfile
sys.dont_write_bytecode = True
from pathlib import Path
from app import create_app
import intake_web as IW

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "database_design" / "migrations"))
from apply_migration import apply as migrate
from seed_demo_accounts import seed, DEMO_EMAILS

I, L, T = IW._modules()
tmp = Path(tempfile.mkdtemp()) / "cares_web_test.db"
shutil.copy(Path(__file__).parent / "data" / "cares_web.db", tmp)
migrate(str(tmp))
PW = "Test-Only-Pw-9981"
seed(str(tmp), PW, reset=True)

CALLS = []
NEXT = {"mode": "good"}
GOOD = {"type_priority": [{"type": "規律散步型", "weight": 0.6}, {"type": "市場採買型", "weight": 0.4}], "is_new_type_candidate": False,
        "candidate_type_name": "", "new_type_observation": "",
        "personal_cold_start_profile": {"departure_hour": {"estimate": 6, "note": "依訪談估計，非實測"}}, "reasoning": "每天清晨散步，偶爾採買"}
NEWT = {"type_priority": [{"type": "居家少外出型", "weight": 1.0}], "is_new_type_candidate": True, "candidate_type_name": "夜間運動型（待審）",
        "new_type_observation": "長者習慣深夜外出運動", "personal_cold_start_profile": None, "reasoning": "晚上外出"}


def fake(system, user, model, max_tokens, timeout=None):
    CALLS.append({"system": system, "user": user, "model": model})
    m = NEXT["mode"]
    if m == "unavailable": raise L.LLMUnavailable("x")
    if m == "callerr": raise L.LLMCallError("x")
    if m == "fmt": raise L.LLMFormatError("x")
    if m == "badtype": return {**GOOD, "type_priority": [{"type": "不存在的型態", "weight": 1}]}, {}
    if m == "empty": return {**GOOD, "type_priority": []}, {}
    if m == "badnew": return {**GOOD, "is_new_type_candidate": "yes"}, {}
    if m == "generic": return {**NEWT, "candidate_type_name": "待審"}, {}
    if m == "new": return NEWT, {}
    return GOOD, {}


app = create_app(tmp, mode="demo", intake_caller=fake); c = app.test_client()
ok = 0
def chk(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond)
    if not cond: sys.exit(1)

def login(cl, n):
    app.extensions["limiter"].reset()
    r = cl.post("/api/auth/login", json={"email": DEMO_EMAILS[n], "password": PW}); assert r.status_code == 200, r.json
    return {"X-CSRF-Token": r.json["csrf_token"]}

def db():
    x = sqlite3.connect(tmp); x.row_factory = sqlite3.Row; return x

ANS = {"daily_routine": "每天早上六點起床，七點出門到公園散步，大約八點半回家。", "usual_places": "公園和附近早市，走路大約十五分鐘。",
       "recurring_schedule": "每週三下午固定去診所拿藥。", "away_duration": "大概一個半小時。"}

# ---- 示範資料：既有長者的型態是模擬推算，不是 AI
h = login(c, "王小華")
r = c.get("/api/elders/E001/intake", headers=h).json
chk("示範長者：已有型態但標示為非 AI 判斷", r["completed"] and r["profile"]["source"] == "other" and "非 AI" in r["profile"]["source_label"])
chk("問題清單 5 題", len(r["questions"]) == 5 and r["questions"][0]["key"] == "daily_routine")
chk("主要聯絡人可編輯", r["can_edit"] is True and r["llm_available"] is True)
chk("回傳不含個人冷啟動數字", "personal_cold_start_profile" not in json.dumps(r, ensure_ascii=False))

# ---- 新長者：未完成
E = {"display_name": "陳阿公", "relationship": "兒子", "age": 80, "gender": "男", "home_lat": 25.0330, "home_lng": 121.5654}
code = c.post("/api/elders", json=E, headers=h).json["elder"]["id"]
r = c.get(f"/api/elders/{code}/intake", headers=h).json
chk("新長者尚未完成入住訪談", r["completed"] is False and r["profile"] is None)
d = c.get(f"/api/elders/{code}/dashboard", headers=h).json
chk("首頁回報尚未完成入住訪談", d["intake"] == {"completed": False, "can_edit": True})
chk("照護對象管理回報訪談狀態", {e["id"]: e["intake_completed"] for e in c.get("/api/manage/elders", headers=h).json["elders"]}[code] is False)

# ---- 送出驗證（不會呼叫 LLM）
n0 = len(CALLS)
def post(a, cl=c, hh=h, cd=code):
    app.extensions["limiter"].reset()
    return cl.post(f"/api/elders/{cd}/intake", json={"answers": a}, headers=hh)
chk("只回答 1 題 → 400", post({"daily_routine": "每天早上出門散步一個小時左右"}).status_code == 400)
chk("內容太短 → 400", post({"daily_routine": "散步", "usual_places": "公園"}).status_code == 400)
chk("含手機號碼 → 400", post({**ANS, "caregiver_notes": "聯絡 0912-345-678"}).status_code == 400)
chk("含身分證字號 → 400", post({**ANS, "caregiver_notes": "A123456789"}).status_code == 400)
chk("含 Email → 400", post({**ANS, "caregiver_notes": "a.b@example.com"}).status_code == 400)
chk("過長 → 400", post({**ANS, "daily_routine": "字" * 601}).status_code == 400)
chk("answers 不是物件 → 400", c.post(f"/api/elders/{code}/intake", json={"answers": "hi"}, headers=h).status_code == 400)
chk("缺 CSRF → 403", c.post(f"/api/elders/{code}/intake", json={"answers": ANS}).status_code == 403)
chk("驗證失敗不會呼叫 LLM", len(CALLS) == n0)
chk("驗證失敗不寫入資料庫", db().execute("select count(*) from elder_type_profile where elder_id=(select elder_id from elders where display_code=?)", (code,)).fetchone()[0] == 0)

# ---- LLM 失敗：不存檔
for mode, status, cd in (("unavailable", 503, "llm_not_configured"), ("callerr", 502, "llm_failed"), ("fmt", 502, "llm_failed"),
                         ("badtype", 502, "result_invalid"), ("empty", 502, "result_invalid"), ("badnew", 502, "result_invalid")):
    NEXT["mode"] = mode; r = post(ANS)
    chk(f"LLM {mode} → {status} 且不存檔", r.status_code == status and r.json["code"] == cd and
        db().execute("select count(*) from elder_type_profile where elder_id=(select elder_id from elders where display_code=?)", (code,)).fetchone()[0] == 0)
chk("錯誤訊息不含金鑰或內部細節", "sk-" not in json.dumps(r.json) and "Traceback" not in json.dumps(r.json))

# ---- 成功
NEXT["mode"] = "good"; n0 = len(CALLS); r = post(ANS)
chk("成功 200 並回傳型態", r.status_code == 200 and r.json["completed"] and [t["type"] for t in r.json["profile"]["types"]] == ["規律散步型", "市場採買型"])
chk("標示為 AI 判斷", r.json["profile"]["source"] == "llm" and r.json["profile"]["source_label"] == "AI 判斷")
row = db().execute("select * from elder_type_profile where elder_id=(select elder_id from elders where display_code=?)", (code,)).fetchone()
chk("寫入主次型態與權重（總和 1）", row["primary_type"] == "規律散步型" and abs(row["primary_weight"] + row["secondary_weight_1"] - 1) < 0.001)
chk("llm_model 記為 gpt-4o-mini，訪談原文存入", row["llm_model"] == "gpt-4o-mini" and json.loads(row["interview_text"])["usual_places"] == ANS["usual_places"])
chk("個人冷啟動估計以 JSON 存入", json.loads(row["personal_cold_start_profile"])["departure_hour"]["estimate"] == 6)
chk("非新型態不寫候選名單", db().execute("select count(*) from new_type_candidates where is_mock=0").fetchone()[0] == 0)
sysmsg = CALLS[n0]["system"]
chk("提示詞沿用既有型態說明", "規律散步型" in sysmsg and "目前還沒有任何累積過的候選型態名稱" in sysmsg and CALLS[n0]["model"] == "gpt-4o-mini")
chk("使用者內容只含問答、不含長者姓名", "每天早上六點起床" in CALLS[n0]["user"] and "陳阿公" not in CALLS[n0]["user"] and "陳阿公" not in sysmsg)
chk("模擬產生的舊候選名稱不會帶進提示詞", "mock分類器" not in sysmsg)
r = c.get(f"/api/elders/{code}/intake", headers=h).json
chk("再讀取：已完成且帶回原填答", r["completed"] and r["profile"]["answers"]["daily_routine"] == ANS["daily_routine"])
chk("首頁與管理頁顯示已完成", c.get(f"/api/elders/{code}/dashboard", headers=h).json["intake"]["completed"] is True)

# ---- 重新訪談覆蓋；疑似新型態
NEXT["mode"] = "new"; r = post({**ANS, "caregiver_notes": "最近常在半夜出門運動"})
chk("重新訪談覆蓋原型態", r.status_code == 200 and [t["type"] for t in r.json["profile"]["types"]] == ["居家少外出型"] and r.json["profile"]["is_new_type_candidate"])
chk("同一位長者仍只有一筆型態登記", db().execute("select count(*) from elder_type_profile where elder_id=(select elder_id from elders where display_code=?)", (code,)).fetchone()[0] == 1)
cand = db().execute("select * from new_type_candidates where is_mock=0").fetchall()
chk("疑似新型態寫入候選名單（非 mock、未審）", len(cand) == 1 and cand[0]["candidate_type_name"] == "夜間運動型（待審）" and cand[0]["review_status"] == "未審")
# 第二位長者：候選名稱要出現在提示詞（讓 LLM 沿用）
code2 = c.post("/api/elders", json={**E, "display_name": "李奶奶"}, headers=h).json["elder"]["id"]
n0 = len(CALLS); NEXT["mode"] = "good"; post(ANS, cd=code2)
chk("已累積的候選名稱帶進下一位長者的提示詞", "夜間運動型（待審）" in CALLS[n0]["system"])
NEXT["mode"] = "generic"; post(ANS, cd=code2)
chk("籠統的候選名稱改為「未命名型態（待審）」", db().execute("select candidate_type_name from new_type_candidates where is_mock=0 order by rowid desc limit 1").fetchone()[0] == "未命名型態（待審）")

# ---- 授權
cm = app.test_client(); hm = login(cm, "王小明")
chk("非主要聯絡人可查看", cm.get("/api/elders/E001/intake", headers=hm).status_code == 200 and cm.get("/api/elders/E001/intake", headers=hm).json["can_edit"] is False)
chk("非主要聯絡人不可送出 → 403", cm.post("/api/elders/E001/intake", json={"answers": ANS}, headers=hm).status_code == 403)
chk("未綁定者讀取 → 403", cm.get(f"/api/elders/{code}/intake", headers=hm).status_code == 403)
chk("未綁定者送出 → 403", cm.post(f"/api/elders/{code}/intake", json={"answers": ANS}, headers=hm).status_code == 403)
cx = app.test_client()
chk("未登入 → 401", cx.get("/api/elders/E001/intake").status_code == 401 and cx.post("/api/elders/E001/intake", json={"answers": ANS}).status_code == 401)
x = db(); x.execute("update elders set status='停用' where display_code=?", (code2,)); x.commit(); x.close()
chk("已停用的長者不可訪談 → 409", post(ANS, cd=code2).status_code == 409)

# ---- 限流：每位家屬每小時 5 次成功進到 LLM 的送出
c3 = app.test_client(); h3 = login(c3, "吳家豪"); NEXT["mode"] = "good"
n = 0
for _ in range(7):
    r = c3.post("/api/elders/E005/intake", json={"answers": ANS}, headers=h3); n += r.status_code == 200
chk("超過每小時 5 次 → 429", n == 5 and r.status_code == 429)

# ---- 沒有金鑰（不注入假 LLM）：不能 mock 存檔
app2 = create_app(tmp, mode="demo"); c2 = app2.test_client()
orig = L._get_api_key; L._get_api_key = lambda: ""
try:
    app2.extensions["limiter"].reset()
    r = c2.post("/api/auth/login", json={"email": DEMO_EMAILS["黃志豪"], "password": PW}); h2 = {"X-CSRF-Token": r.json["csrf_token"]}
    chk("沒有金鑰：llm_available 為 false", c2.get("/api/elders/E003/intake", headers=h2).json["llm_available"] is False)
    before = db().execute("select updated_at, primary_type from elder_type_profile where display_code is null" if False else
                          "select updated_at, primary_type from elder_type_profile where elder_id=(select elder_id from elders where display_code='E003')").fetchone()
    r = c2.post("/api/elders/E003/intake", json={"answers": ANS}, headers=h2)
    after = db().execute("select updated_at, primary_type from elder_type_profile where elder_id=(select elder_id from elders where display_code='E003')").fetchone()
    chk("沒有金鑰：503、不使用 mock、不改資料", r.status_code == 503 and r.json["code"] == "llm_not_configured" and tuple(before) == tuple(after))
finally:
    L._get_api_key = orig

shutil.rmtree(tmp.parent)
print(f"{ok} 項通過")
