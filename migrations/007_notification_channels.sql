-- Per-user outbound notification channels (Telegram, Discord, Slack)

CREATE TABLE IF NOT EXISTS notification_channels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    provider TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    config_json TEXT NOT NULL DEFAULT '{}',
    events_json TEXT NOT NULL DEFAULT '["*"]',
    created_at INTEGER NOT NULL,
    last_sent_at INTEGER,
    last_error TEXT
);

CREATE INDEX IF NOT EXISTS idx_notification_channels_user ON notification_channels(user_id);
CREATE INDEX IF NOT EXISTS idx_notification_channels_provider ON notification_channels(user_id, provider);
