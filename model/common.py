"""
train.py 與 predict.py 共用的邏輯。

放在這裡的東西，兩支程式都要用到同一份，
避免各改各的、之後兩邊邏輯兜不起來（例如風險分級規則）。
"""

import notify_phrases as _notify_phrases
import json
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import pandas as pd

from type_profile import classification_profile, make_type_profile, profile_types


# 異常判斷模型要分析的數值欄位
FEATURE_COLUMNS = [
    "departure_hour",
    "total_distance_km",
    "max_stay_minutes",
    "route_deviation_m",
    "unknown_location_count",
    "outdoor_duration_minutes",
]


# ---------------------------------------------------------
# 年齡／性別：個人模型（persona_profiles.py）跟族群模型（population_profiles.py）
# 共用的人口統計分級方式，放在這裡避免兩邊各寫一份、互相對不起來。
#
# ⚠️ 年齡區間的分法沿用老年學常見的「年輕老人／老老人／最老老人」三分法，
# 但實際年齡數字、性別選項都是我們自己假設出來的，沒有真實調查資料佐證。
# ---------------------------------------------------------

GENDER_OPTIONS = ["男", "女"]

AGE_BRACKETS = [
    (65, 74, "65-74歲"),
    (75, 84, "75-84歲"),
    (85, 200, "85歲以上"),
]


def age_to_bracket(age: float) -> str:
    """把連續年齡轉成年齡區間標籤（跟網頁介面家屬選的區間一致）。"""

    for lo, hi, label in AGE_BRACKETS:
        if lo <= age <= hi:
            return label

    return AGE_BRACKETS[-1][2]

# 每個特徵給家屬看的中文說法
FEATURE_LABELS = {
    "departure_hour": "外出時間",
    "total_distance_km": "行走距離",
    "max_stay_minutes": "停留時間",
    "route_deviation_m": "路線偏移",
    "unknown_location_count": "陌生地點",
    "outdoor_duration_minutes": "在外時間",
}

# 判斷單一特徵是否值得列為異常原因的最低標準差門檻
REASON_Z_THRESHOLD = 1.5

# 判斷高風險的最低標準差門檻
HIGH_RISK_Z_THRESHOLD = 4

# 判斷中風險的最低標準差門檻
MEDIUM_RISK_Z_THRESHOLD = 2

# 凌晨外出的判斷時段（0點～這個小時之前都算凌晨）
LATE_NIGHT_HOUR = 5

# 每個特徵給家屬看的單位
FEATURE_UNITS = {
    "total_distance_km": "公里",
    "max_stay_minutes": "分鐘",
    "route_deviation_m": "公尺",
    "outdoor_duration_minutes": "分鐘",
}


# ---------------------------------------------------------
# demo用的地點座標（web/app.py 跟 gps/ 底下的模擬GPS都共用同一份）
# ---------------------------------------------------------

# 每位長者「家」的座標（demo用，新北市範圍內隨意挑五個點，不是真實地址）
HOME_COORDS = {
    "E001": (25.0100, 121.4620),  # 板橋一帶
    "E002": (25.0637, 121.5000),  # 三重一帶
    "E003": (24.9986, 121.4991),  # 中和一帶
    "E004": (25.0359, 121.4324),  # 新莊一帶
    "E005": (24.9998, 121.5170),  # 永和一帶
}

# 常去地點相對「家」的經緯度偏移量（demo用，純粹讓地圖上看起來分散）
PLACE_OFFSETS = {
    "家": (0.0000, 0.0000),
    "早餐店": (0.0015, -0.0010),
    "公園": (0.0030, 0.0020),
    "市場": (-0.0020, 0.0025),
    "超商": (0.0010, 0.0012),
    "診所": (0.0020, -0.0015),
    "藥局": (0.0022, -0.0018),
    "醫院": (0.0060, -0.0040),
    "社區活動中心": (0.0025, 0.0030),
    "里民中心": (0.0020, 0.0028),
    "巷口": (0.0004, 0.0003),
    "信箱": (0.0002, 0.0001),
    "樓下": (0.0001, 0.0001),
    # 陌生地點刻意離「家」很遠，讓地圖上一眼就看得出來偏離平常活動範圍
    "陌生地點": (0.0200, -0.0180),
}


def get_place_coord(elder_id: str, place: str) -> tuple[float, float]:
    """算出某個地點在地圖上的座標（demo用的假座標，不是真實GPS）。"""

    base_lat, base_lng = HOME_COORDS.get(elder_id, (25.0, 121.5))
    offset_lat, offset_lng = PLACE_OFFSETS.get(place, (0.0010, 0.0010))

    return base_lat + offset_lat, base_lng + offset_lng


def count_repeated_places(visited_places_text: str) -> int:
    """算出這趟路線裡，有幾個地點是重複出現的（例如「重複繞路」情境會刻意繞回同一個地方）。

    visited_places_text是用「 → 」串起來的地點清單文字（CSV裡存的格式），
    這個數字本身數值範圍很小，是給異常情境分類模型當額外特徵用的——單靠
    路線偏移量沒辦法分清楚「路線偏移」跟「重複繞路」這兩種情境，因為兩者
    數值上很像，差別主要在有沒有繞回重複的地點。
    """

    places = str(visited_places_text).split(" → ")
    return len(places) - len(set(places))


def compute_normal_stats(normal_features: pd.DataFrame) -> dict:
    """算出正常資料每個特徵的平均值與標準差，當作個人日常基準。"""

    means = normal_features.mean()

    # 標準差為0時（例如某人正常日unknown_location_count永遠是0）
    # 避免除以0，用一個很小的值代替
    stds = normal_features.std(ddof=0).replace(0, 1e-6)

    return {"mean": means, "std": stds}


def compute_feature_zscores(
    features: pd.DataFrame,
    normal_stats: dict,
) -> pd.DataFrame:
    """算出每一筆資料，每個特徵偏離個人日常基準幾個標準差。"""

    return (features - normal_stats["mean"]) / normal_stats["std"]


def _severity_word(z_value: float) -> str:
    """把偏離的標準差數量，翻成白話的「有多不一樣」。"""

    abs_z = abs(z_value)

    if abs_z >= HIGH_RISK_Z_THRESHOLD:
        return "非常"

    if abs_z >= MEDIUM_RISK_Z_THRESHOLD:
        return "很"

    return "有點"


def _format_hour(value: float) -> str:
    """把6.2這種小時數字，轉成家屬看得懂的06:12。"""

    value = max(0.0, float(value)) % 24
    hour = int(value)
    minute = int(round((value - hour) * 60)) % 60

    return f"{hour:02d}:{minute:02d}"


def _format_feature_value(feature: str, value: float) -> str:
    """把數值轉成給家屬看的格式（含單位）。"""

    if feature == "departure_hour":
        return _format_hour(value)

    unit = FEATURE_UNITS.get(feature, "")

    if feature == "total_distance_km":
        return f"{value:.1f}{unit}"

    return f"{value:.0f}{unit}"


