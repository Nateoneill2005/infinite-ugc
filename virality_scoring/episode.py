"""Episode script scoring (post-plan / post-render quality check)."""

from __future__ import annotations

from virality_scoring.llm import score_with_json
from virality_scoring.rubric import episode_system_prompt
from virality_scoring.verdict import apply_verdict, compute_episode_total, normalize_score_dict


def build_script_text(ep: dict, scenes: list[dict] | None = None) -> str:
    """Prefer spoken dialogue; include motion prompts for visual_quality context."""
    cfg = ep.get("config") or {}
    if scenes is None:
        scenes = cfg.get("scenes") or []
        if not scenes and cfg.get("ugc_plan"):
            plan = cfg["ugc_plan"]
            scenes = []
            for sec in (plan.get("sections") or []):
                if not isinstance(sec, dict):
                    continue
                script = (sec.get("script") or "").strip()
                scenes.append({
                    "dialogue": script,
                    "motion_prompt": sec.get("motion_prompt") or script,
                    "label": sec.get("label") or sec.get("type"),
                })

    lines: list[str] = []
    for i, s in enumerate(scenes[:10]):
        if not isinstance(s, dict):
            continue
        dialogue = (s.get("dialogue") or "").strip()
        motion = (s.get("motion_prompt") or s.get("image_prompt") or "")[:300]
        label = s.get("label") or s.get("section_type") or f"Scene {i + 1}"
        if dialogue:
            lines.append(f"{label}: {dialogue}")
        elif motion:
            lines.append(f"{label} (visual): {motion}")
    return "\n".join(lines)[:4000]


def score_episode(
    ep: dict,
    *,
    threshold: int = 75,
    client_id: int | None = None,
    persist: bool = True,
) -> dict:
    import database as db

    eid = int(ep["id"])
    cfg = ep.get("config") or {}
    if isinstance(cfg, str):
        import json as _json
        try:
            cfg = _json.loads(cfg)
        except (ValueError, TypeError):
            cfg = {}

    title = ep.get("title", "")
    concept = cfg.get("concept", "")
    studio = cfg.get("template_id") or cfg.get("studio") or "ugc"
    platform = cfg.get("target_platform") or cfg.get("output_format") or "tiktok"
    if client_id is None:
        client_id = ep.get("client_id") or cfg.get("client_id")
        if client_id is not None:
            try:
                client_id = int(client_id)
            except (TypeError, ValueError):
                client_id = None

    script_text = build_script_text(ep)
    if not script_text and not concept:
        raise ValueError("episode has no script or concept to score")

    system = episode_system_prompt(studio=studio, platform=str(platform), client_id=client_id)
    user = f"TITLE: {title}\nCONCEPT: {concept}\nSCRIPT:\n{script_text or concept[:3000]}"
    data = score_with_json(system, user, temperature=0.3)
    out = normalize_score_dict(data, kind="episode")
    out["verdict"] = apply_verdict(out["composite"], threshold)
    if not out.get("suggestion"):
        out["suggestion"] = ""

    if persist:
        cfg = dict(cfg)
        cfg["virality_score"] = out
        db.update_episode_config(eid, cfg)
    return out
