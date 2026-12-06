"""Compare audio-capable models on Atlas Cloud — same prompt, same avatar.

Models tested:
1. Wan 2.7 I2V ($0.10/sec) — native audio + lip sync + voice cloning
2. Wan 2.6 I2V ($0.07/sec promo) — native audio sync, 1080p, 15s max
3. Seedance 2.0 Fast I2V ($0.076/sec promo) — native audio, best lip sync
4. Seedance 1.5 Spicy I2V ($0.049/sec) — native audio, no content filter

All use the SAME avatar image directly — no Seedream workaround needed on Atlas.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except Exception:
    pass

from pipeline import (
    _upload_to_atlas,
    _atlas_run_model,
    ATLASCLOUD_API_KEY,
)
import requests

if not ATLASCLOUD_API_KEY:
    raise RuntimeError("ATLASCLOUD_API_KEY not set")

# ── Config ──────────────────────────────────────────────────────────
AVATAR_PATH = Path(r"C:\Users\adria\Downloads\ChatGPT Image May 4, 2026, 02_11_45 PM.png")
OUTPUT_DIR = Path(__file__).parent / "data" / "output" / "coaqua_v1_audio_compare"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

if not AVATAR_PATH.exists():
    raise FileNotFoundError(f"Avatar not found: {AVATAR_PATH}")

# ── Upload avatar once ──────────────────────────────────────────────
print("[1] Uploading avatar to Atlas Cloud...")
avatar_url = _upload_to_atlas(AVATAR_PATH)
print(f"  URL: {avatar_url[:80]}...")

# ── Single test prompt — hook clip with dialogue ────────────────────
# Keep it short and natural. Dialogue in double quotes for native audio.
PROMPT = (
    'Vertical 9:16 video filmed on an iPhone propped at face level on a kitchen '
    'island, framing her from the chest up. A young woman with dark hair in a messy '
    'bun, mauve crewneck sweater, gold pendant necklace, standing at a modern kitchen '
    'island with white marble countertop. Natural window light from camera-left. '
    'She looks directly into the camera with casual chatty energy and says, '
    '"Okay so I need to talk about this because I have been drinking coconut water '
    'for like three years straight and I always thought it was all the same." '
    'Small head tilt, glances down at the counter then back at the lens. '
    '"Like how different can it really be." Small playful eyebrow raise. '
    'Realistic human voice, natural breath and micro-pauses. Mid-twenties feminine '
    'voice, warm, chatty, genuine curiosity. No robotic AI tone. '
    'Natural window light only, no ring light, no studio lighting. '
    'Visible pores, natural skin texture, no AI glow, no plastic skin. '
    'Static propped phone, no filter, no captions. 9:16 vertical.'
)

DURATION = 5

# ── Models to test ──────────────────────────────────────────────────
MODELS = [
    {
        "id": "wan27",
        "name": "Wan 2.7 I2V",
        "model": "alibaba/wan-2.7/image-to-video",
        "cost_per_sec": 0.10,
        "audio": True,
    },
    {
        "id": "wan26",
        "name": "Wan 2.6 I2V",
        "model": "alibaba/wan-2.6/image-to-video",
        "cost_per_sec": 0.07,
        "audio": True,
    },
    {
        "id": "seedance20fast",
        "name": "Seedance 2.0 Fast Ref2V",
        "model": "bytedance/seedance-2.0-fast/reference-to-video",
        "cost_per_sec": 0.076,
        "audio": True,
    },
    {
        "id": "seedance15spicy",
        "name": "Seedance 1.5 Spicy I2V",
        "model": "bytedance/seedance-v1.5-pro/image-to-video-spicy",
        "cost_per_sec": 0.049,
        "audio": True,
    },
]


def download_video(url: str, out_path: Path) -> Path:
    """Download video from URL to local file."""
    r = requests.get(url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


# ── Generate one clip per model ─────────────────────────────────────
results: list[dict] = []

for i, m in enumerate(MODELS):
    label = f"[{i+2}/{len(MODELS)+1}]"
    print(f"{label} {m['name']} ({m['model']})...")
    t0 = time.time()
    out_path = OUTPUT_DIR / f"{m['id']}.mp4"

    try:
        data = _atlas_run_model(
            m["model"],
            {"prompt": PROMPT, "image": avatar_url, "duration": DURATION},
            timeout_seconds=600,
        )
        outputs = data.get("outputs") or []
        if not outputs:
            out_obj = data.get("output", {})
            if isinstance(out_obj, dict):
                outputs = [out_obj.get("video_url") or out_obj.get("url", "")]
            elif isinstance(out_obj, str):
                outputs = [out_obj]
            elif isinstance(out_obj, list):
                outputs = out_obj

        if outputs and outputs[0]:
            download_video(outputs[0], out_path)
            elapsed = time.time() - t0
            cost = DURATION * m["cost_per_sec"]
            size_kb = out_path.stat().st_size // 1024
            print(f"  Saved: {out_path.name} ({size_kb}KB, {elapsed:.0f}s, ~${cost:.3f})")
            results.append({**m, "status": "ok", "elapsed": elapsed, "path": str(out_path)})
        else:
            print(f"  No output URL in response: {data}")
            results.append({**m, "status": "no_output"})

    except Exception as exc:
        elapsed = time.time() - t0
        print(f"  FAILED ({elapsed:.0f}s): {exc}")
        results.append({**m, "status": f"error: {exc}"})


# ── Summary ─────────────────────────────────────────────────────────
print(f"\n{'='*60}")
print("COMPARISON RESULTS")
print(f"{'='*60}")
for r in results:
    status = r["status"]
    cost = DURATION * r["cost_per_sec"]
    elapsed = r.get("elapsed", 0)
    print(f"  {r['name']:30s} ${cost:.3f}  {elapsed:5.0f}s  {status}")
print(f"\nOutput dir: {OUTPUT_DIR}")
print("Compare videos side-by-side to evaluate audio quality + realism.")
print(f"{'='*60}")
