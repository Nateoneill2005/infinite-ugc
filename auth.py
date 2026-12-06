"""Authentication — JWT tokens, password hashing, route protection.

Thread-local user context lets database.py read the current user_id
without changing every function signature (same pattern as Flask g).
"""
from __future__ import annotations

import os
import re
import threading
import time
from functools import wraps
from typing import Any

import bcrypt
import jwt
from flask import g, jsonify, request

# ── Constants ────────────────────────────────────────────────────

_jwt_secret = os.environ.get("JWT_SECRET", "")
_is_prod = bool(os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("FLY_APP_NAME") or os.environ.get("RENDER"))
if not _jwt_secret and _is_prod:
    raise RuntimeError(
        "FATAL: JWT_SECRET env var is required in production. "
        "Generate one with: python -c 'import secrets; print(secrets.token_hex(32))'"
    )
JWT_SECRET = _jwt_secret or "dev-only-insecure-key-do-not-use-in-prod"
JWT_ALGORITHM = "HS256"


def is_production() -> bool:
    """True when deployed (Railway/Fly/Render). Never enable dev auth bypass here."""
    return _is_prod


def validate_production_config() -> None:
    """Fail fast when required production env vars are missing."""
    if not _is_prod:
        return
    required = ("JWT_SECRET", "DATABASE_URL")
    missing = [k for k in required if not (os.environ.get(k) or "").strip()]
    if missing:
        raise RuntimeError(
            f"FATAL: Missing required env vars in production: {', '.join(missing)}"
        )
    db_url = (os.environ.get("DATABASE_URL") or "").strip().lower()
    if db_url.startswith("sqlite:") or "studio.db" in db_url:
        raise RuntimeError("FATAL: SQLite DATABASE_URL is not allowed in production.")


validate_production_config()


def _is_local_request() -> bool:
    """Loopback / localhost Host — only valid inside a Flask request."""
    try:
        from flask import has_request_context, request
        if not has_request_context():
            return False
    except ImportError:
        return False
    host = (request.headers.get("Host") or "").split(":")[0].lower()
    remote = (request.remote_addr or "").strip()
    if remote in ("127.0.0.1", "::1"):
        return True
    forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    if forwarded in ("127.0.0.1", "::1"):
        return True
    return host in ("localhost", "127.0.0.1")


def dev_auth_bypass_enabled() -> bool:
    """Skip JWT for local dev. Disabled in production; opt-out via DISABLE_AUTH=0."""
    if _is_prod:
        return False
    explicit = (os.environ.get("DISABLE_AUTH") or "").strip().lower()
    if explicit in ("0", "false", "no", "off"):
        return False
    if explicit in ("1", "true", "yes", "on"):
        return True
    # Non-production default: bypass on (opt out with DISABLE_AUTH=0).
    return True
ACCESS_TOKEN_TTL = 15 * 60          # 15 minutes
REFRESH_TOKEN_TTL = 7 * 24 * 3600   # 7 days
GROWTH_ADMIN_TOKEN_TTL = 8 * 3600   # 8 hours
REFRESH_COOKIE = "ds_refresh"
ACCESS_COOKIE = "ds_access"

# GET paths where httponly refresh cookie may authenticate (img/video cannot send Authorization).
_MEDIA_READ_PATH_RE = re.compile(
    r"^/api/library/images/\d+/file$"
    r"|^/api/library/videos/file$"
    r"|^/api/episodes/\d+/output$"
    r"|^/api/export/jobs/\d+/file$"
)

# ── Thread-local user context ────────────────────────────────────

_tls = threading.local()


def set_current_user(user_id: int) -> None:
    """Store user_id in thread-local storage for database functions."""
    _tls.user_id = user_id


def current_user_id() -> int:
    """Read user_id from thread-local storage. Returns 0 if unset."""
    return getattr(_tls, "user_id", 0)


# ── Password helpers ─────────────────────────────────────────────

