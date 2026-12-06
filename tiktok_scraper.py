"""TikTok content scraper — FYP + hashtag feeds via cookies + GB proxy."""
from __future__ import annotations

import logging
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests

from tiktok_sounds import (
    _session,
    extract_ytdlp_info,
    load_tiktok_proxies,
    netscape_cookies_path,
    tiktok_configured,
    video_id_from_url,
)

logger = logging.getLogger(__name__)

TIKTOK_TIMEOUT_S = 30
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


@dataclass
class ScrapeResult:
    items: list[dict[str, Any]]
    sources: list[str]
    seed_urls: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    scraped_total: int = 0
    matched_total: int = 0
    filtered_out: int = 0


def _clean_hashtag(keyword: str) -> str:
    k = (keyword or "").strip().lower().lstrip("#")
    k = re.sub(r"\s+", "", k)
    return re.sub(r"[^a-z0-9_]", "", k)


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


def _extract_hashtags_from_desc(desc: str) -> list[str]:
    if not desc:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for m in re.finditer(r"#([a-zA-Z0-9_]{2,64})", desc):
        h = m.group(1).lower()
        if h not in seen:
            seen.add(h)
            out.append(h)
    return out


def _hashtags_from_item(it: dict[str, Any]) -> list[str]:
    tags: list[str] = []
    seen: set[str] = set()

    def add(name: str) -> None:
        n = _clean_hashtag(name)
        if n and n not in seen:
            seen.add(n)
            tags.append(n)

    for extra in it.get("textExtra") or []:
        if not isinstance(extra, dict):
            continue
        if extra.get("hashtagName"):
            add(str(extra["hashtagName"]))
        elif extra.get("type") == 1 and extra.get("hashtagName"):
            add(str(extra["hashtagName"]))

    for ch in it.get("challenges") or []:
        if isinstance(ch, dict) and ch.get("title"):
            add(str(ch["title"]))

    for h in _extract_hashtags_from_desc(str(it.get("desc") or "")):
        add(h)
    return tags


def _url_from_addr(val: Any) -> str | None:
    if isinstance(val, str) and val.startswith("http"):
        return val
    if isinstance(val, list):
        for u in val:
            if isinstance(u, str) and u.startswith("http"):
                return u
    if isinstance(val, dict):
        for key in ("urlList", "UrlList", "url_list"):
            urls = val.get(key)
            if isinstance(urls, list):
                for u in urls:
                    if isinstance(u, str) and u.startswith("http"):
                        return u
    return None


def _extract_video_url(it: dict[str, Any]) -> str | None:
    video = it.get("video") if isinstance(it.get("video"), dict) else {}
    for key in ("playAddr", "downloadAddr", "playApi"):
        url = _url_from_addr(video.get(key))
        if url:
            return url
    bitrate = video.get("bitrateInfo") or video.get("bitrate")
    if isinstance(bitrate, list):
        for entry in bitrate:
            if not isinstance(entry, dict):
                continue
            play = entry.get("PlayAddr") or entry.get("playAddr")
            url = _url_from_addr(play)
            if url:
                return url
    return None


def _extract_thumbnail(it: dict[str, Any]) -> str | None:
    video = it.get("video") if isinstance(it.get("video"), dict) else {}
    for key in ("cover", "dynamicCover", "originCover", "zoomCover"):
        url = _url_from_addr(video.get(key))
        if url:
            return url
    return None


def _extract_hook(caption: str) -> str:
    txt = (caption or "").strip()
    if not txt:
        return ""
    line = txt.splitlines()[0].strip()
    if len(line) <= 140:
        return line
    return f"{line[:137].rstrip()}..."


def _video_id(it: dict[str, Any]) -> str:
    return str(it.get("id") or it.get("aweme_id") or "").strip()


def _source_url(it: dict[str, Any]) -> str | None:
    vid = _video_id(it)
    author = (it.get("author") or {}).get("uniqueId") or ""
    if author and vid:
        return f"https://www.tiktok.com/@{author}/video/{vid}"
    if vid:
        return f"https://www.tiktok.com/video/{vid}"
    return None


