-- 003: Policy consent evidence trail
CREATE TABLE IF NOT EXISTS policy_consents (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    accepted_tos INTEGER NOT NULL DEFAULT 0,
    accepted_privacy INTEGER NOT NULL DEFAULT 0,
    accepted_no_refund INTEGER NOT NULL DEFAULT 0,
    tos_version TEXT NOT NULL,
    privacy_version TEXT NOT NULL,
    refund_version TEXT,
    consented_at BIGINT NOT NULL,
    request_meta_json TEXT DEFAULT '{}',
    created_at BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_policy_consents_user ON policy_consents(user_id);
CREATE INDEX IF NOT EXISTS idx_policy_consents_event ON policy_consents(event_type, created_at);
