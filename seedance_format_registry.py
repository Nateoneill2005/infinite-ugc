"""Seedance UGC format registry — validation, builtins, prompt rendering."""

from __future__ import annotations

import re
from typing import Any

CANONICAL_BLOCK_KEYS = (
    "format_declaration",
    "camera_continuity_clause",
    "opening_shot_pattern",
    "realism_guardrails",
    "voice_direction_adaptation",
    "final_spec_line",
)

CAPTURE_SPEC_KEYS = (
    "phone_position",
    "camera_lens",
    "framing",
    "avatar_position",
)

RULE_APPLICABILITY_KEYS = (
    "apply_unchanged",
    "adapt",
    "drop",
    "replace",
)

PLACEHOLDER_RE = re.compile(r"\[([A-Z0-9_]+)\]")

BUILTIN_FORMATS: list[dict[str, Any]] = [
    {
        "id": "builtin:walking_yapper",
        "source": "builtin",
        "name": "Walking Yapper (Handheld)",
        "description": "Default indoor walking selfie talking-head format.",
        "seedance_style_id": "walking_selfie_default",
        "version": "1.0.0",
        "test_renders_passed": 3,
        "locked_in_at": None,
    },
    {
        "id": "builtin:tripod_seated",
        "source": "builtin",
        "name": "Tripod Seated",
        "description": "Tabletop tripod — both hands free for eating, skincare, cooking.",
        "seedance_style_id": "tripod_seated",
        "version": "1.0.0",
        "test_renders_passed": 3,
        "locked_in_at": None,
    },
    {
        "id": "builtin:podcast_tripod",
        "source": "builtin",
        "name": "Podcast (Tripod Beside Mic)",
        "description": "Podcast clips with establishing S1 and lean continuations.",
        "seedance_style_id": "podcast_s1",
        "version": "1.0.0",
        "test_renders_passed": 3,
        "locked_in_at": None,
    },
    {
        "id": "builtin:b2b_desk_demo",
        "source": "builtin",
        "name": "B2B Seated Desk Demo",
        "description": "Tripod 3/4 angle — face + laptop screen, seated all segments.",
        "seedance_style_id": "b2b_desk_demo",
        "version": "1.0.0",
        "test_renders_passed": 3,
        "locked_in_at": None,
    },
]

BUILTIN_FORMAT_BY_ID = {f["id"]: f for f in BUILTIN_FORMATS}


class FormatValidationError(ValueError):
    """Raised when a user format payload fails validation."""


def user_format_public_id(format_id: int) -> str:
    return f"user_format:{int(format_id)}"


def parse_user_format_public_id(raw_id: str | None) -> int | None:
    text = (raw_id or "").strip()
    if text.startswith("user_format:"):
        text = text.split(":", 1)[1]
    if not text.isdigit():
        return None
    return int(text)


def get_builtin_format(fmt_id: str) -> dict | None:
    return BUILTIN_FORMAT_BY_ID.get((fmt_id or "").strip())


def list_builtin_format_summaries() -> list[dict]:
    return [dict(f) for f in BUILTIN_FORMATS]


def format_mode_from_capture_spec(spec: dict | None) -> str:
    spec = spec or {}
    explicit = (spec.get("format_mode") or "").strip().lower()
    if explicit in ("walking", "tripod", "b2b"):
        return explicit
    framing = (spec.get("framing") or "").strip().lower()
    avatar = (spec.get("avatar_position") or "").strip().lower()
    if "desk" in avatar or "dashboard" in (spec.get("phone_position") or "").lower():
        return "b2b" if "desk" in avatar else "tripod"
    if framing in ("static", "locked", "fixed"):
        return "tripod"
    return "walking"


def _rule_numbers(values: Any) -> list[int]:
    out: list[int] = []
    if not isinstance(values, list):
        return out
    for item in values:
        if isinstance(item, int):
            out.append(item)
        elif isinstance(item, str):
            m = re.search(r"\b(\d+)\b", item)
            if m:
                out.append(int(m.group(1)))
    return out


