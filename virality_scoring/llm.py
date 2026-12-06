"""Reliable JSON LLM calls for scoring (no stub fallback)."""

from __future__ import annotations

import json


def score_with_json(
    system: str,
    user: str,
    *,
    temperature: float = 0.3,
    max_tokens: int = 1200,
) -> dict:
    from script_generator import call_llm, llm_available

    if not llm_available():
        raise RuntimeError("No LLM API key configured (set ANTHROPIC_API_KEY or OPENAI_API_KEY)")

    raw = call_llm(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        json_mode=True,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object, got {type(parsed).__name__}")
    return parsed
