"""Generate CoAqua UGC — Atlas Cloud Wan 2.2 Turbo Spicy comparison.

Side-by-side test vs Replicate Seedance. Same prompts, different model.
Key advantage: NO face filter — use original ChatGPT avatar directly.
Cost: $0.02/sec vs $0.10/sec = 5x cheaper.
"""
from __future__ import annotations

import os
import time
import subprocess
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except Exception:
    pass

from pipeline import (
    atlas_wan_i2v,
    _upload_to_atlas,
    ATLAS_WAN_TURBO_SPICY,
    ATLAS_WAN_SPICY,
    ATLASCLOUD_API_KEY,
)
import requests

if not ATLASCLOUD_API_KEY:
    raise RuntimeError("ATLASCLOUD_API_KEY not set — add to .env")

# ── Config ──────────────────────────────────────────────────────────
AVATAR_PATH = Path(r"C:\Users\adria\Downloads\ChatGPT Image May 4, 2026, 02_11_45 PM.png")
OUTPUT_DIR = Path(__file__).parent / "data" / "output" / "coaqua_v1_atlas"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

DURATION = 5   # Wan 2.2 Turbo Spicy supports 5s or 8s
MODEL = ATLAS_WAN_TURBO_SPICY  # $0.02/sec — cheapest

# ── No Seedream step needed! Wan has zero face filtering ──────────
print(f"[1/4] Using original avatar directly (no face filter on Wan)...")
if not AVATAR_PATH.exists():
    raise FileNotFoundError(f"Avatar not found: {AVATAR_PATH}")

# Copy avatar to output dir for reference
import shutil
avatar_copy = OUTPUT_DIR / "avatar_original.png"
shutil.copy2(AVATAR_PATH, avatar_copy)
print(f"  Avatar: {avatar_copy} ({avatar_copy.stat().st_size // 1024}KB)")


# ── Mandatory verbatim realism blocks (from SKILL doc) ─────────────
VOICE_OPENER = (
    "Voice direction: realistic human voice with no robotic AI tone, "
    "no flat synthesis, natural breath and micro-pauses between words."
)
VOICE_CLOSER = 'No filler words, no "um," no awkward pauses.'

LIGHTING_BLOCK = (
    "Lighting: natural window light only, single soft daylight source from "
    "a tall kitchen window camera-left, warm neutral color temperature around "
    "five thousand kelvin, gentle directional shadows on the right side of her face, "
    "no fill light, no ring light, no studio lighting, soft ambient bounce from "
    "white cabinets and marble countertops."
)

REALISM_GUARDRAILS = (
    "Realism guardrails: realistic human voice with no robotic AI tone, "
    "realistic natural movement with weight and physics, realistic visuals — "
    "natural window light only, off-center slightly imperfect framing with her "
    "face not perfectly centered, subtle phone-camera grain, visible pores across "
    "forehead and nose, uneven skin texture with natural patchiness, facial "
    "asymmetry with one eye slightly different from the other, faint under-eye "
    "darkness, soft smile lines around the mouth, mild nose redness, a few "
    "controlled flyaways escaping her bun, no smoothing, no AI glow, no plastic skin."
)

FINAL_SPEC = (
    "Preserve exact photorealistic features, lifelike human skin with zero "
    "stylization — must look indistinguishable from a real human. Raw authentic "
    "feel, static propped phone with subtle ambient kitchen tone, no filter, "
    "no captions, no text overlays. 9:16 vertical."
)

SETTING_DETAILS = (
    "Modern kitchen island, white marble counter with a dark navy CoAqua aluminum "
    "can with lime green text, a glass of water, a stack of cookbooks supporting "
    "the phone, a small wooden cutting board, a hanging pendant light blurred "
    "in the background."
)

# ── Test clips — 3 key moments (hook, taste, verdict) ──────────────
# Using 5s clips since Wan Turbo Spicy sweet spot is 5s
# Same dialogue/structure as Seedance version but trimmed for 5s (~15 words)