def describe_feature_deviation(
    feature: str,
    value: float,
    mean_value: float,
    z_value: float,
) -> str:
    """把單一特徵的偏離程度轉成給家屬看的白話說明（不提標準差）。"""

    label = FEATURE_LABELS.get(feature, feature)

    if feature == "unknown_location_count":
        return f"{label}：今天去了平常不會去的地方"

    severity = _severity_word(z_value)
    today_text = _format_feature_value(feature, value)
    usual_text = _format_feature_value(feature, mean_value)

    if feature == "departure_hour":
        direction = "晚" if z_value > 0 else "早"
    else:
        direction = "多" if z_value > 0 else "少"

    return (
        f"{label}比平常{severity}{direction}："
        f"平常大約{usual_text}，這次是{today_text}"
    )


def build_reasons(
    row: pd.Series,
    z_row: pd.Series,
    normal_stats: dict,
    top_n: int = 2,
) -> list[str]:
    """挑出偏離最大的1~2個特徵，組成異常原因清單（白話文字，附平常vs這次的數字）。"""

    ranked = z_row.abs().sort_values(ascending=False)

    reasons = []

    for feature in ranked.index[:top_n]:
        if ranked[feature] < REASON_Z_THRESHOLD:
            continue

        reasons.append(
            describe_feature_deviation(
                feature,
                row[feature],
                normal_stats["mean"][feature],
                z_row[feature],
            )
        )

    return reasons


def classify_risk(row: pd.Series, z_row: pd.Series) -> str:
    """依規則把異常分成高/中/低風險，不是所有異常都一樣急迫。"""

    if row["unknown_location_count"] > 0:
        return "高風險"

    if row["departure_hour"] < LATE_NIGHT_HOUR:
        return "高風險"

    max_abs_z = z_row.abs().max()

    if max_abs_z >= HIGH_RISK_Z_THRESHOLD:
        return "高風險"

    if max_abs_z >= MEDIUM_RISK_Z_THRESHOLD:
        return "中風險"

    return "低風險"


# ---------------------------------------------------------
# 改期抑制（批次版）：2026-08-31進度報告會議，主管提出的方向——長者固定行程
# 改期（例如原本週一看醫生，改到週二）時，不希望被當成全新異常處理。
#
# ⚠️ 討論後決定不依賴「家屬事先登記改期」當觸發條件，因為家屬不一定會知道、
# 也不一定會記得登記，把整套機制建立在這個假設上不實際。改成依賴異常情境
# 分類模型（train_anomaly_classifier.py）自己的判斷信心度：如果某天被判定
# 異常，但情境分類器高信心度判斷這天的行為模式屬於「熟悉的例行活動、只是
# 換了時間」（停留過久、行走距離突然增加，最常見的真實原因是換一天看醫生
# 或採買），就把風險等級降一級；如果家屬有另外登記已知改期，可以讓系統更
# 篤定（未來擴充），但沒登記時系統仍有這一層基礎防線在運作。
#
# 凌晨外出、前往陌生地點這兩種情境一律不降級——這兩種在classify_risk()裡
# 本來就是不看z-score、直接強制列高風險的硬規則，安全考量優先於減少通知，
# 就算情境分類器判斷信心很高，也不能覆蓋這個安全門檻。
#
# ⚠️ 這是批次版（在GMM＋情境分類器都算完之後才套用），不是即時版——現在的
# 特徵是一整天的彙總數字，要等一天的資料收集得差不多才算得出風險等級，
# 這一層規則只能讓「事後」的通知更準，沒辦法讓家屬在長者出門在外、事情
# 正在發生的當下就得到即時的安心或警示，真正即時的版本需要另外的即時
# 定位架構（見「異常情境分類模型與通知示範」章節後續規劃）。
# ---------------------------------------------------------

DOWNGRADABLE_SCENARIOS = {"停留過久", "行走距離突然增加"}
NEVER_DOWNGRADE_SCENARIOS = {"凌晨外出", "前往陌生地點"}
FAMILIAR_ROUTINE_CONFIDENCE_THRESHOLD = 0.7

RISK_DOWNGRADE_MAP = {"高風險": "中風險", "中風險": "低風險", "低風險": "低風險"}


def detect_familiar_routine_signal(
    row: pd.Series,
    predicted_scenario: str | None,
    confidence: float | None,
) -> bool:
    """判斷「這天的行為模式很像熟悉的例行模式、只是換了時間」這個信號是否成立。

    這是suppress_risk_for_familiar_routine()降級判斷的核心條件，抽出來獨立
    成一個函式，是因為這個信號本身（不只是「最後有沒有真的降級成功」）對
    家屬也有參考價值——就算降級最後被連續異常天數規則蓋掉，這個信號依然
    可以讓每日摘要（llm_daily_summary.py）講出「系統覺得這可能只是換一天
    做平常會做的事」這種脈絡，而不是完全不提。

    row需要包含unknown_location_count、departure_hour（用來確認沒有觸發
    classify_risk()裡「陌生地點／凌晨外出」這兩條硬規則——這兩種安全疑慮
    優先權比「減少通知/講好聽話」高，一律視為信號不成立，不管情境分類器
    信心多高）。predicted_scenario／confidence是異常情境分類模型的判斷
    結果，沒有跑過分類模型（例如還沒訓練anomaly_classifier.pkl）時可以
    傳None，這時候一律視為信號不成立。
    """

    if row.get("unknown_location_count", 0) > 0:
        return False

    if row.get("departure_hour", 24) < LATE_NIGHT_HOUR:
        return False

    if predicted_scenario in NEVER_DOWNGRADE_SCENARIOS:
        return False

    if predicted_scenario not in DOWNGRADABLE_SCENARIOS:
        return False

    if confidence is None or confidence < FAMILIAR_ROUTINE_CONFIDENCE_THRESHOLD:
        return False

    return True


def suppress_risk_for_familiar_routine(
    row: pd.Series,
    risk_level: str,
    predicted_scenario: str | None,
    confidence: float | None,
) -> tuple[str, str]:
    """如果異常情境判斷為「熟悉的例行模式、只是換了時間」，把風險等級降一級。

    回傳 (調整後的風險等級, 說明文字)；沒有調整時說明文字是空字串。判斷
    條件見detect_familiar_routine_signal()，這裡只負責「信號成立時，實際
    把風險等級降一級」這件事。
    """

    if not detect_familiar_routine_signal(row, predicted_scenario, confidence):
        return risk_level, ""

    new_level = RISK_DOWNGRADE_MAP.get(risk_level, risk_level)

    if new_level == risk_level:
        return risk_level, ""

    note = f"（風險由{risk_level}降為{new_level}：可能是平常的例行活動換了時間）"

    return new_level, note


