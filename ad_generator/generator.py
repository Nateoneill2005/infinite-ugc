"""Main AdGenerator class.

Orchestrates prompt generation, model submission, and assembly
for Facebook/Meta ad creatives.
"""

import os
import random
import time
from dataclasses import dataclass, field
from pathlib import Path

import replicate
from dotenv import load_dotenv

from .assembly import AssemblyConfig, ClipSegment, TextOverlay, assemble_ad
from .prompts import (
    HOOK_TEMPLATES,
    STYLE_TEMPLATES,
    VERTICAL_TEMPLATES,
    AdStyle,
    HookType,
    Vertical,
)
from .scripts import (
    BODY_TEMPLATES,
    CTA_TEMPLATES,
    DOCTOR_DESCRIPTIONS,
    DOCTOR_FULL_SCRIPTS,
    UGC_PERSON_DESCRIPTIONS,
    UGC_SETTINGS,
    AdScript,
)

load_dotenv()

SEEDANCE_MODEL = "seedance-ai/seedance-2-lite"
KLING_MODEL = "kwaivgi/kling-v3-video"
FLUX_MODEL = "black-forest-labs/flux-kontext-max"


@dataclass
class GeneratedPrompt:
    """A generated prompt ready for submission to a model."""

    prompt_text: str
    model: str  # "seedance" or "kling"
    style: str
    hook_type: str
    vertical: str
    duration: int
    aspect_ratio: str
    slots: dict = field(default_factory=dict)
    doctor_description: str | None = None
    ugc_person: str | None = None
    ugc_setting: str | None = None


@dataclass
class ProductBrief:
    """Input brief for ad generation."""

    product_name: str
    niche: str  # maps to Vertical
    product_form: str = "bottle"
    key_ingredient: str = ""
    mechanism: str = ""
    benefit: str = ""
    target_audience: str = ""
    price_point: str = ""
    competitor: str = ""
    claim: str = ""  # "Lost 20lbs in 30 days"
    # Visual slots
    ingredient_color: str = "glowing golden"
    ingredient_visual: str = "particles"
    background_color: str = "dark navy"


