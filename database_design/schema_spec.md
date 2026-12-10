# 資料表規格（schema_spec）

整理日期：2026-10-29（2026-11-16 更新）
範圍：智慧異常路徑分析平台（長者安全監測原型）的全部資料表，共 18 張。
ID 格式（2026-11-09 定案）：實體與事件表的主鍵、外鍵用 **UUID v7，以 TEXT（36 字元）儲存**；小型代碼表（`type_definitions`、`safety_landmarks`）沿用 INTEGER 流水號。外鍵型別必須與所參照的主鍵一致。2026-11-10 另已調整：`user_id` 改名 `elder_id`、日期與時間改用 `DATE`／`DATETIME`（台北時間）、型態改為一主兩次、通知表併入共用庫。2026-11-11：長者與家屬改為多對多，`family_members` 拆成 `member`（家屬本人）與 `family`（長者與家屬的關係表）。
狀態：**設計定案中，尚未實作。** 現有資料仍在 CSV、JSON、SQLite，本文件描述的是目標結構。

資料來源有兩種，每張表的標題會標明是哪一種：

- **截圖**：`資料表/` 資料夾裡的欄位圖，是目前最準的版本。
- **文件**：交接文件 `project_history_專案歷程總整理.md` §10.2。截圖沒有這幾張表，欄位為暫擬，需要確認。

---

## 0. 閱讀說明

### 型態

| 寫法 | 意思 |
|---|---|
| `INTEGER` | 整數；代碼表流水號、天數、筆數、token 數用它（實體與事件表的 ID 改用 UUID） |
| `TEXT` | 文字 |
| `DATE` | 只有日期，例如 `2026-11-10`（ISO 8601） |
| `DATETIME` | 日期加時間，到秒，例如 `2026-11-10 08:30:00`（ISO 8601），統一台北時間 |
| `TEXT (UUID)` | UUID v7，36 字元文字（含連字號），例如 `018f3c2a-7b1e-7c4d-9a2b-3f5e6d7c8b9a`；實體與事件表的 ID 用它 |
| `TEXT (JSON)` | 存 JSON 字串的文字欄位 |
| `REAL` | 小數 |
| `BOOLEAN` | 是／否（SQLite 實際存 0／1） |

### 鍵

| 標記 | 意思 |
|---|---|
| `PK` | 主鍵 |
| `PK, FK` | 同時是主鍵與外鍵（複合主鍵的一部分，或 1 對 1） |
| `FK → 表.欄位` | 外鍵，資料庫會自動檢查 |
| `FK~ → 表.欄位` | **軟性對應**：只存值，資料庫不檢查，靠程式維持一致。用在資料庫無法或不該檢查的關聯，例如存在文字欄位裡的型態名稱，或對應資料可能尚未產生 |
| `UK` | 唯一鍵 |

### 必填

「必填」欄寫截圖上標示的內容：`必填` 或 `可空`。截圖沒有標示的寫 `—`，建立資料表時再決定。

---

## 1. 資料庫分布

18 張表全部放在**同一個資料庫**，用 `elder_id` 區分長者。通知紀錄不再每位長者一個檔案（原 `notifications_E001` 的做法取消）：寫入只要一道程序，不必先判斷寫進哪個檔案，也可以建立真正的外鍵。

誰能看哪位長者的通知，改由程式與查詢條件控管（依長者與家屬的關聯判斷）。

---

## 2. 表總覽

