"""Resolve full-length music beds after Spotify/iTunes identification.

Spotify Web API only exposes ~30s preview URLs (licensing). When enabled, this module
searches YouTube for the same track and downloads audio via yt-dlp for segment mux.

YOU are responsible for sync rights on commercial UGC. Use licensed libraries
(Epidemic, Artlist) or tracks you own when publishing ads.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from music import MUSIC_DIR, extract_segment

ROOT = Path(__file__).resolve().parent
YOUTUBE_COOKIES_JSON_PATH = ROOT / "data" / ".youtube_cookies.json"
YOUTUBE_COOKIES_NETSCAPE_PATH = ROOT / "data" / ".youtube_cookies.txt"

FULL_CACHE = MUSIC_DIR / ".full_tracks"
FULL_CACHE.mkdir(parents=True, exist_ok=True)

YOUTUBE_SEARCH_ENABLED = os.environ.get("MUSIC_YOUTUBE_FULL", "1").strip().lower() in (
    "1", "true", "yes", "on",
)
MAX_TRACK_MB = int(os.environ.get("MUSIC_YOUTUBE_MAX_MB", "25"))
COOKIES_BROWSER = os.environ.get("MUSIC_YOUTUBE_COOKIES_BROWSER", "").strip()
COOKIES_FILE = os.environ.get("MUSIC_YOUTUBE_COOKIES_FILE", "").strip()
DURATION_TOLERANCE_S = float(os.environ.get("MUSIC_YOUTUBE_DURATION_TOLERANCE_S", "45"))
# Optional curl_cffi browser impersonation (e.g. chrome131). Leave empty unless curl_cffi targets work on the host.
YOUTUBE_IMPERSONATE = os.environ.get("MUSIC_YOUTUBE_IMPERSONATE", "").strip()

_impersonate_targets_cache: list[str] | None = None


def _json_cookie_to_netscape_line(c: dict[str, Any]) -> str | None:
    domain = (c.get("domain") or c.get("host") or "").strip()
    name = (c.get("name") or "").strip()
    value = c.get("value")
    if value is None or not domain or not name:
        return None
    if isinstance(value, (dict, list)):
        value = json.dumps(value, separators=(",", ":"))
    else:
        value = str(value)
    path = (c.get("path") or "/").strip() or "/"
    secure = "TRUE" if c.get("secure") else "FALSE"
    http_only = bool(c.get("httpOnly") or c.get("httponly"))
    host_only = bool(c.get("hostOnly"))
    if not host_only and not domain.startswith("."):
        domain = f".{domain.lstrip('.')}"
    include_sub = "FALSE" if host_only else "TRUE"
    expiry = c.get("expirationDate") or c.get("expires") or c.get("expiry") or 0
    try:
        exp = int(float(expiry))
    except (TypeError, ValueError):
        exp = 0
    if exp <= 0:
        exp = 2147483647
    prefix = "#HttpOnly_" if http_only else ""
    return f"{prefix}{domain}\t{include_sub}\t{path}\t{secure}\t{exp}\t{name}\t{value}"


def write_netscape_cookies_from_json(raw: list[Any], out_path: Path) -> bool:
    lines = ["# Netscape HTTP Cookie File", "# Generated for yt-dlp --cookies"]
    for item in raw:
        if not isinstance(item, dict):
            continue
        line = _json_cookie_to_netscape_line(item)
        if line:
            lines.append(line)
    if len(lines) <= 2:
        return False
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return True


def resolve_youtube_cookies_file() -> str:
    """Resolve Netscape cookies path from env, JSON env, or data/.youtube_cookies.json."""
    explicit = COOKIES_FILE.strip()
    if explicit:
        p = Path(explicit)
        if not p.is_absolute():
            p = (ROOT / p).resolve()
        if p.is_file():
            return str(p)

    json_env = os.environ.get("MUSIC_YOUTUBE_COOKIES_JSON", "").strip()
    if json_env:
        try:
            raw = json.loads(json_env)
            if isinstance(raw, list) and write_netscape_cookies_from_json(raw, YOUTUBE_COOKIES_NETSCAPE_PATH):
                return str(YOUTUBE_COOKIES_NETSCAPE_PATH)
        except Exception:
            pass

    if YOUTUBE_COOKIES_JSON_PATH.is_file():
        try:
            raw = json.loads(YOUTUBE_COOKIES_JSON_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, list) and write_netscape_cookies_from_json(raw, YOUTUBE_COOKIES_NETSCAPE_PATH):
                return str(YOUTUBE_COOKIES_NETSCAPE_PATH)
        except Exception:
            pass

    if YOUTUBE_COOKIES_NETSCAPE_PATH.is_file():
        return str(YOUTUBE_COOKIES_NETSCAPE_PATH)
    return ""


def parse_nodemaven_proxy(entry: str) -> str | None:
    """Parse host:port:user:pass (NodeMaven) into http://user:pass@host:port for yt-dlp."""
    raw = (entry or "").strip()
    if not raw or raw.startswith("#"):
        return None
    if raw.startswith(("http://", "https://", "socks5://", "socks5h://")):
        return raw
    parts = raw.split(":", 3)
    if len(parts) != 4:
        return None
    host, port, user, password = (p.strip() for p in parts)
    if not all((host, port, user, password)):
        return None
    user_enc = quote(user, safe="")
    pass_enc = quote(password, safe="")
    return f"http://{user_enc}:{pass_enc}@{host}:{port}"


