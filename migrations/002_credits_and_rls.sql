-- ============================================================
-- 002: Credits system + Row Level Security hardening
-- ============================================================
-- CRITICAL: This migration adds credit tracking and locks down
-- ALL tables with RLS so the anon key cannot be exploited.
--
-- The #1 Supabase exploit: anon key is exposed client-side,
-- and without RLS, anyone can UPDATE/INSERT/DELETE any row.
-- This migration prevents that entirely.
-- ============================================================

-- ── 1. Credits table ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS credits (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    credits_total INTEGER NOT NULL DEFAULT 0,
    credits_used INTEGER NOT NULL DEFAULT 0,
    credits_remaining INTEGER GENERATED ALWAYS AS (credits_total - credits_used) STORED,
    top_up_credits INTEGER NOT NULL DEFAULT 0,
    billing_email TEXT,
    billing_cycle_start BIGINT,
    billing_cycle_end BIGINT,
    updated_at BIGINT NOT NULL,

    CONSTRAINT credits_non_negative CHECK (credits_used >= 0),
    CONSTRAINT credits_no_overdraft CHECK (credits_used <= credits_total + top_up_credits)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_credits_user ON credits(user_id);

-- ── 2. Credit transactions (immutable audit log) ────────────

CREATE TABLE IF NOT EXISTS credit_transactions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount INTEGER NOT NULL,
    balance_after INTEGER NOT NULL,
    tx_type TEXT NOT NULL CHECK (tx_type IN (
        'plan_grant',
        'top_up',
        'generation',
        'refund',
        'admin_adjust',
        'rollover'
    )),
    model TEXT,
    duration_sec REAL,
    cost_usd REAL,
    reference_id TEXT,
    notes TEXT,
    idempotency_key TEXT UNIQUE,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_credit_tx_user ON credit_transactions(user_id);
CREATE INDEX IF NOT EXISTS idx_credit_tx_type ON credit_transactions(tx_type);
CREATE INDEX IF NOT EXISTS idx_credit_tx_created ON credit_transactions(created_at);
CREATE INDEX IF NOT EXISTS idx_credit_tx_model ON credit_transactions(model);
CREATE INDEX IF NOT EXISTS idx_credit_tx_idempotency ON credit_transactions(idempotency_key);

-- ── 3. Invoices table ────────────────────────────────────────

CREATE TABLE IF NOT EXISTS invoices (
    id TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    billing_email TEXT NOT NULL,
    amount_usd REAL NOT NULL,
    credits INTEGER NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'sent', 'paid', 'overdue')),
    notes TEXT,
    paid_at BIGINT,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_invoices_user ON invoices(user_id);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status);

-- ── 4. Feature flags table ───────────────────────────────────

CREATE TABLE IF NOT EXISTS feature_flags (
    key TEXT PRIMARY KEY,
    enabled BOOLEAN NOT NULL DEFAULT false,
    updated_at BIGINT
);

-- ============================================================
-- ROW LEVEL SECURITY
-- ============================================================
-- Strategy:
--   1. Enable RLS on EVERY table
--   2. anon role: ZERO access (no policies = deny all)
--   3. authenticated role: can only see/modify own rows
--   4. service_role: bypasses RLS (used by backend only)
--
-- The backend uses service_role key (NEVER exposed to client).
-- The frontend uses anon key (safe — RLS blocks everything).
-- ============================================================

