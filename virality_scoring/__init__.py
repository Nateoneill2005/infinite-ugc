"""Unified virality pre-score engine with feedback loop integration."""

from virality_scoring.concept import score_concept, score_concept_batch
from virality_scoring.episode import score_episode
from virality_scoring.hooks import score_hook_heuristic, score_hooks_with_llm
from virality_scoring.verdict import (
    apply_verdict,
    compute_concept_total,
    compute_episode_total,
    gate_total,
    normalize_score_dict,
)

__all__ = [
    "score_concept",
    "score_concept_batch",
    "score_episode",
    "score_hook_heuristic",
    "score_hooks_with_llm",
    "apply_verdict",
    "compute_concept_total",
    "compute_episode_total",
    "gate_total",
    "normalize_score_dict",
]
