# 資料表規格（schema_spec）

整理日期：2026-10-29
範圍：智慧異常路徑分析平台（長者安全監測原型）的全部資料表，共 17 張。
狀態：**設計定案中，尚未實作。** 現有資料仍在 CSV、JSON、SQLite，本文件描述的是目標結構。

資料來源有兩種，每張表的標題會標明是哪一種：

- **截圖**：`資料表/` 資料夾裡的欄位圖，是目前最準的版本。
- **文件**：交接文件 `project_history_專案歷程總整理.md` §10.2。截圖沒有這幾張表，欄位為暫擬，需要確認。

---

## 0. 閱讀說明

### 型態

| 寫法 | 意思 |
|---|---|
| `INTEGER` | 整數；流水號、天數、0／1 旗標都用它 |
| `TEXT` | 文字；日期與時間也存成 TEXT |
| `TEXT (JSON)` | 存 JSON 字串的文字欄位 |
| `REAL` | 小數 |
| `BOOLEAN` | 是／否（SQLite 實際存 0／1） |

### 鍵

| 標記 | 意思 |
|---|---|
| `PK` | 主鍵 |
| `PK, FK` | 同時是主鍵與外鍵（複合主鍵的一部分，或 1 對 1） |
| `FK → 表.欄位` | 外鍵，資料庫會自動檢查 |
| `FK~ → 表.欄位` | **軟性對應**：只存值，資料庫不檢查，靠程式維持一致。跨檔案（個人通知庫對共用庫）一定是軟性 |
| `UK` | 唯一鍵 |

### 必填

「必填」欄寫截圖上標示的內容：`必填` 或 `可空`。截圖沒有標示的寫 `—`，建立資料表時再決定。

---

## 1. 資料庫分布

| 資料庫 | 內容 |
|---|---|
| **共用資料庫** | 16 張表。全體長者放同一張，用 `user_id` 區分 |
| **個人通知庫** | 只有 `notifications` 一張表。**每位長者一個檔案**，例如 `notifications_E001` |

個人通知庫指向共用庫的欄位（`family_id`、`trigger_point_id`、`alert_id`、`reschedule_id`、`date`）全部是軟性對應。

---

## 2. 表總覽

| # | 表名 | 中文 | 所在庫 | 主鍵 | 外鍵（指向） | 來源 |
|---|---|---|---|---|---|---|
| 1 | `elders` | 長者基本資料 | 共用 | `user_id` | — | 截圖 |
| 2 | `elder_type_profile` | 長者登記的型態 | 共用 | `user_id` | `user_id` → elders | 截圖 |
| 3 | `family_members` | 家屬 | 共用 | `family_id` | `user_id` → elders | 截圖 |
| 4 | `type_definitions` | 型態定義 | 共用 | `type_id` | — | 文件 |
| 5 | `new_type_candidates` | 疑似新型態候選 | 共用 | `candidate_id` | `user_id` → elders | 文件 |
| 6 | `type_review_log` | 型態審查紀錄 | 共用 | `review_id` | `candidate_id` → new_type_candidates；`type_id` → type_definitions | 文件（欄位暫擬） |
| 7 | `gps_points` | 即時 GPS 原始點 | 共用 | `point_id` | `user_id` → elders | 截圖 |
| 8 | `realtime_alerts` | 即時警示 | 共用 | `alert_id` | `user_id` → elders；`trigger_point_id` → gps_points | 截圖 |
| 9 | `daily_features` | 每日特徵 | 共用 | (`user_id`, `date`) | `user_id` → elders | 截圖 |
| 10 | `daily_results` | 每日判斷結果 | 共用 | (`user_id`, `date`) | `user_id` → elders | 截圖 |
| 11 | `daily_summaries` | 每日摘要 | 共用 | (`user_id`, `date`) | `user_id` → elders | 文件（欄位暫擬） |
| 12 | `model_registry` | 模型版本 | 共用 | `model_id` | `user_id` → elders | 截圖 |
| 13 | `reschedule_registrations` | 家屬登記改期 | 共用 | `reschedule_id` | `user_id` → elders；`family_id` → family_members | 截圖 |
| 14 | `notifications` | 通知紀錄 | **個人通知庫** | `notification_id` | 全部為軟性對應 | 截圖 |
| 15 | `family_feedback` | 家屬回饋 | 共用 | `feedback_id` | `user_id` → elders；`family_id` → family_members；`notification_id` ~→ notifications | 截圖 |
| 16 | `llm_call_log` | LLM 呼叫紀錄 | 共用 | `call_id` | `user_id` → elders（可空） | 截圖 |
| 17 | `safety_landmarks` | 安全地標 | 共用 | `landmark_id` | — | 文件（欄位暫擬） |

