"""
5種「型態」＋5位長者的人物設定＋單日資料產生邏輯。

⚠️ 這份改版把「型態」的定位換過來了：型態現在是「某一天可能發生的樣子」
（DAY_TYPES），不是「某個人一輩子固定的樣子」。原本的版本是一個人綁死一種型態，
120天都在同一個窄範圍裡打轉，這不合理——真實的人不會天天看醫生、也不會天天散步。
改版後，每一位長者有自己的「型態出現比例」（ELDER_TYPE_MIX），每天先照這個比例
抽出「今天算哪一種型態的日子」，再照抽到的型態去生出當天的數字，同一個人的120天
資料裡就會混合出現好幾種型態，比較接近真實情況。

這份資料原本寫在 scripts/generate_synthetic_data.py 裡（一次產生120天歷史，
給 model/train.py 訓練用）。現在多了「每天自動產生一筆新資料」的排程
（scripts/run_daily_ingestion.py，模擬還沒接上真手機GPS前的資料來源），
兩邊都需要同一套人物設定跟情境邏輯，所以搬出來共用，避免以後改一邊、忘了改另一邊。

⚠️ 這是 training_data 資料夾自己的版本，跟 elderly_route 專案裡同名的檔案已經
不一樣了（elderly_route那份還是舊版「一人一型態」邏輯，這次改版沒有同步過去）。
"""

import random

from common import age_to_bracket

# DAY_TYPES：5種型態各自的「一天大概長什麼樣子」，跟原本PERSONAS的參數範圍一樣，
# 只是現在不綁定特定的人，任何長者的任何一天都可能抽到其中一種。
DAY_TYPES = {
    "規律散步型": {
        "departure": (6.0, 6.6),
        "distance": (2.0, 2.9),
        "max_stay": (30, 50),
        "deviation": (50, 100),
        "outdoor": (90, 140),
        "places_pool": [
            ["家", "公園", "家"],
            ["家", "早餐店", "公園", "家"],
            ["家", "公園", "早餐店", "家"],
        ],
    },
    "居家少外出型": {
        "departure": (10.5, 14.5),
        "distance": (0.2, 0.7),
        "max_stay": (10, 25),
        "deviation": (10, 40),
        "outdoor": (15, 40),
        "places_pool": [
            ["家", "樓下", "家"],
            ["家", "信箱", "家"],
            ["家", "巷口", "家"],
        ],
    },
    "市場採買型": {
        "departure": (9.0, 9.6),
        "distance": (3.4, 4.6),
        "max_stay": (60, 90),
        "deviation": (100, 150),
        "outdoor": (150, 200),
        "places_pool": [
            ["家", "市場", "家"],
            ["家", "市場", "超商", "家"],
            ["家", "早餐店", "市場", "家"],
        ],
    },
    "經常就醫型": {
        "departure": (8.0, 10.2),
        "distance": (1.4, 3.0),
        "max_stay": (60, 120),
        "deviation": (80, 150),
        "outdoor": (100, 180),
        "places_pool": [
            ["家", "診所", "藥局", "家"],
            ["家", "醫院", "家"],
            ["家", "診所", "家"],
        ],
    },
    "社區活動型": {
        "departure": (14.0, 16.2),
        "distance": (1.0, 2.1),
        "max_stay": (90, 150),
        "deviation": (60, 120),
        "outdoor": (150, 220),
        "places_pool": [
            ["家", "社區活動中心", "家"],
            ["家", "里民中心", "公園", "家"],
            ["家", "社區活動中心", "市場", "家"],
        ],
    },
}

# ELDER_TYPE_MIX：每位長者自己的型態出現比例（每一列加起來要是1.0）。
# ⚠️ 這些比例一樣是我們自己假設出來的，只是為了讓合成資料看起來有「主要習慣＋
# 偶爾不一樣」的變化，不是根據真實長者調查得出的數字。長者的「主要習慣」保留了
# 原本的命名（E001主要還是散步型），但不再是唯一的樣子。
ELDER_TYPE_MIX = {
    "E001": {"規律散步型": 0.60, "市場採買型": 0.15, "社區活動型": 0.10, "居家少外出型": 0.10, "經常就醫型": 0.05},
    "E002": {"居家少外出型": 0.55, "市場採買型": 0.15, "經常就醫型": 0.15, "規律散步型": 0.10, "社區活動型": 0.05},
    "E003": {"市場採買型": 0.55, "規律散步型": 0.20, "居家少外出型": 0.10, "社區活動型": 0.10, "經常就醫型": 0.05},
    "E004": {"經常就醫型": 0.45, "居家少外出型": 0.20, "市場採買型": 0.15, "規律散步型": 0.10, "社區活動型": 0.10},
    "E005": {"社區活動型": 0.55, "市場採買型": 0.15, "規律散步型": 0.15, "居家少外出型": 0.10, "經常就醫型": 0.05},
}

# 保留 PERSONAS 這個名字給其他腳本迴圈用（例如 generate_synthetic_data.py 要跑過
# 每一位長者），現在它就是長者名單，不再是「長者→單一型態」的對照表。
PERSONAS = list(ELDER_TYPE_MIX.keys())

