"""註冊開關測試（CAREPATH_REGISTRATION / CAREPATH_REGISTRATION_ALLOW）。
自行建立臨時空資料庫（schema.sql＋migrations），不需要 data/cares_web.db、不動正式資料。  python test_registration.py"""
import io, os, shutil, sys, tempfile
from contextlib import redirect_stdout
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).parent
DBD = HERE.parent.parent / "database_design"
sys.path.insert(0, str(DBD)); sys.path.insert(0, str(DBD / "migrations"))
from create_database import create
from apply_migration import apply as migrate
from app import create_app

tmpdir = Path(tempfile.mkdtemp())
db = tmpdir / "cares_registration_test.db"
with redirect_stdout(io.StringIO()):
    create(db)
assert migrate(str(db))["integrity"] == "ok"

ok = 0
def chk(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name); ok += bool(cond)
    if not cond: sys.exit(1)

PW = "Abcd-1234-xyz"
def reg(email): return {"name": "測試家屬", "email": email, "password": PW, "confirm_password": PW, "agree_terms": True}
def client(ip="203.0.113.10", **kw):
    a = create_app(db, mode="production", data_mode="real", geocoder=lambda q: [], **kw)
    c = a.test_client(); c.environ_base["REMOTE_ADDR"] = ip
    return c
CLOSED = "目前暫停開放註冊，如需帳號請聯絡管理員"

try:
    os.environ.pop("CAREPATH_REGISTRATION", None); os.environ.pop("CAREPATH_REGISTRATION_ALLOW", None)

    # ---- 預設：開放 ----
    c = client()
    chk("預設 registration_enabled=true", c.get("/api/auth/config").json["registration_enabled"] is True)
    chk("預設可以註冊 201", c.post("/api/auth/register", json=reg("open@carepath.example")).status_code == 201)

    # ---- 關閉 ----
    c = client(registration="closed")
    chk("關閉時 registration_enabled=false", c.get("/api/auth/config").json["registration_enabled"] is False)
    r = c.post("/api/auth/register", json=reg("closed@carepath.example"))
    chk("關閉時註冊回 403", r.status_code == 403)
    chk("關閉時回傳前端可顯示的錯誤訊息", r.json.get("error") == CLOSED)
    chk("關閉時已有帳號仍可登入", c.post("/api/auth/login", json={"email": "open@carepath.example", "password": PW}).status_code == 200)
    chk("關閉時非 JSON 請求仍回 415",
        c.post("/api/auth/register", data="x", content_type="text/plain").status_code == 415)
    chk("大小寫與空白不影響（' Closed '）", client(registration=" Closed ").get("/api/auth/config").json["registration_enabled"] is False)

    # ---- 關閉＋允許名單 ----
    allow = ["198.51.100.7", " 198.51.100.8 "]
    c_ok = client(ip="198.51.100.7", registration="closed", registration_allow=allow)
    c_no = client(ip="203.0.113.10", registration="closed", registration_allow=allow)
    chk("允許名單內的 IP 看到 registration_enabled=true", c_ok.get("/api/auth/config").json["registration_enabled"] is True)
    chk("允許名單內的 IP 可以註冊 201", c_ok.post("/api/auth/register", json=reg("allowed@carepath.example")).status_code == 201)
    chk("允許名單會去掉空白", client(ip="198.51.100.8", registration="closed", registration_allow=allow)
        .get("/api/auth/config").json["registration_enabled"] is True)
    chk("名單外的 IP 仍是 false", c_no.get("/api/auth/config").json["registration_enabled"] is False)
    chk("名單外的 IP 註冊 403", c_no.post("/api/auth/register", json=reg("denied@carepath.example")).status_code == 403)

    # ---- 環境變數 ----
    os.environ["CAREPATH_REGISTRATION"] = "closed"; os.environ["CAREPATH_REGISTRATION_ALLOW"] = "198.51.100.9"
    chk("環境變數 CAREPATH_REGISTRATION=closed 生效", client().get("/api/auth/config").json["registration_enabled"] is False)
    chk("環境變數 CAREPATH_REGISTRATION_ALLOW 生效", client(ip="198.51.100.9").get("/api/auth/config").json["registration_enabled"] is True)
    os.environ["CAREPATH_REGISTRATION"] = "open"
    chk("CAREPATH_REGISTRATION=open 為開放", client().get("/api/auth/config").json["registration_enabled"] is True)
    chk("參數優先於環境變數", client(registration="closed").get("/api/auth/config").json["registration_enabled"] is False)
finally:
    os.environ.pop("CAREPATH_REGISTRATION", None); os.environ.pop("CAREPATH_REGISTRATION_ALLOW", None)
    shutil.rmtree(tmpdir, ignore_errors=True)

print(f"\n全部通過：{ok} 項")
