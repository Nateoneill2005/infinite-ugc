-- Workflow builder + operator runtime support

ALTER TABLE workflows
ADD COLUMN IF NOT EXISTS steps_json TEXT DEFAULT '[]';

CREATE TABLE IF NOT EXISTS workflow_runs (
    id SERIAL PRIMARY KEY,
    workflow_id INTEGER NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    episode_id INTEGER,
    status TEXT DEFAULT 'pending',
    input_json TEXT DEFAULT '{}',
    output_json TEXT DEFAULT '{}',
    error TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT NOT NULL,
    finished_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_workflow_runs_wid ON workflow_runs(workflow_id);

CREATE TABLE IF NOT EXISTS operator_runs (
    id SERIAL PRIMARY KEY,
    prompt TEXT NOT NULL,
    action_name TEXT,
    status TEXT DEFAULT 'pending',
    requires_approval INTEGER DEFAULT 0,
    approved_at BIGINT,
    plan_json TEXT DEFAULT '{}',
    result_json TEXT DEFAULT '{}',
    error TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT NOT NULL,
    updated_at BIGINT
);
CREATE INDEX IF NOT EXISTS idx_operator_runs_user ON operator_runs(user_id);

CREATE TABLE IF NOT EXISTS operator_actions (
    id SERIAL PRIMARY KEY,
    operator_run_id INTEGER NOT NULL REFERENCES operator_runs(id) ON DELETE CASCADE,
    action_name TEXT NOT NULL,
    action_status TEXT DEFAULT 'pending',
    requires_approval INTEGER DEFAULT 0,
    approved INTEGER DEFAULT 0,
    input_json TEXT DEFAULT '{}',
    output_json TEXT DEFAULT '{}',
    error TEXT,
    user_id INTEGER DEFAULT 0,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_operator_actions_run ON operator_actions(operator_run_id);
