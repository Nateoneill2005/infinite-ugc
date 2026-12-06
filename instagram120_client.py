"""Instagram reel/post download via RapidAPI instagram120 (primary for Clone Reel).

Docs: https://rapidapi.com/3205/api/instagram120
Endpoints used:
  - POST /api/instagram/links — video download links from post/reel URL
  - POST /api/instagram/mediaByShortcode — reel metadata + media by shortcode
"""
from __future__ import annotations

import keys as _byok

import logging
import os
import re
from typing import Any

import requests

logger = logging.getLogger(__name__)

INSTAGRAM120_HOST = (
    os.environ.get("INSTAGRAM120_HOST") or "instagram120.p.rapidapi.com"
).strip()
INSTAGRAM120_BASE = (
    os.environ.get("INSTAGRAM120_BASE_URL") or f"https://{INSTAGRAM120_HOST}"
).rstrip("/")
INSTAGRAM120_TIMEOUT_S = int(os.environ.get("INSTAGRAM120_TIMEOUT_S", "45"))

_ENABLED_RAW = (os.environ.get("INSTAGRAM120_ENABLED") or "true").strip().lower()
INSTAGRAM120_ENABLED = _ENABLED_RAW in ("1", "true", "yes", "on")

_VIDEO_URL_KEYS = (
    "video_url",
    "videoUrl",
    "download_url",
    "downloadUrl",
    "download_link",
    "downloadLink",
    "url",
    "playback_url",
    "playbackUrl",
    "mp4",
    "mp4_url",
    "mp4Url",
)
_HLS_URL_KEYS = ("hls_url", "hlsUrl", "hls", "m3u8_url", "m3u8")


def _rapidapi_key() -> str:
    return (
        (os.environ.get("INSTAGRAM120_RAPIDAPI_KEY") or "").strip()
        or (_byok.get("RAPIDAPI_KEY") or "").strip()
    )


def instagram120_available() -> bool:
    """True when RapidAPI key is set and instagram120 is not explicitly disabled."""
    return INSTAGRAM120_ENABLED and bool(_rapidapi_key())


