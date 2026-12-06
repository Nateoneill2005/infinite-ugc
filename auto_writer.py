"""Auto-write the next episode based on cast + prior beats.

Two modes:
  - Anthropic API (if ANTHROPIC_API_KEY set): real LLM creative writing
  - Template remix (fallback): swap template, mutate VO, rotate character roles
"""
from __future__ import annotations

import keys as _byok

import json
import os
import random
from pathlib import Path

import templates_lib



SYSTEM_PROMPT = """You write 4-scene episode plots for a chaotic AI-generated trailer-park drama series.
Each episode has 4 scenes, ~5 seconds each.
The cast is fixed; you rotate which character drives each scene.
Tone: Blue Mountain State + Trailer Park Boys + reality TV. Out of pocket but coherent.
Output ONLY valid JSON matching the schema given. No prose."""

USER_TEMPLATE = """Cast (slot → name → description):
{cast}

Recent episode plots (most recent last):
{history}

Write Episode {next_num} ({target_seconds}s, {n_scenes} scenes × 5s).
Schema:
{{
  "title": "string",
  "scenes": [
    {{
      "char_slot": 1|2|3|4,
      "start_prompt": "Hyper-realistic image, character locked, scene setup. End with: Hyper-realistic, cinematic, 9:16, gritty film grain.",
      "end_prompt":   "Same character, same scene. Mid-action moment. End with: Hyper-realistic, cinematic, 9:16, gritty film grain.",
      "motion_prompt": "≤25 words, one action, the character + verb + emotion + camera move",
      "vo_line": "~80 chars, narrator-style"
    }}
  ]
}}

Constraints:
- Exactly {n_scenes} scenes
- Each scene's char_slot must reference an existing cast slot
- vo_line references the character by NAME not by slot
- start/end prompts reference the character by NAME
- motion_prompt referenced by NAME, ≤25 words
- Last scene = cliffhanger ending with "Episode {next_num_plus_one} tomorrow."
- For longer episodes, vary pacing: detail shots, reaction close-ups, escalating beats
"""


def _llm_write(cast: dict[int, dict], history: list[dict],
               next_num: int, target_seconds: int = 20) -> dict:
    from anthropic import Anthropic
    client = Anthropic(api_key=_byok.get("ANTHROPIC_API_KEY"))
    cast_str = "\n".join(
        f"  Slot {s}: {c.get('name')} — {c.get('description','')}"
        for s, c in cast.items())
    hist_str = "\n".join(
        f"  Ep{i+1}: {h.get('title','')}" for i, h in enumerate(history)) or "  (none)"
    n_scenes = max(2, target_seconds // 5)

    msg = client.messages.create(
        model="claude-sonnet-4-5-20250929",
        max_tokens=4000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": USER_TEMPLATE.format(
            cast=cast_str, history=hist_str, next_num=next_num,
            next_num_plus_one=next_num + 1,
            target_seconds=target_seconds, n_scenes=n_scenes)}],
    )
    text = "".join(b.text for b in msg.content if hasattr(b, "text"))
    # Strip markdown fences if any
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
        if text.endswith("```"):
            text = text[:-3].strip()
    return json.loads(text)


def _template_remix(cast: dict[int, dict], history: list[dict],
                    target_seconds: int = 20) -> dict:
    """Fallback: pick a random template, rotate cast slots, return as plot."""
    used_ids = {h.get("template_id") for h in history if h.get("template_id")}
    available = [t for t in templates_lib.TEMPLATES if t["id"] not in used_ids]
    if not available:
        available = templates_lib.TEMPLATES
    tpl = random.choice(available)

    slots = list(cast.keys())
    random.shuffle(slots)
    rotated = {orig: cast[new] for orig, new in zip(sorted(cast.keys()), slots)}

    char_names = {s: c["name"] for s, c in rotated.items()}
    char_ids = {s: c["id"] for s, c in rotated.items()}
    cfg = templates_lib.apply_template(tpl["id"], char_ids, char_names,
                                       target_seconds=target_seconds)
    cfg["template_id"] = tpl["id"]
    cfg["title"] = tpl["name"]
    return cfg


def write_next_episode(cast: dict[int, dict], history: list[dict],
                       next_num: int, target_seconds: int = 20) -> dict:
    """Returns an episode config: {title, scenes: [...]}.

    cast: {slot_int: {id, name, description, voice_id, reference_image_path}}
    history: [{title, template_id?}, ...]
    """
    if _byok.get("ANTHROPIC_API_KEY"):
        try:
            plot = _llm_write(cast, history, next_num, target_seconds=target_seconds)
        except Exception as e:
            print(f"[auto_writer] LLM failed ({e}), falling back to remix")
            return _template_remix(cast, history, target_seconds=target_seconds)
        # Convert plot → episode config (resolve char_slot to character_id, etc.)
        scenes = []
        for sc in plot.get("scenes", []):
            slot = int(sc.get("char_slot", 1))
            ch = cast.get(slot)
            scenes.append({
                "character_id": ch["id"] if ch else None,
                "image_source": "flux",
                "start_prompt": sc["start_prompt"],
                "end_prompt": sc["end_prompt"],
                "motion_prompt": sc["motion_prompt"],
                "vo_line": sc["vo_line"],
                "duration": 5,
            })
        return {"title": plot.get("title", f"Ep{next_num}"),
                "scenes": scenes, "template_id": "llm_written",
                "target_seconds": target_seconds}
    else:
        return _template_remix(cast, history, target_seconds=target_seconds)
