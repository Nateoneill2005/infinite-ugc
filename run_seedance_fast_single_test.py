from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import requests

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

from pipeline import (
    _replicate_run_model,
    _upload_to_replicate,
    replicate_gpt_image,
    seedance_generate_with_fallback,
    SEEDANCE_FAST_MODEL,
)


def _load_env_fallback(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip().strip("\"'")


def _resolve_start_frame(
    repo_root: Path,
    out_dir: Path,
    source_mode: str,
    image_path_arg: str | None,
    image_url_arg: str | None,
    gpt_image_prompt: str | None,
    gpt_image_reference_arg: str | None,
) -> dict:
    mode = (source_mode or "auto").strip().lower()
    if mode == "auto":
        if image_path_arg:
            mode = "image"
        elif image_url_arg:
            mode = "image_url"
        else:
            mode = "seedream"

    if mode == "image":
        if not image_path_arg:
            raise ValueError("--source image requires --image")
        image_path = Path(image_path_arg).expanduser()
        if not image_path.is_absolute():
            image_path = (repo_root / image_path).resolve()
        if not image_path.exists():
            raise FileNotFoundError(f"Provided --image path does not exist: {image_path}")
        return {
            "mode": "user-provided",
            "local_path": image_path,
            "image_url": None,
            "seedream_prediction_id": None,
            "seedream_output_url": None,
            "gpt_image_prediction_id": None,
            "gpt_image_prompt": None,
        }

    if mode == "image_url":
        if not image_url_arg:
            raise ValueError("--source image_url requires --image-url")
        return {
            "mode": "user-url",
            "local_path": None,
            "image_url": image_url_arg.strip(),
            "seedream_prediction_id": None,
            "seedream_output_url": None,
            "gpt_image_prediction_id": None,
            "gpt_image_prompt": None,
        }

    if mode == "gpt-image-2":
        prompt = (gpt_image_prompt or "").strip()
        if not prompt:
            raise ValueError("--source gpt-image-2 requires --gpt-image-prompt")
        ref_path = None
        if gpt_image_reference_arg:
            ref_path = Path(gpt_image_reference_arg).expanduser()
            if not ref_path.is_absolute():
                ref_path = (repo_root / ref_path).resolve()
            if not ref_path.exists():
                raise FileNotFoundError(f"Provided --gpt-image-reference path does not exist: {ref_path}")
        start_frame_path = out_dir / "image_1_gpt_image_2.png"
        replicate_gpt_image(prompt, start_frame_path, reference_image=ref_path)
        return {
            "mode": "gpt-image-2",
            "local_path": start_frame_path,
            "image_url": None,
            "seedream_prediction_id": None,
            "seedream_output_url": None,
            "gpt_image_prediction_id": None,
            "gpt_image_prompt": prompt,
        }

    # No local @image_1 asset was provided; generate a Seedream frame.
    seedream_prompt = (
        "Photorealistic portrait frame of a young woman in a bright modern kitchen, low-angle iphone shot, "
        "soft brunette hair in a messy high bun with flyaways at the temples, gold hoop earrings, tiny gold chain necklace "
        "with a small charm, ribbed cream cropped tank, holding a yellow-green Coaqua can at chest level, natural window "
        "light from camera-left, realistic skin texture with pores, no smoothing, no filter, 9:16 vertical."
    )
    seedream_pred = _replicate_run_model(
        "bytedance/seedream-5-lite",
        {"prompt": seedream_prompt, "aspect_ratio": "9:16", "output_format": "png"},
        timeout_seconds=240,
    )
    seedream_output = seedream_pred.get("output")
    seedream_url = seedream_output[0] if isinstance(seedream_output, list) else seedream_output
    if not seedream_url:
        raise RuntimeError(f"Seedream returned no output: {seedream_pred}")

    start_frame_path = out_dir / "image_1_seedream.png"
    r = requests.get(seedream_url, timeout=180)
    r.raise_for_status()
    start_frame_path.write_bytes(r.content)
    return {
        "mode": "seedream-generated",
        "local_path": start_frame_path,
        "image_url": seedream_url,
        "seedream_prediction_id": seedream_pred.get("id"),
        "seedream_output_url": seedream_url,
        "gpt_image_prediction_id": None,
        "gpt_image_prompt": None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one Seedance 2.0 Fast generation test.")
    parser.add_argument(
        "--source",
        choices=["auto", "image", "image_url", "seedream", "gpt-image-2"],
        default="auto",
        help="Source for @image_1. 'gpt-image-2' runs GPT Image 2 then animates with Seedance.",
    )
    parser.add_argument(
        "--image",
        default="",
        help="Path to local image to use as @image_1.",
    )
    parser.add_argument(
        "--image-url",
        default="",
        help="Public image URL to use as @image_1 (used directly by Seedance).",
    )
    parser.add_argument(
        "--gpt-image-prompt",
        default="",
        help="Prompt used when --source gpt-image-2 is selected.",
    )
    parser.add_argument(
        "--gpt-image-reference",
        default="",
        help="Optional local image path to guide GPT Image 2 face consistency.",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent
    if load_dotenv is not None:
        load_dotenv(repo_root / ".env")
    _load_env_fallback(repo_root / ".env")

    token = os.environ.get("REPLICATE_API_TOKEN", "").strip()
    if not token:
        raise RuntimeError("REPLICATE_API_TOKEN not set")
    import pipeline as _pipeline
    _pipeline.REPLICATE_API_TOKEN = token
    _pipeline.POYO_API_KEY = os.environ.get("POYO_API_KEY", "").strip() or None

    out_dir = repo_root / "data" / "output" / "seedance_fast_single_test"
    out_dir.mkdir(parents=True, exist_ok=True)
    source = _resolve_start_frame(
        repo_root=repo_root,
        out_dir=out_dir,
        source_mode=args.source,
        image_path_arg=args.image.strip() or None,
        image_url_arg=args.image_url.strip() or None,
        gpt_image_prompt=args.gpt_image_prompt.strip() or None,
        gpt_image_reference_arg=args.gpt_image_reference.strip() or None,
    )
    start_frame_path = source.get("local_path")

    image_url = source.get("image_url")
    if not image_url and start_frame_path:
        image_url = _upload_to_replicate(start_frame_path)
    if not image_url:
        raise RuntimeError("Unable to resolve image URL for Seedance input")

    content_prompt = """Vertical 9:16 walking selfie video filmed on an iPhone, starting from a low-angle shot then rising up as she lifts the phone. The clip opens with @image_1 captured from a low angle in her bright modern kitchen — phone pointed up at her from waist level, catching her looking down into the lens with an exasperated half-smile, soft brunette hair in a messy high bun with flyaways at the temples, gold hoop earrings, tiny gold chain necklace with a small charm, ribbed cream cropped tank, holding a yellow-green Coaqua can in one hand at chest level. She lifts the phone up to a normal selfie angle as she starts walking slowly past the fridge toward the kitchen island. The camera follows her face as she moves, slight natural handheld bounce. She looks directly into the camera with bratty yapper energy and says, "Okay so — every drink I open lately is trying to be my whole personality." Quick eye roll, walks past the stove. "I just want hydration. Not a manifesto. Not twelve adaptogens I cannot pronounce." Small dismissive hand flick, keeps walking. "Like — just give me water that does its job. Is that crazy? Apparently." She smirks, leans slightly toward the lens. "Anyway. Found something." Voice direction: realistic human voice with no robotic AI tone, no flat synthesis, natural breath and micro-pauses between words. Think bratty chronically-online feminine voice — mid-pitched, slightly nasal, sassy with theatrical exaggeration. Pacing is rapid-fire and yappy. "Okay so" is delivered fast and exasperated. "Every drink I open lately is trying to be my whole personality" rolls off rapid-fire with a small bite on "whole personality." "I just want hydration" lands clipped. "Not a manifesto. Not twelve adaptogens I cannot pronounce" is staccato in two dismissive beats. "Like — just give me water that does its job" is delivered with a small sarcastic pause before "water." "Is that crazy? Apparently" is delivered as a rhetorical question with the "Apparently" landing flat and dry. "Anyway. Found something" is clipped and self-amused. No filler words, no "um," no awkward pauses. Lighting: natural window light only, single soft daylight source from a tall kitchen window camera-left, warm neutral color temperature around five thousand kelvin, gentle directional shadows on the right side of her face, no fill light, no ring light, no studio lighting, soft ambient bounce from white cabinets and gold hardware. Bright modern kitchen, white shaker cabinets with brushed gold hardware, marble countertops, stainless fridge, gas stove, a hanging pothos plant on the shelf above the cabinets, a small potted plant near the stove, a glass jar of pasta on the counter. Expression starts exasperated and amused, builds into bratty entitled frustration by the middle, ends with cool self-amused setup. Realism guardrails: realistic human voice with no robotic AI tone, realistic natural movement with weight and physics, realistic visuals — natural window light only, off-center slightly imperfect framing with her face not perfectly centered, subtle phone-camera grain, visible pores across forehead and nose, uneven skin texture with natural patchiness, facial asymmetry with one eye slightly different from the other, faint under-eye darkness, soft smile lines around the mouth, mild nose redness, a few controlled flyaways escaping her bun, no smoothing, no AI glow, no plastic skin. Preserve exact photorealistic features, lifelike human skin with zero stylization — must look indistinguishable from a real human. Raw authentic feel, slight natural handheld camera movement as she walks, no filter, no captions, no text overlays. 9:16 vertical."""

    result = seedance_generate_with_fallback(
        image_url=image_url,
        prompt=content_prompt,
        duration=10,
        aspect="9:16",
        source_image_path=start_frame_path,
        resolution="720p",
        generate_audio=True,
        timeout_seconds=900,
    )
    video_url = str(result.get("output_url") or "")
    if not video_url:
        raise RuntimeError(f"Video generation returned no output URL: {result}")

    video_path = out_dir / "seedance_20_fast_test.mp4"
    vr = requests.get(video_url, timeout=600, stream=True)
    vr.raise_for_status()
    with open(video_path, "wb") as f:
        for chunk in vr.iter_content(chunk_size=65536):
            f.write(chunk)

    summary = {
        "seedream_prediction_id": source.get("seedream_prediction_id"),
        "seedream_output_url": source.get("seedream_output_url"),
        "gpt_image_prediction_id": source.get("gpt_image_prediction_id"),
        "gpt_image_prompt": source.get("gpt_image_prompt"),
        "image_source": source.get("mode"),
        "image_1_local_path": str(start_frame_path) if start_frame_path else None,
        "image_1_upload_url": image_url,
        "seedance_model": SEEDANCE_FAST_MODEL,
        "generation_provider": result.get("provider"),
        "fallback_used": result.get("fallback_used"),
        "fallback_reason": result.get("fallback_reason"),
        "seedance_prediction_id": result.get("seedance_prediction_id"),
        "seedance_prediction_get_url": result.get("seedance_prediction_get_url"),
        "seedance_prediction_web_url": (
            f"https://replicate.com/p/{result.get('seedance_prediction_id')}"
            if result.get("seedance_prediction_id")
            else None
        ),
        "poyo_model": result.get("poyo_model"),
        "poyo_task_id": result.get("poyo_task_id"),
        "atlas_model": result.get("atlas_model"),
        "atlas_prediction_id": result.get("atlas_prediction_id"),
        "fallback_attempts": result.get("fallback_attempts"),
        "seedance_output_url": video_url,
        "seedance_output_local_path": str(video_path),
        "status": result.get("seedance_status"),
        "primary_error": result.get("primary_error"),
    }
    summary_path = out_dir / "run_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
