"""
概念驗證：即時位置異常判斷（模擬GPS軌跡版，分級警示）。

背景（2026-08-31進度報告會議，主管提出的方向）：希望做到「長者出門在外，
即時發現他在陌生地點就馬上通知家屬」，不用等一整天結束才彙總判斷——現在
的模型是拿一整天的彙總數字（總距離、總停留時間...）判斷，就算判定異常，
也是長者回到家、資料彙總完才算得出來。

這支腳本用「模擬的分鐘級GPS座標軌跡」（不是真實資料，這台機器目前沒有
任何真實的即時定位資料來源）示範這個即時判斷邏輯實際運作起來會長什麼
樣子，重用既有的`nearby_safety_landmarks_from_point()`／`haversine_km()`。

跟現有GMM日模型的關係：這是一層獨立、互補的即時檢查，不是要取代GMM——
GMM看的是「一整天的彙總數字看起來合不合理」，這裡看的是「現在這一刻，
人在哪裡，跟平常/安全地標比起來遠不遠、待了多久」，兩者判斷的問題不
一樣，應該同時存在，不是二選一。

⚠️ 第一版只有「單一時間門檻（離家超過60分鐘才通知）」，討論後發現這樣
不夠好：門檻設太長，真的走失時反應太慢；設太短，正常去一個沒去過的地方
坐坐也會很快跳警示，家屬容易疲乏。改成分級、漸進的做法，不是單一時間點
才觸發：

1. 離家很近（100公尺內）／在平常會去的地方附近／在安全地標附近——正常，
   不用擔心。
2. 不是熟悉地點，但距離還不算遠（<1.5公里）——正常，先不特別留意
   （太近的話，就算待久一點，也不一定有問題，例如在附近新開的店坐坐）。
3. 不是熟悉地點、距離達1.5公里以上，看在外時間落在哪一級（門檻是每位
   長者自己的日常基準算出來的，見下方「時間門檻個人化」，不是全部人
   共用同一組數字）：
   - 在「合理緩衝」門檻內——正常，給合理時間，很多正常外出一開始也會
     經過不熟悉的路段。
   - 超過「合理緩衝」、還沒到「觀察中→警示」門檻——標記「觀察中」，
     顯示在家屬平台上，但不強制推播打擾，家屬可以自己選要不要點進去看。
   - 超過「觀察中→警示」門檻——推播即時通知。
4. 距離特別遠（≥3公里）——不用等時間條件也到，直接推播即時通知，因為
   這麼快就到那麼遠的地方，已經超出正常步行外出的合理範圍（例如被載去
   陌生的地方），時間拖越久風險越高，不應該還在等時間門檻。這條距離
   門檻目前沒有個人化，全部人共用同一個3公里，見下方限制說明。

⚠️ 時間門檻個人化（2026-09-14討論後補上）：原本EARLY_GRACE_MINUTES／
WATCH_TO_ALERT_MINUTES（20/40分鐘）是全部長者共用同一組固定數字——平常
就習慣在外久待的長者會永遠超標、瘋狂觸發不必要的推播；平常在外時間
很短的長者，門檻又太寬鬆。現在借用`common.personalize_realtime_
thresholds()`，依每位長者自己的max_stay_minutes日常基準（訓練GMM時
順便算出來的normal_stats，見common.compute_normal_stats()）算出個人化
的門檻，見`model/demo_realtime_location_check.py`情境六：同一條「陌生
地點待50分鐘」的軌跡，換一位平常本來就習慣久待的長者（E005：合理緩衝
60分鐘、觀察中→警示120分鐘）再跑一次，全程只到「觀察中」，不會升級成
警示，跟門檻較窄的E001（40/80分鐘）在同一時間點就已經觸發警示不同。
沒有個人模型（例如剛加入系統、資料還不夠）時，退回原本的固定20/40
分鐘當保底，不影響冷啟動期間的行為，見`check_realtime_location()`。

⚠️ 這是概念驗證，不是可以直接上線的完整功能：
- GPS軌跡是用起點/終點座標內插模擬出來的假資料，不是真實的手機GPS訊號，
  真實訊號會有雜訊、訊號漂移、室內定位不準這些問題，這裡完全沒有處理。
- 時間門檻雖然已經依個人日常基準調整，但「用mean+1個標準差當watch_to_
  alert門檻」「上下限20~120分鐘」「合理緩衝抓門檻的一半」這幾個算法
  本身，都是討論後假設出來的做法，沒有真實資料驗證過；1.5公里／3公里
  這兩個距離門檻更是完全沒有個人化，全部人共用同一組固定數字，之後都
  要依實際使用情況調整。
- 只展示「檢查邏輯」本身，沒有串接真實的即時資料流／推播機制，正式要
  做，還需要手機App/GPS裝置端配合，才有真實座標可以餵進來，這需要team
  另外評估要不要投入這塊基礎建設。

⚠️ 2026-09-07討論後補上的限制與對策（其中「登記後放寬時間門檻」的做法已於2026-10-27改成獨立的登記確認關卡，見下方新段落）：即時判斷跟改期抑制（見
common.suppress_risk_for_familiar_routine()）需要的資訊在時間軸上是矛盾
的——改期抑制要拿一整天彙總完的數字才能判斷「這比較像哪一種情境」，
行程走到一半時這個資訊根本還不存在，所以即時判斷沒辦法套用那套邏輯，
這是結構限制，不是忘記接。能在事前就知道、因此能在即時判斷當下就用
上的，只有「家屬登記」（common.load_registered_reschedules()）——因為
登記是提前做的，不用等行程走完。這裡加了is_registered這個參數：今天
有登記時，放寬時間門檻（給更長的緩衡期、更晚才升級成警示），但不會
整個關掉即時檢查，也不會影響「距離特別遠直接推播」這條——登記解釋的
是「今天可能會去不熟悉的地方」，不是「不管多遠、多快都不用擔心」，
兩者是不同的事。沒有登記、系統事前不知道的改期，即時系統只能照原本
門檻正常升級警示，沒辦法事先分辨，只能靠事後的每日摘要（見
llm_daily_summary.py）補充說明「事後看起來只是換一天做平常會做的事」，
即時系統天生做不到「不誤報」，只能做到「誤報後盡快事後澄清」。

⚠️ 2026-10-27依主管討論改版：家屬登記不再於「算等級」時放寬門檻（已移除
REGISTERED_GRACE_MULTIPLIER），改成插在「即時等級」與「觸發推播」之間的獨立確認
關卡，發通知前先雙重確認。流程：即時等級 → 登記確認 → 超過門檻觸發 → 發通知。
確認結果三種（寫進realtime_alerts的registration_check欄位）：
  1. 無登記：照常觸發。
  2. 一致已抑制：登記內容與當下位置、出門時間對得上，不推播，通知紀錄留一筆「已抑制」。
  3. 不一致仍通知：登記對不上，照常推播，並依ANNOTATE_MISMATCH_IN_NOTIFICATION加註。
登記查詢是「發通知當下才查最新登記」，不是一天開始時的快照，所以一天過了一半才登記
的也查得到（registration_effective_minute示範）。通知已經推播出去之後才登記、且內容
一致時，不能追回，改為補發更正（見run_scenario）。
暫定假設（待主管確認，各有一個開關常數）：只有「推播警示」要過關卡，「觀察中」不發
通知所以不用；離家≥3公里快速通道預設不經確認（FAST_TRACK_REQUIRES_REGISTRATION_CHECK）。

執行方式：
    python model/demo_realtime_location_check.py
"""

