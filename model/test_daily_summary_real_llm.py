"""真實 LLM 測試（會呼叫 OpenAI API、會計費；最多 6 個案例、每案最多 2 次呼叫＝最多 12 次）。

用法（PowerShell，training_data 根目錄）：
    $env:OPENAI_API_KEY = "你的金鑰"
    python model/test_daily_summary_real_llm.py
沒有金鑰或沒裝 openai 時，會明確印出「未執行真實 LLM 測試」並以非 0 結束，不會把 mock 當成通過。
案例用合成資料直接建立 context，不讀、不寫資料庫。通過標準：source 為 llm（通過自動驗證）。
文字品質（自然度、語氣）仍需人工閱讀判斷。
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pandas as pd  # noqa: E402

import llm_daily_summary as L  # noqa: E402
from llm_client import _get_api_key  # noqa: E402

FEATS = ["departure_hour", "total_distance_km", "max_stay_minutes", "route_deviation_m", "unknown_location_count", "outdoor_duration_minutes"]
STATS = {"mean": pd.Series([9.7, 2.8, 66, 94, 0, 140], index=FEATS, dtype=float), "std": pd.Series([2.0, 1.0, 25, 30, 1e-6, 40], index=FEATS, dtype=float)}
ALERT = {("E003", "2026-10-29"): {"alert_time": "09:10", "distance_from_home_km": "4.78", "reason": "距離提早觸發"}}


def row(**kw):
    base = dict(elder_id="E003", date="2026-10-28", risk_level="正常", predicted_label="normal", departure_hour=6.2, total_distance_km=2.3,
                max_stay_minutes=40, route_deviation_m=94, unknown_location_count=0, outdoor_duration_minutes=130,
                visited_places="家 → 公園 → 早餐店 → 家", consecutive_abnormal_days=0, registered_reschedule=False)
    base.update(kw)
    return pd.Series(base)


ABN = dict(predicted_label="abnormal", predicted_scenario="停留過久", scenario_confidence=0.8)
CASES = [
    ("正常日（出門時間偏早）", row(), None, None),
    ("高風險＋即時警示", row(date="2026-10-29", risk_level="高風險", unknown_location_count=1, route_deviation_m=4208, total_distance_km=14.5,
                       outdoor_duration_minutes=55, max_stay_minutes=10, visited_places="家 → 陌生地點 → 家", consecutive_abnormal_days=1, **ABN),
     ALERT, {"notification_status": "sent"}),
    ("低風險", row(risk_level="低風險", total_distance_km=0.8, **ABN), None, None),
    ("連續異常達升級條件", row(risk_level="高風險", max_stay_minutes=150, consecutive_abnormal_days=3, **ABN), None, None),
    ("疑似熟悉例行活動", row(risk_level="低風險", max_stay_minutes=140, familiar_routine_suspected=True, **ABN), None, None),
    ("定位資料不足", row(), None, {"data_quality_status": "insufficient"}),
]

if __name__ == "__main__":
    try:
        import openai  # noqa: F401
        has_key = bool(_get_api_key())
    except ImportError:
        has_key = False
    if not has_key:
        print("未執行真實 LLM 測試：沒有金鑰或沒有安裝 openai（pip install openai）。這不代表測試通過。")
        sys.exit(2)
    calls = passed = 0
    for name, r, alerts, extra in CASES:
        c = L.build_day_context(r, STATS, None, alerts, extra)
        res = L.generate_daily_summary(c)
        calls += len(res["attempts"])
        passed += res["source"] == "llm"
        print("=" * 70)
        print(f"{name}｜來源：{res['model_name']}｜嘗試 {len(res['attempts'])} 次")
        for a in res["attempts"]:
            print(f"   - {a['status']} tokens({a['input_tokens']}/{a['output_tokens']}) {'；'.join(a['violations'])}")
        print(f"摘要（{len(res['summary'])} 字）：{res['summary']}")
    print("=" * 70)
    print(f"真實 LLM 測試：{passed}/{len(CASES)} 案例一次或重試後通過自動驗證；API 呼叫共 {calls} 次。文字品質請人工閱讀。")
    sys.exit(0 if passed == len(CASES) else 1)
