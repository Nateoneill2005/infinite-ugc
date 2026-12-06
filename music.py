"""Music bed mixing — drop mp3s into music_library/, this picks one and mixes
it under the VO at low volume.

Spotify selections use preview_url downloads (30s licensing-limited clip).
"""
from __future__ import annotations

import hashlib
import random
import re
import subprocess
from pathlib import Path

import requests

MUSIC_DIR = Path(__file__).parent / "music_library"
MUSIC_DIR.mkdir(parents=True, exist_ok=True)
PREVIEW_CACHE = MUSIC_DIR / ".previews"
PREVIEW_CACHE.mkdir(parents=True, exist_ok=True)


def list_music() -> list[Path]:
    return sorted([p for p in MUSIC_DIR.glob("*")
                   if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".aac")])


def pick_track(template_id: str | None = None) -> Path | None:
    """Pick a track. If a file named like template_id exists, prefer it."""
    tracks = list_music()
    if not tracks:
        return None
    if template_id:
        for t in tracks:
            if template_id.lower() in t.stem.lower():
                return t
    return random.choice(tracks)


def extract_segment(
    music_path: Path,
    start_s: float,
    duration_s: float,
    video_out: Path,
) -> Path:
    """Trim music to [start_s, start_s+duration_s] as an audio-friendly file."""
    video_out.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-ss", str(max(0.0, start_s)),
            "-i", str(music_path),
            "-t", str(max(1.0, duration_s)),
            "-vn", "-acodec", "aac", "-b:a", "192k",
            str(video_out),
        ], check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode(errors="replace")
        raise RuntimeError(f"ffmpeg segment extract failed: {stderr[-500:]}") from e
    return video_out


def download_spotify_preview(preview_url: str, spotify_id: str | None = None) -> Path | None:
    """Cache Spotify 30s preview MP3 for pipeline mux."""
    if not preview_url:
        return None
    key = spotify_id or hashlib.sha256(preview_url.encode()).hexdigest()[:16]
    out = PREVIEW_CACHE / f"{key}.mp3"
    if out.exists() and out.stat().st_size > 1000:
        return out
    try:
        r = requests.get(preview_url, timeout=20)
        r.raise_for_status()
        out.write_bytes(r.content)
        return out
    except Exception:
        return None


def _segment_cache_path(track_key: str, start: float, dur: float) -> Path:
    cache = MUSIC_DIR / ".segments"
    cache.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.-]", "_", track_key)[:80]
    return cache / f"{safe}_{start:.1f}_{dur:.1f}.m4a"


def resolve_music_volume(
    config: dict | None,
    video_path: Path | str | None = None,
    *,
    audio_path: Path | str | None = None,
    default: float = 0.20,
) -> float:
    """
    Resolve music bed level: music_selection auto/manual, optional video analysis.

    - auto_volume true (default) + video_path → analyze if no cached recommendation
    - auto_volume false + music_volume → manual override
    - else → default (typically settings music_volume)
    """
    fallback = max(0.0, min(1.0, float(default)))
    if not config:
        return fallback

    sel = config.get("music_selection")
    if not isinstance(sel, dict):
        return fallback

    auto = sel.get("auto_volume")
    if auto is None:
        auto = sel.get("music_volume") is None and sel.get("recommended_volume") is not None
        if sel.get("music_volume") is not None:
            auto = False
        else:
            auto = True

    if auto is False or auto == 0:
        if "music_volume" in sel and sel["music_volume"] is not None:
            try:
                return max(0.0, min(1.0, float(sel["music_volume"])))
            except (TypeError, ValueError):
                pass
        return fallback

    if sel.get("recommended_volume") is not None:
        try:
            vol = max(0.0, min(1.0, float(sel["recommended_volume"])))
            if sel.get("has_speech"):
                vol = min(vol, 0.15)
            return vol
        except (TypeError, ValueError):
            pass

    analyze_target = video_path or audio_path
    if video_path and audio_path:
        try:
            from music_volume_analyzer import _probe_has_audio
            if not _probe_has_audio(Path(video_path)):
                analyze_target = audio_path
        except Exception:
            analyze_target = video_path

    if analyze_target:
        try:
            from music_volume_analyzer import analyze_video_for_music_volume
            result = analyze_video_for_music_volume(analyze_target)
            if result.get("ok"):
                vol = float(result["recommended_volume"])
                if result.get("has_speech"):
                    vol = min(vol, 0.15)
                sel["recommended_volume"] = round(vol, 3)
                sel["volume_reason"] = result.get("reason")
                sel["has_speech"] = result.get("has_speech")
                sel["measured_lufs"] = result.get("measured_lufs")
                return vol
        except Exception:
            pass

    if "music_volume" in sel and sel["music_volume"] is not None:
        try:
            return max(0.0, min(1.0, float(sel["music_volume"])))
        except (TypeError, ValueError):
            pass

    return fallback


