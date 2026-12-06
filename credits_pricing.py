"""Central COGS constants and credit pricing for Infinite UGC / Drama Studio.

UGC video is billed **per second** at RETAIL_SEEDANCE_USD_PER_SEC (default $0.35/s).
Provider COGS tracked separately for admin margin analytics.
Credits = ceil(retail_usd / CREDIT_USD), minimum 1.
"""
from __future__ import annotations

import keys as _byok

import math
import os
from typing import Any

MARKUP = float(os.environ.get("CREDIT_MARKUP", "2.0"))
CREDIT_USD = float(os.environ.get("CREDIT_USD_VALUE", "0.02"))

# ── Retail video (what we charge users) ──────────────────────────────────────
RETAIL_SEEDANCE_USD_PER_SEC = float(os.environ.get("UGC_VIDEO_USD_PER_SEC", "0.35"))

# ── PoYo GPT Image 2 COGS (per generation) ───────────────────────────────────
POYO_GPT_IMAGE_2_USD: dict[tuple[str, str], float] = {
    ("low", "1k"): 0.010,
    ("low", "2k"): 0.020,
    ("low", "4k"): 0.040,
    ("medium", "1k"): 0.030,
    ("medium", "2k"): 0.040,
    ("medium", "4k"): 0.060,
    ("high", "1k"): 0.090,
    ("high", "2k"): 0.120,
    ("high", "4k"): 0.240,
}
DEFAULT_GPT_IMAGE_QUALITY = os.environ.get("UGC_GPT_IMAGE_QUALITY", "high").strip().lower() or "high"
DEFAULT_GPT_IMAGE_RESOLUTION = os.environ.get("UGC_GPT_IMAGE_RESOLUTION", "1k").strip().lower() or "1k"

# ── Image generation COGS fallbacks ──────────────────────────────────────────
PRICE_GPT_IMAGE = 0.042  # Replicate / Atlas GPT Image 2
PRICE_FLUX_KONTEXT = 0.040
PRICE_SEEDREAM_LITE = 0.01

# ── Video generation COGS (per second) ───────────────────────────────────────
PRICE_SEEDANCE_FAST_PER_SEC = 0.032  # Replicate bytedance/seedance-2.0-fast
COGS_ATLAS_SEEDANCE_FAST_PER_SEC = 0.168  # Atlas Seedance 2.0 Fast ref2v
PRICE_ATLAS_SEEDANCE_FAST_PER_SEC = COGS_ATLAS_SEEDANCE_FAST_PER_SEC
PRICE_POYO_SEEDANCE_FAST_720_REF_PER_SEC = 0.08
PRICE_KLING_PER_SEC = 0.07
PRICE_KLING_V3_PER_SEC = 0.10
PRICE_KLING_LIP_SYNC = 0.10
PRICE_ATLAS_WAN_TURBO_PER_SEC = 0.02
PRICE_ATLAS_WAN_SPICY_PER_SEC = 0.03
PRICE_ATLAS_WAN_27_PER_SEC = 0.10

# ── Voice / TTS ──────────────────────────────────────────────────────────────
PRICE_ELEVENLABS_PER_CHAR = 0.00015
PRICE_FISH_AUDIO_PER_CHAR = 0.000015

# ── LLM / analysis (per call, approximate) ───────────────────────────────────
PRICE_LLM_SCRIPT = 0.04
PRICE_LLM_PLAN = 0.03
PRICE_LLM_OPERATOR_TURN = 0.02
PRICE_GEMINI_VIDEO_ANALYSIS = 0.05
PRICE_ANGLES_ANALYSIS = 0.05

# ── Plan included credits (monthly grant on subscribe / renewal) ─────────────
PLAN_INCLUDED_CREDITS: dict[str, int] = {
    "starter": 200,
    "growth": 750,
    "scale": 3000,
}


def get_markup() -> float:
    """Runtime markup: admin settings table, then CREDIT_MARKUP env, then default."""
    try:
        import admin_control as ac
        return ac.get_credit_markup()
    except Exception:
        return MARKUP


def usd_to_credits(usd: float) -> int:
    """Convert retail USD to credits."""
    if usd <= 0:
        return 1
    return max(1, math.ceil(usd / CREDIT_USD))


def cogs_to_credits(cogs_usd: float, *, markup: float | None = None) -> int:
    """Convert provider COGS to retail credits at configured markup."""
    if cogs_usd <= 0:
        return 1
    m = get_markup() if markup is None else markup
    return usd_to_credits(cogs_usd * m)


def credits_per_video_second(video_model: str = "seedance_2.0_fast") -> int:
    """Credits charged per second of generated video."""
    return usd_to_credits(retail_video_usd_per_sec(video_model))


def _norm_quality(q: str) -> str:
    q = (q or "high").strip().lower()
    return q if q in ("low", "medium", "high") else "high"


def _norm_resolution(r: str) -> str:
    r = (r or "1k").strip().lower()
    return r if r in ("1k", "2k", "4k") else "1k"


