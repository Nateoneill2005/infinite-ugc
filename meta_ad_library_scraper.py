"""Meta (Facebook) Ad Library scraper for Infinite UGC Content Scraper.

Primary path: Ad Library web API via curl_cffi (Chrome TLS) + optional
``META_AD_LIBRARY_PROXY`` (residential). Handles Meta ``rd_challenge`` /
``__rd_verify`` cookie flow (see yt-dlp #15577).

Fallbacks: Graph ``ads_archive`` when ``META_ACCESS_TOKEN`` is set; Apify only
when ``META_USE_APIFY=true`` and ``APIFY_TOKEN`` are set.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote, urlencode, urljoin, urlparse

import requests

try:
    from curl_cffi import requests as curl_requests
    CURL_CFFI_AVAILABLE = True
except ImportError:
    curl_requests = None  # type: ignore[misc, assignment]
    CURL_CFFI_AVAILABLE = False

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
META_TIMEOUT_S = int(os.environ.get("META_AD_LIBRARY_TIMEOUT_S", "30"))
META_COUNTRY = (os.environ.get("META_AD_LIBRARY_COUNTRY", "US") or "US").upper()
META_GRAPH_VERSION = os.environ.get("META_GRAPH_API_VERSION", "v21.0")
META_RATE_DELAY_S = float(os.environ.get("META_AD_LIBRARY_RATE_LIMIT_S", "1.5"))
META_ACCESS_TOKEN = (os.environ.get("META_ACCESS_TOKEN") or "").strip()
META_PROXY = (os.environ.get("META_AD_LIBRARY_PROXY") or "").strip()
META_PROXIES_RAW = (os.environ.get("META_AD_LIBRARY_PROXIES") or "").strip()
META_CURL_IMPERSONATE = (
    os.environ.get("META_CURL_IMPERSONATE") or "chrome120"
).strip()
META_ENABLED = os.environ.get("META_AD_LIBRARY_ENABLED", "true").lower() in (
    "1", "true", "yes",
)
META_USE_COLLECTOR = os.environ.get("META_USE_COLLECTOR", "true").lower() in (
    "1", "true", "yes",
)

RD_VERIFY_RE = re.compile(
    r'fetch\s*\(\s*["\'](/__rd_verify[^"\']+)["\']',
    re.IGNORECASE,
)
RD_VERIFY_FALLBACK_RE = re.compile(r'(/__rd_verify[^"\'\s<>]+)')

FB_AD_LIBRARY = "https://www.facebook.com/ads/library/"
META_AD_LIBRARY = "https://www.meta.com/ads/library/"
WEB_API_BASES = (
    "https://www.facebook.com/ads/library/api/",
    "https://www.meta.com/ads/library/api/",
)
GRAPH_ADS_ARCHIVE = f"https://graph.facebook.com/{META_GRAPH_VERSION}/ads_archive"

_GRAPH_FIELDS = ",".join([
    "id",
    "ad_creation_time",
    "ad_delivery_start_time",
    "ad_delivery_stop_time",
    "ad_creative_bodies",
    "ad_creative_link_titles",
    "ad_creative_link_descriptions",
    "ad_creative_link_captions",
    "page_id",
    "page_name",
    "publisher_platforms",
    "ad_snapshot_url",
    "languages",
    "bylines",
    "spend",
    "impressions",
    "estimated_audience_size",
    "demographic_distribution",
])


@dataclass
class MetaScrapeResult:
    items: list[dict[str, Any]]
    sources: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    blocked: bool = False


def meta_scraper_enabled() -> bool:
    return META_ENABLED


def _normalize_proxy_url(raw: str) -> str:
    """Normalize proxy env to ``http://user:pass@host:port`` for curl_cffi."""
    s = (raw or "").strip()
    if not s:
        return ""
    if not s.startswith(("http://", "https://")):
        parts = s.split(":")
        if len(parts) == 4 and parts[1].isdigit():
            host, port, user, password = parts
            return f"http://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}"
        return s
    parsed = urlparse(s)
    if parsed.hostname and parsed.port and parsed.username:
        password = parsed.password or ""
        return (
            f"http://{quote(parsed.username, safe='')}:"
            f"{quote(password, safe='')}@{parsed.hostname}:{parsed.port}"
        )
    m = re.match(
        r"https?://([^@]+)@([^@/]+):(\d+)@https?://(.+)",
        s,
        re.IGNORECASE,
    )
    if m:
        password, host, port, user = m.group(1), m.group(2), m.group(3), m.group(4)
        return f"http://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}"
    return s


def _proxy_collector_string(raw: str) -> str | None:
    """Format for meta-ads-collector: ``host:port:user:pass`` (exactly 4 segments)."""
    http_url = _normalize_proxy_url(raw)
    if not http_url:
        return None
    parsed = urlparse(http_url)
    if not (parsed.hostname and parsed.port and parsed.username and parsed.password):
        return None
    return f"{parsed.hostname}:{parsed.port}:{parsed.username}:{parsed.password}"


def _parse_meta_proxy_list() -> list[str]:
    """All configured proxies (4-part or http URL), deduped."""
    seen: set[str] = set()
    out: list[str] = []
    for chunk in re.split(r"[\n,|]+", f"{META_PROXIES_RAW}\n{META_PROXY}"):
        s = chunk.strip()
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(s)
    return out


def _proxy_dict(proxy_raw: str | None = None) -> dict[str, str] | None:
    raw = proxy_raw if proxy_raw is not None else META_PROXY
    url = _normalize_proxy_url(raw)
    if not url:
        return None
    return {"http": url, "https": url}


