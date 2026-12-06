"""URL → Ad Seedance prompt assembly — SKILL v3 builder, not raw LLM prose."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

URL_TO_AD_DURATION_S = 30
URL_TO_AD_NUM_SECTIONS = 2


PURE_TRIPOD_TRIGGERS = (
    "skincare", "makeup", "eat", "food", "cook", "apply", "cream", "serum",
    "unbox", "demo", "laptop", "saas", "software", "app",
)

HYBRID_TRIPOD_TRIGGERS = (
    "speaker", "headphone", "earbud", "bluetooth", "earphones",
    "over-ear", "on-ear",
)

DESK_INTERACTION_TRIGGERS = (
    "pick up",
    "picks up",
    "picked up",
    "lift",
    "lifts",
    "lifted",
    "from the desk",
    "from her desk",
    "on the desk",
    "on her desk",
    "grab",
    "grabs",
    "reach for",
    "reaches for",
    "headphones from",
    "product from",
    "unbox",
    "unboxing",
)


def _text_blob(*parts: str | None) -> str:
    return " ".join((p or "").strip() for p in parts if (p or "").strip()).lower()


def dialogue_needs_tripod(text: str) -> bool:
    """Desk lift / two-handed product reveal in spoken or action cues (Rule 61/65)."""
    blob = _text_blob(text)
    return any(t in blob for t in DESK_INTERACTION_TRIGGERS)


def product_needs_walking_to_tripod(analysis: dict, fields: dict | None = None) -> bool:
    """Desk product reveal after walking — Rule 65 hybrid (headphones, speakers)."""
    hooks = analysis.get("hooks") or []
    hook_text = ""
    if hooks and isinstance(hooks[0], dict):
        hook_text = (hooks[0].get("full_script") or hooks[0].get("hook_text") or "").strip()
    blob = _text_blob(
        json.dumps(
            {k: analysis.get(k) for k in ("product_name", "product_description", "key_benefits")},
            ensure_ascii=False,
        ),
        hook_text,
        (fields or {}).get("dialogue_with_action_cues"),
        (fields or {}).get("dialogue_block"),
        (fields or {}).get("two_handed_action"),
        (fields or {}).get("hand_object_arrangement"),
    )
    if any(t in blob for t in HYBRID_TRIPOD_TRIGGERS):
        return True
    if dialogue_needs_tripod(blob) and not any(t in blob for t in PURE_TRIPOD_TRIGGERS):
        return True
    return False


def resolve_style_id(analysis: dict, *, fields: dict | None = None) -> str:
    blob = json.dumps(
        {
            k: analysis.get(k)
            for k in ("product_name", "product_description", "key_benefits")
        },
        ensure_ascii=False,
    ).lower()
    if "saas" in blob or "b2b" in blob or "enterprise software" in blob:
        return "b2b_desk_demo"
    if product_needs_walking_to_tripod(analysis, fields=fields):
        return "walking_to_tripod_hybrid"
    if product_needs_tripod(analysis, fields=fields):
        return "tripod_seated"
    return "walking_selfie_default"


def product_needs_tripod(analysis: dict, fields: dict | None = None) -> bool:
    """Two-handed demo / eating / skincare seated from start → tripod (Rule 61)."""
    if product_needs_walking_to_tripod(analysis, fields=fields):
        return False
    hooks = analysis.get("hooks") or []
    hook_text = ""
    if hooks and isinstance(hooks[0], dict):
        hook_text = (hooks[0].get("full_script") or hooks[0].get("hook_text") or "").strip()
    blob = _text_blob(
        json.dumps(
            {k: analysis.get(k) for k in ("product_name", "product_description", "key_benefits")},
            ensure_ascii=False,
        ),
        hook_text,
        (fields or {}).get("dialogue_with_action_cues"),
        (fields or {}).get("dialogue_block"),
        (fields or {}).get("two_handed_action"),
        (fields or {}).get("hand_object_arrangement"),
    )
    if any(t in blob for t in PURE_TRIPOD_TRIGGERS):
        return True
    return dialogue_needs_tripod(blob)


def resolve_multisegment_styles(
    analysis: dict,
    *,
    fields: dict | None = None,
    num_sections: int = URL_TO_AD_NUM_SECTIONS,
) -> tuple[str, str]:
    """Return (segment_1_style_id, segment_2_style_id) for URL → Ad multi-clip ads."""
    single = resolve_style_id(analysis, fields=fields)
    if int(num_sections or 1) < 2:
        return single, single
    s1 = "walking_selfie_default"
    if single == "b2b_desk_demo":
        return "b2b_desk_demo", "b2b_desk_demo"
    if product_needs_tripod(analysis, fields=fields) or product_needs_walking_to_tripod(
        analysis, fields=fields
    ):
        return s1, "tripod_seated"
    return s1, "walking_selfie_default"


def _s1_dialogue_from_fields(fields: dict) -> str:
    return (
        fields.get("s1_dialogue_with_action_cues")
        or fields.get("dialogue_with_action_cues")
        or fields.get("dialogue_block")
        or ""
    ).strip()


def _default_s2_dialogue(analysis: dict, fields: dict | None = None) -> str:
    product = ((fields or {}).get("product_name") or analysis.get("product_name") or "this").strip()
    cta = (analysis.get("suggested_cta") or f"Go grab {product}.").strip()
    benefits = analysis.get("key_benefits") or []
    benefit_line = str(benefits[0]).strip() if benefits else f"this {product} is actually worth it"
    needs_desk = product_needs_tripod(analysis, fields=fields) or product_needs_walking_to_tripod(
        analysis, fields=fields
    )
    if needs_desk:
        return (
            f'"Okay so this is the {product}," she picks it up from the desk with both hands and lifts it into frame. '
            f'then a beat then "{benefit_line}," she leans toward the lens. '
            f'then a beat then "{cta}"'
        )
    return (
        f'"And honestly — {benefit_line}," she holds {product} up toward the camera. '
        f'then a beat then "{cta}"'
    )


def _s2_dialogue_from_fields(fields: dict, analysis: dict) -> str:
    text = (fields.get("s2_dialogue_with_action_cues") or "").strip()
    return text or _default_s2_dialogue(analysis, fields)


def _quoted_dialogue_lines(text: str) -> list[str]:
    """Extract double-quoted spoken lines from dialogue + action cue blocks."""
    if not (text or "").strip():
        return []
    return [m.group(1).strip() for m in re.finditer(r'"([^"]+)"', text) if m.group(1).strip()]


def _cta_phrases(analysis: dict) -> list[str]:
    cta = (analysis.get("suggested_cta") or "").strip()
    phrases: list[str] = []
    if cta:
        phrases.append(cta.lower())
        for part in re.split(r"[,.\-–—]", cta):
            part = part.strip().lower()
            if len(part) >= 4:
                phrases.append(part)
    phrases.extend(
        p
        for p in (
            "link in bio",
            "grab yours",
            "shop now",
            "get yours",
            "order now",
            "try it",
            "go get",
        )
    )
    return phrases


def _line_looks_like_cta(line: str, analysis: dict) -> bool:
    low = line.lower()
    return any(p and p in low for p in _cta_phrases(analysis))


def _line_looks_like_product_reveal(line: str, product_name: str) -> bool:
    low = line.lower()
    if product_name and product_name.lower() in low:
        if any(
            t in low
            for t in (
                "this is",
                "check out",
                "look at",
                "here is",
                "here's",
                "got the",
                "i got",
                "picked up",
                "picks up",
                "lift",
                "lifts",
                "from the desk",
            )
        ):
            return True
    return dialogue_needs_tripod(line)


def _sanitize_s1_dialogue(text: str, analysis: dict, *, product_name: str = "") -> str:
    """Hook + body only — strip CTA and product-reveal beats (multi-clip S1)."""
    raw = (text or "").strip()
    if not raw:
        return raw
    pname = (product_name or analysis.get("product_name") or "").strip()
    lines = _quoted_dialogue_lines(raw)
    if lines:
        kept: list[str] = []
        for line in lines:
            if _line_looks_like_cta(line, analysis):
                continue
            if pname and _line_looks_like_product_reveal(line, pname):
                continue
            kept.append(line)
            if len(kept) >= 2:
                break
        if kept:
            parts = [f'"{ln}"' for ln in kept]
            tail = re.sub(r'"[^"]*"', "", raw)
            tail = re.sub(r"\s+", " ", tail).strip()
            if tail:
                return " ".join(parts) + " " + tail
            return " ".join(parts)
    for phrase in _cta_phrases(analysis):
        if phrase:
            raw = re.sub(re.escape(phrase), "", raw, flags=re.I)
    return re.sub(r"\s{2,}", " ", raw).strip()


def _sanitize_s2_dialogue(text: str, analysis: dict) -> str:
    """Product reveal + benefit + CTA — drop repeated S1 hook openers."""
    raw = (text or "").strip()
    if not raw:
        return raw
    hooks = analysis.get("hooks") or []
    hook_open = ""
    if hooks and isinstance(hooks[0], dict):
        hook_open = (hooks[0].get("hook_text") or "").strip().lower()
    lines = _quoted_dialogue_lines(raw)
    if lines and hook_open:
        filtered = [ln for ln in lines if hook_open not in ln.lower()[: max(12, len(hook_open))]]
        if filtered:
            parts = [f'"{ln}"' for ln in filtered[:3]]
            tail = re.sub(r'"[^"]*"', "", raw)
            tail = re.sub(r"\s+", " ", tail).strip()
            if tail:
                return " ".join(parts) + " " + tail
            return " ".join(parts)
    return raw


def _split_per_line_delivery(
    delivery: str,
    s1_dialogue: str,
    s2_dialogue: str,
) -> tuple[str, str]:
    """Map per-line delivery notes to the segment that contains each quoted line."""
    notes = (delivery or "").strip()
    if not notes:
        return "", ""
    chunks = re.split(r'(?="[^"]+"\s+delivered)', notes)
    if len(chunks) <= 1:
        return notes, ""
    s1_keys = {ln.lower()[:40] for ln in _quoted_dialogue_lines(s1_dialogue)}
    s2_keys = {ln.lower()[:40] for ln in _quoted_dialogue_lines(s2_dialogue)}
    s1_parts: list[str] = []
    s2_parts: list[str] = []
    for chunk in chunks:
        piece = chunk.strip()
        if not piece:
            continue
        qm = re.search(r'"([^"]+)"', piece)
        key = (qm.group(1).strip().lower()[:40] if qm else "")
        if key and any(key in sk or sk in key for sk in s2_keys):
            s2_parts.append(piece)
        elif key and any(key in sk or sk in key for sk in s1_keys):
            s1_parts.append(piece)
        elif s2_parts and not s1_parts:
            s1_parts.append(piece)
        else:
            s2_parts.append(piece)
    return " ".join(s1_parts).strip(), " ".join(s2_parts).strip()


def _infer_s1_dialogue_from_hook(analysis: dict) -> str:
    hooks = analysis.get("hooks") or []
    if not hooks or not isinstance(hooks[0], dict):
        return ""
    hook = (hooks[0].get("hook_text") or "").strip()
    full = (hooks[0].get("full_script") or "").strip()
    if not hook and not full:
        return ""
    lines = _quoted_dialogue_lines(full) if full else []
    if lines:
        body = [ln for ln in lines if hook.lower() not in ln.lower()][:2]
        if hook and all(hook.lower() not in ln.lower() for ln in body):
            body = [hook] + body
        elif hook:
            body = [hook]
        kept = body[:2]
        return " ".join(f'"{ln}"' for ln in kept) + " she walks with the phone in her outstretched arm."
    if hook:
        return f'"{hook}" she walks with the phone in her outstretched arm.'
    return ""


_S1_CREATIVE_FIELD_KEYS = (
    "setting",
    "wardrobe",
    "persona_voice",
    "per_line_delivery",
    "lighting",
    "setting_objects",
    "environmental_life",
    "iris_color",
    "face_imperfection",
    "expression_arc",
    "opening_expression",
    "delivery_energy",
    "walk_direction",
    "held_object_walking",
    "ambient_sound_1",
    "ambient_sound_2",
    "ambient_sound_3",
    "ambient_sound_4",
)

_S2_PRODUCT_FIELD_KEYS = (
    "held_object",
    "grip_description",
    "two_handed_action",
    "hand_object_arrangement",
    "product_name",
    "seated_at",
    "screen_ui_shape",
    "product_gesture",
)


def _apply_url_to_ad_multisegment_plan(
    plan: dict,
    *,
    fields: dict,
    analysis: dict,
    num_sections: int,
) -> dict:
    """Split hook vs product/CTA across segments with per-segment Seedance styles."""
    if int(num_sections or 1) < 2:
        return plan
    sections = list(plan.get("sections") or [])
    while len(sections) < num_sections:
        sections.append(
            {
                "label": f"Segment {len(sections) + 1}",
                "script": "",
                "duration_s": min(15, max(8, URL_TO_AD_DURATION_S // num_sections)),
            }
        )
    s1_style, s2_style = resolve_multisegment_styles(
        analysis, fields=fields, num_sections=num_sections
    )
    pname = (fields.get("product_name") or analysis.get("product_name") or "").strip()
    s1_dialogue = _sanitize_s1_dialogue(
        _s1_dialogue_from_fields(fields) or _infer_s1_dialogue_from_hook(analysis) or _default_hook_dialogue(analysis),
        analysis,
        product_name=pname,
    )
    s2_dialogue = _sanitize_s2_dialogue(
        _s2_dialogue_from_fields(fields, analysis),
        analysis,
    )
    s1_delivery, s2_delivery = _split_per_line_delivery(
        (fields.get("per_line_delivery") or "").strip(),
        s1_dialogue,
        s2_dialogue,
    )

    s1 = sections[0]
    s1.update({k: v for k, v in fields.items() if k in _S1_CREATIVE_FIELD_KEYS and v})
    s1["script"] = s1_dialogue
    s1["dialogue_with_action_cues"] = s1_dialogue
    s1["dialogue_block"] = s1_dialogue
    if s1_delivery:
        s1["per_line_delivery"] = s1_delivery
    s1["seedance_style_id"] = s1_style
    s1["segment_role"] = "establishing"
    s1["label"] = "Hook"
    for k in (
        "two_handed_action",
        "held_object",
        "held_object_walking",
        "grip_description",
        "hand_object_arrangement",
        "product_name",
        "seated_at",
        "motion_prompt",
    ):
        s1.pop(k, None)
    if not s1.get("held_object_walking"):
        s1["held_object_walking"] = (
            fields.get("held_object_walking")
            or "a tall glass of iced coffee with visible condensation in her free hand at chest level"
        )

    s2 = sections[1]
    s2.update({k: v for k, v in fields.items() if k in _S1_CREATIVE_FIELD_KEYS + _S2_PRODUCT_FIELD_KEYS and v})
    s2["script"] = s2_dialogue
    s2["dialogue_with_action_cues"] = s2_dialogue
    s2["dialogue_block"] = s2_dialogue
    if s2_delivery:
        s2["per_line_delivery"] = s2_delivery
    elif s1_delivery and (fields.get("per_line_delivery") or "").strip():
        s2.pop("per_line_delivery", None)
    s2["seedance_style_id"] = s2_style
    s2["segment_role"] = "continuation"
    s2["label"] = "Product & CTA"
    s2.pop("motion_prompt", None)
    for k in ("wardrobe", "setting", "iris_color", "face_imperfection", "persona_voice"):
        s2.setdefault(k, s1.get(k) or fields.get(k))
    if pname:
        s2.setdefault("product_name", pname)
    grip = (s2.get("grip_description") or fields.get("grip_description") or "").strip()
    if grip:
        from seedance_prompt_builder import _normalize_grip_phrase

        s2["grip_description"] = _normalize_grip_phrase(grip)

    plan["sections"] = sections[:num_sections]
    plan["num_sections"] = num_sections
    plan["seedance_style_id"] = s1_style
    return plan


def plan_concept_from_analysis(
    analysis: dict,
    *,
    num_sections: int = URL_TO_AD_NUM_SECTIONS,
) -> str:
    hooks = analysis.get("hooks") or []
    hook = ""
    full_script = ""
    if hooks and isinstance(hooks[0], dict):
        hook = (hooks[0].get("hook_text") or hooks[0].get("full_script") or "").strip()
        full_script = (hooks[0].get("full_script") or "").strip()
    lines = [
        f"Product: {analysis.get('product_name') or 'Product'}",
        (analysis.get("product_description") or "").strip(),
        f"Target audience: {analysis.get('target_audience') or ''}".strip(),
        f"Opening hook: {hook}" if hook else "",
    ]
    if int(num_sections or 1) >= 2:
        lines.append(
            f"MULTI-CLIP URL-TO-AD ({num_sections} segments / ~{URL_TO_AD_DURATION_S}s): "
            "Segment 1 = hook + body ONLY (stop before product reveal or CTA). "
            "Segment 2 = product reveal + one key benefit + CTA (continue naturally, no hook repeat)."
        )
        lines.append(f"CTA for Segment 2 only: {analysis.get('suggested_cta') or ''}".strip())
    else:
        lines.append(f"CTA: {analysis.get('suggested_cta') or ''}".strip())
    if full_script:
        if int(num_sections or 1) >= 2:
            lines.append(
                "Reference hook script — use opening lines for Segment 1 only; "
                "move product mention and CTA to Segment 2: "
                + full_script[:1200]
            )
        else:
            lines.append(
                "Segment 1 spoken script (SKILL UGC voice — use for S1 script field, "
                "continue conversationally in later segments): "
                + full_script[:1200]
            )
    benefits = analysis.get("key_benefits") or []
    if benefits:
        lines.append("Key benefits: " + "; ".join(str(b) for b in benefits[:5]))
    pains = analysis.get("pain_points") or []
    if pains:
        lines.append("Pain points: " + "; ".join(str(p) for p in pains[:3]))
    return "\n".join(l for l in lines if l).strip()


def _product_json(analysis: dict) -> str:
    return json.dumps(
        {
            k: analysis.get(k)
            for k in (
                "product_name",
                "product_description",
                "target_audience",
                "key_benefits",
                "pain_points",
                "hooks",
                "suggested_cta",
                "competitor_angles",
            )
            if analysis.get(k)
        },
        ensure_ascii=False,
    )[:6000]


def _default_hook_dialogue(analysis: dict) -> str:
    hooks = analysis.get("hooks") or []
    if hooks and isinstance(hooks[0], dict):
        text = (hooks[0].get("hook_text") or hooks[0].get("full_script") or "").strip()
        if text:
            return f'"{text}"'
    name = (analysis.get("product_name") or "this").strip()
    return (
        f'"Okay wait — you need to hear about {name}," '
        f'her voice picking up like she\'s telling her best friend a secret.'
    )


def llm_creative_fields(
    analysis: dict,
    style_id: str,
    *,
    num_sections: int = URL_TO_AD_NUM_SECTIONS,
) -> dict[str, Any]:
    """LLM returns JSON creative fields only — assembly uses SKILL v3 verbatim blocks."""
    from script_generator import call_llm
    from seedance_prompt_builder import _format_mode_from_style
    from seedance_skill_loader import creative_fields_system_prompt
    from seedance_styles import resolve_seedance_style

    format_mode = _format_mode_from_style(resolve_seedance_style(style_id))
    product = analysis.get("product_name") or "the product"
    multiseg = int(num_sections or 1) >= 2
    system = creative_fields_system_prompt(num_sections=num_sections)
    dialogue_keys = (
        "- s1_dialogue_with_action_cues: Segment 1 ONLY — max TWO quoted spoken lines (hook + one body line, ~8-12s). "
        "NO CTA, NO product name reveal, NO desk pickup, NO two-handed product lift. "
        "Walking/handheld action cues only (one beat).\n"
        "- s2_dialogue_with_action_cues: Segment 2 ONLY — max THREE quoted lines: product reveal + one benefit + CTA "
        "(~8-12s). Continue the conversation; do NOT repeat the S1 hook.\n"
        "- dialogue_with_action_cues / dialogue_block: alias for s1_dialogue_with_action_cues\n"
        if multiseg
        else "- dialogue_with_action_cues: ~12-18 seconds spoken dialogue (hook + body + CTA per SKILL flow)\n"
        "- dialogue_block: same content as dialogue_with_action_cues (alias)\n"
    )
    user = f"""Product research:
{_product_json(analysis)}

