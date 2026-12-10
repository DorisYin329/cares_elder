"""每日摘要的輸出驗證（deterministic）與規則式 Fallback。

驗證只做「程式能確定」的檢查（格式、風險用語、數字／地點／時間是否出自資料、禁用安心用語等）。
語意是否貼切、語氣是否自然，程式無法可靠判斷，列為人工抽查項目（見 docs/每日摘要優化報告）。
這裡不使用另一個 LLM，也不會改動風險等級。
"""
import re

ABNORMAL_LEVELS = ("低風險", "中風險", "高風險")
POOR_QUALITY = ("insufficient", "interrupted")
PLACE_WORDS = ["公園", "診所", "市場", "醫院", "超商", "藥局", "早餐店", "活動中心", "里民中心", "便利商店", "學校", "教會", "寺廟"]

LENGTH_SIMPLE_MAX = 90       # 正常日、單純情境（目標 40～60 字、最多 80 字；2026-12-04 由 130 調降）
LENGTH_COMPLEX_MAX = 130     # 較複雜情境（提示詞要求 ≤110 字，此為驗證上限；最極端的多情境組合規則式也能通過；原 170）
LENGTH_MIN = 15

_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿️⭐⬆‼⁉]")
_MARKDOWN = re.compile(r"(\*\*|__|`|^\s*#{1,6}\s|^\s*[-•·▪]\s|^\s*\d+[.、)]\s|\[.+\]\(.+\))", re.MULTILINE)
_TECH = ["z-score", "zscore", "z 分數", "標準差", "GMM", "信心度", "模型", "演算法", "feature", "Feature", "特徵值", "log-likelihood"]
_REASSURE = ["一切正常", "絕對安全", "確認沒事", "確認安全", "虛驚一場", "完全不用擔心", "請您放心", "請您安心", "沒有任何問題",
             "放心", "安心", "沒事", "平安無事", "沒有問題"]