# ---------------------------------------------------------
# 改期抑制（登記版）：跟上面依賴分類器信心度「猜」的做法互補，這裡處理的是
# 「家屬明確告知系統這天是已知的行程改期」的情況（2026-09-04討論後決定
# 補上——主管原本的意思其實是「只要確定是改期，就完全不要用通知打擾
# 家屬」，光靠統計代理指標「猜」，只覆蓋得到「停留過久／行走距離突然
# 增加」這兩種情境，像「路線偏移」（例如改到不同分院看診）這種情境，
# 就算真的是改期，也還是會通知，沒有完全回答主管的問題）。
#
# 這裡刻意設計成「可選登記」，不是唯一的判斷依據——先前討論過，不能只靠
# 家屬登記，因為家屬不一定會知道、也不一定會記得登記，所以這是加分項，
# 不是必要條件：家屬有登記，系統就有把握完全抑制；沒登記，還是靠上面的
# 統計代理指標當保底，覆蓋率比較低但不用家屬做任何事。
#
# ⚠️ 登記不能覆蓋安全硬規則：改期是一回事，人身安全疑慮是另一回事，就算
# 確實是登記過的改期看診，如果那天又去了從沒去過的陌生地點、或凌晨才
# 出門，家屬還是應該被通知——這兩種安全考量的優先權比「減少通知」高，
# 不管信心多高、不管有沒有登記，都不能被蓋掉。
# ---------------------------------------------------------

REGISTERED_RESCHEDULES_PATH = Path("data/registered_reschedules.csv")

# 家屬登記可以額外填的結構化欄位（都是選填）：expected_place是預期會去的
# 地點關鍵字，expected_time_window是預期出門時間區間（24小時制數字，用
# "-"分隔，例如"12-18"代表中午到傍晚）。這兩欄是2026-09-10補上的，讓
# 「有沒有登記」跟「登記的內容跟實際行為兜不兜得起來」可以分開判斷——
# 見check_reschedule_consistency()。
REGISTERED_RESCHEDULE_STRUCTURED_COLUMNS = ["expected_place", "expected_time_window"]


def load_registered_reschedules(
    path: Path | None = None,
) -> dict[tuple[str, str], dict]:
    """讀取家屬登記過的「已知行程改期」清單，回傳
    {(elder_id, date): {"note": ..., "expected_place": ..., "expected_time_window": ...}, ...}。

    後面兩個結構化欄位是選填的——家屬（或現在是我們手動）只填note文字備註
    也完全沒問題，這時候等於沒有可比對的內容，check_reschedule_consistency()
    會直接視為一致，行為跟只判斷「有沒有登記」時完全一樣，不會因為欄位是
    空的就變嚴格。呼叫端目前只需要「這天有沒有登記」時，直接對這個字典
    做`(elder_id, date) in registered_reschedules`就好，字典跟原本的集合
    用法相容。

    檔案不存在時回傳空字典，不會報錯——這是可選功能，沒有登記資料時，
    系統應該照舊只靠統計代理指標運作，不影響其他邏輯。
    """

    if path is None:
        from db_access import load_registered_reschedules as _db_load
        return _db_load()

    if not path.exists():
        return {}

    dataframe = pd.read_csv(path, dtype=str).fillna("")

    registered = {}
    for _, entry in dataframe.iterrows():
        registered[(entry["elder_id"], entry["date"])] = {
            "note": entry.get("note", ""),
            "expected_place": (
                entry.get("expected_place", "") if "expected_place" in dataframe.columns else ""
            ),
            "expected_time_window": (
                entry.get("expected_time_window", "")
                if "expected_time_window" in dataframe.columns
                else ""
            ),
        }

    return registered


def check_reschedule_consistency(row: pd.Series, registered_info: dict) -> tuple[bool, str]:
    """比對「家屬登記的改期內容」跟「當天實際行為」兜不兜得起來。

    只比對家屬有填的結構化欄位——沒填的欄位（包括只有note文字備註、沒有
    expected_place／expected_time_window的登記，例如最早的3筆demo資料）
    視為「沒登記到那麼細，不比對」，一律當作一致，不會因為欄位空白就被
    判定成不一致。這是刻意的設計：這個功能是要抓「登記的內容跟實際行為
    明顯兜不起來」的情況（例如登記說改到下午看診，長者卻在清晨就出門去
    了完全不同的地方），不是要求家屬把登記填得多齊全才能用。

    expected_place：用文字包含比對，只要當天visited_places裡有出現這個
    地點關鍵字就算一致——地點命名沒有統一的階層或別名對照表，用完全比對
    太嚴格，容易誤判「一致」內容為「不一致」。

    expected_time_window：只比對departure_hour是否落在區間內，格式寫錯
    （例如不是「數字-數字」）就跳過這項比對，不因為登記資料本身格式有誤
    而連帶擋掉抑制。

    回傳(是否一致, 不一致原因的白話說明)；完全一致或沒有結構化欄位可比對
    時，原因是空字串。
    """

    mismatch_reasons = []

    expected_place = str(registered_info.get("expected_place", "")).strip()
    if expected_place:
        visited_places = str(row.get("visited_places", ""))
        if expected_place not in visited_places:
            mismatch_reasons.append(
                f"登記說會去「{expected_place}」，但當天實際去的地點是「{visited_places}」，沒看到這個地點"
            )

    expected_window = str(registered_info.get("expected_time_window", "")).strip()
    if expected_window and "-" in expected_window:
        try:
            start_str, end_str = expected_window.split("-", 1)
            start_hour, end_hour = float(start_str), float(end_str)
            departure_hour = float(row.get("departure_hour", -1))
        except (TypeError, ValueError):
            pass
        else:
            if not (start_hour <= departure_hour <= end_hour):
                mismatch_reasons.append(
                    f"登記說預期{start_str}~{end_str}點出門，但實際出門時間是{departure_hour}點，對不太起來"
                )

    return (len(mismatch_reasons) == 0, "；".join(mismatch_reasons))


def suppress_risk_for_registered_reschedule(
    row: pd.Series,
    risk_level: str,
    is_registered: bool,
    registered_info: dict | None = None,
) -> tuple[str, str]:
    """如果家屬已經明確登記這天是已知的行程改期，且沒有踩到安全硬規則，
    視為正常，不產生通知——比suppress_risk_for_familiar_routine()的
    「降一級」更進一步，因為這裡的依據是家屬明確告知，不是統計猜測，
    可以更有把握地處理。

    但「有登記」不等於「登記的內容一定符合當天實際行為」——如果家屬填了
    expected_place／expected_time_window等結構化欄位（見
    check_reschedule_consistency()），且跟實際行為對不起來，代表可能是
    記錯改期日期、或系統誤解了家屬的登記內容，這時不完全抑制，比照
    suppress_risk_for_familiar_routine()的做法只降一級，不假裝已經完全
    確認沒問題。registered_info是None、或完全沒填結構化欄位時，視為
    沒有可比對的內容，維持原本「完全抑制」的行為，不影響舊登記資料。

    回傳 (調整後的風險等級, 說明文字)；沒有調整時說明文字是空字串。
    """

    if not is_registered:
        return risk_level, ""

    if row.get("unknown_location_count", 0) > 0:
        return risk_level, ""

    if row.get("departure_hour", 24) < LATE_NIGHT_HOUR:
        return risk_level, ""

    if risk_level == "正常":
        return risk_level, ""

    is_consistent, mismatch_reason = check_reschedule_consistency(row, registered_info or {})

    if not is_consistent:
        new_level = RISK_DOWNGRADE_MAP.get(risk_level, risk_level)
        note = (
            "（家屬登記的改期跟實際行為對不太起來，風險"
            + (f"由{risk_level}降為{new_level}" if new_level != risk_level else f"維持{risk_level}")
            + "，仍通知您確認）"
        )
        return new_level, note

    note = "（家屬已登記今天為已知的行程改期，確認不影響安全，改列為正常，不發送通知）"

    return "正常", note