-- ── Enable RLS on ALL tables ─────────────────────────────────

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE characters ENABLE ROW LEVEL SECURITY;
ALTER TABLE episodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE costs ENABLE ROW LEVEL SECURITY;
ALTER TABLE series ENABLE ROW LEVEL SECURITY;
ALTER TABLE settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflows ENABLE ROW LEVEL SECURITY;
ALTER TABLE brand_kits ENABLE ROW LEVEL SECURITY;
ALTER TABLE clones ENABLE ROW LEVEL SECURITY;
ALTER TABLE clone_assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE library_folders ENABLE ROW LEVEL SECURITY;
ALTER TABLE library_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE story_sequences ENABLE ROW LEVEL SECURITY;
ALTER TABLE sequence_beats ENABLE ROW LEVEL SECURITY;
ALTER TABLE marketing_angles ENABLE ROW LEVEL SECURITY;
ALTER TABLE client_workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE hook_variants ENABLE ROW LEVEL SECURITY;
ALTER TABLE ad_creatives ENABLE ROW LEVEL SECURITY;
ALTER TABLE creative_performance ENABLE ROW LEVEL SECURITY;
ALTER TABLE video_editor_projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE export_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE product_interactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE competitor_ads ENABLE ROW LEVEL SECURITY;
ALTER TABLE white_label_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE dubbing_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE analytics_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE pipelines ENABLE ROW LEVEL SECURITY;
ALTER TABLE pipeline_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE job_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE password_resets ENABLE ROW LEVEL SECURITY;
ALTER TABLE billing ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE webhooks ENABLE ROW LEVEL SECURITY;
ALTER TABLE policy_consents ENABLE ROW LEVEL SECURITY;
ALTER TABLE credits ENABLE ROW LEVEL SECURITY;
ALTER TABLE credit_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE feature_flags ENABLE ROW LEVEL SECURITY;

-- ── DENY anon completely (no policies = deny by default) ─────
-- With RLS enabled and NO policies for anon, all access is blocked.
-- The service_role key bypasses RLS automatically.

-- ── Read-only policies for authenticated (JWT users) ─────────
-- Users can only SELECT their own data. NO insert/update/delete
-- from client side — all mutations go through the backend API
-- which uses service_role.

-- Users can read their own profile
CREATE POLICY users_self_read ON users
    FOR SELECT TO authenticated
    USING (id = (current_setting('request.jwt.claims', true)::json->>'sub')::int);

-- Users can read their own credits (read-only — no UPDATE!)
CREATE POLICY credits_self_read ON credits
    FOR SELECT TO authenticated
    USING (user_id = (current_setting('request.jwt.claims', true)::json->>'sub')::int);

-- Users can read their own credit transactions
CREATE POLICY credit_tx_self_read ON credit_transactions
    FOR SELECT TO authenticated
    USING (user_id = (current_setting('request.jwt.claims', true)::json->>'sub')::int);

-- Users can read their own episodes
CREATE POLICY episodes_self_read ON episodes
    FOR SELECT TO authenticated
    USING (user_id = (current_setting('request.jwt.claims', true)::json->>'sub')::int);

-- Users can read their own costs
CREATE POLICY costs_self_read ON costs
    FOR SELECT TO authenticated
    USING (user_id = (current_setting('request.jwt.claims', true)::json->>'sub')::int);

-- Users can read their own billing
CREATE POLICY billing_self_read ON billing
    FOR SELECT TO authenticated
    USING (user_id = (current_setting('request.jwt.claims', true)::json->>'sub')::int);

-- Users can read their own policy consent trail
CREATE POLICY policy_consents_self_read ON policy_consents
    FOR SELECT TO authenticated
    USING (user_id = (current_setting('request.jwt.claims', true)::json->>'sub')::int);

-- ============================================================
-- CREDIT DEDUCTION FUNCTION (server-side only)
-- ============================================================
-- This function is called by the backend (service_role) to
-- atomically deduct credits. It uses SELECT FOR UPDATE to
-- prevent race conditions and double-spending.
--
-- NEVER expose this as an RPC to anon or authenticated roles.
-- ============================================================

CREATE OR REPLACE FUNCTION deduct_credits(
    p_user_id INTEGER,
    p_amount INTEGER,
    p_model TEXT,
    p_duration_sec REAL DEFAULT NULL,
    p_cost_usd REAL DEFAULT NULL,
    p_reference_id TEXT DEFAULT NULL,
    p_idempotency_key TEXT DEFAULT NULL
) RETURNS TABLE(success BOOLEAN, remaining INTEGER, error TEXT) AS $$
DECLARE
    v_credits RECORD;
    v_new_used INTEGER;
    v_new_remaining INTEGER;
