# 智慧異常路徑分析平台 — 資料產生與模型訓練

這個資料夾只包含整個專案裡「① 產生訓練資料」跟「② 訓練模型」這兩個階段的檔案，
本專案包含資料產生、模型訓練、資料庫與通知流程，以及家屬端網頁平台 CarePath（`web/`）。

## 資料夾結構與流程

`data/`底下分成三種東西，方便分清楚哪些能改、哪些是重新產生出來的：
- `data/raw/`：原始清冊（政府開放資料／使用者提供的名冊），不會被任何腳本覆寫。
- `data/results/`：所有驗證/實驗結果報告（誠實驗證、實驗數字），每次重跑對應腳本就會覆蓋。
- `data/`（最上層）：主要訓練資料（`elderly_routes.csv`、`population_routes.csv`）跟安全地標最終輸出，也是重新產生出來的，但因為是後續步驟的直接輸入，留在最上層比較清楚。

```
scripts/generate_synthetic_data.py   ① 模擬5位長者、每人120天的日常移動資料
        ↓ 產生
data/llm_output.json                 600筆原始模擬資料（JSON）
        ↓
convert.py                           檢查格式、轉換成訓練用表格
        ↓ 產生
data/elderly_routes.csv              訓練用資料表（6個特徵＋拜訪地點＋正確答案標籤）
        ↓
model/train.py                       ② 每位長者分別訓練一個GMM（高斯混合模型）
        ↓ 產生
models/E00X_model.pkl                 5個模型檔（每位長者一個，用全部正常資料訓練）
data/results/training_results_v2.csv  120天正式回測結果（含訓練時看過的資料，僅供參考）
data/results/validation_results.csv   誠實驗證結果（最後20%天數，模型完全沒看過，才是報告用的數字）
```

**⚠️ `data/elderly_routes.csv`是目前唯一「以人為主」的訓練資料集**——裡面是
5位真正命名的長者（E001~E005）本人的資料，`model/train.py`就是拿這份資料，
每位長者分別訓練一個專屬於他自己的GMM模型（`models/E00X_model.pkl`）。
`data/population_routes.csv`不是以人為主，那是給族群模型用的300位「虛擬」
長者資料，重點是「同型態換不同人會差多少」，不對應任何一位真正的長者。

`model/common.py`：train.py共用的邏輯（特徵定義、風險分級規則、白話異常原因產生等）。
`prompts/generate_elderly_data.txt`：最早期用來請LLM產生模擬資料的原始prompt，保留作紀錄，現在已改用 `generate_synthetic_data.py` 直接產生。

## 詳細文件索引

底下這幾份放在`docs/`資料夾，各自獨立成一個主題，內容比較細（設計原因、
版本演進、驗證數字、誠實揭露的限制），這份README保留總覽跟成果數字，
細節都連過去，不用整份捲到底找：

- [docs/personal_model.md](docs/personal_model.md)——個人模型：年齡性別欄位、
  「一人多型態」改版、演算法從IsolationForest改成GMM的原因與數字。
- [docs/safety_landmarks.md](docs/safety_landmarks.md)——安全地標資料：
  三份政府開放資料／使用者清冊怎麼整理成543筆安全地標，含近似定位邏輯
  跟已修復的檔名bug。
- [docs/population_model.md](docs/population_model.md)——族群模型：從第一版
  （5型態IsolationForest+投票）到第四版（混合GMM＋年齡性別＋一人多型態）
  的演進、群數上限、冷啟動天數實驗、門檻收縮設計。
- [docs/llm_prototypes.md](docs/llm_prototypes.md)——4支LLM相關雛形：入住
  訪談型態判斷、LLM先驗取代族群模型的探索性實驗、每日狀況摘要、對抗／
  邊緣案例測試。全部沒有真實API金鑰，跑的是mock/樣板替代邏輯。
- [docs/reschedule_and_realtime.md](docs/reschedule_and_realtime.md)——改期
  抑制規則（已接上正式通知流程）與即時位置異常判斷概念驗證（分級警示
  設計，模擬GPS軌跡）。
