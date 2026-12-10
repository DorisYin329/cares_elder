"""帳號相關的純函式：密碼雜湊／驗證、輸入驗證、頻率限制、Session、邀請碼。
不依賴 Flask，方便單元測試。密碼與 token 不寫入 Log、不回傳前端。"""
import hashlib, re, secrets, time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from werkzeug.security import check_password_hash, generate_password_hash

TZ = timezone(timedelta(hours=8))
PASSWORD_MIN, PASSWORD_MAX = 8, 128
SESSION_ABSOLUTE = timedelta(days=7)
SESSION_IDLE = timedelta(hours=24)
INVITE_TTL = timedelta(hours=48)
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # 去除易混淆字元（0/O、1/I）
INVITE_LEN = 12                                        # 32^12 ≈ 2^60

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+\-() ]{6,20}$")
COMMON_PASSWORDS = {"12345678", "123456789", "1234567890", "password", "password1", "qwertyui", "qwerty123", "11111111",
                    "00000000", "iloveyou", "abc12345", "admin123", "12341234", "carepath", "carepath123", "password123"}


def now_dt():
    return datetime.now(TZ)


def iso(dt):
    return dt.isoformat(timespec="seconds")


def parse_dt(s):
    return datetime.fromisoformat(s)


# ---------- 密碼 ----------
def hash_password(pw: str) -> str:
    return generate_password_hash(pw, method="scrypt")


_DUMMY = generate_password_hash("not-a-real-password", method="scrypt")


def verify_password(stored_hash, pw: str) -> bool:
    """帳號不存在或沒有密碼時也做一次假比對，降低時間差洩漏帳號是否存在。"""
    if not stored_hash:
        check_password_hash(_DUMMY, pw or "")
        return False
    return check_password_hash(stored_hash, pw or "")


def password_problem(pw):
    if not isinstance(pw, str) or len(pw) < PASSWORD_MIN: return f"密碼至少需要 {PASSWORD_MIN} 個字元"
    if len(pw) > PASSWORD_MAX: return f"密碼最多 {PASSWORD_MAX} 個字元"
    if pw.lower() in COMMON_PASSWORDS: return "此密碼太常見，請換一個"
    if len(set(pw)) == 1: return "密碼不可全部為相同字元"
    return None


def normalize_email(e):
    return (e or "").strip().lower()


def email_problem(e):
    if not e: return "請輸入電子郵件"
    if len(e) > 100 or not EMAIL_RE.match(e): return "電子郵件格式不正確"
    return None


def name_problem(n):
    n = (n or "").strip()
    if not n: return "請輸入姓名"
    if len(n) > 30: return "姓名最多 30 字"
    return None


def phone_problem(p):
    if p and not PHONE_RE.match(p): return "電話格式不正確"
    return None


# ---------- 頻率限制（單一程序、記憶體）----------
class RateLimiter:
    """滑動視窗。限制：重啟後歸零；多程序部署需改用共用儲存（見文件）。"""
    def __init__(self):
        self.hits = defaultdict(deque)

    def check(self, bucket, key, limit, window_s, now=None):
        """True＝允許並記一次；False＝已超過上限。"""
        t = now if now is not None else time.monotonic()
        q = self.hits[(bucket, key)]
        while q and q[0] <= t - window_s: q.popleft()
        if len(q) >= limit: return False
        q.append(t)
        return True

    def reset(self):
        self.hits.clear()


# ---------- Session ----------
def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def create_session(conn, member_id):
    """回傳 (raw_token, csrf_token)。資料庫只存 token 的雜湊。"""
    raw, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    t = now_dt()
    conn.execute("insert into auth_session(session_id,member_id,csrf_token,created_at,expires_at,last_seen_at) values(?,?,?,?,?,?)",
                 (sha256(raw), member_id, csrf, iso(t), iso(t + SESSION_ABSOLUTE), iso(t)))
    return raw, csrf


def load_session(conn, raw):
    """有效則回傳 session row 並更新 last_seen；無效回傳 None。"""
    if not raw: return None
    r = conn.execute("""select s.*, m.status member_status from auth_session s join member m on m.member_id=s.member_id
                        where s.session_id=?""", (sha256(raw),)).fetchone()
    if not r or r["revoked_at"]: return None
    t = now_dt()
    if parse_dt(r["expires_at"]) <= t or parse_dt(r["last_seen_at"]) + SESSION_IDLE <= t: return None
    if r["member_status"] == "停用": return None
    conn.execute("update auth_session set last_seen_at=? where session_id=?", (iso(t), r["session_id"]))
    return r


def revoke_session(conn, raw):
    conn.execute("update auth_session set revoked_at=? where session_id=? and revoked_at is null", (iso(now_dt()), sha256(raw)))


def revoke_member_sessions(conn, member_id, except_raw=None):
    keep = sha256(except_raw) if except_raw else ""
    conn.execute("update auth_session set revoked_at=? where member_id=? and revoked_at is null and session_id!=?",
                 (iso(now_dt()), member_id, keep))


# ---------- 邀請碼 ----------
def new_invite_code():
    return "".join(secrets.choice(INVITE_ALPHABET) for _ in range(INVITE_LEN))


def format_code(c):
    return "-".join(c[i:i + 4] for i in range(0, len(c), 4))


def normalize_code(c):
    return re.sub(r"[^A-Z0-9]", "", (c or "").upper())


def hash_code(c):
    return sha256("invite:" + normalize_code(c))