| # | 表名 | 中文 | 所在庫 | 主鍵 | 外鍵（指向） | 來源 |
|---|---|---|---|---|---|---|
| 1 | `elders` | 長者基本資料 | 共用 | `elder_id` | — | 截圖 |
| 2 | `elder_type_profile` | 長者登記的型態 | 共用 | `elder_id` | `elder_id` → elders | 截圖 |
| 3 | `member` | 家屬 | 共用 | `member_id` | — | 2026-11-11 新增，取代 `family_members` |
| 4 | `family` | 長者與家屬的關係 | 共用 | (`elder_id`, `member_id`) | `elder_id` → elders；`member_id` → member | 2026-11-11 新增 |
| 5 | `type_definitions` | 型態定義 | 共用 | `type_id` | — | 文件 |
| 6 | `new_type_candidates` | 疑似新型態候選 | 共用 | `candidate_id` | `elder_id` → elders | 文件 |
| 7 | `type_review_log` | 型態審查紀錄 | 共用 | `review_id` | `candidate_id` → new_type_candidates；`type_id` → type_definitions | 文件（欄位暫擬） |
| 8 | `gps_points` | 即時 GPS 原始點 | 共用 | `point_id` | `elder_id` → elders | 截圖 |
| 9 | `realtime_alerts` | 即時警示 | 共用 | `alert_id` | `elder_id` → elders；`trigger_point_id` → gps_points | 截圖 |
| 10 | `daily_features` | 每日特徵 | 共用 | (`elder_id`, `date`) | `elder_id` → elders | 截圖 |
| 11 | `daily_results` | 每日判斷結果 | 共用 | (`elder_id`, `date`) | `elder_id` → elders | 截圖 |
| 12 | `daily_summaries` | 每日摘要 | 共用 | (`elder_id`, `date`) | `elder_id` → elders | 文件（欄位暫擬） |
| 13 | `model_registry` | 模型版本 | 共用 | `model_id` | `elder_id` → elders | 截圖 |
| 14 | `reschedule_registrations` | 家屬登記改期 | 共用 | `reschedule_id` | `elder_id` → elders；`member_id` → member | 截圖 |
| 15 | `notifications` | 通知紀錄 | 共用 | `notification_id` | `elder_id` → elders；`member_id` → member；`trigger_point_id` → gps_points；`alert_id` → realtime_alerts；`reschedule_id` → reschedule_registrations | 截圖 |
| 16 | `family_feedback` | 家屬回饋 | 共用 | `feedback_id` | `elder_id` → elders；`member_id` → member；`notification_id` → notifications | 截圖 |
| 17 | `llm_call_log` | LLM 呼叫紀錄 | 共用 | `call_id` | `elder_id` → elders（可空） | 截圖 |
| 18 | `safety_landmarks` | 安全地標 | 共用 | `landmark_id` | — | 文件（欄位暫擬） |

---

## 3. 各表欄位

### 3.1 長者與家屬

#### `elders`　長者基本資料　（共用庫・截圖）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `elder_id` | 長者編號 | TEXT (UUID) | PK | 必填 | UUID v7；畫面用的編號見 `display_code` |
| `display_code` | 顯示編號 | TEXT | UK | 必填 | 例如 E001。簡報、報告、除錯用，不當主鍵或外鍵 |
| `display_name` | 稱呼 | TEXT | | 可空 | 例如「王阿嬤」，通知文字用 |
| `age` | 年齡 | INTEGER | | 必填 | |
| `age_bracket` | 年齡區間 | TEXT | | 必填 | 例如 `65-74歲` |
| `gender` | 性別 | TEXT | | 必填 | |
| `home_lat` | 住家緯度 | REAL | | 必填 | 即時判斷算離家距離用 |
| `home_lng` | 住家經度 | REAL | | 必填 | 同上 |
| `known_places` | 熟悉地點 | TEXT (JSON) | | 可空 | 格式見下 |
| `registered_at` | 註冊時間 | DATETIME | | 必填 | 用來算累積了幾天資料 |
| `status` | 狀態 | TEXT | | 必填 | `使用中`、`停用` |

`known_places` 的格式（文件）：`[{"name": "...", "lat": ..., "lng": ..., "source": "..."}]`，`source` 為「入住訪談」「家屬登記」「累積資料統計」三者之一。熟悉地點不另建表，日後需依到訪次數自動更新時再拆。

不放在這張表的欄位：`persona_type`（合成標籤）、`analysis_path`（可由正常資料天數算出）、家屬對應（放在 `family`）。

#### `elder_type_profile`　長者登記的型態　（共用庫・截圖；2026-11-10 型態改為一主兩次，現共 14 欄）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `elder_id` | 長者編號 | TEXT (UUID) | PK, FK → elders.elder_id | 必填 | 截圖只標主鍵；外鍵出自 ERD 設計，與 `elders` 是 1 對 1 |
| `primary_type` | 主要型態 | TEXT | | 必填 | 型態名稱，例如 `市場採買型` |
| `primary_weight` | 主要型態權重 | REAL | | 必填 | |
| `secondary_type_1` | 次要型態一 | TEXT | | 可空 | |
| `secondary_weight_1` | 次要型態一權重 | REAL | | 可空 | 次要型態為空時，權重也為空 |
| `secondary_type_2` | 次要型態二 | TEXT | | 可空 | |
| `secondary_weight_2` | 次要型態二權重 | REAL | | 可空 | 同上 |
| `is_new_type_candidate` | 是否疑似新型態 | BOOLEAN | | 必填 | |
| `personal_cold_start_profile` | 個人冷啟動估計 | TEXT (JSON) | | 可空 | LLM 估的 5 個特徵，僅供參考，不取代族群範圍 |
| `new_type_observation` | 新型態觀察描述 | TEXT | | 可空 | |
| `interview_text` | 入住訪談原文 | TEXT | | 可空 | 涉及隱私，需先確認隱私政策 |
| `llm_model` | 分類所用模型 | TEXT | | 必填 | 真實 LLM 填模型名稱；退回 mock 填 `mock` |
| `created_at` | 首次登記時間 | DATETIME | | 必填 | 只在第一次登記時寫入，之後覆蓋不改 |
| `updated_at` | 最後更新時間 | DATETIME | | 必填 | 每次寫入都更新 |

