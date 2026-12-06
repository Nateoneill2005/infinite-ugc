"""Tests for SKILL v3 style resolution."""

from seedance_styles import (
    effective_seedance_style_id,
    get_seedance_style,
    resolve_seedance_style,
)


def test_auto_tripod_for_five_segments():
    assert effective_seedance_style_id(
        "walking_selfie_default",
        num_sections=5,
        duration_s=45,
    ) == "tripod_seated"


def test_no_auto_tripod_for_short_walking():
    assert effective_seedance_style_id(
        "walking_selfie_default",
        num_sections=2,
        duration_s=30,
    ) == "walking_selfie_default"


def test_grwm_uses_tripod_format_override():
    style = get_seedance_style("grwm_vanity")
    assert style["continuation_mode"] == "tripod_seated_full"
    assert style["format_override"] == "tripod_seated"


def test_b2b_uses_b2b_desk_override():
    style = get_seedance_style("b2b_desk_demo")
    assert style["format_override"] == "b2b_desk"
    assert style["continuation_mode"] == "tripod_seated_full"


def test_resolve_applies_auto_tripod():
    style = resolve_seedance_style(
        "walking_selfie_default",
        num_sections=6,
        duration_s=90,
    )
    assert style["id"] == "tripod_seated"