def _probe_tiktok_duration(path: Path) -> float | None:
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


def pick_track_from_config(config: dict | None) -> Path | None:
    """Resolve music file from episode config (genre selection or legacy track id)."""
    if not config:
        return pick_track(None)
    sel = config.get("music_selection")
    if isinstance(sel, dict):
        seg = sel.get("segment") or {}
        dur = float(seg.get("duration_s") or 0)
        start = float(seg.get("start_s", 0))
        source = sel.get("source", "")
        track_key = sel.get("track_id", "track")

        # TikTok viral sound (full m4a in music_library/.tiktok/)
        if source == "tiktok":
            local = sel.get("local_file")
            if local:
                path = MUSIC_DIR / local
                if path.exists():
                    use_dur = dur if dur > 0 else (_probe_tiktok_duration(path) or 30.0)
                    mux_start = start if start > 0 else 0.0
                    if use_dur > 0 and path.stat().st_size > 0:
                        out = _segment_cache_path(
                            sel.get("track_id", path.stem),
                            mux_start,
                            use_dur,
                        )
                        if not out.exists():
                            extract_segment(path, mux_start, use_dur, out)
                        return out
                    return path

        # Full track (YouTube download or cached) — preferred over 30s previews
        full_rel = sel.get("full_track_path")
        if full_rel:
            full_path = MUSIC_DIR / full_rel
            if not full_path.exists() and sel.get("full_track_download", {}).get("path"):
                full_path = Path(sel["full_track_download"]["path"])
            if full_path.exists() and dur > 0:
                try:
                    from music_full_track import extract_music_segment_from_full
                    out = extract_music_segment_from_full(
                        full_path, start, dur, track_key,
                    )
                    if out:
                        return out
                except Exception:
                    pass

        if source in ("spotify", "itunes") and not full_rel:
            try:
                from music_full_track import (
                    resolve_full_track_for_selection,
                    extract_music_segment_from_full,
                    youtube_full_enabled,
                )
                if youtube_full_enabled():
                    dl = resolve_full_track_for_selection(sel)
                    if dl.get("ok") and dl.get("path"):
                        fp = Path(dl["path"])
                        if dur > 0:
                            out = extract_music_segment_from_full(
                                fp, start, dur, track_key,
                            )
                            if out:
                                return out
            except Exception:
                pass

        # Spotify preview path (licensing-limited ~30s clip)
        preview_url = sel.get("preview_url") or (sel.get("track") or {}).get("preview_url")
        spotify_id = sel.get("spotify_id") or sel.get("track_id", "").replace("spotify_", "")
        if (preview_url or (source == "spotify" and spotify_id) or source == "itunes") and source != "curated":
            if not preview_url and spotify_id:
                try:
                    from music_selection import _spotify_get
                    data = _spotify_get(f"/tracks/{spotify_id}")
                    preview_url = (data or {}).get("preview_url") or ""
                except Exception:
                    preview_url = ""
            preview_path = download_spotify_preview(preview_url or "", spotify_id)
            if preview_path:
                use_dur = dur if dur > 0 else 30.0
                # Preview is a fixed 30s clip — trim from 0 (full-track start_s may not align)
                mux_start = 0.0 if source in ("spotify", "itunes") else min(start, 25.0)
                out = _segment_cache_path(
                    f"preview_{spotify_id or preview_path.stem}",
                    mux_start,
                    use_dur,
                )
                if not out.exists():
                    extract_segment(preview_path, mux_start, min(use_dur, 30.0), out)
                return out

        local = sel.get("local_file")
        if local:
            path = MUSIC_DIR / local
            if path.exists():
                if dur > 0:
                    out = _segment_cache_path(
                        sel.get("track_id", path.stem),
                        start,
                        dur,
                    )
                    if not out.exists():
                        extract_segment(path, start, dur, out)
                    return out
                return path

        # Spotify-only without preview: no licensed full track — skip rather than fake curated
        if source == "spotify":
            return None

        genres = sel.get("genres") or []
        if genres:
            try:
                from music_selection import _best_curated, _demo_fallback_allowed
                if _demo_fallback_allowed():
                    curated = _best_curated(genres)
                    lf = curated.get("local_file")
                    if lf and (MUSIC_DIR / lf).exists():
                        return MUSIC_DIR / lf
            except Exception:
                pass
    return pick_track(config.get("music_track") or config.get("template_id"))