def load_youtube_proxies() -> list[str]:
    """Load rotating proxy URLs from MUSIC_YOUTUBE_PROXIES (newline or comma separated)."""
    raw = os.environ.get("MUSIC_YOUTUBE_PROXIES", "").strip()
    if not raw:
        return []
    urls: list[str] = []
    seen: set[str] = set()
    for chunk in re.split(r"[\n,]+", raw):
        url = parse_nodemaven_proxy(chunk)
        if url and url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def load_all_youtube_proxies() -> list[str]:
    """MUSIC_YOUTUBE_PROXIES first, then Instagram/residential proxy envs as fallback."""
    urls = load_youtube_proxies()
    if urls:
        return urls
    try:
        from instagram_scraper import ig_proxy_list

        return ig_proxy_list()
    except Exception:
        return []


def _proxy_is_billing_error(err: str) -> bool:
    """NodeMaven and similar proxies return 402 when credits are exhausted."""
    low = (err or "").lower()
    return "402" in low or "payment required" in low


def summarize_yt_dlp_error(err: str, *, max_len: int = 200) -> str:
    """Extract a user-facing message from yt-dlp stderr (avoids traceback carets)."""
    if not (err or "").strip():
        return "YouTube download failed"
    lines: list[str] = []
    for raw in err.splitlines():
        line = raw.strip()
        if not line:
            continue
        if set(line) <= {"^", " ", "\t"}:
            continue
        if line.startswith("Traceback (most recent call last)"):
            continue
        if line.startswith('File "') and ", line" in line:
            continue
        lines.append(line)
    for line in reversed(lines):
        low = line.lower()
        if any(
            tok in low
            for tok in (
                "error",
                "unable",
                "sign in",
                "confirm you're not a bot",
                "bot",
                "402",
                "payment required",
                "http error",
                "private video",
                "unavailable",
            )
        ):
            if len(line) > max_len:
                return line[: max_len - 3].rstrip() + "..."
            return line
    pick = lines[-1] if lines else err.strip()
    if len(pick) > max_len:
        return pick[: max_len - 3].rstrip() + "..."
    return pick


def _is_impersonate_error(err: str) -> bool:
    low = (err or "").lower()
    return "impersonate target" in low or "list-impersonate-targets" in low