# ---------------------------------------------------------
# 即時警示與批次通知的去重/合併：即時位置判斷（demo_realtime_location_check.py）
# 跟這裡的批次通知，是分開獨立運作的兩套系統（見docs/reschedule_and_realtime.md
# 「跟批次判斷的關係」）——即時判斷發生在行程進行中，批次判斷要等一整天資料
# 彙總完才跑，兩者本來就沒辦法互相接住對方的輸出。但這造成一個實際問題：
# 同一件事（例如「今天在醫院待比較久」），家屬可能會先收到即時的推播警示，
# 晚上又收到一次批次判斷產生的通知，兩次都各自合理，但對家屬來說就是同一件
# 事被通知了兩次，容易造成不必要的重複打擾／疲乏（2026-09-14討論後補上）。
#
# 這裡的做法不是把兩套系統接在一起（時間軸上的結構性限制沒有改變，即時判斷
# 當下還是拿不到批次要用的彙總數字），而是在批次產生通知文字的最後一步，
# 查一下這天稍早是否已經有即時警示紀錄，如果有，把批次通知改寫成「接續稍早
# 即時通知」的語氣，而不是當成一件全新、獨立的事重新講一次；如果批次判斷
# 出來是正常（稍早的即時警示看起來是誤報），也會補發一則簡短的澄清訊息，
# 不讓家屬收到警示後就沒有下文、一直懸著不知道後來怎麼樣。
# ---------------------------------------------------------

REALTIME_ALERTS_PATH = Path("data/realtime_alerts.csv")


def load_realtime_alerts(path: Path | None = None) -> dict[tuple[str, str], dict]:
    """讀取當天已經觸發過「即時位置判斷」推播警示的紀錄，回傳
    {(elder_id, date): {"alert_time": ..., "distance_from_home_km": ..., "reason": ...}, ...}。

    ⚠️ 即時位置判斷（demo_realtime_location_check.py）目前只是概念驗證，
    用模擬座標跑過就結束，沒有真的把每次tier="alert"的觸發事件寫進這個
    檔案——這裡讀到的是手動整理的示範資料，不是自動產生的。正式上線時，
    即時位置判斷觸發警示的當下，需要自動把這筆事件寫進這個檔案（或對應
    的資料庫資料表），批次流程才查得到、才能做到下面merge_notification_
    with_realtime_alert()這一層去重/合併。

    檔案不存在時回傳空字典，不會報錯——沒有這份資料時，批次通知照舊不做
    任何調整，不影響其他邏輯。同一個(elder_id, date)如果有多筆即時警示，
    目前只會保留檔案裡最後一筆，這是已知的簡化，沒有處理「一天多次即時
    警示，要不要都提到」這種更細的情況。
    """

    if path is None:
        from db_access import load_realtime_alerts as _db_load
        return _db_load()

    if not path.exists():
        return {}

    dataframe = pd.read_csv(path, dtype=str).fillna("")

    alerts = {}
    for _, entry in dataframe.iterrows():
        alerts[(entry["elder_id"], entry["date"])] = {
            "alert_time": entry.get("alert_time", ""),
            "distance_from_home_km": entry.get("distance_from_home_km", ""),
            "reason": entry.get("reason", ""),
        }

    return alerts


def merge_notification_with_realtime_alert(
    notification_text: str,
    risk_level: str,
    realtime_alert: dict | None,
) -> str:
    """如果這天稍早已經觸發過即時位置判斷的推播警示，調整批次產生的通知
    文字，避免家屬同一件事收到兩次「聽起來像獨立事件」的通知。

    realtime_alert是None（當天沒有即時警示紀錄）時，原樣回傳
    notification_text，不做任何調整——這是最常見的情況，大部分天數都
    不會有即時警示。

    有即時警示紀錄時分兩種處理：
    - 批次這邊判斷還是異常、原本就會發通知：在通知文字前面加一段「接續
      稍早即時通知」的脈絡說明，讓家屬知道這是同一件事的後續完整分析，
      不是又發生了一件新的事。
    - 批次這邊判斷是正常（原本risk_level=="正常"時notification_text是
      空字串、不會發通知）：改成補發一則簡短的「後續澄清」訊息，把稍早
      的即時警示解釋清楚——這是即時判斷「天生沒辦法不誤報，只能在誤報
      後盡快事後澄清」這個限制的具體實作，避免家屬收到警示後完全沒有
      下文、不知道後來到底有沒有事。
    """

    if realtime_alert is None:
        return notification_text

    alert_time = realtime_alert.get("alert_time", "") or "稍早"
    reason = realtime_alert.get("reason", "") or "即時位置異常"
    short = _notify_phrases.realtime_phrase(reason) or reason

    if risk_level == "正常":
        return (
            f"（更正：{alert_time}曾即時通知「{short}」，整天分析後風險為正常，"
            f"看起來只是虛驚一場，不需要特別擔心）"
        )

    prefix = f"（接續{alert_time}的即時通知：{short}）"

    return prefix + notification_text


# ---------------------------------------------------------
# 即時位置判斷的時間門檻個人化：demo_realtime_location_check.py原本的
# EARLY_GRACE_MINUTES／WATCH_TO_ALERT_MINUTES是全部長者共用同一組固定
# 數字（20/40分鐘），沒有依照每個人的日常習慣調整——平常就習慣在外久待
# 的長者，會永遠超標、瘋狂觸發不必要的推播，家屬很快就會疲乏；平常在外
# 時間很短的長者，反而要等到真的超過40分鐘才被留意到，門檻對他來說
# 又太寬鬆（2026-09-14討論後補上）。
#
# 這裡借用compute_normal_stats()已經幫每位長者算好的max_stay_minutes
# 個人日常基準（訓練GMM時就順便算出來、存在models/{elder_id}_model.pkl
# 裡），不需要另外接上GMM模型本身——選max_stay_minutes而不是
# outdoor_duration_minutes，是因為outdoor_duration_minutes是「一整天
# 全部外出時間加總」，可能包含好幾趟不同的外出，跟即時判斷監測的「這一趟
# 離家在外的連續分鐘數」單位對不起來，實測發現拿它來算會把門檻拉到
# 170~220分鐘這種不合理的長度；max_stay_minutes是「一天裡待最久的單一
# 地點時長」，概念上比較接近「這個人平常可以在一個地方待多久」，用起來
# 才合理。
# ---------------------------------------------------------

REALTIME_WATCH_TO_ALERT_MIN_MINUTES = 20  # 就算這個人平常待更短，門檻也不會比原本固定值更敏感
REALTIME_WATCH_TO_ALERT_MAX_MINUTES = 120  # 就算這個人平常待很久，門檻也有上限，避免真的出事時拖太久才通知
REALTIME_EARLY_GRACE_RATIO = 0.5  # 合理緩衝期抓「觀察中」門檻的一半


