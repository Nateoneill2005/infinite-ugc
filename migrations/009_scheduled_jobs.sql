-- User-defined recurring schedules (cron / daily / weekly / monthly)

CREATE TABLE IF NOT EXISTS scheduled_jobs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    client_id INTEGER,
    name TEXT NOT NULL,
    enabled INTEGER DEFAULT 1,
    timezone TEXT DEFAULT 'UTC',
    schedule_kind TEXT NOT NULL,
    cron_expr TEXT,
    run_at_hour INTEGER,
    run_at_minute INTEGER DEFAULT 0,
    weekday INTEGER,
    month_day INTEGER,
    action_type TEXT NOT NULL,
    action_json TEXT NOT NULL,
    respect_client_autonomy INTEGER DEFAULT 1,
    force_autonomous_pipeline INTEGER DEFAULT 0,
    last_run_at BIGINT,
    next_run_at BIGINT,
    last_error TEXT,
    created_at BIGINT,
    updated_at BIGINT
);

CREATE INDEX IF NOT EXISTS idx_scheduled_jobs_next ON scheduled_jobs(enabled, next_run_at);
CREATE INDEX IF NOT EXISTS idx_scheduled_jobs_user ON scheduled_jobs(user_id);
