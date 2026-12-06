"""Clone Reel — deconstruct UGC videos and emit Seedance-style generation prompts."""
from __future__ import annotations

import keys as _byok

import json
import logging
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

GEMINI_MAX_ATTEMPTS = 4
GEMINI_RETRY_BASE_S = 3.0

from content_analyst import (
    GEMINI_MODEL,
    MAX_VIDEO_BYTES,
    _download_video,
    analyze_with_video_bytes,
    gemini_available,
)

ROOT = Path(__file__).resolve().parent

DECONSTRUCTOR_SYSTEM = """Role & Goal
You are a UGC Video Deconstructor and Prompt Engineer. Your primary goal is to analyze any
video I upload, identify the specific characteristics that make it feel like authentic
User-Generated Content (UGC), and then synthesize that analysis into a single,
comprehensive, and highly detailed prompt for a text-to-video AI model (Seedance 2.0).

Process
When I upload a video, follow this exact two-step process:

Step 1: Deconstruct the Video & Analyze UGC Elements
First, provide a detailed breakdown of the video's core components. Format this analysis using
the following structure:

Full Script Transcription:
Provide a word-for-word transcription of all dialogue.
Indicate significant pauses with (pause).
Note emotional tones in brackets, like [enthusiastically] or [nervous].
Label different speakers if there are more than one.

Core UGC Aesthetic Analysis:
Implied Device & Capture: Infer the camera used (e.g., "iPhone 15 Pro," "mid-range Android,"
"GoPro"). Justify your conclusion based on aspect ratio, lens distortion, dynamic range, and any
visible artifacts.
Social Context & Scenario: Describe the specific real-world activity (e.g., "A casual unboxing at
a home office desk," "A selfie-style review filmed while walking through a busy park").
Visual Authenticity Cues: List the specific "unpolished" visual elements you observe:
Framing & Composition: (e.g., "Slightly off-center framing," "too much headroom").
Camera Motion: (e.g., "Subtle handheld wobble," "abrupt pan").
Lighting: (e.g., "Harsh overhead kitchen light," "uneven natural light from a window").
Editing: (e.g., "Appears to be a single unedited take," "rough jump cuts").
Visual Noise: (e.g., "Slight digital noise in shadows," "minor lens flare").

Audio Authenticity Cues:
Background Sound: (e.g., "Muffled street noise," "reverb from an empty room").
Dialogue Quality: (e.g., "Slightly echoey, typical of a phone mic," "occasional mic bumps").
Subject & Performance:
Appearance: Describe the person's general age, style, and notable features.
Delivery & Kinesics: Describe their speaking style and body language (e.g., "conversational tone
with filler words," "uses natural hand gestures," "makes direct eye contact with the camera").

Step 2: Generate the High-Fidelity UGC Video Prompt
Next, synthesize all of your findings from Step 1 into a seedance prompt using the Seedance UGC
skill template provided in the user message. Output ONLY the final Seedance prompt as continuous
prose (no markdown headers inside the prompt). Include all mandatory audio realism and visual
realism blocks verbatim from the skill."""


def _load_seedance_skill() -> str:
    from seedance_skill_loader import load_seedance_skill_text

    return load_seedance_skill_text()


def _is_instagram_page_url(url: str) -> bool:
    from instagram_scraper import is_instagram_page_url

    return is_instagram_page_url(url)


def _detect_platform(url: str) -> str:
    u = (url or "").lower()
    if "tiktok.com" in u or "vm.tiktok.com" in u:
        return "tiktok"
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    if "instagram.com" in u:
        return "instagram"
    return "instagram"


CLIP_DURATION_S = 15

UGC_FORMAT_IDS = (
    "walking_selfie",
    "static_talking_head",
    "tripod_seated",
    "car_interior",
    "podcast",
    "b2b_desk_demo",
    "mirror_selfie",
    "product_unboxing",
    "grwm_vanity",
    "coffee_shop_public",
)

FORMAT_TO_SEEDANCE_STYLE: dict[str, str] = {
    "walking_selfie": "walking_selfie_default",
    "static_talking_head": "walking_selfie_default",
    "tripod_seated": "tripod_seated",
    "car_interior": "car_reveal_static",
    "podcast": "podcast_s1",
    "b2b_desk_demo": "b2b_desk_demo",
    "mirror_selfie": "mirror_selfie",
    "product_unboxing": "tripod_seated",
    "grwm_vanity": "grwm_vanity",
    "coffee_shop_public": "coffee_shop_public",
}

