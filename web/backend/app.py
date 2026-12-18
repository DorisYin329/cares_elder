"""CarePath 家屬端後端（Flask）。預設讀 data/cares_web.db（資料庫副本），環境變數 CARES_DB 可改指向正式庫。
不修改既有 model/；帳號系統所需欄位／資料表見 database_design/migrations/001_accounts.sql。
環境變數：CAREPATH_MODE=demo 才啟用快速身分登入（僅限 cares_web 複本）；CAREPATH_ENV=production 時 Cookie 加 Secure 並要求 HTTPS；
CAREPATH_REGISTRATION=closed 暫停開放註冊（CAREPATH_REGISTRATION_ALLOW＝關閉期間仍可註冊的 IP，逗號分隔）。"""
import hmac, json, math, os, re, sqlite3, threading, time, urllib.parse, urllib.request, uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from flask import Flask, jsonify, request, g
import accounts as A
import intake_web as IW
import notif_brief as NB
import gps_ingest as GI

HERE = Path(__file__).parent
TZ = timezone(timedelta(hours=8))
MIN_NORMAL_DAYS = 20
GPS_FRESH_MIN = 30          # 超過此分鐘數沒有新定位 → 定位逾時
HOME_R_KM = 0.15            # 與每日特徵計算（run_daily_from_gps）相同的「在家」半徑
COOKIE = "carepath_session"


def haversine_km(a_lat, a_lng, b_lat, b_lng):
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dl = math.radians(b_lng - a_lng); dp = p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def now():
    return datetime.now(TZ).isoformat(timespec="seconds")


_geo_lock = threading.Lock()
_geo_last = [0.0]


def nominatim_geocode(q):
    """以 OpenStreetMap Nominatim（免費、免金鑰）把地址轉成座標。使用政策：每秒最多 1 次、需帶可識別的 User-Agent。
    只回傳候選座標，不儲存地址。查詢文字會送到 OSM 的服務。"""
    with _geo_lock:                                   # 全站序列化並間隔 ≥1.1 秒
        wait = 1.1 - (time.monotonic() - _geo_last[0])
        if wait > 0: time.sleep(wait)
        _geo_last[0] = time.monotonic()
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
            {"q": q, "format": "jsonv2", "countrycodes": "tw", "limit": 5, "accept-language": "zh-TW"})
        ua = os.environ.get("CAREPATH_GEOCODE_UA", "CarePath-prototype/1.0 (family care web platform)")
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=6) as r:
            data = json.loads(r.read().decode("utf-8"))
    return [{"label": d["display_name"], "lat": round(float(d["lat"]), 6), "lng": round(float(d["lon"]), 6)} for d in data]