def list_available_impersonate_targets(*, refresh: bool = False) -> list[str]:
    """Parse `yt-dlp --list-impersonate-targets` for clients not marked unavailable."""
    global _impersonate_targets_cache
    if _impersonate_targets_cache is not None and not refresh:
        return _impersonate_targets_cache
    targets: list[str] = []
    try:
        r = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--list-impersonate-targets"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        for line in (r.stdout or "").splitlines():
            low = line.lower()
            if "(unavailable)" in low:
                continue
            parts = line.split()
            if not parts or parts[0] in ("Client", "[info]", "Available"):
                continue
            if parts[0].startswith("-"):
                continue
            client = parts[0].strip()
            if client:
                targets.append(client)
    except Exception:
        targets = []
    _impersonate_targets_cache = targets
    return targets


def resolve_impersonate_target() -> str | None:
    """Map MUSIC_YOUTUBE_IMPERSONATE env to an installed yt-dlp impersonate client, or None."""
    raw = (YOUTUBE_IMPERSONATE or "").strip()
    if not raw or raw.lower() in ("0", "false", "no", "off", "none"):
        return None
    available = list_available_impersonate_targets()
    if not available:
        return None
    want = raw.lower()
    for target in available:
        tl = target.lower()
        if tl == want or tl.startswith(want):
            return target
    for target in available:
        if want in target.lower():
            return target
    return None


def youtube_proxy_attempt_order() -> list[str | None]:
    """
    Order for yt-dlp attempts. Default: direct connection first, then configured proxies.
    Set MUSIC_YOUTUBE_PROXY_FIRST=1 to try proxies before direct (legacy behavior).
    """
    proxies = load_all_youtube_proxies()
    if os.environ.get("MUSIC_YOUTUBE_PROXY_FIRST", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    ):
        return proxies if proxies else [None]
    if not proxies:
        return [None]
    return [None, *proxies]


def youtube_full_enabled() -> bool:
    return YOUTUBE_SEARCH_ENABLED


def full_track_relative_path(path: Path | str) -> str | None:
    """Path relative to MUSIC_DIR for episode config storage."""
    p = Path(path)
    if not p.is_file():
        return None
    try:
        return str(p.relative_to(MUSIC_DIR)).replace("\\", "/")
    except ValueError:
        return None


def _safe_key(artist: str, title: str, spotify_id: str | None = None) -> str:
    raw = spotify_id or f"{artist}|{title}"
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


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


def _clean_title(title: str) -> str:
    t = (title or "").strip()
    t = re.split(r"\s*[\(\[]", t)[0].strip()
    t = re.sub(r"\s*(feat\.?|ft\.?)\s+.+$", "", t, flags=re.I).strip()
    return t


def build_youtube_search_queries(artist: str, title: str) -> list[str]:
    """Ordered search queries — official audio first, then broader matches."""
    a = (artist or "").strip()
    t = _clean_title(title)
    if not a and not t:
        return []
    queries: list[str] = []
    if a and t:
        queries.extend([
            f"{a} {t} official audio",
            f"{a} {t} audio",
            f"{a} - {t}",
            f'"{a}" "{t}"',
            f"{t} {a}",
            f"{a} {t}",
        ])
    elif t:
        queries.append(f"{t} official audio")
    elif a:
        queries.append(f"{a} official audio")
    seen: set[str] = set()
    out: list[str] = []
    for q in queries:
        qn = re.sub(r"\s+", " ", q).strip()
        if qn and qn.lower() not in seen:
            seen.add(qn.lower())
            out.append(qn)
    return out


def search_youtube_query(artist: str, title: str) -> str:
    """Primary search query (backward compatible)."""
    queries = build_youtube_search_queries(artist, title)
    return queries[0] if queries else ""


def _meta_path(key: str) -> Path:
    return FULL_CACHE / f"{key}.json"


def _load_cached_meta(key: str) -> dict[str, Any] | None:
    path = _meta_path(key)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _save_cached_meta(key: str, meta: dict[str, Any]) -> None:
    try:
        _meta_path(key).write_text(json.dumps(meta, indent=0), encoding="utf-8")
    except Exception:
        pass


def _probe_duration(path: Path) -> float:
    try:
        r = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return float(r.stdout.strip() or 0)
    except Exception:
        return 0.0


