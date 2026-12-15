"""
LLM入住訪談：幫新登記的長者做「型態」初步判斷＋個人化冷啟動輪廓。

背景（來自2026-08-31進度報告會議，主管提出的方向）：族群模型原本的做法是
「所有虛擬長者的資料混在一起訓練一個GMM，不管型態」，型態（DAY_TYPES／
POPULATION_RANGES）只用來產生合成資料，完全沒有被拿來當作「幫新長者選擇
從哪個型態的族群模型起步」的依據。主管的想法是：長者登記時，用LLM扮演
「長照機構社工」的角色，用對話方式（不是死板問卷）問出長者的生活習慣，
藉此判斷這位長者比較接近哪一種型態，甚至可能發現現有5種型態都不太適合、
需要新增型態。

⚠️ 2026-09-16跟主管討論後更新：分類輸出從「只選一個最像的型態」改成
「前3名優先度排序（1主要+2次要，權重由LLM依對話內容給分）」，原因：

1. 主管指出，訪談問出來的生活習慣本來就常常同時對應好幾種型態（例如
   「主要是散步型，偶爾去市場、偶爾在家」），只硬選一個最像的型態會漏掉
   這個「一人多型態」的真實樣子，之後每天判斷行程有沒有超出範圍時，只用
   單一型態的族群範圍當基準太窄，容易誤判「其實是已知的次要習慣」為異常。
   所以改成輸出`type_priority`：依權重排序的前3名型態清單，判斷當天行程時
   依優先序比對（見`common.check_against_type_priority_ranges()`）——先查
   權重最高的型態範圍，套上就停，都套不上前3名才算超出範圍。

2. ⚠️ 討論中特別釐清的一點：如果前3名（甚至全部5種）族群範圍都套得不好、
   疑似是族群模型完全沒看過的「第6種型態」，正確做法**不是**改用
   `personal_cold_start_profile`（LLM自己估的數字）取代族群範圍當判斷基準
   ——因為那組數字本質上也只是LLM依訪談內容做的主觀推估，不是實測資料，
   可靠度並不會比一個「套得不夠準但至少有真實族群統計撐腰」的型態範圍更好，
   用它取代族群範圍等於拿一個更沒根據的猜測換掉一個好歹有資料基礎的範圍。
   正確做法是：即使疑似第6型態，還是老實選前3名裡分數最高的那個型態範圍
   當基準，只是把比對容忍度放寬（因為已經知道這個基準套得不準），而不是
   換掉判斷依據的資料來源本身。真的要正式新增第6型態、定義它自己的
   `POPULATION_RANGES`，還是得等累積到夠多疑似案例、交由人工審核決定
   （見下方第2點原本的設計原則，這部分沒有變）。

⚠️ 這支程式解決的問題，跟「族群訓練要不要把型態當成訓練特徵」是兩件事，
刻意分開處理，原因記錄如下（也是跟主管討論後的結論）：

1. 這裡判斷出來的型態／輪廓，定位是「這位長者的冷啟動起點」，不是「這位
   長者永遠是哪一種人」——因為population_profiles.py／persona_profiles.py
   已經證實「一人多型態」（同一個人的資料裡本來就會混合出現好幾種型態），
   把訪談結果當成永久標籤跟這個設計互相矛盾。正確用法是：拿訪談結果來選
   一個比較合理的起點（例如：族群模型裡跟這個型態最像的一群，或是直接把
   訪談估出來的行為輪廓當個人模型的先驗值），之後隨真實資料累積，
   一樣透過門檻收縮（experiment_shrinkage_switchover.py同一套邏輯）
   自然過渡到完全個人化判斷，不需要、也不應該讓「型態標籤」變成固定不變
   的分類。

2. LLM不應該自己判斷「這是一個全新的型態」就直接生成、定案。原因：
   (a) 每個長者都讓LLM自由命名型態，同樣的生活型態容易被取不同名字，
       族群模型就沒辦法把行為相近的人歸在一起、借統計力道，退化成每人一個
       型態；
   (b) 就算命名一致，系統裡也沒有這個新型態的population_profiles.py範圍
       資料可用，空有名字沒有統計基礎；
   (c) 一次訪談只代表一個人的自述，自述有偏差（記憶、認知跟實際GPS數字
       常常對不上），沒辦法代表一群人的合理變異範圍。
   所以這裡的設計是：LLM只能判斷「比較接近現有5型態中的哪一種」或
   「都不太像，標記為待審」，並寫下觀察到的具體行為描述；如果「待審」的
   案例累積到一定數量、有共通模式，要交由人（團隊或長照顧問）決定要不要
   正式新增型態、定義行為範圍，不是LLM當場自動生成。

   ⚠️ 2026-09-22更新，針對(a)「同樣的生活型態容易被取不同名字」這個問題
   的改善：LLM在判斷「都不太像」時，現在會先看`load_existing_candidate_type_names()`
   讀出來、目前累積的候選型態名稱清單（例如之前有長者被標記過「晚間運動型
   （待審）」），如果這位長者的行為模式對得上既有的候選名稱，就直接沿用
   同一個名稱，不是每次都自己重新取一個名字；真的都對不上，才提出新名稱。
   這**不代表**LLM因此有權限自己定案新增型態——候選名稱只是讓同一種模式的
   長者能一致地被歸在一起，方便`review_new_type_candidates.py`之後審查，
   跟(a)(b)(c)三個原因說的「不讓LLM自己拍板」完全是兩件事：要不要正式採用
   成第6型態、定義它的`POPULATION_RANGES`，還是完全交由人工決定，LLM連
   候選名稱都只是「暫定標籤」，不是正式命名。

⚠️ 這支程式是雛形／設計骨架，不是可以直接上線的完整功能：
- 2026-09-22更新：改用OpenAI的API（不是Anthropic／Claude），因為目前團隊
  拿到的是OpenAI金鑰（sk-proj-開頭），不是Claude金鑰（sk-ant-api03-開頭），
  兩家公司的API不能共用金鑰。如果這台機器沒有安裝openai套件、也沒有設定
  OPENAI_API_KEY環境變數，call_llm_intake_classifier()在呼叫真正的LLM API
  失敗時，會退回_mock_classify()這個規則式的替代邏輯，純粹是為了讓demo能
  跑起來、展示預期的輸出格式長什麼樣子，不是真正的LLM判斷，準確度不能
  參考。正式串接時，把OPENAI_API_KEY環境變數設好、確認openai套件裝好，
  就會改用真正的LLM（預設用gpt-4o-mini，可透過model參數換成別的OpenAI
  模型）。
- personal_cold_start_profile是「估計值」，来自长者/家属的口头描述，
  不是實測資料，只能當個起點，不能取代真實行為資料的驗證。
"""

