-- UGC batch jobs + admin invoices (SQLite / local)

CREATE TABLE IF NOT EXISTS invoices (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    billing_email TEXT NOT NULL,
    amount_usd REAL NOT NULL,
    credits INTEGER NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    notes TEXT,
    paid_at INTEGER,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_invoices_user ON invoices(user_id);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status);

CREATE TABLE IF NOT EXISTS ugc_batch_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    name TEXT NOT NULL,
    ideas_json TEXT NOT NULL,
    variations_per_idea INTEGER NOT NULL DEFAULT 1,
    avatar_style TEXT DEFAULT 'ugc_talking_head',
    status TEXT NOT NULL DEFAULT 'queued',
    progress_json TEXT DEFAULT '{}',
    results_json TEXT DEFAULT '[]',
    error TEXT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_ugc_batch_user ON ugc_batch_jobs(user_id);
CREATE INDEX IF NOT EXISTS idx_ugc_batch_status ON ugc_batch_jobs(status);
