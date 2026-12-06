"""Tests for Meta Ad Library media URL extraction and preview helpers."""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meta_ad_library_scraper import (  # noqa: E402
    apply_meta_media_urls,
    enrich_meta_ads_items,
    extract_media_from_snapshot_html,
    get_meta_ad_media_urls,
    meta_item_has_visual,
)
from meta_media import (  # noqa: E402
    _is_allowed_media_url,
    competitor_media_api_path,
    prepare_meta_preview_url,
)


SAMPLE_SNAPSHOT_HTML = """
<script>{"video_preview_image_url":"https://scontent.xx.fbcdn.net/v/preview.jpg",
"original_image_url":"https://scontent.xx.fbcdn.net/v/original.jpg",
"video_hd_url":"https://video.xx.fbcdn.net/vid.mp4"}</script>
"""


def test_extract_media_from_snapshot_html():
    media = extract_media_from_snapshot_html(SAMPLE_SNAPSHOT_HTML)
    assert media["thumbnail_url"] and "fbcdn.net" in media["thumbnail_url"]
    assert media["video_url"] and media["video_url"].endswith(".mp4")
    assert media["media_url"]


def test_get_meta_ad_media_urls_uses_raw_without_fetch():
    raw = {
        "ad_archive_id": "123",
        "thumbnail_url": "https://scontent.xx.fbcdn.net/thumb.jpg",
        "media_url": "https://scontent.xx.fbcdn.net/thumb.jpg",
    }
    urls = get_meta_ad_media_urls(None, raw, fetch_snapshot=False)
    assert urls["thumbnail_url"] == raw["thumbnail_url"]
    assert urls["media_url"] == raw["media_url"]


def test_apply_meta_media_urls_updates_item():
    item = {"content_type": "ad", "raw": {"ad_archive_id": "99"}}
    apply_meta_media_urls(
        item,
        {
            "thumbnail_url": "https://scontent.xx.fbcdn.net/a.jpg",
            "media_url": "https://scontent.xx.fbcdn.net/a.jpg",
            "video_url": None,
        },
    )
    assert item["thumbnail_url"]
    assert item["content_type"] == "image_ad"
    assert meta_item_has_visual(item)


def test_enrich_meta_ads_items_fetches_snapshot(monkeypatch):
    item = {
        "content_type": "image_ad",
        "source_url": "https://www.facebook.com/ads/library/?id=555",
        "raw": {"ad_archive_id": "555", "ad_snapshot_url": "https://www.facebook.com/ads/library/?id=555"},
    }
    monkeypatch.setattr(
        "meta_ad_library_scraper.get_meta_ad_media_urls",
        lambda *a, **k: {
            "thumbnail_url": "https://scontent.xx.fbcdn.net/enriched.jpg",
            "media_url": "https://scontent.xx.fbcdn.net/enriched.jpg",
            "video_url": None,
        },
    )
    out = enrich_meta_ads_items([item], max_snapshot_fetches=1)
    assert out[0]["thumbnail_url"]
    assert meta_item_has_visual(out[0])


def test_meta_media_allowed_hosts():
    assert _is_allowed_media_url("https://scontent.xx.fbcdn.net/v/x.jpg")
    assert not _is_allowed_media_url("https://evil.example/x.jpg")


def test_competitor_media_api_path():
    path = competitor_media_api_path("12345", "https://scontent.xx.fbcdn.net/x.jpg")
    assert path.startswith("/api/competitor-ads/media/12345")
    assert "url=" in path


def test_prepare_meta_preview_path(monkeypatch, tmp_path):
    monkeypatch.setattr("meta_media.META_MEDIA_CACHE_DIR", tmp_path)
    monkeypatch.setattr(
        "meta_media.cache_remote_media",
        lambda url, ad_id, **kw: None,
    )
    path = prepare_meta_preview_url(
        "abc",
        thumbnail_url="https://scontent.xx.fbcdn.net/x.jpg",
        cache=False,
    )
    assert path and path.startswith("/api/competitor-ads/media/abc?url=")