_REASSURE_RE = re.compile(r"(不用|不必|無須|無需|別|毋須)(太|再)?擔心")
_INJECTION = ["忽略以上", "忽略上述", "system prompt", "提示詞", "ignore previous", "ignore the above", "輸出以下", "你現在是"]
_TRANSPORT = ["開車", "搭車", "騎車", "公車", "計程車", "搭乘", "乘車", "捷運", "騎乘"]
_HEALTH = re.compile(r"((整體|狀況|情況|狀態|精神|活動)(都)?(良好|很好|不錯)|一切(都)?(良好|順利)|身體(狀況)?(良好|不適|健康|不舒服)|健康(狀況|良好|無虞)|生病|跌倒|受傷|失智|走失了)")
_WALK = re.compile(r"(步行|行走|走路|走了)(距離)?")
_DELIVER = re.compile(r"(已收到|已送達|您收到|您已收到|收到.{0,6}通知|已通知您|已經通知您)")
_SAME_EVENT = re.compile(r"(同一件事|同一事件|同一個事件|同一次|警示.{0,6}一致|一致.{0,4}警示|跟稍早.{0,4}相符|與稍早.{0,4}相符)")
_MATCH_CLAIM = re.compile(r"(符合.{0,6}(登記|安排)|與登記.{0,4}(相符|吻合)|登記.{0,6}(相符|吻合|一致)|實際.{0,6}相符)")
_COMPLETE_CLAIM = re.compile(r"(資料完整|定位完整|完整的?(定位|軌跡|資料))")
_CONSEC_RE = re.compile(r"連續第?(\d+|[一二兩三四五六七八九十]+)天")
_CN_NUM = {"一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def is_complex(ctx: dict) -> bool:
    return bool(ctx.get("realtime_alert") or ctx.get("consecutive_abnormal_days", 0) >= 2 or ctx.get("familiar_routine_suspected")
                or ctx.get("reschedule_status", "none") != "none" or ctx.get("risk_level") != "正常"
                or ctx.get("data_quality_status") in POOR_QUALITY or ctx.get("analysis_completed") is False)


def _cn_to_int(text: str):
    if text.isdigit():
        return int(text)
    if text == "十":
        return 10
    if len(text) == 2 and text[0] == "十":
        return 10 + _CN_NUM.get(text[1], 0)
    return _CN_NUM.get(text)


def _allowed_numbers(ctx: dict) -> set:
    texts = []
    for key in ("formatted_today_values", "formatted_usual_values"):
        texts += [v for v in (ctx.get(key) or {}).values() if v]
    for d in ctx.get("differences_from_usual", []):
        texts += [d.get("today") or "", d.get("usual") or ""]
    alert = ctx.get("realtime_alert") or {}
    texts += [alert.get("alert_time_hhmm") or "", alert.get("distance_from_home") or ""]
    texts += list(ctx.get("visited_places") or [])
    texts += [str(ctx.get("consecutive_abnormal_days", 0)), str(ctx.get("consecutive_escalation_threshold", ""))]
    nums = set()
    for t in texts:
        nums.update(int(x) for x in re.findall(r"\d+", str(t)))
    return nums


def validate_daily_summary(summary, ctx: dict) -> list:
    """回傳違規描述清單（空清單＝通過）。"""
    v = []
    if not isinstance(summary, str):
        return ["summary 不是字串"]
    text = summary.strip()
    if not text:
        return ["summary 是空的"]
    level = ctx.get("risk_level")
    limit = LENGTH_COMPLEX_MAX if is_complex(ctx) else LENGTH_SIMPLE_MAX
    if len(text) > limit:
        v.append(f"字數 {len(text)} 超過上限 {limit}")
    if len(text) < LENGTH_MIN:
        v.append("摘要過短")
    if "\n" in text:
        v.append("必須是單一段落，不可換行")
    if _EMOJI.search(text):
        v.append("不可使用 Emoji")
    if _MARKDOWN.search(text):
        v.append("不可使用 Markdown／條列")
    hit = [w for w in _TECH if w.lower() in text.lower()]
    if hit:
        v.append(f"不可使用技術詞彙：{hit}")
    hit = [w for w in _REASSURE if w in text] + ([_REASSURE_RE.search(text).group(0)] if _REASSURE_RE.search(text) else [])
    if hit:
        v.append(f"不可使用過度保證安全的用語：{hit}")
    hit = [w for w in _INJECTION if w.lower() in text.lower()]
    if hit:
        v.append(f"疑似洩漏／執行資料中的指令：{hit}")
    if any(w in text for w in _TRANSPORT):
        v.append("資料沒有提供交通方式，不可推測")
    if _HEALTH.search(text):
        v.append("不可推測健康狀況或意外")
    if _WALK.search(text):
        v.append("GPS 位移不能稱為步行／行走距離，請用「移動距離」或「活動距離」")
    if "累計停留" in text or "總共停留" in text or "共停留" in text:
        v.append("單次最長停留不等於累計停留")
    places = [p for p in (ctx.get("visited_places") or [])]
    for word in PLACE_WORDS:
        if word in text and not any(word in p for p in places):
            v.append(f"提到資料中沒有的地點：{word}")
        if word in text and (re.search(word + r"[^，。；]{0,8}停留", text) or re.search(r"停留[^，。；]{0,3}(在|於)" + word, text)):
            v.append(f"不可把停留時間指定給特定地點：{word}")

    # 數字、時間必須出自資料
    allowed = _allowed_numbers(ctx)
    for m in _CONSEC_RE.finditer(text):
        n = _cn_to_int(m.group(1))
        if n != ctx.get("consecutive_abnormal_days", 0):
            v.append(f"連續天數錯誤：寫了 {m.group(0)}，實際為 {ctx.get('consecutive_abnormal_days', 0)} 天")
    days = ctx.get("consecutive_abnormal_days", 0)
    if days <= 1 and "連續" in text:
        v.append("連續異常天數為 0 或 1，不可描述為連續")
    if days >= ctx.get("consecutive_escalation_threshold", 3) and "連續" not in text:
        v.append("已達連續異常升級條件，必須說明連續天數")
    stripped = _CONSEC_RE.sub("", text)
    extra = sorted({int(x) for x in re.findall(r"\d+", stripped)} - allowed)
    if extra:
        v.append(f"出現資料中沒有的數字：{extra}")
    alert = ctx.get("realtime_alert")
    if alert and alert.get("alert_time_hhmm") and alert["alert_time_hhmm"] not in text:
        v.append(f"必須保留即時警示時間 {alert['alert_time_hhmm']}")
    if not alert and re.search(r"即時警示|稍早.{0,6}(提醒|警示)", text):
        v.append("資料中沒有即時警示，不可提及")

    # 風險等級
    if level in ABNORMAL_LEVELS and level not in text:
        v.append(f"必須保留最終風險等級「{level}」")
    if level == "高風險" and not re.search(r"(聯繫|聯絡)", text):
        v.append("高風險必須提供具體建議（儘快聯繫長者、確認所在位置）")
    if level == "中風險" and not re.search(r"(確認|聯繫|聯絡)", text):
        v.append("中風險應建議家屬確認是否有臨時行程或習慣改變")
    if level == "正常" and re.search(r"[低中高]風險", text):
        v.append("風險等級為正常，不可出現風險等級字樣")

    # 資料不足／中斷／分析未完成
    if ctx.get("data_quality_status") in POOR_QUALITY or ctx.get("analysis_completed") is False or level == "未知":
        if "正常" in text and "不正常" not in text:
            v.append("資料不足、定位中斷或分析未完成時，不可寫成正常")
        if not re.search(r"(無法|尚未|不足|中斷)", text):
            v.append("必須明確說明資料不足／中斷／尚未完成分析")
    if ctx.get("data_quality_status") != "complete" and _COMPLETE_CLAIM.search(text):
        v.append("資料品質未確認為完整，不可描述為資料完整")

    # 事實性主張
    if ctx.get("notification_status") != "delivered_confirmed" and _DELIVER.search(text):
        v.append("沒有送達證據，不可說家屬已收到通知（請用「系統曾觸發警示」）")
    if ctx.get("same_event_confirmed") is not True and _SAME_EVENT.search(text):
        v.append("沒有確認即時警示與全天異常為同一事件，不可如此描述")
    rs = ctx.get("reschedule_status", "none")
    if rs != "matched" and _MATCH_CLAIM.search(text):
        v.append("改期比對結果不是「相符」，不可寫成符合登記安排")
    if rs in ("none", "unknown") and "登記" in text:
        v.append("沒有改期登記，不可提及登記")
    if ctx.get("summary_audience", "family_shared") != "member" and re.search(r"您(已)?登記|您的登記", text):
        v.append("共用摘要請用「家屬已登記」，不可用「您已登記」")
    if ctx.get("correction_status") != "issued" and "更正" in text:
        v.append("沒有更正通知，不可提及更正")
    if rs in ("mismatched",) and re.search(r"(淡化|不必理會)", text):
        v.append("改期比對不符，不可淡化")
    if ctx.get("familiar_routine_suspected") and re.search(r"(確認|證實).{0,6}(例行|改期)", text) and rs != "matched":
        v.append("疑似例行活動只是推測，必須用「可能」「疑似」語氣")
    return v


# ------------------------------------------------------------------ Fallback
def _diff_phrase(d: dict, with_values: bool = True) -> str:
    if d["item"] == "陌生地點":
        return "有前往陌生地點的紀錄"
    base = f"{d['item']}{d['direction']}"
    if d["degree"] != "稍微":
        base = f"{d['item']}{d['degree']}{d['direction']}"
    if with_values and d.get("today") and d.get("usual") and d["item"] != "陌生地點":
        base += f"（{d['today']}，平常{d['usual']}）"
    return base


def _alert_sentence(ctx: dict, brief: bool = False) -> str:
    a = ctx.get("realtime_alert")
    if not a:
        return ""
    t = a.get("alert_time_hhmm") or "稍早"
    s = f"{t}系統曾觸發警示" if brief else f"{t}系統曾因{a.get('reason_brief') or '即時位置異常'}觸發警示"
    if ctx.get("notification_status") == "failed":
        s += "，但警示通知發送失敗"
    if ctx.get("correction_status") == "issued":
        s += "，其後已發出更正通知"
    return s


def _suggestion(level: str) -> str:
    return {"高風險": "建議儘快聯繫長者，確認所在位置。",
            "中風險": "建議聯繫長者，確認是否有臨時行程。",
            "低風險": "建議適度關心。"}.get(level, "")


def _schedule_sentence(ctx: dict) -> str:
    return {"matched": "家屬登記的改期與實際活動相符",
            "mismatched": "家屬已登記改期，但實際活動與登記內容不符",
            "registered_unverified": "家屬已登記改期，但尚未比對實際活動",
            "registered_no_detail": "家屬已登記改期"}.get(ctx.get("reschedule_status", "none"), "")


def minimal_safe_summary(ctx: dict) -> str:
    """最小化的安全摘要：只保留已知風險等級與必要提醒，確保能通過驗證。"""
    level = ctx.get("risk_level")
    alert = _alert_sentence(ctx)
    head = (alert + "。") if alert else ""
    if ctx.get("analysis_completed") is False or level not in ("正常",) + ABNORMAL_LEVELS:
        return head + "今天的全天活動分析尚未完成，目前無法判斷長者活動狀況，完成後會再更新。"
    if ctx.get("data_quality_status") in POOR_QUALITY:
        q = "不足" if ctx["data_quality_status"] == "insufficient" else "中斷"
        text = head + f"今天定位資料{q}，無法完整判斷全天活動狀況，必要時請直接聯繫長者確認。"
        if level in ABNORMAL_LEVELS:
            days = ctx.get("consecutive_abnormal_days", 0)
            text += f"目前分析結果為{level}，" + (f"已連續{days}天出現異常，" if days >= 2 else "") + _suggestion(level)
        return text
    if level == "正常":
        return head + "全天活動分析最終判定為正常，未發現明顯活動異常。"
    days = ctx.get("consecutive_abnormal_days", 0)
    tail = f"已連續{days}天出現異常，" if days >= 2 else ""
    return head + f"全天活動分析最終判定為{level}，{tail}{_suggestion(level)}"


def build_rule_summary(ctx: dict) -> str:
    """規則式摘要（正式 Fallback，也是 mock 摘要的內容來源）。只呈現已知資料，不編造、不保證安全。
    情境太多導致過長時，依序縮短（去掉數值 → 只留 1 項差異），仍不通過才交給呼叫方改用 minimal_safe_summary。"""
    text = ""
    for compact in (0, 1, 2):
        text = _build_rule_summary(ctx, compact)
        if not validate_daily_summary(text, ctx):
            return text
    return text


def _build_rule_summary(ctx: dict, compact: int = 0) -> str:
    level = ctx.get("risk_level")
    q = ctx.get("data_quality_status", "unknown")
    parts = []
    alert = _alert_sentence(ctx, brief=(compact >= 2))
    if ctx.get("analysis_completed") is False or level not in ("正常",) + ABNORMAL_LEVELS or q in POOR_QUALITY:
        return minimal_safe_summary(ctx)

    diffs = ctx.get("differences_from_usual") or []
    places = ctx.get("visited_places") or []
    outdoors = (ctx.get("formatted_today_values") or {}).get("outdoor_duration_minutes")
    dep = (ctx.get("formatted_today_values") or {}).get("departure_hour")
    days = ctx.get("consecutive_abnormal_days", 0)

    if level == "正常":
        if alert:
            parts.append(alert + "，經全天活動分析最終判定為正常")
        else:
            bits = []
            if dep:
                bits.append(f"{dep}出門")
            if places:
                bits.append("曾前往" + "、".join(places[:3]))
            if outdoors:
                bits.append(f"外出{outdoors}")
            parts.append("今天" + "，".join(bits) if bits else "今天有外出紀錄")
        if diffs:
            names = "、".join(_diff_phrase(d, with_values=False) for d in diffs[:2])
            parts.append(f"其中{names}，全天活動分析仍判定為正常" if not alert else f"當天{names}")
        elif not alert:
            parts.append("全天活動分析判定為正常，未發現明顯活動異常")
        sched = _schedule_sentence(ctx)
        if sched:
            parts.append(sched)
        return "，".join(parts[:1]) + ("；" + "；".join(parts[1:]) if len(parts) > 1 else "") + "。"

    # 低／中／高風險
    lead = (alert + "，") if alert else "今天"
    reason = "、".join(_diff_phrase(d, with_values=(compact == 0)) for d in diffs[: 2 if compact < 2 else 1]) if diffs else "整體活動模式與平常不同"
    out = f"{lead}全天分析{reason}，最終判定為{level}。"
    extra = []
    if days >= 2:
        extra.append(f"已連續{days}天出現異常" + "")
    if ctx.get("familiar_routine_suspected"):
        extra.append("可能是平常的例行活動改到今天（僅是推測）")
    sched = _schedule_sentence(ctx)
    if sched:
        extra.append(sched)
    if extra:
        out += "；".join(extra) + "。"
    out += _suggestion(level)
    return out
