from __future__ import annotations

import json
import logging
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import requests

logger = logging.getLogger(__name__)

_last_ig_download_method: str = ""


def last_instagram_download_method() -> str:
    """Method that last succeeded in resolve_instagram_reel_bytes (e.g. instagram120, api)."""
    return _last_ig_download_method


IG_APP_ID = os.environ.get("INSTAGRAM_APP_ID", "936619743392459")
IG_TIMEOUT_S = int(os.environ.get("INSTAGRAM_TIMEOUT_S", "25"))
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
DEFAULT_SEC_CH_UA = '"Not/A)Brand";v="8", "Chromium";v="126", "Google Chrome";v="126"'


def _normalize_proxy_url(raw: str) -> str:
    """Normalize proxy env to ``http://user:pass@host:port`` for requests/yt-dlp."""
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
    return s


_ig_proxy_lock = threading.Lock()
_ig_proxy_rr = 0


def _parse_ig_proxy_list() -> list[str]:
    """Configured Instagram proxies (deduped; order preserved)."""
    chunks: list[str] = []
    for key in (
        "INSTAGRAM_PROXIES",
        "INSTAGRAM_PROXY",
        "SCRAPER_HTTP_PROXY",
        "META_AD_LIBRARY_PROXIES",
        "META_AD_LIBRARY_PROXY",
    ):
        raw = (os.environ.get(key) or "").strip()
        if raw:
            chunks.append(raw)
    seen: set[str] = set()
    out: list[str] = []
    for chunk in chunks:
        for part in re.split(r"[\n,|]+", chunk):
            s = part.strip()
            if not s or s in seen:
                continue
            seen.add(s)
            out.append(s)
    return out


def _ig_proxy_list_normalized() -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in _parse_ig_proxy_list():
        url = _normalize_proxy_url(raw)
        if url and url not in seen:
            seen.add(url)
            out.append(url)
    return out


def _ig_proxy_attempt_order() -> list[str]:
    """Round-robin start, then remaining proxies. Empty str = direct (no proxy)."""
    proxies = _ig_proxy_list_normalized()
    if not proxies:
        return [""]
    global _ig_proxy_rr
    with _ig_proxy_lock:
        start = _ig_proxy_rr % len(proxies)
        _ig_proxy_rr += 1
    n = len(proxies)
    return [proxies[(start + i) % n] for i in range(n)]


def ig_proxy_configured() -> bool:
    return bool(_ig_proxy_list_normalized())


def ig_proxy_list() -> list[str]:
    """Normalized residential proxy pool (shared by Instagram, TikTok, YouTube clone-reel downloads)."""
    return list(_ig_proxy_list_normalized())


def _env_truthy(name: str, default: bool = False) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _instagram120_configured() -> bool:
    try:
        from instagram120_client import instagram120_available

        return instagram120_available()
    except Exception:
        return False


def _ytdlp_fallback_enabled() -> bool:
    """yt-dlp + proxy rotation only when RapidAPI is off or explicitly opted in."""
    if _env_truthy("INSTAGRAM_YTDLP_FALLBACK"):
        return True
    return not _instagram120_configured()


def ig_download_status() -> dict[str, object]:
    """Public status for /api/health — no secrets."""
    pool = _ig_proxy_list_normalized()
    cookies = build_ig_cookies()
    instagram120_configured = _instagram120_configured()
    return {
        "proxy_configured": bool(pool),
        "proxy_count": len(pool),
        "cookies_configured": bool(cookies.get("sessionid")),
        "instagram120_configured": instagram120_configured,
        "ytdlp_fallback": _ytdlp_fallback_enabled(),
        "apify_fallback": bool(
            (os.environ.get("INSTAGRAM_DOWNLOAD_VIA_APIFY") or "").strip().lower()
            in ("1", "true", "yes")
            and (os.environ.get("APIFY_TOKEN") or os.environ.get("APIFY_API_TOKEN") or "").strip()
        ),
    }


