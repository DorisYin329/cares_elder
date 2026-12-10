"""OwnTracks（HTTP 模式）GPS 接收與定位裝置管理。沿用既有 device／gps_points，不改 Schema。

設計重點
- Basic 認證：帳號＝device.device_id，密碼＝上傳金鑰；資料庫只存 SHA-256（token_hash），用常數時間比較。
- point_id 依資料庫規範用 UUID v7；去重＝同一長者、同一定位時間、同一座標已存在就不重複寫入
  （不使用 INSERT OR IGNORE，避免把其他約束錯誤誤當成重複）。整個接收流程在 BEGIN IMMEDIATE 交易內，寫入序列化。
- 定位時間＝OwnTracks 的 tst（Unix 秒）轉台灣時間；補傳的舊點只寫入歷史，不改變「最新定位」，也不更新電量。
- 日誌只記筆數與結果，不記座標與金鑰。
"""
import hashlib, hmac, json, math, os, re, secrets, sqlite3, time, uuid
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))
MAX_BODY = 16 * 1024            # 單次請求上限（OwnTracks 一則 location 約 300 位元組）
FUTURE_SKEW_S = 10 * 60         # 定位時間比伺服器晚超過 10 分鐘視為無效（手機時鐘錯誤）
MAX_AGE_DAYS = 60               # 超過保留期限（60 天）的舊點不接收


def uuid7():
    ms = int(time.time() * 1000)
    b = bytearray(ms.to_bytes(6, "big") + os.urandom(10))
    b[6] = (b[6] & 0x0F) | 0x70
    b[8] = (b[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(b)))


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def now_str():
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def tst_to_local(tst: int) -> str:
    return datetime.fromtimestamp(tst, TZ).strftime("%Y-%m-%d %H:%M:%S")


# ---------- 真實／模擬長者判斷 ----------
def is_sim_elder(db, eid) -> bool:
    """模擬長者＝有模擬標籤，或有來源為「模擬」的定位。與「是否綁定裝置」無關，
    所以真實長者解除綁定後仍是真實長者；真實長者永遠不會有這兩種資料。"""
    try:
        if db.execute("select 1 from simulation_labels where elder_id=? limit 1", (eid,)).fetchone(): return True
    except sqlite3.OperationalError:
        pass
    return db.execute("select 1 from gps_points where elder_id=? and source='模擬' limit 1", (eid,)).fetchone() is not None


def gps_source_for(db, eid) -> str:
    """此長者可讀取的定位來源：模擬長者只讀「模擬」，真實長者只讀「手機」。"""
    return "模擬" if is_sim_elder(db, eid) else "手機"


# ---------- 裝置管理 ----------
class DeviceConflict(Exception):
    pass


def create_device(db, elder_id, name, member_id, rebind=False):
    """建立定位裝置並回傳一次性金鑰。每位長者同時只能有一支「啟用」裝置；
    以 BEGIN IMMEDIATE 序列化，同時操作不會產生兩支啟用裝置。rebind=True 會先停用舊裝置（舊金鑰立即失效）。"""
    key = secrets.token_urlsafe(32)
    db.execute("BEGIN IMMEDIATE")
    try:
        act = db.execute("select device_id from device where elder_id=? and status='啟用'", (elder_id,)).fetchall()
        if act and not rebind:
            raise DeviceConflict("此長者已有啟用中的定位裝置；若要更換手機請使用「重新綁定」")
        if not act and rebind:
            raise DeviceConflict("目前沒有啟用中的裝置可重新綁定，請改用「新增定位裝置」")
        t = now_str()
        db.execute("update device set status='停用', revoked_at=? where elder_id=? and status='啟用'", (t, elder_id))
        did = uuid7()
        db.execute("insert into device(device_id,elder_id,device_name,token_hash,status,created_by,created_at) values(?,?,?,?,'啟用',?,?)",
                   (did, elder_id, name, hash_key(key), member_id, t))
        db.commit()
    except Exception:
        db.rollback(); raise
    return {"device_id": did, "device_name": name, "key": key, "created_at": t}


def disable_device(db, elder_id, device_id):
    db.execute("BEGIN IMMEDIATE")
    try:
        r = db.execute("update device set status='停用', revoked_at=? where device_id=? and elder_id=? and status='啟用'",
                       (now_str(), device_id, elder_id)).rowcount
        db.commit()
    except Exception:
        db.rollback(); raise
    return r > 0


def device_view(r):
    return {"device_id": r["device_id"], "device_name": r["device_name"], "status": r["status"], "created_at": r["created_at"],
            "last_seen_at": r["last_seen_at"], "last_battery": r["last_battery"], "revoked_at": r["revoked_at"]}


