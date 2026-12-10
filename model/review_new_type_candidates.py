"""
疑似第6型態候選名單的審查輔助：LLM找共通模式＋固定公式算range＋LLM給採用建議。

背景（2026-09-17跟主管討論後的設計）：`data/new_type_candidates.csv`
（見`common.log_new_type_candidate()`）會累積`intake_interview.py`判斷出
`is_new_type_candidate=True`的長者。這支程式接手下一步：從這份名單裡找出
「好幾位長者的觀察描述其實在講同一種模式」，算出這個模式對應的行為範圍，
並給出一份要不要正式採用成第6型態的建議——但只到「建議」為止，不會自動
把新型態寫進`population_profiles.py`，真的要不要採用還是由人工看過再手動加。

這裡刻意把整件事拆成3個子任務，只有其中2個交給LLM，中間那個不是：

1. **找共通模式（交給LLM）**：讀`new_type_observation`這些白話描述，判斷
   哪幾位長者其實在講類似的行為模式，本質上是文字分群/摘要，LLM適合做。
2. **算這個模式對應的行為範圍（不交給LLM，用固定公式算）**：拿這幾位長者
   實際累積的GPS資料（`departure_hour`等5個特徵），算出min-max當range。
   不讓LLM看數字去「猜」範圍，原因跟`intake_interview.py`裡「LLM不能自己
   生成型態特徵」是同一個道理：固定公式每次算出來的邏輯一致、可以重現、
   可以驗證；LLM讀一串數字去估區間，沒辦法保證這件事。
3. **要不要正式採用（交給LLM出建議，但人工才能真的套用）**：LLM看步驟1
   的共通模式描述＋步驟2算出來的range，給一份帶理由的建議（適不適合採用、
   有什麼要注意的），但這裡的輸出只是建議文字，**不會**自動寫進
   `population_profiles.py`的`POPULATION_RANGES`——這是個影響之後所有
   符合這個新型態的長者的架構決定，跟主管討論後決定保留人工最後把關這一步，
   不讓LLM或這支程式自動套用。

⚠️ 這是雛形／設計骨架，不是可以直接上線的完整功能：
- 2026-09-22改用OpenAI的API（不是Anthropic／Claude），因為團隊目前拿到
  的是OpenAI金鑰（sk-proj-開頭）。如果沒有安裝`openai`套件、也沒有設定
  `OPENAI_API_KEY`，呼叫真正LLM失敗時會退回`_mock_find_common_patterns()`
  ／`_mock_recommend_adoption()`這兩個關鍵字比對的替代邏輯，只是為了展示
  輸出格式長什麼樣子，**不是真正的LLM判斷，準確度不能參考**。
- 2026-09-22改成優先讀真正累積的`load_new_type_candidates()`名單（同一位
  長者出現多次只取最新一筆，避免重複計入），數量達到`MIN_CLUSTER_SIZE`
  才會真的用真實候選跑完整流程；不夠的話會印出警告，退回`DEMO_CANDIDATES`
  ／`DEMO_REAL_FEATURE_ROWS`這組手造假資料展示格式，並在輸出裡清楚標示
  這是demo資料、不是真實案例分析結果。
  ✅ 2026-09-23修復：之前這裡曾記錄一個已知落差——`intake_interview.py`
  demo累積進`data/new_type_candidates.csv`的候選是`D001`~`D003`這組
  elder_id，跟`elderly_routes.csv`裡累積真實GPS資料的長者是`E001`~`E005`
  完全不同的id體系、彼此沒有交集，導致就算候選人數湊到`MIN_CLUSTER_SIZE`，
  `load_real_feature_rows_for_users()`也永遠查無資料。現在`intake_interview.py`
  的demo已經改用真實的E系列id（E003／E002，見該檔案`DEMO_INTERVIEWS`的
  說明），如果候選名單裡的elder_id是這幾位真實長者，`load_real_feature_
  rows_for_users()`就能查到真的GPS資料算range——已實測驗證`E002`能查到
  96筆真實資料。唯一例外是`E006`（示範「全新長者、還沒有GPS歷史」的
  候選案例）：這位本來就不在`elderly_routes.csv`裡，查無資料是**預期
  中的正確行為**，不是落差沒修好——現實中新長者剛入住當下，本來就還
  沒有GPS歷史可查，要等累積一段時間追蹤資料後才查得到。
- `MIN_CLUSTER_SIZE`（判斷夠不夠格算共通模式的最少人數）是討論後假設的
  數字，沒有統計上的根據，之後要視實際案例量調整。

執行方式：
    python model/review_new_type_candidates.py
"""
import sys
import json
from pathlib import Path

