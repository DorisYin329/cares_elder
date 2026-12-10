-- 長者基本資料
CREATE TABLE elders (
    elder_id TEXT PRIMARY KEY NOT NULL,  -- 長者編號
    display_code TEXT NOT NULL UNIQUE,  -- 顯示編號
    display_name TEXT,  -- 稱呼
    age INTEGER NOT NULL CHECK (age IS NULL OR age >= 0),  -- 年齡
    age_bracket TEXT NOT NULL,  -- 年齡區間
    gender TEXT NOT NULL,  -- 性別
    home_lat REAL NOT NULL CHECK (home_lat IS NULL OR home_lat BETWEEN -90 AND 90),  -- 住家緯度
    home_lng REAL NOT NULL CHECK (home_lng IS NULL OR home_lng BETWEEN -180 AND 180),  -- 住家經度
    known_places TEXT CHECK (known_places IS NULL OR json_valid(known_places)),  -- 熟悉地點
    registered_at DATETIME NOT NULL,  -- 註冊時間
    status TEXT NOT NULL DEFAULT '使用中' CHECK (status IN ('使用中', '停用'))  -- 狀態
);

-- 長者登記的型態
CREATE TABLE elder_type_profile (
    elder_id TEXT PRIMARY KEY NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    primary_type TEXT NOT NULL,  -- 主要型態
    primary_weight REAL NOT NULL CHECK (primary_weight IS NULL OR primary_weight BETWEEN 0 AND 1),  -- 主要型態權重
    secondary_type_1 TEXT,  -- 次要型態一
    secondary_weight_1 REAL CHECK (secondary_weight_1 IS NULL OR secondary_weight_1 BETWEEN 0 AND 1),  -- 次要型態一權重
    secondary_type_2 TEXT,  -- 次要型態二
    secondary_weight_2 REAL CHECK (secondary_weight_2 IS NULL OR secondary_weight_2 BETWEEN 0 AND 1),  -- 次要型態二權重
    is_new_type_candidate BOOLEAN NOT NULL DEFAULT 0 CHECK (is_new_type_candidate IN (0, 1)),  -- 是否疑似新型態
    personal_cold_start_profile TEXT CHECK (personal_cold_start_profile IS NULL OR json_valid(personal_cold_start_profile)),  -- 個人冷啟動估計
    new_type_observation TEXT,  -- 新型態觀察描述
    interview_text TEXT,  -- 入住訪談原文
    llm_model TEXT NOT NULL,  -- 分類所用模型
    created_at DATETIME NOT NULL,  -- 首次登記時間
    updated_at DATETIME NOT NULL,  -- 最後更新時間
    CHECK ((secondary_type_1 IS NULL) = (secondary_weight_1 IS NULL)),
    CHECK ((secondary_type_2 IS NULL) = (secondary_weight_2 IS NULL)),
    CHECK (secondary_type_2 IS NULL OR secondary_type_1 IS NOT NULL),
    CHECK (secondary_weight_1 IS NULL OR primary_weight >= secondary_weight_1),
    CHECK (secondary_weight_2 IS NULL OR secondary_weight_1 >= secondary_weight_2),
    CHECK (abs(primary_weight + COALESCE(secondary_weight_1, 0) + COALESCE(secondary_weight_2, 0) - 1.0) < 0.001)
);

-- 家屬
CREATE TABLE member (
    member_id TEXT PRIMARY KEY NOT NULL,  -- 家屬編號
    name TEXT NOT NULL,  -- 家屬姓名
    phone TEXT,  -- 聯絡電話
    email TEXT,  -- 電子郵件
    notify_channel TEXT NOT NULL DEFAULT 'App 推播' CHECK (notify_channel IN ('App 推播', '簡訊', 'Email')),  -- 通知方式
    created_at DATETIME NOT NULL,  -- 建立時間
    status TEXT NOT NULL DEFAULT '使用中' CHECK (status IN ('使用中', '停用')),  -- 狀態
    password_hash TEXT,  -- 密碼雜湊（scrypt；migrations/001_accounts.sql 新增）
    email_verified INTEGER NOT NULL DEFAULT 0,  -- Email 驗證狀態（migrations/001 新增，目前無寄信服務）
    last_login_at DATETIME,  -- 最後登入時間（migrations/001 新增）
    updated_at DATETIME  -- 更新時間（migrations/001 新增）
);
CREATE UNIQUE INDEX ux_member_email ON member (lower(email)) WHERE email IS NOT NULL;  -- migrations/001 新增