def poyo_gpt_image_cogs(*, quality: str = "", resolution: str = "") -> float:
    q = _norm_quality(quality or DEFAULT_GPT_IMAGE_QUALITY)
    res = _norm_resolution(resolution or DEFAULT_GPT_IMAGE_RESOLUTION)
    return POYO_GPT_IMAGE_2_USD.get((q, res), POYO_GPT_IMAGE_2_USD[("high", "1k")])


def retail_image_usd(
    *,
    image_model: str = "gpt_image_2",
    quality: str = "",
    resolution: str = "",
    provider_hint: str = "",
) -> float:
    """Retail USD for one still image (PoYo COGS × markup by default)."""
    hint = (provider_hint or "").lower()
    im = (image_model or "").lower()
    if hint == "poyo" or im in ("gpt_image_2", "gpt_image", "replicate_gpt_image") or _byok.get("POYO_API_KEY"):
        return poyo_gpt_image_cogs(quality=quality, resolution=resolution) * get_markup()
    if "flux" in im:
        return PRICE_FLUX_KONTEXT * get_markup()
    if "seedream" in im:
        return PRICE_SEEDREAM_LITE * get_markup()
    return PRICE_GPT_IMAGE * get_markup()


def credits_per_image(**kwargs: Any) -> int:
    return usd_to_credits(retail_image_usd(**kwargs))


def _is_seedance_model(video_model: str) -> bool:
    vm = (video_model or "").strip().lower().replace("-", "_").replace(".", "_")
    return "seedance" in vm or vm in ("seedance_2_0", "seedance_2_0_fast", "bytedance_seedance")


def video_cogs_per_sec(video_model: str) -> float:
    """Provider COGS $/sec for the active video backend."""
    vm = (video_model or "").strip().lower().replace("-", "_").replace(".", "_")
    if vm.startswith("kling") and ("v3" in vm or "3" in vm):
        return PRICE_KLING_V3_PER_SEC
    if vm.startswith("kling"):
        return PRICE_KLING_PER_SEC
    if "wan" in vm and "turbo" in vm:
        return PRICE_ATLAS_WAN_TURBO_PER_SEC
    if "wan" in vm:
        return PRICE_ATLAS_WAN_27_PER_SEC
    if ATLASCLOUD_PRIMARY() or _is_seedance_model(video_model):
        return COGS_ATLAS_SEEDANCE_FAST_PER_SEC
    if _byok.get("POYO_API_KEY"):
        return PRICE_POYO_SEEDANCE_FAST_720_REF_PER_SEC
    return PRICE_SEEDANCE_FAST_PER_SEC


def retail_video_usd_per_sec(video_model: str) -> float:
    """Retail $/sec charged to the user."""
    if ATLASCLOUD_PRIMARY() or _is_seedance_model(video_model):
        return RETAIL_SEEDANCE_USD_PER_SEC
    return video_cogs_per_sec(video_model) * get_markup()


def ATLASCLOUD_PRIMARY() -> bool:
    return bool(_byok.get("ATLASCLOUD_API_KEY"))


def image_cogs_per_unit(
    *,
    image_model: str = "gpt_image_2",
    quality: str = "",
    resolution: str = "",
    provider_hint: str = "",
) -> float:
    hint = (provider_hint or "").lower()
    im = (image_model or "").lower()
    if hint == "poyo" or (not hint and _byok.get("POYO_API_KEY")):
        return poyo_gpt_image_cogs(quality=quality, resolution=resolution)
    if "flux" in im:
        return PRICE_FLUX_KONTEXT
    if "seedream" in im:
        return PRICE_SEEDREAM_LITE
    return PRICE_GPT_IMAGE


# Back-compat aliases
def video_price_per_sec(video_model: str) -> float:
    return video_cogs_per_sec(video_model)


def image_price_per_unit(*, image_model: str = "gpt_image_2", provider_hint: str = "") -> float:
    return image_cogs_per_unit(image_model=image_model, provider_hint=provider_hint)