import json

from cold_start_type_db import save_type_priority
from common import NEW_TYPE_CANDIDATES_PATH, load_new_type_candidates, log_new_type_candidate
from llm_client import call_openai_json
from population_profiles import POPULATION_RANGES, TYPE_NAMES
from type_profile import normalize_classification


# ---------------------------------------------------------
# 訪談問題：仿長照機構社工入住評估的問法，用開放式問題引導長者／家屬描述
# 生活習慣，而不是死板的選擇題——這是主管提出的設計重點，用LLM對話取代
# 傳統問卷，才能問出「規律散步型」這種標籤問卷問不出來的細節。
# ---------------------------------------------------------

INTERVIEW_QUESTIONS = [
    {
        "key": "daily_routine",
        "question": "長者平常一天大概怎麼安排？大概幾點起床、幾點出門、幾點回家？",
    },
    {
        "key": "usual_places",
        "question": "平常最常去哪些地方？大概要走多久、多遠？",
    },
    {
        "key": "recurring_schedule",
        "question": "有沒有固定會去的行程，像看醫生、去市場、運動、參加社區活動？大概多久一次？",
    },
    {
        "key": "away_duration",
        "question": "出門在外通常會待多久才回家？",
    },
    {
        "key": "caregiver_notes",
        "question": "家人或照顧者有沒有觀察到什麼特別的生活習慣，或需要特別留意的地方？",
    },
]