import sys
from pathlib import Path

import joblib
import pandas as pd
from db_access import DB_PATH, load_daily_dataframe  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    HOME_COORDS,
    PLACE_OFFSETS,
    get_place_coord,
    haversine_km,
    load_registered_reschedules,
    nearby_safety_landmarks_from_point,
    personalize_far_distance_km,
    personalize_realtime_thresholds,
)
from cold_start_type_db import get_type_priority  # noqa: E402
from type_profile import make_type_profile  # noqa: E402
from population_profiles import POPULATION_RANGES  # noqa: E402

DATA_PATH = DB_PATH  # 每日特徵與模擬答案改放 cares.db
PERSONAL_MODEL_DIR = Path("models")

FAMILIAR_PLACE_RADIUS_KM = 0.3
SAFETY_LANDMARK_RADIUS_KM = 0.5
UNFAMILIAR_CONCERN_DISTANCE_KM = 1.5  # 不熟悉地點要達到這個距離，才開始起算觀察/警示的時間
FAR_DISTANCE_FAST_TRACK_KM = 3.0  # 預設／下限；2026-10-27起每位長者有個人化距離（見common.personalize_far_distance_km()），沒給時才退回這個值。 距離特別遠時，不等時間條件，直接推播（不管有沒有登記都適用，見下方說明）
EARLY_GRACE_MINUTES = 20  # 這段時間內即使在不熟悉地點也不通知，給合理緩衝
WATCH_TO_ALERT_MINUTES = 40  # 超過這個時間才從「觀察中」升級成「推播警示」
CHECK_INTERVAL_MINUTES = 5  # 每幾分鐘模擬檢查一次，不用每一分鐘都查，示範用夠了

