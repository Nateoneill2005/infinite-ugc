"""Drama Studio — Flask backend.

Run:
    python server.py
Then open http://localhost:5055
"""
from __future__ import annotations

import os
import subprocess
from typing import Any
import threading
import uuid as _uuid
from contextlib import contextmanager
from pathlib import Path

# Expose the BYOK key file (never a repository .env) before importing
# modules that read os.environ at import time.
try:
    import keys as _byok
    _byok.load_into_environment()
except Exception:
    pass

from flask import Flask, jsonify, redirect, render_template, request, send_from_directory, send_file, g
import secrets

import database as db
import auth
import keys as byok
from auth import require_auth, set_current_user
from cantina import clone_voice_from_cantina, fetch_cantina_image_only
try:
    from chatgpt_image import login_interactive as chatgpt_login, is_logged_in as chatgpt_is_logged_in
except Exception:
    def chatgpt_login(**kw): return False
    def chatgpt_is_logged_in(): return False
import templates_lib
import auto_writer
import prompt_templates
import time as _time
import json as _json
import re
from flask import Response, stream_with_context
from flask_cors import CORS
from frontend_origins import build_cors_origins, resolve_frontend_url
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
try:
    from pipeline import build_episode
except Exception as _pipe_err:
    import traceback; traceback.print_exc()
    def build_episode(*a, **kw): raise RuntimeError(f"Pipeline unavailable: {_pipe_err}")

from logging_config import init_sentry, setup_logging, init_request_logging
init_sentry()
logger = setup_logging()

ROOT = Path(__file__).parent
DATA_DIR = Path(os.environ.get("DATA_DIR") or (ROOT / "data"))
if not DATA_DIR.is_absolute():
    DATA_DIR = (ROOT / DATA_DIR).resolve()

def _env_path(key: str, default: Path) -> Path:
    raw = (os.environ.get(key) or "").strip()
    if not raw:
        return default
    p = Path(raw)
    return p if p.is_absolute() else (ROOT / p).resolve()

UPLOAD_DIR = _env_path("UPLOAD_DIR", DATA_DIR / "uploads")
OUTPUT_DIR = _env_path("OUTPUT_DIR", DATA_DIR / "output")
WORK_DIR = _env_path("WORK_DIR", DATA_DIR / "work")
SCENE_FRAMES_DIR = _env_path("SCENE_FRAMES_DIR", DATA_DIR / "scene_frames")
OPERATOR_ATTACH_DIR = UPLOAD_DIR / "operator"
for d in (UPLOAD_DIR, OUTPUT_DIR, WORK_DIR, SCENE_FRAMES_DIR, OPERATOR_ATTACH_DIR):
    d.mkdir(parents=True, exist_ok=True)

def _db_store_path(p: str | Path | None) -> str | None:
    """Store stable, portable paths in DB (prefer ROOT-relative)."""
    if not p:
        return None
    s = str(p).strip()
    try:
        import storage as st
        if st.is_http_url(s):
            return s
    except Exception:
        pass
    try:
        pp = Path(p).resolve()
    except Exception:
        return s
    try:
        return str(pp.relative_to(ROOT)).replace("\\", "/")
    except Exception:
        return str(pp).replace("\\", "/")


def _persist_episode_output(eid: int, out_path: Path | str) -> str:
    """Store episode MP4 locally path or Supabase public URL in DB."""
    p = Path(out_path)
    stored = _db_store_path(p)
    try:
        import storage as st
        if st.use_supabase() and p.is_file():
            storage_key = f"episodes/{eid}/{p.name}"
            public = st.upload_local_file(st.BUCKET_OUTPUT, p, storage_key)
            if st.is_http_url(public):
                cfg = (db.get_episode_unscoped(eid) or {}).get("config") or {}
                if not isinstance(cfg, dict):
                    cfg = {}
                cfg["storage_output_url"] = public
                db.update_episode_config(eid, cfg)
                return public
    except Exception as exc:
        logger.warning(
            "episode.output.supabase_failed episode_id=%s err=%s",
            eid, str(exc)[:300],
        )
    return stored


def _ensure_avatar_local(filename: str) -> Path | None:
    """Rehydrate user/upload avatar from Supabase when missing on ephemeral disk."""
    safe = Path(filename).name
    if safe != filename or ".." in filename or not safe:
        return None
    if (AVATARS_DIR / safe).is_file():
        return AVATARS_DIR / safe
    try:
        import storage as st
        return st.ensure_local_avatar(safe)
    except Exception as exc:
        logger.warning("avatar.rehydrate_failed file=%s err=%s", safe, str(exc)[:200])
        return None


def _resolve_avatar_filepath(filename: str) -> Path | None:
    """Resolve user/upload avatar or built-in library image path."""
    safe = Path(filename).name
    if safe != filename or ".." in filename:
        return None
    root_path = AVATARS_DIR / safe
    if root_path.is_file():
        return root_path
    rehydrated = _ensure_avatar_local(safe)
    if rehydrated:
        return rehydrated
    try:
        import builtin_actors as _ba
        return _ba.resolve_builtin_avatar_path(safe)
    except Exception:
        return None


def _save_avatar_file(filename: str, data: bytes, content_type: str) -> dict:
    """Write avatar to local disk and Supabase Storage when configured."""
    filepath = AVATARS_DIR / filename
    filepath.write_bytes(data)
    out: dict = {
        "filename": filename,
        "url": f"/api/avatars/img/{filename}",
        "server_path": f"data/avatars/{filename}",
    }
    try:
        import storage as st
        if st.use_supabase():
            public = st.upload_local_file(
                st.BUCKET_AVATARS, filepath, filename, content_type=content_type
            )
            if st.is_http_url(public):
                out["public_url"] = public
    except Exception as exc:
        logger.warning("avatar.supabase_upload_failed file=%s err=%s", filename, str(exc)[:200])
    return out


def _max_upload_bytes() -> int:
    """Per-request body cap. ``MAX_UPLOAD_MB`` overrides the 50 MB default.

    A non-numeric or non-positive value keeps the default rather than lifting the
    cap by accident. Keep the proxy's ``client_max_body_size`` at or above it.
    """
    raw = (os.environ.get("MAX_UPLOAD_MB") or "").strip()
    try:
        mb = float(raw)
    except ValueError:
        return 50 * 1024 * 1024
    return int(mb * 1024 * 1024) if mb > 0 else 50 * 1024 * 1024


app = Flask(__name__, template_folder=str(ROOT / "templates"), static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = _max_upload_bytes()

CORS(app, origins=build_cors_origins(), supports_credentials=True)
limiter = Limiter(get_remote_address, app=app,
                  default_limits=["120/minute"],
                  storage_uri="memory://")

init_request_logging(app)

db.init_db()

try:
    import storage as storage_mod
    storage_mod.init_storage()
except Exception as _storage_err:
    print(f"[WARN] Storage init failed: {_storage_err}")

try:
    import builtin_actors as _builtin_actors_mod
    _builtin_actors_mod.ensure_builtin_library()
except Exception as _builtin_err:
    print(f"[WARN] Built-in actor library init failed: {_builtin_err}")

# ── Seed admin user (dev only — uses env vars) ──────────────────
_SEED_EMAIL = os.environ.get("SEED_ADMIN_EMAIL", "")
_SEED_PASS = os.environ.get("SEED_ADMIN_PASSWORD", "")
if _SEED_EMAIL and _SEED_PASS and not db.get_user_by_email(_SEED_EMAIL):
    db.create_user(_SEED_EMAIL, auth.hash_password(_SEED_PASS),
                   os.environ.get("SEED_ADMIN_NAME", "Admin"))

# Local dev fallback account for auth bypass (never runs in production)
if not auth.is_production():
    _dev_email = _SEED_EMAIL or "dev@localhost.local"
    if not db.get_user_by_email(_dev_email):
        db.create_user(
            _dev_email,
            auth.hash_password(_SEED_PASS or "dev-local-only"),
            os.environ.get("SEED_ADMIN_NAME", "Local Dev"),
        )
        try:
            db.ensure_credits_row(db.get_user_by_email(_dev_email)["id"])
        except Exception:
            pass


# ── Health check ────────────────────────────────────────────────

from broll_proxy import BROLL_SERVER_URL, proxy_broll_api, proxy_broll_storage
from broll_formats import get_text_overlay_job, start_text_overlay_job


@app.post("/api/broll/text-overlay/run")
@require_auth
def api_broll_text_overlay_run():
    """Burn caption text onto an uploaded clip (in-app FFmpeg, no Node broll server)."""
    video = request.files.get("video")
    text = (request.form.get("text") or "").strip()
    position = (request.form.get("position") or "bottom").strip()
    style = (request.form.get("style") or "snapchat").strip()
    if not video or not text:
        return jsonify({"error": "video and text are required"}), 400
    if position not in {"top", "center", "bottom"}:
        position = "bottom"
    if style not in {"bold", "snapchat"}:
        style = "snapchat"

    work_root = Path(__file__).parent / "data" / "output" / "broll_text_overlay"
    work_root.mkdir(parents=True, exist_ok=True)
    upload_dir = work_root / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(video.filename or "clip.mp4").suffix or ".mp4"
    upload_path = upload_dir / f"{_uuid.uuid4().hex}{suffix}"
    video.save(str(upload_path))

    job_id = start_text_overlay_job(
        upload_path=upload_path,
        work_dir=work_root,
        text=text,
        position=position,
        style=style,
    )
    return jsonify({"jobId": job_id, "status": "queued"})


@app.get("/api/broll/text-overlay/<job_id>/status")
@require_auth
def api_broll_text_overlay_status(job_id: str):
    job = get_text_overlay_job(job_id)
    if not job:
        return jsonify({"error": "not found"}), 404
    return jsonify({
        "id": job["id"],
        "status": job["status"],
        "progress": job.get("progress") or {"phase": job["status"]},
        "createdAt": int(job["createdAt"] * 1000),
        "startedAt": int(job["startedAt"] * 1000) if job.get("startedAt") else None,
        "finishedAt": int(job["finishedAt"] * 1000) if job.get("finishedAt") else None,
        "error": job.get("error"),
    })


@app.get("/api/broll/text-overlay/<job_id>/download")
@require_auth
def api_broll_text_overlay_download(job_id: str):
    job = get_text_overlay_job(job_id)
    if not job or job.get("status") != "done" or not job.get("outputPath"):
        return jsonify({"error": "not ready"}), 404
    out = Path(job["outputPath"])
    if not out.is_file():
        return jsonify({"error": "file missing"}), 404
    return send_file(str(out), mimetype="video/mp4", as_attachment=False, download_name=f"text-overlay-{job_id}.mp4")


@app.route("/broll-api", defaults={"subpath": ""}, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
@app.route("/broll-api/<path:subpath>", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def broll_api_proxy(subpath: str = ""):
    return proxy_broll_api(subpath)


@app.route("/broll-storage", defaults={"subpath": ""}, methods=["GET", "HEAD", "OPTIONS"])
@app.route("/broll-storage/<path:subpath>", methods=["GET", "HEAD", "OPTIONS"])
def broll_storage_proxy(subpath: str = ""):
    return proxy_broll_storage(subpath)


_LAST_SERVING_PORT: int | None = None


def _positive_port(value) -> int | None:
    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return port if port > 0 else None


def _serving_port() -> int:
    """The port this process is actually listening on.

    ``PORT`` is configuration, not the socket: gunicorn's ``--bind`` overrides it,
    and some hosts export ``PORT=0`` to mean "assign one". The WSGI server fills
    ``SERVER_PORT`` from the socket that accepted the request, so prefer that and
    fall back to ``PORT`` only when a server leaves it unset.
    """
    global _LAST_SERVING_PORT
    port = _positive_port(request.environ.get("SERVER_PORT")) or _positive_port(
        os.environ.get("PORT")
    )
    if port:
        _LAST_SERVING_PORT = port
        return port
    return _LAST_SERVING_PORT or 5055


@app.before_request
def _remember_serving_port():
    """Record the socket port so worker threads can aim callbacks at it."""
    _serving_port()


def _public_app_url() -> str:
    """Public base URL: APP_URL when set, otherwise the origin of this request.

    The old fallback was the Vite dev origin, which is wrong for every deployed
    install. ``X-Forwarded-Proto`` is honoured because a TLS-terminating proxy in
    front of the app is the normal case.
    """
    configured = (os.environ.get("APP_URL") or "").strip().rstrip("/")
    if configured:
        return configured
    scheme = (request.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip()
    return f"{scheme or request.scheme}://{request.host}"


@app.get("/api/health")
def api_health():
    import shutil
    try:
        from music_selection import spotify_access_status
        sp = spotify_access_status()
    except Exception:
        sp = {}
    try:
        from seedance_skill_loader import skill_file_path

        seedance_skill = skill_file_path() is not None
    except Exception:
        skill_paths = (
            Path(__file__).resolve().parent / ".cursor" / "skills" / "seedance-ugc-prompts" / "SKILL.md",
            Path(__file__).resolve().parent / "new skill" / "SKILL.md",
        )
        seedance_skill = any(p.is_file() for p in skill_paths)
    db_status = db.check_db_connection()
    try:
        import storage as st
        storage_ok = st.use_supabase()
    except Exception:
        storage_ok = False
    try:
        from instagram_scraper import ig_download_status
        ig_status = ig_download_status()
    except Exception:
        ig_status = {"proxy_configured": False, "cookies_configured": False}
    status = "ok" if db_status.get("ok") else "degraded"
    payload = {
        "status": status,
        "database": db_status,
        "storage": {
            "supabase": storage_ok,
            "buckets": ["avatars", "output", "uploads"] if storage_ok else [],
        },
        "music": {
            "ffmpeg": bool(shutil.which("ffmpeg")),
            "spotify_configured": bool(
                os.environ.get("SPOTIFY_CLIENT_ID") and os.environ.get("SPOTIFY_CLIENT_SECRET")
            ),
            "spotify_ready": bool(sp.get("ready")),
            "demo_fallback": _env_flag("MUSIC_ALLOW_DEMO_FALLBACK", False),
        },
        "llm": {
            "anthropic": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "openai": bool(byok.get("OPENAI_API_KEY")),
            "gemini": bool(os.environ.get("GEMINI_API_KEY")),
            "gemini_model": os.environ.get("GEMINI_MODEL", "gemini-3.5-flash"),
        },
        "features": {
            "clone_reel": bool(os.environ.get("GEMINI_API_KEY")) and seedance_skill,
            "seedance_skill": seedance_skill,
        },
        "instagram_download": ig_status,
        "deployment": {
            "port": _serving_port(),
            "app_url": _public_app_url(),
        },
    }
    code = 200 if db_status.get("ok") else 503
    return jsonify(payload), code


@app.errorhandler(Exception)
def _handle_unhandled_exception(err):
    from werkzeug.exceptions import HTTPException

    if isinstance(err, HTTPException) and err.code != 500:
        return err
    logger.exception("unhandled_error path=%s", request.path)
    try:
        g._telegram_alerted_500 = True
        from alert_service import alert_unhandled_exception
        alert_unhandled_exception(
            path=request.path,
            method=request.method,
            user_id=getattr(g, "user_id", 0),
            exc=err if not isinstance(err, HTTPException) else err,
        )
    except Exception:
        pass
    return jsonify({"error": "Internal server error"}), 500


# ── Security headers ─────────────────────────────────────────────

@app.after_request
def _security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp


# ── Global auth gate — protects all /api/ routes automatically ───

import jwt as _jwt  # for exception types

_AUTH_SKIP = frozenset({
    "/api/auth/register", "/api/auth/login",
    "/api/auth/refresh", "/api/auth/logout",
    "/api/auth/google",
    "/api/auth/verify-signup-pin",
    "/api/auth/forgot-password", "/api/auth/reset-password",
    "/api/auth/dev-session",
    "/api/legal/config",
    "/api/billing/webhook",
    "/api/billing/plans",
    "/api/health",
    "/api/broll/health",
    "/api/platform/status",
    "/api/public/whitelabel",
    "/api/avatars/builtin",
})
_INTERNAL_SECRET = (os.environ.get("INTERNAL_SECRET") or "").strip()
if not _INTERNAL_SECRET:
    if auth.is_production():
        raise RuntimeError(
            "FATAL: INTERNAL_SECRET env var is required in production for "
            "server-to-server calls."
        )
    _INTERNAL_SECRET = secrets.token_hex(32)


def _env_flag(name: str, default: bool = False) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _resolve_humanize_flag(*sources: dict | None) -> bool | None:
    """Per-request humanize override from body/query/payload. None = use env default."""
    for source in sources:
        if not isinstance(source, dict) or "humanize" not in source:
            continue
        val = source.get("humanize")
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            s = val.strip().lower()
            if s in {"1", "true", "yes", "on"}:
                return True
            if s in {"0", "false", "no", "off"}:
                return False
    return None


def _meta_curl_cffi_available() -> bool:
    try:
        from meta_ad_library_scraper import CURL_CFFI_AVAILABLE
        return bool(CURL_CFFI_AVAILABLE)
    except Exception:
        return False


LEGAL_TERMS_URL = os.environ.get("LEGAL_TERMS_URL", "/terms")
LEGAL_PRIVACY_URL = os.environ.get("LEGAL_PRIVACY_URL", "/privacy")
LEGAL_REFUND_URL = os.environ.get("LEGAL_REFUND_URL", "/refund-policy")
LEGAL_TERMS_VERSION = os.environ.get("LEGAL_TERMS_VERSION", "2026-05-22")
LEGAL_PRIVACY_VERSION = os.environ.get("LEGAL_PRIVACY_VERSION", "2026-05-22")
LEGAL_REFUND_VERSION = os.environ.get("LEGAL_REFUND_VERSION", "2026-05-22")
LEGAL_REQUIRE_REFUND_ACK_ON_SIGNUP = _env_flag("LEGAL_REQUIRE_REFUND_ACK_ON_SIGNUP", False)
# Empty SIGNUP_PIN disables the gate; unset defaults to 2026 for closed beta signups.
SIGNUP_PIN = (os.environ.get("SIGNUP_PIN", "2026") or "").strip()

VIRAL_FEED_URL = os.environ.get(
    "VIRAL_FEED_URL", "https://viral-content-finder.vercel.app/api/feed"
)
VIRAL_FEED_ENABLED = _env_flag("VIRAL_FEED_ENABLED", False)
INSTAGRAM_SCRAPER_ENABLED = _env_flag("INSTAGRAM_SCRAPER_ENABLED", True)
META_AD_LIBRARY_ENABLED = _env_flag("META_AD_LIBRARY_ENABLED", True)


def _default_tiktok_scraper_enabled() -> bool:
    try:
        from tiktok_sounds import tiktok_configured
        return tiktok_configured()
    except Exception:
        return False


TIKTOK_SCRAPER_ENABLED = _env_flag("TIKTOK_SCRAPER_ENABLED", _default_tiktok_scraper_enabled())


def _legal_config() -> dict:
    return {
        "terms_url": LEGAL_TERMS_URL,
        "privacy_url": LEGAL_PRIVACY_URL,
        "refund_url": LEGAL_REFUND_URL,
        "terms_version": LEGAL_TERMS_VERSION,
        "privacy_version": LEGAL_PRIVACY_VERSION,
        "refund_version": LEGAL_REFUND_VERSION,
        "require_no_refund_ack_signup": LEGAL_REQUIRE_REFUND_ACK_ON_SIGNUP,
        "require_no_refund_ack_checkout": True,
        "signup_pin_required": bool(SIGNUP_PIN),
    }


def _signup_pin_from_body(body: dict) -> str:
    return (body.get("signup_pin") or body.get("pin") or "").strip()


def _validate_signup_pin(body: dict) -> str | None:
    if not SIGNUP_PIN:
        return None
    pin = _signup_pin_from_body(body)
    if not pin or not secrets.compare_digest(pin, SIGNUP_PIN):
        return "Invalid access PIN"
    return None


def _request_meta() -> dict:
    return {
        "ip": request.remote_addr or "",
        "user_agent": request.headers.get("User-Agent", ""),
        "forwarded_for": request.headers.get("X-Forwarded-For", ""),
        "path": request.path,
    }


def _extract_consent(body: dict) -> dict:
    consent = body.get("consent") or {}
    return {
        "accepted_tos": bool(consent.get("accepted_tos") or consent.get("acceptedTos")),
        "accepted_privacy": bool(consent.get("accepted_privacy") or consent.get("acceptedPrivacy")),
        "accepted_no_refund": bool(consent.get("accepted_no_refund") or consent.get("acceptedNoRefund")),
        "tos_version": (consent.get("tos_version") or consent.get("tosVersion") or "").strip(),
        "privacy_version": (consent.get("privacy_version") or consent.get("privacyVersion") or "").strip(),
        "refund_version": (consent.get("refund_version") or consent.get("refundVersion") or "").strip(),
    }


def _validate_consent_payload(consent: dict, require_no_refund: bool) -> str | None:
    if not consent.get("accepted_tos"):
        return "You must accept the Terms of Service."
    if not consent.get("accepted_privacy"):
        return "You must accept the Privacy Policy."
    if require_no_refund and not consent.get("accepted_no_refund"):
        return "You must acknowledge the no-refund policy."

    if consent.get("tos_version") != LEGAL_TERMS_VERSION:
        return "Please reload and accept the latest Terms of Service."
    if consent.get("privacy_version") != LEGAL_PRIVACY_VERSION:
        return "Please reload and accept the latest Privacy Policy."
    if require_no_refund and consent.get("refund_version") != LEGAL_REFUND_VERSION:
        return "Please reload and acknowledge the latest Refund Policy."
    return None


def _internal_headers(user_id: int = 0) -> dict:
    """Headers for server-to-server requests that bypass JWT auth."""
    return {"X-Internal": _INTERNAL_SECRET, "X-User-Id": str(user_id)}


# ── Instance identity ────────────────────────────────────────────
# Self-hosted release: no accounts, sessions, JWTs or passwords. Every
# request runs as one local instance user, created on first boot.

LOCAL_USER_EMAIL = os.environ.get("INSTANCE_USER_EMAIL", "owner@localhost")
LOCAL_USER_NAME = os.environ.get("INSTANCE_USER_NAME", "Local Owner")

ROLE_HIERARCHY = {"viewer": 0, "editor": 1, "reviewer": 2, "admin": 3}


def _ensure_local_user() -> int:
    """Return the instance user id, creating the row once if needed."""
    row = db.get_user(1)
    if row:
        return int(row["id"])
    row = db.get_user_by_email(LOCAL_USER_EMAIL)
    if row:
        return int(row["id"])
    uid = db.create_user(LOCAL_USER_EMAIL, "", LOCAL_USER_NAME)
    try:
        db.ensure_credits_row(uid)
    except Exception:
        pass
    return int(uid)


def _bind_local_user() -> int:
    uid = _ensure_local_user()
    g.user_id = uid
    g.user_email = LOCAL_USER_EMAIL
    set_current_user(uid)
    return uid


def require_role(min_role: str):
    """The instance owner holds every role; kept for route compatibility."""
    def decorator(f):
        return f
    return decorator


def _is_superadmin() -> bool:
    """The single instance user is the owner."""
    return True


def require_superadmin(f):
    return f


def _maintenance_blocks_request() -> tuple[bool, str]:
    return False, ""


@app.before_request
def _require_auth_global():
    """All requests run as the local instance user. No auth surface."""
    if request.method == "OPTIONS":
        return None
    _bind_local_user()
    return None


# ── BYOK gate: refuse a generation before it can spend money ─────

_GENERATION_KEY_RULES = (
    (re.compile(r"^/api/generate_script$"), "script"),
    (re.compile(r"^/api/episodes/\d+/generate$"), "video"),
    (re.compile(r"^/api/library/generate$"), "image"),
    (re.compile(r"^/api/slideshow/\d+/generate$"), "image"),
    (re.compile(r"^/api/storyboards/\d+/generate$"), "image"),
)


@app.before_request
def _enforce_generation_keys():
    if request.method != "POST":
        return None
    path = request.path.rstrip("/") or "/"
    for pattern, kind in _GENERATION_KEY_RULES:
        if pattern.match(path):
            missing = byok.require_generation_keys(kind)
            if missing:
                return jsonify({
                    "error": (
                        "Add API keys in Settings before generating: "
                        + ", ".join(missing)
                        + "."
                    ),
                    "missing_keys": missing,
                }), 400
    return None


# ── BYOK key management ──────────────────────────────────────────

@app.get("/api/keys")
def api_keys_list():
    """Masked key status for the Settings form."""
    return jsonify({
        "keys": byok.public_status(),
        "generation_keys": byok.generation_key_names(),
        "generation": {
            kind: byok.require_generation_keys(kind)
            for kind in byok.GENERATION_REQUIREMENTS
        },
    })


@app.put("/api/keys/<name>")
def api_keys_save(name):
    if name not in byok.KEY_SPECS:
        return {"error": "Unknown key"}, 404
    body = request.get_json(force=True, silent=True) or {}
    value = body.get("value")
    if not isinstance(value, str):
        return {"error": "value must be a string"}, 400
    byok.set_key(name, value)
    return jsonify({"ok": True, "key": next(
        k for k in byok.public_status() if k["name"] == name
    )})


@app.delete("/api/keys/<name>")
def api_keys_clear(name):
    if name not in byok.KEY_SPECS:
        return {"error": "Unknown key"}, 404
    byok.clear_key(name)
    return jsonify({"ok": True})


@app.post("/api/keys/<name>/test")
def api_keys_test(name):
    """Free provider check: no credits are spent."""
    if name not in byok.KEY_SPECS:
        return {"error": "Unknown key"}, 404
    result = byok.validate(name)
    return jsonify(result), (200 if result.get("ok") else 400)


@app.get("/api/auth/me")
def api_auth_me():
    _bind_local_user()
    row = db.get_user(g.user_id) or {}
    return jsonify({
        "id": g.user_id,
        "email": row.get("email", LOCAL_USER_EMAIL),
        "name": row.get("name", LOCAL_USER_NAME),
        "plan": "selfhosted",
        "created_at": row.get("created_at", 0),
    })


# ── Growth: social refunds & referrals ───────────────────────────
# See docs/growth-programs-api.md

# ---------- characters ----------

@app.get("/api/characters")
def api_list_characters():
    client_id = request.args.get("client_id", type=int)
    return jsonify(db.list_characters(client_id))


@app.post("/api/characters")
def api_create_character():
    name = request.form.get("name", "").strip()
    if not name:
        return {"error": "name required"}, 400
    description = request.form.get("description", "")
    cantina_url = request.form.get("cantina_url", "")
    voice_id = request.form.get("voice_id", "")
    client_id = request.form.get("client_id", type=int)
    image_path = None
    if "reference_image" in request.files:
        f = request.files["reference_image"]
        if f.filename:
            # Strip directory components to prevent path traversal
            safe_name = Path(f.filename).name
            safe = f"{name.replace(' ', '_').lower()}_{safe_name}"
            target = UPLOAD_DIR / safe
            f.save(str(target))
            image_path = str(target)
    cid = db.upsert_character(
        name=name, description=description,
        reference_image_path=image_path,
        voice_id=voice_id or None,
        cantina_url=cantina_url or None,
        client_id=client_id,
    )

    # Full Cantina import (image + videos + voice) in background
    if cantina_url and not image_path:
        threading.Thread(
            target=_bg_cantina_full_import, args=(cid, name, cantina_url), daemon=True
        ).start()

    return jsonify(db.get_character(cid))


def _resolve_cantina_url(raw_url: str) -> tuple[str, str]:
    """Normalise any Cantina URL to a working profile URL.

    Returns (canonical_url, username_slug).

    Cantina profile URLs are always  cantina.com/users/{username}
    Accepted input forms:
      cantina.com/users/crystal-johnson       → same
      cantina.com/profile/crystal-johnson     → same (server redirects)
      cantina.ai/c/crystal-johnson            → cantina.com/users/crystal-johnson
      cantina.com/c/crystal-johnson           → cantina.com/users/crystal-johnson
      just a bare username                    → cantina.com/users/{username}
    """
    import requests as _req
    from urllib.parse import urlparse

    url = raw_url.strip().rstrip("/")

    # If it doesn't look like a URL, treat as raw username
    if not url.startswith("http"):
        slug = url.split("/")[-1]
        return f"https://cantina.com/users/{slug}", slug

    parsed = urlparse(url)
    slug = parsed.path.rstrip("/").split("/")[-1]

    # Already a working /users/ or /profile/ path
    if "/users/" in parsed.path or "/profile/" in parsed.path:
        canonical = f"https://cantina.com/users/{slug}"
        return canonical, slug

    # /c/ path → remap to /users/
    if "/c/" in parsed.path:
        canonical = f"https://cantina.com/users/{slug}"
        return canonical, slug

    # Unknown — try as-is after normalising to cantina.com
    canonical = f"https://cantina.com{parsed.path}"
    return canonical, slug


def _name_from_slug(slug: str) -> str:
    return " ".join(part.capitalize() for part in slug.replace("-", " ").split())


def _name_from_cantina_url(url: str) -> str:
    """Back-compat wrapper."""
    _, slug = _resolve_cantina_url(url)
    return _name_from_slug(slug)


def _bg_cantina_full_import(cid: int, char_name: str, cantina_url: str) -> None:
    """Background: scrape Cantina profile → save image + videos + clone voice."""
    from cantina import scrape_cantina_assets, extract_audio_concat, elevenlabs_clone_voice
    work = WORK_DIR / f"cantina_{cid}"
    work.mkdir(parents=True, exist_ok=True)
    log_prefix = f"cantina_import:{cid}"
    try:
        # ---- scrape page (no browser, requests only) ----
        assets = scrape_cantina_assets(cantina_url, work, max_videos=5)
        image_path = assets["image"]
        video_paths = assets["videos"]

        # ---- save reference image ----
        if image_path and Path(image_path).exists():
            target = UPLOAD_DIR / f"{char_name.replace(' ', '_').lower()}_cantina{Path(image_path).suffix}"
            target.write_bytes(Path(image_path).read_bytes())
            db.upsert_character(char_name, reference_image_path=str(target))
            db.log_job(0, f"{log_prefix}:image", "done", str(target))
            print(f"  [import] image saved: {target}")
        else:
            db.log_job(0, f"{log_prefix}:image", "error", "no image found")

        # ---- voice clone (only if ElevenLabs key set and we have videos) ----
        if video_paths:
            db.log_job(0, f"{log_prefix}:videos", "done",
                       f"{len(video_paths)} video(s) downloaded")
            el_key = os.environ.get("ELEVENLABS_API_KEY", "")
            if el_key:
                try:
                    audio_path = work / f"{char_name.replace(' ', '_')}_voice.mp3"
                    extract_audio_concat(video_paths, audio_path)
                    voice_id = elevenlabs_clone_voice(char_name, audio_path)
                    db.upsert_character(char_name, voice_id=voice_id)
                    db.log_job(0, f"{log_prefix}:voice", "done", voice_id)
                    print(f"  [import] voice cloned: {voice_id}")
                except Exception as exc:
                    db.log_job(0, f"{log_prefix}:voice", "error", str(exc))
                    print(f"  ! voice clone failed: {exc}")
            else:
                db.log_job(0, f"{log_prefix}:voice", "skipped",
                           "ELEVENLABS_API_KEY not set")
        else:
            db.log_job(0, f"{log_prefix}:videos", "error", "no videos downloaded")

    except Exception as exc:
        db.log_job(0, f"{log_prefix}:error", "error", str(exc))
        print(f"  ! cantina import failed for {char_name}: {exc}")


@app.post("/api/characters/from_cantina")
def api_create_from_cantina():
    """Create a character from a single Cantina URL — name auto-derived from slug."""
    body = request.get_json(force=True, silent=True) or {}
    raw = (body.get("url") or "").strip()
    if not raw:
        return {"error": "url required"}, 400
    canonical, slug = _resolve_cantina_url(raw)
    name = _name_from_slug(slug) or slug
    cid = db.upsert_character(name=name, cantina_url=canonical)
    threading.Thread(
        target=_bg_cantina_full_import, args=(cid, name, canonical), daemon=True
    ).start()
    return jsonify(db.get_character(cid))


@app.post("/api/characters/bulk_cantina")
def api_bulk_cantina():
    """Create one character per Cantina URL (JSON array `urls`)."""
    body = request.get_json(force=True, silent=True) or {}
    raw_urls = [u.strip() for u in (body.get("urls") or []) if u.strip()]
    if not raw_urls:
        return {"error": "urls required"}, 400
    created = []
    for raw in raw_urls:
        canonical, slug = _resolve_cantina_url(raw)
        name = _name_from_slug(slug) or slug
        cid = db.upsert_character(name=name, cantina_url=canonical)
        threading.Thread(
            target=_bg_cantina_full_import, args=(cid, name, canonical), daemon=True
        ).start()
        created.append(db.get_character(cid))
    return jsonify({"created": created})


@app.post("/api/characters/bulk")
def api_bulk_characters():
    """Drop multiple images at once. Each gets a default name (or use the
    matching name in form field 'names[]'). Creates one character per file.
    """
    files = request.files.getlist("files")
    names = request.form.getlist("names")
    descriptions = request.form.getlist("descriptions")
    if not files:
        return {"error": "no files"}, 400
    created = []
    for i, f in enumerate(files):
        if not f.filename:
            continue
        name = (names[i] if i < len(names) and names[i].strip()
                else Path(f.filename).stem.replace("_", " ").title())
        desc = descriptions[i] if i < len(descriptions) else ""
        safe_name = Path(f.filename).name
        safe = f"{name.replace(' ', '_').lower()}_{safe_name}"
        target = UPLOAD_DIR / safe
        f.save(str(target))
        cid = db.upsert_character(
            name=name, description=desc, reference_image_path=str(target))
        created.append(db.get_character(cid))
    return jsonify({"created": created})


@app.delete("/api/characters/<int:cid>")
def api_delete_character(cid):
    db.delete_character(cid)
    return {"ok": True}


@app.post("/api/characters/<int:cid>/fetch_image")
def api_fetch_image(cid):
    ch = db.get_character(cid)
    if not ch:
        return {"error": "character not found"}, 404
    body = request.get_json(silent=True) or {}
    cantina_url = body.get("cantina_url") or ch.get("cantina_url")
    if not cantina_url:
        return {"error": "cantina_url required"}, 400

    def _run():
        try:
            db.upsert_character(ch["name"], cantina_url=cantina_url)
            img = fetch_cantina_image_only(
                cantina_url, WORK_DIR / f"img_{cid}")
            if img:
                target = UPLOAD_DIR / f"{ch['name'].replace(' ', '_').lower()}_cantina{img.suffix}"
                target.write_bytes(img.read_bytes())
                db.upsert_character(ch["name"], reference_image_path=str(target))
                db.log_job(0, f"fetch_image:{cid}", "done", str(target))
            else:
                db.log_job(0, f"fetch_image:{cid}", "error", "no image found")
        except Exception as e:
            db.log_job(0, f"fetch_image:{cid}", "error", str(e))

    threading.Thread(target=_run, daemon=True).start()
    return {"ok": True, "message": "image fetch started"}


@app.get("/api/jobs/recent")
def api_recent_jobs():
    """Return the last 50 background job log entries (newest first)."""
    with db.conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM jobs ORDER BY id DESC LIMIT 50")]
    return jsonify(rows)


@app.get("/api/characters/<int:cid>/image")
def api_character_image(cid):
    ch = db.get_character(cid)
    if not ch or not ch["reference_image_path"]:
        return {"error": "no image"}, 404
    p = Path(ch["reference_image_path"])
    return send_from_directory(p.parent, p.name)


# ---------- voice clone via Cantina ----------

@app.post("/api/characters/<int:cid>/clone_voice")
def api_clone_voice(cid):
    ch = db.get_character(cid)
    if not ch:
        return {"error": "character not found"}, 404
    body = request.get_json(silent=True) or {}
    cantina_url = body.get("cantina_url") or ch.get("cantina_url")
    if not cantina_url:
        return {"error": "cantina_url required"}, 400
    voice_name = body.get("voice_name") or ch["name"]

    def _run():
        try:
            db.upsert_character(ch["name"], cantina_url=cantina_url)
            result = clone_voice_from_cantina(
                cantina_url, voice_name,
                WORK_DIR / f"voice_{cid}",
                max_videos=int(body.get("max_videos", 5)))
            updates: dict = {"voice_id": result["voice_id"]}
            # Save scraped reference image into uploads dir as the character ref
            if result.get("reference_image") and not ch.get("reference_image_path"):
                src = Path(result["reference_image"])
                target = UPLOAD_DIR / f"{ch['name'].replace(' ', '_').lower()}_cantina{src.suffix}"
                target.write_bytes(src.read_bytes())
                updates["reference_image_path"] = str(target)
            db.upsert_character(ch["name"], **updates)
            db.log_job(0, f"voice_clone:{cid}", "done", str(result))
        except Exception as e:
            db.log_job(0, f"voice_clone:{cid}", "error", str(e))

    threading.Thread(target=_run, daemon=True).start()
    return {"ok": True, "message": "voice clone started in background"}


# ---------- clones (person clones: face refs + voice) ----------

@app.get("/api/clones")
def api_list_clones():
    return jsonify(db.list_clones())


@app.get("/api/clones/<int:cid>")
def api_get_clone(cid):
    clone = db.get_clone(cid)
    if not clone:
        return {"error": "not found"}, 404
    return jsonify(clone)


@app.post("/api/clones")
def api_create_clone():
    """Create a new clone. Accepts multipart form with name, style_notes,
    face_refs[] (image files), and voice_sample (audio file)."""
    name = request.form.get("name", "").strip()
    if not name:
        return {"error": "name required"}, 400
    style_notes = request.form.get("style_notes", "")
    clone_id = db.create_clone(name, style_notes)

    # Save face reference images (up to 8)
    face_files = request.files.getlist("face_refs")
    for i, f in enumerate(face_files[:8]):
        if not f.filename:
            continue
        safe = f"clone_{clone_id}_face_{i}_{Path(f.filename).name}"
        target = UPLOAD_DIR / safe
        f.save(str(target))
        db.add_clone_asset(clone_id, "face", str(target))

    # Save voice sample (single audio file)
    if "voice_sample" in request.files:
        vf = request.files["voice_sample"]
        if vf.filename:
            safe = f"clone_{clone_id}_voice_{Path(vf.filename).name}"
            target = UPLOAD_DIR / safe
            vf.save(str(target))
            db.add_clone_asset(clone_id, "voice", str(target))
            # Auto-clone voice via ElevenLabs in background if key is set
            el_key = os.environ.get("ELEVENLABS_API_KEY", "")
            if el_key:
                _target = str(target)
                def _clone_voice():
                    try:
                        from cantina import elevenlabs_clone_voice
                        voice_id = elevenlabs_clone_voice(name, _target)
                        db.update_clone(clone_id, voice_id=voice_id)
                        db.log_job(0, f"clone_voice:{clone_id}", "done", voice_id)
                    except Exception as exc:
                        db.log_job(0, f"clone_voice:{clone_id}", "error", str(exc))
                threading.Thread(target=_clone_voice, daemon=True).start()

    return jsonify(db.get_clone(clone_id)), 201


@app.post("/api/clones/<int:cid>/assets")
def api_add_clone_assets(cid):
    """Add additional face refs or voice sample to an existing clone."""
    clone = db.get_clone(cid)
    if not clone:
        return {"error": "not found"}, 404

    added = []
    face_files = request.files.getlist("face_refs")
    for i, f in enumerate(face_files[:8]):
        if not f.filename:
            continue
        safe = f"clone_{cid}_face_{len(clone['assets'])+i}_{Path(f.filename).name}"
        target = UPLOAD_DIR / safe
        f.save(str(target))
        aid = db.add_clone_asset(cid, "face", str(target))
        added.append(aid)

    if "voice_sample" in request.files:
        vf = request.files["voice_sample"]
        if vf.filename:
            safe = f"clone_{cid}_voice_{Path(vf.filename).name}"
            target = UPLOAD_DIR / safe
            vf.save(str(target))
            aid = db.add_clone_asset(cid, "voice", str(target))
            added.append(aid)

    return jsonify(db.get_clone(cid))


@app.delete("/api/clones/<int:cid>")
def api_delete_clone(cid):
    db.delete_clone(cid)
    return {"ok": True}


@app.delete("/api/clones/assets/<int:aid>")
def api_delete_clone_asset(aid):
    db.delete_clone_asset(aid)
    return {"ok": True}


@app.get("/api/clones/<int:cid>/assets/<int:aid>/file")
def api_clone_asset_file(cid, aid):
    """Serve a clone asset file (face ref image or voice sample)."""
    clone = db.get_clone(cid)
    if not clone:
        return {"error": "clone not found"}, 404
    asset = next((a for a in clone["assets"] if a["id"] == aid), None)
    if not asset:
        return {"error": "asset not found"}, 404
    p = Path(asset["file_path"])
    if not p.exists():
        return {"error": "file missing"}, 404
    return send_from_directory(p.parent, p.name)


# ---------- episodes ----------

def _episode_playback_url(ep: dict | None, *, probe_remote: bool = True) -> str | None:
    """Best URL for browser playback (Supabase, Atlas CDN, or API proxy).

    probe_remote=False skips per-URL HEAD checks (use on list endpoints).
    """
    if not ep:
        return None
    op = (ep.get("output_path") or "").strip()
    if op.startswith("http://") or op.startswith("https://"):
        return op
    cfg = ep.get("config") or {}
    storage_url = (cfg.get("storage_output_url") or "").strip()
    if storage_url.startswith("http"):
        return storage_url
    remote = _episode_remote_output_url(ep)
    if remote:
        return remote
    eid = int(ep.get("id") or 0)
    if eid <= 0:
        return None
    try:
        import storage as st
        urls = st.episode_output_candidate_urls(eid)
        if not urls:
            return None
        if not probe_remote:
            return urls[0]
        for url in urls:
            try:
                r = _requests.head(url, timeout=8, allow_redirects=True)
                if r.status_code == 200:
                    return url
            except Exception:
                continue
        return urls[0]
    except Exception:
        return None


def _enrich_episode(ep: dict, *, probe_playback: bool = True) -> dict:
    out = dict(ep)
    playback = _episode_playback_url(ep, probe_remote=probe_playback)
    if playback:
        out["playback_url"] = playback
    return out


@app.get("/api/episodes")
def api_list_episodes():
    try:
        eps = db.list_episodes()
    except Exception as exc:
        logger.exception("list_episodes.failed")
        return jsonify({"error": "failed to load episodes", "detail": str(exc)[:300]}), 500
    enriched = []
    for ep in eps:
        try:
            enriched.append(_enrich_episode(ep, probe_playback=False))
        except Exception:
            enriched.append(ep)
    return jsonify(enriched)


def _get_episode_for_request(eid: int) -> dict | None:
    """Tenant-scoped episode; claims user_id=0 orphans from SSE worker builds."""
    ep = db.get_episode(eid)
    if ep:
        return ep
    uid = getattr(g, "user_id", 0) or 0
    if uid:
        claimed = db.claim_orphan_episode(eid, int(uid))
        if claimed:
            logger.info(
                "episode.claimed_orphan episode_id=%s user_id=%s",
                eid, uid,
            )
        return claimed
    return None


@app.get("/api/episodes/<int:eid>")
def api_get_episode(eid):
    ep = _get_episode_for_request(eid)
    if not ep:
        return {"error": "not found"}, 404
    ep["jobs"] = db.episode_jobs(eid)
    return jsonify(_enrich_episode(ep))


@app.post("/api/episodes")
def api_create_episode():
    body = request.get_json(force=True, silent=True) or {}
    title = body.get("title", "Untitled")
    config = body.get("config", {})
    eid = db.create_episode(title, config)
    return jsonify({"id": eid})


@app.put("/api/episodes/<int:eid>")
def api_update_episode(eid):
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    fields = {}
    if "title" in body:
        fields["title"] = body["title"]
    if "config" in body:
        fields["config"] = body["config"]
    if "series_id" in body:
        fields["series_id"] = body["series_id"]
    if not fields:
        return {"ok": True}
    if not db.update_episode(eid, **fields):
        return {"error": "not found"}, 404
    return {"ok": True}


@app.post("/api/episodes/<int:eid>/duplicate")
def api_duplicate_episode(eid):
    """Clone an episode as a new draft with optional title override."""
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    title = body.get("title", f"{ep['title']} (copy)").strip()[:200]
    config = dict(ep.get("config") or _json.loads(ep.get("config_json", "{}")))
    new_eid = db.create_episode(title, config)
    return jsonify({"id": new_eid, "title": title})


@app.get("/api/templates")
def api_list_templates():
    return jsonify(templates_lib.list_templates())


@app.post("/api/templates/<template_id>/apply")
def api_apply_template(template_id):
    """Body: {char_ids: {1:12,...}, title: '...', target_seconds: 20|30|45}"""
    body = request.get_json(force=True, silent=True) or {}
    char_ids_raw = body.get("char_ids") or {}
    char_ids = {int(k): int(v) for k, v in char_ids_raw.items() if v}
    char_names = {}
    for slot, cid in char_ids.items():
        ch = db.get_character(cid)
        if ch:
            char_names[slot] = ch["name"]
    target_seconds = int(body.get("target_seconds", 20))
    if target_seconds not in (20, 30, 45):
        return {"error": "target_seconds must be 20, 30 or 45"}, 400
    try:
        config = templates_lib.apply_template(template_id, char_ids, char_names,
                                              target_seconds=target_seconds)
    except ValueError as e:
        return {"error": str(e)}, 400
    title = body.get("title") or f"{template_id} {target_seconds}s — {int(_time.time())}"
    eid = db.create_episode(title, config)
    return jsonify({"id": eid, "config": config})


@app.post("/api/episodes/<int:eid>/generate")
def api_generate_episode(eid):
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404

    blocked, maint_msg = _maintenance_blocks_request()
    if blocked:
        return jsonify({"error": maint_msg, "maintenance": True}), 503

    body = request.get_json(force=True, silent=True) or {}
    ugc_ctx = {"client_id": (ep.get("config") or {}).get("client_id") or body.get("client_id")}
    autonomy_mode = _get_autonomy_mode(ugc_ctx)
    force_generate = bool(body.get("force_generate"))
    logger.info(
        "episode.generate.request",
        extra={
            "episode_id": eid,
            "user_id": g.user_id,
            "force_generate": force_generate,
            "autonomy_mode": autonomy_mode,
            "event": "generate.request",
        },
    )

    ok, msg, code, extra = _preflight_generation()
    if not ok:
        logger.warning(
            "episode.generate.preflight_denied",
            extra={"episode_id": eid, "gate": "preflight", "error": msg},
        )
        return jsonify({"error": msg, **extra}), code

    allowed, msg, code = _gate_auto_generate(
        ep, autonomy_mode, force_generate=force_generate,
    )
    if not allowed and not force_generate:
        logger.warning(
            "episode.generate.gate_denied",
            extra={
                "episode_id": eid,
                "gate": "autonomy",
                "autonomy_mode": autonomy_mode,
                "error": msg,
            },
        )
        return jsonify({"error": msg, "autonomy_mode": autonomy_mode}), code

    checkpoints = _hitl_checkpoints()
    if autonomy_mode == "hitl" and "render" in checkpoints and not force_generate:
        render_ok, render_msg = _hitl_render_allowed(ep, force_generate=False)
        if not render_ok:
            logger.warning(
                "episode.generate.hitl_denied",
                extra={"episode_id": eid, "gate": "hitl_render", "hitl": True, "error": render_msg},
            )
            return jsonify({"error": render_msg, "checkpoint": "render"}), 403

    score_ok, score_msg = _score_meets_render_gate(ep, force_generate=force_generate)
    logger.info(
        "episode.generate.gates_passed",
        extra={
            "episode_id": eid,
            "force_generate": force_generate,
            "autonomy_mode": autonomy_mode,
            "hitl": autonomy_mode == "hitl",
            "virality_gate_ok": score_ok,
            "gate": score_msg or "ok",
            "event": "generate.start",
        },
    )

    db.set_cancelled(eid, False)

    cfg_pre = ep.get("config") or {}
    _log_generation_analytics(
        "episode_generate_start",
        body=body,
        ep_config=cfg_pre,
        extra={"episode_id": eid},
    )
    out_pre = (ep.get("output_path") or "").strip()
    if (
        cfg_pre.get("ugc_studio_build")
        and out_pre
        and Path(out_pre).exists()
        and not body.get("full_pipeline_rerender")
    ):
        logger.info(
            "episode.generate.skipped",
            extra={
                "episode_id": eid,
                "reason": "ugc_studio_build_complete",
                "event": "generate.skipped",
            },
        )
        return jsonify({
            "ok": True,
            "skipped": True,
            "reason": "ugc_studio_build already produced output — use full_pipeline_rerender to regenerate",
            "output_path": out_pre,
        })

    _thread_uid = g.user_id

    def _run():  # noqa: C901
        set_current_user(_thread_uid)
        try:
            if db.is_cancelled(eid):
                db.update_episode(eid, status="cancelled")
                db.log_job(eid, "cancelled", "cancelled", "user cancelled")
                return
            db.update_episode(eid, status="running")
            logger.info(
                "episode.status",
                extra={"episode_id": eid, "status": "running", "event": "status.transition"},
            )

            config = dict(ep["config"])
            if not config.get("scenes") and config.get("ugc_plan"):
                config["scenes"] = _ugc_plan_to_scenes(config["ugc_plan"])
                db.update_episode_config(eid, config)
            # Keep character_id for per-character voice lookup, but also resolve
            # the reference_image into the scene for the pipeline.
            for sc in config.get("scenes", []):
                cid = sc.get("character_id")
                if cid:
                    ch = db.get_character(int(cid))
                    if ch:
                        sc["reference_image"] = ch.get("reference_image_path")

            config["slug"] = f"ep{eid:03d}"
            if (
                str(config.get("avatar_style") or "").strip() == "ugc_talking_head"
                and len(config.get("scenes") or []) <= 1
                and _ugc_is_seedance_video_model(
                    config.get("video_model") or config.get("ai_model") or ""
                )
            ):
                config["single_reference_image"] = True

            _PIPELINE_JOB_STATUSES = frozenset(
                {"pending", "running", "done", "error", "cancelled", "skipped"}
            )

            def log(stage, status, detail=""):
                # Pipeline passes progress text (e.g. "scene 1/2") as status; keep
                # DB status canonical so the UI does not show duplicate Images rows
                # with mismatched icons (spinner + clock).
                raw = str(status or "").strip()
                low = raw.lower()
                if low in _PIPELINE_JOB_STATUSES:
                    job_status = low
                    job_log = detail
                elif low.startswith("done"):
                    job_status = "done"
                    job_log = raw if not detail else f"{raw} — {detail}"
                elif low.startswith("err"):
                    job_status = "error"
                    job_log = raw if not detail else f"{raw} — {detail}"
                else:
                    job_status = "running"
                    job_log = raw if not detail else f"{raw} — {detail}"
                db.log_job(eid, stage, job_status, job_log)
                logger.info(
                    "episode.pipeline.job",
                    extra={
                        "episode_id": eid,
                        "stage": stage,
                        "status": status,
                        "event": "pipeline.job",
                    },
                )

            def cost(provider, item, units, unit_label, cost_usd):
                db.log_cost(eid, provider, item, units, unit_label, cost_usd)

            settings = db.all_settings()
            from pipeline import _resolve_video_model
            settings_vm = (settings.get("video_model") or settings.get("ai_model") or "").strip()
            if settings_vm and not config.get("video_model") and not config.get("ai_model"):
                config["ai_model"] = settings_vm
            resolved_vm = _resolve_video_model(config)
            config["video_model"] = resolved_vm
            scene_count = len(config.get("scenes") or [])
            if scene_count == 0:
                raise RuntimeError(
                    "Episode has no scenes — add storyboard scenes or a UGC plan before rendering."
                )
            db.update_episode_config(eid, config)
            platforms_str = settings.get("platforms", "")
            platforms = [p.strip() for p in platforms_str.split(",") if p.strip()]
            phone_farm = settings.get("phone_farm_dropbox") or None
            burn_subs = settings.get("burn_subtitles", "1") == "1"
            chatgpt_preset = settings.get("chatgpt_preset_url") or None
            chatgpt_persona = settings.get("chatgpt_inject_persona", "1") == "1"
            try:
                variants = int(settings.get("variants_per_clip", "1"))
            except ValueError:
                variants = 1
            try:
                music_volume = float(settings.get("music_volume", "0.20"))
            except ValueError:
                music_volume = 0.20

            tts_provider = settings.get("tts_provider", "elevenlabs")
            video_mode = config.get("video_mode") or settings.get("video_mode", "lipsync")
            try:
                virality_min = int(settings.get("virality_min_score", "0"))
            except ValueError:
                virality_min = 0

            from pipeline import build_episode as _build, build_episode_comic_grid, build_episode_hybrid, build_episode_flashloop, Cancelled
            logger.info(
                "episode.pipeline.build_start",
                extra={
                    "episode_id": eid,
                    "video_mode": video_mode,
                    "video_model": resolved_vm,
                    "scene_count": scene_count,
                    "virality_min": virality_min,
                    "event": "pipeline.build_start",
                },
            )
            try:
                if video_mode == "flashloop":
                    final = build_episode_flashloop(
                        config, OUTPUT_DIR, log=log, cost=cost,
                        cancel_flag=lambda: db.is_cancelled(eid),
                        characters_lookup=db.get_character,
                        tts_provider=tts_provider,
                        music_volume=music_volume,
                    )
                elif video_mode in ("montage", "hybrid"):
                    final = build_episode_hybrid(
                        config, OUTPUT_DIR, log=log, cost=cost,
                        cancel_flag=lambda: db.is_cancelled(eid),
                        characters_lookup=db.get_character,
                        tts_provider=tts_provider,
                        music_volume=music_volume,
                        burn_subtitles=burn_subs,
                    )
                elif video_mode == "comic_grid":
                    final = build_episode_comic_grid(
                        config, OUTPUT_DIR, log=log, cost=cost,
                        cancel_flag=lambda: db.is_cancelled(eid),
                        characters_lookup=db.get_character,
                    )
                else:
                    final = _build(
                        config, OUTPUT_DIR, log=log, cost=cost,
                        cancel_flag=lambda: db.is_cancelled(eid),
                        characters_lookup=db.get_character,
                        variants_per_clip=variants,
                        music_volume=music_volume,
                        burn_subtitles=burn_subs,
                        platforms=platforms or None,
                        phone_farm_dropbox=phone_farm,
                        chatgpt_preset_url=chatgpt_preset,
                        chatgpt_inject_persona=chatgpt_persona,
                        tts_provider=tts_provider,
                        video_mode=video_mode,
                        virality_min_score=virality_min,
                    )
                if db.is_cancelled(eid):
                    db.update_episode(eid, status="cancelled")
                    db.log_job(eid, "cancelled", "cancelled", "user cancelled")
                    logger.info(
                        "episode.status",
                        extra={
                            "episode_id": eid,
                            "status": "cancelled",
                            "event": "status.transition",
                        },
                    )
                    return
                db.update_episode(eid, status="done", output_path=_persist_episode_output(eid, final))
                _set_episode_qa_status(eid, "pending")
                _run_post_render_virality_qa(eid, final)
                logger.info(
                    "episode.status",
                    extra={
                        "episode_id": eid,
                        "status": "done",
                        "event": "status.transition",
                    },
                )
                _notify(
                    _thread_uid,
                    "episode.done",
                    f"Episode #{eid} finished: {ep.get('title', '')}",
                    {"episode_id": eid, "title": ep.get("title")},
                )
                # ComfyUI-pattern: write workflow JSON sidecar next to MP4
                try:
                    sidecar = Path(str(final)).with_suffix(".workflow.json")
                    sidecar.write_text(_json.dumps({
                        "title": ep.get("title"),
                        "studio": ep["config"].get("template_id") or ep["config"].get("studio") or "drama",
                        "config": ep["config"],
                        "exported_at": int(_time.time()),
                        "version": 1,
                    }, indent=2), encoding="utf-8")
                except Exception:
                    pass
                if ep.get("series_id"):
                    db.increment_series_count(ep["series_id"])
            except Cancelled:
                db.update_episode(eid, status="cancelled")
                db.log_job(eid, "cancelled", "cancelled", "user cancelled")
                logger.info(
                    "episode.status",
                    extra={"episode_id": eid, "status": "cancelled", "event": "status.transition"},
                )
        except Exception as e:
            if db.is_cancelled(eid):
                db.update_episode(eid, status="cancelled")
                db.log_job(eid, "cancelled", "cancelled", "user cancelled")
                return
            db.update_episode(eid, status="error")
            db.log_job(eid, "error", "error", str(e))
            logger.exception(
                "episode.pipeline.failed",
                extra={"episode_id": eid, "status": "error", "event": "pipeline.error"},
            )
            _notify(
                _thread_uid,
                "episode.failed",
                f"Episode #{eid} failed: {ep.get('title', '')}",
                {"episode_id": eid, "error": str(e)[:500]},
            )

    threading.Thread(target=_run, daemon=True).start()
    logger.info(
        "episode.generate.queued",
        extra={"episode_id": eid, "user_id": _thread_uid, "event": "generate.queued"},
    )
    return {"ok": True}


@app.post("/api/episodes/<int:eid>/cancel")
@require_auth
def api_cancel_episode(eid):
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404
    db.set_cancelled(eid, True)
    if ep.get("status") in ("running", "queued", "pending"):
        db.update_episode(eid, status="cancelled")
        db.log_job(eid, "cancelled", "cancelled", "user cancelled")
        logger.info(
            "episode.status",
            extra={"episode_id": eid, "status": "cancelled", "event": "status.transition"},
        )
    return jsonify({"ok": True, "status": db.get_episode(eid).get("status", "cancelled")})


@app.get("/api/pending-publish")
@require_auth
def api_pending_publish():
    """Episodes awaiting human approve before post."""
    items = db.list_pending_publish_episodes()
    return jsonify({"items": items, "count": len(items)})


@app.post("/api/episodes/<int:eid>/approve-publish")
@require_auth
def api_approve_publish(eid):
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    autonomy_mode = _get_autonomy_mode(
        {"client_id": (ep.get("config") or {}).get("client_id")}
    )
    checkpoints = _hitl_checkpoints()
    if autonomy_mode == "hitl" and "publish" in checkpoints:
        if ep.get("publish_status") not in ("pending_review", None) and not body.get("force"):
            pass
    status = (body.get("status") or "approved").strip().lower()
    if status not in PUBLISH_STATUSES:
        status = "approved"
    db.set_episode_publish_status(eid, status)
    cfg = dict(ep.get("config") or {})
    cfg.pop("publish_blocked_reason", None)
    db.update_episode_config(eid, cfg)
    if status == "approved":
        _fire_webhooks(
            "publish.approved",
            {"episode_id": eid, "title": ep.get("title"), "auto": False},
        )
    return jsonify({"ok": True, "episode_id": eid, "publish_status": status})


@app.post("/api/episodes/<int:eid>/approve-render")
@require_auth
def api_approve_render(eid):
    """HITL render checkpoint — allow auto-generate for this episode."""
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404
    cfg = dict(ep.get("config") or {})
    cfg["hitl_render_approved"] = True
    db.update_episode_config(eid, cfg)
    return jsonify({"ok": True, "episode_id": eid, "hitl_render_approved": True})


@app.post("/api/episodes/<int:eid>/mark-redo")
@require_auth
def api_mark_redo(eid):
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    needs_redo = bool(body.get("needs_redo", True))
    cfg = dict(ep.get("config") or {})
    cfg["needs_redo"] = needs_redo
    db.update_episode_config(eid, cfg)
    if needs_redo:
        db.update_episode(eid, status="draft")
    return jsonify({"ok": True, "episode_id": eid, "needs_redo": needs_redo})


@app.get("/api/episodes/<int:eid>/stream")
def api_episode_stream(eid):
    """Server-Sent Events for live job/status updates."""
    logger.info(
        "episode.stream.connect episode_id=%s user_id=%s auth_source=%s",
        eid, getattr(g, "user_id", 0), auth.token_source() or "middleware",
    )
    @stream_with_context
    def gen():
        last_id = 0
        last_status = None
        # Send initial snapshot
        ep = db.get_episode(eid)
        if not ep:
            yield f"data: {_json.dumps({'error': 'not found'})}\n\n"
            return
        for j in db.episode_jobs(eid):
            yield f"data: {_json.dumps({'type':'job','job':j})}\n\n"
            last_id = max(last_id, j["id"])
        yield f"data: {_json.dumps({'type':'status','status':ep['status']})}\n\n"
        last_status = ep["status"]

        # Poll for updates
        for _ in range(600):  # ~30 min max stream
            _time.sleep(3)
            ep = db.get_episode(eid)
            if not ep:
                break
            jobs = [j for j in db.episode_jobs(eid) if j["id"] > last_id]
            for j in jobs:
                yield f"data: {_json.dumps({'type':'job','job':j})}\n\n"
                last_id = max(last_id, j["id"])
            if ep["status"] != last_status:
                yield f"data: {_json.dumps({'type':'status','status':ep['status']})}\n\n"
                last_status = ep["status"]
            if ep["status"] in ("done", "error", "cancelled"):
                break
    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache",
                             "X-Accel-Buffering": "no"})


# ---------- settings ----------

@app.get("/api/settings")
def api_get_settings():
    s = db.all_settings()
    client_id = request.args.get("client_id", type=int)
    ctx = {"client_id": client_id} if client_id else None
    effective = _get_autonomy_mode(ctx)
    global_mode = (s.get("autonomy_mode") or AUTONOMY_DEFAULT).strip().lower()
    client_override = ""
    if client_id:
        cm = db.get_client_autonomy_mode(client_id)
        if cm:
            client_override = cm
    out = dict(s)
    user_prefs = db.get_user_production_prefs(g.user_id)
    for key in db.PRODUCTION_PREF_KEYS:
        if key in user_prefs:
            out[key] = user_prefs[key]
    out["effective_autonomy_mode"] = effective
    out["global_autonomy_mode"] = global_mode if global_mode in AUTONOMY_MODES else AUTONOMY_DEFAULT
    out["client_autonomy_override"] = client_override
    return jsonify(out)


@app.post("/api/settings")
@require_role("editor")
def api_set_settings():
    body = request.get_json(force=True, silent=True) or {}
    client_id = body.pop("client_id", None)
    if client_id is not None:
        try:
            client_id = int(client_id)
        except (TypeError, ValueError):
            client_id = None
    user_pref_updates: dict[str, str] = {}
    for k in list(body.keys()):
        if k in db.PRODUCTION_PREF_KEYS:
            user_pref_updates[k] = str(body.pop(k))
    if user_pref_updates:
        db.set_user_production_prefs(g.user_id, **user_pref_updates)
    for k, v in body.items():
        db.set_setting(str(k), str(v))
    if client_id and "autonomy_mode" in body:
        client = db.get_client(client_id)
        if client:
            cfg = dict(client.get("config") or {})
            mode = str(body["autonomy_mode"]).strip().lower()
            if mode in AUTONOMY_MODES:
                cfg["autonomy_mode"] = mode
                db.update_client(client_id, config=cfg)
    _audit("update", "settings", metadata={"keys": list(body.keys())})
    s = db.all_settings()
    ctx = {"client_id": client_id} if client_id else None
    s["effective_autonomy_mode"] = _get_autonomy_mode(ctx)
    return {"ok": True, "settings": s}


# ---------- audit logs ----------

@app.get("/api/audit-logs")
def api_list_audit_logs():
    """List audit logs for the current user (or all if admin)."""
    limit = min(int(request.args.get("limit", 100)), 500)
    offset = int(request.args.get("offset", 0))
    logs = db.list_audit_logs(user_id=g.user_id, limit=limit, offset=offset)
    return jsonify(logs)


def _audit(action: str, resource_type: str, resource_id: int | None = None,
           metadata: dict | None = None) -> None:
    """Fire-and-forget audit log entry."""
    try:
        ip = request.remote_addr or ""
        db.log_audit(action, resource_type, resource_id, metadata, ip)
    except Exception:
        pass


@app.get("/api/auth/role")
def api_get_role():
    """Return current user's effective role."""
    return jsonify({"role": db.get_user_role(g.user_id)})





# ── Notifications (Telegram / Discord / Slack) ─────────────────

from notification_service import (
    PROVIDER_META,
    EVENT_LABELS,
    send_notification,
    send_test_message,
)


def _notify(user_id: int, event: str, message: str, payload: dict | None = None) -> None:
    if user_id:
        send_notification(user_id, event, message, payload)


@app.get("/api/notifications/providers")
@require_auth
def api_notification_providers():
    telegram_ok = bool((os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip())
    meta = {}
    for key, prov in PROVIDER_META.items():
        entry = dict(prov)
        if key == "telegram":
            entry["configured"] = telegram_ok
        else:
            entry["configured"] = True
        meta[key] = entry
    return jsonify({"providers": meta, "events": EVENT_LABELS})


@app.get("/api/notifications/channels")
@require_auth
def api_list_notification_channels():
    return jsonify(db.list_notification_channels())


@app.post("/api/notifications/channels")
@require_auth
def api_create_notification_channel():
    body = request.get_json(force=True, silent=True) or {}
    provider = (body.get("provider") or "").strip().lower()
    if provider not in ("telegram", "discord", "slack"):
        return {"error": "provider must be telegram, discord, or slack"}, 400
    label = (body.get("label") or provider).strip()
    config = body.get("config") or {}
    if not isinstance(config, dict):
        return {"error": "config must be an object"}, 400
    events = body.get("events") or ["*"]
    if not isinstance(events, list):
        return {"error": "events must be an array"}, 400
    if provider == "telegram" and not str(config.get("chat_id", "")).strip():
        return {"error": "chat_id required for Telegram"}, 400
    if provider in ("discord", "slack"):
        url = (config.get("webhook_url") or "").strip()
        if not url.startswith("https://"):
            return {"error": "webhook_url required (https)"}, 400
    enabled = body.get("enabled", True)
    cid = db.create_notification_channel(
        provider, label, config, events=events, enabled=bool(enabled)
    )
    _audit("create", "notification_channel", cid, {"provider": provider})
    return jsonify(db.get_notification_channel(cid)), 201


@app.put("/api/notifications/channels/<int:cid>")
@require_auth
def api_update_notification_channel(cid):
    body = request.get_json(force=True, silent=True) or {}
    ch = db.get_notification_channel(cid)
    if not ch:
        return {"error": "not found"}, 404
    updates = {}
    if "label" in body:
        updates["label"] = body["label"]
    if "enabled" in body:
        updates["enabled"] = bool(body["enabled"])
    if "config" in body:
        updates["config"] = body["config"]
    if "events" in body:
        updates["events"] = body["events"]
    db.update_notification_channel(cid, **updates)
    return jsonify(db.get_notification_channel(cid))


@app.delete("/api/notifications/channels/<int:cid>")
@require_auth
def api_delete_notification_channel(cid):
    ch = db.get_notification_channel(cid)
    if not ch:
        return {"error": "not found"}, 404
    _audit("delete", "notification_channel", cid)
    db.delete_notification_channel(cid)
    return {"ok": True}


@app.post("/api/notifications/channels/<int:cid>/test")
@require_auth
def api_test_notification_channel(cid):
    ch = db.get_notification_channel(cid)
    if not ch:
        return {"error": "not found"}, 404
    ok, err = send_test_message(ch)
    db.mark_notification_channel_sent(cid, error=err)
    if ok:
        return jsonify({"ok": True})
    return {"error": err or "send failed"}, 502


# ── Webhooks ──────────────────────────────────────────────────────

import hashlib
import hmac
import requests as _requests


def _fire_webhooks(event: str, payload: dict) -> None:
    """Send webhook notifications for an event (fire-and-forget, threaded)."""
    user_id = getattr(g, "user_id", 0)
    if not user_id:
        return
    hooks = db.get_active_webhooks_for_event(user_id, event)
    if not hooks:
        return

    def _send(hook):
        body = _json.dumps({"event": event, "data": payload, "timestamp": int(_time.time())})
        sig = hmac.new(hook["secret"].encode(), body.encode(), hashlib.sha256).hexdigest()
        try:
            resp = _requests.post(
                hook["url"],
                data=body,
                headers={"Content-Type": "application/json", "X-Webhook-Signature": sig},
                timeout=10,
            )
            db.mark_webhook_triggered(hook["id"], resp.status_code)
            pass
        except Exception as exc:
            db.mark_webhook_triggered(hook["id"], 0)
            _ac.log_webhook_delivery(
                hook["id"], user_id, event, 0, False, str(exc), payload=payload,
            )

    for h in hooks:
        threading.Thread(target=_send, args=(h,), daemon=True).start()


@app.get("/api/webhooks")
def api_list_webhooks():
    return jsonify(db.list_webhooks())


@app.post("/api/webhooks")
@require_role("admin")
def api_create_webhook():
    body = request.get_json(force=True, silent=True) or {}
    url = body.get("url", "").strip()
    if not url:
        return {"error": "url required"}, 400
    events = body.get("events", "*")
    secret = body.get("secret") or secrets.token_hex(16)
    wid = db.create_webhook(url, events, secret)
    _audit("create", "webhook", wid, {"url": url})
    return jsonify(db.get_webhook(wid)), 201


@app.put("/api/webhooks/<int:wid>")
@require_role("admin")
def api_update_webhook(wid):
    body = request.get_json(force=True, silent=True) or {}
    db.update_webhook(wid, **body)
    return jsonify(db.get_webhook(wid))


@app.delete("/api/webhooks/<int:wid>")
@require_role("admin")
def api_delete_webhook(wid):
    _audit("delete", "webhook", wid)
    db.delete_webhook(wid)
    return {"ok": True}


@app.post("/api/webhooks/<int:wid>/test")
@require_role("admin")
def api_test_webhook(wid):
    """Send a test event to a webhook."""
    hook = db.get_webhook(wid)
    if not hook:
        return {"error": "not found"}, 404
    body = _json.dumps({"event": "test", "data": {"message": "Webhook test"}, "timestamp": int(_time.time())})
    sig = hmac.new(hook["secret"].encode(), body.encode(), hashlib.sha256).hexdigest()
    try:
        resp = _requests.post(
            hook["url"],
            data=body,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": sig},
            timeout=10,
        )
        db.mark_webhook_triggered(wid, resp.status_code)
        return {"ok": True, "status_code": resp.status_code}
    except Exception as e:
        db.mark_webhook_triggered(wid, 0)
        return {"error": str(e)}, 502


# ---------- workflows (user-saved presets) ----------

WORKFLOW_TEMPLATES = [
    {
        "id": "ugc_quick_launch",
        "name": "UGC Quick Launch",
        "description": "Fast concept-to-episode workflow with optional auto-render.",
        "studio": "ugc",
        "config": {"concept": "", "target_seconds": 20, "ai_model": "kling_v3", "output_format": "tiktok"},
        "steps": [
            {"type": "set_title_prefix", "value": "UGC"},
            {"type": "set_field", "field": "target_seconds", "value": 20},
        ],
    },
    {
        "id": "hook_lab",
        "name": "Hook Lab",
        "description": "Prep hook-first concepts before generation.",
        "studio": "ad",
        "config": {"concept": "", "target_seconds": 30, "ai_model": "kling_v3", "output_format": "tiktok"},
        "steps": [
            {"type": "prepend_concept", "value": "Open with a high-curiosity hook:"},
            {"type": "set_field", "field": "target_seconds", "value": 30},
        ],
    },
    {
        "id": "testimonial_ugc",
        "name": "Testimonial UGC",
        "description": "3-clip testimonial story workflow for trust-building UGC.",
        "studio": "ugc",
        "config": {
            "concept": "",
            "target_seconds": 15,
            "ai_model": "seedance",
            "output_format": "tiktok",
            "content_format": "testimonial_3clip",
        },
        "steps": [
            {"type": "prepend_concept", "value": "Authentic couch testimonial:"},
            {"type": "set_field", "field": "target_seconds", "value": 15},
        ],
    },
]


def _run_episode_generation_async(eid: int) -> None:
    import requests as _req

    _hdrs = _internal_headers(g.user_id)
    threading.Thread(
        target=lambda: _req.post(
            _internal_api_url(f"/api/episodes/{eid}/generate"),
            headers=_hdrs,
        ),
        daemon=True,
    ).start()


def _apply_workflow_steps(cfg: dict, steps: list[dict]) -> dict:
    out = dict(cfg)
    for step in steps:
        stype = (step.get("type") or "").strip()
        if stype == "set_field":
            field = (step.get("field") or "").strip()
            if field:
                out[field] = step.get("value")
        elif stype == "prepend_concept":
            value = str(step.get("value") or "").strip()
            concept = str(out.get("concept") or "").strip()
            out["concept"] = f"{value} {concept}".strip()
        elif stype == "append_concept":
            value = str(step.get("value") or "").strip()
            concept = str(out.get("concept") or "").strip()
            out["concept"] = f"{concept} {value}".strip()
        elif stype == "set_title_prefix":
            out["_title_prefix"] = str(step.get("value") or "").strip()
    return out


@app.get("/api/workflows")
def api_list_workflows():
    studio = request.args.get("studio") or None
    return jsonify(db.list_workflows(studio))


@app.get("/api/workflows/<int:wid>")
def api_get_workflow(wid):
    w = db.get_workflow(wid)
    if not w:
        return {"error": "not found"}, 404
    return jsonify(w)


@app.post("/api/workflows")
def api_create_workflow():
    body = request.get_json(force=True, silent=True) or {}
    name = (body.get("name") or "").strip()
    studio = (body.get("studio") or "").strip()
    config = body.get("config") or {}
    if not name or not studio:
        return {"error": "name and studio required"}, 400
    wid = db.create_workflow(
        name=name,
        studio=studio,
        config=config,
        steps=body.get("steps") or [],
        canvas=body.get("canvas"),
        description=body.get("description", ""),
        preset_id=body.get("preset_id"),
        thumbnail_path=body.get("thumbnail_path"),
    )
    _audit("create", "workflow", wid, {"name": name, "studio": studio})
    return jsonify(db.get_workflow(wid))


@app.put("/api/workflows/<int:wid>")
def api_update_workflow(wid):
    body = request.get_json(force=True, silent=True) or {}
    fields = {}
    for k in ("name", "description", "studio", "config", "steps", "canvas", "preset_id", "thumbnail_path"):
        if k in body:
            fields[k] = body[k]
    db.update_workflow(wid, **fields)
    _audit("update", "workflow", wid, {"fields": list(fields.keys())})
    return jsonify(db.get_workflow(wid))


@app.delete("/api/workflows/<int:wid>")
def api_delete_workflow(wid):
    db.delete_workflow(wid)
    _audit("delete", "workflow", wid)
    return {"ok": True}


@app.post("/api/workflows/from_episode/<int:eid>")
def api_workflow_from_episode(eid):
    """Save an existing episode's config as a reusable workflow."""
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "episode not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    name = (body.get("name") or ep["title"]).strip()
    studio = (body.get("studio") or ep.get("config", {}).get("studio")
              or "drama").strip()
    wid = db.create_workflow(
        name=name,
        studio=studio,
        config=ep["config"],
        steps=body.get("steps") or [],
        description=body.get("description", ""),
    )
    _audit("create_from_episode", "workflow", wid, {"episode_id": eid})
    return jsonify(db.get_workflow(wid))


@app.get("/api/workflows/templates")
def api_workflow_templates():
    return jsonify(WORKFLOW_TEMPLATES)


@app.get("/api/workflows/<int:wid>/runs")
def api_workflow_runs(wid):
    if not db.get_workflow(wid):
        return {"error": "workflow not found"}, 404
    limit = min(int(request.args.get("limit", 50)), 200)
    return jsonify(db.list_workflow_runs(wid, limit=limit))


@app.post("/api/workflows/<int:wid>/run")
def api_workflow_run(wid):
    """Create a new episode from a workflow + optional concept override."""
    w = db.get_workflow(wid)
    if not w:
        return {"error": "workflow not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    concept = (body.get("concept") or "").strip()
    title = (body.get("title") or w["name"]).strip()
    cfg = dict(w["config"])
    if concept:
        cfg["concept"] = concept
    cfg = _apply_workflow_steps(cfg, w.get("steps") or [])
    if cfg.get("_title_prefix") and not body.get("title"):
        title = f"{cfg['_title_prefix']} · {title}"
    cfg.pop("_title_prefix", None)

    ugc_ctx = {"client_id": body.get("client_id")}
    autonomy_mode = _get_autonomy_mode(ugc_ctx)
    auto_generate = _resolve_workflow_auto_generate(body, autonomy_mode)
    force_generate = bool(body.get("force_generate"))

    run_id = db.create_workflow_run(
        workflow_id=wid,
        input_payload={
            "concept_override": concept,
            "title_override": body.get("title"),
            "auto_generate": auto_generate,
        },
    )

    eid = db.create_episode(title, cfg)
    with db.conn() as c:
        c.execute("UPDATE episodes SET workflow_id=? WHERE id=?", (wid, eid))
    db.increment_workflow_usage(wid)
    ep = db.get_episode(eid)
    if auto_generate:
        ok, msg, code, extra = _preflight_generation()
        if not ok:
            return jsonify({"error": msg, "episode_id": eid, **extra}), code
        allowed, msg, code = _gate_auto_generate(
            ep, autonomy_mode, force_generate=force_generate,
        )
        if not allowed:
            return jsonify({"error": msg, "episode_id": eid, "autonomy_mode": autonomy_mode}), code
        _run_episode_generation_async(eid)
    db.finish_workflow_run(
        run_id=run_id,
        status="done",
        output_payload={"episode_id": eid, "title": title, "auto_generate": auto_generate},
        episode_id=eid,
    )
    _audit("run", "workflow", wid, {"episode_id": eid, "workflow_run_id": run_id})
    return jsonify({
        "episode_id": eid,
        "title": title,
        "workflow_run_id": run_id,
        "auto_generate": auto_generate,
        "autonomy_mode": autonomy_mode,
    })


# ---------- retry-from-stage ----------

@app.post("/api/episodes/<int:eid>/retry_from_stage")
def api_retry_from_stage(eid):
    """Re-run the pipeline starting at a specific stage. n8n-style."""
    body = request.get_json(force=True, silent=True) or {}
    stage_id = (body.get("stage") or "").strip()
    if not stage_id:
        return {"error": "stage required"}, 400
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "episode not found"}, 404
    # Reset status, mark resume_from in config
    cfg = dict(ep["config"])
    cfg["resume_from"] = stage_id
    db.update_episode_config(eid, cfg)
    db.set_episode_status(eid, "pending")
    db.set_episode_cancelled(eid, False)
    # Trigger generate (existing pipeline handles resume_from)
    import requests as _req
    _hdrs = _internal_headers(g.user_id)
    threading.Thread(
        target=lambda: _req.post(
            _internal_api_url(f"/api/episodes/{eid}/generate"),
            headers=_hdrs),
        daemon=True,
    ).start()
    return jsonify({"ok": True, "stage": stage_id})


# ---------- pipelines (visual pipeline builder) ----------

@app.get("/api/pipelines")
def api_list_pipelines():
    templates = request.args.get("templates") == "1"
    return jsonify(db.list_pipelines(templates_only=templates))


@app.get("/api/pipelines/<int:pid>")
def api_get_pipeline(pid):
    p = db.get_pipeline(pid)
    if not p:
        return {"error": "not found"}, 404
    return jsonify(p)


@app.post("/api/pipelines")
def api_create_pipeline():
    body = request.get_json(force=True, silent=True) or {}
    name = (body.get("name") or "Untitled Pipeline").strip()
    graph = body.get("graph") or {}
    desc = (body.get("description") or "").strip()
    pid = db.create_pipeline(name=name, graph=graph, description=desc)
    return jsonify(db.get_pipeline(pid))


@app.put("/api/pipelines/<int:pid>")
def api_update_pipeline(pid):
    body = request.get_json(force=True, silent=True) or {}
    result = db.update_pipeline(
        pid,
        name=body.get("name"),
        graph=body.get("graph"),
        description=body.get("description"),
    )
    if not result:
        return {"error": "not found"}, 404
    return jsonify(result)


@app.delete("/api/pipelines/<int:pid>")
def api_delete_pipeline(pid):
    if db.delete_pipeline(pid):
        return {"ok": True}
    return {"error": "not found"}, 404


@app.post("/api/pipelines/<int:pid>/run")
def api_run_pipeline(pid):
    """Run a saved pipeline. Returns SSE stream with per-node progress."""
    p = db.get_pipeline(pid)
    if not p:
        return {"error": "pipeline not found"}, 404
    graph = p["graph"]
    body = request.get_json(force=True, silent=True) or {}
    return _pipeline_run_sse(graph, pipeline_id=pid, run_opts=body)


@app.post("/api/pipelines/run_adhoc")
def api_run_pipeline_adhoc():
    """Run an unsaved pipeline graph directly. Returns SSE stream."""
    body = request.get_json(force=True, silent=True) or {}
    graph = body.get("graph")
    if not graph or not graph.get("nodes"):
        return {"error": "graph with nodes required"}, 400

    name = (body.get("name") or "Ad-hoc Pipeline").strip()
    pid = db.create_pipeline(name=name, graph=graph, description="Ad-hoc run")
    return _pipeline_run_sse(graph, pipeline_id=pid, run_opts=body, adhoc=True)


@app.post("/api/pipelines/validate")
def api_validate_pipeline():
    """Validate graph + return cost/time estimate before running."""
    import pipeline_engine
    body = request.get_json(force=True, silent=True) or {}
    graph = body.get("graph") or {}
    validation = pipeline_engine.validate_graph(graph)
    estimate = pipeline_engine.estimate_graph(graph)
    return jsonify({**validation, "estimate": estimate})


@app.post("/api/pipeline_runs/<int:rid>/cancel")
def api_cancel_pipeline_run(rid):
    import pipeline_engine
    if pipeline_engine.cancel_pipeline_run(rid):
        return jsonify({"ok": True, "run_id": rid, "status": "cancelled"})
    return {"error": "run not found or not cancellable"}, 404


def _pipeline_run_sse(graph, pipeline_id: int, run_opts: dict | None = None, adhoc: bool = False):
    """Shared SSE runner for saved + ad-hoc pipeline execution."""
    run_opts = run_opts or {}
    run_id = db.create_pipeline_run(pipeline_id)
    uid = g.user_id
    cached_outputs = run_opts.get("cached_outputs")
    run_from_node = run_opts.get("run_from_node")

    def _generate():
        import pipeline_engine
        from auth import _user_ctx

        _user_ctx.user_id = uid
        pipeline_engine.register_run_cancel(run_id)

        progress_queue = []

        def on_progress(prog):
            progress_queue.append(prog)

        def _run():
            try:
                pipeline_engine.execute_pipeline(
                    run_id=run_id,
                    graph=graph,
                    on_progress=on_progress,
                    cancel_flag=pipeline_engine.cancel_flag_for(run_id),
                    cached_outputs=cached_outputs,
                    run_from_node=run_from_node,
                )
            except Exception:
                pass

        t = threading.Thread(target=_run, daemon=True)
        t.start()

        start_payload = {"run_id": run_id, "status": "started"}
        if adhoc:
            start_payload["pipeline_id"] = pipeline_id
        yield f"data: {_json.dumps(start_payload)}\n\n"

        import time as _t
        while t.is_alive() or progress_queue:
            while progress_queue:
                prog = progress_queue.pop(0)
                yield f"data: {_json.dumps(prog)}\n\n"
            if t.is_alive():
                _t.sleep(0.5)

        run = db.get_pipeline_run(run_id)
        yield f"data: {_json.dumps({'run_id': run_id, 'status': run['status'] if run else 'unknown', 'done': True})}\n\n"

    return app.response_class(
        _generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/pipeline_runs/<int:rid>")
def api_get_pipeline_run(rid):
    run = db.get_pipeline_run(rid)
    if not run:
        return {"error": "not found"}, 404
    return jsonify(run)


@app.get("/api/pipeline_runs/<int:rid>/media/<path:subpath>")
def api_pipeline_run_media(rid, subpath):
    """Serve generated images/videos from a pipeline run output folder."""
    from flask import send_file

    run_dir = (Path(__file__).parent / "data" / "pipeline_outputs" / f"run_{rid}").resolve()
    target = (run_dir / subpath).resolve()
    if not str(target).startswith(str(run_dir)):
        return {"error": "forbidden"}, 403
    if not target.is_file():
        return {"error": "not found"}, 404

    ext = target.suffix.lower()
    mime = {
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
    }.get(ext, "application/octet-stream")
    return send_file(target, mimetype=mime)


@app.get("/api/pipelines/<int:pid>/runs")
def api_list_pipeline_runs(pid):
    return jsonify(db.list_pipeline_runs(pid))


# ---------- operator (agentic control plane) ----------

OPERATOR_HIGH_IMPACT = {
    "create_workflow",
    "run_workflow",
    "generate_script",
    "generate_hooks",
    "generate_ideas",
    "ugc_generate_ideas",
    "ugc_create_plan",
}

AUTONOMY_MODES = ("manual", "hitl", "autonomous")
AUTONOMY_DEFAULT = "autonomous"
# Operator is always fully autonomous — decoupled from studio/workflow autonomy_mode.
OPERATOR_AUTONOMY = "autonomous"

OPERATOR_PIPELINE_ACTIONS = frozenset({
    "run_workflow",
    "generate_script",
    "spin_variants_from_winning",
    "ugc_run_pipeline",
    "ugc_quick_build",
    "ugc_start_build",
    "generate_episode",
    "create_episode_from_concept",
})

SCHEDULE_OPERATOR_ALLOWLIST = frozenset({
    "ugc_generate_ideas",
    "ugc_create_plan",
    "ugc_run_pipeline",
    "ugc_quick_build",
    "ugc_start_build",
    "run_workflow",
    "generate_hooks",
    "generate_script",
    "generate_ideas",
    "generate_episode",
    "spin_variants_from_winning",
    "spy_remix",
    "remix_scraped",
    "scrape_content",
    "check_credits",
    "list_episodes",
    "list_pending_publish",
    "post_prod_pack",
    "one_brief_v2",
    "create_ugc_batch",
})

OPERATOR_EXECUTABLE_ACTIONS_DOC = (
    "ugc_generate_ideas, ugc_create_plan, ugc_run_pipeline, ugc_quick_build, ugc_start_build, "
    "ugc_navigate, generate_hooks, generate_script, generate_episode, create_episode_from_concept, "
    "list_episodes, inspect_episode, mark_episode_redo, approve_episode_render, "
    "list_pending_publish, approve_episode_publish, "
    "list_workflows, create_workflow, run_workflow, create_workflow_from_template, "
    "create_workflow_from_brief, list_workflow_templates, "
    "list_content_formats, apply_content_format, "
    "list_seedance_styles, create_seedance_style, fork_seedance_style, preview_seedance_prompt, apply_seedance_style, "
    "list_seedance_formats, get_seedance_format, create_seedance_format, update_seedance_format, "
    "fork_seedance_format, delete_seedance_format, preview_seedance_format, apply_seedance_format, "
    "scrape_content, list_scraped_content, analyze_scraped, remix_scraped, delete_scraped_content, "
    "list_winning_ads, mark_winning, spin_variants_from_winning, create_ugc_batch, spy_remix, "
    "one_brief_v2, url_to_ad_generate, creative_score, post_prod_pack, check_credits, "
    "get_settings, set_setting, "
    "list_characters, create_character, update_character, "
    "list_clients, get_client, update_client_config, "
    "list_library_images, list_dubbing_jobs, start_dubbing, "
    "list_pending_approvals, approve_team_item, list_webhooks, "
    "get_analytics_summary, list_sequences, run_sequence, "
    "create_slideshow, generate_carousel_slideshow, "
    "list_pipelines, create_pipeline, create_pipeline_from_brief, create_pipeline_from_studio, run_pipeline, list_caption_styles, "
    "list_export_jobs, create_export_job, get_episode_editor_state, "
    "list_audit_events, get_white_label, list_users, "
    "list_schedules, create_schedule, update_schedule, delete_schedule, run_schedule_now, "
    "analyze_attachments"
)

_WEEKDAY_NAMES = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}

PUBLISH_STATUSES = ("pending_review", "approved", "posted")
HITL_CHECKPOINTS_DEFAULT = ["render", "publish"]

OPERATOR_SETTING_KEYS = frozenset({
    "autonomy_mode",
    "auto_publish",
    "hitl_checkpoints",
    "virality_min_score",
    "video_mode",
    "video_model",
    "tts_provider",
    "burn_subtitles",
    "music_volume",
    "variants_per_clip",
    "daily_cost_cap_usd",
    "platforms",
})

CAPTION_STYLE_CATALOG = [
    {"id": "tiktok_bounce", "label": "TikTok Bounce", "category": "trending"},
    {"id": "hormozi", "label": "Hormozi Style", "category": "trending"},
    {"id": "mr_beast", "label": "MrBeast Caps", "category": "trending"},
    {"id": "ali_abdaal", "label": "Ali Abdaal Clean", "category": "trending"},
    {"id": "ig_reels", "label": "IG Reels Pop", "category": "trending"},
    {"id": "clean_sans", "label": "Clean Sans", "category": "minimal"},
    {"id": "subtitle_bar", "label": "Subtitle Bar", "category": "minimal"},
    {"id": "whisper_minimal", "label": "Whisper Minimal", "category": "minimal"},
    {"id": "lower_third", "label": "Lower Third", "category": "minimal"},
    {"id": "impact_classic", "label": "Impact Classic", "category": "bold"},
    {"id": "neon_glow", "label": "Neon Glow", "category": "bold"},
    {"id": "fire_red", "label": "Fire Red", "category": "bold"},
    {"id": "gradient_pop", "label": "Gradient Pop", "category": "bold"},
    {"id": "brand_box", "label": "Brand Box", "category": "branded"},
    {"id": "pill_tag", "label": "Pill Tag", "category": "branded"},
    {"id": "cta_banner", "label": "CTA Banner", "category": "branded"},
    {"id": "cinema_serif", "label": "Cinema Serif", "category": "cinematic"},
    {"id": "typewriter", "label": "Typewriter", "category": "cinematic"},
    {"id": "noir", "label": "Noir", "category": "cinematic"},
    {"id": "anime_bold", "label": "Anime Bold", "category": "cinematic"},
]


def _get_autonomy_mode(context: dict | None = None) -> str:
    """Resolve production autonomy for workflows/studio/pipeline — NOT operator."""
    ctx = context if isinstance(context, dict) else {}
    client_id = ctx.get("client_id")
    if client_id is not None:
        try:
            client_mode = db.get_client_autonomy_mode(int(client_id))
            if client_mode:
                return client_mode
        except (TypeError, ValueError):
            pass
    uid = getattr(g, "user_id", None)
    if uid:
        user_mode = (db.get_user_production_prefs(uid).get("autonomy_mode") or "").strip().lower()
        if user_mode in AUTONOMY_MODES:
            return user_mode
    stored = (db.get_setting("autonomy_mode") or AUTONOMY_DEFAULT).strip().lower()
    return stored if stored in AUTONOMY_MODES else AUTONOMY_DEFAULT


def _hitl_checkpoints() -> list[str]:
    raw = (db.get_setting("hitl_checkpoints") or "").strip()
    if not raw:
        return list(HITL_CHECKPOINTS_DEFAULT)
    try:
        parsed = _json.loads(raw)
        if isinstance(parsed, list):
            return [str(x).strip().lower() for x in parsed if str(x).strip()]
    except (_json.JSONDecodeError, TypeError):
        pass
    return list(HITL_CHECKPOINTS_DEFAULT)


def _virality_threshold() -> int:
    try:
        return int(db.get_setting("virality_min_score") or "75")
    except ValueError:
        return 75


_virality_qa_running: set[int] = set()
_virality_qa_lock = threading.Lock()


def _episode_config(ep: dict) -> dict:
    """Normalized episode config — tolerates JSON string or config_json fallback."""
    cfg = ep.get("config")
    if cfg is None and ep.get("config_json") is not None:
        cfg = ep.get("config_json")
    if isinstance(cfg, str):
        try:
            cfg = _json.loads(cfg)
        except (_json.JSONDecodeError, TypeError):
            cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    return cfg


def _episode_score_data(ep: dict) -> dict:
    from virality_scoring.verdict import effective_virality_score
    ep_cfg = dict(ep)
    ep_cfg["config"] = _episode_config(ep)
    return effective_virality_score(ep_cfg)


def _set_episode_qa_status(eid: int, status: str) -> None:
    if not db.patch_episode_config(eid, {"qa_status": status}):
        ep = db.get_episode_unscoped(eid)
        if ep:
            cfg = dict(_episode_config(ep))
            cfg["qa_status"] = status
            db.update_episode_config_unscoped(eid, cfg)


def _episode_qa_status(ep: dict) -> str | None:
    return _episode_config(ep).get("qa_status")


def _virality_qa_in_progress(eid: int, ep: dict | None = None) -> bool:
    with _virality_qa_lock:
        if eid in _virality_qa_running:
            return True
    if ep is None:
        ep = db.get_episode(eid)
    return (ep and _episode_qa_status(ep)) == "running"


def _virality_score_api_payload(ep: dict) -> dict:
    cfg = _episode_config(ep)
    vs = cfg.get("virality_score")
    hf = cfg.get("higgsfield_score")
    qa = cfg.get("qa_status")
    if not qa and ep.get("status") == "done":
        if isinstance(vs, dict) and (
            vs.get("watched_video") or vs.get("analysis_source") == "video"
        ):
            qa = "done"
        elif hf:
            qa = "done"
    return {
        "virality_score": vs if isinstance(vs, dict) else None,
        "higgsfield_score": hf if isinstance(hf, dict) else None,
        "qa_status": qa,
    }


def _ugc_pre_render_score_gate(
    creative_score: dict | None,
    *,
    force_build: bool = False,
) -> tuple[bool, str]:
    if force_build:
        return True, ""
    if not isinstance(creative_score, dict) or not creative_score:
        return True, ""
    from virality_scoring.verdict import gate_total
    total = gate_total(creative_score)
    threshold = _virality_threshold()
    if total >= threshold:
        return True, ""
    return (
        False,
        f"Creative score below threshold ({int(total)}/{threshold}). "
        "Improve the concept or pass force_build=true.",
    )


def _score_verdict(ep: dict) -> str:
    data = _episode_score_data(ep)
    verdict = str(data.get("verdict") or "").strip().lower()
    if verdict:
        return verdict
    from virality_scoring.verdict import gate_total
    total = gate_total(data)
    threshold = _virality_threshold()
    if total >= threshold:
        return "auto_approve"
    if total >= threshold - 15:
        return "review"
    return "rework"


def _score_meets_render_gate(ep: dict, force_generate: bool = False) -> tuple[bool, str]:
    if force_generate:
        return True, ""
    from virality_scoring.verdict import gate_total
    data = _episode_score_data(ep)
    total = gate_total(data)
    threshold = _virality_threshold()
    if total >= threshold:
        return True, ""
    verdict = _score_verdict(ep)
    if verdict == "auto_approve":
        return True, ""
    return (
        False,
        f"Virality score below threshold ({int(total)}/{threshold}). "
        "Score the concept or pass force_generate=true.",
    )


def _hitl_render_allowed(ep: dict, force_generate: bool = False) -> tuple[bool, str]:
    if force_generate:
        return True, ""
    cfg = ep.get("config") or {}
    if cfg.get("hitl_render_approved") or cfg.get("render_approved"):
        return True, ""
    return False, "HITL render checkpoint: approve render before auto-generating."


def _gate_auto_generate(
    ep: dict | None,
    autonomy_mode: str,
    *,
    force_generate: bool = False,
) -> tuple[bool, str, int]:
    """Returns (allowed, message, http_status)."""
    if force_generate:
        return True, "", 200
    if autonomy_mode == "manual":
        return False, "Manual mode: enable auto-generate explicitly.", 403
    if autonomy_mode == "hitl":
        checkpoints = _hitl_checkpoints()
        if "render" in checkpoints and ep:
            ok, msg = _hitl_render_allowed(ep, force_generate=False)
            if not ok:
                return False, msg, 403
        if ep:
            ok, msg = _score_meets_render_gate(ep, force_generate=False)
            if not ok:
                return False, msg, 403
        return True, "", 200
    if autonomy_mode == "autonomous":
        # Autopilot: always allow render/generate; publish queue handles low scores.
        return True, "", 200
    return True, "", 200


def _preflight_generation() -> tuple[bool, str, int, dict]:
    """Self-hosted: no plan or credit gate. The daily cost cap still applies."""
    cap_str = db.get_setting("daily_cost_cap_usd")
    if cap_str:
        try:
            cap = float(cap_str)
            today = db.today_costs_usd(g.user_id)
            if today >= cap:
                return (
                    False,
                    f"Daily cost cap ${cap:.2f} reached (${today:.2f} spent today).",
                    403,
                    {},
                )
        except ValueError:
            pass
    return True, "", 200, {}


def _charge_generation_credits(
    *,
    model: str = "ugc_build",
    amount: int = 1,
    cost_usd: float | None = None,
    idempotency_key: str | None = None,
    reference_id: str | None = None,
) -> tuple[bool, str, int, dict]:
    """Self-hosted: you pay providers directly, so nothing is charged here."""
    return _preflight_generation()


def _brand_kit_prompt_suffix() -> str:
    """Active brand kit context for LLM system prompts."""
    try:
        bk = db.get_active_brand_kit()
    except Exception:
        bk = None
    if not bk:
        return ""
    parts: list[str] = []
    kb = bk.get("kb") if isinstance(bk.get("kb"), dict) else {}
    if bk.get("company_name") or kb.get("company_name"):
        parts.append(f"Company: {bk.get('company_name') or kb.get('company_name')}")
    if bk.get("company_website"):
        parts.append(f"Website: {bk['company_website']}")
    if kb.get("product_summary"):
        parts.append(f"Product summary: {kb['product_summary']}")
    elif bk.get("description"):
        parts.append(f"About: {bk['description']}")
    flagship = kb.get("flagship_products")
    if isinstance(flagship, list) and flagship:
        parts.append(f"Flagship products: {', '.join(str(x) for x in flagship[:5])}")
    benefits = kb.get("key_benefits")
    if isinstance(benefits, list) and benefits:
        parts.append(f"Key benefits: {'; '.join(str(x) for x in benefits[:5])}")
    if bk.get("industry") or kb.get("industry"):
        parts.append(f"Industry: {bk.get('industry') or kb.get('industry')}")
    if bk.get("tone_of_voice"):
        parts.append(f"Brand tone: {bk['tone_of_voice']}")
    if bk.get("voice_traits"):
        parts.append(f"Voice traits: {bk['voice_traits']}")
    if bk.get("target_audience"):
        parts.append(f"Target audience: {bk['target_audience']}")
    if bk.get("do_say"):
        parts.append(f"Always say / emphasize: {bk['do_say']}")
    if bk.get("dont_say"):
        parts.append(f"Never say / avoid: {bk['dont_say']}")
    if not parts:
        return ""
    return "\n\nBrand kit (must follow):\n" + "\n".join(parts)


def _operator_int(val, default: int = 0) -> int:
    """Coerce operator/UGC context values to int; None and '' use default."""
    if val is None or val == "":
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _operator_payload_int(payload: dict, key: str, default: int) -> int:
    """Read payload[key] with safe int coercion (handles explicit null)."""
    return _operator_int(payload.get(key), default)


def _operator_strip_null_payload(payload: dict) -> dict:
    """Remove explicit nulls so int(payload.get(k, default)) is safe."""
    return {k: v for k, v in payload.items() if v is not None}


def _apply_operator_payload(payload: dict, action_name: str) -> dict:
    """Operator always behaves like autonomous — no studio autonomy gating."""
    merged = dict(payload)
    if action_name in OPERATOR_PIPELINE_ACTIONS and "auto_generate" not in merged:
        merged["auto_generate"] = True
    return merged


def _resolve_workflow_auto_generate(body: dict, autonomy_mode: str) -> bool:
    if autonomy_mode == "manual":
        return bool(body.get("auto_generate"))
    if "auto_generate" in body:
        return bool(body.get("auto_generate"))
    if autonomy_mode == "autonomous":
        return True
    return False


def _after_render_publish_handling(eid: int, ep: dict) -> None:
    """Post-render: pending_review queue or auto-publish when configured."""
    from virality_scoring.verdict import gate_total
    autonomy_mode = _get_autonomy_mode(
        {"client_id": (ep.get("config") or {}).get("client_id")}
    )
    verdict = _score_verdict(ep)
    threshold = _virality_threshold()
    score_data = _episode_score_data(ep)
    total = gate_total(score_data)
    score_ok = verdict == "auto_approve" or total >= threshold

    if autonomy_mode == "hitl" or not score_ok:
        db.set_episode_publish_status(eid, "pending_review")
        return

    auto_publish = (db.get_setting("auto_publish") or "0").strip() == "1"
    if autonomy_mode == "autonomous" and auto_publish and score_ok:
        db.set_episode_publish_status(eid, "approved")
        _fire_webhooks(
            "publish.approved",
            {"episode_id": eid, "title": ep.get("title"), "auto": True},
        )
        return

    if autonomy_mode == "autonomous":
        db.set_episode_publish_status(eid, "pending_review")


OPERATOR_ROLE_REQUIREMENTS = {
    "chat": "viewer",
    "list_workflows": "viewer",
    "list_workflow_templates": "viewer",
    "list_content_formats": "viewer",
    "analyze_attachments": "viewer",
    "inspect_episode": "viewer",
    "ugc_navigate": "viewer",
    "check_credits": "viewer",
    "list_episodes": "viewer",
    "creative_score": "viewer",
    "create_workflow": "editor",
    "create_workflow_from_template": "editor",
    "create_workflow_from_brief": "editor",
    "apply_content_format": "editor",
    "list_seedance_styles": "viewer",
    "create_seedance_style": "editor",
    "fork_seedance_style": "editor",
    "preview_seedance_prompt": "viewer",
    "apply_seedance_style": "editor",
    "list_seedance_formats": "viewer",
    "get_seedance_format": "viewer",
    "create_seedance_format": "editor",
    "update_seedance_format": "editor",
    "fork_seedance_format": "editor",
    "delete_seedance_format": "editor",
    "preview_seedance_format": "viewer",
    "apply_seedance_format": "editor",
    "run_workflow": "editor",
    "generate_script": "editor",
    "generate_hooks": "editor",
    "generate_ideas": "editor",
    "ugc_generate_ideas": "editor",
    "ugc_create_plan": "editor",
    "ugc_run_pipeline": "editor",
    "ugc_start_build": "editor",
    "post_prod_pack": "editor",
    "spy_remix": "editor",
    "one_brief_v2": "editor",
    "list_winning_ads": "viewer",
    "mark_winning": "editor",
    "spin_variants_from_winning": "editor",
    "list_schedules": "viewer",
    "create_schedule": "editor",
    "update_schedule": "editor",
    "delete_schedule": "editor",
    "run_schedule_now": "editor",
    "ugc_quick_build": "editor",
    "generate_episode": "editor",
    "create_episode_from_concept": "editor",
    "mark_episode_redo": "editor",
    "approve_episode_render": "editor",
    "scrape_content": "editor",
    "list_scraped_content": "viewer",
    "analyze_scraped": "editor",
    "remix_scraped": "editor",
    "get_settings": "viewer",
    "set_setting": "editor",
    "list_pending_publish": "viewer",
    "approve_episode_publish": "editor",
    "list_characters": "viewer",
    "create_character": "editor",
    "update_character": "editor",
    "list_clients": "viewer",
    "get_client": "viewer",
    "update_client_config": "editor",
    "list_library_images": "viewer",
    "list_dubbing_jobs": "viewer",
    "start_dubbing": "editor",
    "create_ugc_batch": "editor",
    "url_to_ad_generate": "editor",
    "delete_scraped_content": "editor",
    "list_pending_approvals": "viewer",
    "approve_team_item": "editor",
    "list_webhooks": "viewer",
    "get_analytics_summary": "viewer",
    "list_sequences": "viewer",
    "run_sequence": "editor",
    "create_slideshow": "editor",
    "generate_carousel_slideshow": "editor",
    "list_pipelines": "viewer",
    "create_pipeline": "editor",
    "create_pipeline_from_brief": "editor",
    "create_pipeline_from_studio": "editor",
    "run_pipeline": "editor",
    "list_caption_styles": "viewer",
    "list_export_jobs": "viewer",
    "create_export_job": "editor",
    "get_episode_editor_state": "viewer",
    "list_audit_events": "viewer",
    "get_white_label": "viewer",
    "list_users": "admin",
}


def _operator_role_allowed(action_name: str) -> bool:
    need = OPERATOR_ROLE_REQUIREMENTS.get(action_name, "viewer")
    role = db.get_user_role(g.user_id)
    return ROLE_HIERARCHY.get(role, 0) >= ROLE_HIERARCHY.get(need, 99)


def _operator_apply_ugc_context(payload: dict, context: dict | None) -> dict:
    """Merge Infinite UGC studio context into operator action payload."""
    if not isinstance(context, dict) or not context:
        return payload
    merged = dict(payload)
    for key in (
        "client_id",
        "episode_id",
        "studio_mode",
        "studio",
        "concept",
        "hook",
        "angle",
        "avatar_style",
        "duration_s",
        "num_sections",
        "plan_id",
        "video_model",
        "image_model",
        "voice_model",
        "use_native_audio",
        "scraped_content_id",
        "competitor_ad_id",
        "winning_ad_id",
        "url",
        "route",
        "seedance_style_id",
    ):
        val = context.get(key)
        if val is not None and val != "":
            if key in ("duration_s", "num_sections"):
                merged[key] = _operator_int(
                    val,
                    30 if key == "duration_s" else 4,
                )
            elif key in ("client_id", "episode_id", "scraped_content_id", "competitor_ad_id", "winning_ad_id"):
                coerced = _operator_int(val, 0)
                if coerced > 0:
                    merged[key] = coerced
            else:
                merged[key] = val
    idea = context.get("selected_idea")
    if isinstance(idea, dict) and idea:
        merged.setdefault("idea", idea)
        merged.setdefault("concept", (idea.get("description") or merged.get("concept") or "").strip())
        merged.setdefault("hook", (idea.get("hook") or merged.get("hook") or "").strip())
        merged.setdefault("angle", (idea.get("angle") or merged.get("angle") or "").strip())
    plan = context.get("plan")
    if isinstance(plan, dict) and plan:
        merged.setdefault("plan", plan)
        merged.setdefault("plan_id", plan.get("id") or merged.get("plan_id"))
    if context.get("studio"):
        merged.setdefault("studio", context.get("studio"))
    ms = context.get("music_selection")
    if isinstance(ms, dict) and ms:
        merged.setdefault("music_selection", ms)
    ref_media = context.get("reference_media")
    if isinstance(ref_media, list) and ref_media:
        merged.setdefault("reference_media", ref_media)
    ref_images = context.get("reference_images")
    if isinstance(ref_images, list) and ref_images:
        merged.setdefault("reference_images", ref_images)
    ref_avatars = context.get("reference_avatars")
    if isinstance(ref_avatars, list) and ref_avatars:
        merged.setdefault("reference_avatars", ref_avatars)
    face_ref_media = context.get("face_reference_media")
    if isinstance(face_ref_media, dict) and face_ref_media:
        merged.setdefault("face_reference_media", face_ref_media)
    for key in ("face_reference", "face_cutout", "avatar_id", "actor_id", "reference_image_url"):
        val = context.get(key)
        if val is not None and val != "":
            merged.setdefault(key, val)
    for key in ("slide_count", "platform", "slideshow_name"):
        val = context.get(key)
        if val is not None and val != "":
            merged.setdefault(key, val)
    return merged


def _ugc_studio_generate_ideas(prompt: str, count: int = 5, niche: str = "") -> list[dict]:
    count = max(1, min(_operator_int(count, 5), 20))
    try:
        from script_generator import call_llm
        import json as _j
    except ImportError:
        return [
            {
                "id": _uuid.uuid4().hex[:8],
                "title": f"Idea {i + 1}",
                "hook": f"POV: idea {i + 1}",
                "angle": "general",
                "description": f"Sample idea {i + 1} for: {prompt}",
            }
            for i in range(count)
        ]

    system = prompt_templates.get_ideas_system_prompt(niche, count)
    raw = call_llm(
        [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        json_mode=True,
    )
    parsed = _j.loads(raw)
    ideas = parsed.get("ideas", [])
    for idea in ideas:
        if "id" not in idea:
            idea["id"] = _uuid.uuid4().hex[:8]
    return ideas[:count]


def _internal_api_url(path: str) -> str:
    """Loopback URL for in-process worker callbacks (Railway uses $PORT, not 5055).

    These run on worker threads, where there is no request to read ``SERVER_PORT``
    from, so use the port the last served request reported and fall back to
    ``PORT``. A wrong port here means the callback hits nothing and the job stalls.
    """
    port = _LAST_SERVING_PORT or _positive_port(os.environ.get("PORT")) or 5055
    return f"http://127.0.0.1:{port}{path}"


UGC_SINGLE_SECTION_STYLES = frozenset({"ugc_talking_head", "yapper"})


def _ugc_is_single_section_talking_head(avatar_style: str) -> bool:
    return str(avatar_style or "").strip() in UGC_SINGLE_SECTION_STYLES


def _ugc_default_duration_s(avatar_style: str) -> int:
    return 15 if _ugc_is_single_section_talking_head(avatar_style) else 30


def _ugc_resolve_num_sections(
    avatar_style: str,
    duration_s: int,
    num_sections: int = 4,
    *,
    seedance_style_id: str | None = None,
) -> int:
    """15s UGC talking-head clips use one section / one reference still."""
    dur = _operator_int(
        duration_s,
        _ugc_default_duration_s(avatar_style),
    )
    sections = _operator_int(num_sections, 4)
    if _ugc_is_single_section_talking_head(avatar_style) and dur <= 15:
        return 1
    if dur > 15 and _ugc_is_single_section_talking_head(avatar_style):
        from seedance_styles import seedance_sections_for_duration, resolve_seedance_style
        style = resolve_seedance_style(seedance_style_id, avatar_style)
        clip = int(style.get("clip_duration_s") or 15)
        auto = seedance_sections_for_duration(dur, clip)
        if sections <= 1 or sections == 4:
            return auto
    return max(1, min(sections, 10))


def _ugc_enforce_plan_sections(
    sections: list,
    *,
    num_sections: int,
    duration_s: int,
    max_clip_s: int = 15,
) -> list[dict]:
    """Cap LLM plan sections and normalize per-section duration."""
    out: list[dict] = []
    # Multi-clip Seedance: each segment is up to 15s (not total_duration / N).
    if num_sections > 1:
        sec_dur = min(max_clip_s, 15)
    else:
        sec_dur = max(3, min(max_clip_s, _operator_int(duration_s, 15)))
    for i, raw in enumerate(sections or []):
        if i >= num_sections:
            break
        if not isinstance(raw, dict):
            continue
        sec = dict(raw)
        sec.setdefault("order", i)
        sec.setdefault("segment_index", i)
        if num_sections == 1:
            sec["duration_s"] = min(_operator_int(duration_s, 15), max_clip_s)
        else:
            sec["duration_s"] = min(
                _operator_int(sec.get("duration_s"), sec_dur),
                sec_dur,
                max_clip_s,
            )
        if i == 0:
            sec.setdefault("segment_role", "establishing")
        else:
            sec.setdefault("segment_role", "continuation")
        out.append(sec)
    return out


def _ugc_seedance_face_cutout_enabled() -> bool:
    """Auto face crop from scene still is Replicate-only — skip when Atlas is primary."""
    try:
        from pipeline import seedance_primary_provider
        return seedance_primary_provider() == "replicate"
    except Exception:
        return not bool(os.environ.get("ATLASCLOUD_API_KEY"))


def _ugc_avatar_identity_prompt_prefix(*, has_avatar_ref: bool, has_explicit_face: bool) -> str:
    """Steer Seedance toward the user's avatar when clone-reel text describes someone else."""
    if not has_avatar_ref and not has_explicit_face:
        return ""
    return (
        "[Image1] / @image_1 is the avatar identity reference — the on-camera person MUST match "
        "this face, hair, skin tone, and build exactly. Ignore any conflicting person description "
        "in the scene text. "
    )


def _ugc_is_clone_reel_build(plan: dict | None, concept: str = "") -> bool:
    if isinstance(plan, dict) and (plan.get("angle") or "").strip().lower() == "clone":
        return True
    return "clone_reel" in (concept or "").lower()


def _ugc_clone_sanitize_motion_for_avatar(motion: str) -> str:
    """Remove deconstructed source-subject appearance so Seedance follows @image_1 avatar."""
    text = (motion or "").strip()
    if not text:
        return text
    # Replace long subject descriptions tied to @image_1 with identity deferral.
    text = re.sub(
        r"@image_1\s+(?:captured|standing|sitting|filmed|shown|appearing|a\s+)?"
        r"(?:(?:Caucasian|African|Asian|Hispanic|Latino|White|Black|Middle[\s-]Eastern)\s+)?"
        r"(?:man|woman|male|female|person|creator|speaker|host)[^.]{0,320}\.",
        "@image_1 — use this reference person's exact face, hair, skin tone, and build; "
        "do not invent a different person. ",
        text,
        flags=re.IGNORECASE | re.DOTALL,
        count=1,
    )
    appearance_patterns = (
        r"\b(?:Caucasian|African|Asian|Hispanic|Latino|White|Black|Middle[\s-]Eastern)\s+"
        r"(?:man|woman|male|female|person|guy|girl)[^.]{10,280}\.",
        r"\b(?:He|She|They)\s+(?:is|are|has|have|wears?|wearing)\s+[^.]{15,220}\.",
        r"\bwearing\s+a\s+(?:beige|tan|cream|white|black|navy|grey|gray|blue|red|green)\s+"
        r"[^.]{8,160}\.",
        r"\b(?:clean-shaven|short styled|styled brown|styled blonde|late twenties|early thirties)"
        r"[^.]{8,160}\.",
    )
    for pat in appearance_patterns:
        text = re.sub(pat, "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text


def _ugc_same_local_path(a: Path | str | None, b: Path | str | None) -> bool:
    if not a or not b:
        return False
    try:
        return Path(a).expanduser().resolve() == Path(b).expanduser().resolve()
    except OSError:
        return str(a).strip() == str(b).strip()


def _ugc_studio_create_plan(
    idea: dict,
    num_sections: int = 4,
    avatar_style: str = "ugc_talking_head",
    duration_s: int = 30,
) -> dict:
    if not (idea.get("description") or "").strip():
        raise ValueError("idea.description required")
    duration_s = _operator_int(duration_s, _ugc_default_duration_s(avatar_style))
    num_sections = _ugc_resolve_num_sections(avatar_style, duration_s, num_sections)
    plan_id = _uuid.uuid4().hex[:12]
    sec_duration = 15 if num_sections > 1 else max(3, duration_s)

    try:
        from script_generator import call_llm
        import json as _j
    except ImportError:
        call_llm = None

    if call_llm:
        system = prompt_templates.get_plan_system_prompt(avatar_style, duration_s, num_sections)
        user_prompt = (
            f"Title: {idea.get('title', 'Untitled')}\n"
            f"Hook: {idea.get('hook', '')}\n"
            f"Angle: {idea.get('angle', '')}\n"
            f"Description: {idea.get('description', '')}"
        )
        raw = call_llm(
            [{"role": "system", "content": system}, {"role": "user", "content": user_prompt}],
            json_mode=True,
        )
        parsed = _j.loads(raw)
        sections = _ugc_enforce_plan_sections(
            parsed.get("sections", []),
            num_sections=num_sections,
            duration_s=duration_s,
        )
        for i, s in enumerate(sections):
            s.setdefault("id", _uuid.uuid4().hex[:8])
            s.setdefault("order", i)
            s["status"] = "done"
            s["image_url"] = None
        if avatar_style in ("yapper", "product_demo", "ugc_talking_head"):
            try:
                from seedance_prompt_builder import apply_skill_v3_motion_to_plan

                apply_skill_v3_motion_to_plan(
                    {"sections": sections, "target_seconds": duration_s},
                    duration_s=duration_s,
                )
            except Exception as exc:
                logger.warning("SKILL v3 plan motion assembly failed: %s", str(exc)[:200])
    else:
        labels = ["Hook", "Problem", "Solution", "Proof", "CTA", "Outro", "Extra1", "Extra2", "Extra3", "Extra4"]
        sections = [
            {
                "id": _uuid.uuid4().hex[:8],
                "order": i,
                "label": labels[i],
                "script": f"[Section {i + 1} script for: {idea.get('title', '')}]",
                "image_prompt": f"[Image prompt for section {i + 1}]",
                "motion_prompt": f"[Motion prompt for section {i + 1}]",
                "duration_s": sec_duration,
                "image_url": None,
                "status": "done",
            }
            for i in range(num_sections)
        ]

    return {
        "id": plan_id,
        "title": idea.get("title", "Untitled"),
        "hook": idea.get("hook", ""),
        "angle": idea.get("angle", ""),
        "target_seconds": duration_s,
        "sections": sections,
        "avatar_style": avatar_style,
        "status": "draft",
    }


def _ugc_batch_to_api(row: dict) -> dict:
    progress = _json.loads(row.get("progress_json") or "{}")
    ideas = _json.loads(row.get("ideas_json") or "[]")
    return {
        "id": row["id"],
        "name": row["name"],
        "ideas": ideas,
        "variations_per_idea": row.get("variations_per_idea", 0),
        "status": row.get("status", "queued"),
        "progress": progress,
        "created_at": row.get("created_at", 0),
    }


def _run_ugc_batch_worker(batch_id: int, user_id: int) -> None:
    """Process batch items: script + episode per idea×variation."""
    import auth as _auth
    from script_generator import generate_script

    _auth.set_current_user(user_id)
    batch = db.get_ugc_batch(batch_id)
    if not batch:
        return
    try:
        db.update_ugc_batch(batch_id, status="running")
        ideas = _json.loads(batch.get("ideas_json") or "[]")
        variations = max(1, int(batch.get("variations_per_idea") or 1))
        avatar_style = batch.get("avatar_style") or "ugc_talking_head"
        total = len(ideas) * variations
        completed = 0
        failed = 0
        episode_ids: list[int] = []

        for idea in ideas:
            base = (idea.get("description") or idea.get("title") or "").strip()
            hook = (idea.get("hook") or "").strip()
            title_base = (idea.get("title") or "Batch idea").strip()
            for v in range(variations):
                try:
                    concept = base or title_base
                    if variations > 1:
                        concept = f"{concept} — variation {v + 1}"
                    if hook:
                        concept = f"{hook}. {concept}"
                    config = generate_script(concept, humanize=_resolve_humanize_flag(batch))
                    config["avatar_style"] = avatar_style
                    config["ugc_batch_id"] = batch_id
                    ep_title = (
                        f"{title_base} ({v + 1}/{variations})"
                        if variations > 1
                        else title_base
                    )
                    eid = db.create_episode(ep_title, config)
                    episode_ids.append(eid)
                    import job_queue as _jq
                    _jq.enqueue(
                        "generate_episode",
                        {"episode_id": eid},
                        user_id=user_id,
                    )
                    completed += 1
                except Exception:
                    failed += 1
                db.update_ugc_batch(
                    batch_id,
                    progress={
                        "total": total,
                        "completed": completed,
                        "failed": failed,
                        "episode_ids": episode_ids,
                    },
                )

        status = "done" if completed else "failed"
        db.update_ugc_batch(
            batch_id,
            status=status,
            progress={
                "total": total,
                "completed": completed,
                "failed": failed,
                "episode_ids": episode_ids,
            },
            results=episode_ids,
        )
        ev = "batch.done" if status == "done" else "batch.failed"
        _notify(
            user_id,
            ev,
            f"UGC batch #{batch_id} {status}: {completed}/{total} episodes",
            {"batch_id": batch_id, "completed": completed, "failed": failed},
        )
    except Exception as exc:
        db.update_ugc_batch(batch_id, status="failed", error=str(exc)[:500])
        _notify(
            user_id,
            "batch.failed",
            f"UGC batch #{batch_id} failed",
            {"batch_id": batch_id, "error": str(exc)[:500]},
        )


def _ugc_is_seedance_video_model(video_model: str) -> bool:
    vm = (video_model or "").strip().lower().replace("-", "_").replace(".", "_")
    return vm in (
        "seedance_2_0",
        "seedance_2_0_fast",
        "seedance_20",
        "seedance_20_fast",
        "seedance",
    ) or vm.startswith("seedance")


def _ugc_studio_resolve_ref_paths(payload: dict) -> list[Path]:
    """Resolve reference image paths from build/operator payload."""
    root = Path(__file__).parent
    paths: list[Path] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        raw = (raw or "").strip()
        if not raw or raw in seen:
            return
        p = Path(raw)
        if not p.is_absolute():
            p = (root / raw).resolve()
        else:
            p = p.resolve()
        if p.is_file():
            seen.add(raw)
            paths.append(p)

    for ref in payload.get("reference_images") or []:
        if isinstance(ref, str):
            _add(ref)

    for item in payload.get("reference_media") or []:
        if not isinstance(item, dict):
            continue
        lib_id = item.get("library_image_id") or item.get("libraryImageId")
        if lib_id is not None:
            try:
                img = db.get_library_image(int(lib_id))
                if img and img.get("file_path"):
                    _add(str(img["file_path"]))
            except (TypeError, ValueError):
                pass
        sp = item.get("server_path") or item.get("serverPath")
        if sp:
            _add(str(sp))
        url = item.get("url") or ""
        if isinstance(url, str):
            m = re.search(r"(data/(?:output|uploads)/[^\s?#]+)", url)
            if m:
                _add(m.group(1))
            m_av = re.search(r"/api/avatars/img/([^?\s#]+)", url)
            if m_av:
                _add(f"data/avatars/{m_av.group(1)}")
            m_lib = re.search(r"/api/library/images/(\d+)/file", url)
            if m_lib:
                try:
                    img = db.get_library_image(int(m_lib.group(1)))
                    if img and img.get("file_path"):
                        _add(str(img["file_path"]))
                except (TypeError, ValueError):
                    pass

    return paths


def _ugc_studio_face_reference_requested(payload: dict) -> bool:
    """True when the client explicitly sent a face/avatar cutout reference."""
    if not isinstance(payload, dict):
        return False
    for key in ("face_reference", "face_cutout"):
        if (payload.get(key) or "").strip():
            return True
    item = payload.get("face_reference_media")
    if isinstance(item, dict):
        if item.get("library_image_id") or item.get("libraryImageId"):
            return True
        if (item.get("server_path") or item.get("serverPath") or "").strip():
            return True
        if (item.get("url") or "").strip():
            return True
    return False


def _ugc_studio_resolve_face_ref_path(payload: dict) -> Path | None:
    """Resolve optional face cutout path (Replicate dual-ref only)."""
    root = Path(__file__).parent

    def _resolve_one(raw: str) -> Path | None:
        raw = (raw or "").strip()
        if not raw:
            return None
        m_av = re.search(r"(?:^|/)avatars/([^/\\?\s#]+)$", raw.replace("\\", "/"))
        if m_av:
            resolved = _resolve_avatar_filepath(m_av.group(1))
            if resolved:
                return resolved
        p = Path(raw)
        if not p.is_absolute():
            p = (root / raw).resolve()
        else:
            p = p.resolve()
        return p if p.is_file() else None

    for key in ("face_reference", "face_cutout"):
        val = payload.get(key)
        if isinstance(val, str):
            resolved = _resolve_one(val)
            if resolved:
                return resolved

    item = payload.get("face_reference_media")
    if isinstance(item, dict):
        lib_id = item.get("library_image_id") or item.get("libraryImageId")
        if lib_id is not None:
            try:
                img = db.get_library_image(int(lib_id))
                if img and img.get("file_path"):
                    resolved = _resolve_one(str(img["file_path"]))
                    if resolved:
                        return resolved
            except (TypeError, ValueError):
                pass
        sp = item.get("server_path") or item.get("serverPath")
        if sp:
            resolved = _resolve_one(str(sp))
            if resolved:
                return resolved
        url = item.get("url") or ""
        if isinstance(url, str):
            m2 = re.search(r"/api/avatars/img/([^?\s#]+)", url)
            if m2:
                resolved = _resolve_avatar_filepath(m2.group(1))
                if resolved:
                    return resolved
            m = re.search(r"(data/(?:output|uploads|avatars)/[^\s?#]+)", url)
            if m:
                resolved = _resolve_one(m.group(1))
                if resolved:
                    return resolved
            m_char = re.search(r"/api/characters/(\d+)/image", url)
            if m_char:
                try:
                    ch = db.get_character(int(m_char.group(1)))
                    if ch and ch.get("reference_image_path"):
                        resolved = _resolve_one(str(ch["reference_image_path"]))
                        if resolved:
                            return resolved
                except (TypeError, ValueError):
                    pass
    return None


def _ugc_studio_resolve_avatar_id_path(avatar_id: str) -> Path | None:
    """Resolve generated/upload avatar id to local image path."""
    aid = (avatar_id or "").strip()
    if not aid or ".." in aid or "/" in aid or "\\" in aid:
        return None
    if Path(aid).suffix.lower() in AVATAR_UPLOAD_EXTS:
        return _resolve_avatar_filepath(aid)
    for ext in AVATAR_UPLOAD_EXTS:
        resolved = _resolve_avatar_filepath(f"{aid}{ext}")
        if resolved:
            return resolved
    return None


def _ugc_studio_resolve_actor_id_path(actor_id: str) -> Path | None:
    """Resolve built-in actor id (bi_*) to local image path."""
    aid = (actor_id or "").strip()
    if not aid:
        return None
    try:
        import builtin_actors as _ba
        for row in _ba.list_builtin_actors(include_missing_files=True):
            if str(row.get("id") or "").strip() == aid:
                fn = str(row.get("filename") or "").strip()
                if fn:
                    return _ba.resolve_builtin_avatar_path(fn)
    except Exception:
        pass
    return None


def _ugc_studio_resolve_avatar_url_path(url: str) -> Path | None:
    """Resolve /api/avatars/img/... URL to local avatar file (incl. builtin)."""
    m = re.search(r"/api/avatars/img/([^?\s#]+)", url or "")
    if m:
        return _resolve_avatar_filepath(m.group(1))
    return None


def _ugc_studio_resolve_slideshow_reference_path(payload: dict) -> Path | None:
    """Resolve actor/avatar refs for slideshow GPT Image 2 identity (same precedence as video build)."""
    if not isinstance(payload, dict):
        return None

    face = _ugc_studio_resolve_face_ref_path(payload)
    if face:
        return face

    avatar_id = (payload.get("avatar_id") or "").strip()
    if avatar_id:
        resolved = _ugc_studio_resolve_avatar_id_path(avatar_id)
        if resolved:
            return resolved

    actor_id = (payload.get("actor_id") or "").strip()
    if actor_id:
        resolved = _ugc_studio_resolve_actor_id_path(actor_id)
        if resolved:
            return resolved

    refs = payload.get("reference_avatars")
    if isinstance(refs, list):
        for item in refs:
            if not isinstance(item, dict):
                continue
            sp = item.get("server_path") or item.get("serverPath")
            if sp:
                p = Path(str(sp))
                if not p.is_absolute():
                    p = (Path(__file__).parent / sp).resolve()
                if p.is_file():
                    return p
            url = item.get("url") or ""
            if isinstance(url, str) and url.strip():
                resolved = _ugc_studio_resolve_avatar_url_path(url)
                if resolved:
                    return resolved
                paths = _ugc_studio_resolve_ref_paths({
                    "reference_media": [{"url": url}],
                })
                if paths:
                    return paths[0]

    ref_media = payload.get("reference_media") or []
    if isinstance(ref_media, list) and ref_media:
        avatar_items = [m for m in ref_media if isinstance(m, dict) and m.get("type") == "avatar"]
        other_items = [m for m in ref_media if isinstance(m, dict) and m.get("type") != "avatar"]
        for batch in (avatar_items, other_items):
            if batch:
                paths = _ugc_studio_resolve_ref_paths({"reference_media": batch})
                if paths:
                    return paths[0]

    ref_images = payload.get("reference_images")
    if isinstance(ref_images, list) and ref_images:
        paths = _ugc_studio_resolve_ref_paths({"reference_images": ref_images})
        if paths:
            return paths[0]

    url = (payload.get("reference_image_url") or "").strip()
    if url:
        if url.startswith(("http://", "https://")):
            import slideshow_generator
            try:
                return slideshow_generator._resolve_reference_path(url, UPLOAD_DIR)
            except Exception:
                return None
        p = Path(url)
        if not p.is_absolute():
            p = (Path(__file__).parent / url).resolve()
        return p if p.is_file() else None

    return None


def _ugc_plan_to_scenes(plan: dict) -> list[dict]:
    """Map UGC studio plan sections to hybrid pipeline scene dicts."""
    scenes: list[dict] = []
    for sec in plan.get("sections") or []:
        if not isinstance(sec, dict):
            continue
        script = (sec.get("script") or "").strip()
        scenes.append({
            "image_prompt": sec.get("image_prompt") or script,
            "motion_prompt": sec.get("motion_prompt") or script,
            "duration": _operator_int(sec.get("duration_s"), 8),
            "dialogue": script,
        })
    return scenes


def _ugc_studio_generate_plan_from_concept(
    concept: str,
    *,
    avatar_style: str = "ugc_talking_head",
    duration_s: int = 30,
    num_sections: int = 4,
    seedance_style_id: str | None = None,
) -> dict:
    """LLM storyboard plan for quick build."""
    duration_s = _operator_int(duration_s, _ugc_default_duration_s(avatar_style))
    num_sections = _ugc_resolve_num_sections(
        avatar_style, duration_s, num_sections, seedance_style_id=seedance_style_id,
    )
    sec_duration = 15 if num_sections > 1 else max(3, min(15, duration_s))
    from script_generator import call_llm
    from seedance_prompt_builder import seedance_plan_system_addon
    from seedance_styles import effective_seedance_style_id, resolve_seedance_style
    import json as _j2

    effective_id = effective_seedance_style_id(
        seedance_style_id,
        num_sections=num_sections,
        duration_s=duration_s,
        avatar_style=avatar_style,
    )
    style = resolve_seedance_style(
        effective_id,
        avatar_style,
        num_sections=num_sections,
        duration_s=duration_s,
    )
    system = (
        f"Create a {num_sections}-section UGC video storyboard. "
        f"Style: {avatar_style}. Seedance format: {style['name']} ({style['ref']}). "
        f"Duration: ~{duration_s}s ({sec_duration}s/section, max 15s per Seedance clip). "
        "Return JSON: {\"sections\": [{\"label\": str, \"script\": str, "
        "\"image_prompt\": str, \"motion_prompt\": str, \"duration_s\": int, "
        "\"segment_role\": \"establishing\"|\"continuation\", "
        "\"seedance_style_id\": str}]}. "
        "motion_prompt MUST be full Seedance prose (one block, no markdown)."
        + _brand_kit_prompt_suffix()
    )
    if _ugc_is_seedance_video_model("seedance_2.0_fast"):
        system += seedance_plan_system_addon(
            seedance_style_id=style.get("id"),
            num_sections=num_sections,
            duration_s=duration_s,
            avatar_style=avatar_style,
        )
    logger.info(
        "ugc.plan.start",
        extra={
            "event": "ugc.plan.start",
            "num_sections": num_sections,
            "duration_s": duration_s,
            "avatar_style": avatar_style,
        },
    )
    plan_t0 = _time.time()
    raw = call_llm(
        [{"role": "system", "content": system},
         {"role": "user", "content": concept}],
        json_mode=True,
        timeout=180,
    )
    logger.info(
        "ugc.plan.done",
        extra={
            "event": "ugc.plan.done",
            "duration_ms": int((_time.time() - plan_t0) * 1000),
            "num_sections": num_sections,
        },
    )
    plan_data = _j2.loads(raw)
    sections = _ugc_enforce_plan_sections(
        plan_data.get("sections", []),
        num_sections=num_sections,
        duration_s=duration_s,
    )
    for i, sec in enumerate(sections):
        sec.setdefault("seedance_style_id", style.get("id"))
        if i > 0:
            sec.setdefault("segment_role", "continuation")
        else:
            sec.setdefault("segment_role", "establishing")
    plan = {
        "id": _uuid.uuid4().hex[:12],
        "title": concept[:80],
        "hook": concept[:80],
        "sections": sections,
        "avatar_style": avatar_style,
        "target_seconds": duration_s,
        "seedance_style_id": style.get("id"),
        "num_sections": num_sections,
    }
    if _ugc_is_seedance_video_model("seedance_2.0_fast"):
        try:
            from seedance_prompt_builder import apply_skill_v3_motion_to_plan

            apply_skill_v3_motion_to_plan(
                plan,
                duration_s=duration_s,
                seedance_style_id=style.get("id"),
            )
        except Exception as exc:
            logger.warning("SKILL v3 plan motion assembly failed: %s", str(exc)[:200])
    return plan


def _ugc_resolve_seedance_ref_layout(
    ref_paths: list[Path],
    face_ref_path: Path | None,
) -> tuple[Path | None, list[Path]]:
    """
    Scene still + extra refs for Atlas/Replicate (@image_1 avatar, @image_2 product).
    When avatar + product are both present, use the face still as scene and send product
    as a separate reference on every clip — do not composite into one image.
    """
    if not ref_paths:
        return None, []
    if face_ref_path and face_ref_path.exists():
        extras = [
            p for p in ref_paths if not _ugc_same_local_path(p, face_ref_path)
        ]
        if extras:
            return face_ref_path, extras
    if len(ref_paths) == 1:
        return ref_paths[0], []
    return ref_paths[0], ref_paths[1:]


def _ugc_studio_section_image(
    sec: dict,
    idx: int,
    *,
    image_model: str,
    skip_image_gen: bool,
    reference_images: list[Path],
    out_dir: Path,
    scene_still: Path | None = None,
) -> Path | None:
    """Generate or reuse a still for Seedance reference-to-video."""
    if skip_image_gen and (scene_still or reference_images):
        if scene_still and scene_still.exists():
            ref = scene_still
            composite = False
        elif len(reference_images) > 1:
            from pipeline import composite_reference_images

            composite_path = out_dir / f"section_{idx}_composite.jpg"
            if not composite_path.exists():
                composite_reference_images(reference_images, composite_path)
            ref = composite_path
            composite = True
        else:
            ref = reference_images[0]
            composite = False
        logger.info(
            "ugc.build.image_done",
            extra={
                "event": "ugc.build.image_done",
                "section_idx": idx,
                "status": "skipped_ref",
                "image_model": image_model,
                "composite": composite,
            },
        )
        return ref

    prompt = sec.get("image_prompt", "") or sec.get("script", "")
    out_path = out_dir / f"section_{idx}.png"
    ref = reference_images[0] if reference_images else None
    im = (image_model or "gpt_image_2").strip().lower()

    logger.info(
        "ugc.build.image_start",
        extra={
            "event": "ugc.build.image_start",
            "section_idx": idx,
            "image_model": im,
            "has_reference": bool(ref),
        },
    )

    from pipeline import flux_kontext_image, gpt_image_2

    if im in ("gpt_image_2", "gpt_image", "replicate_gpt_image"):
        gpt_image_2(prompt, out_path, ref)
    else:
        flux_kontext_image(
            prompt, out_path, ref, aspect_ratio=_ugc_video_aspect_ratio()
        )

    logger.info(
        "ugc.build.image_done",
        extra={
            "event": "ugc.build.image_done",
            "section_idx": idx,
            "status": "ok",
            "image_model": im,
            "path": str(out_path),
        },
    )
    return out_path


def _ugc_studio_bool_flag(value, *, default: bool = True) -> bool:
    """Parse API/env-style booleans; None → default."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return default


UGC_VIDEO_ASPECT_RATIO = "9:16"


def _ugc_video_aspect_ratio(*_ignored) -> str:
    """Infinite UGC short-form video is always vertical 9:16 (ignore client/plan overrides)."""
    return UGC_VIDEO_ASPECT_RATIO


def _ugc_build_credit_estimate(body: dict, plan: dict | None = None) -> tuple[int, dict]:
    """Estimate credits to charge for a UGC build (2× COGS via credits_pricing)."""
    from credits_pricing import estimate_ugc_build_credits

    plan = plan if isinstance(plan, dict) else {}
    body = body if isinstance(body, dict) else {}
    avatar_style = body.get("avatar_style") or plan.get("avatar_style") or "ugc_talking_head"
    seedance_style_id = (body.get("seedance_style_id") or plan.get("seedance_style_id") or "").strip() or None
    plan_sections = plan.get("sections") or []
    plan_section_count = len(plan_sections) if plan_sections else 0
    duration_s = int(
        body.get("duration_s")
        or plan.get("target_seconds")
        or _ugc_default_duration_s(avatar_style)
    )
    num_sections = _ugc_resolve_num_sections(
        avatar_style,
        duration_s,
        int(body.get("num_sections") or plan_section_count or 4),
        seedance_style_id=seedance_style_id,
    )
    if plan_section_count > 1:
        duration_s = max(duration_s, plan_section_count * 15)
    section_dur = max(4.0, duration_s / max(1, num_sections))

    skip_image_gen = body.get("skip_image_gen")
    if skip_image_gen is None:
        skip_image_gen = body.get("use_existing_refs_only")
    if skip_image_gen is None:
        skip_image_gen = bool(
            body.get("reference_images")
            or body.get("reference_media")
            or body.get("face_reference")
            or body.get("face_reference_media")
            or body.get("clone_id")
        )

    video_model = body.get("video_model") or plan.get("video_model") or "seedance_2.0_fast"
    image_model = body.get("image_model") or "gpt_image_2"
    voice_model = body.get("voice_model") or "native"
    use_native_audio = body.get("use_native_audio")
    if use_native_audio is None:
        vm = (video_model or "").lower()
        use_native_audio = (
            (voice_model or "native").lower() in ("native", "none", "")
            or _ugc_is_seedance_video_model(vm)
            or vm.startswith("kling")
        )

    include_plan_llm = not bool(plan_sections)
    credits, est = estimate_ugc_build_credits(
        num_sections=num_sections,
        section_duration_s=section_dur,
        video_model=video_model,
        image_model=image_model,
        skip_image_gen=bool(skip_image_gen),
        use_native_audio=bool(use_native_audio),
        voice_model=voice_model,
        include_plan_llm=include_plan_llm,
    )
    return credits, est


def _ugc_studio_section_video(
    img_path: Path,
    sec: dict,
    idx: int,
    *,
    video_model: str,
    use_native_audio: bool,
    out_dir: Path,
    face_reference_path: Path | None = None,
    auto_face_cutout: bool = True,
    reference_video_path: Path | None = None,
    extra_reference_paths: list[Path] | None = None,
    total_segments: int = 1,
    total_seconds: int = 15,
    seedance_style_id: str | None = None,
    avatar_identity_prefix: str = "",
    render_meta: dict | None = None,
    aspect: str = "9:16",
    s1_section: dict | None = None,
) -> Path:
    """Animate still → clip; Seedance/Kling with optional native audio."""
    from seedance_prompt_builder import (
        apply_avatar_identity_prefix,
        preview_prompt_from_section,
        skill_v3_compliance_issues,
    )

    aspect = _ugc_video_aspect_ratio(aspect)
    if _ugc_is_seedance_video_model(video_model or ""):
        motion = preview_prompt_from_section(
            sec,
            segment_index=idx,
            total_segments=total_segments,
            total_seconds=total_seconds,
            seedance_style_id=sec.get("seedance_style_id") or seedance_style_id,
            s1_section=s1_section,
        )
        if avatar_identity_prefix:
            motion = apply_avatar_identity_prefix(motion, avatar_identity_prefix)
        issues = skill_v3_compliance_issues(
            motion,
            format_mode="walking",
            segment_index=idx,
        )
        if issues and idx <= 0:
            logger.warning(
                "ugc.seedance.skill_v3_compliance",
                extra={"section_idx": idx, "issues": issues[:8]},
            )
    else:
        motion = sec.get("motion_prompt", "") or sec.get("script", "")
        if use_native_audio:
            script = (sec.get("script") or "").strip()
            if script and '"' not in motion:
                motion = f'{motion} The person says: "{script[:200]}"'

    dur = int(sec.get("duration_s") or 8)
    out_path = out_dir / f"section_{idx}.mp4"
    vm = (video_model or "seedance_2.0_fast").strip().lower()

    logger.info(
        "ugc.build.video_start",
        extra={
            "event": "ugc.build.video_start",
            "section_idx": idx,
            "video_model": vm,
            "duration_s": dur,
            "image_path": str(img_path),
            "video_ref": bool(reference_video_path),
        },
    )

    if _ugc_is_seedance_video_model(vm):
        from pipeline import seedance_r2v
        max_d = 15 if "fast" in vm else 10
        seedance_kwargs: dict = {
            "duration": min(dur, max_d),
            "generate_audio": True,
            "aspect": aspect,
        }
        if reference_video_path and reference_video_path.exists():
            seedance_kwargs["reference_video_path"] = reference_video_path
        auto_cutout_enabled = _ugc_seedance_face_cutout_enabled()
        if face_reference_path and face_reference_path.exists():
            seedance_kwargs["face_image_path"] = face_reference_path
        elif auto_cutout_enabled and auto_face_cutout:
            seedance_kwargs["auto_face_cutout"] = True
        if extra_reference_paths:
            seedance_kwargs["extra_reference_paths"] = extra_reference_paths
        if render_meta is not None:
            seedance_kwargs["render_meta"] = render_meta
        seedance_r2v(img_path, motion, out_path, **seedance_kwargs)
    else:
        from pipeline import kling_v3_i2v
        script = (sec.get("script") or "").strip()
        if use_native_audio and script and '"' not in motion:
            motion = f'{motion} The person says: "{script[:200]}"'
        kling_v3_i2v(
            Path(img_path),
            motion,
            out_path,
            duration=min(dur, 15),
            aspect=aspect,
            generate_audio=bool(use_native_audio),
        )
    return out_path


def _ugc_studio_execute_build(
    concept: str,
    *,
    avatar_style: str = "ugc_talking_head",
    duration_s: int = 30,
    num_sections: int = 4,
    music_selection: dict | None = None,
    auto_edit: bool | None = None,
    video_model: str = "seedance_2.0_fast",
    image_model: str = "gpt_image_2",
    voice_model: str = "native",
    use_native_audio: bool | None = None,
    skip_image_gen: bool | None = None,
    reference_images: list | None = None,
    reference_media: list | None = None,
    face_reference_media: dict | None = None,
    face_reference: str | None = None,
    face_cutout: str | None = None,
    auto_face_cutout: bool | None = None,
    plan: dict | None = None,
    on_log: callable | None = None,
    seedance_style_id: str | None = None,
    anchor_video_ref: bool = True,
    aspect_ratio: str = "9:16",
    clone_id: int | None = None,
    creative_score: dict | None = None,
) -> dict:
    """Run quick build synchronously. Returns episode_id, logs, status."""
    uid = auth.current_user_id()
    auto_edit_on = _ugc_studio_bool_flag(auto_edit, default=True)
    logs: list[str] = []

    def log(msg: str) -> None:
        logs.append(msg)
        if on_log:
            on_log(msg)

    concept = (concept or "").strip()
    if not concept and not (isinstance(plan, dict) and plan.get("sections")):
        raise ValueError("concept or plan with sections required")

    logger.info(
        "ugc.build.start",
        extra={
            "video_mode": video_model,
            "stage": "build",
            "event": "ugc.build.start",
        },
    )

    payload_refs: dict = {
        "reference_images": reference_images or [],
        "reference_media": reference_media or [],
    }
    ref_paths = _ugc_studio_resolve_ref_paths(payload_refs)
    if clone_id:
        try:
            for ref in db.get_clone_face_refs(int(clone_id)):
                p = Path(ref)
                if not p.is_absolute():
                    p = (Path(__file__).parent / ref).resolve()
                if p.is_file() and p not in ref_paths:
                    ref_paths.insert(0, p)
            skip_image_gen = True
        except Exception:
            pass
    face_payload = {
        "face_reference_media": face_reference_media,
        "face_reference": face_reference,
        "face_cutout": face_cutout,
    }
    face_requested = _ugc_studio_face_reference_requested(face_payload)
    face_ref_path = _ugc_studio_resolve_face_ref_path(face_payload)
    has_explicit_face = bool(face_ref_path and face_ref_path.exists())
    if face_requested and not has_explicit_face:
        raise ValueError(
            "Face reference was requested but the avatar image could not be loaded. "
            "It may be missing from Supabase storage after redeploy — re-upload the actor photo "
            "or confirm SUPABASE_URL and SUPABASE_SERVICE_KEY are set."
        )
    if has_explicit_face:
        skip_image_gen = True
        ref_paths = [face_ref_path] + [
            p for p in ref_paths if not _ugc_same_local_path(p, face_ref_path)
        ]
    elif skip_image_gen is None:
        skip_image_gen = bool(ref_paths)
    if use_native_audio is None:
        vm = (video_model or "").lower()
        use_native_audio = (
            (voice_model or "native").lower() in ("native", "none", "")
            or _ugc_is_seedance_video_model(vm)
            or vm.startswith("kling")
        )

    seedance_style_id = (
        seedance_style_id
        or (plan or {}).get("seedance_style_id")
        or None
    )
    resolved_sections = _ugc_resolve_num_sections(
        avatar_style, duration_s, num_sections, seedance_style_id=seedance_style_id,
    )
    duration_s = _operator_int(duration_s, _ugc_default_duration_s(avatar_style))
    from seedance_styles import effective_seedance_style_id

    seedance_style_id = effective_seedance_style_id(
        seedance_style_id,
        num_sections=resolved_sections,
        duration_s=duration_s,
        avatar_style=avatar_style,
    )

    if not isinstance(plan, dict) or not plan.get("sections"):
        log("[build] Generating plan from concept...")
        plan = _ugc_studio_generate_plan_from_concept(
            concept,
            avatar_style=avatar_style,
            duration_s=duration_s,
            num_sections=resolved_sections,
            seedance_style_id=seedance_style_id,
        )
    if not seedance_style_id:
        seedance_style_id = plan.get("seedance_style_id")
    sections = _ugc_enforce_plan_sections(
        plan.get("sections", []),
        num_sections=resolved_sections,
        duration_s=duration_s,
    )
    plan["sections"] = sections
    log(f"[build] Plan ready: {len(sections)} sections")
    if len(sections) > 1 and _ugc_is_seedance_video_model(video_model or ""):
        log(
            f"[build] Multi-clip Seedance: {len(sections)}×15s segments; "
            "segments 2+ use first clip as @video_1 reference for continuity"
        )
    if use_native_audio:
        log("[build] Native model audio enabled (no separate TTS)")
    if skip_image_gen and ref_paths:
        log(f"[build] Using {len(ref_paths)} reference image(s) — skipping AI image gen")
        if len(ref_paths) > 1:
            log(
                f"[build] All {len(ref_paths)} refs (avatar + product) sent to every "
                "Seedance clip; segment 2+ also uses first clip as @video_1"
            )
    use_auto_face = _ugc_studio_bool_flag(auto_face_cutout, default=True)
    auto_cutout_enabled = _ugc_seedance_face_cutout_enabled()
    avatar_identity_prefix = _ugc_avatar_identity_prompt_prefix(
        has_avatar_ref=bool(ref_paths),
        has_explicit_face=has_explicit_face,
    )
    aspect = _ugc_video_aspect_ratio(
        aspect_ratio or (plan or {}).get("aspect_ratio")
    )
    is_clone_build = _ugc_is_clone_reel_build(plan, concept)
    if is_clone_build and has_explicit_face:
        from seedance_prompt_builder import is_full_seedance_prompt

        for sec in sections:
            mp = (sec.get("motion_prompt") or "").strip()
            if is_full_seedance_prompt(mp):
                sec["motion_prompt"] = _ugc_clone_sanitize_motion_for_avatar(mp)
        log(
            "[build] Clone reel + avatar: using Actor Library face as @image_1; "
            "stripped conflicting appearance from source-reel prompt"
        )
    if has_explicit_face:
        log("[build] Avatar face reference attached (@image_1 identity — sole reference image)")
    elif auto_cutout_enabled and use_auto_face and _ugc_is_seedance_video_model(video_model or ""):
        log("[build] Replicate dual-ref: auto face cutout from scene reference ([Image1]/[Image2])")
    elif ref_paths and _ugc_is_seedance_video_model(video_model or ""):
        log("[build] Atlas primary — avatar/scene reference image(s) in reference_images")

    if isinstance(music_selection, dict) and music_selection.get("track_id"):
        title = music_selection.get("title", "track")
        src = music_selection.get("source", "spotify")
        seg = music_selection.get("segment") or {}
        label = seg.get("label") or "segment"
        bed = "full track" if music_selection.get("full_track_path") else (
            "preview" if music_selection.get("preview_limited") else "segment"
        )
        log(f"[music] BGM: {title} ({src}, {label}, {bed})")

    build_dir = OUTPUT_DIR / "ugc_studio_build" / _uuid.uuid4().hex[:10]
    build_dir.mkdir(parents=True, exist_ok=True)
    clip_paths: list[Path] = []
    anchor_clip: Path | None = None
    total_segments = len(sections)
    section_render_meta: list[dict] = []
    scene_still, seedance_extra_refs = _ugc_resolve_seedance_ref_layout(
        ref_paths, face_ref_path if has_explicit_face else None,
    )
    if has_explicit_face and seedance_extra_refs:
        log(
            f"[build] Avatar still as scene + {len(seedance_extra_refs)} extra ref(s) "
            "(product @image_2) on every clip — not composited"
        )

    for i, sec in enumerate(sections):
        label = sec.get("label", f"Section {i + 1}")
        logger.info(
            "ugc.build.section",
            extra={"stage": label, "status": "image", "event": "ugc.build.section"},
        )
        log(f"[{i + 1}/{len(sections)}] {label}: image...")
        try:
            img_path = _ugc_studio_section_image(
                sec,
                i,
                image_model=image_model,
                skip_image_gen=bool(skip_image_gen),
                reference_images=ref_paths,
                out_dir=build_dir,
                scene_still=scene_still,
            )
            if not img_path:
                log("  Image skipped (no source)")
                continue
            log(f"  Image: {img_path}")
        except Exception as exc:
            logger.error(
                "ugc.build.image_done",
                extra={
                    "event": "ugc.build.image_done",
                    "section_idx": i,
                    "status": "failed",
                    "error": str(exc)[:500],
                },
            )
            log(f"  Image failed: {exc}")
            continue

        vdur = sec.get("duration_s", 8)
        ref_video: Path | None = None
        if i > 0 and _ugc_is_seedance_video_model(video_model or ""):
            ref_video = anchor_clip if anchor_video_ref else (clip_paths[-1] if clip_paths else None)
            if ref_video and ref_video.exists():
                log(f"  Video ({vdur}s, {video_model}, @video_1 ref)...")
            else:
                log(f"  Video ({vdur}s, {video_model})...")
        else:
            log(f"  Video ({vdur}s, {video_model})...")
        try:
            clip_meta: dict = {}
            face_for_video = face_ref_path if has_explicit_face else None
            if face_for_video and (
                _ugc_same_local_path(face_for_video, img_path)
                or (scene_still and _ugc_same_local_path(face_for_video, scene_still))
            ):
                # Avatar is the scene still (@image_1) — do not duplicate as face_image_path.
                face_for_video = None
            extra_refs = seedance_extra_refs or None
            if extra_refs is None and ref_paths:
                extra_refs = [
                    p for p in ref_paths
                    if not _ugc_same_local_path(p, img_path)
                    and not _ugc_same_local_path(p, face_ref_path)
                ] or None
            s1_sec = sections[0] if i > 0 and sections else None
            vid_path = _ugc_studio_section_video(
                Path(img_path),
                sec,
                i,
                video_model=video_model,
                use_native_audio=bool(use_native_audio),
                out_dir=build_dir,
                face_reference_path=face_for_video,
                auto_face_cutout=use_auto_face and auto_cutout_enabled,
                reference_video_path=ref_video,
                extra_reference_paths=extra_refs,
                total_segments=total_segments,
                total_seconds=duration_s,
                seedance_style_id=seedance_style_id,
                avatar_identity_prefix=avatar_identity_prefix,
                render_meta=clip_meta,
                aspect=aspect,
                s1_section=s1_sec,
            )
            if clip_meta:
                section_render_meta.append(clip_meta)
            clip_paths.append(vid_path)
            if i == 0:
                anchor_clip = vid_path
            log(f"  Video: {vid_path}")
            logger.info(
                "ugc.build.video_done",
                extra={
                    "event": "ugc.build.video_done",
                    "section_idx": i,
                    "status": "ok",
                    "video_model": video_model,
                    "path": str(vid_path),
                },
            )
        except Exception as exc:
            logger.error(
                "ugc.build.video_done",
                extra={
                    "event": "ugc.build.video_done",
                    "section_idx": i,
                    "status": "failed",
                    "error": str(exc)[:500],
                },
            )
            log(f"  Video failed: {exc}")

    log("[build] Assembling...")
    eid = _ugc_studio_finalize_build(
        concept=concept or plan.get("title", "UGC Build"),
        sections=sections,
        clip_paths=clip_paths,
        music_selection=music_selection,
        avatar_style=plan.get("avatar_style", avatar_style),
        plan=plan,
        video_model=video_model,
        use_native_audio=bool(use_native_audio),
        section_render_meta=section_render_meta,
        user_id=uid,
        auto_edit=auto_edit,
        aspect_ratio=aspect,
        seedance_style_id=seedance_style_id,
        clone_id=clone_id,
        creative_score=creative_score,
    )
    ep_row = db.get_episode(eid) or {}
    final_status = (ep_row.get("status") or "done").strip().lower()
    if not clip_paths:
        final_status = "failed"
    log(f"[build] Episode #{eid} ready (status={final_status})")
    logger.info(
        "ugc.build.done",
        extra={
            "event": "ugc.build.done",
            "episode_id": eid,
            "user_id": uid,
            "status": final_status,
        },
    )
    return {
        "episode_id": eid,
        "logs": logs,
        "status": final_status,
        "plan": plan,
    }


def _ugc_studio_sse_stream(build_fn, user_id: int = 0):
    """Run UGC build in a worker thread; yield SSE log lines as they arrive."""
    import queue
    import threading

    log_q: queue.Queue = queue.Queue()
    result_box: dict = {}
    error_box: dict = {}

    def on_log(msg: str) -> None:
        log_q.put(("log", msg))

    def worker() -> None:
        if user_id:
            set_current_user(user_id)
        try:
            result_box["result"] = build_fn(on_log=on_log)
        except Exception as exc:
            error_box["error"] = exc
        finally:
            log_q.put(("done", None))

    threading.Thread(target=worker, daemon=True).start()

    while True:
        try:
            kind, payload = log_q.get(timeout=20)
        except queue.Empty:
            yield f"data: {_json.dumps({'heartbeat': True})}\n\n"
            continue
        if kind == "log":
            yield f"data: {_json.dumps({'log': payload})}\n\n"
        elif kind == "done":
            break

    if "error" in error_box:
        exc = error_box["error"]
        yield f"data: {_json.dumps({'log': f'[build] Assembly failed: {exc}', 'done': True, 'status': 'failed', 'error': str(exc)})}\n\n"
        return

    result = result_box.get("result") or {}
    eid = result.get("episode_id")
    status = (result.get("status") or "done").strip().lower()
    yield f"data: {_json.dumps({'log': f'[build] Episode #{eid} ready', 'done': True, 'status': status, 'episode_id': eid})}\n\n"


def _ugc_studio_burn_captions_once(
    video_in: Path,
    ep_dir: Path,
    *,
    attempt: int,
    log: callable | None = None,
    caption_style: str = "tiktok_bounce",
) -> tuple[Path, str | None]:
    """Single caption burn attempt. Returns (output_path, skip_reason or None on success)."""
    import subtitles as subs_mod

    def _log(msg: str) -> None:
        if log:
            log(msg)

    out = ep_dir / "final_captioned.mp4"
    audio = ep_dir / f"caption_source_{attempt}.mp3"
    ass_path = ep_dir / f"subs_word_{attempt}.ass"

    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(video_in), "-vn",
            "-c:a", "libmp3lame", "-b:a", "192k",
            str(audio),
        ],
        check=True,
        capture_output=True,
    )
    words = subs_mod.transcribe_to_words(audio)
    if not words:
        return video_in, "no_speech"
    subs_mod.words_to_ass(words, ass_path, caption_style=caption_style)
    subs_mod.burn_subtitles(video_in, ass_path, out)
    if not out.is_file() or out.stat().st_size < 1024:
        return video_in, "burn_output_missing"
    _log(f"[build] Captions burned ({len(words)} words)")
    return out, None


def _ugc_studio_burn_captions(
    video_in: Path,
    ep_dir: Path,
    *,
    log: callable | None = None,
    max_attempts: int = 2,
    caption_style: str = "tiktok_bounce",
) -> Path:
    """TikTok-style burned captions using faster-whisper; retries once on failure."""
    import subtitles as subs_mod

    def _log(msg: str) -> None:
        if log:
            log(msg)

    if not video_in.is_file():
        return video_in

    attempts = max(1, min(int(max_attempts or 2), 3))
    last_reason = "unknown"
    last_error = ""

    for attempt in range(1, attempts + 1):
        if attempt > 1:
            subs_mod.reset_whisper_model()
            _log(f"[build] Retrying captions (attempt {attempt}/{attempts})…")
        else:
            _log("[build] Generating captions (faster-whisper)…")
        try:
            result, reason = _ugc_studio_burn_captions_once(
                video_in, ep_dir, attempt=attempt, log=log,
                caption_style=caption_style,
            )
            if reason is None:
                return result
            last_reason = reason
            if reason == "no_speech":
                _log("[build] No speech detected — skipping captions")
                return video_in
            _log(f"[build] Caption attempt {attempt} failed ({reason})")
        except Exception as exc:
            last_error = str(exc)[:400]
            logger.warning(
                "ugc.captions.failed",
                extra={"error": last_error, "attempt": attempt},
            )
            _log(f"[build] Caption attempt {attempt} failed: {last_error}")

    if last_error:
        _log(f"[build] Captions skipped after {attempts} attempts: {last_error}")
    else:
        _log(f"[build] Captions skipped after {attempts} attempts ({last_reason})")
    return video_in


def _ugc_studio_finalize_build(
    *,
    concept: str,
    sections: list[dict],
    clip_paths: list,
    music_selection: dict | None,
    avatar_style: str = "ugc_talking_head",
    plan: dict | None = None,
    video_model: str = "seedance_2.0_fast",
    use_native_audio: bool = True,
    section_render_meta: list[dict] | None = None,
    user_id: int = 0,
    auto_edit: bool | None = True,
    aspect_ratio: str = "9:16",
    seedance_style_id: str | None = None,
    clone_id: int | None = None,
    caption_style: str = "tiktok_bounce",
    creative_score: dict | None = None,
) -> int:
    """Stitch section clips, optional captions + music, persist episode. Returns episode_id."""
    title = (plan or {}).get("title") or concept[:80] or "UGC Build"
    vm = (video_model or "seedance_2.0_fast").strip()
    ai_model = "seedance_fast" if _ugc_is_seedance_video_model(vm) else "kling_v3"
    if not seedance_style_id and isinstance(plan, dict):
        seedance_style_id = plan.get("seedance_style_id")
    if clone_id:
        clone = db.get_clone(int(clone_id))
        if clone and clone.get("voice_id"):
            voice_id = clone["voice_id"]
        else:
            voice_id = None
    else:
        voice_id = None
    config: dict = {
        "title": title,
        "concept": concept,
        "ai_model": ai_model,
        "output_format": "tiktok",
        "avatar_style": avatar_style,
        "video_model": vm,
        "video_mode": "hybrid",
        "use_native_audio": bool(use_native_audio),
        "tts_voiceover": not bool(use_native_audio),
        "scenes": _ugc_plan_to_scenes(plan or {"sections": sections}),
        "hitl_render_approved": True,
        "ugc_studio_build": True,
        "auto_edit": _ugc_studio_bool_flag(auto_edit, default=True),
        "burn_subtitles": _ugc_studio_bool_flag(auto_edit, default=True),
        "num_sections": len(sections),
        "duration_s": sum(_operator_int(s.get("duration_s"), 8) for s in sections) or 15,
        "caption_style": caption_style,
    }
    if seedance_style_id:
        config["seedance_style_id"] = seedance_style_id
    if clone_id:
        config["clone_id"] = int(clone_id)
        if voice_id:
            config["voice_id"] = voice_id
            config["clone_voice_id"] = voice_id
    if (
        _ugc_is_single_section_talking_head(avatar_style)
        and len(sections) <= 1
        and _ugc_is_seedance_video_model(vm)
    ):
        config["single_reference_image"] = True
    if plan:
        config["ugc_plan"] = plan
    if isinstance(music_selection, dict) and music_selection:
        config["music_selection"] = music_selection
    if section_render_meta:
        last_meta = section_render_meta[-1]
        remote_url = (last_meta.get("remote_output_url") or "").strip()
        if remote_url:
            config["remote_output_url"] = remote_url
        config["render_meta"] = {
            "sections": section_render_meta,
            "atlas_prediction_id": last_meta.get("atlas_prediction_id"),
            "provider": last_meta.get("provider"),
        }
    if isinstance(creative_score, dict) and creative_score:
        config["creative_score"] = creative_score
        if not config.get("virality_score"):
            config["virality_score"] = creative_score

    eid = db.create_episode(title, config, user_id=user_id or None)
    ep_dir = OUTPUT_DIR / f"episode_{eid}"
    ep_dir.mkdir(parents=True, exist_ok=True)

    valid = [Path(p) for p in clip_paths if p and Path(p).exists()]
    if not valid:
        config["build_error"] = "No section clips were produced"
        db.update_episode_config_unscoped(eid, config)
        db.update_episode_unscoped(eid, status="error")
        return eid

    from pipeline import concat_clips, normalize_portrait_video
    from music import pick_track_from_config, mix_music_on_video, resolve_music_volume

    stitched = ep_dir / "stitched.mp4"
    concat_clips(valid, stitched, keep_audio=bool(use_native_audio))
    portrait = ep_dir / "stitched_portrait.mp4"
    working = normalize_portrait_video(
        stitched, portrait, keep_audio=bool(use_native_audio),
    )
    ugc_aspect = _ugc_video_aspect_ratio(
        aspect_ratio or (plan or {}).get("aspect_ratio")
    )
    config["format"] = ugc_aspect
    config["aspect_ratio"] = ugc_aspect

    if config.get("auto_edit") and working.exists():
        try:
            config["raw_preview_relpath"] = str(working.relative_to(OUTPUT_DIR))
        except ValueError:
            config["raw_preview_relpath"] = str(working)

    def _finalize_log(msg: str) -> None:
        logger.info("ugc.finalize", extra={"event": "ugc.finalize", "detail": msg})

    if config.get("auto_edit") and config.get("burn_subtitles"):
        captioned = _ugc_studio_burn_captions(
            working, ep_dir, log=_finalize_log,
            caption_style=config.get("caption_style") or "tiktok_bounce",
        )
        if captioned.name == "final_captioned.mp4" and captioned.is_file():
            working = captioned
            config["captions_burned"] = True
        else:
            config["captions_burned"] = False
            config["caption_skip_reason"] = "burn_failed_or_no_speech"

    final = ep_dir / "final.mp4"
    music_path = pick_track_from_config(config)
    if music_path and music_path.exists():
        vol = resolve_music_volume(config, video_path=working)
        mix_music_on_video(working, music_path, final, music_volume=vol)
        out_path = final
        config["music_mux_applied"] = True
    else:
        out_path = working
        sel = config.get("music_selection")
        if isinstance(sel, dict) and sel.get("track_id"):
            config["music_mux_applied"] = False
            config["music_mux_note"] = (
                sel.get("mux_note")
                or "Music bed could not be resolved for mux (check preview/full track on server)."
            )
    db.update_episode_config_unscoped(eid, config)
    db.update_episode_unscoped(
        eid, status="done", output_path=_persist_episode_output(eid, out_path),
    )
    _set_episode_qa_status(eid, "pending")
    _run_post_render_virality_qa(eid, out_path)
    return eid


def _operator_is_small_talk(prompt: str) -> bool:
    """Casual greetings / thanks — respond in chat, do not run tools."""
    lower = prompt.strip().lower()
    if not lower or len(lower) > 80:
        return False
    exact = {
        "hi", "hey", "hello", "yo", "sup", "hiya", "howdy",
        "thanks", "thank you", "thx", "ok", "okay", "cool", "nice",
        "help", "?", "what can you do", "what do you do",
    }
    if lower in exact:
        return True
    prefixes = ("hi ", "hey ", "hello ", "thanks ", "thank you ")
    return any(lower.startswith(p) for p in prefixes) and len(lower.split()) <= 8


def _operator_chat_reply(
    prompt: str,
    context: dict | None = None,
    attachments: list[dict] | None = None,
) -> dict:
    """Conversational reply for Operator — no tool execution."""
    ctx = context if isinstance(context, dict) else {}
    mode = (ctx.get("studio_mode") or "ask").strip()
    concept = (ctx.get("concept") or "").strip()
    route = (ctx.get("route") or "").strip()

    context_bits = []
    if route:
        context_bits.append(f"Page: {route}")
    if mode:
        context_bits.append(f"Studio mode: {mode}")
    if concept:
        context_bits.append(f"Concept: {concept[:200]}")
    if ctx.get("episode_id"):
        context_bits.append(f"Episode #{ctx['episode_id']}")
    ctx_block = "\n".join(context_bits) if context_bits else "No studio context yet."

    attach_block = _operator_attachment_context_block(attachments)
    if attach_block:
        ctx_block = f"{ctx_block}\n\n{attach_block}" if ctx_block else attach_block

    system = (
        "You are the Infinite UGC Operator — a friendly production assistant inside a UGC ad studio. "
        "Reply in 1–3 short paragraphs. Be conversational, not robotic. "
        "This is Q&A chat mode only — do not claim you executed tools or started builds. "
        "If the user asks you to build/generate/run/scrape/schedule, tell them you will run it and "
        "ask them to enable Agentic mode or re-send the request as an explicit command (e.g. "
        "\"quick build a UGC video from my concept\" or \"run full pipeline autopilot from my concept\"). "
        "SEEDANCE MULTI-CLIP: max 15s per clip. For 45s/60s videos use num_sections=3 or 4; segment 1 "
        "has camera lift, segments 2+ use full continuation prompts with @video_1 from the first clip. "
        "Face cutout dual-ref is Replicate-only (Atlas uses scene image only). "
        "Use list_seedance_styles / create_seedance_style / fork_seedance_style / apply_seedance_style for "
        "walking selfie, B2B desk, podcast, and brand-specific custom styles. "
        "Use list_seedance_formats / get_seedance_format / create_seedance_format / update_seedance_format / "
        "fork_seedance_format / preview_seedance_format / apply_seedance_format for full UGC motion formats "
        "(canonical_block + rule_applicability + capture_spec). "
        "Create a NEW format (via create_seedance_format) when capture style, avatar position, or rule-44 "
        "equivalent differs materially — see FORMAT-CREATION-GUIDE (8 steps). "
        "Pick a builtin (list_seedance_formats) for walking yapper, tripod seated, podcast, or B2B desk. "
        "canonical_block keys: format_declaration, camera_continuity_clause, opening_shot_pattern, "
        "realism_guardrails, voice_direction_adaptation, final_spec_line. "
        "rule_applicability: apply_unchanged (list), adapt (object), drop (list), replace (object). "
        "Never write formats directly to DB — always use create_seedance_format / update_seedance_format. "
        "You can create and run visual graphs with create_pipeline_from_studio, create_pipeline_from_brief, "
        "create_pipeline, list_pipelines, and run_pipeline. "
        "Photo slideshows / IG carousels: create_slideshow (default 5 slides with on-image text, "
        "GPT Image 2; platforms ig_carousel 4:5 or tiktok 9:16; export via POST /api/sequences/{id}/export). "
        "When attached briefs are provided, reference them specifically. "
        "Only claim you already ran a tool if the user explicitly asked for that action in this turn. "
        f"\n\nCurrent context:\n{ctx_block}"
        + _brand_kit_prompt_suffix()
    )

    if _operator_is_small_talk(prompt) and not attach_block:
        return {
            "reply": (
                "Hey! I'm your Infinite UGC Operator — I can help you brainstorm angles, "
                "build storyboards, check credits, review episodes, score creatives, and jump to "
                "tools like competitor spy or winning ads.\n\n"
                "Tell me what you're making (product + audience), attach a brief (paperclip), or use a quick action like "
                "\"generate 5 ideas\" or \"check my credits\" when you're ready."
            ),
        }

    user_content = prompt.strip()
    if attach_block and "attached file" not in user_content.lower():
        user_content = f"{user_content}\n\n(Refer to attached briefs in context.)"

    try:
        from script_generator import call_llm
        raw = call_llm(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
            json_mode=False,
        )
        return {"reply": (raw or "").strip() or "How can I help with your UGC creative?"}
    except Exception:
        return {
            "reply": (
                "I'm here to help with Infinite UGC — ideas, hooks, plans, builds, credits, and navigation. "
                "What product or angle are you working on?"
            ),
        }


OPERATOR_ATTACH_DOC_EXTS = frozenset({".txt", ".md", ".json", ".csv", ".pdf"})
OPERATOR_ATTACH_IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp"})
OPERATOR_ATTACH_VIDEO_EXTS = frozenset({".mp4", ".mov", ".webm"})
OPERATOR_ATTACH_ALLOWED = OPERATOR_ATTACH_DOC_EXTS | OPERATOR_ATTACH_IMAGE_EXTS | OPERATOR_ATTACH_VIDEO_EXTS
OPERATOR_ATTACH_MAX_BYTES = 5 * 1024 * 1024
OPERATOR_ATTACH_VIDEO_MAX_BYTES = 20 * 1024 * 1024
OPERATOR_ATTACH_MAX_CHARS = 120_000
OPERATOR_ATTACH_PREVIEW_CHARS = 500


def _operator_is_video_intent(prompt: str) -> bool:
    """Broad NL intent for video generation (used to avoid chat-only fallthrough)."""
    lower = (prompt or "").strip().lower()
    if not lower:
        return False
    if re.search(r"\b(make|create|generate|build|render|produce|show)\b", lower) and re.search(
        r"\b(video|ugc|ad|clip|reel|tiktok|short)\b", lower,
    ):
        return True
    if re.search(r"\b(make|create|generate|build|render|produce|show)\b", lower) and any(
        k in lower for k in ("ugc", "ad", "reel", "tiktok", "short", "clip")
    ):
        return True
    # Common vague phrasing: "make me a video of a girl doing something"
    if "make me a video" in lower or "create me a video" in lower:
        return True
    return False


def _operator_clean_concept_from_prompt(prompt: str) -> str:
    """Extract the core creative brief from meta phrasing."""
    text = (prompt or "").strip()
    if not text:
        return ""
    lowered = text.lower().strip()
    lowered = re.sub(r"^[\s,]*(please\s+)?", "", lowered)
    lowered = re.sub(
        r"^(make|create|generate|build|render|produce|show)\s+(me\s+)?(a\s+)?(quick\s+)?(ugc\s+)?(ad\s+)?(video|clip|reel)\s+(of|where|with)\s+",
        "",
        lowered,
        flags=re.I,
    )
    lowered = re.sub(r"^(make|create|generate|build)\s+(it|this)\s*", "", lowered, flags=re.I)
    concept = lowered.strip(" .,!?\n\t")
    return concept or text


def _operator_infer_gender_hint(prompt: str) -> str | None:
    lower = (prompt or "").strip().lower()
    if not lower:
        return None
    if any(k in lower for k in ("girl", "woman", "female", "she ", " her ", "hers")):
        return "female"
    if any(k in lower for k in ("boy", "man", "male", "he ", " him ", "his")):
        return "male"
    return None


def _operator_pick_default_face_reference(
    prompt: str,
    context: dict | None,
) -> tuple[str | None, str | None]:
    """Return (face_reference_path, actor_id) if we can resolve a builtin avatar locally."""
    ctx = context if isinstance(context, dict) else {}
    if _ugc_studio_face_reference_requested(ctx):
        return None, None
    if any((ctx.get(k) or "").strip() for k in ("avatar_id", "actor_id")):
        return None, None
    gender = _operator_infer_gender_hint(prompt)
    try:
        import builtin_actors as _ba
        actors = _ba.list_builtin_actors(include_missing_files=True)
        if not actors:
            return None, None
        preferred = []
        if gender:
            preferred = [a for a in actors if str(a.get("gender") or "").strip().lower() == gender]
        row = (preferred or actors)[0]
        actor_id = str(row.get("id") or "").strip() or None
        filename = str(row.get("filename") or "").strip()
        if not filename:
            return None, actor_id
        fp = _ba.resolve_builtin_avatar_path(filename)
        if fp and fp.is_file():
            return str(fp), actor_id
        return None, actor_id
    except Exception:
        return None, None


def _operator_llm_route_action(
    prompt: str,
    context: dict | None,
    attachments: list[dict] | None = None,
) -> dict:
    """LLM intent router for natural language prompts. Returns allowlisted action+payload."""
    ctx = context if isinstance(context, dict) else {}
    att_list = attachments if isinstance(attachments, list) else []
    system = (
        "You are an intent router for Infinite UGC Operator.\n"
        "Choose exactly one action from this allowlist and return JSON only:\n"
        f"{sorted(list(OPERATOR_ACTIONS.keys()))}\n\n"
        "Return JSON: {\"action\":\"...\",\"input\":{...},\"reasoning\":\"...\"}.\n"
        "Rules:\n"
        "- Prefer ugc_quick_build for open-ended video generation requests.\n"
        "- Use ugc_create_plan when the user asks for a storyboard/plan only.\n"
        "- Use ugc_run_pipeline for \"autopilot\" / \"full pipeline\" intents.\n"
        "- Use check_credits when asking about credits/usage/billing.\n"
        "- Never return action \"chat\" if the user wants to build/generate a video.\n"
        "- Keep input minimal and compatible with the action.\n"
        + _brand_kit_prompt_suffix()
    )
    concept = _operator_clean_concept_from_prompt(prompt)
    gender = _operator_infer_gender_hint(prompt)
    ctx_bits = []
    if ctx.get("concept"):
        ctx_bits.append(f"Current concept: {str(ctx.get('concept'))[:200]}")
    if ctx.get("studio_mode"):
        ctx_bits.append(f"Studio mode: {ctx.get('studio_mode')}")
    if gender:
        ctx_bits.append(f"Actor hint: {gender}")
    user_body = f"User prompt: {prompt.strip()}\nConcept candidate: {concept}"
    if ctx_bits:
        user_body += "\n\nContext:\n" + "\n".join(ctx_bits)
    try:
        from script_generator import call_llm
        raw = (
            _operator_llm_with_attachments(system, user_body, att_list, json_mode=True)
            if att_list
            else call_llm(
                [{"role": "system", "content": system}, {"role": "user", "content": user_body}],
                json_mode=True,
            )
        )
        parsed = _json.loads(raw or "{}")
    except Exception:
        parsed = {}
    action = str(parsed.get("action") or "").strip()
    if action not in OPERATOR_ACTIONS or action == "chat":
        if _operator_is_video_intent(prompt):
            action = "ugc_quick_build"
        else:
            action = "chat"
    inp = parsed.get("input") if isinstance(parsed.get("input"), dict) else {}
    if action in ("ugc_quick_build", "ugc_start_build"):
        inp.setdefault("concept", (ctx.get("concept") or concept or prompt).strip())
        inp.setdefault("video_model", ctx.get("video_model") or "seedance_2.0_fast")
        inp.setdefault("use_native_audio", ctx.get("use_native_audio", True))
    return {"action": action, "input": inp, "reasoning": str(parsed.get("reasoning") or "")[:800]}


def _operator_execute_agentic(
    prompt: str,
    context: dict | None,
    attachments: list[dict] | None,
    *,
    run_id: int,
    max_steps: int = 3,
) -> dict:
    """Server-side bounded agent loop (route → execute, with optional auto-continue)."""
    ctx = context if isinstance(context, dict) else {}
    att_list = attachments if isinstance(attachments, list) else []
    steps = 0
    last_action = None
    last_result: dict | None = None

    face_ref_path, actor_id = _operator_pick_default_face_reference(prompt, ctx)

    while steps < max_steps:
        steps += 1
        route = _operator_llm_route_action(prompt, ctx, attachments=att_list)
        action_name = str(route.get("action") or "").strip()
        payload = route.get("input") if isinstance(route.get("input"), dict) else {}

        payload = _operator_apply_ugc_context(payload, ctx)
        payload = _apply_operator_payload(payload, action_name)
        if att_list:
            payload.setdefault("attachments", att_list)

        if action_name in ("ugc_quick_build", "ugc_start_build"):
            payload.setdefault("concept", _operator_clean_concept_from_prompt(prompt) or prompt)
            payload.setdefault("operator_run_id", run_id)
            if not _ugc_studio_face_reference_requested(payload):
                if face_ref_path:
                    payload.setdefault("face_reference", face_ref_path)
                if actor_id:
                    payload.setdefault("actor_id", actor_id)
        if action_name == "chat":
            # Guard: if we detected build intent, do not fall back to chat-only.
            if _operator_is_video_intent(prompt):
                action_name = "ugc_quick_build"
                payload.setdefault("concept", _operator_clean_concept_from_prompt(prompt) or prompt)
            else:
                break

        last_action = action_name
        last_result = OPERATOR_ACTIONS[action_name](payload)
        if (
            action_name == "ugc_create_plan"
            and isinstance(last_result, dict)
            and last_result.get("plan")
            and _operator_is_video_intent(prompt)
        ):
            plan_obj = last_result.get("plan")
            prompt = prompt  # keep same user intent
            ctx = {**ctx, "plan": plan_obj, "studio_mode": "build"}
            # Next loop: router will usually choose ugc_run_pipeline; if it doesn't, we stop after max_steps.
            continue
        break

    out = last_result if isinstance(last_result, dict) else {"message": "Done."}
    if last_action and "message" not in out:
        out = {**out, "message": f"Executed {last_action}."}
    if actor_id and "actor_id" not in out:
        out["actor_id"] = actor_id
    out["agentic"] = True
    out["agentic_steps"] = steps
    return {"action": last_action or "chat", "result": out}


def _operator_attach_meta_path(user_id: int, attachment_id: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_-]", "", attachment_id)[:64]
    return OPERATOR_ATTACH_DIR / str(user_id) / f"{safe}.json"


def _operator_extract_file_text(path: Path, ext: str) -> str:
    ext = ext.lower()
    if ext in (".txt", ".md", ".csv"):
        return path.read_text(encoding="utf-8", errors="replace")
    if ext == ".json":
        raw = path.read_text(encoding="utf-8", errors="replace")
        try:
            parsed = _json.loads(raw)
            return _json.dumps(parsed, indent=2)[:OPERATOR_ATTACH_MAX_CHARS]
        except (_json.JSONDecodeError, TypeError):
            return raw
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ValueError(
                "PDF parsing requires pypdf — upload .txt, .md, .json, or .csv instead"
            )
        reader = PdfReader(str(path))
        parts = []
        for page in reader.pages[:40]:
            parts.append(page.extract_text() or "")
        return "\n".join(parts)
    raise ValueError(f"Unsupported file type: {ext}")


def _operator_attach_image_is_valid(blob: bytes) -> bool:
    if len(blob) < 12:
        return False
    if blob[:8] == b"\x89PNG\r\n\x1a\n":
        return True
    if blob[:3] == b"\xff\xd8\xff":
        return True
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return True
    return False


def _operator_attach_public_url(user_id: int, attachment_id: str, stored_path: Path, ext: str) -> str | None:
    try:
        import storage as st
        rel = f"operator/{user_id}/{attachment_id}{ext}"
        public = st.upload_local_file(
            st.BUCKET_UPLOADS,
            stored_path,
            rel,
            content_type=_avatar_mimetype(stored_path.name),
        )
        if st.is_http_url(public):
            return public
    except Exception as exc:
        logger.warning(
            "operator.attach_upload_failed user=%s id=%s err=%s",
            user_id,
            attachment_id,
            str(exc)[:200],
        )
    return None


def _operator_save_attachment(user_id: int, file_storage) -> dict:
    if not file_storage or not file_storage.filename:
        raise ValueError("file required")
    filename = Path(file_storage.filename).name
    ext = Path(filename).suffix.lower()
    if ext not in OPERATOR_ATTACH_ALLOWED:
        raise ValueError(
            f"Unsupported type {ext or '(none)'}. Allowed: {', '.join(sorted(OPERATOR_ATTACH_ALLOWED))}"
        )
    blob = file_storage.read()
    max_bytes = (
        OPERATOR_ATTACH_VIDEO_MAX_BYTES
        if ext in OPERATOR_ATTACH_VIDEO_EXTS
        else OPERATOR_ATTACH_MAX_BYTES
    )
    if len(blob) > max_bytes:
        cap_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"File too large (max {cap_mb} MB)")
    attachment_id = _uuid.uuid4().hex
    user_dir = OPERATOR_ATTACH_DIR / str(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_path = user_dir / f"{attachment_id}{ext}"
    stored_path.write_bytes(blob)

    kind = "file"
    public_url: str | None = None
    if ext in OPERATOR_ATTACH_IMAGE_EXTS:
        if not _operator_attach_image_is_valid(blob):
            stored_path.unlink(missing_ok=True)
            raise ValueError("Invalid image — use JPEG, PNG, or WebP under 5 MB")
        kind = "image"
        public_url = _operator_attach_public_url(user_id, attachment_id, stored_path, ext)
        text = f"[Image attachment: {filename}]"
        if public_url:
            text += f"\npublic_url: {public_url}"
    elif ext in OPERATOR_ATTACH_VIDEO_EXTS:
        kind = "video"
        text = f"[Video reference: {filename}]"
    else:
        try:
            text = _operator_extract_file_text(stored_path, ext)
        except Exception as exc:
            stored_path.unlink(missing_ok=True)
            raise ValueError(str(exc)) from exc

    text = (text or "").strip()[:OPERATOR_ATTACH_MAX_CHARS]
    meta = {
        "attachment_id": attachment_id,
        "filename": filename,
        "ext": ext,
        "kind": kind,
        "char_count": len(text),
        "text": text,
        "user_id": user_id,
        "created_at": int(_time.time()),
    }
    if public_url:
        meta["public_url"] = public_url
    _operator_attach_meta_path(user_id, attachment_id).write_text(
        _json.dumps(meta), encoding="utf-8",
    )
    preview = text[:OPERATOR_ATTACH_PREVIEW_CHARS]
    if len(text) > OPERATOR_ATTACH_PREVIEW_CHARS:
        preview += "…"
    out = {
        "attachment_id": attachment_id,
        "filename": filename,
        "kind": kind,
        "text_preview": preview,
        "char_count": len(text),
    }
    if public_url:
        out["public_url"] = public_url
    return out


def _operator_load_attachment(user_id: int, attachment_id: str) -> dict | None:
    meta_path = _operator_attach_meta_path(user_id, attachment_id)
    if not meta_path.is_file():
        return None
    try:
        meta = _json.loads(meta_path.read_text(encoding="utf-8"))
    except (_json.JSONDecodeError, OSError):
        return None
    if int(meta.get("user_id") or 0) != int(user_id):
        return None
    return meta


def _operator_resolve_attachments(
    body: dict,
    user_id: int,
    ugc_context: dict | None = None,
) -> list[dict]:
    """Merge inline attachments and attachment_ids from execute body / context."""
    resolved: list[dict] = []
    seen: set[str] = set()

    def _add(item: dict) -> None:
        aid = str(item.get("id") or item.get("attachment_id") or "").strip()
        if aid and aid in seen:
            return
        text = (item.get("text") or "").strip()
        filename = (item.get("filename") or "attachment").strip()
        kind = (item.get("kind") or "").strip()
        public_url = (item.get("public_url") or "").strip()
        if aid and (not text or not kind or not public_url):
            loaded = _operator_load_attachment(user_id, aid)
            if loaded:
                text = text or (loaded.get("text") or "").strip()
                filename = loaded.get("filename") or filename
                kind = kind or str(loaded.get("kind") or "").strip()
                public_url = public_url or str(loaded.get("public_url") or "").strip()
        if not text:
            return
        if aid:
            seen.add(aid)
        entry = {
            "id": aid or _uuid.uuid4().hex[:12],
            "filename": filename,
            "text": text[:OPERATOR_ATTACH_MAX_CHARS],
        }
        if kind:
            entry["kind"] = kind
        if public_url:
            entry["public_url"] = public_url
        resolved.append(entry)

    ctx = ugc_context if isinstance(ugc_context, dict) else {}
    for key in ("attachments",):
        raw = body.get(key) or ctx.get(key)
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict):
                    _add(item)
    for key in ("attachment_ids",):
        raw = body.get(key) or ctx.get(key)
        if isinstance(raw, list):
            for aid in raw:
                if isinstance(aid, str) and aid.strip():
                    _add({"attachment_id": aid.strip()})

    return resolved


def _operator_attachment_context_block(attachments: list[dict] | None) -> str:
    if not attachments:
        return ""
    parts = []
    for i, att in enumerate(attachments[:5], 1):
        name = att.get("filename") or f"file_{i}"
        text = (att.get("text") or "").strip()
        if not text:
            continue
        snippet = text[:8000]
        if len(text) > 8000:
            snippet += "\n…[truncated]"
        parts.append(f"--- Attachment {i}: {name} ---\n{snippet}")
    return "\n\n".join(parts)


def _operator_infer_action(
    prompt: str,
    context: dict | None = None,
    attachments: list[dict] | None = None,
) -> tuple[str, dict]:
    text = prompt.strip()
    if not text:
        return "chat", {}
    if _operator_is_small_talk(text):
        return "chat", {}

    lower = text.lower()
    ctx = context if isinstance(context, dict) else {}
    payload: dict = {}
    att_list = attachments if isinstance(attachments, list) else []
    has_attachments = bool(att_list)

    workflow_id_match = re.search(r"workflow\s+#?(\d+)", lower)
    episode_id_match = re.search(r"episode\s+#?(\d+)", lower)
    episode_id = (
        _operator_int(episode_id_match.group(1), 0)
        if episode_id_match
        else _operator_int(ctx.get("episode_id"), 0)
    )

    build_payload = {
        "concept": (ctx.get("concept") or ctx.get("hook") or "").strip() or text,
        "music_selection": ctx.get("music_selection"),
        "reference_media": ctx.get("reference_media"),
        "reference_images": ctx.get("reference_images"),
        "face_reference_media": ctx.get("face_reference_media"),
        "face_reference": ctx.get("face_reference"),
        "face_cutout": ctx.get("face_cutout"),
        "video_model": ctx.get("video_model") or "seedance_2.0_fast",
        "use_native_audio": ctx.get("use_native_audio", True),
        "plan": ctx.get("plan"),
        "avatar_style": ctx.get("avatar_style"),
    }
    _style = str(ctx.get("avatar_style") or "ugc_talking_head")
    for _k, _default in (
        ("duration_s", _ugc_default_duration_s(_style)),
        ("num_sections", 4),
    ):
        _v = ctx.get(_k)
        if _v is not None and _v != "":
            build_payload[_k] = _operator_int(_v, _default)
    if any(k in lower for k in (
        "build it", "build this", "build now", "quick build", "start generation",
    )) and (ctx.get("concept") or ctx.get("hook") or ctx.get("plan")):
        return "ugc_quick_build", build_payload
    if any(k in lower for k in ("go to build", "switch to build", "start build", "quick build")):
        if (ctx.get("concept") or ctx.get("hook") or "").strip():
            return "ugc_quick_build", build_payload
        return "ugc_navigate", {"mode": "build", "message": "Switched to Build mode — add a concept to start."}
    if re.search(
        r"\b(build|make|create|generate|render|produce)\b.*\b(video|ugc|ad|clip)\b",
        lower,
    ) or "build video" in lower or "build my" in lower:
        build_payload["concept"] = (ctx.get("concept") or ctx.get("hook") or text).strip()
        return "ugc_quick_build", build_payload
    if any(k in lower for k in ("go to plan", "switch to plan", "open plan", "storyboard")):
        return "ugc_navigate", {"mode": "plan", "message": "Switched to Plan mode — refine your storyboard."}
    if any(k in lower for k in ("go to ask", "switch to ask", "ideation", "brainstorm")):
        return "ugc_navigate", {"mode": "ask", "message": "Switched to Ask mode — chat about angles and hooks."}
    if "spy" in lower and "competitor" in lower:
        return "ugc_navigate", {"mode": "spy", "path": "/competitor-ads", "message": "Opening competitor ad spy."}
    scraped_id_match = re.search(r"scraped\s+(?:content\s+)?#?(\d+)", lower)
    scraped_id = (
        int(scraped_id_match.group(1)) if scraped_id_match
        else ctx.get("scraped_content_id")
    )
    if scraped_id:
        try:
            scraped_id = int(scraped_id)
        except (TypeError, ValueError):
            scraped_id = None
    if scraped_id and "analyze" in lower:
        return "analyze_scraped", {"scraped_content_id": scraped_id}
    if scraped_id and "remix" in lower:
        return "remix_scraped", {"scraped_content_id": scraped_id}
    if re.search(r"\bscrape\b", lower) and not re.search(
        r"\bcompetitor\b|\bspy\b|\bad\s+spy\b", lower,
    ):
        kw_match = re.search(
            r"scrape\s+(?:instagram\s+)?(?:for\s+)?(.+?)(?:\s+on\s+instagram|\s+reels?|\s*$)",
            lower,
        )
        keywords = []
        if kw_match:
            keywords = [kw_match.group(1).strip()]
        elif ctx.get("concept"):
            keywords = [str(ctx.get("concept"))[:80].strip()]
        return "scrape_content", {
            "keywords": keywords,
            "platform": "instagram",
            "client_id": ctx.get("client_id"),
            "limit": 8,
        }
    if any(k in lower for k in ("list scraped", "scraped content", "viral posts")):
        return "list_scraped_content", {"client_id": ctx.get("client_id"), "limit": 15}
    if any(k in lower for k in ("content scraper", "viral scraper", "organic scraper")):
        if "scrape" not in lower:
            return "ugc_navigate", {
                "path": "/content-scraper",
                "message": "Opening Infinite UGC Content Scraper.",
            }
    if "remix" in lower and "scraped" in lower and scraped_id:
        return "remix_scraped", {"scraped_content_id": scraped_id}
    if "remix" in lower and ("ad" in lower or "competitor" in lower or "winning" in lower):
        return "spy_remix", {"competitor_ad_id": ctx.get("competitor_ad_id")}
    if "score" in lower and ("creative" in lower or "concept" in lower or "script" in lower):
        return "creative_score", {
            "hook": ctx.get("hook") or ctx.get("concept") or text,
            "script": ctx.get("script") or "",
            "angle": ctx.get("angle") or "",
        }
    if "post" in lower and ("prod" in lower or "production" in lower):
        return "post_prod_pack", {"episode_id": episode_id, "concept": ctx.get("concept")}
    if "one brief" in lower or "one-brief" in lower or ("url" in lower and "brief" in lower):
        return "one_brief_v2", {"url": ctx.get("url") or text, "client_id": ctx.get("client_id")}
    if "credit" in lower or "usage" in lower or "billing" in lower:
        return "check_credits", {}
    winning_id_match = re.search(r"winning\s+ad\s+#?(\d+)", lower)
    if winning_id_match and any(k in lower for k in ("spin", "variant", "remix")):
        return "spin_variants_from_winning", {
            "winning_ad_id": int(winning_id_match.group(1)),
            "count": 10,
            "auto_generate": "auto" in lower or "create" in lower,
        }
    if any(k in lower for k in ("winning ad", "winning ads", "best content")):
        if any(k in lower for k in ("spin", "variant", "remix", "make variants")):
            wid = ctx.get("winning_ad_id")
            if wid:
                return "spin_variants_from_winning", {
                    "winning_ad_id": int(wid),
                    "count": int(ctx.get("count") or 10),
                }
            return "list_winning_ads", {"limit": 5}
        if "mark" in lower or "save" in lower:
            return "mark_winning", {
                "episode_id": ctx.get("episode_id"),
                "creative_id": ctx.get("creative_id"),
                "hook": ctx.get("hook") or ctx.get("concept"),
                "script": ctx.get("script"),
            }
        return "list_winning_ads", {"limit": 10}
    if "list episode" in lower or "show episodes" in lower or "recent episodes" in lower:
        return "list_episodes", {"limit": 10}
    if episode_id and re.search(r"\b(generate|render|produce|run)\b", lower):
        if not re.search(r"\b(ideas?|hooks?|script|plan|workflow)\b", lower):
            return "generate_episode", {
                "episode_id": episode_id,
                "force_generate": "force" in lower,
            }
    if re.search(r"\bgenerate\s+episode\b", lower) and episode_id_match:
        return "generate_episode", {
            "episode_id": int(episode_id_match.group(1)),
            "force_generate": "force" in lower,
        }
    if episode_id and any(k in lower for k in ("mark redo", "needs redo", "redo this")):
        return "mark_episode_redo", {"episode_id": episode_id, "needs_redo": True}
    if episode_id and "approve render" in lower:
        return "approve_episode_render", {"episode_id": episode_id}
    if re.search(r"\b(create|start)\b.*\bepisode\b", lower) and (
        ctx.get("concept") or ctx.get("hook")
    ):
        return "create_episode_from_concept", {
            "concept": (ctx.get("concept") or ctx.get("hook") or text).strip(),
            "auto_generate": True,
        }
    if any(k in lower for k in (
        "autonomy mode", "studio settings", "get settings", "read settings", "my settings",
    )):
        if any(k in lower for k in ("set", "change", "update", "enable", "disable")):
            mode_match = re.search(r"\b(manual|hitl|autonomous)\b", lower)
            if mode_match:
                return "set_setting", {"key": "autonomy_mode", "value": mode_match.group(1)}
            if "auto publish" in lower or "auto_publish" in lower:
                val = "1" if any(k in lower for k in ("enable", "on", "true")) else "0"
                return "set_setting", {"key": "auto_publish", "value": val}
        return "get_settings", {"client_id": ctx.get("client_id")}
    if any(k in lower for k in ("publish queue", "pending publish", "awaiting publish")):
        return "list_pending_publish", {"limit": 20}
    if episode_id and any(k in lower for k in ("approve publish", "publish approve", "approve for publish")):
        return "approve_episode_publish", {"episode_id": episode_id}
    pub_match = re.search(r"approve\s+publish\s+(?:for\s+)?episode\s+#?(\d+)", lower)
    if pub_match:
        return "approve_episode_publish", {"episode_id": int(pub_match.group(1))}
    if any(k in lower for k in ("list characters", "show cast", "my characters", "cast list")):
        return "list_characters", {"client_id": ctx.get("client_id")}
    if "create character" in lower or "add character" in lower or "new cast member" in lower:
        return "create_character", {
            "name": (ctx.get("concept") or "New Character")[:80],
            "client_id": ctx.get("client_id"),
        }
    char_update = re.search(r"update\s+character\s+#?(\d+)", lower)
    if char_update:
        return "update_character", {"character_id": int(char_update.group(1))}
    if any(k in lower for k in ("list clients", "list brands", "my brands", "brand workspaces")):
        return "list_clients", {}
    client_match = re.search(r"client\s+#?(\d+)", lower)
    if client_match and any(k in lower for k in ("get client", "client config", "brand config")):
        return "get_client", {"client_id": int(client_match.group(1))}
    if any(k in lower for k in ("library images", "media library", "list library")):
        return "list_library_images", {"query": ctx.get("concept") or ""}
    if any(k in lower for k in ("dubbing jobs", "list dubbing")):
        return "list_dubbing_jobs", {"creative_id": ctx.get("creative_id")}
    if "start dubbing" in lower or "dub to" in lower or "translate video to" in lower:
        lang_match = re.search(r"(?:to|into)\s+([a-z]{2}(?:-[a-z]{2})?)", lower)
        return "start_dubbing", {
            "creative_id": ctx.get("creative_id"),
            "target_lang": lang_match.group(1) if lang_match else "es",
        }
    if any(k in lower for k in ("ugc batch", "batch variations", "spin batch")):
        return "create_ugc_batch", {
            "concept": ctx.get("concept") or ctx.get("hook"),
            "variations_per_idea": int(ctx.get("count") or 10),
        }
    url_match = re.search(r"https?://\S+", text)
    if url_match and any(k in lower for k in ("url to ad", "url-to-ad", "product url", "analyze url")):
        return "url_to_ad_generate", {"url": url_match.group(0).rstrip(".,)")}
    if any(k in lower for k in ("team approval", "pending approval", "approve creative")):
        if "approve" in lower or "reject" in lower:
            appr_match = re.search(r"approval\s+#?(\d+)", lower)
            if appr_match:
                status = "rejected" if "reject" in lower else "approved"
                return "approve_team_item", {
                    "approval_id": int(appr_match.group(1)),
                    "status": status,
                }
        return "list_pending_approvals", {}
    if any(k in lower for k in ("list webhooks", "my webhooks")):
        return "list_webhooks", {}
    if scraped_id and any(k in lower for k in ("delete scraped", "remove scraped")):
        return "delete_scraped_content", {"scraped_content_id": scraped_id}
    if any(k in lower for k in ("analytics summary", "usage stats", "dashboard stats")):
        return "get_analytics_summary", {"days": 30}
    slide_count_match = re.search(r"\b(\d+)\s*[- ]?\s*slide", lower)
    slide_count = (
        int(slide_count_match.group(1))
        if slide_count_match
        else _operator_int(ctx.get("slide_count"), 5)
    )
    if re.search(r"\b(slideshow|photo\s+slideshow|carousel\s+slides?)\b", lower) and any(
        k in lower
        for k in ("make", "create", "generate", "build", "want", "need", "give me")
    ):
        platform = "tiktok" if "tiktok" in lower else "ig_carousel"
        if any(k in lower for k in ("ig carousel", "instagram carousel", "4:5", "4x5")):
            platform = "ig_carousel"
        return "create_slideshow", {
            "concept": (ctx.get("concept") or ctx.get("hook") or text).strip(),
            "slide_count": slide_count,
            "platform": ctx.get("platform") or platform,
            "reference_image_url": ctx.get("reference_image_url"),
            "face_reference_media": ctx.get("face_reference_media"),
            "face_reference": ctx.get("face_reference"),
            "face_cutout": ctx.get("face_cutout"),
            "reference_avatars": ctx.get("reference_avatars"),
            "reference_media": ctx.get("reference_media"),
            "avatar_id": ctx.get("avatar_id"),
            "actor_id": ctx.get("actor_id"),
            "name": ctx.get("slideshow_name"),
        }
    if any(k in lower for k in ("list sequences", "my sequences", "story sequences")):
        return "list_sequences", {}
    seq_match = re.search(r"sequence\s+#?(\d+)", lower)
    if seq_match and any(k in lower for k in ("generate images", "run sequence")):
        return "run_sequence", {"sequence_id": int(seq_match.group(1))}
    if any(k in lower for k in ("list pipelines", "workflow builder", "saved pipelines")):
        return "list_pipelines", {}
    if any(k in lower for k in ("create pipeline from brief", "pipeline from brief")) and has_attachments:
        return "create_pipeline_from_brief", {"attachments": att_list, "prompt": text}
    if any(k in lower for k in ("create pipeline from studio", "pipeline from studio", "save pipeline from this studio")):
        return "create_pipeline_from_studio", {
            "concept": ctx.get("concept") or "",
            "sections": (ctx.get("plan") or {}).get("sections") if isinstance(ctx.get("plan"), dict) else None,
            "music_selection": ctx.get("music_selection"),
            "avatar_style": ctx.get("avatar_style"),
            "auto_edit": ctx.get("auto_edit", True),
            "num_sections": ctx.get("num_sections"),
            "name": f"{(ctx.get('concept') or 'Studio').strip()[:64]} Pipeline",
        }
    pipe_match = re.search(r"pipeline\s+#?(\d+)", lower)
    if pipe_match and "run" in lower:
        return "run_pipeline", {"pipeline_id": int(pipe_match.group(1))}
    if any(k in lower for k in ("list seedance format", "seedance formats", "ugc formats", "motion formats")):
        return "list_seedance_formats", {}
    if any(k in lower for k in ("get seedance format", "show seedance format", "format details")):
        fmt_match = re.search(r"(user_format:\d+|builtin:[a-z0-9_]+)", text, re.I)
        return "get_seedance_format", {
            "format_id": fmt_match.group(1) if fmt_match else ctx.get("seedance_style_id"),
        }
    if any(k in lower for k in (
        "create seedance format", "new seedance format", "create ugc format",
        "new motion format", "create a format for", "build a format for",
    )) or (
        re.search(r"\b(create|build|make|design)\b.*\b(format|capture style)\b", lower)
        and any(k in lower for k in ("seedance", "dashboard", "mount", "tripod", "vehicle", "mirror"))
    ):
        name_hint = re.sub(
            r"^(create|build|make|design)\s+(a\s+)?(seedance\s+)?(ugc\s+)?(motion\s+)?format\s+(for\s+)?",
            "",
            text,
            flags=re.I,
        ).strip()[:80]
        return "create_seedance_format", {
            "prompt": text,
            "name": (name_hint or "Custom Seedance Format").title(),
            "description": text[:500],
        }
    if any(k in lower for k in ("fork seedance format", "duplicate seedance format", "copy seedance format")):
        fmt_match = re.search(r"(user_format:\d+|builtin:[a-z0-9_]+)", text, re.I)
        return "fork_seedance_format", {
            "source_format_id": fmt_match.group(1) if fmt_match else ctx.get("seedance_style_id"),
        }
    if "delete seedance format" in lower or "remove seedance format" in lower:
        fmt_match = re.search(r"(user_format:\d+)", text, re.I)
        return "delete_seedance_format", {
            "format_id": fmt_match.group(1) if fmt_match else ctx.get("seedance_style_id"),
        }
    if any(k in lower for k in ("preview seedance format", "preview format prompt", "preview motion format")):
        fmt_match = re.search(r"(user_format:\d+|builtin:[a-z0-9_]+)", text, re.I)
        return "preview_seedance_format", {
            "format_id": fmt_match.group(1) if fmt_match else ctx.get("seedance_style_id"),
        }
    if any(k in lower for k in ("apply seedance format", "use seedance format")):
        fmt_match = re.search(r"(user_format:\d+|builtin:[a-z0-9_]+)", text, re.I)
        return "apply_seedance_format", {
            "format_id": fmt_match.group(1) if fmt_match else ctx.get("seedance_style_id"),
        }
    if any(k in lower for k in ("list seedance styles", "seedance styles")):
        return "list_seedance_styles", {}
    if any(k in lower for k in ("create seedance style", "save seedance style")):
        return "create_seedance_style", {
            "name": f"{(ctx.get('concept') or 'Custom').strip()[:40]} Style".strip(),
            "description": (ctx.get("concept") or text)[:260],
            "clip_duration_s": min(15, max(4, _operator_int(ctx.get("duration_s"), 15))),
            "walking": True,
            "camera_lift_s1": True,
        }
    if any(k in lower for k in ("fork seedance style", "duplicate seedance style")):
        sid = str(ctx.get("seedance_style_id") or "walking_selfie_default")
        return "fork_seedance_style", {"source_style_id": sid}
    if any(k in lower for k in ("caption styles", "subtitle styles", "list captions")):
        return "list_caption_styles", {}
    if any(k in lower for k in ("export jobs", "list exports")):
        return "list_export_jobs", {"creative_id": ctx.get("creative_id")}
    if episode_id and any(k in lower for k in ("editor state", "video editor", "edit episode")):
        return "get_episode_editor_state", {"episode_id": episode_id}
    if any(k in lower for k in ("audit log", "audit events", "activity log")):
        return "list_audit_events", {"limit": 30}
    if client_match and "white label" in lower:
        return "get_white_label", {"client_id": int(client_match.group(1))}
    if any(k in lower for k in ("list users", "all users")) and "admin" in lower:
        return "list_users", {"limit": 50}
    _nav_routes = (
        (("workflow", "workflows"), "/workflows"),
        (("winning ad", "winning ads"), "/winning-ads"),
        (("url to ad", "url-to-ad"), "/url-to-ad"),
        (("competitor", "ad spy", "spy ads"), "/competitor-ads"),
        (("analytics",), "/analytics"),
        (("client", "brand"), "/clients"),
        (("settings",), "/settings"),
        (("episode",), "/episodes"),
        (("content library", "library"), "/library"),
        (("hook generator",), "/hook-generator"),
        (("publish queue",), "/publish-queue"),
        (("dubbing",), "/dubbing"),
        (("team approval",), "/team-approvals"),
        (("webhook",), "/webhooks"),
        (("audit",), "/audit-log"),
        (("export",), "/export"),
        (("sequence",), "/sequences"),
        (("caption",), "/captions"),
        (("video editor", "editor"), "/editor"),
    )
    if any(k in lower for k in ("go to", "open", "navigate", "take me", "show me")):
        for hints, path in _nav_routes:
            if any(h in lower for h in hints):
                return "ugc_navigate", {"path": path, "message": f"Opening {path}."}

    if "list" in lower and ("schedule" in lower or "schedules" in lower or "cron" in lower):
        return "list_schedules", {}
    if ("run now" in lower or "run schedule" in lower) and "schedule" in lower:
        sid_match = re.search(r"schedule\s+#?(\d+)", lower)
        if sid_match:
            return "run_schedule_now", {"schedule_id": int(sid_match.group(1))}
    if ("delete" in lower or "remove" in lower) and "schedule" in lower:
        sid_match = re.search(r"schedule\s+#?(\d+)", lower)
        if sid_match:
            return "delete_schedule", {"schedule_id": int(sid_match.group(1))}
    if any(k in lower for k in ("schedule workflow", "schedule a workflow", "run workflow every")):
        wf_match = re.search(r"workflow\s+#?(\d+)", lower)
        payload = {"name": "Scheduled workflow run", "schedule_kind": "weekly", "action_type": "workflow"}
        if wf_match:
            payload["action"] = {"workflow_id": int(wf_match.group(1))}
        wd_match = re.search(
            r"every\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)", lower,
        )
        if wd_match:
            payload["weekday"] = _WEEKDAY_NAMES.get(wd_match.group(1), 0)
        time_match = re.search(r"at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lower)
        if time_match:
            h = int(time_match.group(1))
            if time_match.group(3) == "pm" and h < 12:
                h += 12
            if time_match.group(3) == "am" and h == 12:
                h = 0
            payload["run_at_hour"] = h
            if time_match.group(2):
                payload["run_at_minute"] = int(time_match.group(2))
        return "create_schedule", payload
    if re.search(r"\bevery\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lower):
        wd_match = re.search(
            r"every\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)", lower,
        )
        payload = {
            "name": "Weekly schedule",
            "schedule_kind": "weekly",
            "weekday": _WEEKDAY_NAMES.get(wd_match.group(1), 0) if wd_match else 0,
            "action_type": "operator",
            "action": {"action": "spin_variants_from_winning", "input": {"count": 10}},
        }
        time_match = re.search(r"at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lower)
        if time_match:
            h = int(time_match.group(1))
            if time_match.group(3) == "pm" and h < 12:
                h += 12
            if time_match.group(3) == "am" and h == 12:
                h = 0
            payload["run_at_hour"] = h
            if time_match.group(2):
                payload["run_at_minute"] = int(time_match.group(2))
        return "create_schedule", payload
    if "daily at" in lower or re.search(r"\bdaily\b.*\bat\s+\d", lower):
        payload = {
            "name": "Daily schedule",
            "schedule_kind": "daily",
            "action_type": "operator",
            "action": {"action": "ugc_generate_ideas", "input": {"count": 5}},
        }
        time_match = re.search(r"at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lower)
        if time_match:
            h = int(time_match.group(1))
            if time_match.group(3) == "pm" and h < 12:
                h += 12
            if time_match.group(3) == "am" and h == 12:
                h = 0
            payload["run_at_hour"] = h
            if time_match.group(2):
                payload["run_at_minute"] = int(time_match.group(2))
        return "create_schedule", payload
    if "create schedule" in lower or "new schedule" in lower or "schedule daily" in lower:
        return "create_schedule", {"name": "New schedule", "schedule_kind": "daily"}

    if has_attachments:
        att_payload = {"attachments": att_list, "prompt": text}
        if re.search(
            r"(create|build|make)\s+(a\s+)?workflow|workflow\s+from|from\s+(the\s+)?(brief|attachment|file)",
            lower,
        ):
            return "create_workflow_from_brief", att_payload
        if any(k in lower for k in ("analyze", "review", "summarize", "read my", "attached brief")):
            return "analyze_attachments", att_payload

    if any(k in lower for k in ("workflow template", "workflow templates", "list templates")):
        return "list_workflow_templates", {}
    if "list content format" in lower or "content formats" in lower:
        return "list_content_formats", {}
    if "list formats" in lower:
        return "list_seedance_formats", {}
    if "apply format" in lower or "use format" in lower or "content format" in lower:
        fmt_match = re.search(
            r"(testimonial_3clip|curiosity_product|problem_solution|testimonial|curiosity|problem.solution)",
            lower,
        )
        fmt_id = None
        if fmt_match:
            token = fmt_match.group(1).replace(" ", "_").replace(".", "_")
            alias = {
                "testimonial": "testimonial_3clip",
                "curiosity": "curiosity_product",
                "problem_solution": "problem_solution",
            }
            fmt_id = alias.get(token, token)
        return "apply_content_format", {"format_id": fmt_id or "testimonial_3clip"}

    if "list workflow" in lower or "show workflows" in lower or "my workflows" in lower:
        return "list_workflows", {"studio": ctx.get("studio") or "ugc"}
    if ("run workflow" in lower or "execute workflow" in lower) and workflow_id_match:
        return "run_workflow", {
            "workflow_id": int(workflow_id_match.group(1)),
            "auto_generate": True,
            "concept": (ctx.get("concept") or "").strip() or None,
        }
    if "run pipeline" in lower or "autopilot" in lower or "full pipeline" in lower:
        return "ugc_run_pipeline", {
            "concept": (ctx.get("concept") or ctx.get("hook") or text).strip(),
            "plan": ctx.get("plan"),
            "auto_generate": True,
        }
    if ("inspect episode" in lower or "episode status" in lower) and episode_id:
        return "inspect_episode", {"episode_id": episode_id}

    tpl_match = re.search(
        r"(ugc_quick_launch|hook_lab|testimonial_ugc|quick launch|hook lab|testimonial)",
        lower,
    )
    if tpl_match and any(k in lower for k in ("from template", "use template", "template")):
        token = tpl_match.group(1).replace(" ", "_")
        alias = {
            "quick_launch": "ugc_quick_launch",
            "hook_lab": "hook_lab",
            "testimonial": "testimonial_ugc",
        }
        tid = alias.get(token, token)
        return "create_workflow_from_template", {
            "template_id": tid,
            "name": (ctx.get("concept") or "Workflow from template")[:80],
            "client_id": ctx.get("client_id"),
            "concept": ctx.get("concept") or "",
        }
    if any(k in lower for k in (
        "testimonial workflow", "testimonial style", "build a testimonial",
        "testimonial ugc",
    )):
        return "create_workflow_from_template", {
            "template_id": "testimonial_ugc",
            "name": "Testimonial UGC Workflow",
            "concept": ctx.get("concept") or "",
            "client_id": ctx.get("client_id"),
        }
    if any(k in lower for k in ("build a workflow", "build workflow", "make a workflow", "new workflow")):
        if has_attachments:
            return "create_workflow_from_brief", {
                "attachments": att_list,
                "prompt": text,
            }
        concept = (ctx.get("concept") or text).strip()
        return "create_workflow", {
            "name": "Operator Workflow",
            "studio": ctx.get("studio") or "ugc",
            "concept": concept,
        }
    if "create workflow" in lower or "create a workflow" in lower:
        if has_attachments:
            return "create_workflow_from_brief", {
                "attachments": att_list,
                "prompt": text,
            }
        concept = (ctx.get("concept") or text).strip()
        return "create_workflow", {
            "name": "Operator Workflow",
            "studio": ctx.get("studio") or "ugc",
            "concept": concept,
        }
    if "generate script" in lower or lower.startswith("script:"):
        return "generate_script", {"concept": (ctx.get("concept") or text).strip()}
    if "create plan" in lower or "storyboard plan" in lower or ("plan" in lower and "generate" in lower):
        return "ugc_create_plan", {}
    if re.search(r"\b(generate|make|write|need|give)\b.*\bhooks?\b", lower) or "generate hooks" in lower:
        return "generate_hooks", {"concept": (ctx.get("concept") or ctx.get("hook") or text).strip(), "n": 5}
    if re.search(r"\b(generate|brainstorm|suggest)\b.*\bideas?\b", lower) or "ideas for" in lower:
        prompt_text = (ctx.get("concept") or text).strip()
        return "ugc_generate_ideas", {"prompt": prompt_text, "count": 5}
    if (ctx.get("concept") or ctx.get("hook")) and re.search(
        r"\b(build|render|produce|make)\b", lower,
    ) and not re.search(r"\b(workflow|ideas?|hooks?)\b", lower):
        return "ugc_quick_build", build_payload
    return "chat", {}


def _operator_action_list_workflows(payload: dict) -> dict:
    studio = (payload.get("studio") or "").strip() or None
    limit = max(1, min(int(payload.get("limit", 25)), 100))
    return {"workflows": db.list_workflows(studio)[:limit]}


def _operator_action_create_workflow(payload: dict) -> dict:
    name = (payload.get("name") or "Operator Workflow").strip()
    studio = (payload.get("studio") or "ugc").strip()
    config = payload.get("config")
    if not isinstance(config, dict):
        concept = (payload.get("concept") or "").strip()
        config = {
            "concept": concept,
            "target_seconds": int(payload.get("target_seconds", 20)),
            "ai_model": payload.get("ai_model") or "kling_v3",
            "output_format": payload.get("output_format") or "tiktok",
        }
    wid = db.create_workflow(
        name=name,
        studio=studio,
        config=config,
        steps=payload.get("steps") or [],
        description=(payload.get("description") or "").strip(),
        preset_id=payload.get("preset_id"),
    )
    return {"workflow": db.get_workflow(wid)}


def _operator_action_run_workflow(payload: dict) -> dict:
    wid = int(payload.get("workflow_id", 0))
    w = db.get_workflow(wid)
    if not w:
        raise ValueError("workflow not found")
    cfg = dict(w["config"])
    concept = (payload.get("concept") or "").strip()
    if concept:
        cfg["concept"] = concept
    cfg = _apply_workflow_steps(cfg, w.get("steps") or [])
    title = (payload.get("title") or w["name"]).strip()
    if cfg.get("_title_prefix") and not payload.get("title"):
        title = f"{cfg['_title_prefix']} · {title}"
    cfg.pop("_title_prefix", None)

    run_id = db.create_workflow_run(
        workflow_id=wid,
        input_payload={"operator": True, "payload": payload},
    )
    eid = db.create_episode(title, cfg)
    with db.conn() as c:
        c.execute("UPDATE episodes SET workflow_id=? WHERE id=?", (wid, eid))
    db.increment_workflow_usage(wid)
    auto_generate = bool(payload.get("auto_generate", True))
    if auto_generate:
        _run_episode_generation_async(eid)
    db.finish_workflow_run(
        run_id=run_id,
        status="done",
        output_payload={"episode_id": eid, "title": title},
        episode_id=eid,
    )
    return {"episode_id": eid, "title": title, "workflow_run_id": run_id}


def _operator_action_inspect_episode(payload: dict) -> dict:
    eid = int(payload.get("episode_id", 0))
    ep = db.get_episode(eid)
    if not ep:
        raise ValueError("episode not found")
    jobs = db.episode_jobs(eid)
    return {"episode": ep, "jobs": jobs}


def _operator_action_generate_script(payload: dict) -> dict:
    concept = (payload.get("concept") or "").strip()
    if not concept:
        raise ValueError("concept required")
    from script_generator import generate_script

    config = generate_script(
        concept,
        payload.get("characters"),
        humanize=_resolve_humanize_flag(payload),
    )
    config["ai_model"] = payload.get("ai_model") or "kling_v3"
    config["output_format"] = payload.get("output_format") or "tiktok"
    ms = payload.get("music_selection")
    if isinstance(ms, dict) and ms:
        config["music_selection"] = ms
    title = str(config.get("title") or concept)
    eid = db.create_episode(title, config)
    if payload.get("auto_generate"):
        _run_episode_generation_async(eid)
    return {"episode_id": eid, "title": title, "config": config}


def _operator_action_generate_hooks(payload: dict) -> dict:
    concept = (payload.get("concept") or "").strip()
    n = max(1, min(int(payload.get("n", 5)), 8))
    if not concept:
        raise ValueError("concept required")
    from script_generator import call_llm, llm_available
    import prompt_kb
    from virality_scoring.hooks import score_hooks_with_llm

    if not llm_available():
        raise ValueError("LLM not available")

    studio = str(payload.get("studio") or "ugc")
    client_id = payload.get("client_id")
    if client_id is not None:
        try:
            client_id = int(client_id)
        except (TypeError, ValueError):
            client_id = None

    ctx = prompt_kb.system_context_for(studio, max_chars=4000)
    feedback = prompt_kb.feedback_learnings_block(max_chars=600)
    prompt = (
        f"{ctx}\n\n{feedback}\n\n"
        f"You are a viral hook writer. Generate {n} distinct opening hooks "
        f"for this concept (each one 8-15 words, no preamble):\n\n"
        f"CONCEPT: {concept}\n\n"
        f"Return ONLY a JSON array of strings. Example: [\"hook 1\", \"hook 2\"]"
    )
    raw = call_llm(
        [{"role": "user", "content": prompt}],
        json_mode=False,
        temperature=0.95,
        max_tokens=600,
    )
    m = re.search(r'\[.*\]', raw, re.DOTALL)
    hooks = _json.loads(m.group(0)) if m else []
    hooks = [str(h).strip().strip('"').strip("'") for h in hooks[:n] if str(h).strip()]

    variants = score_hooks_with_llm(
        hooks,
        concept=concept,
        studio=studio,
        threshold=_virality_threshold(),
        client_id=client_id,
    )
    return {"variants": variants}


def _operator_action_generate_ideas(payload: dict) -> dict:
    prompt = (payload.get("prompt") or payload.get("concept") or "").strip()
    count = max(1, min(int(payload.get("count", 5)), 12))
    if not prompt:
        raise ValueError("prompt required")
    ideas = _ugc_studio_generate_ideas(prompt, count, niche=str(payload.get("niche") or ""))
    return {"ideas": ideas}


def _operator_action_ugc_generate_ideas(payload: dict) -> dict:
    prompt = (payload.get("prompt") or payload.get("concept") or "").strip()
    count = max(1, min(int(payload.get("count", 5)), 20))
    if not prompt:
        raise ValueError("prompt or concept required")
    ideas = _ugc_studio_generate_ideas(prompt, count, niche=str(payload.get("niche") or ""))
    return {"ideas": ideas, "studio_mode": "ask"}


def _operator_action_ugc_create_plan(payload: dict) -> dict:
    idea = payload.get("idea")
    if not isinstance(idea, dict) or not idea:
        concept = (payload.get("concept") or "").strip()
        if not concept:
            raise ValueError("idea or concept required")
        idea = {
            "id": _uuid.uuid4().hex[:8],
            "title": (payload.get("title") or "Untitled").strip(),
            "hook": (payload.get("hook") or concept[:80]).strip(),
            "angle": (payload.get("angle") or "general").strip(),
            "description": concept,
        }
    plan = _ugc_studio_create_plan(
        idea,
        num_sections=_operator_payload_int(payload, "num_sections", 4),
        avatar_style=str(payload.get("avatar_style") or "ugc_talking_head"),
        duration_s=_operator_payload_int(
            payload,
            "duration_s",
            _ugc_default_duration_s(str(payload.get("avatar_style") or "ugc_talking_head")),
        ),
    )
    return {
        "plan": plan,
        "navigate": {"mode": "plan", "message": f"Plan ready: {plan.get('title', 'Untitled')}"},
    }


def _operator_action_ugc_run_pipeline(payload: dict) -> dict:
    """Autonomous chain: concept/plan → episode with generation."""
    plan = payload.get("plan")
    concept = (payload.get("concept") or "").strip()
    if isinstance(plan, dict) and plan:
        concept = concept or (plan.get("title") or plan.get("hook") or "").strip()
        hook = (plan.get("hook") or concept[:80]).strip()
        angle = str(plan.get("angle") or "general")
    else:
        hook = (payload.get("hook") or concept[:80]).strip()
        angle = str(payload.get("angle") or "general")
    if not concept:
        raise ValueError("concept or plan required")
    from script_generator import generate_script

    config = generate_script(
        concept,
        payload.get("characters"),
        humanize=_resolve_humanize_flag(payload),
    )
    config["ai_model"] = payload.get("ai_model") or "kling_v3"
    config["output_format"] = payload.get("output_format") or "tiktok"
    config["concept"] = concept
    config["hook"] = hook
    config["angle"] = angle
    if isinstance(plan, dict) and plan.get("sections"):
        config["ugc_plan"] = plan
    ms = payload.get("music_selection")
    if isinstance(ms, dict) and ms:
        config["music_selection"] = ms
    title = str(config.get("title") or concept)
    eid = db.create_episode(title, config)
    auto_generate = bool(payload.get("auto_generate", True))
    if auto_generate:
        _run_episode_generation_async(eid)
    return {
        "episode_id": eid,
        "title": title,
        "auto_generate": auto_generate,
        "navigate": {
            "path": f"/episodes/{eid}",
            "mode": "build",
            "message": f"Autopilot started generation for “{title}”.",
        },
    }


def _operator_ugc_build_kwargs(payload: dict) -> tuple[str, dict]:
    concept = (payload.get("concept") or "").strip()
    if not concept:
        raise ValueError("concept required — set a brief in Build or Ask mode first")
    avatar_style = payload.get("avatar_style") or "ugc_talking_head"
    duration_s = _operator_payload_int(
        payload,
        "duration_s",
        _ugc_default_duration_s(avatar_style),
    )
    seedance_style_id = (payload.get("seedance_style_id") or payload.get("content_format") or "").strip() or None
    return concept, {
        "avatar_style": avatar_style,
        "duration_s": duration_s,
        "num_sections": _ugc_resolve_num_sections(
            avatar_style,
            duration_s,
            _operator_payload_int(payload, "num_sections", 4),
            seedance_style_id=seedance_style_id,
        ),
        "music_selection": payload.get("music_selection"),
        "video_model": payload.get("video_model") or "seedance_2.0_fast",
        "image_model": payload.get("image_model") or "gpt_image_2",
        "voice_model": payload.get("voice_model") or "native",
        "use_native_audio": payload.get("use_native_audio", True),
        "skip_image_gen": payload.get("skip_image_gen"),
        "reference_media": payload.get("reference_media"),
        "reference_images": payload.get("reference_images"),
        "face_reference_media": payload.get("face_reference_media"),
        "face_reference": payload.get("face_reference"),
        "face_cutout": payload.get("face_cutout"),
        "auto_face_cutout": _ugc_studio_bool_flag(
            payload.get("auto_face_cutout"), default=True
        ),
        "plan": payload.get("plan"),
        "seedance_style_id": seedance_style_id,
        "anchor_video_ref": payload.get("anchor_video_ref", True),
        "aspect_ratio": _ugc_video_aspect_ratio(
            payload.get("aspect_ratio") or payload.get("format")
        ),
    }


def _operator_start_ugc_build_thread(
    uid: int,
    concept: str,
    build_kwargs: dict,
    *,
    operator_run_id: int | None = None,
    operator_action_name: str = "ugc_start_build",
) -> None:
    def _worker() -> None:
        import auth as _auth
        _auth.set_current_user(uid)
        try:
            build_result = _ugc_studio_execute_build(concept, **build_kwargs)
            if operator_run_id and isinstance(build_result, dict):
                eid = build_result.get("episode_id")
                st = (build_result.get("status") or "done").strip().lower()
                result_payload = {
                    "episode_id": eid,
                    "status": st,
                    "message": f"Build finished — episode #{eid} ({st}).",
                    "build_in_progress": False,
                }
                run_status = "done" if st == "done" else "failed"
                try:
                    db.update_operator_run(
                        operator_run_id,
                        status=run_status,
                        result=result_payload,
                    )
                    db.log_operator_action(
                        operator_run_id,
                        action_name=operator_action_name,
                        action_status=run_status,
                        action_output=result_payload,
                        requires_approval=False,
                        approved=False,
                    )
                    if eid and st == "done":
                        _notify(
                            uid,
                            "operator.done",
                            f"UGC build ready — episode #{eid}",
                            {
                                "run_id": operator_run_id,
                                "episode_id": eid,
                                "action": operator_action_name,
                            },
                        )
                except Exception:
                    pass
        except Exception as exc:
            err = str(exc)
            print(f"[operator_ugc_build] failed: {err}")
            if operator_run_id:
                try:
                    db.update_operator_run(operator_run_id, status="failed", error=err)
                    db.log_operator_action(
                        operator_run_id,
                        action_name=operator_action_name,
                        action_status="failed",
                        action_input={"concept": concept, **build_kwargs},
                        error=err,
                        requires_approval=False,
                        approved=False,
                    )
                    _notify(
                        uid,
                        "operator.failed",
                        f"Operator {operator_action_name} failed (run #{operator_run_id})",
                        {"run_id": operator_run_id, "action": operator_action_name, "error": err[:500]},
                    )
                except Exception:
                    pass

    threading.Thread(target=_worker, daemon=True).start()


def _operator_action_ugc_start_build(payload: dict) -> dict:
    concept, build_kwargs = _operator_ugc_build_kwargs(payload)
    _operator_start_ugc_build_thread(
        g.user_id,
        concept,
        build_kwargs,
        operator_run_id=int(payload.get("operator_run_id") or 0) or None,
        operator_action_name="ugc_start_build",
    )
    return {
        "message": (
            f"Building video from your concept ({build_kwargs['num_sections']} sections, "
            f"{build_kwargs['video_model']})."
        ),
        "concept": concept,
        "build_in_progress": True,
        "auto_generate": True,
        "navigate": {
            "mode": "build",
            "message": "Build started — open Build output or Episodes for progress.",
        },
        "avatar_style": build_kwargs["avatar_style"],
        "duration_s": build_kwargs["duration_s"],
        "num_sections": build_kwargs["num_sections"],
    }


def _operator_action_ugc_quick_build(payload: dict) -> dict:
    """Same as ugc_start_build — POST /api/ugc_studio/quick_build equivalent."""
    return _operator_action_ugc_start_build(payload)


def _operator_action_generate_episode(payload: dict) -> dict:
    eid = int(payload.get("episode_id") or 0)
    if not eid:
        raise ValueError("episode_id required")
    ep = db.get_episode(eid)
    if not ep:
        raise ValueError("episode not found")
    ok, msg, code = _preflight_generation()
    if not ok:
        raise ValueError(msg)
    force_generate = bool(payload.get("force_generate"))
    allowed, msg, _code = _gate_auto_generate(ep, OPERATOR_AUTONOMY, force_generate=force_generate)
    if not allowed and not force_generate:
        raise ValueError(msg)
    _run_episode_generation_async(eid)
    return {
        "episode_id": eid,
        "title": ep.get("title"),
        "message": f"Generation started for episode #{eid}.",
        "navigate": {
            "path": f"/episodes/{eid}",
            "mode": "build",
            "message": f"Rendering episode #{eid}.",
        },
    }


def _operator_action_create_episode_from_concept(payload: dict) -> dict:
    payload = {**payload, "auto_generate": bool(payload.get("auto_generate", True))}
    return _operator_action_generate_script(payload)


def _operator_action_mark_episode_redo(payload: dict) -> dict:
    eid = int(payload.get("episode_id") or 0)
    if not eid:
        raise ValueError("episode_id required")
    ep = db.get_episode(eid)
    if not ep:
        raise ValueError("episode not found")
    needs_redo = bool(payload.get("needs_redo", True))
    cfg = dict(ep.get("config") or {})
    cfg["needs_redo"] = needs_redo
    db.update_episode_config(eid, cfg)
    if needs_redo:
        db.update_episode(eid, status="draft")
    return {
        "episode_id": eid,
        "needs_redo": needs_redo,
        "message": f"Episode #{eid} marked for redo." if needs_redo else f"Episode #{eid} redo cleared.",
        "navigate": {"path": f"/episodes/{eid}", "message": "Open episode to edit and re-generate."},
    }


def _operator_action_approve_episode_render(payload: dict) -> dict:
    eid = int(payload.get("episode_id") or 0)
    if not eid:
        raise ValueError("episode_id required")
    ep = db.get_episode(eid)
    if not ep:
        raise ValueError("episode not found")
    cfg = dict(ep.get("config") or {})
    cfg["hitl_render_approved"] = True
    db.update_episode_config(eid, cfg)
    return {
        "episode_id": eid,
        "hitl_render_approved": True,
        "message": f"Render approved for episode #{eid}.",
    }


def _operator_action_get_settings(payload: dict) -> dict:
    settings = db.all_settings()
    safe_keys = (
        "autonomy_mode", "video_mode", "video_model", "tts_provider",
        "platforms", "variants_per_clip", "virality_min_score", "auto_publish",
        "burn_subtitles", "music_volume",
    )
    summary = {k: settings.get(k) for k in safe_keys if k in settings}
    client_id = payload.get("client_id")
    autonomy = _get_autonomy_mode({"client_id": client_id} if client_id else None)
    return {
        "autonomy_mode": autonomy,
        "operator_autonomy": OPERATOR_AUTONOMY,
        "settings_summary": summary,
        "message": (
            f"Studio autonomy for this client: {autonomy}. "
            "Operator actions always run autonomously."
        ),
        "navigate": {"path": "/settings", "message": "Open Settings for full configuration."},
    }


def _operator_action_list_scraped_content(payload: dict) -> dict:
    limit = max(1, min(int(payload.get("limit", 15)), 50))
    client_id = payload.get("client_id")
    items = db.list_scraped_content(client_id=client_id)[:limit]
    return {
        "scraped_content": items,
        "count": len(items),
        "navigate": {
            "path": "/content-scraper",
            "message": f"Listed {len(items)} scraped posts.",
        },
    }


def _operator_action_analyze_scraped(payload: dict) -> dict:
    sid = int(payload.get("scraped_content_id") or 0)
    if not sid:
        raise ValueError("scraped_content_id required")
    row = db.get_scraped_content(sid)
    if not row:
        raise ValueError("scraped content not found")
    prefer_video = bool(payload.get("prefer_video", True))
    from content_analyst import analyze_scraped_content, gemini_available
    row = _enrich_scraped_row_for_analysis(row)
    try:
        analysis = analyze_scraped_content(row, prefer_video=prefer_video)
    except Exception as exc:
        raise ValueError(f"Analysis failed: {exc}") from exc
    if analysis.get("error") and not analysis.get("hook_type"):
        raise ValueError(analysis.get("error", "Analysis failed"))
    _persist_analysis_fields(sid, row, analysis)
    updated = db.get_scraped_content(sid)
    return {
        "scraped_content_id": sid,
        "scraped_content": updated,
        "analysis": analysis,
        "message": f"Analyzed scraped content #{sid}.",
        "navigate": {
            "path": "/content-scraper",
            "message": "Review analysis in Content Scraper.",
        },
    }


def _operator_action_scrape_content(payload: dict) -> dict:
    result, status = _scrape_viral_content_body(payload)
    if status and status >= 400:
        raise ValueError(result.get("message") or result.get("error") or "Scrape failed")
    count = int(result.get("count") or 0)
    analyzed = int(result.get("analyzed_count") or 0)
    failed = int(result.get("analyze_failed_count") or 0)
    if result.get("auto_analyze") and count:
        msg = f"Scraped {count}, analyzed {analyzed}"
        if failed:
            msg += f", {failed} failed"
        if result.get("analyze_blocked"):
            msg += f". {result.get('message') or 'Analysis blocked'}"
    else:
        msg = f"Scraped {count} post(s)."
    return {
        **result,
        "message": msg,
        "navigate": {
            "path": "/content-scraper",
            "message": f"Scraped {count} viral posts — review and remix.",
        },
    }


def _operator_action_remix_scraped(payload: dict) -> dict:
    return _operator_action_scraped_remix(payload)


def _operator_action_ugc_navigate(payload: dict) -> dict:
    mode = (payload.get("mode") or "ask").strip().lower()
    if mode not in ("ask", "plan", "build", "spy"):
        mode = "ask"
    message = (payload.get("message") or f"Switched to {mode} mode.").strip()
    path = (payload.get("path") or "").strip() or None
    nav = {"mode": mode, "message": message}
    if path:
        nav["path"] = path
    return {"navigate": nav}


def _operator_action_check_credits(_payload: dict) -> dict:
    return {"plan": "selfhosted", "limits": {}, "usage": {}}


def _operator_action_list_episodes(payload: dict) -> dict:
    limit = max(1, min(int(payload.get("limit", 10)), 50))
    eps = db.list_episodes()[:limit]
    slim = [
        {
            "id": e.get("id"),
            "title": e.get("title"),
            "status": e.get("status"),
            "created_at": e.get("created_at"),
        }
        for e in eps
    ]
    return {"episodes": slim, "navigate": {"path": "/episodes", "message": f"Found {len(slim)} recent episodes."}}


def _operator_action_creative_score(payload: dict) -> dict:
    hook = (payload.get("hook") or "").strip()
    script = (payload.get("script") or "").strip()
    if not hook and not script:
        raise ValueError("hook or script required for scoring")
    client_id = payload.get("client_id")
    if client_id is not None:
        try:
            client_id = int(client_id)
        except (TypeError, ValueError):
            client_id = None
    score = _ugc_score_concept(
        hook=hook,
        script=script,
        angle=str(payload.get("angle") or ""),
        niche=str(payload.get("niche") or ""),
        style=str(payload.get("style") or "ugc_talking_head"),
        platform=str(payload.get("platform") or payload.get("target_platform") or "tiktok"),
        client_id=client_id,
    )
    return {"score": score}


def _operator_action_post_prod_pack(payload: dict) -> dict:
    eid = int(payload.get("episode_id") or 0)
    concept = (payload.get("concept") or "").strip()
    pack = {
        "broll": True,
        "music_bed": True,
        "captions": True,
        "transitions": True,
        "burn_subtitles": True,
    }
    if eid:
        ep = db.get_episode(eid)
        if not ep:
            raise ValueError("episode not found")
        cfg = dict(ep.get("config") or {})
        cfg["post_production_pack"] = pack
        cfg["burn_subtitles"] = True
        cfg["add_music"] = True
        cfg["enable_broll"] = True
        db.update_episode(eid, config=cfg)
        return {
            "episode_id": eid,
            "pack": pack,
            "message": "Post-production pack applied to episode config.",
            "navigate": {"path": f"/editor?episode={eid}", "message": "Open editor to fine-tune post-prod."},
        }
    return {
        "pack": pack,
        "concept": concept,
        "message": "Post-production pack ready — run generate with burn_subtitles + music enabled.",
        "navigate": {"path": "/studio", "mode": "build", "message": "Apply pack when building your video."},
    }


def _operator_action_list_winning_ads(payload: dict) -> dict:
    limit = max(1, min(int(payload.get("limit", 15)), 50))
    items = db.list_winning_ads(payload.get("client_id"))[:limit]
    for item in items:
        item["variant_count"] = db.count_winning_ad_variants(item["id"])
    return {"winning_ads": items}


def _operator_action_mark_winning(payload: dict) -> dict:
    body = dict(payload)
    if payload.get("episode_id"):
        body["source_type"] = "episode"
        body["source_id"] = payload["episode_id"]
    elif payload.get("creative_id"):
        body["source_type"] = "creative"
        body["source_id"] = payload["creative_id"]
    row = _mark_winning_from_payload(body)
    return {"winning_ad": row, "winning_ad_id": row["id"]}


def _operator_action_spin_variants_from_winning(payload: dict) -> dict:
    wid = int(payload.get("winning_ad_id") or 0)
    if not wid:
        raise ValueError("winning_ad_id required")
    winning = db.get_winning_ad(wid)
    if not winning:
        raise ValueError("winning ad not found")
    return _spin_variants_from_winning(
        winning,
        count=int(payload.get("count", 10)),
        dimensions=payload.get("dimensions") or ["hook", "angle", "format"],
        auto_generate=bool(payload.get("auto_generate", True)),
    )


def _operator_action_scraped_remix(payload: dict) -> dict:
    sid = int(payload.get("scraped_content_id") or 0)
    row = db.get_scraped_content(sid) if sid else None
    hook = ""
    caption = ""
    author = ""
    if row:
        hook = (row.get("hook") or "").strip()
        caption = (row.get("caption") or "").strip()
        author = (row.get("author_username") or "").strip()
    else:
        hook = (payload.get("hook") or "").strip()
        caption = (payload.get("caption") or "").strip()
        author = (payload.get("author_username") or "creator").strip()
    if not hook and not caption:
        return {
            "navigate": {
                "path": "/content-scraper",
                "message": "Scrape viral content first, then remix into Infinite UGC studio.",
            }
        }
    remix_concept = (
        f"Remix viral organic post from @{author}. Hook: {hook}. "
        f"Adapt structure for authentic UGC. Reference: {caption[:400]}"
    ).strip()
    ideas = _ugc_studio_generate_ideas(remix_concept, 3, niche="viral_organic")
    return {
        "concept": remix_concept,
        "ideas": ideas,
        "navigate": {
            "path": "/studio",
            "mode": "ask",
            "message": f"Remix concepts ready from @{author or 'creator'} viral post.",
            "concept": remix_concept,
        },
    }


def _operator_action_spy_remix(payload: dict) -> dict:
    cid = int(payload.get("competitor_ad_id") or 0)
    ad = db.get_competitor_ad(cid) if cid else None
    hook = ""
    script = ""
    competitor = ""
    if ad:
        hook = (ad.get("hook_text") or "").strip()
        script = (ad.get("script_text") or "").strip()
        competitor = (ad.get("competitor_name") or "").strip()
    else:
        hook = (payload.get("hook") or "").strip()
        script = (payload.get("script") or "").strip()
        competitor = (payload.get("competitor_name") or "competitor").strip()
    if not hook and not script:
        return {
            "navigate": {
                "path": "/competitor-ads",
                "message": "Browse competitor ads, then ask to remix a winning ad.",
            }
        }
    remix_concept = (
        f"Remix winning ad from {competitor}. Counter-hook inspired by: {hook}. "
        f"Differentiate with authentic UGC tone. Original angle: {script[:400]}"
    ).strip()
    ideas = _ugc_studio_generate_ideas(remix_concept, 3, niche="competitor_remix")
    return {
        "concept": remix_concept,
        "ideas": ideas,
        "navigate": {
            "path": "/studio",
            "mode": "ask",
            "message": f"Remix concepts ready from {competitor or 'competitor'} ad.",
            "concept": remix_concept,
        },
    }


def _operator_action_one_brief_v2(payload: dict) -> dict:
    url = (payload.get("url") or "").strip()
    if not url:
        raise ValueError("product URL required for One-Brief flow")
    analysis = _url_to_ad_analysis(url)
    hooks = analysis.get("hooks") or []
    first_hook = ""
    if hooks and isinstance(hooks[0], dict):
        first_hook = (hooks[0].get("hook_text") or hooks[0].get("hook") or "").strip()
    elif hooks and isinstance(hooks[0], str):
        first_hook = hooks[0]
    product = (analysis.get("product_name") or analysis.get("product_description") or url)[:120]
    concept = f"{product}: {first_hook or 'UGC ad variant'}"
    ideas = _ugc_studio_generate_ideas(concept, 5, niche=str(analysis.get("target_audience") or ""))
    scored = []
    for idea in ideas[:3]:
        hook = (idea.get("hook") or idea.get("title") or "").strip()
        try:
            idea["score"] = _ugc_score_concept(
                hook=hook,
                script=str(idea.get("description") or ""),
            )
        except Exception:
            pass
        scored.append(idea)
    seedance_prompt = (analysis.get("seedance_prompt") or "").strip()
    nav_concept = seedance_prompt or concept
    return {
        "analysis": analysis,
        "ideas": scored,
        "concept": concept,
        "seedance_prompt": seedance_prompt or None,
        "navigate": {
            "path": "/studio",
            "mode": "build",
            "message": "One-Brief ready — Seedance prompt loaded in Build.",
            "concept": nav_concept,
        },
    }


def _schedule_action_from_body(payload: dict) -> dict:
    action = payload.get("action")
    if isinstance(action, dict) and action:
        return action
    atype = (payload.get("action_type") or "").strip().lower()
    if atype == "workflow" and payload.get("workflow_id"):
        out = {"workflow_id": int(payload["workflow_id"])}
        for k in ("concept", "title", "client_id", "auto_generate"):
            if k in payload and payload[k] is not None:
                out[k] = payload[k]
        return out
    if atype == "operator" and payload.get("operator_action"):
        return {
            "action": str(payload["operator_action"]).strip(),
            "input": payload.get("input") if isinstance(payload.get("input"), dict) else {},
        }
    if atype == "job" and payload.get("episode_id"):
        return {"episode_id": int(payload["episode_id"])}
    return action if isinstance(action, dict) else {}


def _validate_schedule_payload(data: dict) -> str | None:
    name = (data.get("name") or "").strip()
    if not name:
        return "name required"
    kind = (data.get("schedule_kind") or "").strip().lower()
    if kind not in ("cron", "daily", "weekly", "monthly"):
        return "invalid schedule_kind"
    if kind == "cron" and not (data.get("cron_expr") or "").strip():
        return "cron_expr required for cron schedules"
    action_type = (data.get("action_type") or "").strip().lower()
    if action_type not in ("operator", "workflow", "job"):
        return "invalid action_type"
    action = _schedule_action_from_body(data)
    if action_type == "operator":
        op = (action.get("action") or action.get("operator_action") or "").strip()
        if op not in SCHEDULE_OPERATOR_ALLOWLIST:
            return f"operator action not allowed: {op or '(missing)'}"
    elif action_type == "workflow":
        if not int(action.get("workflow_id") or 0):
            return "workflow_id required"
    elif action_type == "job":
        if not int(action.get("episode_id") or 0):
            return "episode_id required for job schedules"
    return None


def _operator_action_list_schedules(payload: dict) -> dict:
    limit = max(1, min(int(payload.get("limit", 50)), 100))
    jobs = db.list_scheduled_jobs()[:limit]
    return {"schedules": jobs}


def _operator_action_create_schedule(payload: dict) -> dict:
    err = _validate_schedule_payload(payload)
    if err:
        raise ValueError(err)
    body = dict(payload)
    body["action"] = _schedule_action_from_body(payload)
    sid = db.create_scheduled_job(body)
    return {"schedule": db.get_scheduled_job(sid)}


def _operator_action_update_schedule(payload: dict) -> dict:
    sid = int(payload.get("schedule_id") or payload.get("id") or 0)
    if not sid:
        raise ValueError("schedule_id required")
    fields = {k: v for k, v in payload.items() if k != "schedule_id"}
    if "action" in payload or payload.get("operator_action"):
        fields["action"] = _schedule_action_from_body(payload)
    db.update_scheduled_job(sid, fields)
    return {"schedule": db.get_scheduled_job(sid)}


def _operator_action_delete_schedule(payload: dict) -> dict:
    sid = int(payload.get("schedule_id") or payload.get("id") or 0)
    if not sid:
        raise ValueError("schedule_id required")
    db.delete_scheduled_job(sid)
    return {"deleted": True, "schedule_id": sid}


def _operator_action_run_schedule_now(payload: dict) -> dict:
    import job_queue as _jq

    sid = int(payload.get("schedule_id") or payload.get("id") or 0)
    if not sid:
        raise ValueError("schedule_id required")
    job = db.get_scheduled_job(sid)
    if not job:
        raise ValueError("schedule not found")
    qid = _jq.enqueue(
        "run_scheduled_job",
        {"scheduled_job_id": sid, "manual": True},
        user_id=g.user_id,
        priority=10,
    )
    return {"queued": True, "job_id": qid, "schedule_id": sid}


def _operator_action_list_workflow_templates(_payload: dict) -> dict:
    return {"templates": WORKFLOW_TEMPLATES}


def _operator_action_create_workflow_from_template(payload: dict) -> dict:
    tid = (payload.get("template_id") or "").strip()
    tpl = next((t for t in WORKFLOW_TEMPLATES if t["id"] == tid), None)
    if not tpl:
        raise ValueError(f"workflow template not found: {tid}")
    name = (payload.get("name") or tpl["name"]).strip()
    config = dict(tpl.get("config") or {})
    concept = (payload.get("concept") or config.get("concept") or "").strip()
    if concept:
        config["concept"] = concept
    wid = db.create_workflow(
        name=name,
        studio=(payload.get("studio") or tpl.get("studio") or "ugc").strip(),
        config=config,
        steps=list(tpl.get("steps") or []),
        description=(payload.get("description") or tpl.get("description") or "").strip(),
        preset_id=tid,
    )
    wf = db.get_workflow(wid)
    return {
        "workflow": wf,
        "template_id": tid,
        "message": f"Created workflow '{name}' from template {tid}.",
        "navigate": {"path": "/workflows", "message": "Open Workflows to edit or run."},
    }


_FORMAT_CREATION_GUIDE_PATH = Path(__file__).parent / "FORMAT-CREATION-GUIDE.md"
_OPERATOR_FORMAT_GUIDE_EXCERPT_MAX = 2800


def _operator_format_creation_guide_excerpt(max_chars: int = _OPERATOR_FORMAT_GUIDE_EXCERPT_MAX) -> str:
    """Load a compact excerpt from FORMAT-CREATION-GUIDE for LLM self-correction."""
    try:
        text = _FORMAT_CREATION_GUIDE_PATH.read_text(encoding="utf-8")
    except OSError:
        return (
            "See FORMAT-CREATION-GUIDE.md: define capture_spec, rule_applicability "
            "(apply_unchanged/adapt/drop/replace), and canonical_block with six required keys."
        )
    start = text.find("## When do you need a NEW format?")
    end = text.find("## Canonical block template")
    chunk = text[start:end if end > start else start + max_chars].strip()
    if len(chunk) > max_chars:
        chunk = chunk[: max_chars - 1].rstrip() + "…"
    return chunk


def _operator_format_validation_hint(message: str) -> str:
    return f"{message}\n\nFormat creation guide excerpt:\n{_operator_format_creation_guide_excerpt()}"


def _operator_extract_seedance_format_body(payload: dict) -> dict:
    body = payload.get("format") if isinstance(payload.get("format"), dict) else dict(payload)
    skip = {
        "format",
        "format_id",
        "id",
        "style_id",
        "source_format_id",
        "prompt",
        "context",
        "attachments",
        "section",
        "s1_section",
        "placeholder_values",
        "segment_index",
        "total_segments",
        "total_seconds",
        "duration_s",
        "num_sections",
        "concept",
    }
    return {k: v for k, v in body.items() if k not in skip and v is not None}


def _operator_llm_draft_seedance_format(
    user_prompt: str,
    *,
    name: str = "",
    description: str = "",
) -> dict:
    """Draft validated format JSON when operator receives a conversational create request."""
    from seedance_format_registry import (
        CANONICAL_BLOCK_KEYS,
        CAPTURE_SPEC_KEYS,
        RULE_APPLICABILITY_KEYS,
        FormatValidationError,
        validate_format_payload,
    )

    guide = _operator_format_creation_guide_excerpt()
    system = (
        "You are a Seedance UGC format architect. Output a single JSON object for a user-owned "
        "Seedance format (not wrapped in a 'format' key). "
        f"capture_spec keys: {', '.join(CAPTURE_SPEC_KEYS)}. "
        f"canonical_block keys: {', '.join(CANONICAL_BLOCK_KEYS)}. "
        f"rule_applicability keys: {', '.join(RULE_APPLICABILITY_KEYS)} "
        "(apply_unchanged=list of rule numbers, adapt/drop/replace as documented). "
        "Include placeholders array documenting [BRACKET] tokens used in canonical_block. "
        "Follow the 8-step FORMAT-CREATION-GUIDE workflow. "
        "Only invent a new format when capture style or avatar position differs from builtins; "
        "otherwise suggest a builtin id in description.\n\n"
        f"Guide excerpt:\n{guide}"
    )
    user_body = user_prompt.strip()
    if name:
        user_body = f"Format name: {name}\n{user_body}"
    if description and description not in user_body:
        user_body = f"Description: {description}\n{user_body}"
    from script_generator import call_llm

    raw = call_llm(
        [{"role": "system", "content": system}, {"role": "user", "content": user_body}],
        json_mode=True,
    )
    parsed = _json.loads(raw)
    if isinstance(parsed.get("format"), dict):
        parsed = parsed["format"]
    if name and not (parsed.get("name") or "").strip():
        parsed["name"] = name
    if description and not (parsed.get("description") or "").strip():
        parsed["description"] = description
    try:
        return validate_format_payload(parsed)
    except FormatValidationError as exc:
        raise ValueError(_operator_format_validation_hint(str(exc))) from exc


def _operator_resolve_seedance_format_record(fmt_id: str) -> tuple[str, dict | None]:
    from seedance_format_registry import format_row_to_api, get_builtin_format, parse_user_format_public_id

    fid = (fmt_id or "").strip()
    if not fid:
        return "", None
    builtin = get_builtin_format(fid)
    if builtin:
        return fid, dict(builtin)
    user_id = parse_user_format_public_id(fid)
    if user_id is None:
        return fid, None
    row = db.get_seedance_user_format(user_id)
    if not row:
        return fid, None
    api = format_row_to_api(row)
    return api["id"], api


def _operator_preview_seedance_format_motion(
    fmt_id: str,
    body: dict,
) -> dict:
    from seedance_format_registry import (
        format_row_to_api,
        get_builtin_format,
        parse_user_format_public_id,
        render_format_prompt,
        section_to_placeholder_values,
    )
    from seedance_prompt_builder import preview_prompt_from_section

    placeholder_values = body.get("placeholder_values")
    if not isinstance(placeholder_values, dict):
        placeholder_values = section_to_placeholder_values(body.get("section") or body)

    builtin = get_builtin_format(fmt_id)
    if builtin:
        linked = (builtin.get("seedance_style_id") or "").strip()
        section = dict(body.get("section") or {})
        section.setdefault("placeholder_values", placeholder_values)
        motion_prompt = preview_prompt_from_section(
            section,
            segment_index=int(body.get("segment_index") or 0),
            total_segments=int(body.get("total_segments") or body.get("num_sections") or 1),
            total_seconds=int(body.get("total_seconds") or body.get("duration_s") or 15),
            seedance_style_id=linked or None,
            s1_section=body.get("s1_section") if isinstance(body.get("s1_section"), dict) else None,
        )
        return {
            "format_id": fmt_id,
            "motion_prompt": motion_prompt,
            "seedance_style_id": linked or fmt_id,
            "char_count": len(motion_prompt),
        }

    user_id = parse_user_format_public_id(fmt_id)
    if user_id is None:
        raise ValueError(f"seedance format not found: {fmt_id}")
    row = db.get_seedance_user_format(user_id)
    if not row:
        raise ValueError(f"seedance format not found: {fmt_id}")
    fmt = format_row_to_api(row)
    raw_prompt = render_format_prompt(fmt, placeholder_values)
    motion_prompt = preview_prompt_from_section(
        {
            "motion_prompt": raw_prompt,
            "placeholder_values": placeholder_values,
            **(body.get("section") or {}),
        },
        segment_index=int(body.get("segment_index") or 0),
        total_segments=int(body.get("total_segments") or body.get("num_sections") or 1),
        total_seconds=int(body.get("total_seconds") or body.get("duration_s") or 15),
        seedance_style_id=fmt["id"],
        s1_section=body.get("s1_section") if isinstance(body.get("s1_section"), dict) else None,
    )
    return {
        "format_id": fmt["id"],
        "motion_prompt": motion_prompt,
        "seedance_style_id": fmt["id"],
        "char_count": len(motion_prompt),
    }


def _operator_action_list_content_formats(_payload: dict) -> dict:
    from content_formats import CONTENT_FORMATS
    return {"formats": CONTENT_FORMATS}


def _operator_action_apply_content_format(payload: dict) -> dict:
    from content_formats import get_content_format
    fmt_id = (payload.get("format_id") or "testimonial_3clip").strip()
    fmt = get_content_format(fmt_id)
    if not fmt:
        raise ValueError(f"content format not found: {fmt_id}")
    concept = (payload.get("concept") or "").strip()
    if not concept and fmt.get("voiceover_template"):
        concept = fmt["voiceover_template"]
    seedance_style_id = fmt.get("seedance_style_id")
    return {
        "format": fmt,
        "studio_context": {
            "content_format": fmt_id,
            "seedance_style_id": seedance_style_id,
            "avatar_style": fmt.get("avatar_style"),
            "target_seconds": fmt.get("target_seconds", 15),
            "clips": fmt.get("clips"),
            "concept": concept,
        },
        "message": f"Applied content format '{fmt['name']}'. Use Build mode with these clip prompts.",
        "navigate": {
            "path": "/studio",
            "mode": "build",
            "message": f"Studio ready with {fmt['name']} format.",
            "concept": concept,
            "seedance_style_id": seedance_style_id,
        },
    }


def _operator_action_list_seedance_styles(_payload: dict) -> dict:
    from seedance_styles import list_seedance_styles
    return {"styles": list_seedance_styles()}


def _operator_action_create_seedance_style(payload: dict) -> dict:
    name = (payload.get("name") or "").strip()
    if not name:
        raise ValueError("name required")
    description = (payload.get("description") or "").strip()
    ref = (payload.get("ref") or "").strip() or None
    continuation_mode = (payload.get("continuation_mode") or "").strip() or "walking_selfie_full"
    camera_lift_s1 = bool(payload.get("camera_lift_s1", True))
    walking = bool(payload.get("walking", True))
    clip_duration_s = max(4, min(15, int(payload.get("clip_duration_s") or 15)))
    format_override = (payload.get("format_override") or "").strip() or None
    prompt_extras = payload.get("prompt_extras") if isinstance(payload.get("prompt_extras"), dict) else {}
    sid = db.create_seedance_user_style(
        name=name,
        description=description,
        ref=ref,
        continuation_mode=continuation_mode,
        camera_lift_s1=camera_lift_s1,
        walking=walking,
        clip_duration_s=clip_duration_s,
        format_override=format_override,
        prompt_extras=prompt_extras,
    )
    from seedance_styles import get_seedance_style

    style = get_seedance_style(f"user:{sid}")
    return {
        "style": style,
        "style_id": style.get("id") if isinstance(style, dict) else f"user:{sid}",
        "message": f"Saved custom Seedance style '{name}'.",
    }


def _operator_action_fork_seedance_style(payload: dict) -> dict:
    from seedance_styles import get_seedance_style

    source_style_id = (payload.get("source_style_id") or payload.get("style_id") or "").strip()
    if not source_style_id:
        raise ValueError("source_style_id required")
    source = get_seedance_style(source_style_id)
    if not source:
        raise ValueError(f"seedance style not found: {source_style_id}")
    name = (payload.get("name") or f"{source.get('name', 'Seedance Style')} (Fork)").strip()
    if not name:
        raise ValueError("name required")
    sid = db.create_seedance_user_style(
        name=name,
        description=(payload.get("description") or source.get("description") or "").strip(),
        ref=(payload.get("ref") or source.get("ref") or "").strip() or None,
        continuation_mode=(
            payload.get("continuation_mode")
            or source.get("continuation_mode")
            or "walking_selfie_full"
        ),
        camera_lift_s1=bool(payload.get("camera_lift_s1", source.get("camera_lift_s1", True))),
        walking=bool(payload.get("walking", source.get("walking", True))),
        clip_duration_s=max(
            4,
            min(15, int(payload.get("clip_duration_s") or source.get("clip_duration_s") or 15)),
        ),
        format_override=(payload.get("format_override") or source.get("format_override") or "").strip() or None,
        prompt_extras=(
            payload.get("prompt_extras")
            if isinstance(payload.get("prompt_extras"), dict)
            else (source.get("prompt_extras") if isinstance(source.get("prompt_extras"), dict) else {})
        ),
    )
    style = get_seedance_style(f"user:{sid}")
    return {
        "source_style_id": source_style_id,
        "style": style,
        "style_id": style.get("id") if isinstance(style, dict) else f"user:{sid}",
        "message": f"Forked Seedance style '{source.get('name')}' into '{name}'.",
    }


def _operator_action_preview_seedance_prompt(payload: dict) -> dict:
    from seedance_prompt_builder import preview_prompt_from_section
    section = payload.get("section") if isinstance(payload.get("section"), dict) else {}
    if not section and payload.get("script"):
        section = {"script": payload.get("script"), "motion_prompt": payload.get("motion_prompt", "")}
    segment_index = int(payload.get("segment_index") or 0)
    total_segments = int(payload.get("total_segments") or payload.get("num_sections") or 3)
    total_seconds = int(payload.get("total_seconds") or payload.get("duration_s") or 45)
    s1_section = payload.get("s1_section") if isinstance(payload.get("s1_section"), dict) else None
    prompt = preview_prompt_from_section(
        section,
        segment_index=segment_index,
        total_segments=total_segments,
        total_seconds=total_seconds,
        seedance_style_id=payload.get("seedance_style_id"),
        s1_section=s1_section,
    )
    return {
        "motion_prompt": prompt,
        "segment_index": segment_index,
        "total_segments": total_segments,
        "char_count": len(prompt),
    }


def _operator_action_apply_seedance_style(payload: dict) -> dict:
    from seedance_styles import get_seedance_style, seedance_sections_for_duration
    style_id = (payload.get("style_id") or payload.get("seedance_style_id") or "").strip()
    style = get_seedance_style(style_id)
    if not style:
        raise ValueError(f"seedance style not found: {style_id}")
    duration_s = int(payload.get("duration_s") or 45)
    clip = int(style.get("clip_duration_s") or 15)
    num_sections = seedance_sections_for_duration(duration_s, clip)
    concept = (payload.get("concept") or "").strip()
    return {
        "style": style,
        "studio_context": {
            "seedance_style_id": style["id"],
            "avatar_style": payload.get("avatar_style") or "ugc_talking_head",
            "target_seconds": duration_s,
            "num_sections": num_sections,
            "concept": concept,
        },
        "message": (
            f"Applied Seedance style '{style['name']}' ({style['ref']}) — "
            f"{num_sections}×{clip}s segments with multi-clip @video_1 continuity."
        ),
        "navigate": {
            "path": "/studio",
            "mode": "build",
            "message": f"Studio ready: {style['name']}.",
            "concept": concept,
            "seedance_style_id": style["id"],
            "duration_s": duration_s,
            "num_sections": num_sections,
        },
    }


def _operator_action_list_seedance_formats(_payload: dict) -> dict:
    from seedance_format_registry import format_row_to_summary, list_builtin_format_summaries

    builtins = list_builtin_format_summaries()
    users = [format_row_to_summary(row) for row in db.list_seedance_user_formats()]
    return {
        "formats": builtins + users,
        "builtin_count": len(builtins),
        "user_count": len(users),
        "message": (
            f"Found {len(builtins)} built-in and {len(users)} custom Seedance formats. "
            "Use get_seedance_format for full JSON; create_seedance_format for new formats."
        ),
    }


def _operator_action_get_seedance_format(payload: dict) -> dict:
    fmt_id = (
        payload.get("format_id")
        or payload.get("id")
        or payload.get("style_id")
        or ""
    ).strip()
    if not fmt_id:
        raise ValueError("format_id required (builtin:* or user_format:<id>)")
    resolved_id, fmt = _operator_resolve_seedance_format_record(fmt_id)
    if not fmt:
        raise ValueError(f"seedance format not found: {fmt_id}")
    out = {
        "format": fmt,
        "format_id": resolved_id,
        "source": fmt.get("source") or ("user" if resolved_id.startswith("user_format:") else "builtin"),
    }
    if out["source"] == "builtin":
        out["note"] = (
            "Built-in formats are summaries; preview_seedance_format uses linked seedance_style_id prompts."
        )
    else:
        out["style_id"] = resolved_id
    return out


def _operator_action_create_seedance_format(payload: dict) -> dict:
    from seedance_format_registry import FormatValidationError, format_row_to_api, validate_format_payload

    body = _operator_extract_seedance_format_body(payload)
    if not body.get("canonical_block"):
        draft_prompt = (
            (payload.get("prompt") or "").strip()
            or (body.get("description") or "").strip()
            or (payload.get("description") or "").strip()
        )
        if not draft_prompt:
            raise ValueError(
                _operator_format_validation_hint(
                    "canonical_block required, or provide prompt/description for LLM format draft."
                )
            )
        body = _operator_llm_draft_seedance_format(
            draft_prompt,
            name=(body.get("name") or payload.get("name") or "").strip(),
            description=(body.get("description") or payload.get("description") or "").strip(),
        )
    else:
        try:
            body = validate_format_payload(body)
        except FormatValidationError as exc:
            raise ValueError(_operator_format_validation_hint(str(exc))) from exc
    fid = db.create_seedance_user_format(**body)
    row = db.get_seedance_user_format(fid)
    fmt = format_row_to_api(row)
    style_id = fmt["id"]
    return {
        "format": fmt,
        "format_id": style_id,
        "style_id": style_id,
        "user_format_id": fid,
        "message": f"Created Seedance format '{fmt['name']}' ({style_id}).",
    }


def _operator_action_update_seedance_format(payload: dict) -> dict:
    from seedance_format_registry import (
        FormatValidationError,
        format_row_to_api,
        parse_user_format_public_id,
        validate_format_payload,
    )

    fmt_id = (
        payload.get("format_id")
        or payload.get("id")
        or payload.get("style_id")
        or ""
    ).strip()
    user_id = parse_user_format_public_id(fmt_id)
    if user_id is None:
        raise ValueError("User formats only; provide user_format:<id>")
    existing = db.get_seedance_user_format(user_id)
    if not existing:
        raise ValueError(f"seedance format not found: {fmt_id}")
    body = _operator_extract_seedance_format_body(payload)
    if not body:
        raise ValueError("No format fields to update")
    try:
        validated = validate_format_payload(body, partial=True)
    except FormatValidationError as exc:
        raise ValueError(_operator_format_validation_hint(str(exc))) from exc
    row = db.update_seedance_user_format(user_id, **validated)
    fmt = format_row_to_api(row)
    return {
        "format": fmt,
        "format_id": fmt["id"],
        "style_id": fmt["id"],
        "message": f"Updated Seedance format '{fmt['name']}'.",
    }


def _operator_action_fork_seedance_format(payload: dict) -> dict:
    from seedance_format_registry import (
        format_row_to_api,
        get_builtin_format,
        parse_user_format_public_id,
        validate_format_payload,
    )

    source_id = (
        payload.get("source_format_id")
        or payload.get("format_id")
        or payload.get("id")
        or payload.get("style_id")
        or ""
    ).strip()
    if not source_id:
        raise ValueError("source_format_id required (user_format:<id> or builtin:<name>)")
    name = (payload.get("name") or "").strip()

    user_id = parse_user_format_public_id(source_id)
    if user_id is not None:
        row = db.get_seedance_user_format(user_id)
        if not row:
            raise ValueError(f"seedance format not found: {source_id}")
        source_fmt = format_row_to_api(row)
        fork_name = name or f"{source_fmt['name']} (Fork)"
        fork_body = validate_format_payload(
            {
                "name": fork_name,
                "description": payload.get("description") or source_fmt.get("description") or "",
                "capture_spec": source_fmt.get("capture_spec") or {},
                "rule_applicability": source_fmt.get("rule_applicability") or {},
                "canonical_block": source_fmt.get("canonical_block") or {},
                "placeholders": source_fmt.get("placeholders") or [],
                "test_renders_passed": 0,
                "version": source_fmt.get("version") or "1.0.0",
                "seedance_style_id": source_fmt.get("seedance_style_id"),
                "continuation_mode": source_fmt.get("continuation_mode") or "walking_selfie_full",
                "camera_lift_s1": source_fmt.get("camera_lift_s1", True),
                "walking": source_fmt.get("walking", True),
                "clip_duration_s": source_fmt.get("clip_duration_s") or 15,
            }
        )
        fid = db.create_seedance_user_format(**fork_body)
        fmt = format_row_to_api(db.get_seedance_user_format(fid))
        return {
            "source_format_id": source_id,
            "format": fmt,
            "format_id": fmt["id"],
            "style_id": fmt["id"],
            "message": f"Forked '{source_fmt['name']}' into '{fork_name}' ({fmt['id']}).",
        }

    builtin = get_builtin_format(source_id)
    if builtin:
        raise ValueError(
            _operator_format_validation_hint(
                "Built-in formats are read-only summaries without canonical_block. "
                "Use get_seedance_format for metadata, then create_seedance_format with full JSON."
            )
        )
    raise ValueError(f"seedance format not found: {source_id}")


def _operator_action_delete_seedance_format(payload: dict) -> dict:
    from seedance_format_registry import parse_user_format_public_id

    fmt_id = (
        payload.get("format_id")
        or payload.get("id")
        or payload.get("style_id")
        or ""
    ).strip()
    user_id = parse_user_format_public_id(fmt_id)
    if user_id is None:
        raise ValueError("User formats only; built-in formats cannot be deleted")
    if not db.delete_seedance_user_format(user_id):
        raise ValueError(f"seedance format not found: {fmt_id}")
    return {
        "ok": True,
        "format_id": f"user_format:{user_id}",
        "message": f"Deleted Seedance format user_format:{user_id}.",
    }


def _operator_action_preview_seedance_format(payload: dict) -> dict:
    fmt_id = (
        payload.get("format_id")
        or payload.get("id")
        or payload.get("style_id")
        or ""
    ).strip()
    if not fmt_id:
        raise ValueError("format_id required")
    preview = _operator_preview_seedance_format_motion(fmt_id, payload)
    preview["message"] = f"Preview assembled motion_prompt for {preview['format_id']}."
    return preview


def _operator_action_apply_seedance_format(payload: dict) -> dict:
    from seedance_format_registry import format_row_to_api, get_builtin_format, parse_user_format_public_id
    from seedance_styles import get_seedance_style, seedance_sections_for_duration

    fmt_id = (
        payload.get("format_id")
        or payload.get("id")
        or payload.get("style_id")
        or payload.get("seedance_style_id")
        or ""
    ).strip()
    if not fmt_id:
        raise ValueError("format_id required (builtin:* or user_format:<id>)")

    user_id = parse_user_format_public_id(fmt_id)
    fmt = None
    builtin = None
    style_id = fmt_id
    user_id = parse_user_format_public_id(fmt_id)
    if user_id is not None:
        row = db.get_seedance_user_format(user_id)
        if row:
            fmt = format_row_to_api(row)
            style_id = fmt["id"]
    if fmt is None:
        builtin = get_builtin_format(fmt_id)
        if builtin:
            style_id = (builtin.get("seedance_style_id") or fmt_id).strip()
        else:
            raise ValueError(f"seedance format not found: {fmt_id}")

    style = get_seedance_style(style_id)
    if not style:
        raise ValueError(f"seedance style not found for format: {style_id}")

    duration_s = int(payload.get("duration_s") or payload.get("total_seconds") or 45)
    clip = int(
        (fmt or {}).get("clip_duration_s")
        or style.get("clip_duration_s")
        or 15
    )
    num_sections = int(payload.get("num_sections") or 0)
    if num_sections <= 0:
        num_sections = seedance_sections_for_duration(duration_s, clip)
    concept = (payload.get("concept") or "").strip()
    fmt_name = (fmt or builtin or {}).get("name") or style.get("name") or style_id

    return {
        "format_id": fmt_id,
        "style": style,
        "studio_context": {
            "seedance_style_id": style_id,
            "avatar_style": payload.get("avatar_style") or "ugc_talking_head",
            "target_seconds": duration_s,
            "num_sections": num_sections,
            "clip_duration_s": clip,
            "concept": concept,
        },
        "message": (
            f"Applied Seedance format '{fmt_name}' — {num_sections}×{clip}s segments "
            f"with style {style_id}."
        ),
        "navigate": {
            "path": "/studio",
            "mode": "build",
            "message": f"Studio ready: {fmt_name}.",
            "concept": concept,
            "seedance_style_id": style_id,
            "duration_s": duration_s,
            "num_sections": num_sections,
        },
    }



def _operator_llm_with_attachments(
    system: str,
    user_prompt: str,
    attachments: list[dict],
    *,
    json_mode: bool = False,
) -> str:
    attach_block = _operator_attachment_context_block(attachments)
    user_body = user_prompt.strip()
    if attach_block:
        user_body = f"{user_body}\n\n{attach_block}"
    from script_generator import call_llm
    return call_llm(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user_body},
        ],
        json_mode=json_mode,
    )


def _operator_action_analyze_attachments(payload: dict) -> dict:
    attachments = payload.get("attachments") or []
    if not isinstance(attachments, list) or not attachments:
        raise ValueError("attachments required")
    prompt = (payload.get("prompt") or "Analyze the attached brief.").strip()
    system = (
        "You are a UGC production strategist. Read the attached brief(s) and respond with JSON: "
        '{"summary":"","recommended_workflows":[{"name":"","studio":"ugc","rationale":""}],'
        '"recommended_formats":[{"format_id":"","rationale":""}],'
        '"recommended_schedules":[{"name":"","schedule_kind":"daily|weekly","rationale":""}],'
        '"next_actions":[""]}'
        + _brand_kit_prompt_suffix()
    )
    try:
        raw = _operator_llm_with_attachments(system, prompt, attachments, json_mode=True)
        parsed = _json.loads(raw)
    except Exception as exc:
        logger.warning("analyze_attachments LLM failed: %s", exc)
        combined = _operator_attachment_context_block(attachments)[:4000]
        parsed = {
            "summary": "Brief attached — LLM unavailable; review manually.",
            "recommended_workflows": [{"name": "Operator Workflow", "studio": "ugc", "rationale": combined[:500]}],
            "recommended_formats": [],
            "recommended_schedules": [],
            "next_actions": ["Ask Operator to create a workflow from this brief"],
        }
    return {
        "analysis": parsed,
        "attachment_count": len(attachments),
        "message": (parsed.get("summary") or "Analysis complete.")[:500],
    }


def _operator_action_create_workflow_from_brief(payload: dict) -> dict:
    attachments = payload.get("attachments") or []
    if not isinstance(attachments, list) or not attachments:
        raise ValueError("attachments required")
    prompt = (payload.get("prompt") or "Create a UGC workflow from this brief.").strip()
    system = (
        "You are a UGC workflow architect. From the brief, output JSON only: "
        '{"name":"","description":"","studio":"ugc","concept":"","config":{'
        '"concept":"","target_seconds":20,"ai_model":"seedance","output_format":"tiktok",'
        '"content_format":""},"steps":[{"type":"set_field|prepend_concept|append_concept|set_title_prefix",'
        '"field":"","value":""}]}'
        + _brand_kit_prompt_suffix()
    )
    name = "Brief Workflow"
    description = ""
    studio = "ugc"
    config = {"concept": "", "target_seconds": 20, "ai_model": "seedance", "output_format": "tiktok"}
    steps: list[dict] = []
    try:
        raw = _operator_llm_with_attachments(system, prompt, attachments, json_mode=True)
        parsed = _json.loads(raw)
        name = (parsed.get("name") or name).strip()[:120]
        description = (parsed.get("description") or "").strip()[:500]
        studio = (parsed.get("studio") or studio).strip() or "ugc"
        if isinstance(parsed.get("config"), dict):
            config = {**config, **parsed["config"]}
        if isinstance(parsed.get("steps"), list):
            steps = [s for s in parsed["steps"] if isinstance(s, dict)]
        concept = (parsed.get("concept") or config.get("concept") or "").strip()
        if concept:
            config["concept"] = concept
    except Exception as exc:
        logger.warning("create_workflow_from_brief LLM failed: %s", exc)
        snippet = _operator_attachment_context_block(attachments)[:800]
        config["concept"] = snippet[:400]
        steps = [{"type": "prepend_concept", "value": "From client brief:"}]
        description = "Auto-created from uploaded brief (fallback)."

    wid = db.create_workflow(
        name=name,
        studio=studio,
        config=config,
        steps=steps,
        description=description,
    )
    wf = db.get_workflow(wid)
    return {
        "workflow": wf,
        "message": f"Created workflow '{name}' from your brief.",
        "navigate": {"path": "/workflows", "message": "Review and run your new workflow."},
    }


def _operator_action_create_pipeline_from_brief(payload: dict) -> dict:
    attachments = payload.get("attachments") or []
    if not isinstance(attachments, list) or not attachments:
        raise ValueError("attachments required")
    prompt = (payload.get("prompt") or "Create a production pipeline graph from this brief.").strip()
    system = (
        "You are a UGC pipeline architect. Output JSON only with shape: "
        '{"name":"","description":"","concept":"","avatar_style":"ugc_talking_head","'
        'num_sections":3,"auto_edit":true,"sections":[{"script":"","motion_prompt":"","duration_s":15}]}.'
        + _brand_kit_prompt_suffix()
    )
    parsed: dict = {}
    try:
        raw = _operator_llm_with_attachments(system, prompt, attachments, json_mode=True)
        maybe = _json.loads(raw)
        if isinstance(maybe, dict):
            parsed = maybe
    except Exception as exc:
        logger.warning("create_pipeline_from_brief LLM failed: %s", exc)
    from pipeline_graph_builder import build_pipeline_graph_from_studio_payload

    concept = (parsed.get("concept") or _operator_attachment_context_block(attachments)[:300]).strip()
    sections = parsed.get("sections") if isinstance(parsed.get("sections"), list) else []
    graph_input = {
        "concept": concept,
        "sections": sections,
        "avatar_style": parsed.get("avatar_style") or payload.get("avatar_style") or "ugc_talking_head",
        "num_sections": _operator_int(parsed.get("num_sections"), max(1, len(sections) or 3)),
        "auto_edit": bool(parsed.get("auto_edit", True)),
        "music_selection": payload.get("music_selection"),
        "media_ref_paths": payload.get("media_ref_paths") or [],
    }
    graph = build_pipeline_graph_from_studio_payload(graph_input)
    name = (parsed.get("name") or graph.get("name") or "Brief Pipeline").strip()[:120]
    description = (parsed.get("description") or "Auto-created from attached brief.").strip()[:500]
    pid = db.create_pipeline(name=name, graph=graph, description=description)
    pipe = db.get_pipeline(pid)
    return {
        "pipeline": pipe,
        "pipeline_id": pid,
        "message": f"Created pipeline '{name}' from your brief.",
        "navigate": {"path": f"/pipeline?pipeline_id={pid}", "message": "Open and run your new pipeline."},
    }


def _operator_action_create_pipeline_from_studio(payload: dict) -> dict:
    from pipeline_graph_builder import build_pipeline_graph_from_studio_payload

    concept = (payload.get("concept") or "").strip()
    sections = payload.get("sections") if isinstance(payload.get("sections"), list) else []
    num_sections = _operator_int(payload.get("num_sections"), max(1, len(sections) or 3))
    graph_input = {
        "concept": concept,
        "sections": sections,
        "avatar_style": payload.get("avatar_style") or "ugc_talking_head",
        "num_sections": num_sections,
        "auto_edit": bool(payload.get("auto_edit", True)),
        "music_selection": payload.get("music_selection"),
        "media_ref_paths": payload.get("media_ref_paths") or [],
    }
    graph = build_pipeline_graph_from_studio_payload(graph_input)
    name = (payload.get("name") or graph.get("name") or "Studio Pipeline").strip()[:120]
    description = (payload.get("description") or "").strip()[:500]
    pid = db.create_pipeline(name=name, graph=graph, description=description)
    return {
        "pipeline": db.get_pipeline(pid),
        "pipeline_id": pid,
        "message": f"Created pipeline '{name}' from studio context.",
        "navigate": {"path": f"/pipeline?pipeline_id={pid}", "message": "Pipeline graph created from studio context."},
    }


def _operator_action_create_pipeline(payload: dict) -> dict:
    name = (payload.get("name") or "Operator Pipeline").strip()
    if not name:
        raise ValueError("name required")
    graph = payload.get("graph")
    if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list) or not isinstance(graph.get("edges"), list):
        raise ValueError("graph with nodes/edges required")
    description = (payload.get("description") or "").strip()
    pid = db.create_pipeline(name=name[:120], graph=graph, description=description[:500])
    return {
        "pipeline": db.get_pipeline(pid),
        "pipeline_id": pid,
        "message": f"Pipeline '{name[:120]}' saved.",
        "navigate": {"path": f"/pipeline?pipeline_id={pid}", "message": "Pipeline saved. Ready to run."},
    }


def _operator_action_list_pending_publish(payload: dict) -> dict:
    limit = max(1, min(int(payload.get("limit", 50)), 100))
    items = db.list_pending_publish_episodes()[:limit]
    return {
        "items": items,
        "count": len(items),
        "navigate": {
            "path": "/publish-queue",
            "message": f"{len(items)} episode(s) awaiting publish approval.",
        },
    }


def _operator_action_approve_episode_publish(payload: dict) -> dict:
    eid = int(payload.get("episode_id") or 0)
    if not eid:
        raise ValueError("episode_id required")
    ep = db.get_episode(eid)
    if not ep:
        raise ValueError("episode not found")
    status = (payload.get("status") or "approved").strip().lower()
    if status not in PUBLISH_STATUSES:
        status = "approved"
    db.set_episode_publish_status(eid, status)
    cfg = dict(ep.get("config") or {})
    cfg.pop("publish_blocked_reason", None)
    db.update_episode_config(eid, cfg)
    if status == "approved":
        _fire_webhooks(
            "publish.approved",
            {"episode_id": eid, "title": ep.get("title"), "auto": False},
        )
    return {
        "ok": True,
        "episode_id": eid,
        "publish_status": status,
        "message": f"Episode #{eid} publish status set to {status}.",
    }


def _operator_action_set_setting(payload: dict) -> dict:
    key = (payload.get("key") or "").strip()
    if not key:
        raise ValueError("key required")
    if key not in OPERATOR_SETTING_KEYS:
        raise ValueError(
            f"Setting '{key}' is not operator-writable. "
            f"Allowed: {', '.join(sorted(OPERATOR_SETTING_KEYS))}"
        )
    value = payload.get("value")
    if value is None:
        raise ValueError("value required")
    if key == "autonomy_mode":
        mode = str(value).strip().lower()
        if mode not in AUTONOMY_MODES:
            raise ValueError(f"autonomy_mode must be one of: {', '.join(AUTONOMY_MODES)}")
    if key == "hitl_checkpoints" and not isinstance(value, (str, list)):
        raise ValueError("hitl_checkpoints must be a JSON array or string")
    if key == "hitl_checkpoints" and isinstance(value, list):
        value = _json.dumps(value)
    db.set_setting(key, str(value))
    _audit("operator_set_setting", "settings", metadata={"key": key})
    return {
        "ok": True,
        "key": key,
        "value": str(value),
        "settings_summary": {k: db.get_setting(k) for k in (key,)},
        "message": f"Updated setting '{key}'.",
    }


def _operator_action_list_characters(payload: dict) -> dict:
    client_id = payload.get("client_id")
    if client_id is not None:
        client_id = int(client_id)
    chars = db.list_characters(client_id)
    limit = max(1, min(int(payload.get("limit", 50)), 100))
    return {
        "characters": chars[:limit],
        "count": min(len(chars), limit),
        "navigate": {"path": "/characters", "message": f"Listed {min(len(chars), limit)} character(s)."},
    }


def _operator_action_create_character(payload: dict) -> dict:
    name = (payload.get("name") or "").strip()
    if not name:
        raise ValueError("name required")
    fields = {
        k: payload[k]
        for k in ("description", "voice_id", "cantina_url", "client_id")
        if payload.get(k) is not None
    }
    cid = db.upsert_character(name=name, **fields)
    ch = db.get_character(cid)
    return {
        "character": ch,
        "character_id": cid,
        "message": f"Character '{name}' saved.",
        "navigate": {"path": "/characters", "message": f"Open Cast & Clones for {name}."},
    }


def _operator_action_update_character(payload: dict) -> dict:
    cid = int(payload.get("character_id") or 0)
    if not cid:
        raise ValueError("character_id required")
    ch = db.get_character(cid)
    if not ch:
        raise ValueError("character not found")
    allowed = {
        "name", "description", "voice_id", "cantina_url",
        "client_id", "reference_image_path",
    }
    updates = {k: payload[k] for k in allowed if k in payload}
    if not updates:
        raise ValueError("no fields to update")
    with db.conn() as c:
        sets = ", ".join(f"{k}=?" for k in updates)
        c.execute(
            f"UPDATE characters SET {sets} WHERE id=? AND user_id=?",
            (*updates.values(), cid, g.user_id),
        )
    updated = db.get_character(cid)
    return {
        "character": updated,
        "character_id": cid,
        "message": f"Updated character #{cid}.",
    }


def _operator_action_list_clients(_payload: dict) -> dict:
    clients = db.list_clients()
    return {
        "clients": clients,
        "count": len(clients),
        "navigate": {"path": "/clients", "message": f"Listed {len(clients)} brand workspace(s)."},
    }


def _operator_action_get_client(payload: dict) -> dict:
    cid = int(payload.get("client_id") or 0)
    if not cid:
        raise ValueError("client_id required")
    client = db.get_client(cid)
    if not client:
        raise ValueError("client not found")
    return {"client": client}


def _operator_action_update_client_config(payload: dict) -> dict:
    cid = int(payload.get("client_id") or 0)
    if not cid:
        raise ValueError("client_id required")
    client = db.get_client(cid)
    if not client:
        raise ValueError("client not found")
    patch = payload.get("config")
    if not isinstance(patch, dict):
        raise ValueError("config object required")
    merged = {**(client.get("config") or {}), **patch}
    db.update_client(cid, config=merged)
    return {
        "client": db.get_client(cid),
        "message": f"Updated config for client #{cid}.",
        "navigate": {"path": f"/clients", "message": "Review brand workspace settings."},
    }


def _operator_action_list_library_images(payload: dict) -> dict:
    folder_id = payload.get("folder_id")
    if folder_id is not None:
        folder_id = int(folder_id)
    images = db.list_library_images(folder_id)
    limit = max(1, min(int(payload.get("limit", 40)), 100))
    q = (payload.get("query") or "").strip().lower()
    if q:
        images = [
            img for img in images
            if q in (img.get("filename") or "").lower()
            or q in (img.get("prompt") or "").lower()
        ]
    return {
        "images": images[:limit],
        "count": min(len(images), limit),
        "navigate": {"path": "/library", "message": f"Listed {min(len(images), limit)} library image(s)."},
    }


def _operator_action_list_dubbing_jobs(payload: dict) -> dict:
    creative_id = payload.get("creative_id")
    if creative_id is not None:
        creative_id = int(creative_id)
    jobs = db.list_dubbing_jobs(creative_id)
    limit = max(1, min(int(payload.get("limit", 25)), 100))
    return {
        "dubbing_jobs": jobs[:limit],
        "count": min(len(jobs), limit),
        "navigate": {"path": "/dubbing", "message": f"Listed {min(len(jobs), limit)} dubbing job(s)."},
    }


def _operator_action_start_dubbing(payload: dict) -> dict:
    target_lang = (payload.get("target_lang") or "").strip()
    if not target_lang:
        raise ValueError("target_lang required")
    body = {
        "creative_id": payload.get("creative_id"),
        "source_lang": payload.get("source_lang", "en"),
        "target_lang": target_lang,
        "voice_id": payload.get("voice_id"),
        "input_video": payload.get("input_video"),
    }
    did = db.create_dubbing_job(**body)
    job = db.get_dubbing_job(did)
    return {
        "dubbing_job": job,
        "dubbing_job_id": did,
        "message": f"Created dubbing job #{did} → {target_lang}.",
        "navigate": {"path": "/dubbing", "message": "Open Dubbing to translate and export."},
    }


def _operator_action_create_ugc_batch(payload: dict) -> dict:
    ideas = payload.get("ideas") or []
    if not ideas and payload.get("concept"):
        ideas = [{"title": payload["concept"], "hook": payload.get("hook") or payload["concept"]}]
    if not ideas:
        raise ValueError("ideas array or concept required")
    variations = min(int(payload.get("variations_per_idea", 10)), 50)
    avatar_style = payload.get("avatar_style", "ugc_talking_head")
    name = f"Batch {len(ideas)} ideas × {variations}"
    bid = db.create_ugc_batch(name, ideas, variations, avatar_style=avatar_style)
    uid = g.user_id
    threading.Thread(
        target=_run_ugc_batch_worker,
        args=(bid, uid),
        daemon=True,
    ).start()
    row = db.get_ugc_batch(bid)
    return {
        "batch": _ugc_batch_to_api(row) if row else {"id": bid, "status": "queued"},
        "batch_id": bid,
        "message": f"Started UGC batch #{bid} ({len(ideas)} ideas × {variations} variants).",
        "navigate": {"path": "/studio", "mode": "build", "message": "Batch running in UGC Studio."},
    }


def _operator_action_url_to_ad_generate(payload: dict) -> dict:
    url = (payload.get("url") or "").strip()
    if not url:
        raise ValueError("url required")
    analysis = _url_to_ad_analysis(url)
    seedance_prompt = (analysis.get("seedance_prompt") or "").strip()
    product_name = (analysis.get("product_name") or url)[:120]
    out = {
        "analysis": analysis,
        "url": url,
        "seedance_prompt": seedance_prompt or None,
        "message": (
            "URL analyzed — Seedance prompt ready. Open URL → Ad to pick avatar + product ref."
            if seedance_prompt
            else "URL analyzed — review hooks and angles."
        ),
        "navigate": {
            "path": "/url-to-ad",
            "message": "Open URL → Ad to pick avatar, product image, and open Studio Build.",
            "concept": seedance_prompt or product_name,
        },
    }
    if analysis.get("product_image_url"):
        out["product_image_url"] = analysis["product_image_url"]
        out["reference_media"] = [
            {
                "type": "image",
                "url": analysis["product_image_url"],
                "label": product_name[:80],
            }
        ]
    return out


def _operator_action_delete_scraped_content(payload: dict) -> dict:
    sid = int(payload.get("scraped_content_id") or 0)
    if not sid:
        raise ValueError("scraped_content_id required")
    row = db.get_scraped_content(sid)
    if not row:
        raise ValueError("scraped content not found")
    db.delete_scraped_content(sid)
    return {
        "ok": True,
        "scraped_content_id": sid,
        "message": f"Deleted scraped content #{sid}.",
    }


def _operator_action_list_pending_approvals(payload: dict) -> dict:
    status = (payload.get("status") or "pending").strip().lower()
    items = db.list_approvals(None if status == "all" else status)
    limit = max(1, min(int(payload.get("limit", 30)), 100))
    pending = items[:limit]
    return {
        "approvals": pending,
        "count": len(pending),
        "navigate": {
            "path": "/team-approvals",
            "message": f"{len(pending)} approval(s) in queue.",
        },
    }


def _operator_action_approve_team_item(payload: dict) -> dict:
    aid = int(payload.get("approval_id") or 0)
    if not aid:
        raise ValueError("approval_id required")
    status = (payload.get("status") or "approved").strip().lower()
    if status not in ("approved", "rejected", "pending"):
        status = "approved"
    note = (payload.get("decision_note") or "").strip()
    db.decide_approval(aid, status, note)
    row = db.get_approval(aid)
    if row and status == "approved":
        db.update_ad_creative(row["creative_id"], status="approved")
    elif row and status == "rejected":
        db.update_ad_creative(row["creative_id"], status="draft")
    return {
        "approval": row,
        "approval_id": aid,
        "status": status,
        "message": f"Approval #{aid} marked {status}.",
    }


def _operator_action_list_webhooks(_payload: dict) -> dict:
    hooks = db.list_webhooks()
    return {
        "webhooks": hooks,
        "count": len(hooks),
        "navigate": {"path": "/webhooks", "message": f"Listed {len(hooks)} webhook(s)."},
    }


def _operator_action_get_analytics_summary(payload: dict) -> dict:
    days = max(1, min(int(payload.get("days", 30)), 90))
    overview = db.analytics_overview(days)
    return {
        "overview": overview,
        "days": days,
        "navigate": {"path": "/analytics", "message": f"Analytics summary ({days} days)."},
    }


def _operator_action_create_slideshow(payload: dict) -> dict:
    """Plan + generate IG/TikTok photo slideshow (GPT Image 2 + text overlay)."""
    import slideshow_generator

    concept = (
        (payload.get("concept") or payload.get("prompt") or payload.get("message") or "")
        .strip()
    )
    if not concept:
        raise ValueError("concept or prompt required")
    ref_path = _ugc_studio_resolve_slideshow_reference_path(payload)
    ref_url = (payload.get("reference_image_url") or "").strip() or None
    result = slideshow_generator.generate_slideshow(
        concept,
        slide_count=_operator_payload_int(payload, "slide_count", 5),
        platform=(payload.get("platform") or "ig_carousel"),
        name=(payload.get("name") or payload.get("slideshow_name") or "").strip() or None,
        folder_id=payload.get("folder_id"),
        reference_image_url=ref_url if not ref_path else None,
        reference_image_path=ref_path,
        upload_dir=UPLOAD_DIR,
        repo_root=Path(__file__).parent,
        humanize=_resolve_humanize_flag(payload),
    )
    sid = result["sequence_id"]
    export_path = result["export_path"]
    plat = result["export_platform"]
    ref_note = ""
    if ref_path or ref_url:
        ref_note = " Used studio actor/avatar as face reference."
    return {
        **result,
        "slideshow": result,
        "reference_resolved": bool(ref_path or ref_url),
        "message": (
            f"Slideshow sequence #{sid}: {result['generated']}/{result['slide_count']} slides "
            f"({result['model']}).{ref_note} Export: POST {export_path} "
            f"body {{\"platform\": \"{plat}\"}}."
        ),
        "navigate": {
            "path": f"/sequences?highlight={sid}",
            "message": f"Slideshow #{sid} ready — export carousel ZIP from Sequences.",
        },
    }


_operator_action_generate_carousel_slideshow = _operator_action_create_slideshow


def _operator_action_list_sequences(payload: dict) -> dict:
    seqs = db.list_sequences()
    limit = max(1, min(int(payload.get("limit", 30)), 100))
    return {
        "sequences": seqs[:limit],
        "count": min(len(seqs), limit),
        "navigate": {"path": "/sequences", "message": f"Listed {min(len(seqs), limit)} sequence(s)."},
    }


def _operator_action_run_sequence(payload: dict) -> dict:
    sid = int(payload.get("sequence_id") or 0)
    if not sid:
        raise ValueError("sequence_id required")
    s = db.get_sequence(sid)
    if not s:
        raise ValueError("sequence not found")
    beats = s.get("beats") or []
    prompts_to_gen = []
    beat_indices = []
    for i, b in enumerate(beats):
        if b.get("prompt") and not b.get("image_id"):
            prompts_to_gen.append(b["prompt"])
            beat_indices.append(i)
    if not prompts_to_gen:
        return {
            "sequence_id": sid,
            "generated": 0,
            "message": "No beats need image generation.",
        }
    api_key = byok.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not set")
    import openai
    client = openai.OpenAI(api_key=api_key)
    generated = 0
    for idx, prompt in zip(beat_indices, prompts_to_gen):
        try:
            resp = client.images.generate(
                model="gpt-image-1", prompt=prompt.strip(),
                size="1024x1536", quality="high", n=1,
            )
            img_data = resp.data[0]
            import base64
            if hasattr(img_data, "b64_json") and img_data.b64_json:
                raw = base64.b64decode(img_data.b64_json)
            elif hasattr(img_data, "url") and img_data.url:
                import requests as _req_dl
                raw = _req_dl.get(img_data.url, timeout=30).content
            else:
                continue
            fname = f"seq_{int(_time.time())}_{secrets.token_hex(4)}.png"
            target = UPLOAD_DIR / "library" / fname
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            img_id = db.add_library_image(
                file_path=str(target.relative_to(Path(__file__).parent)),
                filename=fname, prompt=prompt.strip(),
                width=1024, height=1536,
                folder_id=s.get("folder_id"), source="gpt_image_2",
            )
            beats[idx]["image_id"] = img_id
            db.log_cost(0, "openai", "gpt-image-2", 1, "image", 0.08)
            generated += 1
        except Exception:
            continue
    db.update_sequence_beats(sid, beats)
    return {
        "sequence_id": sid,
        "generated": generated,
        "message": f"Generated {generated} image(s) for sequence #{sid}.",
        "navigate": {"path": f"/sequences", "message": "Review sequence beats in Sequences."},
    }


def _operator_action_list_pipelines(payload: dict) -> dict:
    templates_only = bool(payload.get("templates_only"))
    pipes = db.list_pipelines(templates_only=templates_only)
    limit = max(1, min(int(payload.get("limit", 30)), 100))
    return {
        "pipelines": pipes[:limit],
        "count": min(len(pipes), limit),
        "navigate": {"path": "/pipeline", "message": f"Listed {min(len(pipes), limit)} pipeline(s)."},
    }


def _operator_action_run_pipeline(payload: dict) -> dict:
    pid = int(payload.get("pipeline_id") or 0)
    if not pid:
        raise ValueError("pipeline_id required")
    p = db.get_pipeline(pid)
    if not p:
        raise ValueError("pipeline not found")
    graph = p["graph"]
    run_id = db.create_pipeline_run(pid)
    uid = g.user_id

    def _run():
        import pipeline_engine
        from auth import _user_ctx
        _user_ctx.user_id = uid
        try:
            pipeline_engine.execute_pipeline(run_id=run_id, graph=graph)
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()
    return {
        "pipeline_id": pid,
        "pipeline_run_id": run_id,
        "run_id": run_id,
        "status": "started",
        "message": f"Pipeline #{pid} run #{run_id} started.",
        "navigate": {
            "path": f"/pipeline?pipeline_id={pid}",
            "message": f"Pipeline run started (run #{run_id}). Watch progress in Workflow Builder.",
        },
    }


def _operator_action_list_caption_styles(_payload: dict) -> dict:
    return {
        "caption_styles": CAPTION_STYLE_CATALOG,
        "count": len(CAPTION_STYLE_CATALOG),
        "navigate": {"path": "/captions", "message": "Caption style catalog."},
    }


def _operator_action_list_export_jobs(payload: dict) -> dict:
    creative_id = payload.get("creative_id")
    if creative_id is not None:
        creative_id = int(creative_id)
    jobs = db.list_export_jobs(creative_id)
    limit = max(1, min(int(payload.get("limit", 25)), 100))
    return {
        "export_jobs": jobs[:limit],
        "count": min(len(jobs), limit),
        "navigate": {"path": "/export", "message": f"Listed {min(len(jobs), limit)} export job(s)."},
    }


def _operator_action_create_export_job(payload: dict) -> dict:
    platform = (payload.get("platform") or "meta").strip().lower()
    fmt = (payload.get("format") or "9:16").strip()
    spec = PLATFORM_SPECS.get(platform, PLATFORM_SPECS["meta"])
    body = {
        "creative_id": payload.get("creative_id"),
        "client_id": payload.get("client_id"),
        "platform": platform,
        "format": fmt,
        "aspect_ratio": fmt,
        "max_duration_s": payload.get("max_duration_s", spec["max_duration_s"]),
        "max_file_mb": payload.get("max_file_mb", spec["max_file_mb"]),
    }
    if not body.get("creative_id"):
        raise ValueError("creative_id required")
    eid = db.create_export_job(**body)
    _queue_export_job(eid, auth.current_user_id() or g.user_id)
    job = db.get_export_job(eid)
    return {
        "export_job": job,
        "export_job_id": eid,
        "message": f"Export job #{eid} ready ({platform} {fmt}).",
        "navigate": {"path": "/export", "message": "Download from Export page."},
    }


def _operator_action_get_episode_editor_state(payload: dict) -> dict:
    eid = int(payload.get("episode_id") or 0)
    if not eid:
        raise ValueError("episode_id required")
    ep = db.get_episode(eid)
    if not ep:
        raise ValueError("episode not found")
    cfg = ep.get("config") or {}
    client_id = cfg.get("client_id")
    projects = db.list_editor_projects(client_id)
    return {
        "episode": {
            "id": ep["id"],
            "title": ep.get("title"),
            "status": ep.get("status"),
            "publish_status": ep.get("publish_status"),
            "config": cfg,
        },
        "editor_projects": projects[:20],
        "navigate": {
            "path": "/editor",
            "message": f"Episode #{eid} — open Video Editor for timeline edits.",
        },
    }


def _operator_action_list_audit_events(payload: dict) -> dict:
    limit = max(1, min(int(payload.get("limit", 50)), 200))
    offset = max(0, int(payload.get("offset", 0)))
    logs = db.list_audit_logs(user_id=g.user_id, limit=limit, offset=offset)
    return {
        "audit_events": logs,
        "count": len(logs),
        "navigate": {"path": "/audit-log", "message": f"Listed {len(logs)} audit event(s)."},
    }


def _operator_action_get_white_label(payload: dict) -> dict:
    cid = int(payload.get("client_id") or 0)
    if not cid:
        raise ValueError("client_id required")
    wl = db.get_white_label(cid)
    if not wl:
        return {
            "client_id": cid,
            "white_label": None,
            "message": "No white-label config for this client.",
        }
    return {"client_id": cid, "white_label": wl}


def _operator_action_list_users(payload: dict) -> dict:
    if not _is_superadmin():
        raise ValueError("super-admin required for list_users")
    limit = max(1, min(int(payload.get("limit", 50)), 200))
    users = db.admin_list_users()[:limit]
    return {"users": users, "count": len(users)}


OPERATOR_ACTIONS = {
    "list_workflows": _operator_action_list_workflows,
    "list_workflow_templates": _operator_action_list_workflow_templates,
    "create_workflow_from_template": _operator_action_create_workflow_from_template,
    "create_workflow_from_brief": _operator_action_create_workflow_from_brief,
    "analyze_attachments": _operator_action_analyze_attachments,
    "list_content_formats": _operator_action_list_content_formats,
    "apply_content_format": _operator_action_apply_content_format,
    "list_seedance_styles": _operator_action_list_seedance_styles,
    "create_seedance_style": _operator_action_create_seedance_style,
    "fork_seedance_style": _operator_action_fork_seedance_style,
    "preview_seedance_prompt": _operator_action_preview_seedance_prompt,
    "apply_seedance_style": _operator_action_apply_seedance_style,
    "list_seedance_formats": _operator_action_list_seedance_formats,
    "get_seedance_format": _operator_action_get_seedance_format,
    "create_seedance_format": _operator_action_create_seedance_format,
    "update_seedance_format": _operator_action_update_seedance_format,
    "fork_seedance_format": _operator_action_fork_seedance_format,
    "delete_seedance_format": _operator_action_delete_seedance_format,
    "preview_seedance_format": _operator_action_preview_seedance_format,
    "apply_seedance_format": _operator_action_apply_seedance_format,
    "create_workflow": _operator_action_create_workflow,
    "run_workflow": _operator_action_run_workflow,
    "inspect_episode": _operator_action_inspect_episode,
    "generate_script": _operator_action_generate_script,
    "generate_hooks": _operator_action_generate_hooks,
    "generate_ideas": _operator_action_generate_ideas,
    "ugc_generate_ideas": _operator_action_ugc_generate_ideas,
    "ugc_create_plan": _operator_action_ugc_create_plan,
    "ugc_run_pipeline": _operator_action_ugc_run_pipeline,
    "ugc_start_build": _operator_action_ugc_start_build,
    "ugc_navigate": _operator_action_ugc_navigate,
    "check_credits": _operator_action_check_credits,
    "list_episodes": _operator_action_list_episodes,
    "creative_score": _operator_action_creative_score,
    "post_prod_pack": _operator_action_post_prod_pack,
    "spy_remix": _operator_action_spy_remix,
    "one_brief_v2": _operator_action_one_brief_v2,
    "list_winning_ads": _operator_action_list_winning_ads,
    "mark_winning": _operator_action_mark_winning,
    "spin_variants_from_winning": _operator_action_spin_variants_from_winning,
    "list_schedules": _operator_action_list_schedules,
    "create_schedule": _operator_action_create_schedule,
    "update_schedule": _operator_action_update_schedule,
    "delete_schedule": _operator_action_delete_schedule,
    "run_schedule_now": _operator_action_run_schedule_now,
    "ugc_quick_build": _operator_action_ugc_quick_build,
    "generate_episode": _operator_action_generate_episode,
    "create_episode_from_concept": _operator_action_create_episode_from_concept,
    "mark_episode_redo": _operator_action_mark_episode_redo,
    "approve_episode_render": _operator_action_approve_episode_render,
    "get_settings": _operator_action_get_settings,
    "scrape_content": _operator_action_scrape_content,
    "list_scraped_content": _operator_action_list_scraped_content,
    "analyze_scraped": _operator_action_analyze_scraped,
    "remix_scraped": _operator_action_remix_scraped,
    "delete_scraped_content": _operator_action_delete_scraped_content,
    "list_pending_publish": _operator_action_list_pending_publish,
    "approve_episode_publish": _operator_action_approve_episode_publish,
    "set_setting": _operator_action_set_setting,
    "list_characters": _operator_action_list_characters,
    "create_character": _operator_action_create_character,
    "update_character": _operator_action_update_character,
    "list_clients": _operator_action_list_clients,
    "get_client": _operator_action_get_client,
    "update_client_config": _operator_action_update_client_config,
    "list_library_images": _operator_action_list_library_images,
    "list_dubbing_jobs": _operator_action_list_dubbing_jobs,
    "start_dubbing": _operator_action_start_dubbing,
    "create_ugc_batch": _operator_action_create_ugc_batch,
    "url_to_ad_generate": _operator_action_url_to_ad_generate,
    "list_pending_approvals": _operator_action_list_pending_approvals,
    "approve_team_item": _operator_action_approve_team_item,
    "list_webhooks": _operator_action_list_webhooks,
    "get_analytics_summary": _operator_action_get_analytics_summary,
    "list_sequences": _operator_action_list_sequences,
    "run_sequence": _operator_action_run_sequence,
    "create_slideshow": _operator_action_create_slideshow,
    "generate_carousel_slideshow": _operator_action_generate_carousel_slideshow,
    "list_pipelines": _operator_action_list_pipelines,
    "create_pipeline": _operator_action_create_pipeline,
    "create_pipeline_from_brief": _operator_action_create_pipeline_from_brief,
    "create_pipeline_from_studio": _operator_action_create_pipeline_from_studio,
    "run_pipeline": _operator_action_run_pipeline,
    "list_caption_styles": _operator_action_list_caption_styles,
    "list_export_jobs": _operator_action_list_export_jobs,
    "create_export_job": _operator_action_create_export_job,
    "get_episode_editor_state": _operator_action_get_episode_editor_state,
    "list_audit_events": _operator_action_list_audit_events,
    "get_white_label": _operator_action_get_white_label,
    "list_users": _operator_action_list_users,
    "chat": lambda payload: _operator_chat_reply(
        str(payload.get("prompt") or ""),
        payload.get("context") if isinstance(payload.get("context"), dict) else None,
        payload.get("attachments") if isinstance(payload.get("attachments"), list) else None,
    ),
}


@contextmanager
def _user_execution_context(user_id: int):
    set_current_user(user_id)
    g.user_id = user_id
    yield


def execute_operator_action_for_user(
    user_id: int,
    action_name: str,
    payload: dict,
    context: dict | None = None,
) -> dict:
    """Run an allowlisted operator action with full autonomy (no approval gates)."""
    action_name = (action_name or "").strip()
    if action_name not in SCHEDULE_OPERATOR_ALLOWLIST:
        raise ValueError(f"Action not allowed in schedules: {action_name}")
    if action_name not in OPERATOR_ACTIONS:
        raise ValueError(f"Unknown operator action: {action_name}")
    merged = _operator_strip_null_payload(dict(payload or {}))
    merged = _operator_apply_ugc_context(merged, context)
    merged = _apply_operator_payload(merged, action_name)
    return OPERATOR_ACTIONS[action_name](merged)


def execute_scheduled_workflow_for_user(user_id: int, schedule: dict) -> dict:
    """Run workflow from schedule row; respects client autonomy unless force flag."""
    action = schedule.get("action") or {}
    wid = int(action.get("workflow_id") or 0)
    with _user_execution_context(user_id):
        w = db.get_workflow(wid)
        if not w:
            raise ValueError("workflow not found")
        cfg = dict(w["config"])
        concept = (action.get("concept") or "").strip()
        if concept:
            cfg["concept"] = concept
        cfg = _apply_workflow_steps(cfg, w.get("steps") or [])
        title = (action.get("title") or w["name"]).strip()
        if cfg.get("_title_prefix") and not action.get("title"):
            title = f"{cfg['_title_prefix']} · {title}"
        cfg.pop("_title_prefix", None)

        client_id = schedule.get("client_id") or action.get("client_id")
        ctx = {"client_id": client_id}
        force = bool(schedule.get("force_autonomous_pipeline"))
        respect = bool(schedule.get("respect_client_autonomy", 1))
        if force:
            auto_generate = True
        elif respect:
            autonomy_mode = _get_autonomy_mode(ctx)
            auto_generate = _resolve_workflow_auto_generate(action, autonomy_mode)
        else:
            auto_generate = bool(action.get("auto_generate"))

        run_id = db.create_workflow_run(
            workflow_id=wid,
            input_payload={"scheduled": True, "payload": action},
        )
        eid = db.create_episode(title, cfg)
        with db.conn() as c:
            c.execute("UPDATE episodes SET workflow_id=? WHERE id=?", (wid, eid))
        db.increment_workflow_usage(wid)
        ep = db.get_episode(eid)
        if auto_generate:
            ok, msg, code = _preflight_generation()
            if not ok:
                raise ValueError(msg)
            autonomy_mode = _get_autonomy_mode(ctx) if respect and not force else "autonomous"
            allowed, msg, _code = _gate_auto_generate(
                ep, autonomy_mode, force_generate=force,
            )
            if not allowed:
                raise ValueError(msg)
            _run_episode_generation_async(eid)
        db.finish_workflow_run(
            run_id=run_id,
            status="done",
            output_payload={
                "episode_id": eid,
                "title": title,
                "auto_generate": auto_generate,
            },
            episode_id=eid,
        )
        return {
            "episode_id": eid,
            "title": title,
            "workflow_run_id": run_id,
            "auto_generate": auto_generate,
        }


def execute_scheduled_job_action_for_user(user_id: int, schedule: dict) -> dict:
    """Enqueue episode generation for a scheduled job action."""
    import job_queue as _jq

    action = schedule.get("action") or {}
    eid = int(action.get("episode_id") or 0)
    if not eid:
        raise ValueError("episode_id required")
    with _user_execution_context(user_id):
        ep = db.get_episode(eid)
        if not ep:
            raise ValueError("episode not found")
        ok, msg, _code = _preflight_generation()
        if not ok:
            raise ValueError(msg)
        qid = _jq.enqueue(
            "generate_episode",
            {"episode_id": eid},
            user_id=user_id,
            priority=5,
        )
        return {"episode_id": eid, "job_id": qid}


def run_scheduled_job_by_id(scheduled_job_id: int, *, manual: bool = False) -> dict:
    """Execute a scheduled_jobs row (job_queue worker entrypoint)."""
    from schedule_calc import compute_next_run_at

    with app.app_context():
        with db.conn() as c:
            raw = c.execute(
                "SELECT * FROM scheduled_jobs WHERE id=?", (scheduled_job_id,),
            ).fetchone()
        if not raw:
            raise ValueError("scheduled job not found")
        row = dict(raw)
        try:
            row["action"] = _json.loads(row.get("action_json") or "{}")
        except (_json.JSONDecodeError, TypeError):
            row["action"] = {}
        user_id = int(row["user_id"])
        action_type = (row.get("action_type") or "").strip().lower()
        err_msg = None
        result = {}
        try:
            with _user_execution_context(user_id):
                if action_type == "operator":
                    action_body = row.get("action") or {}
                    op_name = (
                        action_body.get("action")
                        or action_body.get("operator_action")
                        or ""
                    ).strip()
                    op_payload = (
                        action_body.get("input")
                        if isinstance(action_body.get("input"), dict)
                        else action_body
                    )
                    ctx = {}
                    if row.get("client_id"):
                        ctx["client_id"] = row["client_id"]
                    result = execute_operator_action_for_user(
                        user_id, op_name, op_payload, context=ctx,
                    )
                elif action_type == "workflow":
                    result = execute_scheduled_workflow_for_user(user_id, row)
                elif action_type == "job":
                    result = execute_scheduled_job_action_for_user(user_id, row)
                else:
                    raise ValueError(f"unknown action_type: {action_type}")
        except Exception as exc:
            err_msg = str(exc)[:2000]
            raise
        finally:
            now = int(_time.time())
            next_at = row.get("next_run_at") if manual else None
            if next_at is None:
                next_at = compute_next_run_at(row, after_ts=now)
            db.record_scheduled_job_run(
                scheduled_job_id,
                last_error=err_msg,
                next_run_at=next_at,
            )
        return {
            "scheduled_job_id": scheduled_job_id,
            "result": result,
            "manual": manual,
        }


def scheduler_tick() -> dict:
    from scheduler import tick as _sched_tick

    db.ensure_scheduled_jobs_table()
    return {"enqueued": _sched_tick()}


@app.get("/api/operator/runs")
def api_operator_runs():
    limit = min(int(request.args.get("limit", 100)), 200)
    return jsonify(db.list_operator_runs(limit=limit))


@app.get("/api/operator/runs/<int:rid>/actions")
def api_operator_run_actions(rid):
    run = db.get_operator_run(rid)
    if not run:
        return {"error": "not found"}, 404
    return jsonify(db.list_operator_actions(rid))


@app.post("/api/operator/attachments")
@require_auth
def api_operator_upload_attachment():
    """Upload brief, avatar image, or video reference for Operator (docs, PNG/JPG/WebP, MP4/MOV/WebM)."""
    f = request.files.get("file")
    if not f:
        return {"error": "file required"}, 400
    try:
        meta = _operator_save_attachment(g.user_id, f)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return jsonify(meta), 201


@app.get("/api/operator/attachments/<attachment_id>")
@require_auth
def api_operator_get_attachment(attachment_id):
    meta = _operator_load_attachment(g.user_id, attachment_id)
    if not meta:
        return {"error": "not found"}, 404
    text = (meta.get("text") or "").strip()
    preview = text[:OPERATOR_ATTACH_PREVIEW_CHARS]
    if len(text) > OPERATOR_ATTACH_PREVIEW_CHARS:
        preview += "…"
    return jsonify({
        "attachment_id": meta.get("attachment_id"),
        "filename": meta.get("filename"),
        "char_count": meta.get("char_count", len(text)),
        "text_preview": preview,
        "text": text,
    })


@app.get("/api/content-formats")
def api_content_formats():
    from content_formats import CONTENT_FORMATS
    return jsonify(CONTENT_FORMATS)


@app.get("/api/seedance/styles")
def api_seedance_styles():
    from seedance_styles import list_seedance_styles
    return jsonify(list_seedance_styles())


@app.post("/api/operator/execute")
def api_operator_execute():
    """Operator is always fully autonomous — no autonomy_mode / approval gates."""
    db.reconcile_stale_operator_runs()
    body = request.get_json(force=True, silent=True) or {}
    prompt = (body.get("prompt") or "").strip()
    action_name = (body.get("action") or "").strip()
    payload = body.get("input") or {}
    if not isinstance(payload, dict):
        payload = {}
    ugc_context = body.get("context") if isinstance(body.get("context"), dict) else {}
    agentic = bool(body.get("agentic"))
    run_id = int(body.get("run_id") or 0)
    attachments = _operator_resolve_attachments(body, g.user_id, ugc_context)

    if run_id:
        existing = db.get_operator_run(run_id)
        if not existing:
            return {"error": "operator run not found"}, 404
        plan = existing.get("plan") or {}
        if not action_name:
            action_name = str(plan.get("action") or "").strip()
        if not payload:
            payload = plan.get("input") or {}
        if not ugc_context and isinstance(plan.get("context"), dict):
            ugc_context = plan.get("context") or {}
        if not attachments and isinstance(payload.get("attachments"), list):
            attachments = payload["attachments"]
    else:
        if not action_name:
            action_name, inferred_payload = _operator_infer_action(
                prompt, ugc_context, attachments=attachments or None,
            )
            # Prefer LLM routing for natural language that would otherwise fall back to chat,
            # or whenever the prompt looks like a video/build intent.
            if agentic or action_name == "chat" or _operator_is_video_intent(prompt):
                routed = _operator_llm_route_action(prompt, ugc_context, attachments=attachments or None)
                action_name = str(routed.get("action") or action_name).strip() or action_name
                inferred_payload = routed.get("input") if isinstance(routed.get("input"), dict) else inferred_payload
            payload = _operator_strip_null_payload({**inferred_payload, **payload})
        payload = _operator_apply_ugc_context(payload, ugc_context)
        payload = _apply_operator_payload(payload, action_name)
        if attachments:
            payload["attachments"] = attachments
        plan = {"action": action_name, "input": payload}
        if ugc_context:
            plan["context"] = ugc_context
        if attachments:
            plan["attachments"] = [{"id": a["id"], "filename": a["filename"]} for a in attachments]
        run_id = db.create_operator_run(
            prompt=prompt or f"Operator action: {action_name}",
            action_name=action_name,
            requires_approval=False,
            plan=plan,
        )

    payload = _operator_strip_null_payload(payload)
    payload = _operator_apply_ugc_context(payload, ugc_context)
    payload = _apply_operator_payload(payload, action_name)
    if attachments and "attachments" not in payload:
        payload["attachments"] = attachments
    if action_name == "chat" and (agentic or _operator_is_video_intent(prompt)):
        # Guard: never fall through to chat-only if intent is build/generate.
        action_name = "ugc_quick_build"
        payload = {**payload, "concept": (ugc_context.get("concept") or _operator_clean_concept_from_prompt(prompt) or prompt).strip()}
    if action_name == "chat":
        payload = {**payload, "prompt": prompt, "context": ugc_context}
    elif prompt and "prompt" not in payload:
        payload["prompt"] = prompt

    # Let build actions report failures against this operator run.
    if action_name in ("ugc_quick_build", "ugc_start_build"):
        payload.setdefault("operator_run_id", run_id)

    if action_name not in OPERATOR_ACTIONS:
        return {"error": f"Unsupported action: {action_name}"}, 400
    if not _operator_role_allowed(action_name):
        return {"error": f"Action '{action_name}' requires higher role"}, 403

    try:
        if agentic and prompt and not body.get("action"):
            executed = _operator_execute_agentic(prompt, ugc_context, attachments or None, run_id=run_id)
            action_name = executed.get("action") or action_name
            result = executed.get("result") or {}
        else:
            result = OPERATOR_ACTIONS[action_name](payload)
        run_status = "done"
        action_status = "done"
        if action_name in ("ugc_quick_build", "ugc_start_build") and isinstance(result, dict) and result.get("build_in_progress"):
            run_status = "running"
            action_status = "running"
        db.update_operator_run(
            run_id,
            status=run_status,
            action_name=action_name,
            approved=False,
            result=result,
        )
        db.log_operator_action(
            run_id,
            action_name=action_name,
            action_status=action_status,
            action_input=payload,
            action_output=result,
            requires_approval=False,
            approved=False,
        )
        audit_extra = {"action": action_name}
        if ugc_context:
            audit_extra["studio_mode"] = ugc_context.get("studio_mode")
            if ugc_context.get("client_id") is not None:
                audit_extra["client_id"] = ugc_context.get("client_id")
        _audit("operator_execute", "operator_run", run_id, audit_extra)
        _notify(
            g.user_id,
            "operator.done",
            f"Operator {action_name} completed (run #{run_id})",
            {"run_id": run_id, "action": action_name},
        )
        if (
            action_name == "ugc_create_plan"
            and isinstance(result, dict)
            and result.get("plan")
        ):
            plan_obj = result["plan"]
            result = {
                **result,
                "auto_continue": {
                    "action": "ugc_run_pipeline",
                    "input": {
                        "plan": plan_obj,
                        "concept": payload.get("concept") or (plan_obj.get("title") if isinstance(plan_obj, dict) else ""),
                        "hook": payload.get("hook"),
                        "angle": payload.get("angle"),
                        "music_selection": (
                            payload.get("music_selection")
                            or (ugc_context.get("music_selection") if isinstance(ugc_context, dict) else None)
                        ),
                        "auto_generate": True,
                    },
                },
            }
        return jsonify(
            {
                "run_id": run_id,
                "status": run_status,
                "action": action_name,
                "result": result,
                "operator_autonomy": OPERATOR_AUTONOMY,
            }
        )
    except ValueError as exc:
        db.update_operator_run(run_id, status="failed", error=str(exc))
        db.log_operator_action(
            run_id,
            action_name=action_name,
            action_status="failed",
            action_input=payload,
            error=str(exc),
            requires_approval=False,
            approved=False,
        )
        _audit("operator_failed", "operator_run", run_id, {"action": action_name, "error": str(exc)})
        return {"error": str(exc), "run_id": run_id}, 400
    except Exception as exc:
        db.update_operator_run(run_id, status="failed", error=str(exc))
        db.log_operator_action(
            run_id,
            action_name=action_name,
            action_status="failed",
            action_input=payload,
            error=str(exc),
            requires_approval=False,
            approved=False,
        )
        _audit("operator_failed", "operator_run", run_id, {"action": action_name, "error": str(exc)})
        _notify(
            g.user_id,
            "operator.failed",
            f"Operator {action_name} failed (run #{run_id})",
            {"run_id": run_id, "action": action_name, "error": str(exc)[:500]},
        )
        return {"error": str(exc), "run_id": run_id}, 500


# ---------- Music (genre → trending track + segment) ----------

@app.get("/api/music/genres")
def api_music_genres():
    from music_selection import (
        list_genres,
        _spotify_configured,
        _demo_fallback_allowed,
        spotify_access_status,
    )
    status = spotify_access_status(probe=_spotify_configured())
    try:
        from music_full_track import youtube_full_enabled, load_youtube_proxies
        yt_full = youtube_full_enabled()
        yt_proxies = bool(load_youtube_proxies())
    except Exception:
        yt_full = False
        yt_proxies = False
    try:
        from tiktok_sounds import tiktok_configured
        tiktok_on = tiktok_configured()
    except Exception:
        tiktok_on = False
    return jsonify({
        "genres": list_genres(),
        "spotify_configured": _spotify_configured(),
        "spotify_ready": status.get("ready", False),
        "spotify_status": status,
        "demo_fallback_available": _demo_fallback_allowed(),
        "youtube_full_enabled": yt_full,
        "youtube_proxies_configured": yt_proxies,
        "tiktok_configured": tiktok_on,
    })


@app.get("/api/music/tiktok/trending")
def api_music_tiktok_trending():
    """TikTok FYP trending sounds (requires cookies + GB proxy on disk)."""
    from tiktok_sounds import fetch_trending, get_cached_trending, list_cached_sounds

    limit = min(int(request.args.get("limit", 5)), 20)
    refresh = request.args.get("refresh", "").strip().lower() in ("1", "true", "yes")
    cached = get_cached_trending()
    if cached and cached.get("items") and not refresh:
        cached["library"] = list_cached_sounds(limit=20)
        return jsonify(cached)
    result = fetch_trending(limit=limit)
    result["library"] = list_cached_sounds(limit=20)
    return jsonify(result)


@app.get("/api/music/tiktok/library")
def api_music_tiktok_library():
    """Cached TikTok sounds with saved title + artist metadata."""
    from tiktok_sounds import list_cached_sounds, tiktok_configured

    if not tiktok_configured():
        return jsonify({"ok": False, "items": [], "error": "tiktok_not_configured"}), 503
    items = list_cached_sounds(limit=min(int(request.args.get("limit", 30)), 50))
    return jsonify({"ok": bool(items), "items": items})


@app.post("/api/music/tiktok/from-url")
def api_music_tiktok_from_url():
    """Download TikTok audio + return song title, artist, and music_selection for UGC."""
    from tiktok_sounds import download_sound_for_ugc, tiktok_configured

    if not tiktok_configured():
        return jsonify({"ok": False, "error": "tiktok_not_configured"}), 503

    body = request.get_json(force=True, silent=True) or {}
    url = (body.get("url") or "").strip()
    if not url or "tiktok.com" not in url:
        return jsonify({"ok": False, "error": "invalid_tiktok_url"}), 400

    try:
        duration_s = float(body.get("duration_s", 30))
    except (TypeError, ValueError):
        duration_s = 30.0

    feed_hint = body.get("feed_hint") if isinstance(body.get("feed_hint"), dict) else None
    result = download_sound_for_ugc(url, segment_duration_s=duration_s, feed_hint=feed_hint)
    if not result.get("ok"):
        return jsonify(result), 502
    return jsonify(
        {
            "ok": True,
            "title": result.get("title"),
            "artist": result.get("artist"),
            "metadata": result.get("metadata"),
            "music_selection": result.get("music_selection"),
            "path": result.get("path"),
            "size_bytes": result.get("size_bytes"),
        }
    )


def _resolve_server_video_path(raw: str | None) -> Path | None:
    """Allow analysis only under project data/output and uploads."""
    if not raw or not isinstance(raw, str):
        return None
    raw = raw.strip().replace("\\", "/")
    # Accept /api/... URLs from same host (strip to path if mapped)
    if raw.startswith("/api/"):
        raw = raw.split("/api/", 1)[-1]
    p = Path(raw)
    if not p.is_absolute():
        p = (ROOT / p).resolve()
    else:
        p = p.resolve()
    allowed_roots = (
        (DATA_DIR / "output").resolve(),
        (DATA_DIR / "uploads").resolve(),
        OUTPUT_DIR.resolve(),
        UPLOAD_DIR.resolve(),
        ROOT.resolve(),
    )
    for root in allowed_roots:
        try:
            p.relative_to(root)
            if p.is_file() and p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv", ".m4v"):
                return p
        except ValueError:
            continue
    return None


def _episode_atlas_prediction_id(ep: dict | None) -> str | None:
    """Atlas prediction id from UGC render_meta (for CDN recovery)."""
    if not ep:
        return None
    cfg = ep.get("config") or {}
    for key in ("atlas_prediction_id",):
        pid = (cfg.get(key) or "").strip()
        if pid:
            return pid
    render_meta = cfg.get("render_meta")
    if isinstance(render_meta, dict):
        pid = (render_meta.get("atlas_prediction_id") or "").strip()
        if pid:
            return pid
        sections = render_meta.get("sections")
        if isinstance(sections, list) and sections:
            last = sections[-1]
            if isinstance(last, dict):
                pid = (last.get("atlas_prediction_id") or "").strip()
                if pid:
                    return pid
    return None


def _episode_remote_output_url(ep: dict | None) -> str | None:
    """Atlas/Replicate CDN URL saved at render time (survives ephemeral local disk)."""
    if not ep:
        return None
    cfg = ep.get("config") or {}
    storage_url = (cfg.get("storage_output_url") or "").strip()
    if storage_url.startswith("http"):
        return storage_url
    for key in ("remote_output_url", "seedance_output_url", "atlas_output_url"):
        url = (cfg.get(key) or "").strip()
        if url.startswith("http"):
            return url
    render_meta = cfg.get("render_meta")
    if isinstance(render_meta, dict):
        url = (render_meta.get("remote_output_url") or "").strip()
        if url.startswith("http"):
            return url
        sections = render_meta.get("sections")
        if isinstance(sections, list) and sections:
            last = sections[-1]
            if isinstance(last, dict):
                url = (last.get("remote_output_url") or "").strip()
                if url.startswith("http"):
                    return url
    return None


def _recover_episode_output_file(eid: int, remote_url: str) -> Path | None:
    """Re-download remote render to episode output dir when local file was lost."""
    ep_dir = OUTPUT_DIR / f"episode_{eid}"
    ep_dir.mkdir(parents=True, exist_ok=True)
    target = ep_dir / "final_recovered.mp4"
    try:
        r = _requests.get(remote_url, timeout=600, stream=True)
        r.raise_for_status()
        with open(target, "wb") as fh:
            for chunk in r.iter_content(chunk_size=65536):
                fh.write(chunk)
        db.update_episode(eid, output_path=_persist_episode_output(eid, target))
        return target
    except Exception as exc:
        logger.warning(
            "episode.output.recover_failed episode_id=%s error=%s",
            eid, str(exc)[:300],
        )
        return None


def _resolve_episode_video_source(eid: int, ep: dict) -> str | Path | None:
    """Local MP4 path or remote URL suitable for Gemini video scoring."""
    local = _resolve_episode_output_file(eid, ep.get("output_path"))
    if local:
        return local

    op = (ep.get("output_path") or "").strip()
    if op.startswith("http://") or op.startswith("https://"):
        return op

    remote = _episode_remote_output_url(ep)
    if remote:
        recovered = _recover_episode_output_file(eid, remote)
        if recovered:
            return recovered
        return remote

    playback = _episode_playback_url(ep, probe_remote=False)
    if playback and playback.startswith("http"):
        return playback
    return None


def _virality_score_is_stale_placeholder(ep: dict, score: dict | None) -> bool:
    """Detect script scores computed from recovered placeholder metadata."""
    if not isinstance(score, dict) or score.get("watched_video"):
        return False
    from virality_scoring.episode import build_script_text, _parse_episode_config

    cfg = _parse_episode_config(ep)
    if cfg.get("recovered_from_storage"):
        return True
    if build_script_text(ep):
        return False
    suggestion = str(score.get("suggestion") or "").lower()
    flaws = score.get("flaws") or []
    for flaw in flaws:
        if not isinstance(flaw, dict):
            continue
        text = " ".join(
            str(flaw.get(k) or "")
            for k in ("title", "evidence", "fix", "category")
        ).lower()
        if "no product" in text or "recovered ugc build" in text:
            return True
    if "recovered ugc build" in suggestion:
        return True
    return False


def _resolve_episode_output_file(eid: int, raw_path: str | None) -> Path | None:
    """Resolve episode render MP4 (DB path or standard output dirs)."""
    resolved = _resolve_server_video_path(raw_path)
    if resolved:
        return resolved
    for candidate in (
        OUTPUT_DIR / f"episode_{eid}" / "final.mp4",
        OUTPUT_DIR / f"episode_{eid}" / "stitched.mp4",
        OUTPUT_DIR / f"episode_{eid}" / "final_recovered.mp4",
        OUTPUT_DIR / f"ep{eid:03d}" / "final.mp4",
        OUTPUT_DIR / f"ep{eid:03d}" / "stitched.mp4",
    ):
        if candidate.is_file():
            return candidate
    return None


def _save_studio_upload_video(file_storage, user_id: int) -> dict | None:
    """Persist studio reference video for vibe/volume analysis."""
    if not file_storage or not file_storage.filename:
        return None
    ext = Path(file_storage.filename).suffix.lower()
    if ext not in (".mp4", ".mov", ".webm", ".mkv", ".m4v"):
        ext = ".mp4"
    studio_dir = UPLOAD_DIR / "studio" / str(user_id)
    studio_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{int(_time.time())}_{secrets.token_hex(4)}{ext}"
    target = studio_dir / fname
    file_storage.save(target)
    rel = str(target.relative_to(ROOT)).replace("\\", "/")
    return {
        "path": rel,
        "url": f"/api/library/videos/file?path={rel}",
        "filename": fname,
    }


@app.post("/api/music/analyze-volume")
def api_music_analyze_volume():
    """Analyze a video and recommend background music mix level."""
    body = request.get_json(force=True, silent=True) or {}
    video_path = body.get("video_path") or body.get("path")
    resolved = _resolve_server_video_path(video_path)
    if not resolved:
        return jsonify({
            "ok": False,
            "error": "video_path required (under data/output or data/uploads)",
            "recommended_volume": 0.20,
        }), 400

    from music_volume_analyzer import analyze_video_for_music_volume
    result = analyze_video_for_music_volume(resolved)
    return jsonify(result)


@app.post("/api/music/suggest")
def api_music_suggest():
    """Pick a trending/performing track + smart segment for video duration."""
    body: dict = {}
    resolved = None
    if request.content_type and "multipart/form-data" in request.content_type:
        genres_raw = request.form.get("genres") or "[]"
        try:
            body = dict(request.form)
            genres = _json.loads(genres_raw) if genres_raw.startswith("[") else [
                g.strip() for g in genres_raw.split(",") if g.strip()
            ]
        except Exception:
            genres = []
        body["genres"] = genres
        vf = request.files.get("video")
        if vf:
            uid = getattr(g, "user_id", 0) or 0
            saved = _save_studio_upload_video(vf, uid)
            if saved:
                resolved = _resolve_server_video_path(saved["path"])
    else:
        body = request.get_json(force=True, silent=True) or {}

    genres = body.get("genres") or []
    if isinstance(genres, str):
        genres = [g.strip() for g in genres.split(",") if g.strip()]
    try:
        duration_s = float(body.get("duration_s", 30))
    except (TypeError, ValueError):
        duration_s = 30.0

    vibe = {
        "mood": body.get("mood"),
        "energy": body.get("energy"),
        "pace": body.get("pace"),
        "hook_text": body.get("hook_text") or body.get("hook"),
        "visual_vibe": body.get("visual_vibe"),
    }
    allow_demo = body.get("allow_demo_fallback")
    if allow_demo is not None:
        allow_demo = bool(allow_demo)

    if resolved is None:
        video_path = body.get("video_path") or body.get("path")
        resolved = _resolve_server_video_path(video_path)

    from music_selection import suggest_music
    youtube_url = (body.get("youtube_url") or body.get("full_track_url") or "").strip() or None
    try:
        result = suggest_music(
            genres,
            duration_s=duration_s,
            vibe=vibe,
            video_path=str(resolved) if resolved else None,
            youtube_url=youtube_url,
            allow_demo_fallback=allow_demo,
        )
    except Exception as exc:
        logger.exception("music_suggest_failed genres=%s", genres)
        return jsonify({
            "error": f"Music suggest failed: {str(exc)[:300]}",
            "ok": False,
        }), 500

    if result.get("error"):
        status = 503 if result.get("requires_spotify") else 400
        return jsonify(result), status

    auto_volume = body.get("auto_volume")
    if auto_volume is None:
        auto_volume = True
    elif isinstance(auto_volume, str):
        auto_volume = auto_volume.strip().lower() not in ("0", "false", "no", "")
    result["auto_volume"] = bool(auto_volume)
    if resolved:
        result["video_path"] = str(resolved.relative_to(ROOT)).replace("\\", "/")

    if resolved and auto_volume:
        try:
            from music_volume_analyzer import analyze_video_for_music_volume
            vol_analysis = analyze_video_for_music_volume(resolved)
            result["volume_analysis"] = vol_analysis
            if vol_analysis.get("ok"):
                result["recommended_volume"] = vol_analysis["recommended_volume"]
                result["volume_reason"] = vol_analysis.get("reason")
                result["has_speech"] = vol_analysis.get("has_speech")
                result["measured_lufs"] = vol_analysis.get("measured_lufs")
        except Exception as exc:
            logger.warning("music_volume_analysis_failed: %s", exc)

    return jsonify(result)


@app.post("/api/music/resolve-full")
def api_music_resolve_full():
    """Download full audio for a Spotify/iTunes-identified track (YouTube via yt-dlp)."""
    body = request.get_json(force=True, silent=True) or {}
    artist = (body.get("artist") or "").strip()
    title = (body.get("title") or "").strip()
    spotify_id = body.get("spotify_id") or body.get("track_id")
    youtube_url = (body.get("youtube_url") or body.get("full_track_url") or "").strip()
    if not artist and not title and not youtube_url:
        return jsonify({"ok": False, "error": "artist+title or youtube_url required"}), 400

    from music_full_track import download_youtube_audio, youtube_full_enabled

    if not youtube_full_enabled():
        return jsonify({
            "ok": False,
            "error": "MUSIC_YOUTUBE_FULL is disabled on server",
        }), 503

    result = download_youtube_audio(
        artist=artist,
        title=title,
        spotify_id=str(spotify_id).replace("spotify_", "") if spotify_id else None,
        youtube_url=youtube_url or None,
        expected_duration_s=float(body.get("expected_duration_s") or 0) or None,
    )
    if result.get("ok") and result.get("path"):
        from music_full_track import full_track_relative_path
        p = Path(result["path"])
        result["full_track_path"] = result.get("full_track_path") or full_track_relative_path(p)
    return jsonify(result)


@app.get("/api/music/library/<path:relpath>")
def api_music_library_file(relpath: str):
    """Stream a cached music_library file (full tracks, segments, previews)."""
    if not relpath or ".." in relpath or relpath.startswith(("/", "\\")):
        return {"error": "invalid path"}, 400
    from music import MUSIC_DIR

    root = MUSIC_DIR.resolve()
    path = (MUSIC_DIR / relpath).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return {"error": "invalid path"}, 400
    if not path.is_file():
        return {"error": "not found"}, 404
    ext = path.suffix.lower()
    mime = {
        ".m4a": "audio/mp4",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".aac": "audio/aac",
        ".ogg": "audio/ogg",
    }.get(ext, "application/octet-stream")
    return send_file(str(path), mimetype=mime, as_attachment=False, download_name=path.name)


# ---------- UGC Studio (ASK / PLAN / BUILD) ----------

@app.post("/api/ugc_studio/chat")
def api_ugc_studio_chat():
    """ASK mode: chat with AI about angles, hooks, ideas."""
    body = request.get_json(force=True, silent=True) or {}
    messages = body.get("messages", [])
    context = body.get("context", {})

    if not messages:
        return {"error": "messages required"}, 400

    try:
        from script_generator import call_llm
    except ImportError:
        call_llm = None

    system = prompt_templates.get_chat_system_prompt() + _brand_kit_prompt_suffix()
    if context:
        try:
            ctx_blob = _json.dumps(context, ensure_ascii=False)[:2000]
            system += f"\n\nStudio context:\n{ctx_blob}"
        except (TypeError, ValueError):
            pass

    llm_messages = [{"role": "system", "content": system}]
    for m in messages[-10:]:
        llm_messages.append({"role": m.get("role", "user"), "content": m.get("content", "")})

    ideas = None
    reply_text = ""

    if call_llm:
        try:
            import json as _j
            raw = call_llm(llm_messages, json_mode=True)
            try:
                parsed = _j.loads(raw)
                reply_text = parsed.get("reply", raw)
                if "ideas" in parsed and isinstance(parsed["ideas"], list):
                    for idea in parsed["ideas"]:
                        if "id" not in idea:
                            idea["id"] = _uuid.uuid4().hex[:8]
                    ideas = parsed["ideas"]
            except _j.JSONDecodeError:
                reply_text = raw
        except Exception as exc:
            reply_text = f"I'd love to help! Tell me about your product and target audience. (LLM error: {exc})"
    else:
        reply_text = (
            "I'd love to help brainstorm UGC ideas! Tell me:\n"
            "1. What's your product/niche?\n"
            "2. Who's your target audience?\n"
            "3. What platform (TikTok, Reels, Shorts)?\n"
            "4. Any styles you like (POV, testimonial, before-after)?"
        )

    result = {"reply": reply_text}
    if ideas:
        result["ideas"] = ideas
    return jsonify(result)


@app.post("/api/ugc_studio/ideas")
@limiter.limit("10/minute")
def api_ugc_studio_ideas():
    """Generate N video ideas from a prompt."""
    body = request.get_json(force=True, silent=True) or {}
    prompt = body.get("prompt", "")
    count = min(int(body.get("count", 5)), 20)
    niche = body.get("niche", "")

    try:
        from script_generator import call_llm
        import json as _j
    except ImportError:
        return {"ideas": [
            {"id": _uuid.uuid4().hex[:8], "title": f"Idea {i+1}", "hook": f"POV: idea {i+1}",
             "angle": "general", "description": f"Sample idea {i+1} for: {prompt}"}
            for i in range(count)
        ]}

    system = prompt_templates.get_ideas_system_prompt(niche, count) + _brand_kit_prompt_suffix()

    try:
        raw = call_llm(
            [{"role": "system", "content": system},
             {"role": "user", "content": prompt}],
            json_mode=True,
        )
        parsed = _j.loads(raw)
        ideas = parsed.get("ideas", [])
        for idea in ideas:
            if "id" not in idea:
                idea["id"] = _uuid.uuid4().hex[:8]
        return jsonify({"ideas": ideas[:count]})
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.post("/api/ugc_studio/plan")
@limiter.limit("8/minute")
def api_ugc_studio_plan():
    """PLAN mode: generate a full storyboard from an idea."""
    body = request.get_json(force=True, silent=True) or {}
    idea = body.get("idea", {})
    avatar_style = body.get("avatar_style", "ugc_talking_head")
    seedance_style_id = (body.get("seedance_style_id") or "").strip() or None
    duration_s = int(
        body.get("duration_s") or _ugc_default_duration_s(avatar_style)
    )
    num_sections = _ugc_resolve_num_sections(
        avatar_style,
        duration_s,
        int(body.get("num_sections", 4)),
        seedance_style_id=seedance_style_id,
    )

    if not idea.get("description"):
        return {"error": "idea.description required"}, 400

    try:
        from script_generator import call_llm
        import json as _j
    except ImportError:
        call_llm = None

    plan_id = _uuid.uuid4().hex[:12]
    sec_duration = max(3, duration_s // num_sections)

    if call_llm:
        system = (
            prompt_templates.get_plan_system_prompt(avatar_style, duration_s, num_sections)
            + _brand_kit_prompt_suffix()
        )
        user_prompt = (
            f"Title: {idea.get('title', 'Untitled')}\n"
            f"Hook: {idea.get('hook', '')}\n"
            f"Angle: {idea.get('angle', '')}\n"
            f"Description: {idea.get('description', '')}"
        )
        try:
            raw = call_llm(
                [{"role": "system", "content": system},
                 {"role": "user", "content": user_prompt}],
                json_mode=True,
            )
            parsed = _j.loads(raw)
            sections = _ugc_enforce_plan_sections(
                parsed.get("sections", []),
                num_sections=num_sections,
                duration_s=duration_s,
            )
            for i, s in enumerate(sections):
                s.setdefault("id", _uuid.uuid4().hex[:8])
                s.setdefault("order", i)
                s["status"] = "done"
                s["image_url"] = None
        except Exception as exc:
            return {"error": f"LLM plan generation failed: {exc}"}, 500
    else:
        sections = [
            {
                "id": _uuid.uuid4().hex[:8], "order": i,
                "label": ["Hook", "Problem", "Solution", "Proof", "CTA", "Outro", "Extra1", "Extra2", "Extra3", "Extra4"][i],
                "script": f"[Section {i+1} script for: {idea.get('title', '')}]",
                "image_prompt": f"[Image prompt for section {i+1}]",
                "motion_prompt": f"[Motion prompt for section {i+1}]",
                "duration_s": sec_duration,
                "image_url": None,
                "status": "done",
            }
            for i in range(num_sections)
        ]

    from seedance_styles import resolve_seedance_style

    resolved_style = resolve_seedance_style(seedance_style_id, avatar_style)
    plan = {
        "id": plan_id,
        "title": idea.get("title", "Untitled"),
        "hook": idea.get("hook", ""),
        "angle": idea.get("angle", ""),
        "target_seconds": duration_s,
        "sections": sections,
        "avatar_style": avatar_style,
        "seedance_style_id": resolved_style.get("id"),
        "status": "draft",
    }
    return jsonify(plan)


@app.post("/api/ugc_studio/plan/<plan_id>/section/<section_id>/regen")
def api_ugc_studio_regen_section(plan_id, section_id):
    """Regenerate a single section of a plan."""
    try:
        from script_generator import call_llm
        import json as _j
    except ImportError:
        return {
            "id": section_id, "order": 0, "label": "Regenerated",
            "script": "[Regenerated script]", "image_prompt": "[Regenerated image prompt]",
            "motion_prompt": "[Regenerated motion prompt]", "duration_s": 8,
            "image_url": None, "status": "done",
        }

    system = (
        "Regenerate this video section with a fresh creative take. "
        "Return JSON with: id, order, label, script, image_prompt, motion_prompt, duration_s. "
        "Keep it punchy and engaging."
    )
    try:
        raw = call_llm(
            [{"role": "system", "content": system},
             {"role": "user", "content": f"Regenerate section {section_id} with a new angle."}],
            json_mode=True,
        )
        section = _j.loads(raw)
        section["id"] = section_id
        section["status"] = "done"
        section["image_url"] = None
        return jsonify(section)
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.post("/api/ugc_studio/build")
@limiter.limit("5/minute")
def api_ugc_studio_build():
    """BUILD: execute a full plan into a video. Returns SSE stream."""
    body = request.get_json(force=True, silent=True) or {}
    plan = body.get("plan")
    if not plan or not plan.get("sections"):
        return {"error": "plan with sections required"}, 400

    creative_score = body.get("creative_score")
    if isinstance(creative_score, str):
        try:
            creative_score = _json.loads(creative_score)
        except (_json.JSONDecodeError, TypeError):
            creative_score = None
    force_build = bool(body.get("force_build"))
    gate_ok, gate_msg = _ugc_pre_render_score_gate(
        creative_score if isinstance(creative_score, dict) else None,
        force_build=force_build,
    )
    if not gate_ok:
        return jsonify({"error": gate_msg, "creative_score": creative_score}), 403

    charge_key = (
        body.get("charge_id")
        or request.headers.get("Idempotency-Key")
        or f"ugc-build-{g.user_id}-{_uuid.uuid4().hex[:12]}"
    )
    build_credits, build_cost_est = _ugc_build_credit_estimate(body, plan)
    ok, msg, code, extra = _charge_generation_credits(
        amount=build_credits,
        cost_usd=build_cost_est.get("cogs_usd"),
        idempotency_key=charge_key,
        reference_id=str(plan.get("id") or ""),
    )
    if not ok:
        return jsonify({"error": msg, **extra}), code
    extra["credits_charged"] = build_credits
    extra["cost_estimate_usd"] = build_cost_est.get("cogs_usd")

    uid = g.user_id
    music_selection = body.get("music_selection")
    concept = (body.get("concept") or plan.get("title") or plan.get("hook") or "").strip()
    video_model = body.get("video_model") or plan.get("video_model") or "seedance_2.0_fast"
    image_model = body.get("image_model") or "gpt_image_2"
    voice_model = body.get("voice_model") or "native"
    use_native_audio = body.get("use_native_audio")
    skip_image_gen = body.get("skip_image_gen")
    if skip_image_gen is None:
        skip_image_gen = body.get("use_existing_refs_only")
    reference_media = body.get("reference_media") or []
    reference_images = body.get("reference_images") or []
    face_reference_media = body.get("face_reference_media")
    face_reference = body.get("face_reference")
    face_cutout = body.get("face_cutout")
    auto_face_cutout = body.get("auto_face_cutout")
    auto_edit = _ugc_studio_bool_flag(body.get("auto_edit"), default=True)
    aspect_ratio = _ugc_video_aspect_ratio(
        body.get("aspect_ratio") or body.get("format") or plan.get("aspect_ratio")
    )
    plan_avatar = plan.get("avatar_style", "ugc_talking_head")
    seedance_style_id = (
        body.get("seedance_style_id") or plan.get("seedance_style_id") or ""
    ).strip() or None
    clone_id = body.get("clone_id")
    if clone_id is not None and clone_id != "":
        try:
            clone_id = int(clone_id)
        except (TypeError, ValueError):
            clone_id = None
    plan_section_count = len(plan.get("sections") or [])
    if plan_section_count > 1:
        duration_s = max(
            int(body.get("duration_s") or 0),
            int(plan.get("target_seconds") or 0),
            plan_section_count * 15,
        )
    else:
        duration_s = int(
            body.get("duration_s")
            or plan.get("target_seconds")
            or _ugc_default_duration_s(plan_avatar)
        )
    num_sections = _ugc_resolve_num_sections(
        plan_avatar,
        duration_s,
        int(body.get("num_sections") or plan_section_count or 4),
        seedance_style_id=seedance_style_id,
    )
    _log_generation_analytics("ugc_build_start", body=body, plan=plan)

    def _generate():
        import auth as _auth

        _auth.set_current_user(uid)

        def _run(on_log):
            return _ugc_studio_execute_build(
                concept,
                avatar_style=plan_avatar,
                duration_s=duration_s,
                num_sections=num_sections,
                music_selection=music_selection,
                video_model=video_model,
                image_model=image_model,
                voice_model=voice_model,
                use_native_audio=use_native_audio,
                skip_image_gen=skip_image_gen,
                reference_media=reference_media,
                reference_images=reference_images,
                face_reference_media=face_reference_media,
                face_reference=face_reference,
                face_cutout=face_cutout,
                auto_face_cutout=auto_face_cutout,
                auto_edit=auto_edit,
                plan=plan,
                on_log=on_log,
                seedance_style_id=seedance_style_id,
                aspect_ratio=aspect_ratio,
                clone_id=clone_id,
                creative_score=creative_score if isinstance(creative_score, dict) else None,
            )

        yield from _ugc_studio_sse_stream(_run, user_id=uid)

    return app.response_class(
        _generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/ugc_studio/quick_build")
@limiter.limit("5/minute")
def api_ugc_studio_quick_build():
    """BUILD mode: concept → plan → build in one shot. SSE stream."""
    body = request.get_json(force=True, silent=True) or {}
    concept = (body.get("concept") or "").strip()
    if not concept:
        return {"error": "concept required"}, 400

    creative_score = body.get("creative_score")
    if isinstance(creative_score, str):
        try:
            creative_score = _json.loads(creative_score)
        except (_json.JSONDecodeError, TypeError):
            creative_score = None
    force_build = bool(body.get("force_build"))
    gate_ok, gate_msg = _ugc_pre_render_score_gate(
        creative_score if isinstance(creative_score, dict) else None,
        force_build=force_build,
    )
    if not gate_ok:
        return jsonify({"error": gate_msg, "creative_score": creative_score}), 403

    charge_key = (
        body.get("charge_id")
        or request.headers.get("Idempotency-Key")
        or f"ugc-quick-{g.user_id}-{_uuid.uuid4().hex[:12]}"
    )
    build_credits, build_cost_est = _ugc_build_credit_estimate(body)
    ok, msg, code, extra = _charge_generation_credits(
        amount=build_credits,
        cost_usd=build_cost_est.get("cogs_usd"),
        idempotency_key=charge_key,
        reference_id=concept[:64],
    )
    if not ok:
        return jsonify({"error": msg, **extra}), code
    extra["credits_charged"] = build_credits
    extra["cost_estimate_usd"] = build_cost_est.get("cogs_usd")

    avatar_style = body.get("avatar_style", "ugc_talking_head")
    seedance_style_id = (body.get("seedance_style_id") or "").strip() or None
    duration_s = int(
        body.get("duration_s") or _ugc_default_duration_s(avatar_style)
    )
    num_sections = _ugc_resolve_num_sections(
        avatar_style, duration_s, int(body.get("num_sections", 4)),
        seedance_style_id=seedance_style_id,
    )
    music_selection = body.get("music_selection")
    video_model = body.get("video_model") or "seedance_2.0_fast"
    image_model = body.get("image_model") or "gpt_image_2"
    voice_model = body.get("voice_model") or "native"
    use_native_audio = body.get("use_native_audio")
    skip_image_gen = body.get("skip_image_gen")
    if skip_image_gen is None:
        skip_image_gen = body.get("use_existing_refs_only")
    reference_media = body.get("reference_media") or []
    reference_images = body.get("reference_images") or []
    face_reference_media = body.get("face_reference_media")
    face_reference = body.get("face_reference")
    face_cutout = body.get("face_cutout")
    auto_face_cutout = body.get("auto_face_cutout")
    auto_edit = _ugc_studio_bool_flag(body.get("auto_edit"), default=True)
    aspect_ratio = _ugc_video_aspect_ratio(
        body.get("aspect_ratio") or body.get("format")
    )
    clone_id = body.get("clone_id")
    if clone_id is not None and clone_id != "":
        try:
            clone_id = int(clone_id)
        except (TypeError, ValueError):
            clone_id = None
    uid = g.user_id
    _log_generation_analytics("ugc_quick_build_start", body=body)

    def _generate():
        import auth as _auth

        _auth.set_current_user(uid)

        def _run(on_log):
            return _ugc_studio_execute_build(
                concept,
                avatar_style=avatar_style,
                duration_s=duration_s,
                num_sections=num_sections,
                music_selection=music_selection,
                auto_edit=auto_edit,
                video_model=video_model,
                image_model=image_model,
                voice_model=voice_model,
                use_native_audio=use_native_audio,
                skip_image_gen=skip_image_gen,
                reference_media=reference_media,
                reference_images=reference_images,
                face_reference_media=face_reference_media,
                face_reference=face_reference,
                face_cutout=face_cutout,
                auto_face_cutout=auto_face_cutout,
                on_log=on_log,
                seedance_style_id=seedance_style_id,
                aspect_ratio=aspect_ratio,
                clone_id=clone_id,
                creative_score=creative_score if isinstance(creative_score, dict) else None,
            )

        yield from _ugc_studio_sse_stream(_run, user_id=uid)

    return app.response_class(
        _generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/ugc_studio/slideshow")
def api_ugc_studio_slideshow():
    """Generate IG/TikTok photo slideshow: plan slides, GPT Image 2 images, text overlay, sequence.

    Body: concept (required), slide_count, platform, name, folder_id,
    avatar_id, actor_id, face_reference_media, reference_avatars, reference_media,
    reference_image_url (legacy URL/path).
    """
    body = request.get_json(force=True, silent=True) or {}
    concept = (body.get("concept") or body.get("prompt") or "").strip()
    if not concept:
        return {"error": "concept required"}, 400
    slide_count = int(body.get("slide_count") or 5)
    platform = body.get("platform") or "ig_carousel"
    logger.info(
        "slideshow_start user_id=%s slide_count=%s platform=%s",
        getattr(g, "user_id", 0),
        slide_count,
        platform,
    )
    try:
        import slideshow_generator

        ref_path = _ugc_studio_resolve_slideshow_reference_path(body)
        ref_url = (body.get("reference_image_url") or "").strip() or None
        result = slideshow_generator.generate_slideshow(
            concept,
            slide_count=slide_count,
            platform=platform,
            name=(body.get("name") or "").strip() or None,
            folder_id=body.get("folder_id"),
            reference_image_url=ref_url if not ref_path else None,
            reference_image_path=ref_path,
            upload_dir=UPLOAD_DIR,
            repo_root=Path(__file__).parent,
        )
        result["reference_resolved"] = bool(ref_path or ref_url)
        logger.info(
            "slideshow_done user_id=%s sequence_id=%s generated=%s/%s",
            getattr(g, "user_id", 0),
            result.get("sequence_id"),
            result.get("generated"),
            result.get("slide_count"),
        )
        return jsonify(result), 201
    except ValueError as exc:
        logger.warning("slideshow_failed user_id=%s error=%s", getattr(g, "user_id", 0), exc)
        return {"error": str(exc)}, 400
    except Exception as exc:
        logger.exception("slideshow_failed user_id=%s", getattr(g, "user_id", 0))
        return {"error": str(exc)}, 500


@app.post("/api/ugc_studio/batch")
def api_ugc_studio_batch():
    """Create a batch job: N ideas × M variations."""
    body = request.get_json(force=True, silent=True) or {}
    ideas = body.get("ideas", [])
    variations = min(int(body.get("variations_per_idea", 10)), 50)
    avatar_style = body.get("avatar_style", "ugc_talking_head")

    if not ideas:
        return {"error": "ideas required"}, 400

    name = f"Batch {len(ideas)} ideas × {variations}"
    bid = db.create_ugc_batch(name, ideas, variations, avatar_style=avatar_style)
    uid = g.user_id
    threading.Thread(
        target=_run_ugc_batch_worker,
        args=(bid, uid),
        daemon=True,
    ).start()
    row = db.get_ugc_batch(bid)
    return jsonify(_ugc_batch_to_api(row) if row else {"id": bid, "status": "queued"})


@app.get("/api/ugc_studio/batch/<int:bid>")
def api_ugc_studio_batch_status(bid):
    """Get batch job status."""
    row = db.get_ugc_batch(bid)
    if not row:
        return {"error": "not found"}, 404
    return jsonify(_ugc_batch_to_api(row))


@app.get("/api/ugc_studio/batches")
def api_ugc_studio_list_batches():
    """List batch jobs for current user."""
    rows = db.list_ugc_batches()
    return jsonify([_ugc_batch_to_api(r) for r in rows])


@app.get("/api/ugc_studio/seedance_styles")
def api_ugc_studio_seedance_styles():
    """Seedance shot formats (EX1–EX27) for UGC Studio Build/Plan."""
    from seedance_styles import list_seedance_styles

    return jsonify(
        [
            {
                "id": s["id"],
                "name": s["name"],
                "ref": s["ref"],
                "description": s["description"],
            }
            for s in list_seedance_styles()
        ]
    )


@app.get("/api/ugc_studio/formats")
def api_ugc_studio_list_formats():
    """List builtin + user Seedance UGC formats (summary fields)."""
    from seedance_format_registry import format_row_to_summary, list_builtin_format_summaries

    builtins = list_builtin_format_summaries()
    users = [format_row_to_summary(row) for row in db.list_seedance_user_formats()]
    return jsonify({"formats": builtins + users})


@app.get("/api/ugc_studio/formats/<path:fmt_id>")
def api_ugc_studio_get_format(fmt_id: str):
    """Return full format definition (builtin or user-owned)."""
    from seedance_format_registry import format_row_to_api, get_builtin_format, parse_user_format_public_id

    builtin = get_builtin_format(fmt_id)
    if builtin:
        return jsonify({"format": builtin})
    user_id = parse_user_format_public_id(fmt_id)
    if user_id is None:
        return jsonify({"error": "Format not found"}), 404
    row = db.get_seedance_user_format(user_id)
    if not row:
        return jsonify({"error": "Format not found"}), 404
    return jsonify({"format": format_row_to_api(row)})


@app.post("/api/ugc_studio/formats")
def api_ugc_studio_create_format():
    """Create a user-owned Seedance format."""
    from seedance_format_registry import FormatValidationError, format_row_to_api, validate_format_payload

    body = request.get_json(silent=True) or {}
    try:
        validated = validate_format_payload(body)
    except FormatValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    fid = db.create_seedance_user_format(**validated)
    row = db.get_seedance_user_format(fid)
    return jsonify({"format": format_row_to_api(row)}), 201


@app.put("/api/ugc_studio/formats/<path:fmt_id>")
def api_ugc_studio_update_format(fmt_id: str):
    """Update a user-owned Seedance format."""
    from seedance_format_registry import (
        FormatValidationError,
        format_row_to_api,
        parse_user_format_public_id,
        validate_format_payload,
    )

    user_id = parse_user_format_public_id(fmt_id)
    if user_id is None:
        return jsonify({"error": "User formats only; builtin formats are read-only"}), 400
    existing = db.get_seedance_user_format(user_id)
    if not existing:
        return jsonify({"error": "Format not found"}), 404
    body = request.get_json(silent=True) or {}
    try:
        validated = validate_format_payload(body, partial=True)
    except FormatValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    row = db.update_seedance_user_format(user_id, **validated)
    return jsonify({"format": format_row_to_api(row)})


@app.delete("/api/ugc_studio/formats/<path:fmt_id>")
def api_ugc_studio_delete_format(fmt_id: str):
    """Delete a user-owned Seedance format."""
    from seedance_format_registry import parse_user_format_public_id

    user_id = parse_user_format_public_id(fmt_id)
    if user_id is None:
        return jsonify({"error": "User formats only; builtin formats cannot be deleted"}), 400
    if not db.delete_seedance_user_format(user_id):
        return jsonify({"error": "Format not found"}), 404
    return jsonify({"ok": True, "id": fmt_id})


@app.post("/api/ugc_studio/formats/<path:fmt_id>/preview")
def api_ugc_studio_preview_format(fmt_id: str):
    """Assemble motion_prompt from canonical_block + placeholder values."""
    from seedance_format_registry import (
        format_row_to_api,
        get_builtin_format,
        parse_user_format_public_id,
        render_format_prompt,
        section_to_placeholder_values,
    )
    from seedance_prompt_builder import preview_prompt_from_section

    body = request.get_json(silent=True) or {}
    placeholder_values = body.get("placeholder_values")
    if not isinstance(placeholder_values, dict):
        placeholder_values = section_to_placeholder_values(body.get("section") or body)

    builtin = get_builtin_format(fmt_id)
    if builtin:
        linked = (builtin.get("seedance_style_id") or "").strip()
        section = dict(body.get("section") or {})
        section.setdefault("placeholder_values", placeholder_values)
        motion_prompt = preview_prompt_from_section(
            section,
            segment_index=int(body.get("segment_index") or 0),
            total_segments=int(body.get("total_segments") or body.get("num_sections") or 1),
            total_seconds=int(body.get("total_seconds") or body.get("duration_s") or 15),
            seedance_style_id=linked or None,
            s1_section=body.get("s1_section") if isinstance(body.get("s1_section"), dict) else None,
        )
        return jsonify(
            {
                "format_id": fmt_id,
                "motion_prompt": motion_prompt,
                "seedance_style_id": linked,
            }
        )

    user_id = parse_user_format_public_id(fmt_id)
    if user_id is None:
        return jsonify({"error": "Format not found"}), 404
    row = db.get_seedance_user_format(user_id)
    if not row:
        return jsonify({"error": "Format not found"}), 404
    fmt = format_row_to_api(row)
    raw_prompt = render_format_prompt(fmt, placeholder_values)
    motion_prompt = preview_prompt_from_section(
        {
            "motion_prompt": raw_prompt,
            "placeholder_values": placeholder_values,
            **(body.get("section") or {}),
        },
        segment_index=int(body.get("segment_index") or 0),
        total_segments=int(body.get("total_segments") or body.get("num_sections") or 1),
        total_seconds=int(body.get("total_seconds") or body.get("duration_s") or 15),
        seedance_style_id=fmt["id"],
        s1_section=body.get("s1_section") if isinstance(body.get("s1_section"), dict) else None,
    )
    return jsonify(
        {
            "format_id": fmt["id"],
            "motion_prompt": motion_prompt,
            "seedance_style_id": fmt["id"],
        }
    )


# ---------- Virality Pre-Score ----------

def _ugc_score_concept(
    hook: str = "",
    script: str = "",
    angle: str = "",
    style: str = "ugc_talking_head",
    niche: str = "",
    platform: str = "tiktok",
    threshold: int | None = None,
    client_id: int | None = None,
) -> dict:
    from virality_scoring import score_concept
    if threshold is None:
        threshold = _virality_threshold()
    return score_concept(
        hook=hook,
        script=script,
        angle=angle,
        style=style,
        niche=niche,
        platform=platform,
        threshold=threshold,
        client_id=client_id,
    )


from url_to_ad_scraper import (
    CHROME_UA as _URL_TO_AD_CHROME_UA,
    MAX_IMAGE_BYTES as _URL_TO_AD_MAX_IMAGE_BYTES,
    FETCH_TIMEOUT as _URL_TO_AD_FETCH_TIMEOUT,
    UrlToAdImageFetchError as _UrlToAdImageFetchError,
    extract_page_context as _url_to_ad_extract_page_context,
    fetch_image_bytes as _url_to_ad_fetch_image_bytes_impl,
    fetch_page_html as _url_to_ad_fetch_page_html,
    is_likely_homepage_url as _url_to_ad_is_homepage,
    llm_analyze_product_url as _url_to_ad_llm_analyze,
    llm_analyze_company_website as _onboarding_llm_analyze,
    merge_image_scrape as _url_to_ad_merge_image_scrape,
    normalize_scraped_image_url as _url_to_ad_normalize_image_url,
    resolve_import_image_url as _url_to_ad_resolve_import_image_url,
    scrape_product_images as _url_to_ad_scrape_product_images,
    validate_public_http_url as _validate_public_http_url,
    url_host_is_private as _url_host_is_private,
)


def _url_to_ad_image_magic_is_image(data: bytes) -> bool:
    if len(data) < 12:
        return False
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return True
    if data[:3] == b"\xff\xd8\xff":
        return True
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return True
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def _url_to_ad_fetch_image_bytes(image_url: str, source_page: str = "") -> tuple[bytes, str]:
    """Download image bytes from a public URL (SSRF-safe). Returns (raw, content_type)."""
    return _url_to_ad_fetch_image_bytes_impl(image_url, source_page=source_page)


def _url_to_ad_import_image_from_url(image_url: str, source_page: str = "") -> dict:
    """Download external product image into library; return ids for Studio refs."""
    from urllib.parse import urlparse

    resolved = _url_to_ad_resolve_import_image_url(image_url, source_page=source_page)
    image_url = _validate_public_http_url(resolved)
    host = urlparse(image_url).hostname or ""
    if _url_host_is_private(host):
        raise ValueError("Image URL host not allowed")

    raw, ctype = _url_to_ad_fetch_image_bytes(image_url, source_page=source_page)

    if ctype and not ctype.startswith("image/"):
        path_ext = Path(urlparse(image_url).path).suffix.lower()
        if not _url_to_ad_image_magic_is_image(raw) and path_ext not in (
            ".png",
            ".jpg",
            ".jpeg",
            ".webp",
            ".gif",
            ".avif",
        ):
            raise ValueError(f"URL is not an image ({ctype or 'unknown type'})")
        if _url_to_ad_image_magic_is_image(raw) and not ctype.startswith("image/"):
            ctype = "image/jpeg"

    ext = ".jpg"
    if "png" in ctype:
        ext = ".png"
    elif "webp" in ctype:
        ext = ".webp"
    elif "gif" in ctype:
        ext = ".gif"
    else:
        path_ext = Path(urlparse(image_url).path).suffix.lower()
        if path_ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            ext = path_ext if path_ext != ".jpeg" else ".jpg"

    fname = f"url_import_{int(_time.time())}_{secrets.token_hex(4)}{ext}"
    target = UPLOAD_DIR / "library" / fname
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)

    rel_path = _db_store_path(target) or str(target.relative_to(ROOT)).replace("\\", "/")
    img_id = db.add_library_image(
        file_path=rel_path,
        filename=Path(urlparse(image_url).path).name or fname,
        prompt=(source_page or image_url)[:500],
        source="url_to_ad",
    )
    serve_url = f"/api/library/images/{img_id}/file"
    return {
        "library_image_id": img_id,
        "path": rel_path,
        "url": serve_url,
    }


def _product_needs_tripod(analysis: dict) -> bool:
    from url_to_ad_prompts import product_needs_tripod as _needs_tripod

    return _needs_tripod(analysis)


def _url_to_ad_generate_seedance_bundle(analysis: dict) -> dict:
    """SKILL v3 assembler + multi-section plan for URL → Ad."""
    from url_to_ad_prompts import generate_seedance_bundle

    return generate_seedance_bundle(
        analysis,
        plan_generator=_ugc_studio_generate_plan_from_concept,
    )


def _url_to_ad_generate_seedance_prompt(analysis: dict) -> str:
    """Legacy single-prompt field — returns segment-1 SKILL v3 prompt."""
    bundle = _url_to_ad_generate_seedance_bundle(analysis)
    return bundle.get("seedance_prompt") or ""


def _url_to_ad_analysis(url: str) -> dict:
    if _url_to_ad_is_homepage(url):
        return {
            "error": "homepage_url",
            "message": (
                "That link looks like a store homepage. Paste a direct product page URL "
                "(e.g. a specific protein powder or SKU page), not the main site."
            ),
            "url": url,
        }

    page_ctx: dict = {}
    try:
        fetch, _ = _url_to_ad_fetch_page_html(url)
        if fetch.html:
            page_ctx = _url_to_ad_extract_page_context(
                fetch.html, fetch.final_url or url
            )
    except Exception as exc:
        logger.warning("url-to-ad page context scrape failed: %s", str(exc)[:200])

    try:
        analysis = _url_to_ad_llm_analyze(url, page_ctx)
    except RuntimeError as exc:
        return {
            "error": "llm_unavailable",
            "message": str(exc),
            "url": url,
        }
    except ValueError as exc:
        return {
            "error": "parse_failed",
            "message": f"Could not parse AI response: {exc}",
            "url": url,
        }
    except Exception as exc:
        logger.exception("url-to-ad LLM failed")
        return {
            "error": "analysis_failed",
            "message": str(exc)[:300],
            "url": url,
        }

    if not (analysis.get("product_name") or "").strip():
        analysis["product_name"] = (
            page_ctx.get("jsonld_name")
            or page_ctx.get("og_title")
            or page_ctx.get("h1")
            or page_ctx.get("title")
            or "Product"
        )
    try:
        bundle = _url_to_ad_generate_seedance_bundle(analysis)
        analysis["seedance_prompt"] = bundle.get("seedance_prompt") or ""
        analysis["seedance_style_id"] = bundle.get("seedance_style_id")
        analysis["duration_s"] = bundle.get("duration_s")
        analysis["num_sections"] = bundle.get("num_sections")
        analysis["target_seconds"] = bundle.get("target_seconds")
        analysis["sections"] = bundle.get("sections") or []
    except Exception as exc:
        logger.warning("url-to-ad seedance bundle failed: %s", exc)
        analysis["seedance_prompt"] = ""
        analysis["sections"] = []
    try:
        from seedance_skill_loader import skill_file_path

        skill_path = skill_file_path()
        analysis["seedance_skill_source"] = str(skill_path) if skill_path else None
    except Exception:
        analysis["seedance_skill_source"] = None
    return _url_to_ad_merge_image_scrape(analysis, url)


@app.post("/api/ugc_studio/score")
@require_auth
def api_ugc_studio_score():
    """Score a video concept/plan for virality before render."""
    body = request.get_json(force=True, silent=True) or {}
    hook = body.get("hook", "")
    script = body.get("script", "")
    if not hook and not script:
        return {"error": "hook or script required"}, 400
    try:
        from script_generator import llm_available
        if not llm_available():
            return {"error": "LLM not available"}, 503
        client_id = body.get("client_id")
        if client_id is not None:
            try:
                client_id = int(client_id)
            except (TypeError, ValueError):
                client_id = None
        result = _ugc_score_concept(
            hook=hook,
            script=script,
            angle=body.get("angle", ""),
            style=body.get("style", "ugc_talking_head"),
            niche=body.get("niche", ""),
            platform=body.get("target_platform", "tiktok"),
            threshold=int(body.get("threshold", _virality_threshold())),
            client_id=client_id,
        )
        return jsonify(result)
    except RuntimeError:
        return {"error": "LLM not available"}, 503
    except Exception as exc:
        return {"error": f"Scoring failed: {exc}"}, 500


@app.post("/api/ugc_studio/score_batch")
@require_auth
def api_ugc_studio_score_batch():
    """Score multiple ideas/hooks at once. Returns ranked list.

    Body: { items: [{ hook, script?, angle?, style? }], threshold?: 75 }
    Returns: { results: [{...scores, rank}], auto_approved: N, needs_review: N }
    """
    body = request.get_json(force=True, silent=True) or {}
    items = body.get("items", [])
    threshold = int(body.get("threshold", _virality_threshold()))

    if not items:
        return {"error": "items array required"}, 400
    if len(items) > 20:
        return {"error": "max 20 items per batch"}, 400

    try:
        from script_generator import llm_available
        from virality_scoring import score_concept_batch
        if not llm_available():
            return {"error": "LLM not available"}, 503
        client_id = body.get("client_id")
        if client_id is not None:
            try:
                client_id = int(client_id)
            except (TypeError, ValueError):
                client_id = None
        scores = score_concept_batch(items, threshold=threshold, client_id=client_id)
        auto_approved = sum(1 for s in scores if s.get("verdict") == "auto_approve")
        return jsonify({
            "results": scores,
            "auto_approved": auto_approved,
            "needs_review": len(scores) - auto_approved,
        })
    except RuntimeError:
        return {"error": "LLM not available"}, 503
    except Exception as exc:
        return {"error": f"Batch scoring failed: {exc}"}, 500


@app.post("/api/creative-score")
@require_auth
def api_creative_score():
    """Alias for UGC creative pre-flight scoring."""
    return api_ugc_studio_score()


# ---------- Avatar Generation (GPT-Image-2) ----------

AVATARS_DIR = ROOT / "data" / "avatars"
AVATARS_DIR.mkdir(parents=True, exist_ok=True)
AVATAR_UPLOAD_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
AVATAR_UPLOAD_MAX_BYTES = 12 * 1024 * 1024  # 12 MB per photo


def _avatar_mimetype(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }.get(ext, "image/png")


def _list_avatar_files() -> list[Path]:
    files: list[Path] = []
    for ext in AVATAR_UPLOAD_EXTS:
        files.extend(AVATARS_DIR.glob(f"*{ext}"))
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


@app.post("/api/avatars/upload")
@require_auth
def api_upload_avatar():
    """Upload your own actor/avatar photos to the Actor Library (data/avatars)."""
    files = request.files.getlist("files") or request.files.getlist("file")
    if not files:
        f = request.files.get("image") or request.files.get("photo")
        if f and f.filename:
            files = [f]
    if not files:
        return {"error": "no files"}, 400

    uploaded = []
    for f in files[:10]:
        if not f or not f.filename:
            continue
        ext = Path(f.filename).suffix.lower()
        if ext not in AVATAR_UPLOAD_EXTS:
            continue
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(0)
        if size > AVATAR_UPLOAD_MAX_BYTES:
            return {"error": f"file too large (max {AVATAR_UPLOAD_MAX_BYTES // (1024 * 1024)}MB)"}, 400
        avatar_id = str(_uuid.uuid4())[:8]
        filename = f"{avatar_id}{ext}"
        f.seek(0)
        img_bytes = f.read()
        mime = _avatar_mimetype(filename)
        saved = _save_avatar_file(filename, img_bytes, mime)
        label = (request.form.get("name") or Path(f.filename).stem or "Actor").strip()
        uploaded.append({
            "id": avatar_id,
            "url": saved["url"],
            "filename": filename,
            "label": label,
            "source": "upload",
            **({"public_url": saved["public_url"]} if saved.get("public_url") else {}),
        })
    if not uploaded:
        return {
            "error": "no valid images (use PNG, JPG, or WebP under 12MB)",
        }, 400
    return jsonify({"avatars": uploaded, "count": len(uploaded)}), 201


@app.post("/api/avatars/generate")
@require_auth
def api_generate_avatar():
    """Generate a realistic human avatar using OpenAI GPT-Image-2.

    Body: { gender, age_range, ethnicity, setting, vibe, name }
    Returns: { id, url, prompt_used }
    """
    import openai
    body = request.get_json(force=True, silent=True) or {}
    gender = body.get("gender", "female")
    age_range = body.get("age_range", "26-35")
    ethnicity = body.get("ethnicity", "")
    setting = body.get("setting", "home")
    vibe = body.get("vibe", "friendly")
    name = body.get("name", "Avatar")

    api_key = byok.get("OPENAI_API_KEY")
    if not api_key:
        return {"error": "OPENAI_API_KEY not configured"}, 500

    ethnicity_desc = f"{ethnicity} " if ethnicity and ethnicity != "All" else ""
    prompt = (
        f"Professional UGC-style portrait photo of a {ethnicity_desc}{gender.lower()} person, "
        f"age {age_range}, {vibe} expression and energy. "
        f"Setting: {setting}. Shot on iPhone, natural lighting, shallow depth of field. "
        f"Looking directly at camera, shoulders visible. "
        f"Photorealistic, candid, authentic feel — like a real content creator filming themselves. "
        f"No text, no watermarks, no logos."
    )

    try:
        client = openai.OpenAI(api_key=api_key)
        result = client.images.generate(
            model="gpt-image-1",
            prompt=prompt,
            n=1,
            size="1024x1024",
            quality="medium",
        )

        import base64
        avatar_id = str(_uuid.uuid4())[:8]
        filename = f"{avatar_id}.png"

        if result.data[0].b64_json:
            img_bytes = base64.b64decode(result.data[0].b64_json)
        elif result.data[0].url:
            import urllib.request
            with urllib.request.urlopen(result.data[0].url, timeout=120) as resp:
                img_bytes = resp.read()
        else:
            return {"error": "no image data from OpenAI"}, 500

        saved = _save_avatar_file(filename, img_bytes, "image/png")

        return jsonify({
            "id": avatar_id,
            "name": name,
            "url": saved["url"],
            **({"public_url": saved["public_url"]} if saved.get("public_url") else {}),
            "prompt_used": prompt,
            "gender": gender,
            "age_range": age_range,
            "ethnicity": ethnicity,
            "setting": setting,
            "vibe": vibe,
        })
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.post("/api/avatars/generate_batch")
@require_auth
def api_generate_avatar_batch():
    """Generate multiple avatars at once.

    Body: { avatars: [{ gender, age_range, ethnicity, setting, vibe, name }], count?: int }
    Returns: { job_id, status, avatars: [] }
    """
    import openai
    body = request.get_json(force=True, silent=True) or {}
    specs = body.get("avatars", [])

    api_key = byok.get("OPENAI_API_KEY")
    if not api_key:
        return {"error": "OPENAI_API_KEY not configured"}, 500

    if not specs:
        return {"error": "No avatar specs provided"}, 400

    if len(specs) > 20:
        return {"error": "Max 20 avatars per batch"}, 400

    results = []
    client = openai.OpenAI(api_key=api_key)

    for spec in specs:
        gender = spec.get("gender", "female")
        age_range = spec.get("age_range", "26-35")
        ethnicity = spec.get("ethnicity", "")
        setting = spec.get("setting", "home")
        vibe = spec.get("vibe", "friendly")
        name = spec.get("name", "Avatar")

        ethnicity_desc = f"{ethnicity} " if ethnicity and ethnicity != "All" else ""
        prompt = (
            f"Professional UGC-style portrait photo of a {ethnicity_desc}{gender.lower()} person, "
            f"age {age_range}, {vibe} expression and energy. "
            f"Setting: {setting}. Shot on iPhone, natural lighting, shallow depth of field. "
            f"Looking directly at camera, shoulders visible. "
            f"Photorealistic, candid, authentic feel — like a real content creator filming themselves. "
            f"No text, no watermarks, no logos."
        )

        try:
            import base64
            res = client.images.generate(
                model="gpt-image-1",
                prompt=prompt,
                n=1,
                size="1024x1024",
                quality="medium",
            )

            avatar_id = str(_uuid.uuid4())[:8]
            filename = f"{avatar_id}.png"

            if res.data[0].b64_json:
                img_bytes = base64.b64decode(res.data[0].b64_json)
            elif res.data[0].url:
                import urllib.request
                with urllib.request.urlopen(res.data[0].url, timeout=120) as resp:
                    img_bytes = resp.read()
            else:
                results.append({"name": name, "status": "error", "error": "no image data"})
                continue

            saved = _save_avatar_file(filename, img_bytes, "image/png")

            results.append({
                "id": avatar_id,
                "name": name,
                "url": saved["url"],
                **({"public_url": saved["public_url"]} if saved.get("public_url") else {}),
                "gender": gender,
                "age_range": age_range,
                "ethnicity": ethnicity,
                "setting": setting,
                "vibe": vibe,
                "status": "done",
            })
        except Exception as exc:
            results.append({
                "name": name,
                "status": "error",
                "error": str(exc),
            })

    return jsonify({"avatars": results, "total": len(results), "success": sum(1 for r in results if r.get("status") == "done")})


@app.get("/api/avatars/img/<filename>")
def api_serve_avatar(filename):
    """Serve a generated, uploaded, or built-in avatar image.

    Auth: global gate accepts Bearer header or ?access_token= (for <img> tags).
    """
    filepath = _resolve_avatar_filepath(filename)
    if not filepath:
        return {"error": "not found"}, 404
    return send_file(str(filepath), mimetype=_avatar_mimetype(filepath.name))


@app.get("/api/avatars/builtin")
def api_list_builtin_avatars():
    """List built-in actor face refs (public read; separate from user library)."""
    try:
        import builtin_actors as _ba
        actors = _ba.list_builtin_actors()
    except Exception as exc:
        logger.exception("avatars.builtin_list_failed")
        return jsonify({"error": str(exc)}), 500
    return jsonify({"actors": actors, "count": len(actors)})


@app.post("/api/admin/actors/seed-from-pinterest")
@require_superadmin
def api_admin_seed_builtin_from_pinterest():
    """Super-admin: seed built-in portraits from curated Pinterest JSON."""
    body = request.get_json(force=True, silent=True) or {}
    merge_existing = body.get("merge_existing", True)
    female_count = body.get("female_count")
    male_count = body.get("male_count")
    try:
        import builtin_actors as _ba
        result = _ba.seed_from_pinterest_curated(
            merge_existing=bool(merge_existing),
            female_count=int(female_count) if female_count is not None else None,
            male_count=int(male_count) if male_count is not None else None,
        )
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("admin.seed_builtin_pinterest_failed")
        return jsonify({"error": str(exc)}), 500
    return jsonify(result)


@app.post("/api/admin/actors/seed-from-pexels")
@require_superadmin
def api_admin_seed_builtin_actors():
    """Super-admin: seed built-in portraits from Pexels API (120s cooldown)."""
    body = request.get_json(force=True, silent=True) or {}
    female_count = body.get("female_count", 12)
    male_count = body.get("male_count", 12)
    merge_existing = body.get("merge_existing", True)
    try:
        import builtin_actors as _ba
        result = _ba.seed_from_pexels(
            os.environ.get("PEXELS_API_KEY", ""),
            female_count=int(female_count),
            male_count=int(male_count),
            merge_existing=bool(merge_existing),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 429
    except Exception as exc:
        logger.exception("admin.seed_builtin_actors_failed")
        return jsonify({"error": str(exc)}), 500
    return jsonify(result)


@app.get("/api/avatars/generated")
@require_auth
def api_list_generated_avatars():
    """List user actor library images (AI-generated and uploaded; excludes built-in)."""
    avatars = []
    for f in _list_avatar_files():
        if f.name.startswith("bi_"):
            continue
        avatars.append({
            "id": f.stem,
            "url": f"/api/avatars/img/{f.name}",
            "filename": f.name,
            "source": "upload",
        })
    return jsonify(avatars)


# ---------- ad spy (competitor ad intelligence) ----------

AD_SPY_LIVE_SCRAPER = os.environ.get("AD_SPY_LIVE_SCRAPER", "").lower() in (
    "1", "true", "yes",
)


@app.post("/api/ad_spy/search")
@require_auth
def api_ad_spy_search():
    """Search competitor ads. Live Meta/TikTok scraper when AD_SPY_LIVE_SCRAPER=1; else AI research."""
    data = request.get_json(force=True)
    competitor = data.get("competitor", "").strip()
    platform = data.get("platform", "all")
    min_days = data.get("min_days_running", 30)
    media_type = data.get("media_type", "all")
    limit = data.get("limit", 20)

    if not competitor:
        return jsonify({"error": "competitor brand or page name is required"}), 400

    ads = []
    source = "ai_research"

    if AD_SPY_LIVE_SCRAPER and META_AD_LIBRARY_ENABLED and platform in ("all", "meta"):
        try:
            from meta_ad_library_scraper import (
                meta_ads_to_competitor_spy_rows,
                scrape_meta_ads_by_keywords,
            )
            scraped = scrape_meta_ads_by_keywords(
                [competitor],
                per_keyword_limit=min(int(limit or 20), 30),
                media_type=media_type if media_type != "all" else "all",
            )
            ads = meta_ads_to_competitor_spy_rows(scraped.items)
            if ads:
                source = "meta_ad_library"
        except Exception:
            logger.exception("ad_spy meta library scrape failed")

    if AD_SPY_LIVE_SCRAPER and not ads:
        source = "ai_research"

    from script_generator import call_llm, llm_available
    if llm_available() and len(ads) == 0:
        research_prompt = f"""Research the brand "{competitor}" and their advertising strategy.
Generate {limit} realistic ad entries that represent their longest-running, most successful ads.
For each ad, provide:
- headline (the main ad copy hook)
- body_text (supporting copy)
- platform (meta, tiktok, google, or youtube)
- media_type (video or image)
- cta (call to action text)
- days_running (estimated days the ad has been active, higher = more successful)
- start_date (ISO date when ad likely started)
- estimated_spend (e.g. "$50K+", "$10K-50K")
- landing_page (likely landing page URL)

Focus on their {media_type if media_type != 'all' else 'video and image'} ads.
Only include ads that would have been running for at least {min_days} days.
Sort by longest running first (longest = most profitable).

Return JSON with an "ads" array of ad objects."""

        try:
            import json
            raw = call_llm(
                [{"role": "user", "content": research_prompt}],
                json_mode=True,
                temperature=0.7,
            )
            result = json.loads(raw)
            raw_ads = result.get("ads", result.get("results", []))
            if isinstance(raw_ads, list):
                for i, ad in enumerate(raw_ads[:limit]):
                    ads.append({
                        "id": f"spy_{competitor.lower().replace(' ', '_')}_{i}",
                        "advertiser": competitor,
                        "platform": ad.get("platform", "meta"),
                        "headline": ad.get("headline", ""),
                        "body_text": ad.get("body_text", ""),
                        "media_url": None,
                        "media_type": ad.get("media_type", "video"),
                        "cta": ad.get("cta", "Shop Now"),
                        "days_running": ad.get("days_running", min_days),
                        "start_date": ad.get("start_date", "2024-01-01"),
                        "estimated_spend": ad.get("estimated_spend", "Unknown"),
                        "landing_page": ad.get("landing_page", None),
                    })
        except Exception as e:
            return jsonify({
                "error": (
                    "AI competitor research failed. Check ANTHROPIC_API_KEY or "
                    f"OPENAI_API_KEY. ({e})"
                ),
            }), 500
    elif len(ads) == 0:
        return jsonify({
            "error": (
                "No LLM API key configured (ANTHROPIC_API_KEY or OPENAI_API_KEY). "
                "Spy mode uses AI research until AD_SPY_LIVE_SCRAPER is enabled with library API keys."
            ),
        }), 500

    ads.sort(key=lambda x: x.get("days_running", 0), reverse=True)

    return jsonify({
        "ads": ads[:limit],
        "total": len(ads),
        "source": source,
        "live_scraper_enabled": AD_SPY_LIVE_SCRAPER,
    })


@app.post("/api/ad_spy/analyze")
@require_auth
def api_ad_spy_analyze():
    """Analyze a competitor ad's creative structure for recreation."""
    data = request.get_json(force=True)
    ad_id = data.get("ad_id", "")

    if not ad_id:
        return jsonify({"error": "ad_id is required"}), 400

    from script_generator import call_llm, llm_available
    if not llm_available():
        return jsonify({
            "error": "No LLM API key configured (ANTHROPIC_API_KEY or OPENAI_API_KEY)",
        }), 500

    # Extract competitor name from ad_id
    parts = ad_id.replace("spy_", "").rsplit("_", 1)
    competitor = parts[0].replace("_", " ").title() if parts else "Unknown"

    analysis_prompt = f"""Analyze this competitor ad from {competitor} (ID: {ad_id}).
Break down the creative structure into:
1. hook - What's the opening hook technique? (e.g. "Pattern interrupt with bold claim", "Social proof number", "Problem agitation")
2. structure - What's the overall ad structure? (e.g. "Hook → Problem → Solution → Social proof → CTA", "Testimonial → Demo → Offer")
3. cta_type - What CTA approach? (e.g. "Urgency scarcity", "Free trial", "Shop now with discount")
4. visual_style - What visual approach? (e.g. "UGC talking head", "Product demo closeup", "Before/after split screen")
5. emotional_driver - What emotion drives the ad? (e.g. "FOMO", "Aspiration", "Pain relief", "Social validation")
6. recreation_prompt - A detailed prompt to recreate this ad style for a different brand

Return as JSON object with these 6 keys."""

    try:
        import json
        raw = call_llm(
            [{"role": "user", "content": analysis_prompt}],
            json_mode=True,
            temperature=0.5,
        )
        analysis = json.loads(raw)
        return jsonify({
            "ad": {"id": ad_id, "advertiser": competitor},
            "analysis": {
                "hook": analysis.get("hook", ""),
                "structure": analysis.get("structure", ""),
                "cta_type": analysis.get("cta_type", ""),
                "visual_style": analysis.get("visual_style", ""),
                "emotional_driver": analysis.get("emotional_driver", ""),
                "recreation_prompt": analysis.get("recreation_prompt", ""),
            }
        })
    except Exception as e:
        return jsonify({"error": f"Analysis failed: {str(e)}"}), 500


@app.post("/api/ad_spy/recreate")
@require_auth
def api_ad_spy_recreate():
    """Recreate a competitor ad adapted for the user's brand."""
    data = request.get_json(force=True)
    ad_id = data.get("ad_id", "")
    brand_name = data.get("brand_name", "").strip()
    product = data.get("product", "").strip()
    style = data.get("style", "ugc_talking_head")

    if not ad_id or not brand_name or not product:
        return jsonify({"error": "ad_id, brand_name, and product are required"}), 400

    from script_generator import call_llm, llm_available
    if not llm_available():
        return jsonify({
            "error": "No LLM API key configured (ANTHROPIC_API_KEY or OPENAI_API_KEY)",
        }), 500

    parts = ad_id.replace("spy_", "").rsplit("_", 1)
    competitor = parts[0].replace("_", " ").title() if parts else "Unknown"

    recreate_prompt = f"""You are recreating a winning competitor ad for a new brand.

Original ad was from: {competitor}
New brand: {brand_name}
New product: {product}
Style: {style}

Create an adapted version that:
1. Uses the SAME proven structure and hook technique
2. Adapts messaging for the new brand/product
3. Keeps the same emotional driver and CTA approach
4. Provides a production-ready script broken into sections

Return JSON with:
- concept: 1-2 sentence overall concept
- hook: The opening line/hook (first 3 seconds)
- sections: Array of objects with "script" (what's said/shown) and "visual" (camera/visual direction)

Aim for 4-6 sections, each 5-8 seconds of content. Write scripts that sound NATURAL — like a real person talking, not marketing copy. Include verbal tics, pauses, self-corrections."""

    try:
        import json
        raw = call_llm(
            [{"role": "user", "content": recreate_prompt}],
            json_mode=True,
            temperature=0.7,
        )
        result = json.loads(raw)
        return jsonify({
            "concept": result.get("concept", ""),
            "hook": result.get("hook", ""),
            "sections": result.get("sections", []),
        })
    except Exception as e:
        return jsonify({"error": f"Recreation failed: {str(e)}"}), 500


# ---------- onboarding (company knowledge base) ----------

def _onboarding_analyze_website(url: str, user_hints: dict | None = None) -> dict:
    """Fetch company homepage and build KB preview (no DB save)."""
    url = _validate_public_http_url(url)
    host = __import__("urllib.parse").urlparse(url).hostname or ""
    if _url_host_is_private(host):
        raise ValueError("URL host not allowed")
    page_ctx: dict = {"page_url": url}
    try:
        fetch, _ = _url_to_ad_fetch_page_html(url)
        if fetch.html:
            page_ctx = _url_to_ad_extract_page_context(fetch.html, fetch.final_url or url)
    except Exception as exc:
        logger.warning("onboarding page fetch failed: %s", str(exc)[:200])
    hints = user_hints if isinstance(user_hints, dict) else {}
    kb = _onboarding_llm_analyze(url, page_ctx, hints)
    if hints.get("company_name") and not kb.get("company_name"):
        kb["company_name"] = hints["company_name"]
    if hints.get("sells") and not kb.get("product_summary"):
        kb["product_summary"] = hints["sells"]
    if hints.get("customer") and not kb.get("target_audience"):
        kb["target_audience"] = hints["customer"]
    return {"url": url, "kb": kb, "page_context": page_ctx}


def _onboarding_kb_to_brand_payload(kb: dict, website: str = "", source: str = "website") -> dict:
    """Map KB JSON to brand_kit create/update fields."""
    kb = kb if isinstance(kb, dict) else {}
    company_name = (kb.get("company_name") or "My Company").strip()[:120]
    payload: dict = {
        "name": company_name,
        "description": (kb.get("product_summary") or kb.get("tagline") or "")[:500],
        "company_website": website,
        "company_name": company_name,
        "industry": (kb.get("industry") or "")[:200],
        "tone_of_voice": (kb.get("tone_of_voice") or "")[:500],
        "voice_traits": (kb.get("voice_traits") or "")[:500],
        "target_audience": (kb.get("target_audience") or "")[:500],
        "do_say": (kb.get("do_say") or "")[:1000],
        "dont_say": (kb.get("dont_say") or "")[:1000],
        "kb": kb,
        "onboarding_source": source,
    }
    return payload


@app.get("/api/onboarding/status")
@require_auth
def api_onboarding_status():
    return jsonify(db.get_onboarding_status())


@app.patch("/api/onboarding/step")
@require_auth
def api_onboarding_set_step():
    body = request.get_json(force=True, silent=True) or {}
    step = (body.get("step") or "").strip()
    if not step:
        return jsonify({"error": "step required"}), 400
    from auth import current_user_id
    db.set_onboarding_step(current_user_id(), step[:64])
    return jsonify({"ok": True, "step": step})


@app.post("/api/onboarding/analyze-website")
@require_auth
def api_onboarding_analyze_website():
    body = request.get_json(force=True, silent=True) or {}
    url = (body.get("url") or "").strip()
    if not url:
        return jsonify({"error": "url required"}), 400
    hints = {
        k: (body.get(k) or "").strip()
        for k in ("company_name", "sells", "customer")
        if (body.get(k) or "").strip()
    }
    try:
        from auth import current_user_id
        db.set_onboarding_step(current_user_id(), "analyzing")
        result = _onboarding_analyze_website(url, hints or None)
        db.set_onboarding_step(current_user_id(), "review")
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception as exc:
        logger.exception("onboarding analyze-website failed")
        return jsonify({"error": f"Analysis failed: {str(exc)[:200]}"}), 500


@app.post("/api/onboarding/complete")
@require_auth
def api_onboarding_complete():
    body = request.get_json(force=True, silent=True) or {}
    skip_kb = bool(body.get("skip_kb"))
    selected_path = (body.get("selected_path") or "").strip()
    website = (body.get("website") or "").strip()
    kb = body.get("kb") if isinstance(body.get("kb"), dict) else {}
    brand_kit_id = None

    if not skip_kb and kb:
        payload = _onboarding_kb_to_brand_payload(kb, website=website)
        status = db.get_onboarding_status()
        existing_id = status.get("brand_kit_id")
        if existing_id:
            db.update_brand_kit(existing_id, payload)
            brand_kit_id = existing_id
        else:
            if "colors" not in payload:
                payload["colors"] = ["#667eea", "#764ba2", "#10b981", "#f59e0b"]
            if "fonts" not in payload:
                payload["fonts"] = ["Inter", "Manrope"]
            brand_kit_id = db.create_brand_kit(payload["name"], payload)
        db.activate_brand_kit(brand_kit_id)

    db.complete_onboarding()
    return jsonify({
        "ok": True,
        "brand_kit_id": brand_kit_id,
        "selected_path": selected_path,
    })


# ---------- brand kits ----------

@app.get("/api/brand_kits")
def api_list_brand_kits():
    return jsonify(db.list_brand_kits())


@app.get("/api/brand_kits/active")
def api_active_brand_kit():
    bk = db.get_active_brand_kit()
    return jsonify(bk or {})


@app.get("/api/brand_kits/<int:bid>")
def api_get_brand_kit(bid):
    bk = db.get_brand_kit(bid)
    if not bk:
        return {"error": "not found"}, 404
    return jsonify(bk)


@app.post("/api/brand_kits")
def api_create_brand_kit():
    body = request.get_json(force=True, silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return {"error": "name required"}, 400
    bid = db.create_brand_kit(name, body)
    return jsonify(db.get_brand_kit(bid))


@app.put("/api/brand_kits/<int:bid>")
def api_update_brand_kit(bid):
    body = request.get_json(force=True, silent=True) or {}
    db.update_brand_kit(bid, body)
    return jsonify(db.get_brand_kit(bid))


@app.delete("/api/brand_kits/<int:bid>")
def api_delete_brand_kit(bid):
    db.delete_brand_kit(bid)
    return jsonify({"ok": True})


@app.post("/api/brand_kits/<int:bid>/activate")
def api_activate_brand_kit(bid):
    db.activate_brand_kit(bid)
    return jsonify({"ok": True, "active_id": bid})


# ---------- image library ----------

@app.get("/api/library/folders")
def api_list_library_folders():
    return jsonify(db.list_library_folders())


@app.post("/api/library/folders")
def api_create_library_folder():
    body = request.get_json(force=True, silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return {"error": "name required"}, 400
    fid = db.create_library_folder(name, body.get("description", ""))
    return jsonify({"id": fid}), 201


@app.delete("/api/library/folders/<int:fid>")
def api_delete_library_folder(fid):
    db.delete_library_folder(fid)
    return {"ok": True}


@app.get("/api/library/images")
def api_list_library_images():
    folder_id = request.args.get("folder_id", type=int)
    return jsonify(db.list_library_images(folder_id))


@app.post("/api/library/images/upload")
def api_upload_library_image():
    """Upload one or more images to the library."""
    folder_id = request.form.get("folder_id", type=int)
    files = request.files.getlist("files")
    if not files:
        return {"error": "no files"}, 400
    ids = []
    for f in files[:20]:
        ext = Path(f.filename or "img.png").suffix.lower()
        if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            continue
        fname = f"{int(_time.time())}_{secrets.token_hex(4)}{ext}"
        target = UPLOAD_DIR / "library" / fname
        target.parent.mkdir(parents=True, exist_ok=True)
        f.save(target)
        img_id = db.add_library_image(
            file_path=str(target.relative_to(Path(__file__).parent)),
            filename=f.filename or fname,
            folder_id=folder_id,
            source="upload",
        )
        ids.append(img_id)
    return jsonify({"ids": ids}), 201


@app.put("/api/library/images/<int:img_id>/move")
def api_move_library_image(img_id):
    body = request.get_json(force=True, silent=True) or {}
    if not db.move_library_image(img_id, body.get("folder_id")):
        return {"error": "not found"}, 404
    return {"ok": True}


@app.delete("/api/library/images/<int:img_id>")
def api_delete_library_image(img_id):
    img = db.get_library_image(img_id)
    if img:
        p = Path(__file__).parent / img["file_path"]
        if p.exists():
            p.unlink(missing_ok=True)
    db.delete_library_image(img_id)
    return {"ok": True}


@app.get("/api/library/images/<int:img_id>/file")
def api_serve_library_image(img_id):
    img = db.get_library_image(img_id)
    if not img:
        return {"error": "not found"}, 404
    import storage as media_storage

    p = media_storage.ensure_local_data_file(img["file_path"])
    if not p or not p.is_file():
        p = Path(__file__).parent / img["file_path"]
    if not p.is_file():
        return {"error": "file missing"}, 404
    return send_file(p, mimetype="image/png")


@app.post("/api/library/videos/upload")
def api_upload_studio_videos():
    """Upload reference videos for Studio music vibe/volume analysis (production)."""
    files = request.files.getlist("files")
    if not files:
        return {"error": "no files"}, 400
    uid = getattr(g, "user_id", 0) or 0
    uploaded = []
    for f in files[:5]:
        row = _save_studio_upload_video(f, uid)
        if row:
            uploaded.append(row)
    if not uploaded:
        return {"error": "no valid video files"}, 400
    return jsonify({"videos": uploaded}), 201


@app.get("/api/library/videos/file")
def api_serve_studio_video_file():
    """Serve studio upload by relative path query param."""
    rel = request.args.get("path", "")
    resolved = _resolve_server_video_path(rel)
    if not resolved:
        return {"error": "not found"}, 404
    return send_file(resolved, mimetype="video/mp4")


@app.post("/api/library/generate")
def api_generate_library_images():
    """Generate images via GPT Image 2 (OpenAI images.generate).

    Body: {
        "prompts": ["prompt 1", "prompt 2", ...],
        "folder_id": 5,            // optional
        "size": "1024x1536",       // optional, default 1024x1536 (portrait)
        "quality": "high",          // optional, "low"|"medium"|"high"
        "style": "vivid"            // optional, "vivid"|"natural"
    }
    """
    body = request.get_json(force=True, silent=True) or {}
    prompts = body.get("prompts") or []
    if not prompts or not isinstance(prompts, list):
        return {"error": "prompts list required"}, 400
    if len(prompts) > 10:
        return {"error": "max 10 images per batch"}, 400
    folder_id = body.get("folder_id")
    size = body.get("size", "1024x1536")
    quality = body.get("quality", "high")

    from pipeline import gpt_image_2_with_fallback

    results = []
    for i, prompt in enumerate(prompts[:10]):
        prompt = (prompt or "").strip()
        if not prompt:
            continue
        fname = f"gpt_{int(_time.time())}_{secrets.token_hex(4)}.png"
        target = UPLOAD_DIR / "library" / fname
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target, provider = gpt_image_2_with_fallback(
                prompt, target, size=size, quality=quality
            )
            w, h = (int(x) for x in size.split("x"))
            img_id = db.add_library_image(
                file_path=str(target.relative_to(Path(__file__).parent)),
                filename=fname,
                prompt=prompt,
                width=w, height=h,
                folder_id=folder_id,
                source=provider,
            )
            cost = 0.08 if quality == "high" else 0.04
            db.log_cost(0, provider, "gpt-image-2", 1, "image", cost)
            results.append({"id": img_id, "prompt": prompt[:100], "provider": provider})
        except Exception as e:
            results.append({"error": str(e), "prompt": prompt[:100]})

    return jsonify({"images": results})


# ---------- story sequences ----------

@app.get("/api/sequences")
def api_list_sequences():
    return jsonify(db.list_sequences())


@app.post("/api/sequences")
def api_create_sequence():
    body = request.get_json(force=True, silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return {"error": "name required"}, 400
    sid = db.create_sequence(name, body.get("description", ""),
                             body.get("folder_id"))
    return jsonify({"id": sid}), 201


@app.get("/api/sequences/<int:sid>")
def api_get_sequence(sid):
    s = db.get_sequence(sid)
    if not s:
        return {"error": "not found"}, 404
    return jsonify(s)


@app.put("/api/sequences/<int:sid>")
def api_update_sequence(sid):
    body = request.get_json(force=True, silent=True) or {}
    fields = {}
    if "name" in body:
        fields["name"] = body["name"]
    if "description" in body:
        fields["description"] = body["description"]
    if "status" in body:
        fields["status"] = body["status"]
    db.update_sequence(sid, **fields)
    return {"ok": True}


@app.put("/api/sequences/<int:sid>/beats")
def api_update_sequence_beats(sid):
    body = request.get_json(force=True, silent=True) or {}
    beats = body.get("beats") or []
    db.update_sequence_beats(sid, beats)
    return {"ok": True}


@app.delete("/api/sequences/<int:sid>")
def api_delete_sequence(sid):
    db.delete_sequence(sid)
    return {"ok": True}


@app.post("/api/sequences/<int:sid>/generate_images")
def api_sequence_generate_images(sid):
    """Generate images for beats that have prompts but no image_id."""
    s = db.get_sequence(sid)
    if not s:
        return {"error": "not found"}, 404
    beats = s.get("beats") or []
    prompts_to_gen = []
    beat_indices = []
    for i, b in enumerate(beats):
        if b.get("prompt") and not b.get("image_id"):
            prompts_to_gen.append(b["prompt"])
            beat_indices.append(i)
    if not prompts_to_gen:
        return jsonify({"generated": 0})

    from pipeline import gpt_image_2_with_fallback

    generated = 0
    for idx, prompt in zip(beat_indices, prompts_to_gen):
        fname = f"seq_{int(_time.time())}_{secrets.token_hex(4)}.png"
        target = UPLOAD_DIR / "library" / fname
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target, provider = gpt_image_2_with_fallback(
                prompt.strip(), target, size="1024x1536", quality="high"
            )
            img_id = db.add_library_image(
                file_path=str(target.relative_to(Path(__file__).parent)),
                filename=fname, prompt=prompt.strip(),
                width=1024, height=1536,
                folder_id=s.get("folder_id"), source=provider,
            )
            beats[idx]["image_id"] = img_id
            db.log_cost(0, provider, "gpt-image-2", 1, "image", 0.08)
            generated += 1
        except Exception:
            continue
    db.update_sequence_beats(sid, beats)
    return jsonify({"generated": generated})


# Platform carousel size presets
CAROUSEL_PRESETS = {
    "ig_carousel": {"width": 1080, "height": 1350, "label": "Instagram carousel (4:5)"},
    "meta": {"width": 1080, "height": 1080, "label": "Meta / Instagram (1:1)"},
    "meta_story": {"width": 1080, "height": 1920, "label": "Meta Story (9:16)"},
    "tiktok": {"width": 1080, "height": 1920, "label": "TikTok (9:16)"},
    "linkedin": {"width": 1080, "height": 1350, "label": "LinkedIn (4:5)"},
    "pinterest": {"width": 1000, "height": 1500, "label": "Pinterest (2:3)"},
    "original": {"width": None, "height": None, "label": "Original size"},
}


@app.get("/api/sequences/carousel-presets")
def api_carousel_presets():
    return jsonify(CAROUSEL_PRESETS)


@app.post("/api/sequences/<int:sid>/export")
def api_export_sequence_carousel(sid):
    """Export a story sequence as a carousel zip with numbered slides.

    Body: { "platform": "meta"|"tiktok"|"linkedin"|"pinterest"|"original" }
    Returns: zip file download containing numbered slide images + manifest.json
    """
    import io
    import zipfile
    from PIL import Image

    s = db.get_sequence(sid)
    if not s:
        return {"error": "not found"}, 404
    beats = s.get("beats") or []
    if not beats:
        return {"error": "sequence has no beats"}, 400

    body = request.get_json(force=True, silent=True) or {}
    platform = body.get("platform", "original")
    preset = CAROUSEL_PRESETS.get(platform, CAROUSEL_PRESETS["original"])
    target_w = preset["width"]
    target_h = preset["height"]

    buf = io.BytesIO()
    manifest = {
        "sequence_id": sid,
        "name": s.get("name", ""),
        "platform": platform,
        "preset": preset["label"],
        "slides": [],
    }

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        slide_num = 0
        for beat in beats:
            img_id = beat.get("image_id")
            if not img_id:
                continue
            img_rec = db.get_library_image(img_id)
            if not img_rec:
                continue
            import storage as media_storage

            img_path = media_storage.ensure_local_data_file(img_rec["file_path"])
            if not img_path or not img_path.is_file():
                img_path = Path(__file__).parent / img_rec["file_path"]
            if not img_path.is_file():
                continue

            slide_num += 1
            ext = img_path.suffix or ".png"

            if target_w and target_h:
                img = Image.open(img_path)
                img = img.convert("RGB")
                img = _resize_cover(img, target_w, target_h)
                slide_buf = io.BytesIO()
                img.save(slide_buf, format="PNG", quality=95)
                slide_bytes = slide_buf.getvalue()
                ext = ".png"
            else:
                slide_bytes = img_path.read_bytes()

            filename = f"slide_{slide_num:02d}{ext}"
            zf.writestr(filename, slide_bytes)
            manifest["slides"].append({
                "slide": slide_num,
                "filename": filename,
                "caption": beat.get("caption", ""),
                "notes": beat.get("notes", ""),
                "prompt": beat.get("prompt", ""),
            })

        zf.writestr("manifest.json", _json.dumps(manifest, indent=2))

    if slide_num == 0:
        return {"error": "no images found in sequence beats"}, 400

    buf.seek(0)
    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", s.get("name", "carousel"))
    return send_file(
        buf,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"{safe_name}_{platform}.zip",
    )


def _resize_cover(img, target_w: int, target_h: int):
    """Resize and center-crop image to exactly target_w x target_h (cover mode)."""
    from PIL import Image
    src_w, src_h = img.size
    scale = max(target_w / src_w, target_h / src_h)
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)
    img = img.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    return img.crop((left, top, left + target_w, top + target_h))


# ---------- marketing angles ----------

ANGLES_SYSTEM_PROMPT = """You are a senior growth strategist and creative director.
Given a product, analyze it deeply and produce a JSON object with this EXACT structure:
{
  "summary": "2-3 sentence product positioning summary",
  "target_segments": [
    {
      "name": "Segment Name",
      "description": "Who they are",
      "pain_points": ["pain 1", "pain 2"],
      "desires": ["desire 1", "desire 2"]
    }
  ],
  "angles": [
    {
      "name": "Angle Name",
      "type": "emotional|logical|social_proof|urgency|curiosity|authority",
      "description": "1-2 sentence angle explanation",
      "hooks": ["hook 1", "hook 2", "hook 3"],
      "content_formats": ["ugc_testimonial", "before_after", "story_sequence", "carousel", "talking_head"],
      "example_script": "A 2-3 sentence script example using this angle"
    }
  ],
  "competitive_positioning": "How this product stands out vs alternatives",
  "recommended_content_mix": {
    "video_pct": 60,
    "carousel_pct": 25,
    "static_pct": 15
  }
}

Generate 4-6 target segments and 6-10 marketing angles. Be specific, actionable, and creative.
Hooks should be actual copy — words someone would read/hear in the first 3 seconds.
Return ONLY the JSON, no markdown fences."""


@app.get("/api/angles")
def api_list_angles():
    return jsonify(db.list_angles())


@app.post("/api/angles/analyze")
def api_analyze_angles():
    """Deep AI analysis of a product to generate marketing angles."""
    body = request.get_json(force=True, silent=True) or {}
    product_name = (body.get("product_name") or "").strip()
    if not product_name:
        return {"error": "product_name required"}, 400
    product_description = (body.get("product_description") or "").strip()
    target_audience = (body.get("target_audience") or "").strip()

    from script_generator import call_llm, llm_available, llm_provider
    if not llm_available():
        return {
            "error": "No LLM API key configured (ANTHROPIC_API_KEY or OPENAI_API_KEY)",
        }, 400

    user_msg = f"PRODUCT: {product_name}\n"
    if product_description:
        user_msg += f"DESCRIPTION: {product_description}\n"
    if target_audience:
        user_msg += f"TARGET AUDIENCE: {target_audience}\n"
    user_msg += "\nAnalyze this product and generate the marketing angles JSON."

    try:
        content = call_llm(
            [
                {"role": "system", "content": ANGLES_SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            json_mode=True,
            temperature=0.8,
            max_tokens=4000,
        )
        analysis = _json.loads(content)
    except Exception as e:
        return {"error": f"AI analysis failed: {e}"}, 500

    provider = llm_provider() or "openai"
    db.log_cost(0, provider, "angles-analysis", 1, "analysis", 0.05)
    aid = db.create_angle(product_name, product_description,
                          target_audience, analysis)
    return jsonify({"id": aid, "analysis": analysis}), 201


@app.get("/api/angles/<int:aid>")
def api_get_angle(aid):
    a = db.get_angle(aid)
    if not a:
        return {"error": "not found"}, 404
    return jsonify(a)


@app.delete("/api/angles/<int:aid>")
def api_delete_angle(aid):
    db.delete_angle(aid)
    return {"ok": True}


# ---------- client workspaces ----------

@app.get("/api/clients")
def api_list_clients():
    try:
        return jsonify(db.list_clients())
    except Exception:
        logger.exception("list_clients_error user_id=%s", getattr(g, "user_id", 0))
        return jsonify({"error": "Database temporarily unavailable"}), 503


@app.post("/api/clients")
def api_create_client():
    body = request.get_json(force=True, silent=True) or {}
    name = body.get("name", "").strip()
    if not name:
        return {"error": "name required"}, 400
    slug = body.get("slug", "").strip() or name.lower().replace(" ", "-")
    import sqlite3
    try:
        cid = db.create_client(name, slug, **{
            k: body.get(k) for k in (
                "logo_url", "brand_colors", "brand_fonts",
                "brand_voice", "website_url", "notes")
        })
    except sqlite3.IntegrityError:
        return {"error": f"slug '{slug}' already exists"}, 409
    _audit("create", "client", cid, {"name": name})
    _fire_webhooks("client.created", {"id": cid, "name": name})
    return jsonify(db.get_client(cid)), 201


@app.get("/api/clients/<int:cid>")
def api_get_client(cid):
    c = db.get_client(cid)
    if not c:
        return {"error": "not found"}, 404
    return jsonify(c)


@app.put("/api/clients/<int:cid>")
def api_update_client(cid):
    body = request.get_json(force=True, silent=True) or {}
    db.update_client(cid, **body)
    return jsonify(db.get_client(cid))


@app.delete("/api/clients/<int:cid>")
@require_role("admin")
def api_delete_client(cid):
    _audit("delete", "client", cid)
    _fire_webhooks("client.deleted", {"id": cid})
    db.delete_client(cid)
    return {"ok": True}


@app.post("/api/clients/<int:cid>/ingest-key/rotate")
def api_rotate_client_ingest_key(cid):
    """Regenerate brand ingest API key (for research/webhook ingest)."""
    key = db.rotate_client_ingest_key(cid)
    if not key:
        return {"error": "not found"}, 404
    return jsonify({"ingest_api_key": key})


@app.get("/api/clients/<int:cid>/ingest-key")
def api_get_client_ingest_key(cid):
    key = db.ensure_client_ingest_key(cid)
    if not key:
        return {"error": "not found"}, 404
    app_url = os.environ.get("APP_URL", "http://localhost:5173").rstrip("/")
    api_root = os.environ.get("API_PUBLIC_URL", "").rstrip("/") or request.url_root.rstrip("/")
    return jsonify({
        "ingest_api_key": key,
        "ingest_url": f"{api_root}/api/research/ingest/{cid}",
        "docs": "POST with header X-API-Key and JSON body (items, scripts, rules, niches)",
    })


def _client_owned(cid: int) -> bool:
    c = db.get_client(cid)
    return bool(c and c.get("user_id") == g.user_id)


@app.get("/api/clients/<int:cid>/niches")
def api_list_brand_niches(cid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    return jsonify(db.list_brand_niches(cid))


@app.post("/api/clients/<int:cid>/niches")
def api_create_brand_niche(cid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return {"error": "name required"}, 400
    nid = db.create_brand_niche(
        cid,
        name=name,
        tone=body.get("tone"),
        content_style=body.get("content_style"),
        vocabulary=body.get("vocabulary"),
        example_hooks=body.get("example_hooks"),
        notes=body.get("notes"),
    )
    return jsonify({"id": nid, "client_id": cid, "name": name}), 201


@app.delete("/api/clients/<int:cid>/niches/<int:nid>")
def api_delete_brand_niche(cid, nid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    db.delete_brand_niche(nid, cid)
    return {"ok": True}


@app.get("/api/clients/<int:cid>/rules")
def api_list_brand_rules(cid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    return jsonify(db.list_brand_rules(cid))


@app.post("/api/clients/<int:cid>/rules")
def api_create_brand_rule(cid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    content = (body.get("content") or "").strip()
    if not content:
        return {"error": "content required"}, 400
    rid = db.create_brand_rule(
        cid,
        content=content,
        rule_type=body.get("rule_type", "general"),
        priority=body.get("priority", 0),
        active=body.get("active", True),
    )
    return jsonify({"id": rid, "client_id": cid, "content": content}), 201


@app.delete("/api/clients/<int:cid>/rules/<int:rid>")
def api_delete_brand_rule(cid, rid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    db.delete_brand_rule(rid, cid)
    return {"ok": True}


@app.get("/api/clients/<int:cid>/scripts")
def api_list_generated_scripts(cid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    return jsonify(db.list_generated_scripts(cid))


@app.post("/api/clients/<int:cid>/scripts")
def api_create_generated_script(cid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    title = (body.get("title") or body.get("hook_text") or "Untitled script").strip()
    sid = db.create_generated_script(
        cid,
        title=title,
        script_text=body.get("script_text") or body.get("script"),
        hook_text=body.get("hook_text"),
        angle=body.get("angle"),
        scraped_content_id=body.get("scraped_content_id"),
        status=body.get("status", "draft"),
        source=body.get("source", "manual"),
        raw=body.get("raw"),
    )
    rows = db.list_generated_scripts(cid)
    row = next((r for r in rows if r["id"] == sid), {"id": sid, "client_id": cid})
    return jsonify(row), 201


@app.delete("/api/clients/<int:cid>/scripts/<int:sid>")
def api_delete_generated_script(cid, sid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    db.delete_generated_script(sid, cid)
    return {"ok": True}


@app.get("/api/clients/<int:cid>/broll")
def api_list_broll_clips(cid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    return jsonify(db.list_broll_clips(cid))


@app.post("/api/clients/<int:cid>/broll")
def api_create_broll_clip(cid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    title = (body.get("title") or "").strip()
    if not title:
        return {"error": "title required"}, 400
    bid = db.create_broll_clip(
        cid,
        title=title,
        file_path=body.get("file_path"),
        tags=body.get("tags"),
        duration_s=body.get("duration_s"),
        status=body.get("status", "active"),
    )
    return jsonify({"id": bid, "client_id": cid, "title": title}), 201


@app.delete("/api/clients/<int:cid>/broll/<int:bid>")
def api_delete_broll_clip(cid, bid):
    if not _client_owned(cid):
        return {"error": "not found"}, 404
    db.delete_broll_clip(bid, cid)
    return {"ok": True}


# ---------- hook variants ----------

@app.get("/api/hooks")
def api_list_hooks():
    client_id = request.args.get("client_id", type=int)
    return jsonify(db.list_hook_variants(client_id))


@app.post("/api/hooks/generate")
@limiter.limit("10/minute")
def api_generate_hooks():
    """AI generates 10 hook variants from a single script."""
    body = request.get_json(force=True, silent=True) or {}
    product_name = body.get("product_name", "").strip()
    original_script = body.get("script", "").strip()
    num_hooks = body.get("num_hooks", 10)
    client_id = body.get("client_id")
    if not original_script:
        return {"error": "script required"}, 400

    from script_generator import _llm
    prompt = f"""Generate {num_hooks} different hook variations for this ad script.

Product: {product_name}
Original Script: {original_script}

For each hook, create a different opening 1-2 sentences that would make someone stop scrolling.
Use these hook types: curiosity, pain point, social proof, urgency, contrarian, story, statistic, question, bold claim, before/after.

Return JSON array with objects containing:
- "type": hook type category
- "hook_text": the hook opening (1-2 sentences)
- "full_script": the complete ad script with this hook replacing the original opening
- "estimated_ctr": estimated click-through rate as a string like "2.1%"
- "best_for": which platform this hook works best on (tiktok/meta/youtube)
"""
    result = _llm(prompt, system="You are an expert performance marketer. "
                  "Return ONLY valid JSON array, no markdown.")
    try:
        hooks = _json.loads(result)
    except (_json.JSONDecodeError, TypeError):
        hooks = [{"type": "original", "hook_text": original_script[:100],
                  "full_script": original_script, "estimated_ctr": "?",
                  "best_for": "meta"}]
    hid = db.create_hook_variant(
        product_name or "Untitled", original_script, hooks, client_id)
    return jsonify(db.get_hook_variant(hid)), 201


@app.get("/api/hooks/<int:hid>")
def api_get_hook(hid):
    h = db.get_hook_variant(hid)
    if not h:
        return {"error": "not found"}, 404
    return jsonify(h)


@app.delete("/api/hooks/<int:hid>")
def api_delete_hook(hid):
    db.delete_hook_variant(hid)
    return {"ok": True}


# ---------- ad creatives ----------

@app.get("/api/creatives")
def api_list_creatives():
    client_id = request.args.get("client_id", type=int)
    return jsonify(db.list_ad_creatives(client_id))


@app.post("/api/creatives")
def api_create_creative():
    body = request.get_json(force=True, silent=True) or {}
    aid = db.create_ad_creative(**body)
    _audit("create", "creative", aid, {"name": body.get("name", "")})
    _fire_webhooks("creative.created", {"id": aid, "name": body.get("name", "")})
    return jsonify(db.get_ad_creative(aid)), 201


@app.get("/api/creatives/<int:aid>")
def api_get_creative(aid):
    c = db.get_ad_creative(aid)
    if not c:
        return {"error": "not found"}, 404
    return jsonify(c)


@app.put("/api/creatives/<int:aid>")
def api_update_creative(aid):
    body = request.get_json(force=True, silent=True) or {}
    db.update_ad_creative(aid, **body)
    return jsonify(db.get_ad_creative(aid))


@app.delete("/api/creatives/<int:aid>")
@require_role("editor")
def api_delete_creative(aid):
    _audit("delete", "creative", aid)
    _fire_webhooks("creative.deleted", {"id": aid})
    db.delete_ad_creative(aid)
    return {"ok": True}


# ---------- creative performance ----------

@app.get("/api/creatives/<int:aid>/performance")
def api_get_performance(aid):
    return jsonify(db.get_creative_performance(aid))


@app.put("/api/creatives/<int:aid>/performance")
def api_upsert_performance(aid):
    body = request.get_json(force=True, silent=True) or {}
    platform = body.pop("platform", "meta")
    pid = db.upsert_creative_performance(aid, platform, **body)
    return jsonify({"id": pid, "ok": True})


# ---------- winning ads ----------

WINNING_ANGLE_TEMPLATES = [
    "problem-solution", "testimonial-story", "unboxing", "pov-day-in-life",
    "curiosity-hook", "before-after", "listicle-rapid-fire", "transformation-journey",
    "contrarian-take", "social-proof-stack",
]

WINNING_FORMAT_TEMPLATES = [
    "ugc_talking_head", "split_screen_reaction", "greenscreen_demo",
    "broll_voiceover", "street_interview", "found_footage_style",
    "screen_record_pov", "duet_stitch_style",
]


def _episode_content_blob(ep: dict) -> tuple[str, str, str, dict]:
    cfg = ep.get("config") or {}
    if isinstance(cfg, str):
        try:
            cfg = _json.loads(cfg)
        except (_json.JSONDecodeError, TypeError):
            cfg = {}
    concept = (cfg.get("concept") or cfg.get("title") or ep.get("title") or "").strip()
    hook = (cfg.get("hook") or concept[:120]).strip()
    scenes = cfg.get("scenes") or []
    script_parts = [
        s.get("dialogue") or s.get("motion_prompt") or s.get("image_prompt") or ""
        for s in scenes[:12]
    ]
    script = "\n".join(p for p in script_parts if p).strip() or concept
    return hook, script, concept, cfg


def _creative_content_blob(creative: dict) -> tuple[str, str, str]:
    hook = (creative.get("hook_text") or "").strip()
    script = (creative.get("script") or "").strip()
    title = (creative.get("name") or "Winning creative").strip()
    return hook, script, title


def _persist_higgsfield_from_report(eid: int, final_path: Path) -> None:
    """Load virality_report.json from episode dir into config.higgsfield_score."""
    try:
        ep_dir = Path(final_path).parent
        report_path = ep_dir / "virality_report.json"
        if not report_path.exists():
            return
        from virality_scoring.verdict import normalize_higgsfield_overall
        raw = _json.loads(report_path.read_text(encoding="utf-8"))
        overall = normalize_higgsfield_overall(raw.get("overall_score"))
        hf = {
            "overall_score": overall,
            "hook_strength": raw.get("hook_strength"),
            "sustain_score": raw.get("sustain_score"),
            "distraction_risk": raw.get("distraction_risk"),
            "peak_attention_sec": raw.get("peak_attention_sec"),
        }
        ep = db.get_episode_unscoped(eid)
        if not ep:
            return
        cfg = dict(_episode_config(ep))
        prescore = cfg.get("virality_score") or cfg.get("creative_score") or {}
        if not isinstance(prescore, dict):
            prescore = {}
        from virality_scoring.verdict import gate_total
        pre_total = gate_total(prescore)
        hf["prescore_delta"] = round(overall - pre_total, 1) if pre_total else None
        db.patch_episode_config(eid, {"higgsfield_score": hf})
    except Exception as exc:
        logger.warning("higgsfield.persist.failed episode_id=%s error=%s", eid, str(exc)[:200])


def _episode_client_id(ep: dict) -> int | None:
    client_id = ep.get("client_id")
    cfg = _episode_config(ep)
    if client_id is None:
        client_id = cfg.get("client_id")
    if client_id is not None:
        try:
            return int(client_id)
        except (TypeError, ValueError):
            return None
    return None


def _run_post_render_virality_qa(
    eid: int,
    video_path: Path,
    *,
    background: bool = True,
) -> None:
    """Higgsfield brain_activity + Gemini video score after render; then publish handling."""
    with _virality_qa_lock:
        if eid in _virality_qa_running:
            return
        _virality_qa_running.add(eid)

    _set_episode_qa_status(eid, "running")

    def _work() -> None:
        qa_status = "done"
        try:
            ep_dir = Path(video_path).parent
            report_path = ep_dir / "virality_report.json"
            if not report_path.exists():
                try:
                    from pipeline import _run_virality_scorer
                    _run_virality_scorer(video_path, ep_dir)
                except Exception as exc:
                    logger.warning(
                        "post_render.higgsfield.failed episode_id=%s error=%s",
                        eid, str(exc)[:200],
                    )
            _persist_higgsfield_from_report(eid, video_path)

            ep = db.get_episode_unscoped(eid)
            if not ep:
                return
            cfg = _episode_config(ep)
            existing = cfg.get("virality_score") or {}
            if not isinstance(existing, dict):
                existing = {}
            needs_gemini = not existing.get("watched_video")

            if needs_gemini:
                from virality_scoring.video import score_episode_video, video_scoring_available
                if video_scoring_available():
                    video_path_local = Path(video_path)
                    if not video_path_local.is_file():
                        resolved = _resolve_episode_output_file(eid, ep.get("output_path"))
                        if resolved:
                            video_path_local = resolved
                    if video_path_local.is_file():
                        script_prescore = existing if existing else None
                        score_episode_video(
                            ep,
                            video_path_local,
                            threshold=_virality_threshold(),
                            client_id=_episode_client_id(ep),
                            persist=True,
                            script_prescore=script_prescore,
                        )

            ep_done = db.get_episode_unscoped(eid)
            if ep_done:
                _after_render_publish_handling(eid, ep_done)
        except Exception as exc:
            qa_status = "failed"
            logger.warning(
                "post_render.virality_qa.failed episode_id=%s error=%s",
                eid, str(exc)[:300],
            )
        finally:
            _set_episode_qa_status(eid, qa_status)
            with _virality_qa_lock:
                _virality_qa_running.discard(eid)

    if background:
        threading.Thread(target=_work, daemon=True, name=f"virality-qa-{eid}").start()
    else:
        _work()


def _resolve_mark_reason(body: dict, creative_score: dict | None,
                         perf: dict | None) -> tuple[str, float]:
    from virality_scoring.verdict import gate_total
    if body.get("mark_reason"):
        reason = str(body["mark_reason"])
        score = float(body.get("winning_score") or gate_total(creative_score))
        return reason, score
    if creative_score and gate_total(creative_score) >= db.WINNING_SCORE_THRESHOLD:
        return "creative_score", gate_total(creative_score)
    if db.performance_qualifies_as_winner(perf):
        perf_score = max(
            float(perf.get("roas") or 0) * 10,
            float(perf.get("ctr") or 0) * 5,
            float(perf.get("conversions") or 0),
        )
        return "performance", perf_score
    return "manual", float(body.get("winning_score") or 0)


def _mark_winning_from_payload(body: dict) -> dict:
    """Create or return existing winning ad from request body."""
    source_type = (body.get("source_type") or "").strip().lower()
    source_id = body.get("source_id") or body.get("episode_id") or body.get("creative_id")
    if source_type and source_id:
        existing = db.get_winning_ad_by_source(source_type, int(source_id))
        if existing and not body.get("force"):
            return existing

    creative_score = body.get("creative_score")
    if isinstance(creative_score, str):
        try:
            creative_score = _json.loads(creative_score)
        except (_json.JSONDecodeError, TypeError):
            creative_score = {}

    episode_id = body.get("episode_id")
    creative_id = body.get("creative_id")
    client_id = body.get("client_id")
    hook = (body.get("hook_text") or body.get("hook") or "").strip()
    script = (body.get("script_text") or body.get("script") or "").strip()
    title = (body.get("title") or "").strip()
    angle = (body.get("angle") or "").strip()
    fmt = (body.get("format") or "").strip()
    config = body.get("config") or {}
    perf = body.get("performance")

    if source_type == "episode" or episode_id:
        source_type = "episode"
        eid = int(episode_id or source_id)
        ep = db.get_episode(eid)
        if not ep:
            raise ValueError("episode not found")
        hook, script, concept, config = _episode_content_blob(ep)
        title = title or ep.get("title") or f"Episode #{eid}"
        source_id = eid
        episode_id = eid
        if not creative_score:
            from virality_scoring.verdict import effective_virality_score
            creative_score = effective_virality_score(ep)
    elif source_type == "creative" or creative_id:
        source_type = "creative"
        cid = int(creative_id or source_id)
        cr = db.get_ad_creative(cid)
        if not cr:
            raise ValueError("creative not found")
        if cr.get("user_id") not in (None, 0, g.user_id):
            raise ValueError("creative not found")
        hook, script, title = _creative_content_blob(cr)
        title = title or cr.get("name")
        client_id = client_id or cr.get("client_id")
        fmt = fmt or cr.get("format")
        source_id = cid
        creative_id = cid
        if perf is None:
            perfs = db.get_creative_performance(cid)
            perf = perfs[0] if perfs else None
    else:
        source_type = source_type or "manual"
        title = title or hook[:80] or "Winning ad"
        if not hook and not script:
            raise ValueError("hook or script required for manual winning ad")

    mark_reason, winning_score = _resolve_mark_reason(body, creative_score, perf)
    if not title:
        title = hook[:80] or "Winning ad"

    wid = db.create_winning_ad(
        client_id=client_id,
        source_type=source_type,
        source_id=int(source_id) if source_id else None,
        episode_id=episode_id,
        creative_id=creative_id,
        variant_parent_id=body.get("variant_parent_id"),
        title=title,
        hook_text=hook,
        script_text=script,
        angle=angle,
        format=fmt,
        mark_reason=mark_reason,
        winning_score=winning_score,
        creative_score=creative_score or {},
        performance=perf or {},
        config=config,
        notes=body.get("notes"),
    )
    _audit("mark_winning", "winning_ad", wid, {
        "source_type": source_type, "mark_reason": mark_reason,
    })
    return db.get_winning_ad(wid)


def _generate_hook_variants_llm(concept: str, hook: str, script: str, n: int) -> list[str]:
    try:
        from script_generator import _llm
        prompt = (
            f"Generate {n} distinct opening hooks (8-15 words each) as variations of this winning ad.\n"
            f"ORIGINAL HOOK: {hook}\nCONCEPT: {concept}\nSCRIPT EXCERPT: {script[:500]}\n\n"
            f"Return ONLY a JSON array of strings."
        )
        out = _llm(prompt, temperature=0.9, max_tokens=800)
        m = re.search(r"\[.*\]", out, re.DOTALL)
        hooks = _json.loads(m.group(0)) if m else []
        return [str(h).strip() for h in hooks if str(h).strip()][:n]
    except Exception:
        bases = [hook or concept]
        out = []
        for i in range(n):
            out.append(f"{bases[0]} — variation {i + 1}")
        return out


def _spin_variants_from_winning(
    winning: dict,
    count: int = 5,
    dimensions: list[str] | None = None,
    auto_generate: bool = False,
) -> dict:
    dimensions = [d.lower() for d in (dimensions or ["hook", "angle", "format"])]
    valid_dims = [d for d in dimensions if d in ("hook", "angle", "format", "episode")]
    if not valid_dims:
        valid_dims = ["hook", "angle", "format"]

    count = max(1, min(int(count), 20))
    per_dim = max(1, count // len(valid_dims))
    remainder = count - per_dim * len(valid_dims)

    hook = winning.get("hook_text") or ""
    script = winning.get("script_text") or ""
    concept = hook or script[:200] or winning.get("title", "")
    config = winning.get("config") or {}
    client_id = winning.get("client_id")
    wid = winning["id"]

    variants_out: list[dict] = []
    hook_texts: list[str] = []

    if "hook" in valid_dims:
        n_hooks = per_dim + (1 if remainder > 0 else 0)
        remainder = max(0, remainder - 1)
        hook_texts = _generate_hook_variants_llm(concept, hook, script, n_hooks)

    angle_idx = 0
    format_idx = 0
    episode_idx = 0

    for dim in valid_dims:
        n = per_dim + (1 if remainder > 0 else 0)
        if remainder > 0:
            remainder -= 1

        if dim == "hook":
            for h in hook_texts[:n]:
                concept_data = {
                    "hook": h,
                    "script": script,
                    "angle": winning.get("angle"),
                    "format": winning.get("format"),
                    "parent_winning_ad_id": wid,
                }
                vid = db.create_winning_ad_variant(
                    wid, variant_type="hook", dimension_value=h,
                    concept=concept_data, status="preview",
                )
                row = {"id": vid, "variant_type": "hook", "dimension_value": h,
                       "concept": concept_data, "status": "preview"}
                if auto_generate:
                    hooks_payload = [{
                        "type": "spin_off",
                        "hook_text": h,
                        "full_script": (h + "\n\n" + script).strip() if script else h,
                        "estimated_ctr": "?",
                        "best_for": "tiktok",
                    }]
                    hid = db.create_hook_variant(
                        winning.get("title", "Winning ad")[:80],
                        script or h,
                        hooks_payload,
                        client_id,
                    )
                    db.update_winning_ad_variant(
                        vid, hook_variant_id=hid, status="created",
                    )
                    row["hook_variant_id"] = hid
                    row["status"] = "created"
                variants_out.append(row)

        elif dim == "angle":
            for i in range(n):
                angle = WINNING_ANGLE_TEMPLATES[
                    (angle_idx + i) % len(WINNING_ANGLE_TEMPLATES)
                ]
                concept_data = {
                    "hook": hook,
                    "script": script,
                    "angle": angle,
                    "format": winning.get("format"),
                    "title": f"{winning.get('title', 'Winner')} — {angle}",
                }
                vid = db.create_winning_ad_variant(
                    wid, variant_type="angle", dimension_value=angle,
                    concept=concept_data, status="preview",
                )
                row = {"id": vid, "variant_type": "angle", "dimension_value": angle,
                       "concept": concept_data, "status": "preview"}
                if auto_generate:
                    cid = db.create_ad_creative(
                        client_id=client_id,
                        name=concept_data["title"][:120],
                        hook_text=hook,
                        script=script,
                        format=winning.get("format") or "9:16",
                        status="draft",
                    )
                    db.update_winning_ad_variant(vid, creative_id=cid, status="created")
                    row["creative_id"] = cid
                    row["status"] = "created"
                variants_out.append(row)
            angle_idx += n

        elif dim == "format":
            for i in range(n):
                fmt = WINNING_FORMAT_TEMPLATES[
                    (format_idx + i) % len(WINNING_FORMAT_TEMPLATES)
                ]
                concept_data = {
                    "hook": hook,
                    "script": script,
                    "angle": winning.get("angle"),
                    "format": fmt,
                    "title": f"{winning.get('title', 'Winner')} — {fmt}",
                }
                vid = db.create_winning_ad_variant(
                    wid, variant_type="format", dimension_value=fmt,
                    concept=concept_data, status="preview",
                )
                row = {"id": vid, "variant_type": "format", "dimension_value": fmt,
                       "concept": concept_data, "status": "preview"}
                if auto_generate:
                    cid = db.create_ad_creative(
                        client_id=client_id,
                        name=concept_data["title"][:120],
                        hook_text=hook,
                        script=script,
                        format="9:16",
                        status="draft",
                    )
                    db.update_winning_ad_variant(vid, creative_id=cid, status="created")
                    row["creative_id"] = cid
                    row["status"] = "created"
                variants_out.append(row)
            format_idx += n

        elif dim == "episode":
            base_cfg = dict(config) if isinstance(config, dict) else {}
            for i in range(n):
                new_hook = hook_texts[i] if i < len(hook_texts) else (
                    f"{hook} — ep variant {i + 1}" if hook else f"Variant {i + 1}"
                )
                ep_cfg = dict(base_cfg)
                ep_cfg["concept"] = ep_cfg.get("concept") or concept
                ep_cfg["hook"] = new_hook
                ep_cfg["winning_parent_id"] = wid
                ep_cfg["variant_index"] = i + 1
                title = f"{winning.get('title', 'Winner')} v{i + 1}"
                concept_data = {
                    "hook": new_hook,
                    "script": script,
                    "title": title,
                    "config": ep_cfg,
                }
                vid = db.create_winning_ad_variant(
                    wid, variant_type="episode", dimension_value=new_hook,
                    concept=concept_data, status="preview",
                )
                row = {"id": vid, "variant_type": "episode", "dimension_value": new_hook,
                       "concept": concept_data, "status": "preview"}
                if auto_generate:
                    eid = db.create_episode(title, ep_cfg)
                    db.update_winning_ad_variant(vid, episode_id=eid, status="created")
                    row["episode_id"] = eid
                    row["status"] = "created"
                variants_out.append(row)
            episode_idx += n

    return {
        "winning_ad_id": wid,
        "variants": variants_out,
        "variant_count": len(variants_out),
        "auto_generate": auto_generate,
    }


@app.get("/api/winning-ads")
@require_auth
def api_list_winning_ads():
    client_id = request.args.get("client_id", type=int)
    items = db.list_winning_ads(client_id)
    for item in items:
        item["variant_count"] = db.count_winning_ad_variants(item["id"])
    return jsonify(items)


@app.post("/api/winning-ads")
@require_auth
def api_mark_winning_ad():
    body = request.get_json(force=True, silent=True) or {}
    try:
        row = _mark_winning_from_payload(body)
        return jsonify(row), 201
    except ValueError as exc:
        return {"error": str(exc)}, 400


@app.get("/api/winning-ads/<int:wid>")
@require_auth
def api_get_winning_ad(wid):
    row = db.get_winning_ad(wid)
    if not row:
        return {"error": "not found"}, 404
    row["variants"] = db.list_winning_ad_variants(wid)
    row["variant_count"] = len(row["variants"])
    return jsonify(row)


@app.delete("/api/winning-ads/<int:wid>")
@require_auth
@require_role("editor")
def api_delete_winning_ad(wid):
    if not db.get_winning_ad(wid):
        return {"error": "not found"}, 404
    db.delete_winning_ad(wid)
    _audit("delete", "winning_ad", wid)
    return {"ok": True}


@app.post("/api/winning-ads/<int:wid>/spin-variants")
@require_auth
def api_spin_winning_variants(wid):
    winning = db.get_winning_ad(wid)
    if not winning:
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    count = body.get("count", 5)
    dimensions = body.get("dimensions") or ["hook", "angle", "format"]
    auto_generate = bool(body.get("auto_generate", False))
    try:
        result = _spin_variants_from_winning(
            winning, count=count, dimensions=dimensions, auto_generate=auto_generate,
        )
        _audit("spin_variants", "winning_ad", wid, {
            "count": result["variant_count"], "auto_generate": auto_generate,
        })
        return jsonify(result)
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.post("/api/winning-ads/detect")
@require_auth
def api_detect_winning_candidates():
    """Suggest content that qualifies as winning (score or performance)."""
    client_id = request.args.get("client_id", type=int)
    threshold = float(request.args.get("threshold", db.WINNING_SCORE_THRESHOLD))
    candidates = []

    for cr in db.list_ad_creatives(client_id):
        if db.get_winning_ad_by_source("creative", cr["id"]):
            continue
        perfs = db.get_creative_performance(cr["id"])
        perf = perfs[0] if perfs else None
        if db.performance_qualifies_as_winner(perf):
            candidates.append({
                "source_type": "creative",
                "source_id": cr["id"],
                "title": cr.get("name"),
                "reason": "performance",
                "hook_text": cr.get("hook_text"),
            })

    for ep in db.list_episodes()[:50]:
        if db.get_winning_ad_by_source("episode", ep["id"]):
            continue
        cfg = {}
        try:
            cfg = _json.loads(ep.get("config_json") or "{}")
        except (_json.JSONDecodeError, TypeError):
            pass
        vs = cfg.get("virality_score") or {}
        total = float(vs.get("total_score") or vs.get("composite") or 0)
        if total >= threshold:
            candidates.append({
                "source_type": "episode",
                "source_id": ep["id"],
                "title": ep.get("title"),
                "reason": "creative_score",
                "winning_score": total,
            })

    return jsonify({"candidates": candidates[:30]})


# ---------- URL-to-Ad pipeline ----------

@app.post("/api/url-to-ad")
@limiter.limit("5/minute")
def api_url_to_ad():
    """Scrape a product URL; return Seedance generation prompt + optional research breakdown."""
    body = request.get_json(force=True, silent=True) or {}
    raw_url = (body.get("url") or "").strip()
    if not raw_url:
        return {"error": "url required"}, 400
    try:
        url = _validate_public_http_url(raw_url)
    except ValueError as exc:
        return {"error": str(exc)}, 400

    try:
        result = _url_to_ad_analysis(url)
    except Exception as exc:
        logger.exception("url-to-ad request failed")
        return jsonify({"error": "analysis_failed", "message": str(exc)[:300], "url": url}), 500
    if result.get("error"):
        msg = result.get("message") or result.get("error")
        return jsonify({**result, "error": msg}), 422
    return jsonify(result)


@app.get("/api/url-to-ad/proxy-image")
@limiter.limit("60/minute")
def api_url_to_ad_proxy_image():
    """Proxy scraped product images for browser display (CORS / hotlink bypass)."""
    from flask import Response

    raw_url = (request.args.get("url") or "").strip()
    source_page = (request.args.get("source_page") or request.args.get("referer") or "").strip()
    if not raw_url:
        return {"error": "url required"}, 400
    try:
        normalized = _url_to_ad_normalize_image_url(raw_url, source_page or raw_url) or raw_url
        image_url = _validate_public_http_url(normalized)
        host = __import__("urllib.parse").urlparse(image_url).hostname or ""
        if _url_host_is_private(host):
            return {"error": "Image URL host not allowed"}, 400
        raw, ctype = _url_to_ad_fetch_image_bytes(image_url, source_page=source_page)
        if not ctype.startswith("image/"):
            if _url_to_ad_image_magic_is_image(raw):
                ctype = "image/jpeg"
            else:
                return {"error": "URL is not an image"}, 400
        resp = Response(raw, mimetype=ctype)
        resp.headers["Cache-Control"] = "public, max-age=86400"
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp
    except ValueError as exc:
        return {"error": str(exc)}, 400
    except _UrlToAdImageFetchError as exc:
        logger.warning(
            "url-to-ad proxy-image fetch failed upstream=%s: %s",
            exc.upstream_status,
            exc.message[:200],
        )
        return {"error": exc.message, "upstream_status": exc.upstream_status}, exc.status_code
    except Exception as exc:
        logger.warning("url-to-ad proxy-image failed: %s", str(exc)[:200])
        return {"error": "Proxy failed"}, 502


@app.post("/api/url-to-ad/import-image")
@limiter.limit("20/minute")
def api_url_to_ad_import_image():
    """Download a product image URL into the media library for UGC Studio refs."""
    body = request.get_json(force=True, silent=True) or {}
    image_url = (body.get("image_url") or body.get("url") or "").strip()
    source_page = (body.get("source_page") or body.get("product_url") or "").strip()
    if not image_url:
        return {"error": "image_url required"}, 400
    try:
        row = _url_to_ad_import_image_from_url(image_url, source_page=source_page)
        return jsonify(row)
    except ValueError as exc:
        msg = str(exc)
        status = 422 if "CMS endpoint" in msg or "direct CDN" in msg else 400
        return {"error": msg}, status
    except _UrlToAdImageFetchError as exc:
        logger.warning(
            "url-to-ad import-image fetch failed upstream=%s url=%s",
            exc.upstream_status,
            image_url[:200],
        )
        return {
            "error": exc.message,
            "upstream_status": exc.upstream_status,
        }, exc.status_code
    except Exception as exc:
        logger.exception("url-to-ad import-image failed")
        return {"error": f"Import failed: {exc}"}, 500


# ---------- Clone Reel (UGC deconstruct → Seedance prompt) ----------

@app.post("/api/clone-reel/analyze")
@limiter.limit("5/minute")
def api_clone_reel_analyze():
    """Deconstruct a reel video and emit a Seedance-style generation prompt."""
    from clone_reel import analyze_reel

    source_url = ""
    video_bytes: bytes | None = None
    mime = "video/mp4"

    if request.content_type and "multipart/form-data" in request.content_type:
        source_url = (request.form.get("url") or "").strip()
        vf = request.files.get("video")
        if vf and vf.filename:
            video_bytes = vf.read()
            ctype = (vf.content_type or "video/mp4").split(";")[0].strip()
            if ctype.startswith("video/"):
                mime = ctype
    else:
        body = request.get_json(force=True, silent=True) or {}
        source_url = (body.get("url") or "").strip()
        if not source_url:
            return jsonify({"ok": False, "error": "url or video file required"}), 400

    if not video_bytes and not source_url:
        return jsonify({"ok": False, "error": "url or video file required"}), 400

    try:
        result = analyze_reel(
            video_bytes=video_bytes,
            mime=mime,
            source_url=source_url,
        )
    except Exception:
        logger.exception("clone_reel analyze failed")
        return jsonify({"ok": False, "error": "Clone reel analysis failed"}), 500

    from clone_reel import clone_reel_analyze_http_status

    status = clone_reel_analyze_http_status(result)
    if status == 502:
        logger.error(
            "clone_reel analyze 502 user_id=%s error=%s",
            getattr(g, "user_id", 0),
            result.get("error"),
        )
    return jsonify(result), status


@app.post("/api/clone-reel/templatize")
@limiter.limit("8/minute")
def api_clone_reel_templatize():
    """Turn clone-reel analysis + Seedance prompt into a saved user Seedance format."""
    from clone_reel import clone_reel_templatize_prompt
    from seedance_format_registry import FormatValidationError, format_row_to_api, validate_format_payload

    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    if not name:
        return jsonify({"ok": False, "error": "name is required"}), 400

    analysis = (body.get("analysis") or "").strip()
    seedance_prompt = (body.get("seedance_prompt") or "").strip()
    sections = body.get("sections") if isinstance(body.get("sections"), list) else None
    ugc_format = body.get("ugc_format") if isinstance(body.get("ugc_format"), dict) else None
    viral_analysis = (
        body.get("viral_analysis") if isinstance(body.get("viral_analysis"), dict) else None
    )
    source_url = (body.get("source_url") or "").strip()

    if not analysis and not seedance_prompt and not sections:
        return jsonify(
            {
                "ok": False,
                "error": "Clone reel analysis or Seedance prompt required — run Clone reel first",
            }
        ), 400

    user_prompt = clone_reel_templatize_prompt(
        name=name,
        analysis=analysis,
        seedance_prompt=seedance_prompt,
        sections=sections,
        ugc_format=ugc_format,
        viral_analysis=viral_analysis,
        source_url=source_url,
    )
    description = (body.get("description") or "").strip()
    if not description:
        bits = ["Saved from Clone Reel"]
        if ugc_format and ugc_format.get("format_id"):
            bits.append(f"detected: {ugc_format['format_id']}")
        if source_url:
            bits.append(source_url[:200])
        description = " · ".join(bits)

    try:
        validated = _operator_llm_draft_seedance_format(
            user_prompt,
            name=name,
            description=description,
        )
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception:
        logger.exception("clone_reel templatize LLM draft failed")
        return jsonify({"ok": False, "error": "Format generation failed"}), 502

    if ugc_format:
        style_id = (ugc_format.get("seedance_style_id") or "").strip()
        if style_id and not (validated.get("seedance_style_id") or "").strip():
            validated["seedance_style_id"] = style_id
        fmt_mode = (ugc_format.get("format_mode") or "").strip().lower()
        spec = validated.get("capture_spec")
        if isinstance(spec, dict) and fmt_mode in ("walking", "tripod", "b2b"):
            spec.setdefault("format_mode", fmt_mode)
            validated["walking"] = fmt_mode == "walking"
            validated["camera_lift_s1"] = fmt_mode == "walking"

    try:
        validated = validate_format_payload(validated)
    except FormatValidationError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    fid = db.create_seedance_user_format(**validated)
    row = db.get_seedance_user_format(fid)
    fmt = format_row_to_api(row)
    return jsonify(
        {
            "ok": True,
            "format": fmt,
            "message": f"Format “{fmt.get('name') or name}” saved — use it in Studio as a Seedance style.",
        }
    ), 201


# ---------- video editor ----------

@app.get("/api/editor/projects")
def api_list_editor_projects():
    client_id = request.args.get("client_id", type=int)
    return jsonify(db.list_editor_projects(client_id))


@app.post("/api/editor/projects")
def api_create_editor_project():
    body = request.get_json(force=True, silent=True) or {}
    name = body.pop("name", "").strip() or "Untitled Project"
    client_id = body.pop("client_id", None)
    pid = db.create_editor_project(name, client_id, **body)
    return jsonify(db.get_editor_project(pid)), 201


@app.get("/api/editor/projects/<int:pid>")
def api_get_editor_project(pid):
    p = db.get_editor_project(pid)
    if not p:
        return {"error": "not found"}, 404
    return jsonify(p)


@app.put("/api/editor/projects/<int:pid>")
def api_update_editor_project(pid):
    body = request.get_json(force=True, silent=True) or {}
    db.update_editor_project(pid, **body)
    return jsonify(db.get_editor_project(pid))


@app.delete("/api/editor/projects/<int:pid>")
def api_delete_editor_project(pid):
    db.delete_editor_project(pid)
    return {"ok": True}


@app.post("/api/editor/projects/<int:pid>/media")
def api_editor_upload_media(pid):
    """Upload a clip file for the timeline (video, image, audio)."""
    from video_editor_render import editor_media_dir
    from werkzeug.utils import secure_filename

    p = db.get_editor_project(pid)
    if not p:
        return {"error": "not found"}, 404
    f = request.files.get("file")
    if not f or not f.filename:
        return {"error": "file required"}, 400
    safe = secure_filename(f.filename) or "upload.bin"
    dest = editor_media_dir(pid) / safe
    f.save(str(dest))
    url = f"/api/editor/projects/{pid}/media/{safe}"
    return jsonify({"ok": True, "url": url, "filename": safe, "path": str(dest)})


@app.get("/api/editor/projects/<int:pid>/media/<path:filename>")
def api_editor_serve_media(pid, filename):
    from video_editor_render import editor_media_dir
    from werkzeug.utils import secure_filename

    safe = secure_filename(filename)
    path = editor_media_dir(pid) / safe
    if not path.is_file():
        return {"error": "not found"}, 404
    mime = "video/mp4"
    if safe.lower().endswith((".jpg", ".jpeg")):
        mime = "image/jpeg"
    elif safe.lower().endswith(".png"):
        mime = "image/png"
    elif safe.lower().endswith((".mp3", ".wav", ".m4a")):
        mime = "audio/mpeg"
    return send_file(str(path), mimetype=mime, as_attachment=False)


@app.post("/api/editor/projects/<int:pid>/export")
def api_editor_export(pid):
    from video_editor_render import start_export_job

    p = db.get_editor_project(pid)
    if not p:
        return {"error": "not found"}, 404
    timeline = p.get("timeline") or []
    if not timeline:
        return {"error": "Add clips to the timeline before exporting"}, 400
    db.update_editor_project(pid, status="exporting")
    job_id = start_export_job(p)

    def _poll_and_save() -> None:
        import time as _time
        from video_editor_render import get_export_job

        for _ in range(600):
            job = get_export_job(job_id)
            if not job:
                return
            if job["status"] == "done":
                db.update_editor_project(
                    pid,
                    status="done",
                    output_path=job.get("output_path"),
                )
                return
            if job["status"] == "error":
                db.update_editor_project(pid, status="error")
                return
            _time.sleep(1)

    threading.Thread(target=_poll_and_save, daemon=True).start()
    return jsonify({"ok": True, "job_id": job_id, "status": "queued"})


@app.get("/api/editor/export/<job_id>/status")
def api_editor_export_status(job_id: str):
    from video_editor_render import get_export_job

    job = get_export_job(job_id)
    if not job:
        return {"error": "not found"}, 404
    out = job.get("output_path")
    download_url = None
    if job.get("status") == "done" and out:
        pid = job.get("project_id")
        download_url = f"/api/editor/projects/{pid}/download?job_id={job_id}"
    return jsonify({**job, "download_url": download_url})


@app.get("/api/editor/projects/<int:pid>/download")
def api_editor_download(pid):
    from video_editor_render import get_export_job

    job_id = request.args.get("job_id")
    if job_id:
        job = get_export_job(job_id)
        if not job or job.get("project_id") != pid or job.get("status") != "done":
            return {"error": "export not ready"}, 404
        out = job.get("output_path")
    else:
        p = db.get_editor_project(pid)
        if not p or not p.get("output_path"):
            return {"error": "no export yet"}, 404
        out = p.get("output_path")
    path = Path(out)
    if not path.is_file():
        return {"error": "file missing"}, 404
    return send_file(
        str(path),
        mimetype="video/mp4",
        as_attachment=True,
        download_name=f"editor-project-{pid}.mp4",
    )


@app.get("/api/broll/health")
def api_broll_health():
    """Check whether the Node B-roll server is reachable."""
    from broll_proxy import BROLL_SERVER_URL, check_broll_server_health

    return jsonify(check_broll_server_health())


# ---------- export jobs ----------

def _map_export_platform(platform: str) -> str:
    return {
        "meta": "meta",
        "instagram_story": "meta",
        "instagram_feed": "meta",
        "tiktok": "tiktok",
        "youtube_shorts": "shorts",
    }.get(platform or "meta", "meta")


def _process_export_job(job_id: int, user_id: int) -> None:
    """Background ffmpeg transcode for an export job."""
    import auth as _auth

    _auth.set_current_user(user_id)
    job = db.get_export_job(job_id)
    if not job or job.get("status") != "pending":
        return
    db.update_export_job(job_id, status="processing")
    try:
        creative_id = job.get("creative_id")
        if not creative_id:
            raise ValueError("creative_id required")
        creative = db.get_ad_creative(int(creative_id))
        if not creative:
            raise ValueError("creative not found")
        video_rel = (creative.get("video_path") or "").strip()
        if not video_rel:
            raise ValueError("creative has no video_path")
        video_in = (Path(__file__).parent / video_rel).resolve()
        if not video_in.is_file():
            raise ValueError("source video missing on disk")
        plat = _map_export_platform(job.get("platform"))
        out_dir = Path(__file__).parent / "data" / "output" / "exports" / str(job_id)
        from platforms import export_platform

        out = export_platform(video_in, plat, out_dir)
        rel = str(out.relative_to(Path(__file__).parent)).replace("\\", "/")
        db.update_export_job(job_id, status="ready", output_path=rel)
    except Exception as exc:
        logger.exception("export_job.failed job_id=%s", job_id)
        db.update_export_job(job_id, status="error", error=str(exc)[:500])


def _queue_export_job(job_id: int, user_id: int) -> None:
    threading.Thread(
        target=_process_export_job,
        args=(job_id, user_id),
        daemon=True,
    ).start()


PLATFORM_SPECS = {
    "meta": {"max_duration_s": 240, "max_file_mb": 4096,
             "formats": ["9:16", "1:1", "4:5", "16:9"]},
    "tiktok": {"max_duration_s": 180, "max_file_mb": 512,
               "formats": ["9:16"]},
    "youtube_shorts": {"max_duration_s": 60, "max_file_mb": 256,
                       "formats": ["9:16"]},
    "youtube": {"max_duration_s": 7200, "max_file_mb": 12288,
                "formats": ["16:9", "9:16"]},
    "instagram_story": {"max_duration_s": 60, "max_file_mb": 250,
                        "formats": ["9:16"]},
    "instagram_feed": {"max_duration_s": 60, "max_file_mb": 250,
                       "formats": ["1:1", "4:5"]},
    "twitter": {"max_duration_s": 140, "max_file_mb": 512,
                "formats": ["16:9", "1:1", "9:16"]},
    "linkedin": {"max_duration_s": 600, "max_file_mb": 5120,
                 "formats": ["16:9", "1:1", "9:16"]},
}


@app.get("/api/export/specs")
def api_export_specs():
    return jsonify(PLATFORM_SPECS)


@app.get("/api/export/jobs")
def api_list_export_jobs():
    creative_id = request.args.get("creative_id", type=int)
    return jsonify(db.list_export_jobs(creative_id))


@app.post("/api/export/jobs")
def api_create_export_job():
    body = request.get_json(force=True, silent=True) or {}
    body.setdefault("platform", "meta")
    body.setdefault("format", "9:16")
    spec = PLATFORM_SPECS.get(body["platform"], PLATFORM_SPECS["meta"])
    body.setdefault("max_duration_s", spec["max_duration_s"])
    body.setdefault("max_file_mb", spec["max_file_mb"])
    body.setdefault("aspect_ratio", body["format"])
    eid = db.create_export_job(**body)
    _queue_export_job(eid, g.user_id)
    return jsonify(db.get_export_job(eid)), 201


@app.post("/api/export/bulk")
def api_bulk_export():
    """Create export jobs for multiple creatives × platforms."""
    body = request.get_json(force=True, silent=True) or {}
    creative_ids = body.get("creative_ids", [])
    platforms = body.get("platforms", ["meta", "tiktok"])
    results = []
    for cid in creative_ids:
        for plat in platforms:
            spec = PLATFORM_SPECS.get(plat, PLATFORM_SPECS["meta"])
            for fmt in spec["formats"][:1]:
                eid = db.create_export_job(
                    creative_id=cid, platform=plat, format=fmt,
                    max_duration_s=spec["max_duration_s"],
                    max_file_mb=spec["max_file_mb"])
                _queue_export_job(eid, g.user_id)
                results.append(db.get_export_job(eid))
    return jsonify(results), 201


@app.get("/api/export/jobs/<int:eid>/file")
def api_export_job_file(eid):
    job = db.get_export_job(eid)
    if not job or job.get("status") != "ready":
        return {"error": "not ready"}, 404
    rel = (job.get("output_path") or "").strip()
    if not rel:
        return {"error": "no output"}, 404
    p = (Path(__file__).parent / rel).resolve()
    root = (Path(__file__).parent / "data" / "output" / "exports").resolve()
    if not str(p).startswith(str(root)) or not p.is_file():
        return {"error": "file missing"}, 404
    return send_file(p, mimetype="video/mp4", as_attachment=True, download_name=p.name)


# ---------- team & approvals ----------

@app.get("/api/team")
def api_list_team():
    return jsonify(db.list_team_members())


@app.post("/api/team")
@require_role("admin")
def api_create_team_member():
    body = request.get_json(force=True, silent=True) or {}
    name = body.get("name", "").strip()
    email = body.get("email", "").strip()
    if not name or not email:
        return {"error": "name and email required"}, 400
    import sqlite3
    try:
        mid = db.create_team_member(
            name, email, body.get("role", "viewer"), body.get("avatar_url"))
    except sqlite3.IntegrityError:
        return {"error": "email already exists"}, 409
    return jsonify(db.get_team_member(mid)), 201


@app.put("/api/team/<int:mid>")
@require_role("admin")
def api_update_team_member(mid):
    body = request.get_json(force=True, silent=True) or {}
    db.update_team_member(mid, **body)
    return jsonify(db.get_team_member(mid))


@app.delete("/api/team/<int:mid>")
@require_role("admin")
def api_delete_team_member(mid):
    _audit("delete", "team_member", mid)
    db.delete_team_member(mid)
    return {"ok": True}


@app.get("/api/approvals")
def api_list_approvals():
    status = request.args.get("status")
    return jsonify(db.list_approvals(status))


@app.post("/api/approvals")
def api_create_approval():
    body = request.get_json(force=True, silent=True) or {}
    creative_id = body.get("creative_id")
    if not creative_id:
        return {"error": "creative_id required"}, 400
    aid = db.create_approval(
        creative_id, body.get("requester_id"),
        body.get("reviewer_id"), body.get("note", ""))
    return jsonify(db.get_approval(aid)), 201


@app.put("/api/approvals/<int:aid>")
@require_role("reviewer")
def api_decide_approval(aid):
    body = request.get_json(force=True, silent=True) or {}
    status = body.get("status", "approved")
    if not db.decide_approval(aid, status, body.get("decision_note", "")):
        return {"error": "not found"}, 404
    creative = db.get_approval(aid)
    if creative and status == "approved":
        db.update_ad_creative(creative["creative_id"], status="approved")
    elif creative and status == "rejected":
        db.update_ad_creative(creative["creative_id"], status="draft")
    return jsonify(db.get_approval(aid))


# ---------- product interactions ----------

@app.get("/api/product-interactions")
def api_list_product_interactions():
    client_id = request.args.get("client_id", type=int)
    return jsonify(db.list_product_interactions(client_id))


@app.post("/api/product-interactions")
def api_create_product_interaction():
    body = request.get_json(force=True, silent=True) or {}
    if not body.get("product_name"):
        return {"error": "product_name required"}, 400
    pid = db.create_product_interaction(**body)
    return jsonify(db.get_product_interaction(pid)), 201


@app.put("/api/product-interactions/<int:pid>")
def api_update_product_interaction(pid):
    body = request.get_json(force=True, silent=True) or {}
    db.update_product_interaction(pid, **body)
    return jsonify(db.get_product_interaction(pid))


@app.post("/api/product-interactions/<int:pid>/generate")
def api_generate_product_interaction(pid):
    """AI generates prompt for avatar+product interaction."""
    interaction = db.get_product_interaction(pid)
    if not interaction:
        return {"error": "not found"}, 404
    from script_generator import _llm
    prompt = f"""Generate a video generation prompt for an AI avatar interacting with a product.

Product: {interaction['product_name']}
Interaction type: {interaction['interaction_type']}
{f"Custom instructions: {interaction['prompt_override']}" if interaction.get('prompt_override') else ""}

Create a detailed image-to-video prompt that shows a realistic person:
- {interaction['interaction_type']}ing the product naturally
- Looking at camera, natural lighting, clean background
- Professional UGC style, TikTok/Instagram aesthetic
- 5-8 seconds, smooth motion

Return JSON with:
- "image_prompt": prompt for the start frame (person + product)
- "video_prompt": prompt for animating the frame
- "duration_s": recommended duration
"""
    result = _llm(prompt, system="Expert video prompt engineer. JSON only.")
    try:
        data = _json.loads(result)
    except (_json.JSONDecodeError, TypeError):
        data = {"image_prompt": f"Person holding {interaction['product_name']}",
                "video_prompt": "Person looks at camera, holds product up",
                "duration_s": 5}
    return jsonify(data)


@app.delete("/api/product-interactions/<int:pid>")
def api_delete_product_interaction(pid):
    db.delete_product_interaction(pid)
    return {"ok": True}


# ---------- competitor ads ----------

@app.get("/api/competitor-ads")
def api_list_competitor_ads():
    client_id = request.args.get("client_id", type=int)
    if client_id is not None and client_id <= 0:
        client_id = None
    return jsonify(db.list_competitor_ads(client_id))


@app.get("/api/competitor-ads/configured")
@require_auth
def api_list_configured_competitors():
    """Configured competitor targets per brand workspace (from client config/notes)."""
    client_id = request.args.get("client_id", type=int)
    if client_id is not None and client_id <= 0:
        client_id = None
    return jsonify({"targets": db.configured_competitor_targets(client_id)})


@app.post("/api/competitor-ads")
def api_create_competitor_ad():
    body = request.get_json(force=True, silent=True) or {}
    if not body.get("competitor_name"):
        return {"error": "competitor_name required"}, 400
    cid = db.create_competitor_ad(**body)
    return jsonify(db.get_competitor_ad(cid)), 201


def _competitor_scrape_result_row(item: dict, index: int, **extra: Any) -> dict:
    """Map scraped_content-shaped Meta item to Competitor Ads API row."""
    raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
    ad_id = str(raw.get("ad_archive_id") or raw.get("id") or f"meta_{index}")
    thumb = (
        item.get("thumbnail_url")
        or raw.get("thumbnail_url")
        or raw.get("image_url")
    )
    media = raw.get("media_url") or raw.get("video_url") or item.get("media_url")
    is_video = "video" in str(item.get("content_type") or raw.get("media_type") or "").lower()
    video_url = raw.get("video_url") or (media if is_video else None)
    row = {
        "ad_id": ad_id,
        "page_id": raw.get("page_id") or None,
        "page_name": raw.get("page_name") or item.get("author_username") or extra.get("page_name") or "",
        "start_date": raw.get("start_date") or raw.get("ad_delivery_start_time") or None,
        "end_date": raw.get("end_date") or raw.get("ad_delivery_stop_time") or None,
        "days_running": raw.get("days_running"),
        "spend": raw.get("spend") if isinstance(raw.get("spend"), dict) else None,
        "impressions": raw.get("impressions") if isinstance(raw.get("impressions"), dict) else None,
        "text": raw.get("body_text") or item.get("caption") or "",
        "hook": item.get("hook") or raw.get("headline") or "",
        "cta": raw.get("cta") or None,
        "landing_url": raw.get("link_url") or raw.get("landing_page") or None,
        "ad_snapshot_url": raw.get("ad_snapshot_url") or item.get("source_url") or None,
        "media_url": media,
        "video_url": video_url,
        "thumbnail_url": thumb,
        "media_type": "video" if is_video else "image",
        "publisher_platforms": raw.get("publisher_platforms") or [],
        "source": raw.get("source") or "meta_ad_library",
        "raw": raw,
        "has_media": bool(thumb or media),
    }
    row.update({k: v for k, v in extra.items() if k not in row})
    try:
        from meta_media import prepare_meta_preview_url

        preview = prepare_meta_preview_url(
            ad_id,
            thumbnail_url=thumb,
            media_url=media,
            cache=True,
        )
        if preview:
            row["preview_url"] = preview
    except Exception:
        pass
    return row


def _attach_meta_preview_urls(rows: list[dict]) -> list[dict]:
    """Ensure scrape API rows expose preview_url + has_media for the UI."""
    out: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        ad_id = str(row.get("ad_id") or "")
        thumb = row.get("thumbnail_url")
        media = row.get("media_url")
        row["has_media"] = bool(thumb or media)
        if ad_id and not row.get("preview_url") and row["has_media"]:
            try:
                from meta_media import prepare_meta_preview_url

                preview = prepare_meta_preview_url(
                    ad_id,
                    thumbnail_url=thumb,
                    media_url=media,
                    cache=True,
                )
                if preview:
                    row["preview_url"] = preview
            except Exception:
                pass
        out.append(row)
    return out


@app.get("/api/competitor-ads/media/<path:ad_id>")
def api_competitor_ad_media(ad_id: str):
    """Proxy/cache Meta creative URLs (fbcdn blocks hotlinking in browsers)."""
    remote = (request.args.get("url") or "").strip() or None
    from meta_media import proxy_meta_media_response

    return proxy_meta_media_response(ad_id, remote)


@app.post("/api/competitor-ads/scrape-meta")
def api_scrape_competitor_meta_ads():
    """Scrape Meta/Facebook Ads Library for a competitor brand/page."""
    if not META_AD_LIBRARY_ENABLED:
        return jsonify({"error": "META_AD_LIBRARY_ENABLED is false"}), 503

    body = request.get_json(force=True, silent=True) or {}
    query = (body.get("query") or body.get("brand") or body.get("competitor") or "").strip()
    page_id = (body.get("page_id") or body.get("meta_page_id") or "").strip() or None
    country = (body.get("country") or "").strip() or None
    limit = body.get("limit")
    persist_raw = body.get("persist")
    if persist_raw is None:
        persist = True
    elif isinstance(persist_raw, str):
        persist = persist_raw.strip().lower() not in ("0", "false", "no", "off")
    else:
        persist = bool(persist_raw)
    auto_analyze = _parse_auto_analyze_flag(body.get("auto_analyze"), default=persist)
    client_id = body.get("client_id")
    creative_type_raw = (body.get("creative_type") or body.get("creative_types") or "").strip()
    creative_types = {
        t.strip().lower()
        for t in re.split(r"[,;\s]+", creative_type_raw)
        if t and str(t).strip()
    }
    if not creative_types:
        creative_types = {"video", "image"}

    try:
        limit_int = int(limit) if limit is not None else 12
    except (TypeError, ValueError):
        limit_int = 12
    limit_int = max(1, min(50, limit_int))

    if not query and not page_id:
        return jsonify({"error": "query or page_id required"}), 400

    try:
        from meta_ad_library_scraper import scrape_meta_ads_by_keywords

        keywords = [query] if query else []
        scraped = scrape_meta_ads_by_keywords(
            keywords,
            per_keyword_limit=limit_int,
            page_id=page_id,
            country=country,
            media_type="all",
        )
        items = scraped.items or []
    except Exception as exc:
        logger.exception("competitor-ads meta scrape failed query=%s page_id=%s", query, page_id)
        try:
            from alert_service import alert_scraper_failure
            alert_scraper_failure(
                provider="meta_ad_library",
                message=str(exc),
                user_id=getattr(g, "user_id", 0),
                status=503,
                extra={"query": query, "page_id": page_id},
            )
        except Exception:
            pass
        return jsonify({"error": "Meta Ads Library scrape failed", "detail": str(exc)}), 503

    filtered_stats: dict[str, int] = {}
    try:
        items, filtered_stats = db.filter_competitor_scrape_items(
            items,
            own_labels=[],
            category=None,
            creative_types=creative_types,
        )
    except Exception:
        filtered_stats = {}

    cap = limit_int * max(1, len([k for k in [query] if k]) or 1)
    results = [
        _competitor_scrape_result_row(it, i, page_name=query or "")
        for i, it in enumerate(items[:cap])
    ]
    results = _attach_meta_preview_urls(results)

    saved_ids: list[int] = []
    analyze_entries: list[dict] = []
    if persist and results:
        for r in results:
            try:
                cid = db.create_competitor_ad(
                    client_id=client_id,
                    competitor_name=r.get("page_name") or query or "Competitor",
                    platform="meta",
                    ad_id=r.get("ad_id"),
                    page_id=r.get("page_id"),
                    page_name=r.get("page_name"),
                    ad_url=r.get("ad_snapshot_url"),
                    landing_url=r.get("landing_url"),
                    ad_snapshot_url=r.get("ad_snapshot_url"),
                    hook_text=r.get("hook"),
                    script_text=r.get("text"),
                    media_type=r.get("media_type") or "video",
                    cta_text=r.get("cta"),
                    estimated_spend=(
                        f"{(r.get('spend') or {}).get('lower_bound', '')}-{(r.get('spend') or {}).get('upper_bound', '')}"
                        if isinstance(r.get("spend"), dict) and (r.get("spend") or {}).get("lower_bound") is not None
                        else None
                    ),
                    raw=r.get("raw") if isinstance(r.get("raw"), dict) else {},
                    media_url=r.get("media_url"),
                    video_url=r.get("video_url"),
                    thumbnail_url=r.get("thumbnail_url"),
                    analysis={},
                )
                saved_ids.append(int(cid))
                analyze_entries.append({
                    "competitor_ad_id": int(cid),
                    **_competitor_analyze_body_from_scrape(
                        r,
                        client_id=client_id,
                        competitor_name=r.get("page_name") or query or "Competitor",
                    ),
                })
            except Exception:
                logger.exception("competitor-ads persist failed ad_id=%s", r.get("ad_id"))

    analyze_extra = _competitor_scrape_apply_auto_analyze(
        analyze_entries,
        auto_analyze=bool(persist and auto_analyze),
        scrape_limit=limit_int,
    )

    return jsonify(
        {
            "ok": True,
            "query": query or None,
            "page_id": page_id,
            "country": country,
            "count": len(results),
            "items": results,
            "persisted": persist,
            "saved_ids": saved_ids,
            "auto_analyze": bool(persist and auto_analyze),
            "sources": getattr(scraped, "sources", None),
            "blocked": bool(getattr(scraped, "blocked", False)),
            "errors": getattr(scraped, "errors", None),
            "creative_type": ",".join(sorted(creative_types)),
            "filtered": filtered_stats,
            **analyze_extra,
        }
    )


@app.post("/api/competitor-ads/resolve-competitors")
@require_auth
def api_resolve_competitors():
    """Resolve competitor brand names for a brand (config first, then LLM)."""
    body = request.get_json(force=True, silent=True) or {}
    brand_name = (body.get("brand_name") or body.get("brand") or body.get("query") or "").strip()
    client_id = body.get("client_id")
    try:
        client_id_int = int(client_id) if client_id is not None else None
    except (TypeError, ValueError):
        client_id_int = None
    if client_id_int is not None and client_id_int <= 0:
        client_id_int = None

    allow_llm = body.get("allow_llm", True) is not False
    explicit_raw = body.get("competitors") or body.get("keywords")
    explicit_competitors: list[str] | None = None
    if isinstance(explicit_raw, list):
        explicit_competitors = [
            str(x).strip() for x in explicit_raw if str(x).strip()
        ] or None
    resolved = db.resolve_competitors_for_brand(
        brand_name=brand_name or None,
        client_id=client_id_int,
        allow_llm=allow_llm,
        explicit_competitors=explicit_competitors,
    )
    competitors = resolved.get("competitors") or []
    targets = resolved.get("targets") or [
        {"client_id": resolved.get("client_id") or client_id_int, "competitor": name}
        for name in competitors
    ]
    return jsonify({
        "ok": bool(competitors),
        "brand_name": resolved.get("brand_name"),
        "client_id": resolved.get("client_id"),
        "competitors": competitors,
        "keywords": competitors,
        "targets": targets,
        "source": resolved.get("source"),
        "search_queries": resolved.get("search_queries") or {},
        "category": resolved.get("category"),
    })


@app.post("/api/competitor-ads/scrape-configured")
@require_auth
def api_scrape_configured_competitors():
    """Scrape Meta Ad Library for competitors of a brand (configured or LLM-discovered)."""
    if not META_AD_LIBRARY_ENABLED:
        return jsonify({"error": "META_AD_LIBRARY_ENABLED is false"}), 503

    body = request.get_json(force=True, silent=True) or {}
    client_id = body.get("client_id")
    try:
        client_id_int = int(client_id) if client_id is not None else None
    except (TypeError, ValueError):
        client_id_int = None
    if client_id_int is not None and client_id_int <= 0:
        client_id_int = None

    brand_name = (body.get("brand_name") or body.get("brand") or body.get("query") or "").strip()
    allow_llm = body.get("allow_llm", True) is not False
    explicit_raw = body.get("competitors") or body.get("keywords")
    explicit_competitors: list[str] | None = None
    if isinstance(explicit_raw, list):
        explicit_competitors = [
            str(x).strip() for x in explicit_raw if str(x).strip()
        ] or None

    country = (body.get("country") or "").strip() or None
    persist = bool(body.get("persist", True))
    auto_analyze = _parse_auto_analyze_flag(body.get("auto_analyze"), default=persist)
    creative_type_raw = (body.get("creative_type") or body.get("creative_types") or "").strip()
    creative_types = {
        t.strip().lower()
        for t in re.split(r"[,;\\s]+", creative_type_raw)
        if t and str(t).strip()
    }
    if not creative_types:
        creative_types = {"video", "image"}
    try:
        limit_int = int(body.get("limit") or 8)
    except (TypeError, ValueError):
        limit_int = 8
    limit_int = max(1, min(20, limit_int))

    resolved = db.resolve_competitors_for_brand(
        brand_name=brand_name or None,
        client_id=client_id_int,
        allow_llm=allow_llm,
        explicit_competitors=explicit_competitors,
    )
    competitors = resolved.get("competitors") or []
    targets = resolved.get("targets") or []
    tag_client_id = resolved.get("client_id") or client_id_int

    if not competitors:
        return jsonify({
            "ok": False,
            "error": "no_competitors_resolved",
            "brand_name": resolved.get("brand_name"),
            "client_id": tag_client_id,
            "source": resolved.get("source"),
            "message": (
                "Could not find competitors for this brand. Add config.competitors on the "
                'brand workspace, a notes line "Competitors: A, B", or set OPENAI_API_KEY '
                "/ ANTHROPIC_API_KEY for automatic discovery."
            ),
            "targets": [],
            "keywords": [],
            "count": 0,
            "items": [],
        }), 400

    keywords = competitors
    query_to_competitor: dict[str, str] = {}
    if targets:
        for t in targets:
            name = (t.get("competitor") or t.get("name") or "").strip()
            q = (t.get("meta_search_query") or t.get("search_query") or "").strip()
            if name:
                q = q or name
                query_to_competitor[q] = name
    else:
        for name in keywords:
            query_to_competitor[name] = name

    try:
        from meta_ad_library_scraper import scrape_meta_ads_by_keywords

        scraped = scrape_meta_ads_by_keywords(
            list(query_to_competitor.keys()),
            per_keyword_limit=limit_int,
            country=country,
            media_type="all",
        )
        items = scraped.items or []
    except Exception as exc:
        logger.exception("scrape-configured competitors failed")
        return jsonify({"error": "Meta Ads Library scrape failed", "detail": str(exc)}), 503

    # Post-scrape relevance filter (drop text-only and known false positives).
    filtered_stats: dict[str, int] = {}
    try:
        items, filtered_stats = db.filter_competitor_scrape_items(
            items,
            own_labels=resolved.get("own_labels") or [],
            category=resolved.get("category"),
            creative_types=creative_types,
        )
    except Exception:
        filtered_stats = {}

    competitor_to_client: dict[str, int] = {}
    for t in targets:
        key = str(t["competitor"]).strip().lower()
        cid = t.get("client_id")
        if key and key not in competitor_to_client and cid is not None:
            competitor_to_client[key] = int(cid)

    results = []
    saved_ids: list[int] = []
    analyze_entries: list[dict] = []
    for i, item in enumerate(items):
        raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
        page_name = (
            raw.get("page_name") or item.get("author_username") or ""
        ).strip()
        matched_competitor = query_to_competitor.get(str(item.get("topic") or "").strip()) if item.get("topic") else None
        matched_competitor = matched_competitor or query_to_competitor.get(str(item.get("query") or "").strip())
        matched_competitor = matched_competitor or query_to_competitor.get(str(item.get("keyword") or "").strip())
        lookup = (matched_competitor or page_name).lower() or str(item.get("hook") or "").lower()
        tag_client = competitor_to_client.get(lookup)
        if tag_client is None:
            for comp, cid in competitor_to_client.items():
                if comp in lookup or lookup in comp:
                    tag_client = cid
                    break
        row = _competitor_scrape_result_row(
            item,
            i,
            page_name=page_name or None,
            client_id=tag_client,
            competitor=matched_competitor,
        )
        results.append(row)
        if persist:
            try:
                comp_name = matched_competitor or page_name or lookup or "Competitor"
                cid = db.create_competitor_ad(
                    client_id=tag_client,
                    competitor_name=comp_name,
                    platform="meta",
                    ad_id=row.get("ad_id"),
                    page_id=row.get("page_id"),
                    page_name=row.get("page_name"),
                    ad_url=row.get("ad_snapshot_url"),
                    landing_url=row.get("landing_url"),
                    ad_snapshot_url=row.get("ad_snapshot_url"),
                    hook_text=row.get("hook"),
                    script_text=row.get("text"),
                    media_type=row.get("media_type") or "video",
                    raw=row.get("raw") if isinstance(row.get("raw"), dict) else {},
                    media_url=row.get("media_url"),
                    video_url=row.get("video_url"),
                    thumbnail_url=row.get("thumbnail_url"),
                    analysis={},
                )
                saved_ids.append(int(cid))
                analyze_entries.append({
                    "competitor_ad_id": int(cid),
                    **_competitor_analyze_body_from_scrape(
                        row,
                        client_id=tag_client,
                        competitor_name=comp_name,
                    ),
                })
            except Exception:
                logger.exception(
                    "scrape-configured persist failed page=%s", page_name
                )
    results = _attach_meta_preview_urls(results)

    analyze_extra = _competitor_scrape_apply_auto_analyze(
        analyze_entries,
        auto_analyze=bool(persist and auto_analyze),
        scrape_limit=limit_int,
    )

    return jsonify({
        "ok": True,
        "brand_name": resolved.get("brand_name"),
        "client_id": tag_client_id,
        "source": resolved.get("source"),
        "competitors": keywords,
        "keywords": keywords,
        "targets": targets,
        "search_queries": resolved.get("search_queries") or {},
        "creative_type": ",".join(sorted(creative_types)),
        "filtered": filtered_stats,
        "count": len(results),
        "items": results,
        "persisted": persist,
        "saved_ids": saved_ids,
        "auto_analyze": bool(persist and auto_analyze),
        "sources": getattr(scraped, "sources", None),
        "blocked": bool(getattr(scraped, "blocked", False)),
        "errors": getattr(scraped, "errors", None),
        **analyze_extra,
    })


def _parse_auto_analyze_flag(value: Any, *, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "no", "off")
    return bool(value)


def _competitor_analyze_body_from_scrape(
    row: dict,
    *,
    client_id: Any = None,
    competitor_name: str | None = None,
) -> dict:
    """Build analyze payload from a Meta scrape result row."""
    raw = row.get("raw") if isinstance(row.get("raw"), dict) else {}
    return {
        "competitor_name": (
            competitor_name
            or row.get("page_name")
            or row.get("competitor")
            or "Competitor"
        ),
        "ad_url": row.get("ad_snapshot_url"),
        "hook_text": row.get("hook") or "",
        "script_text": row.get("text") or "",
        "client_id": client_id if client_id is not None else row.get("client_id"),
        "media_url": row.get("media_url"),
        "video_url": row.get("video_url"),
        "media_type": row.get("media_type"),
        "raw": raw,
    }


def _run_competitor_ad_analysis(body: dict) -> dict:
    """Multimodal + strategist JSON analysis for a competitor ad payload."""
    competitor_name = str(body.get("competitor_name") or "").strip()
    ad_url = body.get("ad_url", "")
    hook_text = body.get("hook_text", "")
    script_text = body.get("script_text", "")
    media_type = str(body.get("media_type") or "").strip().lower()
    media_url = str(body.get("media_url") or body.get("video_url") or "").strip()
    raw = body.get("raw") if isinstance(body.get("raw"), dict) else {}

    video_analysis: dict | None = None
    watched_video = False
    try:
        from content_analyst import analyze_scraped_content, gemini_available
        if gemini_available() and (ad_url or media_url or hook_text or script_text):
            if not media_url and ad_url:
                try:
                    from meta_ad_library_scraper import get_meta_ad_media_urls
                    resolved = get_meta_ad_media_urls(ad_url, raw, fetch_snapshot=True)
                    media_url = (
                        resolved.get("video_url")
                        or resolved.get("media_url")
                        or resolved.get("thumbnail_url")
                        or ""
                    )
                except Exception:
                    media_url = ""

            is_video = media_type == "video" or (
                media_url and any(x in media_url.lower() for x in (".mp4", "video"))
            )
            scrape_row = {
                "platform": "meta",
                "source_url": ad_url or None,
                "author_username": competitor_name,
                "caption": script_text or "",
                "hook": hook_text or "",
                "transcript": "",
                "content_type": "video_ad" if is_video else "image_ad",
                "thumbnail_url": raw.get("thumbnail_url") if isinstance(raw, dict) else None,
                "video_url": media_url if is_video else None,
                "media_url": media_url or None,
                "raw": {
                    **(raw or {}),
                    "media_url": media_url or None,
                    "video_url": media_url if is_video else None,
                },
            }
            video_analysis = analyze_scraped_content(
                scrape_row,
                prefer_video=bool(is_video and media_url),
            )
            watched_video = bool(
                isinstance(video_analysis, dict)
                and (
                    video_analysis.get("watched_video")
                    or video_analysis.get("video_analyzed")
                )
            )
    except Exception:
        video_analysis = None

    from script_generator import _llm

    if watched_video and isinstance(video_analysis, dict):
        prompt = f"""You already watched this competitor's video ad. Use the video analysis below — do NOT rely on ad copy alone.

Competitor: {competitor_name}
Video analysis JSON:
{_json.dumps(video_analysis)[:7000]}

Ad copy (secondary — may differ from what was spoken on screen):
Hook: {hook_text or '—'}
Body: {(script_text or '')[:1200]}

Return JSON only with strategist fields (do not rewrite why_it_works or visual_notes):
- "target_audience": who this ad targets
- "emotional_triggers": array of emotions used
- "cta_analysis": how effective their CTA is
- "strengths": array of 3 strengths (from the creative you watched)
- "weaknesses": array of 3 weaknesses
- "counter_strategy": how to beat this ad with your own UGC creative
- "suggested_hooks": 3 hooks that would outperform this ad
- "estimated_ctr_range": estimated CTR range like "1.5-2.5%"
"""
        result = _llm(prompt, system="Expert ad strategist. JSON only, no markdown.")
        try:
            strategy = _json.loads(result)
        except (_json.JSONDecodeError, TypeError):
            strategy = {}
        analysis: dict = {
            "hook_type": video_analysis.get("hook_type"),
            "why_it_works": video_analysis.get("why_it_works"),
            "visual_notes": video_analysis.get("visual_notes"),
            "opening_hook_3s": video_analysis.get("opening_hook_3s"),
            "on_screen_text": video_analysis.get("on_screen_text"),
            "spoken_script": video_analysis.get("spoken_script"),
            "structure_breakdown": video_analysis.get("structure_breakdown"),
            "retention_tactics": video_analysis.get("retention_tactics"),
            "watched_video": True,
            "video_analyzed": True,
            "analysis_source": "video",
        }
        if isinstance(strategy, dict):
            analysis.update(strategy)
        if video_analysis.get("analysis_errors"):
            analysis["analysis_errors"] = video_analysis.get("analysis_errors")
        return analysis

    prompt = f"""Analyze this competitor's ad creative and strategy.

Competitor: {competitor_name}
{f'Ad URL: {ad_url}' if ad_url else ''}
{f'Hook: {hook_text}' if hook_text else ''}
{f'Script: {script_text}' if script_text else ''}
{f'Video/Image observations (JSON): {_json.dumps(video_analysis)[:6000]}' if video_analysis else ''}

NOTE: Video was NOT available — base visual/audio insights on observations JSON only; label limitations in visual_notes.

Provide analysis as JSON:
- "hook_type": what type of hook they use (curiosity/pain/social_proof/urgency/story)
- "target_audience": who this ad targets
- "emotional_triggers": array of emotions used
- "cta_analysis": how effective their CTA is
- "strengths": array of 3 strengths
- "weaknesses": array of 3 weaknesses
- "counter_strategy": how to beat this ad with your own creative
- "suggested_hooks": 3 hooks that would outperform this ad
- "estimated_ctr_range": estimated CTR range like "1.5-2.5%"
- "why_it_works": 2-3 sentences on why it works (use video pacing/on-screen text when available)
- "visual_notes": what happens visually (empty string if not available)
- "analysis_source": "caption_only"
- "watched_video": false
"""
    result = _llm(prompt, system="Expert ad strategist. JSON only, no markdown.")
    try:
        analysis = _json.loads(result)
    except (_json.JSONDecodeError, TypeError):
        analysis = {"error": "Analysis failed"}

    if isinstance(analysis, dict) and isinstance(video_analysis, dict):
        if not analysis.get("hook_type") and video_analysis.get("hook_type"):
            analysis["hook_type"] = video_analysis.get("hook_type")
        if not analysis.get("target_audience") and video_analysis.get("audience"):
            analysis["target_audience"] = video_analysis.get("audience")
        if video_analysis.get("why_it_works"):
            analysis["why_it_works"] = video_analysis.get("why_it_works")
        if video_analysis.get("visual_notes"):
            analysis["visual_notes"] = video_analysis.get("visual_notes")
        analysis["video_analyzed"] = bool(video_analysis.get("video_analyzed"))
        analysis["watched_video"] = bool(video_analysis.get("watched_video"))
        analysis.setdefault(
            "analysis_source",
            "video" if video_analysis.get("watched_video") else "caption_only",
        )
        if video_analysis.get("analysis_errors"):
            analysis.setdefault("analysis_errors", video_analysis.get("analysis_errors"))
    elif isinstance(analysis, dict):
        analysis.setdefault("analysis_source", "caption_only")
        analysis.setdefault("watched_video", False)
    return analysis if isinstance(analysis, dict) else {"error": "Analysis failed"}


@app.post("/api/competitor-ads/analyze")
def api_analyze_competitor():
    """AI analyzes a competitor's ad strategy."""
    body = request.get_json(force=True, silent=True) or {}
    competitor_name = body.get("competitor_name", "").strip()
    if not competitor_name:
        return {"error": "competitor_name required"}, 400

    analysis = _run_competitor_ad_analysis(body)
    existing_id = body.get("competitor_ad_id")
    try:
        existing_id = int(existing_id) if existing_id is not None else None
    except (TypeError, ValueError):
        existing_id = None

    if existing_id:
        ad = db.get_competitor_ad(existing_id)
        if not ad:
            return {"error": "not found"}, 404
        db.update_competitor_ad(existing_id, analysis=analysis)
        return jsonify(db.get_competitor_ad(existing_id))

    body["analysis"] = analysis
    cid = db.create_competitor_ad(**body)
    return jsonify(db.get_competitor_ad(cid)), 201


@app.delete("/api/competitor-ads/<int:cid>")
def api_delete_competitor_ad(cid):
    db.delete_competitor_ad(cid)
    return {"ok": True}


@app.post("/api/competitor-ads/<int:cid>/remix")
@require_auth
def api_competitor_ad_remix(cid):
    """Remix a saved competitor ad into UGC studio concepts."""
    ad = db.get_competitor_ad(cid)
    if not ad:
        return {"error": "not found"}, 404
    result = _operator_action_spy_remix({"competitor_ad_id": cid})
    return jsonify(result)


# ---------- content scraper (organic viral) ----------

# 0 = analyze every item in the scrape batch (up to request limit). Set >0 to cap per request.
def _env_int(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("invalid %s=%r — using default %s", name, raw, default)
        return default


SCRAPER_AUTO_ANALYZE_MAX = _env_int("SCRAPER_AUTO_ANALYZE_MAX", 0)
# Max items to Gemini-analyze in one HTTP request (0 = no extra cap beyond scrape limit).
SCRAPER_SYNC_ANALYZE_MAX = _env_int("SCRAPER_SYNC_ANALYZE_MAX", 0)


def _safe_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        return int(val)
    try:
        return int(str(val).strip().replace(",", ""))
    except (TypeError, ValueError):
        return default


def _scraper_json_safe(value: Any) -> Any:
    """Make scraped rows JSON-serializable for Flask responses."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(k): _scraper_json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scraper_json_safe(v) for v in value]
    return str(value)


def _persist_scraped_items(items: list[dict], *, client_id: Any = None) -> list[dict]:
    """Insert scraped payloads and return hydrated DB rows (never None entries)."""
    created: list[dict] = []
    for item in items:
        row = _normalize_scraped_payload(item)
        if client_id and not row.get("client_id"):
            try:
                row["client_id"] = int(client_id)
            except (TypeError, ValueError):
                pass
        if not row.get("source_url") and not row.get("hook") and not row.get("caption"):
            continue
        try:
            sid = db.create_scraped_content(**row)
        except Exception as exc:
            logger.warning("create_scraped_content failed: %s", exc)
            continue
        hydrated = db.get_scraped_content(int(sid)) if sid else None
        if hydrated:
            created.append(hydrated)
        else:
            created.append({"id": sid, **row, "status": row.get("status", "new")})
    return created


def _auto_analyze_cap(created_len: int, *, max_items: int | None = None) -> int:
    """How many freshly scraped rows to analyze in this request."""
    if created_len <= 0:
        return 0
    if max_items is not None:
        return max(0, min(int(max_items), created_len))
    if SCRAPER_AUTO_ANALYZE_MAX <= 0:
        return created_len
    return min(SCRAPER_AUTO_ANALYZE_MAX, created_len)


def _auto_analyze_scraped_items(
    created: list[dict],
    *,
    prefer_video: bool = True,
    max_items: int | None = None,
    require_gemini: bool = False,
) -> tuple[list[dict], int, int, list[str], list[dict]]:
    """Run Gemini/content analyst on freshly scraped rows.

    Returns (rows, analyzed_count, failed_count, errors, per_item_results).
    Items stay status=new until analysis succeeds; only successes become analyzed.
    """
    cap = _auto_analyze_cap(len(created), max_items=max_items)
    if cap == 0:
        return created, 0, 0, [], []

    from content_analyst import analyze_scraped_content, gemini_available

    if require_gemini and not gemini_available():
        return (
            created,
            0,
            len(created[:cap]),
            ["GEMINI_API_KEY is not set — set GEMINI_API_KEY to auto-analyze scraped videos."],
            [
                {"id": row.get("id"), "status": "skipped", "error": "gemini_not_configured"}
                for row in created[:cap]
                if row and isinstance(row, dict)
            ],
        )

    if not gemini_available():
        try:
            from script_generator import llm_available
            if not llm_available():
                return (
                    created,
                    0,
                    len(created[:cap]),
                    ["no_llm_configured — set GEMINI_API_KEY or ANTHROPIC/OPENAI keys"],
                    [
                        {"id": row.get("id"), "status": "skipped", "error": "no_llm_configured"}
                        for row in created[:cap]
                    ],
                )
        except Exception:
            return (
                created,
                0,
                len(created[:cap]),
                ["no_llm_configured — set GEMINI_API_KEY or ANTHROPIC/OPENAI keys"],
                [
                    {"id": row.get("id"), "status": "skipped", "error": "no_llm_configured"}
                    for row in created[:cap]
                ],
            )

    out: list[dict] = []
    analyzed = 0
    failed = 0
    errors: list[str] = []
    results: list[dict] = []
    for i, row in enumerate(created):
        if not row or not isinstance(row, dict):
            failed += 1
            errors.append("missing scraped row after insert")
            results.append({"id": None, "status": "failed", "error": "missing_row"})
            continue
        sid = row.get("id")
        if not sid:
            out.append(row)
            continue
        if i >= cap:
            out.append(row)
            results.append({"id": sid, "status": "skipped", "error": "analyze_cap"})
            continue
        try:
            row = _enrich_scraped_row_for_analysis(row)
            analysis = analyze_scraped_content(row, prefer_video=prefer_video)
            if analysis.get("error") and not analysis.get("hook_type"):
                err = str(analysis.get("error") or "analysis_failed")
                errors.append(f"sid {sid}: {err}")
                failed += 1
                results.append({"id": sid, "status": "failed", "error": err})
                out.append(db.get_scraped_content(int(sid)) or row)
                continue
            _persist_analysis_fields(int(sid), row, analysis)
            analyzed += 1
            results.append({
                "id": sid,
                "status": "analyzed",
                "analysis_source": analysis.get("analysis_source"),
                "watched_video": analysis.get("watched_video"),
            })
            out.append(db.get_scraped_content(int(sid)) or row)
        except Exception as exc:
            errors.append(f"sid {sid}: {exc}")
            failed += 1
            results.append({"id": sid, "status": "failed", "error": str(exc)})
            out.append(db.get_scraped_content(int(sid)) or row)
    return out, analyzed, failed, errors, results


def _auto_analyze_competitor_entries(
    entries: list[dict],
    *,
    max_items: int | None = None,
) -> tuple[int, int, list[str], list[dict]]:
    """Run strategist analysis on persisted competitor ads.

    Each entry must include competitor_ad_id plus fields for _run_competitor_ad_analysis.
    """
    if not entries:
        return 0, 0, [], []

    cap = _auto_analyze_cap(len(entries), max_items=max_items)
    if cap == 0:
        return 0, 0, [], []

    try:
        from script_generator import llm_available
        if not llm_available():
            return (
                0,
                len(entries[:cap]),
                ["no_llm_configured — set GEMINI_API_KEY or ANTHROPIC/OPENAI keys"],
                [
                    {"id": e.get("competitor_ad_id"), "status": "skipped", "error": "no_llm_configured"}
                    for e in entries[:cap]
                ],
            )
    except Exception:
        return (
            0,
            len(entries[:cap]),
            ["no_llm_configured — set GEMINI_API_KEY or ANTHROPIC/OPENAI keys"],
            [
                {"id": e.get("competitor_ad_id"), "status": "skipped", "error": "no_llm_configured"}
                for e in entries[:cap]
            ],
        )

    analyzed = 0
    failed = 0
    errors: list[str] = []
    results: list[dict] = []
    for i, entry in enumerate(entries):
        cid = entry.get("competitor_ad_id")
        if not cid:
            failed += 1
            errors.append("missing competitor_ad_id")
            results.append({"id": None, "status": "failed", "error": "missing_id"})
            continue
        if i >= cap:
            results.append({"id": cid, "status": "skipped", "error": "analyze_cap"})
            continue
        try:
            analysis = _run_competitor_ad_analysis(entry)
            if analysis.get("error") and not analysis.get("hook_type"):
                err = str(analysis.get("error") or "analysis_failed")
                errors.append(f"competitor_ad {cid}: {err}")
                failed += 1
                results.append({"id": cid, "status": "failed", "error": err})
                continue
            db.update_competitor_ad(int(cid), analysis=analysis)
            analyzed += 1
            results.append({"id": cid, "status": "analyzed"})
        except Exception as exc:
            errors.append(f"competitor_ad {cid}: {exc}")
            failed += 1
            results.append({"id": cid, "status": "failed", "error": str(exc)})
    return analyzed, failed, errors, results


def _competitor_scrape_apply_auto_analyze(
    entries: list[dict],
    *,
    auto_analyze: bool,
    scrape_limit: int,
) -> dict:
    """Return extra response fields after auto-analyzing persisted competitor ads."""
    if not entries or not auto_analyze:
        return {}

    sync_cap = scrape_limit
    if SCRAPER_SYNC_ANALYZE_MAX > 0:
        sync_cap = min(sync_cap, SCRAPER_SYNC_ANALYZE_MAX)

    analyzed_count, failed_count, analyze_errors, analyze_results = _auto_analyze_competitor_entries(
        entries,
        max_items=sync_cap,
    )
    deferred = max(0, len(entries) - sync_cap) if sync_cap else 0
    extra: dict = {
        "analyzed_count": analyzed_count,
        "analyze_failed_count": failed_count,
        "auto_analyze": True,
        "analyze_errors": analyze_errors,
        "analyze_results": analyze_results,
    }
    if deferred:
        extra["analyze_deferred_count"] = deferred
        extra["message"] = (
            f"Analyzed {analyzed_count} of {len(entries)} competitor ads in this request; "
            f"{deferred} left pending — re-scrape with a higher limit or raise SCRAPER_SYNC_ANALYZE_MAX."
        )
    if analyze_errors and analyzed_count == 0:
        extra["analyze_blocked"] = True
        extra.setdefault("message", analyze_errors[0])
    return extra


def _scrape_apply_auto_analyze(
    created: list[dict],
    *,
    auto_analyze: bool,
    prefer_video: bool,
    scrape_limit: int,
) -> tuple[list[dict], dict, int | None]:
    """Analyze all scraped rows when auto_analyze is enabled. Returns (items, extra_fields, http_status)."""
    created = [r for r in created if r and isinstance(r, dict)]
    if not created or not auto_analyze:
        return created, {}, None

    sync_cap = scrape_limit
    if SCRAPER_SYNC_ANALYZE_MAX > 0:
        sync_cap = min(sync_cap, SCRAPER_SYNC_ANALYZE_MAX)
    deferred = max(0, len(created) - sync_cap) if sync_cap else 0

    created, analyzed_count, failed_count, analyze_errors, analyze_results = _auto_analyze_scraped_items(
        created,
        prefer_video=prefer_video,
        max_items=sync_cap,
        require_gemini=True,
    )
    extra = {
        "analyzed_count": analyzed_count,
        "analyze_failed_count": failed_count,
        "auto_analyze": True,
        "analyze_errors": analyze_errors,
        "analyze_results": analyze_results,
    }
    if deferred:
        extra["analyze_deferred_count"] = deferred
        if not extra.get("message"):
            extra["message"] = (
                f"Analyzed {analyzed_count} of {len(created)} in this request; "
                f"{deferred} left as new — use Analyze per row or raise SCRAPER_SYNC_ANALYZE_MAX."
            )
    if analyze_errors and analyzed_count == 0:
        first = analyze_errors[0]
        extra["analyze_blocked"] = True
        extra["message"] = first
        if any(r.get("error") == "gemini_not_configured" for r in analyze_results):
            extra["error"] = "gemini_not_configured"
    return [_scraper_json_safe(r) for r in created], extra, None


def _scrape_check_auto_analyze_config(auto_analyze: bool) -> tuple[dict, int] | None:
    """Fail fast when auto_analyze requires Gemini but it is not configured."""
    if not auto_analyze:
        return None
    from content_analyst import gemini_available
    if gemini_available():
        return None
    return (
        {
            "ok": False,
            "error": "gemini_not_configured",
            "message": (
                "GEMINI_API_KEY is not set — set GEMINI_API_KEY to auto-analyze scraped videos, "
                "or pass auto_analyze=false to scrape only."
            ),
            "auto_analyze": True,
            "analyze_blocked": True,
            "count": 0,
            "items": [],
        },
        400,
    )


def _scrape_viral_content_body(body: dict) -> tuple[dict, int | None]:
    """Shared keyword/feed scrape for API and Operator. Returns (payload, http_status or None)."""
    account = (body.get("account_url") or body.get("handle") or "").strip()
    keywords_in = body.get("keywords")
    if isinstance(keywords_in, str):
        keywords = [k.strip() for k in re.split(r"[,\n;]+", keywords_in) if k.strip()]
    elif isinstance(keywords_in, list):
        keywords = [str(k).strip() for k in keywords_in if str(k).strip()]
    else:
        one = (body.get("keyword") or body.get("brand") or "").strip()
        keywords = [one] if one else []
    platform = (body.get("platform") or "instagram").strip().lower()
    page_id = (body.get("page_id") or body.get("meta_page_id") or "").strip() or None
    media_type = (body.get("media_type") or "").strip().lower()
    country = (body.get("country") or body.get("ad_country") or "").strip() or None
    client_id = body.get("client_id")
    limit = max(1, min(_safe_int(body.get("limit"), 8), 30))
    auto_analyze = body.get("auto_analyze", True)
    if isinstance(auto_analyze, str):
        auto_analyze = auto_analyze.strip().lower() not in ("0", "false", "no", "off")
    prefer_video = body.get("prefer_video", True)

    blocked = _scrape_check_auto_analyze_config(bool(auto_analyze))
    if blocked:
        return blocked

    meta_platforms = {"meta", "meta_ads", "meta_ads_library", "facebook_ads", "facebook"}
    if (keywords or page_id) and platform in meta_platforms and META_AD_LIBRARY_ENABLED:
        if not media_type:
            media_type = "video"
        from meta_ad_library_scraper import scrape_meta_ads_by_keywords
        try:
            scraped = scrape_meta_ads_by_keywords(
                keywords,
                per_keyword_limit=limit,
                page_id=page_id,
                country=country,
                media_type=media_type,
            )
        except Exception as exc:
            logger.exception("meta ad library scrape failed")
            return {
                "ok": False,
                "count": 0,
                "items": [],
                "keywords": keywords,
                "message": f"Meta Ad Library scrape failed: {exc}",
            }, 502
        created = _persist_scraped_items(scraped.items, client_id=client_id)
        if created:
            created, analyze_extra, analyze_status = _scrape_apply_auto_analyze(
                created,
                auto_analyze=bool(auto_analyze),
                prefer_video=bool(prefer_video),
                scrape_limit=limit,
            )
            payload = {
                "ok": True,
                "count": len(created),
                "items": created,
                "auto_analyze": bool(auto_analyze),
                "keywords": keywords,
                "keyword": keywords[0] if keywords else None,
                "page_id": page_id,
                "sources": scraped.sources or ["meta_ad_library"],
                "errors": scraped.errors[:20],
                **analyze_extra,
            }
            return payload, None
        status = 502 if scraped.blocked else 404
        if scraped.blocked:
            try:
                from alert_service import alert_scraper_failure
                alert_scraper_failure(
                    provider="meta_ad_library",
                    message="Meta Ad Library scrape blocked or unavailable",
                    user_id=getattr(g, "user_id", 0),
                    status=status,
                    extra={"keywords": keywords[:5], "page_id": page_id},
                )
            except Exception:
                pass
        return {
            "ok": False,
            "count": 0,
            "items": [],
            "keywords": keywords,
            "keyword": keywords[0] if keywords else None,
            "page_id": page_id,
            "message": (
                "No Meta Ad Library results. Set META_AD_LIBRARY_PROXY or "
                "META_AD_LIBRARY_PROXIES (residential HTTP/S), META_USE_COLLECTOR=true, "
                "META_ACCESS_TOKEN, or META_USE_APIFY=true with APIFY_TOKEN."
            ),
            "errors": scraped.errors[:20],
            "blocked": scraped.blocked,
        }, status

    if keywords and platform == "instagram" and INSTAGRAM_SCRAPER_ENABLED:
        from instagram_scraper import scrape_instagram_reels_by_keywords

        def _ig_list_field(*keys: str) -> list[str]:
            for key in keys:
                raw = body.get(key)
                if raw is None:
                    continue
                if isinstance(raw, str):
                    return [p.strip() for p in re.split(r"[\n,;]+", raw) if p.strip()]
                if isinstance(raw, list):
                    return [str(p).strip() for p in raw if str(p).strip()]
            return []

        ig_handles = _ig_list_field("handles", "official_handles")
        ig_negative = _ig_list_field("negative_keywords", "negative_terms")
        min_rel_raw = body.get("min_relevance_score", body.get("min_score"))
        min_rel = None
        if min_rel_raw is not None and str(min_rel_raw).strip() != "":
            min_rel = max(1, min(_safe_int(min_rel_raw, 2), 20))

        ig_plan = db.resolve_instagram_scrape_plan(
            brand_name=(body.get("brand") or "").strip() or None,
            client_id=int(client_id) if client_id else None,
            keywords=keywords,
            handles=ig_handles or None,
            negative_keywords=ig_negative or None,
            min_relevance_score=min_rel,
        )
        scrape_keywords = ig_plan.get("keywords") or keywords
        relevance_by_keyword = ig_plan.get("relevance_by_keyword") or {}
        try:
            scraped = scrape_instagram_reels_by_keywords(
                scrape_keywords,
                per_keyword_limit=limit,
                relevance_by_keyword=relevance_by_keyword,
            )
        except Exception as exc:
            logger.exception("instagram keyword scrape failed")
            try:
                from alert_service import alert_scraper_failure
                alert_scraper_failure(
                    provider="instagram",
                    message=str(exc),
                    user_id=getattr(g, "user_id", 0),
                    status=502,
                    extra={"keywords": scrape_keywords[:5]},
                )
            except Exception:
                pass
            return {
                "ok": False,
                "count": 0,
                "items": [],
                "keywords": keywords,
                "keyword": keywords[0] if keywords else None,
                "message": f"Instagram scrape failed: {exc}",
            }, 502
        created = _persist_scraped_items(scraped.items, client_id=client_id)
        if created:
            created, analyze_extra, analyze_status = _scrape_apply_auto_analyze(
                created,
                auto_analyze=bool(auto_analyze),
                prefer_video=bool(prefer_video),
                scrape_limit=limit,
            )
            scraped_n = int(getattr(scraped, "scraped_total", 0) or 0)
            matched_n = int(getattr(scraped, "matched_total", 0) or len(scraped.items))
            filtered_n = int(getattr(scraped, "filtered_out", 0) or 0)
            payload = {
                "ok": True,
                "count": len(created),
                "items": created,
                "auto_analyze": bool(auto_analyze),
                "keywords": scrape_keywords,
                "keyword": scrape_keywords[0] if scrape_keywords else None,
                "keywords_requested": keywords,
                "instagram_scrape_profile": ig_plan.get("profile_key"),
                "sources": scraped.sources or ["instagram_keyword_scrape"],
                "seed_urls": scraped.seed_urls[:50],
                "errors": scraped.errors[:20],
                **analyze_extra,
                "relevance": {
                    "scraped": scraped_n,
                    "matched": matched_n,
                    "filtered_out": filtered_n,
                    "saved": len(created),
                    "min_score": (ig_plan.get("relevance_profile") or {}).get("min_score"),
                    "summary": (
                        f"matched {len(created)} of {scraped_n} scraped"
                        + (f" · filtered {filtered_n} irrelevant" if filtered_n else "")
                    )
                    if scraped_n
                    else f"matched {len(created)} reel(s)",
                },
            }
            return payload, None
        scraped_n = int(getattr(scraped, "scraped_total", 0) or 0)
        filtered_n = int(getattr(scraped, "filtered_out", 0) or 0)
        msg = "No Instagram reels matched your keywords."
        if scraped_n:
            msg += f" Checked {scraped_n} reel(s); {filtered_n} failed relevance filter."
        else:
            msg += " Tag pages returned no videos (cookies may be invalid)."
        return {
            "ok": False,
            "count": 0,
            "items": [],
            "keywords": keywords,
            "keyword": keywords[0] if keywords else None,
            "message": msg,
            "errors": scraped.errors[:20],
            "relevance": {
                "scraped": scraped_n,
                "matched": 0,
                "filtered_out": filtered_n,
                "saved": 0,
                "summary": f"matched 0 of {scraped_n} scraped" if scraped_n else "matched 0",
            },
        }, 502

    if keywords and platform == "instagram" and not INSTAGRAM_SCRAPER_ENABLED:
        return {
            "ok": False,
            "count": 0,
            "items": [],
            "keywords": keywords,
            "message": "Instagram scraper is disabled (INSTAGRAM_SCRAPER_ENABLED=false).",
        }, 503

    if platform == "tiktok" and TIKTOK_SCRAPER_ENABLED:
        from tiktok_scraper import scrape_tiktok_by_keywords, scrape_tiktok_fyp
        from tiktok_sounds import tiktok_configured

        if not tiktok_configured():
            return {
                "ok": False,
                "error": "tiktok_not_configured",
                "count": 0,
                "items": [],
                "keywords": keywords,
                "message": (
                    "TikTok scraper requires server cookies and GB proxy. "
                    "Set TIKTOK_COOKIES_FILE (or data/.tiktok_cookies.txt) and "
                    "TIKTOK_PROXY_FILE on Railway."
                ),
            }, 503
        try:
            if keywords:
                scraped = scrape_tiktok_by_keywords(
                    keywords,
                    per_keyword_limit=limit,
                )
            else:
                scraped = scrape_tiktok_fyp(per_keyword_limit=limit)
        except Exception as exc:
            logger.exception("tiktok scrape failed")
            return {
                "ok": False,
                "count": 0,
                "items": [],
                "keywords": keywords,
                "message": f"TikTok scrape failed: {exc}",
            }, 502
        created = _persist_scraped_items(scraped.items, client_id=client_id)
        if created:
            created, analyze_extra, analyze_status = _scrape_apply_auto_analyze(
                created,
                auto_analyze=bool(auto_analyze),
                prefer_video=bool(prefer_video),
                scrape_limit=limit,
            )
            scraped_n = int(getattr(scraped, "scraped_total", 0) or 0)
            matched_n = int(getattr(scraped, "matched_total", 0) or len(scraped.items))
            payload = {
                "ok": True,
                "count": len(created),
                "items": created,
                "auto_analyze": bool(auto_analyze),
                "keywords": keywords or ["trending"],
                "keyword": (keywords[0] if keywords else "trending"),
                "sources": scraped.sources or ["tiktok_scrape"],
                "seed_urls": scraped.seed_urls[:50],
                "errors": scraped.errors[:20],
                **analyze_extra,
                "relevance": {
                    "scraped": scraped_n,
                    "matched": matched_n,
                    "filtered_out": 0,
                    "saved": len(created),
                    "summary": (
                        f"saved {len(created)} of {matched_n} matched"
                        + (f" ({scraped_n} fetched)" if scraped_n else "")
                    ),
                },
            }
            return payload, None
        return {
            "ok": False,
            "count": 0,
            "items": [],
            "keywords": keywords or ["trending"],
            "message": (
                "No TikTok videos returned. Refresh cookies/proxy or try different keywords."
            ),
            "errors": scraped.errors[:20],
        }, 404

    if platform == "tiktok" and not TIKTOK_SCRAPER_ENABLED:
        return {
            "ok": False,
            "count": 0,
            "items": [],
            "keywords": keywords,
            "message": "TikTok scraper is disabled (TIKTOK_SCRAPER_ENABLED=false).",
        }, 503

    if keywords:
        return {
            "ok": False,
            "count": 0,
            "items": [],
            "keywords": keywords,
            "keyword": keywords[0] if keywords else None,
            "message": (
                "Keyword scrape did not return results for this platform. "
                "Use platform=instagram with valid INSTAGRAM_COOKIES, or meta for Ad Library. "
                "Generic viral feed is not used when keywords are set."
            ),
        }, 404

    if VIRAL_FEED_ENABLED:
        import urllib.request
        try:
            req = urllib.request.Request(
                VIRAL_FEED_URL,
                headers={"Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                feed = _json.loads(resp.read().decode())
        except Exception as e:
            return {"error": f"Feed fetch failed: {e}"}, 502
        rows = _feed_items_to_scraped(feed)
        created = _persist_scraped_items(
            [r for r in rows if r.get("source_url") or r.get("hook")],
            client_id=client_id,
        )
        created, analyze_extra, _analyze_status = _scrape_apply_auto_analyze(
            created,
            auto_analyze=bool(auto_analyze),
            prefer_video=bool(prefer_video),
            scrape_limit=limit,
        )
        payload = {
            "ok": True,
            "source": "viral_feed",
            "feed_url": VIRAL_FEED_URL,
            "count": len(created),
            "items": created,
            "message": analyze_extra.get("message")
            or "Imported trending feed (no keywords — not keyword-targeted).",
            **analyze_extra,
        }
        return payload, None

    if not keywords and not account:
        return {"error": "keywords or account_url required"}, 400

    return {
        "ok": True,
        "queued": True,
        "message": (
            "Account scrape queued (stub). Set VIRAL_FEED_ENABLED=true to pull "
            "from the viral content finder feed."
        ),
        "account": account or None,
    }, None


def _safe_metric_int(val, default: int = 0) -> int:
    """Parse view/like counts from API payloads (ints, floats, or 1.5M-style strings)."""
    if val is None or val == "":
        return default
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        return int(val)
    s = str(val).strip().replace(",", "")
    if not s:
        return default
    try:
        return int(float(s))
    except (TypeError, ValueError):
        pass
    m = re.match(r"^([\d.]+)\s*([kKmMbB])?$", s)
    if m:
        num = float(m.group(1))
        mult = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}.get(
            (m.group(2) or "").lower(), 1
        )
        return int(num * mult)
    return default


def _hoist_media_urls_from_raw(item: dict) -> tuple[str | None, str | None]:
    """Pull video/media URLs from nested raw payloads (Instagram scraper stores video in raw)."""
    raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
    video_url = (
        item.get("video_url") or item.get("videoUrl") or item.get("videoURL")
        or item.get("media_video_url") or item.get("mediaVideoUrl")
        or raw.get("video_url") or raw.get("videoUrl")
    )
    media_url = (
        item.get("media_url") or item.get("mediaUrl") or item.get("mediaURL")
        or item.get("video") or item.get("video_src")
        or raw.get("media_url") or raw.get("mediaUrl")
        or video_url
    )
    if isinstance(video_url, str):
        video_url = video_url.strip() or None
    else:
        video_url = None
    if isinstance(media_url, str):
        media_url = media_url.strip() or None
    else:
        media_url = None
    return video_url, media_url


def _enrich_scraped_row_for_analysis(row: dict) -> dict:
    """Ensure media URLs are on the row (and DB) before Gemini/video download."""
    if not row or not isinstance(row, dict):
        return row
    video_url, media_url = _hoist_media_urls_from_raw(row)
    sid = row.get("id")
    updates: dict = {}
    if video_url and not row.get("video_url"):
        row["video_url"] = video_url
        updates["video_url"] = video_url
    if media_url and not row.get("media_url"):
        row["media_url"] = media_url
        updates["media_url"] = media_url
    if updates and sid:
        try:
            db.update_scraped_content(int(sid), **updates)
        except Exception:
            logger.debug("enrich scraped media failed sid=%s", sid, exc_info=True)
    if not (row.get("video_url") or row.get("media_url")):
        try:
            from content_analyst import _resolve_video_url

            resolved = _resolve_video_url(row)
            if resolved:
                row["media_url"] = resolved
                if sid:
                    db.update_scraped_content(int(sid), media_url=resolved)
        except Exception:
            pass
    return row


def _persist_analysis_fields(sid: int, row: dict, analysis: dict) -> None:
    """Write analyst output to scraped_content (why_it_works, transcript, analysis JSON)."""
    why = analysis.get("why_it_works") or row.get("why_it_works") or ""
    transcript = (
        (analysis.get("transcript") or "").strip()
        or (analysis.get("spoken_script") or "").strip()
        or (row.get("transcript") or "").strip()
    )
    db.update_scraped_content(
        int(sid),
        status="analyzed",
        why_it_works=why if isinstance(why, str) else _json.dumps(why),
        analysis=analysis,
        transcript=transcript or None,
    )


def _normalize_scraped_payload(item: dict) -> dict:
    """Map viral-finder / webhook / feed shapes to scraped_content fields."""
    if not isinstance(item, dict):
        return {}
    url = (
        item.get("source_url") or item.get("url")
        or item.get("sourceUrl") or ""
    ).strip()
    hashtags = item.get("hashtags")
    if isinstance(hashtags, list):
        hashtags = " ".join(str(h) for h in hashtags)
    video_url, media_url = _hoist_media_urls_from_raw(item)
    return {
        "client_id": item.get("client_id"),
        "platform": (item.get("platform") or "instagram").lower(),
        "source_url": url or None,
        "video_url": video_url,
        "media_url": media_url,
        "media_mime": (
            item.get("media_mime") or item.get("mediaMime") or item.get("mime")
            or item.get("content_type")  # sometimes a mime-like string in webhook payloads
        ),
        "author_username": (
            item.get("author_username") or item.get("authorUsername")
            or item.get("username") or ""
        ).strip() or None,
        "views": _safe_metric_int(item.get("views"), 0),
        "likes": _safe_metric_int(item.get("likes"), 0),
        "comments": _safe_metric_int(item.get("comments"), 0),
        "shares": _safe_metric_int(item.get("shares"), 0),
        "saves": _safe_metric_int(item.get("saves"), 0),
        "engagement_rate": item.get("engagement_rate") or item.get("engagementRate"),
        "caption": item.get("caption") or item.get("body") or "",
        "hook": item.get("hook") or "",
        "hashtags": hashtags,
        "transcript": item.get("transcript") or "",
        "why_it_works": item.get("why_it_works") or item.get("whyItWorks") or "",
        "content_type": item.get("content_type") or item.get("contentType") or "reel",
        "topic": item.get("topic") or item.get("niche") or "",
        "thumbnail_url": (
            item.get("thumbnail_url") or item.get("thumbnailUrl")
            or (item.get("raw") or {}).get("thumbnail_url")
            or (item.get("raw") or {}).get("image_url")
        ),
        "raw": item,
    }


def _feed_items_to_scraped(feed: dict) -> list[dict]:
    """Flatten global viral feed response into ingest rows."""
    rows: list[dict] = []
    for entry in feed.get("clients") or []:
        client = entry.get("client") or {}
        client_id = client.get("id")
        for item in entry.get("items") or []:
            row = _normalize_scraped_payload(item)
            if client_id and not row.get("client_id"):
                try:
                    row["client_id"] = int(client_id)
                except (TypeError, ValueError):
                    pass
            rows.append(row)
    return rows


@app.get("/api/content-scraper")
def api_list_scraped_content():
    client_id = request.args.get("client_id", type=int)
    platform = (request.args.get("platform") or "").strip() or None
    min_views = request.args.get("min_views", type=int)
    status = (request.args.get("status") or "").strip() or None
    return jsonify(db.list_scraped_content(
        client_id=client_id,
        platform=platform,
        min_views=min_views,
        status=status,
    ))


@app.post("/api/content-scraper")
def api_create_scraped_content():
    body = request.get_json(force=True, silent=True) or {}
    row = _normalize_scraped_payload(body)
    if not row.get("source_url") and not row.get("hook") and not row.get("caption"):
        return {"error": "source_url or hook/caption required"}, 400
    sid = db.create_scraped_content(**row)
    return jsonify(db.get_scraped_content(sid)), 201


@app.post("/api/content-scraper/ingest")
def api_ingest_scraped_content():
    """Webhook-style bulk or single ingest (viral content finder shape)."""
    body = request.get_json(force=True, silent=True) or {}
    items = body if isinstance(body, list) else body.get("items") or [body]
    created = []
    for item in items:
        if not isinstance(item, dict):
            continue
        row = _normalize_scraped_payload(item)
        if not row.get("source_url") and not row.get("hook") and not row.get("caption"):
            continue
        sid = db.create_scraped_content(**row)
        created.append(db.get_scraped_content(sid))
    return jsonify({"ok": True, "count": len(created), "items": created}), 201


@app.post("/api/content-scraper/scrape")
def api_scrape_viral_feed():
    """Scrape organic content by keyword (Instagram) or pull feed fallback."""
    body = request.get_json(force=True, silent=True) or {}
    try:
        result, status = _scrape_viral_content_body(body)
    except ValueError as exc:
        logger.warning("content-scraper scrape bad request: %s", exc)
        return jsonify({
            "ok": False,
            "error": "invalid_request",
            "message": str(exc),
        }), 400
    except Exception as exc:
        logger.exception("content-scraper scrape failed")
        try:
            from alert_service import alert_scraper_failure
            platform = (body.get("platform") or "instagram").strip().lower()
            alert_scraper_failure(
                provider=platform,
                message=str(exc),
                user_id=getattr(g, "user_id", 0),
                status=503,
            )
        except Exception:
            pass
        return jsonify({
            "ok": False,
            "error": "scrape_failed",
            "message": str(exc),
        }), 503
    if status:
        return jsonify(result), status
    return jsonify(result)


@app.post("/api/content-scraper/<int:sid>/analyze")
def api_analyze_scraped_content(sid):
    """AI analyze hook, structure, and why viral content works (Gemini video when available)."""
    row = db.get_scraped_content(sid)
    if not row:
        return {"error": "not found"}, 404

    body = request.get_json(force=True, silent=True) or {}
    prefer_video = body.get("prefer_video", True)

    from content_analyst import analyze_scraped_content, gemini_available
    row = _enrich_scraped_row_for_analysis(row)
    try:
        analysis = analyze_scraped_content(row, prefer_video=bool(prefer_video))
    except Exception as e:
        logger.exception("content-scraper analyze failed sid=%s", sid)
        return jsonify({
            "error": "Analysis failed",
            "detail": str(e),
            "gemini_configured": gemini_available(),
        }), 503

    if analysis.get("error") and not analysis.get("hook_type"):
        try:
            from script_generator import _llm
            prompt = f"""Analyze viral post caption for hook type and why it works.
Caption: {(row.get('caption') or '')[:1500]}
Return JSON: hook_type, why_it_works (2 sentences), suggested_hooks (array of 3)."""
            result = _llm(prompt, system="JSON only.")
            analysis = _json.loads(result) if isinstance(result, str) else analysis
        except Exception as fallback_err:
            logger.warning(
                "content-scraper analyze fallback failed sid=%s: %s",
                sid,
                fallback_err,
            )
            return jsonify({
                "error": analysis.get("error", "Analysis failed"),
                "detail": analysis.get("analysis_errors") or str(fallback_err),
                "gemini_configured": gemini_available(),
            }), 503

    if analysis.get("error") and not analysis.get("hook_type"):
        return jsonify({
            "error": analysis.get("error", "Analysis failed"),
            "detail": analysis.get("analysis_errors"),
            "gemini_configured": gemini_available(),
        }), 503

    _persist_analysis_fields(sid, row, analysis)
    return jsonify(db.get_scraped_content(sid))


@app.post("/api/content-analyst/analyze")
@require_auth
def api_content_analyst_analyze():
    """Analyze a URL (reel/ad/mp4) using content_analyst, preferring video when available."""
    body = request.get_json(force=True, silent=True) or {}
    url = (body.get("url") or body.get("source_url") or "").strip()
    if not url:
        return {"error": "url required"}, 400

    platform = (body.get("platform") or "").strip().lower() or None
    prefer_video = body.get("prefer_video", True)
    save_to_db_raw = body.get("save_to_db", body.get("save"))
    if save_to_db_raw is None:
        save_to_db = True
    elif isinstance(save_to_db_raw, str):
        save_to_db = save_to_db_raw.strip().lower() not in ("0", "false", "no", "off")
    else:
        save_to_db = bool(save_to_db_raw)

    # Minimal "row" shape expected by content_analyst.
    row = {
        "platform": platform or ("meta" if "facebook.com/ads/library" in url else "instagram"),
        "source_url": url,
        "raw": {"source_url": url},
    }
    if url.startswith("http") and any(token in url.lower() for token in (".mp4", ".mov", "video")):
        row["media_url"] = url
        row["video_url"] = url

    from content_analyst import analyze_scraped_content, gemini_available
    row = _enrich_scraped_row_for_analysis(row)
    try:
        analysis = analyze_scraped_content(row, prefer_video=bool(prefer_video))
    except Exception as e:
        logger.exception("content-analyst analyze failed url=%s", url)
        return jsonify({
            "error": "Analysis failed",
            "detail": str(e),
            "gemini_configured": gemini_available(),
        }), 503

    saved_id = None
    if save_to_db:
        try:
            why = analysis.get("why_it_works") if isinstance(analysis, dict) else None
            transcript = None
            if isinstance(analysis, dict):
                transcript = (
                    (analysis.get("transcript") or "").strip()
                    or (analysis.get("spoken_script") or "").strip()
                    or None
                )
            saved_id = db.create_scraped_content(
                platform=row.get("platform"),
                source_url=url,
                media_url=row.get("media_url"),
                video_url=row.get("video_url"),
                status="analyzed" if isinstance(analysis, dict) and not analysis.get("error") else "new",
                why_it_works=why if isinstance(why, str) else None,
                transcript=transcript,
                analysis=analysis if isinstance(analysis, dict) else {},
                raw=row.get("raw") or {},
                upsert=True,
            )
        except Exception:
            logger.exception("content-analyst save_to_db failed url=%s", url)

    return jsonify({"ok": True, "analysis": analysis, "saved_id": saved_id})

@app.delete("/api/content-scraper/<int:sid>")
def api_delete_scraped_content(sid):
    db.delete_scraped_content(sid)
    return {"ok": True}


@app.patch("/api/content-scraper/<int:sid>")
def api_patch_scraped_content(sid):
    body = request.get_json(force=True, silent=True) or {}
    status = (body.get("status") or "").strip()
    if status:
        db.update_scraped_content_status(sid, status)
    return jsonify(db.get_scraped_content(sid))


@app.post("/api/content-scraper/<int:sid>/remix")
@require_auth
def api_scraped_content_remix(sid):
    """Remix scraped viral post into Infinite UGC studio concepts."""
    row = db.get_scraped_content(sid)
    if not row:
        return {"error": "not found"}, 404
    result = _operator_action_scraped_remix({"scraped_content_id": sid})
    return jsonify(result)


# ---------- white label ----------

@app.get("/api/public/whitelabel")
def api_public_whitelabel():
    """Public branding config for custom domains and preview slugs (no auth)."""
    domain = (request.args.get("domain") or request.headers.get("X-Forwarded-Host") or "").strip()
    if not domain:
        domain = (request.host or "").split(":")[0]
    slug = (request.args.get("slug") or request.args.get("wl_preview") or "").strip()
    default_hosts = {"localhost", "127.0.0.1"}
    cfg = None
    if domain.lower() not in default_hosts:
        cfg = db.get_white_label_by_domain(domain)
    if not cfg and slug:
        cfg = db.get_white_label_by_slug(slug)
    if not cfg:
        return jsonify({"error": "not found"}), 404
    public_fields = (
        "client_id", "brand_name", "logo_url", "primary_color", "accent_color",
        "font_family", "custom_domain", "slug", "workspace_name", "features",
    )
    return jsonify({k: cfg[k] for k in public_fields if k in cfg})


@app.get("/api/clients/<int:cid>/white-label")
def api_get_white_label(cid):
    wl = db.get_white_label(cid)
    if not wl:
        return {"error": "not configured"}, 404
    return jsonify(wl)


@app.put("/api/clients/<int:cid>/white-label")
def api_upsert_white_label(cid):
    body = request.get_json(force=True, silent=True) or {}
    wid = db.upsert_white_label(cid, **body)
    return jsonify(db.get_white_label(cid))


# ---------- dubbing ----------

SUPPORTED_LANGUAGES = {
    "en": "English", "es": "Spanish", "fr": "French", "de": "German",
    "pt": "Portuguese", "it": "Italian", "nl": "Dutch", "pl": "Polish",
    "ja": "Japanese", "ko": "Korean", "zh": "Chinese", "ar": "Arabic",
    "hi": "Hindi", "tr": "Turkish", "ru": "Russian", "sv": "Swedish",
}


@app.get("/api/dubbing/languages")
def api_dubbing_languages():
    return jsonify(SUPPORTED_LANGUAGES)


@app.get("/api/dubbing/jobs")
def api_list_dubbing_jobs():
    creative_id = request.args.get("creative_id", type=int)
    return jsonify(db.list_dubbing_jobs(creative_id))


@app.post("/api/dubbing/jobs")
def api_create_dubbing_job():
    body = request.get_json(force=True, silent=True) or {}
    if not body.get("target_lang"):
        return {"error": "target_lang required"}, 400
    did = db.create_dubbing_job(**body)
    return jsonify(db.get_dubbing_job(did)), 201


@app.post("/api/dubbing/jobs/<int:did>/translate")
def api_translate_dubbing(did):
    """AI translates the transcript for dubbing."""
    job = db.get_dubbing_job(did)
    if not job:
        return {"error": "not found"}, 404
    transcript = job.get("transcript", "")
    if not transcript:
        return {"error": "transcript required — set it first"}, 400

    from script_generator import _llm
    target = SUPPORTED_LANGUAGES.get(job["target_lang"], job["target_lang"])
    prompt = f"""Translate this ad script to {target}.

Original ({job['source_lang']}):
{transcript}

Requirements:
- Keep the same emotional tone and energy
- Adapt cultural references for the target market
- Maintain the hook impact
- Keep similar sentence length for lip-sync timing
- Return ONLY the translated text, no explanations
"""
    translated = _llm(prompt, system=f"Expert translator to {target}. "
                       "Return ONLY the translated text.")
    db.update_dubbing_job(did, translated_text=translated, status="translated")
    return jsonify(db.get_dubbing_job(did))


@app.put("/api/dubbing/jobs/<int:did>")
def api_update_dubbing_job(did):
    body = request.get_json(force=True, silent=True) or {}
    db.update_dubbing_job(did, **body)
    return jsonify(db.get_dubbing_job(did))


@app.delete("/api/dubbing/jobs/<int:did>")
def api_delete_dubbing_job(did):
    db.delete_dubbing_job(did)
    return {"ok": True}


# ---------- analytics ----------

@app.post("/api/analytics/events")
def api_log_analytics():
    body = request.get_json(force=True, silent=True) or {}
    events = body.get("events")
    ua = request.headers.get("User-Agent", "")
    ip = request.remote_addr or ""
    if events and isinstance(events, list):
        for e in events:
            e.setdefault("user_agent", ua)
            e.setdefault("ip", ip)
        count = db.log_analytics_batch(events)
        return jsonify({"ok": True, "count": count}), 201
    session_id = body.get("session_id", "")
    event_type = body.get("event_type", "action")
    event_name = body.get("event_name", "")
    if not session_id or not event_name:
        return {"error": "session_id and event_name required"}, 400
    eid = db.log_analytics_event(
        session_id=session_id, event_type=event_type,
        event_name=event_name, page=body.get("page", ""),
        feature=body.get("feature", ""),
        metadata=body.get("metadata"),
        duration_ms=body.get("duration_ms", 0),
        user_agent=ua, ip=ip)
    return jsonify({"ok": True, "id": eid}), 201


@app.get("/api/analytics/overview")
def api_analytics_overview():
    days = request.args.get("days", 30, type=int)
    return jsonify(db.analytics_overview(days))


@app.get("/api/analytics/by-day")
def api_analytics_by_day():
    days = request.args.get("days", 30, type=int)
    return jsonify(db.analytics_by_day(days))


@app.get("/api/analytics/top-pages")
def api_analytics_top_pages():
    days = request.args.get("days", 30, type=int)
    return jsonify(db.analytics_top_pages(days))


@app.get("/api/analytics/top-features")
def api_analytics_top_features():
    days = request.args.get("days", 30, type=int)
    return jsonify(db.analytics_top_features(days))


@app.get("/api/analytics/top-actions")
def api_analytics_top_actions():
    days = request.args.get("days", 30, type=int)
    return jsonify(db.analytics_top_actions(days))


@app.get("/api/analytics/sessions")
def api_analytics_sessions():
    days = request.args.get("days", 7, type=int)
    limit = request.args.get("limit", 50, type=int)
    return jsonify(db.analytics_sessions(days, limit))


@app.get("/api/analytics/sessions/<session_id>")
def api_analytics_session_timeline(session_id):
    return jsonify(db.analytics_session_timeline(session_id))


@app.get("/api/analytics/heatmap")
def api_analytics_heatmap():
    days = request.args.get("days", 30, type=int)
    return jsonify(db.analytics_hourly_heatmap(days))


@app.get("/api/analytics/recent")
def api_analytics_recent():
    limit = request.args.get("limit", 100, type=int)
    return jsonify(db.analytics_recent_events(min(limit, 500)))


# Auto-track API calls via after_request
_ANALYTICS_SKIP = {"/api/analytics/"}


def _generation_analytics_metadata(
    body: dict | None = None,
    *,
    plan: dict | None = None,
    ep_config: dict | None = None,
) -> dict:
    """Extract model/style/format fields for generation analytics."""
    body = body or {}
    plan = plan or (body.get("plan") if isinstance(body.get("plan"), dict) else {}) or {}
    cfg = ep_config or {}
    meta: dict = {}
    for key in ("video_model", "image_model", "voice_model", "avatar_style", "seedance_style_id"):
        val = body.get(key) or plan.get(key) or cfg.get(key)
        if val:
            meta[key] = val
    fmt = body.get("seedance_style_id") or plan.get("seedance_style_id") or cfg.get("seedance_style_id")
    if fmt:
        meta["format_id"] = fmt
    return meta


def _log_generation_analytics(
    event_name: str,
    *,
    feature: str = "ugc_studio",
    body: dict | None = None,
    extra: dict | None = None,
    plan: dict | None = None,
    ep_config: dict | None = None,
):
    """Fire-and-forget server-side product analytics for generation flows."""
    try:
        meta = _generation_analytics_metadata(body, plan=plan, ep_config=ep_config)
        if extra:
            meta.update({k: v for k, v in extra.items() if v is not None})
        sid = request.headers.get("X-Session-Id", "server")
        db.log_analytics_event(
            session_id=sid,
            event_type="action",
            event_name=event_name,
            page=request.path,
            feature=feature,
            metadata=meta,
            user_agent=request.headers.get("User-Agent", ""),
            ip=request.remote_addr or "",
        )
    except Exception:
        pass


@app.after_request
def _track_api_call(response):
    path = request.path
    if not path.startswith("/api/") or any(path.startswith(s) for s in _ANALYTICS_SKIP):
        return response
    if request.method in ("GET",) and response.status_code < 400:
        return response
    try:
        sid = request.headers.get("X-Session-Id", "server")
        db.log_analytics_event(
            session_id=sid, event_type="api_call",
            event_name=f"{request.method} {path}",
            page="", feature=path.split("/")[2] if len(path.split("/")) > 2 else "",
            metadata={"status": response.status_code, "method": request.method},
            user_agent=request.headers.get("User-Agent", ""),
            ip=request.remote_addr or "")
    except Exception:
        pass
    return response


# ---------- series ----------

@app.get("/api/series")
def api_list_series():
    return jsonify(db.list_series())


@app.post("/api/series")
def api_create_series():
    body = request.get_json(force=True, silent=True) or {}
    name = body.get("name", "").strip()
    if not name:
        return {"error": "name required"}, 400
    slots = body.get("slots") or {}
    slot_ids = {int(k): int(v) for k, v in slots.items() if v}
    import sqlite3
    try:
        sid = db.create_series(name, body.get("description", ""), slot_ids)
    except sqlite3.IntegrityError:
        return {"error": f"series '{name}' already exists"}, 409
    return jsonify({"id": sid})


@app.get("/api/series/<int:sid>/episodes")
def api_series_episodes(sid):
    return jsonify(db.series_episodes(sid))


@app.post("/api/series/<int:sid>/auto_episode")
def api_series_auto_episode(sid):
    """Auto-write the next episode for this series + create draft."""
    s = db.get_series(sid)
    if not s:
        return {"error": "series not found"}, 404
    cast: dict = {}
    for slot in (1, 2, 3, 4):
        cid = s.get(f"slot{slot}_char_id")
        if cid:
            ch = db.get_character(int(cid))
            if ch:
                cast[slot] = ch
    if len(cast) < 4:
        return {"error": "series needs all 4 character slots filled"}, 400
    history = db.series_episodes(sid)
    next_num = len(history) + 1
    body = request.get_json(silent=True) or {}
    target_seconds = int(body.get("target_seconds", 20))
    if target_seconds not in (20, 30, 45):
        target_seconds = 20
    cfg = auto_writer.write_next_episode(cast, history, next_num,
                                         target_seconds=target_seconds)
    title = cfg.pop("title", f"{s['name']} — Ep{next_num}")
    eid = db.create_episode(title, cfg)
    # Set series_id
    with db.conn() as c:
        c.execute("UPDATE episodes SET series_id=? WHERE id=?", (sid, eid))
    return jsonify({"episode_id": eid, "title": title})


@app.post("/api/generate_script")
@limiter.limit("10/minute")
def api_generate_script():
    """LLM script generation: 1-line concept → full Flashloop episode config.

    Body: {"concept": "Shrek catches Fiona texting Donkey", "characters": ["Hood Shrek", "Hood Donkey"]}
    Returns: {"episode_id": 44, "title": "...", "config": {...}}
    """
    body = request.get_json(force=True, silent=True) or {}
    concept = (body.get("concept") or "").strip()
    if not concept:
        return {"error": "concept required"}, 400
    characters = body.get("characters") or None
    humanize = _resolve_humanize_flag(body, {"humanize": request.args.get("humanize")})
    ugc_ctx = {"client_id": body.get("client_id")}
    autonomy_mode = _get_autonomy_mode(ugc_ctx)
    auto_generate = _resolve_workflow_auto_generate(body, autonomy_mode)
    force_generate = bool(body.get("force_generate"))
    ai_model = body.get("ai_model", "kling_v3")
    output_format = body.get("output_format", "tiktok")
    music_selection = body.get("music_selection")

    from script_generator import generate_script, generate_and_save
    try:
        if auto_generate:
            ok, msg, code, extra = _preflight_generation()
            if not ok:
                return jsonify({"error": msg, **extra}), code
            eid = generate_and_save(concept, characters, music_selection=music_selection, humanize=humanize)
            ep = db.get_episode(eid)
            allowed, msg, code = _gate_auto_generate(
                ep, autonomy_mode, force_generate=force_generate,
            )
            if not allowed:
                return jsonify({"error": msg, "episode_id": eid}), code
            ep = db.get_episode(eid)
            config = _json.loads(ep["config_json"])
            # Inject model + format + music into config
            config["ai_model"] = ai_model
            config["output_format"] = output_format
            if isinstance(music_selection, dict) and music_selection:
                config["music_selection"] = music_selection
            db.update_episode_config(eid, config)
            # Auto-trigger generation via internal POST
            import requests as _req
            _hdrs = _internal_headers(g.user_id)
            threading.Thread(
                target=lambda: _req.post(
                    _internal_api_url(f"/api/episodes/{eid}/generate"),
                    headers=_hdrs),
                daemon=True,
            ).start()
            return jsonify({"episode_id": eid, "title": ep["title"],
                            "config": config, "generating": True})
        else:
            config = generate_script(concept, characters, humanize=humanize)
            config["ai_model"] = ai_model
            config["output_format"] = output_format
            if isinstance(music_selection, dict) and music_selection:
                config["music_selection"] = music_selection
            eid = db.create_episode(config.get("title", concept),
                                    config)
            return jsonify({"episode_id": eid, "title": config.get("title", concept),
                            "config": config, "generating": False})
    except Exception as e:
        return {"error": str(e)}, 500


# ---------- Prompt knowledge base (mastertool-derived) ----------

@app.get("/api/prompts/kb")
def api_prompts_kb_list():
    """List training docs available in prompts/."""
    import prompt_kb
    return jsonify(prompt_kb.list_docs())


@app.get("/api/prompts/kb/<filename>")
def api_prompts_kb_doc(filename):
    """Load a single training doc by filename."""
    import prompt_kb
    text = prompt_kb.load_doc(filename)
    if not text:
        return {"error": "not found"}, 404
    return jsonify({"filename": filename, "content": text})


@app.get("/api/prompts/format_banks/<format_id>")
def api_prompts_format_banks(format_id):
    """Hook/setting/CTA banks for a slot-fillable format.

    format_id: phone_reveal | storytime_drama | absurd_loop | meme_reaction
    """
    import prompt_kb
    return jsonify(prompt_kb.format_banks(format_id))


@app.get("/api/prompts/library/<format_id>")
def api_prompts_library(format_id):
    """Up to N sample prompts from prompts_500_{format}.txt.

    format_id: phone_reveal | storytime_drama | absurd_loop | meme_reaction
                | would_you_rather
    """
    import prompt_kb
    limit = int(request.args.get("limit", 30))
    return jsonify(prompt_kb.prompt_library_samples(format_id, limit=limit))


# ---------- Hook A/B variants ----------

@app.post("/api/scripts/hook_variants")
def api_hook_variants():
    """Generate 3-5 hook variants for an existing concept/script.

    Body: {"concept": "...", "n": 5, "studio": "drama"}
    Returns: {"variants": [{"hook": str, "score_estimate": int}, ...]}
    """
    body = request.get_json(force=True, silent=True) or {}
    concept = (body.get("concept") or "").strip()
    if not concept:
        return {"error": "concept required"}, 400
    n = max(1, min(int(body.get("n", 5)), 8))
    studio = body.get("studio") or "drama"

    try:
        from script_generator import call_llm, llm_available
        import prompt_kb
        from virality_scoring.hooks import score_hooks_with_llm

        if not llm_available():
            return {"error": "LLM not available"}, 503

        ctx = prompt_kb.system_context_for(studio, max_chars=4000)
        feedback = prompt_kb.feedback_learnings_block(max_chars=600)
        prompt = (
            f"{ctx}\n\n{feedback}\n\n"
            f"You are a viral hook writer. Generate {n} distinct opening hooks "
            f"for this concept (each one 8-15 words, no preamble):\n\n"
            f"CONCEPT: {concept}\n\n"
            f"Return ONLY a JSON array of strings. Example: [\"hook 1\", \"hook 2\"]"
        )
        raw = call_llm(
            [{"role": "user", "content": prompt}],
            json_mode=False,
            temperature=0.95,
            max_tokens=600,
        )
        m = re.search(r'\[.*\]', raw, re.DOTALL)
        hooks = _json.loads(m.group(0)) if m else []
        hooks = [str(h).strip().strip('"').strip("'") for h in hooks[:n] if str(h).strip()]

        client_id = body.get("client_id")
        if client_id is not None:
            try:
                client_id = int(client_id)
            except (TypeError, ValueError):
                client_id = None

        variants = score_hooks_with_llm(
            hooks,
            concept=concept,
            studio=studio,
            threshold=_virality_threshold(),
            client_id=client_id,
        )
        return jsonify({"variants": variants})
    except Exception as e:
        return {"error": str(e)}, 500


def _score_hook(h: str) -> int:
    """Quick heuristic 0-100 hook score (length, curiosity words, specificity)."""
    from virality_scoring.hooks import score_hook_heuristic
    return score_hook_heuristic(h)


# ---------- Virality pre-score ----------

def _compute_virality_score(ep: dict) -> dict:
    """LLM virality score; uses Gemini video when render exists."""
    from virality_scoring import score_episode
    from virality_scoring.video import score_episode_video, video_scoring_available

    client_id = _episode_client_id(ep)
    eid = int(ep["id"])
    cfg = _episode_config(ep)

    if _virality_qa_in_progress(eid, ep):
        existing = cfg.get("virality_score")
        if isinstance(existing, dict) and existing:
            return existing

    video_source = None
    if ep.get("status") == "done":
        video_source = _resolve_episode_video_source(eid, ep)

    if video_source and video_scoring_available():
        existing = cfg.get("virality_score") or {}
        if not isinstance(existing, dict):
            existing = {}
        script_prescore = existing if existing and not existing.get("watched_video") else None
        try:
            return score_episode_video(
                ep,
                video_source,
                threshold=_virality_threshold(),
                client_id=client_id,
                persist=True,
                script_prescore=script_prescore,
            )
        except Exception as exc:
            logger.warning(
                "virality.video.failed episode_id=%s error=%s",
                eid, str(exc)[:300],
            )

    return score_episode(
        ep,
        threshold=_virality_threshold(),
        client_id=client_id,
        persist=True,
    )


@app.post("/api/episodes/<int:eid>/virality_score")
def api_virality_score(eid):
    """LLM quality score on the episode's script or rendered video.

    Returns: hook_strength, retention_score, visual_quality, trend_match, brand_voice,
              composite, verdict, suggestion, dimensions[], flaws[], strengths[]
    """
    ep = _get_episode_for_request(eid)
    if not ep:
        return {"error": "not found"}, 404
    try:
        return jsonify(_compute_virality_score(ep))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        logger.warning(
            "virality.score.failed episode_id=%s error=%s",
            eid, str(e)[:300],
        )
        return jsonify({"error": str(e)}), 500


@app.post("/api/episodes/<int:eid>/virality_score/ensure")
def api_virality_score_ensure(eid):
    """Return existing virality score or compute one (used by Episode detail auto-score)."""
    ep = _get_episode_for_request(eid)
    if not ep:
        return jsonify({"error": "not found"}), 404

    try:
        if _virality_qa_in_progress(eid, ep):
            payload = _virality_score_api_payload(ep)
            payload["status"] = "running"
            return jsonify(payload)

        score = _episode_config(ep).get("virality_score")
        if isinstance(score, dict) and score:
            if _virality_score_is_stale_placeholder(ep, score):
                return jsonify(_compute_virality_score(ep))
            return jsonify(score)
        return jsonify(_compute_virality_score(ep))
    except ValueError as exc:
        msg = str(exc)
        if "no script or concept" in msg.lower():
            return jsonify({"status": "pending", "error": msg}), 200
        return jsonify({"status": "failed", "error": msg}), 400
    except Exception as exc:
        logger.warning(
            "virality.ensure.failed episode_id=%s error=%s",
            eid, str(exc)[:300],
        )
        return jsonify({"status": "failed", "error": str(exc)[:300]}), 500


@app.get("/api/episodes/<int:eid>/virality_score")
def api_virality_score_get(eid):
    """Read virality + Higgsfield scores and QA status (no recompute)."""
    ep = _get_episode_for_request(eid)
    if not ep:
        return {"error": "not found"}, 404
    payload = _virality_score_api_payload(ep)
    if not payload.get("virality_score") and not payload.get("higgsfield_score"):
        return jsonify(None)
    return jsonify(payload)


@app.post("/api/episodes/<int:eid>/feedback")
def api_episode_feedback_submit(eid):
    """Thumbs up/down + optional note on episode output (feeds operator learnings)."""
    ep = _get_episode_for_request(eid)
    if not ep:
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    rating = body.get("rating")
    if rating not in (-1, 1):
        return {"error": "rating must be -1 or 1"}, 400
    comment = (body.get("comment") or "").strip()
    aspect = (body.get("aspect") or "overall").strip()[:64]
    vs = _episode_config(ep).get("virality_score") or {}
    if not isinstance(vs, dict):
        vs = {}
    virality_composite = vs.get("composite")
    client_id = ep.get("client_id") or getattr(g, "brand_client_id", None)
    try:
        fid = db.create_episode_feedback(
            eid,
            int(rating),
            comment=comment,
            aspect=aspect,
            client_id=client_id,
            virality_composite=virality_composite,
        )
        return jsonify({"ok": True, "id": fid})
    except Exception as exc:
        logger.warning(
            "episode.feedback.failed episode_id=%s error=%s",
            eid,
            str(exc)[:300],
        )
        return {"error": str(exc)}, 500


@app.get("/api/episodes/<int:eid>/feedback")
def api_episode_feedback_list(eid):
    ep = _get_episode_for_request(eid)
    if not ep:
        return {"error": "not found"}, 404
    return jsonify(db.list_episode_feedback(eid))


# ---------- Variant Composer batch ----------

@app.post("/api/variants/batch")
def api_variants_batch():
    """Create N draft episodes from a Composer canvas batch.

    Body: {
        "variants": [
            {
                "title": "...",
                "character_id": int|None,
                "character_name": str|None,
                "hook": str|None,
                "body": str|None,
                "cta": str|None,
                "product": str|None,
                "setting": str|None,
                "studio": str,
                "model": str|None,
                "format": str|None,
                "auto_render": bool,
            }, ...
        ]
    }
    Returns: {created, episode_ids, auto_rendering}

    Each variant becomes a draft Episode with the slot data folded into config.
    If any variant has auto_render=True, those are dispatched to the pipeline.
    """
    body = request.get_json(force=True, silent=True) or {}
    items = body.get("variants") or []
    if not isinstance(items, list) or not items:
        return {"error": "variants list required"}, 400
    if len(items) > 200:
        return {"error": "max 200 variants per batch"}, 400

    batch_client_id = body.get("client_id")
    if batch_client_id is not None:
        try:
            batch_client_id = int(batch_client_id)
        except (TypeError, ValueError):
            batch_client_id = None

    episode_ids: list[int] = []
    auto_render_eids: list[int] = []

    for v in items:
        if not isinstance(v, dict):
            continue
        title = (v.get("title") or "Untitled variant").strip()[:120]
        studio = (v.get("studio") or "ugc").strip()

        ai_model = (v.get("model") or "kling_v3").strip()
        output_format = (v.get("format") or "tiktok").strip()

        # Build episode config from variant slots
        cfg: dict = {
            "studio": studio,
            "template_id": studio,
            "ai_model": ai_model,
            "output_format": output_format,
            "from_composer": True,
        }
        # Concept = "hook + body + cta" concatenated, plus optional setting/product context
        concept_parts = []
        if v.get("setting"):
            concept_parts.append(f"Setting: {v['setting']}")
        if v.get("hook"):
            concept_parts.append(f"Hook: {v['hook']}")
        if v.get("body"):
            concept_parts.append(f"Body: {v['body']}")
        if v.get("cta"):
            concept_parts.append(f"CTA: {v['cta']}")
        if v.get("product"):
            concept_parts.append(f"Product: {v['product']}")
        cfg["concept"] = "\n".join(concept_parts) if concept_parts else title

        # Pass-through slot data so pipeline / script generator can use it
        for k in ("hook", "body", "cta", "product", "setting"):
            if v.get(k):
                cfg[f"composer_{k}"] = v[k]

        cid = v.get("character_id")
        if isinstance(cid, int):
            cfg["character_ids"] = [cid]
        if v.get("character_name"):
            cfg["character_names"] = [v["character_name"]]

        # Clone support — inject face refs + voice into config
        clone_id = v.get("clone_id")
        if isinstance(clone_id, int):
            cfg["clone_id"] = clone_id
            cfg["clone_face_refs"] = db.get_clone_face_refs(clone_id)
            voice = db.get_clone_voice_sample(clone_id)
            if voice:
                cfg["clone_voice_sample"] = voice
            clone = db.get_clone(clone_id)
            if clone and clone.get("voice_id"):
                cfg["clone_voice_id"] = clone["voice_id"]

        if batch_client_id is not None:
            cfg["client_id"] = batch_client_id

        eid = db.create_episode(title, cfg)
        episode_ids.append(eid)
        if v.get("auto_render"):
            auto_render_eids.append(eid)

    # Fire auto-render in background (don't block the request)
    if auto_render_eids:
        import requests as _req
        _hdrs = _internal_headers(g.user_id)
        def _fire_all():
            for eid in auto_render_eids:
                try:
                    _req.post(
                        _internal_api_url(f"/api/episodes/{eid}/generate"),
                        headers=_hdrs, timeout=2,
                    )
                except Exception:
                    pass
        threading.Thread(target=_fire_all, daemon=True).start()

    return jsonify({
        "created": len(episode_ids),
        "episode_ids": episode_ids,
        "auto_rendering": bool(auto_render_eids),
    })


@app.get("/api/episodes/<int:eid>/costs")
def api_episode_costs(eid):
    if not db.get_episode(eid):
        return {"error": "not found"}, 404
    return jsonify(db.episode_costs(eid))


@app.get("/api/costs/summary")
def api_costs_summary():
    if _is_superadmin():
        return jsonify(db.all_costs_summary())
    return jsonify(db.user_costs_summary(g.user_id))


@app.post("/api/upload/scene_frame")
def api_upload_scene_frame():
    """Upload a single start/end frame. Returns the saved path so the UI
    can store it in the scene's manual_start_image / manual_end_image field.
    """
    f = request.files.get("file")
    if not f:
        return {"error": "no file"}, 400
    # Sanitize both label and filename to prevent path traversal
    label = "".join(c for c in request.form.get("label", "frame") if c.isalnum() or c in "-_")[:40]
    safe_name = Path(f.filename).name  # strips directory components
    safe = f"{int(_time.time())}_{label}_{safe_name}"
    target = SCENE_FRAMES_DIR / safe
    f.save(str(target))
    return {"path": str(target), "url": f"/api/scene_frames/{target.name}"}


@app.get("/api/scene_frames/<path:fname>")
def api_scene_frame(fname):
    return send_from_directory(SCENE_FRAMES_DIR, fname)


@app.get("/api/episodes/<int:eid>/output")
def api_episode_output(eid):
    ep = _get_episode_for_request(eid)
    if not ep:
        return jsonify({"error": "episode not found"}), 404
    op = (ep.get("output_path") or "").strip()
    try:
        import storage as st
        if st.is_http_url(op):
            return redirect(op, code=302)
    except Exception:
        if op.startswith("http://") or op.startswith("https://"):
            return redirect(op, code=302)
    cfg = ep.get("config") or {}
    storage_url = (cfg.get("storage_output_url") or "").strip()
    if storage_url.startswith("http://") or storage_url.startswith("https://"):
        return redirect(storage_url, code=302)
    video = _resolve_episode_output_file(eid, ep.get("output_path"))
    if not video:
        remote_url = _episode_remote_output_url(ep)
        if not remote_url:
            atlas_pid = _episode_atlas_prediction_id(ep)
            if atlas_pid:
                try:
                    from pipeline import atlas_prediction_output_url
                    remote_url = atlas_prediction_output_url(atlas_pid)
                except Exception as exc:
                    logger.warning(
                        "episode.output.atlas_fetch_failed episode_id=%s error=%s",
                        eid, str(exc)[:300],
                    )
                if remote_url:
                    cfg = ep.get("config") or {}
                    cfg["remote_output_url"] = remote_url
                    db.update_episode_config(eid, cfg)
        if remote_url:
            video = _recover_episode_output_file(eid, remote_url)
            if not video:
                return redirect(remote_url, code=302)
        else:
            supabase_url = _episode_playback_url(ep)
            if supabase_url and supabase_url.startswith("http"):
                cfg = ep.get("config") or {}
                if not cfg.get("storage_output_url"):
                    cfg["storage_output_url"] = supabase_url
                    db.update_episode_config(eid, cfg)
                if not (op.startswith("http")):
                    db.update_episode(eid, output_path=supabase_url)
                return redirect(supabase_url, code=302)
            logger.warning(
                "episode.output.missing episode_id=%s output_path=%s user_id=%s",
                eid, ep.get("output_path"), getattr(g, "user_id", None),
            )
            return jsonify({
                "error": "output file missing",
                "episode_id": eid,
                "output_path": ep.get("output_path"),
                "hint": (
                    "Local render file is gone (common on Railway). "
                    "Re-render or recover from Atlas if prediction id is in episode config."
                ),
            }), 404
    return send_file(video, mimetype="video/mp4", conditional=True)


@app.get("/api/episodes/<int:eid>/raw-output")
def api_episode_raw_output(eid):
    """Pre–auto-edit stitch (no captions/music) for UGC episodes with auto_edit on."""
    ep = _get_episode_for_request(eid)
    if not ep:
        return jsonify({"error": "episode not found"}), 404
    cfg = ep.get("config") or {}
    if not cfg.get("ugc_studio_build"):
        return jsonify({"error": "not a UGC studio episode"}), 404
    rel = (cfg.get("raw_preview_relpath") or "").strip()
    candidates: list[Path] = []
    if rel:
        candidates.append(OUTPUT_DIR / rel)
    candidates.append(OUTPUT_DIR / f"episode_{eid}" / "stitched_portrait.mp4")
    candidates.append(OUTPUT_DIR / f"episode_{eid}" / "stitched.mp4")
    for path in candidates:
        if path.is_file():
            return send_file(path, mimetype="video/mp4", conditional=True)
    return jsonify({
        "error": "raw preview missing",
        "hint": "Raw stitch is only kept for builds with auto edit enabled.",
    }), 404


@app.get("/api/episodes/<int:eid>/virality")
def api_episode_virality(eid):
    ep = db.get_episode(eid)
    if not ep or not ep.get("output_path"):
        return {"error": "no output"}, 404
    report = Path(ep["output_path"]).parent / "virality_report.json"
    if not report.exists():
        return {"error": "no virality report yet"}, 404
    return jsonify(_json.loads(report.read_text(encoding="utf-8")))


# ---------- scheduled jobs (user cron) ----------

@app.get("/api/schedules")
def api_list_schedules():
    db.ensure_scheduled_jobs_table()
    return jsonify(db.list_scheduled_jobs())


@app.post("/api/schedules")
def api_create_schedule():
    db.ensure_scheduled_jobs_table()
    body = request.get_json(force=True, silent=True) or {}
    err = _validate_schedule_payload(body)
    if err:
        return {"error": err}, 400
    body = dict(body)
    body["action"] = _schedule_action_from_body(body)
    sid = db.create_scheduled_job(body)
    job = db.get_scheduled_job(sid)
    _audit("create", "scheduled_job", sid, {"name": job.get("name")})
    return jsonify(job), 201


@app.put("/api/schedules/<int:sid>")
def api_update_schedule(sid):
    db.ensure_scheduled_jobs_table()
    if not db.get_scheduled_job(sid):
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    fields = dict(body)
    if "action" in body or body.get("operator_action"):
        fields["action"] = _schedule_action_from_body(body)
    db.update_scheduled_job(sid, fields)
    job = db.get_scheduled_job(sid)
    _audit("update", "scheduled_job", sid, {})
    return jsonify(job)


@app.delete("/api/schedules/<int:sid>")
def api_delete_schedule(sid):
    db.ensure_scheduled_jobs_table()
    if not db.get_scheduled_job(sid):
        return {"error": "not found"}, 404
    db.delete_scheduled_job(sid)
    _audit("delete", "scheduled_job", sid, {})
    return jsonify({"ok": True})


@app.post("/api/schedules/<int:sid>/run-now")
def api_run_schedule_now(sid):
    import job_queue as _jq

    db.ensure_scheduled_jobs_table()
    job = db.get_scheduled_job(sid)
    if not job:
        return {"error": "not found"}, 404
    qid = _jq.enqueue(
        "run_scheduled_job",
        {"scheduled_job_id": sid, "manual": True},
        user_id=g.user_id,
        priority=10,
    )
    _audit("run_now", "scheduled_job", sid, {"job_id": qid})
    return jsonify({"queued": True, "job_id": qid})


@app.post("/api/internal/cron/tick")
def api_internal_cron_tick():
    return jsonify(scheduler_tick())


# ---------- index ----------

DIST_DIR = ROOT / "frontend" / "dist"


def _dist_file(rel: str) -> Path | None:
    """Resolve a path inside frontend/dist (no traversal), or None."""
    try:
        candidate = (DIST_DIR / rel).resolve()
    except (OSError, ValueError):
        return None
    if DIST_DIR.resolve() in candidate.parents and candidate.is_file():
        return candidate
    return None


@app.get("/")
def index():
    index_file = DIST_DIR / "index.html"
    if not index_file.exists():
        return ("Frontend build not found. Build it with: cd frontend && npm ci && npm run build", 503)
    return send_file(index_file)


@app.get("/<path:path>")
def spa_fallback(path: str):
    """Serve built assets, and index.html for every client-side route."""
    if path.startswith(("api/", "broll-api/", "broll-storage/")):
        return jsonify({"error": "Not found"}), 404
    found = _dist_file(path)
    if found:
        return send_file(found)
    index_file = DIST_DIR / "index.html"
    if index_file.exists():
        return send_file(index_file)
    return jsonify({"error": "Frontend build not found"}), 503


# ---------- system ----------

@app.get("/api/system/env")
def api_env():
    import shutil
    try:
        from music_selection import spotify_access_status
        sp = spotify_access_status()
        spotify_ready = bool(sp.get("ready"))
    except Exception:
        sp = {}
        spotify_ready = False
    try:
        from instagram_scraper import build_ig_cookies
        ig_cookies = build_ig_cookies()
        instagram_cookies = bool(ig_cookies.get("sessionid"))
    except Exception:
        instagram_cookies = False
    try:
        from tiktok_sounds import tiktok_configured as _tiktok_configured
        tiktok_on = _tiktok_configured()
    except Exception:
        tiktok_on = False
    configured = byok.summary()
    return jsonify({
        "anthropic": configured.get("ANTHROPIC_API_KEY", False),
        "gemini": configured.get("GEMINI_API_KEY", False),
        "openai": configured.get("OPENAI_API_KEY", False),
        "replicate": configured.get("REPLICATE_API_TOKEN", False),
        "elevenlabs": configured.get("ELEVENLABS_API_KEY", False),
        "fish_audio": configured.get("FISH_AUDIO_API_KEY", False),
        "atlascloud": configured.get("ATLASCLOUD_API_KEY", False),
        "poyo": configured.get("POYO_API_KEY", False),
        "xai": configured.get("XAI_API_KEY", False),
        "spotify": configured.get("spotify", False),
        "spotify_ready": spotify_ready,
        "music_ffmpeg": bool(shutil.which("ffmpeg")),
        "gemini_video_vibe": bool(os.environ.get("GEMINI_API_KEY")),
        "instagram_scraper_enabled": INSTAGRAM_SCRAPER_ENABLED,
        "instagram_cookies_configured": instagram_cookies,
        "tiktok_scraper_enabled": TIKTOK_SCRAPER_ENABLED,
        "tiktok_configured": tiktok_on,
        "meta_ad_library_enabled": META_AD_LIBRARY_ENABLED,
        "meta_access_token_configured": bool(
            (os.environ.get("META_ACCESS_TOKEN") or "").strip()
        ),
        "meta_ad_library_proxy_configured": bool(
            (os.environ.get("META_AD_LIBRARY_PROXY") or "").strip()
            or (os.environ.get("META_AD_LIBRARY_PROXIES") or "").strip()
        ),
        "meta_use_apify": os.environ.get("META_USE_APIFY", "false").lower() in (
            "1", "true", "yes"
        ),
        "apify_configured": bool(
            (os.environ.get("APIFY_TOKEN") or os.environ.get("APIFY_API_TOKEN") or "").strip()
        ),
        "curl_cffi_enabled": _meta_curl_cffi_available(),
        "viral_feed_enabled": VIRAL_FEED_ENABLED,
        "scheduler_enabled": _env_flag("SCHEDULER_ENABLED", True),
        "database_postgres": bool(os.environ.get("DATABASE_URL")),
    })


# ---------- research ingest (brand API key) ----------


@app.post("/api/research/ingest/<int:cid>")
def api_research_ingest(cid):
    """Webhook ingest for viral research — auth via X-API-Key (see before_request)."""
    client = db.get_client(cid)
    if not client:
        return {"error": "not found"}, 404
    body = request.get_json(force=True, silent=True) or {}
    uid = int(client.get("user_id") or g.user_id or 0)

    scraped_created = []
    items = body.get("items") or body.get("reports") or []
    if isinstance(body, dict) and not items and (
        body.get("source_url") or body.get("hook") or body.get("caption")
    ):
        items = [body]
    if not isinstance(items, list):
        items = [items] if items else []
    for item in items:
        if not isinstance(item, dict):
            continue
        row = _normalize_scraped_payload(item)
        row["client_id"] = cid
        if not row.get("source_url") and not row.get("hook") and not row.get("caption"):
            continue
        sid = db.create_scraped_content_for_user(uid, **row)
        scraped_created.append(sid)

    scripts_in = body.get("scripts") or []
    scripts_created = []
    for s in scripts_in:
        if not isinstance(s, dict):
            continue
        title = (s.get("title") or s.get("hook_text") or "Ingested script").strip()
        scripts_created.append(
            db.create_generated_script(
                cid,
                title=title,
                script_text=s.get("script_text") or s.get("script"),
                hook_text=s.get("hook_text") or s.get("hook"),
                angle=s.get("angle"),
                scraped_content_id=s.get("scraped_content_id"),
                source=s.get("source", "webhook"),
                raw=s.get("raw") or s,
            )
        )

    rules_in = body.get("rules") or []
    rules_created = []
    for r in rules_in:
        if not isinstance(r, dict):
            continue
        content = (r.get("content") or "").strip()
        if not content:
            continue
        rules_created.append(
            db.create_brand_rule(
                cid,
                content=content,
                rule_type=r.get("rule_type", "general"),
                priority=r.get("priority", 0),
                active=r.get("active", True),
            )
        )

    niches_in = body.get("niches") or []
    niches_created = []
    for n in niches_in:
        if not isinstance(n, dict):
            continue
        name = (n.get("name") or "").strip()
        if not name:
            continue
        niches_created.append(
            db.create_brand_niche(
                cid,
                name=name,
                tone=n.get("tone"),
                content_style=n.get("content_style"),
                vocabulary=n.get("vocabulary"),
                example_hooks=n.get("example_hooks"),
                notes=n.get("notes"),
            )
        )

    return jsonify({
        "ok": True,
        "client_id": cid,
        "scraped_count": len(scraped_created),
        "scripts_count": len(scripts_created),
        "rules_count": len(rules_created),
        "niches_count": len(niches_created),
    }), 201


# ---------- bulk avatars (brand-scoped cast) ----------


def _download_avatar_image(image_url: str, name: str) -> str | None:
    import requests as _req
    try:
        resp = _req.get(image_url, timeout=60)
        resp.raise_for_status()
        ext = ".jpg"
        if "png" in (resp.headers.get("Content-Type") or "").lower():
            ext = ".png"
        safe = f"{name.replace(' ', '_').lower()}_bulk{ext}"
        target = UPLOAD_DIR / safe
        target.write_bytes(resp.content)
        return str(target)
    except Exception as exc:
        logger.warning("bulk avatar image download failed: %s", exc)
        return None


@app.post("/api/avatars/bulk/describe-to-json")
def api_bulk_avatar_describe():
    body = request.get_json(force=True, silent=True) or {}
    descriptions = [
        d.strip() for d in (body.get("descriptions") or []) if (d or "").strip()
    ]
    if not descriptions:
        return {"error": "No descriptions provided"}, 400
    if len(descriptions) > 50:
        return {"error": "Max 50 descriptions at once"}, 400
    try:
        import bulk_avatars as _bulk
        results = _bulk.describe_to_json(descriptions)
        return jsonify({"prompts": results})
    except Exception as exc:
        logger.error("bulk-avatars describe error: %s", exc)
        return jsonify({"error": str(exc)}), 500


@app.post("/api/avatars/bulk/generate")
def api_bulk_avatar_generate():
    body = request.get_json(force=True, silent=True) or {}
    prompts = body.get("prompts") or []
    if not prompts:
        return {"error": "No prompts provided"}, 400
    if len(prompts) > 50:
        return {"error": "Max 50 prompts at once"}, 400
    try:
        import bulk_avatars as _bulk
        tasks, errors = _bulk.generate_tasks(prompts)
        return jsonify({"tasks": tasks, "errors": errors})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.get("/api/avatars/bulk/status/<task_id>")
def api_bulk_avatar_status(task_id):
    try:
        import bulk_avatars as _bulk
        return jsonify(_bulk.poll_task_status(task_id))
    except Exception as exc:
        return jsonify({"status": "error", "error": str(exc)}), 500


@app.post("/api/avatars/bulk/approve")
def api_bulk_avatar_approve():
    body = request.get_json(force=True, silent=True) or {}
    name = (body.get("name") or "").strip()
    image_url = (body.get("image_url") or "").strip()
    client_id = body.get("client_id")
    if client_id is not None:
        try:
            client_id = int(client_id)
        except (TypeError, ValueError):
            client_id = None
        if client_id and not _client_owned(client_id):
            return {"error": "brand not found"}, 404
    if not name:
        return {"error": "name is required"}, 400
    if not image_url:
        return {"error": "image_url is required"}, 400
    image_path = _download_avatar_image(image_url, name)
    cid = db.upsert_character(
        name=name,
        description=body.get("description"),
        reference_image_path=image_path,
        client_id=client_id,
    )
    return jsonify(db.get_character(cid))


@app.post("/api/avatars/bulk/approve-batch")
def api_bulk_avatar_approve_batch():
    body = request.get_json(force=True, silent=True) or {}
    avatars = body.get("avatars") or []
    client_id = body.get("client_id")
    if client_id is not None:
        try:
            client_id = int(client_id)
        except (TypeError, ValueError):
            client_id = None
        if client_id and not _client_owned(client_id):
            return {"error": "brand not found"}, 404
    if not avatars:
        return {"error": "No avatars provided"}, 400
    saved = []
    errors = []
    for item in avatars:
        name = (item.get("name") or "").strip()
        image_url = (item.get("image_url") or "").strip()
        if not name or not image_url:
            errors.append({"name": name, "error": "name and image_url required"})
            continue
        try:
            image_path = _download_avatar_image(image_url, name)
            cid = db.upsert_character(
                name=name,
                description=item.get("description"),
                reference_image_path=image_path,
                client_id=client_id,
            )
            saved.append(db.get_character(cid))
        except Exception as exc:
            errors.append({"name": name, "error": str(exc)})
    return jsonify({"saved": saved, "errors": errors})


@app.get("/api/chatgpt/status")
def api_chatgpt_status():
    return jsonify({"logged_in": chatgpt_is_logged_in()})


@app.post("/api/chatgpt/login")
def api_chatgpt_login_route():
    """Opens a visible browser; user logs in once. Blocks up to 10 min.
    Returns whether login succeeded.
    """
    def _run():
        try:
            ok = chatgpt_login(timeout_minutes=10)
            db.log_job(0, "chatgpt_login", "done" if ok else "error",
                       "logged in" if ok else "timed out")
        except Exception as e:
            db.log_job(0, "chatgpt_login", "error", str(e))

    threading.Thread(target=_run, daemon=True).start()
    return {"ok": True, "message": "Browser opening — log in to ChatGPT, leave window open until login completes."}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5055))
    # debug=False + use_reloader=False: avoids double-process on Windows and
    # prevents the Werkzeug interactive debugger from being exposed.
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