Format mode: {format_mode} (style_id={style_id}).
Clips: {num_sections} segment(s), ~{URL_TO_AD_DURATION_S}s total.

Prefer the best hook's full_script from research for spoken content when it already matches SKILL dialogue rules; otherwise rewrite in friend-talking voice.
{"Split hook vs product/CTA across s1 vs s2 dialogue fields — do NOT put CTA in segment 1." if multiseg else ""}

Return JSON with these keys (all strings unless noted):
{dialogue_keys}
- per_line_delivery: delivery notes for EVERY dialogue line (pitch, emphasis, mic proximity warming on at least one lean-in line)
- persona_voice: e.g. warm conspiratorial best-friend energy
- opening_expression: e.g. mock-incredulous smirk and slight head tilt
- delivery_energy: e.g. genuinely excited but natural
- expression_arc: e.g. starts mock-incredulous, builds into excited reveal energy, ends with confident smirk
- setting: short phrase (e.g. cozy small home office setup)
- seated_at: desk | kitchen counter | vanity (tripod/b2b only)
- wardrobe: outfit + hairstyle description (messy/loose hair, not slicked)
- setting_objects: 5-10 specific lived-in props with imperfections (crooked, stray, browning, etc.)
- environmental_life: 3 subtle motion sources in the setting (comma-separated)
- lighting: optional full lighting block override; if omitted builder uses natural window light + Rule 32 skin oil
- two_handed_action: what both hands do at desk (tripod/b2b)
- held_object: product name + visual description for on-camera reveal
- hand_object_arrangement: where hands/product are at start (product on desk when not held)
- grip_description: Rule 64 visible grip during lift beats only — side grip + thumbs at grille for speakers
- product_name: exact product name for conditional grip clause
- walk_direction: for walking format only
- held_object_walking: one consistent object in free hand for walking format
- iris_color: warm brown (use exactly this unless persona requires another color)
- face_imperfection: one persona-locked feature e.g. beauty mark below left jawline
- ambient_sound_1 through ambient_sound_4: optional ambient overrides
- screen_ui_shape: b2b only — renderable UI row shapes, no charts
- product_gesture: b2b only — finger point at laptop row

