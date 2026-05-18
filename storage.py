"""File storage abstraction — local filesystem or Supabase Storage.

When SUPABASE_URL + SUPABASE_SERVICE_KEY are set, files go to Supabase Storage.
Otherwise, uses local filesystem (data/ directory).
"""
from __future__ import annotations

import os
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

    client = _get_client()
    return client.storage.from_(bucket).download(path)
