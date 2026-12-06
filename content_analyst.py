"""Viral content analyst — Gemini video + text fallback for scraped reels."""
from __future__ import annotations

import keys as _byok

import json
import os
import re
from typing import Any

import requests

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except Exception:
    pass

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash").strip()
MAX_VIDEO_BYTES = int(os.environ.get("GEMINI_MAX_VIDEO_BYTES", str(24 * 1024 * 1024)))


def gemini_available() -> bool:
    return bool(_byok.get("GEMINI_API_KEY"))


def _strip_json_fences(text: str) -> str:
    content = (text or "").strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
    return content.strip()


def build_analysis_prompt(row: dict[str, Any], *, watched_video: bool) -> str:
    watched = (
        "You watched the actual reel video. Base visual/audio pacing, on-screen text, "
        "and delivery on what you saw — not only the caption."
        if watched_video
        else "Video was unavailable; infer from caption and metadata only."
    )
    return f"""Analyze this viral organic social post for Infinite UGC (infiniteugc.io).
{watched}

Platform: {row.get('platform') or 'instagram'}
Author: @{row.get('author_username') or 'unknown'}
Views: {row.get('views') or 0}
Engagement rate: {row.get('engagement_rate') or 'n/a'}
Content type: {row.get('content_type') or 'reel'}
Topic: {row.get('topic') or ''}
Source: {row.get('source_url') or ''}

Caption:
{(row.get('caption') or '')[:2000]}

Hook:
{row.get('hook') or ''}

Transcript:
{(row.get('transcript') or '')[:1500]}

Return JSON only with these keys:
- "hook_type": curiosity|pain|social_proof|urgency|story|contrarian|other
- "opening_hook_3s": what happens in the first 3 seconds (visual + audio) — empty if no video
- "on_screen_text": on-screen captions, stickers, or text overlays you saw — empty if none/no video
- "spoken_script": word-for-word dialogue/voiceover from the video — empty if silent or no video
- "structure_breakdown": array of 3-5 beats in the video (visual pacing, not caption paragraphs)
- "why_it_works": 2-3 sentences on virality mechanics from what you watched/heard, not caption alone
- "emotional_triggers": array of emotions
- "audience": who this resonates with
- "adaptation_angles": 3 ways to adapt for a DTC brand UGC ad
- "suggested_hooks": 3 opening hooks inspired by this post's actual opening
- "retention_tactics": what keeps viewers watching (cuts, reveals, pacing)
- "visual_notes": camera, setting, product shots, editing — empty string if no video
- "analyst_model": short string identifying the model used
"""


def _download_video(url: str, session: requests.Session | None = None) -> tuple[bytes, str] | None:
    referer = "https://www.instagram.com/"
    if "tiktok.com" in url or "tiktokcdn" in url:
        referer = "https://www.tiktok.com/"
    elif "facebook.com" in url or "fbcdn.net" in url:
        referer = "https://www.facebook.com/ads/library/"
    headers = {
        "User-Agent": os.environ.get(
            "INSTAGRAM_USER_AGENT",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        ),
        "Referer": referer,
    }
    try:
        if session:
            resp = session.get(url, headers=headers, timeout=60, stream=True)
        else:
            resp = requests.get(url, headers=headers, timeout=60, stream=True)
        if resp.status_code != 200:
            return None
        chunks: list[bytes] = []
        size = 0
        for chunk in resp.iter_content(chunk_size=65536):
            if not chunk:
                continue
            size += len(chunk)
            if size > MAX_VIDEO_BYTES:
                return None
            chunks.append(chunk)
        data = b"".join(chunks)
        if len(data) < 1024:
            return None
        ctype = (resp.headers.get("Content-Type") or "video/mp4").split(";")[0].strip()
        if not ctype.startswith("video/"):
            ctype = "video/mp4"
        return data, ctype
    except Exception:
        return None


def _instagram_source_url(row: dict[str, Any]) -> str | None:
    source = (row.get("source_url") or "").strip()
    platform = (row.get("platform") or "").lower()
    if source and ("instagram.com" in source or platform == "instagram"):
        return source
    return None