# 家屬登記確認關卡的暫定設定（2026-10-27，待主管確認）。
# 快速通道（離家≥3公里）要不要也先過登記確認：預設不經確認，維持原本「登記不能蓋掉
# 安全硬規則」的精神；改成True就會讓登記一致的快速通道警示也被抑制。
FAST_TRACK_REQUIRES_REGISTRATION_CHECK = False
# 登記對不上、仍推播時，通知文字要不要加註「家屬有登記改期但內容對不上」。
ANNOTATE_MISMATCH_IN_NOTIFICATION = True


def compute_activity_radii_km(elder_id: str, dataframe: pd.DataFrame) -> list[float]:
    """每個正常日離家最遠的距離（公里）。

    ⚠️ 這是合成資料的替身：用visited_places的地點座標估算，並用合成標籤
    expected_label挑出正常日。正式上線改成從gps_points（實際GPS）算每天離家最遠距離，
    並用predicted_label挑正常日。
    """

    home = HOME_COORDS.get(elder_id, (25.0, 121.5))
    user_rows = dataframe[dataframe["elder_id"] == elder_id]
    if "expected_label" in user_rows.columns:
        user_rows = user_rows[user_rows["expected_label"] == "normal"]

    radii = []
    for record in user_rows["visited_places"]:
        places = [p for p in str(record).split(" → ") if p != "陌生地點"]
        radii.append(max([haversine_km(*get_place_coord(elder_id, p), *home) for p in places] + [0.0]))

    return radii


def lookup_type_priority(elder_id: str) -> dict | None:
    """從型態優先序資料庫讀這位長者的前3名型態；查無資料或資料庫不存在時回傳None。"""

    try:
        profile = get_type_priority(elder_id)
    except Exception:  # noqa: BLE001 - demo：資料庫還沒建好時不要整支示範壞掉
        return None

    return profile["type_profile"] if profile else None


def build_familiar_place_coords(elder_id: str, dataframe: pd.DataFrame) -> list[tuple[float, float]]:
    """從這位長者的歷史資料裡，整理出「平常會去的地方」的座標清單（排除陌生地點）。"""

    visited = set()
    for record in dataframe[dataframe["elder_id"] == elder_id]["visited_places"]:
        visited.update(str(record).split(" → "))

    visited.discard("陌生地點")

    return [get_place_coord(elder_id, place) for place in visited]


def interpolate_trace(waypoints: list[tuple[tuple[float, float], int]]) -> list[tuple[int, float, float]]:
    """把「幾個關鍵地點＋預估要花幾分鐘」的路線，內插成分鐘級的座標軌跡。

    waypoints：[(座標, 從上一站走到這一站要幾分鐘), ...]，第一站的分鐘數不使用。
    回傳：[(第幾分鐘, lat, lng), ...]
    """

    trace = [(0, *waypoints[0][0])]
    elapsed = 0

    for (start_coord, _), (end_coord, minutes) in zip(waypoints, waypoints[1:]):
        lat1, lng1 = start_coord
        lat2, lng2 = end_coord

        for step in range(1, minutes + 1):
            ratio = step / minutes
            lat = lat1 + (lat2 - lat1) * ratio
            lng = lng1 + (lng2 - lng1) * ratio
            trace.append((elapsed + step, lat, lng))

        elapsed += minutes

    return trace


