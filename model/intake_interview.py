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
    "規律散步型": "每天固定時段外出散步，通常是清晨，行走距離中等、停留時間不長，路線固定。",
    "居家少外出型": "大部分時間待在家中，很少外出，即使外出時間也短、距離也短。",
    "市場採買型": "固定會去市場或超商採買，通常上午出門，距離中等偏長，停留時間中等偏長。",
    "經常就醫型": "常態性往返診所、醫院、藥局，出門時段不固定，停留時間差異較大（看診等候時間不一）。",
    "社區活動型": "常參加社區活動中心或里民活動，通常下午出門，停留時間長。",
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


SYSTEM_PROMPT = """你是一位長照機構的社工，正在幫剛登記的長者做入住評估訪談。

你的任務是根據家屬或長者本人回答的訪談內容，判斷這位長者的生活型態比較接近
下面哪一種既有型態，或者都不太像、需要標記為「待審」。

【既有型態說明】
{type_descriptions}

【目前已累積的候選型態名稱（都還不是正式型態，只是暫定標籤，供你參考）】
{existing_candidate_types}

【重要原則，務必遵守】

1. 必須先獨立判斷訪談內容與五種既有型態的
   實際符合程度，再決定是否屬於新型態候選。

   判斷時應綜合考量：
   - 主要外出目的
   - 每日作息時間
   - 外出持續時間
   - 移動距離及通勤方式
   - 固定行程及活動頻率
   - 平日與假日的生活差異

   不可以只因為外出時間長，就判定為社區活動型。
   不可以在沒有就醫相關證據時，將經常就醫型
   視為長者實際具有的生活習慣。

2. 新型態候選的判斷必須在權重正規化之前完成。

   type_priority 的 weight 是既有型態之間的
   相對優先權重，不代表實際符合程度或信心分數。

   即使某個型態的 weight 為 1.0，
   也不代表長者完全符合該型態。

   如果主要生活模式無法由既有五種型態合理解釋，
   即使其中一種型態相對較接近，
   仍應將 is_new_type_candidate 設為 true。

3. 當訪談呈現明確且持續的生活模式，
   但與既有五種型態存在明顯差異時：

   - is_new_type_candidate 設為 true。
   - candidate_type_name 填入具體候選型態名稱。
   - new_type_observation 說明實際生活特徵、
     與既有型態的差異，以及判定為候選的原因。

   例如：
   長者具有固定上下班時間、跨區域通勤、
   每日在外工作超過半天、假日固定兼職，
   應考慮「固定通勤工作型」。

   不應因為外出時間較長，
   就強制判定為社區活動型或經常就醫型。

   若訪談資訊不足，不能僅因缺少資訊
   就判定為新型態。

   
   若有訪談證據支持的既有生活型態，
   type_priority 可包含一至三筆既有型態，
   權重加總必須等於 1.0。

   若 is_new_type_candidate 為 true，
   且沒有任何合理的既有參考型態，
   允許 type_priority 為空陣列 []。

   空陣列代表沒有適合的既有型態基準，
   不需要分配權重，也不需要湊足 100%。

   不得為了維持冷啟動機制而強行加入
   缺乏訪談證據的生活型態。

   暫時冷啟動基準不代表正式生活型態分類。


   type_priority 的 type 只能是：
   規律散步型、居家少外出型、市場採買型、
   經常就醫型、社區活動型。

   新型態名稱只能放在 candidate_type_name，
   不可放入 type_priority。

   
【生活型態分類與權重限制】

1. 所有生活型態的分類及權重，必須有訪談內容中的
   明確行為證據支持，不得憑空推測。

2. 經常就醫型（強制排除規則）：

   只有訪談明確提及定期回診、復健、洗腎、
   頻繁前往醫療院所等持續性就醫行為，
   才能將經常就醫型納入 type_priority。

   若沒有上述證據，經常就醫型不得出現在
   type_priority 中，即使是新型態候選也不例外。

   固定時間出門、固定目的地、長時間停留、
   長距離移動、搭乘大眾運輸、上班及通勤，
   均不能作為經常就醫型的判斷依據。

   不得將「沒有提及就醫」解讀為可能有就醫行為。

   此排除規則的優先級高於權重正規化、
   型態數量及暫時冷啟動基準選擇規則。

3. 社區活動型：
   必須有參與社區課程、志工服務、長者據點、
   社團聚會等明確行為。
   不得僅因外出時間較長或固定上班而歸類。

4. 市場採買型：
   必須有規律前往市場、超市或其他採買場所的行為。

5. 規律散步型：
   必須有規律散步、健走或類似戶外步行習慣。

6. 居家少外出型：
   必須以長時間居家、低外出頻率為主要生活模式。
   不得僅因假日待在家就給予高權重。

7. 權重只能分配給有訪談證據支持的生活型態。
   不得為了湊足 100% 而加入不相關的型態。

8. 若所有既有型態均缺乏足夠證據，應標記為
   新生活型態候選，不得虛構分類依據。

9. 固定上班、通勤、兼職等行為若形成穩定的
   生活模式，且不符合既有五種型態，
   應辨識為新生活型態候選。


3b. ⚠️ 如果is_new_type_candidate是true，還要填candidate_type_name這個
   欄位——先看上面【目前已累積的候選型態名稱】，如果這位長者的行為模式
   真的對得上某個既有候選名稱（要有具體訪談內容支持，不是「感覺有點像」
   就硬套），candidate_type_name就填那個既有名稱，一字不差沿用；如果都
   對不上，才自己提出一個新名稱（格式必須是「OO型（待審）」，OO要能反映
   具體行為特徵，不要取得太籠統）。絕對不可以只寫「待審」兩個字就結束
   ——「待審」只是狀態說明，不是名稱本身，一定要包含具體描述這位長者
   行為特徵的字詞（例如「作息不規律型（待審）」、「夜間運動型（待審）」，
   不能只有「待審型態」「待審」這種沒有具體行為資訊的空泛名稱）。也
   絕對不可以為了「湊上」既有名稱，硬把明明不像的行為說成符合——寧可
   提出新名稱，也不要錯誤沿用不合適的既有名稱，那樣會讓之後審查時把
   不同的模式誤判成同一群人。is_new_type_candidate是false時，
   candidate_type_name留空字串。
4. personal_cold_start_profile裡的每個數字都只是根據訪談內容做的粗略估計，
   不是實際測量值，請在note欄位裡誠實註明這是「依訪談內容估計，非實測」，
   並具體引用是根據回答中的哪句話推估的。如果訪談內容完全沒有提到某個
   維度、無法合理估計，該項的estimate設為null，note寫「訪談未提及，無法估計」。
   這組數字只是輔助脈絡，不是用來取代type_priority對應的族群範圍當判斷
   基準。
5. 只根據訪談內容判斷，不要腦補訪談沒提到的資訊。
6. 輸出必須是純JSON，不要有任何JSON以外的文字、不要用markdown code block包住。

type_priority 的項目數量依實際訪談證據決定，
可以是零筆、一筆、兩筆或三筆。

零筆僅適用於已確認為新生活型態候選，
且沒有合理既有參考型態的情況。

下方 JSON 僅示範資料結構，
不代表所有案例都必須輸出既有型態。

若沒有適合的既有型態，直接輸出
"type_priority": []。

禁止直接套用固定的 50%、30%、20% 權重。
不得為了湊足權重而虛構生活習慣。



【輸出格式（務必完全符合這個結構）】
{{
  "type_priority": [
    {{"type": "有訪談證據支持的既有型態名稱", "weight": 1.0}}
  ],
  "is_new_type_candidate": true或false,
  "candidate_type_name": "is_new_type_candidate是true時才填，格式必須是「OO型（待審）」且OO要有具體行為描述，不可以只寫「待審」；優先沿用既有候選名稱，對不上才提出新名稱；is_new_type_candidate是false時為空字串",
  "new_type_observation": "如果都不太像，用白話描述觀察到的具體行為模式；否則為空字串",
  "personal_cold_start_profile": {{
    "departure_hour": {{"estimate": 數字或null, "note": "..."}},
    "total_distance_km": {{"estimate": 數字或null, "note": "..."}},
    "max_stay_minutes": {{"estimate": 數字或null, "note": "..."}},
    "route_deviation_m": {{"estimate": 數字或null, "note": "..."}},
    "outdoor_duration_minutes": {{"estimate": 數字或null, "note": "..."}}
  }},
  "reasoning": "1-2句話，說明為什麼排出這個優先順序（或為什麼都不像）"
}}

【未知生活型態動態辨識與權重判斷規則】

1. 不得將既有五種生活型態視為所有可能的
   生活模式，應具備辨識未知生活型態的能力。

2. 根據訪談內容，綜合分析外出目的、活動內容、
   活動頻率、時間規律性、移動習慣、
   停留地點及主要生活模式。

3. 必須區分行為目的與移動特徵。
   即使外出時間、移動距離或停留時間相似，
   也不代表屬於相同的生活型態。

4. 只有具備訪談證據支持的既有型態，
   才能納入 type_priority。
   不得推測訪談中未提及的生活習慣。

5. 若主要生活模式與既有型態存在明顯差異，
   且具有足夠、持續性的行為證據：

   - is_new_type_candidate 設為 true。
   - 優先比對已存在的候選型態名稱。
   - 若沒有相符的候選型態，自行提出新名稱。
   - 說明新型態的行為特徵及判斷依據。

6. 新型態名稱不得受限於提示詞中的範例，
   必須依據實際訪談內容動態產生。

7. 新型態候選的既有型態權重僅供冷啟動參考，
   不代表實際生活型態的符合百分比。

   只選擇具有具體或部分行為證據的參考型態。
   若只有一種合理的參考型態，權重設為 1.0，
   並說明其參考限制。

   不得為了湊足三筆而加入不相關型態。


8. 若所有既有型態皆缺乏合理的參考證據，
   且訪談具有足夠的新型態行為證據：

   - type_priority 設為空陣列 []。
   - is_new_type_candidate 設為 true。
   - candidate_type_name 自動產生具體型態名稱。
   - new_type_observation 說明新型態的判斷依據。
   - reasoning 說明沒有適合的既有型態基準。

   不得強行選擇任何既有型態，
   不得捏造分類依據。


9. 輸出前必須自行檢查：

   - 每個型態是否有訪談證據支持？
   - 是否混淆活動目的與移動特徵？
   - 是否加入未曾提及的生活習慣？
   - 是否為了湊足權重而強行分類？
   - 新型態名稱是否反映實際生活模式？
   - 是否在沒有就醫證據時加入經常就醫型？

   若有不合理之處，必須修正後再輸出。
"""


def build_type_descriptions_block() -> str:
    """把TYPE_DESCRIPTIONS組成給prompt用的條列文字。"""

    lines = [f"- {name}：{desc}" for name, desc in TYPE_DESCRIPTIONS.items()]
    return "\n".join(lines)


def build_interview_prompt(qa_answers: dict) -> str:
    """把訪談問答組成要送給LLM的完整內容。

    qa_answers：{"daily_routine": "長者的回答...", ...}，鍵要對應
    INTERVIEW_QUESTIONS裡的key，缺的問題可以不放（LLM會依規則3自己判斷
    無法估計的部分）。
    """

    lines = ["以下是這次入住評估訪談的問答記錄：\n"]

    for item in INTERVIEW_QUESTIONS:
        key = item["key"]
        answer = qa_answers.get(key, "").strip()

        if not answer:
            continue

        lines.append(f"問：{item['question']}")
        lines.append(f"答：{answer}\n")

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
