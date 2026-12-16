ALTER TABLE daily_features
ADD COLUMN feature_version TEXT NOT NULL
DEFAULT 'legacy_v1';