"""Music bed mixing — drop mp3s into music_library/, this picks one and mixes
it under the VO at low volume.
"""
from __future__ import annotations

import random
import subprocess
from pathlib import Path

MUSIC_DIR = Path(__file__).parent / "music_library"
MUSIC_DIR.mkdir(parents=True, exist_ok=True)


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


def mix_music_under_vo(video_in: Path, vo_path: Path, music_path: Path,
                       video_out: Path, music_volume: float = 0.18) -> Path:
    """Mix VO + music (at music_volume × original) into video.

    VO stays at full volume; music ducked to music_volume.
    """
    try:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(video_in),       # 0: video w/ existing audio
            "-i", str(vo_path),         # 1: vo
            "-i", str(music_path),      # 2: music
            "-filter_complex",
            f"[2:a]volume={music_volume}[m];"
            f"[1:a][m]amix=inputs=2:duration=first:dropout_transition=2[a]",
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", str(video_out),
        ], check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode(errors="replace")
        raise RuntimeError(f"ffmpeg music mix failed: {stderr[-500:]}") from e
    return video_out
