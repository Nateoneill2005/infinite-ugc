"""Tests for RapidAPI instagram120 client and clone-reel download fallback."""
from __future__ import annotations

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from instagram120_client import (  # noqa: E402
    download_reel_bytes_via_instagram120,
    instagram120_available,
    resolve_instagram120_media,
)
from instagram_scraper import (  # noqa: E402
    last_instagram_download_method,
    resolve_instagram_reel_bytes,
)


LINKS_RESPONSE = {
    "status": "success",
    "downloads": [
        {
            "type": "video",
            "url": "https://scontent.cdninstagram.com/v/test_reel.mp4",
        }
    ],
    "caption": "Test reel caption",
    "username": "creator_handle",
}

LINKS_RESPONSE_LIST = [
    {
        "urls": [
            {
                "url": "https://scontent.cdninstagram.com/v/test_reel_list.mp4",
                "name": "MP4",
                "extension": "mp4",
            }
        ],
        "meta": {"title": "List shape caption"},
    }
]

MP4_BYTES = b"\x00" * 4096


@pytest.fixture(autouse=True)
def _clear_download_method():
    import instagram_scraper as ig_mod

    ig_mod._last_ig_download_method = ""
    yield
    ig_mod._last_ig_download_method = ""


@patch.dict(
    os.environ,
    {"RAPIDAPI_KEY": "test-key", "INSTAGRAM120_ENABLED": "true"},
    clear=False,
)
@patch("instagram120_client.requests.post")
def test_resolve_instagram120_media_links_success(mock_post):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = LINKS_RESPONSE
    mock_post.return_value = mock_resp

    video_url, meta, err = resolve_instagram120_media(
        "https://www.instagram.com/reel/ABC123xyz/"
    )
    assert err == ""
    assert video_url and "test_reel.mp4" in video_url
    assert meta.get("caption") == "Test reel caption"
    assert meta.get("author") == "creator_handle"
    mock_post.assert_called_once()
    assert mock_post.call_args.kwargs["json"] == {
        "url": "https://www.instagram.com/reel/ABC123xyz/"
    }


@patch.dict(
    os.environ,
    {"RAPIDAPI_KEY": "test-key", "INSTAGRAM120_ENABLED": "true"},
    clear=False,
)
@patch("instagram120_client.requests.post")
def test_resolve_instagram120_media_links_list_shape(mock_post):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = LINKS_RESPONSE_LIST
    mock_post.return_value = mock_resp

    video_url, meta, err = resolve_instagram120_media(
        "https://www.instagram.com/reel/DZBpLYFukib/"
    )
    assert err == ""
    assert video_url and "test_reel_list.mp4" in video_url
    assert meta.get("caption") == "List shape caption"


@patch.dict(
    os.environ,
    {"RAPIDAPI_KEY": "test-key", "INSTAGRAM120_ENABLED": "true"},
    clear=False,
)
@patch("instagram120_client.requests.get")
@patch("instagram120_client.requests.post")
def test_download_reel_bytes_via_instagram120(mock_post, mock_get):
    mock_post_resp = MagicMock()
    mock_post_resp.status_code = 200
    mock_post_resp.json.return_value = LINKS_RESPONSE
    mock_post.return_value = mock_post_resp

    mock_get_resp = MagicMock()
    mock_get_resp.status_code = 200
    mock_get_resp.headers = {"Content-Type": "video/mp4"}
    mock_get_resp.iter_content = lambda chunk_size: [MP4_BYTES]
    mock_get.return_value = mock_get_resp

    data, mime = download_reel_bytes_via_instagram120(
        "https://www.instagram.com/reel/ABC123xyz/"
    )
    assert data == MP4_BYTES
    assert mime == "video/mp4"


@patch.dict(os.environ, {}, clear=True)
def test_instagram120_unavailable_without_key():
    for key in ("RAPIDAPI_KEY", "INSTAGRAM120_RAPIDAPI_KEY"):
        os.environ.pop(key, None)
    assert not instagram120_available()
    data, mime = download_reel_bytes_via_instagram120(
        "https://www.instagram.com/reel/ABC123xyz/"
    )
    assert data is None
    assert "not configured" in (mime or "").lower()


