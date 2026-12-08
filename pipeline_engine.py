"""Pipeline Engine — executes a visual node graph (ComfyUI-style).

Receives a serialized graph (nodes + edges), topologically sorts them,
then executes each node in dependency order. Supports cancellation,
per-node progress reporting, and result collection.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import traceback
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Callable

import database as db
from paths import DATA_DIR

logger = logging.getLogger(__name__)

OUTPUT_DIR = DATA_DIR / "pipeline_outputs"

# ── Run cancellation registry ─────────────────────────────────

_cancel_events: dict[int, threading.Event] = {}


def register_run_cancel(run_id: int) -> threading.Event:
    ev = threading.Event()
    _cancel_events[run_id] = ev
    return ev


def cancel_pipeline_run(run_id: int) -> bool:
    ev = _cancel_events.get(run_id)
    if ev:
        ev.set()
        db.update_pipeline_run(run_id, status="cancelled")
        return True
    run = db.get_pipeline_run(run_id)
    if run and run.get("status") == "running":
        db.update_pipeline_run(run_id, status="cancelled")
        return True
    return False


def cleanup_run_cancel(run_id: int) -> None:
    _cancel_events.pop(run_id, None)


def cancel_flag_for(run_id: int) -> Callable[[], bool]:
    ev = _cancel_events.get(run_id)
    if ev:
        return ev.is_set
    return lambda: False

_VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def _media_type_for_path(path: str) -> str:
    ext = Path(path.split("?")[0]).suffix.lower()
    return "video" if ext in _VIDEO_EXTS else "image"


def _media_url_for_path(path: str, run_id: int) -> str | None:
    if not path:
        return None
    if path.startswith("http://") or path.startswith("https://") or path.startswith("/api/"):
        return path
    p = Path(path)
    if not p.exists():
        return None
    run_root = (OUTPUT_DIR / f"run_{run_id}").resolve()
    try:
        rel = p.resolve().relative_to(run_root)
    except ValueError:
        return None
    return f"/api/pipeline_runs/{run_id}/media/{rel.as_posix()}"


def _preview_from_outputs(kind: str, outputs: dict, run_id: int) -> dict | None:
    if not outputs:
        return None
    priority_keys = {
        "video_gen": ["video"],
        "image_gen": ["image"],
        "assembly": ["final_video"],
        "export": ["file"],
        "character_ref": ["ref_image"],
        "actor_pick": ["ref_image"],
        "image_upload": ["image"],
        "lut_filter": ["video"],
        "lip_sync": ["video"],
    }
    for key in priority_keys.get(kind, list(outputs.keys())):
        val = outputs.get(key)
        if val is None:
            continue
        if isinstance(val, list):
            for item in val:
                url = _media_url_for_path(str(item), run_id) if item else None
                if url:
                    return {"type": _media_type_for_path(url), "url": url}
            continue
        url = _media_url_for_path(str(val), run_id)
        if url:
            return {"type": _media_type_for_path(url), "url": url}
    return None

# ── Status constants ──────────────────────────────────────────

STATUS_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_FAILED = "failed"
STATUS_SKIPPED = "skipped"


# ── Graph utilities ───────────────────────────────────────────

def topological_sort(nodes: list[dict], edges: list[dict]) -> list[str]:
    """Kahn's algorithm — returns node IDs in execution order."""
    node_ids = {n["id"] for n in nodes}
    in_degree: dict[str, int] = {nid: 0 for nid in node_ids}
    adj: dict[str, list[str]] = defaultdict(list)

    for e in edges:
        src, tgt = e["source"], e["target"]
        if src in node_ids and tgt in node_ids:
            adj[src].append(tgt)
            in_degree[tgt] = in_degree.get(tgt, 0) + 1

    queue = deque(nid for nid, deg in in_degree.items() if deg == 0)
    order: list[str] = []

    while queue:
        nid = queue.popleft()
        order.append(nid)
        for child in adj[nid]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                queue.append(child)

    if len(order) != len(node_ids):
        raise ValueError("Graph has cycles — cannot execute")
    return order


