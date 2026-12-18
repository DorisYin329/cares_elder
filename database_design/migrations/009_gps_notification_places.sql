CREATE TABLE IF NOT EXISTS gps_notification_places (
    place_id TEXT PRIMARY KEY NOT NULL,

    notification_id TEXT NOT NULL
        REFERENCES notifications(notification_id)
        ON DELETE CASCADE,

    place_name TEXT NOT NULL,

    lat REAL NOT NULL
        CHECK (lat BETWEEN -90 AND 90),

    lng REAL NOT NULL
        CHECK (lng BETWEEN -180 AND 180),

    start_time TEXT,
    end_time TEXT,

    stay_minutes REAL
        CHECK (stay_minutes >= 0),

    decision TEXT NOT NULL DEFAULT '待確認'
        CHECK (
            decision IN (
                '待確認',
                '已設為熟悉地點',
                '維持陌生地點'
            )
        ),

    confirmed_name TEXT,

    confirmed_by TEXT
        REFERENCES member(member_id),

    confirmed_at TEXT,

    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_notification_places
ON gps_notification_places(notification_id);