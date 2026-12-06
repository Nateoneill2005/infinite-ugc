"""Seedance UGC style registry (EX1–EX27 format selection guide)."""

from __future__ import annotations

import database as db
from seedance_format_registry import format_mode_from_capture_spec, user_format_public_id

SEEDANCE_STYLES: list[dict] = [
    {
        "id": "walking_selfie_default",
        "name": "Walking Selfie (default)",
        "ref": "EX1",
        "description": "Indoor/outdoor walking selfie with low-angle S1 camera lift.",
        "continuation_mode": "walking_selfie_full",
        "camera_lift_s1": True,
        "walking": True,
        "clip_duration_s": 15,
    },
    {
        "id": "car_reveal_static",
        "name": "Car Reveal (parked)",
        "ref": "EX3",
        "description": "Static phone propped in parked car — no walking.",
        "continuation_mode": "walking_selfie_full",
        "camera_lift_s1": False,
        "walking": False,
        "clip_duration_s": 15,
    },
    {
        "id": "coffee_shop_public",
        "name": "Coffee Shop / Public Space",
        "ref": "EX5",
        "description": "Public space walking selfie with blurred patrons.",
        "continuation_mode": "walking_selfie_full",
        "camera_lift_s1": True,
        "walking": True,
        "clip_duration_s": 15,
    },
    {
        "id": "mirror_selfie",
        "name": "Bathroom Mirror Selfie",
        "ref": "EX7",
        "description": "Phone visible in mirror — static, no low-angle rise.",
        "continuation_mode": "walking_selfie_full",
        "camera_lift_s1": False,
        "walking": False,
        "clip_duration_s": 15,
    },
    {
        "id": "tripod_fixed",
        "name": "Tripod Fixed Wide",
        "ref": "EX8",
        "description": "Phone propped across room, full body in frame.",
        "continuation_mode": "walking_selfie_full",
        "camera_lift_s1": False,
        "walking": True,
        "clip_duration_s": 15,
    },
    {
        "id": "grwm_vanity",
        "name": "GRWM Vanity",
        "ref": "EX10",
        "description": "Phone propped on vanity, slow product application (tripod, both hands free).",
        "continuation_mode": "tripod_seated_full",
        "format_override": "tripod_seated",
        "camera_lift_s1": False,
        "walking": False,
        "clip_duration_s": 15,
    },
    {
        "id": "walking_to_tripod_hybrid",
        "name": "Walking-to-Tripod Hybrid",
        "ref": "Rule65",
        "description": "Walk talking → set phone in pre-positioned tripod → two-handed desk product reveal.",
        "continuation_mode": "tripod_seated_full",
        "format_override": "walking_to_tripod_hybrid",
        "format_mode": "walking_to_tripod",
        "camera_lift_s1": True,
        "walking": True,
        "clip_duration_s": 15,
    },
    {
        "id": "tripod_seated",
        "name": "Tripod Seated (two-handed)",
        "ref": "Rule61",
        "description": "Tabletop tripod — both hands free for eating, skincare, cooking. Recommended for 5+ segments.",
        "continuation_mode": "tripod_seated_full",
        "format_override": "tripod_seated",
        "camera_lift_s1": False,
        "walking": False,
        "clip_duration_s": 15,
    },
    {
        "id": "b2b_desk_demo",
        "name": "B2B Seated Desk Demo",
        "ref": "EX25",
        "description": "Tripod 3/4 angle — face + laptop screen, seated all segments.",
        "continuation_mode": "tripod_seated_full",
        "format_override": "b2b_desk",
        "camera_lift_s1": False,
        "walking": False,
        "clip_duration_s": 15,
    },
    {
        "id": "podcast_s1",
        "name": "Podcast — Segment 1 (establishing)",
        "ref": "EX26",
        "description": "iPhone on tripod beside mic — full setting/wardrobe in S1 only.",
        "continuation_mode": "podcast_establishing",
        "camera_lift_s1": False,
        "walking": False,
        "clip_duration_s": 15,
    },
    {
        "id": "podcast_continuation",
        "name": "Podcast — Segment 2+ (lean)",
        "ref": "EX27",
        "description": "Lean continuation — no setting/wardrobe/mic redescription.",
        "continuation_mode": "podcast_lean",
        "camera_lift_s1": False,
        "walking": False,
        "clip_duration_s": 15,
    },
]

SEEDANCE_STYLE_BY_ID = {s["id"]: s for s in SEEDANCE_STYLES}

# SKILL v3 Rule 61: auto tripod for long multi-clip stitches
TRIPOD_AUTO_MIN_SECTIONS = 5
TRIPOD_AUTO_MIN_DURATION_S = 60
_STYLES_AUTO_UPGRADE_TO_TRIPOD = frozenset(
    {
        "walking_selfie_default",
        "coffee_shop_public",
        "tripod_fixed",
        "car_reveal_static",
        "mirror_selfie",
    }
)