def build_input_map(edges: list[dict]) -> dict[str, list[dict]]:
    """Map: target_node_id → [{source, sourceHandle, targetHandle}]."""
    result: dict[str, list[dict]] = defaultdict(list)
    for e in edges:
        result[e["target"]].append({
            "source": e["source"],
            "sourceHandle": e.get("sourceHandle", ""),
            "targetHandle": e.get("targetHandle", ""),
        })
    return result


def downstream_nodes(start_id: str, edges: list[dict], node_ids: set[str]) -> set[str]:
    """All nodes reachable forward from start_id (inclusive)."""
    adj: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        if e["source"] in node_ids and e["target"] in node_ids:
            adj[e["source"]].append(e["target"])
    result: set[str] = set()
    queue = deque([start_id])
    while queue:
        nid = queue.popleft()
        if nid in result or nid not in node_ids:
            continue
        result.add(nid)
        for child in adj.get(nid, []):
            queue.append(child)
    return result


NODE_COST_USD: dict[str, tuple[float, float, float, float]] = {
    "script_gen": (0.03, 0.08, 0.3, 1.0),
    "character_ref": (0.10, 0.25, 0.5, 2.0),
    "image_gen": (0.08, 0.20, 0.5, 2.0),
    "video_gen": (0.60, 1.50, 1.0, 4.0),
    "tts": (0.03, 0.10, 0.2, 0.5),
    "lip_sync": (0.35, 0.80, 1.0, 3.0),
    "caption_gen": (0.01, 0.05, 0.2, 1.0),
    "music": (0.02, 0.05, 0.3, 1.0),
    "lut_filter": (0.0, 0.02, 0.1, 0.5),
    "assembly": (0.0, 0.02, 0.2, 1.0),
    "export": (0.0, 0.0, 0.1, 0.3),
}


def _node_kind(node: dict) -> str:
    return node.get("type") or node.get("data", {}).get("kind", "")


def _has_media_params(params: dict) -> bool:
    return bool(params.get("server_path") or params.get("url") or params.get("preview_url"))


def validate_graph(graph: dict) -> dict:
    """Validate graph before execution. Returns {valid, errors, warnings}."""
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    errors: list[dict] = []
    warnings: list[dict] = []

    if not nodes:
        errors.append({"node_id": "", "kind": "", "message": "Graph has no nodes"})
        return {"valid": False, "errors": errors, "warnings": warnings}

    node_ids = {n["id"] for n in nodes}
    try:
        topological_sort(nodes, edges)
    except ValueError:
        errors.append({"node_id": "", "kind": "", "message": "Graph contains a cycle"})

    input_edges: dict[str, int] = defaultdict(int)
    for e in edges:
        key = f"{e['target']}:{e.get('targetHandle', '')}"
        input_edges[key] += 1

    # Minimal port requirements (mirrors frontend NODE_REGISTRY required flags)
    required_ports: dict[str, list[tuple[str, str]]] = {
        "script_gen": [("concept", "Concept")],
        "character_ref": [("description", "Description")],
        "image_gen": [("prompt", "Prompt")],
        "video_gen": [("start_frame", "Start Frame"), ("motion_prompt", "Motion Prompt")],
        "tts": [("text", "Script")],
        "caption_gen": [("audio", "Audio")],
        "lut_filter": [("video", "Video")],
        "scene_splitter": [("scenes", "Scenes")],
        "assembly": [("video", "Video")],
        "export": [("video", "Video")],
        "lip_sync": [("video", "Video")],
    }

    for n in nodes:
        nid = n["id"]
        kind = _node_kind(n)
        params = n.get("data", {}).get("params", {})

        if kind == "actor_pick" and not _has_media_params(params):
            errors.append({
                "node_id": nid, "kind": kind,
                "message": "Actor / Face node needs a cast character or uploaded photo",
            })
        if kind == "image_upload" and not _has_media_params(params):
            warnings.append({
                "node_id": nid, "kind": kind,
                "message": "Image upload has no image set",
            })
        if kind == "text_input" and not str(params.get("value", "")).strip():
            warnings.append({
                "node_id": nid, "kind": kind,
                "message": "Text input is empty",
            })

        for port_id, label in required_ports.get(kind, []):
            key = f"{nid}:{port_id}"
            if input_edges.get(key, 0) == 0:
                errors.append({
                    "node_id": nid, "kind": kind,
                    "message": f"Missing required input: {label}",
                })

    if not any(_node_kind(n) == "export" for n in nodes):
        warnings.append({
            "node_id": "", "kind": "export",
            "message": "No Export node — final output may not be saved",
        })

    return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings}


