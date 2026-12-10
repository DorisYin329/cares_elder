"""每週照護摘要（規則式）。只彙整系統已完成的每日分析結果，不重新判定風險。
用法：python web/backend/weekly_summary.py <db路徑> [--backup] [--dry-run]
每週以星期一～日為一週；最新一週若未滿，標示為「截至 X 日」，下次重跑會更新。
"""
import shutil, sqlite3, sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

MODEL = "rule-weekly-v1"
ORDER = ["高風險", "中風險", "低風險"]


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def week_stats(rows):
    """rows：該週每日 dict（date, risk_level, scenario, dist, outdoor）"""
    return {"n": len(rows), "dist": _avg([r["dist"] for r in rows]), "out": _avg([r["outdoor"] for r in rows]),
            "risk": Counter(r["risk_level"] for r in rows), "sc": Counter(r["scenario"] for r in rows if r["scenario"]),
            "sent": 0}


def _trend(cur, prev):
    """和上週比：只講「多／少／差不多」，不顯示百分比。"""
    if cur is None or prev is None or prev == 0: return ""
    r = (cur - prev) / prev
    return "，和上週差不多" if abs(r) < 0.15 else ("，比上週多" if r > 0 else "，比上週少")


def _hm(m):
    m = round(m)
    return f"{m} 分鐘" if m < 60 else f"{m // 60} 小時" + (f" {m % 60} 分" if m % 60 else "")


def build_text(cur, prev, partial, last_day, sent):
    """2026-12-04 改為口語短句（約 2～3 句）：只留異常天數、主要情況、移動與外出的大概趨勢。"""
    n = cur["n"]
    head = f"這週（到{last_day[5:].replace('-', '/')}）有 {n} 天的紀錄。" if partial else f"這週有 {n} 天的紀錄。"
    ab = sum(cur["risk"].get(k, 0) for k in ORDER)
    if ab == 0:
        risk = "活動都在平常範圍內，沒有需要特別留意的。"
    else:
        risk = f"其中 {ab} 天有異常"
        if cur["sc"]:
            risk += f"，主要是{'、'.join(k for k, _ in cur['sc'].most_common(2))}"
        risk += "。"
    act = ""
    if cur["dist"] is not None and cur["out"] is not None:
        act = f"平均每天移動約 {cur['dist']:.1f} 公里{_trend(cur['dist'], prev and prev['dist'])}，外出約 {_hm(cur['out'])}{_trend(cur['out'], prev and prev['out'])}。"
    note = f"共通知了 {sent} 次。" if sent else ""
    tail = "想看哪天的詳情，可到「每日摘要」。" if ab else ""
    return "".join([head, risk, act, note, tail])


def generate(db_path, backup=False, dry_run=False):
    p = Path(db_path)
    bak = None
    if backup and not dry_run:
        bak = p.with_name(f"{p.stem}_backup_before_weekly_{datetime.now():%Y%m%d_%H%M%S}.db")
        shutil.copy(p, bak)
    c = sqlite3.connect(p); c.row_factory = sqlite3.Row
    out = {"written": 0, "elders": 0, "backup": str(bak) if bak else None, "samples": []}
    now = datetime.now().isoformat(timespec="seconds")
    for e in c.execute("select elder_id from elders").fetchall():
        eid = e["elder_id"]
        rs = c.execute("""select r.date,r.risk_level,r.predicted_scenario sc,f.total_distance_km dist,f.outdoor_duration_minutes outdoor
            from daily_results r left join daily_features f on f.elder_id=r.elder_id and f.date=r.date where r.elder_id=? order by r.date""", (eid,)).fetchall()
        if not rs: continue
        out["elders"] += 1
        weeks = {}
        for r in rs:
            d = date.fromisoformat(r["date"]); ws = (d - timedelta(days=d.weekday())).isoformat()
            weeks.setdefault(ws, []).append({"date": r["date"], "risk_level": r["risk_level"], "scenario": r["sc"], "dist": r["dist"], "outdoor": r["outdoor"]})
        prev = None
        for ws in sorted(weeks):
            rows = weeks[ws]; last = max(x["date"] for x in rows)
            we = (date.fromisoformat(ws) + timedelta(days=6)).isoformat()
            cur = week_stats(rows)
            sent = c.execute("select count(distinct date||'|'||coalesce(trigger_point_id,'')||'|'||risk_level) from notifications where elder_id=? and status='已發送' and date between ? and ?", (eid, ws, we)).fetchone()[0]
            text = build_text(cur, prev, last < we, last, sent)
            prev = cur
            if dry_run:
                if len(out["samples"]) < 3: out["samples"].append((ws, text))
                continue
            c.execute("""insert into weekly_summaries(elder_id,week_start,week_end,last_data_date,days_analyzed,summary_text,llm_model,generated_at)
                values(?,?,?,?,?,?,?,?) on conflict(elder_id,week_start) do update set week_end=excluded.week_end,last_data_date=excluded.last_data_date,
                days_analyzed=excluded.days_analyzed,summary_text=excluded.summary_text,llm_model=excluded.llm_model,generated_at=excluded.generated_at
                where weekly_summaries.llm_model=?""", (eid, ws, we, last, cur["n"], text, MODEL, now, MODEL))
            out["written"] += 1
            if len(out["samples"]) < 3: out["samples"].append((ws, text))
    c.commit(); c.close()
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    r = generate(sys.argv[1], backup="--backup" in sys.argv, dry_run="--dry-run" in sys.argv)
    for ws, t in r.pop("samples"): print(ws, t)
    print(r)
