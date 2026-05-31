"""Unit tests for virality scoring module."""

from virality_scoring.verdict import (
    apply_verdict,
    compute_concept_total,
    compute_episode_total,
    gate_total,
    normalize_higgsfield_overall,
)


def test_apply_verdict_tiers():
    assert apply_verdict(80, 75) == "auto_approve"
    assert apply_verdict(70, 75) == "review"
    assert apply_verdict(50, 75) == "rework"


def test_compute_concept_total_weights():
    data = {
        "hook_score": 100,
        "retention_score": 100,
        "trend_score": 100,
        "brand_score": 100,
    }
    assert compute_concept_total(data) == 100


def test_compute_episode_total_weights():
    data = {
        "hook_strength": 80,
        "retention_score": 70,
        "visual_quality": 60,
        "trend_match": 50,
        "brand_voice": 40,
    }
    total = compute_episode_total(data)
    assert 50 <= total <= 70


def test_gate_total_prefers_total_score():
    assert gate_total({"total_score": 88, "composite": 40}) == 88.0
    assert gate_total({"composite": 72}) == 72.0


def test_gate_total_from_concept_axes():
    score = {
        "hook_score": 80,
        "retention_score": 80,
        "trend_score": 80,
        "brand_score": 80,
    }
    assert gate_total(score) == 80.0


def test_normalize_higgsfield_overall_fraction():
    assert normalize_higgsfield_overall(0.82) == 82.0
    assert normalize_higgsfield_overall(82) == 82.0