def check_realtime_location(
    elder_id: str,
    lat: float,
    lng: float,
    minutes_away_from_home: int,
    familiar_coords: list[tuple[float, float]],
    normal_stats: dict | None = None,
    far_distance_km: float | None = None,
) -> dict:
    """對「現在這一刻」的座標做一次即時檢查，回傳分級結果。

    tier："normal"（正常）／"watch"（觀察中，只顯示在平台不推播）／
    "alert"（推播即時通知）。

    家屬登記不在這個函式處理（2026-10-27改版）：這裡只負責算等級，登記改在
    confirm_registration_before_trigger()，於等級要觸發推播前再確認。

    normal_stats：這位長者的個人日常基準（train.py算出來、存在
    models/{elder_id}_model.pkl裡的normal_stats，見
    common.compute_normal_stats()）。有給的話，時間門檻會用
    common.personalize_realtime_thresholds()依這個人自己的日常習慣調整
    （見該函式docstring），不再是所有人共用同一組20/40分鐘；沒給、或
    這位長者還沒有個人模型（例如剛加入系統、資料還不夠）時，退回下面
    寫死的EARLY_GRACE_MINUTES／WATCH_TO_ALERT_MINUTES當保底，不影響
    冷啟動期間的行為。
    """

    home_lat, home_lng = HOME_COORDS.get(elder_id, (25.0, 121.5))
    distance_from_home = haversine_km(lat, lng, home_lat, home_lng)
    # 快速通道的離家距離：個人化的值（common.personalize_far_distance_km()），沒給時用預設3公里
    far_distance_km = far_distance_km if far_distance_km is not None else FAR_DISTANCE_FAST_TRACK_KM

    if distance_from_home <= FAMILIAR_PLACE_RADIUS_KM:
        return {"tier": "normal", "status": "在家附近", "distance_from_home_km": round(distance_from_home, 2)}

    nearest_familiar_km = min(
        (haversine_km(lat, lng, c_lat, c_lng) for c_lat, c_lng in familiar_coords),
        default=float("inf"),
    )

    if nearest_familiar_km <= FAMILIAR_PLACE_RADIUS_KM:
        return {
            "tier": "normal",
            "status": "在平常會去的地方附近",
            "distance_from_home_km": round(distance_from_home, 2),
        }

    # ⚠️ 2026-09-07發現並修正：「距離特別遠直接推播」這條規則以前排在安全
    # 地標檢查之後，代表只要現在的座標剛好落在任一安全地標（警察局／老福
    # 機構／日照中心）附近，不管距離家多遠，都會被判定「正常、風險較低」，
    # 直接跳過距離快速通道——但這個地標檢查只是「離現在的座標近不近」，
    # 純屬巧合（不代表長者真的去了那個機構），不應該讓一個巧合的軟性安心
    # 訊號，蓋掉「離家很遠、應該提高警覺」這條硬規則，這跟批次版「安全
    # 硬規則優先權最高，任何信號都不能蓋掉」的設計原則矛盾（見
    # common.suppress_risk_for_familiar_routine()／
    # suppress_risk_for_registered_reschedule()的同類設計）。已經把「距離
    # 特別遠」的判斷移到安全地標檢查之前，確保這條硬規則優先權最高。
    if distance_from_home >= far_distance_km:
        return {
            "tier": "alert",
            "status": (
                f"⚠️ 即時警示（距離提早觸發）：距離家已達{distance_from_home:.2f}公里（這位長者的快速通道距離{far_distance_km:g}公里），"
                f"超出正常步行外出範圍，不等時間條件直接通知（就算附近剛好有安全"
                f"地標，也不能讓這個巧合蓋掉距離過遠的警訊）"
            ),
            "distance_from_home_km": round(distance_from_home, 2),
            "is_fast_track": True,
        }

    nearby_landmarks = nearby_safety_landmarks_from_point(
        lat, lng, max_km=SAFETY_LANDMARK_RADIUS_KM, limit_per_category=1
    )

    if nearby_landmarks:
        nearest = nearby_landmarks[0]
        return {
            "tier": "normal",
            "status": f"不是熟悉地點，但在安全地標「{nearest['name']}」附近（{nearest['distance_km']}公里），風險較低",
            "distance_from_home_km": round(distance_from_home, 2),
        }

    if distance_from_home < UNFAMILIAR_CONCERN_DISTANCE_KM:
        return {
            "tier": "normal",
            "status": f"不是熟悉地點，但距離不遠（{distance_from_home:.2f}公里），先不特別留意",
            "distance_from_home_km": round(distance_from_home, 2),
        }

    # 不熟悉、距離達1.5公里以上，看在外時間落在哪一級——時間門檻優先用
    # 這位長者自己的日常基準個人化（見common.personalize_realtime_
    # thresholds()），沒有個人模型可用時才退回全部人共用的固定門檻。
    personalized = personalize_realtime_thresholds(normal_stats) if normal_stats is not None else None

    if personalized is not None:
        early_grace, watch_to_alert = personalized
        threshold_note = "，門檻已依個人日常基準調整"
    else:
        early_grace, watch_to_alert = EARLY_GRACE_MINUTES, WATCH_TO_ALERT_MINUTES
        threshold_note = ""

    if minutes_away_from_home < early_grace:
        tier, note = "normal", f"在合理緩衝時間內，先不通知"
    elif minutes_away_from_home < watch_to_alert:
        tier, note = "watch", f"標記「觀察中」，顯示在家屬平台，不強制推播"
    else:
        tier, note = "alert", f"⚠️ 即時警示：推播通知給家屬"

    return {
        "tier": tier,
        "status": (
            f"{note}（距離家{distance_from_home:.2f}公里、離家{minutes_away_from_home}分鐘"
            f"，門檻{early_grace:.0f}/{watch_to_alert:.0f}分鐘{threshold_note}）"
        ),
        "distance_from_home_km": round(distance_from_home, 2),
    }