def item_to_scraped_row(it: dict[str, Any], keyword: str | None = None) -> dict[str, Any] | None:
    """Map TikTok API item to scraped_content shape."""
    source_url = _source_url(it)
    if not source_url:
        return None

    stats = it.get("stats") or it.get("statistics") or {}
    author = it.get("author") or {}
    username = (author.get("uniqueId") or author.get("nickname") or "").strip()
    caption = str(it.get("desc") or it.get("title") or "").strip()
    hashtags = _hashtags_from_item(it)
    views = _safe_int(stats.get("playCount") or stats.get("viewCount"), 0)
    likes = _safe_int(stats.get("diggCount") or stats.get("likeCount"), 0)
    comments = _safe_int(stats.get("commentCount"), 0)
    shares = _safe_int(stats.get("shareCount"), 0)
    video_url = _extract_video_url(it)

    return {
        "platform": "tiktok",
        "source_url": source_url,
        "author_username": username or None,
        "views": views,
        "likes": likes,
        "comments": comments,
        "shares": shares,
        "saves": _safe_int(stats.get("collectCount"), 0),
        "engagement_rate": round(((likes + comments + shares) / views) * 100, 3) if views > 0 else None,
        "caption": caption,
        "hook": _extract_hook(caption),
        "hashtags": " ".join(f"#{h}" for h in hashtags[:15]) if hashtags else None,
        "transcript": "",
        "content_type": "tiktok",
        "topic": keyword or (hashtags[0] if hashtags else None),
        "thumbnail_url": _extract_thumbnail(it),
        "video_url": video_url,
        "raw": {
            "keyword": keyword,
            "video_id": _video_id(it),
            "video_url": video_url,
            "source": "tiktok_keyword_scrape",
            "item": it,
        },
    }


def _pick_proxy(proxy: str | None = None) -> str | None:
    if proxy:
        return proxy
    proxies = load_tiktok_proxies()
    return proxies[0] if proxies else None


def _fetch_item_list(
    session: requests.Session,
    url: str,
    params: dict[str, Any],
) -> tuple[list[dict[str, Any]], str | None]:
    try:
        resp = session.get(url, params=params, timeout=TIKTOK_TIMEOUT_S)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        return [], str(exc)

    items = data.get("itemList") or data.get("items") or []
    if not isinstance(items, list):
        return [], "unexpected_item_list_shape"
    return [x for x in items if isinstance(x, dict)], None


def scrape_tiktok_fyp(
    per_keyword_limit: int = 8,
    proxy: str | None = None,
) -> ScrapeResult:
    """GET recommend/item_list (authenticated FYP)."""
    proxy = _pick_proxy(proxy)
    session = _session(proxy)
    count = max(1, min(per_keyword_limit, 30))
    items, err = _fetch_item_list(
        session,
        "https://www.tiktok.com/api/recommend/item_list/",
        {"aid": 1988, "count": count},
    )
    errors: list[str] = []
    if err:
        errors.append(f"fyp:{err}")

    rows: list[dict[str, Any]] = []
    seed_urls: list[str] = []
    seen: set[str] = set()
    for it in items:
        row = item_to_scraped_row(it, keyword="trending")
        if not row:
            continue
        vid = str((row.get("raw") or {}).get("video_id") or "")
        if not vid or vid in seen:
            continue
        seen.add(vid)
        rows.append(row)
        seed_urls.append(row["source_url"])
        if len(rows) >= per_keyword_limit:
            break

    return ScrapeResult(
        items=rows,
        sources=["tiktok_fyp"],
        seed_urls=seed_urls,
        errors=errors,
        scraped_total=len(items),
        matched_total=len(rows),
    )


