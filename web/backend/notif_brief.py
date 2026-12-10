"""首頁「最近通知」用的一句話重點（家屬看得懂的白話，不需點進去就知道大概發生什麼事）。

原則
- 只轉換原始通知（或同一天分析結果／即時警示紀錄）裡「已經寫出來」的異常原因，不推測、不新增原因、不改風險等級。
- 每筆擷取最主要的 1～2 項；不含數值與模型術語。規則轉換，不呼叫 LLM。
- 同時支援兩種通知內文：舊格式（偵測到異常（高風險）— 原因；原因…）與 2026-12-04 之後的白話格式（高風險。短句；短句（平常約…，今天…）。…）。
- 原文空白時，依序改用同日 daily_results.reason、realtime_alerts.reason；都沒有才回 None（前端只顯示中性提示）。
- 認不得的原因不轉換成白話，只取原文第一段（避免亂猜）。
"""
import re
import sys
from pathlib import Path

_MODEL = str(Path(__file__).resolve().parents[2] / "model")
if _MODEL not in sys.path:
    sys.path.append(_MODEL)          # 放最後，避免蓋掉後端自己的模組
import notify_phrases as P  # noqa: E402

MAX_LEN = 30
_ELLIPSIS = "…"
_LEVELS = "低風險|中風險|高風險"

# 批次通知；可能有「（接續10:20的即時通知：…）」前綴（舊：…——以下是當天完整資料分析後的結果）／新：（接續10:20的即時通知：短句））
_BATCH = re.compile(r"^(?:（接續(?P<t>\d{1,2}:\d{2})的即時通知：(?:.*?——以下是當天完整資料分析後的結果|[^（）]*)）)?"
                    r"\S+\s+\d{4}-\d{2}-\d{2}：(?P<body>.*)$", re.S)
_STREAK = re.compile(r"已連續(\d+)天出現異常")


def _cut(s: str, n: int = MAX_LEN) -> str:
    s = s.strip()
    return s if len(s) <= n else s[: n - 1] + _ELLIPSIS


def _strip_paren(s: str) -> str:
    """去掉全形括號補充說明（數值、降級說明、改期說明等）。"""
    depth, out = 0, []
    for ch in s:
        if ch == "（":
            depth += 1
        if depth == 0:
            out.append(ch)
        if ch == "）" and depth:
            depth -= 1
    return "".join(out).strip()


def _compose(phrases: list[str], extras: list[str]) -> str:
    """第 1 項主要原因；有「連續異常／與家屬登記不符」就補一項，否則取第 2 項主要原因。"""
    pick = phrases[:1] + (extras[:1] or phrases[1:2])
    out = "，".join(pick)
    return out if len(out) <= MAX_LEN else _cut(pick[0])


def _extras(body: str, streak_src: str) -> list[str]:
    ex = []
    s = _STREAK.search(streak_src)
    if s:
        ex.append(f"連續{s.group(1)}天出現異常活動")
    if "登記" in body and "對不太起來" in body:
        ex.append("外出行程與家屬登記內容不符")
    return ex


def _batch_text(body: str) -> str | None:
    # 新格式：「高風險。短句；短句（平常約…，今天…）。已連續3天出現異常。」
    if re.match(rf"^({_LEVELS}|正常)。", body):
        sents = [x for x in body.split("。") if x.strip()]
        main = sents[1] if len(sents) > 1 else ""
        if main.startswith("整體活動和平常不同"):
            return "整體活動和平常不同，建議留意"
        phrases = [p for p in (x.strip() for x in _strip_paren(main).split("；")) if p and not p.startswith("另有")]
        ex = _extras(body, "。".join(sents[2:]))
        return _compose(phrases, ex) if phrases else ("，".join(ex[:2]) if ex else None)

    # 舊格式
    if "整體行為模式與平常不同" in body:
        return "整體行為模式與平常不同" + ("，建議留意" if "建議留意" in body else "")
    if "—" not in body:
        return None
    reasons = _strip_paren(body.split("—", 1)[1])
    phrases, unknown = [], []
    for seg in (x.strip() for x in reasons.split("；") if x.strip()):
        if _STREAK.search(seg):
            continue
        p = P.reason_phrase(seg)
        if p:
            if p not in phrases:
                phrases.append(p)
        else:
            unknown.append(seg.split("：", 1)[0])
    ex = _extras(body, reasons)
    if not phrases:
        if unknown:
            phrases = unknown[:1]
        elif ex:
            return "，".join(ex[:2])[:MAX_LEN]
        else:
            return None
    return _compose(phrases, ex)


def summarize(message, source=None, correction_of=None, fallback_reason=None) -> dict:
    """回傳 {"kind": batch|realtime|followup|correction, "brief": str|None}。
    fallback_reason：message 空白時可用的原始原因（同日 daily_results.reason 或 realtime_alerts.reason）。"""
    kind = "realtime" if source == "即時" else "correction" if correction_of else "batch"
    text = (message or "").strip()

    if not text:
        fr = (fallback_reason or "").strip()
        if not fr:
            return {"kind": kind, "brief": None}
        b = (P.realtime_phrase(fr) if kind == "realtime" else None) or _batch_text("— " + fr)
        return {"kind": kind, "brief": _cut(b) if b else _cut(re.split(r"[；：（]", fr)[0])}

    # 更正通知：先前即時警示，整天分析後的結論（舊：（後續更新：…曾即時通知您…）／新：（更正：…））
    if correction_of or text.startswith("（後續更新") or text.startswith("（更正："):
        r = re.search(r"風險(?:等級)?為(.+?)[，,）]", text)
        if "曾即時通知您" in text:
            what = P.realtime_phrase(text.split("曾即時通知您", 1)[1].split("，但當天", 1)[0])
        else:
            q = re.search(r"「(.+?)」", text)
            what = P.realtime_phrase(q.group(1)) if q else None
        head = f"稍早「{what}」已更正" if what else "稍早的即時警示已更正"
        tail = f"：整體分析為{r.group(1)}" if r else ""
        tail += "，虛驚一場" if "虛驚一場" in text else ""
        out = head + tail
        if len(out) > MAX_LEN:
            out = "稍早的即時警示已更正" + tail
        return {"kind": "correction", "brief": _cut(out)}

    # 即時警示
    if text.startswith("即時通知"):
        body = text.split("：", 1)[1].strip() if "：" in text else ""
        body = re.sub(r"^\d{1,2}:\d{2}\s*", "", body)
        b = P.realtime_phrase(body)
        return {"kind": "realtime", "brief": b or (_cut(re.split(r"[（；]", body.replace("⚠️", "").strip())[0]) if body else None)}

    # 批次（含接續即時警示）
    m = _BATCH.match(text)
    if m:
        r = _batch_text(m.group("body"))
        if r:
            return {"kind": "followup" if m.group("t") else "batch", "brief": _cut(r)}

    # 認不得的格式：取原文第一段，不猜測
    first = re.split(r"[；（]", text.split("：", 1)[-1] if "：" in text[:30] else text)[0].strip()
    return {"kind": kind, "brief": _cut(first) if first else None}