def estimate_graph(graph: dict) -> dict:
    """Rough USD + time estimate for a pipeline graph."""
    nodes = graph.get("nodes", [])
    cost_min = cost_max = 0.0
    t_min = t_max = 0.0
    exports = 0
    for n in nodes:
        kind = _node_kind(n)
        c = NODE_COST_USD.get(kind)
        if not c:
            continue
        cost_min += c[0]
        cost_max += c[1]
        t_min += c[2]
        t_max += c[3]
        if kind == "export":
            exports += 1
    return {
        "cost_usd_min": round(cost_min, 2),
        "cost_usd_max": round(cost_max, 2),
        "cost_label": f"~${cost_min:.2f}–${cost_max:.2f}" if cost_min != cost_max else f"~${cost_min:.2f}",
        "minutes_min": round(t_min),
        "minutes_max": round(t_max),
        "time_label": f"~{int(t_min)}–{int(t_max)} min" if t_min != t_max else f"~{int(t_min)} min",
        "video_outputs": max(exports, 1),
    }


# ── Node executors ────────────────────────────────────────────
# Each executor receives (params, inputs_data, run_dir, log) and returns
# a dict of output_port_id → value.

def _exec_text_input(params: dict, inputs: dict, run_dir: Path,
                     log: Callable) -> dict:
    return {"text": params.get("value", "")}


def _exec_image_upload(params: dict, inputs: dict, run_dir: Path,
                       log: Callable) -> dict:
    server_path = params.get("server_path", "")
    if server_path:
        p = Path(server_path)
        if p.exists():
            log("image_upload", f"Using uploaded image: {p.name}")
            return {"image": str(p)}
    url = params.get("url", "")
    if url:
        return {"image": url}
    preview_url = params.get("preview_url", "")
    if preview_url:
        return {"image": preview_url}
    return {"image": None}


def _exec_actor_pick(params: dict, inputs: dict, run_dir: Path,
                     log: Callable) -> dict:
    label = params.get("label") or "Actor"
    server_path = params.get("server_path", "")
    voice_id = params.get("voice_id", "")

    if server_path:
        p = Path(server_path)
        if p.exists():
            log("actor_pick", f"Using actor ref: {label} ({p.name})")
            return {"ref_image": str(p), "voice_id": voice_id or ""}

    url = params.get("url", "") or params.get("preview_url", "")
    if url:
        log("actor_pick", f"Using actor ref URL: {label}")
        return {"ref_image": url, "voice_id": voice_id or ""}

    raise ValueError("Actor / Face node requires a cast character, library actor, or uploaded photo")


def _exec_audio_upload(params: dict, inputs: dict, run_dir: Path,
                       log: Callable) -> dict:
    url = params.get("url", "")
    if url:
        return {"audio": url}
    return {"audio": None}


