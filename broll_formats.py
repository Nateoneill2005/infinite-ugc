"""In-app B-roll format jobs (text overlay, etc.) — separate from the Node broll server."""
from __future__ import annotations

import subprocess
import threading
import time
import uuid
from pathlib import Path

_TEXT_OVERLAY_JOBS: dict[str, dict] = {}
_TEXT_OVERLAY_LOCK = threading.Lock()

BAR_HEIGHT = "h*0.10"

POSITION_BAR = {
    "top": "h*0.16",
    "center": f"(h-{BAR_HEIGHT})/2",
    "bottom": "h*0.76",
}

POSITION_TEXT = {
    "top": f"h*0.16+({BAR_HEIGHT}-text_h)/2",
    "center": "(h-text_h)/2",
    "bottom": f"h*0.76+({BAR_HEIGHT}-text_h)/2",
}

BOLD_TEXT_Y = {
    "top": "h*0.08",
    "center": "(h-text_h)/2",
    "bottom": "h*0.85",
}


def _resolve_font_clause() -> str:
    root = Path(__file__).resolve().parent
    candidates = [
        root / "broll_server" / "fonts" / "Inter-Bold.ttf",
        Path("C:/Windows/Fonts/segoeuib.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return f":fontfile='{str(candidate).replace(chr(92), '/')}'"
    return ""


def _escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
    )


def _run_text_overlay_job(job_id: str, src: Path, out: Path, text: str, position: str, style: str = "bold") -> None:
    with _TEXT_OVERLAY_LOCK:
        job = _TEXT_OVERLAY_JOBS.get(job_id)
        if not job:
            return
        job["status"] = "running"
        job["startedAt"] = time.time()

    escaped = _escape_drawtext(text.strip())
    font = _resolve_font_clause()
    if style == "snapchat":
        bar_y = POSITION_BAR.get(position, POSITION_BAR["top"])
        text_y = POSITION_TEXT.get(position, POSITION_TEXT["top"])
        vf = (
            f"drawbox=x=0:y={bar_y}:w=iw:h={BAR_HEIGHT}:color=black@0.58:t=fill,"
            f"drawtext=text='{escaped}'{font}:fontsize=42:fontcolor=white:"
            f"x=(w-text_w)/2:y={text_y}"
        )
    else:
        text_y = BOLD_TEXT_Y.get(position, BOLD_TEXT_Y["bottom"])
        vf = (
            f"drawtext=text='{escaped}'{font}:fontsize=48:fontcolor=white:"
            f"x=(w-text_w)/2:y={text_y}:box=1:boxcolor=black@0.55:boxborderw=12"
        )

    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-i", str(src),
                "-vf", vf,
                "-c:a", "copy",
                "-c:v", "libx264", "-crf", "18", "-preset", "fast",
                str(out),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        with _TEXT_OVERLAY_LOCK:
            job = _TEXT_OVERLAY_JOBS.get(job_id)
            if job:
                job["status"] = "done"
                job["finishedAt"] = time.time()
                job["outputPath"] = str(out)
    except subprocess.CalledProcessError as exc:
        with _TEXT_OVERLAY_LOCK:
            job = _TEXT_OVERLAY_JOBS.get(job_id)
            if job:
                job["status"] = "error"
                job["finishedAt"] = time.time()
                job["error"] = (exc.stderr or str(exc))[:500]
    except Exception as exc:
        with _TEXT_OVERLAY_LOCK:
            job = _TEXT_OVERLAY_JOBS.get(job_id)
            if job:
                job["status"] = "error"
                job["finishedAt"] = time.time()
                job["error"] = str(exc)[:500]


def start_text_overlay_job(
    *,
    upload_path: Path,
    work_dir: Path,
    text: str,
    position: str = "bottom",
    style: str = "bold",
) -> str:
    job_id = uuid.uuid4().hex[:12]
    out = work_dir / job_id / "out.mp4"
    with _TEXT_OVERLAY_LOCK:
        _TEXT_OVERLAY_JOBS[job_id] = {
            "id": job_id,
            "status": "queued",
            "progress": {"phase": "queued"},
            "createdAt": time.time(),
            "text": text,
            "position": position,
            "style": style,
            "outputPath": None,
            "error": None,
        }
    threading.Thread(
        target=_run_text_overlay_job,
        args=(job_id, upload_path, out, text, position, style),
        daemon=True,
    ).start()
    return job_id


def get_text_overlay_job(job_id: str) -> dict | None:
    with _TEXT_OVERLAY_LOCK:
        job = _TEXT_OVERLAY_JOBS.get(job_id)
        return dict(job) if job else None