-- 登入狀態（可伺服器端撤銷；migrations/001_accounts.sql 新增）
CREATE TABLE auth_session (
    session_id TEXT PRIMARY KEY NOT NULL,  -- token 的 SHA-256
    member_id TEXT NOT NULL REFERENCES member (member_id),
    csrf_token TEXT NOT NULL,
    created_at DATETIME NOT NULL, expires_at DATETIME NOT NULL, last_seen_at DATETIME NOT NULL, revoked_at DATETIME
);
CREATE INDEX auth_session_by_member ON auth_session (member_id);
CREATE INDEX auth_session_by_expiry ON auth_session (expires_at);

-- 邀請碼（綁定既有長者；migrations/001_accounts.sql 新增）
CREATE TABLE elder_invite (
    invite_id TEXT PRIMARY KEY NOT NULL,
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),
    created_by TEXT NOT NULL REFERENCES member (member_id),  -- 須為該長者的主要聯絡人
    code_hash TEXT NOT NULL UNIQUE,  -- 邀請碼雜湊，明碼不存
    relationship_hint TEXT,
    max_uses INTEGER NOT NULL DEFAULT 1 CHECK (max_uses >= 1),
    used_count INTEGER NOT NULL DEFAULT 0 CHECK (used_count >= 0),
    expires_at DATETIME NOT NULL, revoked_at DATETIME, created_at DATETIME NOT NULL
);
CREATE INDEX elder_invite_by_elder ON elder_invite (elder_id);

-- 長者與家屬的關係
CREATE TABLE family (
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    member_id TEXT NOT NULL REFERENCES member (member_id),  -- 家屬編號
    relationship TEXT NOT NULL,  -- 與長者的關係
    is_primary BOOLEAN NOT NULL DEFAULT 0 CHECK (is_primary IN (0, 1)),  -- 是否為主要聯絡人
    notify_level TEXT NOT NULL DEFAULT '全部' CHECK (notify_level IN ('全部', '只收高風險')),  -- 通知偏好
    created_at DATETIME NOT NULL,  -- 建立時間
    PRIMARY KEY (elder_id, member_id)
);

-- 型態定義
CREATE TABLE type_definitions (
    type_id INTEGER PRIMARY KEY NOT NULL,  -- 型態編號
    type_name TEXT NOT NULL UNIQUE,  -- 型態名稱
    status TEXT NOT NULL CHECK (status IN ('採用', '待審', '停用')),  -- 狀態
    description TEXT,  -- 說明
    departure_min REAL,  -- 出門時間範圍
    departure_max REAL,  -- 出門時間範圍
    distance_min REAL,  -- 距離範圍
    distance_max REAL,  -- 距離範圍
    max_stay_min REAL,  -- 最長停留範圍
    max_stay_max REAL,  -- 最長停留範圍
    deviation_min REAL,  -- 路線偏移範圍
    deviation_max REAL,  -- 路線偏移範圍
    outdoor_min REAL,  -- 在外時間範圍
    outdoor_max REAL,  -- 在外時間範圍
    source TEXT,  -- 來源
    version INTEGER NOT NULL DEFAULT 1,  -- 版本
    valid_from DATE NOT NULL,  -- 生效日、失效日
    valid_to DATE,  -- 生效日、失效日
    created_at DATETIME NOT NULL,  -- 建立、更新時間
    updated_at DATETIME NOT NULL,  -- 建立、更新時間
    CHECK (departure_min IS NULL OR departure_max IS NULL OR departure_min <= departure_max),
    CHECK (distance_min IS NULL OR distance_max IS NULL OR distance_min <= distance_max),
    CHECK (max_stay_min IS NULL OR max_stay_max IS NULL OR max_stay_min <= max_stay_max),
    CHECK (deviation_min IS NULL OR deviation_max IS NULL OR deviation_min <= deviation_max),
    CHECK (outdoor_min IS NULL OR outdoor_max IS NULL OR outdoor_min <= outdoor_max)
);

