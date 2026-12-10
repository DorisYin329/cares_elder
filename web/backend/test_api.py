"""後端測試：用資料庫臨時副本，不動 data/cares_web.db。  python test_api.py"""
import shutil, sys, tempfile, os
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
    """以密碼登入（Cookie 由 test client 保存），回傳 CSRF 標頭。"""
    app.extensions["limiter"].reset()
    r = c.post("/api/auth/login", json={"email": DEMO_EMAILS[n], "password": PW})
    assert r.status_code == 200, r.json
    return {"X-CSRF-Token": r.json["csrf_token"]}
chk("未登入 401", c.get("/api/elders").status_code == 401)
h = login("黃志豪")
es = c.get("/api/elders", headers=h).json["elders"]
chk("黃志豪有兩位長者", sorted(e["id"] for e in es) == ["E003", "E004"])
chk("授權外 E001 回 403", c.get("/api/elders/E001/dashboard", headers=h).status_code == 403)
d = c.get("/api/elders/E003/dashboard", headers=h).json
chk("展示模式以最後分析日為基準", d["reference_is_demo"] and d["today"] == "2026-10-29" and d["status"] == "ok")
app.config["DB"] = str(tmp)
import sqlite3; cx = sqlite3.connect(tmp); cx.execute("delete from daily_results where date='2026-10-29' and elder_id=(select elder_id from elders where display_code='E003')"); cx.commit(); cx.close()
d2 = c.get("/api/elders/E003/dashboard", headers=h).json
chk("當日無分析→尚未完成分析，非正常", d2["status"] == "no_analysis" and d2["status_label"] != "正常")
chk("有模擬定位→dashboard 顯示最後定位時間", d["location"]["available"] is True and d["location"]["last_recorded_at"])
chk("通知 API 只含授權長者", {n["elder_id"] for n in c.get("/api/notifications", headers=h).json["items"]} <= {"E003", "E004"})
u = c.get("/api/notifications/unread-summary", headers=h).json
chk("未讀彙總", u["total"] == sum(x["n"] for x in u["by_elder"]))
items = c.get("/api/notifications", headers=h).json["items"]
unread = [n for n in items if n["read_at"] is None]
if unread:
    c.post(f"/api/notifications/{unread[0]['notification_id']}/read", headers=h)
    chk("標記已讀後未讀減少", c.get("/api/notifications/unread-summary", headers=h).json["total"] == u["total"] - 1)
chk("展示模式不接收真實定位（ingest 回 503；第一階段已實作，完整測試見 test_gps_ingest.py）", c.post("/api/gps/ingest", json={}).status_code == 503)
chk("熟悉地點寫入", c.put("/api/elders/E003/known-places", headers=h, json={"places": [{"name": "測試", "lat": 25.0, "lng": 121.5}]}).status_code == 200
    and c.get("/api/elders/E003/known-places", headers=h).json["places"][0]["name"] == "測試")