def _normalize_user_style(row: dict) -> dict:
    sid = f"user:{int(row['id'])}"
    out = {
        "id": sid,
        "name": row.get("name") or "Custom Style",
        "ref": row.get("ref") or "CUSTOM",
        "description": row.get("description") or "",
        "continuation_mode": row.get("continuation_mode") or "walking_selfie_full",
        "camera_lift_s1": bool(row.get("camera_lift_s1")),
        "walking": bool(row.get("walking")),
        "clip_duration_s": int(row.get("clip_duration_s") or 15),
        "user_style": True,
        "user_style_id": int(row["id"]),
    }
    if row.get("format_override"):
        out["format_override"] = row["format_override"]
    extras = row.get("prompt_extras")
    if isinstance(extras, dict) and extras:
        out["prompt_extras"] = extras
    return out


def _parse_user_style_id(style_id: str | None) -> int | None:
    raw = (style_id or "").strip()
    if raw.startswith("user:"):
        raw = raw.split(":", 1)[1]
    if not raw.isdigit():
        return None
    return int(raw)


def _parse_user_format_id(style_id: str | None) -> int | None:
    raw = (style_id or "").strip()
    if raw.startswith("user_format:"):
        raw = raw.split(":", 1)[1]
    if not raw.isdigit():
        return None
    return int(raw)


def _normalize_user_format(row: dict) -> dict:
    fid = int(row["id"])
    capture = row.get("capture_spec") or {}
    mode = format_mode_from_capture_spec(capture)
    out = {
        "id": user_format_public_id(fid),
        "name": row.get("name") or "Custom Format",
        "ref": "CUSTOM",
        "description": row.get("description") or "",
        "continuation_mode": row.get("continuation_mode") or "walking_selfie_full",
        "camera_lift_s1": bool(row.get("camera_lift_s1")),
        "walking": bool(row.get("walking")),
        "clip_duration_s": int(row.get("clip_duration_s") or 15),
        "format_override": "user_format",
        "format_mode": mode,
        "user_format": True,
        "user_format_id": fid,
    }
    linked = (row.get("seedance_style_id") or "").strip()
    if linked:
        out["linked_seedance_style_id"] = linked
    return out


def get_seedance_style(style_id: str) -> dict | None:
    sid = (style_id or "").strip()
    built_in = SEEDANCE_STYLE_BY_ID.get(sid)
    if built_in:
        return built_in
    user_format_id = _parse_user_format_id(sid)
    if user_format_id is not None:
        row = db.get_seedance_user_format(user_format_id)
        return _normalize_user_format(row) if row else None
    user_style_id = _parse_user_style_id(sid)
    if user_style_id is None:
        return None
    row = db.get_seedance_user_style(user_style_id)
    return _normalize_user_style(row) if row else None


def list_seedance_styles(*, include_user_formats: bool = True) -> list[dict]:
    builtins = list(SEEDANCE_STYLES)
    users = [_normalize_user_style(r) for r in db.list_seedance_user_styles()]
    styles = builtins + users
    if include_user_formats:
        formats = [_normalize_user_format(r) for r in db.list_seedance_user_formats()]
        styles.extend(formats)
    return styles


def effective_seedance_style_id(
    style_id: str | None,
    *,
    num_sections: int = 1,
    duration_s: int = 15,
    avatar_style: str | None = None,
) -> str:
    """Apply SKILL v3 auto-tripod for 5+ segments or 60s+ when style is still default walking."""
    sid = (style_id or "").strip()
    if not sid:
        base = resolve_seedance_style(None, avatar_style)
        sid = base["id"]
    if num_sections >= TRIPOD_AUTO_MIN_SECTIONS or int(duration_s or 0) >= TRIPOD_AUTO_MIN_DURATION_S:
        if sid in _STYLES_AUTO_UPGRADE_TO_TRIPOD:
            return "tripod_seated"
    return sid


def resolve_seedance_style(
    style_id: str | None,
    avatar_style: str | None = None,
    *,
    num_sections: int | None = None,
    duration_s: int | None = None,
) -> dict:
    sid = (style_id or "").strip()
    if num_sections is not None or duration_s is not None:
        sid = effective_seedance_style_id(
            sid or None,
            num_sections=int(num_sections or 1),
            duration_s=int(duration_s or 15),
            avatar_style=avatar_style,
        )
    if sid:
        found = get_seedance_style(sid)
        if found:
            return found
    av = (avatar_style or "").strip().lower()
    if av in ("yapper", "ugc_talking_head", "product_demo"):
        return SEEDANCE_STYLE_BY_ID["walking_selfie_default"]
    return SEEDANCE_STYLE_BY_ID["walking_selfie_default"]


def seedance_sections_for_duration(duration_s: int, clip_duration_s: int = 15) -> int:
    dur = max(1, int(duration_s or 15))
    clip = max(4, min(15, int(clip_duration_s or 15)))
    return max(1, min(10, (dur + clip - 1) // clip))
