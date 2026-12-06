"""Operator-driven IG/TikTok photo slideshow generation (GPT Image 2 + text overlay)."""
from __future__ import annotations

import json
import re
import secrets
import shutil
import time
from pathlib import Path
from typing import Any

import database as db

SLIDESHOW_DEFAULT_COUNT = 5
GPT_IMAGE_MODEL = "gpt-image-2-edit"
POYO_SLIDESHOW_MODEL = "gpt-image-2-edit"
POYO_SLIDESHOW_ANCHOR_MODEL = "gpt-image-2"

# platform preset -> aspect sizes for GPT Image 2 providers + carousel export key
SLIDESHOW_PLATFORM_PRESETS: dict[str, dict[str, Any]] = {
    "ig_carousel": {
        "label": "Instagram carousel (4:5)",
        "poyo_size": "4:5",
        "gpt_size": "1024x1280",
        "export_platform": "ig_carousel",
        "width": 1080,
        "height": 1350,
    },
    "tiktok": {
        "label": "TikTok photo slideshow (9:16)",
        "poyo_size": "9:16",
        "gpt_size": "1024x1792",
        "export_platform": "tiktok",
        "width": 1080,
        "height": 1920,
    },
    "meta": {
        "label": "Instagram square (1:1)",
        "poyo_size": "1:1",
        "gpt_size": "1024x1024",
        "export_platform": "meta",
        "width": 1080,
        "height": 1080,
    },
}

SLIDE_PLAN_SCHEMA_KEYS = frozenset({
    "slides",
})

SLIDE_ITEM_KEYS = frozenset({
    "image_prompt",
    "on_image_text",
    "caption",
})

# Lifestyle / photo-dump concepts should not default to office or B2B desk scenes.
_CASUAL_SLIDESHOW_RE = re.compile(
    r"\b("
    r"photo\s*dump|monthly\s+photo|casual|lifestyle|day\s+in\s+(my\s+)?life|"
    r"outfit|ootd|weekend|travel\s+diary|coffee\s+run|friends?\s+hang|"
    r"beach|hike|brunch|self[- ]?care|grwm|get\s+ready"
    r")\b",
    re.I,
)
_OFFICE_SCENE_RE = re.compile(
    r"\b(office|desk|corporate|boardroom|b2b|saas|laptop\s+dashboard|"
    r"conference\s+room|coworking)\b",
    re.I,
)

PHOTOREAL_SLIDE_SUFFIX = (
    " iPhone 15 Pro rear camera aesthetic, natural skin texture with visible pores, "
    "subtle sensor grain, candid UGC framing, shallow depth of field, no text or logos "
    "on image, no AI gloss or plastic skin."
)


def _concept_wants_casual_scenes(concept: str) -> bool:
    text = (concept or "").strip()
    if not text:
        return False
    if _OFFICE_SCENE_RE.search(text) and not _CASUAL_SLIDESHOW_RE.search(text):
        return False
    return bool(_CASUAL_SLIDESHOW_RE.search(text))


def _slideshow_scene_diversity_block(concept: str) -> str:
    """Extra planner instructions from concept keywords."""
    if _concept_wants_casual_scenes(concept):
        return (
            "Scene diversity (required): rotate distinct casual lifestyle locations — "
            "home mirror selfie, sidewalk golden hour, cafe window seat, park bench, "
            "car passenger seat, grocery aisle, gym locker area, rooftop sunset. "
            "NO office desks, NO laptops with dashboards, NO coffee-shop-laptop cliché "
            "unless the concept explicitly asks for work. Wardrobe changes subtly per slide."
        )
    return (
        "Vary locations across slides (home, street, transit, store, outdoors) unless "
        "the concept locks one setting. Avoid repeating the same desk/office setup on "
        "every slide unless the brief is B2B/office-specific."
    )


def _enrich_slide_image_prompt(prompt: str, *, concept: str) -> str:
    p = (prompt or "").strip()
    if not p:
        return p
    if _concept_wants_casual_scenes(concept) and _OFFICE_SCENE_RE.search(p):
        p = _OFFICE_SCENE_RE.sub("outdoor lifestyle", p, count=1)
    lower = p.lower()
    if "iphone" not in lower and "ugc" not in lower:
        p = f"UGC photorealistic lifestyle photo. {p}"
    if "no text" not in lower:
        p += PHOTOREAL_SLIDE_SUFFIX
    return p.strip()


