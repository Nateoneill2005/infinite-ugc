"""Tests for Seedance user format registry, DB CRUD, and style resolution."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import auth
import database as db
from seedance_format_registry import (
    FormatValidationError,
    render_format_prompt,
    substitute_placeholders,
    validate_format_payload,
    validate_rule_applicability,
)
from seedance_styles import get_seedance_style, list_seedance_styles


MINIMAL_CAPTURE_SPEC = {
    "phone_position": "handheld_outstretched",
    "camera_lens": "front_facing_selfie",
    "framing": "moving",
    "avatar_position": "walking_indoor",
}

MINIMAL_RULE_APPLICABILITY = {
    "apply_unchanged": [8, 9, 18, 19],
    "adapt": {"49": "mic proximity at arm distance"},
    "drop": [40],
    "replace": {"44": "visible outstretched selfie arm"},
}

MINIMAL_CANONICAL_BLOCK = {
    "format_declaration": "Vertical 9:16 walking selfie on iPhone, [GARMENT].",
    "camera_continuity_clause": "Front-facing selfie lens only, [GRIP_POINT].",
    "opening_shot_pattern": "Opens with @image_1, [IRIS_COLOR] irises.",
    "realism_guardrails": "Audio realism, four ambient sounds: [AMBIENT_SOUND_1].",
    "voice_direction_adaptation": "[PERSONA_TONE] conversational voice.",
    "final_spec_line": "Raw authentic feel, 9:16 vertical.",
}


def _minimal_format_payload(**overrides):
    payload = {
        "name": "Test Walking Format",
        "description": "Unit test format",
        "capture_spec": dict(MINIMAL_CAPTURE_SPEC),
        "rule_applicability": dict(MINIMAL_RULE_APPLICABILITY),
        "canonical_block": dict(MINIMAL_CANONICAL_BLOCK),
        "placeholders": [
            {"name": "GARMENT", "description": "Wardrobe"},
            {"name": "IRIS_COLOR", "description": "Iris color"},
        ],
        "test_renders_passed": 0,
        "version": "1.0.0",
        "continuation_mode": "walking_selfie_full",
        "camera_lift_s1": True,
        "walking": True,
    }
    payload.update(overrides)
    return payload


@pytest.fixture(autouse=True)
def _ensure_tables():
    db.ensure_seedance_user_styles_table()
    db.ensure_seedance_user_formats_table()
    auth.set_current_user(99001)


def test_validate_rule_applicability_requires_lists_and_objects():
    with pytest.raises(FormatValidationError):
        validate_rule_applicability({"apply_unchanged": []})
    out = validate_rule_applicability(MINIMAL_RULE_APPLICABILITY)
    assert 8 in out["apply_unchanged"]
    assert out["adapt"]["49"].startswith("mic proximity")


def test_validate_format_payload_rejects_missing_canonical_keys():
    bad = _minimal_format_payload()
    bad["canonical_block"] = {"format_declaration": "only one key"}
    with pytest.raises(FormatValidationError):
        validate_format_payload(bad)


def test_substitute_placeholders_leaves_unknown_brackets():
    text = "She wears [GARMENT] with [UNKNOWN_THING]."
    out = substitute_placeholders(text, {"GARMENT": "blue jersey"})
    assert "blue jersey" in out
    assert "[UNKNOWN_THING]" in out


def test_render_format_prompt_includes_lead_bias_and_values():
    fmt = validate_format_payload(_minimal_format_payload())
    prompt = render_format_prompt(
        fmt,
        {
            "GARMENT": "black tank top",
            "GRIP_POINT": "wrist visible at frame edge",
            "IRIS_COLOR": "hazel-brown",
            "AMBIENT_SOUND_1": "distant traffic",
            "PERSONA_TONE": "casual creator",
        },
    )
    assert prompt.startswith("UGC creator, iPhone handheld, real person on iPhone.")
    assert "black tank top" in prompt
    assert "hazel-brown" in prompt
    assert "[GARMENT]" not in prompt


def test_db_crud_roundtrip():
    validated = validate_format_payload(_minimal_format_payload())
    fid = db.create_seedance_user_format(**validated)
    row = db.get_seedance_user_format(fid)
    assert row is not None
    assert row["name"] == "Test Walking Format"
    assert row["capture_spec"]["framing"] == "moving"

    updated = db.update_seedance_user_format(
        fid,
        name="Renamed Format",
        test_renders_passed=2,
    )
    assert updated["name"] == "Renamed Format"
    assert updated["test_renders_passed"] == 2

    listed = db.list_seedance_user_formats()
    assert any(r["id"] == fid for r in listed)

    assert db.delete_seedance_user_format(fid) is True
    assert db.get_seedance_user_format(fid) is None


def test_get_seedance_style_resolves_user_format():
    validated = validate_format_payload(_minimal_format_payload(name="Dashboard Mount"))
    fid = db.create_seedance_user_format(**validated)
    style = get_seedance_style(f"user_format:{fid}")
    assert style is not None
    assert style["id"] == f"user_format:{fid}"
    assert style["format_override"] == "user_format"
    assert style["user_format_id"] == fid
    db.delete_seedance_user_format(fid)


def test_list_seedance_styles_includes_user_formats():
    validated = validate_format_payload(_minimal_format_payload(name="Listed Format"))
    fid = db.create_seedance_user_format(**validated)
    ids = {s["id"] for s in list_seedance_styles()}
    assert f"user_format:{fid}" in ids
    db.delete_seedance_user_format(fid)
