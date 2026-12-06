"""Verdict logic, composite weights, flaw caps, and gate normalization."""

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

EPISODE_DIMENSION_LABELS = {
    "hook_strength": "Hook strength",
    "retention_score": "Retention",
    "visual_quality": "Visual quality",
    "trend_match": "Trend match",
    "brand_voice": "Brand voice",
}

# Max composite when a critical flaw of this category is present
CRITICAL_FLAW_CAPS: dict[str, int] = {
    "product_mismatch": 60,
    "wrong_product": 60,
    "product_reference": 60,
    "avatar_drift": 55,
    "segment_continuity": 55,
    "continuity": 55,
    "wardrobe": 55,
    "format_incoherence": 65,
    "format_contradiction": 65,
    "object_teleport": 60,
    "held_object": 60,
    "aspect_ratio": 70,
    "prompt_mismatch": 65,
    "ai_artifact": 65,
    "caption_violation": 70,
}

MAJOR_FLAW_CAP = 75
DEFAULT_CRITICAL_CAP = 55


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


def _match_flaw_cap(category: str, caps: dict[str, int], default: int) -> int:
    cat = (category or "").strip().lower().replace(" ", "_").replace("-", "_")
    if not cat:
        return default
    if cat in caps:
        return caps[cat]
    for key, cap in caps.items():
        if key in cat or cat in key:
            return cap
    return default


def _normalize_flaw(raw: dict) -> dict | None:
    if not isinstance(raw, dict):
        return None
    severity = str(raw.get("severity") or "minor").strip().lower()
    if severity not in ("critical", "major", "minor"):
        severity = "minor"
    title = str(raw.get("title") or raw.get("issue") or "").strip()
    evidence = str(raw.get("evidence") or raw.get("detail") or "").strip()
    fix = str(raw.get("fix") or raw.get("action") or raw.get("suggestion") or "").strip()
    category = str(raw.get("category") or raw.get("type") or title).strip()
    if not title and not evidence:
        return None
    flaw: dict = {
        "severity": severity,
        "category": category or "general",
        "title": title or category or "Issue detected",
        "evidence": evidence,
        "fix": fix,
    }
    if raw.get("score_cap") is not None:
        try:
            flaw["score_cap"] = _clamp(raw["score_cap"])
        except (TypeError, ValueError):
            pass
    if raw.get("segment") is not None:
        flaw["segment"] = raw["segment"]
    if raw.get("timestamp") is not None:
        flaw["timestamp"] = str(raw["timestamp"])
    return flaw


def normalize_flaws(raw: list | None) -> list[dict]:
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for item in raw:
        flaw = _normalize_flaw(item) if isinstance(item, dict) else None
        if flaw:
            out.append(flaw)
    severity_order = {"critical": 0, "major": 1, "minor": 2}
    out.sort(key=lambda f: severity_order.get(f["severity"], 3))
    return out


def normalize_strengths(raw: list | None) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            out.append(item.strip())
        elif isinstance(item, dict):
            text = str(item.get("text") or item.get("strength") or "").strip()
            if text:
                out.append(text)
    return out[:8]


def normalize_dimensions(
    raw: list | None,
    axis_scores: dict[str, int],
) -> list[dict]:
    """Ensure per-dimension breakdown with evidence quotes."""
    by_key: dict[str, dict] = {}
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or item.get("axis") or "").strip()
            if key not in EPISODE_WEIGHTS:
                continue
            by_key[key] = {
                "key": key,
                "label": str(item.get("label") or EPISODE_DIMENSION_LABELS.get(key, key)),
                "score": _clamp(item.get("score", axis_scores.get(key, 0))),
                "evidence": str(item.get("evidence") or item.get("observation") or "").strip(),
            }

    dimensions: list[dict] = []
    for key in EPISODE_WEIGHTS:
        if key in by_key:
            dimensions.append(by_key[key])
        else:
            dimensions.append({
                "key": key,
                "label": EPISODE_DIMENSION_LABELS[key],
                "score": axis_scores.get(key, 0),
                "evidence": "",
            })
    return dimensions


