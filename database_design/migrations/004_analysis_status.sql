
-- 004：每日分析狀態與分析方法
-- 保留既有分析結果及每日摘要
-- 由 Python Migration 執行器管理交易及外鍵檢查

CREATE TABLE daily_results_new (
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),
    date DATE NOT NULL,

    model_result INTEGER
        CHECK (model_result IN (1, -1)),

    predicted_label TEXT
        CHECK (predicted_label IN ('normal', 'abnormal')),

    anomaly_score REAL,
    reason TEXT,
    risk_level TEXT NOT NULL,
    notification_text TEXT,

    consecutive_abnormal_days INTEGER NOT NULL DEFAULT 0
        CHECK (consecutive_abnormal_days >= 0),

    predicted_scenario TEXT,

    scenario_confidence REAL
        CHECK (
            scenario_confidence IS NULL
            OR scenario_confidence BETWEEN 0 AND 1
        ),

    familiar_routine_suspected BOOLEAN NOT NULL DEFAULT 0
        CHECK (familiar_routine_suspected IN (0, 1)),

    registered_reschedule BOOLEAN NOT NULL DEFAULT 0
        CHECK (registered_reschedule IN (0, 1)),

    realtime_alert_merged BOOLEAN NOT NULL DEFAULT 0
        CHECK (realtime_alert_merged IN (0, 1)),

    -- 新增：分析狀態
    analysis_status TEXT NOT NULL DEFAULT 'completed'
        CHECK (
            analysis_status IN (
                'completed',
                'observing',
                'insufficient_data'
            )
        ),

    -- 新增：分析方法
    analysis_path TEXT NOT NULL DEFAULT 'legacy'
        CHECK (
            analysis_path IN (
                'legacy',
                'cold_start_type_priority',
                'cold_start_new_type',
                'personal_gmm',
                'safety_rules_only'
            )
        ),

    CHECK (
        analysis_status <> 'completed'
        OR predicted_label IS NOT NULL
    ),

    CHECK (
        predicted_label IS NOT NULL
        OR model_result IS NULL
    ),

    PRIMARY KEY (elder_id, date),

    FOREIGN KEY (elder_id, date)
        REFERENCES daily_features (elder_id, date)
);

-- 完整保留既有資料
INSERT INTO daily_results_new (
    elder_id,
    date,
    model_result,
    predicted_label,
    anomaly_score,
    reason,
    risk_level,
    notification_text,
    consecutive_abnormal_days,
    predicted_scenario,
    scenario_confidence,
    familiar_routine_suspected,
    registered_reschedule,
    realtime_alert_merged,
    analysis_status,
    analysis_path
)
SELECT
    elder_id,
    date,
    model_result,
    predicted_label,
    anomaly_score,
    reason,
    risk_level,
    notification_text,
    consecutive_abnormal_days,
    predicted_scenario,
    scenario_confidence,
    familiar_routine_suspected,
    registered_reschedule,
    realtime_alert_merged,
    'completed',
    'legacy'
FROM daily_results;

DROP TABLE daily_results;

ALTER TABLE daily_results_new
RENAME TO daily_results;
