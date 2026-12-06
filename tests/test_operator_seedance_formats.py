"""Unit tests for Operator Seedance format actions."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import auth
import database as db

# Avoid full schema init when importing server in unit tests (local DB may lag migrations).
db.init_db = lambda: (
    db.ensure_seedance_user_styles_table(),
    db.ensure_seedance_user_formats_table(),
)
import server  # noqa: E402
from seedance_format_registry import validate_format_payload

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
        "name": "Operator Test Format",
        "description": "Operator handler test",
        "capture_spec": dict(MINIMAL_CAPTURE_SPEC),
        "rule_applicability": dict(MINIMAL_RULE_APPLICABILITY),
        "canonical_block": dict(MINIMAL_CANONICAL_BLOCK),
        "placeholders": [{"name": "GARMENT", "description": "Wardrobe"}],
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
    auth.set_current_user(99002)


def test_list_seedance_formats_includes_builtins():
    result = server._operator_action_list_seedance_formats({})
    assert result["builtin_count"] >= 4
    ids = {f["id"] for f in result["formats"]}
    assert "builtin:walking_yapper" in ids


def test_create_get_update_delete_format_roundtrip():
    body = validate_format_payload(_minimal_format_payload(name="Op Roundtrip"))
    created = server._operator_action_create_seedance_format(body)
    fmt_id = created["format_id"]
    assert fmt_id.startswith("user_format:")
    assert created["style_id"] == fmt_id

    fetched = server._operator_action_get_seedance_format({"format_id": fmt_id})
    assert fetched["format"]["name"] == "Op Roundtrip"

    updated = server._operator_action_update_seedance_format(
        {"format_id": fmt_id, "name": "Op Renamed", "test_renders_passed": 1}
    )
    assert updated["format"]["name"] == "Op Renamed"
    assert updated["format"]["test_renders_passed"] == 1

    preview = server._operator_action_preview_seedance_format(
        {
            "format_id": fmt_id,
            "placeholder_values": {"GARMENT": "red hoodie", "IRIS_COLOR": "brown"},
        }
    )
    assert "motion_prompt" in preview
    assert "red hoodie" in preview["motion_prompt"]

    applied = server._operator_action_apply_seedance_format(
        {"format_id": fmt_id, "duration_s": 45, "concept": "Test concept"}
    )
    assert applied["studio_context"]["seedance_style_id"] == fmt_id
    assert applied["studio_context"]["num_sections"] >= 3
    assert applied["navigate"]["seedance_style_id"] == fmt_id

    deleted = server._operator_action_delete_seedance_format({"format_id": fmt_id})
    assert deleted["ok"] is True
    with pytest.raises(ValueError, match="not found"):
        server._operator_action_get_seedance_format({"format_id": fmt_id})


def test_fork_user_format_creates_copy():
    body = validate_format_payload(_minimal_format_payload(name="Fork Source"))
    created = server._operator_action_create_seedance_format(body)
    source_id = created["format_id"]

    forked = server._operator_action_fork_seedance_format(
        {"source_format_id": source_id, "name": "Fork Copy"}
    )
    assert forked["format_id"] != source_id
    assert forked["format"]["name"] == "Fork Copy"
    assert forked["format"]["canonical_block"]["format_declaration"]

    server._operator_action_delete_seedance_format({"format_id": source_id})
    server._operator_action_delete_seedance_format({"format_id": forked["format_id"]})


def test_fork_builtin_raises_with_guide_hint():
    with pytest.raises(ValueError, match="Built-in formats are read-only"):
        server._operator_action_fork_seedance_format(
            {"source_format_id": "builtin:walking_yapper"}
        )


def test_create_validation_includes_guide_excerpt():
    with pytest.raises(ValueError, match="Format creation guide excerpt"):
        server._operator_action_create_seedance_format({"name": "Incomplete"})


def test_apply_builtin_format_uses_linked_style():
    result = server._operator_action_apply_seedance_format(
        {"format_id": "builtin:walking_yapper", "duration_s": 30}
    )
    assert result["studio_context"]["seedance_style_id"] == "walking_selfie_default"
    assert result["studio_context"]["num_sections"] >= 2