class AdGenerator:
    """Generate AI ad video prompts and manage batch submissions.

    Usage:
        gen = AdGenerator()
        prompts = gen.generate_prompts(brief, styles, hooks, count=10)
        # prompts are ready for submission to Replicate
        results = gen.submit_batch(prompts)  # actually generates videos
    """

    def __init__(self, output_dir: str | None = None):
        self.output_dir = Path(
            output_dir or os.path.expanduser("~/Downloads/ad_generator")
        )
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_prompts(
        self,
        brief: ProductBrief,
        styles: list[str] | None = None,
        hook_types: list[str] | None = None,
        count: int = 10,
    ) -> list[GeneratedPrompt]:
        """Generate prompt variations for a product.

        Args:
            brief: Product information
            styles: Ad styles to use (defaults to vertical's best)
            hook_types: Hook types to use (defaults to vertical's best)
            count: Number of prompts to generate

        Returns:
            List of GeneratedPrompt objects ready for submission
        """
        vertical = Vertical(brief.niche)
        vertical_config = VERTICAL_TEMPLATES[vertical]

        # Use vertical defaults if not specified
        if styles is None:
            styles = vertical_config["best_styles"]
        if hook_types is None:
            hook_types = vertical_config["best_hooks"]

        # Build slot values from brief + vertical defaults
        slots = {
            **vertical_config.get("default_slots", {}),
            "product_name": brief.product_name,
            "product_form": brief.product_form,
            "ingredient": brief.key_ingredient,
            "mechanism": brief.mechanism,
            "benefit": brief.benefit,
            "ingredient_color": brief.ingredient_color,
            "ingredient_visual": brief.ingredient_visual,
            "background_color": brief.background_color,
        }

        prompts: list[GeneratedPrompt] = []

        for _ in range(count):
            style_key = random.choice(styles)
            hook_key = random.choice(hook_types)

            style = AdStyle(style_key)
            hook = HookType(hook_key)

            style_config = STYLE_TEMPLATES[style]
            template = random.choice(style_config["templates"])

            # Fill slots (skip missing ones gracefully)
            try:
                prompt_text = template.format_map(_SafeDict(slots))
            except (KeyError, IndexError):
                prompt_text = template  # use raw if slots fail

            # For doctor avatars, add script + description
            doctor_desc = None
            if style == AdStyle.DOCTOR_AVATAR:
                doctor_desc = random.choice(DOCTOR_DESCRIPTIONS)
                doctor_scripts = vertical_config.get("doctor_scripts", [])
                if doctor_scripts:
                    script = random.choice(doctor_scripts)
                    try:
                        script = script.format_map(_SafeDict(slots))
                    except (KeyError, IndexError):
                        pass
                    slots["doctor_script"] = script
                    slots["doctor_description"] = doctor_desc
                    prompt_text = template.format_map(_SafeDict(slots))

            # For UGC, add person + setting
            ugc_person = None
            ugc_setting = None
            if style == AdStyle.UGC_TESTIMONIAL:
                ugc_person = random.choice(UGC_PERSON_DESCRIPTIONS)
                ugc_setting = random.choice(UGC_SETTINGS)
                ugc_scripts = vertical_config.get("ugc_scripts", [])
                if ugc_scripts:
                    script = random.choice(ugc_scripts)
                    try:
                        script = script.format_map(_SafeDict(slots))
                    except (KeyError, IndexError):
                        pass
                    slots["ugc_script"] = script
                    slots["ugc_person_description"] = ugc_person
                    slots["ugc_setting"] = ugc_setting
                    prompt_text = template.format_map(_SafeDict(slots))

            prompts.append(
                GeneratedPrompt(
                    prompt_text=prompt_text,
                    model=style_config["model"],
                    style=style_key,
                    hook_type=hook_key,
                    vertical=brief.niche,
                    duration=style_config["duration"],
                    aspect_ratio=style_config["aspect_ratio"],
                    slots=slots.copy(),
                    doctor_description=doctor_desc,
                    ugc_person=ugc_person,
                    ugc_setting=ugc_setting,
                )
            )

        return prompts

    def generate_hook_prompts(
        self,
        brief: ProductBrief,
        hook_types: list[str] | None = None,
        count: int = 5,
        visual_only: bool = True,
    ) -> list[GeneratedPrompt]:
        """Generate hook-specific prompts (first 3 seconds of ad).

        Useful for testing multiple hooks against the same body.
        """
        if hook_types is None:
            vertical = Vertical(brief.niche)
            hook_types = VERTICAL_TEMPLATES[vertical]["best_hooks"]

        slots = {
            "product_name": brief.product_name,
            "product_form": brief.product_form,
            "ingredient_color": brief.ingredient_color,
            "ingredient_visual": brief.ingredient_visual,
        }

        prompts: list[GeneratedPrompt] = []

        for _ in range(count):
            hook_key = random.choice(hook_types)
            hook = HookType(hook_key)
            hook_config = HOOK_TEMPLATES[hook]

            if visual_only:
                template = random.choice(hook_config["visual_templates"])
            else:
                template = random.choice(hook_config["script_templates"])

            try:
                prompt_text = template.format_map(_SafeDict(slots))
            except (KeyError, IndexError):
                prompt_text = template

            prompts.append(
                GeneratedPrompt(
                    prompt_text=prompt_text,
                    model="seedance",
                    style="hook_only",
                    hook_type=hook_key,
                    vertical=brief.niche,
                    duration=3,
                    aspect_ratio="9:16",
                    slots=slots.copy(),
                )
            )

        return prompts

    def submit_batch(
        self,
        prompts: list[GeneratedPrompt],
        poll: bool = True,
        poll_interval: int = 15,
    ) -> list[dict]:
        """Submit prompts to Replicate for video generation.

        Args:
            prompts: Generated prompts to submit
            poll: Whether to poll until complete
            poll_interval: Seconds between status checks

        Returns:
            List of result dicts with prediction info and output URLs
        """
        predictions = []

        for i, prompt in enumerate(prompts):
            model_id = (
                SEEDANCE_MODEL if prompt.model == "seedance" else KLING_MODEL
            )

            input_params = {
                "prompt": prompt.prompt_text,
                "duration": prompt.duration,
                "aspect_ratio": prompt.aspect_ratio,
            }

            # Kling-specific params
            if prompt.model == "kling":
                input_params["generate_audio"] = True

            prediction = replicate.predictions.create(
                model=model_id,
                input=input_params,
            )

            predictions.append({
                "id": prediction.id,
                "prompt_index": i,
                "style": prompt.style,
                "hook_type": prompt.hook_type,
                "model": prompt.model,
                "status": "starting",
                "output": None,
            })

            print(f"[{i+1}/{len(prompts)}] Submitted: {prompt.style} / {prompt.hook_type}")
            time.sleep(1)  # rate limit courtesy

        if not poll:
            return predictions

        # Poll until all complete
        print(f"\nPolling {len(predictions)} predictions...")
        while any(p["status"] not in ("succeeded", "failed") for p in predictions):
            time.sleep(poll_interval)
            for pred in predictions:
                if pred["status"] in ("succeeded", "failed"):
                    continue
                status = replicate.predictions.get(pred["id"])
                pred["status"] = status.status
                if status.status == "succeeded":
                    pred["output"] = status.output
                    print(f"  ✓ [{pred['prompt_index']+1}] {pred['style']} done")
                elif status.status == "failed":
                    pred["error"] = getattr(status, "error", "unknown")
                    print(f"  ✗ [{pred['prompt_index']+1}] {pred['style']} FAILED")

        return predictions

    def download_results(
        self,
        results: list[dict],
        prefix: str = "ad",
    ) -> list[Path]:
        """Download completed video results to output directory."""
        import httpx

        paths = []
        for res in results:
            if res["status"] != "succeeded" or not res["output"]:
                continue

            url = res["output"] if isinstance(res["output"], str) else res["output"][0]
            filename = f"{prefix}_{res['style']}_{res['hook_type']}_{res['prompt_index']:03d}.mp4"
            out_path = self.output_dir / filename

            response = httpx.get(url, follow_redirects=True, timeout=60)
            out_path.write_bytes(response.content)
            paths.append(out_path)
            print(f"  ↓ {filename} ({len(response.content) / 1024 / 1024:.1f}MB)")

        return paths

    def assemble_multi_clip_ad(
        self,
        hook_path: str,
        body_path: str,
        cta_path: str,
        output_name: str = "final_ad.mp4",
        music_path: str | None = None,
        cta_text: str | None = None,
    ) -> str:
        """Assemble hook + body + CTA clips into a final ad."""
        clips = [
            ClipSegment(path=hook_path, label="hook"),
            ClipSegment(path=body_path, label="body"),
            ClipSegment(path=cta_path, label="cta"),
        ]

        config = AssemblyConfig(
            output_path=str(self.output_dir / output_name),
            music_path=music_path,
        )

        overlays = None
        if cta_text:
            overlays = [
                TextOverlay(
                    text=cta_text,
                    start_time=0,
                    end_time=999,  # full duration of CTA clip
                    position="bottom",
                    font_size=56,
                )
            ]

        return assemble_ad(clips, config, overlays)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


class _SafeDict(dict):
    """Dict that returns {key} for missing keys instead of raising KeyError."""

    def __missing__(self, key: str) -> str:
        return f"{{{key}}}"