def _rapidapi_headers() -> dict[str, str]:
    return {
        "X-RapidAPI-Key": _rapidapi_key(),
        "X-RapidAPI-Host": INSTAGRAM120_HOST,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _is_http_url(val: Any) -> bool:
    return isinstance(val, str) and val.startswith("http")


def _unescape_url(url: str) -> str:
    return (
        (url or "")
        .replace("\\u0026", "&")
        .replace("\\/", "/")
        .replace("\\u003d", "=")
        .strip()
    )


def _collect_video_urls(obj: Any, *, out: list[str], seen: set[str]) -> None:
    """Walk API JSON and collect candidate MP4/CDN URLs (prefer video over HLS)."""
    if obj is None:
        return
    if isinstance(obj, str):
        u = _unescape_url(obj)
        if not _is_http_url(u) or u in seen:
            return
        low = u.lower()
        if any(
            token in low
            for token in (
                ".mp4",
                "cdninstagram",
                "fbcdn.net",
                "/video/",
                "video_dash",
            )
        ):
            seen.add(u)
            out.append(u)
        elif ".m3u8" in low or "hls" in low:
            seen.add(u)
            out.append(u)
        return
    if isinstance(obj, dict):
        for key in _VIDEO_URL_KEYS:
            val = obj.get(key)
            if _is_http_url(val):
                u = _unescape_url(val)
                if u not in seen:
                    seen.add(u)
                    out.append(u)
        downloads = obj.get("downloads")
        if isinstance(downloads, list):
            for item in downloads:
                if not isinstance(item, dict):
                    continue
                if str(item.get("type") or "").lower() in ("video", "reel", "clips"):
                    u = item.get("url")
                    if _is_http_url(u):
                        u = _unescape_url(u)
                        if u not in seen:
                            seen.add(u)
                            out.append(u)
        links = obj.get("links")
        if isinstance(links, list):
            for item in links:
                if isinstance(item, dict):
                    u = item.get("url")
                    if _is_http_url(u):
                        u = _unescape_url(u)
                        if u not in seen:
                            seen.add(u)
                            out.append(u)
                elif _is_http_url(item):
                    u = _unescape_url(item)
                    if u not in seen:
                        seen.add(u)
                        out.append(u)
        urls = obj.get("urls")
        if isinstance(urls, list):
            for item in urls:
                if isinstance(item, dict):
                    u = item.get("url")
                    if _is_http_url(u):
                        u = _unescape_url(u)
                        if u not in seen:
                            seen.add(u)
                            out.append(u)
        for key in (
            "data",
            "result",
            "media",
            "item",
            "items",
            "video",
            "videos",
            "media_list",
            "urls",
        ):
            if key in obj:
                _collect_video_urls(obj[key], out=out, seen=seen)
        for val in obj.values():
            if isinstance(val, (dict, list)):
                _collect_video_urls(val, out=out, seen=seen)
        return
    if isinstance(obj, list):
        for entry in obj:
            _collect_video_urls(entry, out=out, seen=seen)


def _pick_best_video_url(urls: list[str]) -> str | None:
    if not urls:
        return None
    mp4 = [u for u in urls if ".mp4" in u.lower() or "cdninstagram" in u.lower()]
    if mp4:
        return mp4[0]
    non_hls = [u for u in urls if ".m3u8" not in u.lower()]
    return (non_hls or urls)[0]


def _extract_metadata(payload: dict[str, Any]) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    nested = payload.get("meta")
    if isinstance(nested, dict):
        meta.update(_extract_metadata(nested))
    for key in ("caption", "title", "description", "text"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            meta["caption"] = val.strip()[:4000]
            break
    for key in ("username", "author", "owner_username", "user"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            meta["author"] = val.strip().lstrip("@")[:128]
            break
        if isinstance(val, dict):
            uname = val.get("username") or val.get("user_name")
            if isinstance(uname, str) and uname.strip():
                meta["author"] = uname.strip().lstrip("@")[:128]
                break
    return meta


def _shortcode_from_url(source_url: str) -> str | None:
    m = re.search(r"/(?:reels?|p|tv)/([^/?#]+)", source_url or "", re.I)
    return m.group(1) if m else None


def _api_error_message(resp: requests.Response) -> str:
    try:
        body = resp.json()
        if isinstance(body, dict):
            for key in ("message", "error", "detail", "status"):
                val = body.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()[:300]
    except Exception:
        pass
    text = (resp.text or "").strip()
    if text and len(text) < 300:
        return text
    return f"HTTP {resp.status_code}"


def _instagram120_post(path: str, body: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    if not instagram120_available():
        return None, "instagram120 not configured (set RAPIDAPI_KEY)"
    url = f"{INSTAGRAM120_BASE}{path}"
    try:
        resp = requests.post(
            url,
            headers=_rapidapi_headers(),
            json=body,
            timeout=INSTAGRAM120_TIMEOUT_S,
        )
    except requests.Timeout:
        return None, "instagram120 request timed out"
    except requests.RequestException as exc:
        return None, f"instagram120 request failed: {exc}"

    if resp.status_code == 429:
        return None, "instagram120 rate limit (429)"
    if resp.status_code == 404:
        return None, "instagram120 post not found (404)"
    if resp.status_code >= 400:
        return None, f"instagram120 API error: {_api_error_message(resp)}"

    try:
        data = resp.json()
    except ValueError:
        return None, "instagram120 returned non-JSON response"

    if isinstance(data, list):
        # instagram120 /links often returns [{ "urls": [...], "meta": {...} }, ...]
        data = {"items": data}
    elif not isinstance(data, dict):
        return None, "instagram120 unexpected response shape"
    if data.get("error") and isinstance(data["error"], str):
        return None, data["error"][:300]
    status = str(data.get("status") or "").lower()
    if status in ("error", "failed"):
        msg = data.get("message") or data.get("error") or "instagram120 request failed"
        return None, str(msg)[:300]
    return data, ""


def resolve_instagram120_media(
    source_url: str,
) -> tuple[str | None, dict[str, Any], str]:
    """
    Resolve direct video URL + metadata from instagram120.

    Returns (video_url, metadata, error_message).
    """
    url = (source_url or "").strip()
    if not url:
        return None, {}, "empty URL"

    shortcode = _shortcode_from_url(url)
    urls: list[str] = []
    seen: set[str] = set()
    meta: dict[str, Any] = {}

    err = ""

    data, link_err = _instagram120_post("/api/instagram/links", {"url": url})
    if data:
        _collect_video_urls(data, out=urls, seen=seen)
        meta.update(_extract_metadata(data))
        items = data.get("items")
        if isinstance(items, list):
            for entry in items:
                if isinstance(entry, dict):
                    meta.update(_extract_metadata(entry))
    else:
        err = link_err
        if link_err and "not configured" in link_err:
            return None, {}, link_err

    # Fallback: mediaByShortcode when links did not yield a URL
    if not urls and shortcode:
        data, sc_err = _instagram120_post(
            "/api/instagram/mediaByShortcode",
            {"shortcode": shortcode},
        )
        if data:
            _collect_video_urls(data, out=urls, seen=seen)
            meta.update(_extract_metadata(data))
            err = ""
        else:
            err = sc_err or err

    video_url = _pick_best_video_url(urls)
    if video_url:
        return video_url, meta, ""

    return None, meta, err or "instagram120 returned no video URL"


def _download_video_bytes(
    video_url: str,
    *,
    max_bytes: int,
) -> tuple[bytes, str] | tuple[None, str]:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.instagram.com/",
        "Accept": "*/*",
    }
    try:
        resp = requests.get(
            video_url,
            headers=headers,
            timeout=INSTAGRAM120_TIMEOUT_S,
            stream=True,
        )
    except requests.RequestException as exc:
        return None, f"instagram120 CDN download failed: {exc}"

    if resp.status_code != 200:
        return None, f"instagram120 CDN download HTTP {resp.status_code}"

    chunks: list[bytes] = []
    size = 0
    for chunk in resp.iter_content(chunk_size=65536):
        if not chunk:
            continue
        size += len(chunk)
        if size > max_bytes:
            return None, f"Video exceeds {max_bytes // (1024 * 1024)}MB limit"
        chunks.append(chunk)

    data = b"".join(chunks)
    if len(data) < 1024:
        return None, "instagram120 downloaded file too small"

    ctype = (resp.headers.get("Content-Type") or "video/mp4").split(";")[0].strip()
    if not ctype.startswith("video/"):
        ctype = "video/mp4"
    return data, ctype


def download_reel_bytes_via_instagram120(
    source_url: str,
    *,
    max_bytes: int = 24 * 1024 * 1024,
) -> tuple[bytes, str] | tuple[None, str]:
    """
    Download Instagram reel bytes via RapidAPI instagram120.

    Returns (bytes, mime) on success or (None, error) on failure.
    """
    video_url, _meta, err = resolve_instagram120_media(source_url)
    if not video_url:
        return None, err or "instagram120 could not resolve video URL"

    # HLS: optional converter endpoint (GET) when only m3u8 is available
    if ".m3u8" in video_url.lower():
        converted, conv_err = _try_hls_to_mp4(video_url)
        if converted:
            video_url = converted
        elif conv_err:
            return None, conv_err

    return _download_video_bytes(video_url, max_bytes=max_bytes)


def _try_hls_to_mp4(hls_url: str) -> tuple[str | None, str]:
    """Call instagram120 HLS converter when links return m3u8 only."""
    if not instagram120_available():
        return None, ""
    try:
        resp = requests.get(
            f"{INSTAGRAM120_BASE}/api/instagram/hls",
            headers=_rapidapi_headers(),
            params={"url": hls_url},
            timeout=INSTAGRAM120_TIMEOUT_S,
        )
    except requests.RequestException:
        return None, "instagram120 HLS conversion failed"
    if resp.status_code >= 400:
        return None, "instagram120 HLS conversion failed"
    try:
        data = resp.json()
    except ValueError:
        return None, "instagram120 HLS returned non-JSON"
    if isinstance(data, dict):
        urls: list[str] = []
        seen: set[str] = set()
        _collect_video_urls(data, out=urls, seen=seen)
        mp4 = _pick_best_video_url(urls)
        if mp4 and ".m3u8" not in mp4.lower():
            return mp4, ""
    return None, "instagram120 returned HLS only; MP4 conversion unavailable"
