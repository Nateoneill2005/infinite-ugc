"""Allowed frontend origins for CORS and dynamic per-request app URLs."""
from __future__ import annotations

import os
import re
from urllib.parse import urlparse

_DEFAULT_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:5175",
    "http://127.0.0.1:5175",
    "https://infiniteugc.io",
    "https://www.infiniteugc.io",
    "https://infinite-ugc-livid.vercel.app",
)

# Vercel production + preview deployments (infinite-ugc-livid, infinite-a4krm9xrr-*, etc.).
_VERCEL_ORIGIN_RE = re.compile(
    r"^https://infinite-[a-z0-9-]+\.vercel\.app$",
    re.IGNORECASE,
)

_PARTNER_ORIGIN_CACHE: set[str] = set()
_PARTNER_ORIGIN_CACHE_AT: float = 0.0


def _configured_origins() -> set[str]:
    raw = (os.environ.get("CORS_ORIGINS") or "").strip()
    if not raw or raw == "*":
        return set()
    return {o.strip().rstrip("/") for o in raw.split(",") if o.strip()}


def _partner_origins() -> set[str]:
    """Registered white-label custom domains (https origins)."""
    global _PARTNER_ORIGIN_CACHE, _PARTNER_ORIGIN_CACHE_AT
    import time

    now = time.time()
    if now - _PARTNER_ORIGIN_CACHE_AT < 120 and _PARTNER_ORIGIN_CACHE:
        return _PARTNER_ORIGIN_CACHE
    origins: set[str] = set()
    try:
        import database as db

        with db.conn() as c:
            rows = c.execute(
                "SELECT custom_domain FROM white_label_configs "
                "WHERE custom_domain IS NOT NULL AND custom_domain != '' AND active=1"
            ).fetchall()
        for row in rows:
            domain = (row[0] if not isinstance(row, dict) else row.get("custom_domain") or "").strip().lower()
            if domain:
                origins.add(f"https://{domain}")
    except Exception:
        pass
    _PARTNER_ORIGIN_CACHE = origins
    _PARTNER_ORIGIN_CACHE_AT = now
    return origins


def is_allowed_origin(origin: str | None) -> bool:
    if not origin:
        return False
    o = origin.strip().rstrip("/")
    if (os.environ.get("CORS_ORIGINS") or "").strip() == "*":
        return True
    if o in _DEFAULT_ORIGINS or o in _configured_origins():
        return True
    if o in _partner_origins():
        return True
    return bool(_VERCEL_ORIGIN_RE.match(o))


def build_cors_origins() -> list:
    """Origins list for Flask-CORS (supports regex patterns; do not pass a callable)."""
    origins: list = list(_DEFAULT_ORIGINS)
    origins.extend(_configured_origins())
    origins.append(_VERCEL_ORIGIN_RE)
    return origins


# Back-compat for deployments that pass a callable to Flask-CORS.
cors_origins_checker = is_allowed_origin


def resolve_frontend_url(request) -> str:
    """Frontend base URL for reset links, Stripe return URLs, etc."""
    origin = (request.headers.get("Origin") or "").strip().rstrip("/")
    if origin and is_allowed_origin(origin):
        return origin
    referer = request.headers.get("Referer") or ""
    if referer:
        try:
            p = urlparse(referer)
            if p.scheme and p.netloc:
                base = f"{p.scheme}://{p.netloc}".rstrip("/")
                if is_allowed_origin(base):
                    return base
        except Exception:
            pass
    return (os.environ.get("APP_URL") or "http://localhost:5173").strip().rstrip("/")