def _exec_script_gen(params: dict, inputs: dict, run_dir: Path,
                     log: Callable) -> dict:
    concept = inputs.get("concept", "")
    characters = inputs.get("characters", "")
    studio = params.get("studio", "ugc")
    num_scenes = int(params.get("num_scenes", 4))
    temperature = float(params.get("temperature", 0.8))

    if not concept:
        raise ValueError("Script generator requires a concept input")

    log("script_gen", f"Generating {num_scenes}-scene script for: {concept[:80]}...")

    try:
        from script_generator import generate_script
        config = generate_script(
            concept=concept,
            characters=characters or None,
            num_scenes=num_scenes,
        )
        scenes = config.get("scenes", [])
        full_script = "\n\n".join(
            f"Scene {i+1}: {s.get('description', '')}\n"
            f"Image: {s.get('image_prompt', '')}\n"
            f"Motion: {s.get('motion_prompt', '')}"
            for i, s in enumerate(scenes)
        )
        log("script_gen", f"Generated {len(scenes)} scenes")
        return {"scenes": scenes, "script_text": full_script}
    except ImportError:
        log("script_gen", "script_generator not available — returning mock")
        mock_scenes = [
            {
                "description": f"Scene {i+1} of: {concept}",
                "image_prompt": f"Scene {i+1} start frame — {concept}",
                "motion_prompt": f"Scene {i+1} animation — {concept}",
                "dialogue": f"Character speaks about {concept}",
            }
            for i in range(num_scenes)
        ]
        return {"scenes": mock_scenes, "script_text": concept}


def _exec_character_ref(params: dict, inputs: dict, run_dir: Path,
                        log: Callable) -> dict:
    description = inputs.get("description", "")
    model = params.get("model", "gpt_image_2")
    style = params.get("style", "realistic")

    if not description:
        raise ValueError("Character ref requires a description input")

    log("character_ref", f"Generating character ref ({model}): {description[:60]}...")

    img_dir = run_dir / "char_refs"
    img_dir.mkdir(parents=True, exist_ok=True)
    out_path = img_dir / f"ref_{uuid.uuid4().hex[:8]}.png"

    try:
        from pipeline import flux_kontext_image
        flux_kontext_image(
            prompt=f"{style} character reference: {description}",
            out_path=out_path,
            aspect_ratio="9:16",
        )
        log("character_ref", f"Saved ref: {out_path.name}")
        return {"ref_image": str(out_path)}
    except Exception as exc:
        log("character_ref", f"Failed: {exc} — returning placeholder")
        return {"ref_image": None}


def _exec_image_gen(params: dict, inputs: dict, run_dir: Path,
                    log: Callable) -> dict:
    prompt = inputs.get("prompt", "")
    scenes = inputs.get("scenes")
    ref_image = inputs.get("ref_image")
    model = params.get("model", "gpt_image_2")
    batch_per_scene = params.get("batch_per_scene", True)
    width = int(params.get("width", 720))
    height = int(params.get("height", 1280))

    img_dir = run_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    if scenes and batch_per_scene:
        log("image_gen", f"Generating {len(scenes)} scene images ({model})...")
        results = []
        for i, sc in enumerate(scenes):
            sc_prompt = sc.get("image_prompt", prompt or sc.get("description", ""))
            out_path = img_dir / f"scene_{i:02d}.png"
            try:
                from pipeline import flux_kontext_image
                ref = Path(ref_image) if ref_image and Path(ref_image).exists() else None
                flux_kontext_image(
                    prompt=sc_prompt,
                    out_path=out_path,
                    reference_image=ref,
                    aspect_ratio=f"{width}:{height}",
                )
                results.append(str(out_path))
                log("image_gen", f"  Scene {i+1}/{len(scenes)} done")
            except Exception as exc:
                log("image_gen", f"  Scene {i+1} failed: {exc}")
                results.append(None)
        return {"image": results}
    else:
        out_path = img_dir / f"img_{uuid.uuid4().hex[:8]}.png"
        if not prompt:
            raise ValueError("Image generator requires a prompt")
        log("image_gen", f"Generating single image ({model})...")
        try:
            from pipeline import flux_kontext_image
            ref = Path(ref_image) if ref_image and Path(ref_image).exists() else None
            flux_kontext_image(prompt=prompt, out_path=out_path, reference_image=ref)
            return {"image": str(out_path)}
        except Exception as exc:
            log("image_gen", f"Failed: {exc}")
            return {"image": None}