# 給LLM參考的型態白話描述（依population_profiles.POPULATION_RANGES的數字
# 範圍換算成白話敘述，避免LLM只看到數字缺乏語意理解，也避免直接把原始
# 數字暴露給LLM去發揮，判斷依據還是以下面這段人工寫的描述為主）。
TYPE_DESCRIPTIONS = {
    "規律散步型": (
        "以散步、健走或日常戶外步行運動為固定生活習慣。"
        "必須有明確的散步或步行運動行為，不能只因步行前往某處就判定。"
    ),
    "居家少外出型": (
        "以居家生活為主，平常外出頻率低，外出活動相對少。"
        "不能只因外出後會回家，或部分時間待在家中就判定。"
    ),
    "市場採買型": (
        "具有固定或重複前往市場、超市、商店採買的生活習慣。"
        "採買可以是主要活動，也可以是次要活動。"
    ),
    "經常就醫型": (
        "本人具有定期看診、回診、復健、洗腎或其他持續性醫療需求。"
        "必須有明確的本人就醫證據，不能根據外出時間、距離或停留時間推測。"
    ),
    "社區活動型": (
        "具有固定參與社區課程、長者據點、社團或志工活動的生活習慣。"
        "一般工作、家庭事務或單純外出不能直接視為社區活動。"
    ),
}

assert set(TYPE_DESCRIPTIONS.keys()) == set(TYPE_NAMES), "型態描述要跟population_profiles.py的型態名稱對齊"


def load_existing_candidate_type_names(path=NEW_TYPE_CANDIDATES_PATH) -> list[dict]:
    """讀出目前累積的候選型態名單，整理成「名稱＋這個名稱底下有幾位長者、
    最近一次的描述」，給LLM參考，判斷新長者能不能對上既有的候選名稱。

    2026-09-22新增：解決「每個長者都讓LLM自由命名，同樣的模式被取不同
    名字」這個問題（見檔案開頭說明）。只整理有`candidate_type_name`的
    紀錄——舊資料（這個欄位還沒新增前寫入的）沒有名稱可以參考，就跳過，
    不會出錯，只是沒辦法被新長者對上而已。

    回傳格式：[{"candidate_type_name": "晚間運動型（待審）", "count": 3,
    "example_observation": "..."}]，依count由高到低排序（愈多人講過的
    候選名稱，愈可能是真的有共通模式，排前面給LLM優先參考）。
    """

    records = load_new_type_candidates(path)

    grouped: dict[str, dict] = {}
    for record in records:
        name = (record.get("candidate_type_name") or "").strip()

        if not name:
            continue

        if name not in grouped:
            grouped[name] = {"candidate_type_name": name, "count": 0, "example_observation": ""}

        grouped[name]["count"] += 1
        # 用最新一筆的描述當範例（records本身是CSV裡的原始順序，愈後面愈新）
        grouped[name]["example_observation"] = record.get("new_type_observation", "")

    return sorted(grouped.values(), key=lambda item: item["count"], reverse=True)


def build_existing_candidate_types_block(existing_candidates: list[dict]) -> str:
    """把load_existing_candidate_type_names()的結果組成給prompt用的條列文字。

    目前完全沒有累積過候選名稱時，回傳一句話說明「目前沒有」，讓prompt
    讀起來完整，不會出現空白區塊。
    """

    if not existing_candidates:
        return "（目前還沒有任何累積過的候選型態名稱，如果這位長者都不太像現有5種型態，直接提出一個新名稱即可。）"

    lines = [
        f"- 「{c['candidate_type_name']}」（目前已有{c['count']}位長者被標記過這個候選名稱，"
        f"最近一次的行為描述範例：{c['example_observation']}）"
        for c in existing_candidates
    ]
    return "\n".join(lines)