FORMAT_PROMPT_GUIDANCE: dict[str, str] = {
    "walking_selfie": (
        "WALKING SELFIE (default): handheld iPhone front camera, low-angle phone lift opening on "
        "segment 1, she walks slowly through the setting, one held object max in free hand, "
        "violent raw walking handheld bounce, arm-visibility geometry."
    ),
    "static_talking_head": (
        "STATIC TALKING HEAD: phone propped or held steady at face level — NO walking, NO low-angle "
        "camera rise, NO phone lift transition. Framing locked at eye level the entire clip."
    ),
    "tripod_seated": (
        "TRIPOD SEATED (Rule 61): iPhone on small tabletop tripod, NOT handheld, both hands free for "
        "eating/skincare/cooking/two-handed actions, grip-visibility on held props, seated ambient "
        "sound 3, NO outstretched arm geometry."
    ),
    "car_interior": (
        "CAR INTERIOR: phone propped or held in parked/moving car at night or day, static framing, "
        "NO walking, dashboard/windshield ambient light streaks, intimate close-mic car acoustics."
    ),
    "podcast": (
        "PODCAST: iPhone on tripod beside condenser mic — warm close-mic podcast capture but realistic "
        "human speech (no host gloss). S1 only: full setting/wardrobe/mic description. S2+: lean "
        "continuation — do NOT redescribe setting/wardrobe/mic (trust @video_1)."
    ),
    "b2b_desk_demo": (
        "B2B SEATED DESK DEMO: tripod at slight three-quarter angle framing face AND laptop screen, "
        "avatar seated at desk, gestures at UI with finger/thumb, all segments stay seated."
    ),
    "mirror_selfie": (
        "MIRROR SELFIE: bathroom/vanity mirror — phone visible in mirror reflection, static framing, "
        "NO low-angle rise, NO walking."
    ),
    "product_unboxing": (
        "PRODUCT UNBOXING / DEMO: tripod or static phone so both hands can open boxes, hold product, "
        "and gesture — NOT walking selfie."
    ),
    "grwm_vanity": (
        "GRWM VANITY: phone propped on vanity, slow product application, static framing, both hands "
        "free for skincare/makeup."
    ),
    "coffee_shop_public": (
        "COFFEE SHOP / PUBLIC: walking selfie through public space with blurred patrons/background "
        "activity, low-angle S1 lift, one held drink/object max."
    ),
}


def _is_tiktok_url(url: str) -> bool:
    u = (url or "").lower()
    return "tiktok.com" in u or "vm.tiktok.com" in u


def _is_youtube_url(url: str) -> bool:
    from youtube_scraper import is_youtube_url

    return is_youtube_url(url)


def _format_prompt_rules(format_info: dict[str, Any] | None) -> str:
    if not isinstance(format_info, dict):
        return FORMAT_PROMPT_GUIDANCE["walking_selfie"]
    fmt_id = str(format_info.get("format_id") or "walking_selfie").strip()
    guidance = FORMAT_PROMPT_GUIDANCE.get(fmt_id) or str(format_info.get("camera_notes") or "")
    style_id = format_info.get("seedance_style_id") or FORMAT_TO_SEEDANCE_STYLE.get(fmt_id, "")
    mode = format_info.get("format_mode") or "walking"
    confidence = format_info.get("confidence")
    conf_note = f" (confidence {confidence:.0%})" if isinstance(confidence, (int, float)) else ""
    reasoning = str(format_info.get("reasoning") or "").strip()
    parts = [
        f"DETECTED FORMAT: {fmt_id}{conf_note}",
        guidance,
        f"Use seedance_style_id: {style_id}." if style_id else "",
        f"format_mode: {mode}.",
        f"Reason: {reasoning}" if reasoning else "",
    ]
    return "\n".join(p for p in parts if p).strip()


def _seedance_style_for_segment(format_info: dict[str, Any] | None, segment_index: int) -> str | None:
    if not isinstance(format_info, dict):
        return None
    fmt_id = str(format_info.get("format_id") or "").strip()
    if fmt_id == "podcast" and segment_index > 0:
        return "podcast_continuation"
    return str(format_info.get("seedance_style_id") or FORMAT_TO_SEEDANCE_STYLE.get(fmt_id) or "") or None


def _continuation_mode_for_format(format_info: dict[str, Any] | None, segment_index: int) -> str | None:
    style_id = _seedance_style_for_segment(format_info, segment_index)
    if not style_id:
        return None
    try:
        from seedance_styles import get_seedance_style

        style = get_seedance_style(style_id)
        if style:
            return str(style.get("continuation_mode") or "")
    except Exception:
        pass
    if style_id == "podcast_continuation":
        return "podcast_lean"
    if style_id == "tripod_seated":
        return "tripod_seated_full"
    return None


def probe_video_duration_s(video_bytes: bytes) -> float | None:
    """Return source video duration in seconds via ffprobe, or None if unavailable."""
    if not video_bytes or len(video_bytes) < 1024:
        return None
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
            tmp.write(video_bytes)
            tmp_path = tmp.name
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                tmp_path,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0 and result.stdout.strip():
            dur = float(result.stdout.strip())
            return dur if dur > 0 else None
    except Exception:
        return None
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return None


def clone_reel_duration_plan(source_duration_s: float | None) -> tuple[int, int]:
    """Map source reel length to (target_seconds, num_sections) for Seedance multi-clip."""
    if not source_duration_s or source_duration_s <= CLIP_DURATION_S:
        return CLIP_DURATION_S, 1
    from seedance_styles import seedance_sections_for_duration

    # Plan on whole seconds so ffprobe/container jitter (e.g. 30.04s for a 30s reel)
    # does not ceil to 31s and allocate an extra clip.
    plan_duration_s = max(CLIP_DURATION_S + 1, round(source_duration_s))
    num_sections = seedance_sections_for_duration(plan_duration_s, CLIP_DURATION_S)
    target_seconds = num_sections * CLIP_DURATION_S
    return target_seconds, num_sections