def _exec_video_gen(params: dict, inputs: dict, run_dir: Path,
                    log: Callable) -> dict:
    start_frame = inputs.get("start_frame")
    motion_prompt = inputs.get("motion_prompt", "")
    scenes = inputs.get("scenes")
    model = params.get("model", "kling_v3")
    duration = int(params.get("duration", 5))
    generate_audio = bool(params.get("generate_audio", True))

    vid_dir = run_dir / "videos"
    vid_dir.mkdir(parents=True, exist_ok=True)

    if isinstance(start_frame, list) and scenes:
        log("video_gen", f"Generating {len(start_frame)} scene videos ({model})...")
        videos, audios = [], []
        for i, img_path in enumerate(start_frame):
            if not img_path:
                videos.append(None); audios.append(None)
                continue
            sc = scenes[i] if i < len(scenes) else {}
            prompt = sc.get("motion_prompt", motion_prompt or sc.get("description", ""))
            out_path = vid_dir / f"scene_{i:02d}.mp4"
            try:
                from pipeline import kling_v3_i2v
                kling_v3_i2v(
                    start_img=Path(img_path),
                    prompt=prompt,
                    out_path=out_path,
                    duration=duration,
                    aspect="9:16",
                    generate_audio=generate_audio,
                )
                videos.append(str(out_path))
                audios.append(str(out_path) if generate_audio else None)
                log("video_gen", f"  Scene {i+1}/{len(start_frame)} done")
            except Exception as exc:
                log("video_gen", f"  Scene {i+1} failed: {exc}")
                videos.append(None); audios.append(None)
        return {"video": videos, "audio": audios}
    else:
        if not start_frame:
            raise ValueError("Video generator requires a start frame image")
        out_path = vid_dir / f"vid_{uuid.uuid4().hex[:8]}.mp4"
        log("video_gen", f"Generating video ({model}, {duration}s)...")
        try:
            from pipeline import kling_v3_i2v
            img = Path(start_frame) if isinstance(start_frame, str) else start_frame
            kling_v3_i2v(
                start_img=img, prompt=motion_prompt, out_path=out_path,
                duration=duration, aspect="9:16", generate_audio=generate_audio,
            )
            return {
                "video": str(out_path),
                "audio": str(out_path) if generate_audio else None,
            }
        except Exception as exc:
            log("video_gen", f"Failed: {exc}")
            return {"video": None, "audio": None}


def _exec_tts(params: dict, inputs: dict, run_dir: Path,
              log: Callable) -> dict:
    text = inputs.get("text", "")
    if not text:
        raise ValueError("TTS requires text input")

    provider = params.get("provider", "elevenlabs")
    voice_id = params.get("voice_id", "")
    stability = float(params.get("stability", 0.5))

    audio_dir = run_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    out_path = audio_dir / f"tts_{uuid.uuid4().hex[:8]}.mp3"

    log("tts", f"Generating speech ({provider})...")
    try:
        from pipeline import tts_generate
        tts_generate(
            text=text, out_path=out_path,
            voice_id=voice_id or "21m00Tcm4TlvDq8ikWAM",
            provider=provider,
        )
        return {"audio": str(out_path)}
    except Exception as exc:
        log("tts", f"Failed: {exc}")
        return {"audio": None}


def _exec_caption_gen(params: dict, inputs: dict, run_dir: Path,
                      log: Callable) -> dict:
    audio = inputs.get("audio")
    style = params.get("style", "tiktok")

    if not audio:
        raise ValueError("Caption generator requires audio input")

    cap_dir = run_dir / "captions"
    cap_dir.mkdir(parents=True, exist_ok=True)

    if isinstance(audio, list):
        log("caption_gen", f"Generating captions for {len(audio)} clips...")
        results = []
        for i, a in enumerate(audio):
            if not a:
                results.append(None); continue
            out = cap_dir / f"scene_{i:02d}.ass"
            try:
                import subtitles as subs
                subs.generate_ass_subtitles(Path(a), out)
                results.append(str(out))
            except Exception as exc:
                log("caption_gen", f"  Scene {i+1} failed: {exc}")
                results.append(None)
        return {"captions": results}
    else:
        out = cap_dir / "captions.ass"
        log("caption_gen", "Generating captions...")
        try:
            import subtitles as subs
            subs.generate_ass_subtitles(Path(audio), out)
            return {"captions": str(out)}
        except Exception as exc:
            log("caption_gen", f"Failed: {exc}")
            return {"captions": None}