def _builtin_pinterest_style_ref() -> Path | None:
    """Optional Pinterest-curated builtin actor face for style consistency."""
    try:
        import random

        import builtin_actors as ba

        actors = ba.list_builtin_actors()
        if not actors:
            return None
        row = random.choice(actors[: min(48, len(actors))])
        filename = str(row.get("filename") or "").strip()
        if not filename:
            return None
        fp = ba._actor_filepath(filename)
        return fp if fp.is_file() else None
    except Exception:
        return None


def normalize_platform(platform: str | None) -> str:
    p = (platform or "ig_carousel").strip().lower().replace("-", "_")
    aliases = {
        "instagram": "ig_carousel",
        "instagram_carousel": "ig_carousel",
        "ig": "ig_carousel",
        "tt": "tiktok",
        "tiktok_slideshow": "tiktok",
    }
    p = aliases.get(p, p)
    if p not in SLIDESHOW_PLATFORM_PRESETS:
        return "ig_carousel"
    return p


def validate_slide_plan(data: Any) -> list[dict]:
    """Validate LLM slide plan JSON. Raises ValueError on invalid shape."""
    if isinstance(data, list):
        slides = data
    elif isinstance(data, dict):
        if "slides" not in data:
            raise ValueError("plan must include 'slides' array")
        slides = data["slides"]
    else:
        raise ValueError("plan must be a JSON object or array")

    if not isinstance(slides, list) or not slides:
        raise ValueError("slides must be a non-empty array")

    out: list[dict] = []
    for i, raw in enumerate(slides):
        if not isinstance(raw, dict):
            raise ValueError(f"slide {i} must be an object")
        missing = SLIDE_ITEM_KEYS - set(raw.keys())
        if missing:
            raise ValueError(f"slide {i} missing keys: {sorted(missing)}")
        image_prompt = str(raw.get("image_prompt") or "").strip()
        on_image_text = str(raw.get("on_image_text") or "").strip()
        caption = str(raw.get("caption") or "").strip()
        if not image_prompt:
            raise ValueError(f"slide {i} image_prompt is required")
        if not on_image_text:
            raise ValueError(f"slide {i} on_image_text is required")
        out.append({
            "image_prompt": image_prompt,
            "on_image_text": on_image_text,
            "caption": caption or on_image_text,
        })
    return out