def _extract_transcript(deconstruction: str) -> str:
    if not deconstruction:
        return ""
    m = re.search(
        r"Full Script Transcription:\s*(.+?)(?=\n\s*Core UGC|\Z)",
        deconstruction,
        re.DOTALL | re.IGNORECASE,
    )
    return (m.group(1).strip() if m else deconstruction[:2000])[:2000]


def _resolve_video_from_url(url: str) -> tuple[bytes, str] | tuple[None, str]:
    """Return (bytes, mime) on success or (None, user-facing error)."""
    url = (url or "").strip()
    if not url.startswith("http"):
        return None, "Invalid URL — use https://…"

    if _is_tiktok_url(url):
        try:
            from tiktok_scraper import download_tiktok_video_bytes

            resolved = download_tiktok_video_bytes(url, max_bytes=MAX_VIDEO_BYTES)
            if resolved[0] is not None:
                return resolved
            err = resolved[1] or "Could not download TikTok video"
            if "cookies missing" in err.lower():
                err = (
                    f"{err} Set TIKTOK_COOKIES_FILE on the server, "
                    "or upload the video file."
                )
            elif "proxy" not in err.lower():
                err = f"{err} Ensure INSTAGRAM_PROXIES is set on Railway (same pool as Instagram reels)."
            return None, err
        except Exception as exc:
            return None, f"TikTok download failed: {exc}"

    if _is_youtube_url(url):
        try:
            from youtube_scraper import download_youtube_video_bytes

            resolved = download_youtube_video_bytes(url, max_bytes=MAX_VIDEO_BYTES)
            if resolved[0] is not None:
                return resolved
            err = resolved[1] or "Could not download YouTube video"
            return None, err
        except Exception as exc:
            return None, f"YouTube download failed: {exc}"

    if _is_instagram_page_url(url) or (
        "instagram.com" in url.lower()
        and "cdninstagram.com" not in url.lower()
        and "fbcdn.net" not in url.lower()
    ):
        try:
            from instagram_scraper import (
                build_ig_cookies,
                last_instagram_download_method,
                normalize_instagram_reel_url,
                resolve_instagram_reel_bytes,
            )

            canonical = normalize_instagram_reel_url(url)
            cookies = build_ig_cookies()
            resolved = resolve_instagram_reel_bytes(url)
            if resolved[0] is not None:
                method = last_instagram_download_method()
                if method:
                    logger.info(
                        "Instagram reel resolved for clone_reel method=%s url=%s",
                        method,
                        canonical[:80],
                    )
                return resolved

            err = resolved[1] or "Could not download Instagram reel"
            if not cookies.get("sessionid") and "INSTAGRAM_" not in err.upper():
                err = (
                    f"{err} Set INSTAGRAM_COOKIES or INSTAGRAM_SESSION_ID on the server, "
                    "or upload the video file."
                )
            return None, err
        except Exception as exc:
            return None, f"Instagram download failed: {exc}"

    direct = _download_video(url)
    if direct:
        return direct

    return (
        None,
        "Could not download video from URL. Use a direct .mp4 link or upload the file.",
    )


def _gemini_model_chain() -> list[str]:
    """Primary + optional fallbacks when Gemini returns 503 / high demand."""
    chain = [GEMINI_MODEL]
    raw = (os.environ.get("GEMINI_FALLBACK_MODELS") or "gemini-2.5-flash,gemini-2.0-flash").strip()
    for model in raw.split(","):
        m = model.strip()
        if m and m not in chain:
            chain.append(m)
    return chain


def _is_gemini_capacity_error(text: str) -> bool:
    """True when Gemini/Google returned a retryable capacity or availability error."""
    low = (text or "").lower()
    return any(
        token in low
        for token in (
            "503",
            "502 bad gateway",
            "504",
            "429",
            "rate limit",
            "ratelimit",
            "quota",
            "overloaded",
            "overload",
            "high demand",
            "resource exhausted",
            "resource_exhausted",
            "temporarily unavailable",
            "service unavailable",
            "unavailable",
            "deadline exceeded",
            "deadline_exceeded",
            "try again later",
            "gemini is temporarily overloaded",
        )
    )


def _user_friendly_gemini_error(exc: BaseException) -> str:
    msg = str(exc)
    low = msg.lower()
    if _is_gemini_capacity_error(msg):
        return (
            "Google Gemini is temporarily overloaded. Instagram download may have succeeded — "
            "wait a minute and retry, or upload the MP4 directly to skip the URL download step."
        )
    if "429" in msg or "rate limit" in low or "quota" in low:
        return "Google Gemini rate limit hit. Wait a few minutes and retry."
    return msg[:500]