---

## 3. 各表欄位

### 3.1 長者與家屬

#### `elders`　長者基本資料　（共用庫・截圖）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `user_id` | 長者編號 | TEXT | PK | 必填 | 例如 E001 |
| `display_name` | 稱呼 | TEXT | | 可空 | 例如「王阿嬤」，通知文字用 |
| `age` | 年齡 | INTEGER | | 必填 | |
| `age_bracket` | 年齡區間 | TEXT | | 必填 | 例如 `65-74歲` |
| `gender` | 性別 | TEXT | | 必填 | |
| `home_lat` | 住家緯度 | REAL | | 必填 | 即時判斷算離家距離用 |
| `home_lng` | 住家經度 | REAL | | 必填 | 同上 |
| `known_places` | 熟悉地點 | TEXT (JSON) | | 可空 | 格式見下 |
| `registered_at` | 註冊時間 | TEXT | | 必填 | 用來算累積了幾天資料 |
| `status` | 狀態 | TEXT | | 必填 | `使用中`、`停用` |

`known_places` 的格式（文件）：`[{"name": "...", "lat": ..., "lng": ..., "source": "..."}]`，`source` 為「入住訪談」「家屬登記」「累積資料統計」三者之一。熟悉地點不另建表，日後需依到訪次數自動更新時再拆。

不放在這張表的欄位：`persona_type`（合成標籤）、`analysis_path`（可由正常資料天數算出）、家屬 id（家屬表放 `user_id`）。

#### `elder_type_profile`　長者登記的型態　（共用庫・截圖，共 9 欄）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `user_id` | 長者編號 | TEXT | PK, FK → elders.user_id | 必填 | 截圖只標主鍵；外鍵出自 ERD 設計，與 `elders` 是 1 對 1 |
| `type_priority` | 型態優先序 | TEXT (JSON) | | 必填 | 前 3 名＋權重，格式見下 |
| `is_new_type_candidate` | 是否疑似新型態 | INTEGER (0 或 1) | | 必填 | |
| `personal_cold_start_profile` | 個人冷啟動估計 | TEXT (JSON) | | 可空 | LLM 估的 5 個特徵，僅供參考，不取代族群範圍 |
| `new_type_observation` | 新型態觀察描述 | TEXT | | 可空 | |
| `interview_text` | 入住訪談原文 | TEXT | | 可空 | 涉及隱私，需先確認隱私政策 |
| `llm_model` | 分類所用模型 | TEXT | | 必填 | 真實 LLM 填模型名稱；退回 mock 填 `mock` |
| `created_at` | 首次登記時間 | TEXT | | 必填 | 只在第一次登記時寫入，之後覆蓋不改 |
| `updated_at` | 最後更新時間 | TEXT | | 必填 | 每次寫入都更新 |

`type_priority` 的格式：`[{"type": "市場採買型", "weight": 0.6}, {"type": "規律散步型", "weight": 0.3}, {"type": "居家少外出型", "weight": 0.1}]`，權重加總為 1。型態名稱對應 `type_definitions.type_name`，但存在 JSON 裡，所以是軟性對應。

#### `family_members`　家屬　（共用庫・截圖）