def _strip_json_guard(text: str) -> str:
    t = (text or "").strip()
    if t.startswith("for (;;);"):
        return t[9:].strip()
    return t


def _extract_hook(text: str) -> str:
    txt = (text or "").strip()
    if not txt:
        return ""
    line = txt.splitlines()[0].strip()
    if len(line) <= 140:
        return line
    return f"{line[:137].rstrip()}..."


def _unix_to_iso(ts: int | float | None) -> str | None:
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError):
        return None


def _days_running(start_ts: int | float | None) -> int | None:
    if not start_ts:
        return None
    try:
        start = int(start_ts)
        now = int(time.time())
        if start > now:
            return 0
        return max(0, (now - start) // 86400)
    except (TypeError, ValueError):
        return None


def _origin_from_url(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _is_challenge_response(resp: Any) -> bool:
    status = getattr(resp, "status_code", 0)
    if status == 403:
        reason = (getattr(resp, "reason", None) or "").lower()
        if "challenge" in reason:
            return True
    text = (getattr(resp, "text", None) or "")[:80000]
    return "executeChallenge" in text or "/__rd_verify" in text


def _extract_rd_verify_path(html: str) -> str | None:
    m = RD_VERIFY_RE.search(html)
    if m:
        return m.group(1)
    m = RD_VERIFY_FALLBACK_RE.search(html)
    return m.group(1) if m else None


def _solve_rd_challenge(session: Any, page_url: str, html: str) -> bool:
    """POST to /__rd_verify* to obtain rd_challenge cookie (yt-dlp #15577)."""
    path = _extract_rd_verify_path(html)
    if not path:
        return False
    origin = _origin_from_url(page_url)
    verify_url = urljoin(origin + "/", path.lstrip("/"))
    headers = {
        "Accept": "*/*",
        "Origin": origin,
        "Referer": page_url,
    }
    try:
        session.post(
            verify_url,
            data=b"",
            timeout=META_TIMEOUT_S,
            headers=headers,
        )
        return True
    except Exception:
        return False


def _session_get(session: Any, url: str, **kwargs: Any) -> Any:
    """GET with automatic Meta rd_challenge verification retry."""
    try:
        resp = session.get(url, **kwargs)
    except Exception as exc:
        err_name = type(exc).__name__
        if "Proxy" in err_name or "proxy" in str(exc).lower():
            raise requests.RequestException(
                f"proxy tunnel failed ({err_name}): {exc}"
            ) from exc
        raise
    if not _is_challenge_response(resp):
        return resp
    html = getattr(resp, "text", None) or ""
    if _solve_rd_challenge(session, url, html):
        return session.get(url, **kwargs)
    return resp


def _build_session(*, proxy_raw: str | None = None) -> Any:
    """Session for Meta web requests (curl_cffi Chrome impersonation when available)."""
    ua = os.environ.get("META_AD_LIBRARY_USER_AGENT", DEFAULT_UA)
    headers = {
        "User-Agent": ua,
        "Accept-Language": "en-US,en;q=0.9",
    }
    proxies = _proxy_dict(proxy_raw)
    if CURL_CFFI_AVAILABLE and curl_requests is not None:
        s = curl_requests.Session(impersonate=META_CURL_IMPERSONATE)
        s.headers.update(headers)
        if proxies:
            s.proxies.update(proxies)
        return s
    s = requests.Session()
    s.headers.update(headers)
    if proxies:
        s.proxies.update(proxies)
    return s


def _library_referer(
    *,
    country: str,
    query: str | None = None,
    page_id: str | None = None,
    search_type: str = "keyword_unordered",
) -> str:
    params: dict[str, str] = {
        "active_status": "active",
        "ad_type": "all",
        "country": country,
        "media_type": "all",
    }
    if page_id:
        params["search_type"] = "page"
        params["view_all_page_id"] = str(page_id)
    else:
        params["search_type"] = search_type
        params["q"] = query or ""
    return META_AD_LIBRARY + "?" + urlencode(params)


def _warm_session(session: Any, referer: str) -> dict[str, str]:
    """Load Ad Library HTML and extract LSD + cookies for follow-up API calls."""
    tokens: dict[str, str] = {}
    for base_url in (META_AD_LIBRARY, FB_AD_LIBRARY):
        page_url = (
            referer if base_url == META_AD_LIBRARY else referer.replace(
                "meta.com", "facebook.com"
            )
        )
        try:
            resp = _session_get(
                session,
                page_url,
                timeout=META_TIMEOUT_S,
                headers={"Accept": "text/html,application/xhtml+xml"},
            )
        except requests.RequestException as exc:
            tokens.setdefault("_errors", "")
            tokens["_errors"] += f"warmup failed ({base_url}): {exc}; "
            continue
        html = resp.text or ""
        if _is_challenge_response(resp):
            tokens["blocked"] = "1"
            continue
        m = re.search(r'"LSD",\[\],\{"token":"([^"]+)"', html)
        if m:
            tokens["lsd"] = m.group(1)
        m = re.search(r'"__spin_r":(\d+)', html)
        if m:
            tokens["__spin_r"] = m.group(1)
        m = re.search(r'"hsi":"(\d+)"', html)
        if m:
            tokens["hsi"] = m.group(1)
        if resp.status_code in (200, 400) and tokens.get("lsd"):
            tokens["warm_base"] = base_url
            break
    return tokens


def _parse_web_ad(raw: dict[str, Any], *, topic: str, country: str) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    ad_id = str(
        raw.get("ad_archive_id")
        or raw.get("adArchiveID")
        or raw.get("collation_id")
        or ""
    ).strip()
    if not ad_id:
        return None

    snap = raw.get("snapshot") if isinstance(raw.get("snapshot"), dict) else raw
    page_name = (
        snap.get("page_name")
        or raw.get("page_name")
        or ""
    ).strip()
    page_id = str(snap.get("page_id") or raw.get("page_id") or "").strip() or None

    body_obj = snap.get("body") if isinstance(snap.get("body"), dict) else {}
    body = (body_obj.get("text") or snap.get("body") or "").strip()
    if isinstance(body, dict):
        body = (body.get("text") or "").strip()
    title = (snap.get("title") or "").strip()
    link_desc = (snap.get("link_description") or "").strip()
    cta = (snap.get("cta_text") or "").strip()

    caption_parts = [p for p in (title, body, link_desc) if p]
    caption = "\n\n".join(caption_parts)
    hook = _extract_hook(title or body)

    display = (snap.get("display_format") or raw.get("display_format") or "UNKNOWN").upper()
    content_type = "ad"
    if "VIDEO" in display:
        content_type = "video_ad"
    elif "IMAGE" in display:
        content_type = "image_ad"
    elif "CAROUSEL" in display:
        content_type = "carousel_ad"

    thumbnail = None
    media_url = None
    videos = snap.get("videos") or []
    if isinstance(videos, list) and videos:
        v0 = videos[0] if isinstance(videos[0], dict) else {}
        thumbnail = v0.get("video_preview_image_url") or v0.get("watermarked_video_preview_url")
        media_url = v0.get("video_hd_url") or v0.get("video_sd_url")
    def _image_from_obj(obj: Any) -> str | None:
        if not isinstance(obj, dict):
            return None
        return (
            obj.get("original_image_url")
            or obj.get("resized_image_url")
            or obj.get("image_url")
            or obj.get("url")
        )

    images = snap.get("images") or raw.get("images") or []
    if not thumbnail and isinstance(images, list) and images:
        i0 = images[0] if isinstance(images[0], dict) else {}
        thumbnail = _image_from_obj(i0)
        media_url = media_url or thumbnail

    cards = snap.get("cards") or raw.get("cards") or []
    if not thumbnail and isinstance(cards, list):
        for card in cards:
            if not isinstance(card, dict):
                continue
            thumb = _image_from_obj(card) or _image_from_obj(card.get("image") or {})
            if thumb:
                thumbnail = thumb
                media_url = media_url or thumb
                break

    extra_images = snap.get("extra_images") or []
    if not thumbnail and isinstance(extra_images, list) and extra_images:
        i0 = extra_images[0] if isinstance(extra_images[0], dict) else {}
        thumbnail = _image_from_obj(i0)
        media_url = media_url or thumbnail

    start_ts = raw.get("start_date") or snap.get("start_date")
    end_ts = raw.get("end_date") or snap.get("end_date")
    days_running = _days_running(start_ts)
    platforms = raw.get("publisher_platform") or raw.get("publisher_platforms") or []
    if isinstance(platforms, str):
        platforms = [platforms]

    source_url = f"{FB_AD_LIBRARY}?id={ad_id}"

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
        "hook": hook,
        "hashtags": None,
        "transcript": "",
        "content_type": content_type,
        "topic": topic,
        "thumbnail_url": thumbnail,
        "raw": {
            "ad_archive_id": ad_id,
            "page_id": page_id,
            "page_name": page_name,
            "headline": title,
            "body_text": body,
            "cta": cta,
            "display_format": display,
            "media_url": media_url,
            "video_url": media_url if media_url and "video" in display.lower() else None,
            "start_date": _unix_to_iso(start_ts),
            "end_date": _unix_to_iso(end_ts),
            "days_running": days_running,
            "publisher_platforms": platforms,
            "is_active": raw.get("is_active"),
            "country": country,
            "ad_snapshot_url": source_url,
            "source": "meta_ad_library_web",
        },
    }


def _fetch_web_ads(
    session: Any,
    *,
    country: str,
    query: str | None,
    page_id: str | None,
    limit: int,
    media_type: str,
    search_type: str,
) -> MetaScrapeResult:
    referer = _library_referer(
        country=country,
        query=query,
        page_id=page_id,
        search_type=search_type,
    )
    tokens = _warm_session(session, referer)
    errors: list[str] = []
    if tokens.get("blocked"):
        proxy_hint = (
            "Set META_AD_LIBRARY_PROXY to a residential HTTP(S) proxy URL "
            "(e.g. http://user:pass@host:port)."
            if not META_PROXY
            else "Meta still blocked — verify proxy is residential and not expired."
        )
        errors.append(
            f"Meta Ad Library blocked this IP (rd_challenge). {proxy_hint} "
            "Optional: META_ACCESS_TOKEN (Graph ads_archive) or META_USE_APIFY=true."
        )
        return MetaScrapeResult(items=[], sources=[], errors=errors, blocked=True)

    params: dict[str, str] = {
        "active_status": "active",
        "ad_type": "all",
        "country": country,
        "media_type": media_type if media_type in ("all", "video", "image") else "all",
        "limit": str(min(max(limit, 1), 50)),
    }
    if page_id:
        params["search_type"] = "page"
        params["view_all_page_id"] = str(page_id)
    else:
        params["search_type"] = search_type
        params["q"] = query or ""

    headers = {
        "Accept": "*/*",
        "Referer": referer,
        "X-Requested-With": "XMLHttpRequest",
    }
    lsd = tokens.get("lsd")
    if lsd:
        headers["X-FB-LSD"] = lsd

    items: list[dict[str, Any]] = []
    sources: list[str] = []
    topic = query or page_id or ""

    for api_base in WEB_API_BASES:
        if len(items) >= limit:
            break
        url = api_base + "?" + urlencode(params)
        try:
            resp = _session_get(session, url, headers=headers, timeout=META_TIMEOUT_S)
        except requests.RequestException as exc:
            errors.append(f"{api_base}: {exc}")
            continue
        text = _strip_json_guard(resp.text)
        raw_head = (resp.text or "")[:80].lower()
        html_response = raw_head.startswith("<!doctype") or raw_head.startswith("<html")
        if resp.status_code != 200 or not text.startswith("{"):
            body = text or resp.text or ""
            snippet = body[:200].replace("\n", " ")
            if "sorry, something went wrong" in body.lower():
                snippet = "Facebook error page: Sorry, something went wrong"
            elif "meta store" in body.lower() or "defaulterrorrootfallback" in body.lower():
                snippet = "Meta.com error shell (not Ad Library JSON)"
            errors.append(f"{api_base}: HTTP {resp.status_code} ({snippet})")
            if _is_challenge_response(resp) or html_response:
                return MetaScrapeResult(
                    items=items,
                    sources=sources,
                    errors=errors,
                    blocked=True,
                )
            continue
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            errors.append(f"{api_base}: invalid JSON ({exc})")
            continue
        payload = data.get("payload") if isinstance(data.get("payload"), dict) else data
        results = payload.get("results") or payload.get("ads") or []
        if not isinstance(results, list):
            errors.append(f"{api_base}: unexpected payload shape")
            continue
        sources.append("meta_ad_library_web")
        seen: set[str] = set()
        for raw in results:
            if len(items) >= limit:
                break
            row = _parse_web_ad(raw, topic=topic, country=country)
            if not row:
                continue
            aid = str((row.get("raw") or {}).get("ad_archive_id") or "")
            if aid in seen:
                continue
            seen.add(aid)
            items.append(row)
        if items:
            break
        time.sleep(META_RATE_DELAY_S)

    html_blocked = any(
        "HTTP 200 (<!DOCTYPE" in e or "HTTP 200 (<html" in e.lower()
        for e in errors
    )
    is_blocked = (bool(tokens.get("blocked")) or html_blocked) and not items
    return MetaScrapeResult(items=items, sources=sources, errors=errors, blocked=is_blocked)


def _collector_search_type(search_type: str) -> str:
    mapping = {
        "keyword_unordered": "KEYWORD_UNORDERED",
        "keyword_exact_phrase": "KEYWORD_EXACT_PHRASE",
        "page": "PAGE",
    }
    return mapping.get((search_type or "").lower(), "KEYWORD_UNORDERED")


def _ad_from_collector(ad: Any, *, topic: str, country: str) -> dict[str, Any] | None:
    ad_id = str(getattr(ad, "ad_library_id", None) or getattr(ad, "id", "") or "").strip()
    if not ad_id:
        return None

    page = getattr(ad, "page", None)
    page_name = (getattr(page, "name", None) or "").strip() if page else ""
    page_id = str(getattr(page, "id", "") or "").strip() or None

    creatives = getattr(ad, "creatives", None) or []
    creative = creatives[0] if creatives else None
    title = body = cta = ""
    media_url = thumbnail = video_url = image_url = None
    if creative:
        title = (getattr(creative, "title", None) or "").strip()
        body = (getattr(creative, "body", None) or "").strip()
        cta = (getattr(creative, "cta_text", None) or "").strip()
        video_url = (
            getattr(creative, "video_hd_url", None)
            or getattr(creative, "video_sd_url", None)
            or getattr(creative, "video_url", None)
        )
        image_url = (
            getattr(creative, "image_url", None)
            or getattr(creative, "original_image_url", None)
            or getattr(creative, "resized_image_url", None)
        )
        media_url = video_url or image_url
        thumbnail = (
            getattr(creative, "thumbnail_url", None)
            or getattr(creative, "video_preview_image_url", None)
            or image_url
        )

    caption_parts = [p for p in (title, body) if p]
    caption = "\n\n".join(caption_parts)
    hook = _extract_hook(title or body)
    content_type = "video_ad" if video_url else ("image_ad" if media_url else "ad")

    start_raw = getattr(ad, "delivery_start_time", None)
    start_ts = None
    if start_raw:
        try:
            start_ts = int(
                datetime.fromisoformat(str(start_raw).replace("Z", "+00:00")).timestamp()
            )
        except ValueError:
            start_ts = None

    snapshot_url = (
        getattr(ad, "ad_snapshot_url", None)
        or getattr(ad, "snapshot_url", None)
        or f"{FB_AD_LIBRARY}?id={ad_id}"
    )
    platforms = getattr(ad, "publisher_platforms", None) or []

    return {
        "platform": "meta",
        "source_url": snapshot_url,
        "author_username": page_name or None,
        "views": 0,
        "likes": 0,
        "comments": 0,
        "shares": 0,
        "saves": 0,
        "engagement_rate": None,
        "caption": caption,
        "hook": hook,
        "hashtags": None,
        "transcript": "",
        "content_type": content_type,
        "topic": topic,
        "thumbnail_url": thumbnail,
        "raw": {
            "ad_archive_id": ad_id,
            "page_id": page_id,
            "page_name": page_name,
            "headline": title,
            "body_text": body,
            "cta": cta,
            "media_url": media_url,
            "video_url": video_url,
            "image_url": image_url,
            "thumbnail_url": thumbnail,
            "start_date": str(start_raw) if start_raw else None,
            "days_running": _days_running(start_ts),
            "publisher_platforms": platforms,
            "ad_snapshot_url": snapshot_url,
            "country": country,
            "source": "meta_ads_collector",
        },
    }


def _fetch_collector_ads_with_proxy(
    proxy_raw: str | None,
    *,
    country: str,
    query: str | None,
    page_id: str | None,
    limit: int,
    search_type: str,
) -> MetaScrapeResult:
    from meta_ads_collector import MetaAdsCollector
    from meta_ads_collector.exceptions import AuthenticationError, MetaAdsError

    proxy = _proxy_collector_string(proxy_raw or "")
    errors: list[str] = []
    items: list[dict[str, Any]] = []
    topic = query or page_id or ""

    try:
        collector = MetaAdsCollector(proxy=proxy, timeout=META_TIMEOUT_S)
    except Exception as exc:
        return MetaScrapeResult(items=[], errors=[f"meta_ads_collector init: {exc}"])

    search_kw: dict[str, Any] = {
        "country": country,
        "ad_type": "ALL",
        "status": "ACTIVE",
        "search_type": _collector_search_type(search_type),
        "max_results": limit,
    }
    if page_id:
        search_kw["page_ids"] = [str(page_id)]
        search_kw["search_type"] = "PAGE"
        search_kw["query"] = ""
    else:
        search_kw["query"] = query or ""

    try:
        for ad in collector.search(**search_kw):
            row = _ad_from_collector(ad, topic=topic, country=country)
            if row:
                items.append(row)
            if len(items) >= limit:
                break
    except AuthenticationError as exc:
        msg = str(exc)
        blocked = any(
            token in msg.lower()
            for token in ("403", "blocked", "challenge", "initialize")
        )
        errors.append(f"meta_ads_collector auth: {msg}")
        return MetaScrapeResult(items=[], errors=errors, blocked=blocked)
    except MetaAdsError as exc:
        errors.append(f"meta_ads_collector: {exc}")
        return MetaScrapeResult(items=[], errors=errors)
    except Exception as exc:
        err = str(exc)
        if "proxy" in err.lower() or "CONNECT tunnel" in err:
            errors.append(f"meta_ads_collector proxy: {err}")
            return MetaScrapeResult(items=[], errors=errors, blocked=True)
        errors.append(f"meta_ads_collector: {exc}")
        return MetaScrapeResult(items=[], errors=errors)

    if not items:
        errors.append("meta_ads_collector returned 0 ads for this proxy")
    return MetaScrapeResult(
        items=items,
        sources=["meta_ads_collector"] if items else [],
        errors=errors,
    )


def _fetch_collector_ads(
    *,
    country: str,
    query: str | None,
    page_id: str | None,
    limit: int,
    search_type: str,
) -> MetaScrapeResult:
    if not META_USE_COLLECTOR:
        return MetaScrapeResult(items=[], errors=["META_USE_COLLECTOR is false"])

    try:
        from meta_ads_collector.exceptions import AuthenticationError, MetaAdsError  # noqa: F401
    except ImportError:
        return MetaScrapeResult(
            items=[],
            errors=["meta-ads-collector not installed (pip install meta-ads-collector)"],
        )

    proxies = _parse_meta_proxy_list()
    if not proxies:
        return MetaScrapeResult(
            items=[],
            errors=["META_AD_LIBRARY_PROXY not configured"],
            blocked=True,
        )

    all_errors: list[str] = []
    for idx, proxy_raw in enumerate(proxies):
        result = _fetch_collector_ads_with_proxy(
            proxy_raw,
            country=country,
            query=query,
            page_id=page_id,
            limit=limit,
            search_type=search_type,
        )
        if result.items:
            if idx > 0:
                result.errors.insert(
                    0,
                    f"meta_ads_collector: succeeded on proxy {idx + 1}/{len(proxies)}",
                )
            return result
        for err in result.errors:
            if err and err not in all_errors:
                all_errors.append(f"proxy {idx + 1}: {err}")

    return MetaScrapeResult(
        items=[],
        errors=all_errors or ["all Meta proxies failed"],
        blocked=True,
    )


def _parse_graph_ad(raw: dict[str, Any], *, topic: str, country: str) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    ad_id = str(raw.get("id") or "").strip()
    if not ad_id:
        return None
    page_name = (raw.get("page_name") or "").strip()
    page_id = str(raw.get("page_id") or "").strip() or None

    bodies = raw.get("ad_creative_bodies") or []
    if isinstance(bodies, list):
        body = " ".join(str(b) for b in bodies if b).strip()
    else:
        body = str(bodies or "").strip()

    titles = raw.get("ad_creative_link_titles") or []
    if isinstance(titles, list):
        title = " ".join(str(t) for t in titles if t).strip()
    else:
        title = str(titles or "").strip()

    descs = raw.get("ad_creative_link_descriptions") or []
    if isinstance(descs, list):
        link_desc = " ".join(str(d) for d in descs if d).strip()
    else:
        link_desc = str(descs or "").strip()

    caption_parts = [p for p in (title, body, link_desc) if p]
    caption = "\n\n".join(caption_parts)
    hook = _extract_hook(title or body)

    start_raw = raw.get("ad_delivery_start_time") or raw.get("ad_creation_time")
    start_ts = None
    if start_raw:
        try:
            start_ts = int(datetime.fromisoformat(
                str(start_raw).replace("Z", "+00:00")
            ).timestamp())
        except ValueError:
            start_ts = None

    snapshot_url = raw.get("ad_snapshot_url") or f"{FB_AD_LIBRARY}?id={ad_id}"
    platforms = raw.get("publisher_platforms") or []

    impressions = raw.get("impressions")
    views = 0
    if isinstance(impressions, dict):
        lo = impressions.get("lower_bound") or impressions.get("lower")
        if lo:
            try:
                views = int(lo)
            except (TypeError, ValueError):
                views = 0

    return {
        "platform": "meta",
        "source_url": snapshot_url,
        "author_username": page_name or None,
        "views": views,
        "likes": 0,
        "comments": 0,
        "shares": 0,
        "saves": 0,
        "engagement_rate": None,
        "caption": caption,
        "hook": hook,
        "hashtags": None,
        "transcript": "",
        "content_type": "ad",
        "topic": topic,
        "thumbnail_url": None,
        "raw": {
            "ad_archive_id": ad_id,
            "page_id": page_id,
            "page_name": page_name,
            "headline": title,
            "body_text": body,
            "start_date": str(start_raw) if start_raw else None,
            "days_running": _days_running(start_ts),
            "publisher_platforms": platforms,
            "spend": raw.get("spend"),
            "impressions": impressions,
            "ad_snapshot_url": snapshot_url,
            "country": country,
            "source": "meta_ad_library_graph",
        },
    }


def _fetch_graph_ads(
    *,
    country: str,
    query: str | None,
    page_ids: list[str] | None,
    limit: int,
    media_type: str,
) -> MetaScrapeResult:
    if not META_ACCESS_TOKEN:
        return MetaScrapeResult(
            items=[],
            errors=["META_ACCESS_TOKEN not configured"],
        )

    params: dict[str, Any] = {
        "access_token": META_ACCESS_TOKEN,
        "ad_reached_countries": f"['{country}']",
        "ad_active_status": "ACTIVE",
        "ad_type": "ALL",
        "fields": _GRAPH_FIELDS,
        "limit": min(max(limit, 1), 50),
    }
    if page_ids:
        params["search_page_ids"] = json.dumps([str(p) for p in page_ids[:10]])
    elif query:
        params["search_terms"] = query[:100]
    else:
        return MetaScrapeResult(items=[], errors=["query or page_id required for Graph API"])

    if media_type in ("video", "image"):
        params["media_type"] = media_type.upper()

    items: list[dict[str, Any]] = []
    errors: list[str] = []
    topic = query or (page_ids[0] if page_ids else "")
    url = GRAPH_ADS_ARCHIVE

    while url and len(items) < limit:
        try:
            resp = requests.get(
                url,
                params=params if url == GRAPH_ADS_ARCHIVE else None,
                timeout=META_TIMEOUT_S,
                proxies=_proxy_dict(),
            )
        except requests.RequestException as exc:
            errors.append(f"Graph API request failed: {exc}")
            break
        try:
            data = resp.json()
        except json.JSONDecodeError:
            errors.append(f"Graph API invalid JSON (HTTP {resp.status_code})")
            break
        if resp.status_code != 200:
            err = data.get("error") if isinstance(data, dict) else {}
            msg = (err or {}).get("message") or resp.text[:200]
            errors.append(f"Graph API error: {msg}")
            break
        for raw in data.get("data") or []:
            if len(items) >= limit:
                break
            row = _parse_graph_ad(raw, topic=topic, country=country)
            if row:
                items.append(row)
        paging = data.get("paging") or {}
        url = paging.get("next")
        params = None
        time.sleep(META_RATE_DELAY_S)

    return MetaScrapeResult(
        items=items[:limit],
        sources=["meta_ad_library_graph"] if items else [],
        errors=errors,
    )


def scrape_meta_ads(
    *,
    keywords: list[str] | None = None,
    page_id: str | None = None,
    country: str | None = None,
    per_query_limit: int = 10,
    media_type: str = "all",
    search_type: str = "keyword_unordered",
    prefer_graph: bool | None = None,
) -> MetaScrapeResult:
    """Search Meta Ad Library by keyword(s) and/or Facebook page ID."""
    if not META_ENABLED:
        return MetaScrapeResult(
            items=[],
            errors=["META_AD_LIBRARY_ENABLED is false"],
        )

    country = (country or META_COUNTRY).upper()
    limit = max(1, min(int(per_query_limit or 10), 50))
    media_type = (media_type or "all").lower()
    keywords = [str(k).strip() for k in (keywords or []) if str(k).strip()]
    page_id = (page_id or "").strip() or None

    if not keywords and not page_id:
        return MetaScrapeResult(items=[], errors=["keywords or page_id required"])

    session = _build_session()
    all_items: list[dict[str, Any]] = []
    all_sources: set[str] = set()
    all_errors: list[str] = []
    blocked = False
    dedupe: set[str] = set()

    use_graph_first = prefer_graph if prefer_graph is not None else False

    def _merge(result: MetaScrapeResult) -> None:
        nonlocal blocked
        if result.blocked:
            blocked = True
        for err in result.errors:
            if err and err not in all_errors:
                all_errors.append(err)
        for src in result.sources:
            all_sources.add(src)
        for item in result.items:
            aid = str((item.get("raw") or {}).get("ad_archive_id") or item.get("source_url") or "")
            if aid in dedupe:
                for idx, existing in enumerate(all_items):
                    ex_aid = str(
                        (existing.get("raw") or {}).get("ad_archive_id")
                        or existing.get("source_url")
                        or ""
                    )
                    if ex_aid == aid and meta_item_has_visual(item) and not meta_item_has_visual(existing):
                        all_items[idx] = item
                continue
            dedupe.add(aid)
            all_items.append(item)

    per_cap = limit

    def _run_web_then_graph(
        *,
        query: str | None,
        page_ids: list[str] | None,
        web_page_id: str | None,
        web_search_type: str,
    ) -> None:
        batch_start = len(all_items)

        def _batch_len() -> int:
            return len(all_items) - batch_start

        def _merge_capped_batch(result: MetaScrapeResult, cap: int) -> None:
            start = len(all_items)
            _merge(result)
            del all_items[start + cap:]

        graph_kw = dict(
            country=country,
            query=query,
            page_ids=page_ids,
            limit=per_cap,
            media_type=media_type,
        )
        if use_graph_first and META_ACCESS_TOKEN:
            _merge_capped_batch(_fetch_graph_ads(**graph_kw), per_cap)
        # Web API includes snapshot images; run before collector so we keep creatives.
        if _batch_len() < per_cap:
            _merge_capped_batch(_fetch_web_ads(
                session,
                country=country,
                query=query,
                page_id=web_page_id,
                limit=per_cap,
                media_type=media_type,
                search_type=web_search_type,
            ), per_cap)
        if _batch_len() < per_cap:
            _merge_capped_batch(_fetch_collector_ads(
                country=country,
                query=query,
                page_id=web_page_id,
                limit=per_cap,
                search_type=web_search_type,
            ), per_cap)
        if not use_graph_first and META_ACCESS_TOKEN and _batch_len() < per_cap:
            _merge_capped_batch(_fetch_graph_ads(**graph_kw), per_cap)

    if page_id:
        _run_web_then_graph(
            query=None,
            page_ids=[page_id],
            web_page_id=page_id,
            web_search_type="page",
        )
        time.sleep(META_RATE_DELAY_S)

    for keyword in keywords:
        _run_web_then_graph(
            query=keyword,
            page_ids=None,
            web_page_id=None,
            web_search_type=search_type,
        )
        time.sleep(META_RATE_DELAY_S)

    if not all_items:
        try:
            from meta_apify_scraper import apify_available, scrape_meta_via_apify
            if apify_available():
                apify_items, apify_errors = scrape_meta_via_apify(
                    keywords=keywords,
                    page_id=page_id,
                    country=country,
                    per_query_limit=limit,
                    media_type=media_type,
                )
                for err in apify_errors:
                    if err and err not in all_errors:
                        all_errors.append(err)
                if apify_items:
                    cap = limit * max(1, len(keywords) + (1 if page_id else 0))
                    for item in apify_items[:cap]:
                        aid = str(
                            (item.get("raw") or {}).get("ad_archive_id")
                            or item.get("source_url")
                            or ""
                        )
                        if aid in dedupe:
                            continue
                        dedupe.add(aid)
                        all_items.append(item)
                    all_sources.add("meta_apify")
        except Exception as exc:
            all_errors.append(f"apify:{exc}")

    if all_items:
        enrich_meta_ads_items(all_items)

    return MetaScrapeResult(
        items=all_items,
        sources=sorted(all_sources),
        errors=all_errors,
        blocked=blocked and not all_items,
    )


def scrape_meta_ads_by_keywords(
    keywords: list[str],
    *,
    per_keyword_limit: int = 10,
    page_id: str | None = None,
    country: str | None = None,
    media_type: str = "all",
    search_type: str = "keyword_unordered",
) -> MetaScrapeResult:
    """Compatibility wrapper used by server routes."""
    return scrape_meta_ads(
        keywords=keywords,
        page_id=page_id,
        country=country,
        per_query_limit=per_keyword_limit,
        media_type=media_type,
        search_type=search_type,
    )


def meta_ads_to_competitor_spy_rows(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map scraped_content-shaped items to ad_spy search response format."""
    ads: list[dict[str, Any]] = []
    for i, item in enumerate(items):
        raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
        aid = str(raw.get("ad_archive_id") or f"meta_{i}")
        ads.append({
            "id": aid,
            "advertiser": raw.get("page_name") or item.get("author_username") or "",
            "platform": "meta",
            "headline": raw.get("headline") or item.get("hook") or "",
            "body_text": raw.get("body_text") or item.get("caption") or "",
            "media_url": raw.get("media_url"),
            "media_type": (
                "video" if "video" in (item.get("content_type") or "") else "image"
            ),
            "cta": raw.get("cta") or "",
            "days_running": raw.get("days_running") or 0,
            "start_date": raw.get("start_date") or "",
            "estimated_spend": (
                (raw.get("spend") or {}).get("lower_bound")
                if isinstance(raw.get("spend"), dict)
                else "Unknown"
            ),
            "landing_page": raw.get("link_url"),
            "ad_snapshot_url": raw.get("ad_snapshot_url") or item.get("source_url"),
            "publisher_platforms": raw.get("publisher_platforms") or [],
        })
    return ads


def _decode_fb_url(url: str) -> str:
    return (
        url.replace("\\/", "/")
        .replace("\\u0025", "%")
        .replace("\\u0026", "&")
        .replace("\\u003d", "=")
    )


def _first_http_url(*candidates: Any) -> str | None:
    for c in candidates:
        if isinstance(c, str) and c.strip().startswith("http"):
            return _decode_fb_url(c.strip())
    return None


def meta_item_has_visual(item: dict[str, Any]) -> bool:
    """True when scraped Meta item has image/video/thumbnail creative."""
    if not isinstance(item, dict):
        return False
    raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
    urls = (
        item.get("thumbnail_url"),
        item.get("media_url"),
        raw.get("thumbnail_url"),
        raw.get("media_url"),
        raw.get("video_url"),
        raw.get("image_url"),
    )
    return any(u and str(u).strip().startswith("http") for u in urls)


def extract_media_from_snapshot_html(html: str) -> dict[str, str | None]:
    """Parse Ad Library snapshot HTML for creative CDN URLs."""
    out: dict[str, str | None] = {
        "thumbnail_url": None,
        "media_url": None,
        "video_url": None,
    }
    if not html:
        return out
    for pattern, key in (
        (r'"video_preview_image_url":"([^"]+)"', "thumbnail_url"),
        (r'"watermarked_video_preview_url":"([^"]+)"', "thumbnail_url"),
        (r'"original_image_url":"([^"]+)"', "thumbnail_url"),
        (r'"resized_image_url":"([^"]+)"', "thumbnail_url"),
        (r'"image_url":"([^"]+)"', "thumbnail_url"),
        (r'"video_hd_url":"([^"]+)"', "video_url"),
        (r'"video_sd_url":"([^"]+)"', "video_url"),
        (r'"playable_url":"([^"]+)"', "video_url"),
        (r'video_hd_url\\":\\"([^"\\]+)', "video_url"),
        (r'original_image_url\\":\\"([^"\\]+)', "thumbnail_url"),
    ):
        m = re.search(pattern, html)
        if not m:
            continue
        url = _decode_fb_url(m.group(1))
        if not url.startswith("http"):
            continue
        if key == "thumbnail_url" and not out["thumbnail_url"]:
            out["thumbnail_url"] = url
        elif key == "video_url" and not out["video_url"]:
            out["video_url"] = url
    if not out["thumbnail_url"]:
        m = re.search(
            r'(https://[^"\'\s]+fbcdn\.net[^"\'\s]+\.(?:jpg|jpeg|png|webp)(?:\?[^"\'\s]*)?)',
            html,
            re.IGNORECASE,
        )
        if m:
            out["thumbnail_url"] = m.group(1)
    if out["video_url"] and not out["media_url"]:
        out["media_url"] = out["video_url"]
    if out["thumbnail_url"] and not out["media_url"]:
        out["media_url"] = out["thumbnail_url"]
    return out


def get_meta_ad_media_urls(
    source_url: str | None = None,
    raw: dict[str, Any] | None = None,
    *,
    fetch_snapshot: bool = True,
) -> dict[str, str | None]:
    """Resolve thumbnail / video / media URLs for a Meta Ad Library row."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, str | None] = {
        "thumbnail_url": _first_http_url(
            raw.get("thumbnail_url"),
            raw.get("image_url"),
            raw.get("video_preview_image_url"),
        ),
        "video_url": _first_http_url(raw.get("video_url")),
        "media_url": _first_http_url(raw.get("media_url"), raw.get("video_url")),
    }
    if out["thumbnail_url"] and not out["media_url"]:
        out["media_url"] = out["thumbnail_url"]
    if out["video_url"]:
        out["media_url"] = out["media_url"] or out["video_url"]
        if not out["thumbnail_url"]:
            out["thumbnail_url"] = out["video_url"]

    if meta_item_has_visual({"raw": raw, **out}) or not fetch_snapshot:
        return out

    snapshot = _first_http_url(raw.get("ad_snapshot_url")) or _first_http_url(source_url)
    if not snapshot:
        return out

    session = _build_session()
    try:
        resp = _session_get(
            session,
            snapshot,
            timeout=META_TIMEOUT_S,
            headers={
                "Accept": "text/html,application/xhtml+xml",
                "Referer": FB_AD_LIBRARY,
            },
        )
    except requests.RequestException:
        return out
    if resp.status_code != 200:
        return out
    parsed = extract_media_from_snapshot_html(resp.text or "")
    for key in ("thumbnail_url", "video_url", "media_url"):
        if parsed.get(key) and not out.get(key):
            out[key] = parsed[key]
    if out["video_url"] and not out["media_url"]:
        out["media_url"] = out["video_url"]
    if out["thumbnail_url"] and not out["media_url"]:
        out["media_url"] = out["thumbnail_url"]
    return out


def apply_meta_media_urls(item: dict[str, Any], urls: dict[str, str | None]) -> dict[str, Any]:
    """Merge resolved media URLs into a scraped_content-shaped item."""
    if not isinstance(item, dict):
        return item
    raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
    thumb = urls.get("thumbnail_url")
    media = urls.get("media_url") or thumb
    video = urls.get("video_url")
    if thumb:
        item["thumbnail_url"] = thumb
        raw["thumbnail_url"] = thumb
    if media:
        raw["media_url"] = media
        if not item.get("media_url"):
            item["media_url"] = media
    if video:
        raw["video_url"] = video
    if thumb or media or video:
        display = str(raw.get("display_format") or "").upper()
        if video or (media and "video" in display.lower()):
            item["content_type"] = "video_ad"
        elif thumb or media:
            ct = str(item.get("content_type") or "ad").lower()
            if ct in ("", "ad"):
                item["content_type"] = "image_ad"
    item["raw"] = raw
    return item


def enrich_meta_ads_items(
    items: list[dict[str, Any]],
    *,
    max_snapshot_fetches: int | None = None,
) -> list[dict[str, Any]]:
    """Fill missing thumbnails by fetching Ad Library snapshot pages."""
    cap = max_snapshot_fetches
    if cap is None:
        cap = int(os.environ.get("META_AD_ENRICH_MAX", "12"))
    fetches = 0
    for item in items:
        if meta_item_has_visual(item):
            continue
        if fetches >= cap:
            break
        raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
        ad_id = str(raw.get("ad_archive_id") or "").strip()
        snapshot = raw.get("ad_snapshot_url") or item.get("source_url")
        urls = get_meta_ad_media_urls(snapshot, raw, fetch_snapshot=True)
        if urls.get("thumbnail_url") or urls.get("media_url"):
            apply_meta_media_urls(item, urls)
            fetches += 1
    return items


def get_meta_ad_video_url(
    source_url: str | None = None,
    raw: dict[str, Any] | None = None,
) -> str | None:
    """Resolve a downloadable MP4 URL for a Meta Ad Library row."""
    urls = get_meta_ad_media_urls(source_url, raw, fetch_snapshot=True)
    return urls.get("video_url") or urls.get("media_url")
