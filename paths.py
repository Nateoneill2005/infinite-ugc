"""One source of truth for the app's on-disk state.

`DATA_DIR` defaults to `<repo>/data` and is the root for the SQLite file and the
media subdirectories. Each media path can be pointed elsewhere with its own
variable. Relative values resolve against the repo root, which is `/app` in the
container, so prefer absolute paths when the target lives outside it.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def env_path(key: str, default: Path) -> Path:
    raw = (os.environ.get(key) or "").strip()
    if not raw:
        return default
    path = Path(raw)
    return path if path.is_absolute() else (ROOT / path).resolve()


DATA_DIR = env_path("DATA_DIR", ROOT / "data")
UPLOAD_DIR = env_path("UPLOAD_DIR", DATA_DIR / "uploads")
OUTPUT_DIR = env_path("OUTPUT_DIR", DATA_DIR / "output")
WORK_DIR = env_path("WORK_DIR", DATA_DIR / "work")
SCENE_FRAMES_DIR = env_path("SCENE_FRAMES_DIR", DATA_DIR / "scene_frames")
AVATARS_DIR = DATA_DIR / "avatars"
PIPELINE_OUTPUT_DIR = DATA_DIR / "pipeline_outputs"
DB_PATH = DATA_DIR / "studio.db"
