"""通知發送（目前只有「模擬發送」）與失敗重送。

真實的發送管道（Email、App 推播、簡訊）還沒決定、也還沒接，所以這裡的
SimulatedSender 不會真的送出任何訊息，只把「用哪個管道送給誰、內容是什麼」
寫進輸出檔 data/results/simulated_outbox.csv，供檢查。之後要接真實管道，
只要新增一個同樣有 send(member, message) 方法的類別即可，資料庫與其他程式
不用改。

資料庫狀態：
- 批次通知由 notify_db.py 寫入時就記為「已發送」（模擬）。
- 發送失敗的通知記為「發送失敗」，用 resend_failed() 重送，成功後改回
  「已發送」並更新 sent_at。

用法（在專案根目錄）：
    python model/send_notifications.py            # 重送所有「發送失敗」的通知（模擬）
    python model/send_notifications.py --status   # 只看各狀態筆數與各管道筆數
"""

import argparse
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from db_access import _now, connect  # noqa: E402

OUTBOX_PATH = Path("data/results/simulated_outbox.csv")


class SimulatedSender:
    """模擬發送：不連外，只記錄。fail_rate 用來測試失敗重送（正式使用為 0）。"""

    def __init__(self, outbox_path: Path = OUTBOX_PATH, fail_rate: float = 0.0, seed: int | None = None):
        self.outbox_path = Path(outbox_path)
        self.fail_rate = fail_rate
        self._rng = random.Random(seed)

    def send(self, member: dict, message: str) -> tuple[bool, str | None]:
        """回傳 (是否成功, 失敗原因)。"""
        if self._rng.random() < self.fail_rate:
            return False, "模擬發送失敗"
        self._log(member, message)
        return True, None

    def _log(self, member: dict, message: str) -> None:
        self.outbox_path.parent.mkdir(parents=True, exist_ok=True)
        new_file = not self.outbox_path.exists()
        with self.outbox_path.open("a", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            if new_file:
                writer.writerow(["sent_at", "member_id", "channel", "message"])
            writer.writerow([_now(), member["member_id"], member["notify_channel"], message])


def resend_failed(sender=None, path: Path | None = None) -> dict:
    """重送所有「發送失敗」且有通知文字的通知。回傳 {"重送成功": n, "仍失敗": n}。"""
    sender = sender or SimulatedSender()
    conn = connect(path)
    result = {"重送成功": 0, "仍失敗": 0}
    try:
        rows = conn.execute(
            "SELECT n.notification_id, n.message, m.member_id, m.notify_channel "
            "FROM notifications n JOIN member m ON m.member_id = n.member_id "
            "WHERE n.status = '發送失敗' AND n.message IS NOT NULL").fetchall()
        for r in rows:
            ok, _ = sender.send({"member_id": r["member_id"], "notify_channel": r["notify_channel"]}, r["message"])
            if ok:
                with conn:
                    conn.execute("UPDATE notifications SET status='已發送', sent_at=? WHERE notification_id=?",
                                 (_now(), r["notification_id"]))
                result["重送成功"] += 1
            else:
                result["仍失敗"] += 1
    finally:
        conn.close()
    return result


def status_summary(path: Path | None = None) -> dict:
    conn = connect(path)
    try:
        by_status = {r[0]: r[1] for r in conn.execute("SELECT status, COUNT(*) FROM notifications GROUP BY status")}
        by_channel = {r[0]: r[1] for r in conn.execute(
            "SELECT m.notify_channel, COUNT(*) FROM notifications n JOIN member m ON m.member_id=n.member_id "
            "WHERE n.status='已發送' GROUP BY m.notify_channel")}
    finally:
        conn.close()
    return {"各狀態": by_status, "已發送_各管道": by_channel}


def main() -> None:
    parser = argparse.ArgumentParser(description="通知發送（模擬）與失敗重送")
    parser.add_argument("--status", action="store_true", help="只看各狀態與各管道筆數")
    args = parser.parse_args()
    print(status_summary() if args.status else resend_failed())


if __name__ == "__main__":
    main()