def _normalize_to_m4a(key: str, candidates: list[Path]) -> Path | None:
    if not candidates:
        return None
    dest = FULL_CACHE / f"{key}.m4a"
    if dest.exists() and dest.stat().st_size > 5000:
        return dest
    src = max(candidates, key=lambda p: p.stat().st_mtime)
    if src.suffix.lower() == ".m4a" and src.stat().st_size > 5000:
        if src != dest:
            try:
                src.replace(dest)
            except OSError:
                import shutil
                shutil.copy2(src, dest)
        return dest
    try:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(src),
            "-vn", "-acodec", "aac", "-b:a", "192k",
            str(dest),
        ], check=True, capture_output=True, timeout=120)
        return dest if dest.exists() and dest.stat().st_size > 5000 else None
    except Exception:
        return None


def _duration_matches(expected: float | None, actual: float) -> bool:
    if not expected or expected <= 0 or actual <= 0:
        return True
    return abs(actual - expected) <= max(DURATION_TOLERANCE_S, expected * 0.12)


def _parse_info_json(info_path: Path) -> dict[str, Any]:
    if not info_path.is_file():
        return {}
    try:
        data = json.loads(info_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _run_yt_dlp_once(
    target_url: str,
    out_template: str,
    info_json_path: Path,
    *,
    proxy_url: str | None,
    player_clients: str,
    impersonate: str | None = None,
) -> tuple[bool, str, dict[str, Any]]:
    def build_cmd(use_impersonate: str | None) -> list[str]:
        cookies_path = resolve_youtube_cookies_file()
        cmd = [
            sys.executable, "-m", "yt_dlp",
            "--no-warnings",
            "--no-playlist",
            "-f", "bestaudio[ext=m4a]/bestaudio/best",
            "-x",
            "--audio-format", "m4a",
            "--audio-quality", "0",
            "-o", out_template,
            "--max-filesize", f"{MAX_TRACK_MB}M",
            "--match-filter", "duration > 30 & duration < 900",
            "--extractor-args", f"youtube:player_client={player_clients}",
            "--write-info-json",
        ]
        if proxy_url:
            cmd.extend(["--proxy", proxy_url])
        if cookies_path:
            cmd.extend(["--cookies", cookies_path])
        elif COOKIES_BROWSER:
            cmd.extend(["--cookies-from-browser", COOKIES_BROWSER])
        elif use_impersonate:
            cmd.extend(["--impersonate", use_impersonate])
        cmd.append(target_url)
        return cmd

    cookies_path = resolve_youtube_cookies_file()
    impersonate_attempts: list[str | None] = []
    if impersonate is None and not cookies_path and not COOKIES_BROWSER:
        resolved = resolve_impersonate_target()
        if resolved:
            impersonate_attempts.append(resolved)
    elif impersonate:
        impersonate_attempts.append(impersonate)
    impersonate_attempts.append(None)

    last_err = ""
    for use_imp in impersonate_attempts:
        cmd = build_cmd(use_imp)
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if r.returncode != 0:
                raw = (r.stderr or r.stdout or "yt-dlp failed").strip()
                last_err = summarize_yt_dlp_error(raw, max_len=500)
                if use_imp and _is_impersonate_error(raw):
                    continue
                return False, last_err, {}
            info = _parse_info_json(info_json_path)
            if not info:
                jsons = sorted(
                    info_json_path.parent.glob("*.info.json"),
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                info = _parse_info_json(jsons[0]) if jsons else {}
            return True, "", info
        except subprocess.TimeoutExpired:
            return False, "YouTube download timed out", {}
        except Exception as exc:
            return False, str(exc), {}
    return False, last_err or "YouTube download failed", {}


def download_youtube_audio(
    *,
    artist: str,
    title: str,
    spotify_id: str | None = None,
    youtube_url: str | None = None,
    max_duration_s: float | None = None,
    expected_duration_s: float | None = None,
) -> dict[str, Any]:
    """
    Download full audio via yt-dlp (search or direct URL).
    Returns {ok, path, youtube_url, error, duration_s, full_track_path}.
    """
    if not youtube_full_enabled():
        return {"ok": False, "error": "MUSIC_YOUTUBE_FULL disabled", "source": "youtube"}

    if not _yt_dlp_available():
        return {
            "ok": False,
            "error": "yt-dlp not installed (pip install yt-dlp)",
            "source": "youtube",
        }

    key = _safe_key(artist, title, spotify_id)
    cached = FULL_CACHE / f"{key}.m4a"
    if cached.exists() and cached.stat().st_size > 5000:
        meta = _load_cached_meta(key) or {}
        dur = _probe_duration(cached)
        return {
            "ok": True,
            "path": str(cached),
            "full_track_path": full_track_relative_path(cached),
            "youtube_url": meta.get("youtube_url"),
            "duration_s": dur,
            "cached": True,
            "source": "youtube",
            "search_query": meta.get("search_query"),
        }

    out_template = str(FULL_CACHE / f"{key}.%(ext)s")
    info_json_path = FULL_CACHE / f"{key}.info.json"

    targets: list[tuple[str, str]] = []
    direct = (youtube_url or "").strip()
    if direct:
        targets.append((direct, "direct_url"))
    else:
        for q in build_youtube_search_queries(artist, title):
            targets.append((f"ytsearch1:{q}", q))

    player_clients_list = [
        "android,web",
        "ios,mweb",
        "tv_embedded,web",
        "web",
    ]
    if resolve_youtube_cookies_file() or COOKIES_BROWSER:
        player_clients_list = ["web"] + player_clients_list

    proxy_attempts = youtube_proxy_attempt_order()
    configured_proxies = [p for p in proxy_attempts if p is not None]
    proxies_skipped_billing = False

    last_err = ""
    attempts = 0
    for target_url, query_label in targets:
        for proxy_url in proxy_attempts:
            if proxies_skipped_billing and proxy_url is not None:
                continue
            for clients in player_clients_list:
                attempts += 1
                ok, err, info = _run_yt_dlp_once(
                    target_url,
                    out_template,
                    info_json_path,
                    proxy_url=proxy_url,
                    player_clients=clients,
                )
                if not ok:
                    last_err = err
                    if proxy_url and _proxy_is_billing_error(err):
                        proxies_skipped_billing = True
                    continue

                candidates = list(FULL_CACHE.glob(f"{key}.*"))
                candidates = [p for p in candidates if not p.name.endswith(".json")]
                normalized = _normalize_to_m4a(key, candidates)
                if not normalized:
                    last_err = "No audio file produced"
                    continue

                dur = _probe_duration(normalized)
                yt_dur = float(info.get("duration") or 0)
                if yt_dur > 0:
                    dur = yt_dur
                expected = expected_duration_s or max_duration_s
                if not _duration_matches(expected, dur):
                    last_err = (
                        f"Downloaded track duration {dur:.0f}s "
                        f"does not match expected {expected:.0f}s — trying next result"
                    )
                    try:
                        normalized.unlink(missing_ok=True)
                    except Exception:
                        pass
                    continue

                webpage_url = info.get("webpage_url") or info.get("original_url")
                meta = {
                    "youtube_url": webpage_url,
                    "title": info.get("title") or title,
                    "artist": info.get("artist") or info.get("uploader") or artist,
                    "duration_s": dur,
                    "search_query": query_label,
                    "id": info.get("id"),
                }
                _save_cached_meta(key, meta)

                return {
                    "ok": True,
                    "path": str(normalized),
                    "full_track_path": full_track_relative_path(normalized),
                    "youtube_url": webpage_url,
                    "duration_s": dur,
                    "cached": False,
                    "source": "youtube",
                    "search_query": query_label,
                    "proxies_tried": len(configured_proxies),
                    "attempts": attempts,
                    "video_title": info.get("title"),
                }

    hint = ""
    low_err = last_err.lower()
    if _is_impersonate_error(last_err):
        hint = (
            " Browser impersonation is unavailable on this server — unset MUSIC_YOUTUBE_IMPERSONATE "
            "or upload MUSIC_YOUTUBE_COOKIES_FILE (Netscape cookies.txt)."
        )
    elif "bot" in low_err or "sign in" in low_err:
        hint = (
            " Set MUSIC_YOUTUBE_COOKIES_FILE (Netscape cookies.txt) or "
            "MUSIC_YOUTUBE_COOKIES_BROWSER=chrome on the server."
        )
    proxy_note = ""
    billing_proxies = load_all_youtube_proxies()
    if _proxy_is_billing_error(last_err):
        proxy_note = (
            " MUSIC_YOUTUBE_PROXIES returned 402 Payment Required — renew proxy credits "
            "or remove the var to use direct YouTube only."
        )
    elif billing_proxies:
        proxy_note = f" Tried direct + {len(billing_proxies)} HTTP proxy(s)."
    elif not load_youtube_proxies():
        proxy_note = " Set MUSIC_YOUTUBE_PROXIES or INSTAGRAM_PROXIES for bot-check bypass."
    last_err = summarize_yt_dlp_error(last_err or "yt-dlp failed", max_len=220)
    return {
        "ok": False,
        "error": last_err + proxy_note + hint,
        "source": "youtube",
        "proxies_tried": len(billing_proxies),
        "proxies_billing_failed": _proxy_is_billing_error(last_err),
        "attempts": attempts,
    }


def lookup_cached_full_track(
    *,
    artist: str,
    title: str,
    spotify_id: str | None = None,
) -> dict[str, Any]:
    """Return full-track metadata only when already cached (no yt-dlp / network)."""
    key = _safe_key(artist, title, spotify_id)
    cached = FULL_CACHE / f"{key}.m4a"
    if not cached.is_file() or cached.stat().st_size <= 5000:
        return {"ok": False, "cached": False, "source": "youtube"}
    meta = _load_cached_meta(key) or {}
    dur = _probe_duration(cached)
    if meta.get("duration_s"):
        dur = dur or float(meta["duration_s"])
    return {
        "ok": True,
        "path": str(cached),
        "full_track_path": full_track_relative_path(cached),
        "youtube_url": meta.get("youtube_url"),
        "duration_s": dur,
        "cached": True,
        "source": "youtube",
        "search_query": meta.get("search_query"),
        "video_title": meta.get("title"),
    }


def resolve_full_track_for_selection(sel: dict[str, Any]) -> dict[str, Any]:
    """Try to obtain a full local audio file for music_selection."""
    artist = sel.get("artist") or (sel.get("track") or {}).get("artist") or ""
    title = sel.get("title") or (sel.get("track") or {}).get("title") or ""
    spotify_id = sel.get("spotify_id") or ""
    if spotify_id.startswith("spotify_"):
        spotify_id = spotify_id.replace("spotify_", "", 1)

    expected = sel.get("expected_duration_s") or sel.get("duration_s")
    try:
        expected_duration_s = float(expected) if expected else None
    except (TypeError, ValueError):
        expected_duration_s = None

    youtube_url = sel.get("youtube_url") or sel.get("full_track_url")
    if youtube_url:
        return download_youtube_audio(
            artist=artist,
            title=title,
            spotify_id=spotify_id or None,
            youtube_url=youtube_url,
            expected_duration_s=expected_duration_s,
        )

    if not artist and not title:
        return {"ok": False, "error": "missing artist/title"}

    return download_youtube_audio(
        artist=artist,
        title=title,
        spotify_id=spotify_id or None,
        expected_duration_s=expected_duration_s,
    )


def extract_music_segment_from_full(
    full_path: Path,
    start_s: float,
    duration_s: float,
    track_key: str,
) -> Path | None:
    """Trim full track to segment window for mux."""
    from music import _segment_cache_path

    out = _segment_cache_path(f"full_{track_key}", start_s, duration_s)
    if out.exists():
        return out
    try:
        extract_segment(full_path, start_s, duration_s, out)
        return out if out.exists() else None
    except Exception:
        return None