def personalize_realtime_thresholds(normal_stats: dict) -> tuple[float, float] | None:
    """依這位長者自己的max_stay_minutes日常基準，算出個人化的即時位置判斷
    時間門檻，取代demo_realtime_location_check.py寫死的EARLY_GRACE_MINUTES／
    WATCH_TO_ALERT_MINUTES。

    回傳(early_grace_minutes, watch_to_alert_minutes)；normal_stats裡沒有
    max_stay_minutes這個key時（理論上不會發生，FEATURE_COLUMNS固定包含
    這一項，這裡只是防禦性檢查）回傳None，呼叫端應該退回原本的固定門檻，
    不影響新長者、還沒訓練過個人模型時的行為。

    ⚠️ watch_to_alert_minutes = 平常max_stay_minutes的平均值＋一個標準差
    ——跟批次判斷z-score的精神一致（一個標準差內都算日常正常波動範圍），
    但夾在[REALTIME_WATCH_TO_ALERT_MIN_MINUTES,
    REALTIME_WATCH_TO_ALERT_MAX_MINUTES]之間，避免兩種極端：平常待很短
    的人被設成比原本固定值還敏感的門檻（容易誤報）、平常待很久的人門檻
    被拉到不合理的長度（真的出事時反應太慢）。這兩個上下限數字是討論後
    假設出來的，沒有真實資料驗證過，之後要依實際使用情況調整。
    """

    mean_stats = normal_stats.get("mean")
    std_stats = normal_stats.get("std")

    if mean_stats is None or std_stats is None:
        return None

    mean_stay = mean_stats.get("max_stay_minutes")
    std_stay = std_stats.get("max_stay_minutes")

    if mean_stay is None or std_stay is None:
        return None

    watch_to_alert = mean_stay + std_stay
    watch_to_alert = max(
        REALTIME_WATCH_TO_ALERT_MIN_MINUTES,
        min(watch_to_alert, REALTIME_WATCH_TO_ALERT_MAX_MINUTES),
    )
    early_grace = watch_to_alert * REALTIME_EARLY_GRACE_RATIO

    return early_grace, watch_to_alert


# ---------------------------------------------------------
# 即時快速通道的「離家距離」個人化（2026-10-27依使用者決定新增）。
#
# 原本FAR_DISTANCE_FAST_TRACK_KM（離家達這個距離就不等時間條件、直接推播）是
# 所有人共用的3公里。改成每位長者各自一個距離：
#   1. 新帳號剛建立、還沒有足夠活動資料時：從3~5公里開始，依入住訪談的
#      型態優先序決定——活動範圍小的型態（居家少外出型）靠近3公里，活動範圍
#      大的型態（市場採買型、經常就醫型）靠近5公里，多型態混合時依權重平均。
#   2. 累積足夠天數的活動資料後：改依這位長者自己的活動範圍調整，
#      距離＝活動範圍（正常日離家最遠距離的第95百分位）×安全倍率，夾在3~10公里。
#
# ⚠️ 以下數字都是討論後的假設，沒有真實資料驗證：
# - 下限3公里（避免活動範圍很小的人門檻太敏感而誤報）、上限10公里（避免活動範圍
#   逐漸擴大時門檻被一路放寬，真的走失時太晚通知）。
# - 安全倍率2.0：「離家比平常最遠還遠一倍」才算特別遠。
# - 起始值用「型態族群範圍的距離上限」在5種型態之間線性對應到3~5公里。
# - 合成資料裡長者離家最遠只有約0.4~0.8公里，遠低於3公里下限，所以在合成資料上
#   調整後的值一律會停在下限3公里；要等真實GPS才看得出個人化的效果。
# ---------------------------------------------------------

REALTIME_FAR_DISTANCE_MIN_KM = 3.0
REALTIME_FAR_DISTANCE_MAX_KM = 10.0
REALTIME_FAR_DISTANCE_START_MAX_KM = 5.0  # 新帳號起始值的範圍是3~5公里
FAR_DISTANCE_ACTIVITY_MARGIN = 2.0
FAR_DISTANCE_ACTIVITY_PERCENTILE = 0.95
FAR_DISTANCE_MIN_ACTIVE_DAYS = 20  # 至少要有這麼多天的正常活動資料，才改依活動範圍調整


def start_far_distance_from_type_priority(
    type_profile: dict | None,
    population_ranges: dict,
) -> float:
    """新帳號的起始快速通道距離（3~5公里），依型態優先序決定。

    每個型態的分數＝該型態族群範圍裡「距離」的上限，在全部型態之間線性對應到
    3~5公里（上限最小的型態＝3、最大的＝5）；多型態混合時依權重平均。
    type_profile是None／沒有任何型態／型態名稱都對不上時，退回最保守的3公里。
    population_ranges由呼叫端傳入（這裡不import population_profiles，避免循環引用）。
    """

    lo_km = REALTIME_FAR_DISTANCE_MIN_KM
    hi_km = REALTIME_FAR_DISTANCE_START_MAX_KM

    entries = profile_types(type_profile)

    if not entries:
        return lo_km

    distance_highs = {name: rng["distance"][1] for name, rng in population_ranges.items()}
    lowest, highest = min(distance_highs.values()), max(distance_highs.values())

    weighted_sum, weight_total = 0.0, 0.0
    for entry in entries:
        high = distance_highs.get(entry.get("type"))
        weight = float(entry.get("weight", 0) or 0)
        if high is None or weight <= 0:
            continue
        ratio = 0.0 if highest == lowest else (high - lowest) / (highest - lowest)
        weighted_sum += (lo_km + (hi_km - lo_km) * ratio) * weight
        weight_total += weight

    if weight_total == 0:
        return lo_km

    return round(weighted_sum / weight_total, 2)


def personalize_far_distance_km(
    type_profile: dict | None,
    population_ranges: dict,
    activity_radii_km: list[float] | None = None,
) -> tuple[float, str]:
    """算出這位長者的快速通道離家距離，回傳(公里, 依據說明)。

    activity_radii_km：這位長者每個「正常日」離家最遠的距離（公里）。天數不足
    FAR_DISTANCE_MIN_ACTIVE_DAYS、或沒給時，用型態優先序的起始值（3~5公里）；
    天數夠了就改依活動範圍：第95百分位×FAR_DISTANCE_ACTIVITY_MARGIN，夾在
    [REALTIME_FAR_DISTANCE_MIN_KM, REALTIME_FAR_DISTANCE_MAX_KM]。
    """

    radii = [r for r in (activity_radii_km or []) if r is not None]

    if len(radii) >= FAR_DISTANCE_MIN_ACTIVE_DAYS:
        radius = float(pd.Series(radii).quantile(FAR_DISTANCE_ACTIVITY_PERCENTILE))
        value = radius * FAR_DISTANCE_ACTIVITY_MARGIN
        clamped = max(REALTIME_FAR_DISTANCE_MIN_KM, min(value, REALTIME_FAR_DISTANCE_MAX_KM))
        return round(clamped, 2), (
            f"依活動範圍調整（{len(radii)}天資料，離家最遠第95百分位{radius:.2f}公里"
            f"×{FAR_DISTANCE_ACTIVITY_MARGIN}，夾在{REALTIME_FAR_DISTANCE_MIN_KM:g}~"
            f"{REALTIME_FAR_DISTANCE_MAX_KM:g}公里）"
        )

    start = start_far_distance_from_type_priority(type_profile, population_ranges)
    source = "型態優先序起始值" if profile_types(type_profile) else "查無型態資料，用最保守的下限"
    return start, f"{source}（活動資料{len(radii)}天，不足{FAR_DISTANCE_MIN_ACTIVE_DAYS}天）"


