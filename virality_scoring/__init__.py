"""Unified virality pre-score engine with feedback loop integration."""

from virality_scoring.concept import score_concept, score_concept_batch
from virality_scoring.episode import score_episode
from virality_scoring.hooks import score_hook_heuristic, score_hooks_with_llm
from virality_scoring.verdict import (
    apply_flaw_caps,
    apply_verdict,
    compute_concept_total,
    compute_episode_total,
    effective_virality_score,
    finalize_episode_score,
    gate_total,
    is_concept_rubric,
    normalize_score_dict,
)
from virality_scoring.video import score_episode_video, video_scoring_available

__all__ = [
    "score_concept",
    "score_concept_batch",
    "score_episode",
    "score_episode_video",
    "score_hook_heuristic",
    "score_hooks_with_llm",
    "video_scoring_available",
    "apply_flaw_caps",
    "apply_verdict",
    "compute_concept_total",
    "compute_episode_total",
    "effective_virality_score",
    "finalize_episode_score",
    "gate_total",
    "is_concept_rubric",
    "normalize_score_dict",
]
