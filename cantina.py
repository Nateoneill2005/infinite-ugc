"""Cantina.com scraper + ElevenLabs Instant Voice Clone.

Cantina profile pages are server-side rendered — all image + video URLs
are in the raw HTML. No browser / Playwright needed.

CDN patterns found on cantina.com/profile/* pages:
  avatar      : avatar.cdn.signal.is/<id>.png             (public, no auth)
  character   : Schema.org JSON-LD mainEntity.image        (CORRECT - character portrait)
                → external.cdn.signal.is/<jwt>             (nested JWT, self-contained)
  og:image    : external.cdn.signal.is/<jwt>?format=jpeg   (video frame thumbnail — WRONG)
  videos      : d2k000xfhitl0u.cloudfront.net/default%2F<id>.mp4  (public)
                signal-render-public-production-*.s3.*.amazonaws.com/<id>  (public)

Key finding: og:image on Cantina = video frame capture (not character portrait).
             JSON-LD mainEntity.image = the actual AI character avatar. Always use this first.
"""
from __future__ import annotations

import json as _json
import os
import re
import subprocess
import time
from pathlib import Path

import requests

ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY")
ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"


# ---------------------------------------------------------------------------
# Scrape Cantina profile → videos + image  (pure requests, no browser)
# ---------------------------------------------------------------------------

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
       "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def _fetch_html(url: str) -> str:
    """GET a page and return its HTML. Raises on failure."""
    resp = requests.get(url, timeout=20, headers={"User-Agent": _UA})
    resp.raise_for_status()
    return resp.text


def _download(url: str, dest: Path, stream: bool = False) -> bool:
    """Download url → dest. Returns True on success."""
    try:
        r = requests.get(url, timeout=120, headers={"User-Agent": _UA},
                         stream=stream)
        r.raise_for_status()
        ct = r.headers.get("content-type", "").lower()
        if any(x in ct for x in ("text/html", "text/plain")):
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        if stream:
            with open(dest, "wb") as fh:
                for chunk in r.iter_content(65_536):
                    fh.write(chunk)
        else:
            dest.write_bytes(r.content)
        return dest.stat().st_size > 1_000
    except Exception as exc:
        print(f"  ! download {url[:80]}: {exc}")
        return False


def _parse_image(html: str, out_dir: Path) -> "Path | None":
    """Extract + download the AI character image from Cantina HTML.

    Priority:
      1. Schema.org JSON-LD mainEntity.image  — the definitive AI character portrait
      2. og:image (sometimes same as #1, sometimes a video frame — try anyway)
      3. avatar.cdn.signal.is — creator's profile photo (LAST RESORT / wrong)
    """
    # 1. Schema.org JSON-LD — mainEntity.image is the actual character portrait
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)
    if m:
        try:
            data = _json.loads(m.group(1))
            img_url = data.get("mainEntity", {}).get("image", "")
            if img_url and img_url.startswith("http"):
                dest = out_dir / "reference.jpg"
                if _download(img_url, dest):
                    print(f"  [cantina] JSON-LD character portrait saved: {dest}")
                    return dest
        except Exception as exc:
            print(f"  [cantina] JSON-LD parse error: {exc}")

    # 2. og:image — may be a video thumbnail but sometimes is the portrait
    for pat in [
        r'property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
        r'content=["\']([^"\']+)[^>]+property=["\']og:image["\']',
    ]:
        m = re.search(pat, html)
        if m:
            url = m.group(1).strip()
            if url.startswith("http"):
                dest = out_dir / "reference_og.jpg"
                if _download(url, dest):
                    print(f"  [cantina] og:image saved as fallback: {dest}")
                    return dest

    # 3. avatar (creator's profile photo — last resort, usually wrong)
    m = re.search(r'https://avatar\.cdn\.signal\.is/[^\s"\'<>]+', html)
    if m:
        dest = out_dir / "reference_avatar.png"
        if _download(m.group(), dest):
            print(f"  [cantina] avatar (creator photo) saved as last resort: {dest}")
            return dest

    return None


def _parse_video_urls(html: str, max_videos: int) -> list[str]:
    """Return up to max_videos unique mp4 URLs from Cantina HTML."""
    # CloudFront URLs (cleanest, always public)
    cf = list(dict.fromkeys(re.findall(
        r'https://d2k000xfhitl0u\.cloudfront\.net/[^\s"\'<>]+\.mp4', html
    )))
    # S3 fallback
    s3 = list(dict.fromkeys(re.findall(
        r'https://signal-render-public-production[^\s"\'<>]+\.mp4', html
    )))
    combined: list[str] = []
    seen: set[str] = set()
    for u in cf + s3:
        if u not in seen:
            seen.add(u)
            combined.append(u)
        if len(combined) >= max_videos:
            break
    return combined