型態欄位的規則：存型態名稱文字，對應 `type_definitions.type_name`，但無外鍵，寫入前由程式確認名稱存在（軟性對應）。權重加總為 1，且主要 ≥ 次要一 ≥ 次要二；次要型態為空時，對應權重也為空。例如 E003：主要 `市場採買型` 0.6、次要一 `規律散步型` 0.3、次要二 `居家少外出型` 0.1。

#### `member`　家屬　（共用庫・2026-11-11 新增）

`member` 是家屬個人，**一個人一列**。只放「這個人自己」的資料。他照顧哪些長者，放在 `family`。同一位家屬照顧多位長者時，姓名與聯絡方式只存一份。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `member_id` | 家屬編號 | TEXT (UUID) | PK | 必填 | UUID v7 |
| `name` | 家屬姓名 | TEXT | | 必填 | 通知與登記紀錄上顯示 |
| `phone` | 聯絡電話 | TEXT | | 可空 | 高風險通知的備用聯絡方式 |
| `email` | 電子郵件 | TEXT | | 可空 | 新增。通知方式含 Email 時使用 |
| `notify_channel` | 通知方式 | TEXT | | 必填 | 例如 `App 推播`、`簡訊`、`Email`；屬於「人」，不分長者 |
| `created_at` | 建立時間 | DATETIME | | 必填 | 家屬加入的時間 |
| `status` | 狀態 | TEXT | | 必填 | `使用中`、`停用`；沿用原 `family_members` 的欄位，限制欄尚未確認 |

#### `family`　長者與家屬的關係　（共用庫・2026-11-11 新增）

`family` 是長者與家屬的關係表，一組「長者＋家屬」一列，不是整個家庭一列。長者與家屬是多對多：一位長者有多位家屬，一位家屬也可以照顧多位長者。一組「長者＋家屬」一列，放只屬於這段關係的設定，所以每位家屬可以對每位長者有不同的關係與通知偏好。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `elder_id` | 長者編號 | TEXT (UUID) | PK, FK → elders.elder_id | 必填 | 複合主鍵之一 |
| `member_id` | 家屬編號 | TEXT (UUID) | PK, FK → member.member_id | 必填 | 複合主鍵之一 |
| `relationship` | 與長者的關係 | TEXT | | 必填 | 例如 `子女`、`配偶`、`看護`；同一人對不同長者可不同 |
| `is_primary` | 是否為主要聯絡人 | BOOLEAN | | 必填 | 1 代表通知優先發給他；每位長者建議只有一位為 1 |
| `notify_level` | 通知偏好 | TEXT | | 必填 | 例如 `全部`、`只收高風險`，對應通知分級；逐人逐長者設定 |
| `created_at` | 建立時間 | DATETIME | | 必填 | 這段關係建立的時間 |

找某位長者的收件人：用 `elder_id` 查 `family`，再 join `member` 取聯絡方式，只需一次 join。

### 3.2 型態參考（截圖沒有這三張，欄位依交接文件）

#### `type_definitions`　型態定義　（共用庫・文件）

採用中的型態與 5 個特徵的族群範圍。目前範圍寫死在 `population_profiles.py`，不會隨時間更新；日後以 `version`、`valid_from`、`valid_to` 管理，新範圍由人工審核才生效。主要給程式規則做冷啟動範圍比對，LLM 只用型態名稱與審查參考。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `type_id` | 型態編號 | INTEGER | PK | 代碼表，沿用整數流水號 |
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
| `valid_from`、`valid_to` | 生效日、失效日 | DATE | | |
| `created_at`、`updated_at` | 建立、更新時間 | DATETIME | | |

5 個型態：規律散步型、居家少外出型、市場採買型、經常就醫型、社區活動型。

#### `new_type_candidates`　疑似新型態候選　（共用庫・文件）

