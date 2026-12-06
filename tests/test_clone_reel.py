"""Unit tests for Clone Reel → UGC Studio prefill mapping."""
from __future__ import annotations

import os
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from clone_reel import (
    _detect_platform,
    _format_prompt_rules,
    _is_tiktok_url,
    clone_reel_analyze_http_status,
    clone_reel_duration_plan,
    clone_reel_hook_label,
    clone_reel_studio_prefill,
    clone_reel_templatize_prompt,
    run_viral_content_analyst,
)  # noqa: E402
from youtube_scraper import is_youtube_url, normalize_youtube_url  # noqa: E402


def test_clone_reel_http_status_gemini_overloaded_maps_to_503():
    assert (
        clone_reel_analyze_http_status(
            {
                "ok": False,
                "error": (
                    "Deconstruction failed: The model is overloaded. Please try again later."
                ),
            }
        )
        == 503
    )


def test_clone_reel_http_status_friendly_overload_maps_to_503():
    assert (
        clone_reel_analyze_http_status(
            {
                "ok": False,
                "error": (
                    "Deconstruction failed: Google Gemini is temporarily overloaded. "
                    "wait a minute and retry."
                ),
            }
        )
        == 503
    )


def test_clone_reel_http_status_non_capacity_deconstruction_stays_502():
    assert (
        clone_reel_analyze_http_status(
            {
                "ok": False,
                "error": "Deconstruction failed: Invalid response from model",
            }
        )
        == 502
    )


def test_clone_reel_http_status_partial_analysis_is_200():
    assert (
        clone_reel_analyze_http_status(
            {
                "ok": False,
                "analysis": "Full Script Transcription:\nHi",
                "error": "Seedance prompt generation failed: timeout",
            }
        )
        == 200
    )


def test_clone_reel_http_status_instagram_download_is_422():
    assert (
        clone_reel_analyze_http_status(
            {
                "ok": False,
                "error": "Could not download Instagram reel (instagram120 rate limit)",
            }
        )
        == 422
    )


def test_clone_reel_hook_from_viral_analysis():
    assert clone_reel_hook_label(
        analysis="Full Script Transcription:\nHello world",
        viral_analysis={"hook_type": "curiosity gap"},
    ) == "curiosity gap"


def test_clone_reel_studio_prefill_uses_prompt_not_analysis():
    analysis = (
        "Full Script Transcription:\n"
        "Hey guys check this out (pause).\n"
        "Core UGC Aesthetic Analysis:\n"
        "Implied Device & Capture: iPhone 15 Pro."
    )
    seedance = (
        "Walking selfie UGC. @image_1 holds the product. "
        "Audio realism: room tone, no background music."
    )
    prefill = clone_reel_studio_prefill(
        seedance_prompt=seedance,
        analysis=analysis,
        viral_analysis={"hook_type": "testimonial"},
    )
    assert prefill["motion_prompt"] == seedance
    assert prefill["concept"] == "testimonial"
    assert prefill["concept"] != analysis
    assert "Full Script Transcription" not in prefill["motion_prompt"]
    assert "Full Script Transcription" not in prefill["concept"]


def test_clone_reel_studio_prefill_requires_motion_prompt_field():
    prefill = clone_reel_studio_prefill(seedance_prompt="  prompt text  ")
    assert prefill["motion_prompt"] == "prompt text"


def test_clone_reel_duration_plan_single_clip():
    assert clone_reel_duration_plan(None) == (15, 1)
    assert clone_reel_duration_plan(12.0) == (15, 1)
    assert clone_reel_duration_plan(15.0) == (15, 1)


def test_clone_reel_duration_plan_multi_clip():
    assert clone_reel_duration_plan(16.0) == (30, 2)
    assert clone_reel_duration_plan(30.0) == (30, 2)
    assert clone_reel_duration_plan(45.0) == (45, 3)
    assert clone_reel_duration_plan(50.0) == (60, 4)


