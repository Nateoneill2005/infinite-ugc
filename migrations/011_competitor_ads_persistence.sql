-- Durable competitor ads persistence (raw scrape payload + media pointers)

ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS raw_json TEXT;
ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS media_url TEXT;
ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS video_url TEXT;
ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS thumbnail_url TEXT;
ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS ad_snapshot_url TEXT;
ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS landing_url TEXT;
ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS page_id TEXT;
ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS page_name TEXT;
ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS ad_id TEXT;
ALTER TABLE competitor_ads ADD COLUMN IF NOT EXISTS user_id INTEGER DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_competitor_ads_ad_id ON competitor_ads(ad_id);

