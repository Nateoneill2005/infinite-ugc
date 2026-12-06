#!/usr/bin/env python3
"""CPU smoke test for Real-ESRGAN video upscaling via free-video-upscaler.

Deps (isolated venv recommended; do not add to main requirements.txt):

  python -m venv .venv-realesrgan-test
  .venv-realesrgan-test\\Scripts\\activate
  pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
  pip install opencv-python-headless realesrgan free-video-upscaler
  # If `import realesrgan` fails on torchvision, pin: pip install "torchvision<0.18"

Weights (once):
  mkdir %USERPROFILE%\\.realesrgan\\weights
  curl -L -o %USERPROFILE%\\.realesrgan\\weights\\RealESRGAN_x4plus.pth ^
    https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth

Requires ffmpeg/ffprobe on PATH.
"""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = REPO_ROOT / "data" / "tmp" / "realesrgan_test_input.mp4"
DEFAULT_OUTPUT = REPO_ROOT / "data" / "tmp" / "realesrgan_test_output_2x.mp4"
WEIGHTS = Path.home() / ".realesrgan" / "weights" / "RealESRGAN_x4plus.pth"
WEIGHTS_URL = (
    "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth"
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)

def _apply_torchvision_shim() -> None:
    """BasicSR imports removed torchvision module; shim for newer torchvision."""
    import sys

    name = "torchvision.transforms.functional_tensor"
    if name not in sys.modules:
        import torchvision.transforms.functional as functional

        sys.modules[name] = functional

log = logging.getLogger("test_realesrgan_cpu")


def _run(cmd: list[str], *, timeout: int = 600) -> None:
    log.debug("run: %s", " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        msg = tail[-1][:400] if tail else f"exit {proc.returncode}"
        raise RuntimeError(f"Command failed: {msg}")


def ensure_test_input(path: Path, *, width: int = 640, height: int = 360, seconds: float = 2.0) -> None:
    if path.exists():
        log.info("Using existing test input: %s", path)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    log.info("Generating synthetic test clip (%dx%d, %.1fs): %s", width, height, seconds, path)
    _run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={width}x{height}:rate=24:duration={seconds}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={seconds}",
            "-vf",
            "drawtext=text='Real-ESRGAN CPU test':fontsize=24:fontcolor=white:x=20:y=20",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ]
    )


def trim_clip(
    src: Path,
    dst: Path,
    *,
    max_seconds: float | None,
    max_frames: int | None,
) -> int:
    """Return approximate frame cap applied (for logging)."""
    vf_parts: list[str] = []
    if max_frames is not None and max_frames > 0:
        vf_parts.append(f"select='lte(n\\,{max_frames - 1})'")
        vf_parts.append("setpts=N/FRAME_RATE/TB")
    cmd = ["ffmpeg", "-y", "-i", str(src)]
    if max_seconds is not None and max_seconds > 0:
        cmd[2:2] = ["-t", str(max_seconds)]  # after -y
    if vf_parts:
        cmd += ["-vf", ",".join(vf_parts)]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dst)]
    _run(cmd)
    # count frames
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_packets",
            "-show_entries",
            "stream=nb_read_packets",
            "-of",
            "csv=p=0",
            str(dst),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    try:
        return int((probe.stdout or "0").strip() or "0")
    except ValueError:
        return max_frames or 0


def ensure_weights() -> None:
    if WEIGHTS.exists():
        return
    WEIGHTS.parent.mkdir(parents=True, exist_ok=True)
    log.info("Downloading RealESRGAN_x4plus weights to %s ...", WEIGHTS)
    try:
        import urllib.request

        urllib.request.urlretrieve(WEIGHTS_URL, WEIGHTS)
    except Exception as exc:
        raise RuntimeError(
            f"Could not download weights: {exc}. Place file manually at {WEIGHTS}"
        ) from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Real-ESRGAN CPU video upscale smoke test")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Input video path")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output upscaled mp4")
    parser.add_argument("--scale", type=int, default=2, choices=(2, 4))
    parser.add_argument("--max-seconds", type=float, default=2.5, help="Trim input duration")
    parser.add_argument("--max-frames", type=int, default=30, help="Max frames to process")
    parser.add_argument("--tile", type=int, default=128, help="Real-ESRGAN tile size (CPU-friendly)")
    parser.add_argument(
        "--no-temporal-smooth",
        action="store_true",
        help="Disable 3-tap temporal smoothing",
    )
    parser.add_argument(
        "--skip-generate",
        action="store_true",
        help="Do not auto-generate missing default input; require --input to exist",
    )
    args = parser.parse_args()

    _apply_torchvision_shim()
    os.environ["CUDA_VISIBLE_DEVICES"] = ""

    if not args.input.exists():
        if args.skip_generate:
            log.error("Input not found: %s", args.input)
            return 1
        if args.input == DEFAULT_INPUT:
            ensure_test_input(args.input)
        else:
            log.error("Input not found: %s", args.input)
            return 1

    ensure_weights()
    args.output.parent.mkdir(parents=True, exist_ok=True)

    import torch

    log.info("PyTorch %s | device=cpu (cuda available: %s)", torch.__version__, torch.cuda.is_available())
    if torch.cuda.is_available():
        log.warning("CUDA visible but test forces CPU via fp16=False and RealESRGANer device selection")

    try:
        from free_video_upscaler import upscale_video
    except ImportError:
        log.error("Install: pip install free-video-upscaler realesrgan opencv-python-headless torch")
        return 1

    with tempfile.TemporaryDirectory(prefix="realesrgan_trim_") as tmp:
        trimmed = Path(tmp) / "trimmed.mp4"
        t0 = time.perf_counter()
        n_frames = trim_clip(
            args.input,
            trimmed,
            max_seconds=args.max_seconds,
            max_frames=args.max_frames,
        )
        log.info("Trimmed clip: %s (~%s frames) in %.1fs", trimmed, n_frames, time.perf_counter() - t0)

        last_log = [0.0]

        def progress(frame_idx: int, total: int) -> None:
            now = time.perf_counter()
            if frame_idx == 1 or frame_idx == total or now - last_log[0] >= 5.0:
                log.info("Upscale progress: %s/%s frames", frame_idx, total)
                last_log[0] = now

        log.info(
            "Starting upscale scale=%sx temporal_smooth=%s tile=%s -> %s",
            args.scale,
            not args.no_temporal_smooth,
            args.tile,
            args.output,
        )
        t_up = time.perf_counter()
        upscale_video(
            str(trimmed),
            str(args.output),
            scale=args.scale,
            model="x4plus",
            tile=args.tile,
            fp16=False,
            temporal_smooth=not args.no_temporal_smooth,
            progress=progress,
        )
        elapsed = time.perf_counter() - t_up

    if args.output.exists():
        size_mb = args.output.stat().st_size / (1024 * 1024)
        log.info("SUCCESS output=%s (%.2f MB) upscale_time=%.1fs", args.output, size_mb, elapsed)
        return 0
    log.error("FAILED: output missing")
    return 1


if __name__ == "__main__":
    sys.exit(main())


