"""通知流程四種情境測試：無登記／登記一致／登記不一致／已推播後補登記（補發更正）。

在 cares.db 的暫時副本上執行（不會改動正式資料庫），用 data/results/training_results_v2.csv
的每日判斷結果重新產生通知，再逐項檢查。測試用的日期是模擬資料裡剛好符合各情境的那幾天：

1. 無登記：E001 2026-10-11（高風險、沒有登記也沒有即時警示）
2. 登記一致：E001 2026-10-03（登記改期且內容一致，完全抑制）
3. 登記不一致：E001 2026-10-26（登記內容與實際行為對不上，保守起見仍通知）
4. 補登記／補發更正：E001 2026-10-10（已即時推播，晚上整體分析為正常，補發更正）

用法（在專案根目錄）：
    python model/test_notification_scenarios.py
全部通過會回傳 0，有任何一項失敗會回傳 1。
"""
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from db_access import DB_PATH, connect  # noqa: E402
from notify_db import write_batch_notifications  # noqa: E402

RESULTS = Path("data/results/training_results_v2.csv")
checks: list[tuple[str, str, bool, str]] = []


def check(scenario: str, item: str, ok: bool, detail: str = "") -> None:
    checks.append((scenario, item, bool(ok), detail))


def rows(conn, code: str, date: str, source: str | None = None):
    sql = ("SELECT n.*, m.name AS member_name, f.notify_level FROM notifications n "
           "JOIN elders e ON e.elder_id = n.elder_id JOIN member m ON m.member_id = n.member_id "
           "JOIN family f ON f.elder_id = n.elder_id AND f.member_id = n.member_id "
           "WHERE e.display_code = ? AND n.date = ?")
    args = [code, date]
    if source:
        sql += " AND n.source = ?"
        args.append(source)
    return conn.execute(sql + " ORDER BY m.name", args).fetchall()


def expected_status(notify_level: str, risk: str) -> str:
    return "已發送" if (notify_level == "全部" or risk == "高風險") else "已抑制"


def main() -> int:
    tmp_dir = Path(tempfile.mkdtemp())
    tmp_db = tmp_dir / "cares_test.db"
    shutil.copy2(DB_PATH, tmp_db)
    try:
        write_batch_notifications(pd.read_csv(RESULTS), path=tmp_db, replace=True)
        conn = connect(tmp_db)

        # 1. 無登記
        s = "1 無登記"
        r = rows(conn, "E001", "2026-10-11", "批次")
        n_family = conn.execute("SELECT count(*) FROM family f JOIN member m ON m.member_id=f.member_id "
                                "JOIN elders e ON e.elder_id=f.elder_id WHERE e.display_code='E001' AND m.status='使用中'").fetchone()[0]
        check(s, "每位使用中家屬各一列", len(r) == n_family, f"{len(r)} 列／{n_family} 位家屬")
        check(s, "狀態依通知偏好", all(x["status"] == expected_status(x["notify_level"], x["risk_level"]) for x in r))
        check(s, "已發送都有通知文字與發送時間", all(x["message"] and x["sent_at"] for x in r if x["status"] == "已發送"))
        check(s, "沒有連到改期登記", all(x["reschedule_id"] is None for x in r))

        # 2. 登記一致
        s = "2 登記一致"
        r = rows(conn, "E001", "2026-10-03", "批次")
        reg = conn.execute("SELECT r.reschedule_id, r.member_id FROM reschedule_registrations r JOIN elders e ON e.elder_id=r.elder_id "
                           "WHERE e.display_code='E001' AND r.date='2026-10-03'").fetchone()
        registrant = [x for x in r if x["member_id"] == reg["member_id"]]
        others = [x for x in r if x["member_id"] != reg["member_id"]]
        check(s, "登記者已抑制且不發訊息", len(registrant) == 1 and registrant[0]["status"] == "已抑制" and registrant[0]["message"] is None)
        check(s, "其他家屬照常依偏好通知", all(x["status"] == expected_status(x["notify_level"], x["risk_level"]) for x in others))
        check(s, "其他家屬的通知加註登記者", all("已登記今天為改期" in (x["message"] or "") for x in others if x["status"] == "已發送"))
        check(s, "有連到改期登記", all(x["reschedule_id"] == reg["reschedule_id"] for x in r))

        # 3. 登記不一致
        s = "3 登記不一致"
        r = rows(conn, "E001", "2026-10-26", "批次")
        check(s, "沒有被完全抑制（每位家屬仍有紀錄）", len(r) >= 1 and all(x["risk_level"] != "正常" for x in r))
        check(s, "狀態依通知偏好", all(x["status"] == expected_status(x["notify_level"], x["risk_level"]) for x in r))
        check(s, "通知文字說明登記內容對不上", all("對不太起來" in (x["message"] or "") for x in r if x["status"] == "已發送"))

        # 4. 補登記（已即時推播，之後補發更正）
        s = "4 補發更正"
        realtime = rows(conn, "E001", "2026-10-10", "即時")
        batch = rows(conn, "E001", "2026-10-10", "批次")
        check(s, "即時通知每位家屬各一則且已發送", len(realtime) >= 1 and all(x["status"] == "已發送" and x["message"] for x in realtime))
        orig_ids = {x["notification_id"] for x in realtime}
        check(s, "更正通知逐一指向原即時通知", bool(orig_ids) and {x["correction_of"] for x in batch} == orig_ids and len(batch) == len(realtime))
        check(s, "更正通知風險為正常、內容說明虛驚一場", all(x["risk_level"] == "正常" and "虛驚一場" in (x["message"] or "") for x in batch))

        # 全體
        s = "全體"
        dup = conn.execute("SELECT count(*) FROM (SELECT 1 FROM notifications WHERE correction_of IS NULL "
                           "GROUP BY elder_id, member_id, date, source HAVING count(*) > 1)").fetchone()[0]
        check(s, "同一長者、家屬、日期、來源沒有重複通知", dup == 0, f"重複 {dup} 組")
        check(s, "外鍵檢查", conn.execute("PRAGMA foreign_key_check").fetchall() == [])
        conn.close()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    width = max(len(c[0]) for c in checks)
    for scenario, item, ok, detail in checks:
        print(f"{'通過' if ok else '失敗'}  {scenario:<{width}}  {item}{('（' + detail + '）') if detail else ''}")
    failed = [c for c in checks if not c[2]]
    print(f"\n共 {len(checks)} 項，通過 {len(checks) - len(failed)} 項，失敗 {len(failed)} 項")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
