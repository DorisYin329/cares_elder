"""
族群模型用的合成資料：模擬「同一種型態，但不同人」的行為差異。

跟 model/persona_profiles.py 的差異：persona_profiles.py 描述的是「某一種型態的
一天大概長什麼樣子」，範圍比較窄，反映的是同一個人自己日常的小波動；這裡的
POPULATION_RANGES 範圍刻意拉寬，代表「同一種型態，換成不同人，彼此可以有多少
差異」，用來生成多位不同的虛擬長者，才有資料可以訓練「族群模型」——也就是新
長者還沒有自己的歷史資料之前，先套用「這個型態的人大概都長怎樣」當作暫時基準。

⚠️ POPULATION_RANGES的寬窄、每人日常波動窗口(PERSONAL_BAND_RATIO)一樣是我們自己
假設出來的，不是真實調查結果，之後有真實資料時要重新校正。

⚠️ 版本更新：虛擬長者原本是「一輩子固定屬於一種型態」，跟persona_profiles.py
「一人多型態」的設計不一致——每位虛擬長者現在也有自己的「型態出現比例」
（跟 persona_profiles.ELDER_TYPE_MIX 同樣邏輯），大部分時候做「主要型態」，
偶爾混雜其他型態，同一位虛擬長者的60天資料裡會混合出現好幾種型態，比較接近
真實情況，也貼近elderly_routes.csv的設計。
"""

import random

from common import AGE_BRACKETS, GENDER_OPTIONS, age_to_bracket
from persona_profiles import DAY_TYPES  # 用來取得每個型態的places_pool

POPULATION_RANGES = {
    "規律散步型": {
        "departure": (5.0, 8.0),
        "distance": (1.3, 3.8),
        "max_stay": (20, 70),
        "deviation": (30, 140),
        "outdoor": (60, 190),
    },
    "居家少外出型": {
        "departure": (9.0, 16.5),
        "distance": (0.1, 1.2),
        "max_stay": (5, 35),
        "deviation": (5, 55),
        "outdoor": (8, 55),
    },
    "市場採買型": {
        "departure": (7.5, 11.0),
        "distance": (2.5, 5.8),
        "max_stay": (40, 110),
        "deviation": (70, 190),
        "outdoor": (110, 240),
    },
    "經常就醫型": {
        "departure": (6.5, 12.0),
        "distance": (0.8, 4.0),
        "max_stay": (40, 150),
        "deviation": (50, 190),
        "outdoor": (70, 220),
    },
    "社區活動型": {
        "departure": (12.0, 18.0),
        "distance": (0.5, 3.0),
        "max_stay": (60, 190),
        "deviation": (35, 150),
        "outdoor": (110, 260),
    },
}

TYPE_NAMES = list(POPULATION_RANGES.keys())

PERSONAL_BAND_RATIO = 0.15  # 個人日常波動窗口，佔母體範圍寬度的比例

# 每位虛擬長者「主要型態」出現的機率範圍——大部分時候做主要型態，
# 但不是100%，才叫「一人多型態」；範圍是我們自己抓的，沒有真實調查根據。
PRIMARY_TYPE_WEIGHT_RANGE = (0.45, 0.75)

ANOMALY_TYPES = ["凌晨外出", "路線偏移", "停留過久", "行走距離突然增加", "前往陌生地點", "重複繞路"]
ABNORMAL_RATIO = 0.2


# ---------------------------------------------------------
# 年齡／性別：每位虛擬長者額外的人口統計屬性
#
# ⚠️ 這裡的年齡範圍、分級方式、還有下面調整行為範圍用的倍率，全部是我們自己
# 假設出來的，沒有真實老年學／流行病學資料佐證，之後接真實資料要重新校正。
# ---------------------------------------------------------

AGE_RANGE = (65, 95)  # 每位虛擬長者隨機分配的年齡（連續值，不是先分區間再抽）
# GENDER_OPTIONS、AGE_BRACKETS、age_to_bracket() 都從 common.py 引入，
# 跟persona_profiles.py（個人模型）共用同一套人口統計分級方式。

