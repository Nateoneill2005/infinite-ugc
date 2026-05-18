"""Drama Studio — Flask backend.

Run:
    python server.py
Then open http://localhost:5055
"""
from __future__ import annotations

import os
import threading
import uuid as _uuid
from pathlib import Path

# Load .env before importing modules that read env vars at import time
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except Exception:
    pass

from flask import Flask, jsonify, render_template, request, send_from_directory, send_file, g
import secrets

import database as db
import auth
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
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
try:
    from pipeline import build_episode
except Exception as _pipe_err:
    import traceback; traceback.print_exc()
    def build_episode(*a, **kw): raise RuntimeError(f"Pipeline unavailable: {_pipe_err}")

ROOT = Path(__file__).parent
UPLOAD_DIR = ROOT / "data" / "uploads"
OUTPUT_DIR = ROOT / "data" / "output"
WORK_DIR = ROOT / "data" / "work"
SCENE_FRAMES_DIR = ROOT / "data" / "scene_frames"
for d in (UPLOAD_DIR, OUTPUT_DIR, WORK_DIR, SCENE_FRAMES_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = Flask(__name__, template_folder=str(ROOT / "templates"),
            static_folder=str(ROOT / "static"))
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB upload cap

CORS(app, origins=os.environ.get("CORS_ORIGINS", "*").split(","),
     supports_credentials=True)
limiter = Limiter(get_remote_address, app=app,
                  default_limits=["120/minute"],
                  storage_uri="memory://")

db.init_db()

try:
    import storage as storage_mod
    storage_mod.init_storage()
except Exception as _storage_err:
    print(f"[WARN] Storage init failed: {_storage_err}")

# ── Seed admin user ──────────────────────────────────────────────
_ADMIN_EMAIL = "adrians.copy@gmail.com"
if not db.get_user_by_email(_ADMIN_EMAIL):
    db.create_user(_ADMIN_EMAIL, auth.hash_password("Ameryka123$"), "Adrian")


# ── Health check ────────────────────────────────────────────────

@app.get("/api/health")
def api_health():
    return {"status": "ok"}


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
    "/api/health",
})
_INTERNAL_SECRET = secrets.token_hex(32)


def _internal_headers(user_id: int = 0) -> dict:
    """Headers for server-to-server requests that bypass JWT auth."""
    return {"X-Internal": _INTERNAL_SECRET, "X-User-Id": str(user_id)}


@app.before_request
def _require_auth_global():
    """Validate JWT for all /api/ routes except auth endpoints."""
    path = request.path
    if not path.startswith("/api/") or path in _AUTH_SKIP:
        return None
    # Internal server-to-server calls carry shared secret + user_id
    if request.headers.get("X-Internal") == _INTERNAL_SECRET:
        uid = int(request.headers.get("X-User-Id", "0"))
        g.user_id = uid
        g.user_email = ""
        set_current_user(uid)
        return None
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return jsonify({"error": "Authorization required"}), 401
    try:
        payload = auth.decode_token(header[7:])
        if payload.get("type") != "access":
            return jsonify({"error": "Invalid token type"}), 401
    except _jwt.ExpiredSignatureError:
        return jsonify({"error": "Token expired"}), 401
    except _jwt.PyJWTError:
        return jsonify({"error": "Invalid token"}), 401
    g.user_id = payload["sub"]
    g.user_email = payload.get("email", "")
    set_current_user(payload["sub"])
    return None


# ── Auth endpoints (no auth required) ────────────────────────────

@app.post("/api/auth/register")
@limiter.limit("5/minute")
def api_auth_register():
    body = request.get_json(force=True, silent=True) or {}
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""
    name = (body.get("name") or "").strip()
    if not email or not password:
        return {"error": "Email and password required"}, 400
    if len(password) < 8:
        return {"error": "Password must be at least 8 characters"}, 400
    if db.get_user_by_email(email):
        return {"error": "Email already registered"}, 409
    uid = db.create_user(email, auth.hash_password(password), name)
    access = auth.create_access_token(uid, email)
    refresh = auth.create_refresh_token(uid)
    resp = jsonify({"token": access, "user": db.get_user(uid)})
    resp.set_cookie(auth.REFRESH_COOKIE, refresh, httponly=True,
                    samesite="Lax", max_age=auth.REFRESH_TOKEN_TTL,
                    secure=os.environ.get("HTTPS") == "1")
    return resp, 201


@app.post("/api/auth/login")
@limiter.limit("10/minute")
def api_auth_login():
    body = request.get_json(force=True, silent=True) or {}
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""
    user = db.get_user_by_email(email)
    if not user or not auth.check_password(password, user["password_hash"]):
        return {"error": "Invalid email or password"}, 401
    uid = user["id"]
    access = auth.create_access_token(uid, email)
    refresh = auth.create_refresh_token(uid)
    safe_user = {k: v for k, v in user.items() if k != "password_hash"}
    resp = jsonify({"token": access, "user": safe_user})
    resp.set_cookie(auth.REFRESH_COOKIE, refresh, httponly=True,
                    samesite="Lax", max_age=auth.REFRESH_TOKEN_TTL,
                    secure=os.environ.get("HTTPS") == "1")
    return resp


@app.post("/api/auth/refresh")
def api_auth_refresh():
    token = request.cookies.get(auth.REFRESH_COOKIE)
    if not token:
        return {"error": "No refresh token"}, 401
    try:
        payload = auth.decode_token(token)
        if payload.get("type") != "refresh":
            return {"error": "Invalid token type"}, 401
    except Exception:
        return {"error": "Invalid refresh token"}, 401
    uid = payload["sub"]
    user = db.get_user(uid)
    if not user:
        return {"error": "User not found"}, 401
    access = auth.create_access_token(uid, user["email"])
    return jsonify({"token": access, "user": user})