一位長者可以有多位家屬，一筆資料代表「某位家屬負責某位長者」。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `family_id` | 家屬編號 | TEXT | PK | — | 每筆關係的唯一代號 |
| `user_id` | 長者編號 | TEXT | FK → elders.user_id | 必填 | 這位家屬負責哪位長者 |
| `name` | 家屬姓名 | TEXT | | 必填 | 通知與登記紀錄上顯示 |
| `relationship` | 與長者的關係 | TEXT | | 必填 | 例如 `子女`、`配偶`、`看護` |
| `is_primary` | 是否為主要聯絡人 | INTEGER (0 或 1) | | 必填 | 1 代表通知優先發給他；每位長者建議只有一位為 1 |
| `phone` | 聯絡電話 | TEXT | | 可空 | 高風險通知的備用聯絡方式 |
| `notify_channel` | 通知方式 | TEXT | | 必填 | 例如 `App 推播`、`簡訊` |
| `notify_level` | 通知偏好 | TEXT | | 必填 | 例如 `全部`、`只收高風險`，對應通知分級 |
| `created_at` | 建立時間 | TEXT | | 必填 | 家屬加入的時間 |
| `status` | 狀態 | TEXT | | — | `使用中`、`停用`；截圖的限制欄被遮住 |

### 3.2 型態參考（截圖沒有這三張，欄位依交接文件）

#### `type_definitions`　型態定義　（共用庫・文件）

採用中的型態與 5 個特徵的族群範圍。目前範圍寫死在 `population_profiles.py`，不會隨時間更新；日後以 `version`、`valid_from`、`valid_to` 管理，新範圍由人工審核才生效。主要給程式規則做冷啟動範圍比對，LLM 只用型態名稱與審查參考。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `type_id` | 型態編號 | INTEGER | PK | |
| `type_name` | 型態名稱 | TEXT | UK | 例如 `市場採買型` |
| `status` | 狀態 | TEXT | | `採用`、`待審`、`停用` |
| `description` | 說明 | TEXT | | |
| `departure_min`、`departure_max` | 出門時間範圍 | REAL | | 單位：小時 |
| `distance_min`、`distance_max` | 距離範圍 | REAL | | 單位：公里 |
| `max_stay_min`、`max_stay_max` | 最長停留範圍 | REAL | | 單位：分鐘 |
| `deviation_min`、`deviation_max` | 路線偏移範圍 | REAL | | 單位：公尺 |
| `outdoor_min`、`outdoor_max` | 在外時間範圍 | REAL | | 單位：分鐘 |
| `source` | 來源 | TEXT | | |
| `version` | 版本 | INTEGER | | |
| `valid_from`、`valid_to` | 生效日、失效日 | TEXT | | |
| `created_at`、`updated_at` | 建立、更新時間 | TEXT | | |

5 個型態：規律散步型、居家少外出型、市場採買型、經常就醫型、社區活動型。

#### `new_type_candidates`　疑似新型態候選　（共用庫・文件）

待審名單。同一候選累積 ≥3 位長者才由 LLM 歸群，再由人決定是否採用。同一位長者多次標記各留一筆。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `candidate_id` | 候選編號 | INTEGER | PK | 新增 |
| `user_id` | 長者編號 | TEXT | FK → elders.user_id | |
| `date` | 標記日期 | TEXT | | |
| `type_priority` | 型態優先序 | TEXT (JSON) | | |
| `candidate_type_name` | 候選名稱 | TEXT | | 格式「OO型（待審）」，讓不同長者的疑似新型態能對上同一個名稱 |
| `new_type_observation` | 觀察描述 | TEXT | | |
| `is_mock` | 是否 mock 產生 | INTEGER | | 新增 |
| `review_status` | 審查狀態 | TEXT | | `未審`、`已歸群`、`已採用`、`已否決`；新增 |

#### `type_review_log`　型態審查紀錄　（共用庫・文件，欄位暫擬）

文件只說「誰在何時採用或否決某候選」，外鍵為 `candidate_id`、`type_id`。以下欄位是暫擬。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `review_id` | 審查編號 | INTEGER | PK | |
| `candidate_id` | 對應候選 | INTEGER | FK → new_type_candidates.candidate_id | |
| `type_id` | 採用後的型態 | INTEGER | FK → type_definitions.type_id | 否決時為空 |
| `decision` | 決定 | TEXT | | `採用`、`否決` |
| `reviewed_by` | 審查人 | TEXT | | |
| `reviewed_at` | 審查時間 | TEXT | | |
| `note` | 備註 | TEXT | | |