def _parse_llm_json(raw: str) -> Any:
    text = (raw or "").strip()
    text = re.sub(r"^```\w*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text).strip()
    return json.loads(text)


def plan_slides(
    concept: str,
    *,
    slide_count: int = SLIDESHOW_DEFAULT_COUNT,
    platform: str = "ig_carousel",
    humanize: bool | None = None,
) -> list[dict]:
    """LLM plans carousel slides with image prompts and on-image copy."""
    from script_generator import _llm

    slide_count = max(2, min(int(slide_count or SLIDESHOW_DEFAULT_COUNT), 10))
    platform = normalize_platform(platform)
    preset = SLIDESHOW_PLATFORM_PRESETS[platform]

    diversity = _slideshow_scene_diversity_block(concept)
    system = (
        "You plan social carousel / photo slideshow ads for Infinite UGC. "
        "Output ONLY valid JSON: {\"slides\": [{\"image_prompt\": \"...\", "
        "\"on_image_text\": \"...\", \"caption\": \"...\"}]}. "
        "Each image_prompt: 40-90 words, photorealistic UGC/iPhone still, no text in the image. "
        "Include lighting, wardrobe, location, pose, and mood; avoid generic stock-photo language. "
        "on_image_text: short punchy headline (3-12 words) burned onto the slide later. "
        "caption: optional slide note for export manifest. "
        "Arc: hook slide 1, value/problem slides 2-4, CTA on final slide. "
        f"{diversity} "
        "No markdown."
    )
    user = (
        f"Concept: {concept.strip()}\n"
        f"Platform: {preset['label']} ({preset['width']}x{preset['height']})\n"
        f"Slide count: {slide_count}\n"
        f"Scene guidance: {diversity}\n"
        "Return exactly that many slides."
    )
    raw = _llm(user, system=system, temperature=0.75, max_tokens=2500)
    data = _parse_llm_json(raw)
    slides = validate_slide_plan(data)
    if len(slides) > slide_count:
        slides = slides[:slide_count]
    while len(slides) < slide_count:
        slides.append({
            "image_prompt": _enrich_slide_image_prompt(
                f"UGC lifestyle photo supporting: {concept[:120]}. "
                "Natural light, candid framing.",
                concept=concept,
            ),
            "on_image_text": "Swipe →",
            "caption": "",
        })
    try:
        from script_humanizer import humanize_enabled, humanize_slideshow_slides

        if humanize_enabled(humanize):
            slides = humanize_slideshow_slides(slides)
    except Exception:
        pass
    for s in slides:
        s["image_prompt"] = _enrich_slide_image_prompt(
            s.get("image_prompt") or "", concept=concept,
        )
    return slides


def apply_text_overlay(
    image_path: Path,
    text: str,
    *,
    width: int | None = None,
    height: int | None = None,
) -> Path:
    """Burn headline onto slide — white bold text, dark outline, bottom-safe zone."""
    from PIL import Image, ImageDraw, ImageFont

    text = " ".join((text or "").split())
    if not text:
        return image_path

    img = Image.open(image_path).convert("RGBA")
    if width and height:
        img = _resize_cover_rgba(img, width, height)

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = img.size
    margin = max(32, int(w * 0.06))
    max_text_w = w - 2 * margin
    font_size = max(28, int(w * 0.055))

    def _load_font(size: int):
        for name in ("arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        return ImageFont.load_default()

    font = _load_font(font_size)
    lines = _wrap_text(draw, text.upper(), font, max_text_w)
    line_h = int(font_size * 1.15)
    block_h = line_h * len(lines)
    y_start = h - margin - block_h

    for i, line in enumerate(lines):
        y = y_start + i * line_h
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, 2)):
            draw.text((margin + dx, y + dy), line, font=font, fill=(0, 0, 0, 220))
        draw.text((margin, y), line, font=font, fill=(255, 255, 255, 255))

    composed = Image.alpha_composite(img, overlay).convert("RGB")
    composed.save(image_path, format="PNG", quality=95)
    return image_path


def _wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        trial = " ".join(current + [word])
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current.append(word)
        else:
            if current:
                lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines or [text]


def _resize_cover_rgba(img, target_w: int, target_h: int):
    from PIL import Image

    src_w, src_h = img.size
    scale = max(target_w / src_w, target_h / src_h)
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)
    img = img.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    return img.crop((left, top, left + target_w, top + target_h))


def _resolve_reference_path(reference: str | None, upload_dir: Path) -> Path | None:
    """Download HTTP reference or resolve local path for GPT Image 2 edit mode."""
    ref = (reference or "").strip()
    if not ref:
        return None
    if ref.startswith(("http://", "https://")):
        import requests

        dest = upload_dir / "tmp" / f"slideshow_ref_{secrets.token_hex(4)}.png"
        dest.parent.mkdir(parents=True, exist_ok=True)
        resp = requests.get(ref, timeout=120)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        return dest
    path = Path(ref)
    if path.exists():
        return path
    raise ValueError(f"reference image not found: {ref}")


def _require_image_provider_for_slideshow() -> None:
    """At least one GPT Image 2 route must be configured (PoYo, Atlas, Replicate, or OpenAI)."""
    import os

    from pipeline import ATLASCLOUD_API_KEY, OPENAI_API_KEY, POYO_API_KEY, REPLICATE_API_TOKEN

    if (
        os.environ.get("POYO_API_KEY")
        or POYO_API_KEY
        or ATLASCLOUD_API_KEY
        or REPLICATE_API_TOKEN
        or OPENAI_API_KEY
    ):
        return
    raise RuntimeError(
        "Slideshow generation requires an image provider: POYO_API_KEY, ATLASCLOUD_API_KEY, "
        "REPLICATE_API_TOKEN, or OPENAI_API_KEY."
    )