def _resolve_video_url(row: dict[str, Any]) -> str | None:
    for key in ("video_url", "media_url"):
        url = row.get(key)
        if isinstance(url, str) and url.startswith("http"):
            return url
    raw = row.get("raw") if isinstance(row.get("raw"), dict) else {}
    for key in ("video_url", "media_url"):
        url = raw.get(key) if isinstance(raw, dict) else None
        if isinstance(url, str) and url.startswith("http"):
            return url
    source = (row.get("source_url") or "").strip()
    platform = (row.get("platform") or "").lower()
    if source and ("facebook.com" in source or platform == "meta"):
        try:
            from meta_ad_library_scraper import get_meta_ad_video_url
            return get_meta_ad_video_url(source, raw if isinstance(raw, dict) else None)
        except Exception:
            return None
    if source and "instagram.com" in source:
        try:
            from instagram_scraper import get_reel_video_url
            return get_reel_video_url(source)
        except Exception:
            return None
    if source and ("tiktok.com" in source or platform == "tiktok"):
        try:
            from tiktok_scraper import get_tiktok_video_url
            return get_tiktok_video_url(source)
        except Exception:
            return None
    return None


def _analyze_with_gemini_video(row: dict[str, Any], video_bytes: bytes, mime: str) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=_byok.get("GEMINI_API_KEY"))
    prompt = build_analysis_prompt(row, watched_video=True)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[
            types.Content(
                role="user",
                parts=[
                    types.Part.from_bytes(data=video_bytes, mime_type=mime),
                    types.Part.from_text(text=prompt),
                ],
            )
        ],
        config=types.GenerateContentConfig(
            temperature=0.4,
            response_mime_type="application/json",
        ),
    )
    text = _strip_json_fences(response.text or "")
    data = json.loads(text)
    if isinstance(data, dict):
        data["analyst_model"] = GEMINI_MODEL
        data["video_analyzed"] = True
        data["watched_video"] = True
        data["analysis_source"] = "video"
    return data


def _analyze_with_gemini_text(row: dict[str, Any]) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=_byok.get("GEMINI_API_KEY"))
    prompt = build_analysis_prompt(row, watched_video=False)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.5,
            response_mime_type="application/json",
        ),
    )
    text = _strip_json_fences(response.text or "")
    data = json.loads(text)
    if isinstance(data, dict):
        data["analyst_model"] = GEMINI_MODEL
        data["video_analyzed"] = False
        data["watched_video"] = False
        data["analysis_source"] = "caption_only"
    return data


def _analyze_with_llm_text(row: dict[str, Any]) -> dict[str, Any]:
    from script_generator import _llm

    prompt = build_analysis_prompt(row, watched_video=False)
    result = _llm(prompt, system="Expert viral content analyst. JSON only, no markdown.")
    data = json.loads(_strip_json_fences(result))
    if isinstance(data, dict):
        data.setdefault("analyst_model", "anthropic_or_openai")
        data["video_analyzed"] = False
        data["watched_video"] = False
        data["analysis_source"] = "caption_only"
    return data


def _apply_spoken_script_to_row(row: dict[str, Any], analysis: dict[str, Any]) -> None:
    """Promote video-derived dialogue into transcript when the DB field is empty."""
    if not isinstance(analysis, dict):
        return
    spoken = (analysis.get("spoken_script") or "").strip()
    if spoken and not (row.get("transcript") or "").strip():
        analysis["transcript"] = spoken


def analyze_with_video_bytes(
    row: dict[str, Any],
    video_bytes: bytes,
    mime: str = "video/mp4",
) -> dict[str, Any]:
    """Run viral analyst on video bytes already in memory (Clone Reel, cached uploads)."""
    errors: list[str] = []
    if not gemini_available():
        raise RuntimeError("GEMINI_API_KEY not configured")
    if len(video_bytes) > MAX_VIDEO_BYTES:
        raise ValueError(f"Video exceeds {MAX_VIDEO_BYTES // (1024 * 1024)}MB limit")
    if len(video_bytes) < 1024:
        raise ValueError("Video file too small")

    try:
        out = _analyze_with_gemini_video(row, video_bytes, mime)
        if isinstance(out, dict):
            _apply_spoken_script_to_row(row, out)
        return out
    except Exception as exc:
        errors.append(f"gemini_video:{exc}")

    try:
        out = _analyze_with_gemini_text(row)
        out["analysis_errors"] = errors
        out.setdefault("analysis_source", "caption_only_fallback")
        out["watched_video"] = False
        return out
    except Exception as exc:
        return {
            "error": "Analysis failed",
            "analysis_errors": errors + [str(exc)],
            "video_analyzed": False,
            "watched_video": False,
            "analysis_source": "caption_only_fallback",
        }


