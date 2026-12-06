#!/usr/bin/env python3
"""Seed a fresh Drama Studio instance with demo data.

Idempotent: run it as often as you like. It creates the local instance user if
missing, then one brand kit, one client workspace, one actor and one draft
episode, skipping anything that already exists.

    python scripts/seed_demo.py

Everything it writes is ordinary product data — edit or delete it in the UI.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import auth  # noqa: E402
import database as db  # noqa: E402

DEMO_BRAND_NAME = "Demo Brand"
DEMO_CLIENT_SLUG = "demo-brand"
DEMO_ACTOR_NAME = "Demo Actor"
DEMO_EPISODE_TITLE = "Demo UGC Reel (draft)"

DEMO_CONFIG = {
    "concept": "Three quick reasons this reusable bottle beats plastic, shot selfie-style.",
    "format": "ugc_reel",
    "studio": "ugc",
    "platforms": ["tiktok", "reels", "shorts"],
    "target_seconds": 20,
    "scenes": [],
    "seed_note": "Created by scripts/seed_demo.py — safe to edit or delete.",
}


def _ensure_user() -> int:
    email = os.environ.get("INSTANCE_USER_EMAIL", "owner@localhost")
    name = os.environ.get("INSTANCE_USER_NAME", "Local Owner")
    row = db.get_user(1) or db.get_user_by_email(email)
    if row:
        print(f"  user        #{row['id']} {row['email']} (exists)")
        return int(row["id"])
    uid = db.create_user(email, "", name)
    print(f"  user        #{uid} {email} (created)")
    return int(uid)


def _fetch_one(sql: str, params: tuple) -> dict | None:
    with db.conn() as c:
        row = c.execute(sql, params).fetchone()
        return dict(row) if row else None


def _columns(table: str) -> set[str]:
    """Actual columns of a SQLite table; empty set when introspection is unavailable."""
    try:
        with db.conn() as c:
            return {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}
    except Exception:
        return set()


def _supported(table: str, payload: dict) -> dict:
    """Drop payload keys the local schema does not have (older fresh installs)."""
    cols = _columns(table)
    if not cols:
        return payload
    return {k: v for k, v in payload.items() if k in cols or k in {"colors", "fonts"}}


def main() -> int:
    db.init_db()
    uid = _ensure_user()
    auth.set_current_user(uid)

    try:
        db.ensure_credits_row(uid)
    except Exception:
        pass

    kits = db.list_brand_kits()
    if kits:
        print(f"  brand kit   {kits[0].get('name')} (exists)")
    else:
        bid = db.create_brand_kit(
            DEMO_BRAND_NAME,
            _supported(
                "brand_kits",
                {
                    "description": "Demo store used to try the studio end to end.",
                    "colors": ["#111827", "#f59e0b"],
                    "fonts": ["Inter", "Georgia"],
                    "company_name": DEMO_BRAND_NAME,
                    "company_website": "https://example.com",
                    "industry": "Consumer goods",
                    "tone_of_voice": "Direct, warm, no hype.",
                    "target_audience": "People who buy once and keep it.",
                },
            ),
        )
        db.activate_brand_kit(bid)
        print(f"  brand kit   #{bid} {DEMO_BRAND_NAME} (created)")

    client = _fetch_one(
        "SELECT id FROM client_workspaces WHERE user_id=? AND slug=?",
        (uid, DEMO_CLIENT_SLUG),
    )
    if client:
        client_id = int(client["id"])
        print(f"  client      #{client_id} {DEMO_CLIENT_SLUG} (exists)")
    else:
        client_kwargs = _supported(
            "client_workspaces",
            {
                "brand_colors": "#111827,#f59e0b",
                "brand_voice": "Direct, warm, no hype.",
                "website_url": "https://example.com",
                "notes": "Created by scripts/seed_demo.py",
            },
        )
        client_id = int(db.create_client(DEMO_BRAND_NAME, DEMO_CLIENT_SLUG, **client_kwargs))
        print(f"  client      #{client_id} {DEMO_CLIENT_SLUG} (created)")

    actor = db.get_character_by_name(DEMO_ACTOR_NAME)
    if actor:
        print(f"  actor       #{actor['id']} {DEMO_ACTOR_NAME} (exists)")
    else:
        actor_id = db.upsert_character(
            DEMO_ACTOR_NAME,
            description="Demo actor with no reference image; add one in Actors.",
        )
        print(f"  actor       #{actor_id} {DEMO_ACTOR_NAME} (created)")

    episode = _fetch_one(
        "SELECT id FROM episodes WHERE user_id=? AND title=?",
        (uid, DEMO_EPISODE_TITLE),
    )
    if episode:
        print(f"  episode     #{episode['id']} {DEMO_EPISODE_TITLE} (exists)")
    else:
        episode_id = db.create_episode(DEMO_EPISODE_TITLE, DEMO_CONFIG, user_id=uid)
        print(f"  episode     #{episode_id} {DEMO_EPISODE_TITLE} (created)")

    print("Done. Start the app and open the Dashboard.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
