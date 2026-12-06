"""Episode script scoring (post-plan / post-render quality check)."""

from __future__ import annotations

import json as _json
import re

from virality_scoring.llm import score_with_json
from virality_scoring.rubric import episode_system_prompt
from virality_scoring.verdict import finalize_episode_score

_RECOVERED_TITLE_RE = re.compile(r"^Recovered UGC build #\d+$", re.I)


def _parse_episode_config(ep: dict) -> dict:
    cfg = ep.get("config")
    if cfg is None and ep.get("config_json") is not None:
        cfg = ep.get("config_json")
    if isinstance(cfg, str):
        try:
            cfg = _json.loads(cfg)
        except (ValueError, TypeError, _json.JSONDecodeError):
            cfg = {}
    return cfg if isinstance(cfg, dict) else {}


def _is_placeholder_title(title: str, cfg: dict) -> bool:
    if cfg.get("recovered_from_storage"):
        return True
    t = (title or "").strip()
    return bool(t and _RECOVERED_TITLE_RE.match(t))


def _parse_json_dict(raw) -> dict | None:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = _json.loads(raw)
        except (ValueError, TypeError, _json.JSONDecodeError):
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _parse_plan(cfg: dict) -> dict | None:
    for key in ("ugc_plan", "plan"):
        plan = _parse_json_dict(cfg.get(key))
        if plan and plan.get("sections"):
            return plan
    sections = cfg.get("sections")
    if isinstance(sections, list) and sections:
        return {"sections": sections}
    return None


def _section_dialogue(sec: dict) -> str:
    for key in ("dialogue", "script", "text", "body", "voiceover", "spoken"):
        val = (sec.get(key) or "").strip()
        if val:
            return val
    return ""


def _section_from_raw(sec: dict) -> dict:
    script = _section_dialogue(sec)
    return {
        "dialogue": script,
        "motion_prompt": (
            sec.get("motion_prompt")
            or sec.get("seedance_prompt")
            or script
        ),
        "image_prompt": sec.get("image_prompt") or "",
        "label": sec.get("label") or sec.get("type") or sec.get("section_type"),
        "product_ref": sec.get("product_ref") or sec.get("product_reference"),
        "format": sec.get("format") or sec.get("shot_format"),
    }


def _content_has_product(cfg: dict, scenes: list[dict]) -> bool:
    if cfg.get("product_name") or cfg.get("product") or cfg.get("brand_product"):
        return True
    pitch = (cfg.get("product_pitch") or "").strip()
    if pitch and len(pitch) > 20:
        return True
    for sec in scenes:
        if sec.get("product_ref") or sec.get("product_reference"):
            return True
    return False


def _scoring_concept(cfg: dict, ep: dict) -> str:
    """Brief concept line — never use recovered placeholder titles."""
    for key in ("concept", "hook", "seedance_prompt", "product_pitch", "body", "cta"):
        val = (cfg.get(key) or "").strip()
        if val:
            return val

    plan = _parse_plan(cfg)
    if plan:
        for sec in plan.get("sections") or []:
            if not isinstance(sec, dict):
                continue
            script = _section_dialogue(sec)
            if script:
                return script[:500]
            motion = (sec.get("motion_prompt") or sec.get("seedance_prompt") or "").strip()
            if motion:
                return motion[:500]

    title = (ep.get("title") or "").strip()
    if title and not _is_placeholder_title(title, cfg):
        return title
    return ""


def _collect_scenes(ep: dict, cfg: dict) -> list[dict]:
    scenes: list[dict] = []
    for raw in cfg.get("scenes") or []:
        if isinstance(raw, dict):
            scenes.append(raw)

    if not scenes:
        plan = _parse_plan(cfg)
        if plan:
            for sec in plan.get("sections") or []:
                if isinstance(sec, dict):
                    scenes.append(_section_from_raw(sec))

    if not scenes:
        render_meta = cfg.get("render_meta")
        if isinstance(render_meta, dict):
            for sec in render_meta.get("sections") or []:
                if isinstance(sec, dict):
                    scenes.append(_section_from_raw(sec))

    if not scenes:
        seedance = (cfg.get("seedance_prompt") or "").strip()
        if seedance:
            scenes.append({
                "dialogue": _scoring_concept(cfg, ep),
                "motion_prompt": seedance,
                "label": "Seedance prompt",
            })

    return [s for s in scenes if isinstance(s, dict)]


def build_script_text(ep: dict, scenes: list[dict] | None = None) -> str:
    """Prefer spoken dialogue; include motion prompts for visual_quality context."""
    cfg = _parse_episode_config(ep)
    if scenes is None:
        scenes = _collect_scenes(ep, cfg)

    lines: list[str] = []
    for i, s in enumerate(scenes[:10]):
        dialogue = _section_dialogue(s)
        motion = (
            s.get("motion_prompt")
            or s.get("seedance_prompt")
            or s.get("image_prompt")
            or ""
        )[:500]
        label = s.get("label") or s.get("section_type") or f"Scene {i + 1}"
        if dialogue:
            lines.append(f"{label}: {dialogue}")
        elif motion:
            lines.append(f"{label} (visual): {motion}")
    return "\n".join(lines)[:4000]