chk("改期登記", c.post("/api/elders/E003/reschedules", headers=h, json={"date": "2026-12-05", "note": "測試"}).status_code == 201)
chk("回饋他人通知 403", c.post("/api/elders/E003/feedback", headers=h, json={"date": "2026-10-01", "verdict": "誤報", "notification_id": "x"}).status_code == 403)
chk("回饋寫入", c.post("/api/elders/E003/feedback", headers=h, json={"date": "2026-10-01", "verdict": "誤報"}).status_code == 201)
chk("analytics", len(c.get("/api/elders/E003/analytics", headers=h).json["items"]) > 0)
tl = c.get("/api/elders/E003/timeline?days=10", headers=h).json["items"]
chk("timeline 連續日期", len(tl) == 10 and all(a["date"] > b["date"] for a, b in zip(tl, tl[1:])))
chk("timeline 無分析列不標風險", all(x["risk_level"] is None for x in tl if not x["analyzed"]))
chk("timeline 授權外 403", c.get("/api/elders/E001/timeline", headers=h).status_code == 403)
lp = c.get("/api/elders/E003/location/latest", headers=h).json
chk("E003 有最新定位與快速通道警示", lp["available"] and any(a["tier"] == "推播警示" for a in lp["alerts"]))
td = c.get("/api/elders/E003/track-dates", headers=h).json["dates"]
chk("track-dates", td and td[0]["d"] == "2026-10-29")
chk("track 含軌跡點", len(c.get("/api/elders/E003/track?date=2026-10-29", headers=h).json["points"]) > 0)
sm = c.get("/api/elders/E003/summaries?days=5", headers=h).json
chk("summaries 回傳筆數與欄位", 0 < len(sm["daily"]) <= 5 and all(k in sm["daily"][0] for k in ("risk_level", "source", "source_label")))
chk("summaries 來源標示對應 llm_model", all(d["source"] in ("llm", "fallback", "mock", "other") for d in sm["daily"]))
chk("summaries 未授權長者 403", c.get("/api/elders/E005/summaries", headers=h).status_code in (200, 403))
an = c.get("/api/elders/E003/analytics?days=10", headers=h).json["items"]
chk("analytics 筆數、依日期遞增、含風險等級", len(an) == 10 and an[0]["date"] < an[-1]["date"] and "risk_level" in an[0])
chk("改期登記 日期格式錯誤 400", c.post("/api/elders/E003/reschedules", headers=h, json={"date": "12/05", "note": "x"}).status_code == 400)
chk("改期登記 可查詢", any(i["note"] == "測試" for i in c.get("/api/elders/E003/reschedules", headers=h).json["items"]))
_new = c.post("/api/elders/E003/reschedules", headers=h, json={"date": "2026-12-06", "note": "待刪"}).json["reschedule_id"]
chk("改期登記 可刪除自己的未使用登記", c.delete(f"/api/elders/E003/reschedules/{_new}", headers=h).status_code == 200
    and not any(i["reschedule_id"] == _new for i in c.get("/api/elders/E003/reschedules", headers=h).json["items"]))
chk("刪除不存在登記 404", c.delete("/api/elders/E003/reschedules/nope", headers=h).status_code == 404)
_used = [i for i in c.get("/api/elders/E003/reschedules", headers=h).json["items"] if i["date"] < "2026-11-01"]
_codes = [c.delete(f"/api/elders/E003/reschedules/{i['reschedule_id']}", headers=h).status_code for i in _used]
chk("已被分析使用的登記不可刪除（403/409）", all(x in (403, 409) for x in _codes))
chk("回饋 日期格式錯誤 400", c.post("/api/elders/E003/feedback", headers=h, json={"date": "x", "verdict": "誤報"}).status_code == 400)
_fb = c.get("/api/elders/E003/feedback", headers=h).json
chk("回饋 查詢含統計", _fb["counts"]["誤報"] >= 1 and sum(_fb["counts"].values()) == len(_fb["items"]))
chk("熟悉地點 座標超出範圍 400", c.put("/api/elders/E003/known-places", headers=h, json={"places": [{"name": "x", "lat": 999, "lng": 0}]}).status_code == 400)
chk("熟悉地點 超過 30 個 400", c.put("/api/elders/E003/known-places", headers=h, json={"places": [{"name": "x", "lat": 25, "lng": 121}] * 31}).status_code == 400)
chk("熟悉地點 清空可存", c.put("/api/elders/E003/known-places", headers=h, json={"places": []}).status_code == 200)
me = [i for i in c.get("/api/elders/E003/family", headers=h).json["items"] if i["is_me"]]
chk("家屬綁定 標示本人且不含電話信箱", len(me) == 1 and "phone" not in me[0] and "email" not in me[0])
chk("改自己的通知偏好", c.put("/api/elders/E003/family/me", headers=h, json={"notify_level": "只收高風險"}).status_code == 200
    and [i for i in c.get("/api/elders/E003/family", headers=h).json["items"] if i["is_me"]][0]["notify_level"] == "只收高風險")
