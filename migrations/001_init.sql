-- Drama Studio PostgreSQL schema
-- Run against Supabase Postgres

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    plan TEXT DEFAULT 'free',
    usage_json TEXT DEFAULT '{}',
    user_id INTEGER DEFAULT 0,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

CREATE TABLE IF NOT EXISTS characters (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    reference_image_path TEXT,
    voice_id TEXT,
    cantina_url TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS episodes (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    config_json TEXT NOT NULL,
    status TEXT DEFAULT 'draft',
    output_path TEXT,
    series_id INTEGER,
    cancelled INTEGER DEFAULT 0,
    workflow_id INTEGER,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS jobs (
    id SERIAL PRIMARY KEY,
    episode_id INTEGER,
    stage TEXT,
    status TEXT,
    log TEXT,
    updated_at BIGINT
);

CREATE TABLE IF NOT EXISTS costs (
    id SERIAL PRIMARY KEY,
    episode_id INTEGER,
    provider TEXT,
    item TEXT,
    units REAL,
    unit_label TEXT,
    cost_usd REAL,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS series (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    slot1_char_id INTEGER,
    slot2_char_id INTEGER,
    slot3_char_id INTEGER,
    slot4_char_id INTEGER,
    episode_count INTEGER DEFAULT 0,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS workflows (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    studio TEXT NOT NULL,
    preset_id TEXT,
    config_json TEXT NOT NULL,
    thumbnail_path TEXT,
    use_count INTEGER DEFAULT 0,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT,
    updated_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_workflows_studio ON workflows(studio);

CREATE TABLE IF NOT EXISTS brand_kits (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    colors_json TEXT,
    fonts_json TEXT,
    voice_traits TEXT,
    tone_of_voice TEXT,
    target_audience TEXT,
    do_say TEXT,
    dont_say TEXT,
    logo_path TEXT,
    is_active INTEGER DEFAULT 0,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT,
    updated_at BIGINT
);

CREATE TABLE IF NOT EXISTS clones (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    style_notes TEXT,
    voice_id TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS clone_assets (
    id SERIAL PRIMARY KEY,
    clone_id INTEGER NOT NULL REFERENCES clones(id) ON DELETE CASCADE,
    asset_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    created_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_clone_assets_clone ON clone_assets(clone_id);

CREATE TABLE IF NOT EXISTS library_folders (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    cover_image_id INTEGER,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS library_images (
    id SERIAL PRIMARY KEY,
    folder_id INTEGER REFERENCES library_folders(id) ON DELETE SET NULL,
    filename TEXT NOT NULL,
    file_path TEXT NOT NULL,
    prompt TEXT,
    width INTEGER,
    height INTEGER,
    source TEXT DEFAULT 'upload',
    episode_id INTEGER,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_lib_images_folder ON library_images(folder_id);

CREATE TABLE IF NOT EXISTS story_sequences (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    folder_id INTEGER REFERENCES library_folders(id) ON DELETE SET NULL,
    status TEXT DEFAULT 'draft',
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS sequence_beats (
    id SERIAL PRIMARY KEY,
    sequence_id INTEGER NOT NULL REFERENCES story_sequences(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    image_id INTEGER REFERENCES library_images(id) ON DELETE SET NULL,
    prompt TEXT,
    caption TEXT,
    notes TEXT,
    created_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_seq_beats ON sequence_beats(sequence_id, position);

CREATE TABLE IF NOT EXISTS marketing_angles (
    id SERIAL PRIMARY KEY,
    product_name TEXT NOT NULL,
    product_description TEXT,
    target_audience TEXT,
    analysis_json TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS client_workspaces (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    logo_url TEXT,
    brand_colors TEXT,
    brand_fonts TEXT,
    brand_voice TEXT,
    website_url TEXT,
    notes TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_client_slug ON client_workspaces(slug);

CREATE TABLE IF NOT EXISTS hook_variants (
    id SERIAL PRIMARY KEY,
    client_id INTEGER REFERENCES client_workspaces(id) ON DELETE SET NULL,
    product_name TEXT NOT NULL,
    original_script TEXT NOT NULL,
    hooks_json TEXT,
    avatar_configs_json TEXT,
    status TEXT DEFAULT 'draft',
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_hook_client ON hook_variants(client_id);

CREATE TABLE IF NOT EXISTS ad_creatives (
    id SERIAL PRIMARY KEY,
    client_id INTEGER REFERENCES client_workspaces(id) ON DELETE SET NULL,
    hook_variant_id INTEGER REFERENCES hook_variants(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    platform TEXT DEFAULT 'meta',
    format TEXT DEFAULT '9:16',
    caption_style TEXT DEFAULT 'tiktok_bounce',
    video_path TEXT,
    thumbnail_path TEXT,
    script TEXT,
    hook_text TEXT,
    cta_text TEXT,
    status TEXT DEFAULT 'draft',
    meta_ad_id TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_creative_client ON ad_creatives(client_id);

CREATE TABLE IF NOT EXISTS creative_performance (
    id SERIAL PRIMARY KEY,
    creative_id INTEGER NOT NULL REFERENCES ad_creatives(id) ON DELETE CASCADE,
    platform TEXT DEFAULT 'meta',
    impressions INTEGER DEFAULT 0,
    clicks INTEGER DEFAULT 0,
    ctr REAL DEFAULT 0,
    cpa REAL DEFAULT 0,
    roas REAL DEFAULT 0,
    spend REAL DEFAULT 0,
    conversions INTEGER DEFAULT 0,
    recorded_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_perf_creative ON creative_performance(creative_id);

CREATE TABLE IF NOT EXISTS video_editor_projects (
    id SERIAL PRIMARY KEY,
    client_id INTEGER REFERENCES client_workspaces(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    timeline_json TEXT DEFAULT '[]',
    resolution_w INTEGER DEFAULT 720,
    resolution_h INTEGER DEFAULT 1280,
    fps INTEGER DEFAULT 30,
    duration_s REAL DEFAULT 0,
    output_path TEXT,
    status TEXT DEFAULT 'editing',
    user_id INTEGER DEFAULT 0,
    created_at BIGINT,
    updated_at BIGINT
);

CREATE TABLE IF NOT EXISTS export_jobs (
    id SERIAL PRIMARY KEY,
    creative_id INTEGER REFERENCES ad_creatives(id) ON DELETE CASCADE,
    client_id INTEGER REFERENCES client_workspaces(id) ON DELETE SET NULL,
    platform TEXT NOT NULL,
    format TEXT NOT NULL,
    aspect_ratio TEXT DEFAULT '9:16',
    max_duration_s INTEGER,
    max_file_mb INTEGER,
    output_path TEXT,
    status TEXT DEFAULT 'pending',
    error TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_export_creative ON export_jobs(creative_id);

CREATE TABLE IF NOT EXISTS team_members (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    role TEXT DEFAULT 'viewer',
    avatar_url TEXT,
    active INTEGER DEFAULT 1,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id SERIAL PRIMARY KEY,
    creative_id INTEGER NOT NULL REFERENCES ad_creatives(id) ON DELETE CASCADE,
    requester_id INTEGER REFERENCES team_members(id) ON DELETE SET NULL,
    reviewer_id INTEGER REFERENCES team_members(id) ON DELETE SET NULL,
    status TEXT DEFAULT 'pending',
    note TEXT,
    decision_note TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT,
    decided_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_approval_creative ON approval_requests(creative_id);
CREATE INDEX IF NOT EXISTS idx_approval_status ON approval_requests(status);

CREATE TABLE IF NOT EXISTS product_interactions (
    id SERIAL PRIMARY KEY,
    client_id INTEGER REFERENCES client_workspaces(id) ON DELETE SET NULL,
    product_name TEXT NOT NULL,
    product_ref_image TEXT,
    avatar_ref_image TEXT,
    interaction_type TEXT DEFAULT 'hold',
    prompt_override TEXT,
    output_video TEXT,
    output_thumbnail TEXT,
    status TEXT DEFAULT 'draft',
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS competitor_ads (
    id SERIAL PRIMARY KEY,
    client_id INTEGER REFERENCES client_workspaces(id) ON DELETE SET NULL,
    competitor_name TEXT NOT NULL,
    platform TEXT DEFAULT 'meta',
    ad_url TEXT,
    hook_text TEXT,
    script_text TEXT,
    media_type TEXT DEFAULT 'video',
    cta_text TEXT,
    duration_s REAL,
    estimated_spend TEXT,
    analysis_json TEXT,
    thumbnail_path TEXT,
    user_id INTEGER DEFAULT 0,
    scraped_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_competitor_client ON competitor_ads(client_id);

CREATE TABLE IF NOT EXISTS white_label_configs (
    id SERIAL PRIMARY KEY,
    client_id INTEGER NOT NULL UNIQUE REFERENCES client_workspaces(id) ON DELETE CASCADE,
    brand_name TEXT NOT NULL,
    logo_url TEXT,
    primary_color TEXT DEFAULT '#667eea',
    secondary_color TEXT DEFAULT '#764ba2',
    custom_domain TEXT,
    billing_plan TEXT DEFAULT 'starter',
    billing_amount REAL DEFAULT 0,
    billing_currency TEXT DEFAULT 'USD',
    billing_interval TEXT DEFAULT 'monthly',
    features_json TEXT DEFAULT '{}',
    active INTEGER DEFAULT 1,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);

CREATE TABLE IF NOT EXISTS dubbing_jobs (
    id SERIAL PRIMARY KEY,
    creative_id INTEGER REFERENCES ad_creatives(id) ON DELETE SET NULL,
    source_lang TEXT DEFAULT 'en',
    target_lang TEXT NOT NULL,
    voice_id TEXT,
    input_video TEXT,
    output_video TEXT,
    transcript TEXT,
    translated_text TEXT,
    status TEXT DEFAULT 'pending',
    error TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_dubbing_creative ON dubbing_jobs(creative_id);

CREATE TABLE IF NOT EXISTS analytics_events (
    id SERIAL PRIMARY KEY,
    session_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    event_name TEXT NOT NULL,
    page TEXT,
    feature TEXT,
    metadata_json TEXT DEFAULT '{}',
    duration_ms INTEGER DEFAULT 0,
    user_agent TEXT,
    ip TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_analytics_session ON analytics_events(session_id);
CREATE INDEX IF NOT EXISTS idx_analytics_type ON analytics_events(event_type);
CREATE INDEX IF NOT EXISTS idx_analytics_created ON analytics_events(created_at);
CREATE INDEX IF NOT EXISTS idx_analytics_feature ON analytics_events(feature);

CREATE TABLE IF NOT EXISTS pipelines (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    graph_json TEXT NOT NULL,
    is_template INTEGER DEFAULT 0,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT,
    updated_at BIGINT
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id SERIAL PRIMARY KEY,
    pipeline_id INTEGER NOT NULL REFERENCES pipelines(id) ON DELETE CASCADE,
    status TEXT DEFAULT 'pending',
    progress_json TEXT DEFAULT '{}',
    result_json TEXT DEFAULT '{}',
    error TEXT,
    user_id INTEGER DEFAULT 0,
    started_at BIGINT,
    finished_at BIGINT,
    created_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_pipeline_runs_pid ON pipeline_runs(pipeline_id);
