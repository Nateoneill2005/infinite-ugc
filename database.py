"""Database layer for Drama Studio — SQLite (local) or PostgreSQL (production).

When DATABASE_URL env var is set, uses PostgreSQL (Supabase).
Otherwise falls back to local SQLite file.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from auth import current_user_id

DATABASE_URL = os.environ.get("DATABASE_URL")
_USE_PG = bool(DATABASE_URL)

DB_PATH = Path(__file__).parent / "data" / "studio.db"


if _USE_PG:
    import psycopg2
    import psycopg2.extras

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
            self._conn = psycopg2.connect(DATABASE_URL)
            self._conn.autocommit = False
            self._cur = None
            self._lastrowid = None

        def execute(self, sql, params=None):
            sql = _pg_adapt(sql)
            cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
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

        @property
        def lastrowid(self):
            return self._lastrowid

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            if exc_type:
                self._conn.rollback()
            else:
                self._conn.commit()
            self._conn.close()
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
        # INSERT ... RETURNING id for lastrowid support
        if sql.strip().upper().startswith("INSERT") and "RETURNING" not in sql.upper():
            sql = sql.rstrip().rstrip(";") + " RETURNING id"
        return sql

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
        return
    _init_sqlite()


def _init_pg() -> None:
    """Run PostgreSQL migration from migrations/001_init.sql."""
    migration_path = Path(__file__).parent / "migrations" / "001_init.sql"
    sql = migration_path.read_text()
    c = psycopg2.connect(DATABASE_URL)
    try:
        cur = c.cursor()
        cur.execute(sql)
        c.commit()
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
            ad_url TEXT,
            hook_text TEXT,
            script_text TEXT,
            media_type TEXT DEFAULT 'video',
            cta_text TEXT,
            duration_s REAL,
            estimated_spend TEXT,
            analysis_json TEXT,
            thumbnail_path TEXT,
            scraped_at INTEGER,
            FOREIGN KEY (client_id) REFERENCES client_workspaces(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_competitor_client ON competitor_ads(client_id);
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
        """)
        # Add new columns to episodes if missing (idempotent)
        cols = {r[1] for r in c.execute("PRAGMA table_info(episodes)")}
        if "series_id" not in cols:
            c.execute("ALTER TABLE episodes ADD COLUMN series_id INTEGER")
        if "cancelled" not in cols:
            c.execute("ALTER TABLE episodes ADD COLUMN cancelled INTEGER DEFAULT 0")
        if "workflow_id" not in cols:
            c.execute("ALTER TABLE episodes ADD COLUMN workflow_id INTEGER")

        # ── Multi-tenancy migration: add user_id to all entity tables ──
        _TENANT_TABLES = [
            "characters", "episodes", "series", "workflows", "brand_kits",
            "clones", "library_folders", "library_images", "story_sequences",
            "marketing_angles", "client_workspaces", "hook_variants",
            "ad_creatives", "video_editor_projects", "export_jobs",
            "team_members", "approval_requests", "product_interactions",
            "competitor_ads", "white_label_configs", "dubbing_jobs",
            "analytics_events", "pipelines", "pipeline_runs",
        ]
        for tbl in _TENANT_TABLES:
            tbl_cols = {r[1] for r in c.execute(f"PRAGMA table_info({tbl})")}
            if "user_id" not in tbl_cols:
                c.execute(f"ALTER TABLE {tbl} ADD COLUMN user_id INTEGER DEFAULT 0")
        c.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")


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


# ---------- tenant helper ----------

def _uid() -> int:
    """Shorthand for current user id from thread-local context."""
    return current_user_id()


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

def list_characters() -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM characters WHERE user_id=? ORDER BY name", (_uid(),))]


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

def list_episodes() -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM episodes WHERE user_id=? ORDER BY created_at DESC LIMIT 100",
            (_uid(),))]


def get_episode(eid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM episodes WHERE id=? AND user_id=?",
                       (eid, _uid())).fetchone()
        if not r:
            return None
        d = dict(r)
        d["config"] = json.loads(d["config_json"])
        return d


def create_episode(title: str, config: dict) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO episodes (title, config_json, user_id, created_at) "
            "VALUES (?,?,?,?)",
            (title, json.dumps(config), _uid(), int(time.time())))
        return cur.lastrowid


def update_episode(eid: int, **fields) -> None:
    if not fields:
        return
    if "config" in fields:
        fields["config_json"] = json.dumps(fields.pop("config"))
    sets = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE episodes SET {sets} WHERE id=?",
                  (*fields.values(), eid))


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
    with conn() as c:
        c.execute(
            "INSERT INTO costs (episode_id, provider, item, units, unit_label, "
            "cost_usd, created_at) VALUES (?,?,?,?,?,?,?)",
            (episode_id, provider, item, units, unit_label,
             round(cost_usd, 4), int(time.time())))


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