# ---------------------------------------------------------
# 連續異常天數：現在的風險分級只看「今天自己」，完全沒有記憶——同一位長者
# 連續好幾天都有點反常（每天單獨看都只是低/中風險），系統會把這幾天當成
# 互不相關的小事分開處理，看不出「持續惡化」這種模式。這裡加一層規則：
# 不管單日程度多低，只要連續異常天數達到門檻，就升級成高風險、立即通知，
# 因為「持續發生」本身就是一個訊號，跟單次量測的嚴重程度是不同的事。
#
# ⚠️ 這是疊在模型判斷結果之上的規則層，不是改模型本身——不會影響GMM怎麼
# 判斷「今天算不算異常」，只影響「已經判定異常的這幾天，風險等級要不要
# 因為連續發生而提高」。
# ---------------------------------------------------------

CONSECUTIVE_ABNORMAL_ESCALATION_DAYS = 3


def compute_consecutive_abnormal_days(dataframe: pd.DataFrame) -> pd.Series:
    """算出每一天，往前算連續幾天都判定異常（含當天）。

    dataframe要先依日期排序好，且包含 date、predicted_label 兩個欄位。
    日期中間斷掉（不是連續的日曆日）也會讓連續天數歸零重算——「連續」指的是
    日期真的連續，不是資料列連續（避免中間缺資料時被誤算成連續）。
    """

    dates = pd.to_datetime(dataframe["date"])
    labels = dataframe["predicted_label"].tolist()

    streaks = []
    streak = 0
    previous_date = None

    for current_date, label in zip(dates, labels):
        is_consecutive_date = (
            previous_date is not None and (current_date - previous_date).days == 1
        )

        if label == "abnormal":
            streak = streak + 1 if is_consecutive_date else 1
        else:
            streak = 0

        streaks.append(streak)
        previous_date = current_date

    return pd.Series(streaks, index=dataframe.index)


def escalate_risk_for_streak(risk_level: str, consecutive_days: int) -> str:
    """連續異常天數達到門檻時，不管單日程度多低，都升級成高風險。"""

    if consecutive_days >= CONSECUTIVE_ABNORMAL_ESCALATION_DAYS:
        return "高風險"

    return risk_level


def build_streak_note(consecutive_days: int) -> str:
    """組成一句說明「為什麼因為連續發生而升級」的白話文字，沒達到門檻就是空字串。"""

    if consecutive_days < CONSECUTIVE_ABNORMAL_ESCALATION_DAYS:
        return ""

    return f"已連續{consecutive_days}天出現異常，即使單日程度不算嚴重，持續發生本身就值得提高警覺"


# 分級推播規則：高風險立即通知；中風險、低風險先累積，改成每日摘要一次講完，
# 不逐筆打擾家屬——這是解決「異常判斷不夠準，前期會一直收到通知」這個問題的
# 產品層面緩解措施，跟模型準不準是兩件事，但同樣重要。
IMMEDIATE_NOTIFY_RISK_LEVELS = {"高風險"}


def should_notify_immediately(risk_level: str) -> bool:
    """判斷這筆異常該立即推播，還是先累積進摘要，等一次講完。"""

    return risk_level in IMMEDIATE_NOTIFY_RISK_LEVELS


def build_notification_text(
    elder_id: str,
    date: str,
    reasons: list[str],
    risk_level: str,
    consecutive_days: int = 0,
) -> str:
    """組成一句可以直接發給家屬看的通知文字。

    consecutive_days達到升級門檻時，會多加一句說明「為什麼這天被列為高風險」，
    避免家屬看到單日數字不嚴重、卻被標成高風險，覺得莫名其妙。
    """

    # 2026-12-04 改為白話短句：最多 2 項主要變化（精簡數值）＋連續異常提醒，避免家屬看得疲乏
    streak_sentence = f"已連續{consecutive_days}天出現異常。" if consecutive_days >= CONSECUTIVE_ABNORMAL_ESCALATION_DAYS else ""

    if not reasons:
        return f"{elder_id} {date}：{risk_level}。整體活動和平常不同，建議留意。{streak_sentence}"

    return f"{elder_id} {date}：{risk_level}。{'；'.join(_notify_phrases.reason_items(reasons, 2))}。{streak_sentence}"


def format_short_date(date_text: str) -> str:
    """把 2026-10-21 這種日期字串，轉成家屬看得懂的 10/21。"""

    parts = str(date_text).split("-")

    if len(parts) != 3:
        return str(date_text)

    _, month, day = parts

    return f"{int(month)}/{int(day)}"


def build_digest_notification_text(elder_id: str, week_events: list[dict]) -> str:
    """把一週份的中低風險異常合併成一則「本週摘要」通知文字。

    week_events：這一週、這位長者的中低風險異常紀錄，每筆是
    {"date": "2026-10-21", "reason": "外出時間比平常很晚：..."} 這種dict
    （reason可以是None／NaN，代表當天沒有單一特徵特別突出）。

    設計原則：這則通知本來就是「不急、累積一次講完」的定位，所以每天只挑
    「最主要的一個原因」講標籤就好（例如「外出時間偏晚」），不重複列出
    平常vs這次的完整數字——完整數字放在逐日通知已經看過了，摘要要的是
    讓家屬一眼掃過這週大致情況，不是再看一次落落長的數字。
    """

    if not week_events:
        return ""

    sorted_events = sorted(week_events, key=lambda e: e["date"])
    start_date = format_short_date(sorted_events[0]["date"])
    end_date = format_short_date(sorted_events[-1]["date"])
    day_count = len(sorted_events)

    day_labels = []

    for event in sorted_events:
        reason = event.get("reason")
        short_date = format_short_date(event["date"])

        if isinstance(reason, str) and reason.strip():
            # reason可能是「原因1；原因2」，摘要只取最主要（第一個）原因，
            # 並且只取冒號前的標籤（例如「外出時間比平常很晚」），
            # 不重複帶出後面「平常大約...這次是...」的完整數字
            top_reason = reason.split("；")[0]
            label = top_reason.split("：")[0]
        else:
            label = "整體行為略有不同"

        day_labels.append(f"{short_date}{label}")

    detail_text = "、".join(day_labels)

    return (
        f"{elder_id} 本週摘要（{start_date}～{end_date}）："
        f"共{day_count}天出現輕度異常 — {detail_text}。"
        f"整體風險不高，建議家屬留意即可，無需立即處理。"
    )


# ---------------------------------------------------------
# 安全地標（目前只有醫院，來源：新北市重要地標資訊開放資料，
# TWD97轉WGS84；日照中心／老人福利機構／警察服務據點之後補上）
# ---------------------------------------------------------