def scrape_tiktok_by_hashtag(
    tag: str,
    limit: int = 8,
    proxy: str | None = None,
) -> ScrapeResult:
    """Try challenge/item_list API for a hashtag."""
    tag = _clean_hashtag(tag)
    if not tag:
        return ScrapeResult(items=[], sources=[], errors=["empty_hashtag"])

    proxy = _pick_proxy(proxy)
    session = _session(proxy)
    errors: list[str] = []
    sources: list[str] = []

    challenge_id: str | None = None
    try:
        detail = session.get(
            "https://www.tiktok.com/api/challenge/detail/",
            params={"challengeName": tag, "aid": 1988},
            timeout=TIKTOK_TIMEOUT_S,
        )
        if detail.status_code == 200:
            data = detail.json()
            ch = (data.get("challengeInfo") or {}).get("challenge") or data.get("challenge") or {}
            if isinstance(ch, dict):
                challenge_id = str(ch.get("id") or ch.get("cid") or "").strip() or None
            sources.append("tiktok_challenge_detail")
        else:
            errors.append(f"challenge_detail_http_{detail.status_code}")
    except Exception as exc:
        errors.append(f"challenge_detail:{exc}")

    items: list[dict[str, Any]] = []
    if challenge_id:
        batch, err = _fetch_item_list(
            session,
            "https://www.tiktok.com/api/challenge/item_list/",
            {
                "aid": 1988,
                "challengeID": challenge_id,
                "count": max(1, min(limit, 30)),
                "cursor": 0,
            },
        )
        if err:
            errors.append(f"challenge_items:{err}")
        else:
            items = batch
            sources.append("tiktok_challenge_item_list")

    if not items:
        batch, err = _fetch_item_list(
            session,
            "https://www.tiktok.com/api/tag/item_list/",
            params={"aid": 1988, "tagName": tag, "count": max(1, min(limit, 30))},
        )
        if err:
            errors.append(f"tag_items:{err}")
        elif batch:
            items = batch
            sources.append("tiktok_tag_item_list")

    rows: list[dict[str, Any]] = []
    seed_urls: list[str] = []
    seen: set[str] = set()
    for it in items:
        row = item_to_scraped_row(it, keyword=tag)
        if not row:
            continue
        vid = str((row.get("raw") or {}).get("video_id") or "")
        if not vid or vid in seen:
            continue
        seen.add(vid)
        rows.append(row)
        seed_urls.append(row["source_url"])
        if len(rows) >= limit:
            break

    return ScrapeResult(
        items=rows,
        sources=sources or ["tiktok_hashtag"],
        seed_urls=seed_urls,
        errors=errors,
        scraped_total=len(items),
        matched_total=len(rows),
    )


def scrape_tiktok_by_keywords(
    keywords: list[str],
    *,
    per_keyword_limit: int = 8,
    fyp_top_up: bool = True,
) -> ScrapeResult:
    """Hashtag scrape per keyword; optional FYP top-up; dedupe by video_id."""
    cleaned = [_clean_hashtag(k) for k in keywords if _clean_hashtag(k)]
    if not cleaned:
        cleaned = ["trending"]

    proxy = _pick_proxy()
    all_items: list[dict[str, Any]] = []
    all_sources: set[str] = set()
    seed_urls: list[str] = []
    errors: list[str] = []
    dedupe_ids: set[str] = set()
    scraped_total = 0
    matched_total = 0

    for keyword in cleaned:
        if keyword == "trending":
            result = scrape_tiktok_fyp(per_keyword_limit=per_keyword_limit, proxy=proxy)
        else:
            result = scrape_tiktok_by_hashtag(keyword, limit=per_keyword_limit, proxy=proxy)

        errors.extend(result.errors)
        all_sources.update(result.sources)
        scraped_total += result.scraped_total

        keyword_rows: list[dict[str, Any]] = []
        for row in result.items:
            vid = str((row.get("raw") or {}).get("video_id") or "")
            if not vid or vid in dedupe_ids:
                continue
            dedupe_ids.add(vid)
            keyword_rows.append(row)
            seed_urls.append(row.get("source_url") or "")
            matched_total += 1
            if len(keyword_rows) >= per_keyword_limit:
                break
        all_items.extend(keyword_rows)

    if fyp_top_up and len(all_items) < per_keyword_limit and cleaned != ["trending"]:
        need = per_keyword_limit - len(all_items)
        fyp = scrape_tiktok_fyp(per_keyword_limit=max(need, 3), proxy=proxy)
        errors.extend(fyp.errors)
        all_sources.update(fyp.sources)
        scraped_total += fyp.scraped_total
        for row in fyp.items:
            if len(all_items) >= per_keyword_limit * max(len(cleaned), 1):
                break
            vid = str((row.get("raw") or {}).get("video_id") or "")
            if not vid or vid in dedupe_ids:
                continue
            dedupe_ids.add(vid)
            all_items.append(row)
            seed_urls.append(row.get("source_url") or "")
            matched_total += 1

    return ScrapeResult(
        items=all_items,
        sources=sorted(all_sources),
        seed_urls=seed_urls,
        errors=errors,
        scraped_total=scraped_total,
        matched_total=matched_total,
    )


