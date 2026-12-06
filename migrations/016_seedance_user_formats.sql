-- User-defined Seedance UGC formats (FORMAT-CREATION-GUIDE schema)

CREATE TABLE IF NOT EXISTS seedance_user_formats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    name TEXT NOT NULL,
    description TEXT,
    capture_spec_json TEXT NOT NULL DEFAULT '{}',
    rule_applicability_json TEXT NOT NULL DEFAULT '{}',
    canonical_block_json TEXT NOT NULL DEFAULT '{}',
    placeholders_json TEXT NOT NULL DEFAULT '[]',
    test_renders_passed INTEGER NOT NULL DEFAULT 0,
    locked_in_at TEXT,
    version TEXT NOT NULL DEFAULT '1.0.0',
    seedance_style_id TEXT,
    continuation_mode TEXT DEFAULT 'walking_selfie_full',
    camera_lift_s1 INTEGER NOT NULL DEFAULT 1,
    walking INTEGER NOT NULL DEFAULT 1,
    clip_duration_s INTEGER NOT NULL DEFAULT 15,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_seedance_user_formats_user ON seedance_user_formats(user_id);
