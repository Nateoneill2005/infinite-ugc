"""Meta Ad Library via Apify — optional last-resort when self-hosted scrape fails."""
from __future__ import annotations

import os
import time
from typing import Any

import requests

META_USE_APIFY = os.environ.get("META_USE_APIFY", "false").lower() in (
    "1", "true", "yes",
)
APIFY_TOKEN = (os.environ.get("APIFY_TOKEN") or os.environ.get("APIFY_API_TOKEN") or "").strip()
META_APIFY_ACTOR = (
    os.environ.get("META_APIFY_ACTOR") or "constructive_calm/facebook-ad-library-pro"
).strip()
META_APIFY_TIMEOUT_S = int(os.environ.get("META_APIFY_TIMEOUT_S", "300"))
META_APIFY_POLL_S = float(os.environ.get("META_APIFY_POLL_S", "5"))


def apify_available() -> bool:
    return META_USE_APIFY and bool(APIFY_TOKEN)


def _actor_path(actor: str) -> str:
    """Apify REST API uses username~actor-name."""
    a = actor.strip().lstrip("/")
    if "~" in a:
        return a
    if "/" in a:
        return a.replace("/", "~", 1)
    return a


def _run_actor(input_data: dict[str, Any]) -> list[dict[str, Any]]:
    if not APIFY_TOKEN:
        return []
    actor = _actor_path(META_APIFY_ACTOR)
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

    deadline = time.time() + META_APIFY_TIMEOUT_S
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
                raise RuntimeError(f"Apify run {status}: {data.get('statusMessage', '')}")
            break
        time.sleep(META_APIFY_POLL_S)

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


def _extract_hook(text: str) -> str:
    txt = (text or "").strip()
    if not txt:
        return ""
    line = txt.splitlines()[0].strip()
    if len(line) <= 140:
        return line
    return f"{line[:137].rstrip()}..."


def _apify_row_to_item(row: dict[str, Any], *, topic: str, country: str) -> dict[str, Any] | None:
    ad_id = str(
        row.get("adArchiveId")
        or row.get("ad_archive_id")
        or row.get("adArchiveID")
        or ""
    ).strip()
    if not ad_id:
        return None

    page_name = (row.get("pageName") or row.get("page_name") or "").strip()
    title = (row.get("title") or "").strip()
    body = (row.get("bodyText") or row.get("body_text") or "").strip()
    link_desc = (row.get("linkDescription") or row.get("link_description") or "").strip()
    caption_parts = [p for p in (title, body, link_desc) if p]
    caption = "\n\n".join(caption_parts)

    display = (row.get("displayFormat") or row.get("display_format") or "UNKNOWN").upper()
    content_type = "ad"
    if "VIDEO" in display:
        content_type = "video_ad"
    elif "IMAGE" in display:
        content_type = "image_ad"
    elif "CAROUSEL" in display:
        content_type = "carousel_ad"

    video_url = (
        row.get("videoUrl1")
        or row.get("video_url")
        or row.get("videoUrl")
    )
    if isinstance(video_url, str) and not video_url.startswith("http"):
        video_url = None

    thumbnail = (
        row.get("videoPreviewImageUrl1")
        or row.get("imageUrl1")
        or row.get("image_url")
    )

    source_url = f"https://www.facebook.com/ads/library/?id={ad_id}"
    days_running = row.get("totalActiveTime")
    if isinstance(days_running, (int, float)) and days_running > 0:
        days_running = max(0, int(days_running) // 86400)
    else:
        days_running = row.get("days_running")

    return {
        "platform": "meta",
        "source_url": source_url,
        "author_username": page_name or None,
        "views": 0,
        "likes": 0,
        "comments": 0,
        "shares": 0,
        "saves": 0,
        "engagement_rate": None,
        "caption": caption,
        "hook": _extract_hook(title or body),
        "hashtags": None,
        "transcript": "",
        "content_type": content_type,
        "topic": topic,
        "thumbnail_url": thumbnail,
        "raw": {
            "ad_archive_id": ad_id,
            "page_id": row.get("pageId") or row.get("page_id"),
            "page_name": page_name,
            "headline": title,
            "body_text": body,
            "cta": row.get("ctaText") or row.get("cta_text"),
            "display_format": display,
            "media_url": video_url or thumbnail,
            "video_url": video_url if video_url else None,
            "link_url": row.get("linkUrl") or row.get("link_url"),
            "days_running": days_running,
            "publisher_platforms": row.get("publisherPlatform") or row.get("publisher_platform"),
            "is_active": row.get("isActive"),
            "country": country,
            "ad_snapshot_url": source_url,
            "source": "meta_apify",
            "apify_actor": META_APIFY_ACTOR,
        },
    }


def scrape_meta_via_apify(
    *,
    keywords: list[str] | None = None,
    page_id: str | None = None,
    country: str = "US",
    per_query_limit: int = 10,
    media_type: str = "video",
) -> tuple[list[dict[str, Any]], list[str]]:
    """Returns (items, errors)."""
    if not apify_available():
        return [], ["APIFY_TOKEN not set"]

    keywords = [str(k).strip() for k in (keywords or []) if str(k).strip()]
    country = (country or "US").upper()
    limit = max(1, min(int(per_query_limit or 10), 50))
    media_map = {
        "video": "video",
        "image": "image",
        "all": "all",
    }
    apify_media = media_map.get((media_type or "all").lower(), "all")

    all_items: list[dict[str, Any]] = []
    errors: list[str] = []
    dedupe: set[str] = set()

    def _ingest(rows: list[dict[str, Any]], topic: str) -> None:
        for row in rows:
            item = _apify_row_to_item(row, topic=topic, country=country)
            if not item:
                continue
            aid = str((item.get("raw") or {}).get("ad_archive_id") or "")
            if aid in dedupe:
                continue
            dedupe.add(aid)
            all_items.append(item)

    try:
        if page_id:
            url = (
                "https://www.facebook.com/ads/library/"
                f"?active_status=active&ad_type=all&country={country}"
                f"&search_type=page&view_all_page_id={page_id}&media_type={apify_media}"
            )
            inp: dict[str, Any] = {
                "urls": [url],
                "limitPerSource": limit,
                "count": limit,
                "activeStatus": "active",
                "mediaType": apify_media,
                "enableCheckpoint": True,
                "proxyConfiguration": {
                    "useApifyProxy": True,
                    "apifyProxyGroups": ["RESIDENTIAL"],
                },
            }
            rows = _run_actor(inp)
            _ingest(rows, page_id)

        for keyword in keywords:
            inp = {
                "keyword": keyword,
                "country": country,
                "limitPerSource": limit,
                "count": limit,
                "activeStatus": "active",
                "mediaType": apify_media,
                "enableCheckpoint": True,
                "proxyConfiguration": {
                    "useApifyProxy": True,
                    "apifyProxyGroups": ["RESIDENTIAL"],
                },
            }
            rows = _run_actor(inp)
            _ingest(rows, keyword)
    except Exception as exc:
        errors.append(f"apify:{exc}")

    return all_items, errors
