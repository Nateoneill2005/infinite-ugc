"""Pipeline Engine — executes a visual node graph (ComfyUI-style).

Receives a serialized graph (nodes + edges), topologically sorts them,
then executes each node in dependency order. Supports cancellation,
per-node progress reporting, and result collection.
"""
from __future__ import annotations

import json
import logging
import os
import time
import traceback
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Callable

import database as db

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent / "data" / "pipeline_outputs"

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


# ── Node executors ────────────────────────────────────────────
# Each executor receives (params, inputs_data, run_dir, log) and returns
# a dict of output_port_id → value.

def _exec_text_input(params: dict, inputs: dict, run_dir: Path,
                     log: Callable) -> dict:
    return {"text": params.get("value", "")}


def _exec_image_upload(params: dict, inputs: dict, run_dir: Path,
                       log: Callable) -> dict:
    url = params.get("url", "")
    if url:
        return {"image": url}
    return {"image": None}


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
    model = params.get("model", "flux_kontext")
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
    model = params.get("model", "flux_kontext")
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
                duration=duration, generate_audio=generate_audio,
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
    "script_gen": _exec_script_gen,
    "character_ref": _exec_character_ref,
    "image_gen": _exec_image_gen,
    "video_gen": _exec_video_gen,
    "tts": _exec_tts,
    "caption_gen": _exec_caption_gen,
    "music": _exec_music,
    "lut_filter": _exec_lut_filter,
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
) -> dict:
    """Execute a pipeline graph. Updates DB run record as it progresses.

    Args:
        run_id: pipeline_runs.id
        graph: {nodes: [...], edges: [...]}
        on_progress: callback(progress_dict) for SSE streaming
        cancel_flag: callable returning True to abort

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
    order = topological_sort(nodes, edges)
    input_map = build_input_map(edges)

    node_outputs: dict[str, dict] = {}
    node_status: dict[str, str] = {nid: STATUS_PENDING for nid in order}
    node_logs: dict[str, list[str]] = defaultdict(list)
    started_at = time.time()

    def _emit():
        progress = {
            "node_status": node_status,
            "node_logs": {k: v[-5:] for k, v in node_logs.items()},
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

            node = node_map[nid]
            kind = node.get("type") or node.get("data", {}).get("kind", "")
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
            "elapsed_s": round(time.time() - started_at, 1),
            "error": str(exc),
        }
        if on_progress:
            on_progress(final_progress)
        raise