SAFETY_LANDMARKS_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "safety_landmarks_userdata.json"
)


def load_safety_landmarks() -> list[dict]:
    """讀取安全地標清單（見 data/safety_landmarks_userdata.json 的 source 欄位說明資料來源）。

    ⚠️ 這個檔名之前跟 scripts/build_safety_landmarks.py 實際產生的檔名對不起來
    （這裡原本寫的是 safety_landmarks.json，少了 _userdata），導致這個函式
    永遠讀到「檔案不存在」，安安靜靜回傳空清單，543筆地標實際上完全沒被讀取
    使用過。已修正成跟產生腳本一致的檔名。
    """

    if not SAFETY_LANDMARKS_PATH.exists():
        return []

    with SAFETY_LANDMARKS_PATH.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    return payload.get("landmarks", [])


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """算兩個經緯度之間的實際距離（公里）。"""

    earth_radius_km = 6371.0

    p1, p2 = radians(lat1), radians(lat2)
    delta_phi = radians(lat2 - lat1)
    delta_lambda = radians(lng2 - lng1)

    a = (
        sin(delta_phi / 2) ** 2
        + cos(p1) * cos(p2) * sin(delta_lambda / 2) ** 2
    )

    return 2 * earth_radius_km * asin(sqrt(a))


def nearby_safety_landmarks_from_point(
    lat: float,
    lng: float,
    max_km: float = 5.0,
    limit_per_category: int = 4,
) -> list[dict]:
    """
    找出離「任一座標點」最近的安全地標，依距離排序（近的排前面）。

    這是通用版，基準點可以是長者家、也可以是長者「現在的位置」——
    `nearby_safety_landmarks()`（依長者的家找地標，給地圖畫面用）是這個
    函式的特例；即時位置檢查（`demo_realtime_location_check.py`）則是拿
    長者「現在的座標」當基準點，用這個通用版直接查，不用先繞回家的座標。

    現在有3類安全地標（警察服務據點、老人福利機構、日照中心／社區長照機構），
    每一類各挑最近的 limit_per_category 筆，而不是全部混在一起比距離
    ——不然資料量大的類別，很容易把資料量小的類別整個蓋過去，地圖上就看
    不到了。
    """

    by_category: dict[str, list[dict]] = {}

    for landmark in load_safety_landmarks():
        distance_km = haversine_km(lat, lng, landmark["lat"], landmark["lng"])

        if distance_km > max_km:
            continue

        entry = {**landmark, "distance_km": round(distance_km, 2)}
        by_category.setdefault(landmark["category"], []).append(entry)

    nearby = []

    for items in by_category.values():
        items.sort(key=lambda item: item["distance_km"])
        nearby.extend(items[:limit_per_category])

    nearby.sort(key=lambda item: item["distance_km"])

    return nearby


def nearby_safety_landmarks(
    elder_id: str,
    max_km: float = 5.0,
    limit_per_category: int = 4,
) -> list[dict]:
    """找出離這位長者「家」最近的安全地標（`nearby_safety_landmarks_from_point()`
    的特例，基準點固定用長者的家），給地圖畫面用。"""

    home_lat, home_lng = HOME_COORDS.get(elder_id, (25.0, 121.5))

    return nearby_safety_landmarks_from_point(home_lat, home_lng, max_km, limit_per_category)


# ---------------------------------------------------------
# 依LLM入住訪談判斷的型態優先序，比對當天實際行為（2026-09-16跟主管討論後
# 新增，見model/intake_interview.py開頭的說明）
#
# 背景：新長者剛登記、個人資料還沒累積到足夠天數（前90天內）之前，判斷
# 「今天的行程有沒有超出範圍」只能依賴族群模型當基準。但LLM入住訪談問出來
# 的生活習慣，常常同時對應好幾種既有型態（「一人多型態」），只認定一個
# 最像的型態太窄，容易把「其實是這個人已知的次要習慣」誤判成異常。所以
# intake_interview.py的分類輸出改成型態登記`type_profile`：1個主要型態＋
# 最多2個次要型態（依權重排序），這裡依這個優先序，逐一比對population_profiles.
# POPULATION_RANGES，套到就停。
#
# ⚠️ 這是獨立於train.py核心GMM密度判斷之外的另一層規則式檢查，目前還沒有
# 接進train.py正式的risk_level判斷流程——train.py現有的族群/個人GMM混合
# 判斷（門檻收縮，見experiment_shrinkage_switchover.py）不分型態，這裡的
# 型態優先序比對是另外一層，主要用在冷啟動早期，針對「一人多型態」提供
# 更細緻的解釋跟容忍度依據，兩者是互補、不是取代關係。要不要正式接進
# train.py的主流程、怎麼接，還沒有決定，是後續要做的事。
#
# ⚠️ 疑似第6型態（is_new_type_candidate=True，或沒有任何型態）時，
# 這裡刻意選擇「還是用分數最高的型態range當基準、只放寬比對容忍度」，
# 不是「改用LLM自己估的personal_cold_start_profile數字取代族群range」——
# 因為那組數字本質上也只是LLM依訪談內容做的主觀推估，不是實測資料，可靠度
# 不會比一個「套得不夠準但至少有真實族群統計撐腰」的型態範圍更好，用它
# 取代族群range等於拿一個更沒根據的猜測換掉一個好歹有資料基礎的範圍
# （這是跟主管討論後特別澄清、否決掉的一個做法，記錄在這裡避免之後又
# 繞回去）。
# ---------------------------------------------------------

# population_profiles.POPULATION_RANGES的欄位名稱比較短，跟FEATURE_COLUMNS
# 對不太起來，這裡對應一下。unknown_location_count沒有對應到——
# POPULATION_RANGES本來就沒建這個欄位的範圍（正常情況下這個值幾乎都是0，
# 母體範圍沒特別建過），比對時直接跳過不查這一項。
POPULATION_RANGE_FEATURE_MAP = {
    "departure_hour": "departure",
    "total_distance_km": "distance",
    "max_stay_minutes": "max_stay",
    "route_deviation_m": "deviation",
    "outdoor_duration_minutes": "outdoor",
}

# 疑似第6型態時，範圍上下各放寬的比例——數字是討論後假設出來的，還沒有
# 真實資料驗證過最適合放寬多少，之後有真實案例累積要重新校正。
NEW_TYPE_CANDIDATE_TOLERANCE_RATIO = 0.3