待審名單。同一候選累積 ≥3 位長者才由 LLM 歸群，再由人決定是否採用。同一位長者多次標記各留一筆。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `candidate_id` | 候選編號 | TEXT (UUID) | PK | 新增 |
| `elder_id` | 長者編號 | TEXT (UUID) | FK → elders.elder_id | |
| `date` | 標記日期 | DATE | | |
| `primary_type` | 主要型態 | TEXT | | 同 `elder_type_profile`；候選名稱不強制比對 `type_definitions` |
| `primary_weight` | 主要型態權重 | REAL | | |
| `secondary_type_1` | 次要型態一 | TEXT | | 可空 |
| `secondary_weight_1` | 次要型態一權重 | REAL | | 可空 |
| `secondary_type_2` | 次要型態二 | TEXT | | 可空 |
| `secondary_weight_2` | 次要型態二權重 | REAL | | 可空 |
| `candidate_type_name` | 候選名稱 | TEXT | | 格式「OO型（待審）」，讓不同長者的疑似新型態能對上同一個名稱 |
| `new_type_observation` | 觀察描述 | TEXT | | |
| `is_mock` | 是否 mock 產生 | BOOLEAN | | 新增 |
| `review_status` | 審查狀態 | TEXT | | `未審`、`已歸群`、`已採用`、`已否決`；新增 |

#### `type_review_log`　型態審查紀錄　（共用庫・文件，欄位暫擬）

文件只說「誰在何時採用或否決某候選」，外鍵為 `candidate_id`、`type_id`。以下欄位是暫擬。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `review_id` | 審查編號 | TEXT (UUID) | PK | |
| `candidate_id` | 對應候選 | TEXT (UUID) | FK → new_type_candidates.candidate_id | |
| `type_id` | 採用後的型態 | INTEGER | FK → type_definitions.type_id | 否決時為空 |
| `decision` | 決定 | TEXT | | `採用`、`否決` |
| `reviewed_by` | 審查人 | TEXT | | |
| `reviewed_at` | 審查時間 | DATETIME | | |
| `note` | 備註 | TEXT | | |

### 3.3 即時通道

#### `gps_points`　即時 GPS 原始點　（共用庫・截圖）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `point_id` | 定位點編號 | TEXT (UUID) | PK | 必填 | |
| `elder_id` | 長者編號 | TEXT (UUID) | FK → elders.elder_id | 必填 | |
| `recorded_at` | 定位時間 | DATETIME | | 必填 | 日期加時間，到秒 |
| `lat` | 緯度 | REAL | | 必填 | |
| `lng` | 經度 | REAL | | 必填 | |
| `accuracy_m` | 定位誤差 | REAL | | 可空 | 單位：公尺 |
| `source` | 來源 | TEXT | | 必填 | `手機` 或 `模擬` |

**保留規則（2026-11-16 決定）**：原始點要存；夜間批次算完每日特徵後，超過保留天數的點就刪除。保留 60 天（2026-11-16 決定）。刪除時，`realtime_alerts.trigger_point_id` 與 `notifications.trigger_point_id` 會被設為空（外鍵用 `ON DELETE SET NULL`）；通知另存了 `triggered_at`，所以不受影響。

#### `realtime_alerts`　即時警示　（共用庫・截圖）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `alert_id` | 警示編號 | TEXT (UUID) | PK | 必填 | |
| `elder_id` | 長者編號 | TEXT (UUID) | FK → elders.elder_id | 必填 | |
| `trigger_point_id` | 觸發定位點 | TEXT (UUID) | FK → gps_points.point_id | 可空 | |
| `date` | 警示日期 | DATE | | 必填 | 批次判斷用它對應當天 |
| `alert_time` | 警示時間 | DATETIME | | 必填 | |
| `tier` | 警示等級 | TEXT | | 必填 | `觀察中` 或 `推播警示` |
| `distance_from_home_km` | 離家距離 | REAL | | 必填 | 單位：公里 |
| `reason` | 觸發原因 | TEXT | | 必填 | 例如「距離特別遠快速通道」 |
| `registration_check` | 登記確認結果 | TEXT | | 可空 | 2026-11-16 新增。只有「推播警示」會進登記確認，「觀察中」為空。值：`無登記`、`一致已抑制`、`不一致仍通知`、`快速通道略過` |

允許同一天多筆警示，所以主鍵是 UUID（不用 `elder_id`＋`date`）；現有程式以 (`elder_id`, `date`) 為鍵、只留最後一筆，改實作時要同步改 `common.py`。

### 3.4 批次判斷

#### `daily_features`　每日特徵　（共用庫・截圖）