def test_clone_reel_duration_plan_ffprobe_jitter_at_30s():
    """30s reels often probe as ~30.04s; must stay 2 clips, not ceil to 31 → 3."""
    assert clone_reel_duration_plan(30.04) == (30, 2)
    assert clone_reel_duration_plan(31.0) == (45, 3)


def test_clone_reel_studio_prefill_includes_sections():
    sections = [
        {
            "order": 0,
            "label": "Hook",
            "script": "Hey",
            "motion_prompt": "prompt one",
            "duration_s": 15,
            "segment_role": "establishing",
        },
        {
            "order": 1,
            "label": "CTA",
            "script": "Buy now",
            "motion_prompt": "prompt two",
            "duration_s": 15,
            "segment_role": "continuation",
        },
    ]
    prefill = clone_reel_studio_prefill(
        seedance_prompt="prompt one",
        sections=sections,
        target_seconds=30,
        num_sections=2,
        source_duration_s=28.5,
    )
    assert prefill["num_sections"] == 2
    assert prefill["target_seconds"] == 30
    assert len(prefill["sections"]) == 2
    assert prefill["motion_prompt"] == "prompt one"


@pytest.mark.parametrize(
    "analysis,expected_substr",
    [
        ("", "Cloned reel"),
        ("Line one\nLine two", "Line one"),
    ],
)
def test_clone_reel_hook_label_fallbacks(analysis, expected_substr):
    label = clone_reel_hook_label(analysis=analysis)
    assert expected_substr in label


def test_detect_platform_youtube():
    assert _detect_platform("https://www.youtube.com/shorts/abc123") == "youtube"
    assert _detect_platform("https://youtu.be/abc123") == "youtube"


def test_tiktok_url_detection():
    assert _is_tiktok_url("https://www.tiktok.com/@user/video/123")
    assert _is_tiktok_url("https://vm.tiktok.com/ZZZ/")
    assert not _is_tiktok_url("https://instagram.com/reel/x")


def test_youtube_url_helpers():
    assert is_youtube_url("https://www.youtube.com/shorts/abc")
    assert is_youtube_url("https://youtu.be/abc123")
    assert normalize_youtube_url("https://youtu.be/abc123") == "https://www.youtube.com/watch?v=abc123"


def test_clone_reel_templatize_prompt_includes_context():
    text = clone_reel_templatize_prompt(
        name="Coffee walk format",
        analysis="UGC deconstruction text",
        seedance_prompt="Vertical 9:16 walking selfie…",
        ugc_format={"format_id": "walking_selfie", "seedance_style_id": "walking_selfie_default"},
        source_url="https://instagram.com/reel/abc",
    )
    assert "Coffee walk format" in text
    assert "UGC deconstruction text" in text
    assert "walking_selfie" in text
    assert "instagram.com/reel/abc" in text
    assert "Vertical 9:16" in text


def test_format_prompt_rules_includes_detected_format():
    rules = _format_prompt_rules(
        {
            "format_id": "podcast",
            "seedance_style_id": "podcast_s1",
            "format_mode": "tripod",
            "confidence": 0.92,
            "reasoning": "Condenser mic visible beside subject.",
        }
    )
    assert "podcast" in rules.lower()
    assert "podcast_s1" in rules
    assert "92%" in rules


@patch("clone_reel.analyze_with_video_bytes")
def test_viral_analyst_watches_video_when_bytes_provided(mock_analyze):
    mock_analyze.return_value = {"hook_type": "story", "watched_video": True}
    out = run_viral_content_analyst(
        "Full Script Transcription:\nHello",
        source_url="https://tiktok.com/@x/video/1",
        video_bytes=b"\x00" * 2048,
        mime="video/mp4",
    )
    assert out["watched_video"] is True
    mock_analyze.assert_called_once()
    call_args = mock_analyze.call_args
    assert call_args[0][1] == b"\x00" * 2048
    assert call_args[0][0]["platform"] == "tiktok"