def create_app(db_path=None, mode=None, env=None, geocoder=None, intake_caller=None, data_mode=None, registration=None, registration_allow=None):
    app = Flask(__name__)
    app.config["DB"] = str(db_path or os.environ.get("CARES_DB") or HERE / "data" / "cares_web.db")
    # 資料模式：優先採明確設定（參數或環境變數 CAREPATH_DATA_MODE=demo|real）；未設定時才沿用舊規則（檔名含 cares_web → demo）
    _dm = (data_mode or os.environ.get("CAREPATH_DATA_MODE") or "").strip().lower()
    DATA_MODE = _dm if _dm in ("demo", "real") else ("demo" if "cares_web" in app.config["DB"] else "real")
    MODE = (mode or os.environ.get("CAREPATH_MODE") or "production").lower()
    PROD = (env or os.environ.get("CAREPATH_ENV") or "").lower() == "production"
    DEMO_LOGIN = MODE == "demo" and DATA_MODE == "demo"      # 展示快速登入只在展示模式＋展示用資料庫副本才存在
    # 註冊開關：CAREPATH_REGISTRATION=closed 時暫停開放註冊；CAREPATH_REGISTRATION_ALLOW（逗號分隔 IP）在關閉期間仍可註冊
    REG_OPEN = (registration or os.environ.get("CAREPATH_REGISTRATION") or "open").strip().lower() != "closed"
    _ra = registration_allow if registration_allow is not None else (os.environ.get("CAREPATH_REGISTRATION_ALLOW") or "").split(",")
    REG_ALLOW = {ip.strip() for ip in _ra if ip.strip()}
    limiter =app.extensions["limiter"] = A.RateLimiter()
    GEOCODER = geocoder or (None if os.environ.get("CAREPATH_GEOCODER", "").lower() == "off" else nominatim_geocode)

    def db():
        if "db" not in g:
            c = sqlite3.connect(app.config["DB"]); c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys = ON"); g.db = c
        return g.db

    @app.teardown_appcontext
    def _close(_):
        c = g.pop("db", None)
        if c: c.close()

    def err(msg, code): return jsonify({"error": msg}), code

    UNSAFE = {"POST", "PUT", "DELETE", "PATCH"}

    def client_ip():
        return request.remote_addr or "?"

    def registration_open():
        return REG_OPEN or client_ip() in REG_ALLOW

    def need_json():
        if not request.is_json: return err("請求格式錯誤", 415)

    def set_cookie(resp, raw):
        resp.set_cookie(COOKIE, raw, max_age=int(A.SESSION_ABSOLUTE.total_seconds()), httponly=True, samesite="Lax", secure=PROD, path="/")
        return resp

    def clear_cookie(resp):
        resp.delete_cookie(COOKIE, path="/", samesite="Lax", secure=PROD, httponly=True)
        return resp

    def auth(f):
        @wraps(f)
        def w(*a, **k):
            raw = request.cookies.get(COOKIE)
            s_ = A.load_session(db(), raw)
            if not s_: return err("未登入或登入已失效", 401)
            if request.method in UNSAFE and not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), s_["csrf_token"]):
                return err("安全驗證失敗，請重新整理頁面", 403)
            db().commit()
            g.member_id, g.session_raw, g.csrf = s_["member_id"], raw, s_["csrf_token"]
            return f(*a, **k)
        return w

    def link(code):
        """回傳 (elder_row, family_row)；非授權則 None。以顯示編號 E001 對外。"""
        return (db().execute("""select e.*, f.relationship, f.is_primary, f.notify_level from elders e
            join family f on f.elder_id=e.elder_id where e.display_code=? and f.member_id=?""",
            (code, g.member_id)).fetchone())

    def elder_auth(f):
        @wraps(f)
        @auth
        def w(code, *a, **k):
            r = link(code)
            if not r: return err("無權限存取此長者", 403)
            g.elder = r
            return f(code, *a, **k)
        return w

    def meta():
        return {"data_mode": DATA_MODE, "data_label": "展示用資料庫副本（模擬資料）" if DATA_MODE == "demo" else "正式資料庫"}

    def clean(text, name):
        """顯示用：把訊息中的長者編號（如 E001）換成稱呼，不改資料庫內容。"""
        return re.sub(r"\bE\d{3}\b", name or "長者", text) if text else text

    def recent_json(r, name):
        """首頁用：風險等級、時間、未讀沿用原資料；brief 只由原始通知文字擷取（見 notif_brief.py），空內容回 None。"""
        fb = None
        if not (r["message"] or "").strip():   # 內文空白：改用同一件事的原始原因（即時警示紀錄／當日分析結果）
            if r["alert_id"]:
                x = db().execute("select reason from realtime_alerts where alert_id=?", (r["alert_id"],)).fetchone()
            else:
                x = db().execute("select dr.reason from daily_results dr join notifications n on n.elder_id=dr.elder_id and n.date=dr.date where n.notification_id=?", (r["notification_id"],)).fetchone()
            fb = x[0] if x else None
        b = NB.summarize(r["message"], r["source"], r["correction_of"], fb)
        return {"notification_id": r["notification_id"], "date": r["date"], "risk_level": r["risk_level"], "status": r["status"],
                "source": r["source"], "sent_at": r["sent_at"], "read_at": r["read_at"], "kind": b["kind"], "brief": b["brief"],
                "message": clean(r["message"], name)}

    def elder_json(r):
        return {"id": r["display_code"], "name": r["display_name"], "age": r["age"], "gender": r["gender"],
                "relationship": r["relationship"], "is_primary": bool(r["is_primary"]), "status": r["status"]}

    # ---- 帳號驗證 ----
    def member_json(m):
        return {"member_id": m["member_id"], "name": m["name"], "email": m["email"], "phone": m["phone"],
                "notify_channel": m["notify_channel"], "email_verified": bool(m["email_verified"])}

    MEMBER_COLS = "member_id,name,email,phone,notify_channel,email_verified"

    @app.get("/api/auth/config")
    def auth_config():
        return jsonify({"mode": MODE, "demo_quick_login": DEMO_LOGIN, "registration_enabled": registration_open(), "forgot_password_enabled": False,
                        "email_verification_enabled": False, "policies_ready": False, **meta()})

    @app.post("/api/auth/register")
    def register():
        if (r := need_json()): return r
        if not registration_open(): return err("目前暫停開放註冊，如需帳號請聯絡管理員", 403)
        if not limiter.check("register_ip", client_ip(), 10, 3600): return err("註冊嘗試次數過多，請稍後再試", 429)
        b = request.get_json(silent=True) or {}
        name = (b.get("name") or "").strip(); email = A.normalize_email(b.get("email")); phone = (b.get("phone") or "").strip() or None
        pw, pw2 = b.get("password"), b.get("confirm_password")
        for field, prob in (("name", A.name_problem(name)), ("email", A.email_problem(email)), ("phone", A.phone_problem(phone)), ("password", A.password_problem(pw))):
            if prob: return jsonify({"error": prob, "field": field}), 400
        if pw != pw2: return jsonify({"error": "兩次輸入的密碼不一致", "field": "confirm_password"}), 400
        if b.get("agree_terms") is not True: return jsonify({"error": "請勾選同意服務條款及隱私權政策（開發中版本）", "field": "agree_terms"}), 400
        d = db()
        if d.execute("select 1 from member where lower(email)=?", (email,)).fetchone(): return jsonify({"error": "此電子郵件已註冊", "field": "email"}), 409
        t = now()
        try:
            d.execute("""insert into member(member_id,name,phone,email,notify_channel,created_at,status,password_hash,email_verified,updated_at)
                values(?,?,?,?,?,?,?,?,0,?)""", (str(uuid.uuid4()), name, phone, email, "Email", t, "使用中", A.hash_password(pw), t))
            d.commit()
        except sqlite3.IntegrityError:
            return jsonify({"error": "此電子郵件已註冊", "field": "email"}), 409
        return jsonify({"ok": True, "message": "註冊成功，請使用剛才的電子郵件與密碼登入"}), 201

    @app.post("/api/auth/login")
    def login():
        if (r := need_json()): return r
        if PROD and not (request.is_secure or request.headers.get("X-Forwarded-Proto") == "https"): return err("正式環境必須使用 HTTPS", 400)
        b = request.get_json(silent=True) or {}
        email = A.normalize_email(b.get("email")); pw = b.get("password")
        if not limiter.check("login_ip", client_ip(), 20, 900) or not limiter.check("login_email", email, 5, 900):
            return err("嘗試次數過多，請 15 分鐘後再試", 429)
        d = db()
        m = d.execute("select * from member where lower(email)=?", (email,)).fetchone() if email else None
        good = A.verify_password(m["password_hash"] if m else None, pw if isinstance(pw, str) else "")
        if not (m and good and m["status"] != "停用"): return err("帳號或密碼錯誤", 401)
        old = request.cookies.get(COOKIE)
        if old: A.revoke_session(d, old)                       # 登入後換新 Session（防 Session fixation）
        raw, csrf = A.create_session(d, m["member_id"])
        t = now(); d.execute("update member set last_login_at=? where member_id=?", (t, m["member_id"])); d.commit()
        resp = jsonify({"member": member_json(m), "csrf_token": csrf, **meta()})
        return set_cookie(resp, raw)

    @app.post("/api/auth/logout")
    def logout():
        raw = request.cookies.get(COOKIE)
        s_ = A.load_session(db(), raw)
        if s_:
            if not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), s_["csrf_token"]): return err("安全驗證失敗，請重新整理頁面", 403)
            A.revoke_session(db(), raw); db().commit()
        return clear_cookie(jsonify({"ok": True}))

    @app.get("/api/auth/me")
    @auth
    def me():
        m = db().execute(f"select {MEMBER_COLS} from member where member_id=?", (g.member_id,)).fetchone()
        n = db().execute("select count(*) from family where member_id=?", (g.member_id,)).fetchone()[0]
        return jsonify({"member": member_json(m), "csrf_token": g.csrf, "elder_count": n, "demo_login": DEMO_LOGIN, **meta()})

    @app.post("/api/auth/change-password")
    @auth
    def change_password():
        b = request.get_json(silent=True) or {}
        if not limiter.check("chpw", g.member_id, 5, 3600): return err("嘗試次數過多，請稍後再試", 429)
        d = db(); m = d.execute("select password_hash from member where member_id=?", (g.member_id,)).fetchone()
        if not A.verify_password(m["password_hash"], b.get("current_password") if isinstance(b.get("current_password"), str) else ""): return jsonify({"error": "目前的密碼不正確", "field": "current_password"}), 400
        new = b.get("new_password")
        if (prob := A.password_problem(new)): return jsonify({"error": prob, "field": "new_password"}), 400
        if new != b.get("confirm_password"): return jsonify({"error": "兩次輸入的新密碼不一致", "field": "confirm_password"}), 400
        if new == b.get("current_password"): return jsonify({"error": "新密碼不可與目前的密碼相同", "field": "new_password"}), 400
        d.execute("update member set password_hash=?,updated_at=? where member_id=?", (A.hash_password(new), now(), g.member_id))
        A.revoke_member_sessions(d, g.member_id, except_raw=g.session_raw)        # 其他裝置全部登出
        d.commit()
        return jsonify({"ok": True})

    @app.post("/api/auth/forgot-password")
    @app.post("/api/auth/reset-password")
    @app.post("/api/auth/verify-email")
    def not_enabled():
        return jsonify({"error": "此功能尚未啟用（尚未串接 Email 發送服務）", "enabled": False}), 501

    if DEMO_LOGIN:   # 展示用：非展示模式時這兩個路由「不存在」（404），不是前端隱藏
        @app.get("/api/auth/members")
        def members():
            rows = db().execute("select member_id,name from member where status!='停用' or status is null order by name").fetchall()
            return jsonify({"members": [dict(r) for r in rows], "demo": True, **meta()})

        @app.post("/api/auth/demo-login")
        def demo_login():
            if (r := need_json()): return r
            mid = (request.get_json(silent=True) or {}).get("member_id")
            m = db().execute(f"select {MEMBER_COLS} from member where member_id=? and status!='停用'", (mid,)).fetchone()
            if not m: return err("找不到家屬", 404)
            raw, csrf = A.create_session(db(), m["member_id"]); db().commit()
            return set_cookie(jsonify({"member": member_json(m), "csrf_token": csrf, "demo_login": True, **meta()}), raw)

    # ---- 長者 ----
    @app.get("/api/elders")
    @app.get("/api/me/elders")
    @auth
    def elders():
        rows = db().execute("""select e.*, f.relationship, f.is_primary from elders e join family f on f.elder_id=e.elder_id
            where f.member_id=? order by e.display_code""", (g.member_id,)).fetchall()
        return jsonify({"elders": [elder_json(r) for r in rows], **meta()})

    # ---- Dashboard ----
    def analysis_state(eid, ref_date):
        d = db()
        last = d.execute("select * from daily_results where elder_id=? order by date desc limit 1", (eid,)).fetchone()
        normal = d.execute("select count(*) from daily_results where elder_id=? and model_result=1", (eid,)).fetchone()[0]
        gps = d.execute("select max(recorded_at) from gps_points where elder_id=? and source=?", (eid, GI.gps_source_for(d, eid))).fetchone()[0]
        if not last: return "no_analysis", "尚未完成分析", None, normal, gps
        if last["date"] < ref_date: return "no_analysis", "尚未完成分析", last, normal, gps
        if normal < MIN_NORMAL_DAYS: return "insufficient", "資料累積中", last, normal, gps
        return "ok", last["risk_level"], last, normal, gps

    SUMMARY_SOURCE = {"gpt-4o-mini": ("AI 生成", "llm"), "rule-fallback": ("規則式摘要", "fallback"), "mock-template": ("模擬（非真實 LLM）", "mock"),
                      "rule-weekly-v1": ("規則式摘要", "fallback")}

    def source_info(model):
        label, kind = SUMMARY_SOURCE.get(model, (model or "未知", "other"))
        return {"source": kind, "source_label": label}

    def ref_today():
        """今天的日期。展示模式（資料庫副本）以最後分析日為基準，並標示為展示基準日。"""
        today, demo = datetime.now(TZ).date().isoformat(), False
        if DATA_MODE == "demo":
            mx = db().execute("select max(date) from daily_results").fetchone()[0]
            if mx: today, demo = mx, True
        return today, demo

    def device_summary(eid):
        d = db()
        devs = d.execute("select * from device where elder_id=? order by created_at desc, device_id desc", (eid,)).fetchall()
        act = next((x for x in devs if x["status"] == "啟用"), None)
        return {"count": len(devs), "has_active": act is not None,
                "last_seen_at": act["last_seen_at"] if act else (devs[0]["last_seen_at"] if devs else None),
                "battery": (act["last_battery"] if act else None), "device_name": (act["device_name"] if act else None)}

    def location_info(eid, elder, today, demo):
        """定位狀態（只依實際資料；沒有定位資料時不使用任何預設座標，也不代表長者安全）。
        真實長者只讀來源「手機」的點、模擬長者只讀「模擬」的點，兩者不混用。
        逾時只看「最新有效定位時間」（定位時間最大者），補傳的舊點不會讓狀態變正常。"""
        d = db(); src = GI.gps_source_for(d, eid); real = src == "手機"
        r = d.execute("select point_id,lat,lng,accuracy_m,recorded_at,source from gps_points where elder_id=? and source=? order by recorded_at desc limit 1", (eid, src)).fetchone()
        home = {"lat": elder["home_lat"], "lng": elder["home_lng"]}
        dev = device_summary(eid) if real else None
        base = {"home": home, "is_demo_data": DATA_MODE == "demo", "fresh_minutes": GPS_FRESH_MIN, "is_real_elder": real, "device": dev}
        pt = dict(r) if r else None
        if elder["status"] == "停用":
            return {**base, "available": r is not None, "state": "inactive", "label": "照護對象已停用", "detail": "已停用，不再更新定位。", "point": pt, "last_recorded_at": r["recorded_at"] if r else None, "is_stale": True}
        if real and not r:
            if dev["count"] == 0:
                return {**base, "available": False, "state": "unbound", "label": "尚未綁定定位裝置", "detail": "請先到「照護對象管理 → 定位裝置」新增裝置。沒有定位資料不代表長者安全。", "point": None, "last_recorded_at": None, "is_stale": False}
            if not dev["has_active"]:
                return {**base, "available": False, "state": "device_disabled", "label": "定位裝置已停用", "detail": "目前沒有啟用中的定位裝置，不會收到新定位。沒有定位資料不代表長者安全。", "point": None, "last_recorded_at": None, "is_stale": False}
            return {**base, "available": False, "state": "waiting", "label": "等待第一筆定位", "detail": "裝置已建立，尚未收到定位。請確認手機 OwnTracks 已設定並開始上傳。", "point": None, "last_recorded_at": None, "is_stale": False}
        if not r:
            return {**base, "available": False, "state": "waiting", "label": "尚未收到定位資料",
                    "detail": "等待第一筆定位。沒有定位資料不代表長者安全。", "point": None, "last_recorded_at": None, "is_stale": False}
        last_dt = datetime.fromisoformat(r["recorded_at"])
        if demo:   # 展示資料不會隨時間更新：以展示基準日當天為「正常」，更早為逾時
            fresh = r["recorded_at"][:10] == today
        else:
            fresh = (datetime.now(TZ).replace(tzinfo=None) - last_dt).total_seconds() <= GPS_FRESH_MIN * 60
        dist = haversine_km(r["lat"], r["lng"], home["lat"], home["lng"]) * 1000
        if real and not dev["has_active"]:
            return {**base, "available": True, "state": "device_disabled", "label": "定位裝置已停用",
                    "detail": "目前沒有啟用中的定位裝置，此為最後已知位置，並非目前位置。不代表長者目前安全。",
                    "point": pt, "last_recorded_at": r["recorded_at"], "is_stale": True, "distance_from_home_m": round(dist)}
        return {**base, "available": True, "state": "ok" if fresh else "stale",
                "label": "定位更新正常" if fresh else "定位資料逾時",
                "detail": ("展示資料（模擬 GPS，非即時）。" if demo else "") if fresh else "此為最後已知位置，並非目前即時位置。不代表長者目前安全。",
                "point": pt, "last_recorded_at": r["recorded_at"], "is_stale": not fresh, "distance_from_home_m": round(dist)}

    def today_activity(eid, elder, today):
        """今日活動概況。只顯示「今天」的資料：優先採今日的每日分析特徵；沒有就用今天已收到的定位即時累計；
        都沒有則「尚無資料」。絕不把昨天（或更早）的數據當成今天。"""
        d = db()
        f = d.execute("select departure_hour,total_distance_km,outdoor_duration_minutes from daily_features where elder_id=? and date=?", (eid, today)).fetchone()
        if f:
            h = f["departure_hour"]; hh, mm = (int(h), round((h - int(h)) * 60)) if h is not None else (None, None)
            return {"state": "analyzed", "label": "今日整日分析結果", "date": today, "left_home": h is not None,
                    "departure_time": f"{hh:02d}:{mm:02d}" if hh is not None else None, "distance_km": f["total_distance_km"], "outdoor_minutes": f["outdoor_duration_minutes"], "as_of": None}
        pts = d.execute("select recorded_at,lat,lng from gps_points where elder_id=? and source=? and substr(recorded_at,1,10)=? order by recorded_at", (eid, GI.gps_source_for(d, eid), today)).fetchall()
        if not pts:
            return {"state": "none", "label": "尚無資料", "date": today, "note": "今天還沒有定位資料；整日分析完成後會顯示。"}
        home = (elder["home_lat"], elder["home_lng"])
        dist = [haversine_km(r["lat"], r["lng"], *home) for r in pts]
        out = [i for i, x in enumerate(dist) if x > HOME_R_KM]
        as_of = pts[-1]["recorded_at"][11:16]
        if not out:
            return {"state": "live", "label": f"截至 {as_of} 的即時累計", "date": today, "left_home": False, "departure_time": None, "distance_km": 0.0, "outdoor_minutes": 0, "as_of": as_of, "still_out": False,
                    "note": "截至目前尚未外出。整日分析完成後會更新。"}
        i0 = max(0, out[0] - 1)
        back = next((i for i in range(out[-1] + 1, len(pts)) if dist[i] <= HOME_R_KM), None)
        i1 = back if back is not None else len(pts) - 1
        seg = pts[i0:i1 + 1]
        km = sum(haversine_km(a["lat"], a["lng"], b["lat"], b["lng"]) for a, b in zip(seg, seg[1:]))
        mins = (datetime.fromisoformat(seg[-1]["recorded_at"]) - datetime.fromisoformat(seg[0]["recorded_at"])).total_seconds() / 60
        still_out = back is None
        return {"state": "live", "label": f"截至 {as_of} 的即時累計", "date": today, "left_home": True, "departure_time": seg[0]["recorded_at"][11:16],
                "distance_km": round(km, 2), "outdoor_minutes": round(mins), "as_of": as_of, "still_out": still_out,
                "note": "目前仍在外出中（或定位已中斷），數字會隨定位更新。" if still_out else "整日分析完成後數字可能略有不同。"}

    @app.get("/api/elders/<code>/dashboard")
    @elder_auth
    def dashboard(code):
        eid = g.elder["elder_id"]; today, ref_demo = ref_today()
        state, label, last, normal, gps = analysis_state(eid, today)
        d = db()
        unread = d.execute("select count(*) from notifications where elder_id=? and member_id=? and status='已發送' and read_at is null", (eid, g.member_id)).fetchone()[0]
        # 只列家屬真正收到的通知（已抑制的通知沒有內文，不應出現在首頁）
        recent = d.execute("""select notification_id,date,risk_level,status,message,source,sent_at,read_at,correction_of,alert_id from notifications
            where elder_id=? and member_id=? and status='已發送'
            order by date desc, coalesce(sent_at,created_at) desc limit 5""", (eid, g.member_id)).fetchall()
        summ = d.execute("select date,summary_text,llm_model from daily_summaries where elder_id=? order by date desc limit 1", (eid,)).fetchone()
        return jsonify({"elder": elder_json(g.elder), "today": today, "reference_is_demo": ref_demo, "status": state, "status_label": label,
            "latest_analysis_date": last["date"] if last else None,
            "latest_result": ({"risk_level": last["risk_level"], "reason": last["reason"], "notification_text": clean(last["notification_text"], g.elder["display_name"]),
                               "consecutive_abnormal_days": last["consecutive_abnormal_days"]} if last else None),
            "normal_days": normal, "min_normal_days": MIN_NORMAL_DAYS,
            "location": location_info(eid, g.elder, today, ref_demo), "today_activity": today_activity(eid, g.elder, today),
            "intake": {"completed": intake_summary(eid) is not None, "can_edit": bool(g.elder["is_primary"])}, "unread_count": unread, "recent_notifications": [recent_json(r, g.elder["display_name"]) for r in recent],
            "latest_summary": ({**dict(summ), **source_info(summ["llm_model"]), "is_today": summ["date"] == today} if summ else None), "summary_is_mock": bool(summ and summ["llm_model"] == "mock-template"), **meta()})

    # ---- 定位 / 軌跡（GPS 接收端未完成，保留 API）----
    def alerts_on(eid, date):
        rows = db().execute("select alert_time,tier,distance_from_home_km,reason,registration_check,trigger_point_id from realtime_alerts where elder_id=? and date=? order by alert_time", (eid, date)).fetchall()
        return [dict(r) for r in rows]

    @app.get("/api/elders/<code>/location/latest")
    @elder_auth
    def loc(code):
        eid = g.elder["elder_id"]; today, demo = ref_today()
        info = location_info(eid, g.elder, today, demo)
        r = info["point"]
        return jsonify({**info, "alerts": alerts_on(eid, r["recorded_at"][:10]) if r else [], "reference_is_demo": demo, "today": today, **meta()})

    @app.get("/api/elders/<code>/track-dates")
    @elder_auth
    def track_dates(code):
        rows = db().execute("select substr(recorded_at,1,10) d,count(*) n from gps_points where elder_id=? and source=? group by 1 order by 1 desc", (g.elder["elder_id"], GI.gps_source_for(db(), g.elder["elder_id"]))).fetchall()
        return jsonify({"dates": [dict(r) for r in rows], **meta()})

    @app.get("/api/elders/<code>/track")
    @elder_auth
    def track(code):
        date = request.args.get("date", "")
        eid = g.elder["elder_id"]
        rows = db().execute("select point_id,lat,lng,recorded_at,accuracy_m,source from gps_points where elder_id=? and source=? and substr(recorded_at,1,10)=? order by recorded_at", (eid, GI.gps_source_for(db(), eid), date)).fetchall()
        return jsonify({"date": date, "points": [dict(r) for r in rows], "available": len(rows) > 0,
                        "alerts": alerts_on(eid, date), "home": {"lat": g.elder["home_lat"], "lng": g.elder["home_lng"]}, **meta()})

    # ---- GPS 接收（OwnTracks HTTP 模式）----
    gps_log = app.logger

    @app.post("/api/gps/ingest")
    def gps_ingest():
        """OwnTracks → 本站。HTTP Basic（帳號＝device_id，密碼＝上傳金鑰）。
        只有資料庫 commit 成功才回 200 []；資料庫錯誤回 500（App 會保留並稍後重送）。展示模式不接收真實定位。"""
        if DATA_MODE != "real":
            return err("展示模式不接收真實定位", 503)
        ip = client_ip()
        if not limiter.check("gps_req_ip", ip, 600, 600): return err("請求過於頻繁", 429)
        cl = request.content_length
        if cl is not None and cl > GI.MAX_BODY: return err("內容過大", 413)
        raw = request.stream.read(GI.MAX_BODY + 1)
        if len(raw) > GI.MAX_BODY: return err("內容過大", 413)
        fq = limiter.hits[("gps_fail_ip", ip)]          # 認證失敗：15 分鐘內 20 次即暫停此來源
        t0 = time.monotonic()
        while fq and fq[0] <= t0 - 900: fq.popleft()
        if len(fq) >= 20: return err("認證失敗次數過多，請稍後再試", 429)
        dev, why = GI.authenticate(db(), request.headers.get("Authorization"))
        if why == "bad" or dev is None:
            limiter.hits[("gps_fail_ip", ip)].append(time.monotonic())
            r = jsonify({"error": "認證失敗"}); r.status_code = 401; r.headers["WWW-Authenticate"] = 'Basic realm="CarePath GPS"'
            return r
        if not limiter.check("gps_req_dev", dev["device_id"], 300, 600): return err("請求過於頻繁", 429)
        if why == "disabled": return err("此定位裝置已停用", 403)
        el = db().execute("select status from elders where elder_id=?", (dev["elder_id"],)).fetchone()
        if not el or el["status"] == "停用": return err("此照護對象已停用，不接收定位", 403)
        if GI.is_sim_elder(db(), dev["elder_id"]): return err("此長者為模擬資料，不接收真實定位", 403)
        if not raw.strip(): return jsonify([])                       # 零長度（OwnTracks 協定允許）
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return err("JSON 格式錯誤", 400)
        try:
            st = GI.ingest(db(), dev, payload)
        except sqlite3.Error as e:
            gps_log.error("GPS 寫入失敗 device=%s: %s", dev["device_id"][:8], type(e).__name__)
            return err("資料庫寫入失敗，請稍後重送", 500)
        gps_log.info("GPS ingest device=%s %s", dev["device_id"][:8], st)
        return jsonify([])

    # ---- 定位裝置管理（照護對象管理 → 定位裝置）----
    def lan_ips():
        import socket
        out = []
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
                sk.connect(("10.255.255.255", 1)); out.append(sk.getsockname()[0])
        except OSError:
            pass
        return [x for x in out if not x.startswith("127.")]

    def ingest_urls():
        pub = (os.environ.get("CAREPATH_PUBLIC_URL") or "").strip().rstrip("/")
        host_url = request.host_url.rstrip("/")
        main = (pub or host_url) + "/api/gps/ingest"
        port = request.host.partition(":")[2]
        cands = []
        if not pub and request.host.split(":")[0] in ("localhost", "127.0.0.1"):
            cands = [f"http://{ip}{':' + port if port else ''}/api/gps/ingest" for ip in lan_ips()]
        return {"ingest_url": main, "lan_candidates": cands, "is_local_only": (not pub) and request.host.split(":")[0] in ("localhost", "127.0.0.1")}

    def devices_payload(eid):
        rows = db().execute("select * from device where elder_id=? order by created_at desc, device_id desc limit 20", (eid,)).fetchall()
        return {"devices": [GI.device_view(r) for r in rows], "can_manage": bool(g.elder["is_primary"]), "ingest_enabled": DATA_MODE == "real",
                "is_real_elder": not GI.is_sim_elder(db(), eid), **ingest_urls(), "fresh_minutes": GPS_FRESH_MIN, **meta()}

    def no_store(resp):
        resp.headers["Cache-Control"] = "no-store"; return resp

    @app.get("/api/elders/<code>/devices")
    @elder_auth
    def devices_list(code):
        return no_store(jsonify(devices_payload(g.elder["elder_id"])))

    def device_guard():
        if DATA_MODE != "real": return err("展示模式不能建立真實定位裝置", 409)
        if not g.elder["is_primary"]: return err("只有主要聯絡人可以管理定位裝置", 403)
        if g.elder["status"] == "停用": return err("此照護對象已停用，請先恢復照護", 409)
        if GI.is_sim_elder(db(), g.elder["elder_id"]): return err("模擬長者不能綁定真實定位裝置", 409)

    def make_device(code, rebind):
        bad = need_json() or device_guard()
        if bad: return bad
        if not limiter.check("device_create", g.member_id, 10, 3600): return err("操作過於頻繁，請稍後再試", 429)
        name = ((request.json or {}).get("device_name") or "長者手機").strip()
        if not 1 <= len(name) <= 30: return err("裝置名稱需為 1～30 個字", 400)
        try:
            c = GI.create_device(db(), g.elder["elder_id"], name, g.member_id, rebind=rebind)
        except GI.DeviceConflict as e:
            return err(str(e), 409)
        u = ingest_urls()
        cfg = GI.owntracks_config(u["ingest_url"], c["device_id"], c["key"], name)
        return no_store(jsonify({"ok": True, "credentials": {"device_id": c["device_id"], "key": c["key"], "device_name": name, "created_at": c["created_at"]},
                                 "owntracks_config": cfg, "key_shown_once": True, **u}))

    @app.post("/api/elders/<code>/devices")
    @elder_auth
    def device_create(code): return make_device(code, False)

    @app.post("/api/elders/<code>/devices/rebind")
    @elder_auth
    def device_rebind(code): return make_device(code, True)

    @app.post("/api/elders/<code>/devices/<device_id>/disable")
    @elder_auth
    def device_disable(code, device_id):
        if not g.elder["is_primary"]: return err("只有主要聯絡人可以管理定位裝置", 403)
        if not GI.disable_device(db(), g.elder["elder_id"], device_id): return err("找不到啟用中的此裝置", 404)
        return jsonify({"ok": True, **devices_payload(g.elder["elder_id"])})

    # ---- 熟悉地點（存於 elders.known_places JSON）----
    @app.get("/api/elders/<code>/known-places")
    @elder_auth
    def kp_get(code):
        raw = g.elder["known_places"]
        return jsonify({"places": json.loads(raw) if raw else [], "home": {"lat": g.elder["home_lat"], "lng": g.elder["home_lng"]}, **meta()})

    @app.put("/api/elders/<code>/known-places")
    @elder_auth
    def kp_put(code):
        places = (request.json or {}).get("places")
        if not isinstance(places, list): return err("places 必須為陣列", 400)
        if len(places) > 30: return err("熟悉地點最多 30 個", 400)
        for p in places:
            if not isinstance(p, dict) or not isinstance(p.get("lat"), (int, float)) or not isinstance(p.get("lng"), (int, float)) or not p.get("name"):
                return err("每個地點需含 name、lat、lng", 400)
            if not (-90 <= p["lat"] <= 90 and -180 <= p["lng"] <= 180): return err("座標超出範圍", 400)
            if len(str(p["name"])) > 20 or len(str(p.get("note") or "")) > 100: return err("名稱或備註過長", 400)
        db().execute("update elders set known_places=? where elder_id=?", (json.dumps(places, ensure_ascii=False), g.elder["elder_id"]))
        db().commit()
        return jsonify({"ok": True, "places": places})

    # ---- 改期登記 ----
    @app.get("/api/elders/<code>/reschedules")
    @elder_auth
    def rs_get(code):
        rows = db().execute("""select r.reschedule_id,r.date,r.note,r.expected_place,r.expected_time_window,r.registered_at,r.consistency_result,m.name member_name
            from reschedule_registrations r join member m on m.member_id=r.member_id where r.elder_id=? order by r.date desc""", (g.elder["elder_id"],)).fetchall()
        return jsonify({"items": [dict(r) for r in rows], **meta()})

    @app.post("/api/elders/<code>/reschedules")
    @elder_auth
    def rs_post(code):
        b = request.json or {}
        if not b.get("date") or not b.get("note"): return err("需填日期與說明", 400)
        try: datetime.strptime(b["date"], "%Y-%m-%d")
        except (ValueError, TypeError): return err("日期格式需為 YYYY-MM-DD", 400)
        if len(str(b["note"])) > 200 or len(str(b.get("expected_place") or "")) > 50 or len(str(b.get("expected_time_window") or "")) > 30: return err("欄位過長", 400)
        rid = str(uuid.uuid4())
        db().execute("insert into reschedule_registrations(reschedule_id,elder_id,date,note,expected_place,expected_time_window,member_id,registered_at) values(?,?,?,?,?,?,?,?)",
                     (rid, g.elder["elder_id"], b["date"], b["note"], b.get("expected_place"), b.get("expected_time_window"), g.member_id, now()))
        db().commit()
        return jsonify({"ok": True, "reschedule_id": rid, "note": "一致性比對於每日分析時執行，登記當下顯示『尚未比對』"}), 201

    @app.delete("/api/elders/<code>/reschedules/<rid>")
    @elder_auth
    def rs_delete(code, rid):
        d = db(); eid = g.elder["elder_id"]
        r = d.execute("select member_id,date from reschedule_registrations where reschedule_id=? and elder_id=?", (rid, eid)).fetchone()
        if not r: return err("找不到此登記", 404)
        if r["member_id"] != g.member_id: return err("只能刪除自己登記的改期", 403)
        used = d.execute("select 1 from daily_results where elder_id=? and date=? and registered_reschedule=1", (eid, r["date"])).fetchone()
        ref = d.execute("select 1 from notifications where reschedule_id=?", (rid,)).fetchone()
        if used or ref: return err("該日分析已使用此登記，無法刪除", 409)
        d.execute("delete from reschedule_registrations where reschedule_id=?", (rid,))
        d.commit()
        return jsonify({"ok": True})

    # ---- 通知 ----
    @app.get("/api/notifications")
    @auth
    def notifs():

        eid = request.args.get("elder_id")

        sql = """
            SELECT
                n.notification_id,
                e.display_code elder_id,
                e.display_name elder_name,
                n.date,
                n.source,
                n.risk_level,
                n.status,
                n.message,
                n.sent_at,
                n.read_at,
                n.correction_of,
                n.alert_id,
                f.is_primary,
                e.status AS elder_status
            FROM notifications n
            JOIN elders e
                ON e.elder_id = n.elder_id
            JOIN family f
                ON f.elder_id = n.elder_id
                AND f.member_id = n.member_id
            WHERE n.member_id = ?
              AND n.status = '已發送'
        """

        args = [g.member_id]

        if eid:
            sql += " AND e.display_code = ?"
            args.append(eid)

        try:
            lim = max(
                1,
                min(int(request.args.get("limit", 200)), 200)
            )
        except ValueError:
            lim = 200

        sql += """
            ORDER BY n.date DESC,
                     COALESCE(n.sent_at, n.created_at) DESC
            LIMIT ?
        """

        args.append(lim)

        rows = db().execute(sql, args).fetchall()

        items = []

        for r in rows:

            j = recent_json(r, r["elder_name"])

            places = db().execute("""
                SELECT
                    place_id,
                    place_name,
                    lat,
                    lng,
                    start_time,
                    end_time,
                    stay_minutes,
                    decision,
                    confirmed_name
                FROM gps_notification_places
                WHERE notification_id = ?
                ORDER BY start_time
            """, (r["notification_id"],)).fetchall()

            items.append({
                **dict(r),
                "message": j["message"],
                "brief": j["brief"],
                "kind": j["kind"],
                "unknown_places": [
                    dict(p) for p in places
                ],
                "can_confirm_places": (
                    bool(r["is_primary"])
                    and r["elder_status"] == "使用中"
                )
            })

        return jsonify({
            "items": items,
            "unread_count": sum(
                1 for r in rows
                if r["read_at"] is None
            ),
            "sending_is_simulated": True,
            **meta()
        })

    @app.post("/api/notifications/read-all")
    @auth
    def mark_all_read():
        """把「目前登入家屬自己的」未讀通知標為已讀；可用 elder_id 限定單一長者。已讀狀態依家屬各自獨立（notifications.member_id），不影響其他家屬。"""
        eid = (request.get_json(silent=True) or {}).get("elder_id")
        sql = """update notifications set read_at=? where member_id=? and status='已發送' and read_at is null
                 and elder_id in (select f.elder_id from family f where f.member_id=?)"""
        args = [now(), g.member_id, g.member_id]
        if eid:
            sql += " and elder_id=(select elder_id from elders where display_code=?)"; args.append(eid)
        cur = db().execute(sql, args); db().commit()
        return jsonify({"ok": True, "updated": cur.rowcount})

    @app.get("/api/notifications/unread-summary")
    @auth
    def unread():
        rows = db().execute("""select e.display_code id,e.display_name name,count(*) n from notifications n join elders e on e.elder_id=n.elder_id
            join family f on f.elder_id=n.elder_id and f.member_id=n.member_id where n.member_id=? and n.status='已發送' and n.read_at is null group by 1,2""", (g.member_id,)).fetchall()
        return jsonify({"total": sum(r["n"] for r in rows), "by_elder": [dict(r) for r in rows]})

    @app.post("/api/notifications/<nid>/places/<pid>/confirm")
    @auth
    def confirm_notification_place(nid, pid):

        import math

        b = request.get_json(silent=True)

        if not isinstance(b, dict):
            return err("資料格式錯誤", 400)

        decision = b.get("decision")
        name = b.get("name", "")

        if decision not in ("familiar", "unfamiliar"):
            return err("確認選項錯誤", 400)

        if decision == "familiar":
            if not isinstance(name, str):
                return err("地點名稱格式錯誤", 400)

            name = name.strip()

            if not name or len(name) > 20:
                return err("地點名稱需為 1～20 個字", 400)

        d = db()

        try:
            d.execute("BEGIN IMMEDIATE")

            row = d.execute("""
                SELECT
                    p.*,
                    n.elder_id,
                    e.known_places,
                    f.is_primary
                FROM gps_notification_places p
                JOIN notifications n
                    ON n.notification_id = p.notification_id
                JOIN elders e
                    ON e.elder_id = n.elder_id
                JOIN family f
                    ON f.elder_id = n.elder_id
                    AND f.member_id = n.member_id
                WHERE p.place_id = ?
                  AND p.notification_id = ?
                  AND n.member_id = ?
                  AND n.status = '已發送'
                  AND e.status = '使用中'
            """, (pid, nid, g.member_id)).fetchone()

            if row is None:
                d.rollback()
                return err("找不到此通知地點", 404)

            if not row["is_primary"]:
                d.rollback()
                return err("僅主要聯絡人可以確認地點", 403)

            if row["decision"] != "待確認":
                d.rollback()

                return jsonify({
                    "ok": True,
                    "status": "already_confirmed",
                    "decision": row["decision"],
                    "confirmed_name": row["confirmed_name"]
                })

            confirmed_name = None

            if decision == "familiar":

                places = json.loads(
                    row["known_places"] or "[]"
                )

                if not isinstance(places, list):
                    d.rollback()
                    return err("熟悉地點資料格式錯誤", 409)

                lat = float(row["lat"])
                lng = float(row["lng"])

                # 150 公尺內視為既有熟悉地點
                for old in places:

                    lat1 = math.radians(float(old["lat"]))
                    lat2 = math.radians(lat)

                    dlat = lat2 - lat1
                    dlng = math.radians(
                        lng - float(old["lng"])
                    )

                    a = (
                        math.sin(dlat / 2) ** 2
                        + math.cos(lat1)
                        * math.cos(lat2)
                        * math.sin(dlng / 2) ** 2
                    )

                    distance = (
                        6371000 * 2
                        * math.asin(
                            math.sqrt(
                                min(1.0, max(0.0, a))
                            )
                        )
                    )

                    if distance <= 150:
                        confirmed_name = old["name"]
                        break

                # 沒有重複才新增
                if confirmed_name is None:

                    if len(places) >= 30:
                        d.rollback()
                        return err("熟悉地點最多 30 個", 400)

                    places.append({
                        "name": name,
                        "lat": lat,
                        "lng": lng,
                        "source": "notification"
                    })

                    d.execute("""
                        UPDATE elders
                        SET known_places = ?
                        WHERE elder_id = ?
                    """, (
                        json.dumps(
                            places,
                            ensure_ascii=False
                        ),
                        row["elder_id"]
                    ))

                    confirmed_name = name

                final_decision = "已設為熟悉地點"

            else:
                final_decision = "維持陌生地點"

            # 保存家屬確認紀錄
            d.execute("""
                UPDATE gps_notification_places
                SET decision = ?,
                    confirmed_name = ?,
                    confirmed_by = ?,
                    confirmed_at = ?
                WHERE place_id = ?
            """, (
                final_decision,
                confirmed_name,
                g.member_id,
                now(),
                pid
            ))

            d.commit()

            return jsonify({
                "ok": True,
                "decision": final_decision,
                "confirmed_name": confirmed_name
            })

        except (ValueError, TypeError, KeyError):
            d.rollback()
            return err("熟悉地點資料格式錯誤", 409)

        except Exception:
            d.rollback()
            raise

    @app.post("/api/notifications/<nid>/read")
    @auth
    def mark_read(nid):
        cur = db().execute("update notifications set read_at=? where notification_id=? and member_id=? and read_at is null", (now(), nid, g.member_id))
        db().commit()
        return jsonify({"ok": True, "updated": cur.rowcount})

    @app.get("/api/elders/<code>/timeline")
    @elder_auth
    def timeline(code):
        """每日狀態：日期由資料庫實際分析結果決定；沒有分析列的日期回 analyzed=false（前端不可顯示為正常）。"""
        days = min(int(request.args.get("days", 60)), 365)
        eid = g.elder["elder_id"]; d = db()
        mx = d.execute("select max(date) from daily_results where elder_id=?", (eid,)).fetchone()[0]
        if not mx: return jsonify({"items": [], **meta()})
        start = (datetime.fromisoformat(mx) - timedelta(days=days - 1)).date().isoformat()
        res = {r["date"]: r for r in d.execute("select date,risk_level,model_result from daily_results where elder_id=? and date>=?", (eid, start))}
        cnt = {r["date"]: r for r in d.execute("""select date,sum(status='已發送') sent,sum(status='已抑制') sup from notifications
            where elder_id=? and member_id=? and date>=? group by date""", (eid, g.member_id, start))}
        items = []
        for i in range(days):
            dt = (datetime.fromisoformat(mx) - timedelta(days=i)).date().isoformat()
            r = res.get(dt); c = cnt.get(dt)
            items.append({"date": dt, "analyzed": r is not None, "risk_level": r["risk_level"] if r else None,
                          "sent": (c["sent"] or 0) if c else 0, "suppressed": (c["sup"] or 0) if c else 0})
        return jsonify({"items": items, "latest_analysis_date": mx, **meta()})

    # ---- 活動分析 / 摘要 ----
    @app.get("/api/elders/<code>/analytics")
    @elder_auth
    def analytics(code):
        days = min(max(request.args.get("days", 30, type=int), 1), 400)
        rows = db().execute("""select f.date,f.total_distance_km,f.outdoor_duration_minutes,f.max_stay_minutes,f.route_deviation_m,f.unknown_location_count,f.departure_hour,r.risk_level
            from daily_features f left join daily_results r on r.elder_id=f.elder_id and r.date=f.date where f.elder_id=? order by f.date desc limit ?""", (g.elder["elder_id"], days)).fetchall()
        return jsonify({"items": [dict(r) for r in reversed(rows)], **meta()})

    @app.get("/api/elders/<code>/summaries")
    @elder_auth
    def summaries(code):
        days = min(max(request.args.get("days", 60, type=int), 1), 400)
        rows = db().execute("""select s.date,s.summary_text,s.llm_model,s.generated_at,r.risk_level
            from daily_summaries s left join daily_results r on r.elder_id=s.elder_id and r.date=s.date
            where s.elder_id=? order by s.date desc limit ?""", (g.elder["elder_id"], days)).fetchall()
        daily = [{**dict(r), **source_info(r["llm_model"])} for r in rows]
        weeks = int(min(max(request.args.get("weeks", 12, type=int), 1), 60))
        try:
            wr = db().execute("""select week_start,week_end,last_data_date,days_analyzed,summary_text,llm_model,generated_at
                from weekly_summaries where elder_id=? order by week_start desc limit ?""", (g.elder["elder_id"], weeks)).fetchall()
        except sqlite3.OperationalError:  # 尚未套用 migration 002
            wr = []
        weekly = [{**dict(r), "is_partial": r["last_data_date"] < r["week_end"], **source_info(r["llm_model"])} for r in wr]
        return jsonify({"daily": daily, "weekly": weekly, "weekly_note": None if weekly else "尚無每週摘要（需先執行 weekly_summary.py 產生）",
                        "is_mock": any(d["source"] == "mock" for d in daily), **meta()})

    # ---- 入住訪談（LLM）----
    def intake_summary(eid):
        return IW.profile_view(db(), eid)

    @app.get("/api/elders/<code>/intake")
    @elder_auth
    def intake_get(code):
        try:
            qs, avail = IW.questions(), (IW.llm_available() or intake_caller is not None)
        except ImportError:
            return err("入住訪談所需的模型模組載入失敗，請確認 model 資料夾與套件已安裝", 503)
        prof = intake_summary(g.elder["elder_id"])
        return jsonify({"questions": qs, "completed": prof is not None, "profile": prof, "llm_available": avail,
                        "can_edit": bool(g.elder["is_primary"]) and g.elder["status"] != "停用", "max_answer": IW.MAX_ANSWER, **meta()})

    @app.post("/api/elders/<code>/intake")
    @elder_auth
    def intake_post(code):
        if not g.elder["is_primary"]: return err("只有主要聯絡人可以進行入住訪談", 403)
        if g.elder["status"] == "停用": return err("此照護對象已停用", 409)
        bad = need_json()
        if bad: return bad
        try:
            answers = IW.validate_answers((request.json or {}).get("answers"))
        except IW.AnswerError as e:
            return err(str(e), 400)
        if not limiter.check("intake", g.member_id, 5, 3600): return err("操作過於頻繁，請稍後再試", 429)
        try:
            cls = IW.classify(db(), answers, intake_caller)
        except IW.LLMNotConfigured:
            return jsonify({"error": "尚未設定 LLM 金鑰，目前無法進行 AI 判斷，請聯絡系統管理員。", "code": "llm_not_configured"}), 503
        except IW.LLMFailed:
            return jsonify({"error": "AI 服務暫時無法使用，請稍後再試。本次內容未儲存。", "code": "llm_failed"}), 502
        except IW.ResultInvalid:
            return jsonify({"error": "AI 回傳的結果不完整，請再試一次。本次內容未儲存。", "code": "result_invalid"}), 502
        except ImportError:
            return err("入住訪談所需的模型模組載入失敗", 503)
        ts = now()
        IW.save(db(), g.elder["elder_id"], cls, answers, ts, ts[:10]); db().commit()
        return jsonify({"ok": True, "completed": True, "profile": intake_summary(g.elder["elder_id"])})

    # ---- 家屬回饋 ----
    @app.get("/api/elders/<code>/feedback")
    @elder_auth
    def fb_get(code):
        rows = db().execute("""select f.feedback_id,f.notification_id,f.date,f.verdict,f.reason_category,f.comment,f.created_at,n.message notification_message,n.risk_level
            from family_feedback f left join notifications n on n.notification_id=f.notification_id
            where f.elder_id=? and f.member_id=? order by f.created_at desc""", (g.elder["elder_id"], g.member_id)).fetchall()
        counts = {"準確": 0, "誤報": 0, "漏報": 0}
        for r in rows: counts[r["verdict"]] += 1
        return jsonify({"items": [{**dict(r), "notification_message": clean(r["notification_message"], g.elder["display_name"])} for r in rows], "counts": counts, **meta()})

    @app.post("/api/elders/<code>/feedback")
    @elder_auth
    def fb_post(code):
        b = request.json or {}
        if b.get("verdict") not in ("準確", "誤報", "漏報"): return err("verdict 需為 準確/誤報/漏報", 400)
        if not b.get("date"): return err("需填日期", 400)
        try: datetime.strptime(b["date"], "%Y-%m-%d")
        except (ValueError, TypeError): return err("日期格式需為 YYYY-MM-DD", 400)
        if len(str(b.get("comment") or "")) > 300 or len(str(b.get("reason_category") or "")) > 30: return err("欄位過長", 400)
        nid = b.get("notification_id")
        if nid and not db().execute("select 1 from notifications where notification_id=? and elder_id=? and member_id=?", (nid, g.elder["elder_id"], g.member_id)).fetchone():
            return err("通知不屬於此長者", 403)
        if nid and db().execute("select 1 from family_feedback where notification_id=? and member_id=?", (nid, g.member_id)).fetchone():
            return err("這則通知您已經回饋過了", 409)   # 同一位家屬對同一則通知只能回饋一次（不同家屬各自獨立）
        fid = str(uuid.uuid4())
        db().execute("insert into family_feedback(feedback_id,elder_id,notification_id,date,member_id,verdict,reason_category,comment,created_at) values(?,?,?,?,?,?,?,?,?)",
                     (fid, g.elder["elder_id"], nid, b["date"], g.member_id, b["verdict"], b.get("reason_category"), b.get("comment"), now()))
        db().commit()
        return jsonify({"ok": True, "feedback_id": fid}), 201

    # ---- 帳號管理 ----
    @app.get("/api/elders/<code>/family")
    @elder_auth
    def fam(code):
        rows = db().execute("""select m.name,m.notify_channel,f.relationship,f.is_primary,f.notify_level,(m.member_id=?) is_me
            from family f join member m on m.member_id=f.member_id where f.elder_id=? order by f.is_primary desc, m.name""", (g.member_id, g.elder["elder_id"])).fetchall()
        return jsonify({"items": [{**dict(r), "is_primary": bool(r["is_primary"]), "is_me": bool(r["is_me"])} for r in rows], **meta()})

    @app.put("/api/elders/<code>/family/me")
    @elder_auth
    def fam_me(code):
        lv = (request.json or {}).get("notify_level")
        if lv not in ("全部", "只收高風險"): return err("notify_level 需為 全部／只收高風險", 400)
        db().execute("update family set notify_level=? where elder_id=? and member_id=?", (lv, g.elder["elder_id"], g.member_id))
        db().commit()
        return jsonify({"ok": True, "notify_level": lv})

    @app.get("/api/manage/elders")
    @auth
    def manage_elders():
        d = db()
        rows = d.execute("""select e.elder_id,e.display_code,e.display_name,e.age,e.gender,e.status,e.registered_at,f.relationship,f.is_primary
            from elders e join family f on f.elder_id=e.elder_id where f.member_id=? order by e.display_code""", (g.member_id,)).fetchall()
        out = []
        for r in rows:
            eid = r["elder_id"]
            n_days, last = d.execute("select count(*),max(date) from daily_results where elder_id=?", (eid,)).fetchone()
            n_gps = d.execute("select count(*) from gps_points where elder_id=? and source=?", (eid, GI.gps_source_for(d, eid))).fetchone()[0]
            n_fam = d.execute("select count(*) from family where elder_id=?", (eid,)).fetchone()[0]
            out.append({"id": r["display_code"], "name": r["display_name"], "age": r["age"], "gender": r["gender"], "status": r["status"],
                        "registered_at": r["registered_at"], "relationship": r["relationship"], "is_primary": bool(r["is_primary"]),
                        "analyzed_days": n_days, "latest_analysis_date": last, "gps_points": n_gps, "family_count": n_fam,
                        "intake_completed": intake_summary(eid) is not None})
        return jsonify({"elders": out, **meta()})

    def invite_status(r):
        t = now()
        if r["revoked_at"]: return "已撤銷"
        if r["expires_at"] <= t: return "已過期"
        if r["used_count"] >= r["max_uses"]: return "已用完"
        return "有效"

    def need_primary():
        if not g.elder["is_primary"]: return err("只有主要聯絡人可以管理邀請碼", 403)

    @app.post("/api/elders")
    @auth
    def elder_create():
        """建立新長者（只含基本資料）並把目前家屬綁為主要聯絡人。個人型態（LLM 入住訪談）留待下一階段，
        目前沒有個人型態時走群體基準冷啟動。"""
        b = request.get_json(silent=True) or {}
        if not limiter.check("elder_create", g.member_id, 10, 3600): return err("操作過於頻繁，請稍後再試", 429)
        name = (b.get("display_name") or "").strip(); rel = (b.get("relationship") or "").strip()
        if not name or len(name) > 20: return jsonify({"error": "請輸入長者稱呼（最多 20 字）", "field": "display_name"}), 400
        if not rel or len(rel) > 10: return jsonify({"error": "請輸入您與長者的關係（最多 10 字）", "field": "relationship"}), 400
        age = b.get("age")
        if not isinstance(age, int) or isinstance(age, bool) or not 40 <= age <= 120: return jsonify({"error": "年齡需介於 40～120 歲", "field": "age"}), 400
        if b.get("gender") not in ("男", "女"): return jsonify({"error": "請選擇性別", "field": "gender"}), 400
        lat, lng = b.get("home_lat"), b.get("home_lng")
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lat, lng)) or not (-90 <= lat <= 90 and -180 <= lng <= 180):
            return jsonify({"error": "請在地圖上選擇住家位置", "field": "home"}), 400
        bracket = (
            "40-44歲" if age <= 44
            else "45-64歲" if age <= 64
            else "65-74歲" if age <= 74
            else "75-84歲" if age <= 84
            else "85歲以上"
        )

        d = db()
        d.execute("BEGIN IMMEDIATE")
        try:
            nums = [int(m.group(1)) for (c,) in d.execute("select display_code from elders") if (m := re.fullmatch(r"E(\d+)", c))]
            code = f"E{max(nums, default=0) + 1:03d}"; eid = str(uuid.uuid4()); ts = datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")
            d.execute("""insert into elders(elder_id,display_code,display_name,age,age_bracket,gender,home_lat,home_lng,registered_at,status)
                values(?,?,?,?,?,?,?,?,?,'使用中')""", (eid, code, name, age, bracket, b["gender"], float(lat), float(lng), ts))
            d.execute("insert into family(elder_id,member_id,relationship,is_primary,notify_level,created_at) values(?,?,?,?,?,?)", (eid, g.member_id, rel, 1, "全部", ts))
            d.commit()
        except Exception:
            d.rollback(); raise
        return jsonify({"ok": True, "elder": {"id": code, "name": name, "age": age, "gender": b["gender"], "relationship": rel, "is_primary": True, "status": "使用中"}}), 201

    @app.patch("/api/elders/<code>/profile")
    @elder_auth
    def elder_update_profile(code):
        """僅主要聯絡人可修改長者基本資料。"""

        # 1. 驗證主要聯絡人權限
        if not g.elder["is_primary"]:
            return err("僅主要聯絡人可修改長者基本資料", 403)

        # 2. 取得請求資料
        b = request.get_json(silent=True)

        if not isinstance(b, dict):
            return err("資料格式錯誤", 400)

        # 3. 限制允許修改的欄位
        allowed_fields = {"display_name", "age", "gender"}

        if set(b.keys()) - allowed_fields:
            return err("包含不允許修改的欄位", 400)

        # 4. 驗證長者稱呼
        name = b.get("display_name")

        if not isinstance(name, str):
            return err("請輸入長者稱呼", 400)

        name = name.strip()

        if not name or len(name) > 20:
            return jsonify({
                "error": "請輸入長者稱呼（最多 20 字）",
                "field": "display_name"
            }), 400

        # 5. 驗證年齡
        age = b.get("age")

        if (
            not isinstance(age, int)
            or isinstance(age, bool)
            or not 40 <= age <= 120
        ):
            return jsonify({
                "error": "年齡需介於 40～120 歲",
                "field": "age"
            }), 400

        # 6. 驗證性別
        gender = b.get("gender")

        if gender not in ("男", "女"):
            return jsonify({
                "error": "請選擇性別",
                "field": "gender"
            }), 400

        # 7. 同步更新年齡區間
        bracket = (
            "40-44歲" if age <= 44
            else "45-64歲" if age <= 64
            else "65-74歲" if age <= 74
            else "75-84歲" if age <= 84
            else "85歲以上"
        )

        # 8. 更新資料庫
        d = db()

        try:
            d.execute("BEGIN IMMEDIATE")

            result = d.execute("""
                UPDATE elders
                SET display_name = ?,
                    age = ?,
                    age_bracket = ?,
                    gender = ?
                WHERE elder_id = ?
                AND status = '使用中'
                AND EXISTS (
                    SELECT 1
                    FROM family f
                    WHERE f.elder_id = elders.elder_id
                    AND f.member_id = ?
                    AND f.is_primary = 1
                )
            """, (
                name,
                age,
                bracket,
                gender,
                g.elder["elder_id"],
                g.member_id
            ))

            if result.rowcount != 1:
                d.rollback()
                return err("目前無權限修改此長者資料", 403)

            updated = link(code)
            d.commit()

        except Exception:
            d.rollback()
            raise

        # 9. 回傳更新後的資料
        return jsonify({
            "ok": True,
            "message": "長者基本資料已更新",
            "elder": elder_json(updated)
        })

    @app.patch("/api/elders/<code>/home")
    @elder_auth
    def elder_update_home(code):
        """僅主要聯絡人可修改長者住家位置。"""

        if not g.elder["is_primary"]:
            return err("僅主要聯絡人可修改住家位置", 403)

        b = request.get_json(silent=True)

        if not isinstance(b, dict):
            return err("資料格式錯誤", 400)

        if set(b.keys()) != {"home_lat", "home_lng"}:
            return err("請提供正確的住家座標", 400)

        lat = b.get("home_lat")
        lng = b.get("home_lng")

        if (
            not isinstance(lat, (int, float))
            or isinstance(lat, bool)
            or not -90 <= lat <= 90
        ):
            return err("住家緯度格式錯誤", 400)

        if (
            not isinstance(lng, (int, float))
            or isinstance(lng, bool)
            or not -180 <= lng <= 180
        ):
            return err("住家經度格式錯誤", 400)

        d = db()

        try:
            d.execute("BEGIN IMMEDIATE")

            result = d.execute("""
                UPDATE elders
                SET home_lat = ?,
                    home_lng = ?
                WHERE elder_id = ?
                AND status = '使用中'
                AND EXISTS (
                    SELECT 1
                    FROM family f
                    WHERE f.elder_id = elders.elder_id
                    AND f.member_id = ?
                    AND f.is_primary = 1
                )
            """, (
                lat,
                lng,
                g.elder["elder_id"],
                g.member_id
            ))

            if result.rowcount != 1:
                d.rollback()
                return err("目前無權限修改住家位置", 403)

            d.commit()

        except Exception:
            d.rollback()
            raise

        return jsonify({
            "ok": True,
            "message": "住家位置已更新",
            "home": {
                "lat": lat,
                "lng": lng
            }
        })


    @app.post("/api/elders/<code>/invites")
    @elder_auth
    def invite_create(code):
        if (r := need_primary()): return r
        if not limiter.check("invite_create", g.member_id, 10, 3600): return err("操作過於頻繁，請稍後再試", 429)
        b = request.get_json(silent=True) or {}
        mu, hrs = b.get("max_uses", 1), b.get("ttl_hours", 48)
        if not isinstance(mu, int) or isinstance(mu, bool) or not 1 <= mu <= 5: return err("使用次數需介於 1～5", 400)
        if not isinstance(hrs, int) or isinstance(hrs, bool) or not 1 <= hrs <= 168: return err("有效時數需介於 1～168", 400)
        hint = (b.get("relationship_hint") or "").strip()[:10] or None
        raw = A.new_invite_code(); exp = A.iso(A.now_dt() + timedelta(hours=hrs))
        db().execute("insert into elder_invite(invite_id,elder_id,created_by,code_hash,relationship_hint,max_uses,expires_at,created_at) values(?,?,?,?,?,?,?,?)",
                     (str(uuid.uuid4()), g.elder["elder_id"], g.member_id, A.hash_code(raw), hint, mu, exp, now()))
        db().commit()
        return jsonify({"ok": True, "code": A.format_code(raw), "expires_at": exp, "max_uses": mu, "note": "邀請碼只會顯示這一次，請立即提供給要綁定的家屬"}), 201

    @app.get("/api/elders/<code>/invites")
    @elder_auth
    def invite_list(code):
        if (r := need_primary()): return r
        rows = db().execute("select invite_id,relationship_hint,max_uses,used_count,expires_at,revoked_at,created_at from elder_invite where elder_id=? order by created_at desc limit 50", (g.elder["elder_id"],)).fetchall()
        return jsonify({"items": [{**{k: r[k] for k in ("invite_id", "relationship_hint", "max_uses", "used_count", "expires_at", "created_at")}, "status": invite_status(r)} for r in rows], **meta()})

    @app.delete("/api/elders/<code>/invites/<iid>")
    @elder_auth
    def invite_revoke(code, iid):
        if (r := need_primary()): return r
        n = db().execute("update elder_invite set revoked_at=? where invite_id=? and elder_id=? and revoked_at is null", (now(), iid, g.elder["elder_id"])).rowcount
        db().commit()
        return jsonify({"ok": True}) if n else err("找不到可撤銷的邀請碼", 404)

    @app.post("/api/invites/redeem")
    @auth
    def invite_redeem():
        b = request.get_json(silent=True) or {}
        if not limiter.check("redeem_member", g.member_id, 10, 3600) or not limiter.check("redeem_ip", client_ip(), 30, 3600):
            return err("嘗試次數過多，請稍後再試", 429)
        rel = (b.get("relationship") or "").strip()
        if not rel or len(rel) > 10: return jsonify({"error": "請輸入您與長者的關係（最多 10 字）", "field": "relationship"}), 400
        code_n = A.normalize_code(b.get("code"))
        BAD = ("邀請碼無效或已失效", 400)
        if len(code_n) != A.INVITE_LEN: return err(*BAD)
        d = db(); d.execute("BEGIN IMMEDIATE")
        try:
            inv = d.execute("select * from elder_invite where code_hash=?", (A.hash_code(code_n),)).fetchone()
            if not inv or invite_status(inv) != "有效": d.rollback(); return err(*BAD)
            if d.execute("select 1 from family where elder_id=? and member_id=?", (inv["elder_id"], g.member_id)).fetchone():
                d.rollback(); return err("您已經是這位長者的照護者", 409)
            n = d.execute("update elder_invite set used_count=used_count+1 where invite_id=? and used_count<max_uses", (inv["invite_id"],)).rowcount
            if n != 1: d.rollback(); return err(*BAD)
            d.execute("insert into family(elder_id,member_id,relationship,is_primary,notify_level,created_at) values(?,?,?,?,?,?)",
                      (inv["elder_id"], g.member_id, rel, 0, "全部", datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")))
            d.commit()
        except Exception:
            d.rollback(); raise
        e = d.execute("select e.display_code id,e.display_name name,e.age,e.gender,e.status from elders e where e.elder_id=?", (inv["elder_id"],)).fetchone()
        return jsonify({"ok": True, "elder": {**dict(e), "relationship": rel, "is_primary": False}})

    @app.delete("/api/elders/<code>/family/me")
    @elder_auth
    def unbind_me(code):
        """解除自己與長者的綁定。不刪除長者、GPS、模型或通知紀錄；不允許使長者失去所有照護者。"""
        d = db(); eid = g.elder["elder_id"]
        d.execute("BEGIN IMMEDIATE")
        try:
            others = d.execute("select member_id from family where elder_id=? and member_id!=? order by created_at,member_id", (eid, g.member_id)).fetchall()
            if not others: d.rollback(); return err("您是唯一的照護者，無法解除綁定（否則此長者將沒有任何照護者）", 409)
            was_primary = bool(g.elder["is_primary"])
            d.execute("delete from family where elder_id=? and member_id=?", (eid, g.member_id))
            if was_primary: d.execute("update family set is_primary=1 where elder_id=? and member_id=?", (eid, others[0]["member_id"]))   # 主要聯絡人轉給最早綁定的家屬
            d.commit()
        except Exception:
            d.rollback(); raise
        return jsonify({"ok": True, "primary_transferred": was_primary})

    # ---- 結束照護（停用，可復原）與永久刪除（僅主要聯絡人；需先停用、輸入稱呼確認）----
    def need_primary_care():
        if not g.elder["is_primary"]: return err("只有主要聯絡人可以結束照護或永久刪除", 403)

    @app.post("/api/elders/<code>/deactivate")
    @elder_auth
    def elder_deactivate(code):
        """結束照護：長者狀態改為「停用」（例如已過世或不再需要照護）。資料全部保留，可恢復。"""
        bad = need_primary_care()
        if bad: return bad
        if g.elder["status"] == "停用": return err("此照護對象已經是停用狀態", 409)
        db().execute("update elders set status='停用' where elder_id=?", (g.elder["elder_id"],)); db().commit()
        return jsonify({"ok": True, "status": "停用"})

    @app.post("/api/elders/<code>/reactivate")
    @elder_auth
    def elder_reactivate(code):
        bad = need_primary_care()
        if bad: return bad
        if g.elder["status"] != "停用": return err("此照護對象目前不是停用狀態", 409)
        db().execute("update elders set status='使用中' where elder_id=?", (g.elder["elder_id"],)); db().commit()
        return jsonify({"ok": True, "status": "使用中"})

    @app.delete("/api/elders/<code>")
    @elder_auth
    def elder_delete(code):
        """永久刪除長者與其全部資料（回饋、通知、定位、分析、摘要、訪談、家屬綁定、邀請碼…），無法復原。
        條件：主要聯絡人、長者已停用、請求內附上與長者稱呼相同的 confirm_name。整筆交易，失敗則完全不變動。"""
        bad = need_primary_care() or need_json()
        if bad: return bad
        if g.elder["status"] != "停用": return err("請先「結束照護」，再永久刪除", 409)
        if ((request.json or {}).get("confirm_name") or "").strip() != (g.elder["display_name"] or "").strip():
            return err("輸入的稱呼與長者不符，未刪除", 400)
        if not limiter.check("elder_delete", g.member_id, 5, 3600): return err("操作過於頻繁，請稍後再試", 429)
        d = db(); eid = g.elder["elder_id"]
        tabs = [r[0] for r in d.execute("""select m.name from sqlite_master m where m.type='table' and m.name!='elders'
            and exists(select 1 from pragma_table_info(m.name) where name='elder_id')""")]
        d.execute("BEGIN IMMEDIATE")
        try:
            pending = tabs
            for _ in range(len(tabs) + 1):          # 資料表之間有外鍵：先刪不被參照的，被擋住的下一輪再刪
                blocked = []
                for t in pending:
                    try: d.execute(f'delete from "{t}" where elder_id=?', (eid,))
                    except sqlite3.IntegrityError: blocked.append(t)
                pending = blocked
                if not pending: break
            if pending: raise sqlite3.IntegrityError("無法依序清除：" + ",".join(pending))
            d.execute("delete from elders where elder_id=?", (eid,))
            d.commit()
        except Exception:
            d.rollback()
            return err("刪除失敗，資料未變動，請聯絡系統管理員", 500)
        return jsonify({"ok": True, "deleted": code})

    @app.get("/api/geocode")
    @auth
    def geocode():
        """地址 → 候選座標（需登入）。座標由使用者確認後才會存；地址文字不寫入資料庫。"""
        if GEOCODER is None: return err("地址查詢功能已停用，請在地圖上點選位置", 501)
        q = (request.args.get("q") or "").strip()
        if len(q) < 3 or len(q) > 100: return err("請輸入 3～100 字的地址或地標", 400)
        if not limiter.check("geocode", g.member_id, 20, 60): return err("查詢太頻繁，請稍後再試", 429)
        try: items = GEOCODER(q)
        except Exception: return err("地址查詢服務暫時無法使用，請改用地圖點選位置", 502)
        return jsonify({"items": items[:5], "source": "OpenStreetMap Nominatim", **meta()})

    @app.get("/api/settings/me")
    @auth
    def settings():
        m = db().execute("select name,email,phone,notify_channel,email_verified from member where member_id=?", (g.member_id,)).fetchone()
        f = db().execute("select e.display_code id,e.display_name name,f.relationship,f.notify_level from family f join elders e on e.elder_id=f.elder_id where f.member_id=?", (g.member_id,)).fetchall()
        return jsonify({"member": {**dict(m), "email_verified": bool(m["email_verified"])}, "elders": [dict(r) for r in f], "sending_is_simulated": True, **meta()})

    @app.put("/api/settings/me")
    @auth
    def settings_put():
        b = request.get_json(silent=True) or {}
        d = db()
        m = d.execute("select * from member where member_id=?", (g.member_id,)).fetchone()
        name, email, phone, ch, verified = m["name"], m["email"], m["phone"], m["notify_channel"], m["email_verified"]
        if "name" in b:
            name = (b["name"] or "").strip()
            if (p := A.name_problem(name)): return jsonify({"error": p, "field": "name"}), 400
        if "phone" in b:
            phone = (b["phone"] or "").strip() or None
            if (p := A.phone_problem(phone)): return jsonify({"error": p, "field": "phone"}), 400
        if "email" in b and A.normalize_email(b["email"]) != (m["email"] or ""):
            new = A.normalize_email(b["email"])
            if (p := A.email_problem(new)): return jsonify({"error": p, "field": "email"}), 400
            # 登入帳號變更需確認密碼；目前沒有寄信服務，無法重新驗證信箱，狀態會標示為「未驗證」
            if not limiter.check("chemail", g.member_id, 5, 3600): return err("嘗試次數過多，請稍後再試", 429)
            if not A.verify_password(m["password_hash"], b.get("current_password") if isinstance(b.get("current_password"), str) else ""):
                return jsonify({"error": "修改電子郵件需輸入目前的密碼", "field": "current_password"}), 400
            if d.execute("select 1 from member where lower(email)=? and member_id!=?", (new, g.member_id)).fetchone(): return jsonify({"error": "此電子郵件已被使用", "field": "email"}), 409
            email, verified = new, 0
        if "notify_channel" in b:
            ch = b["notify_channel"]
            if ch not in ("App 推播", "簡訊", "Email"): return err("通知方式需為 App 推播／簡訊／Email", 400)
        if ch == "簡訊" and not phone: return err("尚未留存聯絡電話，無法選擇簡訊", 400)
        if ch == "Email" and not email: return err("尚未留存電子郵件，無法選擇 Email", 400)
        try:
            d.execute("update member set name=?,email=?,phone=?,notify_channel=?,email_verified=?,updated_at=? where member_id=?", (name, email, phone, ch, verified, now(), g.member_id))
            d.commit()
        except sqlite3.IntegrityError:
            return jsonify({"error": "此電子郵件已被使用", "field": "email"}), 409
        return jsonify({"ok": True, "name": name, "email": email, "phone": phone, "notify_channel": ch, "email_verified": bool(verified)})

    @app.get("/api/health")
    def health(): return jsonify({"ok": True, **meta()})

    # 提供已 build 的前端（只需 Python 即可開啟，不必安裝 Node）
    DIST = HERE.parent / "frontend" / "dist"

    @app.get("/", defaults={"p": ""})
    @app.get("/<path:p>")
    def spa(p):
        from flask import send_from_directory
        if p.startswith("api/"): return err("找不到 API", 404)
        if not DIST.exists(): return "前端尚未 build（web/frontend/dist 不存在）", 404
        if p and (DIST / p).is_file(): return send_from_directory(DIST, p)
        return send_from_directory(DIST, "index.html")

    return app


if __name__ == "__main__":
    _host, _port = os.environ.get("CAREPATH_HOST", "127.0.0.1"), int(os.environ.get("CAREPATH_PORT", "5000"))
    print(f"CarePath 已啟動：請用瀏覽器開 http://localhost:{_port}（綁定 {_host}）")
    _app = create_app()
    try:                                   # 有安裝 waitress（pip install waitress）就用它：比 Flask 內建伺服器穩定，適合長時間執行
        from waitress import serve
        print("使用 waitress 伺服器")
        serve(_app, host=_host, port=_port, threads=8, max_request_body_size=1024 * 1024)
    except ImportError:
        _app.run(host=_host, port=_port, debug=False, threaded=True)