def today_costs_usd() -> float:
    start_of_day = int(time.time()) - (int(time.time()) % 86400)
    with conn() as c:
        return c.execute(
            "SELECT COALESCE(SUM(cost_usd),0) FROM costs WHERE created_at >= ?",
            (start_of_day,)).fetchone()[0]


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
            d = dict(r)
            d["config"] = json.loads(d["config_json"])
            out.append(d)
        return out


def get_workflow(wid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM workflows WHERE id=? AND user_id=?",
                       (wid, _uid())).fetchone()
        if not r:
            return None
        d = dict(r)
        d["config"] = json.loads(d["config_json"])
        return d


def create_workflow(name: str, studio: str, config: dict,
                    description: str = "", preset_id: str | None = None,
                    thumbnail_path: str | None = None) -> int:
    now = int(time.time())
    with conn() as c:
        cur = c.execute(
            "INSERT INTO workflows (name, description, studio, preset_id, "
            "config_json, thumbnail_path, user_id, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (name, description, studio, preset_id, json.dumps(config),
             thumbnail_path, _uid(), now, now))
        return cur.lastrowid


def update_workflow(wid: int, **fields) -> None:
    if not fields:
        return
    if "config" in fields:
        fields["config_json"] = json.dumps(fields.pop("config"))
    fields["updated_at"] = int(time.time())
    sets = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(f"UPDATE workflows SET {sets} WHERE id=?",
                  (*fields.values(), wid))


def delete_workflow(wid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM workflows WHERE id=? AND user_id=?",
                  (wid, _uid()))


def increment_workflow_usage(wid: int) -> None:
    with conn() as c:
        c.execute(
            "UPDATE workflows SET use_count = use_count + 1, updated_at = ? "
            "WHERE id=?", (int(time.time()), wid))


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
              "do_say", "dont_say", "logo_path"):
        if k in payload:
            cols.append(k); vals.append(payload[k])
    qmarks = ",".join("?" * len(cols))
    with conn() as c:
        cur = c.execute(
            f"INSERT INTO brand_kits ({','.join(cols)}) VALUES ({qmarks})",
            vals)
        return cur.lastrowid


def update_brand_kit(bid: int, payload: dict) -> None:
    sets, vals = [], []
    for k in ("name", "description", "voice_traits", "tone_of_voice",
              "target_audience", "do_say", "dont_say", "logo_path"):
        if k in payload:
            sets.append(f"{k}=?"); vals.append(payload[k])
    if "colors" in payload:
        sets.append("colors_json=?"); vals.append(json.dumps(payload["colors"]))
    if "fonts" in payload:
        sets.append("fonts_json=?"); vals.append(json.dumps(payload["fonts"]))
    if not sets:
        return
    sets.append("updated_at=?"); vals.append(int(time.time()))
    vals.append(bid)
    with conn() as c:
        c.execute(f"UPDATE brand_kits SET {','.join(sets)} WHERE id=?", vals)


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

def update_episode_config(eid: int, cfg: dict) -> None:
    with conn() as c:
        c.execute("UPDATE episodes SET config_json=? WHERE id=?",
                  (json.dumps(cfg), eid))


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
    with conn() as c:
        if folder_id is not None:
            return [dict(r) for r in c.execute(
                "SELECT * FROM library_images WHERE folder_id=? ORDER BY created_at DESC",
                (folder_id,))]
        return [dict(r) for r in c.execute(
            "SELECT * FROM library_images ORDER BY created_at DESC LIMIT 200")]


def add_library_image(file_path: str, filename: str, prompt: str = "",
                      width: int = 0, height: int = 0,
                      folder_id: int | None = None,
                      source: str = "upload",
                      episode_id: int | None = None) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO library_images "
            "(folder_id, filename, file_path, prompt, width, height, source, episode_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (folder_id, filename, file_path, prompt, width, height,
             source, episode_id, int(time.time())))
        return cur.lastrowid


def move_library_image(img_id: int, folder_id: int | None) -> None:
    with conn() as c:
        c.execute("UPDATE library_images SET folder_id=? WHERE id=?",
                  (folder_id, img_id))


def delete_library_image(img_id: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM library_images WHERE id=? AND user_id=?",
                  (img_id, _uid()))


def get_library_image(img_id: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM library_images WHERE id=?", (img_id,)).fetchone()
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
        return [dict(r) for r in c.execute(
            "SELECT * FROM client_workspaces WHERE user_id=? ORDER BY name",
            (_uid(),))]


def create_client(name: str, slug: str, **kwargs) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO client_workspaces "
            "(name, slug, logo_url, brand_colors, brand_fonts, brand_voice, "
            "website_url, notes, user_id, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (name, slug, kwargs.get("logo_url"), kwargs.get("brand_colors"),
             kwargs.get("brand_fonts"), kwargs.get("brand_voice"),
             kwargs.get("website_url"), kwargs.get("notes"),
             _uid(), int(time.time())))
        return cur.lastrowid


