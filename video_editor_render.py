"""Render video editor timelines to MP4 via FFmpeg."""
from __future__ import annotations

import logging
import re
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import requests

logger = logging.getLogger(__name__)

_EXPORT_JOBS: dict[str, dict[str, Any]] = {}
_EXPORT_LOCK = threading.Lock()

ROOT = Path(__file__).resolve().parent
EDITOR_MEDIA = ROOT / "data" / "uploads" / "editor"
EDITOR_OUTPUT = ROOT / "data" / "output" / "editor"


def editor_media_dir(project_id: int) -> Path:
    d = EDITOR_MEDIA / str(project_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _run_ffmpeg(args: list[str], label: str = "ffmpeg") -> None:
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{label} failed: {(proc.stderr or proc.stdout or '')[:500]}")


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
    )


def _resolve_src(src: str, project_id: int) -> Path:
    s = (src or "").strip()
    if not s:
        raise ValueError("clip has empty src — upload media or paste a URL")

    if s.startswith("/api/editor/projects/"):
        # /api/editor/projects/3/media/foo.mp4
        m = re.match(r"/api/editor/projects/\d+/media/(.+)$", s)
        if m:
            p = editor_media_dir(project_id) / unquote(m.group(1))
            if p.is_file():
                return p
        raise FileNotFoundError(f"editor media not found: {s}")

    p = Path(s)
    if p.is_file():
        return p

    rel = ROOT / s.lstrip("/")
    if rel.is_file():
        return rel

    if s.startswith(("http://", "https://")):
        suffix = Path(urlparse(s).path).suffix or ".mp4"
        tmp = Path(tempfile.gettempdir()) / f"editor_dl_{uuid.uuid4().hex[:8]}{suffix}"
        r = requests.get(s, timeout=120)
        r.raise_for_status()
        tmp.write_bytes(r.content)
        return tmp

    raise FileNotFoundError(f"cannot resolve media: {s}")


def _segment_duration(clip: dict) -> float:
    start = float(clip.get("start_s") or 0)
    end = float(clip.get("end_s") or start + 3)
    return max(0.25, end - start)


def _src_trim(clip: dict) -> tuple[float, float]:
    effects = clip.get("effects") if isinstance(clip.get("effects"), dict) else {}
    src_in = float(effects.get("src_in_s") or 0)
    dur = _segment_duration(clip)
    return src_in, dur


def _render_visual_segment(
    clip: dict,
    project_id: int,
    work: Path,
    width: int,
    height: int,
    fps: int,
    idx: int,
) -> Path:
    out = work / f"seg_{idx:03d}.mp4"
    clip_type = clip.get("type") or "video"
    src_in, dur = _src_trim(clip)
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    )

    if clip_type == "text":
        text = (clip.get("label") or (clip.get("effects") or {}).get("text") or "Text").strip()
        escaped = _escape_drawtext(text)
        _run_ffmpeg(
            [
                "-f", "lavfi", "-i", f"color=c=#111111:s={width}x{height}:d={dur}:r={fps}",
                "-vf",
                (
                    f"drawtext=text='{escaped}':fontsize=48:fontcolor=white:"
                    f"x=(w-text_w)/2:y=(h-text_h)/2:box=1:boxcolor=black@0.55:boxborderw=12"
                ),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an",
                str(out),
            ],
            "text segment",
        )
        return out

    src_path = _resolve_src(clip.get("src") or "", project_id)

    if clip_type == "image":
        _run_ffmpeg(
            [
                "-loop", "1", "-i", str(src_path),
                "-t", str(dur),
                "-vf", vf,
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps), "-an",
                str(out),
            ],
            "image segment",
        )
        return out

    # video / broll
    _run_ffmpeg(
        [
            "-ss", str(src_in),
            "-i", str(src_path),
            "-t", str(dur),
            "-vf", vf,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps),
            "-c:a", "aac", "-b:a", "128k",
            str(out),
        ],
        "video segment",
    )
    return out


def _concat_segments(segments: list[Path], out: Path) -> Path:
    if not segments:
        raise ValueError("timeline has no visual clips to export")
    if len(segments) == 1:
        import shutil
        shutil.copy2(segments[0], out)
        return out
    list_file = out.parent / "concat.txt"
    list_file.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in segments),
        encoding="utf-8",
    )
    _run_ffmpeg(
        [
            "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            str(out),
        ],
        "concat",
    )
    return out