def get_tiktok_video_url(source_url: str) -> str | None:
    """Resolve downloadable MP4 URL (CDN from item or yt-dlp)."""
    url = (source_url or "").strip()
    if not url or "tiktok.com" not in url.lower():
        return None

    proxies = load_tiktok_proxies()
    ok, info, _err = extract_ytdlp_info(url, proxies=proxies)
    if ok and isinstance(info, dict):
        formats = info.get("formats") or []
        best: dict[str, Any] | None = None
        for fmt in formats:
            if not isinstance(fmt, dict):
                continue
            if fmt.get("vcodec") == "none":
                continue
            f_url = fmt.get("url")
            if not isinstance(f_url, str) or not f_url.startswith("http"):
                continue
            height = int(fmt.get("height") or 0)
            if best is None or height > int(best.get("height") or 0):
                best = fmt
        if best:
            return str(best["url"])
        direct = info.get("url")
        if isinstance(direct, str) and direct.startswith("http"):
            return direct

    cookies = netscape_cookies_path()
    if not cookies:
        return None

    proxy = proxies[0] if proxies else None
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--no-warnings",
        "--no-playlist",
        "--get-url",
        "-f",
        "best[ext=mp4]/best",
        "--cookies",
        str(cookies),
    ]
    if proxy:
        cmd.extend(["--proxy", proxy])
    cmd.append(url)
    try:
        import subprocess

        r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if r.returncode == 0:
            line = (r.stdout or "").strip().splitlines()[0].strip()
            if line.startswith("http"):
                return line
    except Exception as exc:
        logger.debug("yt-dlp get-url failed for %s: %s", url[:60], exc)

    return None


def download_tiktok_video_bytes(
    source_url: str,
    *,
    max_bytes: int = 24 * 1024 * 1024,
) -> tuple[bytes, str] | tuple[None, str]:
    """Download TikTok video via yt-dlp + cookies (for content_analyst)."""
    url = (source_url or "").strip()
    if not url or "tiktok.com" not in url.lower():
        return None, "Not a TikTok URL"

    cookies = netscape_cookies_path()
    if not cookies:
        return None, "TikTok cookies missing (TIKTOK_COOKIES_FILE)"

    proxies = load_tiktok_proxies()
    proxy_attempts: list[str | None] = proxies if proxies else [None]

    last_err = "yt-dlp failed"
    for proxy in proxy_attempts:
        with tempfile.TemporaryDirectory(prefix="tiktok_vid_") as tmp:
            out_dir = Path(tmp)
            out_template = str(out_dir / "%(id)s.%(ext)s")
            vid = video_id_from_url(url)
            if vid:
                out_template = str(out_dir / f"{vid}.%(ext)s")

            cmd = [
                sys.executable,
                "-m",
                "yt_dlp",
                "--no-warnings",
                "--no-playlist",
                "-f",
                "best[ext=mp4]/best",
                "-o",
                out_template,
                "--cookies",
                str(cookies),
            ]
            if proxy:
                cmd.extend(["--proxy", proxy])
            cmd.append(url)

            try:
                import subprocess

                result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            except subprocess.TimeoutExpired:
                last_err = "TikTok download timed out"
                continue
            except Exception as exc:
                last_err = f"TikTok download failed: {exc}"
                continue

            if result.returncode != 0:
                err = (result.stderr or result.stdout or "yt-dlp failed").strip()
                last_err = err.splitlines()[-1] if err else "yt-dlp failed"
                continue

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
                last_err = "No video file produced"
                continue
            data = candidates[0].read_bytes()
            if len(data) < 1024:
                last_err = "Downloaded file too small"
                continue
            if len(data) > max_bytes:
                return None, f"Video exceeds {max_bytes // (1024 * 1024)}MB"
            ext = candidates[0].suffix.lower()
            mime = "video/mp4" if ext == ".mp4" else "video/webm"
            return data, mime

    proxy_note = ""
    if not proxies:
        proxy_note = " Set INSTAGRAM_PROXIES on the server (same pool as Instagram)."
    return None, f"Could not download TikTok video: {last_err[:200]}{proxy_note}"