def get_client(cid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM client_workspaces WHERE id=?",
                       (cid,)).fetchone()
        return dict(r) if r else None


def update_client(cid: int, **kwargs) -> None:
    allowed = {"name", "slug", "logo_url", "brand_colors", "brand_fonts",
               "brand_voice", "website_url", "notes"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE client_workspaces SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=?"
        c.execute(sql, [v for _, v in sets] + [cid])


def delete_client(cid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM client_workspaces WHERE id=? AND user_id=?",
                  (cid, _uid()))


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
        r = c.execute("SELECT * FROM ad_creatives WHERE id=?",
                       (aid,)).fetchone()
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
        r = c.execute("SELECT * FROM export_jobs WHERE id=?",
                       (eid,)).fetchone()
        return dict(r) if r else None


def update_export_job(eid: int, **kwargs) -> None:
    allowed = {"status", "output_path", "error"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE export_jobs SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=?"
        c.execute(sql, [v for _, v in sets] + [eid])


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
        r = c.execute("SELECT * FROM team_members WHERE id=?",
                       (mid,)).fetchone()
        return dict(r) if r else None


def update_team_member(mid: int, **kwargs) -> None:
    allowed = {"name", "email", "role", "avatar_url", "active"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE team_members SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=?"
        c.execute(sql, [v for _, v in sets] + [mid])


def delete_team_member(mid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM team_members WHERE id=? AND user_id=?",
                  (mid, _uid()))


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


def decide_approval(aid: int, status: str, decision_note: str = "") -> None:
    with conn() as c:
        c.execute(
            "UPDATE approval_requests SET status=?, decision_note=?, "
            "decided_at=? WHERE id=?",
            (status, decision_note, int(time.time()), aid))


def get_approval(aid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM approval_requests WHERE id=?",
                       (aid,)).fetchone()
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
        if client_id:
            rows = c.execute(
                "SELECT * FROM competitor_ads WHERE client_id=? AND user_id=? "
                "ORDER BY scraped_at DESC", (client_id, uid))
        else:
            rows = c.execute(
                "SELECT * FROM competitor_ads WHERE user_id=? ORDER BY scraped_at DESC",
                (uid,))
        result = []
        for r in rows:
            d = dict(r)
            d["analysis"] = json.loads(d.get("analysis_json") or "{}")
            result.append(d)
        return result


def create_competitor_ad(**kwargs) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO competitor_ads "
            "(client_id, competitor_name, platform, ad_url, hook_text, "
            "script_text, media_type, cta_text, duration_s, estimated_spend, "
            "analysis_json, user_id, scraped_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (kwargs.get("client_id"), kwargs["competitor_name"],
             kwargs.get("platform", "meta"), kwargs.get("ad_url"),
             kwargs.get("hook_text"), kwargs.get("script_text"),
             kwargs.get("media_type", "video"), kwargs.get("cta_text"),
             kwargs.get("duration_s"), kwargs.get("estimated_spend"),
             json.dumps(kwargs.get("analysis", {})), _uid(), int(time.time())))
        return cur.lastrowid


def get_competitor_ad(cid: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM competitor_ads WHERE id=?",
                       (cid,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["analysis"] = json.loads(d.get("analysis_json") or "{}")
        return d


def delete_competitor_ad(cid: int) -> None:
    with conn() as c:
        c.execute("DELETE FROM competitor_ads WHERE id=? AND user_id=?",
                  (cid, _uid()))


# ---------- white label configs ----------

def get_white_label(client_id: int) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM white_label_configs WHERE client_id=?",
                       (client_id,)).fetchone()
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
                       "secondary_color", "custom_domain", "billing_plan",
                       "billing_amount", "billing_currency",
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
        r = c.execute("SELECT * FROM dubbing_jobs WHERE id=?",
                       (did,)).fetchone()
        return dict(r) if r else None


def update_dubbing_job(did: int, **kwargs) -> None:
    allowed = {"status", "output_video", "transcript", "translated_text",
               "error"}
    sets = [(k, v) for k, v in kwargs.items() if k in allowed]
    if not sets:
        return
    with conn() as c:
        sql = "UPDATE dubbing_jobs SET " + ",".join(
            f"{k}=?" for k, _ in sets) + " WHERE id=?"
        c.execute(sql, [v for _, v in sets] + [did])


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


# ---------- analytics ----------

ANALYTICS_BATCH_SIZE = 100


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
    with conn() as c:
        rows = c.execute(
            "SELECT date(created_at, 'unixepoch') AS day, "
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
    with conn() as c:
        rows = c.execute(
            "SELECT CAST(strftime('%w', created_at, 'unixepoch') AS INT) AS dow, "
            "CAST(strftime('%H', created_at, 'unixepoch') AS INT) AS hour, "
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