def _ensure_slideshow_style_anchor(
    style_ref: Path | None,
    *,
    concept: str,
    tmp_dir: Path,
    preset: dict,
) -> Path:
    """Ensure a reference exists so every slide uses PoYo gpt-image-2-edit."""
    if style_ref and Path(style_ref).exists():
        return Path(style_ref)

    anchor_path = tmp_dir / "style_anchor.png"
    anchor_prompt = _enrich_slide_image_prompt(
        (
            "Photorealistic UGC creator portrait, natural window light, candid expression, "
            "shoulders-up framing, same person for carousel identity anchor. "
            f"Context: {concept[:220]}"
        ),
        concept=concept,
    )
    _slideshow_gpt_image(
        anchor_prompt,
        anchor_path,
        reference_image=None,
        size=preset["gpt_size"],
        poyo_size=preset["poyo_size"],
    )
    return anchor_path


def _slideshow_gpt_image(
    prompt: str,
    out_path: Path,
    *,
    reference_image: Path | None = None,
    size: str,
    poyo_size: str,
) -> tuple[Path, str]:
    """Slideshow slides: Atlas Cloud GPT Image 2 first, then PoYo / Replicate / OpenAI."""
    from pipeline import ATLASCLOUD_API_KEY, atlas_gpt_image, gpt_image_2_with_fallback

    if ATLASCLOUD_API_KEY:
        try:
            atlas_gpt_image(
                prompt,
                out_path,
                reference_image=reference_image,
                size=size,
            )
            return out_path, "atlas"
        except Exception as exc:
            path, provider = gpt_image_2_with_fallback(
                prompt,
                out_path,
                reference_image=reference_image,
                size=size,
                poyo_size=poyo_size,
            )
            return path, provider
    path, provider = gpt_image_2_with_fallback(
        prompt,
        out_path,
        reference_image=reference_image,
        size=size,
        poyo_size=poyo_size,
    )
    return path, provider


def _generate_slide_image(
    prompt: str,
    out_path: Path,
    *,
    preset: dict,
    reference_image: Path | None = None,
    concept: str = "",
) -> tuple[Path, str]:
    """Generate one slide via GPT Image 2 edit (Atlas → PoYo → Replicate/OpenAI)."""
    ref = reference_image if reference_image and Path(reference_image).exists() else None
    if not ref:
        raise RuntimeError("slideshow slide requires a style reference for gpt-image-2-edit")
    enriched = _enrich_slide_image_prompt(prompt, concept=concept or prompt)
    return _slideshow_gpt_image(
        enriched,
        out_path,
        reference_image=ref,
        size=preset["gpt_size"],
        poyo_size=preset["poyo_size"],
    )


def _save_slide_image(
    source_path: Path,
    prompt: str,
    overlay_text: str,
    *,
    upload_dir: Path,
    repo_root: Path,
    preset: dict,
    folder_id: int | None,
) -> int:
    fname = f"slideshow_{int(time.time())}_{secrets.token_hex(4)}.png"
    target = upload_dir / "library" / fname
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_path, target)
    apply_text_overlay(
        target,
        overlay_text,
        width=preset.get("width"),
        height=preset.get("height"),
    )
    from PIL import Image

    with Image.open(target) as im:
        w, h = im.size
    try:
        import storage as media_storage

        if media_storage.use_supabase():
            media_storage.persist_local_file(
                media_storage.BUCKET_UPLOADS,
                target,
                f"library/{fname}",
            )
    except Exception:
        pass
    return db.add_library_image(
        file_path=str(target.relative_to(repo_root)),
        filename=fname,
        prompt=prompt.strip(),
        width=w,
        height=h,
        folder_id=folder_id,
        source="gpt_image_2_slideshow",
    )