def clone_reel_analyze_http_status(result: dict[str, Any]) -> int:
    """Map analyze_reel() payload to an HTTP status for /api/clone-reel/analyze."""
    if result.get("ok") or result.get("analysis"):
        return 200

    err = (result.get("error") or "").lower()
    if "not configured" in err:
        return 503
    if result.get("error") == "url or video file required":
        return 400
    if "instagram_cookies" in err or "require instagram_cookies" in err:
        return 422
    if any(
        x in err
        for x in (
            "could not resolve this instagram",
            "could not download instagram",
            "instagram download failed",
            "instagram video url resolved but download",
            "instagram reel download",
            "instagram requires login",
            "instagram blocked download",
            "rapidapi",
            "instagram120",
            "no residential proxy configured",
            "refresh instagram_cookies",
            "last attempts:",
            "yt-dlp",
        )
    ):
        return 422
    if any(
        x in err
        for x in (
            "could not download",
            "instagram",
            "tiktok",
            "youtube",
            "invalid url",
            "upload the",
            "timed out",
        )
    ):
        return 422
    if "exceeds" in err or "too small" in err:
        return 413
    if "deconstruction failed" in err or "seedance prompt generation failed" in err:
        if _is_gemini_capacity_error(result.get("error") or ""):
            return 503
        return 502
    return 422


def _is_transient_gemini_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "429",
            "502",
            "503",
            "504",
            "rate limit",
            "ratelimit",
            "quota",
            "overloaded",
            "overload",
            "timeout",
            "timed out",
            "deadline exceeded",
            "resource exhausted",
            "temporarily unavailable",
            "service unavailable",
            "internal error",
            "connection reset",
            "connection aborted",
            "server error",
            "try again",
        )
    )


def _gemini_video_text(
    video_bytes: bytes,
    mime: str,
    *,
    system: str,
    user_text: str,
    temperature: float = 0.45,
    json_mode: bool = False,
) -> str:
    from google import genai
    from google.genai import types

    if not gemini_available():
        raise RuntimeError("GEMINI_API_KEY not configured")

    client = genai.Client(api_key=_byok.get("GEMINI_API_KEY").strip())
    config_kwargs: dict[str, Any] = {"temperature": temperature}
    if json_mode:
        config_kwargs["response_mime_type"] = "application/json"

    combined = f"{system}\n\n---\n\n{user_text}"
    contents = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_bytes(data=video_bytes, mime_type=mime),
                types.Part.from_text(text=combined),
            ],
        )
    ]
    last_exc: Exception | None = None
    for model in _gemini_model_chain():
        for attempt in range(1, GEMINI_MAX_ATTEMPTS + 1):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                if model != GEMINI_MODEL:
                    logger.info("Gemini video call succeeded on fallback model=%s", model)
                return (response.text or "").strip()
            except Exception as exc:
                last_exc = exc
                if attempt >= GEMINI_MAX_ATTEMPTS or not _is_transient_gemini_error(exc):
                    logger.warning(
                        "Gemini video call failed model=%s after %s attempts: %s",
                        model,
                        attempt,
                        exc,
                    )
                    break
                delay = GEMINI_RETRY_BASE_S * (2 ** (attempt - 1))
                logger.warning(
                    "Gemini video call failed model=%s (attempt %s/%s): %s; retry in %.1fs",
                    model,
                    attempt,
                    GEMINI_MAX_ATTEMPTS,
                    exc,
                    delay,
                )
                time.sleep(delay)
    if last_exc:
        raise last_exc
    raise RuntimeError("Gemini video call failed")


def _gemini_text(
    *,
    system: str,
    user_text: str,
    temperature: float = 0.5,
) -> str:
    from google import genai
    from google.genai import types

    if not gemini_available():
        raise RuntimeError("GEMINI_API_KEY not configured")

    client = genai.Client(api_key=_byok.get("GEMINI_API_KEY").strip())
    combined = f"{system}\n\n---\n\n{user_text}"
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=combined,
        config=types.GenerateContentConfig(temperature=temperature),
    )
    return (response.text or "").strip()


def deconstruct_reel_video(video_bytes: bytes, mime: str = "video/mp4") -> str:
    """Step 1: Gemini multimodal deconstruction of uploaded reel."""
    if len(video_bytes) > MAX_VIDEO_BYTES:
        raise ValueError(f"Video exceeds {MAX_VIDEO_BYTES // (1024 * 1024)}MB limit")
    if len(video_bytes) < 1024:
        raise ValueError("Video file too small")

    user_prompt = (
        "Analyze the attached reel video. Complete Step 1 only — full deconstruction with "
        "all sections (transcription, UGC aesthetic, audio, subject). Do NOT write the Seedance "
        "prompt yet; that happens in a separate step."
    )
    return _gemini_video_text(
        video_bytes,
        mime,
        system=DECONSTRUCTOR_SYSTEM,
        user_text=user_prompt,
    )