def check_realtime_registration_consistency(
    elder_id: str,
    lat: float,
    lng: float,
    departure_hour: float | None,
    registered_info: dict,
) -> tuple[bool, str]:
    """即時版的登記內容一致性比對（批次版是common.check_reschedule_consistency()）。

    批次版比對的是一整天的visited_places與departure_hour，行程走到一半時還不存在，
    所以即時版改比對「現在的座標」與「出門時間」。只比對家屬有填的欄位，沒填的視為
    沒登記到那麼細，一律當作一致（與批次版相同的寬鬆原則）。

    expected_place：登記地點若在PLACE_OFFSETS裡查得到座標，要求現在的位置離它不超過
    FAMILIAR_PLACE_RADIUS_KM；查不到座標（地點名稱系統不認識）時無法比對，跳過這項。
    expected_time_window：比對出門時間是否落在區間內，格式錯誤時跳過。
    """

    reasons = []

    expected_place = str(registered_info.get("expected_place", "")).strip()
    if expected_place and expected_place in PLACE_OFFSETS:
        place_lat, place_lng = get_place_coord(elder_id, expected_place)
        distance = haversine_km(lat, lng, place_lat, place_lng)
        if distance > FAMILIAR_PLACE_RADIUS_KM:
            reasons.append(f"登記說會去「{expected_place}」，但目前位置距離該地點{distance:.2f}公里")

    expected_window = str(registered_info.get("expected_time_window", "")).strip()
    if expected_window and "-" in expected_window and departure_hour is not None:
        try:
            start_str, end_str = expected_window.split("-", 1)
            start_hour, end_hour = float(start_str), float(end_str)
        except ValueError:
            pass
        else:
            if not (start_hour <= departure_hour <= end_hour):
                reasons.append(
                    f"登記說預期{start_str}~{end_str}點出門，但實際出門時間是{departure_hour}點"
                )

    return (len(reasons) == 0, "；".join(reasons))


def confirm_registration_before_trigger(
    elder_id: str,
    result: dict,
    lat: float,
    lng: float,
    departure_hour: float | None,
    registered_info: dict | None,
) -> dict:
    """登記確認關卡：插在「即時等級」與「觸發推播」之間（2026-10-27依主管討論新增）。

    只處理等級為alert、即將推播的情況；registered_info是「發通知當下查到的最新登記」
    （None代表當下沒有登記），不是一天開始時的快照。

    回傳：
      registration_check：無登記／一致已抑制／不一致仍通知／快速通道略過
      should_notify：True才觸發推播
      note：要加在通知文字後面的說明（沒有時為空字串）
    """

    if result.get("is_fast_track") and not FAST_TRACK_REQUIRES_REGISTRATION_CHECK:
        return {"registration_check": "快速通道略過", "should_notify": True, "note": ""}

    if registered_info is None:
        return {"registration_check": "無登記", "should_notify": True, "note": ""}

    is_consistent, reason = check_realtime_registration_consistency(
        elder_id, lat, lng, departure_hour, registered_info
    )

    if is_consistent:
        return {"registration_check": "一致已抑制", "should_notify": False, "note": ""}

    note = f"（家屬有登記今天改期，但內容對不太起來：{reason}）" if ANNOTATE_MISMATCH_IN_NOTIFICATION else ""
    return {"registration_check": "不一致仍通知", "should_notify": True, "note": note}


SAVE_DATE: str | None = None   # 由命令列 --save-db YYYY-MM-DD 設定


def _save_alert(save_date, elder_id, departure_hour, minute, tier, result, registration_check):
    """示範用：把一次即時警示寫進 realtime_alerts（save_date 為 None 時不寫）。"""
    if not save_date:
        return
    from db_access import save_realtime_alert
    total = int(round(((departure_hour if departure_hour is not None else 8.0) * 60) + minute))
    save_realtime_alert(
        elder_id, save_date, f"{save_date} {total // 60:02d}:{total % 60:02d}:00", tier,
        result.get("distance_from_home_km", 0.0), result["status"], registration_check)