# ELDER_DEMOGRAPHICS：每位長者固定的年齡、性別（跟型態出現比例不一樣，年齡性別
# 是這個人的固定屬性，不會每天變動）。
#
# ⚠️ 這裡的年齡性別是我們自己指定的示範值，不是真實長者資料。這兩個欄位只當
# 資料紀錄用（例如網頁顯示、通知文字），不會餵給個人GMM當判斷特徵——因為
# 個人模型是「一個人自己的模型」，年齡性別在同一個人的資料裡永遠是同一個值，
# 完全不會變動，丟給模型當特徵不但沒有任何幫助（沒有變化就沒有訊息量），
# 還會讓標準化計算除以0出錯。這點跟族群模型不一樣——族群模型混合了300位
# 不同的虛擬長者，年齡性別在資料裡真的會變動，才有辦法提供有意義的區分訊號。
ELDER_DEMOGRAPHICS = {
    "E001": {"age": 68, "gender": "男"},
    "E002": {"age": 74, "gender": "女"},
    "E003": {"age": 81, "gender": "女"},
    "E004": {"age": 77, "gender": "男"},
    "E005": {"age": 89, "gender": "女"},
}

ANOMALY_TYPES = ["凌晨外出", "路線偏移", "停留過久", "行走距離突然增加", "前往陌生地點", "重複繞路"]

# 跟歷史資料產生時用的比例一致，每天大約20%的機率是異常
ABNORMAL_RATIO = 0.2


def _rnd(rng, ndigits=1):
    return round(random.uniform(*rng), ndigits)


def pick_day_type(uid: str) -> str:
    """依這位長者自己的型態比例，抽出「今天算哪一種型態的日子」。"""

    mix = ELDER_TYPE_MIX[uid]
    types = list(mix.keys())
    weights = list(mix.values())
    return random.choices(types, weights=weights, k=1)[0]


def normal_record(uid: str, date: str, day_type: str | None = None) -> dict:
    """產生某位長者「正常的一天」。day_type不指定的話，依這位長者自己的比例隨機抽一種。"""

    day_type = day_type or pick_day_type(uid)
    t = DAY_TYPES[day_type]

    dep = _rnd(t["departure"], 1)
    dist = _rnd(t["distance"], 1)
    stay = int(round(random.uniform(*t["max_stay"])))
    dev = int(round(random.uniform(*t["deviation"])))
    out = int(round(random.uniform(*t["outdoor"])))
    places = random.choice(t["places_pool"])[:]

    demographics = ELDER_DEMOGRAPHICS[uid]

    return {
        "elder_id": uid,
        "persona_type": day_type,
        "age": demographics["age"],
        "age_bracket": age_to_bracket(demographics["age"]),
        "gender": demographics["gender"],
        "date": date,
        "departure_hour": dep,
        "total_distance_km": dist,
        "max_stay_minutes": stay,
        "route_deviation_m": dev,
        "unknown_location_count": 0,
        "outdoor_duration_minutes": out,
        "visited_places": places,
        "scenario": "正常日",
        "expected_label": "normal",
    }


def abnormal_record(uid: str, date: str, atype: str | None = None) -> dict:
    """產生某位長者「異常的一天」，情境沒指定的話隨機挑一種。

    先照這位長者今天原本會抽到的型態生出一筆正常資料當底，再在這個基礎上
    做異常加工——這樣「今天的異常」比較的基準，是這位長者「這種型態的日子
    原本該有的樣子」，而不是隨便找一個全域範圍比。
    """

    rec = normal_record(uid, date)
    t = DAY_TYPES[rec["persona_type"]]

    atype = atype or random.choice(ANOMALY_TYPES)
    rec["scenario"] = atype
    rec["expected_label"] = "abnormal"

    if atype == "凌晨外出":
        rec["departure_hour"] = round(random.uniform(1.0, 4.0), 1)
        rec["total_distance_km"] = round(t["distance"][0] * random.uniform(0.5, 0.9), 1)
        rec["outdoor_duration_minutes"] = int(t["outdoor"][0] * random.uniform(0.3, 0.6))
        rec["visited_places"] = ["家", "巷口", "家"]

    elif atype == "路線偏移":
        rec["route_deviation_m"] = int(t["deviation"][1] * random.uniform(3, 6))

    elif atype == "停留過久":
        rec["max_stay_minutes"] = int(t["max_stay"][1] * random.uniform(3, 5))
        rec["outdoor_duration_minutes"] = int(t["outdoor"][1] * random.uniform(1.5, 2.2))

    elif atype == "行走距離突然增加":
        rec["total_distance_km"] = round(t["distance"][1] * random.uniform(2.0, 3.5), 1)
        rec["outdoor_duration_minutes"] = int(t["outdoor"][1] * random.uniform(1.3, 1.8))

    elif atype == "前往陌生地點":
        rec["unknown_location_count"] = random.choice([1, 2])
        rec["route_deviation_m"] = int(t["deviation"][1] * random.uniform(1.8, 2.8))
        base_places = rec["visited_places"]
        rec["visited_places"] = [base_places[0]] + ["陌生地點"] + base_places[1:]

    elif atype == "重複繞路":
        base_places = rec["visited_places"]
        mid = base_places[1:-1] if len(base_places) > 2 else base_places[:1]
        rec["visited_places"] = [base_places[0]] + mid + mid + [base_places[-1]]
        rec["route_deviation_m"] = int(t["deviation"][1] * random.uniform(2.0, 3.0))
        rec["total_distance_km"] = round(rec["total_distance_km"] * random.uniform(1.3, 1.7), 1)

    return rec


def generate_one_day(uid: str, date: str) -> dict:
    """產生某位長者「今天」的一筆資料（約20%機率異常），給每日排程用。"""

    if random.random() < ABNORMAL_RATIO:
        return abnormal_record(uid, date)

    return normal_record(uid, date)
