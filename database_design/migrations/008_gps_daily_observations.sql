CREATE TABLE IF NOT EXISTS gps_daily_observations (
    elder_id TEXT NOT NULL
        REFERENCES elders(elder_id),

    date DATE NOT NULL,

    departure_hour REAL,
    total_distance_km REAL,
    max_stay_minutes REAL,
    route_deviation_m REAL,
    unknown_location_count INTEGER,
    outdoor_duration_minutes REAL,

    raw_points INTEGER NOT NULL DEFAULT 0,
    valid_points INTEGER NOT NULL DEFAULT 0,

    first_time TEXT,
    last_time TEXT,

    full_day_observed INTEGER NOT NULL DEFAULT 0
        CHECK (full_day_observed IN (0, 1)),

    quality_status TEXT NOT NULL,

    quality_passed INTEGER NOT NULL DEFAULT 0
        CHECK (quality_passed IN (0, 1)),

    quality_reasons TEXT,
    visited_places TEXT,

    feature_version TEXT NOT NULL,

    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,

    PRIMARY KEY (elder_id, date)
);