SYSTEM_PROMPT = """你是一位長照機構的社工，負責分析長者的日常生活習慣。

你的任務是根據本次訪談回答，辨識主要及次要生活型態，
並分配各型態的相對權重。

【正式既有型態】
{type_descriptions}

【歷史候選型態參考】
{existing_candidate_types}

歷史候選型態尚未正式採用，只能作為命名參考，
不得影響本次訪談的獨立判斷。

【分析流程】

第一步：整理實際生活行為

從訪談回答辨識：
- 實際活動內容及目的
- 活動頻率與規律性
- 外出時間及持續時間
- 常去的地點
- 平日與假日的生活差異

只有回答中實際描述的行為才能作為分類證據。
問題中的舉例、未被確認的活動及推測內容都不是證據。
不得虛構訪談未提及的生活習慣。

第二步：辨識主要生活模式

先理解長者最主要、最具代表性的生活模式，
再判斷是否符合正式既有型態。

活動目的優先於時間、距離及停留長度。
不得僅因行程特徵相似，就判定為相同生活型態。

如果主要生活模式無法由既有型態合理描述，
應提出能反映實際行為的新候選型態。

不得為了使用既有型態而忽略主要生活模式，
也不得因資訊不足就任意創造新型態。

第三步：辨識其他生活習慣

檢查是否存在其他具有明確證據的持續性生活習慣。

新候選型態與既有型態可以同時存在。
次要型態不必與主要型態具有相同活動目的。

只保留有充分訪談證據的型態，
不必湊滿三種。

第四步：分配權重

- type_priority 必須包含一至三種生活型態。
- 最多允許一個新候選型態。
- 權重依活動頻率、持續時間、規律性及生活重要程度分配。
- 所有權重必須大於零，加總等於 1.0。
- 依權重由高至低排列。
- 不得使用固定權重比例。
- 只有一種適用型態時，權重為 1.0。

權重代表依訪談推估的相對重要程度，
不是實測活動時間，也不是模型信心分數。

【新候選型態規則】

若主要生活模式不符合既有型態：

1. 依實際行為提出具體候選名稱，格式為「OO型（待審）」。
2. 如果歷史候選名稱與本次行為確實一致，可以沿用。
3. 不得因名稱相似就強行套用歷史候選型態。
4. 新候選型態必須納入 type_priority 並參與權重分配。
5. is_new_type_candidate 必須為 true。
6. candidate_type_name 必須與 type_priority 中的候選名稱完全一致。
7. 若同時存在適用的既有型態，應保留並分配權重。
8. 若只有新候選型態，直接給予該型態 1.0 權重。

不得輸出空的 type_priority。
若資訊不足以支持任何型態，應回報資訊不足，
不得捏造分類證據；此結果將由後端攔截。

若所有分類皆為正式既有型態：
- is_new_type_candidate 為 false。
- candidate_type_name 為空字串。
- new_type_observation 為空字串。

新候選型態尚未建立正式族群統計基準，
不得直接作為冷啟動異常分析的判斷依據。

【摘要及分類依據】

reasoning：
使用繁體中文說明每個型態的具體訪談證據，
以及主要與次要型態的排序原因。
不得引用回答中不存在的行為。

new_type_observation：
若存在新候選型態，以自然、簡潔的繁體中文，
描述實際生活習慣及其特殊之處，約50至100字。
不得顯示權重、百分比或技術用語。

personal_cold_start_profile：
僅根據訪談內容進行合理估計。
所有估計均須註明「依訪談內容估計，非實測」。
若沒有足夠資訊，estimate 設為 null，
note 說明訪談未提及，無法估計。
估計值不得取代正式族群統計基準。

【輸出格式】

只輸出合法 JSON，不要使用 Markdown。

以下僅示範欄位結構，名稱及權重須依實際訪談決定。

{{
  "type_priority": [
    {{"type": "型態名稱", "weight": 1.0}}
  ],
  "is_new_type_candidate": false,
  "candidate_type_name": "",
  "new_type_observation": "",
  "personal_cold_start_profile": {{
    "departure_hour": {{"estimate": null, "note": ""}},
    "total_distance_km": {{"estimate": null, "note": ""}},
    "max_stay_minutes": {{"estimate": null, "note": ""}},
    "route_deviation_m": {{"estimate": null, "note": ""}},
    "outdoor_duration_minutes": {{"estimate": null, "note": ""}}
  }},
  "reasoning": ""
}}

【輸出前確認】

- 主要型態是否真正反映主要生活模式？
- 每個型態是否都有回答中的具體證據？
- 是否誤將問題中的舉例當成實際行為？
- 是否忽略無法由既有型態描述的生活模式？
- 是否保留有證據支持的次要型態？
- 候選名稱、旗標與權重是否一致？
- 權重是否加總為 1.0？
"""


