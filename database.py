"""Database layer for Drama Studio — SQLite (local) or PostgreSQL (production).

When DATABASE_URL env var is set, uses PostgreSQL (Supabase).
Otherwise falls back to local SQLite file.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from auth import current_user_id
from paths import DB_PATH

DATABASE_URL = os.environ.get("DATABASE_URL")
_USE_PG = bool(DATABASE_URL)
_IS_PROD = bool(
    os.environ.get("RAILWAY_ENVIRONMENT")
    or os.environ.get("FLY_APP_NAME")
    or os.environ.get("RENDER")
)
if _IS_PROD and not _USE_PG:
    raise RuntimeError(
        "DATABASE_URL is required in production — SQLite fallback is disabled."
    )

def _pg_escape_bare_percent(sql: str) -> str:
    """psycopg2 treats ``%`` as formatting; double any ``%`` that is not ``%s``."""
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        if sql[i] == "%":
            if i + 1 < n and sql[i + 1] == "s":
                out.append("%s")
                i += 2
            else:
                out.append("%%")
                i += 1
        else:
            out.append(sql[i])
            i += 1
    return "".join(out)


if _USE_PG:
    import psycopg2
    import psycopg2.extras

    def _pg_dsn() -> str:
        """Negotiate TLS without requiring it, so a plain local server also works.

        ``prefer`` uses SSL when the server offers it (Supabase, Railway, RDS)
        and falls back to plaintext for servers with SSL disabled. Forcing
        ``require`` made those fail at boot with "server does not support SSL".
        An explicit ``sslmode`` in DATABASE_URL is left untouched.
        """
        url = DATABASE_URL or ""
        if url and "sslmode=" not in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}sslmode=prefer"
        return url

    class _DictRow(dict):
        """Dict that also supports integer indexing like sqlite3.Row."""

        def __init__(self, d):
            super().__init__(d)
            self._values = list(d.values())

        def __getitem__(self, key):
            if isinstance(key, int):
                return self._values[key]
            return super().__getitem__(key)

    class _PgConn:
        """Wrapper that makes psycopg2 behave like sqlite3.Connection for our code.

        Supports: execute(), fetchone(), fetchall(), lastrowid,
        context manager (with conn() as c: ...), and dict-like rows.
        """

        def __init__(self):
            self._connect()
            self._cur = None
            self._lastrowid = None

        def _connect(self) -> None:
            self._conn = psycopg2.connect(_pg_dsn())
            self._conn.autocommit = False

        def _reconnect(self) -> None:
            try:
                if self._conn and not self._conn.closed:
                    self._conn.close()
            except Exception:
                pass
            self._connect()
            self._cur = None
            self._lastrowid = None

        def execute(self, sql, params=None):
            sql = _pg_adapt(sql)
            last_exc = None
            for attempt in range(2):
                try:
                    cur = self._conn.cursor(
                        cursor_factory=psycopg2.extras.RealDictCursor)
                    cur.execute(sql, params or ())
                    self._cur = cur
                    # Extract lastrowid from RETURNING clause
                    if "RETURNING" in sql.upper() and cur.description:
                        try:
                            row = cur.fetchone()
                            self._lastrowid = row.get("id") if row else None
                        except Exception:
                            self._lastrowid = None
                    return self
                except psycopg2.OperationalError as exc:
                    last_exc = exc
                    if attempt == 0:
                        self._reconnect()
                        continue
                    raise
            if last_exc:
                raise last_exc
            return self

        def executescript(self, sql):
            """Run multiple statements (for migrations)."""
            cur = self._conn.cursor()
            cur.execute(sql)
            self._cur = cur
            return self

        def fetchone(self):
            if self._cur:
                row = self._cur.fetchone()
                return _DictRow(row) if row else None
            return None

        def fetchall(self):
            if self._cur:
                return [_DictRow(r) for r in self._cur.fetchall()]
            return []

        def __iter__(self):
            """Support `for row in c.execute(...)` like sqlite3.Cursor."""
            if not self._cur:
                return iter(())
            return (_DictRow(r) for r in self._cur.fetchall())

        def executemany(self, sql, params_seq):
            sql = _pg_adapt(sql)
            last_exc = None
            for attempt in range(2):
                try:
                    cur = self._conn.cursor()
                    cur.executemany(sql, params_seq or [])
                    self._cur = cur
                    return self
                except psycopg2.OperationalError as exc:
                    last_exc = exc
                    if attempt == 0:
                        self._reconnect()
                        continue
                    raise
            if last_exc:
                raise last_exc
            return self

        @property
        def lastrowid(self):
            return self._lastrowid

        @property
        def rowcount(self):
            if self._cur is not None:
                return self._cur.rowcount or 0
            return 0

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            try:
                if exc_type:
                    try:
                        self._conn.rollback()
                    except (psycopg2.InterfaceError, psycopg2.OperationalError):
                        pass
                else:
                    try:
                        self._conn.commit()
                    except (psycopg2.InterfaceError, psycopg2.OperationalError):
                        pass
            finally:
                try:
                    self._conn.close()
                except Exception:
                    pass
            return False

        def __getitem__(self, key):
            return None

    def _pg_adapt(sql: str) -> str:
        """Adapt SQLite-style SQL to PostgreSQL."""
        # Replace ? placeholders with %s
        sql = sql.replace("?", "%s")
        # AUTOINCREMENT -> SERIAL handled in migration, skip here
        # ON CONFLICT for upserts
        sql = sql.replace("ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value")
        # INSERT ... RETURNING id for lastrowid support (settings has no id column)
        upper = sql.strip().upper()
        if upper.startswith("INSERT") and "RETURNING" not in upper:
            if " INTO SETTINGS " not in upper:
                sql = sql.rstrip().rstrip(";") + " RETURNING id"
        return _pg_escape_bare_percent(sql)

    def conn():
        return _PgConn()

else:
    def conn() -> sqlite3.Connection:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(DB_PATH), timeout=30.0)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA journal_mode = WAL")
        c.execute("PRAGMA busy_timeout = 5000")
        c.execute("PRAGMA synchronous = NORMAL")
        return c


def init_db() -> None:
    if _USE_PG:
        _init_pg()
    else:
        _init_sqlite()
    import logging
    _log = logging.getLogger("drama_studio")
    for fn in (
        ensure_scraped_content_media_columns,
        ensure_scheduled_jobs_table,
        ensure_notification_channels_table,
        ensure_episode_feedback_table,
        ensure_social_refund_promotion_columns,
        ensure_seedance_user_styles_table,
        ensure_seedance_user_formats_table,
        ensure_onboarding_company_kb_columns,
        ensure_sales_alerts_sent_table,
        ensure_white_label_domain_columns,
        _ensure_admin_control_schema,
    ):
        try:
            fn()
        except Exception as exc:
            _log.warning("init_db: %s failed: %s", fn.__name__, exc)


def check_db_connection() -> dict[str, Any]:
    """Lightweight DB ping for /api/health and deploy diagnostics."""
    backend = "postgresql" if _USE_PG else "sqlite"
    try:
        with conn() as c:
            row = c.execute("SELECT 1").fetchone()
        ok = row is not None
        return {"ok": ok, "backend": backend}
    except Exception as exc:
        return {"ok": False, "backend": backend, "error": str(exc)[:200]}


def _adapt_sqlite_migration_for_pg(sql: str) -> str:
    """Convert SQLite migration DDL to PostgreSQL-safe SQL."""
    import re
    sql = re.sub(
        r"\bid\s+INTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b",
        "id SERIAL PRIMARY KEY",
        sql,
        flags=re.IGNORECASE,
    )
    return sql


_SUPABASE_ROLES = ("authenticated", "anon", "service_role")


def _has_supabase_roles(cur) -> bool:
    """True on Supabase, where the JWT roles the migrations grant to exist."""
    cur.execute(
        "SELECT count(*) FROM pg_roles WHERE rolname = ANY(%s)",
        (list(_SUPABASE_ROLES),),
    )
    return cur.fetchone()[0] == len(_SUPABASE_ROLES)


def _strip_supabase_grants(sql: str) -> str:
    """Drop policy and grant statements aimed at Supabase's built-in roles.

    Those roles, and the JWTs that make the policies meaningful, only exist on
    Supabase. A plain Postgres server aborts the whole migration with
    ``role "authenticated" does not exist``, so the app cannot boot at all.
    RLS is still enabled afterwards; with no policies and an owner connection
    it changes nothing for this single-tenant app.
    """
    sql = re.sub(r"CREATE\s+POLICY[\s\S]*?;\s*", "", sql, flags=re.IGNORECASE)
    sql = re.sub(
        r"(?im)^[ \t]*(?:GRANT|REVOKE)\b[^;\n]*\b(?:anon|authenticated|service_role)\b[^;\n]*;[ \t]*$",
        "",
        sql,
    )
    return sql


def _pg_privilege_hint(exc: Exception) -> str:
    """Explain the GRANT a read-only DATABASE_URL role needs, without the password."""
    role = ""
    try:
        from urllib.parse import urlsplit

        role = urlsplit(DATABASE_URL or "").username or ""
    except ValueError:
        role = ""
    who = f'role "{role}"' if role else "the DATABASE_URL role"
    target = role or "app_role"
    diag = getattr(exc, "diag", None)
    detail = " ".join((getattr(diag, "message_primary", None) or str(exc)).split())
    return (
        f"{who} cannot create objects in this database ({detail}). The app owns its "
        "schema on first boot. Grant CREATE on the schema it uses, for example "
        f'GRANT CREATE ON SCHEMA public TO "{target}"; then restart, or point '
        "DATABASE_URL at a role that owns the schema."
    )


def _init_pg() -> None:
    """Run PostgreSQL migrations from migrations/*.sql in sorted order.

    Skips when schema is already provisioned (e.g. via `supabase db push`).
    Everything commits in one transaction, so a failure leaves no half schema.
    """
    migrations_dir = Path(__file__).parent / "migrations"
    files = sorted(migrations_dir.glob("*.sql"))
    if not files:
        return
    c = psycopg2.connect(_pg_dsn())
    try:
        cur = c.cursor()
        cur.execute("SELECT to_regclass('public.users')")
        if cur.fetchone()[0]:
            return
        supabase = _has_supabase_roles(cur)
        try:
            for migration_path in files:
                sql = migration_path.read_text()
                if not supabase:
                    sql = _strip_supabase_grants(sql)
                cur.execute(_adapt_sqlite_migration_for_pg(sql))
            c.commit()
        except psycopg2.errors.InsufficientPrivilege as exc:
            c.rollback()
            raise RuntimeError(_pg_privilege_hint(exc)) from None
    finally:
        c.close()


def _init_sqlite() -> None:
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS characters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT,
            reference_image_path TEXT,
            voice_id TEXT,
            cantina_url TEXT,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS episodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            config_json TEXT NOT NULL,
            status TEXT DEFAULT 'draft',
            output_path TEXT,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            episode_id INTEGER,
            stage TEXT,
            status TEXT,
            log TEXT,
            updated_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS costs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            episode_id INTEGER,
            user_id INTEGER DEFAULT 0,
            provider TEXT,
            item TEXT,
            units REAL,
            unit_label TEXT,
            cost_usd REAL,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS series (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT,
            slot1_char_id INTEGER, slot2_char_id INTEGER,
            slot3_char_id INTEGER, slot4_char_id INTEGER,
            episode_count INTEGER DEFAULT 0,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE TABLE IF NOT EXISTS workflows (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            studio TEXT NOT NULL,
            preset_id TEXT,
            config_json TEXT NOT NULL,
            steps_json TEXT DEFAULT '[]',
            thumbnail_path TEXT,
            use_count INTEGER DEFAULT 0,
            created_at INTEGER,
            updated_at INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_workflows_studio ON workflows(studio);
        CREATE TABLE IF NOT EXISTS brand_kits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            colors_json TEXT,
            fonts_json TEXT,
            voice_traits TEXT,
            tone_of_voice TEXT,
            target_audience TEXT,
            do_say TEXT,
            dont_say TEXT,
            logo_path TEXT,
            is_active INTEGER DEFAULT 0,
            created_at INTEGER,
            updated_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS clones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            style_notes TEXT,
            voice_id TEXT,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS clone_assets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            clone_id INTEGER NOT NULL,
            asset_type TEXT NOT NULL,
            file_path TEXT NOT NULL,
            created_at INTEGER,
            FOREIGN KEY (clone_id) REFERENCES clones(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_clone_assets_clone ON clone_assets(clone_id);
        CREATE TABLE IF NOT EXISTS library_folders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            cover_image_id INTEGER,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS library_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            folder_id INTEGER,
            filename TEXT NOT NULL,
            file_path TEXT NOT NULL,
            prompt TEXT,
            width INTEGER,
            height INTEGER,
            source TEXT DEFAULT 'upload',
            episode_id INTEGER,
            created_at INTEGER,
            FOREIGN KEY (folder_id) REFERENCES library_folders(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_lib_images_folder ON library_images(folder_id);
        CREATE TABLE IF NOT EXISTS story_sequences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            folder_id INTEGER,
            status TEXT DEFAULT 'draft',
            created_at INTEGER,
            FOREIGN KEY (folder_id) REFERENCES library_folders(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS sequence_beats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sequence_id INTEGER NOT NULL,
            position INTEGER NOT NULL,
            image_id INTEGER,
            prompt TEXT,
            caption TEXT,
            notes TEXT,
            created_at INTEGER,
            FOREIGN KEY (sequence_id) REFERENCES story_sequences(id) ON DELETE CASCADE,
            FOREIGN KEY (image_id) REFERENCES library_images(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_seq_beats ON sequence_beats(sequence_id, position);
        CREATE TABLE IF NOT EXISTS marketing_angles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_name TEXT NOT NULL,
            product_description TEXT,
            target_audience TEXT,
            analysis_json TEXT,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS client_workspaces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            logo_url TEXT,
            brand_colors TEXT,
            brand_fonts TEXT,
            brand_voice TEXT,
            website_url TEXT,
            notes TEXT,
            created_at INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_client_slug ON client_workspaces(slug);
        CREATE TABLE IF NOT EXISTS hook_variants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER,
            product_name TEXT NOT NULL,
            original_script TEXT NOT NULL,
            hooks_json TEXT,
            avatar_configs_json TEXT,
            status TEXT DEFAULT 'draft',
            created_at INTEGER,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_hook_client ON hook_variants(client_id);
        CREATE TABLE IF NOT EXISTS ad_creatives (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER,
            hook_variant_id INTEGER,
            name TEXT NOT NULL,
            platform TEXT DEFAULT 'meta',
            format TEXT DEFAULT '9:16',
            caption_style TEXT DEFAULT 'tiktok_bounce',
            video_path TEXT,
            thumbnail_path TEXT,
            script TEXT,
            hook_text TEXT,
            cta_text TEXT,
            status TEXT DEFAULT 'draft',
            meta_ad_id TEXT,
            created_at INTEGER,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE SET NULL,
            FOREIGN KEY (hook_variant_id) REFERENCES hook_variants(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_creative_client ON ad_creatives(client_id);
        CREATE TABLE IF NOT EXISTS creative_performance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creative_id INTEGER NOT NULL,
            platform TEXT DEFAULT 'meta',
            impressions INTEGER DEFAULT 0,
            clicks INTEGER DEFAULT 0,
            ctr REAL DEFAULT 0,
            cpa REAL DEFAULT 0,
            roas REAL DEFAULT 0,
            spend REAL DEFAULT 0,
            conversions INTEGER DEFAULT 0,
            recorded_at INTEGER,
            FOREIGN KEY (creative_id) REFERENCES ad_creatives(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_perf_creative ON creative_performance(creative_id);
        CREATE TABLE IF NOT EXISTS video_editor_projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER,
            name TEXT NOT NULL,
            timeline_json TEXT DEFAULT '[]',
            resolution_w INTEGER DEFAULT 720,
            resolution_h INTEGER DEFAULT 1280,
            fps INTEGER DEFAULT 30,
            duration_s REAL DEFAULT 0,
            output_path TEXT,
            status TEXT DEFAULT 'editing',
            created_at INTEGER,
            updated_at INTEGER,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS export_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creative_id INTEGER,
            client_id INTEGER,
            platform TEXT NOT NULL,
            format TEXT NOT NULL,
            aspect_ratio TEXT DEFAULT '9:16',
            max_duration_s INTEGER,
            max_file_mb INTEGER,
            output_path TEXT,
            status TEXT DEFAULT 'pending',
            error TEXT,
            created_at INTEGER,
            FOREIGN KEY (creative_id) REFERENCES ad_creatives(id) ON DELETE CASCADE,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_export_creative ON export_jobs(creative_id);
        CREATE TABLE IF NOT EXISTS team_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            role TEXT DEFAULT 'viewer',
            avatar_url TEXT,
            active INTEGER DEFAULT 1,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS approval_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creative_id INTEGER NOT NULL,
            requester_id INTEGER,
            reviewer_id INTEGER,
            status TEXT DEFAULT 'pending',
            note TEXT,
            decision_note TEXT,
            created_at INTEGER,
            decided_at INTEGER,
            FOREIGN KEY (creative_id) REFERENCES ad_creatives(id) ON DELETE CASCADE,
            FOREIGN KEY (requester_id) REFERENCES team_members(id) ON DELETE SET NULL,
            FOREIGN KEY (reviewer_id) REFERENCES team_members(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_approval_creative ON approval_requests(creative_id);
        CREATE INDEX IF NOT EXISTS idx_approval_status ON approval_requests(status);
        CREATE TABLE IF NOT EXISTS product_interactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER,
            product_name TEXT NOT NULL,
            product_ref_image TEXT,
            avatar_ref_image TEXT,
            interaction_type TEXT DEFAULT 'hold',
            prompt_override TEXT,
            output_video TEXT,
            output_thumbnail TEXT,
            status TEXT DEFAULT 'draft',
            created_at INTEGER,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS competitor_ads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER,
            competitor_name TEXT NOT NULL,
            platform TEXT DEFAULT 'meta',
            ad_id TEXT,
            page_id TEXT,
            page_name TEXT,
            ad_url TEXT,
            landing_url TEXT,
            ad_snapshot_url TEXT,
            hook_text TEXT,
            script_text TEXT,
            media_type TEXT DEFAULT 'video',
            cta_text TEXT,
            duration_s REAL,
            estimated_spend TEXT,
            raw_json TEXT,
            analysis_json TEXT,
            media_url TEXT,
            video_url TEXT,
            thumbnail_url TEXT,
            thumbnail_path TEXT,
            user_id INTEGER NOT NULL DEFAULT 0,
            scraped_at INTEGER,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_competitor_client ON competitor_ads(client_id);
        CREATE INDEX IF NOT EXISTS idx_competitor_ads_ad_id ON competitor_ads(ad_id);
        CREATE TABLE IF NOT EXISTS scraped_content (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            client_id INTEGER,
            platform TEXT DEFAULT 'instagram',
            source_url TEXT,
            video_url TEXT,
            media_url TEXT,
            media_mime TEXT,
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
        CREATE INDEX IF NOT EXISTS idx_scraped_content_client ON scraped_content(client_id);
        CREATE INDEX IF NOT EXISTS idx_scraped_content_status ON scraped_content(status);
        CREATE TABLE IF NOT EXISTS white_label_configs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER NOT NULL UNIQUE,
            brand_name TEXT NOT NULL,
            logo_url TEXT,
            primary_color TEXT DEFAULT '#667eea',
            secondary_color TEXT DEFAULT '#764ba2',
            custom_domain TEXT,
            billing_plan TEXT DEFAULT 'starter',
            billing_amount REAL DEFAULT 0,
            billing_currency TEXT DEFAULT 'USD',
            billing_interval TEXT DEFAULT 'monthly',
            features_json TEXT DEFAULT '{}',
            active INTEGER DEFAULT 1,
            created_at INTEGER,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS dubbing_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creative_id INTEGER,
            source_lang TEXT DEFAULT 'en',
            target_lang TEXT NOT NULL,
            voice_id TEXT,
            input_video TEXT,
            output_video TEXT,
            transcript TEXT,
            translated_text TEXT,
            status TEXT DEFAULT 'pending',
            error TEXT,
            created_at INTEGER,
            FOREIGN KEY (creative_id) REFERENCES ad_creatives(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_dubbing_creative ON dubbing_jobs(creative_id);
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            name TEXT NOT NULL DEFAULT '',
            plan TEXT DEFAULT 'free',
            usage_json TEXT DEFAULT '{}',
            created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS analytics_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            event_name TEXT NOT NULL,
            page TEXT,
            feature TEXT,
            metadata_json TEXT DEFAULT '{}',
            duration_ms INTEGER DEFAULT 0,
            user_agent TEXT,
            ip TEXT,
            created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_analytics_session ON analytics_events(session_id);
        CREATE INDEX IF NOT EXISTS idx_analytics_type ON analytics_events(event_type);
        CREATE INDEX IF NOT EXISTS idx_analytics_created ON analytics_events(created_at);
        CREATE INDEX IF NOT EXISTS idx_analytics_feature ON analytics_events(feature);
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            resource_type TEXT NOT NULL,
            resource_id INTEGER,
            metadata_json TEXT DEFAULT '{}',
            ip TEXT,
            created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_logs(user_id);
        CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs(action);
        CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);
        CREATE TABLE IF NOT EXISTS webhooks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            url TEXT NOT NULL,
            events TEXT NOT NULL DEFAULT '*',
            secret TEXT NOT NULL,
            active INTEGER DEFAULT 1,
            last_triggered_at INTEGER,
            last_status INTEGER,
            created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_webhooks_user ON webhooks(user_id);
        CREATE TABLE IF NOT EXISTS pipelines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            graph_json TEXT NOT NULL,
            is_template INTEGER DEFAULT 0,
            created_at INTEGER,
            updated_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS pipeline_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pipeline_id INTEGER NOT NULL,
            status TEXT DEFAULT 'pending',
            progress_json TEXT DEFAULT '{}',
            result_json TEXT DEFAULT '{}',
            error TEXT,
            started_at INTEGER,
            finished_at INTEGER,
            created_at INTEGER,
            FOREIGN KEY (pipeline_id) REFERENCES pipelines(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_pipeline_runs_pid ON pipeline_runs(pipeline_id);
        CREATE TABLE IF NOT EXISTS workflow_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workflow_id INTEGER NOT NULL,
            episode_id INTEGER,
            status TEXT DEFAULT 'pending',
            input_json TEXT DEFAULT '{}',
            output_json TEXT DEFAULT '{}',
            error TEXT,
            user_id INTEGER DEFAULT 0,
            created_at INTEGER NOT NULL,
            finished_at INTEGER,
            FOREIGN KEY (workflow_id) REFERENCES workflows(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_workflow_runs_wid ON workflow_runs(workflow_id);
        CREATE TABLE IF NOT EXISTS operator_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prompt TEXT NOT NULL,
            action_name TEXT,
            status TEXT DEFAULT 'pending',
            requires_approval INTEGER DEFAULT 0,
            approved_at INTEGER,
            plan_json TEXT DEFAULT '{}',
            result_json TEXT DEFAULT '{}',
            error TEXT,
            user_id INTEGER DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_operator_runs_user ON operator_runs(user_id);
        CREATE TABLE IF NOT EXISTS operator_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            operator_run_id INTEGER NOT NULL,
            action_name TEXT NOT NULL,
            action_status TEXT DEFAULT 'pending',
            requires_approval INTEGER DEFAULT 0,
            approved INTEGER DEFAULT 0,
            input_json TEXT DEFAULT '{}',
            output_json TEXT DEFAULT '{}',
            error TEXT,
            user_id INTEGER DEFAULT 0,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (operator_run_id) REFERENCES operator_runs(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_operator_actions_run ON operator_actions(operator_run_id);
        CREATE TABLE IF NOT EXISTS job_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_type TEXT NOT NULL,
            payload_json TEXT DEFAULT '{}',
            user_id INTEGER DEFAULT 0,
            priority INTEGER DEFAULT 0,
            status TEXT DEFAULT 'pending',
            attempts INTEGER DEFAULT 0,
            error TEXT,
            result_json TEXT DEFAULT '{}',
            run_after INTEGER,
            created_at INTEGER NOT NULL,
            started_at INTEGER,
            completed_at INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_jobq_status ON job_queue(status, run_after);
        CREATE INDEX IF NOT EXISTS idx_jobq_type ON job_queue(job_type);
        CREATE TABLE IF NOT EXISTS scheduled_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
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
            last_run_at INTEGER,
            next_run_at INTEGER,
            last_error TEXT,
            created_at INTEGER,
            updated_at INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_scheduled_jobs_next ON scheduled_jobs(enabled, next_run_at);
        CREATE INDEX IF NOT EXISTS idx_scheduled_jobs_user ON scheduled_jobs(user_id);
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT NOT NULL UNIQUE,
            expires_at INTEGER NOT NULL,
            used INTEGER DEFAULT 0,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_pw_reset_token ON password_resets(token);
        CREATE TABLE IF NOT EXISTS billing (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            stripe_customer_id TEXT,
            stripe_subscription_id TEXT,
            plan TEXT DEFAULT 'free',
            status TEXT DEFAULT 'active',
            current_period_start INTEGER,
            current_period_end INTEGER,
            usage_json TEXT DEFAULT '{}',
            created_at INTEGER NOT NULL,
            updated_at INTEGER,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_billing_user ON billing(user_id);
        CREATE INDEX IF NOT EXISTS idx_billing_stripe ON billing(stripe_customer_id);
        CREATE TABLE IF NOT EXISTS policy_consents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            accepted_tos INTEGER NOT NULL DEFAULT 0,
            accepted_privacy INTEGER NOT NULL DEFAULT 0,
            accepted_no_refund INTEGER NOT NULL DEFAULT 0,
            tos_version TEXT NOT NULL,
            privacy_version TEXT NOT NULL,
            refund_version TEXT,
            consented_at INTEGER NOT NULL,
            request_meta_json TEXT DEFAULT '{}',
            created_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_policy_consents_user ON policy_consents(user_id);
        CREATE INDEX IF NOT EXISTS idx_policy_consents_event ON policy_consents(event_type, created_at);
        CREATE TABLE IF NOT EXISTS winning_ads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            client_id INTEGER,
            source_type TEXT NOT NULL,
            source_id INTEGER,
            episode_id INTEGER,
            creative_id INTEGER,
            variant_parent_id INTEGER,
            title TEXT NOT NULL,
            hook_text TEXT,
            script_text TEXT,
            angle TEXT,
            format TEXT,
            mark_reason TEXT DEFAULT 'manual',
            winning_score REAL DEFAULT 0,
            creative_score_json TEXT DEFAULT '{}',
            performance_json TEXT DEFAULT '{}',
            config_json TEXT DEFAULT '{}',
            notes TEXT,
            created_at INTEGER NOT NULL,
            updated_at INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_winning_ads_user ON winning_ads(user_id);
        CREATE INDEX IF NOT EXISTS idx_winning_ads_source ON winning_ads(source_type, source_id);
        CREATE TABLE IF NOT EXISTS winning_ad_variants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            winning_ad_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL DEFAULT 0,
            variant_type TEXT NOT NULL,
            dimension_value TEXT,
            concept_json TEXT DEFAULT '{}',
            hook_variant_id INTEGER,
            episode_id INTEGER,
            creative_id INTEGER,
            status TEXT DEFAULT 'preview',
            created_at INTEGER NOT NULL,
            FOREIGN KEY (winning_ad_id) REFERENCES winning_ads(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_winning_variants_ad ON winning_ad_variants(winning_ad_id);
        CREATE TABLE IF NOT EXISTS credits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            credits_total INTEGER NOT NULL DEFAULT 0,
            credits_used INTEGER NOT NULL DEFAULT 0,
            top_up_credits INTEGER NOT NULL DEFAULT 0,
            billing_email TEXT,
            billing_cycle_start INTEGER,
            billing_cycle_end INTEGER,
            updated_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_credits_user ON credits(user_id);
        CREATE TABLE IF NOT EXISTS credit_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            balance_after INTEGER NOT NULL,
            tx_type TEXT NOT NULL,
            model TEXT,
            duration_sec REAL,
            cost_usd REAL,
            reference_id TEXT,
            notes TEXT,
            idempotency_key TEXT UNIQUE,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_credit_tx_user ON credit_transactions(user_id);
        CREATE TABLE IF NOT EXISTS social_refund_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            platform TEXT NOT NULL,
            post_url TEXT NOT NULL,
            screenshot_url TEXT,
            claimed_views INTEGER NOT NULL DEFAULT 0,
            verified_views INTEGER,
            status TEXT NOT NULL DEFAULT 'pending',
            admin_notes TEXT,
            billing_period TEXT NOT NULL,
            refund_percent INTEGER NOT NULL DEFAULT 0,
            refund_credits_granted INTEGER NOT NULL DEFAULT 0,
            promotes_infinite_ugc INTEGER NOT NULL DEFAULT 0,
            promotion_notes TEXT,
            created_at INTEGER NOT NULL,
            reviewed_at INTEGER,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_social_refund_user ON social_refund_submissions(user_id);
        CREATE INDEX IF NOT EXISTS idx_social_refund_status ON social_refund_submissions(status);
        CREATE TABLE IF NOT EXISTS referral_codes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            code TEXT NOT NULL UNIQUE,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_referral_codes_code ON referral_codes(code);
        CREATE TABLE IF NOT EXISTS referrals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            referrer_id INTEGER NOT NULL,
            referee_id INTEGER NOT NULL UNIQUE,
            code TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            stripe_checkout_session_id TEXT,
            created_at INTEGER NOT NULL,
            qualified_at INTEGER,
            rewarded_at INTEGER,
            FOREIGN KEY (referrer_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (referee_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_referrals_referrer ON referrals(referrer_id);
        CREATE INDEX IF NOT EXISTS idx_referrals_status ON referrals(status);
        CREATE TABLE IF NOT EXISTS invoices (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            billing_email TEXT NOT NULL,
            amount_usd REAL NOT NULL,
            credits INTEGER NOT NULL,
            period_start TEXT NOT NULL,
            period_end TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            notes TEXT,
            paid_at INTEGER,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_invoices_user ON invoices(user_id);
        CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status);
        CREATE TABLE IF NOT EXISTS sales_alerts_sent (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            threshold_usd REAL NOT NULL DEFAULT 0,
            alert_type TEXT NOT NULL DEFAULT 'spend',
            lifetime_usd REAL NOT NULL DEFAULT 0,
            month_usd REAL NOT NULL DEFAULT 0,
            message_preview TEXT,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_sales_alerts_user_type_threshold
            ON sales_alerts_sent(user_id, alert_type, threshold_usd);
        CREATE INDEX IF NOT EXISTS idx_sales_alerts_created ON sales_alerts_sent(created_at);
        CREATE TABLE IF NOT EXISTS ugc_batch_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            name TEXT NOT NULL,
            ideas_json TEXT NOT NULL,
            variations_per_idea INTEGER NOT NULL DEFAULT 1,
            avatar_style TEXT DEFAULT 'ugc_talking_head',
            status TEXT NOT NULL DEFAULT 'queued',
            progress_json TEXT DEFAULT '{}',
            results_json TEXT DEFAULT '[]',
            error TEXT,
            created_at INTEGER NOT NULL,
            updated_at INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_ugc_batch_user ON ugc_batch_jobs(user_id);
        CREATE INDEX IF NOT EXISTS idx_ugc_batch_status ON ugc_batch_jobs(status);
        CREATE TABLE IF NOT EXISTS brand_niches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            client_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            tone TEXT,
            content_style TEXT,
            vocabulary TEXT,
            example_hooks TEXT,
            notes TEXT,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_brand_niches_client ON brand_niches(client_id);
        CREATE TABLE IF NOT EXISTS brand_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            client_id INTEGER NOT NULL,
            rule_type TEXT DEFAULT 'general',
            content TEXT NOT NULL,
            priority INTEGER DEFAULT 0,
            active INTEGER DEFAULT 1,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_brand_rules_client ON brand_rules(client_id);
        CREATE TABLE IF NOT EXISTS generated_scripts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            client_id INTEGER NOT NULL,
            scraped_content_id INTEGER,
            title TEXT NOT NULL,
            script_text TEXT,
            hook_text TEXT,
            angle TEXT,
            status TEXT DEFAULT 'draft',
            source TEXT DEFAULT 'manual',
            raw_json TEXT DEFAULT '{}',
            created_at INTEGER NOT NULL,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE CASCADE,
            FOREIGN KEY (scraped_content_id) REFERENCES scraped_content(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_generated_scripts_client ON generated_scripts(client_id);
        CREATE TABLE IF NOT EXISTS broll_clips (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            client_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            file_path TEXT,
            tags TEXT,
            duration_s REAL,
            status TEXT DEFAULT 'active',
            created_at INTEGER NOT NULL,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_broll_clips_client ON broll_clips(client_id);
        CREATE TABLE IF NOT EXISTS seedance_user_styles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            name TEXT NOT NULL,
            description TEXT,
            ref TEXT,
            continuation_mode TEXT,
            camera_lift_s1 INTEGER DEFAULT 1,
            walking INTEGER DEFAULT 1,
            clip_duration_s INTEGER DEFAULT 15,
            format_override TEXT,
            prompt_extras_json TEXT DEFAULT '{}',
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_seedance_user_styles_user ON seedance_user_styles(user_id);
        CREATE TABLE IF NOT EXISTS seedance_user_formats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            name TEXT NOT NULL,
            description TEXT,
            capture_spec_json TEXT NOT NULL DEFAULT '{}',
            rule_applicability_json TEXT NOT NULL DEFAULT '{}',
            canonical_block_json TEXT NOT NULL DEFAULT '{}',
            placeholders_json TEXT NOT NULL DEFAULT '[]',
            test_renders_passed INTEGER NOT NULL DEFAULT 0,
            locked_in_at TEXT,
            version TEXT NOT NULL DEFAULT '1.0.0',
            seedance_style_id TEXT,
            continuation_mode TEXT DEFAULT 'walking_selfie_full',
            camera_lift_s1 INTEGER NOT NULL DEFAULT 1,
            walking INTEGER NOT NULL DEFAULT 1,
            clip_duration_s INTEGER NOT NULL DEFAULT 15,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_seedance_user_formats_user ON seedance_user_formats(user_id);
        """)


def _table_exists(c, table: str) -> bool:
    """Return whether a table exists (SQLite PRAGMA or Postgres to_regclass)."""
    if _USE_PG:
        c.execute("SELECT to_regclass(%s)", (f"public.{table}",))
        row = c.fetchone()
        if not row:
            return False
        val = row[0] if not isinstance(row, dict) else next(iter(row.values()), None)
        return bool(val)
    return (
        c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
            (table,),
        ).fetchone()
        is not None
    )


def _ensure_admin_control_schema() -> None:
    try:
        import admin_control as _ac
        _ac.ensure_admin_schema()
    except Exception:
        pass


def ensure_social_refund_promotion_columns() -> None:
    """Add Infinite UGC promotion attestation columns to social_refund_submissions."""
    wanted: list[tuple[str, str]] = [
        ("promotes_infinite_ugc", "INTEGER NOT NULL DEFAULT 0"),
        ("promotion_notes", "TEXT"),
    ]
    with conn() as c:
        if _USE_PG:
            if not _table_exists(c, "social_refund_submissions"):
                return
            for name, ddl in wanted:
                c.execute(
                    f"ALTER TABLE social_refund_submissions "
                    f"ADD COLUMN IF NOT EXISTS {name} {ddl}"
                )
            return
        if not _table_exists(c, "social_refund_submissions"):
            return
        cols = {
            str(r[1]).lower()
            for r in c.execute("PRAGMA table_info(social_refund_submissions)").fetchall()
        }
        for name, ddl in wanted:
            if name.lower() in cols:
                continue
            c.execute(
                f"ALTER TABLE social_refund_submissions ADD COLUMN {name} {ddl}"
            )


def ensure_seedance_user_styles_table() -> None:
    """Ensure per-user Seedance style table exists (SQLite + PostgreSQL)."""
    ddl = (
        "CREATE TABLE IF NOT EXISTS seedance_user_styles ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "user_id INTEGER NOT NULL DEFAULT 0,"
        "name TEXT NOT NULL,"
        "description TEXT,"
        "ref TEXT,"
        "continuation_mode TEXT,"
        "camera_lift_s1 INTEGER DEFAULT 1,"
        "walking INTEGER DEFAULT 1,"
        "clip_duration_s INTEGER DEFAULT 15,"
        "format_override TEXT,"
        "prompt_extras_json TEXT DEFAULT '{}',"
        "created_at INTEGER NOT NULL,"
        "updated_at INTEGER NOT NULL"
        ")"
    )
    if _USE_PG:
        ddl = (
            "CREATE TABLE IF NOT EXISTS seedance_user_styles ("
            "id SERIAL PRIMARY KEY,"
            "user_id INTEGER NOT NULL DEFAULT 0,"
            "name TEXT NOT NULL,"
            "description TEXT,"
            "ref TEXT,"
            "continuation_mode TEXT,"
            "camera_lift_s1 INTEGER DEFAULT 1,"
            "walking INTEGER DEFAULT 1,"
            "clip_duration_s INTEGER DEFAULT 15,"
            "format_override TEXT,"
            "prompt_extras_json TEXT DEFAULT '{}',"
            "created_at INTEGER NOT NULL,"
            "updated_at INTEGER NOT NULL"
            ")"
        )
    with conn() as c:
        c.execute(ddl)
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_seedance_user_styles_user "
            "ON seedance_user_styles(user_id)"
        )


def ensure_onboarding_company_kb_columns() -> None:
    """Add company KB + onboarding columns to brand_kits and users."""
    bk_wanted: list[tuple[str, str]] = [
        ("company_website", "TEXT"),
        ("company_name", "TEXT"),
        ("industry", "TEXT"),
        ("kb_json", "TEXT DEFAULT '{}'"),
        ("onboarding_source", "TEXT"),
    ]
    user_wanted: list[tuple[str, str]] = [
        ("onboarding_completed_at", "INTEGER"),
        ("onboarding_step", "TEXT"),
    ]
    with conn() as c:
        if _USE_PG:
            if _table_exists(c, "brand_kits"):
                for name, ddl in bk_wanted:
                    c.execute(
                        f"ALTER TABLE brand_kits ADD COLUMN IF NOT EXISTS {name} {ddl}"
                    )
            if _table_exists(c, "users"):
                for name, ddl in user_wanted:
                    c.execute(
                        f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {name} {ddl}"
                    )
            return
        if _table_exists(c, "brand_kits"):
            bk_cols = {
                str(r[1]).lower()
                for r in c.execute("PRAGMA table_info(brand_kits)").fetchall()
            }
            for name, ddl in bk_wanted:
                if name.lower() in bk_cols:
                    continue
                c.execute(f"ALTER TABLE brand_kits ADD COLUMN {name} {ddl}")
        if _table_exists(c, "users"):
            user_cols = {
                str(r[1]).lower()
                for r in c.execute("PRAGMA table_info(users)").fetchall()
            }
            for name, ddl in user_wanted:
                if name.lower() in user_cols:
                    continue
                c.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")


def ensure_seedance_user_formats_table() -> None:
    """Ensure per-user Seedance format table exists (SQLite + PostgreSQL)."""
    ddl = (
        "CREATE TABLE IF NOT EXISTS seedance_user_formats ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "user_id INTEGER NOT NULL DEFAULT 0,"
        "name TEXT NOT NULL,"
        "description TEXT,"
        "capture_spec_json TEXT NOT NULL DEFAULT '{}',"
        "rule_applicability_json TEXT NOT NULL DEFAULT '{}',"
        "canonical_block_json TEXT NOT NULL DEFAULT '{}',"
        "placeholders_json TEXT NOT NULL DEFAULT '[]',"
        "test_renders_passed INTEGER NOT NULL DEFAULT 0,"
        "locked_in_at TEXT,"
        "version TEXT NOT NULL DEFAULT '1.0.0',"
        "seedance_style_id TEXT,"
        "continuation_mode TEXT DEFAULT 'walking_selfie_full',"
        "camera_lift_s1 INTEGER NOT NULL DEFAULT 1,"
        "walking INTEGER NOT NULL DEFAULT 1,"
        "clip_duration_s INTEGER NOT NULL DEFAULT 15,"
        "created_at INTEGER NOT NULL,"
        "updated_at INTEGER NOT NULL"
        ")"
    )
    if _USE_PG:
        ddl = (
            "CREATE TABLE IF NOT EXISTS seedance_user_formats ("
            "id SERIAL PRIMARY KEY,"
            "user_id INTEGER NOT NULL DEFAULT 0,"
            "name TEXT NOT NULL,"
            "description TEXT,"
            "capture_spec_json TEXT NOT NULL DEFAULT '{}',"
            "rule_applicability_json TEXT NOT NULL DEFAULT '{}',"
            "canonical_block_json TEXT NOT NULL DEFAULT '{}',"
            "placeholders_json TEXT NOT NULL DEFAULT '[]',"
            "test_renders_passed INTEGER NOT NULL DEFAULT 0,"
            "locked_in_at TEXT,"
            "version TEXT NOT NULL DEFAULT '1.0.0',"
            "seedance_style_id TEXT,"
            "continuation_mode TEXT DEFAULT 'walking_selfie_full',"
            "camera_lift_s1 INTEGER NOT NULL DEFAULT 1,"
            "walking INTEGER NOT NULL DEFAULT 1,"
            "clip_duration_s INTEGER NOT NULL DEFAULT 15,"
            "created_at INTEGER NOT NULL,"
            "updated_at INTEGER NOT NULL"
            ")"
        )
    with conn() as c:
        c.execute(ddl)
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_seedance_user_formats_user "
            "ON seedance_user_formats(user_id)"
        )


def ensure_scraped_content_media_columns() -> None:
    """Ensure scraped_content has media URL columns (SQLite + PostgreSQL).

    Idempotent for existing DBs that predate migrations/009_scraped_content_media.sql.
    """
    wanted: list[tuple[str, str]] = [
        ("video_url", "TEXT"),
        ("media_url", "TEXT"),
        ("media_mime", "TEXT"),
    ]
    with conn() as c:
        if _USE_PG:
            if not _table_exists(c, "scraped_content"):
                return
            for name, ddl in wanted:
                c.execute(
                    f"ALTER TABLE scraped_content ADD COLUMN IF NOT EXISTS {name} {ddl}"
                )
            return
        cols = {
            str(r[1]).lower()
            for r in c.execute("PRAGMA table_info(scraped_content)").fetchall()
        }
        for name, ddl in wanted:
            if name.lower() in cols:
                continue
            c.execute(f"ALTER TABLE scraped_content ADD COLUMN {name} {ddl}")
        # Add new columns to episodes if missing (idempotent)
        cols = {r[1] for r in c.execute("PRAGMA table_info(episodes)")}
        if "series_id" not in cols:
            c.execute("ALTER TABLE episodes ADD COLUMN series_id INTEGER")
        if "cancelled" not in cols:
            c.execute("ALTER TABLE episodes ADD COLUMN cancelled INTEGER DEFAULT 0")
        if "workflow_id" not in cols:
            c.execute("ALTER TABLE episodes ADD COLUMN workflow_id INTEGER")
        if "publish_status" not in cols:
            c.execute(
                "ALTER TABLE episodes ADD COLUMN publish_status TEXT DEFAULT NULL"
            )
        cw_cols = {r[1] for r in c.execute("PRAGMA table_info(client_workspaces)")}
        if "config_json" not in cw_cols:
            c.execute(
                "ALTER TABLE client_workspaces ADD COLUMN config_json TEXT DEFAULT '{}'"
            )
        if "ingest_api_key" not in cw_cols:
            c.execute(
                "ALTER TABLE client_workspaces ADD COLUMN ingest_api_key TEXT"
            )
        char_cols = {r[1] for r in c.execute("PRAGMA table_info(characters)")}
        if "client_id" not in char_cols:
            c.execute(
                "ALTER TABLE characters ADD COLUMN client_id INTEGER "
                "REFERENCES client_workspaces(id) ON DELETE SET NULL"
            )
            c.execute(
                "CREATE INDEX IF NOT EXISTS idx_characters_client ON characters(client_id)"
            )
        wf_cols = {r[1] for r in c.execute("PRAGMA table_info(workflows)")}
        if "steps_json" not in wf_cols:
            c.execute("ALTER TABLE workflows ADD COLUMN steps_json TEXT DEFAULT '[]'")
        if "canvas_json" not in wf_cols:
            c.execute("ALTER TABLE workflows ADD COLUMN canvas_json TEXT DEFAULT NULL")

        # ── Multi-tenancy migration: add user_id to all entity tables ──
        _TENANT_TABLES = [
            "characters", "episodes", "series", "workflows", "brand_kits",
            "clones", "library_folders", "library_images", "story_sequences",
            "marketing_angles", "client_workspaces", "hook_variants",
            "ad_creatives", "video_editor_projects", "export_jobs",
            "team_members", "approval_requests", "product_interactions",
            "competitor_ads", "scraped_content", "white_label_configs", "dubbing_jobs",
            "analytics_events", "pipelines", "pipeline_runs", "workflow_runs",
            "operator_runs", "operator_actions", "costs",
            "winning_ads", "winning_ad_variants",
            "brand_niches", "brand_rules", "generated_scripts", "broll_clips",
        ]
        for tbl in _TENANT_TABLES:
            tbl_cols = {r[1] for r in c.execute(f"PRAGMA table_info({tbl})")}
            if "user_id" not in tbl_cols:
                c.execute(f"ALTER TABLE {tbl} ADD COLUMN user_id INTEGER DEFAULT 0")
        c.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_costs_user ON costs(user_id)")


# ---------- users ----------

def create_user(email: str, password_hash: str, name: str = "") -> int:
    """Create a new user. Returns user id."""
    with conn() as c:
        cur = c.execute(
            "INSERT INTO users (email, password_hash, name, created_at) "
            "VALUES (?,?,?,?)",
            (email.lower().strip(), password_hash, name.strip(),
             int(time.time())))
        return cur.lastrowid


def get_user(uid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT id, email, name, plan, created_at "
                       "FROM users WHERE id=?", (uid,)).fetchone()
        return dict(r) if r else None


def get_user_by_email(email: str) -> dict | None:
    """Returns full user row including password_hash (for login check)."""
    with conn() as c:
        r = c.execute("SELECT * FROM users WHERE email=?",
                       (email.lower().strip(),)).fetchone()
        return dict(r) if r else None


def update_user(uid: int, **fields) -> None:
    allowed = {"name", "plan", "usage_json"}
    sets = [(k, v) for k, v in fields.items() if k in allowed]
    if not sets:
        return
    sql = "UPDATE users SET " + ",".join(f"{k}=?" for k, _ in sets) + " WHERE id=?"
    with conn() as c:
        c.execute(sql, [v for _, v in sets] + [uid])


PRODUCTION_PREF_KEYS = frozenset({
    "autonomy_mode", "auto_publish", "hitl_checkpoints",
})


def get_user_production_prefs(uid: int) -> dict:
    """Per-user production autonomy prefs stored in users.usage_json."""
    with conn() as c:
        r = c.execute("SELECT usage_json FROM users WHERE id=?", (uid,)).fetchone()
    if not r:
        return {}
    raw = dict(r).get("usage_json") or "{}"
    try:
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except (json.JSONDecodeError, TypeError):
        data = {}
    prefs = data.get("production_prefs")
    return dict(prefs) if isinstance(prefs, dict) else {}


def set_user_production_prefs(uid: int, **prefs: str) -> None:
    """Merge production prefs for a user (autonomy_mode, auto_publish, etc.)."""
    with conn() as c:
        r = c.execute("SELECT usage_json FROM users WHERE id=?", (uid,)).fetchone()
    data: dict = {}
    if r:
        raw = dict(r).get("usage_json") or "{}"
        try:
            data = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except (json.JSONDecodeError, TypeError):
            data = {}
    if not isinstance(data, dict):
        data = {}
    block = dict(data.get("production_prefs") or {})
    for k, v in prefs.items():
        if k in PRODUCTION_PREF_KEYS and v is not None:
            block[k] = str(v)
    data["production_prefs"] = block
    update_user(uid, usage_json=json.dumps(data))


def log_policy_consent(
    user_id: int,
    event_type: str,
    accepted_tos: bool,
    accepted_privacy: bool,
    accepted_no_refund: bool,
    tos_version: str,
    privacy_version: str,
    refund_version: str = "",
    request_meta: dict | None = None,
) -> int:
    """Store immutable policy acceptance evidence."""
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO policy_consents "
            "(user_id, event_type, accepted_tos, accepted_privacy, accepted_no_refund, "
            "tos_version, privacy_version, refund_version, consented_at, request_meta_json, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                user_id,
                event_type,
                1 if accepted_tos else 0,
                1 if accepted_privacy else 0,
                1 if accepted_no_refund else 0,
                tos_version,
                privacy_version,
                refund_version or None,
                now,
                json.dumps(request_meta or {}),
                now,
            ),
        )
        return cur.lastrowid


def list_policy_consents(user_id: int, limit: int = 100) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM policy_consents WHERE user_id=? "
            "ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            d["request_meta"] = json.loads(d.pop("request_meta_json") or "{}")
            out.append(d)
        return out


# ---------- tenant helper ----------

def _uid() -> int:
    """Shorthand for current user id from thread-local context."""
    return current_user_id() or 0


# ---------- clones ----------

def list_clones() -> list[dict]:
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM clones WHERE user_id=? ORDER BY name", (_uid(),))]
        for row in rows:
            row["assets"] = [dict(a) for a in c.execute(
                "SELECT * FROM clone_assets WHERE clone_id=? ORDER BY asset_type, id",
                (row["id"],))]
        return rows


def get_clone(clone_id: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM clones WHERE id=? AND user_id=?",
                       (clone_id, _uid())).fetchone()
        if not r:
            return None
        d = dict(r)
        d["assets"] = [dict(a) for a in c.execute(
            "SELECT * FROM clone_assets WHERE clone_id=? ORDER BY asset_type, id",
            (clone_id,))]
        return d


def create_clone(name: str, style_notes: str = "") -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO clones (name, style_notes, user_id, created_at) "
            "VALUES (?,?,?,?)",
            (name, style_notes, _uid(), int(time.time())))
        return cur.lastrowid


def update_clone(clone_id: int, **fields) -> None:
    if not fields:
        return
    sets = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE clones SET {sets} WHERE id=? AND user_id=?",
                  (*fields.values(), clone_id, _uid()))


def delete_clone(clone_id: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM clone_assets WHERE clone_id=? "
                  "AND clone_id IN (SELECT id FROM clones WHERE user_id=?)",
                  (clone_id, _uid()))
        c.execute("DELETE FROM clones WHERE id=? AND user_id=?",
                  (clone_id, _uid()))


def add_clone_asset(clone_id: int, asset_type: str, file_path: str) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO clone_assets (clone_id, asset_type, file_path, created_at) VALUES (?,?,?,?)",
            (clone_id, asset_type, file_path, int(time.time())))
        return cur.lastrowid


def delete_clone_asset(asset_id: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM clone_assets WHERE id=?", (asset_id,))


def get_clone_face_refs(clone_id: int) -> list[str]:
    with conn() as c:
        return [r["file_path"] for r in c.execute(
            "SELECT file_path FROM clone_assets WHERE clone_id=? AND asset_type='face'",
            (clone_id,))]


def get_clone_voice_sample(clone_id: int) -> str | None:
    with conn() as c:
        r = c.execute(
            "SELECT file_path FROM clone_assets WHERE clone_id=? AND asset_type='voice' LIMIT 1",
            (clone_id,)).fetchone()
        return r["file_path"] if r else None


# ---------- characters ----------

def list_characters(client_id: int | None = None) -> list[dict]:
    with conn() as c:
        uid = _uid()
        if client_id:
            return [
                dict(r)
                for r in c.execute(
                    "SELECT * FROM characters WHERE user_id=? AND client_id=? "
                    "ORDER BY name",
                    (uid, client_id),
                )
            ]
        return [
            dict(r)
            for r in c.execute(
                "SELECT * FROM characters WHERE user_id=? ORDER BY name", (uid,)
            )
        ]


def get_character(cid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM characters WHERE id=? AND user_id=?",
                       (cid, _uid())).fetchone()
        return dict(r) if r else None


def get_character_by_name(name: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM characters WHERE name=? AND user_id=?",
                       (name, _uid())).fetchone()
        return dict(r) if r else None


def upsert_character(name: str, **fields) -> int:
    existing = get_character_by_name(name)
    fields = {k: v for k, v in fields.items() if v is not None}
    with conn() as c:
        if existing:
            if fields:
                sets = ", ".join(f"{k}=?" for k in fields)
                c.execute(f"UPDATE characters SET {sets} WHERE id=?",
                          (*fields.values(), existing["id"]))
            return existing["id"]
        cols = ["name", "user_id", "created_at", *fields.keys()]
        vals = [name, _uid(), int(time.time()), *fields.values()]
        cur = c.execute(
            f"INSERT INTO characters ({','.join(cols)}) VALUES ({','.join('?'*len(cols))})",
            vals,
        )
        return cur.lastrowid


def delete_character(cid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM characters WHERE id=? AND user_id=?",
                  (cid, _uid()))


# ---------- episodes ----------

def _normalize_episode_row(d: dict) -> dict:
    """If user cancelled but status was not persisted, show cancelled in UI."""
    if d.get("cancelled") and d.get("status") == "running":
        d["status"] = "cancelled"
    raw = d.get("config_json")
    try:
        d["config"] = json.loads(raw) if raw else {}
    except (json.JSONDecodeError, TypeError):
        d["config"] = {}
    if not isinstance(d["config"], dict):
        d["config"] = {}
    return d


def adopt_orphan_episodes(user_id: int, max_age_seconds: int = 90 * 86400) -> int:
    """Assign recent user_id=0 episodes to the logged-in user (SSE worker bug recovery)."""
    if user_id <= 0:
        return 0
    cutoff = int(time.time()) - max_age_seconds
    try:
        with conn() as c:
            c.execute(
                "UPDATE episodes SET user_id=? WHERE user_id=0 AND created_at >= ?",
                (user_id, cutoff),
            )
            return int(getattr(c, "rowcount", 0) or 0)
    except Exception:
        return 0


def list_episodes() -> list[dict]:
    uid = _uid()
    if uid:
        try:
            adopt_orphan_episodes(uid)
        except Exception:
            pass
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM episodes WHERE user_id=? ORDER BY created_at DESC LIMIT 100",
            (uid,),
        )
        return [_normalize_episode_row(dict(r)) for r in rows]


def get_episode(eid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM episodes WHERE id=? AND user_id=?",
                       (eid, _uid())).fetchone()
        if not r:
            return None
        return _normalize_episode_row(dict(r))


def get_episode_unscoped(eid: int) -> dict | None:
    """Load episode by id only (internal / orphan recovery)."""
    with conn() as c:
        r = c.execute("SELECT * FROM episodes WHERE id=?", (eid,)).fetchone()
        if not r:
            return None
        return _normalize_episode_row(dict(r))


def claim_orphan_episode(eid: int, user_id: int) -> dict | None:
    """Assign user_id=0 episodes to the requesting user (SSE worker bug recovery)."""
    if user_id <= 0:
        return None
    ep = get_episode_unscoped(eid)
    if not ep:
        return None
    owner = int(ep.get("user_id") or 0)
    if owner == user_id:
        return ep
    if owner != 0:
        return None
    with conn() as c:
        c.execute(
            "UPDATE episodes SET user_id=? WHERE id=? AND user_id=0",
            (user_id, eid),
        )
    return get_episode(eid)


def create_episode(title: str, config: dict, user_id: int | None = None) -> int:
    uid = int(user_id) if user_id is not None else _uid()
    with conn() as c:
        cur = c.execute(
            "INSERT INTO episodes (title, config_json, user_id, created_at) "
            "VALUES (?,?,?,?)",
            (title, json.dumps(config), uid, int(time.time())))
        return cur.lastrowid


def update_episode(eid: int, **fields) -> bool:
    if not fields:
        return False
    if "config" in fields:
        fields["config_json"] = json.dumps(fields.pop("config"))
    sets = ", ".join(f"{k}=?" for k in fields)
    uid = _uid()
    with conn() as c:
        cur = c.execute(
            f"UPDATE episodes SET {sets} WHERE id=? AND user_id=?",
            (*fields.values(), eid, uid),
        )
        return cur.rowcount > 0


def update_episode_unscoped(eid: int, **fields) -> bool:
    """Persist episode fields from background workers (no JWT / user_id mismatch)."""
    if not fields:
        return False
    if "config" in fields:
        fields["config_json"] = json.dumps(fields.pop("config"))
    sets = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        cur = c.execute(
            f"UPDATE episodes SET {sets} WHERE id=?",
            (*fields.values(), eid),
        )
        return cur.rowcount > 0


# ---------- jobs ----------

def log_job(episode_id: int, stage: str, status: str, log: str = "") -> None:
    with conn() as c:
        c.execute(
            "INSERT INTO jobs (episode_id, stage, status, log, updated_at) VALUES (?,?,?,?,?)",
            (episode_id, stage, status, log, int(time.time())))


def episode_jobs(eid: int) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM jobs WHERE episode_id=? ORDER BY id", (eid,))]


# ---------- costs ----------

def log_cost(episode_id: int, provider: str, item: str,
             units: float, unit_label: str, cost_usd: float) -> None:
    uid = _uid()
    with conn() as c:
        c.execute(
            "INSERT INTO costs (episode_id, user_id, provider, item, units, unit_label, "
            "cost_usd, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (episode_id, uid, provider, item, units, unit_label,
             round(cost_usd, 4), int(time.time())))
    if uid > 0:
        try:
            import sales_alerts
            sales_alerts.check_spend_thresholds_after_cost(uid)
        except Exception:
            pass


def episode_costs(eid: int) -> dict:
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM costs WHERE episode_id=? ORDER BY id", (eid,))]
    total = round(sum(r["cost_usd"] for r in rows), 4)
    by_provider: dict[str, float] = {}
    for r in rows:
        by_provider[r["provider"]] = round(
            by_provider.get(r["provider"], 0.0) + r["cost_usd"], 4)
    return {"items": rows, "total": total, "by_provider": by_provider}


def today_costs_usd(user_id: int | None = None) -> float:
    start_of_day = int(time.time()) - (int(time.time()) % 86400)
    uid = int(user_id if user_id is not None else _uid())
    with conn() as c:
        return c.execute(
            "SELECT COALESCE(SUM(cost_usd),0) FROM costs "
            "WHERE created_at >= ? AND user_id=?",
            (start_of_day, uid)).fetchone()[0]


# ---------- settings (key/value) ----------

def get_setting(key: str, default: str | None = None) -> str | None:
    with conn() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r[0] if r else default


def set_setting(key: str, value: str) -> None:
    with conn() as c:
        c.execute(
            "INSERT INTO settings (key, value) VALUES (?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value))


def all_settings() -> dict:
    with conn() as c:
        return {r[0]: r[1] for r in c.execute("SELECT key, value FROM settings")}


# ---------- series ----------

def list_series() -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM series WHERE user_id=? ORDER BY created_at DESC",
            (_uid(),))]


def create_series(name: str, description: str = "",
                  slot_char_ids: dict[int, int] | None = None) -> int:
    s = slot_char_ids or {}
    with conn() as c:
        cur = c.execute(
            "INSERT INTO series (name, description, slot1_char_id, slot2_char_id, "
            "slot3_char_id, slot4_char_id, user_id, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (name, description, s.get(1), s.get(2), s.get(3), s.get(4), _uid(),
             int(time.time())))
        return cur.lastrowid


def get_series(sid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM series WHERE id=? AND user_id=?",
                       (sid, _uid())).fetchone()
        return dict(r) if r else None


def series_episodes(sid: int) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM episodes WHERE series_id=? ORDER BY created_at",
            (sid,))]


def increment_series_count(sid: int) -> None:
    with conn() as c:
        c.execute(
            "UPDATE series SET episode_count = episode_count + 1 WHERE id=?",
            (sid,))


# ---------- cancellation ----------

def set_cancelled(eid: int, cancelled: bool = True) -> None:
    with conn() as c:
        c.execute("UPDATE episodes SET cancelled=? WHERE id=?",
                  (1 if cancelled else 0, eid))


def is_cancelled(eid: int) -> bool:
    with conn() as c:
        r = c.execute("SELECT cancelled FROM episodes WHERE id=?",
                      (eid,)).fetchone()
        return bool(r and r[0])


# ---------- workflows ----------

def list_workflows(studio: str | None = None) -> list[dict]:
    uid = _uid()
    with conn() as c:
        if studio:
            rows = c.execute(
                "SELECT * FROM workflows WHERE studio=? AND user_id=? ORDER BY updated_at DESC",
                (studio, uid)).fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM workflows WHERE user_id=? ORDER BY updated_at DESC",
                (uid,)).fetchall()
        out = []
        for r in rows:
            out.append(_hydrate_workflow_row(r))
        return out


def get_workflow(wid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM workflows WHERE id=? AND user_id=?",
                       (wid, _uid())).fetchone()
        if not r:
            return None
        return _hydrate_workflow_row(r)


def _hydrate_workflow_row(row: Any) -> dict:
    d = dict(row)
    d["config"] = json.loads(d.get("config_json") or "{}")
    d["steps"] = json.loads(d.get("steps_json") or "[]")
    raw_canvas = d.get("canvas_json")
    d["canvas"] = json.loads(raw_canvas) if raw_canvas else None
    return d


def create_workflow(name: str, studio: str, config: dict,
                    description: str = "", preset_id: str | None = None,
                    thumbnail_path: str | None = None,
                    steps: list[dict] | None = None,
                    canvas: dict | None = None) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO workflows (name, description, studio, preset_id, "
            "config_json, steps_json, canvas_json, thumbnail_path, user_id, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (name, description, studio, preset_id, json.dumps(config),
             json.dumps(steps or []), json.dumps(canvas) if canvas else None,
             thumbnail_path, _uid(), now, now))
        return cur.lastrowid


def update_workflow(wid: int, **fields) -> None:
    if not fields:
        return
    if "config" in fields:
        fields["config_json"] = json.dumps(fields.pop("config"))
    if "steps" in fields:
        fields["steps_json"] = json.dumps(fields.pop("steps"))
    if "canvas" in fields:
        canvas = fields.pop("canvas")
        fields["canvas_json"] = json.dumps(canvas) if canvas else None
    fields["updated_at"] = int(time.time())
    sets = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE workflows SET {sets} WHERE id=? AND user_id=?",
                  (*fields.values(), wid, _uid()))


def delete_workflow(wid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM workflows WHERE id=? AND user_id=?",
                  (wid, _uid()))


def increment_workflow_usage(wid: int) -> None:
    with conn() as c:
        c.execute(
            "UPDATE workflows SET use_count = use_count + 1, updated_at = ? "
            "WHERE id=? AND user_id=?", (int(time.time()), wid, _uid()))


def create_workflow_run(workflow_id: int, input_payload: dict | None = None) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO workflow_runs "
            "(workflow_id, status, input_json, user_id, created_at) "
            "VALUES (?,?,?,?,?)",
            (workflow_id, "running", json.dumps(input_payload or {}), _uid(), now),
        )
        return cur.lastrowid


def finish_workflow_run(run_id: int, status: str, output_payload: dict | None = None,
                        episode_id: int | None = None, error: str | None = None) -> None:
    with conn() as c:
        c.execute(
            "UPDATE workflow_runs SET status=?, output_json=?, episode_id=?, error=?, finished_at=? "
            "WHERE id=? AND user_id=?",
            (
                status,
                json.dumps(output_payload or {}),
                episode_id,
                error,
                int(time.time()),
                run_id,
                _uid(),
            ),
        )


def list_workflow_runs(workflow_id: int, limit: int = 50) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM workflow_runs WHERE workflow_id=? AND user_id=? "
            "ORDER BY id DESC LIMIT ?",
            (workflow_id, _uid(), limit),
        ).fetchall()
    out: list[dict] = []
    for row in rows:
        d = dict(row)
        d["input"] = json.loads(d.pop("input_json") or "{}")
        d["output"] = json.loads(d.pop("output_json") or "{}")
        out.append(d)
    return out


def create_operator_run(prompt: str, action_name: str | None = None,
                        requires_approval: bool = False,
                        plan: dict | None = None) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO operator_runs "
            "(prompt, action_name, status, requires_approval, plan_json, user_id, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                prompt,
                action_name,
                "awaiting_approval" if requires_approval else "running",
                1 if requires_approval else 0,
                json.dumps(plan or {}),
                _uid(),
                now,
                now,
            ),
        )
        return cur.lastrowid


def update_operator_run(run_id: int, *, status: str | None = None,
                        action_name: str | None = None, requires_approval: bool | None = None,
                        approved: bool | None = None, plan: dict | None = None,
                        result: dict | None = None, error: str | None = None) -> None:
    sets: list[str] = ["updated_at=?"]
    vals: list[Any] = [int(time.time())]
    if status is not None:
        sets.append("status=?")
        vals.append(status)
    if action_name is not None:
        sets.append("action_name=?")
        vals.append(action_name)
    if requires_approval is not None:
        sets.append("requires_approval=?")
        vals.append(1 if requires_approval else 0)
    if approved:
        sets.append("approved_at=?")
        vals.append(int(time.time()))
    if plan is not None:
        sets.append("plan_json=?")
        vals.append(json.dumps(plan))
    if result is not None:
        sets.append("result_json=?")
        vals.append(json.dumps(result))
    if error is not None:
        sets.append("error=?")
        vals.append(error)
    vals.extend([run_id, _uid()])
    with conn() as c:
        c.execute(f"UPDATE operator_runs SET {','.join(sets)} WHERE id=? AND user_id=?", vals)


def get_operator_run(run_id: int) -> dict | None:
    with conn() as c:
        row = c.execute(
            "SELECT * FROM operator_runs WHERE id=? AND user_id=?",
            (run_id, _uid()),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["plan"] = json.loads(d.pop("plan_json") or "{}")
    d["result"] = json.loads(d.pop("result_json") or "{}")
    return d


def reconcile_stale_operator_runs(max_age_seconds: int = 600) -> None:
    """Mark abandoned operator runs as failed so UI does not show stuck 'running'."""
    cutoff = int(time.time()) - max_age_seconds
    now = int(time.time())
    with conn() as c:
        c.execute(
            "UPDATE operator_runs SET status='failed', error=?, updated_at=? "
            "WHERE user_id=? AND status='running' AND updated_at < ?",
            ("Operator run timed out or was interrupted.", now, _uid(), cutoff),
        )


def list_operator_runs(limit: int = 100) -> list[dict]:
    reconcile_stale_operator_runs()
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM operator_runs WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (_uid(), limit),
        ).fetchall()
    out: list[dict] = []
    for row in rows:
        d = dict(row)
        d["plan"] = json.loads(d.pop("plan_json") or "{}")
        d["result"] = json.loads(d.pop("result_json") or "{}")
        out.append(d)
    return out


def log_operator_action(operator_run_id: int, action_name: str,
                        action_status: str = "pending",
                        action_input: dict | None = None,
                        action_output: dict | None = None,
                        error: str | None = None,
                        requires_approval: bool = False,
                        approved: bool = False) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO operator_actions "
            "(operator_run_id, action_name, action_status, requires_approval, approved, "
            "input_json, output_json, error, user_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                operator_run_id,
                action_name,
                action_status,
                1 if requires_approval else 0,
                1 if approved else 0,
                json.dumps(action_input or {}),
                json.dumps(action_output or {}),
                error,
                _uid(),
                int(time.time()),
            ),
        )
        return cur.lastrowid


def list_operator_actions(operator_run_id: int) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM operator_actions WHERE operator_run_id=? AND user_id=? ORDER BY id ASC",
            (operator_run_id, _uid()),
        ).fetchall()
    out: list[dict] = []
    for row in rows:
        d = dict(row)
        d["input"] = json.loads(d.pop("input_json") or "{}")
        d["output"] = json.loads(d.pop("output_json") or "{}")
        out.append(d)
    return out


# ---------- brand kits ----------

_BK_FIELDS = (
    "name", "description", "colors_json", "fonts_json", "voice_traits",
    "tone_of_voice", "target_audience", "do_say", "dont_say", "logo_path",
)


def _bk_row(r) -> dict:
    d = dict(r)
    for k in ("colors_json", "fonts_json"):
        v = d.get(k)
        if v:
            try:
                d[k.replace("_json", "")] = json.loads(v)
            except Exception:
                d[k.replace("_json", "")] = []
        else:
            d[k.replace("_json", "")] = []
    kb_raw = d.get("kb_json")
    if kb_raw:
        try:
            d["kb"] = json.loads(kb_raw)
        except Exception:
            d["kb"] = {}
    else:
        d["kb"] = {}
    return d


def list_brand_kits() -> list[dict]:
    with conn() as c:
        return [_bk_row(r) for r in c.execute(
            "SELECT * FROM brand_kits WHERE user_id=? ORDER BY is_active DESC, updated_at DESC",
            (_uid(),))]


def get_brand_kit(bid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM brand_kits WHERE id=? AND user_id=?",
                       (bid, _uid())).fetchone()
        return _bk_row(r) if r else None


def get_active_brand_kit() -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM brand_kits WHERE is_active=1 AND user_id=? LIMIT 1",
            (_uid(),)).fetchone()
        return _bk_row(r) if r else None


def create_brand_kit(name: str, payload: dict) -> int:
    now = int(time.time())
    cols = ["name", "user_id", "created_at", "updated_at"]
    vals = [name, _uid(), now, now]
    if "description" in payload:
        cols.append("description"); vals.append(payload["description"])
    if "colors" in payload:
        cols.append("colors_json"); vals.append(json.dumps(payload["colors"]))
    if "fonts" in payload:
        cols.append("fonts_json"); vals.append(json.dumps(payload["fonts"]))
    for k in ("voice_traits", "tone_of_voice", "target_audience",
              "do_say", "dont_say", "logo_path", "company_website",
              "company_name", "industry", "onboarding_source"):
        if k in payload:
            cols.append(k); vals.append(payload[k])
    if "kb" in payload:
        cols.append("kb_json"); vals.append(json.dumps(payload["kb"]))
    elif "kb_json" in payload:
        cols.append("kb_json"); vals.append(
            payload["kb_json"] if isinstance(payload["kb_json"], str)
            else json.dumps(payload["kb_json"]))
    qmarks = ",".join("?" * len(cols))
    with conn() as c:
        cur = c.execute(
            f"INSERT INTO brand_kits ({','.join(cols)}) VALUES ({qmarks})",
            vals)
        return cur.lastrowid


def update_brand_kit(bid: int, payload: dict) -> None:
    sets, vals = [], []
    for k in ("name", "description", "voice_traits", "tone_of_voice",
              "target_audience", "do_say", "dont_say", "logo_path",
              "company_website", "company_name", "industry", "onboarding_source"):
        if k in payload:
            sets.append(f"{k}=?"); vals.append(payload[k])
    if "colors" in payload:
        sets.append("colors_json=?"); vals.append(json.dumps(payload["colors"]))
    if "fonts" in payload:
        sets.append("fonts_json=?"); vals.append(json.dumps(payload["fonts"]))
    if "kb" in payload:
        sets.append("kb_json=?"); vals.append(json.dumps(payload["kb"]))
    elif "kb_json" in payload:
        sets.append("kb_json=?"); vals.append(
            payload["kb_json"] if isinstance(payload["kb_json"], str)
            else json.dumps(payload["kb_json"]))
    if not sets:
        return
    sets.append("updated_at=?"); vals.append(int(time.time()))
    vals.append(bid)
    with conn() as c:
        c.execute(f"UPDATE brand_kits SET {','.join(sets)} WHERE id=?", vals)


def get_onboarding_status(user_id: int | None = None) -> dict:
    """Return onboarding completion state for the current or given user."""
    uid = user_id if user_id is not None else _uid()
    with conn() as c:
        r = c.execute(
            "SELECT onboarding_completed_at, onboarding_step FROM users WHERE id=?",
            (uid,),
        ).fetchone()
    completed_at = None
    step = ""
    if r:
        row = dict(r)
        completed_at = row.get("onboarding_completed_at")
        step = row.get("onboarding_step") or ""
    bk = get_active_brand_kit() if uid == _uid() else None
    if bk is None and uid != _uid():
        with conn() as c:
            r2 = c.execute(
                "SELECT * FROM brand_kits WHERE is_active=1 AND user_id=? LIMIT 1",
                (uid,),
            ).fetchone()
            bk = _bk_row(r2) if r2 else None
    company_name = None
    brand_kit_id = None
    if bk:
        brand_kit_id = bk.get("id")
        company_name = bk.get("company_name") or (bk.get("kb") or {}).get("company_name")
    return {
        "completed": bool(completed_at),
        "step": step,
        "brand_kit_id": brand_kit_id,
        "company_name": company_name,
    }


def set_onboarding_step(user_id: int, step: str) -> None:
    with conn() as c:
        c.execute(
            "UPDATE users SET onboarding_step=? WHERE id=?",
            (step, user_id),
        )


def complete_onboarding(user_id: int | None = None) -> None:
    """Mark onboarding as finished for the current or given user."""
    uid = user_id if user_id is not None else _uid()
    now = int(time.time())
    with conn() as c:
        c.execute(
            "UPDATE users SET onboarding_completed_at=?, onboarding_step=? WHERE id=?",
            (now, "done", uid),
        )


def delete_brand_kit(bid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM brand_kits WHERE id=? AND user_id=?",
                  (bid, _uid()))


def activate_brand_kit(bid: int) -> None:
    with conn() as c:
        c.execute("UPDATE brand_kits SET is_active=0")
        c.execute("UPDATE brand_kits SET is_active=1, updated_at=? WHERE id=?",
                  (int(time.time()), bid))


# ---------- helpers added for retry-from-stage ----------

def update_episode_config(eid: int, cfg: dict) -> bool:
    uid = _uid()
    with conn() as c:
        cur = c.execute(
            "UPDATE episodes SET config_json=? WHERE id=? AND user_id=?",
            (json.dumps(cfg), eid, uid),
        )
        return cur.rowcount > 0


def update_episode_config_unscoped(eid: int, cfg: dict) -> bool:
    """Persist episode config from background workers (no JWT / user_id=0)."""
    with conn() as c:
        cur = c.execute(
            "UPDATE episodes SET config_json=? WHERE id=?",
            (json.dumps(cfg), eid),
        )
        return cur.rowcount > 0


def patch_episode_config(eid: int, patch: dict) -> bool:
    """Merge patch into config_json (atomic read-modify-write).

    Tries tenant-scoped update first; falls back to unscoped so background
    workers and orphan episodes still persist scores.
    """
    if not patch:
        return False
    uid = _uid()
    with conn() as c:
        row = None
        if uid:
            row = c.execute(
                "SELECT config_json FROM episodes WHERE id=? AND user_id=?",
                (eid, uid),
            ).fetchone()
        if not row:
            row = c.execute(
                "SELECT config_json FROM episodes WHERE id=?",
                (eid,),
            ).fetchone()
        if not row:
            return False
        try:
            cfg = json.loads(row["config_json"] or "{}")
        except (json.JSONDecodeError, TypeError):
            cfg = {}
        if not isinstance(cfg, dict):
            cfg = {}
        cfg.update(patch)
        payload = json.dumps(cfg)
        if uid:
            cur = c.execute(
                "UPDATE episodes SET config_json=? WHERE id=? AND user_id=?",
                (payload, eid, uid),
            )
            if cur.rowcount > 0:
                return True
        cur = c.execute(
            "UPDATE episodes SET config_json=? WHERE id=?",
            (payload, eid),
        )
        return cur.rowcount > 0


# ---------- image library ----------

def list_library_folders() -> list[dict]:
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM library_folders WHERE user_id=? ORDER BY created_at DESC",
            (_uid(),))]
        for f in rows:
            f["image_count"] = c.execute(
                "SELECT COUNT(*) FROM library_images WHERE folder_id=?",
                (f["id"],)).fetchone()[0]
        return rows


def create_library_folder(name: str, description: str = "") -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO library_folders (name, description, user_id, created_at) "
            "VALUES (?,?,?,?)",
            (name, description, _uid(), int(time.time())))
        return cur.lastrowid


def get_library_folder(fid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM library_folders WHERE id=?", (fid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["image_count"] = c.execute(
            "SELECT COUNT(*) FROM library_images WHERE folder_id=?", (fid,)).fetchone()[0]
        return d


def delete_library_folder(fid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM library_folders WHERE id=? AND user_id=?",
                  (fid, _uid()))


def list_library_images(folder_id: int | None = None) -> list[dict]:
    uid = _uid()
    with conn() as c:
        if folder_id is not None:
            return [dict(r) for r in c.execute(
                "SELECT * FROM library_images WHERE folder_id=? AND user_id=? "
                "ORDER BY created_at DESC",
                (folder_id, uid))]
        return [dict(r) for r in c.execute(
            "SELECT * FROM library_images WHERE user_id=? "
            "ORDER BY created_at DESC LIMIT 200",
            (uid,))]


def add_library_image(file_path: str, filename: str, prompt: str = "",
                      width: int = 0, height: int = 0,
                      folder_id: int | None = None,
                      source: str = "upload",
                      episode_id: int | None = None) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO library_images "
            "(folder_id, filename, file_path, prompt, width, height, source, "
            "episode_id, user_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (folder_id, filename, file_path, prompt, width, height,
             source, episode_id, _uid(), int(time.time())))
        return cur.lastrowid


def move_library_image(img_id: int, folder_id: int | None) -> bool:
    with conn() as c:
        cur = c.execute(
            "UPDATE library_images SET folder_id=? WHERE id=? AND user_id=?",
            (folder_id, img_id, _uid()),
        )
        return cur.rowcount > 0


def delete_library_image(img_id: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM library_images WHERE id=? AND user_id=?",
                  (img_id, _uid()))


def get_library_image(img_id: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM library_images WHERE id=? AND user_id=?",
            (img_id, _uid()),
        ).fetchone()
        return dict(r) if r else None


# ---------- story sequences ----------

def list_sequences() -> list[dict]:
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM story_sequences WHERE user_id=? ORDER BY created_at DESC",
            (_uid(),))]
        for s in rows:
            s["beat_count"] = c.execute(
                "SELECT COUNT(*) FROM sequence_beats WHERE sequence_id=?",
                (s["id"],)).fetchone()[0]
        return rows


def create_sequence(name: str, description: str = "",
                    folder_id: int | None = None) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO story_sequences (name, description, folder_id, user_id, created_at) "
            "VALUES (?,?,?,?,?)",
            (name, description, folder_id, _uid(), int(time.time())))
        return cur.lastrowid


def get_sequence(sid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM story_sequences WHERE id=?", (sid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["beats"] = [dict(b) for b in c.execute(
            "SELECT * FROM sequence_beats WHERE sequence_id=? ORDER BY position",
            (sid,))]
        return d


def delete_sequence(sid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM story_sequences WHERE id=? AND user_id=?",
                  (sid, _uid()))


def add_sequence_beat(sequence_id: int, position: int,
                      image_id: int | None = None, prompt: str = "",
                      caption: str = "", notes: str = "") -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO sequence_beats "
            "(sequence_id, position, image_id, prompt, caption, notes, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (sequence_id, position, image_id, prompt, caption, notes,
             int(time.time())))
        return cur.lastrowid


def update_sequence_beats(sequence_id: int, beats: list[dict]) -> None:
    """Replace all beats for a sequence with the provided list."""
    with conn() as c:
        c.execute("DELETE FROM sequence_beats WHERE sequence_id=?", (sequence_id,))
        for i, b in enumerate(beats):
            c.execute(
                "INSERT INTO sequence_beats "
                "(sequence_id, position, image_id, prompt, caption, notes, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (sequence_id, i, b.get("image_id"), b.get("prompt", ""),
                 b.get("caption", ""), b.get("notes", ""), int(time.time())))


def update_sequence(sid: int, **fields) -> None:
    if not fields:
        return
    sets = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE story_sequences SET {sets} WHERE id=?",
                  (*fields.values(), sid))


# ---------- marketing angles ----------

def list_angles() -> list[dict]:
    with conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM marketing_angles WHERE user_id=? ORDER BY created_at DESC",
            (_uid(),))]
        for r in rows:
            if r.get("analysis_json"):
                r["analysis"] = json.loads(r["analysis_json"])
            else:
                r["analysis"] = {}
        return rows


def create_angle(product_name: str, product_description: str = "",
                 target_audience: str = "",
                 analysis: dict | None = None) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO marketing_angles "
            "(product_name, product_description, target_audience, analysis_json, "
            "user_id, created_at) VALUES (?,?,?,?,?,?)",
            (product_name, product_description, target_audience,
             json.dumps(analysis or {}), _uid(), int(time.time())))
        return cur.lastrowid


def get_angle(aid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM marketing_angles WHERE id=?", (aid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["analysis"] = json.loads(d.get("analysis_json") or "{}")
        return d


def update_angle(aid: int, analysis: dict) -> None:
    with conn() as c:
        c.execute("UPDATE marketing_angles SET analysis_json=? WHERE id=?",
                  (json.dumps(analysis), aid))


def delete_angle(aid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM marketing_angles WHERE id=? AND user_id=?",
                  (aid, _uid()))


# ---------- client workspaces ----------

def list_clients() -> list[dict]:
    with conn() as c:
        return [
            _parse_client_row(r)
            for r in c.execute(
                "SELECT * FROM client_workspaces WHERE user_id=? ORDER BY name",
                (_uid(),),
            )
        ]


# Known fintech / cash-advance competitors → exact Meta Ad Library search strings.
FINTECH_META_SEARCH_ALIASES: dict[str, str] = {
    "klover": "Klover",
    "klover app": "Klover",
    "dave": "The Dave App",
    "the dave app": "The Dave App",
    "dave app": "The Dave App",
    "dave - banking": "Dave - Banking",
    "earnin": "Earnin",
    "brigit": "Brigit",
    "moneylion": "MoneyLion",
    "albert": "Albert",
    "possible": "Possible Finance",
    "possible finance": "Possible Finance",
    "cleo": "Cleo",
    "floatme": "FloatMe",
    "chime": "Chime",
    "empower": "Empower",
    "varo": "Varo",
}

# Page-name substrings to reject when category is fintech (false positives from broad searches).
FINTECH_PAGE_BLOCKLIST: tuple[str, ...] = (
    "ramsey",
    "busters",
    "buster's",
    "buster",
    "dave's farms",
    "farms",
    "insurance",
    "restaurant",
    "arcade",
    "entertainment",
    "steakhouse",
)

FINTECH_CATEGORY_KEYWORDS: tuple[str, ...] = (
    "fintech",
    "cash advance",
    "earned wage",
    "e-wa",
    "payday",
    "banking app",
    "neobank",
    "financial app",
    "overdraft",
    "instant cash",
)

FINTECH_BRAND_HINTS: frozenset[str] = frozenset({
    "klover", "earnin", "dave", "brigit", "moneylion", "albert", "cleo",
    "floatme", "possible", "chime", "empower", "varo", "credit genie",
})

UGC_CATEGORY_KEYWORDS: tuple[str, ...] = (
    "ugc",
    "user-generated",
    "creator platform",
    "influencer marketing",
    "ad creation",
    "video ads",
    "creative tool",
    "creative saas",
    "content creation",
    "ai video",
    "ai ads",
)

UGC_BRAND_HINTS: frozenset[str] = frozenset({
    "makeugc", "make ugc", "arcads", "creatify", "waymark", "pictory",
    "synthesia", "heygen", "colossyan", "invideo", "adcreative",
})

# Default Instagram relevance profile for any keyword scrape (no static brand dict).
_DEFAULT_INSTAGRAM_RELEVANCE: dict[str, Any] = {
    "min_score": 2,
    "strict_word_boundary": True,
}

# Example client workspace config (docs / tests) — not used unless stored on a client:
#   config.instagram_scrape = {
#       "keywords": ["kloverapp", "joinklover"],
#       "official_handles": ["kloverapp"],
#       "negative_terms": ["kpop", "concert"],
#       "required_any": ["cash advance", "klover app"],
#       "min_score": 4,
#   }


def _is_fintech_category(category: str | None) -> bool:
    if not category:
        return False
    lower = category.lower()
    return any(k in lower for k in FINTECH_CATEGORY_KEYWORDS)


def _is_ugc_category(category: str | None) -> bool:
    if not category:
        return False
    lower = category.lower()
    return any(k in lower for k in UGC_CATEGORY_KEYWORDS)


def infer_brand_category(brand_name: str | None, client: dict | None = None) -> str | None:
    """Best-effort industry/category for competitor resolution."""
    if client:
        cfg = client.get("config") or {}
        if isinstance(cfg, dict):
            for key in ("category", "industry", "niche"):
                val = cfg.get(key)
                if isinstance(val, list):
                    val = ", ".join(str(x) for x in val if x)
                if val and str(val).strip():
                    return str(val).strip()
    brand = (brand_name or "").strip().lower()
    if brand and brand in FINTECH_BRAND_HINTS:
        return "fintech / cash advance"
    if brand and brand in UGC_BRAND_HINTS:
        return "UGC / AI ad creation SaaS"
    if client:
        name = (client.get("name") or "").strip().lower()
        if name in FINTECH_BRAND_HINTS:
            return "fintech / cash advance"
        if name in UGC_BRAND_HINTS:
            return "UGC / AI ad creation SaaS"
        notes = (client.get("notes") or "").lower()
        if any(k in notes for k in UGC_CATEGORY_KEYWORDS):
            return "UGC / AI ad creation SaaS"
    return None


def _normalize_ig_handle_list(handles: list[str] | str | tuple | None) -> list[str]:
    if handles is None:
        return []
    if isinstance(handles, str):
        parts = re.split(r"[\s,;]+", handles.strip())
    elif isinstance(handles, (list, tuple)):
        parts = [str(x) for x in handles]
    else:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        h = str(part).strip().lower().lstrip("@")
        h = re.sub(r"[^a-z0-9_.]", "", h)
        if h and h not in seen:
            seen.add(h)
            out.append(h)
    return out


def _normalize_ig_term_list(terms: list[str] | str | tuple | None) -> list[str]:
    if terms is None:
        return []
    if isinstance(terms, str):
        parts = re.split(r"[\n,;]+", terms)
    elif isinstance(terms, (list, tuple)):
        parts = [str(x) for x in terms]
    else:
        return []
    return [str(p).strip().lower() for p in parts if str(p).strip()]


def _clean_ig_keyword_slug(keyword: str) -> str:
    k = (keyword or "").strip().lower().lstrip("#")
    k = re.sub(r"\s+", "", k)
    return re.sub(r"[^a-z0-9_]", "", k)


def _client_instagram_scrape_config(client: dict | None) -> dict[str, Any]:
    if not client or not isinstance(client.get("config"), dict):
        return {}
    ig_cfg = (client.get("config") or {}).get("instagram_scrape")
    return dict(ig_cfg) if isinstance(ig_cfg, dict) else {}


def _brand_enrichment_terms(client: dict | None, brand_name: str | None) -> list[str]:
    """Optional terms from client workspace (name, website) — not a static brand dict."""
    terms: list[str] = []
    seen: set[str] = set()

    def add(val: str) -> None:
        v = val.strip().lower()
        if len(v) < 2 or v in seen:
            return
        seen.add(v)
        terms.append(v)

    if brand_name and brand_name.strip():
        add(brand_name.strip())
    if not client:
        return terms
    name = (client.get("name") or "").strip()
    if name:
        add(name)
    website = (client.get("website") or "").strip().lower()
    if website:
        website = re.sub(r"^https?://", "", website)
        website = website.split("/")[0].split("?")[0]
        host = website.replace("www.", "")
        if host:
            add(host)
            slug = host.split(".")[0]
            if len(slug) >= 3:
                add(slug)
    return terms


def _merge_ig_relevance_profile(
    base: dict[str, Any],
    *overrides: dict[str, Any] | None,
) -> dict[str, Any]:
    merged = dict(base)
    list_keys = (
        "official_handles",
        "handles",
        "negative_terms",
        "required_any",
        "required_hashtags_any",
        "keywords",
    )
    for override in overrides:
        if not override:
            continue
        for key, val in override.items():
            if val is None:
                continue
            if key in list_keys:
                existing = _normalize_ig_term_list(merged.get(key)) if key == "negative_terms" else (
                    _normalize_ig_handle_list(merged.get(key))
                    if key in ("official_handles", "handles")
                    else _normalize_ig_term_list(merged.get(key))
                )
                if key in ("official_handles", "handles"):
                    incoming = _normalize_ig_handle_list(val)
                    merged[key] = tuple(dict.fromkeys(existing + incoming))
                elif key == "negative_terms":
                    incoming = _normalize_ig_term_list(val)
                    merged[key] = tuple(dict.fromkeys(existing + incoming))
                else:
                    incoming = _normalize_ig_term_list(val)
                    merged[key] = tuple(dict.fromkeys(existing + incoming))
            else:
                merged[key] = val
    handles = _normalize_ig_handle_list(merged.get("official_handles") or merged.get("handles"))
    if handles:
        merged["official_handles"] = tuple(handles)
    return merged


def resolve_instagram_scrape_plan(
    *,
    brand_name: str | None = None,
    client_id: int | None = None,
    keywords: list[str] | None = None,
    handles: list[str] | None = None,
    negative_keywords: list[str] | None = None,
    min_relevance_score: int | None = None,
) -> dict[str, Any]:
    """
    Build keyword list + per-keyword relevance profiles for Instagram scrapes.

    Generic defaults: word-boundary matching, min_score threshold, rank by score.
    Optional enrichment from client workspace config.instagram_scrape and brand fields.
    Per-request handles / negative_keywords / min_relevance_score override defaults.
    Short ambiguous keywords (<6 chars) expand only when client config lists alternatives.
    """
    kw_in = [str(k).strip() for k in (keywords or []) if str(k).strip()]
    client: dict | None = None
    if client_id is not None and int(client_id) > 0:
        client = get_client(int(client_id))
    label = (brand_name or "").strip()
    if not label and client:
        label = (client.get("name") or "").strip()

    client_cfg = _client_instagram_scrape_config(client)
    request_override: dict[str, Any] = {}
    if handles:
        request_override["official_handles"] = handles
    if negative_keywords:
        request_override["negative_terms"] = negative_keywords
    if min_relevance_score is not None:
        request_override["min_score"] = max(1, int(min_relevance_score))

    profile = _merge_ig_relevance_profile(
        _DEFAULT_INSTAGRAM_RELEVANCE,
        client_cfg or None,
        request_override or None,
    )
    enrichment = _brand_enrichment_terms(client, label or brand_name)
    if enrichment and client:
        existing_required = list(profile.get("required_any") or ())
        profile["required_any"] = tuple(dict.fromkeys(existing_required + enrichment))

    profile_key: str | None = None
    if client:
        profile_key = (
            (client.get("slug") or "").strip().lower()
            or (client.get("name") or "").strip().lower()
            or None
        )

    expanded: list[str] = list(kw_in)
    curated = client_cfg.get("keywords") or ()
    if isinstance(curated, str):
        curated = [curated]
    curated_list = [str(k).strip() for k in curated if str(k).strip()]
    bare_short = (
        len(kw_in) == 1
        and len(_clean_ig_keyword_slug(kw_in[0])) < 6
        and bool(client_cfg)
    )
    if bare_short and curated_list:
        expanded = list(curated_list)
    elif curated_list:
        for k in curated_list:
            if k not in expanded:
                expanded.append(k)

    relevance_by_keyword: dict[str, dict[str, Any]] = {}
    if profile:
        for k in expanded:
            slug = _clean_ig_keyword_slug(k)
            if slug:
                relevance_by_keyword[slug] = profile
                relevance_by_keyword[k] = profile

    return {
        "keywords": expanded or kw_in,
        "profile_key": profile_key,
        "relevance_by_keyword": relevance_by_keyword,
        "brand_name": label or None,
        "client_id": int(client["id"]) if client else client_id,
        "relevance_profile": profile,
    }


def resolve_meta_search_query(name: str, *, category: str | None = None) -> str:
    """Map a competitor display name to an exact Meta Ad Library search query."""
    label = (name or "").strip()
    if not label:
        return ""
    key = label.lower()
    if key in FINTECH_META_SEARCH_ALIASES:
        return FINTECH_META_SEARCH_ALIASES[key]
    if _is_fintech_category(category) or key in FINTECH_BRAND_HINTS:
        for alias_key, query in FINTECH_META_SEARCH_ALIASES.items():
            if alias_key in key or key in alias_key:
                return query
    return label


def normalize_competitor_entry(
    item: str | dict[str, Any],
    *,
    category: str | None = None,
) -> dict[str, str] | None:
    """Normalize config/LLM competitor to {name, meta_search_query}."""
    if isinstance(item, str):
        name = item.strip()
        if not name:
            return None
        return {
            "name": name,
            "meta_search_query": resolve_meta_search_query(name, category=category),
        }
    if isinstance(item, dict):
        name = (
            item.get("name") or item.get("competitor") or item.get("query") or ""
        ).strip()
        if not name:
            return None
        meta_q = (
            item.get("meta_search_query")
            or item.get("meta_query")
            or item.get("search_query")
            or ""
        ).strip()
        return {
            "name": name,
            "meta_search_query": meta_q or resolve_meta_search_query(name, category=category),
        }
    return None


def page_name_is_blocked(page_name: str, *, category: str | None = None) -> bool:
    """Reject known false-positive Meta page names for a category."""
    if not page_name or not _is_fintech_category(category):
        return False
    lower = page_name.lower()
    return any(token in lower for token in FINTECH_PAGE_BLOCKLIST)


def competitor_ad_has_visual(item: dict[str, Any]) -> bool:
    """True when scraped ad has image/video/thumbnail creative (not text-only)."""
    raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
    urls = (
        item.get("thumbnail_url"),
        item.get("media_url"),
        raw.get("thumbnail_url"),
        raw.get("media_url"),
        raw.get("video_url"),
        raw.get("image_url"),
    )
    if any(u and str(u).strip() for u in urls):
        return True
    ct = str(item.get("content_type") or raw.get("display_format") or "").lower()
    return ct in ("video_ad", "image_ad", "carousel_ad")


def filter_competitor_scrape_items(
    items: list[dict[str, Any]],
    *,
    own_labels: list[str] | None = None,
    category: str | None = None,
    creative_types: set[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Post-scrape relevance filter. Returns (kept, stats)."""
    stats = {"text_only": 0, "blocklist": 0, "own_brand": 0}
    if creative_types is None:
        creative_types = {"video", "image"}
    want_visual = "text" not in creative_types
    kept: list[dict[str, Any]] = []
    for item in items:
        raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
        page_name = (raw.get("page_name") or item.get("author_username") or "").strip()
        if own_labels and any(_brand_name_matches(page_name, own) for own in own_labels):
            stats["own_brand"] += 1
            continue
        if page_name_is_blocked(page_name, category=category):
            stats["blocklist"] += 1
            continue
        if want_visual and not competitor_ad_has_visual(item):
            stats["text_only"] += 1
            continue
        kept.append(item)
    return kept, stats


def client_competitor_entries(client: dict) -> list[dict[str, str]]:
    """Competitor entries configured on a client workspace."""
    raw_items: list[str | dict[str, Any]] = []
    config = client.get("config") or {}
    if isinstance(config, str):
        try:
            config = json.loads(config)
        except (json.JSONDecodeError, TypeError):
            config = {}
    if not isinstance(config, dict):
        config = {}
    raw = config.get("competitors")
    if isinstance(raw, str):
        raw_items.extend(k.strip() for k in re.split(r"[,;\n]+", raw) if k.strip())
    elif isinstance(raw, list):
        raw_items.extend(raw)
    notes = (client.get("notes") or "").strip()
    if notes:
        for line in notes.splitlines():
            m = re.match(r"^competitors?\s*[:=]\s*(.+)$", line.strip(), re.I)
            if m:
                raw_items.extend(
                    k.strip() for k in re.split(r"[,;]+", m.group(1)) if k.strip()
                )
    category = infer_brand_category(client.get("name"), client)
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for item in raw_items:
        entry = normalize_competitor_entry(item, category=category)
        if not entry:
            continue
        key = entry["name"].lower()
        if key not in seen:
            seen.add(key)
            out.append(entry)
    return out


def client_competitors(client: dict) -> list[str]:
    """Competitor brand/page names configured on a client workspace."""
    return [e["name"] for e in client_competitor_entries(client)]


def configured_competitor_targets(client_id: int | None = None) -> list[dict]:
    """Flatten configured competitors across brand workspaces (optional filter)."""
    targets: list[dict] = []
    for client in list_clients():
        cid = int(client["id"])
        if client_id is not None and cid != int(client_id):
            continue
        own = _own_brand_labels(client)
        for entry in client_competitor_entries(client):
            if any(_brand_name_matches(entry["name"], o) for o in own):
                continue
            targets.append({
                "client_id": cid,
                "competitor": entry["name"],
                "name": entry["name"],
                "meta_search_query": entry["meta_search_query"],
            })
    return targets


def _brand_name_matches(a: str, b: str) -> bool:
    """True when two brand labels refer to the same entity (case-insensitive)."""
    x, y = (a or "").strip().lower(), (b or "").strip().lower()
    if not x or not y:
        return False
    return x == y or x in y or y in x


def find_client_by_label(label: str) -> dict | None:
    """Match a brand workspace by display name or slug (exact, then substring)."""
    needle = (label or "").strip().lower()
    if not needle:
        return None
    clients = list_clients()
    for client in clients:
        if (client.get("name") or "").strip().lower() == needle:
            return client
        if (client.get("slug") or "").strip().lower() == needle:
            return client
    for client in clients:
        name = (client.get("name") or "").strip().lower()
        slug = (client.get("slug") or "").strip().lower()
        if needle in name or needle in slug or name in needle:
            return client
    return None


def _own_brand_labels(client: dict | None, brand_name: str | None = None) -> list[str]:
    labels: list[str] = []
    if brand_name and brand_name.strip():
        labels.append(brand_name.strip())
    if client:
        for key in ("name", "slug"):
            val = (client.get(key) or "").strip()
            if val:
                labels.append(val)
    return labels


def _brand_matches_client_workspace(brand_label: str, client: dict | None) -> bool:
    """True when the typed brand refers to the selected workspace (not a different product)."""
    if not client:
        return False
    label = (brand_label or "").strip()
    if not label:
        return True
    return any(_brand_name_matches(label, o) for o in _own_brand_labels(client))


def _entries_from_competitor_names(
    names: list[str],
    *,
    category: str | None = None,
    own_labels: list[str] | None = None,
) -> list[dict[str, str]]:
    """Normalize explicit competitor names for scrape/resolve."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in names:
        entry = normalize_competitor_entry(raw, category=category)
        if not entry:
            continue
        if own_labels and any(_brand_name_matches(entry["name"], o) for o in own_labels):
            continue
        key = entry["name"].lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(entry)
    return out


def filter_out_own_brand(names: list[str], own_labels: list[str]) -> list[str]:
    """Remove the user's own brand from a competitor scrape list."""
    if not own_labels:
        return names
    out: list[str] = []
    seen: set[str] = set()
    for name in names:
        n = (name or "").strip()
        if not n:
            continue
        key = n.lower()
        if key in seen:
            continue
        if any(_brand_name_matches(n, own) for own in own_labels):
            continue
        seen.add(key)
        out.append(n)
    return out


def discover_competitors_llm(
    brand_name: str,
    *,
    category: str | None = None,
    count: int = 8,
    client: dict | None = None,
) -> list[dict[str, str]]:
    """Suggest direct paid-social competitors when none are configured."""
    brand = (brand_name or "").strip()
    if not brand:
        return []
    try:
        from script_generator import call_llm, llm_available
    except ImportError:
        return []
    if not llm_available():
        return []

    count = max(5, min(10, int(count or 8)))
    category = category or infer_brand_category(brand, client)
    category_line = (
        f"Industry/category: {category.strip()}\n" if category and category.strip() else ""
    )
    context_lines: list[str] = []
    if client:
        website = (client.get("website_url") or client.get("website") or "").strip()
        if website:
            context_lines.append(f"Website: {website[:300]}")
        voice = (client.get("brand_voice") or "").strip()
        if voice:
            context_lines.append(f"Brand voice: {voice[:400]}")
        notes = (client.get("notes") or "").strip()
        if notes:
            context_lines.append(f"Notes: {notes[:500]}")
    context_block = "\n".join(context_lines)
    if context_block:
        context_block = f"\nBrand context:\n{context_block}\n"

    vertical_rules = ""
    if _is_fintech_category(category) or brand.lower() in FINTECH_BRAND_HINTS:
        vertical_rules = (
            "\nThis is fintech / earned-wage-access / cash-advance. Only list direct competitors "
            "in the SAME category (e.g. Earnin, Brigit, MoneyLion, Albert, Possible, Cleo, "
            "FloatMe, The Dave App).\n"
            'For Dave use meta_search_query "The Dave App" — NOT "Dave" (that matches Dave Ramsey, '
            "Dave & Buster's, etc.).\n"
            "Use exact Meta Ad Library page search names in meta_search_query.\n"
        )
    elif _is_ugc_category(category) or brand.lower() in UGC_BRAND_HINTS:
        vertical_rules = (
            "\nThis is UGC / creator marketing / AI ad-creation SaaS (tools brands use to make "
            "social video ads — NOT generic fintech, banking, or unrelated consumer apps).\n"
            "Only list direct competitors in the SAME space, e.g. Billo, Insense, Trend, Aspire, "
            "Cohley, Superfiliate, Arcads, Creatify, Waymark, Colossyan, HeyGen, InVideo, "
            "AdCreative.ai, Pictory.\n"
            "Do NOT list earned-wage-access, neobank, or cash-advance apps unless the brand is "
            "explicitly in fintech.\n"
            "Use exact Meta Ad Library advertiser page names in meta_search_query.\n"
        )
    prompt = (
        f'List {count} direct paid-social advertising competitors for the brand "{brand}".\n'
        f"{category_line}"
        f"{context_block}"
        f"{vertical_rules}"
        "These should be brands that run Meta/Facebook/Instagram video or image ads in the same space.\n"
        f'Do NOT include "{brand}" or close spelling variants.\n'
        "Do NOT include unrelated verticals (e.g. fintech cash-advance apps for a UGC SaaS brand).\n"
        'Return JSON: {"competitors": [{"name": "Display Name", "meta_search_query": "Exact Meta search"}, ...]}'
        "\nYou may also use a string array if meta_search_query equals name."
    )
    try:
        raw = call_llm(
            [
                {
                    "role": "system",
                    "content": (
                        "You help performance marketers find competitor brands for ad research. "
                        "Respond with valid JSON only."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            json_mode=True,
            temperature=0.4,
            max_tokens=800,
        )
        parsed = json.loads(raw)
        raw_list = parsed.get("competitors") or parsed.get("names") or []
        if not isinstance(raw_list, list):
            return []
        entries: list[dict[str, str]] = []
        for item in raw_list:
            entry = normalize_competitor_entry(item, category=category)
            if entry:
                entries.append(entry)
        own = [brand]
        filtered: list[dict[str, str]] = []
        seen: set[str] = set()
        for entry in entries:
            name = entry["name"]
            if any(_brand_name_matches(name, own) for own in own):
                continue
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            filtered.append(entry)
        return filtered[:count]
    except Exception:
        return []


def resolve_competitors_for_brand(
    *,
    brand_name: str | None = None,
    client_id: int | None = None,
    allow_llm: bool = True,
    explicit_competitors: list[str] | None = None,
) -> dict:
    """
    Resolve competitor brand names to scrape for a given brand workspace.

    Priority: user-provided list → configured client competitors (when brand matches
    workspace) → LLM suggestions (when allowed).
    Never includes the user's own brand in the returned list.
    """
    client: dict | None = None
    if client_id is not None and int(client_id) > 0:
        client = get_client(int(client_id))
    label = (brand_name or "").strip()
    if client is None and label:
        client = find_client_by_label(label)
    if not label and client:
        label = (client.get("name") or "").strip()

    own = _own_brand_labels(client, label)
    category = infer_brand_category(label, client)
    entries: list[dict[str, str]] = []
    source = "none"

    if explicit_competitors:
        entries = _entries_from_competitor_names(
            explicit_competitors, category=category, own_labels=own,
        )
        if entries:
            source = "manual"

    if not entries and client:
        config_entries = client_competitor_entries(client)
        if config_entries and _brand_matches_client_workspace(label, client):
            entries = config_entries
            source = "config"

    if entries:
        filtered_entries: list[dict[str, str]] = []
        seen: set[str] = set()
        for entry in entries:
            if any(_brand_name_matches(entry["name"], o) for o in own):
                continue
            key = entry["name"].lower()
            if key in seen:
                continue
            seen.add(key)
            filtered_entries.append(entry)
        entries = filtered_entries

    if not entries and allow_llm and label:
        discovered = discover_competitors_llm(label, category=category, client=client)
        if discovered:
            entries = discovered
            source = "llm"

    competitors = [e["name"] for e in entries]
    search_queries = {e["name"]: e["meta_search_query"] for e in entries}

    tag_client_id = int(client["id"]) if client else client_id
    return {
        "brand_name": label or None,
        "client_id": tag_client_id,
        "competitors": competitors,
        "targets": [
            {
                "name": e["name"],
                "competitor": e["name"],
                "meta_search_query": e["meta_search_query"],
                "client_id": tag_client_id,
            }
            for e in entries
        ],
        "search_queries": search_queries,
        "category": category,
        "source": source,
        "own_brand_filtered": bool(own),
        "own_labels": own,
    }


def _new_ingest_api_key() -> str:
    import secrets
    return secrets.token_hex(32)


def create_client(name: str, slug: str, **kwargs) -> int:
    ingest_key = kwargs.get("ingest_api_key") or _new_ingest_api_key()
    with conn() as c:
        cur = c.execute(
            "INSERT INTO client_workspaces "
            "(name, slug, logo_url, brand_colors, brand_fonts, brand_voice, "
            "website_url, notes, user_id, ingest_api_key, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (name, slug, kwargs.get("logo_url"), kwargs.get("brand_colors"),
             kwargs.get("brand_fonts"), kwargs.get("brand_voice"),
             kwargs.get("website_url"), kwargs.get("notes"),
             _uid(), ingest_key, int(time.time())))
        return cur.lastrowid


def _parse_client_row(row: dict) -> dict:
    d = dict(row)
    raw = d.pop("config_json", None)
    try:
        d["config"] = json.loads(raw) if raw else {}
    except (json.JSONDecodeError, TypeError):
        d["config"] = {}
    return d


def get_client(cid: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM client_workspaces WHERE id=? AND user_id=?",
            (cid, _uid()),
        ).fetchone()
        return _parse_client_row(r) if r else None


def get_client_autonomy_mode(cid: int) -> str | None:
    """Per-client autonomy override from config_json.autonomy_mode."""
    client = get_client(cid)
    if not client:
        return None
    mode = (client.get("config") or {}).get("autonomy_mode", "")
    mode = str(mode).strip().lower()
    if mode in ("manual", "hitl", "autonomous"):
        return mode
    return None


def update_client(cid: int, **kwargs) -> bool:
    allowed = {"name", "slug", "logo_url", "brand_colors", "brand_fonts",
               "brand_voice", "website_url", "notes", "config", "config_json"}
    if "config" in kwargs:
        kwargs["config_json"] = json.dumps(kwargs.pop("config"))
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return False
    with conn() as c:
        cur = c.execute(
            f"UPDATE client_workspaces SET {', '.join(f'{k}=?' for k, _ in sets)} "
            f"WHERE id=? AND user_id=?",
            [v for _, v in sets] + [cid, _uid()],
        )
        return cur.rowcount > 0


def set_episode_publish_status(eid: int, status: str | None) -> None:
    with conn() as c:
        c.execute(
            "UPDATE episodes SET publish_status=? WHERE id=? AND user_id=?",
            (status, eid, _uid()),
        )


def list_pending_publish_episodes(limit: int = 100) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM episodes WHERE user_id=? AND publish_status=? "
            "ORDER BY created_at DESC LIMIT ?",
            (_uid(), "pending_review", limit),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["config"] = json.loads(d.get("config_json") or "{}")
            out.append(d)
        return out


def delete_client(cid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM client_workspaces WHERE id=? AND user_id=?",
                  (cid, _uid()))


def get_client_for_ingest(client_id: int, api_key: str) -> dict | None:
    """Resolve brand workspace by id + ingest API key (no JWT)."""
    with conn() as c:
        r = c.execute(
            "SELECT * FROM client_workspaces WHERE id=? AND ingest_api_key=?",
            (client_id, api_key),
        ).fetchone()
        return _parse_client_row(r) if r else None


def rotate_client_ingest_key(cid: int) -> str | None:
    """Regenerate ingest API key for a brand owned by current user."""
    key = _new_ingest_api_key()
    with conn() as c:
        cur = c.execute(
            "UPDATE client_workspaces SET ingest_api_key=? "
            "WHERE id=? AND user_id=?",
            (key, cid, _uid()),
        )
        if cur.rowcount == 0:
            return None
    return key


def ensure_client_ingest_key(cid: int) -> str | None:
    """Return existing ingest key or create one for brand owned by current user."""
    client = get_client(cid)
    if not client or client.get("user_id") != _uid():
        return None
    if client.get("ingest_api_key"):
        return client["ingest_api_key"]
    key = _new_ingest_api_key()
    with conn() as c:
        c.execute(
            "UPDATE client_workspaces SET ingest_api_key=? WHERE id=?",
            (key, cid),
        )
    return key


def _owned_client_id(client_id: int) -> bool:
    with conn() as c:
        r = c.execute(
            "SELECT 1 FROM client_workspaces WHERE id=? AND user_id=?",
            (client_id, _uid()),
        ).fetchone()
        return r is not None


# ---------- brand research assets (scoped by client_id) ----------


def list_brand_niches(client_id: int) -> list[dict]:
    with conn() as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT * FROM brand_niches WHERE client_id=? AND user_id=? "
                "ORDER BY created_at DESC",
                (client_id, _uid()),
            )
        ]


def create_brand_niche(client_id: int, **kwargs) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO brand_niches "
            "(user_id, client_id, name, tone, content_style, vocabulary, "
            "example_hooks, notes, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                _uid(), client_id, kwargs["name"],
                kwargs.get("tone"), kwargs.get("content_style"),
                kwargs.get("vocabulary"), kwargs.get("example_hooks"),
                kwargs.get("notes"), now,
            ),
        )
        return cur.lastrowid


def delete_brand_niche(nid: int, client_id: int) -> None:
    with conn() as c:
        c.execute(
            "DELETE FROM brand_niches WHERE id=? AND client_id=? AND user_id=?",
            (nid, client_id, _uid()),
        )


def list_brand_rules(client_id: int) -> list[dict]:
    with conn() as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT * FROM brand_rules WHERE client_id=? AND user_id=? "
                "ORDER BY priority DESC, created_at DESC",
                (client_id, _uid()),
            )
        ]


def create_brand_rule(client_id: int, **kwargs) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO brand_rules "
            "(user_id, client_id, rule_type, content, priority, active, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                _uid(), client_id,
                kwargs.get("rule_type", "general"),
                kwargs["content"],
                int(kwargs.get("priority") or 0),
                1 if kwargs.get("active", True) else 0,
                now,
            ),
        )
        return cur.lastrowid


def delete_brand_rule(rid: int, client_id: int) -> None:
    with conn() as c:
        c.execute(
            "DELETE FROM brand_rules WHERE id=? AND client_id=? AND user_id=?",
            (rid, client_id, _uid()),
        )


def _script_row_dict(r) -> dict:
    d = dict(r)
    try:
        d["raw"] = json.loads(d.get("raw_json") or "{}")
    except (json.JSONDecodeError, TypeError):
        d["raw"] = {}
    return d


def list_generated_scripts(client_id: int) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM generated_scripts WHERE client_id=? AND user_id=? "
            "ORDER BY created_at DESC",
            (client_id, _uid()),
        )
        return [_script_row_dict(r) for r in rows]


def create_generated_script(client_id: int, **kwargs) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO generated_scripts "
            "(user_id, client_id, scraped_content_id, title, script_text, hook_text, "
            "angle, status, source, raw_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                _uid(), client_id,
                kwargs.get("scraped_content_id"),
                kwargs["title"],
                kwargs.get("script_text"),
                kwargs.get("hook_text"),
                kwargs.get("angle"),
                kwargs.get("status", "draft"),
                kwargs.get("source", "manual"),
                json.dumps(kwargs.get("raw") or {}),
                now,
            ),
        )
        return cur.lastrowid


def delete_generated_script(sid: int, client_id: int) -> None:
    with conn() as c:
        c.execute(
            "DELETE FROM generated_scripts WHERE id=? AND client_id=? AND user_id=?",
            (sid, client_id, _uid()),
        )


def list_broll_clips(client_id: int) -> list[dict]:
    with conn() as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT * FROM broll_clips WHERE client_id=? AND user_id=? "
                "ORDER BY created_at DESC",
                (client_id, _uid()),
            )
        ]


def create_broll_clip(client_id: int, **kwargs) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO broll_clips "
            "(user_id, client_id, title, file_path, tags, duration_s, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                _uid(), client_id, kwargs["title"],
                kwargs.get("file_path"), kwargs.get("tags"),
                kwargs.get("duration_s"), kwargs.get("status", "active"), now,
            ),
        )
        return cur.lastrowid


def delete_broll_clip(bid: int, client_id: int) -> None:
    with conn() as c:
        c.execute(
            "DELETE FROM broll_clips WHERE id=? AND client_id=? AND user_id=?",
            (bid, client_id, _uid()),
        )


def create_scraped_content_for_user(user_id: int, **kwargs) -> int:
    """Insert scraped content as a specific user (webhook ingest)."""
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO scraped_content "
            "(client_id, platform, source_url, author_username, views, likes, "
            "comments, shares, saves, engagement_rate, caption, hook, hashtags, "
            "transcript, why_it_works, content_type, topic, status, raw_json, "
            "analysis_json, thumbnail_url, user_id, scraped_at, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                kwargs.get("client_id"),
                kwargs.get("platform", "instagram"),
                kwargs.get("source_url"),
                kwargs.get("author_username"),
                int(kwargs.get("views") or 0),
                int(kwargs.get("likes") or 0),
                int(kwargs.get("comments") or 0),
                int(kwargs.get("shares") or 0),
                int(kwargs.get("saves") or 0),
                kwargs.get("engagement_rate"),
                kwargs.get("caption"),
                kwargs.get("hook"),
                kwargs.get("hashtags"),
                kwargs.get("transcript"),
                kwargs.get("why_it_works"),
                kwargs.get("content_type", "reel"),
                kwargs.get("topic"),
                kwargs.get("status", "new"),
                json.dumps(kwargs.get("raw") or kwargs.get("raw_json") or {}),
                json.dumps(kwargs.get("analysis") or {}),
                kwargs.get("thumbnail_url"),
                user_id,
                kwargs.get("scraped_at") or now,
                kwargs.get("created_at") or now,
            ),
        )
        return cur.lastrowid


# ---------- hook variants ----------

def list_hook_variants(client_id: int | None = None) -> list[dict]:
    with conn() as c:
        uid = _uid()
        if client_id:
            rows = c.execute(
                "SELECT * FROM hook_variants WHERE client_id=? AND user_id=? "
                "ORDER BY created_at DESC", (client_id, uid))
        else:
            rows = c.execute(
                "SELECT * FROM hook_variants WHERE user_id=? ORDER BY created_at DESC",
                (uid,))
        result = []
        for r in rows:
            d = dict(r)
            d["hooks"] = json.loads(d.get("hooks_json") or "[]")
            d["avatar_configs"] = json.loads(
                d.get("avatar_configs_json") or "[]")
            result.append(d)
        return result


def create_hook_variant(product_name: str, original_script: str,
                        hooks: list, client_id: int | None = None,
                        avatar_configs: list | None = None) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO hook_variants "
            "(client_id, product_name, original_script, hooks_json, "
            "avatar_configs_json, user_id, created_at) VALUES (?,?,?,?,?,?,?)",
            (client_id, product_name, original_script,
             json.dumps(hooks), json.dumps(avatar_configs or []),
             _uid(), int(time.time())))
        return cur.lastrowid


def get_hook_variant(hid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM hook_variants WHERE id=?",
                       (hid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["hooks"] = json.loads(d.get("hooks_json") or "[]")
        d["avatar_configs"] = json.loads(
            d.get("avatar_configs_json") or "[]")
        return d


def delete_hook_variant(hid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM hook_variants WHERE id=? AND user_id=?",
                  (hid, _uid()))


# ---------- ad creatives ----------

def list_ad_creatives(client_id: int | None = None) -> list[dict]:
    with conn() as c:
        uid = _uid()
        if client_id:
            rows = c.execute(
                "SELECT * FROM ad_creatives WHERE client_id=? AND user_id=? "
                "ORDER BY created_at DESC", (client_id, uid))
        else:
            rows = c.execute(
                "SELECT * FROM ad_creatives WHERE user_id=? ORDER BY created_at DESC",
                (uid,))
        return [dict(r) for r in rows]


def create_ad_creative(**kwargs) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO ad_creatives "
            "(client_id, hook_variant_id, name, platform, format, "
            "caption_style, script, hook_text, cta_text, status, user_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (kwargs.get("client_id"), kwargs.get("hook_variant_id"),
             kwargs.get("name", "Untitled"), kwargs.get("platform", "meta"),
             kwargs.get("format", "9:16"),
             kwargs.get("caption_style", "tiktok_bounce"),
             kwargs.get("script"), kwargs.get("hook_text"),
             kwargs.get("cta_text"), kwargs.get("status", "draft"),
             _uid(), int(time.time())))
        return cur.lastrowid


def get_ad_creative(aid: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM ad_creatives WHERE id=? AND user_id=?",
            (aid, _uid()),
        ).fetchone()
        return dict(r) if r else None


def update_ad_creative(aid: int, **kwargs) -> None:
    allowed = {"name", "platform", "format", "caption_style", "video_path",
               "thumbnail_path", "script", "hook_text", "cta_text",
               "status", "meta_ad_id"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE ad_creatives SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=?"
        c.execute(sql, [v for _, v in sets] + [aid])


def delete_ad_creative(aid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM ad_creatives WHERE id=? AND user_id=?",
                  (aid, _uid()))


# ---------- creative performance ----------

def upsert_creative_performance(creative_id: int, platform: str = "meta",
                                **metrics) -> int:
    with conn() as c:
        existing = c.execute(
            "SELECT id FROM creative_performance "
            "WHERE creative_id=? AND platform=?",
            (creative_id, platform)).fetchone()
        if existing:
            sets = []
            vals = []
            for k in ("impressions", "clicks", "ctr", "cpa", "roas",
                       "spend", "conversions"):
                if k in metrics:
                    sets.append(f"{k}=?")
                    vals.append(metrics[k])
            if sets:
                sets.append("recorded_at=?")
                vals.append(int(time.time()))
                vals.append(existing[0])
                c.execute("UPDATE creative_performance SET " +
                          ",".join(sets) + " WHERE id=?", vals)
            return existing[0]
        cur = c.execute(
            "INSERT INTO creative_performance "
            "(creative_id, platform, impressions, clicks, ctr, cpa, roas, "
            "spend, conversions, recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (creative_id, platform,
             metrics.get("impressions", 0), metrics.get("clicks", 0),
             metrics.get("ctr", 0), metrics.get("cpa", 0),
             metrics.get("roas", 0), metrics.get("spend", 0),
             metrics.get("conversions", 0), int(time.time())))
        return cur.lastrowid


def get_creative_performance(creative_id: int) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM creative_performance WHERE creative_id=?",
            (creative_id,))]


# ---------- winning ads ----------

WINNING_SCORE_THRESHOLD = 75.0
PERF_CTR_THRESHOLD = 2.0
PERF_ROAS_THRESHOLD = 2.0
PERF_CONVERSIONS_THRESHOLD = 10


def _json_load(val: Any, default: Any = None) -> Any:
    if val is None:
        return default if default is not None else {}
    if isinstance(val, (dict, list)):
        return val
    try:
        return json.loads(val)
    except (TypeError, json.JSONDecodeError):
        return default if default is not None else {}


def _winning_row(d: dict) -> dict:
    out = dict(d)
    out["creative_score"] = _json_load(out.pop("creative_score_json", None), {})
    out["performance"] = _json_load(out.pop("performance_json", None), {})
    out["config"] = _json_load(out.pop("config_json", None), {})
    return out


def _variant_row(d: dict) -> dict:
    out = dict(d)
    out["concept"] = _json_load(out.pop("concept_json", None), {})
    return out


def list_winning_ads(client_id: int | None = None, limit: int = 100) -> list[dict]:
    uid = _uid()
    with conn() as c:
        if client_id:
            rows = c.execute(
                "SELECT * FROM winning_ads WHERE user_id=? AND client_id=? "
                "ORDER BY created_at DESC LIMIT ?",
                (uid, client_id, limit),
            )
        else:
            rows = c.execute(
                "SELECT * FROM winning_ads WHERE user_id=? "
                "ORDER BY created_at DESC LIMIT ?",
                (uid, limit),
            )
        return [_winning_row(dict(r)) for r in rows]


def get_winning_ad(wid: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM winning_ads WHERE id=? AND user_id=?",
            (wid, _uid()),
        ).fetchone()
        return _winning_row(dict(r)) if r else None


def get_winning_ad_by_source(source_type: str, source_id: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM winning_ads WHERE source_type=? AND source_id=? AND user_id=?",
            (source_type, source_id, _uid()),
        ).fetchone()
        return _winning_row(dict(r)) if r else None


def create_winning_ad(**kwargs) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO winning_ads "
            "(user_id, client_id, source_type, source_id, episode_id, creative_id, "
            "variant_parent_id, title, hook_text, script_text, angle, format, "
            "mark_reason, winning_score, creative_score_json, performance_json, "
            "config_json, notes, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                _uid(),
                kwargs.get("client_id"),
                kwargs.get("source_type", "manual"),
                kwargs.get("source_id"),
                kwargs.get("episode_id"),
                kwargs.get("creative_id"),
                kwargs.get("variant_parent_id"),
                kwargs.get("title", "Winning ad"),
                kwargs.get("hook_text"),
                kwargs.get("script_text"),
                kwargs.get("angle"),
                kwargs.get("format"),
                kwargs.get("mark_reason", "manual"),
                float(kwargs.get("winning_score") or 0),
                json.dumps(kwargs.get("creative_score") or {}),
                json.dumps(kwargs.get("performance") or {}),
                json.dumps(kwargs.get("config") or {}),
                kwargs.get("notes"),
                now,
                now,
            ),
        )
        return cur.lastrowid


def update_winning_ad(wid: int, **kwargs) -> None:
    allowed = {
        "title", "hook_text", "script_text", "angle", "format",
        "notes", "winning_score", "mark_reason",
    }
    sets: list[tuple[str, Any]] = []
    for k, v in kwargs.items():
        if k in allowed:
            sets.append((k, v))
        elif k == "creative_score":
            sets.append(("creative_score_json", json.dumps(v)))
        elif k == "performance":
            sets.append(("performance_json", json.dumps(v)))
        elif k == "config":
            sets.append(("config_json", json.dumps(v)))
    if not sets:
        return
    sets.append(("updated_at", int(time.time())))
    sql = "UPDATE winning_ads SET " + ",".join(f"{k}=?" for k, _ in sets) + " WHERE id=? AND user_id=?"
    with conn() as c:
        c.execute(sql, [v for _, v in sets] + [wid, _uid()])


def delete_winning_ad(wid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM winning_ads WHERE id=? AND user_id=?", (wid, _uid()))


def list_winning_ad_variants(winning_ad_id: int) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM winning_ad_variants WHERE winning_ad_id=? AND user_id=? "
            "ORDER BY id ASC",
            (winning_ad_id, _uid()),
        )
        return [_variant_row(dict(r)) for r in rows]


def create_winning_ad_variant(winning_ad_id: int, **kwargs) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO winning_ad_variants "
            "(winning_ad_id, user_id, variant_type, dimension_value, concept_json, "
            "hook_variant_id, episode_id, creative_id, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                winning_ad_id,
                _uid(),
                kwargs.get("variant_type", "hook"),
                kwargs.get("dimension_value"),
                json.dumps(kwargs.get("concept") or {}),
                kwargs.get("hook_variant_id"),
                kwargs.get("episode_id"),
                kwargs.get("creative_id"),
                kwargs.get("status", "preview"),
                int(time.time()),
            ),
        )
        return cur.lastrowid


def update_winning_ad_variant(vid: int, **kwargs) -> None:
    allowed = {
        "dimension_value", "hook_variant_id", "episode_id",
        "creative_id", "status",
    }
    sets: list[tuple[str, Any]] = []
    for k, v in kwargs.items():
        if k in allowed:
            sets.append((k, v))
        elif k == "concept":
            sets.append(("concept_json", json.dumps(v)))
    if not sets:
        return
    sql = (
        "UPDATE winning_ad_variants SET "
        + ",".join(f"{k}=?" for k, _ in sets)
        + " WHERE id=? AND user_id=?"
    )
    with conn() as c:
        c.execute(sql, [v for _, v in sets] + [vid, _uid()])


def count_winning_ad_variants(winning_ad_id: int) -> int:
    with conn() as c:
        row = c.execute(
            "SELECT COUNT(*) FROM winning_ad_variants WHERE winning_ad_id=? AND user_id=?",
            (winning_ad_id, _uid()),
        ).fetchone()
        return int(row[0]) if row else 0


def performance_qualifies_as_winner(perf: dict | None) -> bool:
    if not perf:
        return False
    ctr = float(perf.get("ctr") or 0)
    roas = float(perf.get("roas") or 0)
    conversions = int(perf.get("conversions") or 0)
    impressions = int(perf.get("impressions") or 0)
    clicks = int(perf.get("clicks") or 0)
    if impressions > 0 and clicks > 0 and ctr == 0:
        ctr = (clicks / impressions) * 100
    return (
        ctr >= PERF_CTR_THRESHOLD
        or roas >= PERF_ROAS_THRESHOLD
        or conversions >= PERF_CONVERSIONS_THRESHOLD
    )


# ---------- video editor projects ----------

def list_editor_projects(client_id: int | None = None) -> list[dict]:
    with conn() as c:
        uid = _uid()
        if client_id:
            rows = c.execute(
                "SELECT * FROM video_editor_projects WHERE client_id=? AND user_id=? "
                "ORDER BY updated_at DESC", (client_id, uid))
        else:
            rows = c.execute(
                "SELECT * FROM video_editor_projects WHERE user_id=? ORDER BY updated_at DESC",
                (uid,))
        result = []
        for r in rows:
            d = dict(r)
            d["timeline"] = json.loads(d.get("timeline_json") or "[]")
            result.append(d)
        return result


def create_editor_project(name: str, client_id: int | None = None,
                          **kwargs) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO video_editor_projects "
            "(client_id, name, timeline_json, resolution_w, resolution_h, "
            "fps, status, user_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (client_id, name, json.dumps(kwargs.get("timeline", [])),
             kwargs.get("resolution_w", 720), kwargs.get("resolution_h", 1280),
             kwargs.get("fps", 30), "editing", _uid(), now, now))
        return cur.lastrowid


def get_editor_project(pid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM video_editor_projects WHERE id=?",
                       (pid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["timeline"] = json.loads(d.get("timeline_json") or "[]")
        return d


def update_editor_project(pid: int, **kwargs) -> None:
    allowed = {"name", "resolution_w", "resolution_h", "fps",
               "duration_s", "output_path", "status"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if "timeline" in kwargs:
        sets.append(("timeline_json", json.dumps(kwargs["timeline"])))
    sets.append(("updated_at", int(time.time())))
    with conn() as c:
        sql = "UPDATE video_editor_projects SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=?"
        c.execute(sql, [v for _, v in sets] + [pid])


def delete_editor_project(pid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM video_editor_projects WHERE id=? AND user_id=?",
                  (pid, _uid()))


# ---------- export jobs ----------

def list_export_jobs(creative_id: int | None = None) -> list[dict]:
    with conn() as c:
        uid = _uid()
        if creative_id:
            rows = c.execute(
                "SELECT * FROM export_jobs WHERE creative_id=? AND user_id=? "
                "ORDER BY created_at DESC", (creative_id, uid))
        else:
            rows = c.execute(
                "SELECT * FROM export_jobs WHERE user_id=? ORDER BY created_at DESC",
                (uid,))
        return [dict(r) for r in rows]


def create_export_job(**kwargs) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO export_jobs "
            "(creative_id, client_id, platform, format, aspect_ratio, "
            "max_duration_s, max_file_mb, status, user_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (kwargs.get("creative_id"), kwargs.get("client_id"),
             kwargs["platform"], kwargs["format"],
             kwargs.get("aspect_ratio", "9:16"),
             kwargs.get("max_duration_s"), kwargs.get("max_file_mb"),
             "pending", _uid(), int(time.time())))
        return cur.lastrowid


def get_export_job(eid: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM export_jobs WHERE id=? AND user_id=?",
            (eid, _uid()),
        ).fetchone()
        return dict(r) if r else None


def update_export_job(eid: int, **kwargs) -> None:
    allowed = {"status", "output_path", "error"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE export_jobs SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=? AND user_id=?"
        c.execute(sql, [v for _, v in sets] + [eid, _uid()])


# ---------- team members ----------

def list_team_members() -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM team_members WHERE user_id=? ORDER BY name",
            (_uid(),))]


def create_team_member(name: str, email: str, role: str = "viewer",
                       avatar_url: str | None = None) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO team_members (name, email, role, avatar_url, "
            "active, user_id, created_at) VALUES (?,?,?,?,1,?,?)",
            (name, email, role, avatar_url, _uid(), int(time.time())))
        return cur.lastrowid


def get_team_member(mid: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM team_members WHERE id=? AND user_id=?",
            (mid, _uid()),
        ).fetchone()
        return dict(r) if r else None


def update_team_member(mid: int, **kwargs) -> None:
    allowed = {"name", "email", "role", "avatar_url", "active"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE team_members SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=? AND user_id=?"
        c.execute(sql, [v for _, v in sets] + [mid, _uid()])


def delete_team_member(mid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM team_members WHERE id=? AND user_id=?",
                  (mid, _uid()))


def get_user_role(user_id: int) -> str:
    """Get effective role: 'admin' for account owners, or the team member role."""
    with conn() as c:
        user = c.execute("SELECT id FROM users WHERE id=?", (user_id,)).fetchone()
        if not user:
            return "viewer"
        member = c.execute(
            "SELECT role FROM team_members WHERE email=(SELECT email FROM users WHERE id=?)",
            (user_id,)).fetchone()
        if member:
            return member["role"]
        return "admin"


# ---------- approval requests ----------

def list_approvals(status: str | None = None) -> list[dict]:
    uid = _uid()
    with conn() as c:
        if status:
            rows = c.execute(
                "SELECT * FROM approval_requests WHERE status=? AND user_id=? "
                "ORDER BY created_at DESC", (status, uid))
        else:
            rows = c.execute(
                "SELECT * FROM approval_requests WHERE user_id=? ORDER BY created_at DESC",
                (uid,))
        return [dict(r) for r in rows]


def create_approval(creative_id: int, requester_id: int | None = None,
                    reviewer_id: int | None = None,
                    note: str = "") -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO approval_requests "
            "(creative_id, requester_id, reviewer_id, status, note, "
            "user_id, created_at) VALUES (?,?,?,?,?,?,?)",
            (creative_id, requester_id, reviewer_id, "pending", note,
             _uid(), int(time.time())))
        return cur.lastrowid


def decide_approval(aid: int, status: str, decision_note: str = "") -> bool:
    with conn() as c:
        cur = c.execute(
            "UPDATE approval_requests SET status=?, decision_note=?, "
            "decided_at=? WHERE id=? AND user_id=?",
            (status, decision_note, int(time.time()), aid, _uid()),
        )
        return cur.rowcount > 0


def get_approval(aid: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM approval_requests WHERE id=? AND user_id=?",
            (aid, _uid()),
        ).fetchone()
        return dict(r) if r else None


# ---------- product interactions ----------

def list_product_interactions(client_id: int | None = None) -> list[dict]:
    with conn() as c:
        uid = _uid()
        if client_id:
            rows = c.execute(
                "SELECT * FROM product_interactions WHERE client_id=? AND user_id=? "
                "ORDER BY created_at DESC", (client_id, uid))
        else:
            rows = c.execute(
                "SELECT * FROM product_interactions WHERE user_id=? "
                "ORDER BY created_at DESC", (uid,))
        return [dict(r) for r in rows]


def create_product_interaction(**kwargs) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO product_interactions "
            "(client_id, product_name, product_ref_image, avatar_ref_image, "
            "interaction_type, prompt_override, status, user_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (kwargs.get("client_id"), kwargs["product_name"],
             kwargs.get("product_ref_image"), kwargs.get("avatar_ref_image"),
             kwargs.get("interaction_type", "hold"),
             kwargs.get("prompt_override"), "draft", _uid(), int(time.time())))
        return cur.lastrowid


def get_product_interaction(pid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM product_interactions WHERE id=?",
                       (pid,)).fetchone()
        return dict(r) if r else None


def update_product_interaction(pid: int, **kwargs) -> None:
    allowed = {"product_name", "product_ref_image", "avatar_ref_image",
               "interaction_type", "prompt_override", "output_video",
               "output_thumbnail", "status"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE product_interactions SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=?"
        c.execute(sql, [v for _, v in sets] + [pid])


def delete_product_interaction(pid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM product_interactions WHERE id=? AND user_id=?",
                  (pid, _uid()))


# ---------- competitor ads ----------

def list_competitor_ads(client_id: int | None = None) -> list[dict]:
    with conn() as c:
        uid = _uid()
        if client_id is not None and int(client_id) > 0:
            rows = c.execute(
                "SELECT * FROM competitor_ads WHERE client_id=? AND user_id=? "
                "ORDER BY scraped_at DESC", (int(client_id), uid))
        else:
            rows = c.execute(
                "SELECT * FROM competitor_ads WHERE user_id=? ORDER BY scraped_at DESC",
                (uid,))
        result = []
        for r in rows:
            d = dict(r)
            d["analysis"] = json.loads(d.get("analysis_json") or "{}")
            d["raw"] = json.loads(d.get("raw_json") or "{}")
            result.append(d)
        return result


def create_competitor_ad(**kwargs) -> int:
    uid = _uid()
    platform = kwargs.get("platform", "meta")
    ad_id = (str(kwargs.get("ad_id")).strip() if kwargs.get("ad_id") is not None else "") or None
    ad_url = (str(kwargs.get("ad_url")).strip() if kwargs.get("ad_url") is not None else "") or None
    now = int(time.time())

    raw = kwargs.get("raw") if isinstance(kwargs.get("raw"), dict) else kwargs.get("raw_json")
    raw_json = json.dumps(raw or {})
    analysis_json = json.dumps(kwargs.get("analysis") or {})

    # Durable upsert/dedupe: prefer (platform, ad_id, user_id), else (platform, ad_url, user_id).
    existing_id = None
    with conn() as c:
        if ad_id:
            row = c.execute(
                "SELECT id FROM competitor_ads WHERE user_id=? AND platform=? AND ad_id=?",
                (uid, platform, ad_id),
            ).fetchone()
            existing_id = int(row[0]) if row else None
        elif ad_url:
            row = c.execute(
                "SELECT id FROM competitor_ads WHERE user_id=? AND platform=? AND ad_url=?",
                (uid, platform, ad_url),
            ).fetchone()
            existing_id = int(row[0]) if row else None

        if existing_id:
            c.execute(
                "UPDATE competitor_ads SET "
                "client_id=?, competitor_name=?, platform=?, ad_id=?, page_id=?, page_name=?, "
                "ad_url=?, landing_url=?, ad_snapshot_url=?, hook_text=?, script_text=?, "
                "media_type=?, cta_text=?, duration_s=?, estimated_spend=?, "
                "raw_json=?, analysis_json=?, media_url=?, video_url=?, thumbnail_url=?, scraped_at=? "
                "WHERE id=? AND user_id=?",
                (
                    kwargs.get("client_id"),
                    kwargs.get("competitor_name") or kwargs.get("page_name") or "Competitor",
                    platform,
                    ad_id,
                    kwargs.get("page_id"),
                    kwargs.get("page_name"),
                    ad_url,
                    kwargs.get("landing_url"),
                    kwargs.get("ad_snapshot_url"),
                    kwargs.get("hook_text"),
                    kwargs.get("script_text"),
                    kwargs.get("media_type", "video"),
                    kwargs.get("cta_text"),
                    kwargs.get("duration_s"),
                    kwargs.get("estimated_spend"),
                    raw_json,
                    analysis_json,
                    kwargs.get("media_url"),
                    kwargs.get("video_url"),
                    kwargs.get("thumbnail_url"),
                    now,
                    int(existing_id),
                    uid,
                ),
            )
            return int(existing_id)

        cur = c.execute(
            "INSERT INTO competitor_ads "
            "(client_id, competitor_name, platform, ad_id, page_id, page_name, ad_url, "
            "landing_url, ad_snapshot_url, hook_text, script_text, media_type, cta_text, "
            "duration_s, estimated_spend, raw_json, analysis_json, media_url, video_url, "
            "thumbnail_url, user_id, scraped_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                kwargs.get("client_id"),
                kwargs["competitor_name"],
                platform,
                ad_id,
                kwargs.get("page_id"),
                kwargs.get("page_name"),
                ad_url,
                kwargs.get("landing_url"),
                kwargs.get("ad_snapshot_url"),
                kwargs.get("hook_text"),
                kwargs.get("script_text"),
                kwargs.get("media_type", "video"),
                kwargs.get("cta_text"),
                kwargs.get("duration_s"),
                kwargs.get("estimated_spend"),
                raw_json,
                analysis_json,
                kwargs.get("media_url"),
                kwargs.get("video_url"),
                kwargs.get("thumbnail_url"),
                uid,
                now,
            ),
        )
        return cur.lastrowid


def get_competitor_ad(cid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM competitor_ads WHERE id=?",
                       (cid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["analysis"] = json.loads(d.get("analysis_json") or "{}")
        d["raw"] = json.loads(d.get("raw_json") or "{}")
        return d


def update_competitor_ad(cid: int, **kwargs) -> None:
    """Update fields on a competitor ad row owned by the current user."""
    sets: list[str] = []
    vals: list = []
    allowed = {
        "client_id",
        "competitor_name",
        "platform",
        "ad_id",
        "page_id",
        "page_name",
        "ad_url",
        "landing_url",
        "ad_snapshot_url",
        "hook_text",
        "script_text",
        "media_type",
        "cta_text",
        "duration_s",
        "estimated_spend",
        "media_url",
        "video_url",
        "thumbnail_url",
    }
    for k, v in kwargs.items():
        if k in allowed:
            sets.append(f"{k}=?")
            vals.append(v)
    if "hook_text" in kwargs:
        pass
    if "script_text" in kwargs:
        pass
    if "raw" in kwargs or "raw_json" in kwargs:
        raw = kwargs.get("raw") if isinstance(kwargs.get("raw"), dict) else kwargs.get("raw_json")
        sets.append("raw_json=?")
        vals.append(json.dumps(raw or {}))
    if "analysis" in kwargs:
        sets.append("analysis_json=?")
        vals.append(json.dumps(kwargs.get("analysis") or {}))
    if not sets:
        return
    vals.extend([int(cid), _uid()])
    with conn() as c:
        c.execute(
            f"UPDATE competitor_ads SET {', '.join(sets)} WHERE id=? AND user_id=?",
            vals,
        )


def delete_competitor_ad(cid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM competitor_ads WHERE id=? AND user_id=?",
                  (cid, _uid()))


# ---------- scraped content (organic viral) ----------

def _scraped_row_dict(r) -> dict:
    d = dict(r)
    d["raw"] = json.loads(d.get("raw_json") or "{}")
    d["analysis"] = json.loads(d.get("analysis_json") or "{}")
    return d


def list_scraped_content(
    client_id: int | None = None,
    platform: str | None = None,
    min_views: int | None = None,
    status: str | None = None,
) -> list[dict]:
    with conn() as c:
        uid = _uid()
        sql = "SELECT * FROM scraped_content WHERE user_id=?"
        params: list = [uid]
        if client_id:
            sql += " AND client_id=?"
            params.append(client_id)
        if platform:
            sql += " AND LOWER(platform)=LOWER(?)"
            params.append(platform)
        if min_views is not None:
            sql += " AND views>=?"
            params.append(min_views)
        if status:
            sql += " AND status=?"
            params.append(status)
        sql += " ORDER BY scraped_at DESC, created_at DESC"
        rows = c.execute(sql, params)
        return [_scraped_row_dict(r) for r in rows]


def get_scraped_content(sid: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM scraped_content WHERE id=? AND user_id=?",
            (sid, _uid()),
        ).fetchone()
        if not r:
            return None
        return _scraped_row_dict(r)


def create_scraped_content(**kwargs) -> int:
    now = int(time.time())
    uid = _uid()
    upsert = kwargs.get("upsert") is True
    platform = kwargs.get("platform", "instagram")
    source_url = kwargs.get("source_url")

    with conn() as c:
        if upsert and source_url:
            existing = c.execute(
                "SELECT id FROM scraped_content WHERE user_id=? AND platform=? AND source_url=?",
                (uid, platform, source_url),
            ).fetchone()
            if existing:
                sid = int(existing[0])
                update_fields: dict = {}
                for k in ("client_id", "video_url", "media_url", "media_mime", "author_username",
                          "views", "likes", "comments", "shares", "saves", "engagement_rate",
                          "caption", "hook", "hashtags", "transcript", "why_it_works",
                          "content_type", "topic", "status", "thumbnail_url"):
                    if k in kwargs and kwargs.get(k) is not None:
                        update_fields[k] = kwargs.get(k)
                if "analysis" in kwargs and isinstance(kwargs.get("analysis"), dict):
                    update_fields["analysis"] = kwargs.get("analysis")
                if "raw" in kwargs and isinstance(kwargs.get("raw"), dict):
                    c.execute(
                        "UPDATE scraped_content SET raw_json=? WHERE id=? AND user_id=?",
                        (json.dumps(kwargs.get("raw") or {}), sid, uid),
                    )
                if update_fields:
                    update_scraped_content(sid, **update_fields)
                return sid

        cur = c.execute(
            "INSERT INTO scraped_content "
            "(client_id, platform, source_url, video_url, media_url, media_mime, author_username, views, likes, "
            "comments, shares, saves, engagement_rate, caption, hook, hashtags, "
            "transcript, why_it_works, content_type, topic, status, raw_json, "
            "analysis_json, thumbnail_url, user_id, scraped_at, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                kwargs.get("client_id"),
                platform,
                source_url,
                kwargs.get("video_url"),
                kwargs.get("media_url"),
                kwargs.get("media_mime"),
                kwargs.get("author_username"),
                int(kwargs.get("views") or 0),
                int(kwargs.get("likes") or 0),
                int(kwargs.get("comments") or 0),
                int(kwargs.get("shares") or 0),
                int(kwargs.get("saves") or 0),
                kwargs.get("engagement_rate"),
                kwargs.get("caption"),
                kwargs.get("hook"),
                kwargs.get("hashtags"),
                kwargs.get("transcript"),
                kwargs.get("why_it_works"),
                kwargs.get("content_type", "reel"),
                kwargs.get("topic"),
                kwargs.get("status", "new"),
                json.dumps(kwargs.get("raw") or kwargs.get("raw_json") or {}),
                json.dumps(kwargs.get("analysis") or {}),
                kwargs.get("thumbnail_url"),
                uid,
                kwargs.get("scraped_at") or now,
                kwargs.get("created_at") or now,
            ),
        )
        return cur.lastrowid


def update_scraped_content(sid: int, **kwargs) -> None:
    allowed = {
        "status", "hook", "why_it_works", "caption", "topic", "transcript",
        "analysis", "platform", "client_id",
        "video_url", "media_url", "media_mime",
    }
    sets = []
    vals = []
    for k, v in kwargs.items():
        if k not in allowed:
            continue
        if k == "analysis":
            sets.append("analysis_json=?")
            vals.append(json.dumps(v))
        else:
            sets.append(f"{k}=?")
            vals.append(v)
    if not sets:
        return
    vals.extend([sid, _uid()])
    with conn() as c:
        c.execute(
            f"UPDATE scraped_content SET {', '.join(sets)} WHERE id=? AND user_id=?",
            vals,
        )


def update_scraped_content_status(sid: int, status: str) -> None:
    update_scraped_content(sid, status=status)


def delete_scraped_content(sid: int) -> None:
    with conn() as c:
        c.execute(
            "DELETE FROM scraped_content WHERE id=? AND user_id=?",
            (sid, _uid()),
        )


# ---------- white label configs ----------

def ensure_white_label_domain_columns() -> None:
    """Add domain_verified to white_label_configs (idempotent)."""
    with conn() as c:
        if _USE_PG:
            if not _table_exists(c, "white_label_configs"):
                return
            c.execute(
                "ALTER TABLE white_label_configs "
                "ADD COLUMN IF NOT EXISTS domain_verified INTEGER DEFAULT 0"
            )
            return
        try:
            cols = {
                r[1]
                for r in c.execute("PRAGMA table_info(white_label_configs)").fetchall()
            }
        except Exception:
            return
        if not cols:
            return
        if "domain_verified" not in cols:
            c.execute(
                "ALTER TABLE white_label_configs "
                "ADD COLUMN domain_verified INTEGER DEFAULT 0"
            )


def get_white_label(client_id: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM white_label_configs WHERE client_id=?",
                       (client_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["features"] = json.loads(d.get("features_json") or "{}")
        return d


def get_white_label_by_domain(domain: str) -> dict | None:
    domain = (domain or "").strip().lower().rstrip(".")
    if not domain:
        return None
    with conn() as c:
        r = c.execute(
            "SELECT wl.*, cw.slug, cw.name AS workspace_name "
            "FROM white_label_configs wl "
            "JOIN client_workspaces cw ON cw.id = wl.client_id "
            "WHERE LOWER(wl.custom_domain)=? AND wl.active=1",
            (domain,),
        ).fetchone()
        if not r:
            return None
        d = dict(r)
        d["features"] = json.loads(d.get("features_json") or "{}")
        return d


def get_white_label_by_slug(slug: str) -> dict | None:
    slug = (slug or "").strip().lower()
    if not slug:
        return None
    with conn() as c:
        r = c.execute(
            "SELECT wl.*, cw.slug, cw.name AS workspace_name "
            "FROM white_label_configs wl "
            "JOIN client_workspaces cw ON cw.id = wl.client_id "
            "WHERE LOWER(cw.slug)=? AND wl.active=1",
            (slug,),
        ).fetchone()
        if not r:
            return None
        d = dict(r)
        d["features"] = json.loads(d.get("features_json") or "{}")
        return d


def upsert_white_label(client_id: int, **kwargs) -> int:
    with conn() as c:
        existing = c.execute(
            "SELECT id FROM white_label_configs WHERE client_id=?",
            (client_id,)).fetchone()
        if existing:
            allowed = {"brand_name", "logo_url", "primary_color",
                       "secondary_color", "custom_domain", "domain_verified",
                       "billing_plan", "billing_amount", "billing_currency",
                       "billing_interval", "active"}
            sets = [(k, v) for k, v in kwargs.items() if k in allowed]
            if "features" in kwargs:
                sets.append(("features_json", json.dumps(kwargs["features"])))
            if sets:
                sql = "UPDATE white_label_configs SET " + ",".join(
                    f"{k}=?" for k, _ in sets) + " WHERE id=?"
                c.execute(sql, [v for _, v in sets] + [existing[0]])
            return existing[0]
        cur = c.execute(
            "INSERT INTO white_label_configs "
            "(client_id, brand_name, logo_url, primary_color, "
            "secondary_color, custom_domain, billing_plan, billing_amount, "
            "billing_currency, billing_interval, features_json, active, "
            "created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (client_id, kwargs.get("brand_name", ""),
             kwargs.get("logo_url"), kwargs.get("primary_color", "#667eea"),
             kwargs.get("secondary_color", "#764ba2"),
             kwargs.get("custom_domain"),
             kwargs.get("billing_plan", "starter"),
             kwargs.get("billing_amount", 0),
             kwargs.get("billing_currency", "USD"),
             kwargs.get("billing_interval", "monthly"),
             json.dumps(kwargs.get("features", {})), 1, int(time.time())))
        return cur.lastrowid


# ---------- dubbing jobs ----------

def list_dubbing_jobs(creative_id: int | None = None) -> list[dict]:
    with conn() as c:
        uid = _uid()
        if creative_id:
            rows = c.execute(
                "SELECT * FROM dubbing_jobs WHERE creative_id=? AND user_id=? "
                "ORDER BY created_at DESC", (creative_id, uid))
        else:
            rows = c.execute(
                "SELECT * FROM dubbing_jobs WHERE user_id=? ORDER BY created_at DESC",
                (uid,))
        return [dict(r) for r in rows]


def create_dubbing_job(**kwargs) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO dubbing_jobs "
            "(creative_id, source_lang, target_lang, voice_id, "
            "input_video, status, user_id, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (kwargs.get("creative_id"), kwargs.get("source_lang", "en"),
             kwargs["target_lang"], kwargs.get("voice_id"),
             kwargs.get("input_video"), "pending", _uid(), int(time.time())))
        return cur.lastrowid


def get_dubbing_job(did: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM dubbing_jobs WHERE id=? AND user_id=?",
            (did, _uid()),
        ).fetchone()
        return dict(r) if r else None


def update_dubbing_job(did: int, **kwargs) -> None:
    allowed = {"status", "output_video", "transcript", "translated_text",
               "error"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE dubbing_jobs SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=? AND user_id=?"
        c.execute(sql, [v for _, v in sets] + [did, _uid()])


def delete_dubbing_job(did: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM dubbing_jobs WHERE id=? AND user_id=?",
                  (did, _uid()))


def all_costs_summary() -> dict:
    with conn() as c:
        total = c.execute("SELECT COALESCE(SUM(cost_usd),0) FROM costs").fetchone()[0]
        by_provider = c.execute(
            "SELECT provider, COALESCE(SUM(cost_usd),0) AS s FROM costs "
            "GROUP BY provider ORDER BY s DESC").fetchall()
        ep_count = c.execute(
            "SELECT COUNT(DISTINCT episode_id) FROM costs WHERE episode_id > 0"
        ).fetchone()[0]
        recent = [dict(r) for r in c.execute(
            "SELECT * FROM costs ORDER BY id DESC LIMIT 50")]
    return {
        "total_usd": round(total, 4),
        "episode_count": ep_count,
        "avg_per_episode": round(total / ep_count, 4) if ep_count else 0,
        "by_provider": [{"provider": r[0], "cost_usd": round(r[1], 4)}
                        for r in by_provider],
        "recent": recent,
    }


def user_costs_summary(user_id: int) -> dict:
    """Per-user cost rollup for Settings and enterprise upsell."""
    month_start = _month_start_ts()
    with conn() as c:
        total = c.execute(
            "SELECT COALESCE(SUM(cost_usd),0) FROM costs WHERE user_id=?",
            (user_id,)).fetchone()[0]
        month = c.execute(
            "SELECT COALESCE(SUM(cost_usd),0) FROM costs "
            "WHERE user_id=? AND created_at >= ?",
            (user_id, month_start)).fetchone()[0]
        by_provider = c.execute(
            "SELECT provider, COALESCE(SUM(cost_usd),0) AS s FROM costs "
            "WHERE user_id=? GROUP BY provider ORDER BY s DESC",
            (user_id,)).fetchall()
        ep_count = c.execute(
            "SELECT COUNT(DISTINCT episode_id) FROM costs "
            "WHERE user_id=? AND episode_id > 0",
            (user_id,)).fetchone()[0]
        recent = [dict(r) for r in c.execute(
            "SELECT * FROM costs WHERE user_id=? ORDER BY id DESC LIMIT 50",
            (user_id,))]
    total_f = round(float(total or 0), 4)
    result = {
        "total_usd": total_f,
        "month_usd": round(float(month or 0), 4),
        "episode_count": ep_count,
        "avg_per_episode": round(total_f / ep_count, 4) if ep_count else 0,
        "by_provider": [{"provider": r[0], "cost_usd": round(r[1], 4)}
                        for r in by_provider],
        "recent": recent,
        "plan": "selfhosted",
        "used": total_f,
        "limit": -1,
    }
    return result


# ---------- analytics ----------

ANALYTICS_BATCH_SIZE = 100


def _day_from_unix(col: str = "created_at") -> str:
    if _USE_PG:
        return f"date(to_timestamp({col}))"
    return f"date({col}, 'unixepoch')"


def _dow_from_unix(col: str = "created_at") -> str:
    if _USE_PG:
        return f"CAST(EXTRACT(DOW FROM to_timestamp({col})) AS INT)"
    return f"CAST(strftime('%w', {col}, 'unixepoch') AS INT)"


def _hour_from_unix(col: str = "created_at") -> str:
    if _USE_PG:
        return f"CAST(EXTRACT(HOUR FROM to_timestamp({col})) AS INT)"
    return f"CAST(strftime('%H', {col}, 'unixepoch') AS INT)"


def log_analytics_event(
    session_id: str, event_type: str, event_name: str,
    page: str = "", feature: str = "",
    metadata: dict | None = None, duration_ms: int = 0,
    user_agent: str = "", ip: str = "",
) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO analytics_events "
            "(session_id, event_type, event_name, page, feature, "
            "metadata_json, duration_ms, user_agent, ip, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (session_id, event_type, event_name, page, feature,
             json.dumps(metadata or {}), duration_ms,
             user_agent, ip, int(time.time())))
        return cur.lastrowid


def log_analytics_batch(events: list[dict]) -> int:
    now = int(time.time())
    rows = []
    for e in events[:ANALYTICS_BATCH_SIZE]:
        rows.append((
            e.get("session_id", ""), e.get("event_type", ""),
            e.get("event_name", ""), e.get("page", ""),
            e.get("feature", ""),
            json.dumps(e.get("metadata", {})),
            e.get("duration_ms", 0),
            e.get("user_agent", ""), e.get("ip", ""),
            e.get("created_at", now),
        ))
    with conn() as c:
        c.executemany(
            "INSERT INTO analytics_events "
            "(session_id, event_type, event_name, page, feature, "
            "metadata_json, duration_ms, user_agent, ip, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def analytics_overview(days: int = 30) -> dict:
    cutoff = int(time.time()) - days * 86400
    with conn() as c:
        total = c.execute(
            "SELECT COUNT(*) FROM analytics_events WHERE created_at >= ?",
            (cutoff,)).fetchone()[0]
        sessions = c.execute(
            "SELECT COUNT(DISTINCT session_id) FROM analytics_events "
            "WHERE created_at >= ?", (cutoff,)).fetchone()[0]
        page_views = c.execute(
            "SELECT COUNT(*) FROM analytics_events "
            "WHERE event_type='page_view' AND created_at >= ?",
            (cutoff,)).fetchone()[0]
        actions = c.execute(
            "SELECT COUNT(*) FROM analytics_events "
            "WHERE event_type='action' AND created_at >= ?",
            (cutoff,)).fetchone()[0]
        api_calls = c.execute(
            "SELECT COUNT(*) FROM analytics_events "
            "WHERE event_type='api_call' AND created_at >= ?",
            (cutoff,)).fetchone()[0]
        avg_duration = c.execute(
            "SELECT COALESCE(AVG(duration_ms), 0) FROM analytics_events "
            "WHERE event_type='page_view' AND duration_ms > 0 "
            "AND created_at >= ?", (cutoff,)).fetchone()[0]
    return {
        "total_events": total,
        "unique_sessions": sessions,
        "page_views": page_views,
        "actions": actions,
        "api_calls": api_calls,
        "avg_page_duration_ms": round(avg_duration),
        "period_days": days,
    }


def analytics_by_day(days: int = 30) -> list[dict]:
    cutoff = int(time.time()) - days * 86400
    day_expr = _day_from_unix()
    with conn() as c:
        rows = c.execute(
            f"SELECT {day_expr} AS day, "
            "COUNT(*) AS events, "
            "COUNT(DISTINCT session_id) AS sessions, "
            "SUM(CASE WHEN event_type='page_view' THEN 1 ELSE 0 END) AS views, "
            "SUM(CASE WHEN event_type='action' THEN 1 ELSE 0 END) AS actions "
            "FROM analytics_events WHERE created_at >= ? "
            "GROUP BY day ORDER BY day",
            (cutoff,)).fetchall()
    return [dict(r) for r in rows]


def analytics_top_pages(days: int = 30, limit: int = 20) -> list[dict]:
    cutoff = int(time.time()) - days * 86400
    with conn() as c:
        rows = c.execute(
            "SELECT page, COUNT(*) AS views, "
            "COUNT(DISTINCT session_id) AS unique_sessions, "
            "ROUND(AVG(duration_ms)) AS avg_duration_ms "
            "FROM analytics_events "
            "WHERE event_type='page_view' AND page != '' "
            "AND created_at >= ? "
            "GROUP BY page ORDER BY views DESC LIMIT ?",
            (cutoff, limit)).fetchall()
    return [dict(r) for r in rows]


def analytics_top_features(days: int = 30, limit: int = 20) -> list[dict]:
    cutoff = int(time.time()) - days * 86400
    with conn() as c:
        rows = c.execute(
            "SELECT feature, event_name, COUNT(*) AS count, "
            "COUNT(DISTINCT session_id) AS unique_sessions "
            "FROM analytics_events "
            "WHERE feature != '' AND created_at >= ? "
            "GROUP BY feature, event_name ORDER BY count DESC LIMIT ?",
            (cutoff, limit)).fetchall()
    return [dict(r) for r in rows]


def analytics_top_actions(days: int = 30, limit: int = 30) -> list[dict]:
    cutoff = int(time.time()) - days * 86400
    with conn() as c:
        rows = c.execute(
            "SELECT event_name, event_type, COUNT(*) AS count, "
            "COUNT(DISTINCT session_id) AS unique_sessions "
            "FROM analytics_events "
            "WHERE created_at >= ? "
            "GROUP BY event_name, event_type ORDER BY count DESC LIMIT ?",
            (cutoff, limit)).fetchall()
    return [dict(r) for r in rows]


def analytics_sessions(days: int = 7, limit: int = 50) -> list[dict]:
    cutoff = int(time.time()) - days * 86400
    with conn() as c:
        rows = c.execute(
            "SELECT session_id, "
            "MIN(created_at) AS started_at, "
            "MAX(created_at) AS last_event_at, "
            "COUNT(*) AS event_count, "
            "COUNT(DISTINCT page) AS pages_visited, "
            "SUM(CASE WHEN event_type='action' THEN 1 ELSE 0 END) AS actions "
            "FROM analytics_events WHERE created_at >= ? "
            "GROUP BY session_id ORDER BY last_event_at DESC LIMIT ?",
            (cutoff, limit)).fetchall()
    return [dict(r) for r in rows]


def analytics_session_timeline(session_id: str) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM analytics_events WHERE session_id=? "
            "ORDER BY created_at, id", (session_id,)).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["metadata"] = json.loads(d.get("metadata_json") or "{}")
        result.append(d)
    return result


def analytics_hourly_heatmap(days: int = 30) -> list[dict]:
    cutoff = int(time.time()) - days * 86400
    dow_expr = _dow_from_unix()
    hour_expr = _hour_from_unix()
    with conn() as c:
        rows = c.execute(
            f"SELECT {dow_expr} AS dow, "
            f"{hour_expr} AS hour, "
            "COUNT(*) AS count "
            "FROM analytics_events WHERE created_at >= ? "
            "GROUP BY dow, hour ORDER BY dow, hour",
            (cutoff,)).fetchall()
    return [dict(r) for r in rows]


def analytics_recent_events(limit: int = 100) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM analytics_events ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["metadata"] = json.loads(d.get("metadata_json") or "{}")
        result.append(d)
    return result


# ---------- pipelines ----------

def _uid() -> int:
    return current_user_id() or 0


def list_pipelines(templates_only: bool = False) -> list[dict]:
    uid = _uid()
    with conn() as c:
        if templates_only:
            rows = c.execute(
                "SELECT * FROM pipelines WHERE is_template=1 "
                "ORDER BY updated_at DESC").fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM pipelines WHERE user_id=? "
                "ORDER BY updated_at DESC", (uid,)).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["graph"] = json.loads(d.pop("graph_json", "{}"))
        result.append(d)
    return result


def get_pipeline(pid: int) -> dict | None:
    with conn() as c:
        row = c.execute("SELECT * FROM pipelines WHERE id=?", (pid,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["graph"] = json.loads(d.pop("graph_json", "{}"))
    return d


def create_pipeline(name: str, graph: dict, description: str = "",
                    is_template: bool = False) -> int:
    uid = _uid()
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO pipelines (name, description, graph_json, is_template, "
            "user_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
            (name, description, json.dumps(graph), int(is_template),
             uid, now, now))
        return cur.lastrowid


def list_seedance_user_styles() -> list[dict]:
    uid = _uid()
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM seedance_user_styles WHERE user_id=? ORDER BY updated_at DESC, id DESC",
            (uid,),
        ).fetchall()
    out: list[dict] = []
    for row in rows:
        d = dict(row)
        d["camera_lift_s1"] = bool(int(d.get("camera_lift_s1") or 0))
        d["walking"] = bool(int(d.get("walking") or 0))
        d["prompt_extras"] = json.loads(d.pop("prompt_extras_json", "{}") or "{}")
        out.append(d)
    return out


def get_seedance_user_style(style_id: int) -> dict | None:
    uid = _uid()
    with conn() as c:
        row = c.execute(
            "SELECT * FROM seedance_user_styles WHERE id=? AND user_id=?",
            (style_id, uid),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["camera_lift_s1"] = bool(int(d.get("camera_lift_s1") or 0))
    d["walking"] = bool(int(d.get("walking") or 0))
    d["prompt_extras"] = json.loads(d.pop("prompt_extras_json", "{}") or "{}")
    return d


def create_seedance_user_style(
    *,
    name: str,
    description: str = "",
    ref: str | None = None,
    continuation_mode: str | None = None,
    camera_lift_s1: bool = True,
    walking: bool = True,
    clip_duration_s: int = 15,
    format_override: str | None = None,
    prompt_extras: dict | None = None,
) -> int:
    uid = _uid()
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO seedance_user_styles ("
            "user_id, name, description, ref, continuation_mode, camera_lift_s1, walking, "
            "clip_duration_s, format_override, prompt_extras_json, created_at, updated_at"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                uid,
                name,
                description,
                ref,
                continuation_mode,
                1 if camera_lift_s1 else 0,
                1 if walking else 0,
                int(clip_duration_s),
                format_override,
                json.dumps(prompt_extras or {}),
                now,
                now,
            ),
        )
        return cur.lastrowid


def _deserialize_seedance_user_format_row(row: dict) -> dict:
    d = dict(row)
    d["capture_spec"] = json.loads(d.pop("capture_spec_json", "{}") or "{}")
    d["rule_applicability"] = json.loads(d.pop("rule_applicability_json", "{}") or "{}")
    d["canonical_block"] = json.loads(d.pop("canonical_block_json", "{}") or "{}")
    d["placeholders"] = json.loads(d.pop("placeholders_json", "[]") or "[]")
    d["test_renders_passed"] = int(d.get("test_renders_passed") or 0)
    d["camera_lift_s1"] = bool(int(d.get("camera_lift_s1") or 0))
    d["walking"] = bool(int(d.get("walking") or 0))
    d["clip_duration_s"] = int(d.get("clip_duration_s") or 15)
    return d


def list_seedance_user_formats() -> list[dict]:
    uid = _uid()
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM seedance_user_formats WHERE user_id=? "
            "ORDER BY updated_at DESC, id DESC",
            (uid,),
        ).fetchall()
    return [_deserialize_seedance_user_format_row(dict(r)) for r in rows]


def get_seedance_user_format(format_id: int) -> dict | None:
    uid = _uid()
    with conn() as c:
        row = c.execute(
            "SELECT * FROM seedance_user_formats WHERE id=? AND user_id=?",
            (format_id, uid),
        ).fetchone()
    return _deserialize_seedance_user_format_row(dict(row)) if row else None


def create_seedance_user_format(**fields) -> int:
    uid = _uid()
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO seedance_user_formats ("
            "user_id, name, description, capture_spec_json, rule_applicability_json, "
            "canonical_block_json, placeholders_json, test_renders_passed, locked_in_at, "
            "version, seedance_style_id, continuation_mode, camera_lift_s1, walking, "
            "clip_duration_s, created_at, updated_at"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                uid,
                fields["name"],
                fields.get("description") or "",
                json.dumps(fields.get("capture_spec") or {}),
                json.dumps(fields.get("rule_applicability") or {}),
                json.dumps(fields.get("canonical_block") or {}),
                json.dumps(fields.get("placeholders") or []),
                int(fields.get("test_renders_passed") or 0),
                fields.get("locked_in_at"),
                fields.get("version") or "1.0.0",
                fields.get("seedance_style_id"),
                fields.get("continuation_mode") or "walking_selfie_full",
                1 if fields.get("camera_lift_s1", True) else 0,
                1 if fields.get("walking", True) else 0,
                int(fields.get("clip_duration_s") or 15),
                now,
                now,
            ),
        )
        return cur.lastrowid


def update_seedance_user_format(format_id: int, **fields) -> dict | None:
    uid = _uid()
    now = int(time.time())
    sets = ["updated_at=?"]
    vals: list[Any] = [now]
    mapping = {
        "name": "name",
        "description": "description",
        "capture_spec": "capture_spec_json",
        "rule_applicability": "rule_applicability_json",
        "canonical_block": "canonical_block_json",
        "placeholders": "placeholders_json",
        "test_renders_passed": "test_renders_passed",
        "locked_in_at": "locked_in_at",
        "version": "version",
        "seedance_style_id": "seedance_style_id",
        "continuation_mode": "continuation_mode",
        "clip_duration_s": "clip_duration_s",
    }
    for key, col in mapping.items():
        if key not in fields:
            continue
        val = fields[key]
        if key in ("capture_spec", "rule_applicability", "canonical_block", "placeholders"):
            val = json.dumps(val or ({} if key != "placeholders" else []))
        elif key == "test_renders_passed":
            val = int(val or 0)
        elif key == "clip_duration_s":
            val = max(4, min(15, int(val or 15)))
        sets.append(f"{col}=?")
        vals.append(val)
    if "camera_lift_s1" in fields:
        sets.append("camera_lift_s1=?")
        vals.append(1 if fields["camera_lift_s1"] else 0)
    if "walking" in fields:
        sets.append("walking=?")
        vals.append(1 if fields["walking"] else 0)
    if len(sets) == 1:
        return get_seedance_user_format(format_id)
    vals.extend([format_id, uid])
    with conn() as c:
        c.execute(
            f"UPDATE seedance_user_formats SET {','.join(sets)} "
            f"WHERE id=? AND user_id=?",
            vals,
        )
    return get_seedance_user_format(format_id)


def delete_seedance_user_format(format_id: int) -> bool:
    uid = _uid()
    with conn() as c:
        cur = c.execute(
            "DELETE FROM seedance_user_formats WHERE id=? AND user_id=?",
            (format_id, uid),
        )
        return cur.rowcount > 0


def update_pipeline(pid: int, name: str | None = None, graph: dict | None = None,
                    description: str | None = None) -> dict | None:
    now = int(time.time())
    uid = _uid()
    sets, vals = ["updated_at=?"], [now]
    if name is not None:
        sets.append("name=?"); vals.append(name)
    if graph is not None:
        sets.append("graph_json=?"); vals.append(json.dumps(graph))
    if description is not None:
        sets.append("description=?"); vals.append(description)
    vals.extend([pid, uid])
    with conn() as c:
        c.execute(f"UPDATE pipelines SET {','.join(sets)} WHERE id=? AND user_id=?",
                  vals)
    return get_pipeline(pid)


def delete_pipeline(pid: int) -> bool:
    uid = _uid()
    with conn() as c:
        cur = c.execute("DELETE FROM pipelines WHERE id=? AND user_id=?", (pid, uid))
        return cur.rowcount > 0


# ---------- pipeline runs ----------

def create_pipeline_run(pipeline_id: int) -> int:
    uid = _uid()
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO pipeline_runs (pipeline_id, status, user_id, created_at) "
            "VALUES (?,?,?,?)",
            (pipeline_id, "pending", uid, now))
        return cur.lastrowid


def update_pipeline_run(run_id: int, status: str | None = None,
                        progress: dict | None = None, result: dict | None = None,
                        error: str | None = None) -> None:
    sets, vals = [], []
    if status is not None:
        sets.append("status=?"); vals.append(status)
        if status == "running":
            sets.append("started_at=?"); vals.append(int(time.time()))
        elif status in ("done", "failed", "cancelled"):
            sets.append("finished_at=?"); vals.append(int(time.time()))
    if progress is not None:
        sets.append("progress_json=?"); vals.append(json.dumps(progress))
    if result is not None:
        sets.append("result_json=?"); vals.append(json.dumps(result))
    if error is not None:
        sets.append("error=?"); vals.append(error)
    if not sets:
        return
    vals.append(run_id)
    with conn() as c:
        c.execute(f"UPDATE pipeline_runs SET {','.join(sets)} WHERE id=?", vals)


def get_pipeline_run(run_id: int) -> dict | None:
    with conn() as c:
        row = c.execute("SELECT * FROM pipeline_runs WHERE id=?", (run_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["progress"] = json.loads(d.pop("progress_json", "{}"))
    d["result"] = json.loads(d.pop("result_json", "{}"))
    return d


def list_pipeline_runs(pipeline_id: int, limit: int = 20) -> list[dict]:
    uid = _uid()
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM pipeline_runs WHERE pipeline_id=? AND user_id=? "
            "ORDER BY id DESC LIMIT ?",
            (pipeline_id, uid, limit)).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["progress"] = json.loads(d.pop("progress_json", "{}"))
        d["result"] = json.loads(d.pop("result_json", "{}"))
        result.append(d)
    return result


# ---------- audit logs ----------

def log_audit(action: str, resource_type: str, resource_id: int | None = None,
              metadata: dict | None = None, ip: str = "") -> int:
    """Record an audit event for the current user."""
    with conn() as c:
        cur = c.execute(
            "INSERT INTO audit_logs "
            "(user_id, action, resource_type, resource_id, metadata_json, ip, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (_uid(), action, resource_type, resource_id,
             json.dumps(metadata or {}), ip, int(time.time())))
        return cur.lastrowid


def list_audit_logs(user_id: int | None = None, limit: int = 100,
                    offset: int = 0) -> list[dict]:
    """List audit logs — optionally filtered by user_id."""
    with conn() as c:
        if user_id:
            rows = c.execute(
                "SELECT * FROM audit_logs WHERE user_id=? "
                "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (user_id, limit, offset)).fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset)).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["metadata"] = json.loads(d.pop("metadata_json", "{}"))
            result.append(d)
        return result


# ---------- webhooks ----------

def list_webhooks() -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM webhooks WHERE user_id=? ORDER BY created_at DESC",
            (_uid(),))]


def create_webhook(url: str, events: str = "*", secret: str = "") -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO webhooks (user_id, url, events, secret, created_at) "
            "VALUES (?,?,?,?,?)",
            (_uid(), url, events, secret, int(time.time())))
        return cur.lastrowid


def get_webhook(wid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM webhooks WHERE id=? AND user_id=?",
                       (wid, _uid())).fetchone()
        return dict(r) if r else None


def update_webhook(wid: int, **fields) -> None:
    allowed = {"url", "events", "secret", "active"}
    sets = [(k, v) for k, v in fields.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE webhooks SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=? AND user_id=?"
        c.execute(sql, [v for _, v in sets] + [wid, _uid()])


def delete_webhook(wid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM webhooks WHERE id=? AND user_id=?",
                  (wid, _uid()))


def mark_webhook_triggered(wid: int, status_code: int) -> None:
    with conn() as c:
        c.execute("UPDATE webhooks SET last_triggered_at=?, last_status=? WHERE id=?",
                  (int(time.time()), status_code, wid))


def get_active_webhooks_for_event(user_id: int, event: str) -> list[dict]:
    """Get all active webhooks for a user that match the given event."""
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM webhooks WHERE user_id=? AND active=1",
            (user_id,)).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            events = d.get("events", "*")
            if events == "*" or event in events.split(","):
                result.append(d)
        return result


# ---------- sales alerts (Telegram) ----------

def ensure_sales_alerts_sent_table() -> None:
    """Idempotent create for SQLite and PostgreSQL (prod may lack table)."""
    if _USE_PG:
        ddl = """
        CREATE TABLE IF NOT EXISTS sales_alerts_sent (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL,
            threshold_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
            alert_type TEXT NOT NULL DEFAULT 'spend',
            lifetime_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
            month_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
            message_preview TEXT,
            created_at BIGINT NOT NULL
        )"""
    else:
        ddl = """
        CREATE TABLE IF NOT EXISTS sales_alerts_sent (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            threshold_usd REAL NOT NULL DEFAULT 0,
            alert_type TEXT NOT NULL DEFAULT 'spend',
            lifetime_usd REAL NOT NULL DEFAULT 0,
            month_usd REAL NOT NULL DEFAULT 0,
            message_preview TEXT,
            created_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )"""
    with conn() as c:
        c.execute(ddl)
        c.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_sales_alerts_user_type_threshold "
            "ON sales_alerts_sent(user_id, alert_type, threshold_usd)"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_sales_alerts_created "
            "ON sales_alerts_sent(created_at)"
        )


# ---------- notification channels ----------

def ensure_notification_channels_table() -> None:
    """Idempotent create for SQLite and PostgreSQL."""
    if _USE_PG:
        ddl = """
        CREATE TABLE IF NOT EXISTS notification_channels (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL,
            provider TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1,
            config_json TEXT NOT NULL DEFAULT '{}',
            events_json TEXT NOT NULL DEFAULT '["*"]',
            created_at BIGINT NOT NULL,
            last_sent_at BIGINT,
            last_error TEXT
        )"""
    else:
        ddl = """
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
        )"""
    with conn() as c:
        c.execute(ddl)
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_notification_channels_user "
            "ON notification_channels(user_id)"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_notification_channels_provider "
            "ON notification_channels(user_id, provider)"
        )


def _hydrate_notification_channel(row: Any) -> dict:
    d = dict(row)
    raw = d.get("config_json") or "{}"
    try:
        d["config"] = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, TypeError):
        d["config"] = {}
    raw_ev = d.get("events_json") or '["*"]'
    try:
        d["events"] = json.loads(raw_ev) if isinstance(raw_ev, str) else raw_ev
    except (json.JSONDecodeError, TypeError):
        d["events"] = ["*"]
    if not isinstance(d["events"], list):
        d["events"] = ["*"]
    return d


def list_notification_channels() -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM notification_channels WHERE user_id=? ORDER BY created_at DESC",
            (_uid(),),
        ).fetchall()
        return [_hydrate_notification_channel(r) for r in rows]


def create_notification_channel(
    provider: str,
    label: str,
    config: dict,
    events: list[str] | None = None,
    enabled: bool = True,
) -> int:
    ev = events if events else ["*"]
    with conn() as c:
        cur = c.execute(
            "INSERT INTO notification_channels "
            "(user_id, provider, label, enabled, config_json, events_json, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                _uid(),
                provider.strip().lower(),
                (label or provider).strip(),
                1 if enabled else 0,
                json.dumps(config or {}),
                json.dumps(ev),
                int(time.time()),
            ),
        )
        return cur.lastrowid


def get_notification_channel(cid: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM notification_channels WHERE id=? AND user_id=?",
            (cid, _uid()),
        ).fetchone()
        return _hydrate_notification_channel(r) if r else None


def get_notification_channel_by_id(cid: int) -> dict | None:
    """Lookup by id only (for background dispatch)."""
    with conn() as c:
        r = c.execute(
            "SELECT * FROM notification_channels WHERE id=?",
            (cid,),
        ).fetchone()
        return _hydrate_notification_channel(r) if r else None


def update_notification_channel(cid: int, **fields) -> None:
    allowed = {"label", "enabled", "config", "events", "config_json", "events_json"}
    sets: list[tuple[str, Any]] = []
    for k, v in fields.items():
        if k not in allowed:
            continue
        if k == "config":
            sets.append(("config_json", json.dumps(v or {})))
        elif k == "events":
            sets.append(("events_json", json.dumps(v if v else ["*"])))
        elif k == "enabled":
            sets.append(("enabled", 1 if v else 0))
        else:
            sets.append((k, v))
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE notification_channels SET " + ",".join(
            f"{k}=?" for k, _ in sets
        ) + " WHERE id=? AND user_id=?"
        c.execute(sql, [v for _, v in sets] + [cid, _uid()])


def delete_notification_channel(cid: int) -> None:
    with conn() as c:
        c.execute(
            "DELETE FROM notification_channels WHERE id=? AND user_id=?",
            (cid, _uid()),
        )


def mark_notification_channel_sent(cid: int, *, error: str | None) -> None:
    with conn() as c:
        c.execute(
            "UPDATE notification_channels SET last_sent_at=?, last_error=? WHERE id=?",
            (int(time.time()), error, cid),
        )


def _notification_events_match(events_json: str, event: str) -> bool:
    try:
        events = json.loads(events_json or "[]")
    except (json.JSONDecodeError, TypeError):
        events = ["*"]
    if not isinstance(events, list):
        events = ["*"]
    if "*" in events:
        return True
    return event in events


def get_active_notification_channels_for_event(user_id: int, event: str) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM notification_channels WHERE user_id=? AND enabled=1",
            (user_id,),
        ).fetchall()
        result = []
        for r in rows:
            d = _hydrate_notification_channel(r)
            if _notification_events_match(d.get("events_json") or '["*"]', event):
                result.append(d)
        return result


# ---------- admin: user management ----------

def _month_start_ts() -> int:
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    return int(datetime(now.year, now.month, 1, tzinfo=timezone.utc).timestamp())


def user_spend_totals(user_id: int) -> dict:
    """Lifetime and current-calendar-month AI spend from costs table."""
    month_start = _month_start_ts()
    with conn() as c:
        lifetime = c.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM costs WHERE user_id=?",
            (user_id,),
        ).fetchone()[0]
        month = c.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM costs WHERE user_id=? AND created_at >= ?",
            (user_id, month_start),
        ).fetchone()[0]
    return {
        "lifetime_usd": round(float(lifetime or 0), 4),
        "month_usd": round(float(month or 0), 4),
    }


def get_user_brief(user_id: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT id, email, name, plan FROM users WHERE id=?",
            (user_id,),
        ).fetchone()
        return dict(r) if r else None


def sales_alert_already_sent(
    user_id: int,
    threshold_usd: float,
    *,
    alert_type: str = "spend",
) -> bool:
    with conn() as c:
        row = c.execute(
            "SELECT 1 FROM sales_alerts_sent WHERE user_id=? AND alert_type=? "
            "AND threshold_usd=?",
            (user_id, alert_type, float(threshold_usd)),
        ).fetchone()
        return row is not None


def record_sales_alert_sent(
    user_id: int,
    threshold_usd: float,
    *,
    alert_type: str = "spend",
    lifetime_usd: float = 0,
    month_usd: float = 0,
    message_preview: str = "",
) -> None:
    now = int(time.time())
    params = (
        user_id,
        float(threshold_usd),
        alert_type,
        round(lifetime_usd, 4),
        round(month_usd, 4),
        (message_preview or "")[:500],
        now,
    )
    with conn() as c:
        if _USE_PG:
            c.execute(
                "INSERT INTO sales_alerts_sent "
                "(user_id, threshold_usd, alert_type, lifetime_usd, month_usd, "
                "message_preview, created_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (user_id, alert_type, threshold_usd) DO NOTHING",
                params,
            )
        else:
            c.execute(
                "INSERT OR IGNORE INTO sales_alerts_sent "
                "(user_id, threshold_usd, alert_type, lifetime_usd, month_usd, "
                "message_preview, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                params,
            )


def admin_list_sales_alerts(limit: int = 50) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT s.*, u.email, u.name, u.plan "
            "FROM sales_alerts_sent s "
            "JOIN users u ON u.id = s.user_id "
            "ORDER BY s.created_at DESC LIMIT ?",
            (max(1, min(limit, 200)),),
        ).fetchall()
        return [dict(r) for r in rows]


def admin_list_users(
    *,
    min_lifetime_spend: float | None = None,
    sort: str = "created",
) -> list[dict]:
    """List all users with usage stats (admin-only)."""
    month_start = _month_start_ts()
    with conn() as c:
        rows = c.execute(
            "SELECT id, email, name, plan, created_at FROM users "
            "ORDER BY created_at DESC").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["episode_count"] = c.execute(
                "SELECT COUNT(*) FROM episodes WHERE user_id=?",
                (d["id"],)).fetchone()[0]
            d["creative_count"] = c.execute(
                "SELECT COUNT(*) FROM ad_creatives WHERE user_id=?",
                (d["id"],)).fetchone()[0]
            d["client_count"] = c.execute(
                "SELECT COUNT(*) FROM client_workspaces WHERE user_id=?",
                (d["id"],)).fetchone()[0]
            cost_row = c.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) FROM costs WHERE user_id=?",
                (d["id"],)).fetchone()
            d["total_cost_usd"] = round(cost_row[0], 4) if cost_row else 0
            month_row = c.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) FROM costs WHERE user_id=? AND created_at >= ?",
                (d["id"], month_start),
            ).fetchone()
            d["month_cost_usd"] = round(month_row[0], 4) if month_row else 0
            d["last_active"] = c.execute(
                "SELECT MAX(created_at) FROM analytics_events WHERE ip=?",
                (str(d["id"]),)).fetchone()[0]
            result.append(d)
        if min_lifetime_spend is not None and min_lifetime_spend > 0:
            result = [
                u for u in result
                if (u.get("total_cost_usd") or 0) >= min_lifetime_spend
            ]
        if sort == "spend_lifetime":
            result.sort(key=lambda u: u.get("total_cost_usd") or 0, reverse=True)
        elif sort == "spend_month":
            result.sort(key=lambda u: u.get("month_cost_usd") or 0, reverse=True)
        return result


def admin_get_user(uid: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT id, email, name, plan, created_at FROM users WHERE id=?",
            (uid,)).fetchone()
        return dict(r) if r else None


def admin_update_user(uid: int, **fields) -> None:
    allowed = {"name", "plan", "email"}
    sets = [(k, v) for k, v in fields.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE users SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=?"
        c.execute(sql, [v for _, v in sets] + [uid])


def admin_set_password(uid: int, password_hash: str) -> bool:
    """Set password hash for a user (admin reset). Returns False if user not found."""
    with conn() as c:
        cur = c.execute(
            "UPDATE users SET password_hash=? WHERE id=?",
            (password_hash, uid),
        )
        return cur.rowcount > 0


def admin_disable_user(uid: int) -> None:
    """Disable user by setting plan to 'disabled'."""
    with conn() as c:
        c.execute("UPDATE users SET plan='disabled' WHERE id=?", (uid,))


def admin_enable_user(uid: int) -> None:
    """Re-enable user by setting plan back to 'free'."""
    with conn() as c:
        c.execute("UPDATE users SET plan='free' WHERE id=? AND plan='disabled'",
                  (uid,))


def admin_system_stats() -> dict:
    """Global platform stats for the admin dashboard."""
    with conn() as c:
        total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        active_users_7d = c.execute(
            "SELECT COUNT(DISTINCT user_id) FROM episodes WHERE created_at > ?",
            (int(time.time()) - 7 * 86400,)).fetchone()[0]
        total_episodes = c.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
        total_creatives = c.execute("SELECT COUNT(*) FROM ad_creatives").fetchone()[0]
        total_clients = c.execute("SELECT COUNT(*) FROM client_workspaces").fetchone()[0]
        total_cost = c.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM costs").fetchone()[0]
        cost_today = c.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM costs WHERE created_at > ?",
            (int(time.time()) - 86400,)).fetchone()[0]
        cost_7d = c.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM costs WHERE created_at > ?",
            (int(time.time()) - 7 * 86400,)).fetchone()[0]
        episodes_running = c.execute(
            "SELECT COUNT(*) FROM episodes WHERE status='running'").fetchone()[0]
        signups_7d = c.execute(
            "SELECT COUNT(*) FROM users WHERE created_at > ?",
            (int(time.time()) - 7 * 86400,)).fetchone()[0]
        signups_30d = c.execute(
            "SELECT COUNT(*) FROM users WHERE created_at > ?",
            (int(time.time()) - 30 * 86400,)).fetchone()[0]
        by_plan = {}
        for row in c.execute(
                "SELECT plan, COUNT(*) as cnt FROM users GROUP BY plan"):
            by_plan[row["plan"]] = row["cnt"]
        top_users = []
        for row in c.execute(
                "SELECT u.id, u.email, u.name, u.plan, "
                "COALESCE(SUM(cl.cost_usd), 0) as total_cost, "
                "COUNT(DISTINCT e.id) as episodes "
                "FROM users u "
                "LEFT JOIN costs cl ON cl.user_id = u.id "
                "LEFT JOIN episodes e ON e.user_id = u.id "
                "GROUP BY u.id ORDER BY total_cost DESC LIMIT 10"):
            top_users.append(dict(row))

        spend_tiers = {"over_1k": 0, "over_5k": 0, "over_15k": 0}
        for row in c.execute(
                "SELECT user_id, COALESCE(SUM(cost_usd), 0) AS lifetime "
                "FROM costs GROUP BY user_id"):
            lifetime = float(row["lifetime"] or 0)
            if lifetime >= 1000:
                spend_tiers["over_1k"] += 1
            if lifetime >= 5000:
                spend_tiers["over_5k"] += 1
            if lifetime >= 15000:
                spend_tiers["over_15k"] += 1

        try:
            import billing as _billing
            plan_prices = {
                k: int(v.get("price_monthly") or 0)
                for k, v in _billing.PLANS.items()
            }
        except Exception:
            plan_prices = {
                "starter": 49, "growth": 149, "scale": 399,
            }
        mrr_estimate_usd = sum(
            plan_prices.get(plan, 0) * count
            for plan, count in by_plan.items()
            if plan in plan_prices
        )

        return {
            "total_users": total_users,
            "active_users_7d": active_users_7d,
            "signups_7d": signups_7d,
            "signups_30d": signups_30d,
            "total_episodes": total_episodes,
            "total_creatives": total_creatives,
            "total_clients": total_clients,
            "episodes_running": episodes_running,
            "total_cost_usd": round(total_cost, 2),
            "cost_today_usd": round(cost_today, 2),
            "cost_7d_usd": round(cost_7d, 2),
            "users_by_plan": by_plan,
            "top_users": top_users,
            "mrr_estimate_usd": mrr_estimate_usd,
            "spend_tier_counts": spend_tiers,
        }


# ---------- admin: feature flags ----------

def list_feature_flags() -> dict:
    """Feature flags stored as settings with 'flag_' prefix."""
    with conn() as c:
        rows = c.execute(
            "SELECT key, value FROM settings WHERE key LIKE ?",
            ("flag_%",),
        ).fetchall()
        return {r["key"].replace("flag_", ""): r["value"] == "1" for r in rows}


def set_feature_flag(flag: str, enabled: bool) -> None:
    key = f"flag_{flag}"
    with conn() as c:
        c.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=?",
            (key, "1" if enabled else "0", "1" if enabled else "0"))


# ---------- credits ----------

def ensure_credits_row(user_id: int) -> None:
    now = int(time.time())
    with conn() as c:
        c.execute(
            "INSERT INTO credits (user_id, credits_total, credits_used, top_up_credits, updated_at) "
            "VALUES (?, 0, 0, 0, ?) ON CONFLICT(user_id) DO NOTHING",
            (user_id, now),
        )


def get_credits(user_id: int) -> dict:
    ensure_credits_row(user_id)
    with conn() as c:
        r = c.execute("SELECT * FROM credits WHERE user_id=?", (user_id,)).fetchone()
        d = dict(r) if r else {}
        total = int(d.get("credits_total") or 0)
        used = int(d.get("credits_used") or 0)
        top_up = int(d.get("top_up_credits") or 0)
        d["credits_remaining"] = total + top_up - used
        return d


def grant_top_up_credits(
    user_id: int,
    amount: int,
    tx_type: str = "admin_adjust",
    notes: str = "",
    reference_id: str | None = None,
) -> int:
    """Add bonus credits (top_up_credits). Returns new remaining balance."""
    if amount <= 0:
        return get_credits(user_id).get("credits_remaining", 0)
    ensure_credits_row(user_id)
    now = int(time.time())
    with conn() as c:
        c.execute(
            "UPDATE credits SET top_up_credits = top_up_credits + ?, updated_at=? "
            "WHERE user_id=?",
            (amount, now, user_id),
        )
        row = c.execute(
            "SELECT credits_total, credits_used, top_up_credits FROM credits WHERE user_id=?",
            (user_id,),
        ).fetchone()
        balance = int(row["credits_total"]) + int(row["top_up_credits"]) - int(row["credits_used"])
        c.execute(
            "INSERT INTO credit_transactions "
            "(user_id, amount, balance_after, tx_type, reference_id, notes, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_id, amount, balance, tx_type, reference_id, notes, now),
        )
        return balance


def deduct_credits(
    user_id: int,
    amount: int,
    model: str = "generation",
    duration_sec: float | None = None,
    cost_usd: float | None = None,
    reference_id: str | None = None,
    idempotency_key: str | None = None,
) -> dict:
    """Atomically deduct credits. Returns {success, remaining, error}."""
    if amount <= 0:
        return {
            "success": True,
            "remaining": get_credits(user_id).get("credits_remaining", 0),
            "error": None,
        }
    ensure_credits_row(user_id)
    now = int(time.time())
    with conn() as c:
        if idempotency_key:
            existing = c.execute(
                "SELECT 1 FROM credit_transactions WHERE idempotency_key=?",
                (idempotency_key,),
            ).fetchone()
            if existing:
                bal = get_credits(user_id).get("credits_remaining", 0)
                return {"success": True, "remaining": bal, "error": None}

        row = c.execute(
            "SELECT credits_total, credits_used, top_up_credits FROM credits "
            "WHERE user_id=?",
            (user_id,),
        ).fetchone()
        if not row:
            return {"success": False, "remaining": 0, "error": "no_credit_record"}

        total = int(row["credits_total"])
        used = int(row["credits_used"])
        top_up = int(row["top_up_credits"])
        remaining = total + top_up - used
        if remaining < amount:
            return {
                "success": False,
                "remaining": remaining,
                "error": "insufficient_credits",
            }

        new_used = used + amount
        new_remaining = total + top_up - new_used
        c.execute(
            "UPDATE credits SET credits_used=?, updated_at=? WHERE user_id=?",
            (new_used, now, user_id),
        )
        c.execute(
            "INSERT INTO credit_transactions "
            "(user_id, amount, balance_after, tx_type, model, duration_sec, "
            "cost_usd, reference_id, idempotency_key, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                user_id, -amount, new_remaining, "generation", model,
                duration_sec, cost_usd, reference_id, idempotency_key, now,
            ),
        )
        return {"success": True, "remaining": new_remaining, "error": None}


# ---------- social refund submissions ----------

def create_social_refund_submission(
    user_id: int,
    platform: str,
    post_url: str,
    claimed_views: int,
    billing_period: str,
    screenshot_url: str = "",
    promotes_infinite_ugc: int = 1,
    promotion_notes: str = "",
) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO social_refund_submissions "
            "(user_id, platform, post_url, screenshot_url, claimed_views, status, "
            "billing_period, refund_percent, refund_credits_granted, "
            "promotes_infinite_ugc, promotion_notes, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                user_id,
                platform,
                post_url.strip(),
                screenshot_url.strip() or None,
                claimed_views,
                "pending",
                billing_period,
                0,
                0,
                int(promotes_infinite_ugc or 0),
                (promotion_notes or "").strip() or None,
                now,
            ),
        )
        return cur.lastrowid


def list_social_refund_submissions(user_id: int | None = None) -> list[dict]:
    with conn() as c:
        if user_id is not None:
            rows = c.execute(
                "SELECT * FROM social_refund_submissions WHERE user_id=? "
                "ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT s.*, u.email, u.name FROM social_refund_submissions s "
                "JOIN users u ON u.id = s.user_id ORDER BY s.created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]


def get_social_refund_submission(submission_id: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM social_refund_submissions WHERE id=?",
            (submission_id,),
        ).fetchone()
        return dict(r) if r else None


def update_social_refund_submission(submission_id: int, **fields) -> None:
    allowed = {
        "status", "admin_notes", "verified_views", "refund_percent",
        "refund_credits_granted", "reviewed_at", "promotes_infinite_ugc",
        "promotion_notes",
    }
    sets = [(k, v) for k, v in fields.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE social_refund_submissions SET " + ",".join(
            f"{k}=?" for k, _ in sets
        ) + " WHERE id=?"
        c.execute(sql, [v for _, v in sets] + [submission_id])


# ---------- scheduled jobs ----------

def ensure_scheduled_jobs_table() -> None:
    """Idempotent create for SQLite and PostgreSQL."""
    if _USE_PG:
        ddl = """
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
        )"""
    else:
        ddl = """
        CREATE TABLE IF NOT EXISTS scheduled_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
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
            last_run_at INTEGER,
            next_run_at INTEGER,
            last_error TEXT,
            created_at INTEGER,
            updated_at INTEGER
        )"""
    with conn() as c:
        c.execute(ddl)
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_scheduled_jobs_next "
            "ON scheduled_jobs(enabled, next_run_at)"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_scheduled_jobs_user "
            "ON scheduled_jobs(user_id)"
        )


def _hydrate_scheduled_job(row: Any) -> dict:
    d = dict(row)
    raw = d.get("action_json") or "{}"
    try:
        d["action"] = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, TypeError):
        d["action"] = {}
    return d


def list_scheduled_jobs(user_id: int | None = None) -> list[dict]:
    uid = user_id if user_id is not None else _uid()
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM scheduled_jobs WHERE user_id=? ORDER BY next_run_at ASC, id DESC",
            (uid,),
        ).fetchall()
        return [_hydrate_scheduled_job(r) for r in rows]


def get_scheduled_job(job_id: int, user_id: int | None = None) -> dict | None:
    uid = user_id if user_id is not None else _uid()
    with conn() as c:
        r = c.execute(
            "SELECT * FROM scheduled_jobs WHERE id=? AND user_id=?",
            (job_id, uid),
        ).fetchone()
        return _hydrate_scheduled_job(r) if r else None


def create_scheduled_job(data: dict, user_id: int | None = None) -> int:
    from schedule_calc import compute_next_run_at

    uid = user_id if user_id is not None else _uid()
    now = int(time.time())
    action = data.get("action") or data.get("action_json") or {}
    if isinstance(action, str):
        action = json.loads(action) if action.strip() else {}
    row = {
        "user_id": uid,
        "client_id": data.get("client_id"),
        "name": (data.get("name") or "Scheduled job").strip(),
        "enabled": 1 if data.get("enabled", True) else 0,
        "timezone": (data.get("timezone") or "UTC").strip() or "UTC",
        "schedule_kind": (data.get("schedule_kind") or "daily").strip(),
        "cron_expr": data.get("cron_expr"),
        "run_at_hour": data.get("run_at_hour"),
        "run_at_minute": data.get("run_at_minute", 0),
        "weekday": data.get("weekday"),
        "month_day": data.get("month_day"),
        "action_type": (data.get("action_type") or "operator").strip(),
        "action_json": json.dumps(action),
        "respect_client_autonomy": 1 if data.get("respect_client_autonomy", True) else 0,
        "force_autonomous_pipeline": 1 if data.get("force_autonomous_pipeline") else 0,
        "created_at": now,
        "updated_at": now,
    }
    row["next_run_at"] = compute_next_run_at(row, after_ts=now)
    with conn() as c:
        cur = c.execute(
            "INSERT INTO scheduled_jobs "
            "(user_id, client_id, name, enabled, timezone, schedule_kind, cron_expr, "
            "run_at_hour, run_at_minute, weekday, month_day, action_type, action_json, "
            "respect_client_autonomy, force_autonomous_pipeline, next_run_at, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                row["user_id"], row["client_id"], row["name"], row["enabled"],
                row["timezone"], row["schedule_kind"], row["cron_expr"],
                row["run_at_hour"], row["run_at_minute"], row["weekday"], row["month_day"],
                row["action_type"], row["action_json"],
                row["respect_client_autonomy"], row["force_autonomous_pipeline"],
                row["next_run_at"], row["created_at"], row["updated_at"],
            ),
        )
        return cur.lastrowid


def update_scheduled_job(job_id: int, fields: dict, user_id: int | None = None) -> None:
    from schedule_calc import compute_next_run_at

    uid = user_id if user_id is not None else _uid()
    existing = get_scheduled_job(job_id, user_id=uid)
    if not existing:
        raise ValueError("scheduled job not found")
    allowed = {
        "name", "enabled", "timezone", "schedule_kind", "cron_expr",
        "run_at_hour", "run_at_minute", "weekday", "month_day",
        "action_type", "client_id", "respect_client_autonomy",
        "force_autonomous_pipeline", "next_run_at",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if "action" in fields or "action_json" in fields:
        action = fields.get("action") or fields.get("action_json")
        if isinstance(action, str):
            updates["action_json"] = action
        else:
            updates["action_json"] = json.dumps(action or {})
    if "enabled" in updates:
        updates["enabled"] = 1 if updates["enabled"] else 0
    if "respect_client_autonomy" in updates:
        updates["respect_client_autonomy"] = 1 if updates["respect_client_autonomy"] else 0
    if "force_autonomous_pipeline" in updates:
        updates["force_autonomous_pipeline"] = 1 if updates["force_autonomous_pipeline"] else 0
    if not updates:
        return
    merged = dict(existing)
    merged.update(updates)
    schedule_keys = {
        "schedule_kind", "cron_expr", "run_at_hour", "run_at_minute",
        "weekday", "month_day", "timezone",
    }
    if schedule_keys & set(updates.keys()) and "next_run_at" not in updates:
        updates["next_run_at"] = compute_next_run_at(merged, after_ts=int(time.time()))
    updates["updated_at"] = int(time.time())
    sets = ", ".join(f"{k}=?" for k in updates)
    with conn() as c:
        c.execute(
            f"UPDATE scheduled_jobs SET {sets} WHERE id=? AND user_id=?",
            (*updates.values(), job_id, uid),
        )


def delete_scheduled_job(job_id: int, user_id: int | None = None) -> None:
    uid = user_id if user_id is not None else _uid()
    with conn() as c:
        c.execute(
            "DELETE FROM scheduled_jobs WHERE id=? AND user_id=?",
            (job_id, uid),
        )


def get_due_scheduled_jobs(now_ts: int) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM scheduled_jobs "
            "WHERE enabled=1 AND next_run_at IS NOT NULL AND next_run_at <= ? "
            "ORDER BY next_run_at ASC",
            (now_ts,),
        ).fetchall()
        return [_hydrate_scheduled_job(r) for r in rows]


def update_scheduled_job_next_run(job_id: int, next_run_at: int) -> None:
    with conn() as c:
        c.execute(
            "UPDATE scheduled_jobs SET next_run_at=?, updated_at=? WHERE id=?",
            (next_run_at, int(time.time()), job_id),
        )


def record_scheduled_job_run(
    job_id: int,
    *,
    last_error: str | None = None,
    next_run_at: int | None = None,
) -> None:
    now = int(time.time())
    with conn() as c:
        if next_run_at is not None:
            c.execute(
                "UPDATE scheduled_jobs SET last_run_at=?, last_error=?, "
                "next_run_at=?, updated_at=? WHERE id=?",
                (now, last_error, next_run_at, now, job_id),
            )
        else:
            c.execute(
                "UPDATE scheduled_jobs SET last_run_at=?, last_error=?, updated_at=? WHERE id=?",
                (now, last_error, now, job_id),
            )


# ---------- referrals ----------

def get_referral_code(user_id: int) -> str | None:
    with conn() as c:
        r = c.execute(
            "SELECT code FROM referral_codes WHERE user_id=?", (user_id,)
        ).fetchone()
        return r["code"] if r else None


def get_referral_code_row(code: str) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM referral_codes WHERE code=?", (code.upper(),)
        ).fetchone()
        return dict(r) if r else None


def create_referral_code(user_id: int, code: str) -> bool:
    now = int(time.time())
    try:
        with conn() as c:
            c.execute(
                "INSERT INTO referral_codes (user_id, code, created_at) VALUES (?,?,?)",
                (user_id, code.upper(), now),
            )
        return True
    except Exception:
        return False


def create_referral(referrer_id: int, referee_id: int, code: str) -> bool:
    now = int(time.time())
    try:
        with conn() as c:
            c.execute(
                "INSERT INTO referrals (referrer_id, referee_id, code, status, created_at) "
                "VALUES (?,?,?,?,?)",
                (referrer_id, referee_id, code.upper(), "pending", now),
            )
        return True
    except Exception:
        return False


def get_referral_for_referee(referee_id: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM referrals WHERE referee_id=?", (referee_id,)
        ).fetchone()
        return dict(r) if r else None


def mark_referral_qualified(
    referral_id: int,
    stripe_checkout_session_id: str | None = None,
) -> bool:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "UPDATE referrals SET status='qualified', qualified_at=?, "
            "stripe_checkout_session_id=COALESCE(?, stripe_checkout_session_id) "
            "WHERE id=? AND status='pending'",
            (now, stripe_checkout_session_id, referral_id),
        )
        return bool(getattr(cur, "rowcount", 0))


def mark_referral_rewarded(referral_id: int) -> None:
    now = int(time.time())
    with conn() as c:
        c.execute(
            "UPDATE referrals SET status='rewarded', rewarded_at=? WHERE id=?",
            (now, referral_id),
        )


def get_referral_stats(user_id: int) -> dict:
    with conn() as c:
        total = c.execute(
            "SELECT COUNT(*) FROM referrals WHERE referrer_id=?", (user_id,)
        ).fetchone()[0]
        rewarded = c.execute(
            "SELECT COUNT(*) FROM referrals WHERE referrer_id=? AND status='rewarded'",
            (user_id,),
        ).fetchone()[0]
        pending_signup = c.execute(
            "SELECT COUNT(*) FROM referrals WHERE referrer_id=? AND status='pending'",
            (user_id,),
        ).fetchone()[0]
        pending_paid = c.execute(
            "SELECT COUNT(*) FROM referrals WHERE referrer_id=? AND status='qualified'",
            (user_id,),
        ).fetchone()[0]
        credits_row = c.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM credit_transactions "
            "WHERE user_id=? AND reference_id LIKE ?",
            (user_id, "referral:%:referrer"),
        ).fetchone()
        credits_earned = int(credits_row[0] or 0) if credits_row else 0
        return {
            "friends_joined": total,
            "rewards_earned": rewarded,
            "pending": pending_signup,
            "pending_paid": pending_paid,
            "qualified": pending_paid,
            "credits_earned": credits_earned,
        }


def referral_signup_bonus_granted(referee_id: int) -> bool:
    with conn() as c:
        row = c.execute(
            "SELECT 1 FROM credit_transactions WHERE user_id=? AND reference_id=?",
            (referee_id, f"referral_signup:{referee_id}"),
        ).fetchone()
        return row is not None


# ---------- UGC batch jobs ----------

def create_ugc_batch(
    name: str,
    ideas: list,
    variations_per_idea: int,
    avatar_style: str = "ugc_talking_head",
) -> int:
    now = int(time.time())
    total = len(ideas) * max(1, variations_per_idea)
    progress = {"total": total, "completed": 0, "failed": 0, "episode_ids": []}
    with conn() as c:
        cur = c.execute(
            "INSERT INTO ugc_batch_jobs "
            "(user_id, name, ideas_json, variations_per_idea, avatar_style, status, "
            "progress_json, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                _uid(),
                name,
                json.dumps(ideas),
                variations_per_idea,
                avatar_style,
                "queued",
                json.dumps(progress),
                now,
                now,
            ),
        )
        return cur.lastrowid


def get_ugc_batch(batch_id: int) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT * FROM ugc_batch_jobs WHERE id=? AND user_id=?",
            (batch_id, _uid()),
        ).fetchone()
        return dict(r) if r else None


def list_ugc_batches(limit: int = 50) -> list[dict]:
    with conn() as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT * FROM ugc_batch_jobs WHERE user_id=? "
                "ORDER BY created_at DESC LIMIT ?",
                (_uid(), limit),
            )
        ]


def update_ugc_batch(batch_id: int, **fields) -> None:
    if not fields:
        return
    if "progress" in fields:
        fields["progress_json"] = json.dumps(fields.pop("progress"))
    if "ideas" in fields:
        fields["ideas_json"] = json.dumps(fields.pop("ideas"))
    if "results" in fields:
        fields["results_json"] = json.dumps(fields.pop("results"))
    fields["updated_at"] = int(time.time())
    sets = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(
            f"UPDATE ugc_batch_jobs SET {sets} WHERE id=? AND user_id=?",
            (*fields.values(), batch_id, _uid()),
        )


# ---------- admin invoices ----------

def admin_list_invoices() -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT i.*, u.email AS user_email, u.name AS user_name "
            "FROM invoices i JOIN users u ON u.id = i.user_id "
            "ORDER BY i.created_at DESC"
        ).fetchall()
        return [_admin_invoice_row(dict(r)) for r in rows]


def admin_get_invoice(invoice_id: str) -> dict | None:
    with conn() as c:
        r = c.execute(
            "SELECT i.*, u.email AS user_email, u.name AS user_name "
            "FROM invoices i JOIN users u ON u.id = i.user_id WHERE i.id=?",
            (invoice_id,),
        ).fetchone()
        return _admin_invoice_row(dict(r)) if r else None


def _admin_invoice_row(row: dict) -> dict:
    created = row.get("created_at")
    paid = row.get("paid_at")
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "user_email": row.get("user_email", ""),
        "user_name": row.get("user_name", ""),
        "billing_email": row["billing_email"],
        "amount_usd": float(row["amount_usd"]),
        "credits": int(row["credits"]),
        "period_start": row["period_start"],
        "period_end": row["period_end"],
        "status": row["status"],
        "notes": row.get("notes"),
        "created_at": _ts_iso(created),
        "paid_at": _ts_iso(paid) if paid else None,
    }


def _ts_iso(ts: int | None) -> str:
    if not ts:
        return ""
    from datetime import datetime, timezone
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")


def admin_create_invoice(
    user_id: int,
    billing_email: str,
    amount_usd: float,
    credits: int,
    period_start: str,
    period_end: str,
    notes: str = "",
) -> dict:
    import uuid as _uuid_mod
    iid = str(_uuid_mod.uuid4())
    now = int(time.time())
    with conn() as c:
        c.execute(
            "INSERT INTO invoices "
            "(id, user_id, billing_email, amount_usd, credits, period_start, "
            "period_end, status, notes, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                iid,
                user_id,
                billing_email.strip(),
                float(amount_usd),
                int(credits),
                period_start,
                period_end,
                "draft",
                notes or None,
                now,
            ),
        )
    inv = admin_get_invoice(iid)
    if not inv:
        raise RuntimeError("invoice create failed")
    return inv


def admin_update_invoice(invoice_id: str, **fields) -> dict | None:
    allowed = {
        "billing_email", "amount_usd", "credits", "period_start",
        "period_end", "status", "notes",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return admin_get_invoice(invoice_id)
    sets = ", ".join(f"{k}=?" for k in updates)
    with conn() as c:
        c.execute(
            f"UPDATE invoices SET {sets} WHERE id=?",
            (*updates.values(), invoice_id),
        )
    return admin_get_invoice(invoice_id)


def admin_mark_invoice_paid(invoice_id: str) -> dict | None:
    inv = admin_get_invoice(invoice_id)
    if not inv:
        return None
    now = int(time.time())
    with conn() as c:
        c.execute(
            "UPDATE invoices SET status='paid', paid_at=? WHERE id=?",
            (now, invoice_id),
        )
    if inv.get("credits", 0) > 0:
        grant_top_up_credits(
            inv["user_id"],
            int(inv["credits"]),
            tx_type="invoice_paid",
            notes=f"Invoice {invoice_id}",
            reference_id=invoice_id,
        )
    return admin_get_invoice(invoice_id)


# ---------- episode feedback (UGC / episode quality learnings) ----------

def ensure_episode_feedback_table() -> None:
    """Idempotent create for SQLite and PostgreSQL."""
    if _USE_PG:
        ddl = """
        CREATE TABLE IF NOT EXISTS episode_feedback (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL DEFAULT 0,
            client_id INTEGER,
            episode_id INTEGER NOT NULL,
            rating INTEGER NOT NULL,
            comment TEXT DEFAULT '',
            aspect TEXT DEFAULT 'overall',
            virality_composite REAL,
            created_at BIGINT NOT NULL
        )"""
    else:
        ddl = """
        CREATE TABLE IF NOT EXISTS episode_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 0,
            client_id INTEGER,
            episode_id INTEGER NOT NULL,
            rating INTEGER NOT NULL,
            comment TEXT DEFAULT '',
            aspect TEXT DEFAULT 'overall',
            virality_composite REAL,
            created_at INTEGER NOT NULL
        )"""
    with conn() as c:
        c.execute(ddl)
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_episode_feedback_user "
            "ON episode_feedback(user_id, created_at DESC)"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_episode_feedback_episode "
            "ON episode_feedback(episode_id)"
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_episode_feedback_client "
            "ON episode_feedback(client_id, created_at DESC)"
        )


def create_episode_feedback(
    episode_id: int,
    rating: int,
    *,
    comment: str = "",
    aspect: str = "overall",
    client_id: int | None = None,
    virality_composite: float | None = None,
) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO episode_feedback "
            "(user_id, client_id, episode_id, rating, comment, aspect, "
            "virality_composite, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                _uid(),
                client_id,
                episode_id,
                int(rating),
                (comment or "").strip()[:2000],
                (aspect or "overall").strip()[:64],
                virality_composite,
                now,
            ),
        )
        return cur.lastrowid


def list_episode_feedback(episode_id: int, limit: int = 20) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM episode_feedback WHERE episode_id=? AND user_id=? "
            "ORDER BY created_at DESC LIMIT ?",
            (episode_id, _uid(), max(1, min(limit, 100))),
        ).fetchall()
        return [dict(r) for r in rows]


def feedback_learnings_for_prompt(
    client_id: int | None = None,
    limit: int = 12,
) -> list[dict]:
    """Recent thumbs-down/up and comments for operator / LLM context."""
    lim = max(1, min(limit, 40))
    with conn() as c:
        if client_id:
            rows = c.execute(
                "SELECT rating, comment, aspect, virality_composite, created_at "
                "FROM episode_feedback WHERE user_id=? AND client_id=? "
                "ORDER BY created_at DESC LIMIT ?",
                (_uid(), client_id, lim),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT rating, comment, aspect, virality_composite, created_at "
                "FROM episode_feedback WHERE user_id=? "
                "ORDER BY created_at DESC LIMIT ?",
                (_uid(), lim),
            ).fetchall()
        return [dict(r) for r in rows]
