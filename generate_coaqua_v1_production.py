"""CoAqua UGC TikTok — Production 45s (9 × 5s clips)

Model: Seedance 2.0 Fast on Atlas Cloud
- Native audio + lip sync
- No face filter (Atlas Cloud bypass)
- $0.076/sec × 45s = ~$3.42 total

Consistency anchors (repeated every clip):
- Same avatar image as start frame
- Same wardrobe: mauve crewneck sweater, gold pendant necklace
- Same setting: modern kitchen island, white marble, natural window light
- Same camera: phone propped at face level, static, 9:16 vertical
- Same character description block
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
    _upload_to_atlas,
    _atlas_run_model,
    ATLASCLOUD_API_KEY,
    ATLAS_SEEDANCE_FAST_I2V,
)
import requests

if not ATLASCLOUD_API_KEY:
    raise RuntimeError("ATLASCLOUD_API_KEY not set")

# ── Config ──────────────────────────────────────────────────────────
AVATAR_PATH = Path(r"C:\Users\adria\Downloads\ChatGPT Image May 4, 2026, 02_11_45 PM.png")
OUTPUT_DIR = Path(__file__).parent / "data" / "output" / "coaqua_v1_production"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MODEL = ATLAS_SEEDANCE_FAST_I2V  # bytedance/seedance-2.0-fast/reference-to-video
DURATION = 15
COST_PER_SEC = 0.076

if not AVATAR_PATH.exists():
    raise FileNotFoundError(f"Avatar not found: {AVATAR_PATH}")

# All verbatim blocks are embedded directly in each prompt as one
# continuous prose block per SKILL training. No external constants.


# ── PROVEN FORMAT: Walking selfie, yapping/drama style ──────────────
# Research findings (2025-2026 TikTok organic growth data):
# - 20-40s medium length = highest performing (2M avg views, 4.06% ER)
# - "Day in the life" with product as casual prop, NOT the star
# - Emotion first, CTA is a small detail noticed after
# - Brief specific mentions > extended pitch sequences
# - Restraint signals authenticity
# - Problem → discovery → resolution arc
#
# Script approach: She's yapping about life drama while casually
# sipping a sparkling coconut water. The drink is a background prop.
# Organic mention happens naturally mid-rant, not as a pitch.
#
# NOTE: The model cannot generate a specific branded can from text.
# The can will look generic. For production, composite the real can
# in post or use a real product shot as reference.

CLIPS = [
    {
        "id": "clip_01_drama",
        "prompt": (
            "Vertical 9:16 walking selfie video filmed on an iPhone, starting from a low-angle shot then rising up as she lifts the phone. The clip opens with @image_1 captured from a low angle in her kitchen — phone pointed up at her from waist level, catching her looking down into the lens with a conspiratorial smirk, holding a tall sparkling water can in one hand. She lifts the phone up to a normal selfie angle as she starts walking slowly through the kitchen. The camera follows her face as she moves, slight natural handheld bounce. She looks directly into the camera with bratty high-energy delivery and says, \"Okay so I need to tell you what happened because I am still processing.\" Small head tilt, takes a casual sip from the can while walking. \"My roommate — love her — but she just told me she has been talking to my ex for three weeks. Three weeks.\" She rolls her eyes, keeps walking past the counter. \"And she said it with a straight face like I was supposed to be cool with it.\" Quick eyebrow raise, takes another sip. \"Girl. I am not cool with it. I am the opposite of cool with it.\" Small dismissive hand flick, walks past the fridge. \"Anyway — I am drinking my little coconut water, minding my business, manifesting her downfall.\" She smirks and holds the can up briefly toward the lens. Voice direction: realistic human voice with no robotic AI tone, no flat synthesis, natural breath and micro-pauses between words. Think mid-twenties feminine voice walking through her kitchen ranting to her best friend — bratty, animated, slightly dramatic with genuine emotion underneath. Pacing is rapid-fire and yappy, talking faster than necessary because she has so much to say. \"Okay so\" opens fast and heated. \"I need to tell you what happened\" lifts with urgency. \"Because I am still processing\" drops slightly like she is overwhelmed. \"Three weeks\" hits hard with emphasis, repeated for effect. \"With a straight face\" rolls off incredulous. \"Like I was supposed to be cool with it\" lifts at the end in disbelief. \"Girl\" is clipped and loaded. \"I am the opposite of cool with it\" drops certain. \"Anyway\" shifts tone to deliberately casual. \"My little coconut water\" is soft and affectionate, tossed off like a side thought. \"Manifesting her downfall\" lands dry and deadpan. No filler words, no \"um,\" no awkward pauses. Lighting: natural window light only, single soft daylight source pouring in from a tall kitchen window camera-left, warm neutral color temperature around five thousand kelvin, gentle directional shadows falling softly on the right side of her face, no fill light, no ring light, no studio lighting, soft ambient bounce off the white cabinets and marble countertops. Modern bright kitchen, white cabinets, marble countertops, wooden ceiling accent overhead. Expression starts heated and conspiratorial, builds into bratty animated disbelief by the middle, ends with dry satisfied calm. Realism guardrails: realistic human voice with no robotic AI tone, realistic natural movement with weight and physics, realistic visuals — natural window light only, off-center slightly imperfect framing with her face not perfectly centered in the shot, subtle phone-camera grain, visible pores across forehead and nose, uneven skin texture with natural patchiness, facial asymmetry with one eye slightly different from the other, faint under-eye darkness, soft smile lines around the mouth, mild nose redness, a few controlled flyaways in her hair, no smoothing, no AI glow, no plastic skin. Preserve exact photorealistic features, lifelike human skin with zero stylization — must look indistinguishable from a real human. Raw authentic feel, slight natural handheld camera movement as she walks, no filter, no captions, no text overlays. 9:16 vertical."
        ),
    },
    {
        "id": "clip_02_rant",
        "prompt": (
            "Vertical 9:16 walking selfie video filmed on an iPhone, starting from a low-angle shot then rising up as she lifts the phone. The clip opens with @image_1 captured from a low angle in her kitchen — phone pointed up at her from waist level, catching her looking down into the lens with an exasperated smirk, holding a tall sparkling water can in one hand. She lifts the phone up to a normal selfie angle as she starts walking slowly through the kitchen. The camera follows her face as she moves, slight natural handheld bounce. She looks directly into the camera with animated ranting energy and says, \"And the worst part is she keeps texting me like nothing happened.\" Small disbelieving headshake, takes a sip from the can. \"Sending me reels. Asking me what I want for dinner. Babe — you are dead to me right now and you are asking about dinner.\" Suppressed smirk, walks past the counter. \"I swear the audacity of people in twenty twenty six is like — unmatched.\" Quick eyebrow raise, gestures with the can. \"Like at least have the decency to be weird about it. Do not just act normal.\" She leans slightly toward the lens. \"Honestly this sparkling coconut water is the only thing keeping me sane today. It is so good.\" Small knowing head tilt, takes a long slow sip while looking directly into the lens. Voice direction: realistic human voice with no robotic AI tone, no flat synthesis, natural breath and micro-pauses between words. Think mid-twenties feminine voice mid-rant walking through her kitchen — exasperated, animated, oscillating between genuine frustration and theatrical drama. Pacing is quick and punchy with dramatic pauses for effect. \"And the worst part\" opens heated. \"Like nothing happened\" drops incredulous. \"Sending me reels\" is staccato and disbelieving. \"Asking me what I want for dinner\" lifts with mock horror. \"Babe — you are dead to me\" is delivered flat and certain. \"And you are asking about dinner\" lifts at the end in disbelief. \"The audacity\" elongates slightly for emphasis. \"Unmatched\" drops with finality. \"At least have the decency to be weird about it\" is genuine advice delivered at speed. \"Honestly this sparkling coconut water\" shifts to soft and genuine, like she is noticing it for the first time. \"Is the only thing keeping me sane\" lands warm and sincere. \"It is so good\" is quiet, genuine, almost surprised. No filler words, no \"um,\" no awkward pauses. Lighting: natural window light only, single soft daylight source pouring in from a tall kitchen window camera-left, warm neutral color temperature around five thousand kelvin, gentle directional shadows falling softly on the right side of her face, no fill light, no ring light, no studio lighting, soft ambient bounce off the white cabinets and marble countertops. Modern bright kitchen, white cabinets, marble countertops, wooden ceiling accent overhead. Expression starts exasperated, builds into animated theatrical frustration, softens momentarily when she mentions the drink, ends with a quiet knowing calm. Realism guardrails: realistic human voice with no robotic AI tone, realistic natural movement with weight and physics, realistic visuals — natural window light only, off-center slightly imperfect framing with her face not perfectly centered in the shot, subtle phone-camera grain, visible pores across forehead and nose, uneven skin texture with natural patchiness, facial asymmetry with one eye slightly different from the other, faint under-eye darkness, soft smile lines around the mouth, mild nose redness, a few controlled flyaways in her hair, no smoothing, no AI glow, no plastic skin. Preserve exact photorealistic features, lifelike human skin with zero stylization — must look indistinguishable from a real human. Raw authentic feel, slight natural handheld camera movement as she walks, no filter, no captions, no text overlays. 9:16 vertical."
        ),
    },
    {
        "id": "clip_03_closer",
        "prompt": (
            "Vertical 9:16 walking selfie video filmed on an iPhone, starting from a low-angle shot then rising up as she lifts the phone. The clip opens with @image_1 captured from a low angle in her kitchen — phone pointed up at her from waist level, catching her looking down into the lens with a calm dismissive smirk, holding a tall sparkling water can in one hand. She lifts the phone up to a normal selfie angle as she starts walking slowly through the kitchen. The camera follows her face as she moves, slight natural handheld bounce. She looks directly into the camera with calm dismissive energy and says, \"So yeah that is the update. My roommate is a traitor and I am thriving regardless.\" Small confident shrug, takes a sip from the can. \"Also — wait — if you have not tried sparkling coconut water you are missing out. This is Co Aqua. It is genuinely so good I buy it every single week now.\" She holds the can up toward the lens briefly then pulls it back. \"Okay but back to the drama — I have not decided if I am going to confront her or just be passive aggressive for the rest of the lease.\" Slow knowing smirk, walks past the counter. \"Comment what you would do because I need guidance.\" She leans into the camera slightly. \"Anyway. Sip sip. Bye.\" Takes a final sip, gives a small wave. Voice direction: realistic human voice with no robotic AI tone, no flat synthesis, natural breath and micro-pauses between words. Think mid-twenties feminine voice wrapping up her rant — shifting between genuine drama and casually tossed-off product mention like it is a natural thought that popped into her head. Pacing slows slightly from the earlier rant energy, more relaxed and resolved. \"So yeah that is the update\" opens with tired finality. \"My roommate is a traitor\" is deadpan. \"And I am thriving regardless\" lifts with mock confidence. \"Also — wait\" is a genuine interruption, like the thought just occurred to her. \"If you have not tried sparkling coconut water\" is casual and quick. \"This is Co Aqua\" is crisp and clear, named once like telling a friend. \"It is genuinely so good\" is warm and sincere, no sell energy. \"I buy it every single week now\" is factual and tossed off. \"Okay but back to the drama\" snaps attention back quickly. \"I have not decided\" is genuine deliberation. \"Or just be passive aggressive for the rest of the lease\" lifts at the end amused. \"Comment what you would do\" is direct and real. \"Anyway. Sip sip. Bye\" dips lazily, bored and dismissive. No filler words, no \"um,\" no awkward pauses. Lighting: natural window light only, single soft daylight source pouring in from a tall kitchen window camera-left, warm neutral color temperature around five thousand kelvin, gentle directional shadows falling softly on the right side of her face, no fill light, no ring light, no studio lighting, soft ambient bounce off the white cabinets and marble countertops. Modern bright kitchen, white cabinets, marble countertops, wooden ceiling accent overhead. Expression starts with tired calm resolution, brightens genuinely when mentioning the drink, shifts back to amused scheming for the drama, ends with dismissive bored warmth. Realism guardrails: realistic human voice with no robotic AI tone, realistic natural movement with weight and physics, realistic visuals — natural window light only, off-center slightly imperfect framing with her face not perfectly centered in the shot, subtle phone-camera grain, visible pores across forehead and nose, uneven skin texture with natural patchiness, facial asymmetry with one eye slightly different from the other, faint under-eye darkness, soft smile lines around the mouth, mild nose redness, a few controlled flyaways in her hair, no smoothing, no AI glow, no plastic skin. Preserve exact photorealistic features, lifelike human skin with zero stylization — must look indistinguishable from a real human. Raw authentic feel, slight natural handheld camera movement as she walks, no filter, no captions, no text overlays. 9:16 vertical."
        ),
    },
]


# ── Generate ────────────────────────────────────────────────────────
print(f"CoAqua UGC Production — Seedance 2.0 Fast on Atlas Cloud")
print(f"Model: {MODEL}")
print(f"Clips: {len(CLIPS)} × {DURATION}s = {len(CLIPS) * DURATION}s")
print(f"Est. cost: ~${len(CLIPS) * DURATION * COST_PER_SEC:.2f}")
print(f"{'='*60}\n")

# Upload avatar once
print("[1] Uploading avatar...")
avatar_url = _upload_to_atlas(AVATAR_PATH)
print(f"  URL: {avatar_url[:60]}...\n")

clip_paths: list[Path] = []
total_cost = 0.0

for i, clip in enumerate(CLIPS):
    label = f"[{i+2}/{len(CLIPS)+1}]"
    print(f"{label} {clip['id']}...")
    t0 = time.time()
    out_path = OUTPUT_DIR / f"{clip['id']}.mp4"

    try:
        data = _atlas_run_model(
            MODEL,
            {
                "prompt": clip["prompt"],
                "image": avatar_url,
                "reference_images": [avatar_url],
                "duration": DURATION,
                "aspect_ratio": "9:16",
                "resolution": "720p",
                "generate_audio": True,
            },
            timeout_seconds=300,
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

        if not outputs or not outputs[0]:
            raise RuntimeError(f"No output: {data}")

        r = requests.get(outputs[0], timeout=600, stream=True)
        r.raise_for_status()
        with open(out_path, "wb") as fh:
            for chunk in r.iter_content(chunk_size=65536):
                fh.write(chunk)

        elapsed = time.time() - t0
        cost = DURATION * COST_PER_SEC
        total_cost += cost
        clip_paths.append(out_path)
        print(f"  OK ({elapsed:.0f}s, ${cost:.3f}) → {out_path.name}")

    except Exception as exc:
        elapsed = time.time() - t0
        print(f"  FAILED ({elapsed:.0f}s): {exc}")
        # Skip failed clip but continue

print(f"\n[{len(CLIPS)+1}/{len(CLIPS)+1}] Stitching {len(clip_paths)} clips...")

# ── Stitch ──────────────────────────────────────────────────────────
if len(clip_paths) >= 2:
    concat_file = OUTPUT_DIR / "concat.txt"
    with open(concat_file, "w") as f:
        for p in clip_paths:
            f.write(f"file '{p.name}'\n")

    final_output = OUTPUT_DIR / "coaqua_v1_PRODUCTION_45s.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", str(concat_file),
        "-c", "copy",
        str(final_output),
    ], check=True, cwd=str(OUTPUT_DIR), capture_output=True)

    print(f"  Final: {final_output}")
else:
    print("  Not enough clips to stitch")
    final_output = clip_paths[0] if clip_paths else None

# ── Summary ─────────────────────────────────────────────────────────
print(f"\n{'='*60}")
print(f"PRODUCTION COMPLETE")
print(f"  Clips generated: {len(clip_paths)}/{len(CLIPS)}")
print(f"  Duration: {len(clip_paths) * DURATION}s")
print(f"  Total cost: ~${total_cost:.2f}")
print(f"  Output: {final_output}")
print(f"{'='*60}")