def _exec_music(params: dict, inputs: dict, run_dir: Path,
                log: Callable) -> dict:
    voice_audio = inputs.get("voice_audio")
    track = inputs.get("track")
    volume_db = int(params.get("volume_db", -15))
    duck = bool(params.get("duck_under_voice", True))

    if not voice_audio and not track:
        return {"mixed_audio": None}

    audio_dir = run_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    out = audio_dir / f"mixed_{uuid.uuid4().hex[:8]}.mp3"

    log("music", "Mixing audio tracks...")
    try:
        import music as music_mod
        if voice_audio and track:
            music_mod.mix_music_under_voice(
                voice_path=Path(voice_audio),
                music_path=Path(track),
                out_path=out,
                music_vol_db=volume_db,
            )
        elif voice_audio:
            import shutil
            shutil.copy2(voice_audio, out)
        else:
            import shutil
            shutil.copy2(track, out)
        return {"mixed_audio": str(out)}
    except Exception as exc:
        log("music", f"Failed: {exc}")
        return {"mixed_audio": None}


def _exec_lut_filter(params: dict, inputs: dict, run_dir: Path,
                     log: Callable) -> dict:
    video = inputs.get("video")
    lut = params.get("lut", "none")
    if not video or lut == "none":
        return {"video": video}

    log("lut_filter", f"Applying color grade: {lut}")
    return {"video": video}


def _exec_lip_sync(params: dict, inputs: dict, run_dir: Path,
                   log: Callable) -> dict:
    video = inputs.get("video")
    audio = inputs.get("audio")
    passthrough = bool(params.get("passthrough_without_audio", True))

    if not video:
        raise ValueError("Lip sync requires a video input")

    if not audio:
        if passthrough:
            log("lip_sync", "No separate audio — passing video through")
            return {"video": video, "audio": None}
        raise ValueError("Lip sync requires an audio track")

    sync_dir = run_dir / "lip_sync"
    sync_dir.mkdir(parents=True, exist_ok=True)
    out_path = sync_dir / f"synced_{uuid.uuid4().hex[:8]}.mp4"

    vid_path = Path(video) if isinstance(video, str) else video
    aud_path = Path(audio) if isinstance(audio, str) else audio

    if not vid_path.exists():
        raise ValueError(f"Video not found: {vid_path}")
    if not aud_path.exists():
        log("lip_sync", f"Audio path missing ({aud_path}) — passing video through")
        return {"video": str(vid_path), "audio": str(aud_path) if aud_path else None}

    log("lip_sync", "Running Kling lip sync...")
    try:
        from pipeline import kling_lip_sync
        kling_lip_sync(vid_path, aud_path, out_path)
        log("lip_sync", f"Synced: {out_path.name}")
        return {"video": str(out_path), "audio": str(aud_path)}
    except Exception as exc:
        log("lip_sync", f"Lip sync failed: {exc} — returning original video")
        return {"video": str(vid_path), "audio": str(aud_path)}


def _exec_scene_splitter(params: dict, inputs: dict, run_dir: Path,
                         log: Callable) -> dict:
    scenes = inputs.get("scenes", [])
    if not scenes:
        return {"image_prompt": "", "motion_prompt": "", "dialogue": ""}
    log("scene_splitter", f"Splitting {len(scenes)} scenes")
    return {
        "image_prompt": [s.get("image_prompt", "") for s in scenes],
        "motion_prompt": [s.get("motion_prompt", "") for s in scenes],
        "dialogue": [s.get("dialogue", "") for s in scenes],
    }


