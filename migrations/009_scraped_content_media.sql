-- Add media/video URL columns for content analyst video analysis

ALTER TABLE scraped_content ADD COLUMN IF NOT EXISTS video_url TEXT;
ALTER TABLE scraped_content ADD COLUMN IF NOT EXISTS media_url TEXT;
ALTER TABLE scraped_content ADD COLUMN IF NOT EXISTS media_mime TEXT;

