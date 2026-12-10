"""為既有模擬家屬補上測試 Email 與密碼雜湊（沿用原 member_id 與照護關聯，不新增也不刪除家屬）。
密碼不寫在程式裡：由環境變數 CAREPATH_DEMO_PASSWORD 提供（至少 8 字元）。

用法（PowerShell）：
    $env:CAREPATH_DEMO_PASSWORD = "你自己決定的密碼"
    python seed_demo_accounts.py [資料庫路徑]      # 預設 data/cares_web.db（展示用副本）
重複執行安全：已有 Email／密碼的帳號不會被覆蓋；加 --reset 才會重設密碼。
僅限展示用資料庫副本（檔名含 cares_web）；要對其他資料庫執行需加 --force。
"""
import os, sqlite3, sys
from datetime import datetime
from pathlib import Path
import accounts as A

DEMO_EMAILS = {   # 模擬家屬姓名 → 測試 Email（.example 為保留網域，不會寄到真實信箱）
    "王小華": "wang.xiaohua@carepath.example", "王小明": "wang.xiaoming@carepath.example", "林雅婷": "lin.yating@carepath.example",
    "黃志豪": "huang.zhihao@carepath.example", "張美玲": "zhang.meiling@carepath.example", "吳家豪": "wu.jiahao@carepath.example",
}


def seed(db_path, password, reset=False):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    done = []
    try:
        for m in conn.execute("select member_id,name,email,password_hash from member").fetchall():
            email = DEMO_EMAILS.get(m["name"])
            if not email: continue
            if m["password_hash"] and not reset: continue
            conn.execute("update member set email=coalesce(email,?), password_hash=?, updated_at=? where member_id=?",
                         (email, A.hash_password(password), datetime.now().isoformat(timespec="seconds"), m["member_id"]))
            done.append((m["name"], m["email"] or email))
        conn.commit()
    finally:
        conn.close()
    return done


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = args[0] if args else str(Path(__file__).parent / "data" / "cares_web.db")
    if "cares_web" not in path and "--force" not in sys.argv: sys.exit("拒絕：這不是展示用副本（檔名需含 cares_web）。確定要執行請加 --force。")
    pw = os.environ.get("CAREPATH_DEMO_PASSWORD", "")
    if (p := A.password_problem(pw)): sys.exit(f"請先設定環境變數 CAREPATH_DEMO_PASSWORD：{p}")
    r = seed(path, pw, reset="--reset" in sys.argv)
    print(f"已設定 {len(r)} 個測試帳號（密碼為你設定的環境變數值，不會顯示）：")
    for n, e in r: print(f"  {n}  {e}")
