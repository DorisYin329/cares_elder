"""通知文字的白話轉換（規則式，不呼叫 LLM）。

把系統內部的異常原因（例如「路線偏移比平常非常多：平常大約86公尺，這次是310公尺」）轉成
家屬看得懂的短句（「活動路線明顯偏離平常範圍（平常約86公尺，今天310公尺）」）。
- 只轉換原因裡已經存在的內容，不新增原因、不改風險等級。
- 認不得的原因不轉換（回傳 None），由呼叫端保留原文。
- 首頁通知重點（web/backend/notif_brief.py）與通知內文（common.build_notification_text 等）共用同一套用詞，兩邊才會一致。
"""
import re

_SEG = re.compile(r"^(?P<m>外出時間|在外時間|路線偏移|行走距離|停留時間)比平常(?P<deg>非常|很|有點)?(?P<dir>多|少|早|晚)")
_VALUES = re.compile(r"平常大約(?P<usual>[^，。；（）]+)，這次是(?P<today>[^，。；（）]+)")

# (指標, 方向) → (程度明顯, 程度輕微)
PHRASE = {
    ("外出時間", "早"): ("出門時間較平常明顯提早", "出門時間較平常略早"),
    ("外出時間", "晚"): ("出門時間較平常明顯延後", "出門時間較平常略晚"),
    ("在外時間", "多"): ("外出時間明顯延長", "外出時間略為延長"),
    ("在外時間", "少"): ("外出時間明顯縮短", "外出時間略為縮短"),
    ("路線偏移", "多"): ("活動路線明顯偏離平常範圍", "活動路線略為偏離平常範圍"),
    ("路線偏移", "少"): ("活動路線偏離程度明顯比平常小", "活動路線偏離程度略比平常小"),
    ("行走距離", "多"): ("移動距離明顯比平常多", "移動距離略比平常多"),
    ("行走距離", "少"): ("移動距離明顯比平常少", "移動距離略比平常少"),
    ("停留時間", "多"): ("停留時間明顯比平常久", "停留時間略比平常久"),
    ("停留時間", "少"): ("停留時間明顯比平常短", "停留時間略比平常短"),
}
UNKNOWN_PLACE = "前往不熟悉的地點"

RT_KNOWN = {"在陌生地點停留過久", "很快就到了遠處的陌生地點", "外出距離超過平常活動範圍", "離家時間與距離超過平常範圍"}


def reason_phrase(seg: str):
    """單一原因 → 白話短句；認不得回 None。"""
    seg = (seg or "").strip()
    if seg.startswith("陌生地點"):
        return UNKNOWN_PLACE
    m = _SEG.match(seg)
    if m:
        pair = PHRASE.get((m.group("m"), m.group("dir")))
        if pair:
            return pair[1] if m.group("deg") == "有點" else pair[0]
    return None


def reason_item(seg: str):
    """單一原因 → 通知內文用的一項（短句＋精簡數值）；認不得回 None。"""
    p = reason_phrase(seg)
    if not p:
        return None
    v = _VALUES.search(seg)
    return f"{p}（平常約{v.group('usual')}，今天{v.group('today')}）" if v else p


def reason_items(reasons, limit: int = 2, detail_for: int = 1) -> list[str]:
    """多個原因 → 最多 limit 項；只有前 detail_for 項附精簡數值（其餘只講變化，避免太長）。
    認不得的原因保留原文標題（冒號前）。超過的合併成「另有N項變化」。"""
    items, detailed = [], 0
    for r in reasons or []:
        it = (reason_item(r) if detailed < detail_for else reason_phrase(r)) or (str(r).split("：", 1)[0].strip() or None)
        if it and "（" in it:
            detailed += 1
        if it and it not in items:
            items.append(it)
    if len(items) > limit:
        items = items[:limit] + [f"另有{len(items) - limit}項變化"]
    return items


def realtime_phrase(reason: str):
    """即時警示原因 → 白話短句；認不得回 None。"""
    reason = re.sub(r"（離家約\s*[\d.]+\s*公里）\s*$", "", reason or "").strip()
    if not reason:
        return None
    if reason in RT_KNOWN:
        return reason
    if re.search(r"不熟悉地點停留超過\d+分鐘", reason):
        return "在陌生地點停留過久"
    if "很快就到了" in reason and "陌生地點" in reason:
        return "很快就到了遠處的陌生地點"
    if re.search(r"距離家已達[\d.]+公里", reason):
        return "外出距離超過平常活動範圍"
    if re.search(r"距離家[\d.]+公里、離家\d+分鐘", reason):
        return "離家時間與距離超過平常範圍"
    return None
