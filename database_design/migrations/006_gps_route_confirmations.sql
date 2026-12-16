CREATE TABLE IF NOT EXISTS gps_route_confirmations (
    elder_id TEXT NOT NULL,
    date TEXT NOT NULL,
    confirmed_by TEXT NOT NULL,
    confirmed_at TEXT NOT NULL,

    status TEXT NOT NULL
        CHECK (status IN ('已確認', '已拒絕')),

    note TEXT,

    PRIMARY KEY (elder_id, date),

    FOREIGN KEY (elder_id)
        REFERENCES elders(elder_id)
        ON DELETE CASCADE,

    FOREIGN KEY (confirmed_by)
        REFERENCES member(member_id)
);

CREATE INDEX IF NOT EXISTS idx_gps_route_confirmations
ON gps_route_confirmations(elder_id, status, date);