-- 疑似新型態候選
CREATE TABLE new_type_candidates (
    candidate_id TEXT PRIMARY KEY NOT NULL,  -- 候選編號
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    date DATE NOT NULL,  -- 標記日期
    primary_type TEXT NOT NULL,  -- 主要型態
    primary_weight REAL NOT NULL CHECK (primary_weight IS NULL OR primary_weight BETWEEN 0 AND 1),  -- 主要型態權重
    secondary_type_1 TEXT,  -- 次要型態一
    secondary_weight_1 REAL CHECK (secondary_weight_1 IS NULL OR secondary_weight_1 BETWEEN 0 AND 1),  -- 次要型態一權重
    secondary_type_2 TEXT,  -- 次要型態二
    secondary_weight_2 REAL CHECK (secondary_weight_2 IS NULL OR secondary_weight_2 BETWEEN 0 AND 1),  -- 次要型態二權重
    candidate_type_name TEXT NOT NULL,  -- 候選名稱
    new_type_observation TEXT,  -- 觀察描述
    is_mock BOOLEAN NOT NULL DEFAULT 0 CHECK (is_mock IN (0, 1)),  -- 是否 mock 產生
    review_status TEXT NOT NULL DEFAULT '未審' CHECK (review_status IN ('未審', '已歸群', '已採用', '已否決')),  -- 審查狀態
    CHECK ((secondary_type_1 IS NULL) = (secondary_weight_1 IS NULL)),
    CHECK ((secondary_type_2 IS NULL) = (secondary_weight_2 IS NULL)),
    CHECK (secondary_type_2 IS NULL OR secondary_type_1 IS NOT NULL),
    CHECK (secondary_weight_1 IS NULL OR primary_weight >= secondary_weight_1),
    CHECK (secondary_weight_2 IS NULL OR secondary_weight_1 >= secondary_weight_2),
    CHECK (abs(primary_weight + COALESCE(secondary_weight_1, 0) + COALESCE(secondary_weight_2, 0) - 1.0) < 0.001)
);

-- 型態審查紀錄
CREATE TABLE type_review_log (
    review_id TEXT PRIMARY KEY NOT NULL,  -- 審查編號
    candidate_id TEXT NOT NULL REFERENCES new_type_candidates (candidate_id),  -- 對應候選
    type_id INTEGER REFERENCES type_definitions (type_id),  -- 採用後的型態
    decision TEXT NOT NULL CHECK (decision IN ('採用', '否決')),  -- 決定
    reviewed_by TEXT NOT NULL,  -- 審查人
    reviewed_at DATETIME NOT NULL,  -- 審查時間
    note TEXT  -- 備註
);

-- 即時 GPS 原始點
CREATE TABLE gps_points (
    point_id TEXT PRIMARY KEY NOT NULL,  -- 定位點編號
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    recorded_at DATETIME NOT NULL,  -- 定位時間
    lat REAL NOT NULL CHECK (lat IS NULL OR lat BETWEEN -90 AND 90),  -- 緯度
    lng REAL NOT NULL CHECK (lng IS NULL OR lng BETWEEN -180 AND 180),  -- 經度
    accuracy_m REAL CHECK (accuracy_m IS NULL OR accuracy_m >= 0),  -- 定位誤差
    source TEXT NOT NULL CHECK (source IN ('手機', '模擬'))  -- 來源
);

-- 即時警示
CREATE TABLE realtime_alerts (
    alert_id TEXT PRIMARY KEY NOT NULL,  -- 警示編號
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    trigger_point_id TEXT REFERENCES gps_points (point_id) ON DELETE SET NULL,  -- 觸發定位點
    date DATE NOT NULL,  -- 警示日期
    alert_time DATETIME NOT NULL,  -- 警示時間
    tier TEXT NOT NULL CHECK (tier IN ('觀察中', '推播警示')),  -- 警示等級
    distance_from_home_km REAL NOT NULL CHECK (distance_from_home_km IS NULL OR distance_from_home_km >= 0),  -- 離家距離
    reason TEXT NOT NULL,  -- 觸發原因
    registration_check TEXT CHECK (registration_check IN ('無登記', '一致已抑制', '不一致仍通知', '快速通道略過'))  -- 登記確認結果
);

-- 每日特徵
CREATE TABLE daily_features (
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    date DATE NOT NULL,  -- 日期
    departure_hour REAL,  -- 出門時間
    total_distance_km REAL CHECK (total_distance_km IS NULL OR total_distance_km >= 0),  -- 總行走距離
    max_stay_minutes REAL CHECK (max_stay_minutes IS NULL OR max_stay_minutes >= 0),  -- 單一地點最長停留
    route_deviation_m REAL CHECK (route_deviation_m IS NULL OR route_deviation_m >= 0),  -- 路線偏移
    unknown_location_count INTEGER NOT NULL CHECK (unknown_location_count IS NULL OR unknown_location_count >= 0),  -- 陌生地點數
    outdoor_duration_minutes REAL CHECK (outdoor_duration_minutes IS NULL OR outdoor_duration_minutes >= 0),  -- 在外時間
    visited_places TEXT,  -- 走訪地點路線
    PRIMARY KEY (elder_id, date)
);