- [docs/anomaly_and_notifications.md](docs/anomaly_and_notifications.md)——
  異常情境分類模型、通知分級（高風險立即/中低風險摘要）、連續異常天數
  升級規則、通知文字示範。
- [PRIVACY_POLICY_DRAFT.md](PRIVACY_POLICY_DRAFT.md)——長者資料送LLM API的
  隱私處理原則草案（不是正式法遵文件）。

## 目前成果

- 5位長者、每人120天，共600筆模擬資料（一人多型態版），5個各自獨立訓練好的GMM模型。
- **正式回測正確率 95.83%**——這是模型對「全部資料（含訓練時已經看過的正常資料）」打分數算出來的，數字會偏樂觀，比較像是模型「有沒有背起來」的檢查，不是真正的預測能力。
- **誠實驗證正確率 90.00%，異常召回率 100.00%**——這是把每位長者的120天資料依日期切開，最後20%（約24天）完全不給模型看，另外訓練一份驗證用模型只拿來測這段「未來」資料算出來的，這個數字才是比較接近長者實際使用時的預期表現，也是建議對主管報告時要用的數字。異常召回率代表「真的發生異常的日子裡，AI有抓到幾成」，對安全監測用途來說，這個比整體正確率更重要。
- AI判斷異常時，會用白話文字說明原因（例如「外出時間比平常非常早：平常大約06:19，這次是02:30」），不是丟統計數字給人看。
- 政府開放資料＋使用者提供清冊整理出543筆安全地標，涵蓋警察服務據點、老人福利機構、日照中心三類。
- 型態設計從「一人一型態」改成「一人多型態」，個人模型演算法也跟著從IsolationForest改成GMM（詳見[docs/personal_model.md](docs/personal_model.md)），上面的90.00%/100%就是改版後的最新數字。
- 族群模型（給新長者冷啟動期間暫用）改成混合GMM，不用再切分5個型態、不用投票，誠實驗證正確率92.78%、異常召回率98.00%，比第一版（5型態IsolationForest+投票，84.89%/65.33%）大幅提升，已經很接近個人模型的90.00%/100%（詳見[docs/population_model.md](docs/population_model.md)）。
- 族群模型加入年齡、性別當輸入特徵（第三版），同樣行為數字會依長者年齡不同給出不同判斷；虛擬長者後來也改成「一人多型態」（第四版，更貼近真實情況），並把GMM群數上限訂在3群（1主要+2次要習慣，方便跟主管/家屬解釋），最終誠實驗證正確率91.13%、召回率87.67%、精確率73.26%（詳見[docs/population_model.md](docs/population_model.md)各版章節）。
- E001~E005（個人模型資料集）也加上固定的年齡、性別，跟族群模型共用同一套年齡區間分法，但只當資料紀錄用，不會餵給個人GMM——因為同一個人的年齡性別永遠不變，當模型特徵沒有任何區分訊號，個人模型的驗證數字（90.00%/100%）沒有變化（詳見[docs/personal_model.md](docs/personal_model.md)）。
- 新增異常情境分類模型（GMM判定異常之後，再判斷比較像6種情境的哪一種），誠實驗證跟跨資料來源測試都是100%正確率，但這是合成資料界線分明造成的，真實資料還沒驗證過（詳見[docs/anomaly_and_notifications.md](docs/anomaly_and_notifications.md)）。
- 通知分級功能已完成（高風險立即通知、中低風險累積成每週摘要），用誠實驗證資料模擬通知次數可減少12.1%，摘要文字格式也已經設計並示範出來（詳見[docs/anomaly_and_notifications.md](docs/anomaly_and_notifications.md)）。
- 修好安全地標的檔名對不上bug，543筆安全地標現在真的能被讀取、算出附近地標了（之前因為檔名寫錯，一直悄悄讀到空清單，詳見[docs/safety_landmarks.md](docs/safety_landmarks.md)）。
- 驗證了「族群模型累積夠天數後切換成個人模型」這個設計：召回率確實從10天就贏過族群模型，但正確率、精確率、F1即使累積到96天都還沒追上族群模型基準，代表這不是無腦切換就會變好的規則。後來用「門檻收縮」（族群模型跟個人模型的百分位排名依天數加權平均）解決了這個問題，收縮後在每個測試天數上F1都贏過族群模型基準，不用再挑一個切換的臨界點（詳見[docs/population_model.md](docs/population_model.md)，但K值選擇還沒有另外驗證過，屬於探索性結果）。
- 新增連續異常天數升級規則：連續3天以上判定異常，不管單日程度多低，都會升級成高風險立即通知，補上「持續惡化」這種單看一天看不出來的風險，不影響原本的正確率／召回率／精確率數字（詳見[docs/anomaly_and_notifications.md](docs/anomaly_and_notifications.md)）。星期幾特徵則實測後發現會讓GMM判斷變差（sandbox實驗證實，已經捨棄，沒有留在正式程式碼裡）。
- 新增LLM入住訪談雛形（`model/intake_interview.py`）：長者登記時用LLM扮演社工問出生活習慣，判斷比較接近現有5型態中的哪一種，或標記為待審的新型態候選；同時估計個人化冷啟動輪廓。目前沒有設定LLM API金鑰，展示用的是關鍵字比對的替代邏輯，不是真正的LLM判斷（詳見[docs/llm_prototypes.md](docs/llm_prototypes.md)）。
- 新增LLM每日狀況摘要雛形（`model/llm_daily_summary.py`）：不管當天正不正常，都用LLM把狀況寫成一段給家屬看的摘要，跟通知分級是分開的兩個機制（詳見[docs/llm_prototypes.md](docs/llm_prototypes.md)）。目前一樣沒有設定LLM API金鑰，展示用的是樣板式替代邏輯，不是真正的LLM生成結果。**已經跟改期抑制規則接起來**：摘要會主動講出「今天看起來像換一天做平常會做的事」這種脈絡，就算最後因為連續異常天數規則沒有真的降級，也會把兩件事講清楚，不會只講一半。
- 探索「LLM先驗取代族群模型當冷啟動起點」（`model/experiment_llm_coldstart_prior.py`）：結果好壞參半（K=15族群先驗較好、K=30 LLM先驗較好、K=60相近），沒有明確結論，且用的是手寫假設輸入，不是真的跑LLM訪談得到的結果（詳見[docs/llm_prototypes.md](docs/llm_prototypes.md)）。
- 新增改期抑制規則（`common.suppress_risk_for_familiar_routine()`）：異常情境分類器高信心度判斷是「停留過久」「行走距離突然增加」時風險降一級，「凌晨外出」「前往陌生地點」一律不降級，是批次版、不是即時版（詳見[docs/reschedule_and_realtime.md](docs/reschedule_and_realtime.md)）。信心門檻敏感度分析（`model/analyze_reschedule_threshold_sensitivity.py`）確認安全硬規則在60%/70%/80%三種門檻下都沒被繞過，但合成資料界線太乾淨，測不出門檻本身的真實取捨效果，要等真實資料才有意義。**已經接上正式通知流程（`model/train.py`）**，不再只是demo腳本，`training_results_v2.csv`／`validation_results.csv`的`risk_level`/`notification_text`會真的套用這條規則，跟「連續異常天數升級」規則同時存在時安全優先，實測有踩到覆蓋的案例、通知文字有正確講清楚。
- 補上「家屬登記改期」（`common.suppress_risk_for_registered_reschedule()`）：發現單靠統計代理指標猜，只能覆蓋「停留過久／行走距離突然增加」這兩種情境、且只降一級，沒有真正回答主管「只要確定是改期就完全不要通知」的問題。改成兩者並存：家屬登記過的那天，只要沒踩安全硬規則，直接完全抑制、不產生通知，覆蓋範圍也不限那兩種情境；沒登記的天維持原本的統計代理指標當保底。安全硬規則跟連續異常升級規則一樣不會被登記蓋掉（詳見[docs/reschedule_and_realtime.md](docs/reschedule_and_realtime.md)）。
- 新增即時位置異常判斷概念驗證（`model/demo_realtime_location_check.py`）：用模擬GPS軌跡示範「人還在外面就即時警示」的判斷邏輯，改成分級設計（正常／觀察中／推播警示＋距離提早觸發），不是單一時間門檻，重用安全地標資料；正式上線需要真實GPS資料來源，這次沒有。接上「家屬登記」（`common.load_registered_reschedules()`）：批次版改期抑制需要一整天彙總數字才能判斷，行程走到一半時算不出來、沒辦法即時套用，只有事前就知道的登記能在即時判斷當下用上——今天有登記時放寬「觀察中」／「警示」的時間門檻兩倍，但不影響「距離特別遠直接推播」這條；沒登記的改期，即時系統只能照原本門檻正常升級，只能靠事後每日摘要補充澄清。修正「距離特別遠直接推播」被安全地標檢查蓋過的問題：原本只要現在座標剛好落在任一安全地標附近（純屬巧合），不管距離家多遠都會判定正常，跳過距離快速通道，用真實地標資料驗證真的踩到了（一個地標剛好距家3.01公里，超過3公里的快速通道門檻）；已把距離判斷移到安全地標檢查之前（詳見[docs/reschedule_and_realtime.md](docs/reschedule_and_realtime.md)）。
- 修正每日摘要（`model/llm_daily_summary.py`）漏掉「家屬已登記改期」脈絡的問題：原本判斷「今天有沒有異常可以講」看的是`risk_level`，但登記抑制會把`risk_level`改寫成「正常」，導致其實有明顯異常行為（只是家屬已登記知情）的日子，被講成跟一般正常日一樣，跟每日摘要自己「不能因為正常就隨便帶過」的原則衝突。改成看不受抑制規則影響的`predicted_label`，並新增`registered_reschedule`欄位，讓摘要能區分「家屬親口登記」（確認、安心的語氣）跟「系統自己猜的熟悉例行模式」（懷疑的語氣）（詳見[docs/llm_prototypes.md](docs/llm_prototypes.md)）。
- 新增3支LLM雛形的對抗／邊緣案例測試（`model/test_llm_prototypes_edge_cases.py`）：25個奇怪輸入案例全部沒讓mock邏輯crash，順便發現2個值得記錄的行為（平手時型態判斷靠字典順序、population_std剛好等於0時機率密度會變-inf），測試範圍僅限mock邏輯，不代表真正LLM的表現（詳見[docs/llm_prototypes.md](docs/llm_prototypes.md)）。
- 草擬長者資料送LLM API的隱私處理原則草案（[PRIVACY_POLICY_DRAFT.md](PRIVACY_POLICY_DRAFT.md)）：整理入住訪談/每日摘要會送出哪些資料、風險在哪（主要是訪談自由文字沒有去識別化）、建議的處理原則，草案不是正式法遵文件，要交給主管/法務審過才能上線。

