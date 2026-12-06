"""Smoke-test TikTok viral sound discovery via yt-dlp + authenticated feed API.

Licensing: TikTok sounds are user-generated / platform-licensed content. YOU are
responsible for sync and publishing rights on commercial UGC.

Environment (optional):
  TIKTOK_COOKIES_FILE          Netscape cookies.txt for tiktok.com
  TIKTOK_PROXY_FILE            NodeMaven proxy list (host:port:user:pass per line)
  MUSIC_YOUTUBE_PROXIES        Fallback proxy env (see music_full_track.py)

Usage:
  python scripts/test_tiktok_sounds.py --proxy-file data/.tiktok_test_proxies_gb.txt
  python scripts/test_tiktok_sounds.py --no-proxy
  python scripts/test_tiktok_sounds.py --url "https://www.tiktok.com/@user/video/123"
  python scripts/test_tiktok_sounds.py --from-feed
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT_DIR = ROOT / "data" / "output" / "tiktok_sound_test"
OUT_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_URLS = [
    "https://www.tiktok.com/@tiktok/video/6800834308595612166",
    "https://www.tiktok.com/@charlidamelio/video/7109642411506666779",
]

JSON_COOKIES_CANDIDATES = (ROOT / "data" / ".tiktok_cookies.json",)
NETSCAPE_COOKIES_PATH = ROOT / "data" / ".tiktok_cookies.txt"
DEFAULT_PROXY_GB = ROOT / "data" / ".tiktok_test_proxies_gb.txt"
DEFAULT_PROXY_US = ROOT / "data" / ".tiktok_test_proxies.txt"

MAX_AUDIO_SECONDS = int(os.environ.get("TIKTOK_TEST_MAX_SECONDS", "60"))

# Set by main() for _proxy_attempts()
_PROXY_OVERRIDE: list[str] | None = None
_NO_PROXY = False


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


def _write_netscape_from_json(json_path: Path, out_path: Path) -> bool:
    try:
        raw = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(raw, list):
        return False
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


def _ensure_netscape_cookies() -> str | None:
    explicit = os.environ.get("TIKTOK_COOKIES_FILE", "").strip()
    if explicit and Path(explicit).exists():
        return explicit
    json_path = Path(os.environ.get("TIKTOK_COOKIES_JSON", "").strip() or "")
    if not json_path:
        for cand in JSON_COOKIES_CANDIDATES:
            if cand.exists():
                json_path = cand
                break
    if json_path and json_path.exists() and _write_netscape_from_json(json_path, NETSCAPE_COOKIES_PATH):
        os.environ.setdefault("TIKTOK_COOKIES_FILE", str(NETSCAPE_COOKIES_PATH))
        return str(NETSCAPE_COOKIES_PATH)
    if NETSCAPE_COOKIES_PATH.exists():
        os.environ.setdefault("TIKTOK_COOKIES_FILE", str(NETSCAPE_COOKIES_PATH))
        return str(NETSCAPE_COOKIES_PATH)
    return None


def _load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _cookies_path() -> str | None:
    _ensure_netscape_cookies()
    tiktok = os.environ.get("TIKTOK_COOKIES_FILE", "").strip()
    for path in (tiktok, os.environ.get("MUSIC_YOUTUBE_COOKIES_FILE", "").strip()):
        if path and Path(path).exists():
            return path
    return None


def _redact(s: str) -> str:
    return re.sub(r":([^:@/]+)@", ":***@", s or "")


def _safe_print(msg: str) -> None:
    """Avoid Windows console UnicodeEncodeError on non-ASCII music titles."""
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode("ascii", errors="backslashreplace").decode("ascii"))


def _proxy_attempts() -> list[str | None]:
    if _NO_PROXY:
        return [None]
    if _PROXY_OVERRIDE is not None:
        return list(_PROXY_OVERRIDE) + [None]
    from tiktok_sounds import load_tiktok_proxies

    proxies = load_tiktok_proxies()
    attempts: list[str | None] = list(proxies) if proxies else []
    if None not in attempts:
        attempts.append(None)
    return attempts or [None]


def _yt_dlp_base(proxy: str | None = None) -> list[str]:
    cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--no-playlist"]
    if proxy:
        cmd.extend(["--proxy", proxy])
    cookies = _cookies_path()
    if cookies:
        cmd.extend(["--cookies", cookies])
    elif os.environ.get("MUSIC_YOUTUBE_COOKIES_BROWSER", "").strip():
        cmd.extend(["--cookies-from-browser", os.environ["MUSIC_YOUTUBE_COOKIES_BROWSER"]])
    return cmd


def _run_yt_dlp(extra_args: list[str], url: str, timeout: int) -> subprocess.CompletedProcess[str]:
    last: subprocess.CompletedProcess[str] | None = None
    for proxy in _proxy_attempts():
        cmd = _yt_dlp_base(proxy) + extra_args + [url]
        print(f"  try proxy: {_redact(proxy or 'direct')}")
        try:
            last = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise
        if last.returncode == 0:
            return last
    assert last is not None
    return last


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


def _probe_duration(path: Path) -> float | None:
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
        if r.returncode != 0:
            return None
        return float(r.stdout.strip() or 0)
    except Exception:
        return None


def _music_fields(info: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "title", "uploader", "uploader_id", "duration", "description",
        "track", "artist", "album", "creator", "channel", "channel_url",
        "music_url", "extractor", "webpage_url", "id",
    )
    return {k: info[k] for k in keys if info.get(k) not in (None, "")}


def extract_metadata(url: str) -> tuple[bool, dict[str, Any], str]:
    try:
        r = _run_yt_dlp(["--dump-single-json", "--skip-download"], url, timeout=120)
    except subprocess.TimeoutExpired:
        return False, {}, "yt-dlp metadata timed out (120s)"
    if r.returncode != 0:
        err = (r.stderr or r.stdout or "yt-dlp failed")[-800:]
        return False, {}, f"{err.strip()} (tried {len(_proxy_attempts())} attempt(s))"
    try:
        info = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        return False, {}, f"Invalid JSON from yt-dlp: {e}"
    return True, info, ""


def download_audio_preview(url: str, video_id: str) -> tuple[bool, Path | None, str]:
    out_template = str(OUT_DIR / f"{video_id}.%(ext)s")
    dl_args = [
        "-f", "bestaudio/best",
        "-x",
        "--audio-format", "m4a",
        "--audio-quality", "5",
        "-o", out_template,
        "--download-sections", f"*0-{MAX_AUDIO_SECONDS}",
    ]
    try:
        r = _run_yt_dlp(dl_args, url, timeout=180)
    except subprocess.TimeoutExpired:
        return False, None, "yt-dlp audio download timed out (180s)"
    if r.returncode != 0:
        dl_args2 = [a for a in dl_args if a != "--download-sections" and not str(a).startswith("*0-")]
        try:
            r = _run_yt_dlp(dl_args2, url, timeout=180)
        except subprocess.TimeoutExpired:
            return False, None, "yt-dlp audio download timed out (180s)"
        if r.returncode != 0:
            err = (r.stderr or r.stdout or "yt-dlp download failed")[-800:]
            return False, None, err.strip()

    candidates = sorted(OUT_DIR.glob(f"{video_id}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        all_files = sorted(OUT_DIR.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
        candidates = all_files[:1]
    if not candidates:
        return False, None, "No output file in cache dir"
    return True, candidates[0], ""


def try_creative_center_fallback(country: str = "GB", limit: int = 5) -> tuple[bool, list[dict[str, Any]], str]:
    try:
        import requests
    except ImportError:
        return False, [], "requests not installed"

    api = "https://ads.tiktok.com/creative_radar_api/v1/popular_trend/list"
    params = {
        "period": 7,
        "page": 1,
        "limit": limit,
        "country_code": country,
        "industry_id": "0",
        "sort_by": "popular",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
        "Referer": "https://ads.tiktok.com/business/creativecenter/inspiration/popular/music/pc/en",
    }
    try:
        resp = requests.get(api, params=params, headers=headers, timeout=30)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        return False, [], str(e)

    items = (data.get("data") or {}).get("list") or data.get("list") or []
    if not isinstance(items, list) or not items:
        return False, [], f"Unexpected API shape: {json.dumps(data)[:400]}"
    return True, items[:limit], ""


def try_apify_fallback(limit: int = 3) -> tuple[bool, list[dict[str, Any]], str]:
    """Last resort: Apify TikTok scraper if APIFY_TOKEN is set."""
    token = (os.environ.get("APIFY_TOKEN") or os.environ.get("APIFY_API_TOKEN") or "").strip()
    if not token:
        return False, [], "APIFY_TOKEN not set"
    try:
        import requests
    except ImportError:
        return False, [], "requests not installed"

    actor = os.environ.get("TIKTOK_APIFY_ACTOR", "clockworks/tiktok-scraper").replace("/", "~")
    base = "https://api.apify.com/v2"
    headers = {"Authorization": f"Bearer {token}"}
    input_body = {
        "resultsPerPage": limit,
        "shouldDownloadVideos": False,
        "shouldDownloadCovers": False,
        "shouldDownloadSlideshowImages": False,
    }
    try:
        run = requests.post(
            f"{base}/acts/{actor}/runs",
            headers=headers,
            json=input_body,
            params={"waitForFinish": 120},
            timeout=150,
        )
        run.raise_for_status()
        run_id = run.json()["data"]["id"]
        ds = requests.get(f"{base}/actor-runs/{run_id}/dataset/items", headers=headers, timeout=60)
        ds.raise_for_status()
        rows = ds.json()
    except Exception as e:
        return False, [], f"Apify: {e}"

    if not isinstance(rows, list) or not rows:
        return False, [], "Apify returned no items"
    return True, rows[:limit], ""


def discover_urls_from_strategies(proxy: str | None) -> list[str]:
    """Build URL list: FYP feed (best), perf_feed_cache bare IDs, defaults."""
    from tiktok_sounds import discover_video_urls, fetch_recommend_urls, perf_feed_video_ids

    urls: list[str] = []
    seen: set[str] = set()

    print("\n[strategy] Authenticated recommend feed API...")
    feed = fetch_recommend_urls(count=8, proxy=proxy)
    for row in feed:
        if row.get("error"):
            print(f"  feed error: {row['error']}")
            break
        u = row.get("url")
        if u and u not in seen:
            seen.add(u)
            urls.append(u)
            title = (row.get("music_title") or "")[:40]
            _safe_print(f"  + {u}  music={title!r}")

    ids = perf_feed_video_ids()
    if ids:
        print(f"\n[strategy] perf_feed_cache IDs ({len(ids)}) — may 404 without @username")
        for vid in ids:
            u = f"https://www.tiktok.com/video/{vid}"
            if u not in seen:
                seen.add(u)
                urls.append(u)

    for u in discover_video_urls(proxy=proxy, include_perf_feed=False):
        if u not in seen:
            seen.add(u)
            urls.append(u)

    for u in DEFAULT_URLS:
        if u not in seen:
            urls.append(u)

    return urls


def _print_metadata(info: dict[str, Any]) -> None:
    print("\n--- Metadata (sound / video) ---")
    for k, v in _music_fields(info).items():
        print(f"  {k}: {v}")


def _print_file_result(path: Path) -> None:
    size_kb = path.stat().st_size / 1024
    print(f"\n--- Audio preview ---")
    print(f"  path: {path}")
    print(f"  size: {size_kb:.1f} KB")
    dur = _probe_duration(path)
    if dur is not None:
        print(f"  duration (ffprobe): {dur:.2f}s")
    else:
        print("  duration (ffprobe): unavailable")


def run_one(url: str) -> bool:
    print(f"\n{'=' * 60}")
    print(f"URL: {url}")

    print("\n[1/3] Extract metadata...")
    ok, info, err = extract_metadata(url)
    if not ok:
        print(f"  FAIL: {err}")
        return False
    print("  PASS")
    _print_metadata(info)

    vid = str(info.get("id") or "tiktok_clip")
    print("\n[2/3] Download audio preview...")
    ok_dl, path, err_dl = download_audio_preview(url, vid)
    if not ok_dl or path is None:
        print(f"  FAIL: {err_dl}")
        return False
    print("  PASS")
    _print_file_result(path)

    print("\n[3/3] Summary")
    print("  PASS — metadata + audio preview OK")
    return True


def main() -> int:
    global _PROXY_OVERRIDE, _NO_PROXY

    _load_dotenv()
    _ensure_netscape_cookies()

    parser = argparse.ArgumentParser(description="Test TikTok sound discovery")
    parser.add_argument("--url", help="Single TikTok video URL")
    parser.add_argument("--hashtag", help="TikTok hashtag tag page")
    parser.add_argument("--from-feed", action="store_true", help="Only use FYP feed + cookie strategies")
    parser.add_argument("--proxy-file", help="NodeMaven proxy file (host:port:user:pass per line)")
    parser.add_argument("--no-proxy", action="store_true", help="Force direct connection (no proxy)")
    parser.add_argument("--skip-fallback", action="store_true", help="Skip Creative Center / Apify")
    parser.add_argument("--test-both-proxies", action="store_true", help="Run US then GB proxy files")
    args = parser.parse_args()

    print("TikTok sound discovery smoke test")
    print(f"Output dir: {OUT_DIR}")

    if not _yt_dlp_available():
        print("\nFAIL: yt-dlp not installed. Run: pip install yt-dlp")
        return 1

    from tiktok_sounds import load_proxies_from_file

    proxy_files: list[tuple[str, Path | None]] = []
    if args.no_proxy:
        _NO_PROXY = True
        proxy_files = [("direct", None)]
    elif args.proxy_file:
        proxy_files = [(args.proxy_file, Path(args.proxy_file))]
    elif args.test_both_proxies:
        proxy_files = [
            ("US", DEFAULT_PROXY_US),
            ("GB", DEFAULT_PROXY_GB),
        ]
    else:
        proxy_files = [("GB default", DEFAULT_PROXY_GB)]

    cookies = _cookies_path()
    print(f"yt-dlp: OK | cookies: {cookies or 'none'}")

    for label, pfile in proxy_files:
        if args.no_proxy:
            _PROXY_OVERRIDE = []
            _NO_PROXY = True
            print(f"\n### Proxy set: direct ###")
        else:
            _NO_PROXY = False
            if pfile and pfile.exists():
                _PROXY_OVERRIDE = load_proxies_from_file(pfile)
                print(f"\n### Proxy set: {label} ({pfile.name}, {len(_PROXY_OVERRIDE)} proxies) ###")
            else:
                print(f"\n### Proxy set: {label} (missing file, using env) ###")
                from tiktok_sounds import load_tiktok_proxies

                _PROXY_OVERRIDE = load_tiktok_proxies()

        proxy = _PROXY_OVERRIDE[0] if _PROXY_OVERRIDE else None

        if args.url:
            urls = [args.url.strip()]
        elif args.hashtag:
            tag = args.hashtag.lstrip("#")
            urls = [f"https://www.tiktok.com/tag/{tag}"]
        elif args.from_feed:
            urls = discover_urls_from_strategies(proxy)
        else:
            urls = discover_urls_from_strategies(proxy)

        any_pass = False
        for url in urls:
            if run_one(url):
                any_pass = True
                print("\n" + "=" * 60)
                print(f"OVERALL: PASS (proxy={label})")
                print(f"Winning URL: {url}")
                if OUT_DIR.glob("*"):
                    latest = max(OUT_DIR.glob("*"), key=lambda x: x.stat().st_mtime)
                    print(f"Output: {latest} ({latest.stat().st_size} bytes)")
                return 0

        if not args.test_both_proxies:
            break

    if args.skip_fallback:
        print("\nOVERALL: FAIL")
        return 1

    print("\n" + "=" * 60)
    print("yt-dlp failed — Creative Center fallback...")
    ok_fb, items, err_fb = try_creative_center_fallback(country="GB")
    if ok_fb and items:
        print("FALLBACK: PASS (metadata only)")
        for i, item in enumerate(items, 1):
            title = item.get("title") or item.get("music_name")
            print(f"  [{i}] {title}")
        return 1

    print(f"Creative Center: {err_fb}")
    print("Trying Apify...")
    ok_ap, rows, err_ap = try_apify_fallback()
    if ok_ap and rows:
        print(f"APIFY: got {len(rows)} items (no auto-download in test script)")
        return 1
    print(f"Apify: {err_ap}")
    print("\nOVERALL: FAIL")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