def _mix_audio_track(
    audio_clips: list[dict],
    project_id: int,
    work: Path,
    total_dur: float,
) -> Path | None:
    if not audio_clips:
        return None
    parts: list[Path] = []
    for i, clip in enumerate(sorted(audio_clips, key=lambda c: c.get("start_s", 0))):
        src = _resolve_src(clip.get("src") or "", project_id)
        src_in, dur = _src_trim(clip)
        part = work / f"aud_{i:03d}.aac"
        _run_ffmpeg(
            ["-ss", str(src_in), "-i", str(src), "-t", str(dur), "-c:a", "aac", "-b:a", "192k", str(part)],
            "audio extract",
        )
        parts.append(part)
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    list_file = work / "aud_concat.txt"
    list_file.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in parts),
        encoding="utf-8",
    )
    mixed = work / "audio_mixed.aac"
    _run_ffmpeg(
        ["-f", "concat", "-safe", "0", "-i", str(list_file), "-c:a", "aac", "-b:a", "192k", str(mixed)],
        "audio concat",
    )
    return mixed


def render_editor_timeline(project: dict, out_path: Path) -> Path:
    """Blocking render — call from a worker thread."""
    pid = int(project["id"])
    timeline = project.get("timeline") or []
    width = int(project.get("resolution_w") or 720)
    height = int(project.get("resolution_h") or 1280)
    fps = int(project.get("fps") or 30)

    visual = sorted(
        [
            c for c in timeline
            if c.get("type") in ("video", "broll", "image", "text")
            and int(c.get("track") or 0) == 0
        ],
        key=lambda c: float(c.get("start_s") or 0),
    )
    audio_clips = [c for c in timeline if c.get("type") == "audio"]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    work = out_path.parent / f"_work_{uuid.uuid4().hex[:8]}"
    work.mkdir(parents=True, exist_ok=True)

    try:
        segments = [
            _render_visual_segment(c, pid, work, width, height, fps, i)
            for i, c in enumerate(visual)
        ]
        if not segments:
            # 3s black placeholder
            blank = work / "blank.mp4"
            _run_ffmpeg(
                [
                    "-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:d=3:r={fps}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(blank),
                ],
                "blank",
            )
            segments = [blank]

        stitched = work / "stitched.mp4"
        _concat_segments(segments, stitched)

        audio = _mix_audio_track(audio_clips, pid, work, float(project.get("duration_s") or 0))
        if audio and audio.is_file():
            _run_ffmpeg(
                [
                    "-i", str(stitched), "-i", str(audio),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-map", "0:v:0", "-map", "1:a:0", "-shortest",
                    str(out_path),
                ],
                "mux audio",
            )
        else:
            import shutil
            shutil.copy2(stitched, out_path)
        return out_path
    finally:
        import shutil
        shutil.rmtree(work, ignore_errors=True)


def start_export_job(project: dict) -> str:
    job_id = uuid.uuid4().hex[:12]
    pid = int(project["id"])
    out = EDITOR_OUTPUT / str(pid) / f"export_{job_id}.mp4"
    with _EXPORT_LOCK:
        _EXPORT_JOBS[job_id] = {
            "id": job_id,
            "project_id": pid,
            "status": "queued",
            "output_path": None,
            "error": None,
            "created_at": time.time(),
        }

    def _work() -> None:
        with _EXPORT_LOCK:
            _EXPORT_JOBS[job_id]["status"] = "running"
        try:
            render_editor_timeline(project, out)
            with _EXPORT_LOCK:
                _EXPORT_JOBS[job_id]["status"] = "done"
                _EXPORT_JOBS[job_id]["output_path"] = str(out)
        except Exception as exc:
            logger.exception("editor export failed project_id=%s", pid)
            with _EXPORT_LOCK:
                _EXPORT_JOBS[job_id]["status"] = "error"
                _EXPORT_JOBS[job_id]["error"] = str(exc)[:500]

    threading.Thread(target=_work, daemon=True).start()
    return job_id


def get_export_job(job_id: str) -> dict | None:
    with _EXPORT_LOCK:
        job = _EXPORT_JOBS.get(job_id)
        return dict(job) if job else None