### 3.3 即時通道

#### `gps_points`　即時 GPS 原始點　（共用庫・截圖）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `point_id` | 定位點編號 | INTEGER | PK | — | |
| `user_id` | 長者編號 | TEXT | FK → elders.user_id | — | |
| `recorded_at` | 定位時間 | TEXT | | 必填 | 日期加時間，到秒 |
| `lat` | 緯度 | REAL | | 必填 | |
| `lng` | 經度 | REAL | | 必填 | |
| `accuracy_m` | 定位誤差 | REAL | | 可空 | 單位：公尺 |
| `source` | 來源 | TEXT | | 必填 | `手機` 或 `模擬` |

GPS 原始點存不存、保留多久，仍是未決事項（見 §6）。

#### `realtime_alerts`　即時警示　（共用庫・截圖）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `alert_id` | 警示編號 | INTEGER | PK | — | |
| `user_id` | 長者編號 | TEXT | FK → elders.user_id | — | |
| `trigger_point_id` | 觸發定位點 | INTEGER | FK → gps_points.point_id | 可空 | |
| `date` | 警示日期 | TEXT | | 必填 | 批次判斷用它對應當天 |
| `alert_time` | 警示時間 | TEXT | | 必填 | |
| `tier` | 警示等級 | TEXT | | 必填 | `觀察中` 或 `推播警示` |
| `distance_from_home_km` | 離家距離 | REAL | | 必填 | 單位：公里 |
| `reason` | 觸發原因 | TEXT | | 必填 | 例如「距離特別遠快速通道」 |

允許同一天多筆警示，所以主鍵是流水號；現有程式以 (`user_id`, `date`) 為鍵、只留最後一筆，改實作時要同步改 `common.py`。

### 3.4 批次判斷

#### `daily_features`　每日特徵　（共用庫・截圖）

一人一天一筆。現況即 `elderly_routes.csv`。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `user_id` | 長者編號 | TEXT | PK, FK → elders.user_id | — | 主鍵之一 |
| `date` | 日期 | TEXT | PK | — | 主鍵之一 |
| `departure_hour` | 出門時間 | REAL | | 可空 | 單位：小時，24 小時制，8.8 代表約 8:48 |
| `total_distance_km` | 總行走距離 | REAL | | 可空 | 單位：公里 |
| `max_stay_minutes` | 單一地點最長停留 | REAL | | 可空 | 單位：分鐘 |
| `route_deviation_m` | 路線偏移 | REAL | | 可空 | 單位：公尺，偏離平常路線的程度 |
| `unknown_location_count` | 陌生地點數 | INTEGER | | 必填 | 當天去了幾個不熟悉的地點；大於 0 會直接列高風險 |
| `outdoor_duration_minutes` | 在外時間 | REAL | | 可空 | 單位：分鐘 |
| `visited_places` | 走訪地點路線 | TEXT | | 可空 | 文字路線，例如「家 → 診所 → 家」；改期登記的 `expected_place` 比對用它 |

截圖在 `visited_places` 之後被截斷，可能還有欄位。文件建議新增 `point_count`、`computed_at`、`source`（見 §6）。不放 `persona_type`、`scenario`、`expected_label`（合成答案）；`age`、`age_bracket`、`gender` 只放 `elders`。

#### `daily_results`　每日判斷結果　（共用庫・截圖）