-- 每日判斷結果
CREATE TABLE daily_results (
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    date DATE NOT NULL,  -- 日期
    model_result INTEGER CHECK (model_result IN (1, -1)),  -- 模型原始輸出
    predicted_label TEXT NOT NULL CHECK (predicted_label IN ('normal', 'abnormal')),  -- 預測標籤
    anomaly_score REAL,  -- 異常分數
    reason TEXT,  -- 異常原因
    risk_level TEXT NOT NULL,  -- 風險等級
    notification_text TEXT,  -- 通知文字
    consecutive_abnormal_days INTEGER NOT NULL DEFAULT 0 CHECK (consecutive_abnormal_days IS NULL OR consecutive_abnormal_days >= 0),  -- 連續異常天數
    predicted_scenario TEXT,  -- 預測情境
    scenario_confidence REAL CHECK (scenario_confidence IS NULL OR scenario_confidence BETWEEN 0 AND 1),  -- 情境信心度
    familiar_routine_suspected BOOLEAN NOT NULL DEFAULT 0 CHECK (familiar_routine_suspected IN (0, 1)),  -- 疑似熟悉行程
    registered_reschedule BOOLEAN NOT NULL DEFAULT 0 CHECK (registered_reschedule IN (0, 1)),  -- 有登記改期
    realtime_alert_merged BOOLEAN NOT NULL DEFAULT 0 CHECK (realtime_alert_merged IN (0, 1)),  -- 已合併即時警示
    PRIMARY KEY (elder_id, date),
    FOREIGN KEY (elder_id, date) REFERENCES daily_features (elder_id, date)
);

-- 每日摘要
CREATE TABLE daily_summaries (
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    date DATE NOT NULL,  -- 日期
    summary_text TEXT NOT NULL,  -- 摘要文字
    llm_model TEXT NOT NULL,  -- 使用的模型
    generated_at DATETIME NOT NULL,  -- 產生時間
    PRIMARY KEY (elder_id, date),
    FOREIGN KEY (elder_id, date) REFERENCES daily_results (elder_id, date)
);

-- 每週照護摘要（migration 002）
CREATE TABLE weekly_summaries (
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    week_start DATE NOT NULL,        -- 該週星期一
    week_end DATE NOT NULL,          -- 該週星期日
    last_data_date DATE NOT NULL,    -- 摘要實際涵蓋到的最後一天
    days_analyzed INTEGER NOT NULL,  -- 該週已有分析結果的天數
    summary_text TEXT NOT NULL,      -- 摘要文字
    llm_model TEXT NOT NULL,         -- 產生方式（rule-weekly-v1＝規則式）
    generated_at DATETIME NOT NULL,  -- 產生時間
    PRIMARY KEY (elder_id, week_start)
);

-- 定位裝置（migration 003）
CREATE TABLE device (
    device_id TEXT PRIMARY KEY NOT NULL,  -- 裝置編號
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 配戴的長者
    device_name TEXT NOT NULL,  -- 顯示名稱
    token_hash TEXT NOT NULL UNIQUE,  -- 上傳金鑰的雜湊（不存明碼）
    status TEXT NOT NULL DEFAULT '啟用' CHECK (status IN ('啟用', '停用')),
    created_by TEXT REFERENCES member (member_id),  -- 建立者
    created_at DATETIME NOT NULL,
    last_seen_at DATETIME,  -- 最近一次收到定位
    last_battery INTEGER,  -- 最近電量（%）
    revoked_at DATETIME  -- 停用時間
);
CREATE INDEX idx_device_elder ON device (elder_id);

-- 模型版本
CREATE TABLE model_registry (
    model_id TEXT PRIMARY KEY NOT NULL,  -- 模型編號
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    trained_at DATETIME NOT NULL,  -- 訓練時間
    train_days INTEGER NOT NULL CHECK (train_days IS NULL OR train_days >= 0),  -- 訓練用資料天數
    threshold REAL NOT NULL,  -- 異常判斷門檻
    n_components INTEGER,  -- GMM 群數
    file_path TEXT NOT NULL,  -- 模型檔路徑
    is_active BOOLEAN NOT NULL CHECK (is_active IN (0, 1)),  -- 是否為目前使用中
    validation_accuracy REAL  -- 驗證正確率
);

-- 家屬登記改期
CREATE TABLE reschedule_registrations (
    reschedule_id TEXT PRIMARY KEY NOT NULL,  -- 改期登記編號
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    date DATE NOT NULL,  -- 改期日期
    note TEXT NOT NULL,  -- 登記說明
    expected_place TEXT,  -- 預期地點
    expected_time_window TEXT,  -- 預期出門時段
    member_id TEXT NOT NULL REFERENCES member (member_id),  -- 登記的家屬
    registered_at DATETIME NOT NULL,  -- 登記時間
    consistency_result TEXT  -- 一致性比對結果
);

