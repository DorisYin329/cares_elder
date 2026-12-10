"""
家屬與通知的資料庫程式（SQLite）。

對應 database_design/schema_spec.md（2026-11-13 版）的四張表：
    elders（長者）、member（家屬個人）、family（長者與家屬的關係表）、notifications（通知紀錄）

設計目標：呼叫端要新增家屬、發通知，都只要「一次函數呼叫」。
    add_family_member()  新增家屬並綁定到長者（一次呼叫、一個交易）
    notify_elder()       查收件人＋套用通知偏好＋寫通知紀錄（一次呼叫、一條 SQL，查法同白板：elders JOIN family JOIN member）
    get_recipients()     只查不寫：長者的家屬名單與 email

限制與說明：
    - 這裡只建立與本流程有關的 4 張表。notifications 的 trigger_point_id、alert_id、
      reschedule_id 外鍵要等 gps_points、realtime_alerts、reschedule_registrations 建好再加（見 DDL 註解）。
    - 實際推播（App、簡訊、Email）不在資料庫內。notify_elder 回傳要發送的名單，由發送程式處理，
      發送失敗時呼叫 mark_failed()。
    - 需要 SQLite 3.35 以上（INSERT ... RETURNING）。
    - 所有資料都是範例，不含真實個資。
"""
import os
import sqlite3
import time
import uuid
from datetime import datetime, timedelta, timezone

TAIPEI = timezone(timedelta(hours=8))  # 時間統一用台北時間（schema_spec §5）


def now_taipei() -> str:
    """DATETIME 欄位寫入格式：ISO 8601，到秒。"""
    return datetime.now(TAIPEI).strftime("%Y-%m-%d %H:%M:%S")


_last_ms = 0
_last_seq = 0


def uuid7() -> str:
    """產生 UUID v7（前 48 位元是毫秒時間，其餘隨機），回傳 36 字元文字。

    同一毫秒內產生的 ID 會用 12 位元計數遞增（RFC 9562 的做法），確保依產生順序排序。
    只用來當 ID；業務判斷一律用 DATETIME 欄位，不從 ID 取時間。
    （單一程序內遞增；多程序同時寫入時，同毫秒內的順序不保證。）
    """
    global _last_ms, _last_seq
    ms = time.time_ns() // 1_000_000
    if ms <= _last_ms:                 # 同一毫秒（或時鐘倒退）：沿用上次時間，計數加一
        ms = _last_ms
        _last_seq += 1
        if _last_seq > 0xFFF:          # 計數滿了，時間進一毫秒
            ms += 1
            _last_seq = int.from_bytes(os.urandom(2), "big") & 0x3FF
    else:
        _last_seq = int.from_bytes(os.urandom(2), "big") & 0x3FF
    _last_ms = ms
    rand_b = int.from_bytes(os.urandom(8), "big") & ((1 << 62) - 1)
    value = (ms << 80) | (0x7 << 76) | (_last_seq << 64) | (0b10 << 62) | rand_b
    return str(uuid.UUID(int=value))


SCHEMA = """
CREATE TABLE IF NOT EXISTS elders (
    elder_id      TEXT PRIMARY KEY,
    display_code  TEXT NOT NULL UNIQUE,          -- 例如 E001，給人看的編號
    display_name  TEXT,
    age           INTEGER NOT NULL,
    age_bracket   TEXT NOT NULL,
    gender        TEXT NOT NULL,
    home_lat      REAL NOT NULL,
    home_lng      REAL NOT NULL,
    known_places  TEXT,                          -- JSON
    registered_at DATETIME NOT NULL,
    status        TEXT NOT NULL DEFAULT '使用中' CHECK (status IN ('使用中', '停用'))
);

-- 家屬個人，一個人一列
CREATE TABLE IF NOT EXISTS member (
    member_id      TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    phone          TEXT,
    email          TEXT,
    notify_channel TEXT NOT NULL DEFAULT 'App 推播'
                   CHECK (notify_channel IN ('App 推播', '簡訊', 'Email')),
    created_at     DATETIME NOT NULL,
    status         TEXT NOT NULL DEFAULT '使用中' CHECK (status IN ('使用中', '停用'))
);

-- 長者與家屬的關係表：一組「長者＋家屬」一列（多對多）
CREATE TABLE IF NOT EXISTS family (
    elder_id     TEXT NOT NULL REFERENCES elders(elder_id),
    member_id    TEXT NOT NULL REFERENCES member(member_id),
    relationship TEXT NOT NULL,                  -- 子女、配偶、看護 ...
    is_primary   BOOLEAN NOT NULL DEFAULT 0 CHECK (is_primary IN (0, 1)),   -- 是／否欄位統一宣告 BOOLEAN
    notify_level TEXT NOT NULL DEFAULT '全部' CHECK (notify_level IN ('全部', '只收高風險')),
    created_at   DATETIME NOT NULL,
    PRIMARY KEY (elder_id, member_id)
);
-- 每位長者最多一位主要聯絡人（schema_spec 寫「建議」，這裡讓資料庫直接擋）
CREATE UNIQUE INDEX IF NOT EXISTS one_primary_per_elder
    ON family(elder_id) WHERE is_primary = 1;
CREATE INDEX IF NOT EXISTS family_by_member ON family(member_id);

CREATE TABLE IF NOT EXISTS notifications (
    notification_id  TEXT PRIMARY KEY,
    elder_id         TEXT NOT NULL REFERENCES elders(elder_id),
    member_id        TEXT NOT NULL REFERENCES member(member_id),
    date             DATE NOT NULL,              -- 所屬日期；對 daily_results 是軟性對應，不設外鍵
    source           TEXT NOT NULL CHECK (source IN ('即時', '批次')),
    trigger_point_id TEXT,                       -- 之後加：REFERENCES gps_points(point_id)
    triggered_at     DATETIME,
    alert_id         TEXT,                       -- 之後加：REFERENCES realtime_alerts(alert_id)
    reschedule_id    TEXT,                       -- 之後加：REFERENCES reschedule_registrations(reschedule_id)
    risk_level       TEXT NOT NULL CHECK (risk_level IN ('高風險', '中風險', '低風險', '正常')),
    status           TEXT NOT NULL CHECK (status IN ('已發送', '已抑制', '發送失敗')),
    message          TEXT,                       -- 已抑制時留空
    created_at       DATETIME NOT NULL,
    sent_at          DATETIME,                   -- 已抑制時留空
    read_at          DATETIME,
    correction_of    TEXT REFERENCES notifications(notification_id)  -- 補發更正才填，指向被更正的原通知
);
CREATE INDEX IF NOT EXISTS notifications_by_elder_date ON notifications(elder_id, date);
"""