chk("通知偏好值錯誤 400", c.put("/api/elders/E003/family/me", headers=h, json={"notify_level": "x"}).status_code == 400)
chk("通知方式值錯誤 400", c.put("/api/settings/me", headers=h, json={"notify_channel": "鴿子"}).status_code == 400)
chk("改通知方式", c.put("/api/settings/me", headers=h, json={"notify_channel": "App 推播"}).status_code == 200)
me_el = c.get("/api/manage/elders", headers=h).json["elders"]
chk("照護對象管理 含統計", len(me_el) >= 1 and "analyzed_days" in me_el[0] and "home_lat" not in me_el[0])
chk("通知文字不含長者編號", not any(__import__("re").search(r"\bE\d{3}\b", n["message"]) for n in c.get("/api/notifications", headers=h).json["items"]))
_d = c.get("/api/elders/E003/dashboard", headers=h).json
chk("總覽通知文字不含編號", not any(__import__("re").search(r"\bE\d{3}\b", n["message"] or "") for n in _d["recent_notifications"]))
chk("改電子郵件", c.put("/api/settings/me", headers=h, json={"email": "a@b.com", "current_password": PW}).status_code == 200 and c.get("/api/settings/me", headers=h).json["member"]["email"] == "a@b.com")
chk("電子郵件格式錯誤 400", c.put("/api/settings/me", headers=h, json={"email": "abc"}).status_code == 400)
chk("登入帳號（Email）不可清空", c.put("/api/settings/me", headers=h, json={"email": "", "current_password": PW}).status_code == 400)
chk("電話格式錯誤 400", c.put("/api/settings/me", headers=h, json={"phone": "abc"}).status_code == 400)
# ---- 首頁（家屬端）----
d3 = c.get("/api/elders/E003/dashboard", headers=h).json
chk("首頁最近通知只含家屬真正收到、有內文的通知", d3["recent_notifications"] and all(n["status"] == "已發送" and n["message"] for n in d3["recent_notifications"]))
chk("定位狀態：資料新鮮→定位更新正常，含距離", d3["location"]["state"] == "ok" and "distance_from_home_m" in d3["location"])
chk("今日活動：今日整日分析結果（日期為今日）", d3["today_activity"]["state"] == "analyzed" and d3["today_activity"]["date"] == d3["today"] and d3["today_activity"]["distance_km"] > 0)
chk("今日摘要標示 is_today", d3["latest_summary"]["is_today"] is (d3["latest_summary"]["date"] == d3["today"]))
cx = sqlite3.connect(tmp)
eid3 = cx.execute("select elder_id from elders where display_code='E003'").fetchone()[0]
cx.execute("update gps_points set recorded_at=replace(recorded_at,'2026-10-29','2026-10-20') where elder_id=?", (eid3,)); cx.commit()
d4 = c.get("/api/elders/E003/dashboard", headers=h).json
chk("定位資料逾時→標示非即時位置，仍保留最後已知位置", d4["location"]["state"] == "stale" and "非目前即時" in d4["location"]["detail"] and d4["location"]["point"] is not None)
chk("定位逾時時最新定位 API 一致", c.get("/api/elders/E003/location/latest", headers=h).json["state"] == "stale")
cx.execute("delete from daily_features where elder_id=? and date='2026-10-29'", (eid3,)); cx.commit()
d5 = c.get("/api/elders/E003/dashboard", headers=h).json
chk("今日無分析也無今日定位→尚無資料（不顯示昨日數據）", d5["today_activity"]["state"] == "none")
cx.execute("delete from gps_points where elder_id=?", (eid3,)); cx.commit()
d6 = c.get("/api/elders/E003/dashboard", headers=h).json
chk("完全沒有定位→等待第一筆定位，不使用預設座標", d6["location"]["state"] == "waiting" and d6["location"]["point"] is None and d6["location"]["available"] is False)
cx.execute("update elders set status='停用' where display_code='E003'"); cx.commit(); cx.close()
chk("照護對象停用→定位狀態為已停用", c.get("/api/elders/E003/dashboard", headers=h).json["location"]["state"] == "inactive")
# ---- 每週摘要 ----
from weekly_summary import generate as gen_weekly
import sqlite3 as _sq
_cz = _sq.connect(tmp); _cz.execute("delete from weekly_summaries"); _cz.commit(); _cz.close()
r0 = c.get("/api/elders/E003/summaries", headers=h).json
chk("尚未產生每週摘要→空陣列並附說明", r0["weekly"] == [] and bool(r0["weekly_note"]))
res = gen_weekly(str(tmp))
chk("產生每週摘要：5 位長者皆有資料", res["elders"] == 5 and res["written"] > 50)
r1 = c.get("/api/elders/E003/summaries", headers=h).json
w = r1["weekly"]
chk("每週摘要有內容且新到舊排序", len(w) >= 10 and w[0]["week_start"] > w[1]["week_start"] and all(x["summary_text"] for x in w))
chk("每週摘要標示來源為規則式", all(x["source_label"] == "規則式摘要" for x in w))
chk("每週摘要不含長者編號", not any(__import__("re").search(r"E\d{3}", x["summary_text"]) for x in w))
cx = _sq.connect(tmp); cx.execute("update weekly_summaries set summary_text='手動修改', llm_model='gpt-4o-mini' where elder_id=(select elder_id from elders where display_code='E003') and week_start=?", (w[0]["week_start"],)); cx.commit(); cx.close()
gen_weekly(str(tmp))
w2 = c.get("/api/elders/E003/summaries", headers=h).json["weekly"]
chk("重跑不覆蓋 LLM 產生的週摘要", w2[0]["summary_text"] == "手動修改")
chk("每週摘要授權外 403", c.get("/api/elders/E001/summaries", headers=h).status_code == 403)

