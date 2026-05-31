"""Scoring rubric prompts with KB + feedback loop."""

from __future__ import annotations

import prompt_kb


def _platform_block(platform: str) -> str:
    p = (platform or "tiktok").strip().lower()
    rules = {
        "tiktok": "TikTok: 2s hook window; completion rate is king. Optimal 15–30s.",
        "instagram": "Instagram Reels: 3s hook; saves + shares matter. Caption synergy helps.",
        "reels": "Instagram Reels: 3s hook; saves + shares matter.",
        "youtube": "YouTube Shorts: 3–5s hook; structured payoff expected.",
        "shorts": "YouTube Shorts: 3–5s hook; structured payoff expected.",
    }
    return rules.get(p, rules["tiktok"])


def concept_system_prompt(
    *,
    platform: str = "tiktok",
    style: str = "ugc_talking_head",
    niche: str = "",
    client_id: int | None = None,
) -> str:
    kb = prompt_kb.scoring_rubric_context(max_chars=3500)
    feedback = prompt_kb.feedback_learnings_block(client_id=client_id, max_chars=800)
    niche_line = f"NICHE={niche}" if niche else "NICHE=general"
    parts = [
        "You are a viral UGC pre-score engine. Score ONLY the concept/script — not production quality.",
        "",
        kb,
        "",
        feedback,
        "",
        "## Axes (0–100 each — return integers only, do NOT compute total_score)",
        "- hook_score: First 0–3s scroll-stop. Pattern interrupt, curiosity gap, direct callout.",
        "  Penalize: setup before hook, logo/brand open, generic opener, buzzwords.",
        "- retention_score: Will viewers finish? Open loops, pacing, payoff timing, 6th-grade readability.",
        "  Penalize: monologue without beats, fluff, no mini-cliffhanger mid-script.",
        "- trend_score: Alignment with 2026 formats for the given STYLE and PLATFORM.",
        "  Penalize: recycled 2024 trends, over-polished ad copy.",
        "- brand_score: Authentic human UGC voice for the niche. Not corporate.",
        "",
        f"## Context: PLATFORM={platform} STYLE={style} {niche_line}",
        f"## Platform calibration: {_platform_block(platform)}",
        "",
        "Also return: top_strength (string), suggestions (array of 2–3 specific fixes).",
        "Return JSON only with keys: hook_score, retention_score, trend_score, brand_score, "
        "top_strength, suggestions.",
    ]
    return "\n".join(p for p in parts if p)


def concept_batch_system_prompt(*, client_id: int | None = None) -> str:
    kb = prompt_kb.scoring_rubric_context(max_chars=2800)
    feedback = prompt_kb.feedback_learnings_block(client_id=client_id, max_chars=600)
    return (
        "Score each UGC concept for virality (0–100 per axis). "
        "Return JSON: {\"scores\": [{\"idx\": 0, \"hook_score\": N, \"retention_score\": N, "
        "\"trend_score\": N, \"brand_score\": N, \"suggestion\": \"one-line improvement\"}]}.\n\n"
        "Axes: hook (pattern interrupt), retention (watch-to-end), trend (2026 format fit), "
        "brand (authentic human feel). Do NOT compute total_score.\n\n"
        f"{kb}\n\n{feedback}"
    )


def episode_system_prompt(
    *,
    studio: str = "ugc",
    platform: str = "tiktok",
    client_id: int | None = None,
) -> str:
    ctx = prompt_kb.system_context_for(studio, max_chars=2500)
    kb = prompt_kb.scoring_rubric_context(max_chars=2000)
    feedback = prompt_kb.feedback_learnings_block(client_id=client_id, max_chars=800)
    return (
        f"{ctx}\n\n{kb}\n\n{feedback}\n\n"
        "You are a viral content analyst. Score this video script on 5 axes (0–100 integers):\n"
        "1. hook_strength — does the first line/scene stop the scroll?\n"
        "2. retention_score — pacing, open loops, will they watch to end?\n"
        "3. visual_quality — production value; prompts that yield clean AI output\n"
        "4. trend_match — 2026 viral patterns for this studio/platform\n"
        "5. brand_voice — coherent voice/character throughout\n\n"
        f"PLATFORM: {platform}\n"
        "Return JSON only: hook_strength, retention_score, visual_quality, trend_match, "
        "brand_voice, suggestion (one string with top fix)."
    )
