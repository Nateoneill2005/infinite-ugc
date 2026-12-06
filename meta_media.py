"""Cache and proxy Meta Ad Library creative URLs for reliable browser previews."""
from __future__ import annotations

import hashlib
import logging
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import requests

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent
_DATA_DIR = os.environ.get("DATA_DIR") or str(ROOT / "data")
DATA_DIR = Path(_DATA_DIR) if Path(_DATA_DIR).is_absolute() else (ROOT / _DATA_DIR).resolve()
META_MEDIA_CACHE_DIR = DATA_DIR / "uploads" / "meta_ad_media"
META_MEDIA_CACHE_DIR.mkdir(parents=True, exist_ok=True)

_ALLOWED_MEDIA_HOSTS = (
    "fbcdn.net",
    "facebook.com",
    "fb.com",
    "fbsbx.com",
    "instagram.com",
    "cdninstagram.com",
)
_SAFE_AD_ID = re.compile(r"[^a-zA-Z0-9._-]+")


def _safe_ad_id(ad_id: str) -> str:
    cleaned = _SAFE_AD_ID.sub("_", (ad_id or "unknown").strip())[:96]
    return cleaned or "unknown"


def _is_allowed_media_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return False
    if not host:
        return False
    return any(host == h or host.endswith(f".{h}") for h in _ALLOWED_MEDIA_HOSTS)


def cache_path_for_ad(ad_id: str) -> Path:
    return META_MEDIA_CACHE_DIR / f"{_safe_ad_id(ad_id)}.jpg"


def cache_remote_media(url: str, ad_id: str, *, session: Any | None = None) -> Path | None:
    """Download remote creative to local cache. Returns path on success."""
    if not url or not _is_allowed_media_url(url):
        return None
    dest = cache_path_for_ad(ad_id)
    if dest.is_file() and dest.stat().st_size > 512:
        return dest
    try:
        from meta_ad_library_scraper import META_TIMEOUT_S, _build_session, _session_get

        sess = session or _build_session()
        resp = _session_get(
            sess,
            url,
            timeout=META_TIMEOUT_S,
            headers={
                "Accept": "image/*,video/*,*/*",
                "Referer": "https://www.facebook.com/ads/library/",
            },
            stream=True,
        )
    except Exception as exc:
        logger.debug("meta media cache download failed ad=%s: %s", ad_id, exc)
        return None
    if resp.status_code != 200:
        return None
    ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if ctype.startswith("video/"):
        # Browsers need a poster frame; keep remote URL for video, skip video file cache.
        return None
    data = resp.content
    if len(data) < 256:
        return None
    dest.write_bytes(data)
    return dest


def competitor_media_api_path(ad_id: str, remote_url: str | None = None) -> str:
    """Relative API path for <img src> (pair with withAccessToken in frontend)."""
    base = f"/api/competitor-ads/media/{quote(_safe_ad_id(ad_id), safe='')}"
    if remote_url and _is_allowed_media_url(remote_url):
        return f"{base}?url={quote(remote_url, safe='')}"
    return base


def proxy_meta_media_response(ad_id: str, remote_url: str | None = None) -> tuple[Any, int]:
    """Flask-compatible return: (response, status)."""
    from flask import Response, send_file

    cached = cache_path_for_ad(ad_id)
    if cached.is_file() and cached.stat().st_size > 256:
        return send_file(cached, mimetype="image/jpeg", max_age=86400), 200

    url = (remote_url or "").strip()
    if url and _is_allowed_media_url(url):
        path = cache_remote_media(url, ad_id)
        if path and path.is_file():
            return send_file(path, mimetype="image/jpeg", max_age=86400), 200
        try:
            from meta_ad_library_scraper import META_TIMEOUT_S, _build_session, _session_get

            sess = _build_session()
            resp = _session_get(
                sess,
                url,
                timeout=META_TIMEOUT_S,
                headers={
                    "Accept": "image/*,*/*",
                    "Referer": "https://www.facebook.com/ads/library/",
                },
                stream=True,
            )
            if resp.status_code == 200 and resp.content:
                ctype = (resp.headers.get("Content-Type") or "image/jpeg").split(";")[0]
                return Response(resp.content, mimetype=ctype, max_age=3600), 200
        except Exception as exc:
            logger.debug("meta media proxy stream failed ad=%s: %s", ad_id, exc)

    from flask import jsonify

    return jsonify({"error": "media not available"}), 404


def prepare_meta_preview_url(
    ad_id: str,
    *,
    thumbnail_url: str | None = None,
    media_url: str | None = None,
    cache: bool = True,
) -> str | None:
    """Pick best remote URL, optionally cache, return API path for UI."""
    remote = thumbnail_url or media_url
    if not remote or not str(remote).startswith("http"):
        return None
    if cache:
        try:
            cache_remote_media(str(remote), ad_id)
        except Exception:
            pass
    return competitor_media_api_path(ad_id, str(remote))
