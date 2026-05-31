"""Pre-render concept scoring."""

from __future__ import annotations

import json

from virality_scoring.llm import score_with_json
from virality_scoring.rubric import concept_batch_system_prompt, concept_system_prompt
from virality_scoring.verdict import apply_verdict, compute_concept_total, normalize_score_dict


def _finalize_concept(data: dict, threshold: int) -> dict:
    out = normalize_score_dict(data, kind="concept")
    out["verdict"] = apply_verdict(out["total_score"], threshold)
    if not out.get("top_strength"):
        out["top_strength"] = ""
    suggestions = out.get("suggestions")
    if isinstance(suggestions, str):
        out["suggestions"] = [suggestions]
    elif not isinstance(suggestions, list):
        out["suggestions"] = []
    return out


def score_concept(
    *,
    hook: str = "",
    script: str = "",
    angle: str = "",
    style: str = "ugc_talking_head",
    niche: str = "",
    platform: str = "tiktok",
    threshold: int = 75,
    client_id: int | None = None,
) -> dict:
    if not hook and not script:
        raise ValueError("hook or script required")

    system = concept_system_prompt(
        platform=platform, style=style, niche=niche, client_id=client_id,
    )
    content = (
        f"PLATFORM: {platform}\nSTYLE: {style}\n"
        f"{('NICHE: ' + niche + chr(10)) if niche else ''}"
        f"ANGLE: {angle}\nHOOK: {hook}\nSCRIPT: {script[:4000]}"
    )
    data = score_with_json(system, content, temperature=0.3)
    return _finalize_concept(data, threshold)


def score_concept_batch(
    items: list[dict],
    *,
    threshold: int = 75,
    client_id: int | None = None,
) -> list[dict]:
    if not items:
        return []

    system = concept_batch_system_prompt(client_id=client_id)
    items_text = "\n".join(
        f"[{i}] Hook: {it.get('hook', '')} | Script: {it.get('script', '')[:200]} | "
        f"Angle: {it.get('angle', '')} | Style: {it.get('style', 'ugc')} | "
        f"Platform: {it.get('platform', it.get('target_platform', 'tiktok'))}"
        for i, it in enumerate(items)
    )
    parsed = score_with_json(system, items_text, temperature=0.25)
    scores = parsed.get("scores", [])
    if not isinstance(scores, list):
        scores = []

    results: list[dict] = []
    for s in scores:
        if not isinstance(s, dict):
            continue
        idx = int(s.get("idx", len(results)))
        row = {
            "idx": idx,
            "hook_score": s.get("hook_score", 0),
            "retention_score": s.get("retention_score", 0),
            "trend_score": s.get("trend_score", 0),
            "brand_score": s.get("brand_score", 0),
            "suggestion": s.get("suggestion", ""),
        }
        row = _finalize_concept(row, threshold)
        results.append(row)

    results.sort(key=lambda x: x.get("total_score", 0), reverse=True)
    for rank, row in enumerate(results, 1):
        row["rank"] = rank
    return results
