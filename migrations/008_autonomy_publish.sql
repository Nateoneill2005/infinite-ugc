-- Per-client autonomy, episode publish queue, publish status
ALTER TABLE client_workspaces ADD COLUMN IF NOT EXISTS config_json TEXT DEFAULT '{}';

ALTER TABLE episodes ADD COLUMN IF NOT EXISTS publish_status TEXT DEFAULT NULL;

CREATE INDEX IF NOT EXISTS idx_episodes_publish_status ON episodes(publish_status);
