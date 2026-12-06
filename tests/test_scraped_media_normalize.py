"""Tests for scraped content media URL hoisting (video-aware analysis)."""

import server


def test_hoist_video_url_from_nested_raw():
    item = {
        "source_url": "https://www.instagram.com/reel/ABC123/",
        "caption": "Times Square billboard",
        "raw": {"video_url": "https://cdninstagram.com/video.mp4"},
    }
    video_url, media_url = server._hoist_media_urls_from_raw(item)
    assert video_url == "https://cdninstagram.com/video.mp4"
    assert media_url == "https://cdninstagram.com/video.mp4"


def test_normalize_scraped_payload_includes_raw_video():
    item = {
        "platform": "instagram",
        "source_url": "https://www.instagram.com/reel/XYZ/",
        "caption": "test",
        "raw": {"video_url": "https://cdninstagram.com/v2.mp4"},
    }
    row = server._normalize_scraped_payload(item)
    assert row["video_url"] == "https://cdninstagram.com/v2.mp4"
    assert row["media_url"] == "https://cdninstagram.com/v2.mp4"
