"""TikTok trending sound discovery — cookies + residential proxy required.

Licensing: TikTok sounds are platform/user-licensed. YOU are responsible for sync
and publishing rights on commercial UGC.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

import requests

from music import MUSIC_DIR
from music_full_track import load_youtube_proxies, parse_nodemaven_proxy

ROOT = Path(__file__).resolve().parent
DEFAULT_OUT = MUSIC_DIR / ".tiktok"
NETSCAPE_COOKIES = ROOT / "data" / ".tiktok_cookies.txt"
JSON_COOKIES = ROOT / "data" / ".tiktok_cookies.json"
PROXY_FILE_GB = ROOT / "data" / ".tiktok_test_proxies_gb.txt"
PROXY_FILE_US = ROOT / "data" / ".tiktok_test_proxies.txt"

_TRENDING_CACHE: dict[str, Any] | None = None


def _redact_proxy(url: str | None) -> str:
    if not url:
        return "direct"
    return re.sub(r":([^:@/]+)@", ":***@", url)


def load_proxies_from_file(path: str | Path) -> list[str]:
    """Load NodeMaven host:port:user:pass lines into http proxy URLs."""
    p = Path(path)
    if not p.exists():
        return []
    urls: list[str] = []
    seen: set[str] = set()
    for line in p.read_text(encoding="utf-8").splitlines():
        url = parse_nodemaven_proxy(line)
        if url and url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def load_tiktok_proxies(*, proxy_file: str | Path | None = None) -> list[str]:
    """Residential proxy pool — same as Instagram (INSTAGRAM_PROXIES / META_AD_LIBRARY_PROXIES)."""
    if proxy_file:
        return load_proxies_from_file(proxy_file)
    try:
        from instagram_scraper import ig_proxy_list

        ig = ig_proxy_list()
        if ig:
            return ig
    except Exception:
        pass
    env_file = os.environ.get("TIKTOK_PROXY_FILE", "").strip()
    if env_file:
        return load_proxies_from_file(env_file)
    env_proxies = load_youtube_proxies()
    if env_proxies:
        return env_proxies
    if PROXY_FILE_GB.exists():
        return load_proxies_from_file(PROXY_FILE_GB)
    if PROXY_FILE_US.exists():
        return load_proxies_from_file(PROXY_FILE_US)
    return []


def netscape_cookies_path() -> Path | None:
    explicit = os.environ.get("TIKTOK_COOKIES_FILE", "").strip()
    if explicit and Path(explicit).exists():
        return Path(explicit)
    if NETSCAPE_COOKIES.exists():
        return NETSCAPE_COOKIES
    return None


def load_requests_cookies(path: Path | None = None) -> dict[str, str]:
    """Parse Netscape cookies.txt into a dict for requests."""
    p = path or netscape_cookies_path()
    if not p or not p.exists():
        return {}
    out: dict[str, str] = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7:
            out[parts[5]] = parts[6]
    return out


def perf_feed_video_ids(cookies: dict[str, str] | None = None) -> list[str]:
    """Video IDs from perf_feed_cache cookie (may 404 without @username)."""
    cookies = cookies or load_requests_cookies()
    raw = cookies.get("perf_feed_cache", "")
    if not raw:
        return []
    try:
        data = json.loads(urllib.parse.unquote(raw))
    except (json.JSONDecodeError, TypeError):
        return []
    ids = data.get("itemIds") or data.get("item_ids") or []
    return [str(x) for x in ids if x]


def _session(proxy: str | None = None) -> requests.Session:
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://www.tiktok.com/",
        }
    )
    s.cookies.update(load_requests_cookies())
    if proxy:
        s.proxies.update({"http": proxy, "https": proxy})
    return s


def tiktok_configured() -> bool:
    """True when Netscape cookies exist for authenticated TikTok access."""
    return netscape_cookies_path() is not None


def normalize_sound_meta(
    info: dict[str, Any] | None = None,
    *,
    feed: dict[str, Any] | None = None,
    video_id: str = "",
    url: str = "",
    duration_s: float | None = None,
) -> dict[str, Any]:
    """Unified song display fields: title + artist (TikTok sound, not video caption when possible)."""
    info = info or {}
    feed = feed or {}
    music_title = (feed.get("music_title") or "").strip()
    music_author = (feed.get("music_author") or "").strip()
    ytdlp_track = (info.get("track") or "").strip()
    ytdlp_artist = (info.get("artist") or "").strip()
    video_title = (info.get("title") or "").strip()

    title = music_title or ytdlp_track or video_title or "TikTok sound"
    artist = music_author or ytdlp_artist or (info.get("creator") or info.get("uploader") or "").strip()
    if not artist:
        artist = (feed.get("author") or "Unknown artist").strip()

    vid = str(video_id or info.get("id") or feed.get("video_id") or "").strip()
    music_id = str(feed.get("music_id") or info.get("music_id") or "").strip()

    dur = duration_s
    if dur is None:
        try:
            dur = float(info.get("duration") or 0) or None
        except (TypeError, ValueError):
            dur = None

    return {
        "title": title,
        "artist": artist,
        "video_id": vid,
        "music_id": music_id,
        "duration_s": dur,
        "url": url or feed.get("url") or info.get("webpage_url") or "",
        "video_author": (feed.get("author") or info.get("uploader") or info.get("creator") or "").strip(),
        "source": "tiktok",
    }


def _metadata_path_for_audio(audio_path: Path) -> Path:
    return audio_path.with_suffix(".json")


def save_sound_metadata(audio_path: Path, meta: dict[str, Any]) -> Path:
    """Write sidecar JSON next to the m4a/mp3 file."""
    path = _metadata_path_for_audio(audio_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        **meta,
        "audio_file": audio_path.name,
        "saved_at": int(__import__("time").time()),
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_sound_metadata(audio_path: Path) -> dict[str, Any] | None:
    path = _metadata_path_for_audio(audio_path)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def list_cached_sounds(limit: int = 50) -> list[dict[str, Any]]:
    """Library entries with title/artist from sidecar JSON."""
    out_dir = DEFAULT_OUT
    if not out_dir.exists():
        return []
    rows: list[dict[str, Any]] = []
    for audio in sorted(out_dir.glob("*.m4a"), key=lambda p: p.stat().st_mtime, reverse=True):
        meta = load_sound_metadata(audio) or {}
        rel = f".tiktok/{audio.name}"
        rows.append(
            {
                "title": meta.get("title") or audio.stem,
                "artist": meta.get("artist") or "Unknown artist",
                "video_id": meta.get("video_id") or audio.stem,
                "music_id": meta.get("music_id") or "",
                "duration_s": meta.get("duration_s"),
                "url": meta.get("url") or "",
                "local_file": rel,
                "audio_path": str(audio),
                "size_bytes": audio.stat().st_size,
            }
        )
        if len(rows) >= limit:
            break
    return rows


def video_id_from_url(url: str) -> str:
    m = re.search(r"/video/(\d+)", url or "")
    return m.group(1) if m else ""


def extract_ytdlp_info(
    url: str,
    *,
    proxies: list[str] | None = None,
) -> tuple[bool, dict[str, Any], str]:
    """Fetch yt-dlp JSON metadata without downloading."""
    cookies = netscape_cookies_path()
    if not cookies:
        return False, {}, "cookies missing"

    proxy_list = proxies if proxies is not None else load_tiktok_proxies()
    attempts: list[str | None] = list(proxy_list) if proxy_list else [None]
    last_err = ""

    for proxy in attempts:
        cmd = [
            sys.executable,
            "-m",
            "yt_dlp",
            "--no-warnings",
            "--no-playlist",
            "--dump-single-json",
            "--skip-download",
            "--cookies",
            str(cookies),
        ]
        if proxy:
            cmd.extend(["--proxy", proxy])
        cmd.append(url)
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            last_err = "metadata timed out"
            continue
        if r.returncode != 0:
            last_err = (r.stderr or r.stdout or "yt-dlp failed")[-500:]
            continue
        try:
            return True, json.loads(r.stdout), ""
        except json.JSONDecodeError as exc:
            return False, {}, str(exc)

    return False, {}, last_err or "metadata failed"


def _probe_duration(path: Path) -> float | None:
    try:
        r = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if r.returncode != 0:
            return None
        return float(r.stdout.strip() or 0)
    except Exception:
        return None


def build_music_selection(
    meta: dict[str, Any],
    audio_path: Path,
    *,
    segment_duration_s: float = 30.0,
) -> dict[str, Any]:
    """Shape for episode config music_selection (UGC mux)."""
    dur = meta.get("duration_s")
    if dur is None:
        dur = _probe_duration(audio_path)
    try:
        total = float(dur or 0)
    except (TypeError, ValueError):
        total = 0.0
    seg_dur = min(max(1.0, segment_duration_s), total or segment_duration_s)
    start = 0.0
    if total > seg_dur + 1:
        start = max(0.0, (total - seg_dur) / 2)

    rel = f".tiktok/{audio_path.name}"
    track_key = meta.get("music_id") or meta.get("video_id") or audio_path.stem

    return {
        "genres": ["tiktok"],
        "track_id": f"tiktok_{track_key}",
        "title": meta.get("title") or "TikTok sound",
        "artist": meta.get("artist") or "Unknown artist",
        "source": "tiktok",
        "source_label": "TikTok viral sound",
        "local_file": rel,
        "tiktok_video_id": meta.get("video_id") or "",
        "tiktok_music_id": meta.get("music_id") or "",
        "tiktok_url": meta.get("url") or "",
        "segment": {
            "start_s": round(start, 2),
            "end_s": round(start + seg_dur, 2),
            "duration_s": round(seg_dur, 2),
            "label": "TikTok sound",
            "reason": "Full TikTok audio bed (verify sync rights for paid ads)",
        },
        "segment_start_s": round(start, 2),
        "segment_end_s": round(start + seg_dur, 2),
        "segment_duration_s": round(seg_dur, 2),
        "segment_label": "TikTok sound",
        "preview_limited": False,
        "mux_note": "TikTok sound — you are responsible for sync/publishing rights on commercial UGC.",
        "auto_volume": True,
    }


def fetch_recommend_urls(
    *,
    count: int = 5,
    proxy: str | None = None,
) -> list[dict[str, Any]]:
    """Authenticated FYP feed — returns share URLs with author + music metadata."""
    sess = _session(proxy)
    try:
        resp = sess.get(
            "https://www.tiktok.com/api/recommend/item_list/",
            params={"aid": 1988, "count": count},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        return [{"error": str(exc)}]

    items = data.get("itemList") or []
    out: list[dict[str, Any]] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        author = (it.get("author") or {}).get("uniqueId") or ""
        vid = str(it.get("id") or "")
        if not author or not vid:
            continue
        music = it.get("music") or {}
        music_title = (music.get("title") or "").strip()
        music_author = (music.get("authorName") or music.get("author") or "").strip()
        row = {
            "url": f"https://www.tiktok.com/@{author}/video/{vid}",
            "video_id": vid,
            "author": author,
            "music_id": str(music.get("id") or ""),
            "music_title": music_title,
            "music_author": music_author,
        }
        row["title"] = music_title or "TikTok sound"
        row["artist"] = music_author or author or "Unknown artist"
        out.append(row)
    return out


def discover_video_urls(
    *,
    proxy: str | None = None,
    include_perf_feed: bool = True,
) -> list[str]:
    """Collect candidate TikTok video URLs (feed first, then bare perf_feed IDs)."""
    urls: list[str] = []
    seen: set[str] = set()

    for row in fetch_recommend_urls(proxy=proxy):
        u = row.get("url")
        if u and u not in seen:
            seen.add(u)
            urls.append(u)

    if include_perf_feed:
        for vid in perf_feed_video_ids():
            u = f"https://www.tiktok.com/video/{vid}"
            if u not in seen:
                seen.add(u)
                urls.append(u)
    return urls


def download_audio(
    url: str,
    *,
    out_dir: str | Path | None = None,
    proxies: list[str] | None = None,
    max_seconds: int | None = None,
    feed_hint: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Download audio from a TikTok video URL via yt-dlp.

    Returns {ok, path, title, artist, metadata, music_selection, error, proxy}.
    Writes {video_id}.json sidecar with song name + artist.
    """
    out = Path(out_dir or DEFAULT_OUT)
    out.mkdir(parents=True, exist_ok=True)
    cookies = netscape_cookies_path()
    if not cookies:
        return {"ok": False, "error": "TIKTOK_COOKIES_FILE / data/.tiktok_cookies.txt missing"}

    proxy_list = proxies if proxies is not None else load_tiktok_proxies()
    attempts: list[str | None] = list(proxy_list) if proxy_list else [None]

    max_s = max_seconds or int(os.environ.get("TIKTOK_TEST_MAX_SECONDS", "60"))
    last_err = ""
    expected_id = video_id_from_url(url) or (feed_hint or {}).get("video_id", "")

    for proxy in attempts:
        out_tpl = str(out / "%(id)s.%(ext)s")
        if expected_id:
            out_tpl = str(out / f"{expected_id}.%(ext)s")

        cmd = [
            sys.executable,
            "-m",
            "yt_dlp",
            "--no-warnings",
            "--no-playlist",
            "--cookies",
            str(cookies),
            "--write-info-json",
            "-f",
            "bestaudio/best",
            "-x",
            "--audio-format",
            "m4a",
            "--audio-quality",
            "5",
            "-o",
            out_tpl,
            "--download-sections",
            f"*0-{max_s}",
        ]
        if proxy:
            cmd.extend(["--proxy", proxy])
        cmd.append(url)

        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            last_err = "yt-dlp timed out"
            continue

        if r.returncode != 0:
            # Retry without download-sections
            cmd2 = [c for c in cmd if c != "--download-sections" and not c.startswith("*0-")]
            try:
                r = subprocess.run(cmd2, capture_output=True, text=True, timeout=180)
            except subprocess.TimeoutExpired:
                last_err = "yt-dlp timed out"
                continue

        if r.returncode != 0:
            last_err = (r.stderr or r.stdout or "yt-dlp failed")[-600:]
            continue

        path: Path | None = None
        if expected_id:
            for ext in ("m4a", "mp3", "opus", "webm"):
                candidate = out / f"{expected_id}.{ext}"
                if candidate.exists() and candidate.stat().st_size > 1000:
                    path = candidate
                    break
        if path is None:
            candidates = sorted(
                [p for p in out.glob("*.m4a") if p.is_file()],
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if candidates and candidates[0].stat().st_mtime > __import__("time").time() - 120:
                path = candidates[0]

        if path and path.exists():
            info: dict[str, Any] = {}
            info_path = path.with_suffix(".info.json")
            if info_path.exists():
                try:
                    info = json.loads(info_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    info = {}
            if not info:
                ok_meta, info, _meta_err = extract_ytdlp_info(url, proxies=[proxy] if proxy else [])
                if not ok_meta:
                    info = {}
            meta = normalize_sound_meta(
                info,
                feed=feed_hint,
                video_id=path.stem,
                url=url,
                duration_s=_probe_duration(path),
            )
            # Fallback: @creator from URL when sound artist unknown
            if meta.get("artist") in ("Unknown artist", "", "kayteeloryn") or not meta.get("artist"):
                m_user = re.search(r"tiktok\.com/@([^/]+)/video/", url)
                if m_user and meta.get("artist") in ("Unknown artist", ""):
                    meta["video_author"] = meta.get("video_author") or m_user.group(1)
            save_sound_metadata(path, meta)
            return {
                "ok": True,
                "path": str(path),
                "size_bytes": path.stat().st_size,
                "proxy": _redact_proxy(proxy),
                "url": url,
                "title": meta["title"],
                "artist": meta["artist"],
                "metadata": meta,
                "music_selection": build_music_selection(meta, path),
            }
        last_err = "no output file"

    return {"ok": False, "error": last_err, "proxy": _redact_proxy(attempts[-1] if attempts else None)}


def feed_hint_for_url(url: str, *, proxy: str | None = None) -> dict[str, Any] | None:
    """Match FYP feed row for a video URL (best source for music_title / music_author)."""
    vid = video_id_from_url(url)
    if not vid:
        return None
    for row in fetch_recommend_urls(count=30, proxy=proxy):
        if str(row.get("video_id")) == vid:
            return row
    return None


def download_sound_for_ugc(
    url: str,
    *,
    segment_duration_s: float = 30.0,
    feed_hint: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Download + metadata + music_selection ready for UGC build."""
    if feed_hint is None:
        proxies = load_tiktok_proxies()
        proxy = proxies[0] if proxies else None
        feed_hint = feed_hint_for_url(url, proxy=proxy)
    dl = download_audio(url, feed_hint=feed_hint)
    if not dl.get("ok"):
        return dl
    path = Path(dl["path"])
    meta = dl.get("metadata") or {}
    sel = build_music_selection(meta, path, segment_duration_s=segment_duration_s)
    dl["music_selection"] = sel
    return dl


def fetch_trending(
    *,
    limit: int = 5,
    proxy_file: str | Path | None = None,
    download: bool = False,
    out_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Trending from authenticated FYP; optionally download first track's audio."""
    global _TRENDING_CACHE
    proxies = load_tiktok_proxies(proxy_file=proxy_file)
    proxy = proxies[0] if proxies else None
    items = fetch_recommend_urls(count=limit, proxy=proxy)
    items = [x for x in items if "url" in x]

    result: dict[str, Any] = {
        "ok": bool(items),
        "source": "tiktok_recommend_api",
        "proxy": _redact_proxy(proxy),
        "items": items[:limit],
    }

    if download and items:
        dl = download_audio(
            items[0]["url"],
            out_dir=out_dir,
            proxies=proxies,
            feed_hint=items[0],
        )
        result["download"] = dl
        result["ok"] = result["ok"] and dl.get("ok", False)

    _TRENDING_CACHE = result
    return result


def get_cached_trending() -> dict[str, Any] | None:
    return _TRENDING_CACHE