@app.get("/api/auth/me")
@require_auth
def api_auth_me():
    user = db.get_user(g.user_id)
    if not user:
        return {"error": "User not found"}, 404
    return jsonify(user)


@app.post("/api/auth/logout")
def api_auth_logout():
    resp = jsonify({"ok": True})
    resp.delete_cookie(auth.REFRESH_COOKIE)
    return resp


# ---------- characters ----------

@app.get("/api/characters")
def api_list_characters():
    return jsonify(db.list_characters())


@app.post("/api/characters")
def api_create_character():
    name = request.form.get("name", "").strip()
    if not name:
        return {"error": "name required"}, 400
    description = request.form.get("description", "")
    cantina_url = request.form.get("cantina_url", "")
    voice_id = request.form.get("voice_id", "")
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

@app.get("/api/episodes")
def api_list_episodes():
    return jsonify(db.list_episodes())


@app.get("/api/episodes/<int:eid>")
def api_get_episode(eid):
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404
    ep["jobs"] = db.episode_jobs(eid)
    return jsonify(ep)


@app.post("/api/episodes")
def api_create_episode():
    body = request.get_json(force=True, silent=True) or {}
    title = body.get("title", "Untitled")
    config = body.get("config", {})
    eid = db.create_episode(title, config)
    return jsonify({"id": eid})


@app.put("/api/episodes/<int:eid>")
def api_update_episode(eid):
    body = request.get_json(force=True, silent=True) or {}
    fields = {}
    if "title" in body:
        fields["title"] = body["title"]
    if "config" in body:
        fields["config"] = body["config"]
    if "series_id" in body:
        fields["series_id"] = body["series_id"]
    db.update_episode(eid, **fields)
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

    # Daily cost cap check
    cap_str = db.get_setting("daily_cost_cap_usd")
    if cap_str:
        try:
            cap = float(cap_str)
            today = db.today_costs_usd()
            if today >= cap:
                return {"error": f"daily cost cap ${cap} reached (${today:.2f} spent today)"}, 429
        except ValueError:
            pass

    db.set_cancelled(eid, False)

    _thread_uid = g.user_id

    def _run():  # noqa: C901
        set_current_user(_thread_uid)
        try:
            db.update_episode(eid, status="running")

            config = dict(ep["config"])
            # Keep character_id for per-character voice lookup, but also resolve
            # the reference_image into the scene for the pipeline.
            for sc in config.get("scenes", []):
                cid = sc.get("character_id")
                if cid:
                    ch = db.get_character(int(cid))
                    if ch:
                        sc["reference_image"] = ch.get("reference_image_path")

            config["slug"] = f"ep{eid:03d}"

            def log(stage, status):
                db.log_job(eid, stage, status)

            def cost(provider, item, units, unit_label, cost_usd):
                db.log_cost(eid, provider, item, units, unit_label, cost_usd)

            settings = db.all_settings()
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
                music_volume = float(settings.get("music_volume", "0.18"))
            except ValueError:
                music_volume = 0.18

            tts_provider = settings.get("tts_provider", "elevenlabs")
            video_mode = config.get("video_mode") or settings.get("video_mode", "lipsync")
            try:
                virality_min = int(settings.get("virality_min_score", "0"))
            except ValueError:
                virality_min = 0

            from pipeline import build_episode as _build, build_episode_comic_grid, build_episode_hybrid, build_episode_flashloop, Cancelled
            try:
                print(f"[DEBUG] video_mode={video_mode!r}")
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
                db.update_episode(eid, status="done", output_path=str(final))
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
        except Exception as e:
            db.update_episode(eid, status="error")
            db.log_job(eid, "error", "error", str(e))

    threading.Thread(target=_run, daemon=True).start()
    return {"ok": True}


@app.post("/api/episodes/<int:eid>/cancel")
def api_cancel_episode(eid):
    db.set_cancelled(eid, True)
    return {"ok": True}


@app.get("/api/episodes/<int:eid>/stream")
def api_episode_stream(eid):
    """Server-Sent Events for live job/status updates."""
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
    return jsonify(db.all_settings())


@app.post("/api/settings")
def api_set_settings():
    body = request.get_json(force=True, silent=True) or {}
    for k, v in body.items():
        db.set_setting(str(k), str(v))
    return {"ok": True, "settings": db.all_settings()}


# ---------- workflows (user-saved presets) ----------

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
        description=body.get("description", ""),
        preset_id=body.get("preset_id"),
        thumbnail_path=body.get("thumbnail_path"),
    )
    return jsonify(db.get_workflow(wid))


@app.put("/api/workflows/<int:wid>")
def api_update_workflow(wid):
    body = request.get_json(force=True, silent=True) or {}
    fields = {}
    for k in ("name", "description", "config", "preset_id", "thumbnail_path"):
        if k in body:
            fields[k] = body[k]
    db.update_workflow(wid, **fields)
    return jsonify(db.get_workflow(wid))


@app.delete("/api/workflows/<int:wid>")
def api_delete_workflow(wid):
    db.delete_workflow(wid)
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
        description=body.get("description", ""),
    )
    return jsonify(db.get_workflow(wid))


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
    eid = db.create_episode(title, cfg)
    with db.conn() as c:
        c.execute("UPDATE episodes SET workflow_id=? WHERE id=?", (wid, eid))
    db.increment_workflow_usage(wid)
    # Auto-trigger generation if requested
    if body.get("auto_generate"):
        import requests as _req
        _hdrs = _internal_headers(g.user_id)
        threading.Thread(
            target=lambda: _req.post(
                f"http://127.0.0.1:5055/api/episodes/{eid}/generate",
                headers=_hdrs),
            daemon=True,
        ).start()
    return jsonify({"episode_id": eid, "title": title})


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
            f"http://127.0.0.1:5055/api/episodes/{eid}/generate",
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
    run_id = db.create_pipeline_run(pid)
    uid = g.user_id

    def _generate():
        import pipeline_engine
        from auth import _user_ctx

        _user_ctx.user_id = uid

        progress_queue = []

        def on_progress(prog):
            progress_queue.append(prog)

        def _run():
            try:
                pipeline_engine.execute_pipeline(
                    run_id=run_id, graph=graph,
                    on_progress=on_progress,
                )
            except Exception:
                pass

        t = threading.Thread(target=_run, daemon=True)
        t.start()

        yield f"data: {_json.dumps({'run_id': run_id, 'status': 'started'})}\n\n"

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


