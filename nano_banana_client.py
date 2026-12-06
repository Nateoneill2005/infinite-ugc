"""Poyo Nano Banana image generation (nano-banana-2 / nano-banana-2-edit)."""
from __future__ import annotations

import keys as _byok

import os
import time
from typing import Any

import requests

POYO_API_BASE = os.environ.get("POYO_API_BASE", "https://api.poyo.ai").rstrip("/")
NANO_BANANA_RESOLUTION = os.environ.get("NANO_BANANA_RESOLUTION", "1K")
NANO_BANANA_MODEL_GENERATE = os.environ.get("NANO_BANANA_MODEL", "nano-banana-2")
NANO_BANANA_MODEL_EDIT = os.environ.get("NANO_BANANA_EDIT_MODEL", "nano-banana-2-edit")

_IMAGE_POLL_TIMEOUT = int(os.environ.get("NANO_BANANA_POLL_TIMEOUT", "180"))
_IMAGE_POLL_INTERVAL = int(os.environ.get("NANO_BANANA_POLL_INTERVAL", "5"))


class NanoBananaError(Exception):
    """Nano Banana / Poyo image task failure."""

    def __init__(self, message: str, code: int | None = None):
        self.message = message
        self.code = code
        super().__init__(message)


def _api_key() -> str:
    key = (os.environ.get("POYO_API_KEY") or _byok.get("POYO_API_KEY") or "").strip()
    if not key:
        raise NanoBananaError("POYO_API_KEY not configured")
    return key


def submit_image_task(
    prompt: str,
    *,
    size: str = "9:16",
    resolution: str | None = None,
    reference_image_urls: list[str] | None = None,
    model: str | None = None,
) -> str:
    """Submit a Poyo image task. Returns task_id."""
    api_key = _api_key()
    use_edit = bool(reference_image_urls)
    resolved_model = model or (
        NANO_BANANA_MODEL_EDIT if use_edit else NANO_BANANA_MODEL_GENERATE
    )
    inp: dict[str, Any] = {
        "prompt": prompt,
        "size": size,
        "resolution": resolution or NANO_BANANA_RESOLUTION,
    }
    if use_edit:
        inp["image_urls"] = list(reference_image_urls)

    payload = {"model": resolved_model, "input": inp}
    resp = requests.post(
        f"{POYO_API_BASE}/api/generate/submit",
        json=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        timeout=60,
    )
    if resp.status_code == 401:
        raise NanoBananaError("Invalid Poyo API key", 401)
    if resp.status_code == 429:
        raise NanoBananaError("Rate limited by Poyo", 429)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != 200:
        err = (data.get("error") or {}).get("message") or data.get("detail", "Submit failed")
        raise NanoBananaError(str(err))
    task_id = (data.get("data") or {}).get("task_id")
    if not task_id:
        raise NanoBananaError("No task_id returned by Nano Banana API")
    return task_id


def poll_image_task(
    task_id: str,
    *,
    poll_interval: int = _IMAGE_POLL_INTERVAL,
    timeout: int = _IMAGE_POLL_TIMEOUT,
) -> str:
    """Poll until finished. Returns generated image URL."""
    api_key = _api_key()
    url = f"{POYO_API_BASE}/api/generate/status/{task_id}"
    start = time.time()
    while True:
        if time.time() - start > timeout:
            raise NanoBananaError(f"Nano Banana task {task_id} timed out")
        resp = requests.get(url, headers={"Authorization": f"Bearer {api_key}"}, timeout=30)
        if resp.status_code == 429:
            time.sleep(poll_interval * 2)
            continue
        if resp.status_code == 404:
            raise NanoBananaError(f"Task {task_id} not found", 404)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != 200:
            err = (data.get("error") or {}).get("message") or "Status check failed"
            raise NanoBananaError(str(err))
        task_data = data.get("data") or {}
        status = task_data.get("status", "")
        if status == "finished":
            files = task_data.get("files") or []
            image_url = next(
                (f.get("file_url") for f in files if (f or {}).get("file_type") == "image"),
                None,
            )
            if not image_url and files:
                image_url = (files[0] or {}).get("file_url")
            if not image_url:
                raise NanoBananaError("Nano Banana returned no image URL")
            return image_url
        if status == "failed":
            raise NanoBananaError(
                task_data.get("error_message") or "Nano Banana image generation failed"
            )
        time.sleep(poll_interval)


def generate_image(
    prompt: str,
    *,
    size: str = "9:16",
    resolution: str | None = None,
    reference_image_urls: list[str] | None = None,
    model: str | None = None,
) -> str:
    """Submit + poll. Returns image URL."""
    task_id = submit_image_task(
        prompt,
        size=size,
        resolution=resolution,
        reference_image_urls=reference_image_urls,
        model=model,
    )
    return poll_image_task(task_id)


def download_image_bytes(url: str, timeout: int = 60) -> bytes:
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.content