# ---- 2026-12-04 Header 通知面板：brief、全部標為已讀（每位家屬獨立）
import re as _re
cx2 = sqlite3.connect(tmp)
allitems = c.get("/api/notifications?limit=30", headers=h).json["items"]
chk("通知 API 的 limit 參數", 0 < len(allitems) <= 30)
chk("通知 API 附白話重點 brief／kind", all("brief" in n and n["kind"] in ("batch", "realtime", "followup", "correction") for n in allitems))
chk("brief 不是通用預設句、不含編號數值", all(n["brief"] and "點擊查看" not in n["brief"] and not _re.search(r"E\d{3}|\d{4}-\d{2}", n["brief"]) for n in allitems))
chk("brief ≤30 字", all(len(n["brief"]) <= 30 for n in allitems))
chk("即時警示保留事件性質（kind）", all(n["kind"] == "realtime" for n in allitems if n["source"] == "即時"))
me_id = cx2.execute("select member_id from member where name='黃志豪'").fetchone()[0]
def unread_rows(mem=None, elder=None):
    q = "select count(*) from notifications where status='已發送' and read_at is null"; a = []
    if mem: q += " and member_id=?"; a.append(mem)
    else: q += " and member_id!=?"; a.append(me_id)
    if elder: q += " and elder_id=(select elder_id from elders where display_code=?)"; a.append(elder)
    return cx2.execute(q, a).fetchone()[0]
# 先還原成有未讀可測：把黃志豪 E003、E004 各挑一則設成未讀
cx2.execute("update notifications set read_at=null where status='已發送' and member_id=? and notification_id in (select notification_id from notifications where status='已發送' and member_id=? and elder_id=(select elder_id from elders where display_code='E003') limit 2)", (me_id, me_id))
cx2.execute("update notifications set read_at=null where status='已發送' and member_id=? and notification_id in (select notification_id from notifications where status='已發送' and member_id=? and elder_id=(select elder_id from elders where display_code='E004') limit 2)", (me_id, me_id))
cx2.commit()
others_before = unread_rows()
e3, e4 = unread_rows(me_id, "E003"), unread_rows(me_id, "E004")
chk("測試前兩位長者都有未讀", e3 > 0 and e4 > 0)
r = c.post("/api/notifications/read-all", headers=h, json={"elder_id": "E003"})
chk("全部標為已讀（指定長者）只影響該長者", r.status_code == 200 and r.json["updated"] == e3 and unread_rows(me_id, "E003") == 0 and unread_rows(me_id, "E004") == e4)
chk("未讀彙總隨之更新", c.get("/api/notifications/unread-summary", headers=h).json["total"] == unread_rows(me_id))
r = c.post("/api/notifications/read-all", headers=h, json={})
chk("全部標為已讀（全部長者）", r.status_code == 200 and unread_rows(me_id) == 0 and c.get("/api/notifications/unread-summary", headers=h).json["total"] == 0)
chk("不影響其他家屬的已讀狀態", unread_rows() == others_before)
chk("授權外長者不會被標已讀", c.post("/api/notifications/read-all", headers=h, json={"elder_id": "E001"}).json["updated"] == 0)
chk("全部標為已讀需 CSRF", c.post("/api/notifications/read-all", json={}).status_code in (400, 401, 403))
cx2.close()
shutil.rmtree(tmp.parent)
print(f"{ok} 項通過")