沿用 `train.py` 現有輸出。這張表是每日摘要的輸入，也是歷史趨勢與連續異常計算的來源。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `user_id` | 長者編號 | TEXT | PK, FK → elders.user_id | 主鍵之一 |
| `date` | 日期 | TEXT | PK | 主鍵之一 |
| `model_result` | 模型原始輸出 | INTEGER | | 1 代表正常，-1 代表異常 |
| `predicted_label` | 預測標籤 | TEXT | | `normal` 或 `abnormal` |
| `anomaly_score` | 異常分數 | REAL | | GMM 的對數似然，越低越不像平常 |
| `reason` | 異常原因 | TEXT | | 哪些特徵偏離，用分號連起來 |
| `risk_level` | 風險等級 | TEXT | | 四層覆蓋鏈走完的最終結果 |
| `notification_text` | 通知文字 | TEXT | | 給家屬的文字，正常日為空；**擬拿掉**，改只存在 `notifications.message` |
| `consecutive_abnormal_days` | 連續異常天數 | INTEGER | | 達 3 天升為高風險 |
| `predicted_scenario` | 預測情境 | TEXT | | 情境分類器判斷的異常類型 |
| `scenario_confidence` | 情境信心度 | REAL | | 達 0.7 才會觸發熟悉行程抑制 |
| `familiar_routine_suspected` | 疑似熟悉行程 | BOOLEAN | | 是否觸發熟悉行程抑制 |
| `registered_reschedule` | 有登記改期 | BOOLEAN | | 當天有沒有家屬登記 |
| `realtime_alert_merged` | 已合併即時警示 | BOOLEAN | | 當天有無即時警示被併進通知 |

截圖在最後一欄之後有捲動箭頭，可能還有欄位。文件建議新增 `analysis_path`、`model_id`、`computed_at`（見 §6）。不放 `expected_label`、`prediction_correct`（驗證專用）。

#### `daily_summaries`　每日摘要　（共用庫・文件，欄位暫擬）

與判斷結果分開存，重新生成摘要時不動判斷。文件只有「摘要文字、使用的模型、產生時間」。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `user_id` | 長者編號 | TEXT | PK, FK → elders.user_id | |
| `date` | 日期 | TEXT | PK | 與 `daily_results` 1 對 1 |
| `summary_text` | 摘要文字 | TEXT | | |
| `llm_model` | 使用的模型 | TEXT | | |
| `generated_at` | 產生時間 | TEXT | | |

#### `model_registry`　模型版本　（共用庫・截圖）

記錄每位長者個人 GMM 的每次訓練。這是個人 GMM 的版本，不是 LLM 模型。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `model_id` | 模型編號 | INTEGER | PK | — | 流水號，每次訓練一筆，不覆蓋舊的 |
| `user_id` | 長者編號 | TEXT | FK → elders.user_id | — | 這是哪位長者的個人模型 |
| `trained_at` | 訓練時間 | TEXT | | — | |
| `train_days` | 訓練用資料天數 | INTEGER | | — | 用了幾天正常資料，冷啟動轉個人時用來確認 |
| `threshold` | 異常判斷門檻 | REAL | | — | 目前以正常資料第 5 百分位數校準 |
| `n_components` | GMM 群數 | INTEGER | | 可空 | 模型結構參數 |
| `file_path` | 模型檔路徑 | TEXT | | — | 對應 `.pkl` 位置，檔名要包含版本，避免覆蓋 |
| `is_active` | 是否為目前使用中 | INTEGER | | — | 每位長者同時只有一版為 1 |
| `validation_accuracy` | 驗證正確率 | REAL | | 可空 | 訓練時切出的未見過資料的正確率，不是回測的樂觀數字 |

### 3.5 登記、通知與回饋

#### `reschedule_registrations`　家屬登記改期　（共用庫・截圖）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `reschedule_id` | 改期登記編號 | INTEGER | PK | — | 新增。同一天登記兩次時才不會互相覆蓋 |
| `user_id` | 長者編號 | TEXT | FK → elders.user_id | — | 現有 |
| `date` | 改期日期 | TEXT | | 必填 | 現有。哪一天的行程有變動 |
| `note` | 登記說明 | TEXT | | 必填 | 現有。家屬用自己的話寫的原因 |
| `expected_place` | 預期地點 | TEXT | | 可空 | 現有。地點關鍵字，例如「診所」；程式用文字包含比對 |
| `expected_time_window` | 預期出門時段 | TEXT | | 可空 | 現有。24 小時制區間，例如 `12-18`；只比對出門時間 |
| `family_id` | 登記的家屬 | TEXT | FK → family_members.family_id | — | 新增。多位家屬時，要知道是誰登記的 |
| `registered_at` | 登記時間 | TEXT | | 必填 | 新增。家屬是什麼時候登記的 |
| `consistency_result` | 一致性比對結果 | TEXT | | 可空 | 新增。登記內容跟當天實際行為比對的結果，例如「一致」「兜不起來」「無結構化欄位無法比對」 |