def hash_password(password: str) -> str:
    """Bcrypt hash a plaintext password."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, hashed: str) -> bool:
    """Verify plaintext against bcrypt hash."""
    if not password or not hashed:
        return False
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except (ValueError, TypeError):
        return False


# ── JWT helpers ──────────────────────────────────────────────────

def create_access_token(user_id: int, email: str) -> str:
    """Short-lived access token (15 min)."""
    return jwt.encode(
        {"sub": str(user_id), "email": email, "type": "access",
         "iat": int(time.time()),
         "exp": int(time.time()) + ACCESS_TOKEN_TTL},
        JWT_SECRET, algorithm=JWT_ALGORITHM,
    )


def create_refresh_token(user_id: int) -> str:
    """Long-lived refresh token (7 days)."""
    return jwt.encode(
        {"sub": str(user_id), "type": "refresh",
         "iat": int(time.time()),
         "exp": int(time.time()) + REFRESH_TOKEN_TTL},
        JWT_SECRET, algorithm=JWT_ALGORITHM,
    )


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate JWT. Raises jwt.PyJWTError on failure."""
    payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    # Ensure sub is always int for downstream code
    if "sub" in payload:
        payload["sub"] = int(payload["sub"])
    return payload


def create_growth_admin_token() -> str:
    """Short-lived token for post-claims admin review UI."""
    return jwt.encode(
        {
            "type": "growth_admin",
            "iat": int(time.time()),
            "exp": int(time.time()) + GROWTH_ADMIN_TOKEN_TTL,
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def request_bearer_token() -> str | None:
    """JWT from Authorization header, ?access_token=, or ds_access cookie."""
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        return header[7:]
    q = (request.args.get("access_token") or request.args.get("token") or "").strip()
    if q:
        return q
    cookie_access = (request.cookies.get(ACCESS_COOKIE) or "").strip()
    return cookie_access or None


def is_media_read_path(path: str) -> bool:
    """Browser media tags (img/video) hit these without Authorization headers."""
    p = (path or "").rstrip("/") if path != "/" else path
    return bool(_MEDIA_READ_PATH_RE.match(p))


def authenticate_refresh_cookie() -> bool:
    """Validate httponly refresh cookie and set g.user_id (for media GET only)."""
    token = (request.cookies.get(REFRESH_COOKIE) or "").strip()
    if not token:
        return False
    try:
        payload = decode_token(token)
        if payload.get("type") != "refresh":
            return False
        uid = int(payload["sub"])
        g.user_id = uid
        g.user_email = ""
        set_current_user(uid)
        return True
    except Exception:
        return False


def token_source() -> str | None:
    """Where the JWT was read from: header, query, cookie, or None if missing."""
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        return "header"
    if (request.args.get("access_token") or request.args.get("token") or "").strip():
        return "query"
    if (request.cookies.get(ACCESS_COOKIE) or "").strip():
        return "cookie"
    return None


def validate_access_token(token: str) -> tuple[dict[str, Any] | None, str | None]:
    """Validate access JWT. Returns (payload, error_code) where error_code is expired|invalid_type|invalid."""
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            return None, "invalid_type"
        return payload, None
    except jwt.ExpiredSignatureError:
        return None, "expired"
    except jwt.PyJWTError:
        return None, "invalid"


def decode_growth_admin_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "growth_admin":
        return None
    return payload


# ── Route decorator ──────────────────────────────────────────────

def require_auth(f):
    """Validate Bearer JWT, set g.user_id + thread-local context."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        uid = getattr(g, "user_id", 0)
        if uid:
            set_current_user(uid)
            return f(*args, **kwargs)
        token = request_bearer_token()
        if not token:
            return jsonify({"error": "Authorization required"}), 401
        try:
            payload = decode_token(token)
            if payload.get("type") != "access":
                return jsonify({"error": "Invalid token type"}), 401
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired"}), 401
        except jwt.PyJWTError:
            return jsonify({"error": "Invalid token"}), 401
        g.user_id = payload["sub"]
        g.user_email = payload.get("email", "")
        set_current_user(payload["sub"])
        return f(*args, **kwargs)
    return wrapper