@patch.dict(
    os.environ,
    {"RAPIDAPI_KEY": "test-key", "INSTAGRAM120_ENABLED": "true"},
    clear=False,
)
@patch("instagram120_client.instagram120_available", return_value=True)
@patch("instagram120_client.download_reel_bytes_via_instagram120")
def test_resolve_instagram_reel_primary_success(mock_ig120, _mock_avail):
    mock_ig120.return_value = (MP4_BYTES, "video/mp4")
    data, mime = resolve_instagram_reel_bytes(
        "https://www.instagram.com/reel/ABC123xyz/"
    )
    assert data == MP4_BYTES
    assert mime == "video/mp4"
    assert last_instagram_download_method() == "instagram120"
    mock_ig120.assert_called_once()


@patch.dict(
    os.environ,
    {
        "RAPIDAPI_KEY": "test-key",
        "INSTAGRAM120_ENABLED": "true",
        "INSTAGRAM_YTDLP_FALLBACK": "true",
    },
    clear=False,
)
@patch("instagram_scraper._ytdlp_download_with_proxy_rotation")
@patch("instagram_scraper.build_ig_cookies")
@patch("instagram120_client.instagram120_available", return_value=True)
@patch("instagram120_client.download_reel_bytes_via_instagram120")
def test_resolve_instagram_reel_falls_back_to_cookies(
    mock_ig120,
    _mock_avail,
    mock_cookies,
    mock_ytdlp,
):
    mock_ig120.return_value = (None, "instagram120 rate limit (429)")
    mock_cookies.return_value = {"sessionid": "sess_test"}
    mock_ytdlp.return_value = (MP4_BYTES, "video/mp4")

    with patch("instagram_scraper.get_reel_video_url", return_value=None):
        data, mime = resolve_instagram_reel_bytes(
            "https://www.instagram.com/reel/ABC123xyz/"
        )

    assert data == MP4_BYTES
    assert mime == "video/mp4"
    assert last_instagram_download_method() == "yt-dlp+cookies"
    mock_ig120.assert_called_once()
    assert mock_ytdlp.called


@patch.dict(
    os.environ,
    {"RAPIDAPI_KEY": "test-key", "INSTAGRAM120_ENABLED": "true"},
    clear=False,
)
@patch("instagram_scraper._ytdlp_download_with_proxy_rotation")
@patch("instagram120_client.instagram120_available", return_value=True)
@patch("instagram120_client.download_reel_bytes_via_instagram120")
def test_resolve_instagram_reel_rapidapi_failure_no_ytdlp(
    mock_ig120,
    _mock_avail,
    mock_ytdlp,
):
    mock_ig120.return_value = (None, "instagram120 rate limit (429)")

    data, err = resolve_instagram_reel_bytes(
        "https://www.instagram.com/reel/ABC123xyz/"
    )

    assert data is None
    assert err
    assert "rapidapi" in err.lower() or "instagram120" in err.lower()
    assert "proxy" not in err.lower() or "instagram120" in err.lower()
    assert last_instagram_download_method() == ""
    mock_ig120.assert_called_once()
    mock_ytdlp.assert_not_called()


@patch.dict(os.environ, {}, clear=True)
@patch("instagram_apify_scraper.instagram_apify_available", return_value=False)
@patch("instagram_scraper._ytdlp_download_with_proxy_rotation", return_value=None)
@patch("instagram_scraper.build_ig_cookies", return_value={})
@patch("instagram120_client.instagram120_available", return_value=False)
def test_resolve_instagram_reel_both_fail_clear_error(
    _mock_ig120_avail,
    _mock_cookies,
    _mock_ytdlp,
    _mock_apify_avail,
):
    data, err = resolve_instagram_reel_bytes(
        "https://www.instagram.com/reel/DOESNOTEXIST/"
    )
    assert data is None
    assert err
    assert "instagram" in err.lower() or "download" in err.lower()
    assert last_instagram_download_method() == ""
