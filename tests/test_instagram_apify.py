"""Tests for optional Apify Instagram reel fallback."""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from instagram_apify_scraper import (  # noqa: E402
    _default_actor_input,
    _video_url_from_row,
    instagram_apify_available,
)


def test_video_url_from_row_common_keys() -> None:
    assert _video_url_from_row({"videoUrl": "https://cdn.example/v.mp4"}) == (
        "https://cdn.example/v.mp4"
    )
    assert _video_url_from_row({"video_url": "https://cdn.example/a.mp4"}) == (
        "https://cdn.example/a.mp4"
    )
    assert _video_url_from_row(
        {"video_versions": [{"url": "https://cdn.example/b.mp4"}]}
    ) == "https://cdn.example/b.mp4"


def test_video_url_from_row_missing() -> None:
    assert _video_url_from_row({"caption": "hi"}) is None


def test_instagram_apify_available_requires_flag_and_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INSTAGRAM_DOWNLOAD_VIA_APIFY", "true")
    monkeypatch.setenv("APIFY_TOKEN", "tok")
    import instagram_apify_scraper as mod

    mod.INSTAGRAM_DOWNLOAD_VIA_APIFY = True
    mod.APIFY_TOKEN = "tok"
    assert instagram_apify_available() is True

    mod.INSTAGRAM_DOWNLOAD_VIA_APIFY = False
    assert instagram_apify_available() is False


def test_default_actor_input_direct_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_APIFY_INPUT_JSON", raising=False)
    monkeypatch.setenv("INSTAGRAM_APIFY_ACTOR", "apify/instagram-api-scraper")
    import instagram_apify_scraper as mod

    mod.INSTAGRAM_APIFY_ACTOR = "apify/instagram-api-scraper"
    inp = _default_actor_input("https://www.instagram.com/reel/ABC123/")
    assert inp["directUrls"] == ["https://www.instagram.com/reel/ABC123/"]
    assert inp["resultsLimit"] == 1
