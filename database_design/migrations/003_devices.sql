-- 003：定位裝置（OwnTracks 手機）。一位長者可有多支裝置；金鑰只存雜湊。
CREATE TABLE IF NOT EXISTS device (
    device_id TEXT PRIMARY KEY NOT NULL,                       -- 裝置編號
    elder_id TEXT NOT NULL REFERENCES elders (elder_id),       -- 配戴的長者
    device_name TEXT NOT NULL,                                 -- 顯示名稱（例：爺爺的手機）
    token_hash TEXT NOT NULL UNIQUE,                           -- 上傳金鑰的雜湊（不存明碼）
    status TEXT NOT NULL DEFAULT '啟用' CHECK (status IN ('啟用', '停用')),
    created_by TEXT REFERENCES member (member_id),             -- 建立者（家屬）
    created_at DATETIME NOT NULL,
    last_seen_at DATETIME,                                     -- 最近一次收到定位
    last_battery INTEGER,                                      -- 最近電量（%）
    revoked_at DATETIME                                        -- 停用時間
);
CREATE INDEX IF NOT EXISTS idx_device_elder ON device (elder_id);