def scrape_cantina_assets(profile_url: str, out_dir: Path,
                          max_videos: int = 5, headless: bool = True) -> dict:
    """Scrape a Cantina profile page. Returns {"videos": [Path,...], "image": Path|None}.

    headless parameter kept for API compatibility but is no longer used —
    the page is server-side rendered so no browser is needed.
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"  [cantina] fetching {profile_url}")
    try:
        html = _fetch_html(profile_url)
        print(f"  [cantina] page: {len(html):,} bytes")
    except Exception as exc:
        print(f"  ! page fetch failed: {exc}")
        return {"videos": [], "image": None}

    # ---- image ----
    image_path = _parse_image(html, out_dir)

    # ---- videos ----
    video_urls = _parse_video_urls(html, max_videos)
    print(f"  [cantina] {len(video_urls)} video URL(s) found")

    video_paths: list[Path] = []
    for i, url in enumerate(video_urls):
        dest = out_dir / f"sample_{i:02d}.mp4"
        if _download(url, dest, stream=True):
            print(f"  [cantina] video {i} saved: {dest} ({dest.stat().st_size:,} B)")
            video_paths.append(dest)

    # ---- frame fallback if no image ----
    if image_path is None and video_paths:
        try:
            frame = out_dir / "reference.png"
            subprocess.run([
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", "0.5", "-i", str(video_paths[0]),
                "-frames:v", "1", "-q:v", "2", str(frame),
            ], check=True, capture_output=True, timeout=60)
            if frame.exists() and frame.stat().st_size > 4_000:
                image_path = frame
                print(f"  [cantina] frame extracted: {frame}")
        except Exception as exc:
            print(f"  ! frame extract: {exc}")

    return {"videos": video_paths, "image": image_path}


# ---------------------------------------------------------------------------
# Extract + concat audio
# ---------------------------------------------------------------------------

def extract_audio_concat(video_paths: list[Path], out_audio: Path) -> Path:
    """ffmpeg: each video → wav, concat to single mp3."""
    if not video_paths:
        raise RuntimeError("no videos to extract audio from")
    out_audio.parent.mkdir(parents=True, exist_ok=True)
    work = out_audio.parent / "_audio_tmp"
    work.mkdir(exist_ok=True)

    def _ffmpeg(*args: str) -> None:
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", *args],
                check=True, capture_output=True,
            )
        except subprocess.CalledProcessError as e:
            stderr = e.stderr.decode(errors="replace")
            raise RuntimeError(f"ffmpeg failed: {stderr[-500:]}") from e

    wavs: list[Path] = []
    for i, vp in enumerate(video_paths):
        w = work / f"a_{i:02d}.wav"
        _ffmpeg("-i", str(vp), "-vn", "-ac", "1", "-ar", "44100", str(w))
        wavs.append(w)

    list_file = work / "list.txt"
    list_file.write_text("\n".join(f"file '{w.resolve()}'" for w in wavs))
    _ffmpeg("-f", "concat", "-safe", "0", "-i", str(list_file),
            "-codec:a", "libmp3lame", "-b:a", "192k", str(out_audio))
    return out_audio


# ---------------------------------------------------------------------------
# ElevenLabs Instant Voice Clone
# ---------------------------------------------------------------------------

def elevenlabs_clone_voice(name: str, audio_path: Path,
                           description: str = "Cantina character clone") -> str:
    """Upload sample audio to ElevenLabs IVC, return voice_id."""
    if not ELEVENLABS_API_KEY:
        raise RuntimeError("ELEVENLABS_API_KEY not set")
    url = f"{ELEVENLABS_BASE}/voices/add"
    headers = {"xi-api-key": ELEVENLABS_API_KEY}
    files = [("files", (audio_path.name, audio_path.read_bytes(), "audio/mpeg"))]
    data = {"name": name, "description": description}
    r = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    r.raise_for_status()
    return r.json()["voice_id"]


# ---------------------------------------------------------------------------
# End-to-end helper
# ---------------------------------------------------------------------------

def clone_voice_from_cantina(profile_url: str, voice_name: str,
                             work_dir: Path, max_videos: int = 5) -> dict:
    """Full pipeline: scrape → audio → clone + reference image.
    Returns {voice_id, samples, audio, reference_image}.
    """
    samples_dir = work_dir / "cantina_samples"
    print(f"[cantina] scraping {profile_url}")
    assets = scrape_cantina_assets(profile_url, samples_dir, max_videos=max_videos)
    videos = assets["videos"]
    image_path = assets["image"]
    if not videos:
        raise RuntimeError("no videos scraped — Cantina may have changed layout")
    print(f"[cantina] downloaded {len(videos)} videos, image={bool(image_path)}")

    audio_path = work_dir / f"{voice_name}_clone_source.mp3"
    extract_audio_concat(videos, audio_path)
    print(f"[cantina] extracted audio: {audio_path}")

    voice_id = elevenlabs_clone_voice(voice_name, audio_path)
    print(f"[cantina] cloned voice: {voice_id}")
    return {
        "voice_id": voice_id,
        "samples": [str(v) for v in videos],
        "audio": str(audio_path),
        "reference_image": str(image_path) if image_path else None,
    }


def fetch_cantina_image_only(profile_url: str, out_dir: Path) -> Path | None:
    """Lightweight scrape — just the reference image, no videos."""
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        html = _fetch_html(profile_url)
    except Exception as exc:
        print(f"  ! page fetch failed: {exc}")
        return None
    return _parse_image(html, out_dir)
