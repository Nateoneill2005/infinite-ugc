"""Video vibe analysis for background-music matching (Gemini vision + audio heuristics)."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except Exception:
    pass

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash").strip()
MAX_VIDEO_BYTES = int(os.environ.get("GEMINI_MAX_VIDEO_BYTES", str(24 * 1024 * 1024)))

MUSIC_VIBE_PROMPT = """Analyze this short UGC/ad video clip for background music selection.
Return JSON only with these keys:
- "content_type": talking_head|product_demo|dance|lifestyle_broll|testimonial|unboxing|other
- "mood": calm|chill|happy|energetic|hype|serious|inspirational|funny|romantic|moody
- "energy": number 0.0-1.0
- "pace": slow|medium|fast
- "visual_vibe": 1-2 sentences (camera, setting, product, movement)
- "has_speech": boolean
- "dance_energy": number 0.0-1.0 (dancing/club movement, not general gesturing)
- "music_style_fit": array of up to 4 genre ids from: pop, hip_hop, trap, rnb, electronic, dance, house, indie, rock, latin, ambient, cinematic, lofi
- "avoid_genres": array of genre ids that would clash (e.g. heavy EDM for calm testimonial)
- "search_terms": array of 4-6 iTunes/Spotify search phrases for subtle bed music that fits THIS clip
- "summary": one sentence describing the clip vibe
"""


def gemini_available() -> bool:
    return bool(GEMINI_API_KEY)


def _strip_json_fences(text: str) -> str:
    content = (text or "").strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
    return content.strip()


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def _heuristic_from_audio(vol: dict[str, Any]) -> dict[str, Any]:
    """Infer music vibe from ffmpeg loudness (no vision)."""
    has_speech = bool(vol.get("has_speech"))
    lufs = vol.get("measured_lufs")
    lra = vol.get("loudness_range_lu") or 8.0
    duration_s = float(vol.get("duration_s") or 0)

    if has_speech:
        content_type = "talking_head"
        dance_energy = 0.12
        mood = "calm" if (lufs is not None and lufs < -22) else "happy"
        energy = 0.42 if mood == "calm" else 0.52
        pace = "medium"
        visual_vibe = "Talking-head UGC with clear speech — needs subtle underscore, not club drops"
        fit = ["lofi", "ambient", "pop", "rnb"]
        avoid = ["dance", "trap"]
        if lufs is not None and lufs > -18:
            avoid.append("house")
        search_terms = [
            "chill lofi beats instrumental",
            "soft vlog background music",
            "acoustic lifestyle underscore",
            "ambient pop bed no vocals",
        ]
        summary = "Speech-forward UGC — prefer low-key bed music under dialogue"
    elif lufs is not None and lufs < -32:
        content_type = "lifestyle_broll"
        dance_energy = 0.2
        mood, energy, pace = "chill", 0.38, "slow"
        visual_vibe = "Quiet B-roll — music can carry more presence"
        fit = ["ambient", "cinematic", "lofi", "indie"]
        avoid = ["trap", "hip_hop"]
        search_terms = ["ambient cinematic underscore", "chill instrumental", "soft indie bed"]
        summary = "Mostly silent visuals — gentle cinematic or ambient bed"
    else:
        content_type = "lifestyle_broll"
        dance_energy = 0.35
        mood, energy = "happy", 0.58
        pace = "fast" if duration_s and duration_s < 18 else "medium"
        visual_vibe = "Upbeat visual content without dominant speech"
        fit = ["pop", "electronic", "indie", "dance"]
        avoid = []
        search_terms = ["upbeat pop instrumental", "feel good background music", "light electronic bed"]
        summary = "Visual-led clip — moderate energy instrumental"

    if lra > 11 and has_speech:
        mood = "calm"
        energy = min(energy, 0.45)

    return {
        "ok": True,
        "content_type": content_type,
        "mood": mood,
        "energy": round(energy, 2),
        "pace": pace,
        "visual_vibe": visual_vibe,
        "has_speech": has_speech,
        "dance_energy": dance_energy,
        "music_style_fit": fit,
        "avoid_genres": avoid,
        "search_terms": search_terms,
        "summary": summary,
        "analysis_method": "audio_heuristic",
        "video_analyzed": False,
    }


def _analyze_with_gemini(video_bytes: bytes, mime: str = "video/mp4") -> dict[str, Any]:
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
                    types.Part.from_text(text=MUSIC_VIBE_PROMPT),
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
        raise ValueError("gemini_invalid_json")
    data["analysis_method"] = f"gemini_{GEMINI_MODEL}"
    data["video_analyzed"] = True
    data["ok"] = True
    if "energy" in data:
        data["energy"] = round(_clamp01(float(data["energy"])), 2)
    if "dance_energy" in data:
        data["dance_energy"] = round(_clamp01(float(data["dance_energy"])), 2)
    return data


def _normalize_vibe(raw: dict[str, Any], *, base_audio: dict[str, Any] | None = None) -> dict[str, Any]:
    """Merge Gemini/heuristic output into a stable schema."""
    vol = base_audio or {}
    has_speech = raw.get("has_speech")
    if has_speech is None:
        has_speech = vol.get("has_speech", False)

    dance = raw.get("dance_energy")
    if dance is None:
        dance = 0.15 if has_speech else 0.35
    dance = _clamp01(float(dance))

    energy = raw.get("energy")
    if energy is None:
        energy = 0.45 if has_speech else 0.55
    energy = _clamp01(float(energy))

    fit = raw.get("music_style_fit") or []
    if isinstance(fit, str):
        fit = [fit]
    avoid = raw.get("avoid_genres") or []
    if isinstance(avoid, str):
        avoid = [avoid]
    terms = raw.get("search_terms") or raw.get("search_queries") or []
    if isinstance(terms, str):
        terms = [terms]

    return {
        "ok": True,
        "content_type": str(raw.get("content_type") or "other").strip().lower(),
        "mood": str(raw.get("mood") or "calm").strip().lower(),
        "energy": round(energy, 2),
        "pace": str(raw.get("pace") or "medium").strip().lower(),
        "visual_vibe": str(raw.get("visual_vibe") or "").strip(),
        "has_speech": bool(has_speech),
        "dance_energy": round(dance, 2),
        "music_style_fit": [str(g).strip().lower() for g in fit if g][:6],
        "avoid_genres": [str(g).strip().lower() for g in avoid if g][:6],
        "search_terms": [str(t).strip() for t in terms if t][:8],
        "summary": str(raw.get("summary") or "").strip(),
        "analysis_method": raw.get("analysis_method", "unknown"),
        "video_analyzed": bool(raw.get("video_analyzed")),
        "measured_lufs": vol.get("measured_lufs"),
        "duration_s": vol.get("duration_s"),
    }


def analyze_video_for_music_vibe(video_path: str | Path) -> dict[str, Any]:
    """
    Analyze a local video for music-matching vibe.
    Prefers Gemini vision when available; always uses ffmpeg audio heuristics as base/fallback.
    """
    path = Path(video_path)
    out: dict[str, Any] = {
        "ok": False,
        "error": "Video not found",
        "content_type": "other",
        "mood": "calm",
        "energy": 0.45,
        "pace": "medium",
        "visual_vibe": "",
        "has_speech": False,
        "dance_energy": 0.2,
        "music_style_fit": ["lofi", "ambient", "pop"],
        "avoid_genres": [],
        "search_terms": [],
        "summary": "",
        "analysis_method": "none",
        "video_analyzed": False,
    }
    if not path.is_file():
        return out

    from music_volume_analyzer import analyze_video_for_music_volume
    vol = analyze_video_for_music_volume(path)
    heuristic = _normalize_vibe(_heuristic_from_audio(vol), base_audio=vol)

    if gemini_available():
        try:
            data = path.read_bytes()
            if len(data) <= MAX_VIDEO_BYTES and len(data) >= 1024:
                gem = _normalize_vibe(_analyze_with_gemini(data), base_audio=vol)
                # Trust vision for content_type/dance; keep audio speech flag if Gemini missed it
                if vol.get("has_speech") and not gem.get("has_speech"):
                    gem["has_speech"] = True
                    gem["dance_energy"] = min(gem.get("dance_energy", 0.3), 0.25)
                if not gem.get("search_terms"):
                    gem["search_terms"] = heuristic.get("search_terms", [])
                return gem
        except Exception as exc:
            heuristic["gemini_error"] = str(exc)[:200]

    return heuristic