def build_scoring_context(ep: dict) -> str:
    """Rich production context for prompt-vs-render and multi-segment QA."""
    cfg = _parse_episode_config(ep)
    scenes = _collect_scenes(ep, cfg)
    lines: list[str] = []
    has_product = _content_has_product(cfg, scenes)

    if has_product:
        product = (
            cfg.get("product_name")
            or cfg.get("product")
            or cfg.get("brand_product")
            or cfg.get("product_pitch", "")[:120]
        )
        lines.append(f"PRODUCT: {str(product).strip()[:300]}")
    else:
        lines.append(
            "CONTENT_TYPE: non-product UGC "
            "(testimonial, lifestyle, story, or general creator content — "
            "do NOT penalize for missing product or product references)"
        )

    aspect = cfg.get("aspect_ratio") or cfg.get("output_aspect") or cfg.get("video_aspect")
    if not aspect:
        fmt = str(cfg.get("output_format") or cfg.get("target_platform") or "").lower()
        if fmt in ("tiktok", "reels", "instagram", "shorts"):
            aspect = "9:16"
    if aspect:
        lines.append(f"TARGET_ASPECT_RATIO: {aspect}")

    format_hint = cfg.get("format") or cfg.get("shot_format") or cfg.get("template_id")
    if format_hint:
        lines.append(f"FORMAT: {format_hint}")

    avatar_style = cfg.get("avatar_style") or cfg.get("style")
    if avatar_style:
        lines.append(f"STYLE: {avatar_style}")

    captions = cfg.get("captions") or cfg.get("burn_captions") or cfg.get("show_captions")
    if captions is not None:
        lines.append(f"CAPTIONS_REQUESTED: {captions}")

    if len(scenes) > 1:
        lines.append(f"SEGMENT_COUNT: {len(scenes)} (stitched multi-segment — check continuity)")

    for i, s in enumerate(scenes[:8]):
        seg = f"S{i + 1}"
        label = s.get("label") or s.get("section_type") or seg
        motion = (s.get("motion_prompt") or s.get("seedance_prompt") or "")[:800]
        image = (s.get("image_prompt") or "")[:400]
        dialogue = _section_dialogue(s)
        prod_ref = s.get("product_ref") or s.get("product_reference")
        fmt = s.get("format") or s.get("shot_format")

        block = [f"--- {seg} ({label}) ---"]
        if fmt:
            block.append(f"  format: {fmt}")
        if prod_ref:
            block.append(f"  product_ref: {prod_ref}")
        elif i > 0 and has_product:
            block.append(
                "  product_ref: (none specified — flag if product appears without reference)"
            )
        if dialogue:
            block.append(f"  dialogue: {dialogue[:400]}")
        if motion:
            block.append(f"  motion_prompt: {motion}")
        if image:
            block.append(f"  image_prompt: {image[:300]}")
        lines.append("\n".join(block))

    return "\n".join(lines)[:6000]


def _build_scoring_user_prompt(ep: dict, *, for_video: bool = False) -> tuple[str, str, str]:
    """Return (concept, context, script_block) for LLM user message."""
    cfg = _parse_episode_config(ep)
    title = ep.get("title", "")
    concept = _scoring_concept(cfg, ep)
    script_text = build_script_text(ep)
    context = build_scoring_context(ep)

    if script_text:
        script_block = script_text
    elif context and context != "(none)":
        script_block = (
            "(no spoken dialogue script — score hook/retention from motion_prompt "
            "blocks in PRODUCTION CONTEXT above)"
        )
    elif concept:
        script_block = concept[:3000]
    else:
        script_block = (
            "(no script metadata available — "
            + ("score strictly from the rendered video" if for_video else "insufficient plan data")
            + ")"
        )

    concept_line = concept or "(not provided — infer from production context below)"
    return title, concept_line, script_block


def score_episode(
    ep: dict,
    *,
    threshold: int = 75,
    client_id: int | None = None,
    persist: bool = True,
) -> dict:
    import database as db

    eid = int(ep["id"])
    cfg = _parse_episode_config(ep)

    studio = cfg.get("template_id") or cfg.get("studio") or "ugc"
    platform = cfg.get("target_platform") or cfg.get("output_format") or "tiktok"
    if client_id is None:
        client_id = ep.get("client_id") or cfg.get("client_id")
        if client_id is not None:
            try:
                client_id = int(client_id)
            except (TypeError, ValueError):
                client_id = None

    title, concept, script_block = _build_scoring_user_prompt(ep, for_video=False)
    context = build_scoring_context(ep)
    scenes = _collect_scenes(ep, cfg)

    if not script_block.startswith("(no script metadata") and not scenes and not concept:
        raise ValueError("episode has no script or concept to score")
    if script_block.startswith("(no script metadata") and ep.get("status") == "done":
        raise ValueError(
            "episode has no script metadata — use video scoring when a render is available"
        )

    system = episode_system_prompt(
        studio=studio,
        platform=str(platform),
        client_id=client_id,
        has_product=_content_has_product(cfg, scenes),
    )
    user = (
        f"TITLE: {title}\nCONCEPT: {concept}\n\n"
        f"PRODUCTION CONTEXT:\n{context or '(none)'}\n\n"
        f"SCRIPT:\n{script_block}"
    )
    data = score_with_json(system, user, temperature=0.3, max_tokens=3000)
    out = finalize_episode_score(data, threshold=threshold, watched_video=False)
    out["analysis_source"] = "script"
    out["watched_video"] = False

    if persist:
        db.patch_episode_config(eid, {"virality_score": out})
    return out