def apply_flaw_caps(composite: int, flaws: list[dict]) -> tuple[int, list[str]]:
    """Lower composite based on flaw severity; return capped score and reasons."""
    cap = composite
    reasons: list[str] = []
    has_major = False

    for flaw in flaws:
        severity = flaw.get("severity", "minor")
        category = flaw.get("category", "")
        title = flaw.get("title", "Issue")

        if severity == "critical":
            flaw_cap = flaw.get("score_cap")
            if flaw_cap is None:
                flaw_cap = _match_flaw_cap(category, CRITICAL_FLAW_CAPS, DEFAULT_CRITICAL_CAP)
            else:
                flaw_cap = _clamp(flaw_cap)
            if flaw_cap < cap:
                cap = flaw_cap
                reasons.append(f"Critical: {title} (cap {flaw_cap})")
        elif severity == "major":
            has_major = True

    if has_major and cap > MAJOR_FLAW_CAP:
        cap = MAJOR_FLAW_CAP
        reasons.append(f"Major flaws present (cap {MAJOR_FLAW_CAP})")

    return cap, reasons


def _top_fix_from_flaws(flaws: list[dict], fallback: str = "") -> str:
    for flaw in flaws:
        if flaw.get("severity") in ("critical", "major") and flaw.get("fix"):
            return flaw["fix"]
    for flaw in flaws:
        if flaw.get("fix"):
            return flaw["fix"]
    return fallback


def finalize_episode_score(
    data: dict,
    *,
    threshold: int = 75,
    watched_video: bool = False,
) -> dict:
    """Normalize axes, enrich breakdown, apply flaw caps, set verdict."""
    out = normalize_score_dict(data, kind="episode")
    axis_scores = {k: out[k] for k in EPISODE_WEIGHTS if k in out}

    flaws = normalize_flaws(out.get("flaws") or out.get("issues"))
    strengths = normalize_strengths(out.get("strengths"))
    dimensions = normalize_dimensions(out.get("dimensions"), axis_scores)

    raw_composite = out["composite"]
    capped_composite, cap_reasons = apply_flaw_caps(raw_composite, flaws)
    out["composite"] = capped_composite
    out["total_score"] = capped_composite
    if raw_composite != capped_composite:
        out["raw_composite"] = raw_composite
        out["score_caps_applied"] = cap_reasons

    out["flaws"] = flaws
    out["strengths"] = strengths
    out["dimensions"] = dimensions

    suggestion = str(out.get("suggestion") or "").strip()
    if flaws and (not suggestion or watched_video):
        flaw_fix = _top_fix_from_flaws(flaws, suggestion)
        if flaw_fix:
            out["suggestion"] = flaw_fix
    elif suggestion:
        out["suggestion"] = suggestion
    else:
        out["suggestion"] = ""

    # Critical flaws should never auto-approve even if axis math is high
    has_critical = any(f.get("severity") == "critical" for f in flaws)
    if has_critical and out["composite"] >= threshold:
        out["verdict"] = "review" if out["composite"] >= threshold - 15 else "rework"
    else:
        out["verdict"] = apply_verdict(out["composite"], threshold)

    return out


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


def is_concept_rubric(score: dict | None) -> bool:
    """True when score uses pre-render concept axes (hook_score), not episode/video."""
    if not score:
        return False
    if score.get("watched_video") or score.get("analysis_source") == "video":
        return False
    if score.get("hook_strength") is not None:
        return False
    return "hook_score" in score or (
        "total_score" in score and "composite" not in score
    )


def effective_virality_score(ep: dict) -> dict:
    """Best score for gates/publish — video > script episode > concept; never stale concept-only."""
    cfg = ep.get("config") or {}
    if isinstance(cfg, str):
        import json
        try:
            cfg = json.loads(cfg)
        except (json.JSONDecodeError, TypeError):
            cfg = {}

    vs = cfg.get("virality_score") or {}
    cs = cfg.get("creative_score") or {}

    if vs.get("watched_video") or vs.get("analysis_source") == "video":
        return vs
    if vs.get("hook_strength") is not None:
        return vs
    if vs.get("composite") is not None and not is_concept_rubric(vs):
        return vs
    if vs.get("analysis_source") == "script" and vs.get("composite") is not None:
        return vs
    if cs:
        return cs
    if vs and not is_concept_rubric(vs):
        return vs
    return vs or cs or {}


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