## 如何重新執行（需要先安裝 `pip install -r requirements.txt`）

```
python scripts/generate_synthetic_data.py   # 產生模擬資料（一人多型態版）
python convert.py                           # 轉成訓練用CSV
python model/train.py                       # 訓練5位長者的模型，並印出回測正確率（第一次跑還沒有anomaly_classifier.pkl，不會套用改期抑制規則，是正常現象——train_anomaly_classifier.py跑完後要重跑一次這支才會補上）
python scripts/build_safety_landmarks.py    # 整理三份原始清冊成安全地標資料
python scripts/generate_population_data.py  # 產生族群模型用的多虛擬長者資料
python model/train_population.py            # 訓練族群模型（混合GMM），並印出誠實驗證結果
python model/predict_population.py          # 示範怎麼用族群模型判斷新長者的資料
python model/inspect_population_model.py    # 把模型內容轉成白話文字印出來看
python model/experiment_coldstart_days.py   # 實驗個人模型要累積多少天才適合切換
python model/experiment_shrinkage_switchover.py # 實驗用門檻收縮取代一刀切的切換，效果好不好
python model/train_anomaly_classifier.py    # 訓練異常情境分類模型，並印出驗證結果（跑完後建議重跑一次 model/train.py，正式通知文字才會套用改期抑制規則）
python model/demo_enhanced_notification.py  # 示範加上情境分類後，通知文字會長怎樣
python model/simulate_notification_tiers.py # 模擬通知分級（高風險立即/中低風險摘要）能減少多少通知量
python model/demo_notification_digest.py    # 示範通知分級實際會發出的文字（即時通知+每週摘要，依時間序）
python model/intake_interview.py            # 示範LLM入住訪談判斷型態＋冷啟動輪廓（無API金鑰時用替代邏輯展示格式）
python model/llm_daily_summary.py           # 示範LLM每日狀況摘要（含正常日），無API金鑰時用替代邏輯展示格式
python model/test_llm_prototypes_edge_cases.py # 3支LLM雛形的對抗/邊緣案例測試（空白/矛盾/超長/亂碼/injection等）
python model/experiment_llm_coldstart_prior.py # 實驗用LLM先驗取代族群模型當冷啟動起點，效果好不好（結果好壞參半）
python model/demo_reschedule_suppression.py # 示範改期抑制規則套用前後的風險等級/通知文字對比
python model/analyze_reschedule_threshold_sensitivity.py # 改期抑制信心門檻（60%/70%/80%）敏感度分析
python model/demo_registered_reschedule.py  # 示範家屬登記改期後完全抑制通知，補上統計代理指標覆蓋不到的情境
python model/demo_realtime_location_check.py # 概念驗證：模擬GPS軌跡示範即時位置異常判斷邏輯
```

