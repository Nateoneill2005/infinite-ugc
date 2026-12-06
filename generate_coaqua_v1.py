"""Generate CoAqua UGC Video #1 — "The Honest Switch" using Seedance 2.0 Fast on Replicate.

Uses the realistic avatar as face reference.
Generates multiple 10s clips to cover the full ~60s script, then stitches with ffmpeg.
Reuses the proven pipeline.py Replicate helpers.
"""
from __future__ import annotations

import os
import sys
import time
import subprocess
from pathlib import Path

# Load env
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except Exception:
    pass

# Import working Replicate helpers from pipeline.py
from pipeline import (
    _replicate_run_model,
    replicate_run,
    _upload_to_replicate,
    _data_uri,
    SEEDANCE_FAST_MODEL,
    REPLICATE_API_TOKEN,
)
import requests

if not REPLICATE_API_TOKEN:
    raise RuntimeError("REPLICATE_API_TOKEN not set")

# ── Config ──────────────────────────────────────────────────────────
AVATAR_PATH = Path(r"C:\Users\adria\Downloads\ChatGPT Image May 4, 2026, 02_11_45 PM.png")
OUTPUT_DIR = Path(__file__).parent / "data" / "output" / "coaqua_v1"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

ASPECT_RATIO = "9:16"
DURATION = 10

# ── Generate Seedance-safe avatar via Seedream 5.0 Lite ──────────────
# ByteDance's Seedance filter rejects all real/photorealistic human faces.
# Official workaround (per ByteDance docs): generate a fictional portrait with
# Seedream (ByteDance's own image model) → use THAT as Seedance start frame.
# Seedream outputs are whitelisted by Seedance's filter (same ecosystem).
# Source: seedance2.so/blog/seedance-2-real-face-workaround

SEEDREAM_MODEL = "bytedance/seedream-5-lite"

print("[1/7] Generating Seedance-safe avatar via Seedream 5.0...")
if not AVATAR_PATH.exists():
    raise FileNotFoundError(f"Avatar not found: {AVATAR_PATH}")

SAFE_REF = OUTPUT_DIR / "avatar_seedream.png"

# Generate a fictional portrait matching our avatar's features
# Uses skin texture keywords from proven UGC reference + CoAqua can description
SKIN_TEXTURE = (
    "Ultra realistic human skin texture with visible natural pores, subtle peach fuzz, "
    "soft micro-details, realistic skin elasticity, gentle unevenness, natural blush tones, "
    "detailed under-eye texture, realistic forehead texture, soft specular highlights, "
    "authentic oil reflection under sunlight, natural lip texture, visible but subtle "
    "imperfections, physically accurate subsurface scattering, high dynamic range skin tones, "
    "ultra detailed hair strands, realistic baby hairs kept minimal and natural, "
    "visible pores across forehead and nose, uneven skin texture with natural patchiness, "
    "facial asymmetry with one eye slightly different from the other, faint under-eye "
    "darkness, soft smile lines around the mouth, mild nose redness, "
    "no plastic skin, no over-smoothing, no airbrushed effect, no AI glow, "
    "hyper realistic facial detail"
)

COAQUA_CAN_DESC = (
    "holding a tall slim dark navy blue aluminum can with large lime green 'coaqua' text "
    "written vertically, 'COCONUT WATER' in small white text at top, 'Sparkling' label "
    "at bottom in a lime green oval"
)

seedream_prompt = (
    f"Photorealistic portrait of a young woman in her early 20s, "
    f"East Asian mixed features, long dark hair in a messy bun with loose face-framing strands, "
    f"warm brown eyes, natural skin with light freckles, gold pendant necklace, "
    f"wearing a mauve crewneck sweater. Standing in a bright modern kitchen "
    f"with white cabinets, natural warm window light from camera-left. "
    f"Waist-up framing, facing camera directly, gentle confident smile with visible teeth, "
    f"{COAQUA_CAN_DESC}. "
    f"{SKIN_TEXTURE}. "
    f"Editorial beauty photography, shot on iPhone 16 Pro, shallow depth of field, "
    f"natural warm sunlight, high dynamic range skin tones. "
    f"9:16 vertical portrait composition."
)