Product: {product}. Do NOT paste marketing bullets verbatim into dialogue — translate benefits into casual spoken lines."""
    try:
        raw = call_llm(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            json_mode=True,
            temperature=0.65,
            max_tokens=2500,
        )
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except Exception as exc:
        logger.warning("url-to-ad creative fields LLM failed: %s", str(exc)[:200])
    return {}


def build_s1_prompt(analysis: dict, style_id: str, fields: dict[str, Any] | None = None) -> str:
    from seedance_prompt_builder import (
        build_b2b_desk_s1_prompt,
        build_conditional_product_grip_clause,
        build_tripod_s1_prompt,
        build_walking_selfie_s1_prompt,
        build_walking_to_tripod_s1_prompt,
        _format_mode_from_style,
    )
    from seedance_styles import resolve_seedance_style

    fields = fields if fields is not None else llm_creative_fields(analysis, style_id)
    format_mode = _format_mode_from_style(resolve_seedance_style(style_id))
    product = (analysis.get("product_name") or "the product").strip()
    dialogue = (
        (fields.get("dialogue_with_action_cues") or fields.get("dialogue_block") or "").strip()
        or _default_hook_dialogue(analysis)
    )
    common = {
        "setting": fields.get("setting") or "a cozy sunlit room at her desk",
        "wardrobe": fields.get("wardrobe")
        or "soft oversized grey crewneck with sleeves pushed up, soft loose messy bun with flyaways",
        "opening_expression": fields.get("opening_expression") or "a knowing smirk and slight head tilt",
        "delivery_energy": fields.get("delivery_energy") or "warm conspiratorial energy",
        "dialogue_block": dialogue,
        "persona_voice": fields.get("persona_voice")
        or "warm best-friend-on-FaceTime energy, slightly fast but natural",
        "per_line_delivery": fields.get("per_line_delivery") or "",
        "lighting": fields.get("lighting"),
        "setting_objects": fields.get("setting_objects") or "",
        "environmental_life": fields.get("environmental_life"),
        "expression_arc": fields.get("expression_arc"),
        "iris_color": fields.get("iris_color") or "warm brown",
        "face_imperfection": fields.get("face_imperfection")
        or "a small natural beauty mark just below her left jawline",
    }

    if format_mode == "b2b":
        return build_b2b_desk_s1_prompt(
            **common,
            screen_ui_shape=fields.get("screen_ui_shape"),
            product_gesture=fields.get("product_gesture")
            or "she points at a specific row on the laptop screen with her index finger",
        )

    if format_mode == "walking_to_tripod":
        product_desc = fields.get("product_on_desk") or f"{product} sitting on the wooden desk"
        grip = fields.get("grip_description")
        if not grip:
            grip = build_conditional_product_grip_clause(fields.get("product_name") or product)
        return build_walking_to_tripod_s1_prompt(
            **common,
            seated_at=fields.get("seated_at") or "small wooden desk",
            walk_direction=fields.get("walk_direction") or "toward her desk in the sunlit room",
            two_handed_action=fields.get("two_handed_action")
            or f"picking up {product} from the desk with both hands and lifting it into frame",
            product_on_desk=product_desc,
            product_name=fields.get("product_name") or product,
            grip_description=grip,
            ambient_sound_1=fields.get("ambient_sound_1"),
            ambient_sound_2=fields.get("ambient_sound_2"),
            ambient_sound_3=fields.get("ambient_sound_3")
            or "soft padding of her feet on the hardwood followed by a faint chair creak as she settles at the desk",
            ambient_sound_4=fields.get("ambient_sound_4"),
        )

    if format_mode == "tripod":
        held = fields.get("held_object") or f"{product} on the desk within easy reach"
        grip = fields.get("grip_description")
        if not grip:
            grip = build_conditional_product_grip_clause(
                fields.get("product_name") or product
            )
        return build_tripod_s1_prompt(
            **common,
            seated_at=fields.get("seated_at") or "small wooden desk",
            two_handed_action=fields.get("two_handed_action")
            or f"gesturing naturally and occasionally lifting {product} into frame",
            held_object=held,
            hand_object_arrangement=fields.get("hand_object_arrangement")
            or f"both hands free at chest level, {product} resting on the desk to her right",
            grip_description=grip,
            product_name=fields.get("product_name") or product,
            ambient_sound_1=fields.get("ambient_sound_1"),
            ambient_sound_2=fields.get("ambient_sound_2"),
            ambient_sound_3=fields.get("ambient_sound_3") or "soft shift of her body weight in the chair",
            ambient_sound_4=fields.get("ambient_sound_4"),
        )

    return build_walking_selfie_s1_prompt(
        **common,
        walk_direction=fields.get("walk_direction") or "through her apartment",
        held_object=fields.get("held_object_walking")
        or fields.get("held_object")
        or "a tall glass of iced coffee with visible condensation in her free hand at chest level",
    )


def generate_seedance_bundle(
    analysis: dict,
    *,
    duration_s: int = URL_TO_AD_DURATION_S,
    num_sections: int = URL_TO_AD_NUM_SECTIONS,
    plan_generator,
) -> dict[str, Any]:
    """
    Build SKILL v3 S1 via template assembler + multi-section plan for URL → Ad.
    plan_generator: callable(concept, avatar_style=..., duration_s=..., num_sections=..., seedance_style_id=...)
    """
    from seedance_prompt_builder import apply_skill_v3_motion_to_plan

    prelim_style = resolve_style_id(analysis)
    fields = llm_creative_fields(analysis, prelim_style, num_sections=num_sections)
    style_id = resolve_style_id(analysis, fields=fields)
    s1_style, _s2_style = resolve_multisegment_styles(
        analysis, fields=fields, num_sections=num_sections
    )
    prompt_style = s1_style if int(num_sections or 1) >= 2 else style_id
    s1_prompt = build_s1_prompt(analysis, prompt_style, fields=fields)

    concept = plan_concept_from_analysis(analysis, num_sections=num_sections)
    plan = plan_generator(
        concept,
        avatar_style="ugc_talking_head",
        duration_s=duration_s,
        num_sections=num_sections,
        seedance_style_id=prompt_style,
    )
    sections = plan.get("sections") or []
    if sections:
        for sec in sections:
            if isinstance(sec, dict):
                sec.pop("motion_prompt", None)
        if int(num_sections or 1) >= 2:
            plan = _apply_url_to_ad_multisegment_plan(
                plan,
                fields=fields,
                analysis=analysis,
                num_sections=num_sections,
            )
            sections = plan.get("sections") or []
        else:
            sections[0].update(
                {
                    k: v
                    for k, v in fields.items()
                    if k
                    in (
                        "setting",
                        "wardrobe",
                        "dialogue_with_action_cues",
                        "dialogue_block",
                        "persona_voice",
                        "per_line_delivery",
                        "lighting",
                        "setting_objects",
                        "environmental_life",
                        "iris_color",
                        "face_imperfection",
                        "held_object",
                        "grip_description",
                        "two_handed_action",
                        "hand_object_arrangement",
                        "product_name",
                        "ambient_sound_1",
                        "ambient_sound_2",
                        "ambient_sound_3",
                        "ambient_sound_4",
                        "expression_arc",
                        "opening_expression",
                        "delivery_energy",
                        "seated_at",
                    )
                    and v
                }
            )
            s1_dialogue = _s1_dialogue_from_fields(fields)
            if s1_dialogue:
                sections[0]["script"] = s1_dialogue
        plan = apply_skill_v3_motion_to_plan(
            plan,
            duration_s=duration_s,
            seedance_style_id=plan.get("seedance_style_id") or prompt_style,
        )
        sections = plan.get("sections") or []
        pname = fields.get("product_name") or analysis.get("product_name")
        if pname:
            for sec in sections:
                sec.setdefault("product_name", pname)
        s1_prompt = (sections[0].get("motion_prompt") or s1_prompt) if sections else s1_prompt
        if int(num_sections or 1) >= 2 and sections:
            cta_low = (analysis.get("suggested_cta") or "").strip().lower()
            s1_mp = (sections[0].get("motion_prompt") or "").lower()
            if cta_low and len(cta_low) >= 6 and cta_low in s1_mp:
                logger.warning(
                    "url-to-ad S1 motion still contains CTA after split — rebuilding S1 dialogue"
                )
                sections[0]["dialogue_with_action_cues"] = _sanitize_s1_dialogue(
                    sections[0].get("dialogue_with_action_cues") or "",
                    analysis,
                    product_name=fields.get("product_name") or analysis.get("product_name") or "",
                )
                sections[0]["dialogue_block"] = sections[0]["dialogue_with_action_cues"]
                sections[0]["script"] = sections[0]["dialogue_with_action_cues"]
                sections[0].pop("motion_prompt", None)
                plan = apply_skill_v3_motion_to_plan(
                    plan,
                    duration_s=duration_s,
                    seedance_style_id=plan.get("seedance_style_id") or prompt_style,
                )
                sections = plan.get("sections") or []
                s1_prompt = (sections[0].get("motion_prompt") or s1_prompt) if sections else s1_prompt

    return {
        "seedance_prompt": s1_prompt,
        "seedance_style_id": plan.get("seedance_style_id") or prompt_style,
        "duration_s": duration_s,
        "num_sections": plan.get("num_sections") or len(sections) or num_sections,
        "target_seconds": plan.get("target_seconds") or duration_s,
        "sections": sections,
        "plan_title": plan.get("title") or concept[:80],
        "plan_hook": plan.get("hook") or concept[:80],
    }