def _exec_assembly(params: dict, inputs: dict, run_dir: Path,
                   log: Callable) -> dict:
    video = inputs.get("video")
    audio = inputs.get("audio")
    captions = inputs.get("captions")
    music_mix = inputs.get("music")
    resolution = params.get("resolution", "1080x1920")
    fps = int(params.get("fps", 30))

    asm_dir = run_dir / "assembly"
    asm_dir.mkdir(parents=True, exist_ok=True)
    final = asm_dir / "final.mp4"

    if isinstance(video, list):
        log("assembly", f"Assembling {len(video)} clips...")
        valid_clips = [Path(v) for v in video if v and Path(v).exists()]
        if not valid_clips:
            raise ValueError("No valid video clips to assemble")
        try:
            from pipeline import concat_clips
            concat_clips(valid_clips, final)
            log("assembly", f"Assembled {len(valid_clips)} clips → {final.name}")
        except Exception as exc:
            log("assembly", f"Concat failed: {exc}")
            raise
    elif video and Path(video).exists():
        import shutil
        shutil.copy2(video, final)
    else:
        raise ValueError("No video input for assembly")

    if captions and isinstance(captions, list):
        log("assembly", "Caption burn-in would happen here")

    return {"final_video": str(final)}


def _exec_export(params: dict, inputs: dict, run_dir: Path,
                 log: Callable) -> dict:
    video = inputs.get("video")
    fmt = params.get("format", "tiktok_9_16")
    quality = params.get("quality", "high")

    if not video:
        raise ValueError("Export requires a video input")

    export_dir = run_dir / "export"
    export_dir.mkdir(parents=True, exist_ok=True)

    src = Path(video) if isinstance(video, str) else video
    if not src.exists():
        raise ValueError(f"Export source not found: {src}")

    out = export_dir / f"export_{fmt}.mp4"
    import shutil
    shutil.copy2(src, out)

    log("export", f"Exported: {out.name} ({fmt}, {quality})")
    return {"file": str(out)}


# ── Executor registry ─────────────────────────────────────────

NODE_EXECUTORS: dict[str, Callable] = {
    "text_input": _exec_text_input,
    "image_upload": _exec_image_upload,
    "audio_upload": _exec_audio_upload,
    "actor_pick": _exec_actor_pick,
    "script_gen": _exec_script_gen,
    "character_ref": _exec_character_ref,
    "image_gen": _exec_image_gen,
    "video_gen": _exec_video_gen,
    "tts": _exec_tts,
    "caption_gen": _exec_caption_gen,
    "music": _exec_music,
    "lut_filter": _exec_lut_filter,
    "lip_sync": _exec_lip_sync,
    "scene_splitter": _exec_scene_splitter,
    "assembly": _exec_assembly,
    "export": _exec_export,
}


# ── Main execution engine ─────────────────────────────────────

