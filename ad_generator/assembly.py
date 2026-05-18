"""FFmpeg assembly for multi-clip ads.

Handles:
- Hook + Body + CTA stitching into single 15-30s ad
- Text overlay burns (captions, CTAs, headlines)
- Aspect ratio normalization (all clips → 9:16)
- Fade transitions between segments
- Audio ducking for music bed under voiceover
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ClipSegment:
    """A single clip segment in the ad assembly."""

    path: str
    label: str  # "hook", "body", "cta"
    duration: float | None = None  # seconds, None = use full clip


@dataclass
class TextOverlay:
    """Text to burn onto the video."""

    text: str
    start_time: float
    end_time: float
    position: str = "center"  # "top", "center", "bottom"
    font_size: int = 48
    font_color: str = "white"
    bg_color: str = "black@0.5"


@dataclass
class AssemblyConfig:
    """Configuration for ad assembly."""

    output_path: str
    width: int = 1080
    height: int = 1920
    fps: int = 30
    transition: str = "fade"  # "fade", "cut", "wipe"
    transition_duration: float = 0.3
    music_path: str | None = None
    music_volume: float = 0.15  # 15% volume under main content
    normalize_audio: bool = True


def build_concat_filter(
    clips: list[ClipSegment],
    config: AssemblyConfig,
) -> str:
    """Build ffmpeg filter_complex for concatenating clips with transitions.

    Returns the filter_complex string.
    """
    n = len(clips)
    filters = []

    # Scale all inputs to target resolution
    for i in range(n):
        filters.append(
            f"[{i}:v]scale={config.width}:{config.height}:"
            f"force_original_aspect_ratio=decrease,"
            f"pad={config.width}:{config.height}:(ow-iw)/2:(oh-ih)/2,"
            f"setsar=1,fps={config.fps}[v{i}]"
        )

    # Concatenate
    video_inputs = "".join(f"[v{i}]" for i in range(n))
    audio_inputs = "".join(f"[{i}:a]" for i in range(n))

    if config.transition == "fade" and n > 1:
        # Use xfade between clips
        current = "[v0]"
        for i in range(1, n):
            offset = sum(
                _get_duration(clips[j]) - config.transition_duration
                for j in range(i)
            )
            out_label = f"[vx{i}]" if i < n - 1 else "[vout]"
            filters.append(
                f"{current}[v{i}]xfade=transition=fade:"
                f"duration={config.transition_duration}:"
                f"offset={offset:.2f}{out_label}"
            )
            current = out_label
    else:
        # Simple concat
        filters.append(
            f"{video_inputs}concat=n={n}:v=1:a=0[vout]"
        )

    # Audio concat (always simple)
    filters.append(f"{audio_inputs}concat=n={n}:v=0:a=1[aout]")

    return ";\n".join(filters)


def build_text_overlay_filter(
    overlays: list[TextOverlay],
    input_label: str = "[vout]",
    output_label: str = "[vtext]",
) -> str:
    """Build drawtext filter chain for text overlays."""
    if not overlays:
        return ""

    filters = []
    for i, overlay in enumerate(overlays):
        y_pos = {
            "top": "h*0.08",
            "center": "(h-text_h)/2",
            "bottom": "h*0.85",
        }.get(overlay.position, "(h-text_h)/2")

        in_label = input_label if i == 0 else f"[vt{i-1}]"
        out_label = output_label if i == len(overlays) - 1 else f"[vt{i}]"

        filters.append(
            f"{in_label}drawtext="
            f"text='{_escape_text(overlay.text)}':"
            f"fontsize={overlay.font_size}:"
            f"fontcolor={overlay.font_color}:"
            f"x=(w-text_w)/2:y={y_pos}:"
            f"box=1:boxcolor={overlay.bg_color}:boxborderw=10:"
            f"enable='between(t,{overlay.start_time},{overlay.end_time})'"
            f"{out_label}"
        )

    return ";\n".join(filters)


def build_music_mix_filter(
    music_volume: float = 0.15,
    main_audio_label: str = "[aout]",
    music_input_index: int = -1,
) -> str:
    """Build audio mix filter for music bed under main content."""
    return (
        f"[{music_input_index}:a]volume={music_volume}[music];\n"
        f"{main_audio_label}[music]amix=inputs=2:duration=shortest[afinal]"
    )


def generate_assembly_command(
    clips: list[ClipSegment],
    config: AssemblyConfig,
    text_overlays: list[TextOverlay] | None = None,
) -> list[str]:
    """Generate the full ffmpeg command for ad assembly.

    Returns the command as a list of arguments.
    """
    cmd = ["ffmpeg", "-y"]

    # Input files
    for clip in clips:
        cmd.extend(["-i", clip.path])

    if config.music_path:
        cmd.extend(["-i", config.music_path])

    # Build filter complex
    filter_parts = []
    filter_parts.append(build_concat_filter(clips, config))

    if text_overlays:
        filter_parts.append(
            build_text_overlay_filter(text_overlays)
        )
        video_out = "[vtext]"
    else:
        video_out = "[vout]"

    if config.music_path:
        music_idx = len(clips)
        filter_parts.append(
            build_music_mix_filter(
                config.music_volume,
                "[aout]",
                music_idx,
            )
        )
        audio_out = "[afinal]"
    else:
        audio_out = "[aout]"

    filter_complex = ";\n".join(filter_parts)
    cmd.extend(["-filter_complex", filter_complex])

    # Map outputs
    cmd.extend(["-map", video_out, "-map", audio_out])

    # Output settings
    cmd.extend([
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        config.output_path,
    ])

    return cmd


def assemble_ad(
    clips: list[ClipSegment],
    config: AssemblyConfig,
    text_overlays: list[TextOverlay] | None = None,
    dry_run: bool = False,
) -> str:
    """Assemble clips into final ad video.

    Args:
        clips: List of clip segments (hook, body, cta)
        config: Assembly configuration
        text_overlays: Optional text burns
        dry_run: If True, return command string without executing

    Returns:
        Path to output file (or command string if dry_run)
    """
    cmd = generate_assembly_command(clips, config, text_overlays)

    if dry_run:
        return " ".join(cmd)

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=120,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"FFmpeg assembly failed: {result.stderr[-500:]}"
        )

    return config.output_path


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _get_duration(clip: ClipSegment) -> float:
    """Get clip duration via ffprobe or use specified duration."""
    if clip.duration is not None:
        return clip.duration

    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                clip.path,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return float(result.stdout.strip())
    except (subprocess.TimeoutExpired, ValueError):
        return 5.0  # fallback


def _escape_text(text: str) -> str:
    """Escape text for ffmpeg drawtext filter."""
    return (
        text.replace("\\", "\\\\")
        .replace("'", "'\\''")
        .replace(":", "\\:")
        .replace("%", "\\%")
    )
