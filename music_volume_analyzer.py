"""Adaptive background-music volume from ffmpeg audio analysis (no ML)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

VOLUME_MIN = 0.10
VOLUME_MAX = 0.45
VOLUME_DEFAULT = 0.20


def _clamp_volume(v: float) -> float:
    return max(VOLUME_MIN, min(VOLUME_MAX, float(v)))


def _run(cmd: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        errors="replace",
    )


def _probe_has_audio(video_path: Path) -> bool:
    r = _run([
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_type", "-of", "csv=p=0",
        str(video_path),
    ])
    return "audio" in (r.stdout or "")


def _probe_duration(video_path: Path) -> float:
    r = _run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
    ])
    try:
        return max(0.0, float((r.stdout or "").strip()))
    except ValueError:
        return 0.0


def _measure_ebur128(video_path: Path) -> dict[str, float | None]:
    """Integrated LUFS + loudness range via ffmpeg ebur128."""
    r = _run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video_path),
        "-af", "ebur128=peak=true:dualmono=true", "-f", "null", "-",
    ], timeout=180)
    text = (r.stderr or "") + (r.stdout or "")
    integrated = None
    lra = None
    for line in text.splitlines():
        m = re.search(r"\bI:\s*([-\d.]+)\s*LUFS", line)
        if m:
            integrated = float(m.group(1))
        m2 = re.search(r"\bLRA:\s*([-\d.]+)\s*LU", line)
        if m2:
            lra = float(m2.group(1))
    if integrated is None:
        m = re.search(r"Integrated loudness:\s*([-\d.]+)\s*LUFS", text, re.I)
        if m:
            integrated = float(m.group(1))
    return {"integrated_lufs": integrated, "loudness_range_lu": lra}


def _measure_volumedetect(video_path: Path) -> dict[str, float | None]:
    r = _run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video_path),
        "-af", "volumedetect", "-f", "null", "-",
    ], timeout=120)
    text = r.stderr or ""
    mean_db = None
    max_db = None
    m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", text)
    m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", text)
    if m_mean:
        mean_db = float(m_mean.group(1))
    if m_max:
        max_db = float(m_max.group(1))
    return {"mean_volume_db": mean_db, "max_volume_db": max_db}


def _score_volume(
    *,
    has_audio: bool,
    integrated_lufs: float | None,
    loudness_range_lu: float | None,
    mean_volume_db: float | None,
    max_volume_db: float | None,
    duration_s: float,
) -> tuple[float, str, bool]:
    if not has_audio:
        vol = 0.38
        return _clamp_volume(vol), "No audio track — music can sit higher", False

    if integrated_lufs is None and mean_volume_db is None:
        return VOLUME_DEFAULT, "Analysis failed — using default 20%", False

    lufs = integrated_lufs if integrated_lufs is not None else -30.0
    if mean_volume_db is not None and integrated_lufs is None:
        # Rough LUFS proxy from mean RMS
        lufs = mean_volume_db - 3.0

    has_speech = lufs > -26.0
    if lufs > -14.0:
        vol, reason = 0.10, "Loud dialogue/VO — duck music heavily"
        has_speech = True
    elif lufs > -20.0:
        vol, reason = 0.12, "Clear speech/VO detected — lower music bed"
        has_speech = True
    elif lufs > -28.0:
        vol, reason = 0.18, "Moderate room tone — balanced music level"
        has_speech = lufs > -24.0
    elif lufs > -35.0:
        vol, reason = 0.30, "Quiet B-roll — raise music for presence"
        has_speech = False
    else:
        vol, reason = 0.36, "Mostly silent — higher music for audibility"
        has_speech = False

    lra = loudness_range_lu if loudness_range_lu is not None else 8.0
    if has_speech and lra > 10.0 and vol > 0.10:
        vol = max(VOLUME_MIN, vol - 0.02)
        reason += "; dynamic VO — duck slightly more"
    elif lra > 12.0 and vol > 0.14:
        vol = max(VOLUME_MIN, vol - 0.03)
        reason += "; busy dynamics — duck slightly more"

    if max_volume_db is not None and max_volume_db > -6.0 and vol > 0.10:
        vol = max(VOLUME_MIN, vol - 0.02)
        reason += "; loud peaks detected"

    if duration_s > 0 and duration_s < 12.0:
        if has_speech:
            vol = max(VOLUME_MIN, vol - 0.01)
            reason += "; short VO clip — keep bed low"
        else:
            vol = min(VOLUME_MAX, vol + 0.03)
            reason += "; short clip — slight boost"
    elif duration_s >= 50.0:
        vol = max(VOLUME_MIN, vol - 0.02)
        reason += "; longer clip — slightly lower bed"

    if has_speech:
        vol = min(vol, 0.15)
        reason += "; speech content capped at 15%"

    return _clamp_volume(vol), reason, has_speech


def analyze_video_for_music_volume(video_path: str | Path) -> dict[str, Any]:
    """
    Analyze a video file and recommend background music mix level (0.10–0.45).

    Uses ffprobe + ffmpeg ebur128/volumedetect — no ML.
    """
    path = Path(video_path)
    out: dict[str, Any] = {
        "ok": False,
        "recommended_volume": VOLUME_DEFAULT,
        "reason": "Video not found — using default 20%",
        "has_speech": False,
        "has_audio": False,
        "measured_lufs": None,
        "loudness_range_lu": None,
        "mean_volume_db": None,
        "max_volume_db": None,
        "duration_s": 0.0,
        "analysis_method": "ffmpeg_ebur128_volumedetect",
    }
    if not path.is_file():
        return out

    try:
        has_audio = _probe_has_audio(path)
        duration_s = _probe_duration(path)
        ebur = _measure_ebur128(path) if has_audio else {}
        vol_det = _measure_volumedetect(path) if has_audio else {}

        integrated = ebur.get("integrated_lufs")
        lra = ebur.get("loudness_range_lu")
        mean_db = vol_det.get("mean_volume_db")
        max_db = vol_det.get("max_volume_db")

        vol, reason, has_speech = _score_volume(
            has_audio=has_audio,
            integrated_lufs=integrated,
            loudness_range_lu=lra,
            mean_volume_db=mean_db,
            max_volume_db=max_db,
            duration_s=duration_s,
        )

        out.update({
            "ok": True,
            "recommended_volume": round(vol, 3),
            "reason": reason,
            "has_speech": has_speech,
            "has_audio": has_audio,
            "measured_lufs": integrated,
            "loudness_range_lu": lra,
            "mean_volume_db": mean_db,
            "max_volume_db": max_db,
            "duration_s": round(duration_s, 2),
        })
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as exc:
        out["reason"] = f"Analysis error ({exc}) — using default 20%"
    except Exception as exc:
        out["reason"] = f"Analysis failed ({exc}) — using default 20%"

    return out
