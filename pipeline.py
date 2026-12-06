"""Drama Studio generation pipeline â€” full feature set.

Stages: images â†’ video â†’ vo (per-char voices) â†’ stitch â†’ music â†’ subtitles â†’ export

Features:
- Frame consistency: end frame is image-edit of start frame
- Per-character VO: each scene's line spoken by that character's cloned voice
- A/B variants: optional N variants per clip, best picked manually
- Checkpointing: each stage's outputs persist; pipeline resumes if re-run
- Cancellation: caller-supplied cancel_flag aborts between stages
- Music bed: auto-mix at 18% under VO
- Subtitles: faster-whisper word-level burn-in
- Platform export: TikTok/Reels/Shorts variants
- Phone-farm dropbox: copies to synced folder
"""
from __future__ import annotations

import keys as _byok

import base64
import json as _json
import logging
import mimetypes
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import requests

try:
    from PIL import Image as _PILImage
    _PIL_OK = True
except ImportError:
    _PIL_OK = False
import random as _random
import shutil as _shutil

from chatgpt_image import generate_image as chatgpt_generate_image
import music as music_mod
import subtitles as subs_mod
import platforms as platforms_mod


KLING_MODEL = "kwaivgi/kling-v2.5-turbo-pro"
KLING_V3_MODEL = "kwaivgi/kling-v3-video"
KLING_LIP_SYNC_MODEL = "kwaivgi/kling-lip-sync"
SEEDANCE_FAST_MODEL = "bytedance/seedance-2.0-fast"
ELEVENLABS_MODEL = "eleven_multilingual_v2"
DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"  # Rachel

# Image models on Replicate
REPLICATE_GPT_IMAGE2 = "openai/gpt-image-2"
REPLICATE_FLUX_KONTEXT = "black-forest-labs/flux-kontext-pro"

# Pricing (per unit) — source of truth: credits_pricing.py
from credits_pricing import (
    PRICE_ATLAS_SEEDANCE_FAST_PER_SEC,
    PRICE_ATLAS_WAN_27_PER_SEC,
    PRICE_ATLAS_WAN_SPICY_PER_SEC,
    PRICE_ATLAS_WAN_TURBO_PER_SEC,
    PRICE_ELEVENLABS_PER_CHAR,
    PRICE_FISH_AUDIO_PER_CHAR,
    PRICE_FLUX_KONTEXT,
    PRICE_GPT_IMAGE,
    PRICE_KLING_LIP_SYNC,
    PRICE_KLING_PER_SEC,
    PRICE_KLING_V3_PER_SEC,
    PRICE_SEEDANCE_FAST_PER_SEC,
)

REPLICATE_BASE = "https://api.replicate.com/v1"
OPENAI_BASE = "https://api.openai.com/v1"
ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"
FISH_AUDIO_BASE = "https://api.fish.audio"
POYO_BASE = "https://api.poyo.ai"

# Atlas Cloud (Wan unrestricted + cheaper Seedance)
ATLASCLOUD_BASE = "https://api.atlascloud.ai/api/v1"
ATLAS_WAN_TURBO_SPICY = "atlascloud/wan-2.2-turbo-spicy/image-to-video"
ATLAS_WAN_SPICY = "alibaba/wan-2.2-spicy/image-to-video"
ATLAS_WAN_27_I2V = "alibaba/wan-2.7/image-to-video"
# Canonical Seedance 2.0 Fast on Atlas Cloud (reference-to-video only).
ATLAS_SEEDANCE_FAST_REF2V = "bytedance/seedance-2.0-fast/reference-to-video"
# Deprecated alias — canonical model is reference-to-video (not image-to-video).
ATLAS_SEEDANCE_FAST_R2V = ATLAS_SEEDANCE_FAST_REF2V
ATLAS_SEEDANCE_FAST_I2V = ATLAS_SEEDANCE_FAST_REF2V  # noqa: legacy import name
# Audio timing constants for natural conversation pacing
LINE_GAP_S = 0.35     # 350ms silence between dialogue lines within a scene
SCENE_GAP_S = 0.60    # 600ms silence between scenes

# Cached Kling version ID â€” resolved once per process, avoids per-call API lookup
_kling_version_cache: dict[str, str] = {}


class Cancelled(Exception):
    pass


logger = logging.getLogger("drama_studio.pipeline")


def _resolve_video_model(config: dict, default: str | None = None) -> str:
    """Map episode config to pipeline animate model (seedance | kling-v3)."""
    if default is None:
        env_default = (os.environ.get("DEFAULT_VIDEO_MODEL") or "kling-v3").strip().lower()
        default = "seedance" if env_default.startswith("seedance") else env_default
    vm = (config.get("video_model") or "").strip().lower()
    if vm:
        norm = vm.replace("-", "_").replace(".", "_")
        if norm in (
            "seedance", "seedance_2_0", "seedance_20", "seedance_2_0_fast",
            "seedance_20_fast", "seedance_fast",
        ) or norm.startswith("seedance"):
            return "seedance"
        return vm
    am = (config.get("ai_model") or "").strip().lower().replace("-", "_").replace(".", "_")
    if am in (
        "seedance", "seedance_fast", "seedance_2_0", "seedance_20",
        "seedance_2_0_fast", "seedance_20_fast",
    ) or am.startswith("seedance"):
        return "seedance"
    return default


def _pipeline_log(log: Callable | None, stage: str, message: str) -> None:
    if log:
        log(stage, message)
    logger.info(
        "pipeline.stage",
        extra={"stage": stage, "event": "pipeline.stage", "detail": message[:500]},
    )


def _run_ffmpeg(args: list[str], description: str = "") -> None:
    """ffmpeg wrapper that surfaces stderr on failure."""
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", *args],
            check=True, capture_output=True,
        )
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode(errors="replace")
        raise RuntimeError(
            f"ffmpeg {description} failed: {stderr[-600:] or '(no output)'}") from e


# ---------------------------------------------------------------------------
# OpenAI image â€” direct API (requires OPENAI_API_KEY)
# ---------------------------------------------------------------------------