# 年齡調整倍率：年紀愈大，走的距離、在外時間、單次停留時間都會縮短，
# 方向上符合老化對行動力普遍的影響，但確切倍率是我們自己抓的，不是引用研究數字。
AGE_BRACKET_MULTIPLIERS = {
    "65-74歲": {"distance": 1.00, "outdoor": 1.00, "max_stay": 1.00},
    "75-84歲": {"distance": 0.85, "outdoor": 0.90, "max_stay": 0.95},
    "85歲以上": {"distance": 0.65, "outdoor": 0.75, "max_stay": 0.85},
}

# 性別調整倍率：刻意只做很小幅度的調整（只動距離，其他不動），
# 避免做出誇張、沒有根據的性別刻板印象假設，這裡純粹是示範性的粗略假設。
GENDER_MULTIPLIERS = {
    "男": {"distance": 1.05},
    "女": {"distance": 0.95},
}


def _clip(value, lo, hi):
    return max(lo, min(hi, value))


def _make_type_mix(primary_type: str) -> dict:
    """幫虛擬長者抽出「型態出現比例」，大部分時候做主要型態，偶爾混雜其他型態。"""

    primary_weight = random.uniform(*PRIMARY_TYPE_WEIGHT_RANGE)
    other_types = [t for t in TYPE_NAMES if t != primary_type]

    raw_weights = [random.random() for _ in other_types]
    raw_total = sum(raw_weights)
    remaining_budget = 1 - primary_weight

    mix = {primary_type: primary_weight}
    for other_type, raw_weight in zip(other_types, raw_weights):
        mix[other_type] = remaining_budget * (raw_weight / raw_total)

    return mix


def pick_day_type(profile: dict) -> str:
    """依這位虛擬長者自己的型態比例，抽出「今天算哪一種型態的日子」。"""

    types = list(profile["type_mix"].keys())
    weights = list(profile["type_mix"].values())
    return random.choices(types, weights=weights, k=1)[0]


def make_virtual_elder(primary_type: str, elder_index: int) -> dict:
    """
    抽出一位新的虛擬長者：年齡／性別、型態出現比例，以及「5種型態各自的
    個人中心值＋日常波動窗口」。

    虛擬長者不再一輩子固定一種型態，而是像真實長者一樣「一人多型態」，
    大部分時候做`primary_type`（決定`virtual_elder_id`的命名跟分組），
    偶爾混雜其他型態——所以要幫5種型態都準備一份個人化的中心值，即使很少
    被抽到，也要有自己一致的樣子（而不是每次抽到冷門型態，就直接套用整個
    母體的樣子，那樣同一個人在同一種型態下的行為會變得忽大忽小、不像同一
    個人）。

    年齡、性別會先調整每種型態的行為範圍（例如年紀大一點的人，走的距離、
    在外時間的範圍整體往下調），再從調整後的範圍抽出中心值——範圍、中心值、
    波動窗口一起等比例調整，避免調整後中心值落在原始範圍外，抽樣時被硬夾在
    邊界上造成不自然的堆積。
    """

    age = round(random.uniform(*AGE_RANGE))
    age_bracket = age_to_bracket(age)
    gender = random.choice(GENDER_OPTIONS)

    age_multipliers = AGE_BRACKET_MULTIPLIERS[age_bracket]
    gender_multipliers = GENDER_MULTIPLIERS[gender]

    type_profiles = {}

    for day_type, pop_range in POPULATION_RANGES.items():
        center = {}
        band = {}
        adjusted_range = {}

        for key, (lo, hi) in pop_range.items():
            combined_multiplier = age_multipliers.get(key, 1.0) * gender_multipliers.get(key, 1.0)
            adjusted_lo, adjusted_hi = lo * combined_multiplier, hi * combined_multiplier
            width = adjusted_hi - adjusted_lo

            center[key] = random.uniform(adjusted_lo, adjusted_hi)
            band[key] = width * PERSONAL_BAND_RATIO
            adjusted_range[key] = (adjusted_lo, adjusted_hi)

        type_profiles[day_type] = {"center": center, "band": band, "range": adjusted_range}

    return {
        "virtual_elder_id": f"V-{primary_type}-{elder_index:02d}",
        "primary_type": primary_type,
        "type_mix": _make_type_mix(primary_type),
        "age": age,
        "age_bracket": age_bracket,
        "gender": gender,
        "type_profiles": type_profiles,
    }