-- 通知紀錄
CREATE TABLE notifications (
    notification_id TEXT PRIMARY KEY NOT NULL,  -- 通知編號
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    member_id TEXT NOT NULL REFERENCES member (member_id),  -- 收件家屬
    date DATE NOT NULL,  -- 所屬日期
    source TEXT NOT NULL CHECK (source IN ('即時', '批次')),  -- 來源
    trigger_point_id TEXT REFERENCES gps_points (point_id) ON DELETE SET NULL,  -- 觸發定位點
    triggered_at DATETIME,  -- 觸發時間
    alert_id TEXT REFERENCES realtime_alerts (alert_id),  -- 對應即時警示
    reschedule_id TEXT REFERENCES reschedule_registrations (reschedule_id),  -- 對應改期登記
    risk_level TEXT NOT NULL CHECK (risk_level IN ('高風險', '中風險', '低風險', '正常')),  -- 風險等級
    status TEXT NOT NULL CHECK (status IN ('已發送', '已抑制', '發送失敗')),  -- 處理狀態
    message TEXT,  -- 通知文字
    created_at DATETIME NOT NULL,  -- 產生時間
    sent_at DATETIME,  -- 發送時間
    read_at DATETIME,  -- 家屬已讀時間
    correction_of TEXT REFERENCES notifications (notification_id)  -- 更正的原通知
);

-- 家屬回饋
CREATE TABLE family_feedback (
    feedback_id TEXT PRIMARY KEY NOT NULL,  -- 回饋編號
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    notification_id TEXT REFERENCES notifications (notification_id),  -- 對應通知
    date DATE NOT NULL,  -- 所屬日期
    member_id TEXT NOT NULL REFERENCES member (member_id),  -- 回饋的家屬
    verdict TEXT NOT NULL CHECK (verdict IN ('準確', '誤報', '漏報')),  -- 判定
    reason_category TEXT,  -- 原因類別
    comment TEXT,  -- 備註
    created_at DATETIME NOT NULL  -- 回饋時間
);

-- LLM 呼叫紀錄
CREATE TABLE llm_call_log (
    call_id TEXT PRIMARY KEY NOT NULL,  -- 呼叫編號
    called_at DATETIME NOT NULL,  -- 呼叫時間
    feature TEXT NOT NULL,  -- 功能
    elder_id TEXT REFERENCES elders (elder_id),  -- 長者編號
    model TEXT NOT NULL,  -- 模型
    is_mock BOOLEAN NOT NULL DEFAULT 0 CHECK (is_mock IN (0, 1)),  -- 是否為 mock
    input_tokens INTEGER CHECK (input_tokens IS NULL OR input_tokens >= 0),  -- 輸入 token 數
    output_tokens INTEGER CHECK (output_tokens IS NULL OR output_tokens >= 0),  -- 輸出 token 數
    status TEXT NOT NULL CHECK (status IN ('成功', '格式錯誤', '呼叫失敗')),  -- 結果狀態
    rule_violation TEXT  -- 違反的規則
);

-- 安全地標
CREATE TABLE safety_landmarks (
    landmark_id INTEGER PRIMARY KEY NOT NULL,  -- 地標編號
    name TEXT NOT NULL,  -- 名稱
    category TEXT NOT NULL,  -- 類別
    lat REAL NOT NULL CHECK (lat IS NULL OR lat BETWEEN -90 AND 90),  -- 緯度
    lng REAL NOT NULL CHECK (lng IS NULL OR lng BETWEEN -180 AND 180)  -- 經度
);

-- 索引
CREATE UNIQUE INDEX one_primary_per_elder ON family (elder_id) WHERE is_primary = 1;
CREATE INDEX family_by_member ON family (member_id);
CREATE UNIQUE INDEX one_active_model_per_elder ON model_registry (elder_id) WHERE is_active = 1;
CREATE INDEX gps_points_by_elder_time ON gps_points (elder_id, recorded_at);
CREATE INDEX realtime_alerts_by_elder_date ON realtime_alerts (elder_id, date);
CREATE INDEX notifications_by_elder_date ON notifications (elder_id, date);
CREATE INDEX notifications_by_member ON notifications (member_id);
CREATE INDEX reschedule_by_elder_date ON reschedule_registrations (elder_id, date);
CREATE INDEX feedback_by_elder_date ON family_feedback (elder_id, date);
CREATE INDEX feedback_by_notification ON family_feedback (notification_id);
CREATE INDEX new_type_candidates_by_status ON new_type_candidates (review_status);
CREATE INDEX llm_call_log_by_time ON llm_call_log (called_at);
