"""File storage abstraction — local filesystem or Supabase Storage.

When SUPABASE_URL + SUPABASE_SERVICE_KEY are set, files go to Supabase Storage.
Otherwise, uses local filesystem (data/ directory).
"""
from __future__ import annotations

import logging
import mimetypes
import os
import re
from pathlib import Path

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_KEY")
_USE_SUPABASE = bool(SUPABASE_URL and SUPABASE_SERVICE_KEY)

ROOT = Path(__file__).parent
LOCAL_DATA = ROOT / "data"

# Bucket names in Supabase Storage
BUCKET_UPLOADS = "uploads"
BUCKET_OUTPUT = "output"
BUCKET_AVATARS = "avatars"
VOICES_PREFIX = "voices"

_client = None


def _get_client():
    """Lazy-init Supabase client."""
    global _client
    if _client is None:
        from supabase import create_client
        _client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
    return _client


def init_storage() -> None:
    """Create Supabase storage buckets if they don't exist."""
    if not _USE_SUPABASE:
        for d in (LOCAL_DATA / "uploads", LOCAL_DATA / "output", LOCAL_DATA / "avatars"):
            d.mkdir(parents=True, exist_ok=True)
        return

    client = _get_client()
    existing = {b.name for b in client.storage.list_buckets()}
    for bucket in (BUCKET_UPLOADS, BUCKET_OUTPUT, BUCKET_AVATARS):
        if bucket not in existing:
            client.storage.create_bucket(bucket, options={"public": True})