兩個結構化欄位（`expected_place`、`expected_time_window`）都空時，只算文字備註，不做一致性比對。通知的處理結果由 `notifications` 承擔，不放這張表。

#### `notifications`　通知紀錄　（**個人通知庫**・截圖，共 15 欄）

每位長者一個檔案，檔案內只有這一張表。檔案裡雖然只有一位長者，`user_id` 仍保留，匯出或合併時才分得出來。被抑制的通知也留一筆（`status` = `已抑制`，`message` 與 `sent_at` 留空），晚上批次靠查這張表知道「今天通知過沒有」。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `notification_id` | 通知編號 | INTEGER | PK | — | 流水號，每個個人檔案內從 1 開始 |
| `user_id` | 長者編號 | TEXT | FK~ → elders.user_id | 必填 | |
| `family_id` | 收件家屬 | TEXT | FK~ → family_members.family_id | 必填 | 發給哪位家屬，多位家屬就多筆 |
| `date` | 所屬日期 | TEXT | FK~ → daily_results (`user_id`, `date`) | 必填 | |
| `source` | 來源 | TEXT | | 必填 | `即時` 或 `批次` |
| `trigger_point_id` | 觸發定位點 | INTEGER | FK~ → gps_points.point_id | 可空 | 即時通知才有 |
| `triggered_at` | 觸發時間 | TEXT | | 可空 | 即時通知才有；直接存一份，不依賴 GPS 點是否保留 |
| `alert_id` | 對應即時警示 | INTEGER | FK~ → realtime_alerts.alert_id | 可空 | 即時通知才有 |
| `reschedule_id` | 對應改期登記 | INTEGER | FK~ → reschedule_registrations.reschedule_id | 可空 | 被抑制或降級是因為哪筆登記時填 |
| `risk_level` | 風險等級 | TEXT | | 必填 | `高風險`、`中風險`、`低風險`、`正常` |
| `status` | 處理狀態 | TEXT | | 必填 | `已發送`、`已抑制`、`發送失敗` |
| `message` | 通知文字 | TEXT | | 可空 | 實際發給家屬的內容；被抑制時留空 |
| `created_at` | 產生時間 | TEXT | | 必填 | 系統決定通知的時間 |
| `sent_at` | 發送時間 | TEXT | | 可空 | 實際送出的時間；被抑制時留空 |
| `read_at` | 家屬已讀時間 | TEXT | | 可空 | 還沒讀就是空 |

批次通知的觸發欄位（`trigger_point_id`、`triggered_at`、`alert_id`）為空。

#### `family_feedback`　家屬回饋　（共用庫・截圖，上線後才需要）

事後評價，用來累積真實標籤、日後校正門檻和規則。和改期登記不同：改期是事前告知、影響當天判斷；回饋是事後評價、不影響當天。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `feedback_id` | 回饋編號 | INTEGER | PK | — | 流水號 |
| `user_id` | 長者編號 | TEXT | FK → elders.user_id | — | 針對哪位長者的通知 |
| `notification_id` | 對應通知 | INTEGER | FK~ → notifications.notification_id | — | 通知在個人檔案，所以是軟性對應 |
| `family_id` | 回饋的家屬 | TEXT | FK → family_members.family_id | — | 誰回饋的；兩張表同在共用庫，可用一般外鍵 |
| `verdict` | 判定 | TEXT | | — | `準確`、`誤報`、`漏報` |
| `reason_category` | 原因類別 | TEXT | | 可空 | 誤報或漏報的原因 |
| `comment` | 備註 | TEXT | | 可空 | 自由文字 |
| `created_at` | 回饋時間 | TEXT | | — | |

### 3.6 系統

#### `llm_call_log`　LLM 呼叫紀錄　（共用庫・截圖，上線後才需要）

