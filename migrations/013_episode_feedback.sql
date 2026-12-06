-- User feedback on episode / UGC outputs (feeds operator + scoring learnings)

CREATE TABLE IF NOT EXISTS episode_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL DEFAULT 0,
    client_id INTEGER,
    episode_id INTEGER NOT NULL,
    rating INTEGER NOT NULL,
    comment TEXT DEFAULT '',
    aspect TEXT DEFAULT 'overall',
    virality_composite REAL,
    created_at INTEGER NOT NULL,
    FOREIGN KEY (episode_id) REFERENCES episodes(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_episode_feedback_user ON episode_feedback(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_episode_feedback_episode ON episode_feedback(episode_id);
CREATE INDEX IF NOT EXISTS idx_episode_feedback_client ON episode_feedback(client_id, created_at DESC);
