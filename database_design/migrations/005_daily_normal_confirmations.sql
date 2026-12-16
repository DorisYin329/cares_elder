CREATE TABLE IF NOT EXISTS daily_normal_confirmations (
    elder_id TEXT NOT NULL,
    date TEXT NOT NULL,
    confirmed_by TEXT NOT NULL,
    confirmed_at TEXT NOT NULL,

    status TEXT NOT NULL DEFAULT '待確認'
        CHECK (status IN ('正常', '異常', '待確認')),

    note TEXT,

    PRIMARY KEY (elder_id, date),

    FOREIGN KEY (elder_id, date)
        REFERENCES daily_features(elder_id, date)
        ON DELETE CASCADE,

    FOREIGN KEY (confirmed_by)
        REFERENCES member(member_id)
);

CREATE INDEX IF NOT EXISTS idx_normal_confirmations_status
ON daily_normal_confirmations(elder_id, status, date);