def build_type_descriptions_block() -> str:
    """把TYPE_DESCRIPTIONS組成給prompt用的條列文字。"""

    lines = [f"- {name}：{desc}" for name, desc in TYPE_DESCRIPTIONS.items()]
    return "\n".join(lines)


def build_interview_prompt(qa_answers: dict) -> str:
    """整理本次訪談回答，避免問題中的舉例干擾分類。"""

    field_labels = {
        "daily_routine": "日常作息",
        "usual_places": "常去地點及移動方式",
        "recurring_schedule": "固定行程及活動頻率",
        "away_duration": "外出持續時間",
        "caregiver_notes": "家屬觀察及補充說明",
    }

    lines = [
        "以下為本次訪談的實際回答。",
        "請僅根據回答內容進行生活型態分析。",
        ""
    ]

    for key, label in field_labels.items():
        answer = (qa_answers.get(key) or "").strip()

        if not answer:
            continue

        lines.append(f"【{label}】")
        lines.append(answer)
        lines.append("")

    return "\n".join(lines)


def call_llm_intake_classifier(qa_answers: dict, model: str = "gpt-4o-mini") -> dict:
    """呼叫LLM做入住評估判斷，回傳解析後的dict。

    ⚠️ 2026-09-22改用OpenAI的API（原本設計是Anthropic／Claude，但團隊目前
    拿到的金鑰是OpenAI的sk-proj-開頭金鑰，兩家公司API不通用，只能改接
    OpenAI）。如果這台機器沒有安裝openai套件、或沒有設定OPENAI_API_KEY，
    會印出警告並退回_mock_classify()這個規則式替代邏輯，只是為了讓demo
    能展示輸出格式，不是真正的LLM判斷結果，不能拿來評估這個功能實際準確度。

    ⚠️ 2026-09-22新增：每次呼叫都會先讀`load_existing_candidate_type_names()`
    目前累積的候選型態名稱，讓LLM能沿用既有名稱、避免同一種模式被取成
    不同名字（見檔案開頭說明）。
    """

    existing_candidates = load_existing_candidate_type_names()
    system_prompt = SYSTEM_PROMPT.format(
        type_descriptions=build_type_descriptions_block(),
        existing_candidate_types=build_existing_candidate_types_block(existing_candidates),
    )
    user_prompt = build_interview_prompt(qa_answers)

    result = call_openai_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        model=model,
        max_tokens=1024,
        mock_fallback=lambda: _mock_classify(qa_answers),
        feature_label="入住訪談型態分類",
    )
    _warn_if_result_violates_rules(result)
    # LLM原始輸出是type_priority清單（提示詞已驗證，不更動），這一步轉成一主兩次的type_profile
    return normalize_classification(result)