def generate_slideshow(
    concept: str,
    *,
    slide_count: int = SLIDESHOW_DEFAULT_COUNT,
    platform: str = "ig_carousel",
    name: str | None = None,
    folder_id: int | None = None,
    reference_image_url: str | None = None,
    reference_image_path: Path | None = None,
    upload_dir: Path | None = None,
    repo_root: Path | None = None,
    humanize: bool | None = None,
) -> dict:
    """
    Plan slides, generate via GPT Image 2, overlay text, create story sequence.

    Actor/avatar identity: pass ``reference_image_path`` (resolved locally) or
    ``reference_image_url`` (HTTP/local path). Callers should resolve studio
    context (avatar_id, actor_id, face_reference_media, reference_avatars) via
    ``server._ugc_studio_resolve_slideshow_reference_path`` before calling.

    Returns dict with sequence_id, export_path, slides, model used.
    """
    from pipeline import ATLASCLOUD_API_KEY, PRICE_GPT_IMAGE

    concept = (concept or "").strip()
    if not concept:
        raise ValueError("concept required")

    _require_image_provider_for_slideshow()

    platform = normalize_platform(platform)
    preset = SLIDESHOW_PLATFORM_PRESETS[platform]
    slide_count = max(2, min(int(slide_count or SLIDESHOW_DEFAULT_COUNT), 10))
    repo_root = repo_root or Path(__file__).parent
    upload_dir = upload_dir or (repo_root / "uploads")
    tmp_dir = upload_dir / "tmp" / f"slideshow_{secrets.token_hex(4)}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    slides_plan = plan_slides(
        concept,
        slide_count=slide_count,
        platform=platform,
        humanize=humanize,
    )
    model_used = GPT_IMAGE_MODEL
    provider_used = "atlas" if ATLASCLOUD_API_KEY else "poyo"

    beats: list[dict] = []
    generated = 0
    style_ref: Path | None = None
    if reference_image_path and Path(reference_image_path).exists():
        style_ref = Path(reference_image_path)
    elif (reference_image_url or "").strip():
        style_ref = _resolve_reference_path(reference_image_url, upload_dir)
    if not style_ref:
        style_ref = _builtin_pinterest_style_ref()

    try:
        style_ref = _ensure_slideshow_style_anchor(
            style_ref,
            concept=concept,
            tmp_dir=tmp_dir,
            preset=preset,
        )
        for i, slide in enumerate(slides_plan):
            raw_path = tmp_dir / f"slide_{i + 1}_raw.png"
            try:
                _, slide_provider = _generate_slide_image(
                    slide["image_prompt"],
                    raw_path,
                    preset=preset,
                    reference_image=style_ref,
                    concept=concept,
                )
                provider_used = slide_provider
                img_id = _save_slide_image(
                    raw_path,
                    slide["image_prompt"],
                    slide["on_image_text"],
                    upload_dir=upload_dir,
                    repo_root=repo_root,
                    preset=preset,
                    folder_id=folder_id,
                )
                beats.append({
                    "image_id": img_id,
                    "prompt": slide["image_prompt"],
                    "caption": slide["on_image_text"],
                    "notes": slide.get("caption") or "",
                })
                generated += 1
                try:
                    db.log_cost(0, "poyo", POYO_SLIDESHOW_MODEL, 1, "image", PRICE_GPT_IMAGE)
                except Exception:
                    pass
            except Exception as exc:
                beats.append({
                    "image_id": None,
                    "prompt": slide["image_prompt"],
                    "caption": slide["on_image_text"],
                    "notes": f"error: {exc}",
                })
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    seq_name = (name or f"Slideshow: {concept[:48]}").strip() or "Slideshow"
    sid = db.create_sequence(seq_name, concept[:500], folder_id)
    db.update_sequence_beats(sid, beats)

    export_platform = preset["export_platform"]
    return {
        "sequence_id": sid,
        "name": seq_name,
        "platform": platform,
        "export_platform": export_platform,
        "slide_count": slide_count,
        "generated": generated,
        "model": f"{model_used} ({provider_used})",
        "slides": slides_plan,
        "beats": beats,
        "export_path": f"/api/sequences/{sid}/export",
        "export_hint": {
            "method": "POST",
            "body": {"platform": export_platform},
        },
    }