CLIPS = [
    {
        "id": "clip_01_hook",
        "prompt": (
            "Vertical 9:16 video filmed on an iPhone propped at face level on a kitchen "
            "island, framing her from the chest up. The clip opens with @image_1 standing "
            "at her kitchen island — phone propped against a stack of cookbooks catching "
            "her looking directly into the lens with a casual half-smile, dark hair pulled "
            "into a messy bun with loose face-framing strands, mauve crewneck sweater, "
            "gold pendant necklace, no makeup. The phone stays propped, slight ambient "
            "kitchen tone. She looks directly into the camera with casual chatty energy "
            'and says, "Okay so I need to talk about this coconut water." '
            "Small head tilt, glances down at the counter then back at the lens. "
            f"{VOICE_OPENER} Think mid-twenties feminine voice — warm, chatty, curious. "
            '"Okay so" opens fast and amused. "I need to talk about this coconut water" '
            'rolls off matter-of-fact. '
            f"{VOICE_CLOSER} "
            f"{LIGHTING_BLOCK} "
            f"{SETTING_DETAILS} "
            "Expression starts casual and relaxed, ends with genuine curiosity. "
            f"{REALISM_GUARDRAILS} "
            f"{FINAL_SPEC}"
        ),
    },
    {
        "id": "clip_02_taste",
        "prompt": (
            "Vertical 9:16 video filmed on an iPhone propped at face level on a kitchen "
            "island, framing her from the chest up. The clip continues with @image_1 "
            "picking up the dark navy CoAqua can and taking a slow sip. Her eyes widen. "
            "She looks directly into the camera with impressed energy and says, "
            '"It tastes like someone cracked open an actual coconut." '
            "Small bashful smile, sets the can down gently. "
            f"{VOICE_OPENER} Think mid-twenties feminine voice genuinely impressed — warm, "
            'slightly awed. "It tastes like someone cracked open an actual coconut" '
            'rolls off warm and satisfied. '
            f"{VOICE_CLOSER} "
            f"{LIGHTING_BLOCK} "
            f"{SETTING_DETAILS} "
            "Expression starts curious, ends with warm appreciation. "
            f"{REALISM_GUARDRAILS} "
            f"{FINAL_SPEC}"
        ),
    },
    {
        "id": "clip_03_verdict",
        "prompt": (
            "Vertical 9:16 video filmed on an iPhone propped at face level on a kitchen "
            "island, framing her from the chest up. The clip continues with @image_1 "
            "looking directly into the propped phone camera with quiet conviction. She "
            "sets the can down and leans toward the lens. She says, "
            '"I am not going back. Try this one time." '
            "Small confident smirk, taps the can once. "
            f"{VOICE_OPENER} Think mid-twenties feminine voice delivering a verdict — "
            'certain, confident. "I am not going back" lands clipped. '
            '"Try this one time" lifts like a dare. '
            f"{VOICE_CLOSER} "
            f"{LIGHTING_BLOCK} "
            f"{SETTING_DETAILS} "
            "Expression starts calm and certain, ends with a warm knowing smirk. "
            f"{REALISM_GUARDRAILS} "
            f"{FINAL_SPEC}"
        ),
    },
]


# ── Generate clips ──────────────────────────────────────────────────
clip_paths: list[Path] = []

for i, clip in enumerate(CLIPS):
    print(f"[{i+2}/4] Generating {clip['id']} via Atlas Wan Turbo Spicy...")
    t0 = time.time()

    out_path = OUTPUT_DIR / f"{clip['id']}.mp4"
    atlas_wan_i2v(
        image_path=AVATAR_PATH,
        prompt=clip["prompt"],
        out_path=out_path,
        model=MODEL,
        duration=DURATION,
        timeout_seconds=600,
    )
    clip_paths.append(out_path)

    elapsed = time.time() - t0
    cost = DURATION * 0.02
    print(f"  Saved: {out_path.name} ({elapsed:.0f}s, ~${cost:.2f})")


# ── Stitch clips ────────────────────────────────────────────────────
print("[4/4] Stitching clips...")

concat_file = OUTPUT_DIR / "concat.txt"
with open(concat_file, "w") as f:
    for p in clip_paths:
        f.write(f"file '{p.name}'\n")

final_output = OUTPUT_DIR / "coaqua_v1_atlas_wan_FINAL.mp4"
subprocess.run([
    "ffmpeg", "-y", "-f", "concat", "-safe", "0",
    "-i", str(concat_file),
    "-c", "copy",
    str(final_output),
], check=True, cwd=str(OUTPUT_DIR))

total_cost = len(CLIPS) * DURATION * 0.02
print(f"\n{'='*60}")
print(f"DONE! Final video: {final_output}")
print(f"Total cost: ~${total_cost:.2f} ({len(CLIPS)} clips x {DURATION}s x $0.02/sec)")
print(f"Compare with Seedance version: data/output/coaqua_v1/coaqua_v1_honest_switch_FINAL.mp4")
print(f"{'='*60}")