import pandas as pd

from common import NEW_TYPE_CANDIDATES_PATH, POPULATION_RANGE_FEATURE_MAP, load_new_type_candidates
from llm_client import call_openai_json

# 判斷「好幾位」夠不夠格算共通模式的最少人數——數字是討論後假設的，不是
# 統計上驗證過的最適合門檻，樣本太少時算出來的range本來就會不穩定，
# 這只是先抓一個不要太離譜的下限。
MIN_CLUSTER_SIZE = 3


SYSTEM_PROMPT_FIND_PATTERNS = """你是長照機構的資料分析師，正在檢視「疑似第6型態」的候選長者名單。

每位長者都有一段白話描述（來自入住訪談，說明為什麼這位長者的生活習慣跟
現有5種型態都不太像）。你的任務是判斷這些描述裡，有沒有好幾位長者其實
是在講同一種生活模式，把他們分成同一群。

【重要原則】
1. 只能根據描述內容本身判斷是否相似，不要腦補描述沒提到的細節。
2. 一群至少要有{min_cluster_size}人才算數，人數不夠的先歸類為
   unclustered_elder_ids，不要為了湊出一群硬把不像的人放在一起。
3. 輸出純JSON，不要有JSON以外的文字。

【輸出格式】
{{
  "clusters": [
    {{"elder_ids": ["...", "..."], "pattern_summary": "1句話描述這群人的共通行為模式"}}
  ],
  "unclustered_elder_ids": ["..."]
}}
"""

SYSTEM_PROMPT_RECOMMEND = """你是長照機構的資料分析師，正在評估要不要把一群疑似新型態的長者，正式
新增成系統裡的第6種型態。

你會拿到：這群長者共通的行為模式描述、以及依他們實際GPS資料算出來的
行為範圍（departure出門時間、distance距離、max_stay最長停留、deviation
路線偏移、outdoor戶外時長，各是一個[最小值, 最大值]區間）。

【重要原則】
1. 你的建議只是給人工參考，不會被自動套用，可以誠實指出疑慮（例如樣本
   數太少、range太窄可能不穩定），不用為了給出明確答案而隱藏不確定性。
2. 不要自己重新估算或調整range裡的數字，那些數字是用真實資料算出來的，
   你只需要就這個既有range本身，評估合不合理、要不要採用。
3. 輸出純JSON，不要有JSON以外的文字。

【輸出格式】
{{
  "recommend_adopt": true或false,
  "suggested_name": "建議的型態名稱（僅供參考，正式命名仍由人工決定）",
  "reasoning": "1-2句話說明建議理由",
  "caveats": ["需要注意的限制或疑慮，可以有多筆"]
}}
"""


def call_llm_find_common_patterns(candidates: list[dict], model: str = "gpt-4o-mini") -> dict:
    """呼叫LLM找出候選名單裡有沒有共通模式。

    ⚠️ 2026-09-22改用OpenAI的API（不是Anthropic／Claude）。如果這台機器
    沒有安裝openai套件、或沒有設定OPENAI_API_KEY，會印出警告並退回
    `_mock_find_common_patterns()`，只是為了展示輸出格式，不是真正的LLM
    判斷結果。
    """

    system_prompt = SYSTEM_PROMPT_FIND_PATTERNS.format(min_cluster_size=MIN_CLUSTER_SIZE)
    user_prompt = json.dumps(
        [{"elder_id": c["elder_id"], "new_type_observation": c["new_type_observation"]} for c in candidates],
        ensure_ascii=False,
        indent=2,
    )

    return call_openai_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        model=model,
        max_tokens=1024,
        mock_fallback=lambda: _mock_find_common_patterns(candidates),
        feature_label="候選名單共通模式分析",
    )


# 只是mock用的簡單關鍵字比對，看候選描述裡有沒有提到「晚間運動」相關的
# 詞彙，完全沒有語意理解能力，準確度不能參考，正式使用一定要換成真正的LLM。
_MOCK_PATTERN_KEYWORDS = ["晚上", "夜跑", "健身房", "健身中心", "夜間", "晚餐後"]


