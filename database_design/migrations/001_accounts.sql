-- 001_accounts：正式帳號系統所需的最小 Schema 變更（只新增，不刪改既有資料）
-- 由 apply_migration.py 執行（可重複執行：已存在的欄位／表會略過）。
-- member 新增欄位在 apply_migration.py 內以 ALTER TABLE ADD COLUMN 處理（SQLite 不支援 IF NOT EXISTS）。

CREATE UNIQUE INDEX IF NOT EXISTS ux_member_email ON member (lower(email)) WHERE email IS NOT NULL;

CREATE TABLE IF NOT EXISTS auth_session (
    session_id   TEXT PRIMARY KEY NOT NULL,                       -- 隨機 token 的 SHA-256（不存原始 token）
    member_id    TEXT NOT NULL REFERENCES member (member_id),     -- 登入的家屬
    csrf_token   TEXT NOT NULL,                                   -- CSRF 防護 token
    created_at   DATETIME NOT NULL,
    expires_at   DATETIME NOT NULL,                               -- 絕對期限
    last_seen_at DATETIME NOT NULL,                               -- 閒置逾時用
    revoked_at   DATETIME                                         -- 登出／改密碼時填入
);
CREATE INDEX IF NOT EXISTS auth_session_by_member ON auth_session (member_id);
CREATE INDEX IF NOT EXISTS auth_session_by_expiry ON auth_session (expires_at);

CREATE TABLE IF NOT EXISTS elder_invite (
    invite_id         TEXT PRIMARY KEY NOT NULL,
    elder_id          TEXT NOT NULL REFERENCES elders (elder_id),
    created_by        TEXT NOT NULL REFERENCES member (member_id), -- 必須是該長者的主要聯絡人
    code_hash         TEXT NOT NULL UNIQUE,                        -- 邀請碼雜湊（明碼只在建立當下顯示一次）
    relationship_hint TEXT,
    max_uses          INTEGER NOT NULL DEFAULT 1 CHECK (max_uses >= 1),
    used_count        INTEGER NOT NULL DEFAULT 0 CHECK (used_count >= 0),
    expires_at        DATETIME NOT NULL,
    revoked_at        DATETIME,
    created_at        DATETIME NOT NULL
);
CREATE INDEX IF NOT EXISTS elder_invite_by_elder ON elder_invite (elder_id);
