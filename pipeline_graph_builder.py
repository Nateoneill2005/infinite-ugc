"""Server-side graph builder for UGC Studio/brief handoff."""

from __future__ import annotations

from typing import Any


def _to_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _section_prompt(section: dict, fallback_concept: str, idx: int) -> str:
    return (
        str(section.get("motion_prompt") or "").strip()
        or str(section.get("script") or "").strip()
        or fallback_concept
        or f"Section {idx + 1}"
    )


def _node(node_id: str, kind: str, x: int, y: int, params: dict | None = None) -> dict:
    return {
        "id": node_id,
        "type": kind,
        "position": {"x": x, "y": y},
        "data": {"kind": kind, "params": params or {}},
    }


def build_pipeline_graph_from_studio_payload(payload: dict) -> dict:
    concept = str(payload.get("concept") or "").strip()
    sections_in = payload.get("sections") if isinstance(payload.get("sections"), list) else []
    auto_edit = bool(payload.get("auto_edit", True))
    music = payload.get("music_selection") if isinstance(payload.get("music_selection"), dict) else None
    first_media_ref_path = ""
    media_paths = payload.get("media_ref_paths")
    if isinstance(media_paths, list) and media_paths:
        first_media_ref_path = str(media_paths[0] or "").strip()
    section_count = max(len(sections_in), _to_int(payload.get("num_sections"), 0), 1)
    sections = sections_in or [{"script": concept} for _ in range(section_count)]

    nodes: list[dict] = []
    edges: list[dict] = []
    edge_id = 1

    def link(source: str, source_handle: str, target: str, target_handle: str) -> None:
        nonlocal edge_id
        edges.append(
            {
                "id": f"e{edge_id}",
                "source": source,
                "sourceHandle": source_handle,
                "target": target,
                "targetHandle": target_handle,
            }
        )
        edge_id += 1

    nodes.append(
        _node(
            "concept_input",
            "text_input",
            40,
            220,
            {"value": concept, "source": "operator_handoff", "avatar_style": str(payload.get("avatar_style") or "")},
        )
    )
    nodes.append(
        _node(
            "script",
            "script_gen",
            320,
            180,
            {
                "studio": "ugc",
                "num_scenes": section_count,
                "style": str(payload.get("avatar_style") or "natural"),
                "source": "operator_handoff",
            },
        )
    )
    link("concept_input", "text", "script", "concept")

    if first_media_ref_path:
        nodes.append(_node("ref_media", "image_upload", 320, 380, {"url": first_media_ref_path}))

    multi_section = len(sections) > 1
    if not multi_section:
        only = sections[0] if sections else {}
        only_duration = _to_int(only.get("duration_s"), 5)
        only_prompt = _section_prompt(only, concept, 0)
        nodes.append(_node("image_1", "image_gen", 640, 150, {"prompt": only_prompt}))
        nodes.append(
            _node(
                "video_1",
                "video_gen",
                920,
                180,
                {"duration": max(1, only_duration), "motion_prompt": only_prompt},
            )
        )
        link("concept_input", "text", "image_1", "prompt")
        link("script", "scenes", "image_1", "scenes")
        link("image_1", "image", "video_1", "start_frame")
        link("concept_input", "text", "video_1", "motion_prompt")
        link("script", "scenes", "video_1", "scenes")
        if first_media_ref_path:
            link("ref_media", "image", "image_1", "ref_image")

        audio_for_assembly = "video_1"
        audio_for_assembly_handle = "audio"
        captions_node_id = ""
        if auto_edit:
            nodes.append(_node("captions_1", "caption_gen", 920, 380, {}))
            captions_node_id = "captions_1"
            link("video_1", "audio", "captions_1", "audio")
            nodes.append(
                _node(
                    "music_1",
                    "music",
                    1220,
                    420,
                    {
                        "source": str((music or {}).get("source") or ""),
                        "track_title": str((music or {}).get("title") or ""),
                        "artist": str((music or {}).get("artist") or ""),
                        "mood": str((music or {}).get("mood") or ""),
                    },
                )
            )
            link("video_1", "audio", "music_1", "voice_audio")
            audio_for_assembly = "music_1"
            audio_for_assembly_handle = "mixed_audio"
            if music and music.get("url"):
                nodes.append(_node("music_track", "audio_upload", 920, 560, {"url": str(music.get("url"))}))
                link("music_track", "audio", "music_1", "track")

        nodes.append(_node("assembly_1", "assembly", 1220, 200, {}))
        safe_name = concept[:24].replace(" ", "_") if concept else "{title}"
        nodes.append(_node("export_1", "export", 1520, 240, {"filename_template": f"{safe_name}_{{date}}"}))
        link("video_1", "video", "assembly_1", "video")
        link(audio_for_assembly, audio_for_assembly_handle, "assembly_1", "audio")
        if captions_node_id:
            link(captions_node_id, "captions", "assembly_1", "captions")
        if auto_edit:
            link(audio_for_assembly, audio_for_assembly_handle, "assembly_1", "music")
        link("assembly_1", "final_video", "export_1", "video")
    else:
        lane_y_start = 110
        lane_gap = 300
        for i, section in enumerate(sections):
            lane_y = lane_y_start + i * lane_gap
            prompt = _section_prompt(section, concept, i)
            duration_s = max(1, _to_int(section.get("duration_s"), 5))
            prompt_id = f"section_prompt_{i + 1}"
            image_id = f"image_{i + 1}"
            video_id = f"video_{i + 1}"
            assembly_id = f"assembly_{i + 1}"
            export_id = f"export_{i + 1}"
            caption_id = f"captions_{i + 1}"
            music_id = f"music_{i + 1}"
            nodes.append(
                _node(
                    prompt_id,
                    "text_input",
                    630,
                    lane_y,
                    {"value": prompt, "section_index": i + 1, "duration_s": duration_s},
                )
            )
            nodes.append(_node(image_id, "image_gen", 900, lane_y, {"prompt": prompt, "section_index": i + 1}))
            nodes.append(
                _node(
                    video_id,
                    "video_gen",
                    1180,
                    lane_y,
                    {"duration": duration_s, "motion_prompt": prompt, "section_index": i + 1},
                )
            )
            nodes.append(_node(assembly_id, "assembly", 1740, lane_y + 10, {"section_index": i + 1}))
            nodes.append(
                _node(
                    export_id,
                    "export",
                    2030,
                    lane_y + 30,
                    {"filename_template": f"section_{i + 1}_{{date}}", "section_index": i + 1},
                )
            )
            link(prompt_id, "text", image_id, "prompt")
            link(prompt_id, "text", video_id, "motion_prompt")
            link(image_id, "image", video_id, "start_frame")
            link(video_id, "video", assembly_id, "video")
            link("script", "scenes", image_id, "scenes")
            link("script", "scenes", video_id, "scenes")
            if first_media_ref_path:
                link("ref_media", "image", image_id, "ref_image")
            audio_for_assembly = video_id
            audio_for_assembly_handle = "audio"
            if auto_edit:
                nodes.append(_node(caption_id, "caption_gen", 1460, lane_y + 170, {"section_index": i + 1}))
                nodes.append(
                    _node(
                        music_id,
                        "music",
                        1460,
                        lane_y + 20,
                        {
                            "section_index": i + 1,
                            "source": str((music or {}).get("source") or ""),
                            "track_title": str((music or {}).get("title") or ""),
                            "artist": str((music or {}).get("artist") or ""),
                            "mood": str((music or {}).get("mood") or ""),
                        },
                    )
                )
                link(video_id, "audio", caption_id, "audio")
                link(video_id, "audio", music_id, "voice_audio")
                link(caption_id, "captions", assembly_id, "captions")
                link(music_id, "mixed_audio", assembly_id, "music")
                audio_for_assembly = music_id
                audio_for_assembly_handle = "mixed_audio"
            link(audio_for_assembly, audio_for_assembly_handle, assembly_id, "audio")
            link(assembly_id, "final_video", export_id, "video")

        if auto_edit and music and music.get("url"):
            nodes.append(
                _node(
                    "music_track_shared",
                    "audio_upload",
                    1140,
                    lane_y_start + len(sections) * lane_gap,
                    {"url": str(music.get("url"))},
                )
            )
            for i in range(len(sections)):
                link("music_track_shared", "audio", f"music_{i + 1}", "track")

    safe_title = concept[:64] if concept else "UGC Studio Workflow"
    return {"name": f"{safe_title} (Operator Handoff)", "nodes": nodes, "edges": edges}
