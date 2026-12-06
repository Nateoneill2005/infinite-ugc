"""Optional post-pass: humanize spoken dialogue and UGC copy after script generation.

Gated by HUMANIZE_SCRIPTS env (default off) or per-request humanize=true.
Does not rewrite JSON structure, motion prompts (non-dialogue), timestamps, or image prompts.
"""
from __future__ import annotations

import json
import os
import re
from copy import deepcopy
from typing import Any

try:
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except Exception:
    pass

# Spoken / marketing copy fields only — never motion_prompt, image_prompt, etc.
COPY_FIELDS = frozenset({
    "hook",
    "body",
    "cta",
    "fullScript",
    "script",
    "hook_text",
    "body_text",
    "cta_text",
    "script_text",
    "dialogue",
    "on_image_text",
    "caption",
})

MOTION_DIALOGUE_RE = re.compile(r'\]:\s*"((?:[^"\\]|\\.)*)"')

HUMANIZER_SYSTEM = None  # loaded from humanizer SKILL.md via humanizer_system_prompt()


def _humanizer_system() -> str:
    global HUMANIZER_SYSTEM
    if HUMANIZER_SYSTEM is None:
        try:
            from seedance_skill_loader import humanizer_system_prompt

            HUMANIZER_SYSTEM = humanizer_system_prompt()
        except Exception:
            HUMANIZER_SYSTEM = (
                "You humanize UGC ad copy. Return JSON with same keys. "
                "Friend-at-a-party voice, no em dashes, no game-changer/revolutionary fluff."
            )
    return HUMANIZER_SYSTEM


def _env_flag(name: str, default: bool = False) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def humanize_enabled(override: bool | None = None) -> bool:
    if override is not None:
        return bool(override)
    return _env_flag("HUMANIZE_SCRIPTS", False)


def _humanize_fields_llm(fields: dict[str, str]) -> dict[str, str]:
    if not fields:
        return fields
    from script_generator import call_llm, llm_available

    if not llm_available():
        return fields

    payload = json.dumps(fields, ensure_ascii=False)
    raw = call_llm(
        [
            {"role": "system", "content": _humanizer_system()},
            {
                "role": "user",
                "content": (
                    "Humanize these UGC copy fields. Return JSON with the same keys only:\n"
                    f"{payload}"
                ),
            },
        ],
        json_mode=True,
        temperature=0.55,
        max_tokens=max(800, len(payload) + 400),
    )
    try:
        out = json.loads(raw)
    except json.JSONDecodeError:
        return fields
    if not isinstance(out, dict):
        return fields

    merged = dict(fields)
    for key, original in fields.items():
        val = out.get(key)
        if isinstance(val, str) and val.strip():
            merged[key] = val.strip()
    return merged


def humanize_copy_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Humanize known spoken/marketing string fields in a flat or nested dict."""
    result = deepcopy(data)
    to_humanize: dict[str, str] = {}
    for key in COPY_FIELDS:
        val = result.get(key)
        if isinstance(val, str) and val.strip():
            to_humanize[key] = val.strip()
    if not to_humanize:
        return result
    humanized = _humanize_fields_llm(to_humanize)
    for key, text in humanized.items():
        result[key] = text
    return result


def _extract_motion_dialogues(motion_prompt: str) -> list[tuple[int, int, str]]:
    return [(m.start(1), m.end(1), m.group(1)) for m in MOTION_DIALOGUE_RE.finditer(motion_prompt or "")]


def _humanize_motion_prompt(motion_prompt: str) -> str:
    spans = _extract_motion_dialogues(motion_prompt)
    if not spans:
        return motion_prompt

    fields = {f"d{i}": text for i, (_, _, text) in enumerate(spans)}
    humanized = _humanize_fields_llm(fields)

    out = motion_prompt
    offset = 0
    for i, (start, end, original) in enumerate(spans):
        new_text = humanized.get(f"d{i}", original)
        if new_text == original:
            continue
        adj_start = start + offset
        adj_end = end + offset
        out = out[:adj_start] + new_text + out[adj_end:]
        offset += len(new_text) - (end - start)
    return out


def humanize_episode_script(script: dict[str, Any]) -> dict[str, Any]:
    """Humanize spoken dialogue inside scene motion_prompt strings."""
    result = deepcopy(script)
    scenes = result.get("scenes")
    if not isinstance(scenes, list):
        return result
    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        mp = scene.get("motion_prompt")
        if isinstance(mp, str) and mp.strip():
            scene["motion_prompt"] = _humanize_motion_prompt(mp)
    return result


def humanize_slideshow_slides(slides: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Humanize on_image_text and caption per slide; image_prompt untouched."""
    if not slides:
        return slides
    out = deepcopy(slides)
    batch: dict[str, str] = {}
    index_map: list[tuple[int, str]] = []
    for i, slide in enumerate(out):
        for field in ("on_image_text", "caption"):
            val = slide.get(field)
            if isinstance(val, str) and val.strip():
                key = f"s{i}_{field}"
                batch[key] = val.strip()
                index_map.append((i, field))
    if not batch:
        return out
    humanized = _humanize_fields_llm(batch)
    for i, field in index_map:
        key = f"s{i}_{field}"
        if key in humanized:
            out[i][field] = humanized[key]
    return out
