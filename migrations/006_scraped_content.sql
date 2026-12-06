-- Organic viral content scraper (Infinite UGC Content Scraper)

CREATE TABLE IF NOT EXISTS scraped_content (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    client_id INTEGER,
    platform TEXT DEFAULT 'instagram',
    source_url TEXT,
    author_username TEXT,
    views INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    saves INTEGER DEFAULT 0,
    engagement_rate REAL,
    caption TEXT,
    hook TEXT,
    hashtags TEXT,
    transcript TEXT,
    why_it_works TEXT,
    content_type TEXT DEFAULT 'reel',
    topic TEXT,
    status TEXT DEFAULT 'new',
    raw_json TEXT,
    analysis_json TEXT,
    thumbnail_url TEXT,
    scraped_at INTEGER,
    created_at INTEGER,
    FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_scraped_content_user ON scraped_content(user_id);
CREATE INDEX IF NOT EXISTS idx_scraped_content_client ON scraped_content(client_id);
CREATE INDEX IF NOT EXISTS idx_scraped_content_status ON scraped_content(status);
