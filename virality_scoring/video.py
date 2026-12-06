"""Post-render multimodal episode scoring — Gemini watches the final video."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
except Exception:
    pass

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash").strip()
MAX_VIDEO_BYTES = int(os.environ.get("GEMINI_MAX_VIDEO_BYTES", str(24 * 1024 * 1024)))


def video_scoring_available() -> bool:
    if not GEMINI_API_KEY:
        return False
    try:
        from google import genai  # noqa: F401
        return True
    except ImportError:
        return False


def _strip_json_fences(text: str) -> str:
    content = (text or "").strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
    return content.strip()


def load_video_bytes(source: str | Path) -> tuple[bytes, str]:
    """Load video bytes from a local path or HTTP(S) URL."""
    import requests

    raw = str(source).strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        resp = requests.get(raw, timeout=120, stream=True)
        resp.raise_for_status()
        chunks: list[bytes] = []
        size = 0
        for chunk in resp.iter_content(chunk_size=65536):
            if not chunk:
                continue
            size += len(chunk)
            if size > MAX_VIDEO_BYTES:
                raise ValueError(f"Video exceeds {MAX_VIDEO_BYTES // (1024 * 1024)}MB limit")
            chunks.append(chunk)
        data = b"".join(chunks)
        if len(data) < 1024:
            raise ValueError("Video file too small")
        ctype = (resp.headers.get("Content-Type") or "video/mp4").split(";")[0].strip()
        if not ctype.startswith("video/"):
            ctype = "video/mp4"
        return data, ctype

    path = Path(raw)
    if not path.is_file():
        raise FileNotFoundError(f"Video not found: {path}")
    data = path.read_bytes()
    if len(data) > MAX_VIDEO_BYTES:
        raise ValueError(f"Video exceeds {MAX_VIDEO_BYTES // (1024 * 1024)}MB limit")
    if len(data) < 1024:
        raise ValueError("Video file too small")
    suffix = path.suffix.lower()
    mime = {
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".webm": "video/webm",
        ".mkv": "video/x-matroska",
        ".m4v": "video/x-m4v",
    }.get(suffix, "video/mp4")
    return data, mime


def _analyze_video_with_gemini(
    video_bytes: bytes,
    mime: str,
    *,
    system: str,
    user: str,
) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[
            types.Content(
                role="user",
                parts=[
                    types.Part.from_bytes(data=video_bytes, mime_type=mime),
                    types.Part.from_text(text=f"{system}\n\n{user}"),
                ],
            )
        ],
        config=types.GenerateContentConfig(
            temperature=0.35,
            response_mime_type="application/json",
        ),
    )
    data = json.loads(_strip_json_fences(response.text or "{}"))
    if not isinstance(data, dict):
        raise ValueError("Expected JSON object from Gemini")
    return data


def score_episode_video(
    ep: dict,
    video: bytes | str | Path,
    *,
    mime: str = "video/mp4",
    threshold: int = 75,
    client_id: int | None = None,
    persist: bool = True,
    script_prescore: dict | None = None,
) -> dict:
    """Score a rendered episode by watching the final video with Gemini."""
    import database as db

    from virality_scoring.episode import (
        _collect_scenes,
        _content_has_product,
        _parse_episode_config,
        build_scoring_context,
        _build_scoring_user_prompt,
    )
    from virality_scoring.rubric import episode_video_system_prompt
    from virality_scoring.verdict import finalize_episode_score

    if not video_scoring_available():
        raise RuntimeError("GEMINI_API_KEY not configured — video scoring unavailable")

    eid = int(ep["id"])
    cfg = _parse_episode_config(ep)

    title = ep.get("title", "")
    studio = cfg.get("template_id") or cfg.get("studio") or "ugc"
    platform = cfg.get("target_platform") or cfg.get("output_format") or "tiktok"
    scenes = _collect_scenes(ep, cfg)
    has_product = _content_has_product(cfg, scenes)
    if client_id is None:
        client_id = ep.get("client_id") or cfg.get("client_id")
        if client_id is not None:
            try:
                client_id = int(client_id)
            except (TypeError, ValueError):
                client_id = None

    if isinstance(video, (str, Path)):
        video_bytes, mime = load_video_bytes(video)
    else:
        video_bytes = video
        if len(video_bytes) > MAX_VIDEO_BYTES:
            raise ValueError(f"Video exceeds {MAX_VIDEO_BYTES // (1024 * 1024)}MB limit")

    _, concept_line, script_block = _build_scoring_user_prompt(ep, for_video=True)
    context = build_scoring_context(ep)
    system = episode_video_system_prompt(
        studio=studio,
        platform=str(platform),
        client_id=client_id,
        has_product=has_product,
    )
    user = (
        "You watched the full rendered video above. Score what you actually saw and heard.\n"
        "Compare against the production context and motion prompts below — flag every mismatch.\n\n"
        f"TITLE: {title}\nCONCEPT: {concept_line}\n\n"
        f"PRODUCTION CONTEXT (prompt vs render QA):\n{context or '(none)'}\n\n"
        f"SCRIPT (reference — delivery may differ):\n{script_block}"
    )

    data = _analyze_video_with_gemini(video_bytes, mime, system=system, user=user)
    out = finalize_episode_score(data, threshold=threshold, watched_video=True)
    out["analysis_source"] = "video"
    out["watched_video"] = True
    out["video_analyzed"] = True
    out["analyst_model"] = GEMINI_MODEL
    if script_prescore:
        out["script_prescore"] = script_prescore

    if persist:
        db.patch_episode_config(eid, {"virality_score": out})
    return out
