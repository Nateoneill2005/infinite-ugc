-- Brand-scoped research assets, cast client_id, ingest API keys (brands = client_workspaces)

ALTER TABLE client_workspaces ADD COLUMN IF NOT EXISTS ingest_api_key TEXT;

ALTER TABLE characters ADD COLUMN IF NOT EXISTS client_id INTEGER REFERENCES client_workspaces(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_characters_client ON characters(client_id);

CREATE TABLE IF NOT EXISTS brand_niches (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 0,
    client_id INTEGER NOT NULL REFERENCES client_workspaces(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    tone TEXT,
    content_style TEXT,
    vocabulary TEXT,
    example_hooks TEXT,
    notes TEXT,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_brand_niches_client ON brand_niches(client_id);

CREATE TABLE IF NOT EXISTS brand_rules (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 0,
    client_id INTEGER NOT NULL REFERENCES client_workspaces(id) ON DELETE CASCADE,
    rule_type TEXT DEFAULT 'general',
    content TEXT NOT NULL,
    priority INTEGER DEFAULT 0,
    active INTEGER DEFAULT 1,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_brand_rules_client ON brand_rules(client_id);

CREATE TABLE IF NOT EXISTS generated_scripts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 0,
    client_id INTEGER NOT NULL REFERENCES client_workspaces(id) ON DELETE CASCADE,
    scraped_content_id INTEGER REFERENCES scraped_content(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    script_text TEXT,
    hook_text TEXT,
    angle TEXT,
    status TEXT DEFAULT 'draft',
    source TEXT DEFAULT 'manual',
    raw_json TEXT DEFAULT '{}',
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_generated_scripts_client ON generated_scripts(client_id);

CREATE TABLE IF NOT EXISTS broll_clips (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL DEFAULT 0,
    client_id INTEGER NOT NULL REFERENCES client_workspaces(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    file_path TEXT,
    tags TEXT,
    duration_s REAL,
    status TEXT DEFAULT 'active',
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_broll_clips_client ON broll_clips(client_id);
