"""Authentication — JWT tokens, password hashing, route protection.

Thread-local user context lets database.py read the current user_id
without changing every function signature (same pattern as Flask g).
"""
from __future__ import annotations

import os
import threading
import time
from functools import wraps
from typing import Any

import bcrypt
import jwt
from flask import g, jsonify, request

# ── Constants ────────────────────────────────────────────────────

JWT_SECRET = os.environ.get("JWT_SECRET", "CHANGE-ME-BEFORE-LAUNCH")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TTL = 15 * 60          # 15 minutes
REFRESH_TOKEN_TTL = 7 * 24 * 3600   # 7 days
REFRESH_COOKIE = "ds_refresh"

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
    return bcrypt.checkpw(password.encode(), hashed.encode())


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


# ── Route decorator ──────────────────────────────────────────────

def require_auth(f):
    """Validate Bearer JWT, set g.user_id + thread-local context."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return jsonify({"error": "Authorization required"}), 401
        try:
            payload = decode_token(header[7:])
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
