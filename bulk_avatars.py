"""Bulk avatar generation — Grok/xAI describe + Poyo Nano Banana 2 image tasks."""
from __future__ import annotations

import keys as _byok

import json
import os
import re
from typing import Any

import requests

POYO_API_BASE = os.environ.get("POYO_API_BASE", "https://api.poyo.ai").rstrip("/")
NANO_BANANA_RESOLUTION = os.environ.get("NANO_BANANA_RESOLUTION", "1K")
_BULK_MODEL = "nano-banana-2"
_XAI_CHAT_URL = os.environ.get(
    "XAI_CHAT_URL", "https://api.x.ai/v1/chat/completions"
)
_GROK_BATCH = 10


def _xai_keys() -> list[str]:
    return [
        k
        for k in (
            _byok.get("XAI_API_KEY"),
            _byok.get("XAI_API_KEY_FALLBACK"),
            _byok.get("XAI_API_KEY_FALLBACK_2"),
        )
        if k
    ]


def describe_to_json(descriptions: list[str]) -> list[dict]:
    """Expand short avatar descriptions into JSON prompt objects."""
    descriptions = [d.strip() for d in descriptions if (d or "").strip()]
    if not descriptions:
        raise ValueError("No descriptions provided")
    if len(descriptions) > 50:
        raise ValueError("Max 50 descriptions at once")

    keys = _xai_keys()
    if keys:
        return _grok_describe(descriptions, keys)

    from script_generator import _llm

    system = (
        "Output ONLY a valid JSON array of objects: [{\"prompt\": \"...\"}]. "
        "Each prompt is 50-100 words describing a realistic front-facing iPhone selfie person."
    )
    user = "Convert each description:\n" + "\n".join(f"- {d}" for d in descriptions)
    raw = _llm(user, system=system)
    text = re.sub(r"^```\w*\n?", "", (raw or "").strip())
    text = re.sub(r"\n?```\s*$", "", text).strip()
    data = json.loads(text)
    return data if isinstance(data, list) else [data]


def _grok_describe(descriptions: list[str], api_keys: list[str]) -> list[dict]:
    system_prompt = (
        "You are an expert avatar image prompt writer for AI image generation. "
        "Given short avatar descriptions, produce one JSON object per description.\n\n"
        "Output ONLY a valid JSON array: [{\"prompt\": \"...\"}]\n"
        "Each prompt: realistic front-facing iPhone selfie, 50-100 words."
    )
    results: list[dict] = []
    for i in range(0, len(descriptions), _GROK_BATCH):
        batch = descriptions[i : i + _GROK_BATCH]
        user_content = (
            "Convert each of these short descriptions into a JSON prompt object:\n"
            + "\n".join(f"- {d}" for d in batch)
        )
        payload = {
            "model": os.environ.get("GROK_MODEL", "grok-2-latest"),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "max_tokens": 2500,
            "temperature": 0.7,
        }
        last_err = None
        for api_key in api_keys:
            try:
                resp = requests.post(
                    _XAI_CHAT_URL,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=90,
                )
                if resp.status_code in (401, 429):
                    last_err = f"HTTP {resp.status_code}"
                    continue
                resp.raise_for_status()
                text = (
                    (resp.json().get("choices") or [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
                text = re.sub(r"^```\w*\n?", "", text)
                text = re.sub(r"\n?```\s*$", "", text).strip()
                batch_result = json.loads(text)
                if isinstance(batch_result, list):
                    results.extend(batch_result)
                else:
                    results.append(batch_result)
                break
            except Exception as exc:
                last_err = str(exc)
        else:
            raise ValueError(f"Grok batch failed: {last_err}")
    return results


def submit_image_task(prompt: str) -> str:
    if not _byok.get("POYO_API_KEY"):
        raise ValueError("POYO_API_KEY not configured")
    url = f"{POYO_API_BASE}/api/generate/submit"
    payload = {
        "model": _BULK_MODEL,
        "input": {
            "prompt": prompt,
            "size": "9:16",
            "resolution": NANO_BANANA_RESOLUTION,
        },
    }
    resp = requests.post(
        url,
        json=payload,
        headers={
            "Authorization": f"Bearer {_byok.get("POYO_API_KEY")}",
            "Content-Type": "application/json",
        },
        timeout=60,
    )
    if resp.status_code == 401:
        raise ValueError("Invalid Poyo API key")
    if resp.status_code == 429:
        raise ValueError("Rate limited by Poyo")
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != 200:
        err = (data.get("error") or {}).get("message") or data.get("detail", "Submit failed")
        raise ValueError(err)
    task_id = (data.get("data") or {}).get("task_id")
    if not task_id:
        raise ValueError("No task_id returned")
    return task_id


def poll_task_status(task_id: str) -> dict[str, Any]:
    if not _byok.get("POYO_API_KEY"):
        raise ValueError("POYO_API_KEY not configured")
    url = f"{POYO_API_BASE}/api/generate/status/{task_id}"
    resp = requests.get(
        url,
        headers={"Authorization": f"Bearer {_byok.get("POYO_API_KEY")}"},
        timeout=30,
    )
    if resp.status_code == 404:
        return {"status": "not_found"}
    if resp.status_code == 429:
        return {"status": "pending"}
    resp.raise_for_status()
    d = resp.json().get("data") or {}
    status = d.get("status", "pending")
    image_url = None
    if status == "finished":
        files = d.get("files") or []
        image_url = next(
            (f.get("file_url") for f in files if (f or {}).get("file_type") == "image"),
            None,
        )
        if not image_url and files:
            image_url = (files[0] or {}).get("file_url")
    return {
        "status": status,
        "image_url": image_url,
        "error_message": d.get("error_message"),
    }


def generate_tasks(prompts: list) -> tuple[dict, dict]:
    tasks: dict = {}
    errors: dict = {}
    for i, item in enumerate(prompts):
        prompt_text = item if isinstance(item, str) else (item or {}).get("prompt", "")
        prompt_text = (prompt_text or "").strip()
        if not prompt_text:
            errors[i] = "Empty prompt"
            continue
        try:
            task_id = submit_image_task(prompt_text)
            tasks[i] = {"task_id": task_id, "prompt": prompt_text}
        except Exception as exc:
            errors[i] = str(exc)
    return tasks, errors
