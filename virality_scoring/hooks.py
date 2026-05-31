"""Hook variant scoring — heuristic pre-filter + LLM batch."""

from __future__ import annotations

from virality_scoring.concept import score_concept_batch


def score_hook_heuristic(h: str) -> int:
    """Quick 0–100 hook score (length, curiosity words, specificity)."""
    score = 50
    n = len(h.split())
    if 8 <= n <= 15:
        score += 15
    elif n < 6 or n > 18:
        score -= 15
    if any(w in h.lower() for w in (
        "?", "!", "wait", "nobody", "secret", "why", "how", "what if",
        "i was today", "stop", "before", "literally",
    )):
        score += 15
    if any(c.isdigit() for c in h):
        score += 5
    if any(w in h.lower() for w in ("amazing", "great", "good", "nice", "very")):
        score -= 10
    return max(0, min(100, score))


def score_hooks_with_llm(
    hooks: list[str],
    *,
    concept: str = "",
    studio: str = "ugc",
    threshold: int = 75,
    client_id: int | None = None,
) -> list[dict]:
    """Rank hooks with heuristic pre-filter then LLM batch on top candidates."""
    if not hooks:
        return []

    ranked = sorted(
        [{"hook": h.strip(), "score_estimate": score_hook_heuristic(h)} for h in hooks if h.strip()],
        key=lambda x: x["score_estimate"],
        reverse=True,
    )
    top = ranked[: min(5, len(ranked))]
    items = [
        {"hook": row["hook"], "script": concept[:500], "style": studio, "angle": "hook_variant"}
        for row in top
    ]
    try:
        llm_scores = score_concept_batch(items, threshold=threshold, client_id=client_id)
    except Exception:
        return ranked

    by_idx = {row["idx"]: row for row in llm_scores}
    out: list[dict] = []
    for i, row in enumerate(top):
        llm = by_idx.get(i, {})
        total = llm.get("total_score") or row["score_estimate"]
        out.append({
            "hook": row["hook"],
            "score_estimate": int(total),
            "hook_score": llm.get("hook_score"),
            "retention_score": llm.get("retention_score"),
            "verdict": llm.get("verdict"),
            "suggestion": llm.get("suggestion") or ((llm.get("suggestions") or [None])[0] or ""),
        })
    out.sort(key=lambda x: x["score_estimate"], reverse=True)
    return out