def _sample_near_center(sub_profile: dict, key: str) -> float:
    c = sub_profile["center"][key]
    b = sub_profile["band"][key]
    lo, hi = sub_profile["range"][key]
    return _clip(random.uniform(c - b, c + b), lo, hi)


def generate_normal_day(profile: dict, date: str) -> dict:
    """產生某位虛擬長者「正常的一天」，先依這位虛擬長者的型態比例抽出今天的型態。"""

    day_type = pick_day_type(profile)
    sub_profile = profile["type_profiles"][day_type]
    places_pool = DAY_TYPES[day_type]["places_pool"]

    dep = round(_sample_near_center(sub_profile, "departure"), 1)
    dist = round(_sample_near_center(sub_profile, "distance"), 1)
    stay = int(round(_sample_near_center(sub_profile, "max_stay")))
    dev = int(round(_sample_near_center(sub_profile, "deviation")))
    out = int(round(_sample_near_center(sub_profile, "outdoor")))
    places = random.choice(places_pool)[:]

    return {
        "virtual_elder_id": profile["virtual_elder_id"],
        "primary_type": profile["primary_type"],
        "day_type": day_type,
        "age": profile["age"],
        "age_bracket": profile["age_bracket"],
        "gender": profile["gender"],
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


def generate_abnormal_day(profile: dict, date: str, atype: str | None = None) -> dict:
    """先照這位虛擬長者今天抽到的型態生一筆正常資料當底，再做異常加工。

    這裡的偏移倍率比 persona_profiles.abnormal_record 小一些，因為母體範圍
    本身已經比個人範圍寬，用同樣的倍率會偏移得不合理誇張。
    """

    rec = generate_normal_day(profile, date)
    pop_range = profile["type_profiles"][rec["day_type"]]["range"]

    atype = atype or random.choice(ANOMALY_TYPES)
    rec["scenario"] = atype
    rec["expected_label"] = "abnormal"

    if atype == "凌晨外出":
        rec["departure_hour"] = round(random.uniform(1.0, 4.0), 1)
        rec["total_distance_km"] = round(pop_range["distance"][0] * random.uniform(0.5, 0.9), 1)
        rec["outdoor_duration_minutes"] = int(pop_range["outdoor"][0] * random.uniform(0.3, 0.6))
        rec["visited_places"] = ["家", "巷口", "家"]

    elif atype == "路線偏移":
        rec["route_deviation_m"] = int(pop_range["deviation"][1] * random.uniform(1.5, 2.5))

    elif atype == "停留過久":
        rec["max_stay_minutes"] = int(pop_range["max_stay"][1] * random.uniform(1.8, 2.5))
        rec["outdoor_duration_minutes"] = int(pop_range["outdoor"][1] * random.uniform(1.3, 1.7))

    elif atype == "行走距離突然增加":
        rec["total_distance_km"] = round(pop_range["distance"][1] * random.uniform(1.6, 2.4), 1)
        rec["outdoor_duration_minutes"] = int(pop_range["outdoor"][1] * random.uniform(1.2, 1.5))

    elif atype == "前往陌生地點":
        rec["unknown_location_count"] = random.choice([1, 2])
        rec["route_deviation_m"] = int(pop_range["deviation"][1] * random.uniform(1.3, 1.8))
        base_places = rec["visited_places"]
        rec["visited_places"] = [base_places[0]] + ["陌生地點"] + base_places[1:]

    elif atype == "重複繞路":
        base_places = rec["visited_places"]
        mid = base_places[1:-1] if len(base_places) > 2 else base_places[:1]
        rec["visited_places"] = [base_places[0]] + mid + mid + [base_places[-1]]
        rec["route_deviation_m"] = int(pop_range["deviation"][1] * random.uniform(1.5, 2.0))
        rec["total_distance_km"] = round(rec["total_distance_km"] * random.uniform(1.2, 1.5), 1)

    return rec