def estimate_ugc_build_cogs(
    *,
    num_sections: int = 1,
    section_duration_s: float = 8.0,
    video_model: str = "seedance_2.0_fast",
    image_model: str = "gpt_image_2",
    image_quality: str = "",
    image_resolution: str = "",
    skip_image_gen: bool = False,
    use_native_audio: bool = True,
    voice_model: str = "native",
    include_plan_llm: bool = False,
    tts_chars: int = 0,
) -> dict[str, Any]:
    """Estimate provider COGS for one UGC Studio build."""
    sections = max(1, int(num_sections))
    dur = max(1.0, float(section_duration_s))
    vps = video_cogs_per_sec(video_model)
    total_sec = sections * dur

    video_cogs = total_sec * vps
    image_cogs = 0.0
    if not skip_image_gen:
        image_cogs = sections * image_cogs_per_unit(
            image_model=image_model,
            quality=image_quality,
            resolution=image_resolution,
        )

    llm_cogs = PRICE_LLM_PLAN if include_plan_llm else 0.0
    llm_cogs += PRICE_LLM_SCRIPT * 0.25

    tts_cogs = 0.0
    vm = (voice_model or "native").lower()
    if not use_native_audio and vm not in ("native", "none", ""):
        chars = tts_chars if tts_chars > 0 else int(total_sec * 12)
        rate = PRICE_FISH_AUDIO_PER_CHAR if "fish" in vm else PRICE_ELEVENLABS_PER_CHAR
        tts_cogs = chars * rate

    total = round(video_cogs + image_cogs + llm_cogs + tts_cogs, 4)
    return {
        "cogs_usd": total,
        "breakdown": {
            "video_usd": round(video_cogs, 4),
            "image_usd": round(image_cogs, 4),
            "llm_usd": round(llm_cogs, 4),
            "tts_usd": round(tts_cogs, 4),
        },
        "num_sections": sections,
        "section_duration_s": dur,
        "total_video_seconds": total_sec,
        "video_model": video_model,
        "video_cogs_usd_per_sec": vps,
        "video_retail_usd_per_sec": retail_video_usd_per_sec(video_model),
    }


def estimate_ugc_build_credits(**kwargs: Any) -> tuple[int, dict[str, Any]]:
    """Return (credits, estimate dict) — billed per video second + per image."""
    est = estimate_ugc_build_cogs(**kwargs)
    total_sec = float(est.get("total_video_seconds") or 0)
    sections = max(1, int(est.get("num_sections") or 1))
    video_model = kwargs.get("video_model") or "seedance_2.0_fast"

    video_usd = total_sec * retail_video_usd_per_sec(video_model)
    image_usd = 0.0
    if not kwargs.get("skip_image_gen"):
        image_usd = sections * retail_image_usd(
            image_model=kwargs.get("image_model") or "gpt_image_2",
            quality=kwargs.get("image_quality") or "",
            resolution=kwargs.get("image_resolution") or "",
        )

    retail_total = round(video_usd + image_usd, 4)
    credits = usd_to_credits(retail_total)
    est["credits"] = credits
    est["retail_usd"] = retail_total
    est["retail_video_usd"] = round(video_usd, 4)
    est["retail_image_usd"] = round(image_usd, 4)
    est["markup"] = get_markup()
    est["pricing_mode"] = "per_second"
    return credits, est


def estimate_slideshow_credits(slide_count: int) -> tuple[int, float]:
    """Carousel / slideshow: one GPT Image 2 edit per slide."""
    cogs = max(1, slide_count) * poyo_gpt_image_cogs()
    return cogs_to_credits(cogs), cogs


def estimate_episode_pipeline_credits(
    *,
    scenes: int = 4,
    scene_duration_s: float = 5.0,
    video_model: str = "kling-v3",
    images_per_scene: int = 1,
    tts_chars: int = 800,
    lip_sync_clips: int = 0,
) -> tuple[int, float]:
    """Rough credits for legacy episode pipeline (Composer / Flashloop)."""
    vps = video_cogs_per_sec(video_model)
    cogs = (
        scenes * scene_duration_s * vps
        + scenes * images_per_scene * poyo_gpt_image_cogs()
        + tts_chars * PRICE_ELEVENLABS_PER_CHAR
        + lip_sync_clips * PRICE_KLING_LIP_SYNC
        + PRICE_LLM_SCRIPT
    )
    return cogs_to_credits(cogs), round(cogs, 4)


# ── Extra credit top-up pricing (matches landing page tiers) ─────────────────

def extra_credit_unit_usd(plan: str, *, credits_already_in_cart: int = 0) -> float:
    """Marginal $/credit for the next credit in a top-up purchase."""
    tier = plan if plan in ("growth", "scale") else "growth"
    n = credits_already_in_cart
    if tier == "growth":
        if n < 500:
            return 0.50
        if n < 2000:
            return 0.45
        return 0.40
    if n < 1000:
        return 0.40
    if n < 5000:
        return 0.35
    return 0.30


def calc_extra_credits_usd(plan: str, extra_credits: int) -> float:
    """Total USD for a block of extra credits (tiered marginal rates)."""
    if extra_credits <= 0:
        return 0.0
    remaining = int(extra_credits)
    total = 0.0
    pos = 0
    while remaining > 0:
        rate = extra_credit_unit_usd(plan, credits_already_in_cart=pos)
        if plan == "scale":
            next_boundary = 1000 if pos < 1000 else (5000 if pos < 5000 else pos + remaining)
        else:
            next_boundary = 500 if pos < 500 else (2000 if pos < 2000 else pos + remaining)
        chunk = min(remaining, next_boundary - pos) if next_boundary > pos else remaining
        if chunk <= 0:
            chunk = remaining
        total += chunk * rate
        pos += chunk
        remaining -= chunk
    return round(total, 2)


def extra_credits_to_cents(plan: str, extra_credits: int) -> int:
    return int(round(calc_extra_credits_usd(plan, extra_credits) * 100))