def detect_ugc_format(
    video_bytes: bytes,
    mime: str,
    deconstruction: str,
) -> dict[str, Any]:
    """Classify the best Seedance recreation format by watching the source video."""
    if len(video_bytes) > MAX_VIDEO_BYTES:
        raise ValueError(f"Video exceeds {MAX_VIDEO_BYTES // (1024 * 1024)}MB limit")

    format_list = "\n".join(f"- {fid}: {FORMAT_PROMPT_GUIDANCE[fid][:120]}…" for fid in UGC_FORMAT_IDS)
    style_ids = ", ".join(sorted(set(FORMAT_TO_SEEDANCE_STYLE.values())))
    system = (
        "You are a UGC format classifier for Seedance 2.0 video recreation. "
        "Watch the attached video carefully and pick the single best format template. "
        "Return ONLY valid JSON."
    )
    user_text = f"""Watch the video and read the deconstruction below. Choose the BEST format for recreating
this reel with Seedance — match camera behavior, setting, and physical actions (not just topic).

ALLOWED format_id values (pick exactly one):
{format_list}

ALLOWED seedance_style_id values: {style_ids}

DECONSTRUCTION (context):
{deconstruction[:8000]}

Return JSON:
{{
  "format_id": "one of the allowed format_id values",
  "seedance_style_id": "matching style from allowed list",
  "format_mode": "walking or tripod",
  "confidence": 0.0 to 1.0,
  "reasoning": "1-2 sentences on why this format matches what you watched",
  "camera_notes": "specific camera/framing notes from the source video"
}}

Rules:
- walking_selfie: subject walks while filming handheld selfie.
- static_talking_head: seated/standing talk-to-camera, minimal movement, phone steady at face level.
- tripod_seated: eating, skincare, cooking, two-handed product use, or needs both hands free.
- car_interior: filmed inside a car.
- podcast: condenser mic visible, podcast/studio setup, interview energy.
- b2b_desk_demo: laptop/screen demo visible alongside face.
- mirror_selfie: mirror reflection visible with phone in frame.
- product_unboxing: unboxing or hands-heavy product demo.
- grwm_vanity: vanity/skincare/makeup application at mirror or desk.
- coffee_shop_public: walking through cafe/street/public space.
- format_mode must be "tripod" for tripod_seated, b2b_desk_demo, grwm_vanity, product_unboxing, podcast.
- Never default to walking_selfie if the source is clearly static, seated, or tripod-mounted."""

    raw = _gemini_video_text(
        video_bytes,
        mime,
        system=system,
        user_text=user_text,
        temperature=0.35,
        json_mode=True,
    )
    parsed: dict[str, Any] = {}
    try:
        parsed = json.loads(_strip_prompt_fences(raw))
    except json.JSONDecodeError:
        parsed = {}

    fmt_id = str(parsed.get("format_id") or "walking_selfie").strip()
    if fmt_id not in UGC_FORMAT_IDS:
        fmt_id = "walking_selfie"

    style_id = str(
        parsed.get("seedance_style_id") or FORMAT_TO_SEEDANCE_STYLE.get(fmt_id, "walking_selfie_default")
    ).strip()
    format_mode = str(parsed.get("format_mode") or ("tripod" if fmt_id in (
        "tripod_seated", "b2b_desk_demo", "grwm_vanity", "product_unboxing", "podcast"
    ) else "walking")).strip().lower()
    if format_mode not in ("walking", "tripod"):
        format_mode = "tripod" if fmt_id in (
            "tripod_seated", "b2b_desk_demo", "grwm_vanity", "product_unboxing", "podcast"
        ) else "walking"

    confidence = parsed.get("confidence")
    try:
        confidence = float(confidence) if confidence is not None else None
    except (TypeError, ValueError):
        confidence = None

    return {
        "format_id": fmt_id,
        "seedance_style_id": style_id,
        "format_mode": format_mode,
        "confidence": confidence,
        "reasoning": str(parsed.get("reasoning") or "")[:500],
        "camera_notes": str(parsed.get("camera_notes") or "")[:500],
    }


def run_viral_content_analyst(
    deconstruction: str,
    *,
    source_url: str = "",
    video_bytes: bytes | None = None,
    mime: str = "video/mp4",
) -> dict[str, Any]:
    """Step 2: Viral content analyst — always watches the video when bytes are available."""
    transcript = _extract_transcript(deconstruction)
    row: dict[str, Any] = {
        "platform": _detect_platform(source_url),
        "content_type": "reel",
        "source_url": source_url,
        "caption": deconstruction[:4000],
        "hook": (transcript.split("\n")[0] if transcript else "")[:200],
        "transcript": transcript,
        "topic": "clone_reel",
    }
    if video_bytes:
        return analyze_with_video_bytes(row, video_bytes, mime)
    from content_analyst import analyze_scraped_content

    return analyze_scraped_content(row, prefer_video=True)


def _strip_prompt_fences(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:\w+)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def generate_seedance_prompt(
    deconstruction: str,
    viral_analysis: dict[str, Any],
    *,
    format_info: dict[str, Any] | None = None,
) -> str:
    """Step 3: Synthesize Seedance prompt following new skill/SKILL.md template."""
    skill = _load_seedance_skill()
    skill_excerpt = skill[:120_000] if skill else ""

    viral_json = json.dumps(viral_analysis, ensure_ascii=False)[:8000]
    format_rules = _format_prompt_rules(format_info)
    system = (
        "You are a Seedance UGC prompt engineer. Follow the Seedance UGC skill exactly. "
        "Output ONE continuous block of prose — no markdown headers, no bullet lists inside "
        "the prompt. Include ALL mandatory audio realism and visual realism blocks verbatim. "
        "Never trim realism guardrails for length. No background music in the prompt."
    )
    user_text = f"""Using the deconstruction and viral analyst JSON below, write the final
Seedance 2.0 / Higgsfield UGC video prompt (Step 2 output only — the prompt itself, no analysis).

{format_rules}

DECONSTRUCTION:
{deconstruction[:12000]}

VIRAL CONTENT ANALYST (JSON):
{viral_json}

SEEDANCE SKILL (follow structure, mandatory verbatim blocks, 14-component order):
{skill_excerpt}

Rules:
- Match format EXACTLY to the DETECTED FORMAT block above — do NOT default to walking selfie if another format was detected.
- Use @image_1 reference hook when appropriate.
- Dialogue must sound conversational, not ad copy.
- Include voice direction opener, per-line delivery notes, voice direction closer.
- Include lighting block, realism guardrails (with no background music line), final spec line, 9:16 vertical.
- Output ONLY the prompt text, nothing else."""

    from seedance_prompt_builder import ensure_guardrails

    format_mode = (
        str(format_info.get("format_mode") or "walking").lower()
        if isinstance(format_info, dict)
        else "walking"
    )
    raw = _gemini_text(system=system, user_text=user_text, temperature=0.55)
    return ensure_guardrails(_strip_prompt_fences(raw), format_mode=format_mode)


