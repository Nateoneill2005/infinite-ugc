"""Instagram reel download via Apify — optional fallback when Railway/datacenter scrape fails.

Uses Apify's residential proxy on Apify's infrastructure (not your Railway IP).
Requires APIFY_TOKEN and INSTAGRAM_DOWNLOAD_VIA_APIFY=true. Consumes Apify credits (~$5/mo free tier).
"""
from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

INSTAGRAM_DOWNLOAD_VIA_APIFY = os.environ.get(
    "INSTAGRAM_DOWNLOAD_VIA_APIFY", "false"
).lower() in ("1", "true", "yes")
APIFY_TOKEN = (os.environ.get("APIFY_TOKEN") or os.environ.get("APIFY_API_TOKEN") or "").strip()
INSTAGRAM_APIFY_ACTOR = (
    os.environ.get("INSTAGRAM_APIFY_ACTOR") or "apify/instagram-api-scraper"
).strip()
INSTAGRAM_APIFY_TIMEOUT_S = int(os.environ.get("INSTAGRAM_APIFY_TIMEOUT_S", "180"))
INSTAGRAM_APIFY_POLL_S = float(os.environ.get("INSTAGRAM_APIFY_POLL_S", "5"))


def instagram_apify_available() -> bool:
    return INSTAGRAM_DOWNLOAD_VIA_APIFY and bool(APIFY_TOKEN)


def _actor_path(actor: str) -> str:
    a = actor.strip().lstrip("/")
    if "~" in a:
        return a
    if "/" in a:
        return a.replace("/", "~", 1)
    return a


def _run_actor(input_data: dict[str, Any]) -> list[dict[str, Any]]:
    if not APIFY_TOKEN:
        return []
    actor = _actor_path(INSTAGRAM_APIFY_ACTOR)
    base = "https://api.apify.com/v2"
    headers = {"Authorization": f"Bearer {APIFY_TOKEN}"}
    start = requests.post(
        f"{base}/acts/{actor}/runs",
        json=input_data,
        headers=headers,
        timeout=60,
    )
    start.raise_for_status()
    run_id = (start.json().get("data") or {}).get("id")
    if not run_id:
        return []

    deadline = time.time() + INSTAGRAM_APIFY_TIMEOUT_S
    dataset_id = None
    while time.time() < deadline:
        poll = requests.get(
            f"{base}/actor-runs/{run_id}",
            headers=headers,
            timeout=30,
        )
        poll.raise_for_status()
        data = poll.json().get("data") or {}
        status = (data.get("status") or "").upper()
        if status in ("SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"):
            dataset_id = data.get("defaultDatasetId")
            if status != "SUCCEEDED":
                raise RuntimeError(
                    f"Apify run {status}: {data.get('statusMessage', '')}"
                )
            break
        time.sleep(INSTAGRAM_APIFY_POLL_S)

    if not dataset_id:
        raise RuntimeError("Apify run timed out waiting for completion")

    items_resp = requests.get(
        f"{base}/datasets/{dataset_id}/items",
        headers=headers,
        params={"clean": "true", "format": "json"},
        timeout=120,
    )
    items_resp.raise_for_status()
    payload = items_resp.json()
    if isinstance(payload, list):
        return payload
    return []


def _video_url_from_row(row: dict[str, Any]) -> str | None:
    """Extract a direct MP4 URL from common Apify Instagram actor output shapes."""
    for key in (
        "videoUrl",
        "video_url",
        "videoUrl1",
        "playbackUrl",
        "playback_url",
    ):
        val = row.get(key)
        if isinstance(val, str) and val.startswith("http"):
            return val

    versions = row.get("video_versions") or row.get("videoVersions")
    if isinstance(versions, list):
        for entry in versions:
            if not isinstance(entry, dict):
                continue
            url = entry.get("url")
            if isinstance(url, str) and url.startswith("http"):
                return url

    nested = row.get("video") or row.get("media")
    if isinstance(nested, dict):
        inner = _video_url_from_row(nested)
        if inner:
            return inner

    return None


def _default_actor_input(reel_url: str) -> dict[str, Any]:
    """Build actor input; override entirely with INSTAGRAM_APIFY_INPUT_JSON if set."""
    custom = (os.environ.get("INSTAGRAM_APIFY_INPUT_JSON") or "").strip()
    if custom:
        data = json.loads(custom)
        if not isinstance(data, dict):
            raise ValueError("INSTAGRAM_APIFY_INPUT_JSON must be a JSON object")
        return data

    actor_lower = INSTAGRAM_APIFY_ACTOR.lower()
    proxy_cfg = {
        "useApifyProxy": True,
        "apifyProxyGroups": ["RESIDENTIAL"],
    }

    if "reels-scraper" in actor_lower or actor_lower.endswith("instagram-reels-scraper"):
        return {
            "reelUrls": [reel_url],
            "proxyConfiguration": proxy_cfg,
        }

    if "ig-reels-scraper" in actor_lower or "hpix" in actor_lower:
        return {
            "post_urls": [reel_url],
            "proxyConfiguration": proxy_cfg,
        }

    # apify/instagram-api-scraper, apify/instagram-scraper, and similar
    return {
        "directUrls": [reel_url],
        "resultsType": "posts",
        "resultsLimit": 1,
        "proxyConfiguration": proxy_cfg,
    }


def fetch_reel_video_url_via_apify(reel_url: str) -> tuple[str | None, str]:
    """Run Apify actor for one reel URL; return (cdn_video_url, error_message)."""
    if not instagram_apify_available():
        return None, "Apify Instagram download disabled (set INSTAGRAM_DOWNLOAD_VIA_APIFY=true and APIFY_TOKEN)"

    reel_url = (reel_url or "").strip()
    if not reel_url:
        return None, "empty URL"

    try:
        inp = _default_actor_input(reel_url)
        rows = _run_actor(inp)
    except json.JSONDecodeError as exc:
        return None, f"invalid INSTAGRAM_APIFY_INPUT_JSON: {exc}"
    except Exception as exc:
        logger.warning("Apify Instagram actor failed: %s", exc)
        return None, str(exc)[:200]

    if not rows:
        return None, "Apify returned no items"

    for row in rows:
        if not isinstance(row, dict):
            continue
        url = _video_url_from_row(row)
        if url:
            return url, ""

    return None, "Apify result had no videoUrl"


def download_reel_bytes_via_apify(
    reel_url: str,
    *,
    max_bytes: int = 24 * 1024 * 1024,
) -> tuple[bytes, str] | tuple[None, str]:
    """Resolve reel on Apify, then fetch MP4 bytes from the CDN URL."""
    from instagram_scraper import _download_ig_cdn_bytes, build_session

    video_url, err = fetch_reel_video_url_via_apify(reel_url)
    if not video_url:
        return None, err or "Apify did not return a video URL"

    session = build_session({})
    downloaded = _download_ig_cdn_bytes(video_url, session, max_bytes=max_bytes)
    if downloaded:
        return downloaded
    return None, "Apify returned a video URL but CDN download failed from Railway"