def check_against_type_priority_ranges(
    day_features: dict,
    type_profile: dict | None,
    population_ranges: dict,
    widen_tolerance: bool = False,
) -> tuple[bool, str]:
    """依型態優先序（1主要+2次要），依序比對當天特徵是否落在對應型態的
    族群範圍內，套到就停：先查優先度最高的型態範圍，只要當天每個有值的
    特徵都落在範圍內（或放寬容忍度後落在範圍內），就判定「在此優先型態的
    合理範圍內」，不再往下查；前3名型態全部都套不上，才判定「超出所有
    已知型態範圍」。

    day_features：{"departure_hour": 7.5, "total_distance_km": 2.1, ...}，
    鍵是FEATURE_COLUMNS的名稱，缺值或None的特徵會跳過不比對。

    type_profile：一主兩次的型態登記（格式見type_profile.py），依 主要→次要一→
    次要二 的順序比對。

    population_ranges：population_profiles.POPULATION_RANGES（呼叫端自己
    import傳進來，這裡不直接import population_profiles，避免跟
    population_profiles.py反過來import common.py造成循環引用）。

    widen_tolerance：疑似第6型態（is_new_type_candidate=True或
    沒有任何型態）時傳True，比對時把每個型態的範圍上下各放寬
    NEW_TYPE_CANDIDATE_TOLERANCE_RATIO——因為已經知道這個參考本來就可能
    套不準，直接判定「超出範圍」容易誤報；但基準本身還是用族群range，
    不換成LLM自己估的數字（理由見上方模組說明）。

    回傳(是否落在某個優先型態的範圍內, 說明文字)。
    """

    entries = profile_types(type_profile)

    if not entries:
        return False, "訪談沒有比對到任何已知型態，沒有族群範圍可以比對，直接視為需要人工複核"

    for entry in entries:
        type_name = entry["type"]
        pop_range = population_ranges.get(type_name)

        if pop_range is None:
            # 理論上不會發生，型態登記裡的型態名稱都應該對得上
            # population_profiles.POPULATION_RANGES的鍵，這裡只是防禦性檢查。
            continue

        in_range = True

        for feature_key, range_key in POPULATION_RANGE_FEATURE_MAP.items():
            value = day_features.get(feature_key)

            if value is None:
                continue

            lo, hi = pop_range[range_key]

            if widen_tolerance:
                span = hi - lo
                lo -= span * NEW_TYPE_CANDIDATE_TOLERANCE_RATIO
                hi += span * NEW_TYPE_CANDIDATE_TOLERANCE_RATIO

            if not (lo <= value <= hi):
                in_range = False
                break

        if in_range:
            tolerance_note = "（已放寬容忍度）" if widen_tolerance else ""
            return True, f"符合優先型態「{type_name}」的族群範圍{tolerance_note}"

    checked_types = "、".join(entry["type"] for entry in entries)
    tolerance_note = "（比對時已放寬容忍度）" if widen_tolerance else ""
    return False, f"不符合前{len(entries)}名型態（{checked_types}）任何一個的族群範圍{tolerance_note}，超出已知範圍"


# ---------------------------------------------------------
# 疑似第6型態候選名單持久化（2026-09-17新增）
#
# 背景：intake_interview.py判斷is_new_type_candidate=True時，目前只是
# 當次印出來，沒有存到任何地方——「累積到一定數量、有共通模式，交由人工
# 審核」這句話，實際上需要先有個名單可以查，才有辦法回頭去看這些人的
# 真實GPS資料、比對有沒有共通模式，不然這句話只是空話。這裡補上這個
# 持久化紀錄，做法跟`load_registered_reschedules()`／`load_realtime_alerts()`
# 同一套模式。
#
# ⚠️ 這裡存的只是「訪談當下的判斷結果」（型態優先序、LLM觀察到的白話
# 描述），不是這些長者的真實GPS資料本身——真的要判斷「有沒有共通模式」，
# 還是得另外去查這些elder_id在elderly_routes.csv裡實際累積的行為資料，
# 這份名單只是提供「查誰、查哪幾天」的起點，不是分析本身，也不會自動
# 判斷「這幾個人是不是同一種新型態」，那一步還是要交由人工看實際資料。
# ---------------------------------------------------------

NEW_TYPE_CANDIDATES_PATH = None  # None＝名單放在 cares.db；傳入 CSV 路徑則讀舊 CSV


def log_new_type_candidate(
    elder_id: str,
    date: str,
    classification: dict,
    path: Path | None = None,
) -> None:
    """把疑似第6型態的訪談結果存進持久化名單，供之後人工審查用。

    只有classification["is_new_type_candidate"]為True時才會真的寫入；
    是False就直接跳過，不佔這份名單的位置。同一位長者被標記好幾次
    （例如重新評估、或本來就分次訪談）會各自留一筆紀錄，不會覆蓋掉
    之前的，方便之後看「這個人是不是每次都被判斷成疑似新型態」這種
    持續性的訊號，而不是只看最後一次。

    ⚠️ 2026-09-22新增`candidate_type_name`欄位：LLM做入住訪談分類時，
    如果這位長者的行為模式對得上之前其他長者已經提出過的候選型態名稱，
    會直接沿用同一個名稱，不是每次都各自寫一段自由文字、彼此對不起來
    （見`intake_interview.py`裡`load_existing_candidate_type_names()`／
    SYSTEM_PROMPT的說明）。這個名稱只是「同一種疑似新模式的暫定標籤」，
    不是正式型態名稱，正式命名還是要交由人工在`review_new_type_candidates.py`
    審查後決定。舊資料（這欄位新增之前寫入的紀錄）沒有這個欄位，讀取時
    會補上空字串，不會出錯。
    """

    if not classification.get("is_new_type_candidate"):
        return

    if path is None:
        from db_access import log_new_type_candidate as _db_log
        _db_log(elder_id, date, classification)
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = path.exists()

    new_row = pd.DataFrame(
        [
            {
                "elder_id": elder_id,
                "date": date,
                "type_priority": json.dumps(profile_types(classification_profile(classification)), ensure_ascii=False),
                "candidate_type_name": classification.get("candidate_type_name", ""),
                "new_type_observation": classification.get("new_type_observation", ""),
            }
        ]
    )
    new_row.to_csv(path, mode="a", header=not file_exists, index=False, encoding="utf-8")


def load_new_type_candidates(path: Path | None = None) -> list[dict]:
    """讀出目前累積的疑似第6型態名單，給人工審查（或之後的統計分析）用。

    回傳的每筆紀錄裡，type_profile是一主兩次的型態登記（舊CSV裡的JSON清單會轉換），
    方便直接拿來用；檔案還不存在（還沒有任何疑似案例）就回傳空清單。
    `candidate_type_name`欄位是2026-09-22才新增的，舊紀錄沒有這欄位時
    會補上空字串，不會因為讀不到欄位就整支程式掛掉。
    """

    if path is None:
        from db_access import load_new_type_candidates as _db_load
        return _db_load()

    if not path.exists():
        return []

    dataframe = pd.read_csv(path, dtype=str).fillna("")

    if "candidate_type_name" not in dataframe.columns:
        dataframe["candidate_type_name"] = ""

    records = []

    for _, row in dataframe.iterrows():
        try:
            type_profile = make_type_profile(json.loads(row["type_priority"]) if row["type_priority"] else [])
        except json.JSONDecodeError:
            # 理論上不會發生（自己寫入的一定是合法JSON），防禦性處理避免整支
            # 程式因為單一筆壞資料就掛掉。
            type_profile = make_type_profile([])

        records.append(
            {
                "elder_id": row["elder_id"],
                "date": row["date"],
                "type_profile": type_profile,
                "candidate_type_name": row["candidate_type_name"],
                "new_type_observation": row["new_type_observation"],
            }
        )

    return records