def mix_music_under_vo(
    video_in: Path,
    vo_path: Path,
    music_path: Path,
    video_out: Path,
    *,
    music_volume: float = 0.20,
) -> Path:
    """Mix music bed under voiceover; keep video stream from video_in."""
    video_out.parent.mkdir(parents=True, exist_ok=True)
    vol = max(0.0, min(1.0, float(music_volume)))
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(video_in),
        "-i", str(vo_path),
        "-i", str(music_path),
        "-filter_complex",
        f"[2:a]volume={vol}[m];[1:a][m]amix=inputs=2:duration=first:dropout_transition=2[a]",
        "-map", "0:v", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", str(video_out),
    ], check=True, capture_output=True)
    return video_out


def mix_music_under_voice(
    *,
    voice_path: Path,
    music_path: Path,
    out_path: Path,
    music_vol_db: int = -15,
) -> Path:
    """Mix music under voice-only audio (pipeline_engine)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    vol = 10 ** (music_vol_db / 20.0)
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(voice_path),
        "-i", str(music_path),
        "-filter_complex",
        f"[1:a]volume={vol}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=2[a]",
        "-map", "[a]",
        "-c:a", "libmp3lame", "-b:a", "192k",
        str(out_path),
    ], check=True, capture_output=True)
    return out_path


def mix_music_on_video(
    video_in: Path,
    music_path: Path,
    video_out: Path,
    *,
    music_volume: float = 0.20,
    duck_existing: bool = True,
) -> Path:
    """Add music to a video (with or without existing audio)."""
    video_out.parent.mkdir(parents=True, exist_ok=True)
    vol = max(0.0, min(1.0, float(music_volume)))
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=codec_type", "-of", "csv=p=0",
            str(video_in),
        ],
        capture_output=True,
        text=True,
    )
    has_audio = "audio" in (probe.stdout or "")

    if has_audio and duck_existing:
        filter_c = (
            f"[1:a]volume={vol}[m];[0:a][m]amix=inputs=2:duration=first:"
            f"dropout_transition=2[a]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(video_in),
            "-i", str(music_path),
            "-filter_complex", filter_c,
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", str(video_out),
        ], check=True, capture_output=True)
    elif has_audio:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(video_in),
            "-i", str(music_path),
            "-filter_complex", f"[1:a]volume={vol}[m]",
            "-map", "0:v", "-map", "[m]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", str(video_out),
        ], check=True, capture_output=True)
    else:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(video_in),
            "-i", str(music_path),
            "-filter_complex", f"[1:a]volume={vol}[a]",
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", str(video_out),
        ], check=True, capture_output=True)
    return video_out
