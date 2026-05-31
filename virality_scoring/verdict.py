"""Verdict logic, composite weights, and gate normalization."""

from __future__ import annotations

# Pre-render concept rubric (hook / retention / trend / brand)
CONCEPT_WEIGHTS = {
    "hook_score": 0.35,
    "retention_score": 0.30,
    "trend_score": 0.20,
    "brand_score": 0.15,
}

# Episode rubric — retention + visual quality split
EPISODE_WEIGHTS = {
    "hook_strength": 0.35,
    "retention_score": 0.25,
    "visual_quality": 0.15,
    "trend_match": 0.15,
    "brand_voice": 0.10,
}


def _clamp(n: float) -> int:
    return max(0, min(100, round(float(n))))


def compute_concept_total(data: dict) -> int:
    total = 0.0
    for key, weight in CONCEPT_WEIGHTS.items():
        total += float(data.get(key) or 0) * weight
    return _clamp(total)


def compute_episode_total(data: dict) -> int:
    total = 0.0
    for key, weight in EPISODE_WEIGHTS.items():
        total += float(data.get(key) or 0) * weight
    return _clamp(total)


def apply_verdict(total: int, threshold: int = 75) -> str:
    if total >= threshold:
        return "auto_approve"
    if total >= threshold - 15:
        return "review"
    return "rework"


def gate_total(score: dict | None) -> float:
    """Normalized total for render/publish gates."""
    if not score:
        return 0.0
    for key in ("total_score", "composite"):
        val = score.get(key)
        if val is not None:
            return float(val)
    if all(k in score for k in CONCEPT_WEIGHTS):
        return float(compute_concept_total(score))
    if "hook_strength" in score:
        return float(compute_episode_total(score))
    return 0.0


def normalize_higgsfield_overall(raw: float | int | None) -> float:
    """Higgsfield may return 0–1 or 0–100."""
    if raw is None:
        return 0.0
    val = float(raw)
    if 0 < val <= 1.0:
        return val * 100.0
    return val


def normalize_score_dict(data: dict, *, kind: str = "concept") -> dict:
    """Ensure axis ints, computed total, and verdict."""
    out = dict(data)
    axis_keys = list(CONCEPT_WEIGHTS if kind == "concept" else EPISODE_WEIGHTS)
    for key in axis_keys:
        if key in out and out[key] is not None:
            out[key] = _clamp(out[key])
    if kind == "concept":
        out["total_score"] = compute_concept_total(out)
    else:
        out["composite"] = compute_episode_total(out)
        # Mirror concept keys for gate compatibility
        out.setdefault("hook_score", out.get("hook_strength"))
        out.setdefault("retention_score", out.get("retention_score"))
        out.setdefault("total_score", out["composite"])
    return out