def gpt_image(prompt: str, out_path: Path,
              reference_image: Path | None = None,
              size: str = "1024x1536") -> Path:
    if not _byok.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY not set")
    headers = {"Authorization": f"Bearer {_byok.get("OPENAI_API_KEY")}"}
    if reference_image and Path(reference_image).exists():
        ref = Path(reference_image)
        files = {"image[]": (ref.name, ref.read_bytes(), "image/png")}
        data = {"model": "gpt-image-1", "prompt": prompt, "size": size, "n": "1"}
        r = requests.post(f"{OPENAI_BASE}/images/edits",
                          headers=headers, files=files, data=data, timeout=300)
    else:
        body = {"model": "gpt-image-1", "prompt": prompt, "size": size, "n": 1}
        r = requests.post(
            f"{OPENAI_BASE}/images/generations",
            headers={**headers, "Content-Type": "application/json"},
            json=body, timeout=300)
    r.raise_for_status()
    b64 = r.json()["data"][0]["b64_json"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(base64.b64decode(b64))
    return out_path


# ---------------------------------------------------------------------------
# Replicate image models  (GPT Image 2 + Flux Kontext)
# ---------------------------------------------------------------------------


def _replicate_run_model(model: str, inputs: dict, poll: int = 4,
                         timeout_seconds: int = 300) -> dict:
    """Call a Replicate model using the /models/{owner}/{name}/predictions endpoint.

    Newer Replicate-hosted models (like openai/gpt-image-2) use this route
    instead of the version-pinned /predictions endpoint.
    """
    if not _byok.get("REPLICATE_API_TOKEN"):
        raise RuntimeError("REPLICATE_API_TOKEN not set")
    headers = {
        "Authorization": f"Bearer {_byok.get("REPLICATE_API_TOKEN")}",
        "Content-Type": "application/json",
        "Prefer": "wait",          # ask Replicate to block up to 60s
    }
    owner, name = model.split("/", 1)
    url = f"{REPLICATE_BASE}/models/{owner}/{name}/predictions"
    r = requests.post(url, headers=headers, json={"input": inputs}, timeout=90)
    r.raise_for_status()
    pred = r.json()
    deadline = time.time() + timeout_seconds
    # Poll if not already done (Prefer: wait may return early)
    while pred.get("status") not in ("succeeded", "failed", "canceled"):
        if time.time() > deadline:
            raise TimeoutError(f"Replicate {model} >{timeout_seconds}s")
        time.sleep(poll)
        get_url = pred.get("urls", {}).get("get") or f"{REPLICATE_BASE}/predictions/{pred['id']}"
        r = requests.get(get_url, headers={"Authorization": f"Bearer {_byok.get("REPLICATE_API_TOKEN")}"}, timeout=30)
        r.raise_for_status()
        pred = r.json()
    if pred.get("status") != "succeeded":
        raise RuntimeError(f"Replicate {model} {pred.get('status')}: {pred.get('error')}")
    return pred


def _effective_gpt_image_provider() -> str:
    """Prefer PoYo when configured; else Replicate; else OpenAI direct."""
    if os.environ.get("POYO_API_KEY") or _byok.get("POYO_API_KEY"):
        return "poyo"
    if _byok.get("REPLICATE_API_TOKEN"):
        return "replicate"
    if _byok.get("OPENAI_API_KEY"):
        return "openai"
    raise RuntimeError(
        "No image provider configured (set POYO_API_KEY, REPLICATE_API_TOKEN, or OPENAI_API_KEY)"
    )


ATLAS_GPT_IMAGE_EDIT = "openai/gpt-image-2/edit"
ATLAS_GPT_IMAGE_T2I = "openai/gpt-image-2/text-to-image"


def _image_gen_failure_is_moderation(error_msg: str) -> bool:
    """True when provider rejected content (PoYo/OpenAI moderation, safety, compliance)."""
    return _seedance_failure_is_fallback_eligible(error_msg)


def _atlas_image_url_from_response(data: dict[str, Any]) -> str:
    """Parse completed Atlas generateImage prediction."""
    outputs = data.get("outputs") or []
    if not outputs:
        out_obj = data.get("output", {})
        if isinstance(out_obj, dict):
            outputs = [
                out_obj.get("image_url")
                or out_obj.get("url")
                or out_obj.get("download_url")
                or "",
            ]
        elif isinstance(out_obj, str):
            outputs = [out_obj]
        elif isinstance(out_obj, list):
            outputs = out_obj
    if not outputs:
        return ""
    first = outputs[0]
    if isinstance(first, dict):
        return str(
            first.get("url")
            or first.get("image_url")
            or first.get("download_url")
            or "",
        ).strip()
    return str(first or "").strip()


def _atlas_run_image(
    model: str,
    inputs: dict[str, Any],
    *,
    poll: int = 5,
    timeout_seconds: int = 300,
) -> dict:
    """Submit Atlas Cloud generateImage and poll until done."""
    if not _byok.get("ATLASCLOUD_API_KEY"):
        raise RuntimeError("ATLASCLOUD_API_KEY not set")
    headers = {
        "Authorization": f"Bearer {_byok.get("ATLASCLOUD_API_KEY")}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {"model": model, **inputs}
    logger.info(
        "atlas.image.request",
        extra={"event": "atlas.image.request", "atlas_model": model},
    )
    r = requests.post(
        f"{ATLASCLOUD_BASE}/model/generateImage",
        headers=headers,
        json=body,
        timeout=120,
    )
    if not r.ok:
        body_snip = (r.text or "")[:800]
        logger.error(
            "atlas.image.error",
            extra={
                "event": "atlas.image.error",
                "atlas_model": model,
                "http_status": r.status_code,
                "response_body": body_snip,
            },
        )
    r.raise_for_status()
    resp = r.json()
    data = resp.get("data", resp)
    poll_url = data.get("urls", {}).get("get")
    pred_id = data.get("id")
    if not poll_url and not pred_id:
        raise RuntimeError(f"Atlas Cloud image: no prediction ID in response: {resp}")
    if not poll_url:
        poll_url = f"{ATLASCLOUD_BASE}/model/prediction/{pred_id}"
    deadline = time.time() + timeout_seconds
    while True:
        if time.time() > deadline:
            raise TimeoutError(f"Atlas Cloud image {model} >{timeout_seconds}s")
        time.sleep(poll)
        pr = requests.get(
            poll_url,
            headers={"Authorization": f"Bearer {_byok.get("ATLASCLOUD_API_KEY")}"},
            timeout=30,
        )
        if pr.status_code == 404:
            continue
        try:
            result = pr.json()
        except Exception:
            if pr.status_code >= 500:
                continue
            pr.raise_for_status()
            continue
        pdata = result.get("data", result)
        status = (pdata.get("status") or "").lower()
        if status in ("completed", "succeeded"):
            return pdata
        if status in ("failed", "timeout"):
            err_detail = pdata.get("error") or pdata.get("message") or pdata
            raise RuntimeError(
                f"Atlas Cloud image {model} {status}: {err_detail}"
            )
    return pdata


def atlas_gpt_image(
    prompt: str,
    out_path: Path,
    *,
    reference_image: Path | None = None,
    size: str = "1024x1536",
    quality: str = "high",
    timeout_seconds: int = 300,
) -> Path:
    """GPT Image 2 via Atlas Cloud (edit when reference present, else text-to-image)."""
    if reference_image and Path(reference_image).exists():
        model = ATLAS_GPT_IMAGE_EDIT
        ref_url = _upload_to_atlas(Path(reference_image))
        payload: dict[str, Any] = {
            "prompt": prompt,
            "images": [ref_url],
            "quality": quality,
            "size": size,
        }
    else:
        model = ATLAS_GPT_IMAGE_T2I
        payload = {
            "prompt": prompt,
            "quality": quality,
            "size": size,
        }
    data = _atlas_run_image(model, payload, timeout_seconds=timeout_seconds)
    img_url = _atlas_image_url_from_response(data)
    if not img_url:
        raise RuntimeError(f"Atlas GPT Image 2 finished but no image URL: {data}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(img_url, timeout=120)
    r.raise_for_status()
    out_path.write_bytes(r.content)
    return out_path


def gpt_image_2_with_fallback(
    prompt: str,
    out_path: Path,
    *,
    reference_image: Path | None = None,
    size: str = "1024x1536",
    poyo_size: str = "9:16",
    quality: str = "high",
) -> tuple[Path, str]:
    """PoYo → Atlas (on moderation) → Replicate/OpenAI. Returns path and provider label."""
    errors: list[str] = []
    poyo_failed_moderation = False
    if os.environ.get("POYO_API_KEY") or _byok.get("POYO_API_KEY"):
        try:
            poyo_gpt_image(
                prompt,
                out_path,
                reference_image=reference_image,
                quality=quality,
                size=poyo_size,
            )
            return out_path, "poyo"
        except Exception as exc:
            err = str(exc)
            errors.append(f"poyo: {err}")
            poyo_failed_moderation = _image_gen_failure_is_moderation(err)
            if poyo_failed_moderation:
                logger.info(
                    "gpt_image.fallback_atlas",
                    extra={"event": "gpt_image.fallback_atlas", "reason": err[:200]},
                )
    if _byok.get("ATLASCLOUD_API_KEY") and poyo_failed_moderation:
        try:
            atlas_gpt_image(
                prompt,
                out_path,
                reference_image=reference_image,
                size=size,
                quality=quality,
            )
            return out_path, "atlas"
        except Exception as exc:
            errors.append(f"atlas: {exc}")
    try:
        gpt_image_2(
            prompt,
            out_path,
            reference_image=reference_image,
            size=size,
            quality=quality,
        )
        return out_path, _effective_gpt_image_provider()
    except Exception as exc:
        errors.append(f"fallback: {exc}")
        raise RuntimeError("; ".join(errors)) from exc


def poyo_gpt_image(prompt: str, out_path: Path,
                   reference_image: Path | None = None,
                   quality: str = "high",
                   size: str = "9:16",
                   resolution: str = "2K",
                   timeout_seconds: int = 300) -> Path:
    """Generate or edit an image with GPT Image 2 via PoYo async API."""
    if reference_image and Path(reference_image).exists():
        model = "gpt-image-2-edit"
        ref_url = _upload_to_poyo(Path(reference_image))
        input_payload: dict[str, Any] = {
            "prompt": prompt,
            "image_urls": [ref_url],
            "quality": quality,
            "size": size,
            "resolution": resolution,
        }
    else:
        model = "gpt-image-2"
        input_payload = {
            "prompt": prompt,
            "quality": quality,
            "size": size,
            "resolution": resolution,
        }
    logger.info(
        "ugc.build.image_route",
        extra={
            "event": "ugc.build.image_route",
            "provider": "poyo",
            "model": model,
            "has_reference": bool(reference_image and Path(reference_image).exists()),
        },
    )
    task_id = _poyo_submit(model, input_payload)
    data = _poyo_poll(task_id, poll=5, timeout_seconds=timeout_seconds)
    files = data.get("files") or []
    img_url = ""
    if isinstance(files, list):
        for f in files:
            if isinstance(f, dict) and str(f.get("file_type", "")).lower() == "image":
                img_url = str(f.get("file_url") or "")
                break
        if not img_url and files and isinstance(files[0], dict):
            img_url = str(files[0].get("file_url") or "")
    if not img_url:
        raise RuntimeError(f"PoYo GPT Image 2 finished but no image URL in files: {files}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(img_url, timeout=120)
    r.raise_for_status()
    out_path.write_bytes(r.content)
    return out_path


def gpt_image_2(prompt: str, out_path: Path,
                reference_image: Path | None = None,
                size: str = "1024x1536",
                quality: str = "high") -> Path:
    """GPT Image 2 with provider routing: PoYo → Replicate → OpenAI."""
    provider = _effective_gpt_image_provider()
    logger.info(
        "ugc.build.image_route",
        extra={
            "event": "ugc.build.image_route",
            "provider": provider,
            "has_reference": bool(reference_image and Path(reference_image).exists()),
        },
    )
    if provider == "poyo":
        return poyo_gpt_image(
            prompt, out_path, reference_image=reference_image, quality=quality,
        )
    if provider == "replicate":
        return replicate_gpt_image(
            prompt, out_path, reference_image=reference_image,
            size=size, quality=quality,
        )
    return gpt_image(prompt, out_path, reference_image=reference_image, size=size)


def replicate_gpt_image(prompt: str, out_path: Path,
                        reference_image: Path | None = None,
                        size: str = "1024x1536",
                        quality: str = "high") -> Path:
    """Generate an image with GPT Image 2 via Replicate.

    Works with your existing _byok.get("REPLICATE_API_TOKEN") â€” no separate OpenAI key needed.
    Supports reference images for character consistency (img2img mode).
    """
    inputs: dict = {
        "prompt": prompt,
        "size": size,
        "quality": quality,
        "n": 1,
        "output_format": "png",
    }
    if reference_image and Path(reference_image).exists():
        inputs["image"] = _data_uri(Path(reference_image))

    pred = _replicate_run_model(REPLICATE_GPT_IMAGE2, inputs)
    output = pred.get("output") or []
    # output is a list of URLs or a single URL string
    img_url = output[0] if isinstance(output, list) else output
    if not img_url:
        raise RuntimeError("GPT Image 2 (Replicate): no output URL in response")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(img_url, timeout=120)
    r.raise_for_status()
    out_path.write_bytes(r.content)
    return out_path


def flux_kontext_image(prompt: str, out_path: Path,
                       reference_image: Path | None = None,
                       aspect_ratio: str = "9:16") -> Path:
    """Generate an image with Flux Kontext Pro via Replicate.

    90-95% character fidelity when given a reference image.
    Uses the same _byok.get("REPLICATE_API_TOKEN") â€” $0.04/image.
    """
    inputs: dict = {
        "prompt": prompt,
        "aspect_ratio": aspect_ratio,
        "output_format": "png",
        "safety_tolerance": 5,
    }
    if reference_image and Path(reference_image).exists():
        inputs["input_image"] = _data_uri(Path(reference_image))

    pred = _replicate_run_model(REPLICATE_FLUX_KONTEXT, inputs)
    output = pred.get("output") or []
    img_url = output[0] if isinstance(output, list) else output
    if not img_url:
        raise RuntimeError("Flux Kontext (Replicate): no output URL in response")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(img_url, timeout=120)
    r.raise_for_status()
    out_path.write_bytes(r.content)
    return out_path


# ---------------------------------------------------------------------------
# Replicate (Kling)
# ---------------------------------------------------------------------------

def _data_uri(path: Path) -> str:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def _resolve_version(model: str, headers: dict) -> str:
    """Resolve model slug â†’ latest version id, cached per process."""
    if model not in _kling_version_cache:
        owner, name = model.split("/")
        r = requests.get(f"{REPLICATE_BASE}/models/{owner}/{name}",
                         headers=headers, timeout=30)
        r.raise_for_status()
        _kling_version_cache[model] = r.json()["latest_version"]["id"]
    return _kling_version_cache[model]


def replicate_run(model: str, inputs: dict[str, Any], poll: int = 5,
                  timeout_seconds: int = 600) -> dict:
    if not _byok.get("REPLICATE_API_TOKEN"):
        raise RuntimeError("REPLICATE_API_TOKEN not set")
    headers = {
        "Authorization": f"Token {_byok.get("REPLICATE_API_TOKEN")}",
        "Content-Type": "application/json",
    }
    version = _resolve_version(model, headers)
    r = requests.post(f"{REPLICATE_BASE}/predictions", headers=headers,
                      json={"version": version, "input": inputs}, timeout=60)
    r.raise_for_status()
    pred = r.json()
    deadline = time.time() + timeout_seconds
    while pred["status"] not in ("succeeded", "failed", "canceled"):
        if time.time() > deadline:
            raise TimeoutError(f"Replicate prediction >{timeout_seconds}s")
        time.sleep(poll)
        r = requests.get(pred["urls"]["get"], headers=headers, timeout=30)
        r.raise_for_status()
        pred = r.json()
    if pred["status"] != "succeeded":
        raise RuntimeError(f"Replicate {pred['status']}: {pred.get('error')}")
    return pred


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_csv(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name, default)
    if not raw:
        return []
    values = (
        raw.replace(">", ",")
        .replace("|", ",")
        .replace(";", ",")
        .split(",")
    )
    return [item.strip() for item in values if item.strip()]


def _normalize_image_source(value: str | None, default: str = "replicate") -> str:
    raw = (value or "").strip().lower().replace("-", "_")
    if not raw:
        raw = default
    alias_map = {
        "gpt_image_2": "replicate",
        "replicate_gpt_image_2": "replicate",
        "gpt2": "replicate",
        "gpt_image_1": "openai",
    }
    normalized = alias_map.get(raw, raw)
    return normalized if normalized in {"replicate", "flux", "chatgpt", "openai", "manual"} else default


def _effective_image_source(src: str, log: Callable | None = None) -> str:
    """Use Replicate when ChatGPT Playwright is unavailable (e.g. Railway)."""
    if src != "chatgpt":
        return src
    try:
        from chatgpt_image import is_logged_in
        if is_logged_in():
            return src
    except Exception:
        pass
    msg = "ChatGPT browser not available — falling back to Replicate GPT-Image-2"
    if log:
        log("images", msg)
    else:
        print(f"[images] {msg}")
    return "replicate"


def _is_single_reference_talking_head(config: dict, video_model: str | None = None) -> bool:
    """Seedance ref2v talking-head: one still, no start/end frame pair."""
    if config.get("single_reference_image"):
        return True
    style = str(config.get("avatar_style") or "").strip()
    scenes = config.get("scenes") or []
    if style != "ugc_talking_head" or len(scenes) > 1:
        return False
    vm = video_model or _resolve_video_model(config, default="seedance")
    return vm == "seedance"


def _is_http_url(value: str) -> bool:
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _is_atlas_asset_url(value: str) -> bool:
    return (value or "").strip().lower().startswith("asset://")


def _is_replicate_cdn_url(value: str) -> bool:
    """Replicate delivery URLs are not durable refs for Atlas/PoYo."""
    host = urlparse((value or "").strip()).netloc.lower()
    return "replicate.delivery" in host or host.endswith(".replicate.delivery")


def _upload_seedance_reference(path: Path) -> str:
    """Upload a local ref for Seedance; Atlas/Supabase when Atlas is primary."""
    if _seedance_primary_provider() == "atlas":
        return _upload_to_atlas(path)
    return _upload_to_replicate(path)


def _https_urls_in_obj(obj: Any) -> list[str]:
    """Collect https URLs from nested upload/generation JSON."""
    found: list[str] = []
    if isinstance(obj, str):
        if _is_http_url(obj):
            found.append(obj.strip())
    elif isinstance(obj, dict):
        for v in obj.values():
            found.extend(_https_urls_in_obj(v))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_https_urls_in_obj(item))
    return found


def _atlas_media_url_from_upload_response(resp_json: dict) -> str:
    """Pick a public https URL from uploadMedia (docs: data.download_url).

    Some responses put asset:// in download_url but expose https in another field;
    Seedance reference-to-video expects https:// URLs only.
    """
    data = resp_json.get("data") if isinstance(resp_json.get("data"), dict) else {}
    preferred_keys = (
        "download_url", "url", "file_url", "public_url", "image_url", "video_url",
    )
    for container in (data, resp_json):
        if not isinstance(container, dict):
            continue
        for key in preferred_keys:
            val = container.get(key)
            if isinstance(val, str) and _is_http_url(val):
                return val.strip()
    https_candidates = _https_urls_in_obj(resp_json)
    if https_candidates:
        for url in https_candidates:
            low = url.lower()
            if any(token in low for token in ("atlas", "oss", "aliyuncs", "uploads")):
                return url
        return https_candidates[0]
    asset_uri = ""
    for container in (data, resp_json):
        if not isinstance(container, dict):
            continue
        for key in ("download_url", "url", "asset_url", "asset_id"):
            val = container.get(key)
            if isinstance(val, str) and _is_atlas_asset_url(val):
                asset_uri = val.strip()
                break
        if asset_uri:
            break
    if asset_uri:
        raise RuntimeError(
            f"Atlas upload returned asset URI without public https URL: {asset_uri}. "
            "reference_images must use https:// per Atlas Seedance docs."
        )
    raise RuntimeError(f"Atlas upload response missing public URL: {resp_json}")


def _atlas_resolve_reference_url(
    url: str,
    *,
    local_path: Path | str | None = None,
) -> str:
    """Ensure Atlas generation inputs use durable https:// URLs (Supabase/Atlas, not Replicate CDN)."""
    raw = (url or "").strip()
    if not raw:
        return raw
    if _is_http_url(raw):
        if _is_replicate_cdn_url(raw):
            cached = _download_source_image(raw, Path(os.environ.get("TMPDIR", "/tmp")) / "atlas_refs")
            if cached:
                return _upload_to_atlas(cached)
            raise RuntimeError(
                f"Atlas reference cannot use Replicate CDN URL: {raw[:120]}"
            )
        return raw
    if _is_atlas_asset_url(raw):
        logger.warning(
            "atlas.reference.non_http",
            extra={
                "event": "atlas.reference.non_http",
                "url": raw,
                "action": "resolve_or_reupload",
            },
        )
        lp = Path(local_path).expanduser() if local_path else None
        if lp and lp.is_file():
            return _upload_to_atlas(lp)
        raise RuntimeError(
            f"Atlas reference requires https:// URL, got {raw}. "
            "Provide a local file path or re-upload the asset."
        )
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = path.resolve()
    if path.is_file():
        return _upload_to_atlas(path)
    raise RuntimeError(f"Cannot resolve Atlas reference URL: {raw}")


def _atlas_sanitize_generate_inputs(inputs: dict[str, Any]) -> dict[str, Any]:
    """Normalize media URL fields before generateVideo (https only, no asset://)."""
    out = dict(inputs)
    aspect = (out.get("aspect_ratio") or out.get("ratio") or "9:16").strip() or "9:16"
    out["aspect_ratio"] = aspect
    out["ratio"] = aspect
    list_keys = ("reference_images", "reference_videos", "reference_audios")
    for key in list_keys:
        vals = out.get(key)
        if not isinstance(vals, list):
            continue
        normalized: list[str] = []
        for item in vals:
            if not isinstance(item, str):
                continue
            resolved = _atlas_resolve_reference_url(item)
            if resolved and resolved not in normalized:
                normalized.append(resolved)
        out[key] = normalized
    for key in ("image", "image_url"):
        val = out.get(key)
        if isinstance(val, str) and val.strip():
            out[key] = _atlas_resolve_reference_url(val)
    return out


def _download_source_image(image_url: str, out_dir: Path) -> Path | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    parsed = urlparse(image_url)
    suffix = Path(parsed.path).suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        suffix = ".png"
    local_path = out_dir / f"seedance_source_{int(time.time() * 1000)}{suffix}"
    try:
        resp = requests.get(image_url, timeout=180)
        resp.raise_for_status()
        local_path.write_bytes(resp.content)
        return local_path
    except Exception as exc:
        print(f"[seedance] WARN: failed to cache source URL locally for fallback: {exc}")
        return None


def _seedance_failure_is_fallback_eligible(error_msg: str) -> bool:
    msg = (error_msg or "").lower()
    moderation_signals = (
        "sensitive",
        "moderation",
        "guardrail",
        "content policy",
        "flagged",
        "safety",
        "e005",
    )
    if any(token in msg for token in moderation_signals):
        return True
    # Provider failures that should try SEEDANCE_FALLBACK_CHAIN (e.g. PoYo/Replicate).
    return (
        "replicate failed" in msg
        or "replicate canceled" in msg
        or "atlas cloud" in msg
        or "atlascloud" in msg
        or "api.atlascloud.ai" in msg
        or "400 client error" in msg
        or "bad request" in msg
        or "client error" in msg
        or " 400 " in f" {msg} "
        or " 422 " in f" {msg} "
        or " 429 " in f" {msg} "
        or " 502 " in f" {msg} "
        or " 503 " in f" {msg} "
        or "timeout" in msg
    )


def _poyo_submit(model: str, input_payload: dict[str, Any]) -> str:
    api_key = os.environ.get("POYO_API_KEY") or _byok.get("POYO_API_KEY")
    if not api_key:
        raise RuntimeError("POYO_API_KEY not set")
    r = requests.post(
        f"{POYO_BASE}/api/generate/submit",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={"model": model, "input": input_payload},
        timeout=60,
    )
    r.raise_for_status()
    payload = r.json()
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    task_id = data.get("task_id")
    if not task_id:
        raise RuntimeError(f"PoYo submit response missing task_id: {payload}")
    return str(task_id)


def _poyo_poll(task_id: str, poll: int = 5, timeout_seconds: int = 600) -> dict[str, Any]:
    api_key = os.environ.get("POYO_API_KEY") or _byok.get("POYO_API_KEY")
    if not api_key:
        raise RuntimeError("POYO_API_KEY not set")
    deadline = time.time() + timeout_seconds
    backoff_seconds = poll
    while True:
        if time.time() > deadline:
            raise TimeoutError(f"PoYo task {task_id} >{timeout_seconds}s")
        r = requests.get(
            f"{POYO_BASE}/api/generate/status/{task_id}",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=30,
        )
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(backoff_seconds)
            backoff_seconds = min(backoff_seconds * 2, 30)
            continue
        r.raise_for_status()
        payload = r.json()
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        status = str(data.get("status", "")).lower()
        if status == "finished":
            return data
        if status == "failed":
            raise RuntimeError(f"PoYo failed: {data.get('error_message') or 'unknown error'}")
        time.sleep(poll)


def _poyo_duration(duration: int) -> int:
    # Seedance 2/2-fast supports integer duration from 4 to 15.
    return max(4, min(15, int(duration)))


def _poyo_resolution(aspect: str) -> str:
    # Keep default safe; callers can override with POYO_VIDEO_RESOLUTION.
    return os.environ.get("POYO_VIDEO_RESOLUTION", "720p").strip() or "720p"


def _upload_to_poyo(path: Path) -> str:
    api_key = os.environ.get("POYO_API_KEY") or _byok.get("POYO_API_KEY")
    if not api_key:
        raise RuntimeError("POYO_API_KEY not set")
    with open(path, "rb") as fh:
        resp = requests.post(
            f"{POYO_BASE}/api/common/upload/stream",
            headers={"Authorization": f"Bearer {api_key}"},
            files={
                "file": (
                    path.name,
                    fh,
                    mimetypes.guess_type(str(path))[0] or "application/octet-stream",
                )
            },
            data={"file_name": path.name},
            timeout=90,
        )
    resp.raise_for_status()
    payload = resp.json()
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    file_url = data.get("download_url") or data.get("file_url")
    if not file_url:
        raise RuntimeError(f"PoYo upload response missing file URL: {payload}")
    return str(file_url)


def _poyo_i2v(image_url: str, prompt: str, duration: int, aspect: str,
              timeout_seconds: int = 600,
              resolution: str | None = None,
              generate_audio: bool = False,
              source_image_path: Path | None = None) -> dict[str, Any]:
    model = os.environ.get("POYO_VIDEO_MODEL", "seedance-2-fast").strip() or "seedance-2-fast"
    poyo_image_url = image_url
    if source_image_path and source_image_path.exists():
        poyo_image_url = _upload_to_poyo(source_image_path)
    input_payload: dict[str, Any] = {
        "prompt": prompt,
        "image_urls": [poyo_image_url],
        "resolution": resolution or _poyo_resolution(aspect),
        "duration": _poyo_duration(duration),
        "aspect_ratio": aspect,
        "generate_audio": bool(generate_audio),
    }
    task_id = _poyo_submit(model, input_payload)
    data = _poyo_poll(task_id, poll=5, timeout_seconds=timeout_seconds)
    files = data.get("files") or []
    video_url = ""
    if isinstance(files, list):
        for f in files:
            if isinstance(f, dict) and str(f.get("file_type", "")).lower() == "video":
                video_url = str(f.get("file_url") or "")
                break
        if not video_url and files and isinstance(files[0], dict):
            video_url = str(files[0].get("file_url") or "")
    if not video_url:
        raise RuntimeError(f"PoYo finished but no video URL in files: {files}")
    return {
        "provider": "poyo",
        "model": model,
        "task_id": task_id,
        "status": data.get("status"),
        "output_url": video_url,
        "input_image_url": poyo_image_url,
        "raw": data,
    }


def _seedance_fallback_chain() -> list[str]:
    aliases = {
        "poyo": "poyo",
        "po_yo": "poyo",
        "atlas": "atlas",
        "atlascloud": "atlas",
        "atlas_cloud": "atlas",
        "replicate": "replicate",
    }
    providers: list[str] = []
    for raw in _env_csv("SEEDANCE_FALLBACK_CHAIN", default="atlascloud,poyo,replicate"):
        normalized = aliases.get(raw.strip().lower().replace("-", "_"))
        if normalized and normalized not in providers:
            providers.append(normalized)
    return providers or ["atlas", "poyo", "replicate"]


def _atlas_seedance_model() -> str:
    """Always use Atlas reference-to-video fast model (env overrides are normalized)."""
    raw = (os.environ.get("ATLAS_SEEDANCE_MODEL", "") or "").strip()
    if not raw:
        return ATLAS_SEEDANCE_FAST_REF2V
    normalized = raw.lower().replace("_", "-")
    legacy_aliases = {
        "fast": ATLAS_SEEDANCE_FAST_REF2V,
        "seedance-2-fast": ATLAS_SEEDANCE_FAST_REF2V,
        "seedance-2.0-fast": ATLAS_SEEDANCE_FAST_REF2V,
        "bytedance/seedance-2.0-fast/image-to-video": ATLAS_SEEDANCE_FAST_REF2V,
        "bytedance/seedance-2.0-fast/text-to-video": ATLAS_SEEDANCE_FAST_REF2V,
    }
    resolved = legacy_aliases.get(normalized, raw)
    if resolved != ATLAS_SEEDANCE_FAST_REF2V:
        logger.warning(
            "ATLAS_SEEDANCE_MODEL=%s remapped to canonical %s",
            raw,
            ATLAS_SEEDANCE_FAST_REF2V,
        )
        return ATLAS_SEEDANCE_FAST_REF2V
    return ATLAS_SEEDANCE_FAST_REF2V


def _normalize_atlas_media_url(url: str) -> str:
    """Map asset:// URIs to public https://storage.atlascloud.ai/... (no I/O)."""
    u = (url or "").strip()
    if not u:
        return ""
    if u.startswith("asset://"):
        path = u[len("asset://"):].lstrip("/")
        return f"https://storage.atlascloud.ai/{path}"
    return u


def _atlas_video_url_from_response(data: dict[str, Any]) -> str:
    """Parse completed prediction: data.outputs[0] per Atlas generateVideo schema."""
    outputs = data.get("outputs") or []
    if not outputs:
        out_obj = data.get("output", {})
        if isinstance(out_obj, dict):
            outputs = [out_obj.get("video_url") or out_obj.get("url", "")]
        elif isinstance(out_obj, str):
            outputs = [out_obj]
        elif isinstance(out_obj, list):
            outputs = out_obj
    if not outputs:
        return ""
    first = outputs[0]
    if isinstance(first, dict):
        raw = first.get("url") or first.get("video_url") or first.get("download_url") or ""
    else:
        raw = first
    return _normalize_atlas_media_url(str(raw or ""))


_SEEDANCE_DUAL_REF_PROMPT_PREFIX = (
    "[Image1] is the full scene reference. [Image2] is the face identity reference only. "
    "The person in [Image1] must have the exact face from [Image2]. "
    "@Image1 is the full scene reference. @Image2 is the face identity reference only. "
    "The person in @Image1 must have the exact face from @Image2. "
)


def _compose_seedance_dual_ref_prompt(base_prompt: str) -> str:
    """Prepend Replicate [Image1]/[Image2] mapping for Canva face-cutout dual ref."""
    base = (base_prompt or "").strip()
    if not base:
        return _SEEDANCE_DUAL_REF_PROMPT_PREFIX.strip()
    marker = "[Image1] is the full scene reference"
    if marker in base or "@Image1 is the full scene reference" in base:
        return base
    return _SEEDANCE_DUAL_REF_PROMPT_PREFIX + base


def _same_path(a: Path | str | None, b: Path | str | None) -> bool:
    if not a or not b:
        return False
    try:
        pa = Path(a).expanduser().resolve()
        pb = Path(b).expanduser().resolve()
        return pa == pb or pa.samefile(pb)
    except (OSError, ValueError):
        return str(a).strip() == str(b).strip()


def _upload_seedance_ref_paths(
    paths: list[Path | str] | None,
    *,
    use_atlas: bool,
    exclude: Path | str | None = None,
) -> list[str]:
    """Upload local reference files; skip duplicates and the scene still path."""
    urls: list[str] = []
    seen_paths: set[str] = set()
    for raw in paths or []:
        p = Path(str(raw).strip()).expanduser()
        if not p.exists() or not p.is_file():
            continue
        key = str(p.resolve())
        if key in seen_paths or _same_path(p, exclude):
            continue
        seen_paths.add(key)
        urls.append(_upload_to_atlas(p) if use_atlas else _upload_to_replicate(p))
    return urls


def _compose_seedance_extra_refs_prompt(
    base_prompt: str,
    *,
    num_extra_refs: int,
    has_face_cutout: bool,
) -> str:
    """Map avatar/product uploads to [ImageN] slots after scene (+ optional face).

    URL→Ad layout (scene still = avatar, one extra = product):
      @image_1 = scene/avatar, @image_2 = product.
    Dual face-cutout layout (scene + face cutout + product):
      @image_1 = scene, @image_2 = face, @image_3 = product.
    """
    if num_extra_refs <= 0:
        return base_prompt
    base = (base_prompt or "").strip()
    parts: list[str] = []
    if has_face_cutout:
        product_idx = 3
        if num_extra_refs >= 1:
            parts.append(
                f"[Image{product_idx}] is the product reference — preserve exact packaging, "
                f"label, colors, and product shape from this image. "
                f"@Image{product_idx} is the product reference."
            )
        for offset in range(1, num_extra_refs):
            idx = product_idx + offset
            parts.append(
                f"[Image{idx}] is an additional visual reference — match it exactly. "
                f"@Image{idx} is an additional reference."
            )
    else:
        if num_extra_refs >= 1:
            parts.append(
                "[Image2] is the product reference — preserve exact packaging, label, "
                "colors, and product shape from this image. @Image2 is the product reference."
            )
        for offset in range(1, num_extra_refs):
            idx = 2 + offset
            parts.append(
                f"[Image{idx}] is an additional visual reference — match it exactly. "
                f"@Image{idx} is an additional reference."
            )
    prefix = " ".join(parts) + " "
    if "product reference" in base.lower() and "@image2" in base.lower().replace(" ", ""):
        return base
    if "avatar identity reference" in base.lower() and num_extra_refs == 0:
        return base
    return prefix + base


def _seedance_auto_face_url(
    source_image_path: Path | None,
    *,
    auto_face_cutout: bool | None = None,
) -> str | None:
    """Crop face from scene still; host on Supabase/Atlas when Atlas is primary."""
    if auto_face_cutout is None:
        auto_face_cutout = _env_flag("SEEDANCE_AUTO_FACE_CUTOUT", default=True)
    if not auto_face_cutout or not source_image_path or not source_image_path.exists():
        return None
    try:
        from face_cutout import extract_face_cutout

        cutout_path = extract_face_cutout(source_image_path)
        if not cutout_path:
            return None
        return _upload_seedance_reference(cutout_path)
    except Exception as exc:
        print(f"[seedance] WARN: auto face cutout failed, single-image fallback: {exc}")
        return None


def _replicate_auto_face_url(
    source_image_path: Path | None,
    *,
    auto_face_cutout: bool | None = None,
) -> str | None:
    """Backward-compatible alias for auto face cutout upload."""
    return _seedance_auto_face_url(
        source_image_path, auto_face_cutout=auto_face_cutout,
    )


def _apply_replicate_dual_face_ref(
    replicate_inputs: dict[str, Any],
    *,
    scene_image_url: str,
    face_image_url: str,
    prompt: str,
) -> dict[str, Any]:
    """Replicate-only: scene=start frame + reference_images [scene, face]."""
    out = dict(replicate_inputs)
    scene = scene_image_url.strip()
    face = face_image_url.strip()
    out["image"] = scene
    out["reference_images"] = [scene, face]
    out["prompt"] = _compose_seedance_dual_ref_prompt(prompt)
    return out


def _atlas_seedance_r2v(
    image_url: str,
    prompt: str,
    duration: int,
    aspect: str,
    timeout_seconds: int = 600,
    resolution: str | None = None,
    generate_audio: bool = False,
    source_image_path: Path | None = None,
    face_image_url: str | None = None,
    scene_image_url: str | None = None,
    reference_video_url: str | None = None,
    extra_reference_urls: list[str] | None = None,
) -> dict[str, Any]:
    scene_url = (scene_image_url or image_url).strip()
    scene_local: Path | None = None
    if source_image_path and source_image_path.exists():
        scene_local = source_image_path
    elif scene_url and not _is_http_url(scene_url):
        scene_path = Path(scene_url).expanduser()
        if scene_path.exists():
            scene_local = scene_path
    if scene_local:
        atlas_scene_url = _upload_to_atlas(scene_local)
    else:
        atlas_scene_url = _atlas_resolve_reference_url(
            scene_url, local_path=scene_local,
        )
    ref_images = [atlas_scene_url]
    face_url = _atlas_resolve_reference_url((face_image_url or "").strip())
    has_face = bool(face_url)
    if face_url:
        ref_images.append(face_url)
        prompt = _compose_seedance_dual_ref_prompt(prompt)
    for extra_url in extra_reference_urls or []:
        u = _atlas_resolve_reference_url((extra_url or "").strip())
        if u and u not in ref_images:
            ref_images.append(u)
    num_extra = len(ref_images) - (2 if has_face else 1)
    if num_extra > 0:
        prompt = _compose_seedance_extra_refs_prompt(
            prompt, num_extra_refs=num_extra, has_face_cutout=has_face,
        )
    ref_videos: list[str] = []
    video_ref = (reference_video_url or "").strip()
    if video_ref:
        ref_videos.append(_atlas_resolve_reference_url(video_ref))
    # reference-to-video: reference_images only — do not send `image` (first/last frame).
    atlas_aspect = (aspect or "9:16").strip() or "9:16"
    payload: dict[str, Any] = {
        "prompt": prompt,
        "reference_images": ref_images,
        "duration": _poyo_duration(duration),
        "aspect_ratio": atlas_aspect,
        "ratio": atlas_aspect,
        "resolution": (resolution or os.environ.get("ATLAS_VIDEO_RESOLUTION", "720p")).strip() or "720p",
    }
    if ref_videos:
        payload["reference_videos"] = ref_videos
    # Atlas Seedance ref2v: always request native audio (dialogue in quoted prompt).
    payload["generate_audio"] = True
    model = _atlas_seedance_model()
    logger.info(
        "seedance.atlas.submit",
        extra={
            "event": "seedance.atlas.submit",
            "atlas_model": model,
            "duration": payload["duration"],
            "aspect_ratio": aspect,
            "dual_face_ref": bool(face_url),
            "extra_ref_count": max(0, len(ref_images) - 1 - (1 if has_face else 0)),
            "generate_audio": True,
            "reference_images": ref_images,
        },
    )
    data = _atlas_run_model(model, payload, timeout_seconds=timeout_seconds)
    video_url = _atlas_video_url_from_response(data)
    if not video_url:
        raise RuntimeError(f"Atlas Cloud returned no output URL: {data}")
    return {
        "provider": "atlas",
        "model": model,
        "prediction_id": data.get("id"),
        "status": data.get("status"),
        "output_url": video_url,
        "input_image_url": atlas_scene_url,
        "raw": data,
    }


def _seedance_primary_provider() -> str | None:
    """Atlas when API key is set; otherwise Replicate. Skipped when SEEDANCE_FORCE_FALLBACK=1."""
    if _env_flag("SEEDANCE_FORCE_FALLBACK", default=False):
        return None
    if _byok.get("ATLASCLOUD_API_KEY"):
        return "atlas"
    return "replicate"


def seedance_generate_with_fallback(
    image_url: str,
    prompt: str,
    duration: int = 5,
    aspect: str = "9:16",
    source_image_path: Path | None = None,
    resolution: str | None = None,
    generate_audio: bool = False,
    timeout_seconds: int = 600,
    face_image_url: str | None = None,
    scene_image_url: str | None = None,
    auto_face_cutout: bool | None = None,
    reference_video_url: str | None = None,
    reference_video_path: Path | str | None = None,
    extra_reference_paths: list[Path | str] | None = None,
    log: Callable | None = None,
) -> dict[str, Any]:
    primary = _seedance_primary_provider()
    logger.info(
        "seedance.route",
        extra={
            "event": "seedance.route",
            "provider": primary or "fallback",
            "atlas_configured": bool(_byok.get("ATLASCLOUD_API_KEY")),
            "poyo_configured": bool(os.environ.get("POYO_API_KEY") or _byok.get("POYO_API_KEY")),
            "replicate_configured": bool(_byok.get("REPLICATE_API_TOKEN")),
            "dual_face_ref": bool(face_image_url),
        },
    )
    details: dict[str, Any] = {
        "provider": primary or "fallback",
        "fallback_used": False,
        "fallback_reason": None,
        "output_url": None,
        "primary_error": None,
        "seedance_prediction_id": None,
        "seedance_prediction_get_url": None,
        "seedance_status": None,
        "seedance_error": None,
        "poyo_task_id": None,
        "poyo_model": None,
        "poyo_input_image_url": None,
        "atlas_prediction_id": None,
        "atlas_model": ATLAS_SEEDANCE_FAST_REF2V,
        "atlas_input_image_url": None,
        "fallback_attempts": [],
        "dual_face_ref": False,
        "auto_face_cutout": False,
        "video_ref": False,
        "extra_ref_count": 0,
    }

    use_atlas_uploads = bool(_byok.get("ATLASCLOUD_API_KEY"))
    extra_ref_urls = _upload_seedance_ref_paths(
        extra_reference_paths,
        use_atlas=use_atlas_uploads,
        exclude=source_image_path,
    )
    details["extra_ref_count"] = len(extra_ref_urls)

    video_ref_url = (reference_video_url or "").strip()
    if not video_ref_url and reference_video_path:
        vid_raw = str(reference_video_path).strip()
        if vid_raw:
            if _is_http_url(vid_raw):
                video_ref_url = vid_raw
            else:
                vid_path = Path(vid_raw).expanduser()
                if not vid_path.is_absolute():
                    vid_path = vid_path.resolve()
                if vid_path.exists():
                    if _byok.get("ATLASCLOUD_API_KEY"):
                        video_ref_url = _upload_to_atlas(vid_path)
                    else:
                        video_ref_url = _upload_to_replicate(vid_path)
    if video_ref_url:
        details["video_ref"] = True

    scene_url = (scene_image_url or image_url).strip()
    replicate_inputs: dict[str, Any] = {
        "prompt": prompt,
        "image": scene_url,
        "duration": duration,
        "aspect_ratio": aspect,
    }
    if resolution:
        replicate_inputs["resolution"] = resolution
    if generate_audio:
        replicate_inputs["generate_audio"] = True
    manual_face_url = (face_image_url or "").strip()
    face_url = manual_face_url
    if not face_url:
        auto_url = _seedance_auto_face_url(
            source_image_path,
            auto_face_cutout=auto_face_cutout,
        )
        if auto_url:
            face_url = auto_url
            details["auto_face_cutout"] = True
    has_face = bool(face_url)
    if face_url:
        replicate_inputs = _apply_replicate_dual_face_ref(
            replicate_inputs,
            scene_image_url=scene_url,
            face_image_url=face_url,
            prompt=prompt,
        )
        details["dual_face_ref"] = True
    rep_prompt = str(replicate_inputs.get("prompt") or prompt)
    if extra_ref_urls:
        rep_ref_images = list(replicate_inputs.get("reference_images") or [scene_url])
        for u in extra_ref_urls:
            if u not in rep_ref_images:
                rep_ref_images.append(u)
        replicate_inputs["reference_images"] = rep_ref_images
        rep_prompt = _compose_seedance_extra_refs_prompt(
            rep_prompt,
            num_extra_refs=len(extra_ref_urls),
            has_face_cutout=has_face,
        )
        replicate_inputs["prompt"] = rep_prompt
    if video_ref_url:
        replicate_inputs["reference_videos"] = [video_ref_url]

    def _apply_atlas_success(atlas_result: dict[str, Any], *, phase: str) -> dict[str, Any]:
        atlas_model = atlas_result.get("model") or ATLAS_SEEDANCE_FAST_REF2V
        atlas_pid = atlas_result.get("prediction_id")
        msg = (
            f"provider=atlas phase={phase} model={atlas_model} "
            f"prediction_id={atlas_pid}"
        )
        print(f"[seedance] {msg}")
        _pipeline_log(log, "seedance", msg)
        details.update({
            "provider": "atlas",
            "fallback_used": phase != "primary",
            "output_url": atlas_result.get("output_url"),
            "atlas_prediction_id": atlas_pid,
            "atlas_model": atlas_model,
            "atlas_input_image_url": atlas_result.get("input_image_url"),
            "seedance_status": "fallback" if phase != "primary" else "succeeded",
        })
        return details

    def _try_atlas(*, phase: str) -> dict[str, Any] | None:
        if not _byok.get("ATLASCLOUD_API_KEY"):
            return None
        _pipeline_log(
            log,
            "seedance",
            f"provider=atlas phase={phase} model={ATLAS_SEEDANCE_FAST_REF2V}",
        )
        # Atlas: scene + user refs. Dual-ref only for manual face (auto cutout → Replicate fallback).
        atlas_prompt = prompt
        if extra_ref_urls:
            atlas_prompt = _compose_seedance_extra_refs_prompt(
                prompt,
                num_extra_refs=len(extra_ref_urls),
                has_face_cutout=bool(manual_face_url),
            )
        atlas_face = manual_face_url or None
        if atlas_face and _is_replicate_cdn_url(atlas_face):
            atlas_face = _atlas_resolve_reference_url(atlas_face)
        atlas_result = _atlas_seedance_r2v(
            image_url=image_url,
            prompt=atlas_prompt,
            duration=duration,
            aspect=aspect,
            timeout_seconds=timeout_seconds,
            source_image_path=source_image_path,
            resolution=resolution,
            generate_audio=generate_audio,
            face_image_url=atlas_face,
            scene_image_url=scene_url,
            reference_video_url=video_ref_url or None,
            extra_reference_urls=extra_ref_urls or None,
        )
        details["fallback_attempts"].append(
            {"provider": "atlas", "status": "succeeded", "phase": phase}
        )
        return _apply_atlas_success(atlas_result, phase=phase)

    def _try_replicate(*, phase: str) -> dict[str, Any] | None:
        _pipeline_log(log, "seedance", f"provider=replicate phase={phase}")
        pred = replicate_run(
            SEEDANCE_FAST_MODEL,
            replicate_inputs,
            poll=5,
            timeout_seconds=timeout_seconds,
        )
        out = pred.get("output")
        video_url = out if isinstance(out, str) else (out[0] if out else "")
        if not video_url:
            raise RuntimeError(f"Seedance returned no output: {pred}")
        tag = "fallback" if phase != "primary" else "succeeded"
        print(
            f"[seedance] provider=replicate phase={phase}"
            f" prediction_id={pred.get('id')}"
        )
        details["fallback_attempts"].append(
            {"provider": "replicate", "status": "succeeded", "phase": phase}
        )
        details.update({
            "provider": "replicate",
            "fallback_used": phase != "primary",
            "output_url": video_url,
            "seedance_prediction_id": pred.get("id"),
            "seedance_prediction_get_url": (pred.get("urls") or {}).get("get"),
            "seedance_status": tag,
            "seedance_error": pred.get("error"),
        })
        return details

    def _try_poyo(*, phase: str) -> dict[str, Any] | None:
        poyo_result = _poyo_i2v(
            image_url=image_url,
            prompt=prompt,
            duration=duration,
            aspect=aspect,
            timeout_seconds=timeout_seconds,
            source_image_path=source_image_path,
            resolution=resolution,
            generate_audio=generate_audio,
        )
        print(
            f"[seedance] provider=poyo phase={phase}"
            f" model={poyo_result.get('model')}"
            f" task_id={poyo_result.get('task_id')}"
        )
        details["fallback_attempts"].append(
            {"provider": "poyo", "status": "succeeded", "phase": phase}
        )
        details.update({
            "provider": "poyo",
            "fallback_used": phase != "primary",
            "output_url": poyo_result.get("output_url"),
            "poyo_task_id": poyo_result.get("task_id"),
            "poyo_model": poyo_result.get("model"),
            "poyo_input_image_url": poyo_result.get("input_image_url"),
            "seedance_status": "fallback" if phase != "primary" else "succeeded",
        })
        return details

    if primary == "atlas":
        try:
            return _try_atlas(phase="primary")
        except Exception as e:
            err = str(e)
            details["primary_error"] = err
            _pipeline_log(
                log,
                "seedance",
                f"provider=atlas phase=primary failed: {err[:300]}",
            )
            if not _seedance_failure_is_fallback_eligible(err):
                raise
            details["fallback_reason"] = "eligible_seedance_failure"
    elif primary == "replicate":
        try:
            return _try_replicate(phase="primary")
        except Exception as e:
            err = str(e)
            details["primary_error"] = err
            _pipeline_log(
                log,
                "seedance",
                f"provider=replicate phase=primary failed: {err[:300]}",
            )
            if not _seedance_failure_is_fallback_eligible(err):
                raise
            details["fallback_reason"] = "eligible_seedance_failure"
    else:
        details["fallback_reason"] = "forced_by_env"
        _pipeline_log(log, "seedance", "primary skipped (SEEDANCE_FORCE_FALLBACK)")

    fallback_errors: list[str] = []
    tried = {primary} if primary else set()
    for provider in _seedance_fallback_chain():
        if provider in tried:
            continue
        tried.add(provider)
        _pipeline_log(log, "seedance", f"provider={provider} phase=fallback")
        try:
            if provider == "atlas":
                return _try_atlas(phase="fallback")
            if provider == "poyo":
                return _try_poyo(phase="fallback")
            if provider == "replicate":
                return _try_replicate(phase="fallback")
        except Exception as provider_error:
            err = str(provider_error)
            fallback_errors.append(f"{provider}: {err}")
            details["fallback_attempts"].append(
                {"provider": provider, "status": "failed", "error": err}
            )
            fail_msg = f"provider={provider} failed: {err[:400]}"
            print(f"[seedance fallback] {fail_msg}")
            _pipeline_log(log, "seedance", fail_msg)
            if provider == "atlas" and log:
                log("animate", f"Atlas failed: {err[:500]}")
            continue
    raise RuntimeError(
        "Seedance fallback providers failed. " + " | ".join(fallback_errors)
    )


def kling_i2v(start_img: Path, end_img: Path, prompt: str, out_path: Path,
              negative: str = "blurry, distorted face, extra fingers, deformed",
              duration: int = 5, aspect: str = "9:16",
              timeout_seconds: int = 900) -> Path:
    pred = replicate_run(KLING_MODEL, {
        "prompt": prompt,
        "negative_prompt": negative,
        "start_image": _data_uri(start_img),
        "end_image": _data_uri(end_img),
        "duration": duration,
        "aspect_ratio": aspect,
    }, timeout_seconds=timeout_seconds)
    out = pred["output"]
    video_url = out if isinstance(out, str) else out[0]
    r = requests.get(video_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


def kling_v3_i2v(start_img: Path, prompt: str, out_path: Path,
                 duration: int = 5, aspect: str = "9:16",
                 generate_audio: bool = False,
                 negative: str = "blurry, distorted face, extra fingers",
                 timeout_seconds: int = 900) -> Path:
    """Animate a still image with Kling 3.0 (native audio, up to 15s).

    Supports multi-shot via multi_prompt JSON array in prompt.
    Put dialogue in quotes in prompt for native lip sync.
    """
    inputs: dict[str, Any] = {
        "prompt": prompt,
        "negative_prompt": negative,
        "start_image": _data_uri(start_img),
        "duration": duration,
        "aspect_ratio": aspect,
        "generate_audio": generate_audio,
    }
    pred = _replicate_run_model(KLING_V3_MODEL, inputs,
                                timeout_seconds=timeout_seconds)
    out = pred.get("output")
    if not out:
        raise RuntimeError("Kling 3.0: no output in response")
    video_url = out if isinstance(out, str) else out[0]
    r = requests.get(video_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


def seedance_r2v(image_path: Path | str, prompt: str, out_path: Path,
                 duration: int = 5, aspect: str = "9:16",
                 timeout_seconds: int = 600,
                 resolution: str | None = None,
                 generate_audio: bool = True,
                 face_image_path: Path | str | None = None,
                 auto_face_cutout: bool | None = None,
                 reference_video_path: Path | str | None = None,
                 extra_reference_paths: list[Path | str] | None = None,
                 log: Callable | None = None,
                 render_meta: dict[str, Any] | None = None) -> Path:
    """Animate via Seedance 2.0 Fast reference-to-video (Atlas primary, not i2v).

    Atlas payload: reference_images only (no first-frame image field).
    Supports native audio: put dialogue in double quotes in the prompt.
    Supports multimodal refs: use [Image1] in prompt with reference image.
    Optional reference_video_path: prior clip as @video_1 for multi-segment continuity.
    Optional extra_reference_paths: avatar/product refs sent on every clip (deduped vs scene).
    Optional face_image_path: manual face/avatar identity as second reference (Atlas + Replicate).
    When face_image_path is omitted, auto_face_cutout may crop from the scene still (Replicate only).
    """
    source_raw = str(image_path).strip()
    if not source_raw:
        raise ValueError("image_path is required")
    source_image_path: Path | None = None
    if _is_http_url(source_raw):
        image_url = source_raw
        source_image_path = _download_source_image(source_raw, out_path.parent)
    else:
        source_image_path = Path(source_raw).expanduser()
        if not source_image_path.is_absolute():
            source_image_path = source_image_path.resolve()
        if not source_image_path.exists():
            raise FileNotFoundError(f"Seedance source image not found: {source_image_path}")
        image_url = _upload_seedance_reference(source_image_path)

    face_url: str | None = None
    if face_image_path:
        face_raw = str(face_image_path).strip()
        if face_raw:
            if _is_http_url(face_raw):
                face_url = face_raw
            else:
                face_path = Path(face_raw).expanduser()
                if not face_path.is_absolute():
                    face_path = face_path.resolve()
                if not face_path.exists():
                    raise FileNotFoundError(
                        f"Seedance face cutout not found: {face_path}"
                    )
                face_url = _upload_seedance_reference(face_path)

    result = seedance_generate_with_fallback(
        image_url=image_url,
        prompt=prompt,
        duration=duration,
        aspect=aspect,
        source_image_path=source_image_path,
        resolution=resolution,
        generate_audio=generate_audio,
        timeout_seconds=timeout_seconds,
        face_image_url=face_url,
        scene_image_url=image_url,
        auto_face_cutout=auto_face_cutout if face_url is None else False,
        reference_video_path=reference_video_path,
        extra_reference_paths=extra_reference_paths,
        log=log,
    )
    video_url = str(result.get("output_url") or "")
    if not video_url:
        raise RuntimeError(f"Seedance/PoYo returned no output URL: {result}")
    if render_meta is not None:
        render_meta.update({
            "remote_output_url": video_url,
            "provider": result.get("provider"),
            "atlas_prediction_id": result.get("atlas_prediction_id"),
            "atlas_model": result.get("atlas_model"),
            "seedance_prediction_id": result.get("seedance_prediction_id"),
        })
    provider = result.get("provider") or "unknown"
    atlas_model = result.get("atlas_model") or ATLAS_SEEDANCE_FAST_REF2V
    _pipeline_log(
        log,
        "seedance",
        f"scene video ok provider={provider}"
        f" model={atlas_model}"
        f" atlas_id={result.get('atlas_prediction_id')}"
        f" replicate_id={result.get('seedance_prediction_id')}",
    )
    r = requests.get(video_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


# Legacy names — Atlas Seedance is reference-to-video, not image-to-video.
_atlas_seedance_i2v = _atlas_seedance_r2v
seedance_i2v = seedance_r2v


# ---------------------------------------------------------------------------
# Atlas Cloud API helpers (Wan unrestricted + cheaper Seedance)
# ---------------------------------------------------------------------------


def seedance_primary_provider() -> str | None:
    """Atlas when API key is set; otherwise Replicate."""
    return _seedance_primary_provider()


def _upload_to_atlas(path: Path) -> str:
    """Upload a file to Atlas Cloud storage, return the download URL."""
    if not _byok.get("ATLASCLOUD_API_KEY"):
        raise RuntimeError("ATLASCLOUD_API_KEY not set")
    try:
        import storage as st

        supabase_url = st.public_url_for_local_file(Path(path))
        if supabase_url and st.is_http_url(supabase_url):
            logger.info(
                "atlas.reference.supabase",
                extra={
                    "event": "atlas.reference.supabase",
                    "path": str(path),
                    "url": supabase_url[:120],
                },
            )
            return supabase_url
    except Exception as exc:
        logger.warning("atlas.reference.supabase_skip path=%s err=%s", path, str(exc)[:200])
    mime, _ = mimetypes.guess_type(str(path))
    if not mime:
        mime = "video/mp4" if path.suffix.lower() in (".mp4", ".mov", ".webm") else "image/png"
    with open(path, "rb") as fh:
        resp = requests.post(
            f"{ATLASCLOUD_BASE}/model/uploadMedia",
            headers={"Authorization": f"Bearer {_byok.get("ATLASCLOUD_API_KEY")}"},
            files={"file": (path.name, fh, mime)},
            timeout=120,
        )
    resp.raise_for_status()
    public_url = _normalize_atlas_media_url(
        _atlas_media_url_from_upload_response(resp.json())
    )
    if not _is_http_url(public_url):
        raise RuntimeError(
            f"Atlas upload returned non-http URL for {path.name}: {public_url}"
        )
    return public_url


def _atlas_run_model(model: str, inputs: dict,
                     poll: int = 5, timeout_seconds: int = 600) -> dict:
    """Submit a generation request to Atlas Cloud and poll until done.

    Returns the full prediction response dict.
    """
    if not _byok.get("ATLASCLOUD_API_KEY"):
        raise RuntimeError("ATLASCLOUD_API_KEY not set")
    headers = {
        "Authorization": f"Bearer {_byok.get("ATLASCLOUD_API_KEY")}",
        "Content-Type": "application/json",
    }
    sanitized = _atlas_sanitize_generate_inputs(inputs)
    for key in ("reference_images", "reference_videos", "reference_audios"):
        vals = sanitized.get(key)
        if not isinstance(vals, list):
            continue
        for item in vals:
            if isinstance(item, str) and not _is_http_url(item):
                logger.warning(
                    "atlas.generate.non_http_reference",
                    extra={
                        "event": "atlas.generate.non_http_reference",
                        "field": key,
                        "url": item,
                        "atlas_model": model,
                    },
                )
    body: dict[str, Any] = {"model": model, **sanitized}
    logger.info(
        "atlas.generate.request",
        extra={
            "event": "atlas.generate.request",
            "atlas_model": model,
            "reference_images": sanitized.get("reference_images"),
            "has_image": bool(sanitized.get("image") or sanitized.get("image_url")),
        },
    )
    r = requests.post(f"{ATLASCLOUD_BASE}/model/generateVideo",
                      headers=headers, json=body, timeout=120)
    if not r.ok:
        body_snip = (r.text or "")[:800]
        logger.error(
            "atlas.generate.error",
            extra={
                "event": "atlas.generate.error",
                "atlas_model": model,
                "http_status": r.status_code,
                "response_body": body_snip,
                "reference_images": sanitized.get("reference_images"),
            },
        )
    r.raise_for_status()
    resp = r.json()
    data = resp.get("data", resp)
    poll_url = data.get("urls", {}).get("get")
    pred_id = data.get("id")
    logger.info(
        "atlas.generate.submitted",
        extra={
            "event": "atlas.generate.submitted",
            "atlas_model": model,
            "atlas_prediction_id": pred_id,
        },
    )
    if not poll_url and not pred_id:
        raise RuntimeError(f"Atlas Cloud: no prediction ID in response: {resp}")
    if not poll_url:
        poll_url = f"{ATLASCLOUD_BASE}/model/prediction/{pred_id}"
    deadline = time.time() + timeout_seconds
    while True:
        if time.time() > deadline:
            raise TimeoutError(f"Atlas Cloud {model} >{timeout_seconds}s")
        time.sleep(poll)
        r = requests.get(
            poll_url,
            headers={"Authorization": f"Bearer {_byok.get("ATLASCLOUD_API_KEY")}"},
            timeout=30,
        )
        if r.status_code == 404:
            continue
        try:
            result = r.json()
        except Exception:
            if r.status_code >= 500:
                continue
            r.raise_for_status()
            continue
        data = result.get("data", result)
        status = data.get("status", "")
        elapsed = int(time.time() - (deadline - timeout_seconds))
        print(f"    [atlas poll {elapsed}s] status={status} http={r.status_code}")
        if status in ("completed", "succeeded"):
            return data
        if status in ("failed", "timeout"):
            err_detail = data.get("error") or data.get("message") or data
            pred_id = data.get("id") or pred_id
            raise RuntimeError(
                f"Atlas Cloud {model} {status} (prediction_id={pred_id}): {err_detail}")
    return data


def atlas_prediction_output_url(prediction_id: str) -> str | None:
    """Fetch outputs[0] for a completed Atlas prediction (episode recovery)."""
    pid = (prediction_id or "").strip()
    if not pid or not _byok.get("ATLASCLOUD_API_KEY"):
        return None
    r = requests.get(
        f"{ATLASCLOUD_BASE}/model/prediction/{pid}",
        headers={"Authorization": f"Bearer {_byok.get("ATLASCLOUD_API_KEY")}"},
        timeout=30,
    )
    if r.status_code == 404:
        return None
    r.raise_for_status()
    result = r.json()
    data = result.get("data", result)
    status = (data.get("status") or "").lower()
    if status not in ("completed", "succeeded"):
        return None
    url = _atlas_video_url_from_response(data)
    return url or None


def atlas_wan_i2v(image_path: Path, prompt: str, out_path: Path,
                  model: str = ATLAS_WAN_TURBO_SPICY,
                  duration: int = 5,
                  timeout_seconds: int = 600) -> Path:
    """Generate video from image using Atlas Cloud Wan models.

    No face filter â€” use any image directly.
    Default: Wan 2.2 Turbo Spicy ($0.02/sec, fastest + cheapest).
    """
    image_url = _upload_to_atlas(image_path)
    inputs: dict[str, Any] = {
        "prompt": prompt,
        "image": image_url,
        "duration": duration,
    }
    data = _atlas_run_model(model, inputs, timeout_seconds=timeout_seconds)
    video_url = _atlas_video_url_from_response(data)
    if not video_url:
        raise RuntimeError(f"Atlas Cloud: no output in response: {data}")
    r = requests.get(video_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


def _upload_to_replicate(path: Path) -> str:
    """Upload a file to Replicate's files API, return the GET URL."""
    if not _byok.get("REPLICATE_API_TOKEN"):
        raise RuntimeError("REPLICATE_API_TOKEN not set")
    resp = requests.post(
        f"{REPLICATE_BASE}/files",
        headers={"Authorization": f"Token {_byok.get("REPLICATE_API_TOKEN")}"},
        files={"content": (path.name, path.read_bytes())},
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["urls"]["get"]


def _ensure_lipsync_resolution(video_path: Path) -> Path:
    """Downscale video to 1080Ã—1920 max if needed (Kling Lip Sync limit)."""
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams",
         str(video_path)],
        capture_output=True, text=True)
    streams = _json.loads(probe.stdout).get("streams", [])
    if not streams:
        return video_path
    w, h = int(streams[0]["width"]), int(streams[0]["height"])
    if w <= 1920 and h <= 1920:
        return video_path
    scaled = video_path.with_suffix(".lipsync_in.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video_path),
         "-vf", "scale='min(1080,iw)':'min(1920,ih)':force_original_aspect_ratio=decrease",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18",
         str(scaled)],
        capture_output=True, check=True)
    return scaled


def kling_lip_sync(video_path: Path, audio_path: Path, out_path: Path,
                   timeout_seconds: int = 600) -> Path:
    """Apply Kling Lip Sync: overlay mouth movement onto video using audio.

    Takes an existing video clip + character VO audio and returns a new video
    where the character's lips move in sync with the audio.
    """
    video_path = _ensure_lipsync_resolution(video_path)
    video_url = _upload_to_replicate(video_path)
    audio_url = _upload_to_replicate(audio_path)

    pred = replicate_run(KLING_LIP_SYNC_MODEL, {
        "video_url": video_url,
        "audio_file": audio_url,
    }, poll=5, timeout_seconds=timeout_seconds)

    out = pred["output"]
    vid_url = out if isinstance(out, str) else out[0]
    r = requests.get(vid_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


# ---------------------------------------------------------------------------
# ElevenLabs TTS
# ---------------------------------------------------------------------------

def elevenlabs_tts(text: str, out_path: Path,
                   voice_id: str = DEFAULT_VOICE_ID,
                   stability: float = 0.50,
                   similarity_boost: float = 0.75,
                   style: float = 0.45) -> Path:
    """Generate speech via ElevenLabs.

    style: 0.0 = flat monotone, 1.0 = maximum expressiveness.
    Default 0.45 gives natural dramatic delivery without over-acting.
    """
    if not _byok.get("ELEVENLABS_API_KEY"):
        raise RuntimeError("ELEVENLABS_API_KEY not set")
    url = f"{ELEVENLABS_BASE}/text-to-speech/{voice_id}"
    headers = {"xi-api-key": _byok.get("ELEVENLABS_API_KEY"), "Content-Type": "application/json"}
    body = {
        "text": text, "model_id": ELEVENLABS_MODEL,
        "voice_settings": {"stability": stability,
                           "similarity_boost": similarity_boost,
                           "style": style,
                           "use_speaker_boost": True},
    }
    r = requests.post(url, headers=headers, json=body, timeout=120)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(r.content)
    return out_path


# ---------------------------------------------------------------------------
# Fish Audio TTS  (10x cheaper than ElevenLabs, comparable quality)
# ---------------------------------------------------------------------------

def fish_audio_tts(text: str, out_path: Path,
                   voice_id: str = "",
                   ) -> Path:
    """Generate speech via Fish Audio S2.

    voice_id = Fish Audio model/reference ID.  If empty, uses their default
    English narrator voice.  $0.015 per 1K chars vs ElevenLabs $0.15.
    """
    if not _byok.get("FISH_AUDIO_API_KEY"):
        raise RuntimeError("FISH_AUDIO_API_KEY not set")
    url = f"{FISH_AUDIO_BASE}/v1/tts"
    headers = {
        "Authorization": f"Bearer {_byok.get("FISH_AUDIO_API_KEY")}",
        "Content-Type": "application/json",
    }
    body: dict = {
        "text": text,
        "format": "mp3",
        "mp3_bitrate": 128,
        "latency": "normal",
    }
    if voice_id:
        body["reference_id"] = voice_id
    r = requests.post(url, headers=headers, json=body, timeout=120)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(r.content)
    return out_path


# ---------------------------------------------------------------------------
# Unified TTS dispatcher
# ---------------------------------------------------------------------------

def tts_generate(text: str, out_path: Path,
                 voice_id: str = DEFAULT_VOICE_ID,
                 provider: str = "elevenlabs",
                 style: float = 0.45) -> Path:
    """Route TTS to the configured provider."""
    if provider == "fish_audio" and _byok.get("FISH_AUDIO_API_KEY"):
        return fish_audio_tts(text, out_path, voice_id=voice_id)
    # Default: ElevenLabs
    return elevenlabs_tts(text, out_path, voice_id=voice_id, style=style)


# ---------------------------------------------------------------------------
# Stitch
# ---------------------------------------------------------------------------

def concat_clips(clips: list[Path], out: Path, *, keep_audio: bool = False) -> Path:
    work = out.parent / "_tmp"
    work.mkdir(parents=True, exist_ok=True)
    list_file = work / "concat.txt"
    list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in clips))
    cmd = ["-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy"]
    if not keep_audio:
        cmd.append("-an")
    cmd.append(str(out))
    _run_ffmpeg(cmd, "concat clips")
    return out


def normalize_portrait_video(
    src: Path,
    out: Path,
    *,
    width: int = 720,
    height: int = 1280,
    keep_audio: bool = True,
) -> Path:
    """Scale/pad to vertical 9:16 (UGC/TikTok)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    )
    cmd = [
        "-i", str(src),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
        "-vf", vf,
    ]
    if keep_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.append("-an")
    cmd.append(str(out))
    _run_ffmpeg(cmd, "normalize portrait")
    return out


def mux_audio_over_video(silent_video: Path, vo: Path, out: Path) -> Path:
    _run_ffmpeg(["-i", str(silent_video), "-i", str(vo),
                 "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                 "-shortest", str(out)], "audio mux")
    return out


def _gen_gap(out_path: Path, duration_s: float = 0.35) -> Path:
    """Generate a short silence mp3 for inter-line / inter-scene gaps."""
    _run_ffmpeg([
        "-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=44100",
        "-t", str(duration_s), "-c:a", "libmp3lame", "-b:a", "64k",
        str(out_path),
    ], f"gap {duration_s}s")
    return out_path


def concat_audios(audios: list[Path], out: Path, gap_s: float = 0.0) -> Path:
    """Concat audio files with optional silence gaps between segments.

    Re-encodes to ensure uniform format (required when mixing TTS outputs
    with generated silence gaps).
    """
    if not audios:
        return out
    work = out.parent / "_aud_tmp"
    work.mkdir(parents=True, exist_ok=True)

    segments: list[Path] = []
    gap_path: Path | None = None
    if gap_s > 0:
        gap_path = work / f"gap_{int(gap_s * 1000)}ms.mp3"
        if not gap_path.exists():
            _gen_gap(gap_path, gap_s)

    for i, a in enumerate(audios):
        segments.append(a)
        if gap_path and i < len(audios) - 1:
            segments.append(gap_path)

    list_file = work / "list.txt"
    list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in segments))
    _run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(list_file),
                 "-ar", "44100", "-ac", "1",
                 "-c:a", "libmp3lame", "-b:a", "192k",
                 str(out)], "concat audio")
    return out


def _normalize_audio(in_path: Path, out_path: Path) -> Path:
    """Loudness normalize to -16 LUFS (optimized for mobile speakers)."""
    try:
        _run_ffmpeg([
            "-i", str(in_path),
            "-af", "loudnorm=I=-16:LRA=11:TP=-1.5",
            "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "192k",
            str(out_path),
        ], "normalize audio")
    except RuntimeError:
        _shutil.copy(str(in_path), str(out_path))
    return out_path


# ---------------------------------------------------------------------------
# Cancellation helper
# ---------------------------------------------------------------------------

def _check_cancel(cancel_flag: Callable[[], bool] | None):
    if cancel_flag and cancel_flag():
        raise Cancelled("user cancelled")


# ---------------------------------------------------------------------------
# Multi-character helpers
# ---------------------------------------------------------------------------

def composite_reference_images(paths: list, out_path, target_h: int = 1024):
    """Paste character reference images side-by-side on a dark canvas."""
    out_path = Path(out_path)
    if not _PIL_OK:
        _shutil.copy(str(paths[0]), str(out_path))
        return out_path
    imgs = []
    for p in paths:
        img = _PILImage.open(p).convert("RGB")
        ratio = target_h / img.height
        imgs.append(img.resize((int(img.width * ratio), target_h), _PILImage.LANCZOS))
    total_w = sum(i.width for i in imgs)
    canvas = _PILImage.new("RGB", (total_w, target_h), (20, 20, 20))
    x = 0
    for img in imgs:
        canvas.paste(img, (x, 0))
        x += img.width
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out_path), "JPEG", quality=92)
    return out_path


def _resolve_scene_ref(sc: dict, ep_dir: Path, i: int,
                       characters_lookup) -> "Path | None":
    """Return the best reference image for a scene (single or composite)."""
    explicit = sc.get("reference_image")
    if explicit and Path(explicit).exists():
        return Path(explicit)
    char_ids = sc.get("character_ids") or (
        [sc["character_id"]] if sc.get("character_id") else []
    )
    ref_paths = []
    for cid in char_ids:
        if not characters_lookup:
            continue
        ch = characters_lookup(int(cid))
        if ch:
            rp = ch.get("reference_image_path")
            if rp and Path(rp).exists():
                ref_paths.append(Path(rp))
    if not ref_paths:
        return None
    if len(ref_paths) == 1:
        return ref_paths[0]
    out = ep_dir / f"s{i:02d}_composite_ref.jpg"
    if not out.exists():
        composite_reference_images(ref_paths, out)
    return out


def _silence(out_path: Path, duration: int = 5) -> None:
    """Generate a silent MP3 of the given duration via ffmpeg."""
    _run_ffmpeg([
        "-f", "lavfi", "-i",
        "anullsrc=channel_layout=mono:sample_rate=44100",
        "-t", str(duration), "-c:a", "libmp3lame", "-q:a", "9",
        str(out_path),
    ], f"silence {out_path.name}")


# ---------------------------------------------------------------------------
# Virality Scorer (Higgsfield brain_activity â€” free, 0 credits)
# ---------------------------------------------------------------------------

def _run_virality_scorer(video_path: Path, ep_dir: Path) -> dict | None:
    """Run Higgsfield brain_activity on the final video. Returns scores dict or None."""
    import shutil
    hf_bin = shutil.which("higgsfield") or shutil.which("hf")
    if not hf_bin:
        return None

    report_path = ep_dir / "virality_report.json"

    create = subprocess.run(
        [hf_bin, "generate", "create", "brain_activity",
         "--video", str(video_path), "--json"],
        capture_output=True, text=True, timeout=120)
    if create.returncode != 0:
        raise RuntimeError(f"higgsfield create exit {create.returncode}: {create.stderr[:200]}")

    raw_create = create.stdout.strip()
    try:
        create_data = _json.loads(raw_create)
        if isinstance(create_data, list):
            job_id = create_data[0]
        elif isinstance(create_data, dict):
            job_id = create_data.get("id") or create_data.get("job_id")
        else:
            job_id = str(create_data)
    except (ValueError, _json.JSONDecodeError):
        job_id = raw_create.splitlines()[-1].strip()

    if not job_id:
        raise RuntimeError("higgsfield returned no job ID")

    wait = subprocess.run(
        [hf_bin, "generate", "wait", str(job_id),
         "--timeout", "5m", "--quiet", "--json"],
        capture_output=True, text=True, timeout=360)
    if wait.returncode != 0:
        raise RuntimeError(f"higgsfield wait exit {wait.returncode}: {wait.stderr[:200]}")

    raw = wait.stdout.strip()
    data = None
    try:
        data = _json.loads(raw)
    except (ValueError, _json.JSONDecodeError):
        for line in raw.splitlines():
            line = line.strip()
            if line.startswith("{"):
                data = _json.loads(line)
                break
    if not data:
        raise RuntimeError(f"Could not parse higgsfield output: {raw[:300]}")

    params = data.get("params", {}) if isinstance(data, dict) else {}
    analysis = params.get("analysis", {})
    summary = analysis.get("summary", {})

    scores = {
        "hook_strength": summary.get("peak_score"),
        "peak_attention_sec": summary.get("peak_second"),
        "sustain_score": summary.get("sustain_score"),
        "overall_score": summary.get("overall_score"),
        "distraction_risk": round(1.0 - summary["sustain_score"], 3) if summary.get("sustain_score") else None,
        "raw": data,
    }
    try:
        from virality_scoring.verdict import normalize_higgsfield_overall
        scores["overall_score"] = normalize_higgsfield_overall(scores.get("overall_score"))
    except ImportError:
        pass
    report_path.write_text(_json.dumps(scores, indent=2), encoding="utf-8")
    return scores


# ---------------------------------------------------------------------------
# Virality Feedback Analysis
# ---------------------------------------------------------------------------

VIRALITY_REGION_FIXES = {
    "visual_occipital": "more dramatic camera movement, close-up, expression change",
    "auditory_temporal": "stronger voice delivery, add dramatic pause",
    "language_frontotemporal": "sharper dialogue, add surprise or conflict",
    "frontoparietal_attention": "faster pacing, unexpected visual element",
    "default_mode": "add motion or conflict to keep viewer engaged",
}

VIRALITY_MIN_SCORE_DEFAULT = 0


def _analyze_virality_per_scene(
    virality: dict, scene_durations: list[float], log: Callable
) -> list[dict]:
    """Map per-second attention scores to scenes. Returns per-scene analysis."""
    raw = virality.get("raw", {})
    params = raw.get("params", {}) if isinstance(raw, dict) else {}
    analysis = params.get("analysis", {})
    frame_scores = analysis.get("global_scores_by_frame", [])
    timeline = analysis.get("timeline", {})
    time_secs = timeline.get("time_seconds", [])
    regions = {r["id"]: r for r in analysis.get("regions", [])}

    if not frame_scores or not scene_durations:
        return []

    scene_analyses = []
    cum_time = 0.0
    for i, dur in enumerate(scene_durations):
        scene_start = cum_time
        scene_end = cum_time + dur
        cum_time = scene_end

        frame_indices = [
            fi for fi, t in enumerate(time_secs)
            if scene_start <= t < scene_end
        ]
        if not frame_indices:
            scene_analyses.append({
                "scene": i + 1, "avg_score": None, "diagnosis": "no data",
                "weak_regions": [], "suggestion": ""})
            continue

        scene_scores = [frame_scores[fi] for fi in frame_indices]
        avg = sum(scene_scores) / len(scene_scores)

        weak_regions = []
        for rid, region in regions.items():
            vals = region.get("values_by_frame", [])
            r_scores = [vals[fi] for fi in frame_indices if fi < len(vals)]
            if not r_scores:
                continue
            r_avg = sum(r_scores) / len(r_scores)
            is_lower_better = region.get("lower_better", False)
            if is_lower_better:
                if r_avg > 0.6:
                    weak_regions.append((rid, r_avg, "high (viewer zoning out)"))
            else:
                if r_avg < 0.5:
                    weak_regions.append((rid, r_avg, "low"))

        suggestions = [VIRALITY_REGION_FIXES.get(wr[0], "") for wr in weak_regions]
        diagnosis = "strong" if avg >= 0.55 else "decent" if avg >= 0.45 else "weak"

        scene_analyses.append({
            "scene": i + 1,
            "avg_score": round(avg, 3),
            "diagnosis": diagnosis,
            "weak_regions": [(r, round(s, 3), note) for r, s, note in weak_regions],
            "suggestion": "; ".join(s for s in suggestions if s),
        })

    for sa in scene_analyses:
        if sa["avg_score"] is not None:
            log("virality", (
                f"  scene {sa['scene']}: {sa['avg_score']:.3f} "
                f"({sa['diagnosis']})"
                f"{' â€” ' + sa['suggestion'] if sa['suggestion'] else ''}"))

    return scene_analyses


def _invalidate_scene_downstream(ep_dir: Path, scene_idx: int) -> None:
    """Delete a scene's video clip + all downstream files to force regeneration."""
    i = scene_idx
    for pattern in [
        f"s{i:02d}.mp4", f"s{i:02d}_v*.mp4", f"s{i:02d}_lip.mp4",
        f"s{i:02d}.lipsync_in.mp4",
    ]:
        for f in ep_dir.glob(pattern):
            f.unlink(missing_ok=True)
    for name in ["concat_silent.mp4", "stitched.mp4", "with_music.mp4",
                  "final.mp4", "virality_report.json"]:
        (ep_dir / name).unlink(missing_ok=True)


def _enhance_motion_prompt(original: str, suggestion: str) -> str:
    """Add virality-boosting motion cues to an existing prompt."""
    if not suggestion:
        return original
    boost = suggestion.split(";")[0].strip()
    if boost.lower() in original.lower():
        return original
    return f"{original}, {boost}"


# ---------------------------------------------------------------------------
# Hybrid Mode â€” rapid-cut stills + selective i2v + character VO + word subs
# Replicates @lillemon3.5 format: mix of static image cuts and animated clips
# ---------------------------------------------------------------------------

# Ken Burns effect presets (ffmpeg zoompan filter strings)
# Each produces a 2-3s clip from a still image at 30fps, 720x1280 output
_KB_EFFECTS = [
    # Slow zoom in (center)
    "zoompan=z='min(zoom+0.0015,1.4)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=720x1280:fps=30",
    # Slow zoom out
    "zoompan=z='if(eq(on,1),1.4,max(zoom-0.0015,1.0))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=720x1280:fps=30",
    # Pan left to right + slight zoom
    "zoompan=z='min(zoom+0.0008,1.2)':x='if(eq(on,1),0,min(x+2,iw-iw/zoom))':y='ih/2-(ih/zoom/2)':d={frames}:s=720x1280:fps=30",
    # Pan right to left + slight zoom
    "zoompan=z='min(zoom+0.0008,1.2)':x='if(eq(on,1),iw,max(x-2,0))':y='ih/2-(ih/zoom/2)':d={frames}:s=720x1280:fps=30",
    # Zoom into upper third (face area)
    "zoompan=z='min(zoom+0.002,1.5)':x='iw/2-(iw/zoom/2)':y='ih/4-(ih/zoom/4)':d={frames}:s=720x1280:fps=30",
    # Slow push in bottom third
    "zoompan=z='min(zoom+0.0012,1.3)':x='iw/2-(iw/zoom/2)':y='ih*0.6-(ih/zoom*0.6)':d={frames}:s=720x1280:fps=30",
]


def _apply_ken_burns(image_path: Path, out_path: Path,
                     duration_s: float = 2.5) -> Path:
    """Apply a random Ken Burns zoom/pan effect to a still image."""
    frames = int(duration_s * 30)
    effect = _random.choice(_KB_EFFECTS).format(frames=frames)
    _run_ffmpeg([
        "-loop", "1", "-i", str(image_path),
        "-vf", effect,
        "-t", str(duration_s),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-r", "30",
        str(out_path),
    ], f"ken burns {out_path.name}")
    return out_path


def _get_audio_duration(path: Path) -> float:
    """Get duration of an audio file in seconds via ffprobe."""
    import subprocess, json
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_format", str(path)],
        capture_output=True, text=True,
    )
    info = json.loads(result.stdout)
    return float(info.get("format", {}).get("duration", 0))


def build_episode_hybrid(
    config: dict, out_dir: Path,
    characters_lookup=None,
    log: Callable = lambda *a: None,
    cost: Callable = lambda *a: None,
    cancel_flag=None,
    tts_provider: str = "elevenlabs",
    music_volume: float = 0.20,
    burn_subtitles: bool = True,
    video_model: str = "kling-v3",
) -> Path:
    """Hybrid pipeline: i2v with native audio for every scene.

    Replicates @lillemon3.5 / Fruit Love Island format:
    - 1 start-frame image per scene (Flux Kontext)
    - Kling 3.0 i2v with generate_audio=True for EVERY scene
    - Characters talk via dialogue in quotes in the prompt
    - Native lip sync + audio generated by Kling in one pass
    - No separate TTS â€” Kling does audio natively
    - Stitch clips â†’ add subtitles â†’ add music bed

    Scene config:
      image_prompt: str  â€” prompt for the start frame image
      motion_prompt: str â€” prompt for Kling i2v (include dialogue in quotes)
      duration: int      â€” clip length in seconds (5-10)
    """
    ep_dir = out_dir / config.get("slug", "episode")
    ep_dir.mkdir(parents=True, exist_ok=True)
    scenes = config["scenes"]

    def _ck(flag):
        if flag and callable(flag) and flag():
            raise Cancelled()
        if flag and hasattr(flag, "is_set") and flag.is_set():
            raise Cancelled()

    # â”€â”€ 1. IMAGES â€” 1 start frame per scene â”€â”€
    log("images", "running")
    replicate_count = 0
    flux_count = 0
    openai_count = 0
    chatgpt_count = 0
    default_source = _normalize_image_source(
        config.get("image_source") or os.environ.get("SEEDANCE_SOURCE_IMAGE_SOURCE"),
        default="flux",
    )
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        img_path = ep_dir / f"s{si:02d}.png"
        if not img_path.exists():
            prompt = sc.get("image_prompt", sc.get("start_prompt", ""))
            ref = _resolve_scene_ref(sc, ep_dir, si, characters_lookup)
            src = _normalize_image_source(sc.get("image_source"), default=default_source)
            src = _effective_image_source(src, log=log)
            log("images", f"scene {si}/{len(scenes)}")
            try:
                if src == "replicate":
                    try:
                        replicate_gpt_image(prompt, img_path, ref)
                        replicate_count += 1
                    except RuntimeError as e:
                        if "flagged as sensitive" in str(e) or "E005" in str(e):
                            log("images", "GPT Image 2 blocked, fallback Flux")
                            flux_kontext_image(prompt, img_path, ref)
                            flux_count += 1
                        else:
                            raise
                elif src == "openai":
                    gpt_image(prompt, img_path, ref)
                    openai_count += 1
                elif src == "chatgpt":
                    chatgpt_generate_image(prompt, img_path, reference_image=ref)
                    chatgpt_count += 1
                else:
                    flux_kontext_image(prompt, img_path, ref)
                    flux_count += 1
            except Exception as e:
                log("images", f"ERR s{si}: {e}")
    if replicate_count:
        cost("replicate", "gpt-image-2", replicate_count, "images",
             replicate_count * PRICE_GPT_IMAGE)
    if flux_count:
        cost("replicate", "flux-kontext", flux_count, "images",
             flux_count * PRICE_FLUX_KONTEXT)
    if openai_count:
        cost("openai", "gpt-image-1", openai_count, "images",
             openai_count * PRICE_GPT_IMAGE)
    if chatgpt_count:
        cost("chatgpt", "playwright", chatgpt_count, "images", 0.0)
    log("images", (
        "done â€” "
        f"gpt2={replicate_count} flux={flux_count} "
        f"openai={openai_count} chatgpt={chatgpt_count}"
    ))

    # â”€â”€ 2. ANIMATE â€” i2v with native audio for EVERY scene â”€â”€
    use_model = _resolve_video_model(config, default=video_model)
    config["video_model"] = use_model
    log("animate", f"running ({use_model}, {len(scenes)} scenes)")
    gen_secs = 0
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        vid_path = ep_dir / f"s{si:02d}_vid.mp4"
        img_path = ep_dir / f"s{si:02d}.png"
        if vid_path.exists() or not img_path.exists():
            if vid_path.exists():
                log("animate", f"scene {si} cached")
            continue
        dur = int(sc.get("duration", 5))
        motion = sc.get("motion_prompt", sc.get("start_prompt", ""))
        log("animate", f"scene {si}/{len(scenes)} â†’ {use_model} {dur}s")
        try:
            if use_model == "seedance":
                seedance_r2v(
                    img_path, motion, vid_path,
                    duration=dur, generate_audio=True, log=log,
                )
            else:
                kling_v3_i2v(img_path, motion, vid_path,
                             duration=dur, generate_audio=True)
            gen_secs += dur
        except Exception as e:
            err_msg = str(e).lower()
            if use_model == "seedance" and "copyright" in err_msg:
                log("animate", f"s{si} copyright block â†’ fallback Kling 3.0")
                try:
                    kling_v3_i2v(img_path, motion, vid_path,
                                 duration=dur, generate_audio=True)
                    gen_secs += dur
                except Exception as e2:
                    log("animate", f"ERR s{si} Kling fallback: {e2}, Ken Burns")
                    _apply_ken_burns(img_path, vid_path, duration_s=float(dur))
            else:
                log("animate", f"ERR s{si}: {e}, fallback Ken Burns")
                _apply_ken_burns(img_path, vid_path, duration_s=float(dur))
    if gen_secs:
        price = (PRICE_SEEDANCE_FAST_PER_SEC if use_model == "seedance"
                 else PRICE_KLING_V3_PER_SEC)
        cost("replicate", use_model, gen_secs, "seconds", gen_secs * price)
    log("animate", f"done â€” {len(scenes)} scenes, {gen_secs}s video")

    # â”€â”€ 2.5. TTS DIALOGUE â€” per-character ElevenLabs voices â”€â”€
    tts_mode = config.get("tts_voiceover", False)
    if tts_mode:
        log("tts", "generating dialogue")
        scene_vos: list[Path] = []
        for si, sc in enumerate(scenes, 1):
            vo_path = ep_dir / f"s{si:02d}_vo.mp3"
            if not vo_path.exists():
                dialogue = sc.get("dialogue") or []
                if dialogue:
                    line_paths: list[Path] = []
                    for j, entry in enumerate(dialogue):
                        text = (entry.get("line") or "").strip()
                        if not text:
                            continue
                        line_p = ep_dir / f"s{si:02d}_line{j:02d}.mp3"
                        if not line_p.exists():
                            voice = DEFAULT_VOICE_ID
                            cid = entry.get("character_id")
                            if cid and characters_lookup:
                                ch = characters_lookup(int(cid))
                                if ch and ch.get("voice_id"):
                                    voice = ch["voice_id"]
                            tts_generate(text, line_p, voice_id=voice,
                                         provider=tts_provider)
                        line_paths.append(line_p)
                    if line_paths:
                        if len(line_paths) == 1:
                            _shutil.copy(str(line_paths[0]), str(vo_path))
                        else:
                            concat_audios(line_paths, vo_path, gap_s=0.2)
                    else:
                        _silence(vo_path, int(sc.get("duration", 4)))
                else:
                    # Fallback: single vo_text (narrator style)
                    vo_text = sc.get("vo_text", "")
                    if vo_text:
                        voice = sc.get("voice_id") or config.get("voice_id") or DEFAULT_VOICE_ID
                        tts_generate(vo_text, vo_path, voice_id=voice,
                                     provider=tts_provider)
                    else:
                        _silence(vo_path, int(sc.get("duration", 4)))
            scene_vos.append(vo_path)
        # Concat all scene VOs into one track
        full_vo = ep_dir / "tts_voiceover.mp3"
        if not full_vo.exists():
            concat_audios(scene_vos, full_vo, gap_s=0.15)
        log("tts", "done")

    # â”€â”€ 3. STITCH â€” trim dead space + normalize + concat all clips â”€â”€
    log("stitch", "assembling")
    segments: list[Path] = []
    for si in range(1, len(scenes) + 1):
        _ck(cancel_flag)
        vid_path = ep_dir / f"s{si:02d}_vid.mp4"
        seg_path = ep_dir / f"seg_{si:02d}.mp4"
        if not seg_path.exists() and vid_path.exists():
            # Strip Kling audio if we're using TTS voiceover
            audio_args = (["-an"] if tts_mode
                         else ["-c:a", "aac", "-b:a", "192k", "-ar", "44100"])
            # Trim leading silence (dead space) from Kling clips â€”
            # detect audio start and skip to 50ms before first sound
            trim_args: list[str] = []
            if not tts_mode:
                try:
                    import subprocess as _sp
                    detect = _sp.run([
                        "ffmpeg", "-i", str(vid_path), "-af",
                        "silencedetect=noise=-35dB:d=0.15",
                        "-f", "null", "-"
                    ], capture_output=True, text=True, timeout=30)
                    stderr = detect.stderr
                    # Find first silence_end (= where audio actually starts)
                    import re as _re
                    ends = _re.findall(r"silence_end:\s*([\d.]+)", stderr)
                    if ends and float(ends[0]) > 0.1:
                        start = max(0, float(ends[0]) - 0.05)
                        if start < 1.5:  # Only trim if <1.5s dead space
                            trim_args = ["-ss", f"{start:.3f}"]
                except Exception:
                    pass  # Skip trim on error, use full clip
            _run_ffmpeg([
                *trim_args,
                "-i", str(vid_path),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                "-vf", "scale=720:1280:force_original_aspect_ratio=decrease,"
                       "pad=720:1280:(ow-iw)/2:(oh-ih)/2",
                *audio_args,
                str(seg_path),
            ], f"normalize seg {si}")
        if seg_path.exists():
            segments.append(seg_path)

    stitched = ep_dir / "stitched.mp4"
    if not stitched.exists() and segments:
        concat_file = ep_dir / "seg_concat.txt"
        with open(concat_file, "w") as f:
            for seg in segments:
                f.write(f"file '{seg.resolve()}'\n")
        _run_ffmpeg([
            "-f", "concat", "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy", str(stitched),
        ], "concat segments")
    log("stitch", f"done â€” {len(segments)} clips")

    # â”€â”€ 4. EXTRACT AUDIO â€” for subtitles + music mixing â”€â”€
    extracted_audio = ep_dir / "extracted_vo.mp3"
    if tts_mode:
        # In TTS mode, use the pre-generated TTS voiceover
        tts_vo = ep_dir / "tts_voiceover.mp3"
        if tts_vo.exists():
            _shutil.copy(str(tts_vo), str(extracted_audio))
    elif not extracted_audio.exists() and stitched.exists():
        _run_ffmpeg([
            "-i", str(stitched), "-vn",
            "-c:a", "libmp3lame", "-b:a", "192k",
            str(extracted_audio),
        ], "extract audio")

    # â”€â”€ 5. SUBTITLES â€” word-by-word from extracted audio â”€â”€
    final_path = ep_dir / "final.mp4"
    if not final_path.exists() and burn_subtitles and extracted_audio.exists():
        log("subtitles", "word-by-word burn")
        try:
            words = subs_mod.transcribe_to_words(extracted_audio)
            if words:
                ass_path = ep_dir / "subs_word.ass"
                _build_word_subs_ass(words, ass_path)
                subs_mod.burn_subtitles(stitched, ass_path, final_path)
                log("subtitles", "done")
            else:
                _shutil.copy(str(stitched), str(final_path))
                log("subtitles", "no words detected")
        except Exception as e:
            log("subtitles", f"error: {e}")
            _shutil.copy(str(stitched), str(final_path))
    elif not final_path.exists():
        _shutil.copy(str(stitched), str(final_path))

    # â”€â”€ 6. SFX â€” shutter between cuts, riser before climax â”€â”€
    if final_path.exists() and len(scenes) > 1:
        sfx_out = ep_dir / "final_sfx.mp4"
        if not sfx_out.exists():
            try:
                _add_sfx_at_cuts(final_path, sfx_out, scenes)
                _shutil.move(str(sfx_out), str(final_path))
                log("sfx", "done â€” shutter + riser")
            except Exception as e:
                log("sfx", f"skip: {e}")

    # â”€â”€ 7. MUSIC BED â€” mix under existing audio â”€â”€
    if final_path.exists():
        music_out = ep_dir / "final_music.mp4"
        if not music_out.exists():
            try:
                track = music_mod.pick_track_from_config(config)
                if track and extracted_audio.exists():
                    eff_vol = music_mod.resolve_music_volume(
                        config, final_path, audio_path=extracted_audio,
                        default=music_volume,
                    )
                    music_mod.mix_music_under_vo(
                        final_path, extracted_audio, track,
                        music_out, music_volume=eff_vol)
                    _shutil.move(str(music_out), str(final_path))
                    log("music", f"done â€” {track.name}")
                else:
                    log("music", "skip â€” no tracks in music_library/")
            except Exception as e:
                log("music", f"skip: {e}")

    log("done", str(final_path))
    return final_path


# Keep montage as alias for backward compat
build_episode_montage = build_episode_hybrid

# SFX asset paths
SFX_DIR = Path(__file__).parent / "music_library" / "sfx"
SFX_SHUTTER = SFX_DIR / "shutter.mp3"
SFX_RISER = SFX_DIR / "riser.mp3"


def _add_sfx_at_cuts(video_in: Path, video_out: Path,
                     scenes: list[dict]) -> Path:
    """Overlay shutter SFX at scene transition points + riser before last scene.

    Works with existing video audio (doesn't strip it).
    Calculates cut timestamps from scene durations.
    """
    if not SFX_SHUTTER.exists():
        _shutil.copy(str(video_in), str(video_out))
        return video_out

    # Calculate timestamps where scenes transition
    cut_times: list[float] = []
    t = 0.0
    for sc in scenes[:-1]:
        t += float(sc.get("duration", 5))
        cut_times.append(t)

    if not cut_times:
        _shutil.copy(str(video_in), str(video_out))
        return video_out

    # Build ffmpeg filter: overlay SFX at each cut point
    inputs = ["-i", str(video_in), "-i", str(SFX_SHUTTER)]
    filter_parts = ["[0:a]aformat=sample_fmts=fltp:sample_rates=44100[main]"]

    # Shutter at each cut
    for i, ct in enumerate(cut_times):
        delay_ms = int(ct * 1000)
        filter_parts.append(
            f"[1:a]adelay={delay_ms}|{delay_ms},aformat=sample_fmts=fltp:sample_rates=44100[shutter{i}]"
        )

    # Riser before last scene (1.5s before the last cut)
    riser_idx = None
    if SFX_RISER.exists() and len(cut_times) >= 2:
        inputs.extend(["-i", str(SFX_RISER)])
        riser_time = max(0, cut_times[-1] - 1.5)
        riser_ms = int(riser_time * 1000)
        riser_idx = len(cut_times)
        filter_parts.append(
            f"[2:a]adelay={riser_ms}|{riser_ms},aformat=sample_fmts=fltp:sample_rates=44100[riser]"
        )

    # Mix all together
    mix_inputs = "[main]"
    for i in range(len(cut_times)):
        mix_inputs += f"[shutter{i}]"
    if riser_idx is not None:
        mix_inputs += "[riser]"
    n_inputs = 1 + len(cut_times) + (1 if riser_idx is not None else 0)
    filter_parts.append(f"{mix_inputs}amix=inputs={n_inputs}:duration=first:dropout_transition=0[out]")

    filter_complex = ";".join(filter_parts)
    _run_ffmpeg([
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "0:v", "-map", "[out]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", str(video_out),
    ], "add SFX at cuts")
    return video_out


def build_episode_flashloop(
    config: dict, out_dir: Path,
    characters_lookup=None,
    log: Callable = lambda *a: None,
    cost: Callable = lambda *a: None,
    cancel_flag=None,
    tts_provider: str = "elevenlabs",
    music_volume: float = 0.20,
    video_model: str = "kling-v3",
) -> Path:
    """Flashloop-style pipeline: per-character TTS + i2v + ASS captions + SFX.

    Replicates the exact Flashloop drama workflow:
    1. IMAGES  â€” Flux Kontext keyframe per scene (with character refs)
    2. VIDEO   â€” Kling 3.0 i2v animation (audio stripped, video only)
    3. VOICE   â€” Per-character ElevenLabs TTS dialogue
    4. CAPTION â€” TikTok-style bouncing ASS subtitles (Whisper alignment)
    5. SFX     â€” Shutter between cuts, riser before climax
    6. MUSIC   â€” BGM ducked under voice at music_volume
    7. ASSEMBLY â€” ffmpeg stitch: video(muted) + TTS + captions + SFX + music

    Scene config:
      image_prompt: str        â€” Flux prompt for start frame
      motion_prompt: str       â€” Kling i2v prompt (motion/action only)
      duration: int            â€” clip length (5-10s)
      dialogue: list[dict]     â€” [{"line": str, "character_id": int}, ...]
    """
    ep_dir = out_dir / config.get("slug", "episode")
    ep_dir.mkdir(parents=True, exist_ok=True)
    scenes = config["scenes"]

    def _ck(flag):
        if flag and callable(flag) and flag():
            raise Cancelled()
        if flag and hasattr(flag, "is_set") and flag.is_set():
            raise Cancelled()

    # â”€â”€ 1. IMAGES â€” per-scene keyframes â”€â”€
    log("images", "running")
    flux_count = 0
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        img_path = ep_dir / f"s{si:02d}.png"
        if not img_path.exists():
            prompt = sc.get("image_prompt", "")
            ref = _resolve_scene_ref(sc, ep_dir, si, characters_lookup)
            log("images", f"scene {si}/{len(scenes)}")
            try:
                flux_kontext_image(prompt, img_path, ref)
                flux_count += 1
            except Exception as e:
                log("images", f"ERR s{si}: {e}")
    if flux_count:
        cost("replicate", "flux-kontext", flux_count, "images",
             flux_count * PRICE_FLUX_KONTEXT)
    log("images", f"done â€” {flux_count} generated")

    # â”€â”€ 2. VIDEO â€” animate keyframes (Kling i2v, audio NOT used) â”€â”€
    use_model = _resolve_video_model(config, default=video_model)
    config["video_model"] = use_model
    log("animate", f"running ({use_model}, {len(scenes)} scenes)")
    gen_secs = 0
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        vid_path = ep_dir / f"s{si:02d}_vid.mp4"
        img_path = ep_dir / f"s{si:02d}.png"
        if vid_path.exists() or not img_path.exists():
            continue
        dur = int(sc.get("duration", 8))
        motion = sc.get("motion_prompt", "")
        log("animate", f"scene {si}/{len(scenes)} â†’ {use_model} {dur}s")
        try:
            kling_v3_i2v(img_path, motion, vid_path,
                         duration=dur, generate_audio=True)
            gen_secs += dur
        except Exception as e:
            log("animate", f"ERR s{si}: {e}, fallback Ken Burns")
            _apply_ken_burns(img_path, vid_path, duration_s=float(dur))
    if gen_secs:
        price = PRICE_KLING_V3_PER_SEC
        cost("replicate", use_model, gen_secs, "seconds", gen_secs * price)
    log("animate", f"done â€” {len(scenes)} scenes, {gen_secs}s video")

    # â”€â”€ 3. VOICE â€” per-character ElevenLabs TTS dialogue â”€â”€
    log("voice", "generating per-character dialogue")
    scene_vos: list[Path] = []
    tts_chars = 0
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        vo_path = ep_dir / f"s{si:02d}_vo.mp3"
        if not vo_path.exists():
            dialogue = sc.get("dialogue") or []
            if dialogue:
                line_paths: list[Path] = []
                for j, entry in enumerate(dialogue):
                    text = (entry.get("line") or "").strip()
                    if not text:
                        continue
                    line_p = ep_dir / f"s{si:02d}_line{j:02d}.mp3"
                    if not line_p.exists():
                        voice = DEFAULT_VOICE_ID
                        cid = entry.get("character_id")
                        if cid and characters_lookup:
                            ch = characters_lookup(int(cid))
                            if ch and ch.get("voice_id"):
                                voice = ch["voice_id"]
                        tts_generate(text, line_p, voice_id=voice,
                                     provider=tts_provider)
                        tts_chars += len(text)
                    line_paths.append(line_p)
                if line_paths:
                    if len(line_paths) == 1:
                        _shutil.copy(str(line_paths[0]), str(vo_path))
                    else:
                        concat_audios(line_paths, vo_path, gap_s=LINE_GAP_S)
                else:
                    _silence(vo_path, int(sc.get("duration", 5)))
            else:
                vo_text = sc.get("vo_text", "")
                if vo_text:
                    voice = (sc.get("voice_id") or config.get("voice_id")
                             or DEFAULT_VOICE_ID)
                    tts_generate(vo_text, vo_path, voice_id=voice,
                                 provider=tts_provider)
                    tts_chars += len(vo_text)
                else:
                    _silence(vo_path, int(sc.get("duration", 5)))
        scene_vos.append(vo_path)
    if tts_chars:
        cost("elevenlabs", "tts", tts_chars, "characters",
             tts_chars * PRICE_ELEVENLABS_PER_CHAR)
    # Full VO track (all scenes concatenated)
    full_vo = ep_dir / "tts_full.mp3"
    if not full_vo.exists() and scene_vos:
        concat_audios(scene_vos, full_vo, gap_s=SCENE_GAP_S)
    log("voice", f"done â€” {len(scene_vos)} scenes, {tts_chars} chars")

    # â”€â”€ 4. STITCH â€” normalize video segments (strip audio) â”€â”€
    log("stitch", "assembling (video only, audio stripped)")
    segments: list[Path] = []
    for si in range(1, len(scenes) + 1):
        _ck(cancel_flag)
        vid_path = ep_dir / f"s{si:02d}_vid.mp4"
        seg_path = ep_dir / f"seg_{si:02d}.mp4"
        if not seg_path.exists() and vid_path.exists():
            _run_ffmpeg([
                "-i", str(vid_path),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                "-vf", "scale=720:1280:force_original_aspect_ratio=decrease,"
                       "pad=720:1280:(ow-iw)/2:(oh-ih)/2",
                "-an",  # STRIP audio â€” we use TTS instead
                str(seg_path),
            ], f"normalize seg {si}")
        if seg_path.exists():
            segments.append(seg_path)
    stitched = ep_dir / "stitched_mute.mp4"
    if not stitched.exists() and segments:
        concat_file = ep_dir / "seg_concat.txt"
        with open(concat_file, "w") as f:
            for seg in segments:
                f.write(f"file '{seg.resolve()}'\n")
        _run_ffmpeg([
            "-f", "concat", "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy", str(stitched),
        ], "concat muted segments")
    log("stitch", f"done â€” {len(segments)} clips")

    # â”€â”€ 5. CAPTIONS â€” TikTok-style bouncing ASS from TTS audio â”€â”€
    ass_path = ep_dir / "subs_tiktok.ass"
    subbed = ep_dir / "subbed.mp4"
    if not subbed.exists() and stitched.exists() and full_vo.exists():
        log("captions", "generating TikTok-style ASS")
        try:
            words = subs_mod.transcribe_to_words(full_vo)
            if words:
                _build_word_subs_ass(words, ass_path, style="tiktok")
                subs_mod.burn_subtitles(stitched, ass_path, subbed)
                log("captions", "done")
            else:
                _shutil.copy(str(stitched), str(subbed))
                log("captions", "no words detected")
        except Exception as e:
            log("captions", f"error: {e}")
            _shutil.copy(str(stitched), str(subbed))
    elif not subbed.exists():
        if stitched.exists():
            _shutil.copy(str(stitched), str(subbed))

    # â”€â”€ 6. SFX â€” shutter between cuts, riser before climax â”€â”€
    sfx_vo = ep_dir / "vo_with_sfx.mp3"
    if not sfx_vo.exists() and full_vo.exists():
        log("sfx", "adding shutter + riser")
        try:
            _mix_sfx_into_vo(scene_vos, full_vo, sfx_vo, scenes)
            log("sfx", "done")
        except Exception as e:
            log("sfx", f"skip: {e}")
            _shutil.copy(str(full_vo), str(sfx_vo))
    elif not sfx_vo.exists() and full_vo.exists():
        _shutil.copy(str(full_vo), str(sfx_vo))

    # â”€â”€ 7. ASSEMBLY â€” mux video + TTS(+SFX) + music â”€â”€
    final_path = ep_dir / "final.mp4"
    audio_track = sfx_vo if sfx_vo.exists() else full_vo
    if not final_path.exists() and subbed.exists():
        log("assembly", "final mix: video + voice + music")
        track = music_mod.pick_track_from_config(config)
        if track and audio_track.exists():
            eff_vol = music_mod.resolve_music_volume(
                config, subbed, audio_path=audio_track, default=music_volume,
            )
            _run_ffmpeg([
                "-i", str(subbed),          # 0: captioned video (no audio)
                "-i", str(audio_track),     # 1: TTS dialogue + SFX
                "-i", str(track),           # 2: music
                "-filter_complex",
                f"[2:a]volume={eff_vol}[m];"
                f"[1:a][m]amix=inputs=2:duration=first:"
                f"dropout_transition=2[a]",
                "-map", "0:v", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest", str(final_path),
            ], "final assembly: video + voice + music")
            log("music", f"done â€” {track.name}")
        elif audio_track.exists():
            _run_ffmpeg([
                "-i", str(subbed),
                "-i", str(audio_track),
                "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest", str(final_path),
            ], "final assembly: video + voice (no music)")
        else:
            _shutil.copy(str(subbed), str(final_path))
    elif not final_path.exists():
        if subbed.exists():
            _shutil.copy(str(subbed), str(final_path))

    log("done", str(final_path))
    return final_path


def _mix_sfx_into_vo(scene_vos: list[Path], full_vo: Path,
                      out_path: Path, scenes: list[dict]) -> Path:
    """Insert shutter SFX between scene dialogue and riser before last scene."""
    if not SFX_SHUTTER.exists():
        _shutil.copy(str(full_vo), str(out_path))
        return out_path

    # Build a concat list: vo1 + shutter + vo2 + shutter + ... + riser + voN
    parts: list[Path] = []
    for i, vo in enumerate(scene_vos):
        if not vo.exists():
            continue
        # Add riser before the last scene
        is_last = (i == len(scene_vos) - 1)
        if is_last and SFX_RISER.exists() and len(scene_vos) > 2:
            parts.append(SFX_RISER)
        parts.append(vo)
        # Add shutter between scenes (not after last)
        if not is_last and SFX_SHUTTER.exists():
            parts.append(SFX_SHUTTER)

    if not parts:
        _shutil.copy(str(full_vo), str(out_path))
        return out_path

    concat_file = out_path.parent / "sfx_concat.txt"
    with open(concat_file, "w") as f:
        for p in parts:
            f.write(f"file '{p.resolve()}'\n")
    _run_ffmpeg([
        "-f", "concat", "-safe", "0",
        "-i", str(concat_file),
        "-c:a", "libmp3lame", "-b:a", "192k",
        str(out_path),
    ], "concat VO + SFX")
    return out_path


def _build_word_subs_ass(words: list[dict], out_path: Path,
                         style: str = "tiktok") -> Path:
    """Build ASS subtitle file with TikTok-style bouncing karaoke captions.

    Styles:
      - 'tiktok': Bold white text with pop-in scale animation + yellow highlight
      - 'basic': Simple white Impact text (legacy)
    """
    if style == "basic":
        header = (
            "[Script Info]\nScriptType: v4.00+\n"
            "PlayResX: 720\nPlayResY: 1280\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,Impact,72,&H00FFFFFF,&H000000FF,&H00000000,"
            "&H80000000,1,0,0,0,100,100,0,0,1,4,0,5,10,10,10,1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, "
            "MarginL, MarginR, MarginV, Effect, Text\n"
        )
        events = []
        for w in words:
            word = w["word"].upper()
            if not word:
                continue
            start, end = w["start"], w["end"]
            events.append(
                f"Dialogue: 0,{_ass_ts(start)},{_ass_ts(end)},"
                f"Default,,0,0,0,,{word}\n"
            )
        out_path.write_text(header + "".join(events), encoding="utf-8")
        return out_path

    # TikTok bouncing karaoke style
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        "PlayResX: 720\nPlayResY: 1280\n"
        "WrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # Main word style: bold white, thick black outline, centered
        "Style: Word,Montserrat,78,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H00000000,1,0,0,0,100,100,2,0,1,5,2,5,10,10,60,1\n"
        # Highlight style: yellow pop for active word
        "Style: Active,Montserrat,78,&H0000FFFF,&H000000FF,&H00000000,"
        "&H00000000,1,0,0,0,100,100,2,0,1,5,2,5,10,10,60,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, "
        "MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events = []
    # Pop-in + scale animation: {\fscx110\fscy110\t(0,80,\fscx100\fscy100)}
    POP_IN = r"{\fscx115\fscy115\t(0,60,\fscx100\fscy100)}"
    for w in words:
        word = w["word"].upper()
        if not word:
            continue
        start, end = w["start"], w["end"]
        ts_s, ts_e = _ass_ts(start), _ass_ts(end)
        # Active word with pop-in animation (yellow highlight)
        events.append(
            f"Dialogue: 1,{ts_s},{ts_e},Active,,0,0,0,,{POP_IN}{word}\n"
        )
    out_path.write_text(header + "".join(events), encoding="utf-8")
    return out_path


def _ass_ts(seconds: float) -> str:
    """Format seconds as ASS timestamp H:MM:SS.CC."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


# ---------------------------------------------------------------------------
# Comic Grid Mode â€” 9-panel storyboard + Seedance 2.0 Fast animation
# ---------------------------------------------------------------------------

def build_comic_grid_prompt(scenes: list[dict], characters_lookup) -> str:
    """Build a GPT Image 2 prompt for a 3x3 nine-panel comic page."""
    panel_descriptions = []
    positions = [
        "top-left", "top-center", "top-right",
        "middle-left", "middle-center", "middle-right",
        "bottom-left", "bottom-center", "bottom-right",
    ]
    for i, sc in enumerate(scenes[:9]):
        pos = positions[i] if i < len(positions) else f"panel {i+1}"
        char_names = []
        char_ids = sc.get("character_ids") or (
            [sc["character_id"]] if sc.get("character_id") else []
        )
        for cid in char_ids:
            if characters_lookup:
                ch = characters_lookup(int(cid))
                if ch:
                    char_names.append(ch.get("name", f"Character {cid}"))
        chars_str = " and ".join(char_names) if char_names else "the character"
        dialogue = sc.get("dialogue", [])
        line = dialogue[0]["line"] if dialogue else ""
        scene_desc = sc.get("end_prompt", sc.get("start_prompt", ""))
        panel_descriptions.append(
            f"Panel {i+1} ({pos}): {chars_str} â€” {scene_desc}"
            + (f' Saying: "{line}"' if line else "")
        )
    panels_text = "\n".join(panel_descriptions)
    return (
        f"A cinematic 3x3 comic book page with {len(scenes[:9])} panels depicting "
        f"a hood drama scene. Read order: left-to-right, top-to-bottom.\n\n"
        f"{panels_text}\n\n"
        "Style: 3D Pixar-style cartoon, dramatic cinematic lighting, "
        "bold black panel borders with thin white gutters, "
        "consistent character appearance across all panels, "
        "each character is visually distinct and recognizable, "
        "urban hood aesthetic, gold chains, streetwear, dramatic expressions, "
        "9:16 vertical aspect ratio, high resolution, hyperrealistic detail."
    )


def build_comic_grid_motion_prompt(scenes: list[dict]) -> str:
    """Build a Seedance motion prompt with native audio dialogue."""
    parts = []
    for i, sc in enumerate(scenes[:9]):
        dialogue = sc.get("dialogue", [])
        if dialogue:
            line = dialogue[0]["line"]
            parts.append(f'Panel {i+1}: Character says: "{line}"')
        motion = sc.get("motion_prompt", "")
        if motion:
            parts.append(f"Panel {i+1} camera: {motion}")
    motion_text = " ".join(parts)
    return (
        "Cinematic comic drama animation. Each panel comes alive sequentially. "
        "Dramatic camera movements between panels. Characters move, emote, and talk. "
        f"{motion_text} "
        "Style: 3D Pixar cartoon, dramatic lighting, urban hood aesthetic, "
        "smooth transitions between panels, cinematic energy."
    )


def build_episode_comic_grid(
    config: dict, out_dir: Path,
    characters_lookup=None,
    log: Callable = lambda *a: None,
    cost: Callable = lambda *a: None,
    cancel_flag=None,
) -> Path:
    """Comic grid pipeline: 1 storyboard image + 1 Seedance video = 1 episode.

    Much cheaper and faster than per-scene pipeline. Solves character
    consistency and multi-character framing automatically.
    """
    ep_dir = out_dir / config.get("slug", "episode")
    ep_dir.mkdir(parents=True, exist_ok=True)
    scenes = config["scenes"]

    def _check_cancel(flag):
        if flag and callable(flag) and flag():
            raise Cancelled()
        if flag and hasattr(flag, 'is_set') and flag.is_set():
            raise Cancelled()

    # ----- 1. Generate 9-panel storyboard with GPT Image 2 -----
    grid_path = ep_dir / "storyboard_grid.png"
    if not grid_path.exists():
        log("grid", "generating 9-panel storyboard")
        _check_cancel(cancel_flag)
        grid_prompt = build_comic_grid_prompt(scenes, characters_lookup)
        # Use character reference images as input
        ref_paths = []
        seen_chars = set()
        for sc in scenes[:9]:
            char_ids = sc.get("character_ids") or (
                [sc["character_id"]] if sc.get("character_id") else []
            )
            for cid in char_ids:
                if cid in seen_chars:
                    continue
                seen_chars.add(cid)
                if characters_lookup:
                    ch = characters_lookup(int(cid))
                    if ch:
                        rp = ch.get("reference_image_path")
                        if rp and Path(rp).exists():
                            ref_paths.append(Path(rp))
        # Composite all character refs into one reference sheet
        composite_ref = None
        if ref_paths:
            if len(ref_paths) == 1:
                composite_ref = ref_paths[0]
            else:
                composite_ref = ep_dir / "char_ref_composite.jpg"
                if not composite_ref.exists():
                    composite_reference_images(ref_paths, composite_ref)
        # Generate grid with GPT Image 2
        replicate_gpt_image(grid_prompt, grid_path, composite_ref)
        cost("replicate", "gpt-image-2", 1, "images", PRICE_GPT_IMAGE)
        log("grid", "storyboard done")
    else:
        log("grid", "storyboard exists, skipping")

    # ----- 2. Generate VO audio (still use ElevenLabs for quality control) -----
    vo_path = ep_dir / "vo_combined.mp3"
    if not vo_path.exists():
        log("audio", "generating character VO")
        _check_cancel(cancel_flag)
        vo_parts = []
        total_chars = 0
        for i, sc in enumerate(scenes, 1):
            scene_vo = ep_dir / f"s{i:02d}_vo.mp3"
            if not scene_vo.exists():
                dialogue = sc.get("dialogue", [])
                if not dialogue:
                    _silence(scene_vo, 3)
                    continue
                line_audios = []
                for d in dialogue:
                    char_id = d.get("character_id")
                    voice = DEFAULT_VOICE_ID
                    if char_id and characters_lookup:
                        ch = characters_lookup(int(char_id))
                        if ch and ch.get("voice_id"):
                            voice = ch["voice_id"]
                    text = d["line"]
                    total_chars += len(text)
                    line_path = ep_dir / f"s{i:02d}_line{len(line_audios)}.mp3"
                    if not line_path.exists():
                        elevenlabs_tts(text, line_path, voice_id=voice)
                    line_audios.append(line_path)
                if len(line_audios) == 1:
                    _shutil.copy(str(line_audios[0]), str(scene_vo))
                else:
                    concat_list = ep_dir / f"s{i:02d}_concat.txt"
                    with open(concat_list, "w") as f:
                        for la in line_audios:
                            f.write(f"file '{la.name}'\n")
                    _run_ffmpeg([
                        "-f", "concat", "-safe", "0",
                        "-i", str(concat_list), "-c", "copy", str(scene_vo)
                    ], f"concat scene {i} VO")
            vo_parts.append(scene_vo)
        # Combine all scene VOs with gaps
        concat_all = ep_dir / "vo_concat.txt"
        gap_path = ep_dir / "scene_gap.mp3"
        _silence(gap_path, int(SCENE_GAP_S))
        with open(concat_all, "w") as f:
            for j, vp in enumerate(vo_parts):
                f.write(f"file '{vp.name}'\n")
                if j < len(vo_parts) - 1:
                    f.write(f"file '{gap_path.name}'\n")
        _run_ffmpeg([
            "-f", "concat", "-safe", "0",
            "-i", str(concat_all), "-c", "copy", str(vo_path)
        ], "concat all VO")
        if total_chars:
            cost("elevenlabs", ELEVENLABS_MODEL, total_chars, "characters",
                 total_chars * PRICE_ELEVENLABS_PER_CHAR)
        log("audio", "done")
    else:
        log("audio", "VO exists, skipping")

    # ----- 3. Animate storyboard with Kling (Seedance has copyright filter) -----
    video_path = ep_dir / "grid_animated.mp4"
    if not video_path.exists():
        log("video", "animating storyboard with Kling")
        _check_cancel(cancel_flag)
        motion_prompt = build_comic_grid_motion_prompt(scenes)
        duration = 10 if len(scenes) <= 6 else 10
        # Kling i2v needs start + end image â€” use same grid for both
        kling_i2v(grid_path, grid_path, motion_prompt, video_path,
                  duration=duration, aspect="9:16")
        cost("replicate", "kling-v2.5-turbo-pro", duration, "seconds",
             duration * PRICE_KLING_PER_SEC)
        log("video", "done")
    else:
        log("video", "video exists, skipping")

    # ----- 4. Mux VO onto video -----
    final_path = ep_dir / "final.mp4"
    if not final_path.exists():
        log("stitch", "muxing VO + video")
        _run_ffmpeg([
            "-i", str(video_path), "-i", str(vo_path),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", str(final_path),
        ], "mux VO onto Seedance video")
        log("stitch", "done")

    # ----- 5. Subtitles -----
    subbed_path = ep_dir / "final_subbed.mp4"
    if not subbed_path.exists() and final_path.exists():
        log("subtitles", "running")
        try:
            subs_mod.burn_subtitles(final_path, subbed_path)
            # Replace final with subbed version
            _shutil.move(str(subbed_path), str(final_path))
        except Exception as e:
            log("subtitles", f"error: {e}")
    log("subtitles", "done")

    # ----- 6. Platform export -----
    log("export", "running")
    export_dir = ep_dir / "exports"
    export_dir.mkdir(exist_ok=True)
    platforms_mod.export_all(final_path, export_dir)
    log("export", "done")

    return final_path


# ---------------------------------------------------------------------------
# Pre-Generation Virality Optimization
# ---------------------------------------------------------------------------

HOOK_MOTION_BOOSTS = [
    "sudden dramatic zoom in",
    "quick whip pan reveal",
    "slam cut to close-up",
    "fast push in with camera shake",
]

MID_MOTION_BOOSTS = [
    "slow dramatic dolly",
    "smooth arc around subject",
    "tension-building creep forward",
    "slow reveal pan",
]

PEAK_MOTION_BOOSTS = [
    "explosive camera pull-back",
    "dramatic crash zoom",
    "fast tracking shot with energy",
    "snap zoom to reaction face",
]

VISUAL_KEYWORDS_HIGH_ENGAGEMENT = [
    "extreme close-up", "dramatic lighting contrast",
    "emotional expression", "sudden movement",
    "eye contact with camera", "dynamic pose change",
]


def _virality_preoptimize(scenes: list[dict], log: Callable) -> list[dict]:
    """Boost all scene prompts with virality-proven patterns BEFORE generation.

    Uses attention curve science:
      - Scene 1 (hook): needs pattern interrupt in first 2s â€” fast dramatic motion
      - Mid scenes: sustain via tension, slower cinematic movement
      - Final scene: peak payoff â€” explosive or emotional climax
    """
    n = len(scenes)
    if n == 0:
        return scenes

    import random
    random.seed(hash(str(scenes[0].get("end_prompt", ""))) % 2**32)

    for i, sc in enumerate(scenes):
        motion = sc.get("motion_prompt", "")
        end_prompt = sc.get("end_prompt", "")

        if i == 0:
            # HOOK â€” first scene must grab in <2s
            if not any(kw in motion.lower() for kw in ["zoom", "slam", "whip", "crash", "fast"]):
                boost = random.choice(HOOK_MOTION_BOOSTS)
                motion = f"{boost}, {motion}" if motion else boost
                log("virality-prep", f"  scene 1 (hook): +{boost}")

            # Visual prompt: ensure dramatic framing
            if not any(kw in end_prompt.lower() for kw in ["close-up", "extreme", "dramatic"]):
                end_prompt = f"{end_prompt}, dramatic close-up framing, intense expression"
                log("virality-prep", f"  scene 1: visual boost â†’ dramatic close-up")

        elif i == n - 1:
            # PEAK/CLIMAX â€” last scene needs payoff energy
            if not any(kw in motion.lower() for kw in ["zoom", "explosive", "crash", "dramatic", "fast"]):
                boost = random.choice(PEAK_MOTION_BOOSTS)
                motion = f"{boost}, {motion}" if motion else boost
                log("virality-prep", f"  scene {i+1} (climax): +{boost}")

        else:
            # MID â€” sustain attention with cinematic tension
            if not any(kw in motion.lower() for kw in ["dolly", "arc", "creep", "reveal", "tracking"]):
                boost = random.choice(MID_MOTION_BOOSTS)
                motion = f"{boost}, {motion}" if motion else boost
                log("virality-prep", f"  scene {i+1} (mid): +{boost}")

        # Universal: ensure every scene has some movement keyword
        if not any(kw in motion.lower() for kw in ["zoom", "pan", "dolly", "push", "pull", "track", "arc", "tilt", "whip"]):
            motion = f"{motion}, subtle camera drift" if motion else "subtle camera drift"

        sc["motion_prompt"] = motion
        sc["end_prompt"] = end_prompt

    return scenes


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def build_episode(config: dict, out_dir: Path,
                  log: Callable[[str, str], None] = lambda s, m: None,
                  cost: Callable[[str, str, float, str, float], None] = lambda *a: None,
                  cancel_flag: Callable[[], bool] | None = None,
                  characters_lookup: Callable[[int], dict] | None = None,
                  variants_per_clip: int = 1,
                  music_volume: float = 0.20,
                  burn_subtitles: bool = True,
                  platforms: list[str] | None = None,
                  phone_farm_dropbox: str | None = None,
                  chatgpt_preset_url: str | None = None,
                  chatgpt_inject_persona: bool = False,
                  tts_provider: str = "elevenlabs",
                  video_mode: str = "animated",
                  virality_min_score: int = 0,
                  virality_max_retries: int = 2) -> Path:
    """Run the full pipeline. Returns path to the final mp4 (pre-platform export)."""
    ep_dir = out_dir / config.get("slug", "episode")
    ep_dir.mkdir(parents=True, exist_ok=True)
    if config.get("clone_voice_id") and not config.get("voice_id"):
        config["voice_id"] = config["clone_voice_id"]
    if config.get("seedance_style_id") and not config.get("ugc_plan"):
        config.setdefault("ugc_plan", {})["seedance_style_id"] = config["seedance_style_id"]
    scenes = config["scenes"]

    # ----- 0. pre-gen virality optimization (free â€” boosts prompts before any API calls) -----
    if virality_min_score > 0:
        log("virality-prep", "optimizing prompts for max engagement")
        scenes = _virality_preoptimize(scenes, log)
        config["scenes"] = scenes

    # ----- 1. images (chained frame generation) -----
    #
    # Strategy for fast-paced UGC (new scene every 3-5s):
    #   Scene 1 : GPT Image 2 generates start frame (from character portrait)
    #             GPT Image 2 generates end frame   (from start frame)
    #   Scene N : start frame = Scene N-1 end frame (free copy, no generation)
    #             GPT Image 2 generates end frame   (from start frame = prev end)
    #
    # Result: N scenes = N+1 GPT Image 2 calls (not 2N).
    # Kling animates startâ†’end for each scene, giving seamless visual continuity.
    # Generation is sequential within this stage (each frame depends on prev),
    # but Kling clips can still be parallelised in stage 2.
    # ---------------------------------------------------------------------------
    log("images", "running")
    _check_cancel(cancel_flag)
    replicate_img_count = 0
    flux_img_count = 0
    openai_img_count = 0
    chatgpt_img_count = 0
    manual_count = 0

    def _gen_image(src, prompt, ref, out_path, prior=None):
        """Generate one frame. prior overrides ref when it exists.
        Falls back to Flux Kontext if GPT Image 2 hits content filter.
        """
        nonlocal replicate_img_count, flux_img_count, openai_img_count, chatgpt_img_count
        ref_to_use = Path(prior) if (prior and Path(prior).exists()) else (ref if ref else None)
        if src == "flux":
            flux_kontext_image(prompt, out_path, ref_to_use)
            flux_img_count += 1
        elif src == "replicate":
            try:
                replicate_gpt_image(prompt, out_path, ref_to_use)
                replicate_img_count += 1
            except RuntimeError as e:
                if "flagged as sensitive" in str(e) or "E005" in str(e):
                    log("images", f"GPT Image 2 content filter, falling back to Flux")
                    flux_kontext_image(prompt, out_path, ref_to_use)
                    flux_img_count += 1
                else:
                    raise
        elif src == "openai":
            gpt_image(prompt, out_path, ref_to_use)
            openai_img_count += 1
        else:  # chatgpt
            chatgpt_generate_image(
                prompt, out_path,
                reference_image=ref_to_use if (ref_to_use and ref_to_use != prior) else ref,
                prior_image=Path(prior) if (prior and Path(prior).exists()) else None,
                preset_url=chatgpt_preset_url,
                inject_persona=chatgpt_inject_persona,
            )
            chatgpt_img_count += 1

    default_image_source = _normalize_image_source(
        config.get("image_source") or os.environ.get("SEEDANCE_SOURCE_IMAGE_SOURCE"),
        default="replicate",
    )
    single_ref = _is_single_reference_talking_head(config)
    if single_ref:
        log("images", "single reference mode (talking head — skip end frames)")
    for i, sc in enumerate(scenes, 1):
        _check_cancel(cancel_flag)
        src = _normalize_image_source(sc.get("image_source"), default=default_image_source)
        src = _effective_image_source(src, log=log)
        ref = _resolve_scene_ref(sc, ep_dir, i, characters_lookup)
        start_path = ep_dir / f"s{i:02d}_start.png"
        end_path   = ep_dir / f"s{i:02d}_end.png"
        prev_end   = ep_dir / f"s{i-1:02d}_end.png" if i > 1 else None

        if src == "manual":
            for src_key, dst in [("manual_start_image", start_path),
                                 ("manual_end_image", end_path)]:
                m = sc.get(src_key)
                if not m or not Path(m).exists():
                    raise RuntimeError(f"Scene {i}: manual mode but {src_key} missing")
                if not dst.exists():
                    dst.write_bytes(Path(m).read_bytes())
            manual_count += 2
            continue

        # --- start frame ---
        if not start_path.exists():
            # Only chain from previous scene if the character is the same
            prev_char = scenes[i - 2].get("character_id") if i > 1 else None
            cur_char = sc.get("character_id")
            same_char = prev_char and cur_char and str(prev_char) == str(cur_char)
            if same_char and prev_end and prev_end.exists():
                # Chain: reuse previous scene's end frame as this scene's start (free)
                _shutil.copy(str(prev_end), str(start_path))
            else:
                # New character or scene 1: generate fresh from character ref
                log("images", f"scene {i} start frame")
                _gen_image(src, sc.get("start_prompt", sc.get("end_prompt", "")),
                           ref, start_path)

        # --- end frame: generated from the start frame for this scene ---
        if single_ref:
            if not end_path.exists() and start_path.exists():
                _shutil.copy(str(start_path), str(end_path))
        elif not end_path.exists():
            log("images", f"scene {i} end frame")
            _gen_image(src, sc.get("end_prompt", sc.get("start_prompt", "")),
                       ref, end_path, prior=str(start_path))

    if replicate_img_count:
        cost("replicate", "gpt-image-2", replicate_img_count, "images",
             replicate_img_count * PRICE_GPT_IMAGE)
    if flux_img_count:
        cost("replicate", "flux-kontext-pro", flux_img_count, "images",
             flux_img_count * PRICE_FLUX_KONTEXT)
    if openai_img_count:
        cost("openai", "gpt-image-1", openai_img_count, "images",
             openai_img_count * PRICE_GPT_IMAGE)
    if chatgpt_img_count:
        cost("chatgpt", "playwright", chatgpt_img_count, "images", 0.0)
    if manual_count:
        cost("manual", "uploaded", manual_count, "images", 0.0)
    log("images", "done")

    # ----- 2. VO first â€” duration drives clip length -----
    # Generate all voiceovers before Kling so we can measure actual audio
    # duration and set Kling clip length to match.
    # Also builds a dialogue timeline for character-attributed subtitles.
    log("audio", "running")
    _check_cancel(cancel_flag)
    scene_vos: list[Path] = []
    scene_durations: list[int] = []   # actual Kling durations (5 or 10) per scene
    scene_line_data: list[list[dict]] = []  # per-scene timeline entries
    total_chars = 0

    def _audio_duration(path: Path) -> float:
        """Return audio duration in seconds via ffprobe."""
        try:
            r = subprocess.run([
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(path)
            ], capture_output=True, text=True, timeout=15)
            return float(r.stdout.strip())
        except Exception:
            return 5.0

    def _kling_duration(secs: float) -> int:
        """Round audio duration up to nearest Kling-supported clip length."""
        if secs <= 5.0:
            return 5
        return 10

    for i, sc in enumerate(scenes, 1):
        vo_p = ep_dir / f"s{i:02d}_vo.mp3"
        entries: list[dict] = []  # timeline entries for this scene

        if not vo_p.exists():
            dialogue = sc.get("dialogue") or []
            if dialogue:
                line_paths: list[Path] = []
                local_time = 0.0
                valid_count = sum(1 for e in dialogue
                                  if (e.get("line") or "").strip())
                for j, entry in enumerate(dialogue):
                    text = entry.get("line", "").strip()
                    if not text:
                        continue
                    line_p = ep_dir / f"s{i:02d}_line{j:02d}.mp3"
                    if not line_p.exists():
                        voice = config.get("voice_id") or DEFAULT_VOICE_ID
                        cid = entry.get("character_id")
                        if cid and characters_lookup:
                            ch = characters_lookup(int(cid))
                            if ch and ch.get("voice_id"):
                                voice = ch["voice_id"]
                        tts_generate(text, line_p, voice_id=voice,
                                     provider=tts_provider)
                        total_chars += len(text)
                    line_paths.append(line_p)
                    dur = _audio_duration(line_p)

                    # Resolve character info for timeline
                    char_name = ""
                    cid = entry.get("character_id")
                    if cid and characters_lookup:
                        ch = characters_lookup(int(cid))
                        if ch:
                            char_name = ch.get("name", "")
                    entries.append({
                        "text": text,
                        "character_id": str(cid) if cid else None,
                        "character_name": char_name,
                        "local_start": local_time,
                        "local_end": local_time + dur,
                    })
                    local_time += dur
                    # Add gap before next speaker (not after last line)
                    if len(line_paths) < valid_count:
                        local_time += LINE_GAP_S

                if line_paths:
                    if len(line_paths) == 1:
                        _shutil.copy(str(line_paths[0]), str(vo_p))
                    else:
                        concat_audios(line_paths, vo_p, gap_s=LINE_GAP_S)
                else:
                    _silence(vo_p, sc.get("duration", 4))
            else:
                text = sc.get("vo_line", "").strip()
                if not text:
                    _silence(vo_p, sc.get("duration", 4))
                else:
                    voice = config.get("voice_id") or DEFAULT_VOICE_ID
                    cid = sc.get("character_id")
                    if cid and characters_lookup:
                        ch = characters_lookup(int(cid))
                        if ch and ch.get("voice_id"):
                            voice = ch["voice_id"]
                    tts_generate(text, vo_p, voice_id=voice,
                                 provider=tts_provider)
                    total_chars += len(text)
                    dur = _audio_duration(vo_p)
                    # Track narrator VO in timeline
                    char_name = ""
                    if cid and characters_lookup:
                        ch = characters_lookup(int(cid))
                        if ch:
                            char_name = ch.get("name", "")
                    entries.append({
                        "text": text,
                        "character_id": str(cid) if cid else None,
                        "character_name": char_name or "Narrator",
                        "local_start": 0.0,
                        "local_end": dur,
                    })

        scene_vos.append(vo_p)
        scene_line_data.append(entries)
        # Measure actual audio duration â†’ set Kling clip length
        explicit_dur = sc.get("duration")
        if explicit_dur and str(explicit_dur) != "auto":
            kling_dur = _kling_duration(float(explicit_dur))
        else:
            kling_dur = _kling_duration(_audio_duration(vo_p))
        scene_durations.append(kling_dur)

    # Build global dialogue timeline (offsets per scene for subtitles)
    global_offset = 0.0
    dialogue_timeline: list[dict] = []
    for scene_entries, vo_p in zip(scene_line_data, scene_vos):
        for e in scene_entries:
            dialogue_timeline.append({
                "text": e["text"],
                "character_id": e.get("character_id"),
                "character_name": e.get("character_name", ""),
                "start": global_offset + e["local_start"],
                "end": global_offset + e["local_end"],
            })
        global_offset += _audio_duration(vo_p) + SCENE_GAP_S

    timeline_path = ep_dir / "dialogue_timeline.json"
    timeline_path.write_text(_json.dumps(dialogue_timeline, indent=2))

    if tts_provider == "fish_audio" and _byok.get("FISH_AUDIO_API_KEY"):
        cost("fish_audio", "fish-s2", total_chars, "chars",
             total_chars * PRICE_FISH_AUDIO_PER_CHAR)
    else:
        cost("elevenlabs", ELEVENLABS_MODEL, total_chars, "chars",
             total_chars * PRICE_ELEVENLABS_PER_CHAR)
    log("audio", "done")

    # ----- 3. kling i2v â€” clip duration set per-scene from VO length -----
    log("video", "running")
    _check_cancel(cancel_flag)
    final_clips: list[Path] = []
    total_secs = 0
    for i, sc in enumerate(scenes, 1):
        start_img = ep_dir / f"s{i:02d}_start.png"
        end_img = ep_dir / f"s{i:02d}_end.png"
        chosen = ep_dir / f"s{i:02d}.mp4"
        kling_dur = scene_durations[i - 1]  # measured from VO above
        if chosen.exists():
            final_clips.append(chosen)
            total_secs += kling_dur
            continue
        n = max(1, variants_per_clip)
        variant_paths = []
        with ThreadPoolExecutor(max_workers=min(2, n)) as pool:
            futs = []
            for v in range(n):
                vp = ep_dir / f"s{i:02d}_v{v:02d}.mp4"
                variant_paths.append(vp)
                futs.append(pool.submit(
                    kling_i2v, start_img, end_img,
                    sc.get("motion_prompt", ""), vp,
                    duration=kling_dur))
            for f in as_completed(futs):
                f.result()
        if not chosen.exists():
            try:
                variant_paths[0].rename(chosen)
            except OSError:
                chosen.write_bytes(variant_paths[0].read_bytes())
        final_clips.append(chosen)
        total_secs += kling_dur * n
    cost("replicate", "kling-v2.5-turbo-pro", total_secs, "seconds",
         total_secs * PRICE_KLING_PER_SEC)
    log("video", "done")

    # ----- 3.5 lip sync (optional â€” applies mouth movement per scene) -----
    if video_mode == "lipsync":
        log("lipsync", "running")
        _check_cancel(cancel_flag)
        lip_clips: list[Path] = []
        lip_count = 0
        for i, sc in enumerate(scenes, 1):
            scene_clip = ep_dir / f"s{i:02d}.mp4"
            scene_vo = ep_dir / f"s{i:02d}_vo.mp3"
            lip_out = ep_dir / f"s{i:02d}_lip.mp4"
            if lip_out.exists():
                lip_clips.append(lip_out)
                lip_count += 1
                continue
            if not scene_clip.exists() or not scene_vo.exists():
                lip_clips.append(scene_clip)
                continue
            _check_cancel(cancel_flag)
            log("lipsync", f"scene {i}")
            try:
                kling_lip_sync(scene_clip, scene_vo, lip_out)
                lip_clips.append(lip_out)
                lip_count += 1
            except Exception as e:
                log("lipsync", f"scene {i} failed: {e} â€” using original")
                lip_clips.append(scene_clip)
        final_clips = lip_clips
        if lip_count:
            cost("replicate", "kling-lip-sync", lip_count, "clips",
                 lip_count * PRICE_KLING_LIP_SYNC)
        log("lipsync", "done")

    # ----- 4. stitch (concat clips + concat per-scene VOs + mux) -----
    log("stitch", "running")
    _check_cancel(cancel_flag)
    silent = ep_dir / "concat_silent.mp4"
    if not silent.exists():
        concat_clips(final_clips, silent)
    full_vo = ep_dir / "narrator.mp3"
    if not full_vo.exists():
        concat_audios(scene_vos, full_vo, gap_s=SCENE_GAP_S)
    # Loudness normalize across all characters / narrator
    full_vo_norm = ep_dir / "narrator_norm.mp3"
    if not full_vo_norm.exists():
        _normalize_audio(full_vo, full_vo_norm)
    base_video = ep_dir / "stitched.mp4"
    if not base_video.exists():
        mux_audio_over_video(silent, full_vo_norm, base_video)
    log("stitch", "done")

    current = base_video

    # ----- 5. music bed (optional) -----
    track = music_mod.pick_track_from_config(config)
    if track:
        log("music", "running")
        _check_cancel(cancel_flag)
        with_music = ep_dir / "with_music.mp4"
        if not with_music.exists():
            eff_vol = music_mod.resolve_music_volume(
                config, current, audio_path=full_vo_norm, default=music_volume,
            )
            music_mod.mix_music_under_vo(current, full_vo_norm, track,
                                         with_music, music_volume=eff_vol)
        current = with_music
        cost("music", track.name, 1, "track", 0.0)
        log("music", "done")
    else:
        log("music", "skipped (no tracks in music_library/)")

    # ----- 6. subtitles (character-attributed if timeline available) -----
    if burn_subtitles:
        log("subtitles", "running")
        _check_cancel(cancel_flag)
        with_subs = ep_dir / "final.mp4"
        if not with_subs.exists():
            try:
                tl_path = ep_dir / "dialogue_timeline.json"
                if tl_path.exists():
                    tl = _json.loads(tl_path.read_text())
                    if tl:
                        subs_mod.add_subtitles_from_timeline(
                            current, tl, with_subs)
                    else:
                        subs_mod.add_subtitles(
                            current, full_vo_norm, with_subs)
                else:
                    subs_mod.add_subtitles(current, full_vo_norm, with_subs)
            except Exception as e:
                log("subtitles", f"error: {e}")
                with_subs.write_bytes(current.read_bytes())
        current = with_subs
        log("subtitles", "done")
    else:
        final = ep_dir / "final.mp4"
        if not final.exists():
            final.write_bytes(current.read_bytes())
        current = final

    # ----- 6.5 virality feedback loop (Higgsfield brain_activity â€” free) -----
    virality_pass = False
    for attempt in range(1, (virality_max_retries or 1) + 2):
        try:
            _check_cancel(cancel_flag)
            log("virality", f"scoring (attempt {attempt})")
            virality = _run_virality_scorer(current, ep_dir)
            if not virality:
                log("virality", "skipped (higgsfield CLI not available)")
                virality_pass = True
                break

            overall = virality.get("overall_score") or 0
            log("virality", (
                f"overall={overall}/100 "
                f"hook={virality.get('hook_strength', '?'):.3f} "
                f"sustain={virality.get('sustain_score', '?'):.3f} "
                f"distraction={virality.get('distraction_risk', '?')}"))

            if virality_min_score <= 0 or overall >= virality_min_score:
                log("virality", f"PASS ({overall} >= {virality_min_score})")
                virality_pass = True
                break

            if attempt > virality_max_retries:
                log("virality", (
                    f"BELOW THRESHOLD ({overall} < {virality_min_score}) "
                    f"after {virality_max_retries} retries â€” publishing anyway"))
                break

            log("virality", f"BELOW THRESHOLD ({overall} < {virality_min_score}) â€” analyzing scenes")
            scene_fb = _analyze_virality_per_scene(virality, scene_durations, log)

            weak = [s for s in scene_fb if s["diagnosis"] == "weak" and s["suggestion"]]
            if not weak:
                log("virality", "no actionable weak scenes found â€” accepting score")
                break

            for ws in weak:
                si = ws["scene"]
                old_prompt = scenes[si - 1].get("motion_prompt", "")
                new_prompt = _enhance_motion_prompt(old_prompt, ws["suggestion"])
                if new_prompt != old_prompt:
                    scenes[si - 1]["motion_prompt"] = new_prompt
                    log("virality", f"  scene {si}: prompt boosted â†’ {new_prompt[:80]}")
                _invalidate_scene_downstream(ep_dir, si)
                log("virality", f"  scene {si}: invalidated â€” will regenerate")

            log("virality", "regenerating weak scenes")
            _check_cancel(cancel_flag)

            for i, sc in enumerate(scenes, 1):
                clip = ep_dir / f"s{i:02d}.mp4"
                if clip.exists():
                    continue
                start_img = ep_dir / f"s{i:02d}_start.png"
                end_img = ep_dir / f"s{i:02d}_end.png"
                kling_dur = scene_durations[i - 1]
                log("virality", f"  re-generating scene {i} video ({kling_dur}s)")
                vp = ep_dir / f"s{i:02d}_v00.mp4"
                kling_i2v(start_img, end_img,
                          sc.get("motion_prompt", ""), vp,
                          duration=kling_dur)
                try:
                    vp.rename(clip)
                except OSError:
                    clip.write_bytes(vp.read_bytes())
                cost("replicate", "kling-v2.5-turbo-pro", kling_dur, "seconds",
                     kling_dur * PRICE_KLING_PER_SEC)

            if video_mode == "lipsync":
                for i, sc in enumerate(scenes, 1):
                    lip_out = ep_dir / f"s{i:02d}_lip.mp4"
                    scene_clip = ep_dir / f"s{i:02d}.mp4"
                    scene_vo = ep_dir / f"s{i:02d}_vo.mp3"
                    if lip_out.exists() or not scene_clip.exists() or not scene_vo.exists():
                        continue
                    try:
                        kling_lip_sync(scene_clip, scene_vo, lip_out)
                        cost("replicate", "kling-lip-sync", 1, "clips", PRICE_KLING_LIP_SYNC)
                    except Exception:
                        pass

            final_clips_retry = []
            for i in range(1, len(scenes) + 1):
                lip = ep_dir / f"s{i:02d}_lip.mp4"
                clip = ep_dir / f"s{i:02d}.mp4"
                final_clips_retry.append(lip if lip.exists() else clip)

            silent_r = ep_dir / "concat_silent.mp4"
            concat_clips(final_clips_retry, silent_r)
            full_vo_norm_r = ep_dir / "narrator_norm.mp3"
            base_r = ep_dir / "stitched.mp4"
            mux_audio_over_video(silent_r, full_vo_norm_r, base_r)

            current = base_r
            if track:
                wm = ep_dir / "with_music.mp4"
                eff_vol = music_mod.resolve_music_volume(
                    config, current, audio_path=full_vo_norm_r, default=music_volume,
                )
                music_mod.mix_music_under_vo(current, full_vo_norm_r, track,
                                             wm, music_volume=eff_vol)
                current = wm

            final_r = ep_dir / "final.mp4"
            if burn_subtitles:
                try:
                    tl_path = ep_dir / "dialogue_timeline.json"
                    if tl_path.exists():
                        tl = _json.loads(tl_path.read_text())
                        if tl:
                            subs_mod.add_subtitles_from_timeline(current, tl, final_r)
                        else:
                            subs_mod.add_subtitles(current, full_vo_norm_r, final_r)
                    else:
                        subs_mod.add_subtitles(current, full_vo_norm_r, final_r)
                except Exception:
                    final_r.write_bytes(current.read_bytes())
            else:
                final_r.write_bytes(current.read_bytes())
            current = final_r
            log("virality", f"rebuild complete â€” re-scoring")

        except Exception as e:
            log("virality", f"error: {e}")
            break

    # ----- 7. platform exports -----
    if platforms:
        log("export", "running")
        export_dir = ep_dir / "exports"
        for plat in platforms:
            try:
                exported = platforms_mod.export_platform(current, plat, export_dir)
                if phone_farm_dropbox:
                    platforms_mod.copy_to_phone_farm(
                        exported, phone_farm_dropbox, account_subfolder=plat)
            except Exception as e:
                log("export", f"{plat} error: {e}")
        log("export", "done")
    elif phone_farm_dropbox:
        platforms_mod.copy_to_phone_farm(current, phone_farm_dropbox)

    return current