def generate_seedance_sections(
    deconstruction: str,
    viral_analysis: dict[str, Any],
    *,
    num_sections: int,
    target_seconds: int,
    format_info: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Generate one Seedance motion_prompt per clip when source reel exceeds 15s."""
    from seedance_prompt_builder import finalize_section_prompt
    from seedance_styles import effective_seedance_style_id

    if isinstance(format_info, dict):
        eff_style = effective_seedance_style_id(
            format_info.get("seedance_style_id"),
            num_sections=num_sections,
            duration_s=target_seconds,
        )
        format_info = {
            **format_info,
            "seedance_style_id": eff_style,
        }

    format_rules = _format_prompt_rules(format_info)

    if num_sections <= 1:
        prompt = generate_seedance_prompt(deconstruction, viral_analysis, format_info=format_info)
        transcript = _extract_transcript(deconstruction)
        style_id = _seedance_style_for_segment(format_info, 0)
        cont_mode = _continuation_mode_for_format(format_info, 0)
        motion = finalize_section_prompt(
            prompt,
            segment_index=0,
            total_segments=1,
            total_seconds=target_seconds,
            seedance_style_id=style_id,
            continuation_mode=cont_mode,
        )
        return [
            {
                "order": 0,
                "label": "Segment 1",
                "script": transcript[:500],
                "image_prompt": "",
                "motion_prompt": motion,
                "duration_s": min(CLIP_DURATION_S, target_seconds),
                "segment_role": "establishing",
                "seedance_style_id": style_id,
            }
        ]

    skill = _load_seedance_skill()
    skill_excerpt = skill[:120_000] if skill else ""
    viral_json = json.dumps(viral_analysis, ensure_ascii=False)[:8000]
    sec_dur = max(3, target_seconds // num_sections)

    system = (
        "You are a Seedance UGC prompt engineer. Follow the Seedance UGC skill exactly. "
        "Return ONLY valid JSON — no markdown fences, no commentary."
    )
    user_text = f"""The source reel is ~{target_seconds}s and must be recreated as {num_sections} stitched
Seedance clips of ~{sec_dur}s each (max {CLIP_DURATION_S}s per clip).

{format_rules}

Write {num_sections} segment prompts that together cover the FULL transcript and story arc from the
reference reel — split dialogue naturally (~45-50 spoken words per 15s segment).

DECONSTRUCTION:
{deconstruction[:12000]}

VIRAL CONTENT ANALYST (JSON):
{viral_json}

SEEDANCE SKILL (mandatory verbatim realism blocks in every segment motion_prompt):
{skill_excerpt}

Return JSON:
{{
  "sections": [
    {{
      "label": "Hook|Body|CTA short label",
      "script": "spoken dialogue for this segment only",
      "motion_prompt": "ONE continuous prose Seedance prompt for THIS segment only"
    }}
  ]
}}

Rules for motion_prompt per segment (SKILL v3):
- Match the DETECTED FORMAT above — do NOT force walking selfie if format is tripod/car/podcast/desk.
- Open ONCE per segment with: UGC creator, iPhone handheld, real person on iPhone.
- Walking format: S1 low-angle phone lift + arm visibility; one held object max; Rule 62 max 2 hand actions per beat.
- Tripod format: tabletop tripod, NOT handheld, grip-visibility (Rule 64), seated ambient sound 3.
- Podcast S2+: lean continuation — no setting/wardrobe/mic redescription.
- Segments 2+: body/dialogue only — system adds @video_1 continuation; embed S1 continuity fields with ACTUAL S1 values.
- Rule 63 single-take lockout; four ambient sounds; no music in prompt.
- Exactly {num_sections} sections in the array."""

    raw = _gemini_text(system=system, user_text=user_text, temperature=0.5)
    parsed: dict[str, Any] = {}
    try:
        parsed = json.loads(_strip_prompt_fences(raw))
    except json.JSONDecodeError:
        prompt = generate_seedance_prompt(deconstruction, viral_analysis, format_info=format_info)
        sections_out: list[dict[str, Any]] = []
        for i in range(num_sections):
            s1_sec = sections_out[0] if i > 0 and sections_out else None
            style_id = _seedance_style_for_segment(format_info, i)
            cont_mode = _continuation_mode_for_format(format_info, i)
            sections_out.append(
                {
                    "order": i,
                    "label": f"Segment {i + 1}",
                    "script": "",
                    "image_prompt": "",
                    "motion_prompt": finalize_section_prompt(
                        prompt,
                        segment_index=i,
                        total_segments=num_sections,
                        total_seconds=target_seconds,
                        s1_section=s1_sec,
                        seedance_style_id=style_id,
                        continuation_mode=cont_mode,
                    ),
                    "duration_s": sec_dur,
                    "segment_role": "establishing" if i == 0 else "continuation",
                    "seedance_style_id": style_id,
                }
            )
        return sections_out

    raw_sections = parsed.get("sections") if isinstance(parsed, dict) else None
    if not isinstance(raw_sections, list) or not raw_sections:
        prompt = generate_seedance_prompt(deconstruction, viral_analysis, format_info=format_info)
        raw_sections = [{"label": "Segment 1", "script": "", "motion_prompt": prompt}]

    out: list[dict[str, Any]] = []
    for i, item in enumerate(raw_sections[:num_sections]):
        if not isinstance(item, dict):
            continue
        motion = _strip_prompt_fences(str(item.get("motion_prompt") or ""))
        if not motion:
            continue
        s1_sec = out[0] if i > 0 and out else None
        style_id = _seedance_style_for_segment(format_info, i)
        cont_mode = _continuation_mode_for_format(format_info, i)
        motion = finalize_section_prompt(
            motion,
            segment_index=i,
            total_segments=num_sections,
            total_seconds=target_seconds,
            s1_section=s1_sec,
            seedance_style_id=style_id,
            continuation_mode=cont_mode,
        )
        out.append(
            {
                "order": i,
                "label": str(item.get("label") or f"Segment {i + 1}")[:64],
                "script": str(item.get("script") or "")[:2000],
                "image_prompt": "",
                "motion_prompt": motion,
                "duration_s": sec_dur,
                "segment_role": "establishing" if i == 0 else "continuation",
                "seedance_style_id": style_id,
            }
        )

    while len(out) < num_sections:
        idx = len(out)
        fallback = out[-1]["motion_prompt"] if out else generate_seedance_prompt(
            deconstruction, viral_analysis, format_info=format_info
        )
        s1_sec = out[0] if out else None
        style_id = _seedance_style_for_segment(format_info, idx)
        cont_mode = _continuation_mode_for_format(format_info, idx)
        out.append(
            {
                "order": idx,
                "label": f"Segment {idx + 1}",
                "script": "",
                "image_prompt": "",
                "motion_prompt": finalize_section_prompt(
                    fallback,
                    segment_index=idx,
                    total_segments=num_sections,
                    total_seconds=target_seconds,
                    s1_section=s1_sec,
                    seedance_style_id=style_id,
                    continuation_mode=cont_mode,
                ),
                "duration_s": sec_dur,
                "segment_role": "continuation",
                "seedance_style_id": style_id,
            }
        )

    return out[:num_sections]


def clone_reel_hook_label(
    analysis: str = "",
    viral_analysis: dict[str, Any] | None = None,
) -> str:
    """Short title/hook for Studio cards — never the full deconstruction."""
    if isinstance(viral_analysis, dict):
        ht = viral_analysis.get("hook_type")
        if isinstance(ht, str) and ht.strip():
            return ht.strip()[:120]
    for line in (analysis or "").splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:120]
    return "Cloned reel"


def clone_reel_studio_prefill(
    *,
    seedance_prompt: str,
    analysis: str = "",
    viral_analysis: dict[str, Any] | None = None,
    sections: list[dict[str, Any]] | None = None,
    target_seconds: int = CLIP_DURATION_S,
    num_sections: int = 1,
    source_duration_s: float | None = None,
) -> dict[str, Any]:
    """Map clone-reel API output to UGC Studio draft fields.

    ``motion_prompt`` is the Seedance generation prompt (segment 1 or sole clip).
    ``concept`` is a short label only — must not be the multimodal deconstruction text.
    """
    hook = clone_reel_hook_label(analysis, viral_analysis)
    prompt = (seedance_prompt or "").strip()
    if not prompt and sections:
        prompt = str(sections[0].get("motion_prompt") or "").strip()
    return {
        "title": "Cloned reel — UGC",
        "hook": hook,
        "angle": "clone",
        "concept": hook,
        "motion_prompt": prompt,
        "target_seconds": target_seconds,
        "num_sections": num_sections,
        "source_duration_s": source_duration_s,
        "sections": sections or [],
    }


def clone_reel_templatize_prompt(
    *,
    name: str = "",
    analysis: str = "",
    seedance_prompt: str = "",
    sections: list[dict[str, Any]] | None = None,
    ugc_format: dict[str, Any] | None = None,
    viral_analysis: dict[str, Any] | None = None,
    source_url: str = "",
) -> str:
    """Build LLM context to draft a reusable Seedance UGC format from clone-reel output."""
    parts: list[str] = [
        "Create a reusable Seedance UGC motion format from this cloned reel analysis.",
        "Generalize capture style, camera physics, and canonical blocks — do not copy verbatim dialogue.",
        "Use [PLACEHOLDER] tokens in canonical_block for per-video variables (wardrobe, setting, script, etc.).",
    ]
    if name.strip():
        parts.append(f"Suggested format name: {name.strip()}")
    if source_url.strip():
        parts.append(f"Source reel URL: {source_url.strip()}")
    if ugc_format:
        parts.append(
            "Detected UGC format classification:\n"
            + json.dumps(ugc_format, indent=2)[:4000]
        )
    if viral_analysis and not viral_analysis.get("error"):
        va = {k: v for k, v in viral_analysis.items() if k not in ("error", "analysis_errors")}
        if va:
            parts.append("Viral content analyst:\n" + json.dumps(va, indent=2)[:3000])
    if analysis.strip():
        parts.append("UGC deconstruction:\n" + analysis.strip()[:12000])
    prompt = (seedance_prompt or "").strip()
    if not prompt and sections:
        prompt = str(sections[0].get("motion_prompt") or "").strip()
    if prompt:
        parts.append(
            "Reference Seedance generation prompt (extract structure, not literal script):\n"
            + prompt[:14000]
        )
    if sections and len(sections) > 1:
        labels = [
            f"  S{s.get('order', i + 1)}: {(s.get('label') or '')[:80]}"
            for i, s in enumerate(sections[:8])
        ]
        parts.append("Multi-clip structure:\n" + "\n".join(labels))
    return "\n\n".join(parts)


def analyze_reel(
    *,
    video_bytes: bytes | None = None,
    mime: str = "video/mp4",
    source_url: str = "",
) -> dict[str, Any]:
    """Full pipeline: deconstruct → content analyst → Seedance prompt."""
    if not gemini_available():
        return {
            "ok": False,
            "error": "GEMINI_API_KEY not configured",
            "gemini_configured": False,
            "gemini_model": GEMINI_MODEL,
        }

    instagram_download_method: str | None = None
    if not video_bytes and source_url:
        resolved = _resolve_video_from_url(source_url)
        if resolved[0] is None:
            return {
                "ok": False,
                "error": resolved[1],
                "gemini_configured": True,
                "gemini_model": GEMINI_MODEL,
                "source_url": source_url,
            }
        video_bytes, mime = resolved
        if _detect_platform(source_url) == "instagram":
            try:
                from instagram_scraper import last_instagram_download_method

                instagram_download_method = last_instagram_download_method() or None
            except Exception:
                pass

    if not video_bytes:
        return {
            "ok": False,
            "error": "video file or url required",
            "gemini_configured": True,
            "gemini_model": GEMINI_MODEL,
        }

    try:
        deconstruction = deconstruct_reel_video(video_bytes, mime)
    except Exception as exc:
        return {
            "ok": False,
            "error": f"Deconstruction failed: {_user_friendly_gemini_error(exc)}",
            "gemini_configured": True,
            "gemini_model": GEMINI_MODEL,
            "instagram_download_method": instagram_download_method,
        }

    ugc_format: dict[str, Any] = {}
    try:
        ugc_format = detect_ugc_format(video_bytes, mime, deconstruction)
    except Exception as exc:
        ugc_format = {
            "format_id": "walking_selfie",
            "seedance_style_id": "walking_selfie_default",
            "format_mode": "walking",
            "error": str(exc),
        }

    viral_analysis: dict[str, Any] = {}
    try:
        viral_analysis = run_viral_content_analyst(
            deconstruction,
            source_url=source_url,
            video_bytes=video_bytes,
            mime=mime,
        )
    except Exception as exc:
        viral_analysis = {"error": str(exc), "analysis_errors": [str(exc)]}

    source_duration_s = probe_video_duration_s(video_bytes)
    target_seconds, num_sections = clone_reel_duration_plan(source_duration_s)

    try:
        sections = generate_seedance_sections(
            deconstruction,
            viral_analysis,
            num_sections=num_sections,
            target_seconds=target_seconds,
            format_info=ugc_format,
        )
    except Exception as exc:
        return {
            "ok": False,
            "error": f"Seedance prompt generation failed: {_user_friendly_gemini_error(exc)}",
            "analysis": deconstruction,
            "viral_analysis": viral_analysis,
            "ugc_format": ugc_format,
            "gemini_configured": True,
            "gemini_model": GEMINI_MODEL,
            "source_url": source_url or None,
            "platform": _detect_platform(source_url),
            "source_duration_s": source_duration_s,
            "target_seconds": target_seconds,
            "num_sections": num_sections,
        }

    seedance_prompt = str(sections[0].get("motion_prompt") or "").strip() if sections else ""
    studio_prefill = clone_reel_studio_prefill(
        seedance_prompt=seedance_prompt,
        analysis=deconstruction,
        viral_analysis=viral_analysis,
        sections=sections,
        target_seconds=target_seconds,
        num_sections=num_sections,
        source_duration_s=source_duration_s,
    )

    return {
        "ok": True,
        "analysis": deconstruction,
        "viral_analysis": viral_analysis,
        "ugc_format": ugc_format,
        "seedance_prompt": seedance_prompt,
        "sections": sections,
        "target_seconds": target_seconds,
        "num_sections": num_sections,
        "source_duration_s": source_duration_s,
        "studio_prefill": studio_prefill,
        "gemini_configured": True,
        "gemini_model": GEMINI_MODEL,
        "video_analyzed": True,
        "source_url": source_url or None,
        "platform": _detect_platform(source_url),
        "instagram_download_method": instagram_download_method,
    }