def analyze_scraped_content(row: dict[str, Any], *, prefer_video: bool = True) -> dict[str, Any]:
    """Run analyst on a scraped_content row. Prefers Gemini + video when possible."""
    errors: list[str] = []

    if prefer_video and gemini_available():
        downloaded: tuple[bytes, str] | None = None
        video_url = _resolve_video_url(row)
        if video_url:
            session = None
            if "instagram.com" in video_url or "cdninstagram" in video_url:
                try:
                    from instagram_scraper import build_ig_cookies, build_session
                    cookies = build_ig_cookies()
                    if cookies:
                        session = build_session(cookies)
                except Exception:
                    session = None
            elif "facebook.com" in video_url or "fbcdn.net" in video_url:
                try:
                    from meta_ad_library_scraper import _build_session
                    session = _build_session()
                except Exception:
                    session = None
            elif "tiktok.com" in video_url or "tiktokcdn" in video_url:
                try:
                    from tiktok_sounds import _session as _tiktok_session
                    session = _tiktok_session()
                except Exception:
                    session = None
            downloaded = _download_video(video_url, session=session)
            if not downloaded:
                errors.append("video_download_failed")
        else:
            errors.append("no_video_url")

        ig_source = _instagram_source_url(row)
        if not downloaded and ig_source:
            try:
                from instagram_scraper import resolve_instagram_reel_bytes

                ig_bytes, ig_mime = resolve_instagram_reel_bytes(ig_source)
                if ig_bytes is not None:
                    downloaded = (ig_bytes, ig_mime)
                else:
                    errors.append(f"instagram_ytdlp:{ig_mime}")
            except Exception as e:
                errors.append(f"instagram_ytdlp:{e}")

        if not downloaded:
            tt_source = (row.get("source_url") or "").strip()
            tt_platform = (row.get("platform") or "").lower()
            if tt_source and ("tiktok.com" in tt_source or tt_platform == "tiktok"):
                try:
                    from tiktok_scraper import download_tiktok_video_bytes

                    tt_bytes, tt_mime = download_tiktok_video_bytes(tt_source)
                    if tt_bytes is not None:
                        downloaded = (tt_bytes, tt_mime)
                    else:
                        errors.append(f"tiktok_ytdlp:{tt_mime}")
                except Exception as e:
                    errors.append(f"tiktok_ytdlp:{e}")

        if downloaded:
            video_bytes, mime = downloaded
            try:
                out = _analyze_with_gemini_video(row, video_bytes, mime)
                if isinstance(out, dict):
                    _apply_spoken_script_to_row(row, out)
                return out
            except Exception as e:
                errors.append(f"gemini_video:{e}")

        try:
            out = _analyze_with_gemini_text(row)
            out["analysis_errors"] = errors
            out.setdefault("analysis_source", "caption_only")
            return out
        except Exception as e:
            errors.append(f"gemini_text:{e}")

    if gemini_available():
        try:
            out = _analyze_with_gemini_text(row)
            out["analysis_errors"] = errors
            out.setdefault("analysis_source", "caption_only")
            return out
        except Exception as e:
            errors.append(f"gemini_text:{e}")

    try:
        out = _analyze_with_llm_text(row)
        out["analysis_errors"] = errors
        return out
    except Exception as e:
        return {
            "error": "Analysis failed",
            "analysis_errors": errors + [str(e)],
            "video_analyzed": False,
            "watched_video": False,
            "analysis_source": "caption_only",
        }