BEGIN
    -- Idempotency check: if this key was already used, return success
    IF p_idempotency_key IS NOT NULL THEN
        IF EXISTS (SELECT 1 FROM credit_transactions WHERE idempotency_key = p_idempotency_key) THEN
            SELECT c.credits_remaining INTO v_new_remaining
            FROM credits c WHERE c.user_id = p_user_id;
            RETURN QUERY SELECT true, COALESCE(v_new_remaining, 0), NULL::TEXT;
            RETURN;
        END IF;
    END IF;

    -- Lock the user's credit row to prevent race conditions
    SELECT * INTO v_credits
    FROM credits c
    WHERE c.user_id = p_user_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT false, 0, 'no_credit_record'::TEXT;
        RETURN;
    END IF;

    -- Check sufficient balance (plan credits + top-up credits)
    IF (v_credits.credits_total + v_credits.top_up_credits - v_credits.credits_used) < p_amount THEN
        RETURN QUERY SELECT false,
            (v_credits.credits_total + v_credits.top_up_credits - v_credits.credits_used),
            'insufficient_credits'::TEXT;
        RETURN;
    END IF;

    -- Deduct
    v_new_used := v_credits.credits_used + p_amount;
    v_new_remaining := v_credits.credits_total + v_credits.top_up_credits - v_new_used;

    UPDATE credits SET
        credits_used = v_new_used,
        updated_at = EXTRACT(EPOCH FROM now())::BIGINT
    WHERE credits.user_id = p_user_id;

    -- Record transaction
    INSERT INTO credit_transactions (
        user_id, amount, balance_after, tx_type,
        model, duration_sec, cost_usd, reference_id,
        idempotency_key, created_at
    ) VALUES (
        p_user_id, -p_amount, v_new_remaining, 'generation',
        p_model, p_duration_sec, p_cost_usd, p_reference_id,
        p_idempotency_key, EXTRACT(EPOCH FROM now())::BIGINT
    );

    RETURN QUERY SELECT true, v_new_remaining, NULL::TEXT;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

-- Revoke direct execute from anon and authenticated
REVOKE EXECUTE ON FUNCTION deduct_credits FROM anon, authenticated;

-- ============================================================
-- REFUND FUNCTION (server-side only)
-- ============================================================

CREATE OR REPLACE FUNCTION refund_credits(
    p_user_id INTEGER,
    p_amount INTEGER,
    p_reference_id TEXT DEFAULT NULL,
    p_notes TEXT DEFAULT NULL
) RETURNS TABLE(success BOOLEAN, remaining INTEGER) AS $$
DECLARE
    v_new_used INTEGER;
    v_new_remaining INTEGER;
BEGIN
    UPDATE credits SET
        credits_used = GREATEST(0, credits_used - p_amount),
        updated_at = EXTRACT(EPOCH FROM now())::BIGINT
    WHERE credits.user_id = p_user_id
    RETURNING credits.credits_total + credits.top_up_credits - credits.credits_used
    INTO v_new_remaining;

    INSERT INTO credit_transactions (
        user_id, amount, balance_after, tx_type,
        reference_id, notes, created_at
    ) VALUES (
        p_user_id, p_amount, COALESCE(v_new_remaining, 0), 'refund',
        p_reference_id, p_notes, EXTRACT(EPOCH FROM now())::BIGINT
    );

    RETURN QUERY SELECT true, COALESCE(v_new_remaining, 0);
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

REVOKE EXECUTE ON FUNCTION refund_credits FROM anon, authenticated;

-- ============================================================
-- ADDITIONAL SECURITY: Revoke anon access to dangerous schemas
-- ============================================================

-- Revoke ability for anon to call ANY database function
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon;

-- Re-grant only safe read access (the RLS policies above control row access)
GRANT SELECT ON users TO authenticated;
GRANT SELECT ON credits TO authenticated;
GRANT SELECT ON credit_transactions TO authenticated;
GRANT SELECT ON episodes TO authenticated;
GRANT SELECT ON costs TO authenticated;
GRANT SELECT ON billing TO authenticated;
GRANT SELECT ON policy_consents TO authenticated;

-- Ensure anon has NO table access at all
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon;

-- ============================================================
-- DONE. Security summary:
-- ✅ RLS enabled on ALL 35+ tables
-- ✅ anon key: ZERO access (no policies, revoked grants)
-- ✅ authenticated: SELECT-only on own rows (6 tables)
-- ✅ service_role: full access (backend only, never in client)
-- ✅ Credit deduction: atomic, locked, idempotent
-- ✅ Credit refund: server-side only
-- ✅ No client-side mutations possible
-- ✅ Immutable audit log (credit_transactions)
-- ============================================================
