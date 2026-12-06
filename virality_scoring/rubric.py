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


def _ugc_flaw_checklist(*, video: bool = False, has_product: bool = True) -> str:
    watched = "what you watched in the render" if video else "what the prompts/script imply"
    product_block = ""
    if has_product:
        product_block = """
**Product & reference alignment** (critical — cap score ≤60 if wrong product shown):
- Product on screen matches stated product name and reference description
- Segment 2+ uses product reference when config says it should
- Product model, color, branding match across all segments
"""
    else:
        product_block = """
**Product alignment** — SKIP for this content:
- CONTENT_TYPE is non-product UGC (testimonial, lifestyle, story, vlog, etc.)
- Do NOT flag "no product identified" or missing product references
- Do NOT apply product_mismatch / wrong_product flaw categories
"""
    return f"""
## UGC / Seedance flaw checklist — MUST inspect ({watched})
Flag every issue you find. Do NOT give generic B-roll advice when the core problem is continuity or product.
Product checks apply ONLY when PRODUCT is listed in context or product_ref appears in segments.

**Multi-segment stitch continuity** (critical if segments were stitched):
- Avatar drift: different face, hair color/style, skin tone, age, or body type between segments
- Wardrobe continuity: outfit changes without narrative reason between segments
- Setting continuity: location/lighting/time-of-day jumps between segments
- Held-object continuity: item in hand in S1 disappears or changes (e.g. iced coffee + picking up headphones)
{"- Product continuity: different product model/color between segments (e.g. silver AirPods-like vs black JBL)" if has_product else ""}

**Format / motion coherence** (critical):
- Walking/selfie format but seated desk product actions (impossible combination)
- Walking format but tripod/static shot visible or implied in a later segment
- POV/handheld vs locked-off camera contradiction across segments

{product_block}
**Prompt-vs-render alignment** (when motion prompts provided):
- Captions/subtitles burned in when prompt said no captions
- Aspect ratio wrong vs target (9:16 vertical expected for TikTok/Reels; flag letterboxing/pillarboxing)
- Actions in render contradict motion prompt (e.g. prompt says walking, render shows desk)

**AI / production tells** (major):
- Plastic/waxy skin, unblinking stare, morphing face/hands, lip-sync drift
- Uncanny valley expressions, floating objects, physics violations
- Robotic TTS, dead audio, music drowning voice

Severity guide:
- critical: ship-blocking (wrong product when PRODUCT is specified, segment continuity break, format impossibility)
- major: hurts credibility but fixable in edit (AI tells, aspect ratio off, weak hook delivery)
- minor: polish items only when no critical/major flaws exist
"""


def _episode_json_schema(*, video: bool = False) -> str:
    source_note = (
        "Score what you ACTUALLY saw and heard in the video — not the script alone."
        if video
        else "Score the script + motion prompts as a production plan; flag planned continuity risks."
    )
    return f"""
{source_note}

Return JSON only with these keys:
- hook_strength, retention_score, visual_quality, trend_match, brand_voice (0–100 integers)
- dimensions: array of 5 objects — one per axis above. Each object:
  {{"key": "<axis_key>", "label": "<human label>", "score": N, "evidence": "<specific quote from video or prompt — cite segment/timestamp when possible>"}}
- flaws: array of detected issues (empty array if none). Each object:
  {{"severity": "critical"|"major"|"minor", "category": "<snake_case tag e.g. product_mismatch, segment_continuity, format_incoherence>", "title": "<short headline>", "evidence": "<what you observed — be specific>", "fix": "<action tied to THIS flaw, not generic B-roll advice>", "segment": "<optional S1/S2>", "timestamp": "<optional e.g. 0:04>"}}
- strengths: array of 1–4 specific positives (strings)
- suggestion: one-line top priority fix (must address highest-severity flaw if any)

Scoring rules:
- If ANY critical flaw exists, axis scores must reflect it (visual_quality and brand_voice usually ≤50)
- Do NOT inflate scores when critical flaws are present — a broken 2-segment JBL ad with wrong product is NOT 80+
- Penalize heavily: product mismatch, avatar/wardrobe drift across segments, format contradictions
- Do NOT compute composite/total_score — server computes weighted average and applies flaw caps
"""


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
    has_product: bool = True,
) -> str:
    ctx = prompt_kb.system_context_for(studio, max_chars=2500)
    kb = prompt_kb.scoring_rubric_context(max_chars=2000)
    feedback = prompt_kb.feedback_learnings_block(client_id=client_id, max_chars=800)
    return (
        f"{ctx}\n\n{kb}\n\n{feedback}\n\n"
        "You are a viral content analyst scoring a UGC video PLAN (script + motion prompts).\n"
        "Flag continuity risks BEFORE render — especially multi-segment Seedance plans.\n"
        "Not every video is a product ad — testimonials, lifestyle, and story UGC are valid.\n\n"
        f"{_ugc_flaw_checklist(video=False, has_product=has_product)}\n"
        f"{_episode_json_schema(video=False)}\n\n"
        f"PLATFORM: {platform}\n"
        f"## Platform calibration: {_platform_block(platform)}"
    )


def episode_video_system_prompt(
    *,
    studio: str = "ugc",
    platform: str = "tiktok",
    client_id: int | None = None,
    has_product: bool = True,
) -> str:
    """Rubric for post-render multimodal scoring — score what was SEEN/HEARD."""
    ctx = prompt_kb.system_context_for(studio, max_chars=2500)
    kb = prompt_kb.scoring_rubric_context(max_chars=2000)
    feedback = prompt_kb.feedback_learnings_block(client_id=client_id, max_chars=800)
    return (
        f"{ctx}\n\n{kb}\n\n{feedback}\n\n"
        "You watched the full rendered video (audio + visuals). "
        "Your job is QA — find real flaws, not cheerlead.\n"
        "Not every video is a product ad — score hook, retention, and authenticity on their merits.\n\n"
        f"{_ugc_flaw_checklist(video=True, has_product=has_product)}\n"
        f"{_episode_json_schema(video=True)}\n\n"
        f"PLATFORM: {platform}\n"
        f"## Platform calibration: {_platform_block(platform)}"
    )