def _mock_find_common_patterns(candidates: list[dict]) -> dict:
    """⚠️ 替代用的規則式分群邏輯，只在沒有LLM可用時展示輸出格式，不是真正的判斷。"""

    matched_elder_ids = []
    unclustered_elder_ids = []

    for candidate in candidates:
        text = candidate["new_type_observation"]
        hits = sum(1 for kw in _MOCK_PATTERN_KEYWORDS if kw in text)

        if hits >= 2:
            matched_elder_ids.append(candidate["elder_id"])
        else:
            unclustered_elder_ids.append(candidate["elder_id"])

    clusters = []
    if len(matched_elder_ids) >= MIN_CLUSTER_SIZE:
        clusters.append(
            {
                "elder_ids": matched_elder_ids,
                "pattern_summary": "（mock分類器）晚間才出門運動（健身房/夜跑），白天大部分時間在家，作息時段跟現有5型態都不吻合",
            }
        )
    else:
        # 人數不夠一群，不硬湊，全部歸到unclustered
        unclustered_elder_ids = [c["elder_id"] for c in candidates]

    return {"clusters": clusters, "unclustered_elder_ids": unclustered_elder_ids}


def compute_range_from_real_data(feature_rows: list[dict]) -> dict:
    """拿一群長者實際的GPS特徵資料，用固定公式（min-max）算出行為範圍。

    ⚠️ 刻意不讓LLM參與這一步——理由跟`intake_interview.py`裡「LLM不能
    自己生成型態特徵」一致：固定公式每次算出來的邏輯一致、可以重現、
    可以驗證，LLM讀數字去估區間沒辦法保證這件事。

    feature_rows：[{"departure_hour": 21.5, "total_distance_km": 1.2, ...}, ...]，
    鍵是FEATURE_COLUMNS的名稱（跟`personal_cold_start_profile`同一組）。

    回傳格式跟`population_profiles.POPULATION_RANGES`同一個型態的
    range一樣：{"departure": (lo, hi), "distance": (lo, hi), ...}。

    ⚠️ 用min-max而不是mean±標準差，是因為樣本數通常很少（見
    `MIN_CLUSTER_SIZE`），min-max至少不會比實際觀察到的還窄；但樣本數少時
    這個range本來就可能不夠穩定，之後有更多資料應該重新計算，這點會在
    `_mock_recommend_adoption()`的caveats裡提醒。
    """

    if not feature_rows:
        return {}

    computed_range = {}

    for feature_key, range_key in POPULATION_RANGE_FEATURE_MAP.items():
        values = [row[feature_key] for row in feature_rows if row.get(feature_key) is not None]

        if not values:
            continue

        computed_range[range_key] = (min(values), max(values))

    return computed_range


def load_real_feature_rows_for_users(elder_ids: list[str], path: str | None = None) -> list[dict]:
    """正式使用時，從elderly_routes.csv撈出這幾位長者實際的正常資料，
    取代demo用的手造資料`DEMO_REAL_FEATURE_ROWS`。

    只取expected_label為"normal"的資料，跟`population_profiles.py`原本
    定義型態範圍時「用正常資料抓行為範圍」的邏輯一致。
    """

    feature_columns = [
        "departure_hour",
        "total_distance_km",
        "max_stay_minutes",
        "route_deviation_m",
        "outdoor_duration_minutes",
    ]

    from db_access import load_daily_dataframe
    dataframe = load_daily_dataframe() if path is None else pd.read_csv(path)
    subset = dataframe[
        dataframe["elder_id"].isin(elder_ids) & (dataframe["expected_label"] == "normal")
    ]

    return subset[feature_columns].to_dict("records")


def call_llm_recommend_adoption(
    pattern_summary: str,
    cluster_elder_ids: list[str],
    computed_range: dict,
    model: str = "gpt-4o-mini",
) -> dict:
    """呼叫LLM針對「要不要正式採用這個新型態」給出帶理由的建議。

    ⚠️ 這裡的輸出只是建議，不會被這支程式自動套用進
    `population_profiles.py`——真的要新增型態，還是要人工看過這份建議、
    自己決定要不要採用、自己動手改`population_profiles.py`。

    ⚠️ 2026-09-22改用OpenAI的API（不是Anthropic／Claude），因為團隊目前
    拿到的是OpenAI金鑰。如果這台機器沒有LLM可用，會退回
    `_mock_recommend_adoption()`。
    """

    user_prompt = json.dumps(
        {
            "pattern_summary": pattern_summary,
            "cluster_size": len(cluster_elder_ids),
            "computed_range": {k: list(v) for k, v in computed_range.items()},
        },
        ensure_ascii=False,
        indent=2,
    )

    return call_openai_json(
        system_prompt=SYSTEM_PROMPT_RECOMMEND,
        user_prompt=user_prompt,
        model=model,
        max_tokens=1024,
        mock_fallback=lambda: _mock_recommend_adoption(cluster_elder_ids, computed_range),
        feature_label="新型態採用建議",
    )


