-- Durable actor library + media assets (Supabase Storage pointers)

CREATE TABLE IF NOT EXISTS actor_profiles (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 0,
    name TEXT,
    label TEXT,
    filename TEXT NOT NULL,
    storage_bucket TEXT,
    storage_key TEXT,
    public_url TEXT,
    source TEXT DEFAULT 'upload',
    voice_id TEXT,
    reference_images TEXT,
    metadata TEXT,
    created_at INTEGER,
    updated_at INTEGER
);

CREATE INDEX IF NOT EXISTS idx_actor_profiles_user ON actor_profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_actor_profiles_filename ON actor_profiles(filename);

CREATE TABLE IF NOT EXISTS media_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    asset_type TEXT NOT NULL,
    storage_bucket TEXT,
    storage_key TEXT,
    public_url TEXT NOT NULL,
    mime_type TEXT,
    duration_s REAL,
    metadata TEXT,
    created_at INTEGER
);

CREATE INDEX IF NOT EXISTS idx_media_assets_user ON media_assets(user_id);
CREATE INDEX IF NOT EXISTS idx_media_assets_type ON media_assets(user_id, asset_type);