一人一天一筆。現況即 `elderly_routes.csv`。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `elder_id` | 長者編號 | TEXT (UUID) | PK, FK → elders.elder_id | 必填 | 主鍵之一 |
| `date` | 日期 | DATE | PK | 必填 | 主鍵之一 |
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
| `elder_id` | 長者編號 | TEXT (UUID) | PK, FK → elders.elder_id | 主鍵之一 |
| `date` | 日期 | DATE | PK | 主鍵之一 |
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
| `elder_id` | 長者編號 | TEXT (UUID) | PK, FK → elders.elder_id | |
| `date` | 日期 | DATE | PK | 與 `daily_results` 1 對 1 |
| `summary_text` | 摘要文字 | TEXT | | |
| `llm_model` | 使用的模型 | TEXT | | |
| `generated_at` | 產生時間 | DATETIME | | |

#### `model_registry`　模型版本　（共用庫・截圖）

記錄每位長者個人 GMM 的每次訓練。這是個人 GMM 的版本，不是 LLM 模型。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `model_id` | 模型編號 | TEXT (UUID) | PK | 必填 | UUID v7；每次訓練一筆，不覆蓋舊的 |
| `elder_id` | 長者編號 | TEXT (UUID) | FK → elders.elder_id | 必填 | 這是哪位長者的個人模型 |
| `trained_at` | 訓練時間 | DATETIME | | 必填 | |
| `train_days` | 訓練用資料天數 | INTEGER | | 必填 | 用了幾天正常資料，冷啟動轉個人時用來確認 |
| `threshold` | 異常判斷門檻 | REAL | | 必填 | 目前以正常資料第 5 百分位數校準 |
| `n_components` | GMM 群數 | INTEGER | | 可空 | 模型結構參數 |
| `file_path` | 模型檔路徑 | TEXT | | 必填 | 對應 `.pkl` 位置，檔名要包含版本，避免覆蓋 |
| `is_active` | 是否為目前使用中 | BOOLEAN | | 必填 | 每位長者同時只有一版為 1 |
| `validation_accuracy` | 驗證正確率 | REAL | | 可空 | 訓練時切出的未見過資料的正確率，不是回測的樂觀數字 |

### 3.5 登記、通知與回饋

#### `reschedule_registrations`　家屬登記改期　（共用庫・截圖）

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `reschedule_id` | 改期登記編號 | TEXT (UUID) | PK | 必填 | 新增。同一天登記兩次時才不會互相覆蓋 |
| `elder_id` | 長者編號 | TEXT (UUID) | FK → elders.elder_id | 必填 | 現有 |
| `date` | 改期日期 | DATE | | 必填 | 現有。哪一天的行程有變動 |
| `note` | 登記說明 | TEXT | | 必填 | 現有。家屬用自己的話寫的原因 |
| `expected_place` | 預期地點 | TEXT | | 可空 | 現有。地點關鍵字，例如「診所」；程式用文字包含比對 |
| `expected_time_window` | 預期出門時段 | TEXT | | 可空 | 現有。24 小時制區間，例如 `12-18`；只比對出門時間 |
| `member_id` | 登記的家屬 | TEXT (UUID) | FK → member.member_id | 必填 | 新增。多位家屬時，要知道是誰登記的；須是這位長者在 `family` 的家屬，由程式確認 |
| `registered_at` | 登記時間 | DATETIME | | 必填 | 新增。家屬是什麼時候登記的 |
| `consistency_result` | 一致性比對結果 | TEXT | | 可空 | 新增。登記內容跟當天實際行為比對的結果，例如「一致」「兜不起來」「無結構化欄位無法比對」 |

兩個結構化欄位（`expected_place`、`expected_time_window`）都空時，只算文字備註，不做一致性比對。通知的處理結果由 `notifications` 承擔，不放這張表。

#### `notifications`　通知紀錄　（共用庫・截圖，共 16 欄；2026-11-10 起併入共用庫）