def _ytdlp_timeout_s(*, proxy_count: int) -> int:
    """Per-attempt yt-dlp timeout — keep full rotation under Vercel's ~120s proxy limit."""
    base = int(os.environ.get("INSTAGRAM_YTDLP_TIMEOUT_S", "45"))
    budget = int(os.environ.get("INSTAGRAM_DOWNLOAD_BUDGET_S", "90"))
    count = max(proxy_count, 1)
    return min(base, max(15, budget // count))


def ig_proxy_url() -> str:
    """Next HTTP(S) proxy for Instagram API/CDN/yt-dlp (round-robin over pool)."""
    order = _ig_proxy_attempt_order()
    return order[0] if order and order[0] else ""


def ig_proxy_dict(*, proxy_url: str | None = None) -> dict[str, str] | None:
    url = proxy_url if proxy_url is not None else ig_proxy_url()
    if not url:
        return None
    return {"http": url, "https": url}


def _pick_user_agent() -> str:
    custom = (os.environ.get("INSTAGRAM_USER_AGENT") or "").strip()
    if custom:
        return custom
    pool = (os.environ.get("INSTAGRAM_USER_AGENTS") or "").strip()
    if pool:
        choices = [x.strip() for x in re.split(r"[\n,|]+", pool) if x.strip()]
        if choices:
            return random.choice(choices)
    return DEFAULT_UA


def _browser_headers(*, referer: str = "https://www.instagram.com/") -> dict[str, str]:
    ua = _pick_user_agent()
    return {
        "User-Agent": ua,
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": referer,
        "Origin": "https://www.instagram.com",
        "sec-ch-ua": DEFAULT_SEC_CH_UA,
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    }


@dataclass
class ScrapeRelevanceProfile:
    """Stricter matching for brand/client Instagram scrapes."""

    min_score: int = 2
    required_any: tuple[str, ...] = ()
    required_hashtags_any: tuple[str, ...] = ()
    official_handles: tuple[str, ...] = ()
    negative_terms: tuple[str, ...] = ()
    strict_word_boundary: bool = True

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> ScrapeRelevanceProfile | None:
        if not raw or not isinstance(raw, dict):
            return None

        def _tuple(key: str) -> tuple[str, ...]:
            val = raw.get(key) or ()
            if isinstance(val, str):
                return (val.strip().lower(),) if val.strip() else ()
            if isinstance(val, (list, tuple)):
                return tuple(str(x).strip().lower() for x in val if str(x).strip())
            return ()

        return cls(
            min_score=int(raw.get("min_score") or 2),
            required_any=_tuple("required_any"),
            required_hashtags_any=_tuple("required_hashtags_any"),
            official_handles=_tuple("official_handles"),
            negative_terms=_tuple("negative_terms"),
            strict_word_boundary=bool(raw.get("strict_word_boundary", True)),
        )


@dataclass
class ScrapeResult:
    items: list[dict[str, Any]]
    sources: list[str]
    seed_urls: list[str]
    errors: list[str]
    scraped_total: int = 0
    matched_total: int = 0
    filtered_out: int = 0


def _clean_keyword(keyword: str) -> str:
    """Single Instagram hashtag slug (no spaces)."""
    k = (keyword or "").strip().lower()
    k = k.lstrip("#").strip()
    k = re.sub(r"\s+", "", k)
    return re.sub(r"[^a-z0-9_]", "", k)


def _keyword_tokens(keyword: str) -> list[str]:
    """Tokens used for caption/hashtag/username relevance checks."""
    raw = (keyword or "").strip().lower().lstrip("#")
    tokens: list[str] = []
    seen: set[str] = set()

    def add(t: str) -> None:
        t = re.sub(r"[^a-z0-9_]", "", t)
        if len(t) < 2 or t in seen:
            return
        seen.add(t)
        tokens.append(t)

    for part in re.split(r"[\s,;/]+", raw):
        add(part)
    joined = _clean_keyword(keyword)
    if joined:
        add(joined)
    return tokens


def _tag_related_to_keyword(tag: str, keyword: str, tokens: list[str]) -> bool:
    """Hashtag discovery — exact match or brand-specific compound tags only."""
    tag = _clean_keyword(tag)
    keyword = _clean_keyword(keyword)
    if not tag or not keyword:
        return False
    if tag == keyword:
        return True
    # Allow brand → brandapp, joinbrand (prefix/suffix), not arbitrary substrings.
    if len(keyword) >= 4:
        if tag.startswith(keyword) or tag.endswith(keyword):
            return True
        if keyword.startswith(tag) or keyword.endswith(tag):
            return True
    for t in tokens:
        if len(t) < 4:
            continue
        if tag == t:
            return True
        if tag.startswith(t) or tag.endswith(t):
            return True
    return False


def _token_in_text(token: str, text: str, *, strict: bool) -> bool:
    if not token or not text:
        return False
    lower = text.lower()
    if not strict or len(token) < 4:
        return token in lower
    pattern = rf"(?<![a-z0-9_]){re.escape(token)}(?![a-z0-9_])"
    return bool(re.search(pattern, lower))


def _post_hashtags(item: dict[str, Any]) -> set[str]:
    caption = (item.get("caption") or "").lower()
    hashtags_raw = (item.get("hashtags") or "").lower()
    return set(_extract_hashtags(hashtags_raw + " " + caption))


def score_item_relevance(
    item: dict[str, Any],
    tokens: list[str],
    profile: ScrapeRelevanceProfile | None = None,
) -> int:
    """
    Score reel relevance from caption, real hashtags, and username only.
    Does NOT treat the scrape hashtag feed tag as a match (avoids tag-feed noise).
    """
    caption = (item.get("caption") or "").lower()
    hashtags_raw = (item.get("hashtags") or "").lower()
    username = (item.get("author_username") or "").lower().lstrip("@")
    hashtag_names = _post_hashtags(item)
    haystack = " ".join(x for x in (caption, hashtags_raw) if x)
    strict = profile.strict_word_boundary if profile else True

    if profile and profile.negative_terms:
        neg_hay = " ".join((caption, hashtags_raw, username, " ".join(hashtag_names)))
        for neg in profile.negative_terms:
            n = neg.strip().lower()
            if n and _token_in_text(n, neg_hay, strict=True):
                return -100

    score = 0

    if profile and profile.official_handles:
        for handle in profile.official_handles:
            h = handle.lstrip("@").lower()
            if h and (username == h or username.endswith(h) or f"@{h}" in caption):
                score += 10

    if profile and profile.required_hashtags_any:
        for req in profile.required_hashtags_any:
            r = _clean_keyword(req)
            if r and r in hashtag_names:
                score += 8

    if profile and profile.required_any:
        for req in profile.required_any:
            r = req.strip().lower()
            if r and _token_in_text(r, haystack, strict=strict):
                score += 5
                break

    for token in tokens:
        if len(token) < 2:
            continue
        if token in hashtag_names:
            score += 6
        elif _token_in_text(token, haystack, strict=strict):
            score += 4
        elif len(token) >= 3 and token in username:
            score += 5
        elif len(token) >= 4 and token in haystack:
            score += 1

    return score


def _item_matches_keywords(
    item: dict[str, Any],
    tokens: list[str],
    profile: ScrapeRelevanceProfile | None = None,
) -> bool:
    min_score = profile.min_score if profile else 2
    return score_item_relevance(item, tokens, profile) >= min_score


def _looks_like_reel_url(url: str) -> bool:
    u = (url or "").lower()
    return "/reel/" in u or "/reels/" in u


def _extract_hashtags(text: str) -> list[str]:
    if not text:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for m in re.finditer(r"#([a-zA-Z0-9_]{2,64})", text):
        h = m.group(1).lower()
        if h in seen:
            continue
        seen.add(h)
        out.append(h)
    return out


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


def _extract_hook(caption: str) -> str:
    txt = (caption or "").strip()
    if not txt:
        return ""
    line = txt.splitlines()[0].strip()
    if len(line) <= 140:
        return line
    return f"{line[:137].rstrip()}..."


def _parse_netscape_cookie_lines(text: str) -> dict[str, str]:
    """Parse Netscape cookies.txt lines (tab-separated)."""
    out: dict[str, str] = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "\t" not in line:
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        name = parts[-2].strip()
        value = parts[-1].strip()
        if name and value:
            out[name] = value
    return out


def _parse_netscape_cookie_file(path: Path) -> dict[str, str]:
    try:
        return _parse_netscape_cookie_lines(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as exc:
        logger.warning("Could not read Instagram cookie file %s: %s", path, exc)
        return {}


def _looks_like_cookie_file_path(raw: str) -> bool:
    if not raw or raw.startswith("[") or ";" in raw[:80]:
        return False
    if raw.startswith("{") or raw.startswith("sessionid="):
        return False
    p = Path(raw)
    return p.suffix.lower() in (".txt", ".cookies") or (len(raw) < 260 and p.is_file())


def _parse_cookie_env(raw: str) -> dict[str, str]:
    raw = (raw or "").strip()
    if not raw:
        return {}
    if _looks_like_cookie_file_path(raw):
        return _parse_netscape_cookie_file(Path(raw))
    if "\t" in raw and ".instagram.com" in raw:
        return _parse_netscape_cookie_lines(raw)
    # Format 1: JSON array of cookie objects.
    if raw.startswith("["):
        try:
            parsed = json.loads(raw)
            out: dict[str, str] = {}
            if isinstance(parsed, list):
                for c in parsed:
                    if not isinstance(c, dict):
                        continue
                    name = str(c.get("name") or "").strip()
                    value = str(c.get("value") or "").strip()
                    if name and value:
                        out[name] = value
                return out
        except Exception:
            return {}
    # Format 2: raw header string "k=v; x=y" or bare sessionid value
    out: dict[str, str] = {}
    if "=" not in raw and len(raw) >= 20 and raw.isalnum():
        out["sessionid"] = raw
        return out
    for part in raw.split(";"):
        chunk = part.strip()
        if "=" not in chunk:
            continue
        k, v = chunk.split("=", 1)
        k = k.strip()
        v = v.strip()
        if k and v:
            out[k] = v
    return out


def _merge_cookie_dict(*sources: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for src in sources:
        for k, v in (src or {}).items():
            key = (k or "").strip()
            val = (v or "").strip()
            if key and val:
                out[key] = val
    return out


def _resolve_cookie_file_path(raw: str) -> Path | None:
    p = Path(raw.strip())
    if p.is_file():
        return p
    alt = Path.cwd() / p
    if alt.is_file():
        return alt
    return None


def _load_cookies_from_file(path: Path) -> dict[str, str]:
    if path.suffix.lower() == ".json":
        try:
            return _parse_cookie_env(path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Could not parse Instagram JSON cookie file %s: %s", path, exc)
            return {}
    return _parse_netscape_cookie_file(path)


def build_ig_cookies() -> dict[str, str]:
    """Build IG cookie dict from env (JSON, Netscape file, k=v string, or per-cookie vars)."""
    parts: list[dict[str, str]] = []

    cookie_file = (os.environ.get("INSTAGRAM_COOKIES_FILE") or "").strip()
    resolved = _resolve_cookie_file_path(cookie_file) if cookie_file else None
    if resolved:
        parts.append(_load_cookies_from_file(resolved))

    env_raw = (os.environ.get("INSTAGRAM_COOKIES") or "").strip()
    if env_raw:
        parts.append(_parse_cookie_env(env_raw))

    # Individual cookie vars (later entries override earlier).
    per_key_env = {
        "sessionid": (
            "IG_SESSIONID",
            "INSTAGRAM_SESSION_ID",
        ),
        "ds_user_id": ("IG_DS_USER_ID", "INSTAGRAM_DS_USER_ID"),
        "csrftoken": ("IG_CSRFTOKEN", "INSTAGRAM_CSRF_TOKEN"),
        "mid": ("IG_MID", "INSTAGRAM_MID"),
        "rur": ("IG_RUR", "INSTAGRAM_RUR"),
        "ig_cb": ("IG_IG_CB", "INSTAGRAM_IG_CB"),
    }
    overrides: dict[str, str] = {}
    for cookie_name, env_names in per_key_env.items():
        for env_name in env_names:
            val = (os.environ.get(env_name) or "").strip()
            if val:
                overrides[cookie_name] = val
                break
    parts.append(overrides)
    return _merge_cookie_dict(*parts)


def ig_cookies_configured() -> bool:
    return bool(build_ig_cookies().get("sessionid"))


def build_session(
    cookies: dict[str, str],
    *,
    proxy_url: str | None = None,
) -> requests.Session:
    s = requests.Session()
    s.headers.update(_browser_headers())
    s.headers.update(
        {
            "X-Requested-With": "XMLHttpRequest",
            "X-IG-App-ID": IG_APP_ID,
        }
    )
    picked = proxy_url if proxy_url is not None else ig_proxy_url()
    if picked:
        s.proxies.update({"http": picked, "https": picked})
    if cookies:
        s.cookies.update(cookies)
        csrf = cookies.get("csrftoken")
        if csrf:
            s.headers["X-CSRFToken"] = csrf
    return s


def _safe_json_get(session: requests.Session, url: str) -> dict[str, Any] | None:
    try:
        resp = session.get(url, timeout=IG_TIMEOUT_S)
        if resp.status_code != 200:
            return None
        return resp.json()
    except Exception:
        return None


def _search_tag_candidates(
    session: requests.Session,
    keyword: str,
    *,
    tokens: list[str] | None = None,
) -> list[str]:
    """Hashtag suggestions from IG search — only tags related to the keyword."""
    rank = f"{random.random():.16f}"
    url = (
        "https://www.instagram.com/web/search/topsearch/"
        f"?context=hashtag&query={quote(keyword)}&rank_token={rank}&include_reel=true"
    )
    data = _safe_json_get(session, url) or {}
    tok = tokens if tokens is not None else _keyword_tokens(keyword)
    out: list[str] = []
    seen: set[str] = set()
    for ht in data.get("hashtags") or []:
        name = _clean_keyword(((ht or {}).get("hashtag") or {}).get("name") or "")
        if not name or name in seen:
            continue
        if not _tag_related_to_keyword(name, keyword, tok):
            continue
        seen.add(name)
        out.append(name)
        if len(out) >= 3:
            break
    return out


def _iter_tag_media_nodes(payload: dict[str, Any]) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload

    # Shape: GraphQL style
    hashtag = (data.get("hashtag") or {}) if isinstance(data, dict) else {}
    for bucket in ("edge_hashtag_to_media", "edge_hashtag_to_top_posts"):
        edges = ((hashtag.get(bucket) or {}).get("edges") or [])
        for e in edges:
            n = (e or {}).get("node") or {}
            if isinstance(n, dict):
                nodes.append(n)

    section_groups: list[list[dict[str, Any]]] = []
    if isinstance(data.get("sections"), list):
        section_groups.append(data.get("sections") or [])
    top = data.get("top") or {}
    recent = data.get("recent") or {}
    if isinstance(top.get("sections"), list):
        section_groups.append(top.get("sections") or [])
    if isinstance(recent.get("sections"), list):
        section_groups.append(recent.get("sections") or [])

    # Shape: private api sections
    for sections in section_groups:
        for sec in sections:
            for layout in (sec.get("layout_content") or {}).get("medias") or []:
                media = (layout or {}).get("media") or {}
                if isinstance(media, dict):
                    nodes.append(media)
            layout_content = sec.get("layout_content") or {}
            # web_info feed sections often expose media in fill_items.
            for fill in layout_content.get("fill_items") or []:
                media = (fill or {}).get("media") or {}
                if isinstance(media, dict):
                    nodes.append(media)
            # Some sections expose clip groups that contain media items.
            clips = (layout_content.get("one_by_two_item") or {}).get("clips") or {}
            if isinstance(clips, dict):
                for clip in clips.get("items") or []:
                    media = (clip or {}).get("media") or clip
                    if isinstance(media, dict):
                        nodes.append(media)

    return nodes


def _node_to_item(node: dict[str, Any], keyword: str, tag: str) -> dict[str, Any] | None:
    shortcode = (
        node.get("shortcode")
        or node.get("code")
        or ((node.get("media") or {}).get("code") if isinstance(node.get("media"), dict) else None)
    )
    if not shortcode:
        return None

    typename = (node.get("__typename") or "").lower()
    media_type = _safe_int(node.get("media_type"), 0)
    is_video = bool(node.get("is_video")) or media_type == 2 or "video" in typename
    if not is_video:
        return None

    caption = ""
    edge_caption = (node.get("edge_media_to_caption") or {}).get("edges") or []
    if edge_caption and isinstance(edge_caption[0], dict):
        caption = ((edge_caption[0].get("node") or {}).get("text") or "").strip()
    if not caption:
        cap = node.get("caption")
        if isinstance(cap, dict):
            caption = (cap.get("text") or "").strip()
        else:
            caption = str(cap or "").strip()
    if not caption and isinstance(node.get("accessibility_caption"), str):
        caption = node["accessibility_caption"].strip()

    owner = node.get("owner") or node.get("user") or {}
    username = (
        owner.get("username")
        or owner.get("handle")
        or ((owner.get("user") or {}).get("username") if isinstance(owner.get("user"), dict) else "")
        or ""
    )

    likes = _safe_int(
        node.get("like_count")
        or ((node.get("edge_media_preview_like") or {}).get("count") or 0)
        or ((node.get("edge_liked_by") or {}).get("count") or 0)
        or 0
    )
    comments = _safe_int(
        node.get("comment_count")
        or ((node.get("edge_media_to_comment") or {}).get("count") or 0)
        or 0
    )
    views = _safe_int(
        node.get("video_view_count")
        or node.get("play_count")
        or node.get("view_count")
        or 0
    )
    thumbnail = (
        node.get("display_url")
        or node.get("thumbnail_src")
        or (
            (node.get("image_versions2") or {}).get("candidates") or [{}]
        )[0].get("url")
    )
    video_url = _extract_video_url(node)
    source_url = f"https://www.instagram.com/reel/{shortcode}/"
    if not _looks_like_reel_url(source_url):
        return None

    hashtags = _extract_hashtags(caption)

    return {
        "platform": "instagram",
        "source_url": source_url,
        "author_username": username or None,
        "views": views,
        "likes": likes,
        "comments": comments,
        "shares": 0,
        "saves": 0,
        "engagement_rate": round(((likes + comments) / views) * 100, 3) if views > 0 else None,
        "caption": caption,
        "hook": _extract_hook(caption),
        "hashtags": " ".join(f"#{h}" for h in hashtags[:15]) if hashtags else None,
        "transcript": "",
        "content_type": "reel",
        "topic": keyword or tag,
        "thumbnail_url": thumbnail,
        "raw": {
            "keyword": keyword,
            "tag": tag,
            "shortcode": shortcode,
            "video_url": video_url,
            "typename": node.get("__typename"),
            "source": "instagram_keyword_scrape",
        },
    }


def _extract_video_url(node: dict[str, Any]) -> str | None:
    versions = node.get("video_versions") or []
    if isinstance(versions, list) and versions:
        best = max(versions, key=lambda v: int((v or {}).get("width") or 0))
        url = (best or {}).get("url")
        if url:
            return str(url)
    for key in ("video_url", "video_dash_url"):
        val = node.get(key)
        if isinstance(val, str) and val.startswith("http"):
            return val
    return None


def _shortcode_from_url(source_url: str) -> str | None:
    """Extract reel/post shortcode from instagram.com URLs (/reel/, /reels/, /p/, /tv/)."""
    m = re.search(r"/(?:reels?|p|tv)/([^/?#]+)", source_url or "", re.I)
    return m.group(1) if m else None


def is_instagram_page_url(url: str) -> bool:
    """True for IG reel/post/share pages — not CDN direct media links."""
    u = (url or "").lower()
    if "instagram.com" not in u:
        return False
    if "cdninstagram.com" in u or "fbcdn.net" in u:
        return False
    if re.search(r"/(?:reels?|p|tv|share)/", u, re.I):
        return True
    # Bare profile links are not reel pages.
    return False


def normalize_instagram_reel_url(source_url: str) -> str:
    """Canonicalize /reels/ID/ to https://www.instagram.com/reel/ID/ (share URLs unchanged)."""
    url = (source_url or "").strip()
    shortcode = _shortcode_from_url(url)
    if shortcode:
        return f"https://www.instagram.com/reel/{shortcode}/"
    return url


def _write_netscape_cookies(cookies: dict[str, str], path: Path) -> None:
    lines = ["# Netscape HTTP Cookie File", ""]
    for name, value in cookies.items():
        if not name or not value:
            continue
        lines.append(
            f".instagram.com\tTRUE\t/\tTRUE\t0\t{name}\t{value}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _netscape_cookies_path(cookies: dict[str, str], tmp_dir: Path) -> Path | None:
    """Prefer INSTAGRAM_COOKIES_FILE when set; otherwise write cookies to a temp file."""
    cookie_file = (os.environ.get("INSTAGRAM_COOKIES_FILE") or "").strip()
    if cookie_file and Path(cookie_file).is_file():
        return Path(cookie_file)
    env_raw = (os.environ.get("INSTAGRAM_COOKIES") or "").strip()
    if env_raw and _looks_like_cookie_file_path(env_raw) and Path(env_raw).is_file():
        return Path(env_raw)
    if not cookies.get("sessionid"):
        return None
    path = tmp_dir / "instagram_cookies.txt"
    _write_netscape_cookies(cookies, path)
    return path


def _ytdlp_cookies_from_browser() -> str | None:
    for key in (
        "INSTAGRAM_COOKIES_FROM_BROWSER",
        "INSTAGRAM_BROWSER",
        "YTDLP_COOKIES_FROM_BROWSER",
    ):
        val = (os.environ.get(key) or "").strip()
        if val:
            return val
    return None


def _yt_dlp_available() -> bool:
    try:
        r = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--version"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return r.returncode == 0
    except Exception:
        return False


def _download_ig_cdn_bytes(
    url: str,
    session: requests.Session,
    *,
    max_bytes: int = 24 * 1024 * 1024,
) -> tuple[bytes, str] | None:
    headers = _browser_headers(referer="https://www.instagram.com/")
    try:
        resp = session.get(url, headers=headers, timeout=60, stream=True)
        if resp.status_code != 200:
            return None
        chunks: list[bytes] = []
        size = 0
        for chunk in resp.iter_content(chunk_size=65536):
            if not chunk:
                continue
            size += len(chunk)
            if size > max_bytes:
                return None
            chunks.append(chunk)
        data = b"".join(chunks)
        if len(data) < 1024:
            return None
        ctype = (resp.headers.get("Content-Type") or "video/mp4").split(";")[0].strip()
        if not ctype.startswith("video/"):
            ctype = "video/mp4"
        return data, ctype
    except Exception:
        return None


def _unescape_ig_url(url: str) -> str:
    return (
        (url or "")
        .replace("\\u0026", "&")
        .replace("\\/", "/")
        .replace("\\u003d", "=")
        .strip()
    )


def _extract_video_urls_from_html(html: str) -> list[str]:
    if not html:
        return []
    patterns = (
        r'"video_url"\s*:\s*"([^"]+)"',
        r'"contentUrl"\s*:\s*"([^"]+)"',
        r'property="og:video(?::secure_url)?"\s+content="([^"]+)"',
        r'"playback_url"\s*:\s*"([^"]+)"',
    )
    found: list[str] = []
    seen: set[str] = set()
    for pat in patterns:
        for m in re.finditer(pat, html, re.I):
            u = _unescape_ig_url(m.group(1))
            if not u.startswith("http") or u in seen:
                continue
            if "cdninstagram" not in u and "fbcdn.net" not in u:
                continue
            seen.add(u)
            found.append(u)
    return found


def _get_reel_video_url_from_embed(shortcode: str, session: requests.Session) -> str | None:
    for path in (f"/p/{shortcode}/embed/", f"/reel/{shortcode}/embed/"):
        try:
            resp = session.get(
                f"https://www.instagram.com{path}",
                timeout=IG_TIMEOUT_S,
                headers={"Referer": "https://www.instagram.com/"},
            )
            if resp.status_code != 200:
                continue
            for url in _extract_video_urls_from_html(resp.text):
                return url
        except Exception:
            continue
    return None


def _get_reel_video_url_from_oembed(shortcode: str, session: requests.Session) -> str | None:
    page_url = f"https://www.instagram.com/reel/{shortcode}/"
    try:
        resp = session.get(
            "https://api.instagram.com/oembed",
            params={"url": page_url, "omitscript": "true"},
            timeout=IG_TIMEOUT_S,
        )
        if resp.status_code != 200:
            return None
        html = (resp.json() or {}).get("html") or ""
        for url in _extract_video_urls_from_html(html):
            return url
    except Exception:
        return None
    return None


def _is_proxy_provider_billing_error(err: str) -> bool:
    """True when the proxy gateway itself failed (billing/auth), not Instagram."""
    lower = (err or "").lower()
    if "payment required" in lower and ("proxy" in lower or "tunnel" in lower or "402" in lower):
        return True
    if "tunnel connection failed: 402" in lower:
        return True
    if "407 proxy authentication" in lower or "proxy authentication required" in lower:
        return True
    return False


def _attempts_show_proxy_billing_failure(attempts: list[str]) -> bool:
    return any(_is_proxy_provider_billing_error(a) for a in attempts)


def _format_rapidapi_download_failure(
    *,
    shortcode: str | None,
    attempts: list[str],
) -> str:
    code = f" (shortcode: {shortcode})" if shortcode else ""
    base = (
        "Instagram reel download via RapidAPI (instagram120) failed. "
        "Verify RAPIDAPI_KEY on the server, your instagram120 subscription, and the reel URL, "
        "or upload the MP4 file."
    )
    msg = f"{base}{code}"
    rapid_attempts = [a for a in attempts if a.startswith("instagram120:")]
    tail_src = rapid_attempts or attempts
    if tail_src:
        tail = "; ".join(tail_src[-3:])
        if _env_truthy("INSTAGRAM_DOWNLOAD_DEBUG"):
            return f"{msg} [{tail}]"
        return f"{msg} Details: {tail}"
    return msg


def _format_ig_download_failure(
    *,
    shortcode: str | None,
    has_cookies: bool,
    attempts: list[str],
) -> str:
    code = f" (shortcode: {shortcode})" if shortcode else ""
    proxy_n = len(_ig_proxy_list_normalized())
    proxy_billing = _attempts_show_proxy_billing_failure(attempts)
    if proxy_n:
        label = "proxy" if proxy_n == 1 else "proxies"
        if proxy_billing:
            proxy_note = (
                f" Proxy provider returned HTTP 402 (subscription expired or out of credits)"
                f" — did not retry all {proxy_n} {label}."
            )
        else:
            proxy_note = f" Tried {proxy_n} configured {label}."
    else:
        proxy_note = (
            " No residential proxy configured — set INSTAGRAM_PROXIES or META_AD_LIBRARY_PROXIES on Railway."
        )
    apify_hint = ""
    if not ig_download_status().get("apify_fallback"):
        apify_hint = " Enable INSTAGRAM_DOWNLOAD_VIA_APIFY=true and APIFY_TOKEN on Railway for Apify fallback."
    rapid_hint = ""
    if not ig_download_status().get("instagram120_configured"):
        rapid_hint = " Or set RAPIDAPI_KEY for instagram120 (no proxy required)."
    if proxy_billing:
        base = (
            "Residential proxy provider rejected connections (HTTP 402 Payment Required — "
            "subscription expired or out of credits, e.g. NodeMaven). Top up your proxy account,"
            f"{apify_hint}{rapid_hint} Export fresh Instagram cookies if needed, or upload the MP4."
        )
    elif has_cookies:
        base = (
            "Instagram blocked download with the current session/proxy combo. "
            "Export fresh cookies (sessionid + csrftoken), verify your residential proxy pool,"
            f"{apify_hint}{rapid_hint} or upload the MP4 file."
        )
    else:
        base = (
            "Instagram requires login for this reel. Set INSTAGRAM_COOKIES or INSTAGRAM_SESSION_ID "
            f"plus a residential proxy on the server,{apify_hint} or upload the video file."
        )
    msg = f"{base}{proxy_note}{code}"
    if attempts:
        tail = "; ".join(attempts[-3:])
        if os.environ.get("INSTAGRAM_DOWNLOAD_DEBUG"):
            return f"{msg} [{tail}]"
        return f"{msg} Last attempts: {tail}"
    return msg


def _read_ytdlp_output_file(
    out_dir: Path,
    *,
    max_bytes: int,
) -> tuple[bytes, str] | tuple[None, str]:
    candidates = sorted(
        [
            p
            for p in out_dir.iterdir()
            if p.is_file() and p.suffix.lower() in (".mp4", ".webm", ".mkv", ".mov")
        ],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        return None, "no video file produced"
    data = candidates[0].read_bytes()
    if len(data) < 1024:
        return None, "file too small"
    if len(data) > max_bytes:
        return None, f"exceeds {max_bytes // (1024 * 1024)}MB"
    ext = candidates[0].suffix.lower()
    mime = "video/mp4" if ext == ".mp4" else "video/webm"
    return data, mime


def _ytdlp_download_to_bytes(
    url: str,
    *,
    max_bytes: int,
    cookies_path: Path | None = None,
    cookies_from_browser: str | None = None,
    proxy_url: str | None = None,
) -> tuple[bytes, str] | tuple[None, str]:
    if not _yt_dlp_available():
        return None, "yt-dlp not installed"

    with tempfile.TemporaryDirectory(prefix="ig_reel_") as tmp:
        out_dir = Path(tmp)
        out_template = str(out_dir / "%(id)s.%(ext)s")
        cmd: list[str] = [
            sys.executable,
            "-m",
            "yt_dlp",
            "--no-warnings",
            "--no-playlist",
            "-f",
            "best[ext=mp4]/best[ext=mp4]/best",
            "-o",
            out_template,
            url,
        ]
        if cookies_path and cookies_path.is_file():
            cmd.extend(["--cookies", str(cookies_path)])
        elif cookies_from_browser:
            cmd.extend(["--cookies-from-browser", cookies_from_browser])
        picked_proxy = proxy_url if proxy_url is not None else ig_proxy_url()
        if picked_proxy:
            cmd.extend(["--proxy", picked_proxy])

        pool_n = max(len(_ig_proxy_list_normalized()), 1)
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=_ytdlp_timeout_s(proxy_count=pool_n),
            )
        except subprocess.TimeoutExpired:
            return None, "timed out"
        except Exception as exc:
            return None, str(exc)[:120]

        if result.returncode != 0:
            err = (result.stderr or result.stdout or "yt-dlp failed").strip()
            err = err.splitlines()[-1] if err else "yt-dlp failed"
            return None, err[:200]

        return _read_ytdlp_output_file(out_dir, max_bytes=max_bytes)


def _ytdlp_download_with_proxy_rotation(
    url: str,
    *,
    max_bytes: int,
    cookies_path: Path | None = None,
    cookies_from_browser: str | None = None,
    label: str,
    attempts: list[str],
    proxy_order: list[str],
) -> tuple[bytes, str] | None:
    last_err = "yt-dlp failed"
    pool = _ig_proxy_list_normalized()
    pool_n = max(len(pool), 1)
    for idx, proxy in enumerate(proxy_order, start=1):
        result = _ytdlp_download_to_bytes(
            url,
            max_bytes=max_bytes,
            cookies_path=cookies_path,
            cookies_from_browser=cookies_from_browser,
            proxy_url=proxy,
        )
        if result[0] is not None:
            return result
        last_err = result[1]
        if _is_proxy_provider_billing_error(last_err):
            short = "proxy subscription expired (402 Payment Required)"
            if pool_n > 1:
                attempts.append(f"{label}: proxy {idx}/{pool_n}: {short}")
                skipped = pool_n - idx
                if skipped > 0:
                    attempts.append(
                        f"{label}: skipped {skipped} more proxies (same provider billing error)"
                    )
            else:
                attempts.append(f"{label}: {short}")
            break
        if pool_n > 1:
            attempts.append(f"{label}: proxy {idx}/{pool_n}: {last_err}")
        else:
            attempts.append(f"{label}: {last_err}")
    return None


def _try_apify_instagram_download(
    url: str,
    *,
    max_bytes: int,
    shortcode: str | None,
    attempts: list[str],
) -> tuple[bytes, str] | None:
    """Run Apify actor when configured; append attempt notes on failure."""
    try:
        from instagram_apify_scraper import (
            download_reel_bytes_via_apify,
            instagram_apify_available,
        )

        if not instagram_apify_available():
            return None
        apify = download_reel_bytes_via_apify(url, max_bytes=max_bytes)
        if apify[0] is not None:
            logger.info("Instagram reel downloaded via apify shortcode=%s", shortcode)
            return apify
        attempts.append(f"apify: {apify[1]}")
    except Exception as exc:
        attempts.append(f"apify: {exc}")
    return None


def resolve_instagram_reel_bytes(
    source_url: str,
    *,
    max_bytes: int = 24 * 1024 * 1024,
) -> tuple[bytes, str] | tuple[None, str]:
    """
    Multi-method Instagram reel download. Shared by clone_reel and content_analyst.

    Order: instagram120 (RapidAPI) → CDN (session) → IG API/embed → yt-dlp → Apify.
    """
    global _last_ig_download_method
    _last_ig_download_method = ""

    url = (source_url or "").strip()
    if not url or "instagram.com" not in url.lower():
        return None, "Not an Instagram URL"

    canonical = normalize_instagram_reel_url(url)
    shortcode = _shortcode_from_url(canonical)
    cookies = build_ig_cookies()
    has_session = bool(cookies.get("sessionid"))
    attempts: list[str] = []
    proxy_order = _ig_proxy_attempt_order()
    proxy_pool = _ig_proxy_list_normalized()

    def _success(data: tuple[bytes, str], method: str) -> tuple[bytes, str]:
        global _last_ig_download_method
        _last_ig_download_method = method
        return data

    # 0) RapidAPI instagram120 (primary — no cookies/proxies required)
    rapid_configured = _instagram120_configured()
    if rapid_configured:
        try:
            from instagram120_client import download_reel_bytes_via_instagram120

            ig120 = download_reel_bytes_via_instagram120(
                canonical if is_instagram_page_url(canonical) else url,
                max_bytes=max_bytes,
            )
            if ig120[0] is not None:
                logger.info(
                    "Instagram reel downloaded via instagram120 shortcode=%s",
                    shortcode,
                )
                return _success(ig120, "instagram120")
            attempts.append(f"instagram120: {ig120[1]}")
        except Exception as exc:
            attempts.append(f"instagram120: {exc}")

        if not _ytdlp_fallback_enabled():
            logger.warning(
                "Instagram reel download failed via instagram120 shortcode=%s attempts=%s",
                shortcode,
                attempts[:4],
            )
            return None, _format_rapidapi_download_failure(
                shortcode=shortcode,
                attempts=attempts,
            )

    def _try_cdn_with_proxies(
        video_url: str,
        cookie_jar: dict[str, str],
        label: str,
    ) -> tuple[bytes, str] | None:
        for idx, proxy in enumerate(proxy_order, start=1):
            session = build_session(cookie_jar, proxy_url=proxy)
            downloaded = _download_ig_cdn_bytes(video_url, session, max_bytes=max_bytes)
            if downloaded:
                logger.info("Instagram reel downloaded via %s shortcode=%s", label, shortcode)
                return _success(downloaded, label)
            if len(proxy_pool) > 1:
                attempts.append(f"{label}: cdn failed proxy {idx}/{len(proxy_pool)}")
            else:
                attempts.append(f"{label}: cdn download failed")
        return None

    # 1) Authenticated API → CDN (rotate proxy per attempt)
    if has_session:
        for idx, proxy in enumerate(proxy_order, start=1):
            session = build_session(cookies, proxy_url=proxy)
            video_url = get_reel_video_url(canonical, session=session)
            if video_url:
                got = _try_cdn_with_proxies(video_url, cookies, "api")
                if got:
                    return got
            elif idx == 1:
                attempts.append("api: no video url")

    # 2) Embed / oEmbed HTML (works for some public reels with or without cookies)
    if shortcode:
        cookie_jar = cookies if has_session else {}
        for label, fetch_fn in (
            (
                "embed",
                lambda sess: _get_reel_video_url_from_embed(shortcode, sess),
            ),
            (
                "oembed",
                lambda sess: _get_reel_video_url_from_oembed(shortcode, sess),
            ),
        ):
            embed_url: str | None = None
            for proxy in proxy_order:
                try:
                    sess = build_session(cookie_jar, proxy_url=proxy)
                    embed_url = fetch_fn(sess)
                except Exception as exc:
                    attempts.append(f"{label}: {exc}")
                    embed_url = None
                if embed_url:
                    break
            if embed_url:
                got = _try_cdn_with_proxies(embed_url, cookie_jar, label)
                if got:
                    return got

    # 3–5) yt-dlp (skipped when RapidAPI is configured unless INSTAGRAM_YTDLP_FALLBACK=true)
    ytdlp_url = canonical if is_instagram_page_url(canonical) else url
    if _ytdlp_fallback_enabled():
        with tempfile.TemporaryDirectory(prefix="ig_ck_") as ck_tmp:
            cookie_path = _netscape_cookies_path(cookies, Path(ck_tmp))
            if cookie_path:
                ytdlp = _ytdlp_download_with_proxy_rotation(
                    ytdlp_url,
                    max_bytes=max_bytes,
                    cookies_path=cookie_path,
                    label="yt-dlp+cookies",
                    attempts=attempts,
                    proxy_order=proxy_order,
                )
                if ytdlp is not None:
                    logger.info(
                        "Instagram reel downloaded via yt-dlp+cookies shortcode=%s",
                        shortcode,
                    )
                    return _success(ytdlp, "yt-dlp+cookies")
                if _attempts_show_proxy_billing_failure(attempts):
                    apify_url = canonical if is_instagram_page_url(canonical) else url
                    apify_early = _try_apify_instagram_download(
                        apify_url,
                        max_bytes=max_bytes,
                        shortcode=shortcode,
                        attempts=attempts,
                    )
                    if apify_early is not None:
                        return _success(apify_early, "apify")

        browser = _ytdlp_cookies_from_browser()
        if browser:
            ytdlp = _ytdlp_download_with_proxy_rotation(
                ytdlp_url,
                max_bytes=max_bytes,
                cookies_from_browser=browser,
                label=f"yt-dlp+browser({browser})",
                attempts=attempts,
                proxy_order=proxy_order,
            )
            if ytdlp is not None:
                logger.info(
                    "Instagram reel downloaded via yt-dlp+browser(%s) shortcode=%s",
                    browser,
                    shortcode,
                )
                return _success(ytdlp, f"yt-dlp+browser({browser})")

        ytdlp = _ytdlp_download_with_proxy_rotation(
            ytdlp_url,
            max_bytes=max_bytes,
            label="yt-dlp",
            attempts=attempts,
            proxy_order=proxy_order,
        )
        if ytdlp is not None:
            logger.info("Instagram reel downloaded via yt-dlp shortcode=%s", shortcode)
            return _success(ytdlp, "yt-dlp")

    # 6) Apify (residential proxy on Apify infra — uses credits, not a free unlimited path)
    apify_url = canonical if is_instagram_page_url(canonical) else url
    apify = _try_apify_instagram_download(
        apify_url,
        max_bytes=max_bytes,
        shortcode=shortcode,
        attempts=attempts,
    )
    if apify is not None:
        return _success(apify, "apify")

    logger.warning(
        "Instagram reel download failed shortcode=%s attempts=%s",
        shortcode,
        attempts[:6],
    )
    return None, _format_ig_download_failure(
        shortcode=shortcode,
        has_cookies=has_session,
        attempts=attempts,
    )


def download_instagram_reel_bytes(
    source_url: str,
    *,
    max_bytes: int = 24 * 1024 * 1024,
) -> tuple[bytes, str] | tuple[None, str]:
    """Backward-compatible entry: delegates to resolve_instagram_reel_bytes."""
    return resolve_instagram_reel_bytes(source_url, max_bytes=max_bytes)


def get_reel_video_url(
    source_url: str,
    *,
    session: requests.Session | None = None,
) -> str | None:
    """Resolve downloadable MP4 CDN URL for an Instagram reel (session cookies strongly recommended)."""
    source_url = normalize_instagram_reel_url(source_url)
    shortcode = _shortcode_from_url(source_url)
    if not shortcode:
        return None

    cookies = build_ig_cookies()
    sess = session or (build_session(cookies) if cookies else build_session({}))

    endpoints = [
        f"https://www.instagram.com/api/v1/media/shortcode/{shortcode}/info/",
        f"https://www.instagram.com/p/{shortcode}/?__a=1&__d=dis",
        f"https://www.instagram.com/reel/{shortcode}/?__a=1&__d=dis",
        f"https://www.instagram.com/api/v1/media/{shortcode}/info/",
    ]
    for api_url in endpoints:
        data = _safe_json_get(sess, api_url)
        if not data:
            continue
        items = data.get("items") or []
        if items and isinstance(items[0], dict):
            v = _extract_video_url(items[0])
            if v:
                return v
        node = (data.get("graphql") or {}).get("shortcode_media") or data.get("shortcode_media")
        if isinstance(node, dict):
            v = _extract_video_url(node)
            if v:
                return v
        media = data.get("media")
        if isinstance(media, dict):
            v = _extract_video_url(media)
            if v:
                return v

    embed_url = _get_reel_video_url_from_embed(shortcode, sess)
    if embed_url:
        return embed_url
    return _get_reel_video_url_from_oembed(shortcode, sess)


def _fetch_tag_payloads(session: requests.Session, tag: str) -> list[tuple[str, dict[str, Any]]]:
    urls = [
        (
            "web_info",
            f"https://www.instagram.com/api/v1/tags/web_info/?tag_name={quote(tag)}",
        ),
        (
            "legacy_a",
            f"https://www.instagram.com/explore/tags/{quote(tag)}/?__a=1&__d=dis",
        ),
    ]
    out: list[tuple[str, dict[str, Any]]] = []
    for source, url in urls:
        data = _safe_json_get(session, url)
        if data:
            out.append((source, data))
    return out


def scrape_instagram_reels_by_keywords(
    keywords: list[str],
    *,
    per_keyword_limit: int = 8,
    relevance_by_keyword: dict[str, dict[str, Any]] | None = None,
) -> ScrapeResult:
    cleaned = [_clean_keyword(k) for k in keywords if _clean_keyword(k)]
    if not cleaned:
        return ScrapeResult(items=[], sources=[], seed_urls=[], errors=["No valid keywords"])

    cookies = build_ig_cookies()
    if not cookies.get("sessionid"):
        return ScrapeResult(
            items=[],
            sources=[],
            seed_urls=[],
            errors=[
                "Missing Instagram session — set INSTAGRAM_COOKIES, INSTAGRAM_SESSION_ID, or IG_SESSIONID"
            ],
        )

    session = build_session(cookies)
    all_items: list[dict[str, Any]] = []
    all_sources: set[str] = set()
    seed_urls: list[str] = []
    errors: list[str] = []
    dedupe_urls: set[str] = set()
    scraped_total = 0
    matched_total = 0
    filtered_out = 0
    scan_cap = max(per_keyword_limit * 6, 24)
    profiles_raw = relevance_by_keyword or {}

    for keyword in cleaned:
        tokens = _keyword_tokens(keyword)
        profile = ScrapeRelevanceProfile.from_dict(profiles_raw.get(keyword))
        if profile is None:
            for key, cfg in profiles_raw.items():
                if _clean_keyword(key) == _clean_keyword(keyword):
                    profile = ScrapeRelevanceProfile.from_dict(cfg)
                    break
        tags = [keyword]
        discovered = _search_tag_candidates(session, keyword, tokens=tokens)
        for t in discovered:
            if t not in tags:
                tags.append(t)
        tags = tags[:3]

        keyword_items: list[dict[str, Any]] = []
        for tag in tags:
            payloads = _fetch_tag_payloads(session, tag)
            if not payloads:
                errors.append(f"No payload for tag '{tag}'")
                continue
            for source, payload in payloads:
                all_sources.add(f"instagram_{source}")
                for node in _iter_tag_media_nodes(payload):
                    try:
                        item = _node_to_item(node, keyword, tag)
                    except Exception as exc:
                        errors.append(f"parse_node_failed:{exc}")
                        continue
                    if not item:
                        continue
                    url = item.get("source_url") or ""
                    if not url or url in dedupe_urls:
                        continue
                    scraped_total += 1
                    rel_score = score_item_relevance(item, tokens, profile)
                    min_score = profile.min_score if profile else 2
                    if rel_score < min_score:
                        filtered_out += 1
                        continue
                    raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
                    raw["relevance_score"] = rel_score
                    raw["scrape_tag"] = tag
                    item["raw"] = raw
                    dedupe_urls.add(url)
                    keyword_items.append(item)
                    matched_total += 1
                    seed_urls.append(url)
                    if len(keyword_items) >= scan_cap:
                        break
                if len(keyword_items) >= scan_cap:
                    break
            if len(keyword_items) >= scan_cap:
                break

        keyword_items.sort(
            key=lambda x: (
                int((x.get("raw") or {}).get("relevance_score") or 0),
                _safe_int(x.get("views"), 0),
                _safe_int(x.get("likes"), 0),
                _safe_int(x.get("comments"), 0),
            ),
            reverse=True,
        )
        all_items.extend(keyword_items[:per_keyword_limit])

    return ScrapeResult(
        items=all_items,
        sources=sorted(all_sources),
        seed_urls=seed_urls,
        errors=errors,
        scraped_total=scraped_total,
        matched_total=matched_total,
        filtered_out=filtered_out,
    )
