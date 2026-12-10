"""家屬回饋寫入與查詢（family_feedback）。

家屬對某則通知（或某一天）回報「準確／誤報／漏報」。這支只提供寫入與統計的
函式，介面（App／網頁）還沒做；真實回饋要等有介面後才會有，所以資料庫裡
目前沒有任何回饋資料，這支不會自己產生假回饋。

函式：
    add_feedback(...)       新增一筆回饋
    feedback_summary(...)   各判定的筆數與誤報率，之後可作為調整門檻的依據
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from db_access import _elder_uuid, _now, _uuid7, connect  # noqa: E402

VERDICTS = ("準確", "誤報", "漏報")


def add_feedback(elder_id: str, date: str, member_id: str, verdict: str,
                 notification_id: str | None = None, reason_category: str | None = None,
                 comment: str | None = None, path: Path | None = None) -> str:
    """新增一筆家屬回饋，回傳 feedback_id。

    elder_id 為顯示代碼（E001…）；member_id 為資料庫的家屬編號。
    漏報（系統沒通知、家屬覺得有事）沒有對應通知，notification_id 可留空。
    給了 notification_id 時，會檢查該通知確實屬於這位長者、這位家屬與這一天。
    """
    if verdict not in VERDICTS:
        raise ValueError(f"verdict 必須是 {VERDICTS} 其中之一，收到 {verdict!r}")

    conn = connect(path)
    try:
        elder_uuid = _elder_uuid(conn, elder_id)
        if notification_id is not None:
            row = conn.execute(
                "SELECT elder_id, member_id, date FROM notifications WHERE notification_id=?",
                (notification_id,)).fetchone()
            if row is None:
                raise ValueError(f"查無通知 {notification_id}")
            if (row["elder_id"], row["member_id"], row["date"]) != (elder_uuid, member_id, date):
                raise ValueError("通知與長者、家屬、日期不一致")

        feedback_id = _uuid7()
        with conn:
            conn.execute(
                "INSERT INTO family_feedback (feedback_id, elder_id, notification_id, date, member_id, "
                "verdict, reason_category, comment, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (feedback_id, elder_uuid, notification_id, date, member_id, verdict,
                 reason_category, comment, _now()))
        return feedback_id
    finally:
        conn.close()


def feedback_summary(path: Path | None = None) -> dict:
    """各判定的筆數；有回饋時另算誤報率＝誤報／(準確＋誤報)。"""
    conn = connect(path)
    try:
        counts = {v: 0 for v in VERDICTS}
        for row in conn.execute("SELECT verdict, COUNT(*) n FROM family_feedback GROUP BY verdict"):
            counts[row["verdict"]] = row["n"]
    finally:
        conn.close()
    judged = counts["準確"] + counts["誤報"]
    counts["誤報率"] = round(counts["誤報"] / judged, 4) if judged else None
    return counts


if __name__ == "__main__":
    print(feedback_summary())
