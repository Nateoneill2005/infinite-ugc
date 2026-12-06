-- Winning ads library + variant spin-offs

CREATE TABLE IF NOT EXISTS winning_ads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    client_id INTEGER,
    source_type TEXT NOT NULL,
    source_id INTEGER,
    episode_id INTEGER,
    creative_id INTEGER,
    variant_parent_id INTEGER,
    title TEXT NOT NULL,
    hook_text TEXT,
    script_text TEXT,
    angle TEXT,
    format TEXT,
    mark_reason TEXT DEFAULT 'manual',
    winning_score REAL DEFAULT 0,
    creative_score_json TEXT DEFAULT '{}',
    performance_json TEXT DEFAULT '{}',
    config_json TEXT DEFAULT '{}',
    notes TEXT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER
);

CREATE INDEX IF NOT EXISTS idx_winning_ads_user ON winning_ads(user_id);
CREATE INDEX IF NOT EXISTS idx_winning_ads_source ON winning_ads(source_type, source_id);
CREATE INDEX IF NOT EXISTS idx_winning_ads_episode ON winning_ads(episode_id);
CREATE INDEX IF NOT EXISTS idx_winning_ads_creative ON winning_ads(creative_id);

CREATE TABLE IF NOT EXISTS winning_ad_variants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    winning_ad_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL DEFAULT 0,
    variant_type TEXT NOT NULL,
    dimension_value TEXT,
    concept_json TEXT DEFAULT '{}',
    hook_variant_id INTEGER,
    episode_id INTEGER,
    creative_id INTEGER,
    status TEXT DEFAULT 'preview',
    created_at INTEGER NOT NULL,
    FOREIGN KEY (winning_ad_id) REFERENCES winning_ads(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_winning_variants_ad ON winning_ad_variants(winning_ad_id);
CREATE INDEX IF NOT EXISTS idx_winning_variants_user ON winning_ad_variants(user_id);
