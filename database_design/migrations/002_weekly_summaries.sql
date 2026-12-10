-- 002：每週照護摘要（規則式整理；LLM 潤飾之後再接）
CREATE TABLE IF NOT EXISTS weekly_summaries (
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),  -- 長者編號
    week_start DATE NOT NULL,        -- 該週星期一
    week_end DATE NOT NULL,          -- 該週星期日
    last_data_date DATE NOT NULL,    -- 摘要實際涵蓋到的最後一天（未滿一週時小於 week_end）
    days_analyzed INTEGER NOT NULL,  -- 該週已有分析結果的天數
    summary_text TEXT NOT NULL,      -- 摘要文字
    llm_model TEXT NOT NULL,         -- 產生方式（rule-weekly-v1＝規則式）
    generated_at DATETIME NOT NULL,  -- 產生時間
    PRIMARY KEY (elder_id, week_start)
);