def _mock_recommend_adoption(cluster_elder_ids: list[str], computed_range: dict) -> dict:
    """⚠️ 替代用的樣板式建議邏輯，只在沒有LLM可用時展示輸出格式，不是真正的判斷。"""

    cluster_size = len(cluster_elder_ids)

    return {
        "recommend_adopt": cluster_size >= MIN_CLUSTER_SIZE,
        "suggested_name": "待人工命名（暫稱：晚間運動型）",
        "reasoning": (
            f"（mock分類器，非真實LLM判斷）{cluster_size}位長者的訪談描述都指向晚間外出運動這個共通模式，"
            f"且各自累積的真實資料算出來的range並不互相矛盾，形式上符合最低{MIN_CLUSTER_SIZE}人的門檻，"
            f"但這只是mock樣板判斷，實際是否採用仍需要人工確認。"
        ),
        "caveats": [
            f"樣本數只有{cluster_size}位，仍然偏少，range可能不夠穩定，不是統計上有把握的結論",
            "這裡的range是min-max算出來的，樣本少時容易偏窄，之後有更多長者資料應該重新計算",
            "這是mock樣板輸出，不是真正的LLM語意判斷，正式使用前不能參考這份建議的內容本身",
        ],
    }


def load_deduped_real_candidates(path: Path = NEW_TYPE_CANDIDATES_PATH) -> list[dict]:
    """讀真正累積的候選名單，同一位長者出現多次只保留最新（依CSV裡最後
    出現）的一筆，不要把同一個人重複算成好幾個人——否則像目前這樣同一位
    長者因為demo重跑好幾次留下重複紀錄，會讓人數看起來湊到門檻、但其實
    只是同一個人的資料被算了好幾次，分群跟人數判斷都會失真。
    """

    records = load_new_type_candidates(path)

    deduped: dict[str, dict] = {}
    for record in records:
        deduped[record["elder_id"]] = record  # 後面的覆蓋前面的，保留最新一筆

    return list(deduped.values())


# ---------------------------------------------------------
# demo：手造的候選名單＋對應的假GPS資料，只在真實累積的候選數量不夠
# MIN_CLUSTER_SIZE時當退路，展示完整3步驟長什麼樣子；輸出會清楚標示
# 這是demo資料，不是真實案例的分析結果。
# ---------------------------------------------------------

DEMO_CANDIDATES = [
    {
        "elder_id": "D010",
        "new_type_observation": "（mock）長者晚上9點多才出門，去附近健身房運動，通常會待1.5小時左右，其他時間幾乎都在家，跟其他5種型態的作息時段都對不太起來。",
    },
    {
        "elder_id": "D011",
        "new_type_observation": "（mock）長者習慣晚餐後、大概9點左右出門夜跑，跑1小時多才回家，白天很少出門，這個作息時段跟現有型態都不太吻合。",
    },
    {
        "elder_id": "D012",
        "new_type_observation": "（mock）長者晚上10點左右會出門去附近的健身中心運動，待將近2小時，白天大部分時間在家，作息跟其他型態對不太起來。",
    },
    {
        "elder_id": "D013",
        "new_type_observation": "（mock）長者作息完全不規律，有時整天在家，有時突然說要去很遠的地方，沒有固定模式，看不出清楚的行為傾向。",
    },
]