def validate_rule_applicability(data: Any) -> dict:
    if not isinstance(data, dict):
        raise FormatValidationError("rule_applicability must be an object")
    out: dict[str, Any] = {}
    for key in RULE_APPLICABILITY_KEYS:
        if key not in data:
            raise FormatValidationError(f"rule_applicability.{key} is required")
    apply_unchanged = data.get("apply_unchanged")
    if not isinstance(apply_unchanged, list):
        raise FormatValidationError("rule_applicability.apply_unchanged must be a list")
    out["apply_unchanged"] = _rule_numbers(apply_unchanged)
    adapt = data.get("adapt")
    if not isinstance(adapt, dict):
        raise FormatValidationError("rule_applicability.adapt must be an object")
    out["adapt"] = {str(k): str(v) for k, v in adapt.items()}
    drop = data.get("drop")
    if not isinstance(drop, list):
        raise FormatValidationError("rule_applicability.drop must be a list")
    out["drop"] = _rule_numbers(drop)
    replace = data.get("replace")
    if not isinstance(replace, dict):
        raise FormatValidationError("rule_applicability.replace must be an object")
    out["replace"] = {str(k): str(v) for k, v in replace.items()}
    return out


def validate_canonical_block(data: Any) -> dict:
    if not isinstance(data, dict):
        raise FormatValidationError("canonical_block must be an object")
    out: dict[str, str] = {}
    for key in CANONICAL_BLOCK_KEYS:
        val = data.get(key)
        if not isinstance(val, str) or not val.strip():
            raise FormatValidationError(f"canonical_block.{key} is required and must be non-empty text")
        out[key] = val.strip()
    return out


def validate_capture_spec(data: Any) -> dict:
    if not isinstance(data, dict):
        raise FormatValidationError("capture_spec must be an object")
    out: dict[str, Any] = {}
    for key in CAPTURE_SPEC_KEYS:
        val = data.get(key)
        if not isinstance(val, str) or not val.strip():
            raise FormatValidationError(f"capture_spec.{key} is required")
        out[key] = val.strip()
    if "format_mode" in data and data["format_mode"]:
        mode = str(data["format_mode"]).strip().lower()
        if mode not in ("walking", "tripod", "b2b"):
            raise FormatValidationError("capture_spec.format_mode must be walking, tripod, or b2b")
        out["format_mode"] = mode
    return out


def validate_placeholders(data: Any) -> list[dict]:
    if data is None:
        return []
    if not isinstance(data, list):
        raise FormatValidationError("placeholders must be a list")
    out: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            raise FormatValidationError("each placeholder must be an object")
        name = (item.get("name") or "").strip()
        if not name:
            raise FormatValidationError("placeholder.name is required")
        out.append(
            {
                "name": name,
                "description": (item.get("description") or "").strip(),
            }
        )
    return out


def validate_format_payload(payload: dict, *, partial: bool = False) -> dict:
    if not isinstance(payload, dict):
        raise FormatValidationError("payload must be an object")
    out: dict[str, Any] = {}
    if not partial or "name" in payload:
        name = (payload.get("name") or "").strip()
        if not name:
            raise FormatValidationError("name is required")
        out["name"] = name
    if "description" in payload or not partial:
        out["description"] = (payload.get("description") or "").strip()
    if not partial or "capture_spec" in payload:
        out["capture_spec"] = validate_capture_spec(payload.get("capture_spec"))
    if not partial or "rule_applicability" in payload:
        out["rule_applicability"] = validate_rule_applicability(payload.get("rule_applicability"))
    if not partial or "canonical_block" in payload:
        out["canonical_block"] = validate_canonical_block(payload.get("canonical_block"))
    if not partial or "placeholders" in payload:
        out["placeholders"] = validate_placeholders(payload.get("placeholders"))
    if "test_renders_passed" in payload or not partial:
        out["test_renders_passed"] = max(0, int(payload.get("test_renders_passed") or 0))
    if "locked_in_at" in payload or not partial:
        locked = payload.get("locked_in_at")
        out["locked_in_at"] = str(locked).strip() if locked else None
    if "version" in payload or not partial:
        version = (payload.get("version") or "1.0.0").strip() or "1.0.0"
        out["version"] = version
    if "seedance_style_id" in payload or not partial:
        sid = (payload.get("seedance_style_id") or "").strip() or None
        out["seedance_style_id"] = sid
    if "continuation_mode" in payload or not partial:
        out["continuation_mode"] = (
            (payload.get("continuation_mode") or "").strip() or "walking_selfie_full"
        )
    if "camera_lift_s1" in payload or not partial:
        out["camera_lift_s1"] = bool(payload.get("camera_lift_s1", True))
    if "walking" in payload or not partial:
        out["walking"] = bool(payload.get("walking", True))
    if "clip_duration_s" in payload or not partial:
        out["clip_duration_s"] = max(4, min(15, int(payload.get("clip_duration_s") or 15)))
    return out