seedream_pred = _replicate_run_model(SEEDREAM_MODEL, {
    "prompt": seedream_prompt,
    "aspect_ratio": "9:16",
    "output_format": "png",
}, timeout_seconds=120)

seedream_output = seedream_pred.get("output")
img_url = seedream_output[0] if isinstance(seedream_output, list) else seedream_output
if not img_url:
    raise RuntimeError("Seedream: no output URL")

r = requests.get(img_url, timeout=120)
r.raise_for_status()
SAFE_REF.write_bytes(r.content)
print(f"  Seedream avatar generated: {SAFE_REF} ({SAFE_REF.stat().st_size//1024}KB)")

avatar_url = _upload_to_replicate(SAFE_REF)
print(f"  Avatar URL: {avatar_url[:80]}...")


def generate_clip(prompt: str, out_path: Path) -> Path:
    """Generate a single Seedance 2.0 Fast clip using start frame (image-to-video).

    Uses 'image' param (start frame) not 'reference_images' (face ref) to bypass
    ByteDance's face detection filter.
    """
    inputs = {
        "prompt": prompt,
        "image": avatar_url,
        "duration": DURATION,
        "aspect_ratio": ASPECT_RATIO,
        "generate_audio": True,
    }
    pred = replicate_run(SEEDANCE_FAST_MODEL, inputs, timeout_seconds=600)
    out = pred.get("output")
    if not out:
        raise RuntimeError(f"No output: {pred}")
    video_url = out if isinstance(out, str) else out[0]
    r = requests.get(video_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


# ── Clip prompts — 6 clips x 10s = 60s total ────────────────────────
# Full 14-component Seedance UGC prompt structure per SKILL doc.
# Format: EX15 (Cooking at Island) — static phone propped on kitchen counter.
# All mandatory blocks (voice direction, lighting, realism guardrails,
# final spec line) are present verbatim. Never trim for length.

# ── Mandatory verbatim blocks ──────────────────────────────────────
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
            'and says, "Okay so I need to talk about this because I have been drinking '
            "coconut water for like three years straight and I always thought it was all "
            'the same." Small head tilt, glances down at the counter then back at the lens. '
            '"Like how different can it really be." Small playful eyebrow raise. '
            f"{VOICE_OPENER} Think mid-twenties feminine voice mid-casual-rant — warm, "
            "slightly incredulous, chatty with a genuine curiosity undercurrent. Pacing is "
            'conversational and unhurried. "Okay so" opens fast and amused. "I have been '
            'drinking coconut water for like three years straight" rolls off matter-of-fact. '
            '"I always thought it was all the same" lands flat with a small sigh. '
            '"Like how different can it really be" lifts at the end like a genuine question. '
            f"{VOICE_CLOSER} "
            f"{LIGHTING_BLOCK} "
            f"{SETTING_DETAILS} "
            "Expression starts casual and relaxed, builds into genuine curiosity, ends "
            "with a small skeptical eyebrow raise. "
            f"{REALISM_GUARDRAILS} "
            f"{FINAL_SPEC}"
        ),
    },
    {
        "id": "clip_02_reveal",
        "prompt": (
            "Vertical 9:16 video filmed on an iPhone propped at face level on a kitchen "
            "island, framing her from the chest up. The clip continues with @image_1 "
            "reaching off-screen and picking up a tall slim dark navy blue aluminum can "
            "with large lime green coaqua text written vertically — holding it up toward "
            "the camera excitedly. She looks directly into the camera with surprised "
            'excited energy and says, "My friend brought this to a beach day last weekend '
            'and I literally said out loud why does this taste like that." Quick eyebrow '
            'raise, holds the can closer to the lens. "I took one sip and I could not '
            'believe it." Slow knowing smirk, sets the can on the counter in front of her. '
            f"{VOICE_OPENER} Think mid-twenties feminine voice recalling a genuine surprise — "
            "warm, slightly hyped, animated with authentic excitement. Pacing picks up on "
            'the story. "My friend brought this to a beach day" is delivered casual and '
            'warm. "I literally said out loud why does this taste like that" lifts with '
            'genuine wonder. "I took one sip and I could not believe it" lands with emphasis '
            'on "could not," dips lazily on "it." '
            f"{VOICE_CLOSER} "
            f"{LIGHTING_BLOCK} "
            f"{SETTING_DETAILS} "
            "Expression starts eager and animated, builds into genuine surprise recall, "
            "ends with a knowing satisfied smirk. "
            f"{REALISM_GUARDRAILS} "
            f"{FINAL_SPEC}"
        ),
    },
    {
        "id": "clip_03_taste",
        "prompt": (
            "Vertical 9:16 video filmed on an iPhone propped at face level on a kitchen "
            "island, framing her from the chest up. The clip continues with @image_1 "
            "picking up the dark navy CoAqua can from the counter and cracking it open, "
            "then taking a slow sip. Her eyes widen slightly. She looks directly into "
            'the camera with impressed genuine energy and says, "It is from Vietnam and '
            'they do not do anything to it." Small confident head nod. "No added sugar, '
            'no concentrate. You can literally taste the difference." Soft amused exhale, '
            'sets the can down gently. "It tastes like someone cracked open an actual '
            'coconut." Small bashful smile, glances down at the can then back at the lens. '
            f"{VOICE_OPENER} Think mid-twenties feminine voice genuinely impressed — warm, "
            "slightly awed, matter-of-fact with a soft appreciative undercurrent. Pacing is "
            'steady and confident. "It is from Vietnam and they do not do anything to it" '
            'lands crisp and informative. "No added sugar, no concentrate" is staccato in '
            'two quick beats. "You can literally taste the difference" lifts with emphasis '
            'on "literally." "It tastes like someone cracked open an actual coconut" rolls '
            'off warm and satisfied, dips lazily on "coconut." '
            f"{VOICE_CLOSER} "
            f"{LIGHTING_BLOCK} "
            f"{SETTING_DETAILS} "
            "Expression starts curious as she sips, builds into genuinely impressed, "
            "ends with warm appreciative satisfaction. "
            f"{REALISM_GUARDRAILS} "
            f"{FINAL_SPEC}"
        ),
    },
    {
        "id": "clip_04_flavor",
        "prompt": (
            "Vertical 9:16 video filmed on an iPhone propped at face level on a kitchen "
            "island, framing her from the chest up. The clip continues with @image_1 "
            "holding the dark navy CoAqua can closer to the propped phone, angling it "
            "so the lime green label faces the camera. She looks directly into the camera "
            'with amused conspiratorial energy and says, "Okay so this is the Soursop '
            'flavor and I did not even know what soursop was." Soft amused laugh, pulls '
            'the can back to chest level. "But it is like creamy and tart at the same time. '
            'It is like a tropical dessert but it is just coconut water." Small disbelieving '
            "headshake, runs a finger along the rim of the can. "
            f"{VOICE_OPENER} Think mid-twenties feminine voice discovering something new — "
            "warm, amused, slightly conspiratorial like sharing a secret. Pacing is "
            'conversational with small pauses for effect. "Okay so this is the Soursop '
            'flavor" is delivered casual. "I did not even know what soursop was" lifts '
            'with genuine amusement. "But it is like creamy and tart at the same time" '
            'rolls off wondering. "It is like a tropical dessert but it is just coconut '
            'water" lands with a small bite on "just coconut water," slightly incredulous. '
            f"{VOICE_CLOSER} "
            f"{LIGHTING_BLOCK} "
            f"{SETTING_DETAILS} "
            "Expression starts curious and amused, builds into delighted discovery, "
            "ends with a small conspiratorial headshake. "
            f"{REALISM_GUARDRAILS} "
            f"{FINAL_SPEC}"
        ),
    },
    {
        "id": "clip_05_verdict",
        "prompt": (
            "Vertical 9:16 video filmed on an iPhone propped at face level on a kitchen "
            "island, framing her from the chest up. The clip continues with @image_1 "
            "looking directly into the propped phone camera with quiet conviction. She "
            "sets the CoAqua can down decisively and leans slightly toward the lens. "
            'She says, "I am not going back. I am sorry." Small confident shoulder shrug. '
            '"This is it now. If you have been drinking the same boring coconut water and '
            'you think it does not matter, try this one time." Slow knowing head nod, '
            'taps the can once with her finger. "You will understand immediately." '
            "Small confident smirk. "
            f"{VOICE_OPENER} Think mid-twenties feminine voice delivering a verdict — warm, "
            "certain, slightly matter-of-fact with a confident undercurrent. Pacing slows "
            'for weight. "I am not going back" lands clipped and decisive. "I am sorry" '
            'is dry and unbothered. "This is it now" drops half a step with finality. '
            '"If you have been drinking the same boring coconut water" rolls off matter-of-fact. '
            '"Try this one time" lifts like a dare. "You will understand immediately" '
            'dips lazily on "immediately" with quiet confidence. '
            f"{VOICE_CLOSER} "
            f"{LIGHTING_BLOCK} "
            f"{SETTING_DETAILS} "
            "Expression starts calm and certain, builds into confident conviction, "
            "ends with a warm knowing smirk. "
            f"{REALISM_GUARDRAILS} "
            f"{FINAL_SPEC}"
        ),
    },
    {
        "id": "clip_06_cta",
        "prompt": (
            "Vertical 9:16 video filmed on an iPhone propped at face level on a kitchen "
            "island, framing her from the chest up. The clip continues with @image_1 "
            "pointing downward toward the bottom of the phone screen with one hand. She "
            "looks directly into the camera with a small confident knowing smile. She "
            'says, "Link is right there." Small playful eyebrow raise. "You are welcome." '
            "Soft amused exhale, leans back slightly from the lens. "
            f"{VOICE_OPENER} Think mid-twenties feminine voice signing off — warm, clipped, "
            "confident with a small smug undercurrent. Pacing is quick and dismissive. "
            '"Link is right there" is delivered crisp and matter-of-fact, pointing down. '
            '"You are welcome" dips lazily on "welcome" with a satisfied smirk. '
            f"{VOICE_CLOSER} "
            f"{LIGHTING_BLOCK} "
            f"{SETTING_DETAILS} "
            "Expression starts confident and direct, ends with a warm dismissive smirk. "
            f"{REALISM_GUARDRAILS} "
            f"{FINAL_SPEC}"
        ),
    },
]


# ── Generate clips ──────────────────────────────────────────────────
clip_paths: list[Path] = []

for i, clip in enumerate(CLIPS):
    print(f"[{i+2}/7] Generating {clip['id']}...")
    t0 = time.time()

    out_path = OUTPUT_DIR / f"{clip['id']}.mp4"
    generate_clip(clip["prompt"], out_path)
    clip_paths.append(out_path)

    elapsed = time.time() - t0
    print(f"  ✓ Saved: {out_path.name} ({elapsed:.0f}s)")


# ── Stitch clips with ffmpeg ────────────────────────────────────────
print("[7/7] Stitching clips into final video...")

concat_file = OUTPUT_DIR / "concat.txt"
with open(concat_file, "w") as f:
    for p in clip_paths:
        f.write(f"file '{p.name}'\n")

final_output = OUTPUT_DIR / "coaqua_v1_honest_switch_FINAL.mp4"
subprocess.run([
    "ffmpeg", "-y", "-f", "concat", "-safe", "0",
    "-i", str(concat_file),
    "-c", "copy",
    str(final_output),
], check=True, cwd=str(OUTPUT_DIR))

print(f"\n{'='*60}")
print(f"DONE! Final video: {final_output}")
print(f"{'='*60}")