def run_scenario(
    elder_id: str,
    label: str,
    waypoints: list[tuple[tuple[float, float], int]],
    familiar_coords,
    normal_stats: dict | None = None,
    registered_info: dict | None = None,
    registration_effective_minute: int = 0,
    departure_hour: float | None = 8.8,
    far_distance_km: float | None = None,
    save_date: str | None = None,
) -> None:
    """跑一條模擬軌跡。

    save_date：給日期（YYYY-MM-DD）就把觀察中／推播警示寫進資料庫 realtime_alerts（預設不寫，免得示範資料混進去）。

    registered_info：這天家屬登記的內容（None＝沒登記）。registration_effective_minute：
    登記是從第幾分鐘起才查得到，0＝一天開始前就登記好；大於0＝一天過了一半才登記。
    """

    save_date = save_date or SAVE_DATE
    print("\n" + "=" * 78)
    print(f"長者：{elder_id}　情境：{label}")
    print("=" * 78)

    trace = interpolate_trace(waypoints)
    home_coord = HOME_COORDS.get(elder_id, (25.0, 121.5))

    watched = False
    pushed_minute = None
    suppressed = False
    corrected = False

    for minute, lat, lng in trace:
        if minute % CHECK_INTERVAL_MINUTES != 0:
            continue

        # 離家時間：用跟家的距離判斷目前是不是還在外面，簡化處理
        distance_from_home_now = haversine_km(lat, lng, *home_coord)
        minutes_away = minute if distance_from_home_now > FAMILIAR_PLACE_RADIUS_KM else 0

        result = check_realtime_location(
            elder_id, lat, lng, minutes_away, familiar_coords, normal_stats, far_distance_km
        )
        print(f"第{minute:>3}分鐘：{result['status']}")

        # 發通知當下才查最新登記（還沒到登記時間點就查不到）
        known_registration = (
            registered_info if registered_info is not None and minute >= registration_effective_minute else None
        )

        if result["tier"] == "watch" and not watched:
            print(f"\n>>> 在第{minute}分鐘轉為「觀察中」，家屬平台上看得到，但先不推播打擾（不經登記確認）<<<\n")
            watched = True
            _save_alert(save_date, elder_id, departure_hour, minute, "觀察中", result, None)

        if result["tier"] == "alert" and pushed_minute is None:
            gate = confirm_registration_before_trigger(
                elder_id, result, lat, lng, departure_hour, known_registration
            )
            if gate["should_notify"]:
                pushed_minute = minute
                suppressed = False
                print(
                    f"\n>>> 登記確認：{gate['registration_check']}；在第{minute}分鐘觸發即時推播"
                    f"{gate['note']} <<<\n"
                )
                _save_alert(save_date, elder_id, departure_hour, minute, "推播警示", result, gate["registration_check"])
            elif not suppressed:
                suppressed = True
                print(f"\n>>> 登記確認：{gate['registration_check']}；第{minute}分鐘的警示不推播，通知紀錄留一筆「已抑制」 <<<\n")
                _save_alert(save_date, elder_id, departure_hour, minute, "推播警示", result, gate["registration_check"])

        # 通知已經推播出去之後才登記：追不回，登記一致時改為補發更正
        if (
            pushed_minute is not None
            and not corrected
            and registered_info is not None
            and minute >= registration_effective_minute > pushed_minute
        ):
            is_consistent, _ = check_realtime_registration_consistency(
                elder_id, lat, lng, departure_hour, registered_info
            )
            if is_consistent:
                print(f"\n>>> 第{minute}分鐘查到家屬剛登記、內容一致，但第{pushed_minute}分鐘已推播，補發更正通知 <<<\n")
                corrected = True

    if pushed_minute is None and suppressed:
        print("\n（全程警示被登記確認抑制，沒有推播）")
    elif pushed_minute is None and not watched:
        print("\n（全程維持正常，沒有轉為觀察中或警示）")
    elif pushed_minute is None:
        print("\n（全程最高只到「觀察中」，沒有升級成推播警示）")