def owntracks_config(base_url, device_id, key, name):
    """OwnTracks 匯入設定（HTTP 模式）。欄位名稱依 OwnTracks 設定檔格式；實機匯入後請核對。"""
    return {"_type": "configuration", "mode": 3, "url": base_url, "auth": True, "username": device_id, "password": key,
            "deviceId": "phone", "tid": "cp", "monitoring": 2, "locatorInterval": 300, "locatorDisplacement": 100, "ignoreInaccurateLocations": 0}


# ---------- 認證 ----------
_DUMMY = hash_key("dummy-key-for-constant-time")


def authenticate(db, header):
    """回傳 (device_row, None) 或 (None, 'bad')；停用裝置回 (row, 'disabled')。無論帳號是否存在，都做一次雜湊比較。"""
    import base64
    try:
        scheme, b64 = (header or "").split(" ", 1)
        if scheme.lower() != "basic": return None, "bad"
        user, _, pw = base64.b64decode(b64.strip(), validate=True).decode("utf-8").partition(":")
    except Exception:
        return None, "bad"
    row = db.execute("select * from device where device_id=?", (user,)).fetchone()
    stored = row["token_hash"] if row else _DUMMY
    ok = hmac.compare_digest(hash_key(pw), stored) and row is not None
    if not ok: return None, "bad"
    return row, ("disabled" if row["status"] != "啟用" else None)


# ---------- 解析 ----------
def parse_location(m, now_ts=None):
    """回傳 (dict, None) 或 (None, 原因)。"""
    now_ts = now_ts or time.time()
    try:
        lat, lon, tst = float(m["lat"]), float(m["lon"]), int(m["tst"])
    except (KeyError, TypeError, ValueError):
        return None, "missing_fields"
    if isinstance(m.get("lat"), bool) or isinstance(m.get("lon"), bool): return None, "bad_coords"
    if not (math.isfinite(lat) and math.isfinite(lon)) or not (-90 <= lat <= 90 and -180 <= lon <= 180): return None, "bad_coords"
    if lat == 0 and lon == 0: return None, "bad_coords"
    if tst > now_ts + FUTURE_SKEW_S: return None, "future_time"
    if tst < now_ts - MAX_AGE_DAYS * 86400 or tst <= 0: return None, "too_old"
    acc = m.get("acc")
    try:
        acc = float(acc) if acc is not None else None
        if acc is not None and (not math.isfinite(acc) or acc < 0): acc = None
    except (TypeError, ValueError):
        acc = None
    batt = m.get("batt")
    batt = int(batt) if isinstance(batt, (int, float)) and not isinstance(batt, bool) and 0 <= batt <= 100 else None
    return {"lat": lat, "lng": lon, "tst": tst, "recorded_at": tst_to_local(tst), "acc": acc, "batt": batt}, None


def ingest(db, device, payload, now_ts=None):
    """寫入一次請求中的定位。成功 commit 後才回傳統計；資料庫錯誤會 rollback 並往外丟出（呼叫端回 5xx）。"""
    msgs = payload if isinstance(payload, list) else [payload]
    stats = {"received": 0, "inserted": 0, "duplicate": 0, "late": 0, "invalid": 0, "ignored": 0}
    locs = []
    for m in msgs:
        if not isinstance(m, dict): stats["invalid"] += 1; continue
        if m.get("_type") != "location": stats["ignored"] += 1; continue
        stats["received"] += 1
        p, why = parse_location(m, now_ts)
        if p: locs.append(p)
        else: stats["invalid"] += 1
    eid = device["elder_id"]
    db.execute("BEGIN IMMEDIATE")
    try:
        newest = db.execute("select max(recorded_at) from gps_points where elder_id=? and source='手機'", (eid,)).fetchone()[0]
        newest_in = None
        for p in sorted(locs, key=lambda x: x["tst"]):
            dup = db.execute("select 1 from gps_points where elder_id=? and recorded_at=? and lat=? and lng=? and source='手機' limit 1",
                             (eid, p["recorded_at"], p["lat"], p["lng"])).fetchone()
            if dup: stats["duplicate"] += 1; continue
            db.execute("insert into gps_points(point_id,elder_id,recorded_at,lat,lng,accuracy_m,source) values(?,?,?,?,?,?,'手機')",
                       (uuid7(), eid, p["recorded_at"], p["lat"], p["lng"], p["acc"]))
            stats["inserted"] += 1
            if newest and p["recorded_at"] < newest: stats["late"] += 1
            elif newest_in is None or p["recorded_at"] >= newest_in[0]: newest_in = (p["recorded_at"], p["batt"])
        # 最後上線時間：任何通過認證的請求都更新；電量只採「不比既有最新定位舊」的那一筆，補傳的舊值不覆蓋
        batt = newest_in[1] if newest_in and newest_in[1] is not None else None
        if batt is not None:
            db.execute("update device set last_seen_at=?, last_battery=? where device_id=?", (now_str(), batt, device["device_id"]))
        else:
            db.execute("update device set last_seen_at=? where device_id=?", (now_str(), device["device_id"]))
        db.commit()
    except Exception:
        db.rollback(); raise
    return stats