所有長者的通知放在同一張表，用 `elder_id` 區分；一位收件家屬一列。被抑制的通知也留一筆（`status` = `已抑制`，`message` 與 `sent_at` 留空），晚上批次靠查這張表知道「今天通知過沒有」。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `notification_id` | 通知編號 | TEXT (UUID) | PK | 必填 | UUID v7；全域唯一，不再每個檔案從 1 開始 |
| `elder_id` | 長者編號 | TEXT (UUID) | FK → elders.elder_id | 必填 | |
| `member_id` | 收件家屬 | TEXT (UUID) | FK → member.member_id | 必填 | 發給哪位家屬，多位家屬就多筆；收件人由 `family` 查出 |
| `date` | 所屬日期 | DATE | FK~ → daily_results (`elder_id`, `date`) | 必填 | 軟性：即時通知發出時，當天批次結果還沒產生，所以只存值、不設外鍵檢查 |
| `source` | 來源 | TEXT | | 必填 | `即時` 或 `批次` |
| `trigger_point_id` | 觸發定位點 | TEXT (UUID) | FK → gps_points.point_id | 可空 | 即時通知才有 |
| `triggered_at` | 觸發時間 | DATETIME | | 可空 | 即時通知才有；直接存一份，不依賴 GPS 點是否保留 |
| `alert_id` | 對應即時警示 | TEXT (UUID) | FK → realtime_alerts.alert_id | 可空 | 即時通知才有 |
| `reschedule_id` | 對應改期登記 | TEXT (UUID) | FK → reschedule_registrations.reschedule_id | 可空 | 被抑制或降級是因為哪筆登記時填 |
| `risk_level` | 風險等級 | TEXT | | 必填 | `高風險`、`中風險`、`低風險`、`正常` |
| `status` | 處理狀態 | TEXT | | 必填 | `已發送`、`已抑制`、`發送失敗` |
| `message` | 通知文字 | TEXT | | 可空 | 實際發給家屬的內容；被抑制時留空 |
| `created_at` | 產生時間 | DATETIME | | 必填 | 系統決定通知的時間 |
| `sent_at` | 發送時間 | DATETIME | | 可空 | 實際送出的時間；被抑制時留空 |
| `read_at` | 家屬已讀時間 | DATETIME | | 可空 | 還沒讀就是空 |
| `correction_of` | 更正的原通知 | TEXT (UUID) | FK → notifications.notification_id | 可空 | 2026-11-16 新增。只有補發更正的通知才填，指向被更正的原通知；其他通知為空 |

批次通知的觸發欄位（`trigger_point_id`、`triggered_at`、`alert_id`）為空。

**登記一致時的抑制範圍（2026-11-16 決定）**：只對登記的那位家屬（`reschedule_registrations.member_id`）抑制，他那一列 `status` = `已抑制`；同一位長者的其他家屬照常發送，訊息加註「○○已登記改期」。已推播後才登記且一致的，補發更正寫成新的一列，`correction_of` 指向原通知；原通知不修改、不刪除。

#### `family_feedback`　家屬回饋　（共用庫・截圖，上線後才需要）

事後評價，用來累積真實標籤、日後校正門檻和規則。和改期登記不同：改期是事前告知、影響當天判斷；回饋是事後評價、不影響當天。

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `feedback_id` | 回饋編號 | TEXT (UUID) | PK | 必填 | UUID v7 |
| `elder_id` | 長者編號 | TEXT (UUID) | FK → elders.elder_id | 必填 | 針對哪位長者的通知 |
| `notification_id` | 對應通知 | TEXT (UUID) | FK → notifications.notification_id | 可空 | 判定「準確」「誤報」時填；「漏報」沒有對應通知，為空。通知與回饋同在一個資料庫，可用一般外鍵 |
| `date` | 所屬日期 | DATE | | 必填 | 2026-11-16 新增。這則回饋針對哪一天；漏報時靠它定位（對 `daily_results` 是軟性對應） |
| `member_id` | 回饋的家屬 | TEXT (UUID) | FK → member.member_id | 必填 | 誰回饋的；兩張表同在共用庫，可用一般外鍵 |
| `verdict` | 判定 | TEXT | | 必填 | `準確`、`誤報`、`漏報` |
| `reason_category` | 原因類別 | TEXT | | 可空 | 誤報或漏報的原因 |
| `comment` | 備註 | TEXT | | 可空 | 自由文字 |
| `created_at` | 回饋時間 | DATETIME | | 必填 | |

### 3.6 系統

#### `llm_call_log`　LLM 呼叫紀錄　（共用庫・截圖，上線後才需要）

用來控管成本與評估品質。**不存完整提示詞與回應（隱私），永不存金鑰。**