def upload_file(bucket: str, path: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    """Upload a file. Returns the public URL (Supabase) or local path (filesystem).

    Args:
        bucket: One of 'uploads', 'output', 'avatars'
        path: Relative path within bucket (e.g. 'user_1/avatar.png')
        data: File bytes
        content_type: MIME type
    """
    if not _USE_SUPABASE:
        local_path = LOCAL_DATA / bucket / path
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(data)
        return str(local_path)

    client = _get_client()
    client.storage.from_(bucket).upload(
        path, data,
        file_options={"content-type": content_type, "upsert": "true"}
    )
    return get_public_url(bucket, path)


def get_public_url(bucket: str, path: str) -> str:
    """Get public URL for a file in Supabase Storage."""
    if not _USE_SUPABASE:
        return f"/data/{bucket}/{path}"
    return f"{SUPABASE_URL}/storage/v1/object/public/{bucket}/{path}"


def episode_output_candidate_urls(episode_id: int) -> list[str]:
    """Standard Supabase paths for rendered episode MP4s (Railway disk is ephemeral)."""
    if not _USE_SUPABASE or episode_id <= 0:
        return []
    base = f"episodes/{int(episode_id)}"
    return [
        get_public_url(BUCKET_OUTPUT, f"{base}/final.mp4"),
        get_public_url(BUCKET_OUTPUT, f"{base}/stitched.mp4"),
        get_public_url(BUCKET_OUTPUT, f"{base}/final_recovered.mp4"),
    ]


def delete_file(bucket: str, path: str) -> None:
    """Delete a file from storage."""
    if not _USE_SUPABASE:
        local_path = LOCAL_DATA / bucket / path
        if local_path.exists():
            local_path.unlink()
        return

    client = _get_client()
    client.storage.from_(bucket).remove([path])


def download_file(bucket: str, path: str) -> bytes | None:
    """Download file bytes from storage."""
    if not _USE_SUPABASE:
        local_path = LOCAL_DATA / bucket / path
        if local_path.exists():
            return local_path.read_bytes()
        return None

    try:
        return _get_client().storage.from_(bucket).download(path)
    except Exception:
        return None


def ensure_local_data_file(file_path: str) -> Path | None:
    """Rehydrate a repo-relative path (e.g. data/uploads/library/x.png) from Supabase uploads."""
    fp = (file_path or "").replace("\\", "/").strip()
    if not fp or ".." in fp:
        return None
    root = Path(__file__).parent
    local_path = (root / fp).resolve()
    try:
        local_path.relative_to(root.resolve())
    except ValueError:
        return None
    if local_path.is_file():
        return local_path
    if not _USE_SUPABASE:
        return None
    prefix = "data/uploads/"
    if not fp.startswith(prefix):
        return None
    storage_key = fp[len(prefix):]
    data = download_file(BUCKET_UPLOADS, storage_key)
    if not data:
        return None
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_bytes(data)
    logging.getLogger("drama_studio").info(
        "storage.upload_rehydrated key=%s path=%s", storage_key, local_path,
    )
    return local_path


def ensure_local_avatar(filename: str, *, subdir: str = "") -> Path | None:
    """Ensure avatar exists under data/avatars[/subdir]; download from Supabase if missing.

    Railway (and similar) ephemeral disks lose data/avatars on redeploy; uploads already
    persist to Supabase BUCKET_AVATARS. User avatars use key ``{filename}``; built-ins use
    ``builtin/{filename}``.
    """
    safe = Path(filename).name
    if safe != filename or ".." in filename or not safe:
        return None
    sub = (subdir or "").strip().strip("/").replace("\\", "/")
    local_dir = LOCAL_DATA / "avatars" / sub if sub else LOCAL_DATA / "avatars"
    local_path = local_dir / safe
    if local_path.is_file():
        return local_path
    if not _USE_SUPABASE:
        return None
    storage_key = f"{sub}/{safe}" if sub else safe
    data = download_file(BUCKET_AVATARS, storage_key)
    if not data:
        return None
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_bytes(data)
    logging.getLogger("drama_studio").info(
        "storage.avatar_rehydrated key=%s path=%s", storage_key, local_path,
    )
    return local_path


def use_supabase() -> bool:
    return _USE_SUPABASE


def is_http_url(url: str | None) -> bool:
    u = (url or "").strip()
    return u.startswith("http://") or u.startswith("https://")


def upload_local_file(
    bucket: str,
    local_path: Path,
    key: str | None = None,
    *,
    content_type: str | None = None,
) -> str:
    """Upload a file on disk; returns public https URL (Supabase) or local path."""
    path = Path(local_path)
    if not path.is_file():
        raise FileNotFoundError(str(path))
    storage_key = (key or path.name).replace("\\", "/").lstrip("/")
    mime = content_type
    if not mime:
        mime, _ = mimetypes.guess_type(str(path))
    mime = mime or "application/octet-stream"
    return upload_file(bucket, storage_key, path.read_bytes(), mime)


def _bucket_for_local_path(path: Path) -> tuple[str, str] | None:
    """Map a local data/ path to (bucket, object key) when under known roots."""
    try:
        resolved = path.resolve()
    except OSError:
        return None
    for bucket, subdir in (
        (BUCKET_AVATARS, "avatars"),
        (BUCKET_OUTPUT, "output"),
        (BUCKET_UPLOADS, "uploads"),
    ):
        root = (LOCAL_DATA / subdir).resolve()
        try:
            rel = resolved.relative_to(root)
        except ValueError:
            continue
        key = str(rel).replace("\\", "/")
        if key:
            return bucket, key
    return None


def persist_local_file(
    bucket: str,
    local_path: Path | str,
    key: str | None = None,
    *,
    content_type: str | None = None,
) -> str:
    """Upload a local file to Supabase; return public https URL (or local path in dev)."""
    return upload_local_file(bucket, Path(local_path), key, content_type=content_type)


def ensure_public_url(path_or_url: str | None) -> str:
    """Normalize a path or API URL to a stable https URL for generation APIs.

    - Already https → returned as-is
    - /api/avatars/img/{file} → upload from data/avatars/
    - data/... local paths → upload to matching bucket when Supabase is configured
    """
    raw = (path_or_url or "").strip()
    if not raw:
        raise ValueError("path_or_url is required")
    if is_http_url(raw):
        return raw

    root = Path(__file__).parent
    m_av = re.search(r"/api/avatars/img/([^?\s#]+)", raw)
    if m_av:
        raw = f"data/avatars/{m_av.group(1)}"

    p = Path(raw)
    if not p.is_absolute():
        p = (root / p).resolve()
    if not p.is_file() and m_av:
        alt = ensure_local_avatar(m_av.group(1))
        if alt and alt.is_file():
            p = alt
    if not p.is_file():
        raise FileNotFoundError(f"Media file not found: {p}")

    mapped = _bucket_for_local_path(p)
    if mapped:
        bucket, storage_key = mapped
        if _USE_SUPABASE:
            return upload_local_file(bucket, p, storage_key)
        _log_dev_local_only(p)
        return str(p)

    uploads_root = (LOCAL_DATA / "uploads").resolve()
    try:
        rel = p.resolve().relative_to(uploads_root)
        storage_key = str(rel).replace("\\", "/")
        if _USE_SUPABASE:
            return upload_local_file(BUCKET_UPLOADS, p, storage_key)
        _log_dev_local_only(p)
        return str(p)
    except ValueError:
        pass

    if _USE_SUPABASE:
        storage_key = f"misc/{p.name}"
        return upload_local_file(BUCKET_UPLOADS, p, storage_key)
    _log_dev_local_only(p)
    return str(p)


def voice_storage_key(filename: str) -> str:
    """Object key for voice samples under the uploads bucket."""
    safe = Path(filename).name
    return f"{VOICES_PREFIX}/{safe}"


def _log_dev_local_only(path: Path) -> None:
    logging.getLogger("drama_studio").warning(
        "storage.local_only path=%s (set SUPABASE_URL + SUPABASE_SERVICE_KEY for durable URLs)",
        path,
    )


def public_url_for_local_file(path: Path, *, upload_if_missing: bool = True) -> str | None:
    """Return a stable public https URL for a local file (Supabase only).

    Uploads to the matching bucket when enabled. Used for Atlas reference_images
    and durable episode output paths.
    """
    if not _USE_SUPABASE:
        return None
    p = Path(path)
    if not p.is_file():
        return None
    mapped = _bucket_for_local_path(p)
    if not mapped:
        return None
    bucket, key = mapped
    if upload_if_missing:
        return upload_local_file(bucket, p, key)
    return get_public_url(bucket, key)