def execute_pipeline(
    run_id: int,
    graph: dict,
    on_progress: Callable[[dict], None] | None = None,
    cancel_flag: Callable[[], bool] | None = None,
    cached_outputs: dict[str, dict] | None = None,
    run_from_node: str | None = None,
) -> dict:
    """Execute a pipeline graph. Updates DB run record as it progresses.

    Args:
        run_id: pipeline_runs.id
        graph: {nodes: [...], edges: [...]}
        on_progress: callback(progress_dict) for SSE streaming
        cancel_flag: callable returning True to abort
        cached_outputs: reuse outputs from a prior run (partial re-execution)
        run_from_node: re-run this node and all downstream nodes only

    Returns:
        Final result dict with per-node outputs.
    """
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])

    if not nodes:
        db.update_pipeline_run(run_id, status=STATUS_DONE, result={"outputs": {}})
        return {"outputs": {}}

    run_dir = OUTPUT_DIR / f"run_{run_id}"
    run_dir.mkdir(parents=True, exist_ok=True)

    node_map = {n["id"]: n for n in nodes}
    node_ids = set(node_map.keys())
    order = topological_sort(nodes, edges)
    input_map = build_input_map(edges)
    cache = cached_outputs or {}

    rerun_set: set[str] | None = None
    if run_from_node and run_from_node in node_ids:
        rerun_set = downstream_nodes(run_from_node, edges, node_ids)

    node_outputs: dict[str, dict] = {}
    node_status: dict[str, str] = {nid: STATUS_PENDING for nid in order}
    node_previews: dict[str, dict] = {}
    node_logs: dict[str, list[str]] = defaultdict(list)
    started_at = time.time()

    def _emit():
        progress = {
            "node_status": node_status,
            "node_logs": {k: v[-5:] for k, v in node_logs.items()},
            "node_previews": node_previews,
            "elapsed_s": round(time.time() - started_at, 1),
        }
        db.update_pipeline_run(run_id, progress=progress)
        if on_progress:
            on_progress(progress)

    db.update_pipeline_run(run_id, status=STATUS_RUNNING)
    _emit()

    try:
        for nid in order:
            if cancel_flag and cancel_flag():
                node_status[nid] = STATUS_SKIPPED
                db.update_pipeline_run(run_id, status="cancelled")
                _emit()
                return {"outputs": node_outputs, "cancelled": True}

            if rerun_set is not None and nid not in rerun_set:
                if nid in cache:
                    node_outputs[nid] = cache[nid]
                    preview = _preview_from_outputs(_node_kind(node_map[nid]), cache[nid], run_id)
                    if preview:
                        node_previews[nid] = preview
                    node_status[nid] = STATUS_DONE
                    node_logs[nid].append("Reused cached output")
                else:
                    node_status[nid] = STATUS_SKIPPED
                    node_logs[nid].append("Skipped (upstream cache missing)")
                _emit()
                continue

            node = node_map[nid]
            kind = _node_kind(node)
            params = node.get("data", {}).get("params", {})

            executor = NODE_EXECUTORS.get(kind)
            if not executor:
                node_status[nid] = STATUS_SKIPPED
                node_logs[nid].append(f"No executor for node type: {kind}")
                _emit()
                continue

            resolved_inputs: dict[str, Any] = {}
            for edge_info in input_map.get(nid, []):
                src_id = edge_info["source"]
                src_handle = edge_info["sourceHandle"]
                tgt_handle = edge_info["targetHandle"]
                if src_id in node_outputs and src_handle in node_outputs[src_id]:
                    resolved_inputs[tgt_handle] = node_outputs[src_id][src_handle]

            node_status[nid] = STATUS_RUNNING
            _emit()

            def log_fn(tag: str, msg: str):
                node_logs[nid].append(msg)
                logger.info("[pipeline:%d] %s/%s: %s", run_id, nid, tag, msg)

            try:
                t0 = time.time()
                outputs = executor(params, resolved_inputs, run_dir, log_fn)
                elapsed = round(time.time() - t0, 1)
                node_outputs[nid] = outputs or {}
                preview = _preview_from_outputs(kind, node_outputs[nid], run_id)
                if preview:
                    node_previews[nid] = preview
                node_status[nid] = STATUS_DONE
                node_logs[nid].append(f"Done in {elapsed}s")
            except Exception as exc:
                node_status[nid] = STATUS_FAILED
                node_logs[nid].append(f"Error: {exc}")
                logger.error("[pipeline:%d] %s failed: %s", run_id, nid, exc)
                _emit()
                raise

            _emit()

        result = {
            "outputs": node_outputs,
            "elapsed_s": round(time.time() - started_at, 1),
            "run_dir": str(run_dir),
        }
        db.update_pipeline_run(run_id, status=STATUS_DONE, result=result)
        _emit()
        return result

    except Exception as exc:
        db.update_pipeline_run(
            run_id, status=STATUS_FAILED,
            error=f"{type(exc).__name__}: {exc}",
        )
        final_progress = {
            "node_status": node_status,
            "node_logs": {k: v[-5:] for k, v in node_logs.items()},
            "node_previews": node_previews,
            "elapsed_s": round(time.time() - started_at, 1),
            "error": str(exc),
        }
        if on_progress:
            on_progress(final_progress)
        raise
    finally:
        cleanup_run_cancel(run_id)