def _warn_if_result_violates_rules(result: dict) -> None:
    """⚠️ 2026-09-22新增：實測發現gpt-4o-mini即使prompt裡明確禁止，還是會
    偶爾違反幾條硬性規則（type_priority留空、把候選名稱塞進type_priority、
    candidate_type_name只寫「待審」兩個字沒有具體描述）。這個函式不會
    「修正」LLM的錯誤輸出（修正等於用程式碼幫LLM做判斷，準確度沒有保障），
    只是在違規時明確印出警告，讓操作這支程式的人知道這筆結果不可靠、
    需要人工複查或重跑，不會讓問題悄悄被忽略過去。
    """

    type_priority = result.get("type_priority", [])
    is_new_type_candidate = result.get("is_new_type_candidate", False)
    candidate_type_name = (result.get("candidate_type_name") or "").strip()

    if is_new_type_candidate and not type_priority:
        print("⚠️⚠️ LLM違反規則：is_new_type_candidate=true但type_priority是空陣列，這筆結果不可靠，建議人工複查或重跑。")

    invalid_types = [item.get("type") for item in type_priority if item.get("type") not in TYPE_NAMES]
    if invalid_types:
        print(f"⚠️⚠️ LLM違反規則：type_priority裡出現不屬於5種既有型態的名稱{invalid_types}，這筆結果不可靠，建議人工複查或重跑。")

    if is_new_type_candidate and candidate_type_name in ("", "待審", "待審型態"):
        print(f"⚠️⚠️ LLM違反規則：candidate_type_name「{candidate_type_name}」太籠統、沒有具體行為描述，這筆結果不可靠，建議人工複查或重跑。")