| 欄位 | 中文名稱 | 型態 | 鍵 | 必填 | 說明 |
|---|---|---|---|---|---|
| `call_id` | 呼叫編號 | TEXT (UUID) | PK | 必填 | UUID v7 |
| `called_at` | 呼叫時間 | DATETIME | | 必填 | |
| `feature` | 功能 | TEXT | | 必填 | `入住訪談`、`每日摘要`、`候選名單分析`、`新型態建議` |
| `elder_id` | 長者編號 | TEXT (UUID) | FK → elders.elder_id | 可空 | 型態審查那沒有單一長者，所以可空 |
| `model` | 模型 | TEXT | | 必填 | 例如 `gpt-4o-mini`；用 mock 時記 `mock` |
| `is_mock` | 是否為 mock | BOOLEAN | | 必填 | 區分真實 LLM 和退回的備援 |
| `input_tokens` | 輸入 token 數 | INTEGER | | 可空 | 算成本用 |
| `output_tokens` | 輸出 token 數 | INTEGER | | 可空 | 算成本用 |
| `status` | 結果狀態 | TEXT | | 必填 | `成功`、`格式錯誤`、`呼叫失敗` |
| `rule_violation` | 違反的規則 | TEXT | | 可空 | 例如 `type_priority 為空`，對應程式 `_warn_if_result_violates_rules` 的警告 |

#### `safety_landmarks`　安全地標　（共用庫・文件，欄位暫擬）

全體共用的警察、醫院、日照中心、老人福利機構座標。目前是 JSON，可維持，這裡只是列入表清單。

| 欄位 | 中文名稱 | 型態 | 鍵 | 說明 |
|---|---|---|---|---|
| `landmark_id` | 地標編號 | INTEGER | PK | 參考資料，沿用整數流水號 |
| `name` | 名稱 | TEXT | | |
| `category` | 類別 | TEXT | | 警察、醫院、日照中心、老人福利機構 |
| `lat` | 緯度 | REAL | | |
| `lng` | 經度 | REAL | | |

---

## 4. 關聯一覽

「子表」是帶外鍵的那一邊，「父表」是被指向的那一邊。

### 4.1 以 `elder_id` 指向 `elders` 的關聯

全部是「一位長者對多筆」，`elder_type_profile` 例外是 1 對 1。

| 子表 | 欄位 | 種類 | 基數 | 備註 |
|---|---|---|---|---|
| `elder_type_profile` | `elder_id` | 硬 | 1 對 1 | 同時是主鍵 |
| `family` | `elder_id` | 硬 | 1 對多 | 與 `member_id` 組成主鍵 |
| `new_type_candidates` | `elder_id` | 硬 | 1 對多 | |
| `gps_points` | `elder_id` | 硬 | 1 對多 | |
| `realtime_alerts` | `elder_id` | 硬 | 1 對多 | |
| `daily_features` | `elder_id` | 硬 | 1 對多 | 與 `date` 組成主鍵 |
| `daily_results` | `elder_id` | 硬 | 1 對多 | 與 `date` 組成主鍵 |
| `daily_summaries` | `elder_id` | 硬 | 1 對多 | 與 `date` 組成主鍵 |
| `model_registry` | `elder_id` | 硬 | 1 對多 | 每位長者同時只有一版 `is_active` = 1 |
| `reschedule_registrations` | `elder_id` | 硬 | 1 對多 | |
| `family_feedback` | `elder_id` | 硬 | 1 對多 | |
| `llm_call_log` | `elder_id` | 硬 | 1 對多 | 可空 |
| `notifications` | `elder_id` | 硬 | 1 對多 | |

### 4.2 其他關聯

| 子表.欄位 | 父表.欄位 | 種類 | 基數 | 備註 |
|---|---|---|---|---|
| `realtime_alerts.trigger_point_id` | `gps_points.point_id` | 硬 | 多對 1 | 可空；原始點刪除時設為空 |
| `family.member_id` | `member.member_id` | 硬 | 多對 1 | 與 `elder_id` 組成主鍵；長者與家屬的多對多靠它成立 |
| `reschedule_registrations.member_id` | `member.member_id` | 硬 | 多對 1 | 程式確認該家屬與該長者在 `family` 有關聯 |
| `family_feedback.member_id` | `member.member_id` | 硬 | 多對 1 | |
| `type_review_log.candidate_id` | `new_type_candidates.candidate_id` | 硬 | 多對 1 | |
| `type_review_log.type_id` | `type_definitions.type_id` | 硬 | 多對 1 | |
| `daily_summaries` (`elder_id`, `date`) | `daily_results` (`elder_id`, `date`) | 硬 | 1 對 1 | |
| `daily_results` (`elder_id`, `date`) | `daily_features` (`elder_id`, `date`) | 硬 | 1 對 1 | 判斷結果由當天特徵算出 |
| `elder_type_profile.primary_type`、`secondary_type_1`、`secondary_type_2` | `type_definitions.type_name` | **軟** | 多對 1 | 存名稱文字，無外鍵，寫入前由程式確認 |
| `notifications.member_id` | `member.member_id` | 硬 | 多對 1 | |
| `notifications.trigger_point_id` | `gps_points.point_id` | 硬 | 多對 1 | 可空；原始點刪除時設為空 |
| `notifications.alert_id` | `realtime_alerts.alert_id` | 硬 | 多對 1 | 可空 |
| `notifications.reschedule_id` | `reschedule_registrations.reschedule_id` | 硬 | 多對 1 | 可空 |
| `notifications.correction_of` | `notifications.notification_id` | 硬 | 多對 1 | 可空；自己指向自己，補發更正指向原通知 |
| `notifications` (`elder_id`, `date`) | `daily_results` (`elder_id`, `date`) | **軟** | 多對 1 | 即時通知先於批次結果產生，所以不設外鍵 |
| `family_feedback.notification_id` | `notifications.notification_id` | 硬 | 多對 1 | 可空（漏報沒有通知） |