用來控管成本與評估品質。**不存完整提示詞與回應（隱私），永不存金鑰。**

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `call_id` | 呼叫編號 | INTEGER | PK | — | 流水號 |
| `called_at` | 呼叫時間 | TEXT | | — | |
| `feature` | 功能 | TEXT | | — | `入住訪談`、`每日摘要`、`候選名單分析`、`新型態建議` |
| `user_id` | 長者編號 | TEXT | FK → elders.user_id | 可空 | 型態審查那沒有單一長者，所以可空 |
| `model` | 模型 | TEXT | | — | 例如 `gpt-4o-mini`；用 mock 時記 `mock` |
| `is_mock` | 是否為 mock | INTEGER | | — | 區分真實 LLM 和退回的備援 |
| `input_tokens` | 輸入 token 數 | INTEGER | | 可空 | 算成本用 |
| `output_tokens` | 輸出 token 數 | INTEGER | | 可空 | 算成本用 |
| `status` | 結果狀態 | TEXT | | — | `成功`、`格式錯誤`、`呼叫失敗` |
| `rule_violation` | 違反的規則 | TEXT | | 可空 | 例如 `type_priority 為空`，對應程式 `_warn_if_result_violates_rules` 的警告 |

#### `safety_landmarks`　安全地標　（共用庫・文件，欄位暫擬）

全體共用的警察、醫院、日照中心、老人福利機構座標。目前是 JSON，可維持，這裡只是列入表清單。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `landmark_id` | 地標編號 | INTEGER | PK | |
| `name` | 名稱 | TEXT | | |
| `category` | 類別 | TEXT | | 警察、醫院、日照中心、老人福利機構 |
| `lat` | 緯度 | REAL | | |
| `lng` | 經度 | REAL | | |

---

## 4. 關聯一覽

「子表」是帶外鍵的那一邊，「父表」是被指向的那一邊。

### 4.1 以 `user_id` 指向 `elders` 的關聯

全部是「一位長者對多筆」，`elder_type_profile` 例外是 1 對 1。

| 子表 | 欄位 | 種類 | 基數 | 備註 |
|---|---|---|---|---|
| `elder_type_profile` | `user_id` | 硬 | 1 對 1 | 同時是主鍵 |
| `family_members` | `user_id` | 硬 | 1 對多 | |
| `new_type_candidates` | `user_id` | 硬 | 1 對多 | |
| `gps_points` | `user_id` | 硬 | 1 對多 | |
| `realtime_alerts` | `user_id` | 硬 | 1 對多 | |
| `daily_features` | `user_id` | 硬 | 1 對多 | 與 `date` 組成主鍵 |
| `daily_results` | `user_id` | 硬 | 1 對多 | 與 `date` 組成主鍵 |
| `daily_summaries` | `user_id` | 硬 | 1 對多 | 與 `date` 組成主鍵 |
| `model_registry` | `user_id` | 硬 | 1 對多 | 每位長者同時只有一版 `is_active` = 1 |
| `reschedule_registrations` | `user_id` | 硬 | 1 對多 | |
| `family_feedback` | `user_id` | 硬 | 1 對多 | |
| `llm_call_log` | `user_id` | 硬 | 1 對多 | 可空 |
| `notifications` | `user_id` | **軟** | 1 對多 | 跨檔案 |

### 4.2 其他關聯

| 子表.欄位 | 父表.欄位 | 種類 | 基數 | 備註 |
|---|---|---|---|---|
| `realtime_alerts.trigger_point_id` | `gps_points.point_id` | 硬 | 多對 1 | 可空 |
| `reschedule_registrations.family_id` | `family_members.family_id` | 硬 | 多對 1 | |
| `family_feedback.family_id` | `family_members.family_id` | 硬 | 多對 1 | |
| `type_review_log.candidate_id` | `new_type_candidates.candidate_id` | 硬 | 多對 1 | |
| `type_review_log.type_id` | `type_definitions.type_id` | 硬 | 多對 1 | |
| `daily_summaries` (`user_id`, `date`) | `daily_results` (`user_id`, `date`) | 硬 | 1 對 1 | |
| `daily_results` (`user_id`, `date`) | `daily_features` (`user_id`, `date`) | 硬 | 1 對 1 | 判斷結果由當天特徵算出 |
| `elder_type_profile.type_priority` | `type_definitions.type_name` | **軟** | 多對多 | 存在 JSON 裡，無外鍵 |
| `notifications.family_id` | `family_members.family_id` | **軟** | 多對 1 | 跨檔案 |
| `notifications.trigger_point_id` | `gps_points.point_id` | **軟** | 多對 1 | 可空 |
| `notifications.alert_id` | `realtime_alerts.alert_id` | **軟** | 多對 1 | 可空 |
| `notifications.reschedule_id` | `reschedule_registrations.reschedule_id` | **軟** | 多對 1 | 可空 |
| `notifications` (`user_id`, `date`) | `daily_results` (`user_id`, `date`) | **軟** | 多對 1 | |
| `family_feedback.notification_id` | `notifications.notification_id` | **軟** | 多對 1 | 跨檔案 |