def format_row_to_api(row: dict) -> dict:
    return {
        "id": user_format_public_id(int(row["id"])),
        "source": "user",
        "user_format_id": int(row["id"]),
        "name": row.get("name") or "",
        "description": row.get("description") or "",
        "capture_spec": row.get("capture_spec") or {},
        "rule_applicability": row.get("rule_applicability") or {},
        "canonical_block": row.get("canonical_block") or {},
        "placeholders": row.get("placeholders") or [],
        "test_renders_passed": int(row.get("test_renders_passed") or 0),
        "locked_in_at": row.get("locked_in_at"),
        "version": row.get("version") or "1.0.0",
        "seedance_style_id": row.get("seedance_style_id"),
        "continuation_mode": row.get("continuation_mode") or "walking_selfie_full",
        "camera_lift_s1": bool(row.get("camera_lift_s1")),
        "walking": bool(row.get("walking")),
        "clip_duration_s": int(row.get("clip_duration_s") or 15),
        "format_mode": format_mode_from_capture_spec(row.get("capture_spec") or {}),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def format_row_to_summary(row: dict) -> dict:
    full = format_row_to_api(row)
    return {
        "id": full["id"],
        "source": full["source"],
        "name": full["name"],
        "description": full["description"],
        "version": full["version"],
        "test_renders_passed": full["test_renders_passed"],
        "locked_in_at": full["locked_in_at"],
        "format_mode": full["format_mode"],
        "seedance_style_id": full.get("seedance_style_id"),
    }


def substitute_placeholders(text: str, values: dict[str, Any] | None) -> str:
    vals = values or {}

    def repl(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in vals and vals[key] is not None:
            return str(vals[key])
        return match.group(0)

    return PLACEHOLDER_RE.sub(repl, text or "")


def section_to_placeholder_values(section: dict | None) -> dict[str, Any]:
    section = section or {}
    mapping = {
        "PERSONA_TONE": section.get("persona_voice") or section.get("persona_tone"),
        "HEDGE_1": section.get("hedge_1"),
        "HEDGE_2": section.get("hedge_2"),
        "HEDGE_3": section.get("hedge_3"),
        "IRIS_COLOR": section.get("iris_color"),
        "PERSONA_FACE_IMPERFECTION": section.get("face_imperfection"),
        "LIGHT_SOURCE": section.get("light_source") or section.get("lighting"),
        "SETTING_ITEMS": section.get("setting_objects") or section.get("setting"),
        "AMBIENT_SOUND_1": section.get("ambient_sound_1"),
        "AMBIENT_SOUND_2": section.get("ambient_sound_2"),
        "AMBIENT_SOUND_3": section.get("ambient_sound_3"),
        "AMBIENT_SOUND_4": section.get("ambient_sound_4"),
        "GARMENT": section.get("wardrobe") or section.get("garment"),
        "HELD_OBJECT": section.get("held_object"),
        "GRIP_POINT": section.get("grip_description") or section.get("grip_point"),
        "DIALOGUE": section.get("script"),
    }
    out = {k: v for k, v in mapping.items() if v}
    extras = section.get("placeholder_values")
    if isinstance(extras, dict):
        out.update({k: v for k, v in extras.items() if v is not None})
    return out


def render_format_prompt(
    format_dict: dict,
    placeholder_values: dict[str, Any] | None = None,
    *,
    include_lead_bias: bool = True,
) -> str:
    block = format_dict.get("canonical_block") or {}
    parts = [
        block.get("format_declaration", ""),
        block.get("camera_continuity_clause", ""),
        block.get("opening_shot_pattern", ""),
        block.get("realism_guardrails", ""),
        block.get("voice_direction_adaptation", ""),
        block.get("final_spec_line", ""),
    ]
    body = "\n\n".join(p.strip() for p in parts if isinstance(p, str) and p.strip())
    rendered = substitute_placeholders(body, placeholder_values)
    if include_lead_bias:
        from seedance_prompt_builder import LEAD_POSITION_BIAS

        if not rendered.startswith(LEAD_POSITION_BIAS):
            rendered = f"{LEAD_POSITION_BIAS} {rendered}"
    return rendered.strip()