# 對應上面D010~D012（晚間運動型candidate）各自累積的假GPS資料，
# D013刻意不給資料，因為他的描述本來就不該被分進同一群。
DEMO_REAL_FEATURE_ROWS = {
    "D010": [
        {"departure_hour": 21.2, "total_distance_km": 1.1, "max_stay_minutes": 95, "route_deviation_m": 45, "outdoor_duration_minutes": 110},
        {"departure_hour": 21.5, "total_distance_km": 1.3, "max_stay_minutes": 100, "route_deviation_m": 50, "outdoor_duration_minutes": 120},
    ],
    "D011": [
        {"departure_hour": 20.8, "total_distance_km": 1.5, "max_stay_minutes": 110, "route_deviation_m": 60, "outdoor_duration_minutes": 130},
        {"departure_hour": 21.0, "total_distance_km": 1.4, "max_stay_minutes": 105, "route_deviation_m": 55, "outdoor_duration_minutes": 125},
    ],
    "D012": [
        {"departure_hour": 22.0, "total_distance_km": 1.8, "max_stay_minutes": 115, "route_deviation_m": 70, "outdoor_duration_minutes": 140},
        {"departure_hour": 21.8, "total_distance_km": 1.6, "max_stay_minutes": 108, "route_deviation_m": 65, "outdoor_duration_minutes": 135},
    ],
}



def main() -> None:
    demo_mode = "--demo" in sys.argv
    real_candidates = load_deduped_real_candidates()

    print("=" * 70)
    print("資料來源確認")
    print("=" * 70)

    if demo_mode:
        using_real_data = False
        candidates = DEMO_CANDIDATES
        print("目前為 DEMO 展示模式，結果不得作為正式審核依據。")

    else:
        using_real_data = True
        candidates = real_candidates

        print(f"有效候選長者：{len(candidates)} 人")
        print(f"最低群組門檻：{MIN_CLUSTER_SIZE} 人")

        if len(candidates) < MIN_CLUSTER_SIZE:
            print("目前候選人數不足，繼續累積觀察資料。")
            print("本次不執行新型態審核，也不使用 Demo 資料。")
            return

        print("使用真實候選資料進行分析。")

    print()


    print("=" * 70)
    print("步驟1：LLM找共通模式")
    print("=" * 70)
    print(f"候選名單（{len(candidates)}位）：")
    for candidate in candidates:
        print(f"- {candidate['elder_id']}：{candidate['new_type_observation']}")
    print()

    pattern_result = call_llm_find_common_patterns(candidates)
    print("分群結果：")
    print(json.dumps(pattern_result, ensure_ascii=False, indent=2))
    print()

    for cluster in pattern_result.get("clusters", []):
        print("=" * 70)
        print(f"步驟2：用固定公式算range（成員：{', '.join(cluster['elder_ids'])}）")
        print("=" * 70)

        if using_real_data:
            feature_rows = load_real_feature_rows_for_users(cluster["elder_ids"])
            if not feature_rows:
                print(
                    f"⚠️ 這群{len(cluster['elder_ids'])}位長者（{', '.join(cluster['elder_ids'])}）"
                    f"在data/elderly_routes.csv裡查無正常資料——可能是這些elder_id根本沒有"
                    f"累積過GPS特徵資料，或跟elderly_routes.csv用的是不同的elder_id體系"
                    f"（目前intake_interview.py的demo id跟elderly_routes.csv的demo id就是"
                    f"兩套不通的假資料，屬於已知落差，見檔案開頭說明）。跳過這群的range"
                    f"計算與採用建議，不假裝有資料硬算。"
                )
                print()
                continue
        else:
            feature_rows = []
            for elder_id in cluster["elder_ids"]:
                feature_rows.extend(DEMO_REAL_FEATURE_ROWS.get(elder_id, []))

        computed_range = compute_range_from_real_data(feature_rows)
        print("算出來的range（min-max，非LLM生成）：")
        print(json.dumps({k: list(v) for k, v in computed_range.items()}, ensure_ascii=False, indent=2))
        print()

        print("=" * 70)
        print("步驟3：LLM給採用建議（僅供人工參考，不會自動套用）")
        print("=" * 70)
        recommendation = call_llm_recommend_adoption(cluster["pattern_summary"], cluster["elder_ids"], computed_range)
        print(json.dumps(recommendation, ensure_ascii=False, indent=2))
        print()
        print("⚠️ 以上建議不會自動寫入population_profiles.py，需要人工確認後才會真的採用。")
        print()

    if pattern_result.get("unclustered_elder_ids"):
        print("=" * 70)
        print("沒有被分進任何群的候選（人數不夠、或描述彼此不相似）")
        print("=" * 70)
        print(pattern_result["unclustered_elder_ids"])


if __name__ == "__main__":
    main()