## 這個階段之後，接下來要做的事

訓練好的模型要真的派上用場，還需要接上：即時推論（單日資料丟進模型判斷）、
真實GPS/手機定位資料來源、家屬帳號與網頁介面、每日自動判斷與通知。
家屬端網頁平台 CarePath 已開始建置（見下方 web/ 說明）；真實 GPS 接收端、真實發送管道尚未完成。


## CarePath 智慧照護平台（web/）— 全部選單頁面與正式帳號系統已完成

- 後端 `web/backend`（Flask，預設讀資料庫副本 `data/cares_web.db`，`CARES_DB` 可改）；前端 `web/frontend`（React+Vite+TS、Tailwind、Ant Design、React Router、React Leaflet）。
- 啟動：雙擊 `web/start_carepath.bat`（後端＋已建置前端，開 http://localhost:5000），或 `start_backend.bat`＋`start_frontend.bat`（開發，http://localhost:5173）。
- 登入：正式帳號（Email＋密碼，scrypt 雜湊、HttpOnly Cookie Session、CSRF、頻率限制）、註冊、帳號設定、邀請碼綁定長者、建立長者（基本資料）、解除綁定。忘記密碼／Email 驗證尚未啟用（無 Email 服務）。展示快速登入只在 `CAREPATH_MODE=demo` 時存在。
- 首次使用：先為模擬家屬設定測試密碼 `cd web\backend; $env:CAREPATH_DEMO_PASSWORD="自訂密碼"; python seed_demo_accounts.py`，帳號清單見 `web/docs/帳號系統說明.md`。
- 資料庫：帳號系統 Migration `database_design/migrations/001_accounts.sql`（`apply_migration.py`，已套用）。
- GPS 接收（`POST /api/gps/ingest`）仍預留回 501。
- 測試：`python web/backend/test_api.py`（47）、`python web/backend/test_auth.py`（94）。文件：`web/docs/帳號系統說明.md`、`web/docs/API對應清單.md`。
