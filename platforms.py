"""Platform export presets — TikTok / Reels / YT Shorts variants + phone-farm dropbox."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

PLATFORM_PRESETS = {
    "tiktok": {
        "size": (1080, 1920),
        "fps": 30,
        "video_bitrate": "8M",
        "filename_suffix": "_tiktok",
    },
    "reels": {
        # Reels safe zones: top 220px / bottom 280px reserved for UI
        "size": (1080, 1920),
        "fps": 30,
        "video_bitrate": "8M",
        "filename_suffix": "_reels",
    },
    "shorts": {
        "size": (1080, 1920),
        "fps": 30,
        "video_bitrate": "8M",
        "filename_suffix": "_shorts",
    },
    "meta": {
        "size": (1080, 1920),
        "fps": 30,
        "video_bitrate": "8M",
        "filename_suffix": "_meta",
    },
}


def export_platform(video_in: Path, platform: str, out_dir: Path) -> Path:
    if platform not in PLATFORM_PRESETS:
        raise ValueError(f"unknown platform: {platform}")
    p = PLATFORM_PRESETS[platform]
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{video_in.stem}{p['filename_suffix']}.mp4"
    w, h = p["size"]
    try:
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(video_in),
            "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                   f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1",
            "-r", str(p["fps"]),
            "-c:v", "libx264", "-b:v", p["video_bitrate"],
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
            str(out),
        ], check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode(errors="replace")
        raise RuntimeError(f"ffmpeg export {platform} failed: {stderr[-500:]}") from e
    return out


def copy_to_phone_farm(video: Path, dropbox_dir: str | None,
                       account_subfolder: str | None = None) -> Path | None:
    """Copy finished mp4 into a synced folder for phone-farm posting.

    dropbox_dir: e.g. "C:/Dropbox/phone_farm/" or any synced folder path.
    account_subfolder: optional account/handle subfolder.
    """
    if not dropbox_dir:
        return None
    target_dir = Path(dropbox_dir)
    if account_subfolder:
        target_dir = target_dir / account_subfolder
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / video.name
    shutil.copy2(video, target)
    return target
