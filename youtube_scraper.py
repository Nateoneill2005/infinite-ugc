"""YouTube / Shorts video download for Clone Reel via yt-dlp + residential proxies."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from music_full_track import COOKIES_BROWSER, COOKIES_FILE

YOUTUBE_SHORTS_MAX_S = int(os.environ.get("CLONE_REEL_YOUTUBE_MAX_S", "180"))


def _clone_reel_proxies() -> list[str]:
    try:
        from instagram_scraper import ig_proxy_list

        return ig_proxy_list()
    except Exception:
        return []


def is_youtube_url(url: str) -> bool:
    u = (url or "").strip().lower()
    if not u.startswith("http"):
        return False
    return any(
        host in u
        for host in (
            "youtube.com",
            "youtu.be",
            "youtube-nocookie.com",
            "m.youtube.com",
        )
    )


def is_youtube_shorts_url(url: str) -> bool:
    u = (url or "").strip().lower()
    return is_youtube_url(u) and ("/shorts/" in u or "youtube.com/shorts/" in u)


def normalize_youtube_url(url: str) -> str:
    """Return canonical watch/shorts URL when possible."""
    u = (url or "").strip()
    if not u:
        return u
    m = re.search(r"youtu\.be/([A-Za-z0-9_-]{6,})", u, re.I)
    if m:
        return f"https://www.youtube.com/watch?v={m.group(1)}"
    return u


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


def download_youtube_video_bytes(
    source_url: str,
    *,
    max_bytes: int = 24 * 1024 * 1024,
    max_duration_s: int | None = None,
) -> tuple[bytes, str] | tuple[None, str]:
    """Download YouTube or YouTube Shorts video via yt-dlp + optional residential proxies."""
    url = normalize_youtube_url((source_url or "").strip())
    if not is_youtube_url(url):
        return None, "Not a YouTube URL"

    if not _yt_dlp_available():
        return None, "yt-dlp not installed (pip install yt-dlp)"

    max_dur = max_duration_s if max_duration_s is not None else YOUTUBE_SHORTS_MAX_S
    proxies = _clone_reel_proxies()
    proxy_attempts: list[str | None] = proxies if proxies else [None]

    player_clients = ["android,web", "ios,mweb", "tv_embedded,web"]
    if COOKIES_FILE or COOKIES_BROWSER:
        player_clients = ["web"] + player_clients

    last_err = ""
    for proxy_url in proxy_attempts:
        for clients in player_clients:
            with tempfile.TemporaryDirectory(prefix="yt_clone_") as tmp:
                out_dir = Path(tmp)
                out_template = str(out_dir / "%(id)s.%(ext)s")
                cmd = [
                    sys.executable,
                    "-m",
                    "yt_dlp",
                    "--no-warnings",
                    "--no-playlist",
                    "-f",
                    "best[ext=mp4]/best[height<=1080]/best",
                    "-o",
                    out_template,
                    "--match-filter",
                    f"duration <= {max_dur}",
                    "--extractor-args",
                    f"youtube:player_client={clients}",
                ]
                if COOKIES_FILE:
                    cmd.extend(["--cookies", COOKIES_FILE])
                elif COOKIES_BROWSER:
                    cmd.extend(["--cookies-from-browser", COOKIES_BROWSER])
                if proxy_url:
                    cmd.extend(["--proxy", proxy_url])
                cmd.append(url)

                try:
                    result = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        timeout=180,
                    )
                except subprocess.TimeoutExpired:
                    last_err = "YouTube download timed out"
                    continue
                except Exception as exc:
                    last_err = f"YouTube download failed: {exc}"
                    continue

                if result.returncode != 0:
                    err = (result.stderr or result.stdout or "yt-dlp failed").strip()
                    last_err = err.splitlines()[-1] if err else "yt-dlp failed"
                    continue

                candidates = sorted(
                    [
                        p
                        for p in out_dir.iterdir()
                        if p.is_file()
                        and p.suffix.lower() in (".mp4", ".webm", ".mkv", ".mov")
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
                    return None, f"Video exceeds {max_bytes // (1024 * 1024)}MB — upload the file instead"
                ext = candidates[0].suffix.lower()
                mime = "video/mp4" if ext == ".mp4" else "video/webm"
                return data, mime

    proxy_note = ""
    if not proxies:
        proxy_note = " Set INSTAGRAM_PROXIES (or META_AD_LIBRARY_PROXIES) on the server."
    return None, f"Could not download YouTube video: {(last_err or 'yt-dlp failed')[:220]}{proxy_note}"
