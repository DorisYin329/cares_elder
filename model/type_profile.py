"""型態登記（一個主要型態＋最多兩個次要型態）的共用結構。

程式內部、資料庫欄位都用同一種格式，不再有「清單」與「欄位」之間的轉換：

    type_profile = {
        "primary_type": "市場採買型",      "primary_weight": 0.6,
        "secondary_type_1": "規律散步型",  "secondary_weight_1": 0.3,
        "secondary_type_2": "居家少外出型", "secondary_weight_2": 0.1,
    }

規則：權重總和為 1，且 主要 >= 次要一 >= 次要二；沒有的次要型態為 None。
訪談完全沒有可判斷的型態時，主要型態記為「待審型態」（PENDING_TYPE），
`profile_types()` 會把這種情況視為「沒有任何型態」。

LLM 的原始輸出仍是 `type_priority` 清單（提示詞已驗證過，不更動），
只在讀回 LLM 結果的那一步用 `normalize_classification()` 轉成這個結構，
之後程式內部不再出現清單格式。
"""

PENDING_TYPE = "待審型態"          # 訪談沒有任何型態時，primary_type 必填用的佔位值
SLOTS = (
    ("primary_type", "primary_weight"),
    ("secondary_type_1", "secondary_weight_1"),
    ("secondary_type_2", "secondary_weight_2"),
)
FIELDS = tuple(name for slot in SLOTS for name in slot)


def make_type_profile(items: list[dict]) -> dict:
    """[{"type","weight"}, ...] -> 一主兩次結構；依權重由大到小、最多取 3 個，權重重新調成總和 1。"""
    items = sorted(({"type": x["type"], "weight": float(x["weight"])} for x in items),
                   key=lambda x: -x["weight"])[:3]
    if not items:
        items = [{"type": PENDING_TYPE, "weight": 1.0}]
    total = sum(i["weight"] for i in items) or 1.0
    ws = [round(i["weight"] / total, 3) for i in items]
    ws[-1] = round(1.0 - sum(ws[:-1]), 3)
    while len(ws) > 1 and ws[-1] > ws[-2]:        # 調整後仍須 主要 >= 次要一 >= 次要二
        ws[-2] = round(ws[-2] + 0.001, 3)
        ws[-1] = round(ws[-1] - 0.001, 3)
    names = [i["type"] for i in items] + [None] * (3 - len(items))
    ws = ws + [None] * (3 - len(ws))
    return {"primary_type": names[0], "primary_weight": ws[0],
            "secondary_type_1": names[1], "secondary_weight_1": ws[1],
            "secondary_type_2": names[2], "secondary_weight_2": ws[2]}


def profile_types(profile: dict | None) -> list[dict]:
    """依 主要→次要一→次要二 順序列出 [{"type","weight"}]；沒有型態（None／待審型態）回傳空清單。"""
    if not profile or profile.get("primary_type") in (None, PENDING_TYPE):
        return []
    return [{"type": profile[t], "weight": profile[w]}
            for t, w in SLOTS if profile.get(t) is not None]


def profile_from_row(row) -> dict:
    """資料庫一列（sqlite3.Row 或 dict）-> type_profile。"""
    return {name: row[name] for name in FIELDS}


def normalize_classification(result: dict) -> dict:
    """LLM／mock 分類結果的 `type_priority` 清單 -> `type_profile`（清單鍵移除）。已是新格式則原樣回傳。"""
    out = dict(result)
    if "type_priority" in out:
        out["type_profile"] = make_type_profile(out.pop("type_priority") or [])
    return out


def classification_profile(classification: dict) -> dict:
    """取出分類結果的 type_profile；舊格式（只有 type_priority 清單）也接受並轉換。"""
    if classification.get("type_profile"):
        return classification["type_profile"]
    return make_type_profile(classification.get("type_priority", []))