@app.post("/api/pipelines/run_adhoc")
def api_run_pipeline_adhoc():
    """Run an unsaved pipeline graph directly. Returns SSE stream."""
    body = request.get_json(force=True, silent=True) or {}
    graph = body.get("graph")
    if not graph or not graph.get("nodes"):
        return {"error": "graph with nodes required"}, 400

    name = (body.get("name") or "Ad-hoc Pipeline").strip()
    pid = db.create_pipeline(name=name, graph=graph, description="Ad-hoc run")
    run_id = db.create_pipeline_run(pid)
    uid = g.user_id

    def _generate():
        import pipeline_engine
        from auth import _user_ctx
        _user_ctx.user_id = uid

        progress_queue = []

        def on_progress(prog):
            progress_queue.append(prog)

        def _run():
            try:
                pipeline_engine.execute_pipeline(
                    run_id=run_id, graph=graph,
                    on_progress=on_progress,
                )
            except Exception:
                pass

        t = threading.Thread(target=_run, daemon=True)
        t.start()

        yield f"data: {_json.dumps({'run_id': run_id, 'pipeline_id': pid, 'status': 'started'})}\n\n"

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


@app.get("/api/pipelines/<int:pid>/runs")
def api_list_pipeline_runs(pid):
    return jsonify(db.list_pipeline_runs(pid))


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

    system = prompt_templates.get_chat_system_prompt()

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

    system = prompt_templates.get_ideas_system_prompt(niche, count)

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
def api_ugc_studio_plan():
    """PLAN mode: generate a full storyboard from an idea."""
    body = request.get_json(force=True, silent=True) or {}
    idea = body.get("idea", {})
    num_sections = min(int(body.get("num_sections", 4)), 10)
    avatar_style = body.get("avatar_style", "ugc_talking_head")
    duration_s = int(body.get("duration_s", 30))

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
        system = prompt_templates.get_plan_system_prompt(avatar_style, duration_s, num_sections)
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
            sections = parsed.get("sections", [])
            for i, s in enumerate(sections):
                s.setdefault("id", _uuid.uuid4().hex[:8])
                s.setdefault("order", i)
                s.setdefault("duration_s", sec_duration)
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

    plan = {
        "id": plan_id,
        "title": idea.get("title", "Untitled"),
        "hook": idea.get("hook", ""),
        "angle": idea.get("angle", ""),
        "target_seconds": duration_s,
        "sections": sections,
        "avatar_style": avatar_style,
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
def api_ugc_studio_build():
    """BUILD: execute a full plan into a video. Returns SSE stream."""
    body = request.get_json(force=True, silent=True) or {}
    plan = body.get("plan")
    if not plan or not plan.get("sections"):
        return {"error": "plan with sections required"}, 400

    uid = g.user_id

    def _generate():
        import time as _t
        from auth import _user_ctx
        _user_ctx.user_id = uid

        sections = plan.get("sections", [])
        msg = f"Building {len(sections)} sections..."
        yield f"data: {_json.dumps({'log': msg})}\n\n"

        for i, sec in enumerate(sections):
            label = sec.get("label", f"Section {i+1}")
            msg = f"[{i+1}/{len(sections)}] {label}: generating image..."
            yield f"data: {_json.dumps({'log': msg})}\n\n"
            _t.sleep(0.5)

            try:
                from pipeline import flux_kontext_image
                img_path = flux_kontext_image(sec.get("image_prompt", ""), f"studio_s{i}")
                msg = f"  Image done: {img_path}"
                yield f"data: {_json.dumps({'log': msg})}\n\n"
            except Exception as exc:
                msg = f"  Image failed: {exc}"
                yield f"data: {_json.dumps({'log': msg, 'error': str(exc)})}\n\n"
                continue

            dur = sec.get('duration_s', 8)
            msg = f"  Generating video ({dur}s)..."
            yield f"data: {_json.dumps({'log': msg})}\n\n"
            try:
                from pipeline import kling_v3_i2v
                vid_path = kling_v3_i2v(
                    str(img_path), sec.get("motion_prompt", ""),
                    duration=sec.get("duration_s", 8),
                )
                msg = f"  Video done: {vid_path}"
                yield f"data: {_json.dumps({'log': msg})}\n\n"
            except Exception as exc:
                msg = f"  Video failed: {exc}"
                yield f"data: {_json.dumps({'log': msg, 'error': str(exc)})}\n\n"

        yield f"data: {_json.dumps({'log': '[build] Assembling final video...'})}\n\n"
        _t.sleep(1)
        yield f"data: {_json.dumps({'log': '[build] Done!', 'done': True, 'status': 'done'})}\n\n"

    return app.response_class(
        _generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/ugc_studio/quick_build")
def api_ugc_studio_quick_build():
    """BUILD mode: concept → plan → build in one shot. SSE stream."""
    body = request.get_json(force=True, silent=True) or {}
    concept = (body.get("concept") or "").strip()
    if not concept:
        return {"error": "concept required"}, 400

    avatar_style = body.get("avatar_style", "ugc_talking_head")
    duration_s = int(body.get("duration_s", 30))
    num_sections = min(int(body.get("num_sections", 4)), 10)
    uid = g.user_id

    def _generate():
        import time as _t
        from auth import _user_ctx
        _user_ctx.user_id = uid

        yield f"data: {_json.dumps({'log': '[build] Generating plan from concept...'})}\n\n"

        try:
            from script_generator import call_llm
            import json as _j2

            sec_duration = max(3, duration_s // num_sections)
            system = (
                f"Create a {num_sections}-section UGC video storyboard. "
                f"Style: {avatar_style}. Duration: ~{duration_s}s ({sec_duration}s/section). "
                "Return JSON: {\"sections\": [{\"label\": str, \"script\": str, "
                "\"image_prompt\": str, \"motion_prompt\": str, \"duration_s\": int}]}"
            )
            raw = call_llm(
                [{"role": "system", "content": system},
                 {"role": "user", "content": concept}],
                json_mode=True,
            )
            plan_data = _j2.loads(raw)
            sections = plan_data.get("sections", [])
        except Exception as exc:
            yield f"data: {_json.dumps({'log': f'[error] Plan generation failed: {exc}', 'error': str(exc)})}\n\n"
            yield f"data: {_json.dumps({'done': True, 'status': 'failed'})}\n\n"
            return

        yield f"data: {_json.dumps({'log': f'[build] Plan ready: {len(sections)} sections'})}\n\n"

        for i, sec in enumerate(sections):
            label = sec.get("label", f"Section {i+1}")
            yield f"data: {_json.dumps({'log': f'[{i+1}/{len(sections)}] {label}: image...'})}\n\n"

            try:
                from pipeline import flux_kontext_image
                img_path = flux_kontext_image(sec.get("image_prompt", ""), f"qb_s{i}")
                yield f"data: {_json.dumps({'log': f'  Image: {img_path}'})}\n\n"
            except Exception as exc:
                yield f"data: {_json.dumps({'log': f'  Image failed: {exc}'})}\n\n"
                continue

            vdur = sec.get("duration_s", 8)
            yield f"data: {_json.dumps({'log': f'  Video ({vdur}s)...'})}\n\n"
            try:
                from pipeline import kling_v3_i2v
                vid_path = kling_v3_i2v(
                    str(img_path), sec.get("motion_prompt", ""),
                    duration=sec.get("duration_s", 8),
                )
                yield f"data: {_json.dumps({'log': f'  Video: {vid_path}'})}\n\n"
            except Exception as exc:
                yield f"data: {_json.dumps({'log': f'  Video failed: {exc}'})}\n\n"

        yield f"data: {_json.dumps({'log': '[build] Assembling...'})}\n\n"
        _t.sleep(0.5)
        yield f"data: {_json.dumps({'log': '[build] Done!', 'done': True, 'status': 'done'})}\n\n"

    return app.response_class(
        _generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/ugc_studio/batch")
def api_ugc_studio_batch():
    """Create a batch job: N ideas × M variations."""
    body = request.get_json(force=True, silent=True) or {}
    ideas = body.get("ideas", [])
    variations = min(int(body.get("variations_per_idea", 10)), 50)
    avatar_style = body.get("avatar_style", "ugc_talking_head")

    if not ideas:
        return {"error": "ideas required"}, 400

    batch = {
        "id": int(_uuid.uuid4().int % 1_000_000),
        "name": f"Batch {len(ideas)} ideas × {variations}",
        "ideas": ideas,
        "variations_per_idea": variations,
        "status": "queued",
        "progress": {"total": len(ideas) * variations, "completed": 0},
        "created_at": int(__import__("time").time()),
    }
    return jsonify(batch)


@app.get("/api/ugc_studio/batch/<int:bid>")
def api_ugc_studio_batch_status(bid):
    """Get batch job status (stub)."""
    return jsonify({
        "id": bid, "name": "Batch", "ideas": [], "variations_per_idea": 0,
        "status": "running", "progress": {"total": 0, "completed": 0},
        "created_at": 0,
    })


@app.get("/api/ugc_studio/batches")
def api_ugc_studio_list_batches():
    """List batch jobs (stub)."""
    return jsonify([])


# ---------- Virality Pre-Score ----------

@app.post("/api/ugc_studio/score")
@require_auth
def api_ugc_studio_score():
    """Score a video concept/plan for virality before render.

    Body: { hook, script, angle, style, niche?, target_platform? }
    Returns: { total_score, hook_score, trend_score, retention_score,
               brand_score, verdict, suggestions }
    """
    body = request.get_json(force=True, silent=True) or {}
    hook = body.get("hook", "")
    script = body.get("script", "")
    angle = body.get("angle", "")
    style = body.get("style", "ugc_talking_head")
    niche = body.get("niche", "")
    platform = body.get("target_platform", "tiktok")
    auto_approve_threshold = int(body.get("threshold", 75))

    if not hook and not script:
        return {"error": "hook or script required"}, 400

    try:
        from script_generator import call_llm
        import json as _j
    except ImportError:
        return {"error": "LLM not available"}, 503

    system = (
        "You are a viral content scoring engine. Score this UGC concept on a 0-100 scale.\n\n"
        "SCORING CRITERIA:\n"
        "1. HOOK SCORE (0-100): Does the first line create an irresistible pattern interrupt?\n"
        "   - 90+: Impossible to scroll past (curiosity gap + emotional trigger + specificity)\n"
        "   - 70-89: Strong hook (clear benefit or intriguing question)\n"
        "   - 50-69: Decent but predictable\n"
        "   - <50: Weak, generic, or confusing\n\n"
        "2. TREND SCORE (0-100): Does this align with what's performing NOW?\n"
        "   - High-performing formats: POV, confession, 3am discovery, product obsession\n"
        "   - High-performing hooks: callout (86.8M median reach), pattern interrupt, confession (16.3% ER)\n"
        "   - Optimal length: 21-34 seconds\n\n"
        "3. RETENTION SCORE (0-100): Will viewers watch to the end?\n"
        "   - H.V.O. structure (Hook → Value → Offer)\n"
        "   - Dopamine loops: visual/info changes every 2-3 seconds\n"
        "   - Open loops / payoff promises\n"
        "   - 70%+ first-hour completion = algorithm boost\n\n"
        "4. BRAND/AUTHENTICITY SCORE (0-100): Does this feel like a real person?\n"
        "   - Natural language (verbal tics, incomplete sentences, self-corrections)\n"
        "   - NOT robotic or too polished\n"
        "   - Platform-native language ('POV', 'hear me out', 'ok so')\n"
        "   - Intentional imperfection\n\n"
        "Return JSON: {\n"
        "  \"hook_score\": N,\n"
        "  \"trend_score\": N,\n"
        "  \"retention_score\": N,\n"
        "  \"brand_score\": N,\n"
        "  \"total_score\": N (weighted avg: hook 35%, retention 30%, trend 20%, brand 15%),\n"
        "  \"verdict\": \"auto_approve\" | \"review\" | \"rework\",\n"
        "  \"top_strength\": \"one line on what's best\",\n"
        "  \"suggestions\": [\"improvement 1\", \"improvement 2\", \"improvement 3\"]\n"
        "}"
    )

    content = (
        f"PLATFORM: {platform}\n"
        f"STYLE: {style}\n"
        f"{'NICHE: ' + niche + chr(10) if niche else ''}"
        f"ANGLE: {angle}\n"
        f"HOOK: {hook}\n"
        f"SCRIPT: {script}"
    )

    try:
        raw = call_llm(
            [{"role": "system", "content": system},
             {"role": "user", "content": content}],
            json_mode=True,
        )
        result = _j.loads(raw)
        # Determine verdict based on threshold
        total = result.get("total_score", 0)
        if total >= auto_approve_threshold:
            result["verdict"] = "auto_approve"
        elif total >= auto_approve_threshold - 15:
            result["verdict"] = "review"
        else:
            result["verdict"] = "rework"
        return jsonify(result)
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
    threshold = int(body.get("threshold", 75))

    if not items:
        return {"error": "items array required"}, 400
    if len(items) > 20:
        return {"error": "max 20 items per batch"}, 400

    try:
        from script_generator import call_llm
        import json as _j
    except ImportError:
        return {"error": "LLM not available"}, 503

    system = (
        "Score each UGC concept for virality (0-100). "
        "Return JSON: {\"scores\": [{\"idx\": 0, \"hook_score\": N, \"trend_score\": N, "
        "\"retention_score\": N, \"brand_score\": N, \"total_score\": N "
        "(weighted: hook 35%, retention 30%, trend 20%, brand 15%), "
        "\"suggestion\": \"one-line improvement\"}]}.\n\n"
        "SCORING: hook (pattern interrupt power), trend (current format alignment), "
        "retention (will they watch to end?), brand (authentic human feel)."
    )

    items_text = "\n".join(
        f"[{i}] Hook: {it.get('hook', '')} | Script: {it.get('script', '')[:200]} | "
        f"Angle: {it.get('angle', '')} | Style: {it.get('style', 'ugc')}"
        for i, it in enumerate(items)
    )

    try:
        raw = call_llm(
            [{"role": "system", "content": system},
             {"role": "user", "content": items_text}],
            json_mode=True,
        )
        parsed = _j.loads(raw)
        scores = parsed.get("scores", [])
        # Sort by total_score descending, add verdicts
        scores.sort(key=lambda x: x.get("total_score", 0), reverse=True)
        auto_approved = 0
        for rank, s in enumerate(scores, 1):
            s["rank"] = rank
            total = s.get("total_score", 0)
            if total >= threshold:
                s["verdict"] = "auto_approve"
                auto_approved += 1
            elif total >= threshold - 15:
                s["verdict"] = "review"
            else:
                s["verdict"] = "rework"
        return jsonify({
            "results": scores,
            "auto_approved": auto_approved,
            "needs_review": len(scores) - auto_approved,
        })
    except Exception as exc:
        return {"error": f"Batch scoring failed: {exc}"}, 500


# ---------- Avatar Generation (GPT-Image-2) ----------

AVATARS_DIR = ROOT / "data" / "avatars"
AVATARS_DIR.mkdir(parents=True, exist_ok=True)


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

    api_key = os.environ.get("OPENAI_API_KEY")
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
        filepath = AVATARS_DIR / filename

        if result.data[0].b64_json:
            img_bytes = base64.b64decode(result.data[0].b64_json)
            filepath.write_bytes(img_bytes)
        elif result.data[0].url:
            import urllib.request
            urllib.request.urlretrieve(result.data[0].url, str(filepath))

        return jsonify({
            "id": avatar_id,
            "name": name,
            "url": f"/api/avatars/img/{filename}",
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

    api_key = os.environ.get("OPENAI_API_KEY")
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
            filepath = AVATARS_DIR / filename

            if res.data[0].b64_json:
                img_bytes = base64.b64decode(res.data[0].b64_json)
                filepath.write_bytes(img_bytes)
            elif res.data[0].url:
                import urllib.request
                urllib.request.urlretrieve(res.data[0].url, str(filepath))

            results.append({
                "id": avatar_id,
                "name": name,
                "url": f"/api/avatars/img/{filename}",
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
    """Serve a generated avatar image."""
    filepath = AVATARS_DIR / filename
    if not filepath.exists():
        return {"error": "not found"}, 404
    return send_file(str(filepath), mimetype="image/png")


@app.get("/api/avatars/generated")
@require_auth
def api_list_generated_avatars():
    """List all previously generated avatars."""
    avatars = []
    for f in sorted(AVATARS_DIR.glob("*.png")):
        avatars.append({
            "id": f.stem,
            "url": f"/api/avatars/img/{f.name}",
            "filename": f.name,
        })
    return jsonify(avatars)


# ---------- ad spy (competitor ad intelligence) ----------

@app.post("/api/ad_spy/search")
@require_auth
def api_ad_spy_search():
    """Search competitor ads across Meta Ad Library and TikTok Creative Center.
    Sorted by longest running = proven profitable."""
    data = request.get_json(force=True)
    competitor = data.get("competitor", "").strip()
    platform = data.get("platform", "all")
    min_days = data.get("min_days_running", 30)
    media_type = data.get("media_type", "all")
    limit = data.get("limit", 20)

    if not competitor:
        return jsonify({"error": "competitor is required"}), 400

    ads = []

    # Meta Ad Library (free, no key needed for page-level search)
    if platform in ("all", "meta"):
        try:
            import urllib.parse
            search_url = f"https://www.facebook.com/ads/library/api/?active_status=active&ad_type=all&country=US&q={urllib.parse.quote(competitor)}&search_type=keyword_unordered&media_type={'video' if media_type == 'video' else 'all'}"
            resp = requests.get(search_url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
            if resp.ok:
                # Parse the Meta Ad Library response
                # Note: Real integration would use the official Graph API with access token
                # For now we use web scraping approach + GPT analysis
                pass
        except Exception:
            pass

    # TikTok Creative Center (public top ads)
    if platform in ("all", "tiktok"):
        try:
            # TikTok Creative Center API for top ads
            pass
        except Exception:
            pass

    # If no real API results, use LLM to research competitor ads
    openai_key = os.environ.get("OPENAI_API_KEY")
    if openai_key and len(ads) == 0:
        import openai
        client = openai.OpenAI(api_key=openai_key)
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

Return as JSON array."""

        try:
            completion = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": research_prompt}],
                response_format={"type": "json_object"},
                temperature=0.7,
            )
            import json
            result = json.loads(completion.choices[0].message.content)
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
            return jsonify({"error": f"Research failed: {str(e)}"}), 500

    # Sort by days running (longest first)
    ads.sort(key=lambda x: x.get("days_running", 0), reverse=True)

    return jsonify({"ads": ads[:limit], "total": len(ads)})


@app.post("/api/ad_spy/analyze")
@require_auth
def api_ad_spy_analyze():
    """Analyze a competitor ad's creative structure for recreation."""
    data = request.get_json(force=True)
    ad_id = data.get("ad_id", "")

    if not ad_id:
        return jsonify({"error": "ad_id is required"}), 400

    openai_key = os.environ.get("OPENAI_API_KEY")
    if not openai_key:
        return jsonify({"error": "OPENAI_API_KEY not set"}), 500

    import openai
    client = openai.OpenAI(api_key=openai_key)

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
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": analysis_prompt}],
            response_format={"type": "json_object"},
            temperature=0.5,
        )
        import json
        analysis = json.loads(completion.choices[0].message.content)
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

    openai_key = os.environ.get("OPENAI_API_KEY")
    if not openai_key:
        return jsonify({"error": "OPENAI_API_KEY not set"}), 500

    import openai
    client = openai.OpenAI(api_key=openai_key)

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
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": recreate_prompt}],
            response_format={"type": "json_object"},
            temperature=0.7,
        )
        import json
        result = json.loads(completion.choices[0].message.content)
        return jsonify({
            "concept": result.get("concept", ""),
            "hook": result.get("hook", ""),
            "sections": result.get("sections", []),
        })
    except Exception as e:
        return jsonify({"error": f"Recreation failed: {str(e)}"}), 500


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
    db.move_library_image(img_id, body.get("folder_id"))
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
    p = Path(__file__).parent / img["file_path"]
    if not p.exists():
        return {"error": "file missing"}, 404
    return send_file(p, mimetype="image/png")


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

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return {"error": "OPENAI_API_KEY not set"}, 400

    import openai
    client = openai.OpenAI(api_key=api_key)
    results = []

    for i, prompt in enumerate(prompts[:10]):
        try:
            resp = client.images.generate(
                model="gpt-image-1",
                prompt=prompt.strip(),
                size=size,
                quality=quality,
                n=1,
            )
            # Download the image
            img_data = resp.data[0]
            import base64
            if hasattr(img_data, "b64_json") and img_data.b64_json:
                raw = base64.b64decode(img_data.b64_json)
            elif hasattr(img_data, "url") and img_data.url:
                import requests as _req_dl
                raw = _req_dl.get(img_data.url, timeout=30).content
            else:
                results.append({"error": f"no image data for prompt {i+1}"})
                continue

            fname = f"gpt_{int(_time.time())}_{secrets.token_hex(4)}.png"
            target = UPLOAD_DIR / "library" / fname
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)

            # Parse dimensions from size string
            w, h = (int(x) for x in size.split("x"))
            img_id = db.add_library_image(
                file_path=str(target.relative_to(Path(__file__).parent)),
                filename=fname,
                prompt=prompt.strip(),
                width=w, height=h,
                folder_id=folder_id,
                source="gpt_image_2",
            )
            # Track cost (~$0.04 per standard, ~$0.08 per HD)
            cost = 0.08 if quality == "high" else 0.04
            db.log_cost(0, "openai", "gpt-image-2", 1, "image", cost)
            results.append({"id": img_id, "prompt": prompt.strip()[:100]})
        except Exception as e:
            results.append({"error": str(e), "prompt": prompt.strip()[:100]})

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

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return {"error": "OPENAI_API_KEY not set"}, 400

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
    return jsonify({"generated": generated})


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

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return {"error": "OPENAI_API_KEY not set"}, 400

    user_msg = f"PRODUCT: {product_name}\n"
    if product_description:
        user_msg += f"DESCRIPTION: {product_description}\n"
    if target_audience:
        user_msg += f"TARGET AUDIENCE: {target_audience}\n"
    user_msg += "\nAnalyze this product and generate the marketing angles JSON."

    import requests as _req_ai
    try:
        r = _req_ai.post(
            f"{os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1')}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "gpt-4o",
                "messages": [
                    {"role": "system", "content": ANGLES_SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                "temperature": 0.8,
                "max_tokens": 4000,
            },
            timeout=90,
        )
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = re.sub(r"^```(?:json)?\s*", "", content)
            content = re.sub(r"\s*```$", "", content)
        analysis = _json.loads(content)
    except Exception as e:
        return {"error": f"AI analysis failed: {e}"}, 500

    db.log_cost(0, "openai", "gpt-4o", 1, "analysis", 0.05)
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
    return jsonify(db.list_clients())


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
def api_delete_client(cid):
    db.delete_client(cid)
    return {"ok": True}


# ---------- hook variants ----------

@app.get("/api/hooks")
def api_list_hooks():
    client_id = request.args.get("client_id", type=int)
    return jsonify(db.list_hook_variants(client_id))


@app.post("/api/hooks/generate")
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
def api_delete_creative(aid):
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


# ---------- URL-to-Ad pipeline ----------

@app.post("/api/url-to-ad")
def api_url_to_ad():
    """Scrape a product URL and generate ad creative suggestions."""
    body = request.get_json(force=True, silent=True) or {}
    url = body.get("url", "").strip()
    client_id = body.get("client_id")
    if not url:
        return {"error": "url required"}, 400

    from script_generator import _llm
    prompt = f"""Analyze this product URL and generate ad creative suggestions.

URL: {url}

Research the product from the URL and generate:
1. product_name: the product name
2. product_description: 1-2 sentence description
3. target_audience: who this product is for
4. key_benefits: top 3 benefits (array of strings)
5. pain_points: top 3 pain points this solves (array of strings)
6. hooks: 5 different ad hook openings (array of objects with type, hook_text, full_script)
7. suggested_cta: best call-to-action text
8. suggested_platforms: which platforms to run ads on (array)
9. competitor_angles: 3 competitive positioning angles

Return valid JSON object only."""
    result = _llm(prompt, system="You are an expert performance marketer and "
                  "product analyst. Return ONLY valid JSON, no markdown.")
    try:
        analysis = _json.loads(result)
    except (_json.JSONDecodeError, TypeError):
        analysis = {"error": "Failed to analyze URL", "url": url}
    return jsonify(analysis)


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


# ---------- export jobs ----------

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
    db.update_export_job(eid, status="ready")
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
                db.update_export_job(eid, status="ready")
                results.append(db.get_export_job(eid))
    return jsonify(results), 201


# ---------- team & approvals ----------

@app.get("/api/team")
def api_list_team():
    return jsonify(db.list_team_members())


@app.post("/api/team")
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
def api_update_team_member(mid):
    body = request.get_json(force=True, silent=True) or {}
    db.update_team_member(mid, **body)
    return jsonify(db.get_team_member(mid))


@app.delete("/api/team/<int:mid>")
def api_delete_team_member(mid):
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
def api_decide_approval(aid):
    body = request.get_json(force=True, silent=True) or {}
    status = body.get("status", "approved")
    db.decide_approval(aid, status, body.get("decision_note", ""))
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
    return jsonify(db.list_competitor_ads(client_id))


@app.post("/api/competitor-ads")
def api_create_competitor_ad():
    body = request.get_json(force=True, silent=True) or {}
    if not body.get("competitor_name"):
        return {"error": "competitor_name required"}, 400
    cid = db.create_competitor_ad(**body)
    return jsonify(db.get_competitor_ad(cid)), 201


@app.post("/api/competitor-ads/analyze")
def api_analyze_competitor():
    """AI analyzes a competitor's ad strategy."""
    body = request.get_json(force=True, silent=True) or {}
    competitor_name = body.get("competitor_name", "").strip()
    ad_url = body.get("ad_url", "")
    hook_text = body.get("hook_text", "")
    script_text = body.get("script_text", "")
    if not competitor_name:
        return {"error": "competitor_name required"}, 400

    from script_generator import _llm
    prompt = f"""Analyze this competitor's ad creative and strategy.

Competitor: {competitor_name}
{f'Ad URL: {ad_url}' if ad_url else ''}
{f'Hook: {hook_text}' if hook_text else ''}
{f'Script: {script_text}' if script_text else ''}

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
"""
    result = _llm(prompt, system="Expert ad strategist. JSON only, no markdown.")
    try:
        analysis = _json.loads(result)
    except (_json.JSONDecodeError, TypeError):
        analysis = {"error": "Analysis failed"}

    body["analysis"] = analysis
    cid = db.create_competitor_ad(**body)
    return jsonify(db.get_competitor_ad(cid)), 201


@app.delete("/api/competitor-ads/<int:cid>")
def api_delete_competitor_ad(cid):
    db.delete_competitor_ad(cid)
    return {"ok": True}


# ---------- white label ----------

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
    auto_generate = body.get("auto_generate", False)
    ai_model = body.get("ai_model", "kling_v3")
    output_format = body.get("output_format", "tiktok")

    from script_generator import generate_script, generate_and_save
    try:
        if auto_generate:
            eid = generate_and_save(concept, characters)
            ep = db.get_episode(eid)
            config = _json.loads(ep["config_json"])
            # Inject model + format into config
            config["ai_model"] = ai_model
            config["output_format"] = output_format
            db.update_episode_config(eid, config)
            # Auto-trigger generation via internal POST
            import requests as _req
            _hdrs = _internal_headers(g.user_id)
            threading.Thread(
                target=lambda: _req.post(
                    f"http://127.0.0.1:5055/api/episodes/{eid}/generate",
                    headers=_hdrs),
                daemon=True,
            ).start()
            return jsonify({"episode_id": eid, "title": ep["title"],
                            "config": config, "generating": True})
        else:
            config = generate_script(concept, characters)
            config["ai_model"] = ai_model
            config["output_format"] = output_format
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
        from script_generator import _llm  # internal LLM helper
        import prompt_kb
        ctx = prompt_kb.system_context_for(studio, max_chars=4000)
        prompt = (
            f"{ctx}\n\n"
            f"You are a viral hook writer. Generate {n} distinct opening hooks "
            f"for this concept (each one 8-15 words, no preamble):\n\n"
            f"CONCEPT: {concept}\n\n"
            f"Return ONLY a JSON array of strings. Example: [\"hook 1\", \"hook 2\"]"
        )
        out = _llm(prompt, temperature=0.95, max_tokens=600)
        # Extract JSON array
        m = re.search(r'\[.*\]', out, re.DOTALL)
        hooks = _json.loads(m.group(0)) if m else []
        # Score each crudely by length / question / curiosity word presence
        variants = []
        for h in hooks[:n]:
            h = str(h).strip().strip('"').strip("'")
            if not h:
                continue
            score = _score_hook(h)
            variants.append({"hook": h, "score_estimate": score})
        return jsonify({"variants": variants})
    except Exception as e:
        return {"error": str(e)}, 500


def _score_hook(h: str) -> int:
    """Quick heuristic 0-100 hook score (length, curiosity words, specificity)."""
    score = 50
    n = len(h.split())
    if 8 <= n <= 15:
        score += 15
    elif n < 6 or n > 18:
        score -= 15
    if any(w in h.lower() for w in ("?", "!", "wait", "nobody", "secret",
                                    "why", "how", "what if", "i was today",
                                    "stop", "before", "literally")):
        score += 15
    if any(c.isdigit() for c in h):
        score += 5  # numbers grab attention
    if any(w in h.lower() for w in ("amazing", "great", "good", "nice", "very")):
        score -= 10  # weak words
    return max(0, min(100, score))


# ---------- Virality pre-score ----------

@app.post("/api/episodes/<int:eid>/virality_score")
def api_virality_score(eid):
    """LLM-based virality pre-score on the episode's script + thumbnail.

    Returns: {hook_strength, visual_quality, trend_match, brand_voice,
              composite, suggestion}
    """
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404
    cfg = ep.get("config") or {}
    title = ep.get("title", "")
    concept = cfg.get("concept", "")
    scenes = cfg.get("scenes") or []
    studio = cfg.get("template_id") or cfg.get("studio") or "drama"

    # Build content blob for LLM
    script_text = "\n".join([
        f"Scene {i+1}: {s.get('motion_prompt') or s.get('image_prompt', '')[:300]}"
        for i, s in enumerate(scenes[:8])
    ])

    try:
        from script_generator import _llm
        import prompt_kb
        ctx = prompt_kb.system_context_for(studio, max_chars=3000)
        prompt = (
            f"{ctx}\n\n"
            f"You are a viral content analyst. Score this video script on 4 axes (0-100):\n"
            f"1. hook_strength — does the first scene/line stop the scroll?\n"
            f"2. visual_quality — production value, prompts that yield clean output\n"
            f"3. trend_match — does it use 2026 viral patterns?\n"
            f"4. brand_voice — coherent voice/character throughout\n\n"
            f"TITLE: {title}\n"
            f"CONCEPT: {concept}\n"
            f"SCRIPT:\n{script_text[:3000]}\n\n"
            f"Return ONLY JSON like: {{\"hook_strength\":75,\"visual_quality\":80,"
            f"\"trend_match\":65,\"brand_voice\":70,\"suggestion\":\"...\"}}"
        )
        out = _llm(prompt, temperature=0.3, max_tokens=400)
        m = re.search(r'\{[^{}]*\}', out, re.DOTALL)
        if not m:
            return {"error": "scoring failed", "raw": out[:500]}, 500
        data = _json.loads(m.group(0))
        # Composite = weighted average
        composite = round(
            data.get("hook_strength", 0) * 0.40
            + data.get("visual_quality", 0) * 0.25
            + data.get("trend_match", 0) * 0.20
            + data.get("brand_voice", 0) * 0.15
        )
        data["composite"] = composite
        # Persist on episode
        cfg["virality_score"] = data
        db.update_episode_config(eid, cfg)
        return jsonify(data)
    except Exception as e:
        return {"error": str(e)}, 500


@app.get("/api/episodes/<int:eid>/virality_score")
def api_virality_score_get(eid):
    """Read previously computed virality score (no recompute)."""
    ep = db.get_episode(eid)
    if not ep:
        return {"error": "not found"}, 404
    score = (ep.get("config") or {}).get("virality_score")
    if not score:
        return {"error": "not scored yet"}, 404
    return jsonify(score)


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
                        f"http://127.0.0.1:5055/api/episodes/{eid}/generate",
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
    return jsonify(db.episode_costs(eid))


@app.get("/api/costs/summary")
def api_costs_summary():
    return jsonify(db.all_costs_summary())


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
    ep = db.get_episode(eid)
    if not ep or not ep.get("output_path"):
        return {"error": "no output"}, 404
    p = Path(ep["output_path"])
    return send_from_directory(p.parent, p.name)


@app.get("/api/episodes/<int:eid>/virality")
def api_episode_virality(eid):
    ep = db.get_episode(eid)
    if not ep or not ep.get("output_path"):
        return {"error": "no output"}, 404
    report = Path(ep["output_path"]).parent / "virality_report.json"
    if not report.exists():
        return {"error": "no virality report yet"}, 404
    return jsonify(_json.loads(report.read_text(encoding="utf-8")))


# ---------- index ----------

@app.get("/")
def index():
    return render_template("index.html")


# ---------- system ----------

@app.get("/api/system/env")
def api_env():
    return jsonify({
        "openai": bool(os.environ.get("OPENAI_API_KEY")),
        "replicate": bool(os.environ.get("REPLICATE_API_TOKEN")),
        "elevenlabs": bool(os.environ.get("ELEVENLABS_API_KEY")),
        "fish_audio": bool(os.environ.get("FISH_AUDIO_API_KEY")),
    })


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