def main() -> None:
    global SAVE_DATE
    if "--save-db" in sys.argv:
        SAVE_DATE = sys.argv[sys.argv.index("--save-db") + 1]
        print(f"（--save-db：這次的觀察中／推播警示會寫進資料庫 realtime_alerts，日期 {SAVE_DATE}）")
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"找不到{DATA_PATH}（請先跑 python convert.py）")

    dataframe = load_daily_dataframe()
    elder_id = "E001"
    familiar_coords = build_familiar_place_coords(elder_id, dataframe)
    home_coord = HOME_COORDS[elder_id]

    personal_model_path = PERSONAL_MODEL_DIR / f"{elder_id}_model.pkl"
    normal_stats = joblib.load(personal_model_path)["normal_stats"] if personal_model_path.exists() else None
    if normal_stats is not None:
        early_grace, watch_to_alert = personalize_realtime_thresholds(normal_stats)
        print(
            f"{elder_id}的個人化即時門檻：合理緩衝{early_grace:.0f}分鐘、"
            f"觀察中→警示{watch_to_alert:.0f}分鐘（依max_stay_minutes個人基準算出，"
            f"取代全部人共用的{EARLY_GRACE_MINUTES}/{WATCH_TO_ALERT_MINUTES}分鐘固定門檻）"
        )
    else:
        print(f"（找不到{personal_model_path}，{elder_id}沒有個人模型，這次示範改用固定門檻——請先跑 python model/train.py）")

    registered_reschedules = load_registered_reschedules()

    # 快速通道離家距離個人化（2026-10-27）：資料夠就依活動範圍，不夠就依型態優先序起始值
    radii = compute_activity_radii_km(elder_id, dataframe)
    far_km, far_reason = personalize_far_distance_km(lookup_type_priority(elder_id), POPULATION_RANGES, radii)
    print(f"{elder_id}的快速通道離家距離：{far_km:g}公里——{far_reason}")
    print(f"家屬登記的改期紀錄，共{len(registered_reschedules)}筆（用來示範情境四的登記/未登記對照）")
    print(f"{elder_id}平常會去的地方，共{len(familiar_coords)}個熟悉座標點（含家、市場、診所...等）")

    # 情境一：正常外出，去平常會去的市場，來回1小時
    market_coord = get_place_coord(elder_id, "市場")
    run_scenario(
        elder_id,
        "正常外出（去平常會去的市場）",
        [(home_coord, 0), (market_coord, 20), (home_coord, 20)],
        familiar_coords,
        normal_stats=normal_stats,
        far_distance_km=far_km,
    )

    # 情境二：走到陌生地點，且待了很久——現有共用的「陌生地點」座標刻意離家較遠
    # （約2公里多），會先經過「觀察中」再升級成「警示」，展示漸進式的分級
    unfamiliar_coord = get_place_coord(elder_id, "陌生地點")
    run_scenario(
        elder_id,
        "異常外出（走到陌生地點，且待了超過1小時，展示分級升級過程）",
        [(home_coord, 0), (unfamiliar_coord, 50), (unfamiliar_coord, 30)],
        familiar_coords,
        normal_stats=normal_stats,
        far_distance_km=far_km,
    )

    # 情境三：很快就到很遠的陌生地方（模擬被載去外縣市），展示距離提早觸發
    # ——不用等到40分鐘的時間門檻，距離一達標就直接推播
    far_lat = home_coord[0] + 0.050
    far_lng = home_coord[1] + 0.045
    run_scenario(
        elder_id,
        "快速到很遠的陌生地點（模擬搭車，展示距離提早觸發，不等時間門檻）",
        [(home_coord, 0), ((far_lat, far_lng), 15), ((far_lat, far_lng), 10)],
        familiar_coords,
        normal_stats=normal_stats,
        far_distance_km=far_km,
    )

    # 情境四：登記確認關卡的四種結果（同一條「陌生地點、待很久」軌跡，延長到100分鐘
    # 讓警示確實觸發）。登記資料取自data/registered_reschedules.csv。
    # 共用的「陌生地點」座標剛好落在安全地標旁會被判為風險較低，這裡改用離家約2公里、
    # 附近沒有安全地標的點，才會讓警示確實走到推播。
    far_unfamiliar_coord = (home_coord[0], home_coord[1] - 0.02)
    long_trace = [(home_coord, 0), (far_unfamiliar_coord, 50), (far_unfamiliar_coord, 50)]

    run_scenario(
        elder_id,
        "四-1 無登記（照常觸發推播）",
        long_trace,
        familiar_coords,
        normal_stats=normal_stats,
        far_distance_km=far_km,
    )

    note_only = registered_reschedules.get((elder_id, "2026-10-03"))
    run_scenario(
        elder_id,
        "四-2 一天開始前就登記，內容只有文字備註（沒填地點／時間，視為一致）→ 抑制",
        long_trace,
        familiar_coords,
        normal_stats=normal_stats,
        far_distance_km=far_km,
        registered_info=note_only,
    )

    mismatch_entry = registered_reschedules.get((elder_id, "2026-10-26"))
    run_scenario(
        elder_id,
        "四-3 登記說下午去診所，實際早上8.8點出門、人在陌生地點 → 對不上，仍推播並加註",
        long_trace,
        familiar_coords,
        normal_stats=normal_stats,
        far_distance_km=far_km,
        registered_info=mismatch_entry,
    )

    run_scenario(
        elder_id,
        "四-4 一天過了一半（第60分鐘）才登記，警示還沒推播 → 發通知前查到，抑制",
        long_trace,
        familiar_coords,
        normal_stats=normal_stats,
        far_distance_km=far_km,
        registered_info=note_only,
        registration_effective_minute=60,
    )

    run_scenario(
        elder_id,
        "四-5 警示推播後（第90分鐘）家屬才登記 → 追不回，補發更正",
        long_trace,
        familiar_coords,
        normal_stats=normal_stats,
        far_distance_km=far_km,
        registered_info=note_only,
        registration_effective_minute=90,
    )

    print(
        "\n提醒：情境四的登記資料是借用registered_reschedules.csv裡既有的示範列來展示"
        "各種結果，不代表那些日期實際跑出這些軌跡。"
    )

    # 情境五：驗證「距離特別遠直接推播」的優先權有沒有被安全地標檢查蓋掉
    # （2026-09-07發現並修正的問題）。這個座標是從data/safety_landmarks_
    # userdata.json裡實際挑出來的真實地標（新北市私立智英老人長期照護
    # 中心），刻意選一個離家剛好超過FAR_DISTANCE_FAST_TRACK_KM（3公里）
    # 的地標——這代表長者現在的位置剛好落在這個機構的門口，但這是純屬
    # 巧合（不是長者真的去了那裡），修正前的版本會因為「在安全地標附近」
    # 就判定正常、完全不會觸發距離警示；修正後距離規則優先，一樣會警示。
    landmark_lat, landmark_lng = 25.030862, 121.442913
    run_scenario(
        elder_id,
        "快速到很遠的陌生地點，且剛好落在一個真實安全地標附近（驗證距離規則"
        "優先權沒有被安全地標檢查蓋掉，見code注解2026-09-07的修正）",
        [(home_coord, 0), ((landmark_lat, landmark_lng), 15), ((landmark_lat, landmark_lng), 10)],
        familiar_coords,
        normal_stats=normal_stats,
        far_distance_km=far_km,
    )

    # 情境七：快速通道離家距離個人化。同一條「很快到離家約4公里」的軌跡，新帳號依型態
    # 起始值不同（居家少外出型≈3公里、市場採買型≈5公里）；活動範圍大的人門檻也跟著拉高。
    print("\n" + "=" * 78)
    print("情境七：快速通道離家距離個人化（3~5公里起始，之後依活動範圍調整，夾在3~10公里）")
    print("=" * 78)
    examples = [
        ("新帳號，居家少外出型為主", make_type_profile([{"type": "居家少外出型", "weight": 1.0}]), None),
        ("新帳號，E003型態（市場採買0.6／規律散步0.3／居家0.1）", lookup_type_priority("E003"), None),
        ("新帳號，市場採買型為主", make_type_profile([{"type": "市場採買型", "weight": 1.0}]), None),
        ("30天資料，離家最遠常在4公里左右", make_type_profile([{"type": "居家少外出型", "weight": 1.0}]), [4.0] * 30),
        ("30天資料，活動範圍很小（0.5公里）", [{"type": "市場採買型", "weight": 1.0}], [0.5] * 30),
        ("30天資料，活動範圍很大（8公里）", [{"type": "市場採買型", "weight": 1.0}], [8.0] * 30),
    ]
    for name, priority, example_radii in examples:
        km, reason = personalize_far_distance_km(priority, POPULATION_RANGES, example_radii)
        print(f"- {name}：{km:g}公里（{reason}）")

    four_km_coord = (home_coord[0], home_coord[1] + 0.04)
    four_km_trace = [(home_coord, 0), (four_km_coord, 15), (four_km_coord, 10)]
    for far_value, tag in ((3.0, "起始3公里"), (5.0, "起始5公里")):
        run_scenario(
            elder_id,
            f"很快到離家約4公里的地方，快速通道距離{tag}",
            four_km_trace,
            familiar_coords,
            normal_stats=normal_stats,
            far_distance_km=far_value,
        )

    # 情境六：同一條「陌生地點、待50分鐘」的軌跡，換一位平常本來就習慣久待
    # 的長者（E005）再跑一次，對照門檻個人化前後的差異——如果沒有個人化，
    # 兩人會用同一組20/40分鐘門檻，E005平常待更久是他的日常習慣，卻會被
    # 當成跟E001一樣的異常程度，天天觸發警示、家屬很快疲乏；個人化之後，
    # E005自己的門檻會依他的日常基準拉高，同樣50分鐘不一定會被判定異常。
    other_elder_id = "E005"
    other_model_path = PERSONAL_MODEL_DIR / f"{other_elder_id}_model.pkl"

    if other_model_path.exists() and other_elder_id in HOME_COORDS:
        other_normal_stats = joblib.load(other_model_path)["normal_stats"]
        other_early_grace, other_watch_to_alert = personalize_realtime_thresholds(other_normal_stats)
        print(
            f"\n（對照組：{other_elder_id}的個人化即時門檻：合理緩衝"
            f"{other_early_grace:.0f}分鐘、觀察中→警示{other_watch_to_alert:.0f}分鐘"
            f"——比{elder_id}的{early_grace:.0f}/{watch_to_alert:.0f}分鐘更寬，"
            f"因為{other_elder_id}平常本來就習慣待更久）"
        )

        other_home_coord = HOME_COORDS[other_elder_id]
        other_familiar_coords = build_familiar_place_coords(other_elder_id, dataframe)
        other_unfamiliar_coord = get_place_coord(other_elder_id, "陌生地點")

        run_scenario(
            other_elder_id,
            f"跟{elder_id}情境二一模一樣的軌跡（陌生地點待50分鐘），換成{other_elder_id}"
            "，展示門檻個人化後同樣的行為可能不會被判定異常",
            [(other_home_coord, 0), (other_unfamiliar_coord, 50), (other_unfamiliar_coord, 30)],
            other_familiar_coords,
            normal_stats=other_normal_stats,
        )
    else:
        print(f"\n（找不到{other_model_path}，跳過情境六的跨長者門檻個人化對照）")


if __name__ == "__main__":
    main()
