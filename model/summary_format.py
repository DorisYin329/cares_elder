"""每日摘要專用的數值格式化與安全解析（純函式，不依賴模型／資料庫）。

只用於「給 LLM 的摘要資料」與摘要 Fallback，不修改 common.py 既有的通知格式化邏輯。
departure_hour 是十進位小時（6.2 ＝ 6 小時 12 分，不是 6 點 20 分）；資料庫存的值已四捨五入到小數
一位，所以時間一律加「約」，避免假精確。
"""
import math

_TRUE = {"true", "1", "yes", "y", "t", "是"}
_FALSE = {"false", "0", "no", "n", "f", "否"}


def safe_float(value):
    """能轉成有限數字就回傳 float；None／空字串／NaN／Infinity／無法轉換 → None（不轉成 0）。"""
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, str) and not value.strip():
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def parse_bool(value):
    """True／False／None（未知）。處理 NaN、None、空字串、'False'、'0'、numpy bool；不可用 bool(x)。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return bool(value)
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    try:  # numpy.bool_ 等
        import numpy as np
        if isinstance(value, np.bool_):
            return bool(value)
    except ImportError:
        pass
    return None


def fmt_clock(decimal_hour):
    """6.2 → '約上午6點12分'；無效（None／負數／>=24）→ None。"""
    h = safe_float(decimal_hour)
    if h is None or h < 0 or h >= 24:
        return None
    total = int(round(h * 60))
    if total >= 24 * 60:
        total = 24 * 60 - 1
    hour, minute = divmod(total, 60)
    period = "凌晨" if hour < 5 else "上午" if hour < 12 else "中午" if hour == 12 else "下午" if hour < 18 else "晚上"
    hour12 = hour if hour <= 12 else hour - 12
    if hour12 == 0:
        hour12 = 12
    return f"約{period}{hour12}點{minute:02d}分" if minute else f"約{period}{hour12}點"


def fmt_duration(minutes):
    """130 → '2小時10分鐘'；40 → '40分鐘'；120 → '2小時'；無效／負數 → None。"""
    m = safe_float(minutes)
    if m is None or m < 0:
        return None
    total = int(round(m))
    hours, mins = divmod(total, 60)
    if hours and mins:
        return f"{hours}小時{mins}分鐘"
    if hours:
        return f"{hours}小時"
    return f"{mins}分鐘"


def fmt_km(km):
    """2.3 → '約2.3公里'。"""
    v = safe_float(km)
    if v is None or v < 0:
        return None
    return f"約{v:.1f}公里"


def fmt_meters(meters):
    """4208 → '約4.2公里'；94 → '約94公尺'。"""
    v = safe_float(meters)
    if v is None or v < 0:
        return None
    if v >= 1000:
        return f"約{v / 1000:.1f}公里"
    return f"約{int(round(v))}公尺"


def fmt_count(count):
    v = safe_float(count)
    if v is None or v < 0:
        return None
    return f"{int(round(v))}個"


FORMATTERS = {
    "departure_hour": fmt_clock,
    "total_distance_km": fmt_km,
    "max_stay_minutes": fmt_duration,
    "route_deviation_m": fmt_meters,
    "unknown_location_count": fmt_count,
    "outdoor_duration_minutes": fmt_duration,
}

# 摘要專用中文名稱：GPS 位移不一定是步行，單點停留是「單次最長」不是累計（common.FEATURE_LABELS 不動）
SUMMARY_LABELS = {
    "departure_hour": "出門時間",
    "total_distance_km": "移動距離",
    "max_stay_minutes": "單次最長停留",
    "route_deviation_m": "路線偏離",
    "unknown_location_count": "陌生地點",
    "outdoor_duration_minutes": "外出時間",
}


def format_values(values: dict) -> dict:
    """{feature: raw} → {feature: 易讀字串或 None}。無法轉換的欄位為 None（不是 0）。"""
    return {k: FORMATTERS[k](values.get(k)) if k in FORMATTERS else None for k in FORMATTERS}