def _mock_classify(qa_answers: dict) -> dict:
    """⚠️ 替代用的規則式分類邏輯，只在沒有LLM可用時展示輸出格式，不是真正的判斷。

    用最簡單的關鍵字比對，看訪談內容裡有沒有提到跟某個型態相關的關鍵字，
    完全沒有語意理解能力，準確度不能參考，正式使用一定要換成真正的LLM。

    ⚠️ 排序時分數相同的型態，這裡用型態名稱字母序當次要排序鍵，純粹是為了
    讓輸出結果穩定、方便demo比對，不代表「字母序在前的型態比較合理」——
    這只是mock的權宜之計，真正接上LLM後，語意理解本來就不會有這種問題。
    """

    combined_text = " ".join(qa_answers.values())

    keyword_map = {
        "規律散步型": ["散步", "公園", "早上運動", "晨運"],
        "居家少外出型": ["很少出門", "都待在家", "不太出去", "行動不便"],
        "市場採買型": ["市場", "買菜", "採買", "超商"],
        "經常就醫型": ["看醫生", "診所", "醫院", "拿藥", "藥局"],
        "社區活動型": ["活動中心", "里民", "社區活動", "下午茶", "麻將"],
    }

    raw_scores = {
        type_name: sum(1 for kw in keywords if kw in combined_text)
        for type_name, keywords in keyword_map.items()
    }

    ranked = sorted(raw_scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top3 = [(type_name, score) for type_name, score in ranked[:3] if score > 0]
    top3_total = sum(score for _, score in top3)

    type_priority = [
        {"type": type_name, "weight": round(score / top3_total, 3)}
        for type_name, score in top3
    ]

    top_score = top3[0][1] if top3 else 0
    top_weight = type_priority[0]["weight"] if type_priority else 0.0
    # 門檻是我們自己抓的，不是驗證過的最佳值，兩個條件都要看：
    # 1. top_score < 2：絕對證據太薄弱（例如只是incidental命中1個關鍵字），
    #    就算它是唯一命中的型態、相對權重算出來是1.0，也不能算是真的match上，
    #    不然「只湊巧提到一次公園」這種雜訊會被誤判成高信心分類。
    # 2. top_weight < 0.5：就算證據量夠，也沒有任何型態明顯壓過其他候選
    #    （例如兩個型態証據量打平），代表訪談內容同時吻合好幾種型態，
    #    也算「沒有單一型態勝出」。
    # 兩者符合其中一個就標示待審，跟原本「best_score<2」的精神一樣，只是現在
    # 多考慮了「相對權重打平」這種新增的平手情況。
    is_new_type_candidate = (top_score < 2) or (top_weight < 0.5)

    candidate_type_name = ""

    if not type_priority:
        observation = "（mock分類器）訪談內容裡沒有比對到任何既有型態的關鍵字，實際判斷需要真正的LLM理解語意，這裡只是展示待審案例會長什麼樣子。"
        reasoning = "（mock分類器，非真實LLM判斷）關鍵字比對沒有命中任何型態，type_priority為空清單。"
        candidate_type_name = "（mock分類器）待審型態（無關鍵字命中）"
    elif is_new_type_candidate:
        if top_score < 2:
            weak_reason = f"最高分的型態也只命中{top_score}次關鍵字，證據太薄弱"
        else:
            weak_reason = f"最高權重只有{top_weight}，沒有型態明顯勝出"
        observation = f"（mock分類器）{weak_reason}，實際判斷需要真正的LLM理解語意，這裡只是展示疑似第6型態案例的type_priority會長什麼樣子。"
        reasoning = f"（mock分類器，非真實LLM判斷）關鍵字命中次數排序：{', '.join(f'{t}={s}' for t, s in top3)}，但{weak_reason}，標示待審。"
        # ⚠️ mock分類器沒有真正的語意理解能力，沒辦法判斷這位長者是不是真的
        # 對得上既有候選名稱，這裡固定用「待審型態」加關鍵字命中排序當名稱，
        # 只是為了讓candidate_type_name欄位有值可以示範存進DB／CSV，不是真的
        # 在做候選名稱比對——這個比對邏輯只有接上真正的LLM才有意義。
        top_type_names = "、".join(t for t, _ in top3)
        candidate_type_name = f"（mock分類器）待審型態（關鍵字傾向：{top_type_names}）"
    else:
        observation = ""
        reasoning = f"（mock分類器，非真實LLM判斷，僅供展示格式）關鍵字命中次數排序：{', '.join(f'{t}={s}' for t, s in top3)}。"

    return {
        "type_priority": type_priority,
        "is_new_type_candidate": is_new_type_candidate,
        "candidate_type_name": candidate_type_name,
        "new_type_observation": observation,
        "personal_cold_start_profile": {
            feature: {"estimate": None, "note": "mock分類器不做數值估計，正式版由LLM根據訪談內容估算"}
            for feature in ["departure_hour", "total_distance_km", "max_stay_minutes", "route_deviation_m", "outdoor_duration_minutes"]
        },
        "reasoning": reasoning,
    }


# ---------------------------------------------------------
# demo：3組範例訪談，展示預期的輸出格式
#
# ⚠️ 2026-09-23更新：elder_id改用elderly_routes.csv裡真實累積GPS資料的
# E系列長者（不再用D001~D003這種跟elderly_routes.csv完全對不上的假id），
# 訪談內容也依這幾位長者在elderly_routes.csv裡真實的persona_type比例
# 重寫，讓「入住訪談判斷出來的型態」跟「這位長者實際累積的GPS行為」是
# 同一個人、內容也對得起來，解決之前D系列／E系列兩套demo資料互不相干、
# review_new_type_candidates.py查真實GPS資料永遠查無資料的問題。
#
# E003（真實比例：市場採買型47%、規律散步型24%、居家少外出型17%、
# 社區活動型13%、經常就醫型9%）——訪談內容以市場採買為主、散步為次，
# 對應「範例一：清楚對應既有型態」。
#
# E002（真實比例：居家少外出型56%、經常就醫型15%、市場採買型15%、
# 規律散步型8%、社區活動型6%）——訪談內容以「大部分時間在家」為主，
# 「看診」跟「市場」次數平分秋色，對應「範例三：出現平手」。
#
# E006——⚠️這位刻意**不是**elderly_routes.csv裡既有的E001~E005之一，
# 而是一位剛登記、還沒有任何真實GPS歷史資料的全新長者。這是刻意的設計，
# 不是又一個對不上的假id：「疑似第6型態候選」這個情境，本質上就是新長者
# 剛入住、系統對他完全沒有歷史資料的當下才會發生的事，所以`review_
# new_type_candidates.py`查詢E006真實GPS資料查無結果是**正確、預期的
# 行為**，不是bug——要等這位長者被系統追蹤一段時間、真的累積出GPS資料
# 後，才有東西可以查。
# ---------------------------------------------------------

DEMO_INTERVIEWS = [
    {
        "elder_id": "E003",
        "label": "範例一：市場採買型（訪談內容清楚對應既有型態，長者＝elderly_routes.csv真實的E003）",
        "qa_answers": {
            "daily_routine": "阿嬤現在81歲，大概早上7點多起床，8點半、9點左右會出門，中午前就回來了。",
            "usual_places": "最常去的是傳統市場，走路大概10分鐘會到，有時候會順便去附近公園走走。",
            "recurring_schedule": "幾乎每天都會去市場買菜，公園散步大概一週會去2到3次。",
            "away_duration": "去市場通常一次要一個多小時，因為會跟認識的攤販聊天；公園散步大概半小時到一小時。",
            "caregiver_notes": "沒有特別要注意的，作息很固定。",
        },
    },
    {
        "elder_id": "E006",
        "label": "範例二：訪談內容模糊，都不太像既有型態（E006是剛登記、還沒有任何GPS歷史資料的全新長者，不是elderly_routes.csv裡已有的E系列）",
        "qa_answers": {
            "daily_routine": "爺爺作息很不固定，有時候整天都在家，有時候突然就說要出去晃晃，時間都不一定。",
            "usual_places": "去的地方也不固定，有時候去公園、有時候去很遠的地方看以前的朋友，距離差很多。",
            "recurring_schedule": "沒有什麼固定行程，看他當天心情。",
            "away_duration": "有時候半小時就回來，有時候要三四個小時才回來，差異很大。",
            "caregiver_notes": "希望能特別留意，因為行為模式真的很不固定，我們常常猜不到他今天會做什麼。",
        },
    },
    {
        "elder_id": "E002",
        "label": "範例三：同時符合多種型態，出現平手（長者＝elderly_routes.csv真實的E002）",
        "qa_answers": {
            "daily_routine": "奶奶現在74歲，大部分時間都待在家，出門的話通常也不會待太久。",
            "usual_places": "比較常去的是附近診所拿慢性病的藥，偶爾也會去市場買點東西，兩邊去的次數差不多。",
            "recurring_schedule": "看診跟去市場的頻率差不多，大概一週各1到2次，其他時間大部分都在家。",
            "away_duration": "不管是去診所還是去市場，通常半小時到一小時內就會回來。",
            "caregiver_notes": "沒有特別要注意的，大部分時間都在家很安靜。",
        },
    },
]


def main() -> None:
    # ⚠️ 2026-09-23更新：elder_id改用真實E系列（見上方DEMO_INTERVIEWS的
    # 說明），date仍是demo用的固定假日期，正式使用時應該用真正的入住訪談
    # 日期。這裡是展示log_new_type_candidate()／load_new_type_candidates()、
    # save_type_priority()怎麼用。
    demo_date = "2026-09-17"

    for demo_case in DEMO_INTERVIEWS:
        demo_elder_id = demo_case["elder_id"]
        label = demo_case["label"]
        qa_answers = demo_case["qa_answers"]

        print("=" * 70)
        print(f"{label}（demo elder_id：{demo_elder_id}）")
        print("=" * 70)

        print(build_interview_prompt(qa_answers))

        result = call_llm_intake_classifier(qa_answers)

        print("判斷結果：")
        print(json.dumps(result, ensure_ascii=False, indent=2))

        save_type_priority(demo_elder_id, result)
        print(f"→ 已將type_priority／is_new_type_candidate存進DB（data/elder_type_profile.db，elder_id：{demo_elder_id}）")

        log_new_type_candidate(demo_elder_id, demo_date, result)
        if result.get("is_new_type_candidate"):
            print(f"→ 已記錄進疑似第6型態候選名單（data/new_type_candidates.csv）")
        print()

    print("=" * 70)
    print("目前累積的疑似第6型態候選名單（供人工審查用）")
    print("=" * 70)
    candidates = load_new_type_candidates()
    if not candidates:
        print("目前沒有任何候選紀錄。")
    else:
        for record in candidates:
            print(
                f"- {record['elder_id']}（{record['date']}）："
                f"{record['new_type_observation']}"
            )


if __name__ == "__main__":
    main()