def connect(path: str = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")      # 外鍵預設是關的，一定要開
    if path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    # 讓 SQL 可以直接呼叫 uuid7()，這樣整批收件人可以在同一條 INSERT ... SELECT 裡產生 ID
    conn.create_function("uuid7", 0, uuid7)
    conn.executescript(SCHEMA)
    return conn


# ---------------------------------------------------------------------------
# 新增家屬
# ---------------------------------------------------------------------------
def add_member(conn, name, phone=None, email=None, notify_channel="App 推播") -> str:
    """只新增家屬個人（member）。回傳 member_id。"""
    member_id = uuid7()
    conn.execute(
        "INSERT INTO member (member_id, name, phone, email, notify_channel, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (member_id, name, phone, email, notify_channel, now_taipei()),
    )
    return member_id


def link_member_to_elder(conn, elder_id, member_id, relationship,
                         is_primary=False, notify_level="全部") -> None:
    """建立「這位家屬照顧這位長者」（family 一列）。

    is_primary=True 時，同一個交易裡先把該長者原本的主要聯絡人改成 0，
    否則會撞到 one_primary_per_elder。
    """
    if is_primary:
        conn.execute("UPDATE family SET is_primary = 0 WHERE elder_id = ? AND is_primary = 1",
                     (elder_id,))
    conn.execute(
        "INSERT INTO family (elder_id, member_id, relationship, is_primary, notify_level, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (elder_id, member_id, relationship, int(is_primary), notify_level, now_taipei()),
    )


def add_family_member(conn, elder_id, name, relationship, *, phone=None, email=None,
                      notify_channel="App 推播", is_primary=False, notify_level="全部") -> str:
    """一次呼叫：新增家屬並綁定到長者。整個動作在同一個交易，任一步失敗就全部取消。"""
    with conn:  # 成功 commit，失敗 rollback
        member_id = add_member(conn, name, phone, email, notify_channel)
        link_member_to_elder(conn, elder_id, member_id, relationship, is_primary, notify_level)
    return member_id


# ---------------------------------------------------------------------------
# 發送通知
# ---------------------------------------------------------------------------
# 白板上的寫法：
#     SELECT * FROM elders JOIN family ON elders.family_id = family.family_id
# 現在的表是：長者（elders）→ 關係表（family，放 elder_id 與 member_id）→ 家屬（member），
# 所以 JOIN 的條件變成 family.elder_id = elders.elder_id，再接 member 拿到 email。
_RECIPIENTS_SQL = """
SELECT m.member_id, m.name, m.notify_channel, m.email, m.phone,
       f.relationship, f.is_primary, f.notify_level
FROM elders AS e
JOIN family AS f ON f.elder_id = e.elder_id
JOIN member AS m ON m.member_id = f.member_id
WHERE e.elder_id = ?
  AND m.status = '使用中'
ORDER BY f.is_primary DESC, m.name
"""


def get_recipients(conn, elder_id):
    """只查不寫：這位長者有哪些家屬（含 email、電話、通知方式）。一次 JOIN 就拿到。"""
    return [dict(r) for r in conn.execute(_RECIPIENTS_SQL, (elder_id,))]


# 一條 SQL 完成：找收件人 → 套用通知偏好 → 寫通知紀錄。
#   - 收件人：和白板同一個寫法，elders JOIN family JOIN member，一次查出這位長者的所有家屬（只取狀態為「使用中」的人）
#   - 偏好：notify_level = '全部' 全部收；'只收高風險' 只有高風險才收
#   - 符合偏好 → 已發送（有訊息與發送時間）；不符合 → 已抑制（訊息與發送時間留空，但仍留一列）
_NOTIFY_SQL = """
INSERT INTO notifications
    (notification_id, elder_id, member_id, date, source, trigger_point_id, triggered_at,
     alert_id, reschedule_id, risk_level, status, message, created_at, sent_at)
SELECT
    uuid7(), f.elder_id, f.member_id, :date, :source, :trigger_point_id, :triggered_at,
    :alert_id, :reschedule_id, :risk_level,
    CASE WHEN f.notify_level = '全部' OR :risk_level = '高風險' THEN '已發送' ELSE '已抑制' END,
    CASE WHEN f.notify_level = '全部' OR :risk_level = '高風險' THEN :message END,
    :now,
    CASE WHEN f.notify_level = '全部' OR :risk_level = '高風險' THEN :now END
FROM elders AS e
JOIN family AS f ON f.elder_id = e.elder_id
JOIN member AS m ON m.member_id = f.member_id
WHERE e.elder_id = :elder_id
  AND m.status = '使用中'
RETURNING notification_id
"""

_DISPATCH_SQL = """
SELECT n.notification_id, n.member_id, n.status, n.message,
       m.name, m.notify_channel, m.phone, m.email, f.is_primary
FROM notifications AS n
JOIN member AS m ON m.member_id = n.member_id
JOIN family AS f ON f.elder_id = n.elder_id AND f.member_id = n.member_id
WHERE n.notification_id IN ({ids})
ORDER BY f.is_primary DESC, m.name
"""


def notify_elder(conn, elder_id, risk_level, message, date, *, source="批次",
                 trigger_point_id=None, triggered_at=None, alert_id=None, reschedule_id=None):
    """一次呼叫：替這位長者的所有家屬產生通知紀錄。

    回傳「實際要發送」的名單（status = 已發送），每筆含收件人的通知方式、電話、email，
    交給推播程式送出。被抑制的家屬只留紀錄，不會出現在回傳名單。
    """
    if risk_level == "正常":
        return []  # 正常日不通知
    with conn:
        cur = conn.execute(_NOTIFY_SQL, {
            "elder_id": elder_id, "risk_level": risk_level, "message": message,
            "date": date, "source": source, "trigger_point_id": trigger_point_id,
            "triggered_at": triggered_at, "alert_id": alert_id, "reschedule_id": reschedule_id,
            "now": now_taipei(),
        })
        ids = [r["notification_id"] for r in cur.fetchall()]
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    rows = conn.execute(_DISPATCH_SQL.format(ids=marks), ids).fetchall()
    return [dict(r) for r in rows if r["status"] == "已發送"]


def mark_failed(conn, notification_id) -> None:
    """推播程式送出失敗時呼叫：狀態改為發送失敗，發送時間清空。"""
    with conn:
        conn.execute("UPDATE notifications SET status = '發送失敗', sent_at = NULL"
                     " WHERE notification_id = ?", (notification_id,))


# ---------------------------------------------------------------------------
# 示範（用記憶體資料庫，不會寫任何檔案）
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    conn = connect(":memory:")

    elder_id = uuid7()
    with conn:
        conn.execute(
            "INSERT INTO elders (elder_id, display_code, display_name, age, age_bracket, gender,"
            " home_lat, home_lng, registered_at) VALUES (?, 'E001', '王阿嬤', 78, '75-84歲', '女',"
            " 25.0330, 121.5654, ?)", (elder_id, now_taipei()))

    # 新增三位家屬：每位一次呼叫
    add_family_member(conn, elder_id, "大女兒", "子女", is_primary=True, notify_level="全部",
                      email="daughter@example.com")
    add_family_member(conn, elder_id, "兒子", "子女", notify_channel="簡訊", phone="0900-000-000",
                      notify_level="只收高風險")
    add_family_member(conn, elder_id, "看護小陳", "看護", notify_level="全部")

    def show(title, result):
        print(f"\n== {title}")
        for r in result:
            print(f"  發送 → {r['name']}（{r['notify_channel']}）：{r['message']}")

    show("高風險：三位都會收到",
         notify_elder(conn, elder_id, "高風險", "王阿嬤離家超過 5 公里", "2026-11-13", source="即時"))
    show("中風險：兒子只收高風險，只留已抑制紀錄",
         notify_elder(conn, elder_id, "中風險", "王阿嬤今天路線與平常不同", "2026-11-13"))
    show("正常：不通知", notify_elder(conn, elder_id, "正常", "", "2026-11-13"))

    print("\n== notifications 全部紀錄")
    for r in conn.execute(
            "SELECT m.name, n.risk_level, n.status, n.source, n.message IS NOT NULL AS has_msg,"
            " n.sent_at IS NOT NULL AS has_sent FROM notifications n JOIN member m USING (member_id)"
            " ORDER BY n.created_at, m.name"):
        print(" ", dict(r))