---

## 5. 跨表設計規則

1. **主鍵策略**：每日特徵、每日結果、每日摘要用 (`elder_id`, `date`) 複合主鍵；其餘實體與事件表用單一 UUID v7；`type_definitions`、`safety_landmarks` 兩張小型代碼表沿用 INTEGER 流水號。
2. **ID 規則**：UUID v7 於建立資料時才產生，並存成 TEXT（36 字元）；外鍵型別須與父表主鍵一致（`type_review_log.type_id` 仍是 INTEGER）。業務判斷一律用 `DATETIME`／時間欄位，不讀 ID 內的時間，也不以 ID 排序代替時間排序。模擬資料產生一次、寫入資料庫後固定使用，重跑前須確認是否覆蓋。換 PostgreSQL 時可轉原生 `UUID`。
3. **日期與時間**：只有日期的欄位用 `DATE`，有時間點的用 `DATETIME`（到秒），都以 ISO 8601 寫入，統一台北時間（UTC+8），不另存時區。複合主鍵的 `date` 只含日期。SQLite 底層以文字儲存，換 PostgreSQL 時可轉原生型別。
4. **軟性對應要靠程式維持一致**：型態名稱欄位（對 `type_definitions.type_name`）與通知對 `daily_results` 的 (`elder_id`, `date`) 只存值、不檢查，寫入前由程式確認。其餘關聯用一般外鍵（開啟 `PRAGMA foreign_keys=ON`）。
5. **合成資料專用欄位不進資料庫**：`persona_type`、`scenario`、`expected_label`、`prediction_correct` 只在驗證流程的 CSV 裡，不放進正式表。
6. **LLM 相關**：`llm_call_log` 不存完整提示詞與回應；任何表都不存金鑰。

---

## 6. 建議新增與待確認

### 6.1 本次程式改動衍生的欄位（尚未進截圖）

這些是 2026-10-27 起改即時判斷流程時產生的需求，**欄位名稱是暫擬的**，要不要存、存在哪裡，由你決定。

| 表 | 欄位 | 型態 | 說明 |
|---|---|---|---|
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
2. ~~GPS 原始點存不存、保留多久~~：2026-11-16 決定存，保留 60 天後刪除。
3. 警示與改期登記是否允許同一天多筆（本文件已按多筆設計，主鍵用 UUID）。
4. ~~`type_priority` 改成關聯表~~：2026-11-10 已改為主要＋兩個次要欄位（含權重），此項結案。
5. `family_feedback`、`llm_call_log`、`model_registry` 現階段是否先不建，等有真實使用者再做。
6. `daily_results.notification_text` 是否拿掉。
7. 截圖有被截斷的欄位（`member.status` 的限制欄、`daily_features` 與 `daily_results` 的尾端）需要完整圖確認。
8. 型態審查紀錄、每日摘要、安全地標三張表的欄位為暫擬，需要確認。
9. ~~長者與家屬多對多~~：2026-11-11 已改為 `member`＋`family`（逐人設定）。2026-11-16 確認：通知方式放 `member`、通知等級放 `family`。
10. ~~登記一致時的抑制範圍~~：2026-11-16 決定，只對登記者抑制，其他家屬照常收到並加註。

### 6.4 搬遷建議

原型階段（5 位合成長者）資料四散在 CSV、JSON、SQLite、寫死在程式的座標與範圍，沒有造成錯誤，**不急著動程式**。有真實 GPS 或要做 App 時再搬，順序：先建結構 → 一次性轉檔並核對筆數 → 逐支程式改讀資料庫並重跑驗證 → 最後停用舊 CSV。合成標籤的驗證流程仍需保留 CSV。