---

## 5. 跨表設計規則

1. **主鍵策略**：每日特徵、每日結果、每日摘要用 (`user_id`, `date`) 複合主鍵；其餘用單一流水號。
2. **日期與時間**：一律存成 `TEXT`；`recorded_at` 要到秒。
3. **軟性對應要靠程式維持一致**：個人通知庫是獨立檔案，SQLite 無法跨檔案做外鍵，寫入通知前要先確認對應的警示、登記、家屬存在。
4. **合成資料專用欄位不進資料庫**：`persona_type`、`scenario`、`expected_label`、`prediction_correct` 只在驗證流程的 CSV 裡，不放進正式表。
5. **LLM 相關**：`llm_call_log` 不存完整提示詞與回應；任何表都不存金鑰。

---

## 6. 建議新增與待確認

### 6.1 本次程式改動衍生的欄位（尚未進截圖）

這些是 2026-10-27 起改即時判斷流程時產生的需求，**欄位名稱是暫擬的**，要不要存、存在哪裡，由你決定。

| 表 | 欄位 | 型態 | 說明 |
|---|---|---|---|
| `realtime_alerts` | `registration_check` | TEXT | 登記確認結果：`無登記`、`一致已抑制`、`不一致仍通知`、`快速通道略過`。對應「即時等級 → 登記確認 → 超過門檻觸發」的新流程 |
| `elders` | `far_distance_km` | REAL | 這位長者的快速通道離家距離（個人化）。新帳號從 3～5 公里起（依型態優先序），累積 20 天以上正常資料後依活動範圍調整，夾在 3～10 公里 |
| `elders` | `far_distance_basis` | TEXT | 距離依據：型態起始值，或活動範圍 |

目前程式是即時算出這個距離，沒有存；若要稽核「當時用的是幾公里」，才需要存。

### 6.2 交接文件建議新增、截圖尚未包含的欄位

| 表 | 建議欄位 |
|---|---|
| `daily_features` | `point_count`、`computed_at`、`source` |
| `daily_results` | `analysis_path`（個人 GMM 或冷啟動）、`model_id`（→ `model_registry`）、`computed_at` |

### 6.3 未決事項

1. 型態檔案（`elder_type_profile`）是否與 `elders` 合併。
2. GPS 原始點存不存、保留多久。
3. 警示與改期登記是否允許同一天多筆（本文件已按多筆設計，主鍵用流水號）。
4. `type_priority` 要不要改成「長者—型態—權重」的關聯表（現為 JSON 字串，無外鍵）。
5. `family_feedback`、`llm_call_log`、`model_registry` 現階段是否先不建，等有真實使用者再做。
6. `daily_results.notification_text` 是否拿掉。
7. 截圖有被截斷的欄位（`family_members.status` 的限制欄、`daily_features` 與 `daily_results` 的尾端）需要完整圖確認。
8. 型態審查紀錄、每日摘要、安全地標三張表的欄位為暫擬，需要確認。

### 6.4 搬遷建議

原型階段（5 位合成長者）資料四散在 CSV、JSON、SQLite、寫死在程式的座標與範圍，沒有造成錯誤，**不急著動程式**。有真實 GPS 或要做 App 時再搬，順序：先建結構 → 一次性轉檔並核對筆數 → 逐支程式改讀資料庫並重跑驗證 → 最後停用舊 CSV。合成標籤的驗證流程仍需保留 CSV。
