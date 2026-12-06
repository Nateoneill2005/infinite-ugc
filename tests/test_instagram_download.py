"""Tests for Instagram URL normalization and cookie parsing."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from instagram_scraper import (  # noqa: E402
    _attempts_show_proxy_billing_failure,
    _format_ig_download_failure,
    _ig_proxy_list_normalized,
    _is_proxy_provider_billing_error,
    _normalize_proxy_url,
    _parse_cookie_env,
    _parse_ig_proxy_list,
    _parse_netscape_cookie_lines,
    _shortcode_from_url,
    _ytdlp_download_with_proxy_rotation,
    build_ig_cookies,
    ig_proxy_dict,
    ig_proxy_url,
    is_instagram_page_url,
    normalize_instagram_reel_url,
)


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.instagram.com/reels/DYnWsi1iDwM/", "DYnWsi1iDwM"),
        ("https://www.instagram.com/reel/DYnWsi1iDwM/", "DYnWsi1iDwM"),
        ("https://instagram.com/p/ABC123_xyz/", "ABC123_xyz"),
        ("https://www.instagram.com/tv/ZZ99/", "ZZ99"),
    ],
)
def test_shortcode_from_url(url: str, expected: str) -> None:
    assert _shortcode_from_url(url) == expected


def test_normalize_reels_plural_to_reel() -> None:
    url = "https://www.instagram.com/reels/DYnWsi1iDwM/"
    assert normalize_instagram_reel_url(url) == "https://www.instagram.com/reel/DYnWsi1iDwM/"


def test_is_instagram_page_url() -> None:
    assert is_instagram_page_url("https://www.instagram.com/reels/ABC/")
    assert not is_instagram_page_url("https://cdninstagram.com/v.mp4")


def test_parse_cookie_json() -> None:
    raw = '[{"name":"sessionid","value":"sess123"},{"name":"csrftoken","value":"csrf"}]'
    cookies = _parse_cookie_env(raw)
    assert cookies["sessionid"] == "sess123"
    assert cookies["csrftoken"] == "csrf"


def test_parse_cookie_header_string() -> None:
    raw = "sessionid=abc123; csrftoken=xyz; ds_user_id=99"
    cookies = _parse_cookie_env(raw)
    assert cookies["sessionid"] == "abc123"
    assert cookies["ds_user_id"] == "99"


def test_parse_bare_sessionid() -> None:
    raw = "a" * 32
    cookies = _parse_cookie_env(raw)
    assert cookies["sessionid"] == raw


def test_parse_netscape_lines() -> None:
    text = (
        "# Netscape HTTP Cookie File\n"
        ".instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tnetscape_sess\n"
    )
    cookies = _parse_netscape_cookie_lines(text)
    assert cookies["sessionid"] == "netscape_sess"


def test_build_ig_cookies_from_env_aliases(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_COOKIES", raising=False)
    monkeypatch.delenv("INSTAGRAM_COOKIES_FILE", raising=False)
    monkeypatch.setenv("INSTAGRAM_SESSION_ID", "from_alias")
    monkeypatch.setenv("INSTAGRAM_CSRF_TOKEN", "csrf_alias")
    cookies = build_ig_cookies()
    assert cookies["sessionid"] == "from_alias"
    assert cookies["csrftoken"] == "csrf_alias"


def test_normalize_proxy_four_part() -> None:
    url = _normalize_proxy_url("gate.example.com:8080:user:secret")
    assert url == "http://user:secret@gate.example.com:8080"


def test_ig_proxy_prefers_instagram_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSTAGRAM_PROXY", "gate.example.com:8080:iguser:igpass")
    monkeypatch.delenv("SCRAPER_HTTP_PROXY", raising=False)
    monkeypatch.delenv("META_AD_LIBRARY_PROXY", raising=False)
    assert "iguser" in ig_proxy_url()
    proxies = ig_proxy_dict()
    assert proxies is not None
    assert proxies["http"] == proxies["https"]


def test_ig_proxy_falls_back_to_meta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_PROXY", raising=False)
    monkeypatch.delenv("INSTAGRAM_PROXIES", raising=False)
    monkeypatch.delenv("SCRAPER_HTTP_PROXY", raising=False)
    monkeypatch.delenv("META_AD_LIBRARY_PROXIES", raising=False)
    monkeypatch.setenv("META_AD_LIBRARY_PROXY", "http://meta:pass@proxy.test:3128")
    assert ig_proxy_url() == "http://meta:pass@proxy.test:3128"


def test_ig_proxy_pool_from_pipe_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_PROXY", raising=False)
    monkeypatch.delenv("META_AD_LIBRARY_PROXY", raising=False)
    monkeypatch.delenv("META_AD_LIBRARY_PROXIES", raising=False)
    monkeypatch.delenv("SCRAPER_HTTP_PROXY", raising=False)
    monkeypatch.setenv(
        "INSTAGRAM_PROXIES",
        "gate.example.com:8080:user1:pass|gate.example.com:8080:user2:pass",
    )
    assert len(_parse_ig_proxy_list()) == 2
    normalized = _ig_proxy_list_normalized()
    assert len(normalized) == 2
    assert "user1" in normalized[0]
    assert "user2" in normalized[1]


def test_ig_proxy_round_robin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_PROXY", raising=False)
    monkeypatch.delenv("META_AD_LIBRARY_PROXY", raising=False)
    monkeypatch.delenv("META_AD_LIBRARY_PROXIES", raising=False)
    monkeypatch.delenv("SCRAPER_HTTP_PROXY", raising=False)
    monkeypatch.setenv(
        "INSTAGRAM_PROXIES",
        "gate.example.com:8080:aa:1|gate.example.com:8080:bb:2",
    )
    first = ig_proxy_url()
    second = ig_proxy_url()
    third = ig_proxy_url()
    assert first != second
    assert third == first


def test_build_ig_cookies_from_json_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_COOKIES", raising=False)
    monkeypatch.delenv("INSTAGRAM_SESSION_ID", raising=False)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        f.write('[{"name":"sessionid","value":"json_sess"},{"name":"csrftoken","value":"csrf1"}]')
        path = f.name
    try:
        monkeypatch.setenv("INSTAGRAM_COOKIES_FILE", path)
        cookies = build_ig_cookies()
        assert cookies["sessionid"] == "json_sess"
        assert cookies["csrftoken"] == "csrf1"
    finally:
        Path(path).unlink(missing_ok=True)


def test_build_ig_cookies_from_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INSTAGRAM_COOKIES", raising=False)
    monkeypatch.delenv("INSTAGRAM_SESSION_ID", raising=False)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(".instagram.com\tTRUE\t/\tTRUE\t0\tsessionid\tfile_sess\n")
        path = f.name
    try:
        monkeypatch.setenv("INSTAGRAM_COOKIES_FILE", path)
        cookies = build_ig_cookies()
        assert cookies["sessionid"] == "file_sess"
    finally:
        Path(path).unlink(missing_ok=True)


def test_format_ig_download_failure_mentions_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("META_AD_LIBRARY_PROXY", raising=False)
    monkeypatch.delenv("META_AD_LIBRARY_PROXIES", raising=False)
    monkeypatch.delenv("SCRAPER_HTTP_PROXY", raising=False)
    monkeypatch.setenv(
        "INSTAGRAM_PROXIES",
        "gate.example.com:8080:aa:1|gate.example.com:8080:bb:2",
    )
    msg = _format_ig_download_failure(
        shortcode="ABC123",
        has_cookies=True,
        attempts=["yt-dlp+cookies: proxy 1/2: login required"],
    )
    assert "2 configured proxies" in msg
    assert "Last attempts:" in msg
    assert "ABC123" in msg


def test_is_proxy_provider_billing_error() -> None:
    err = (
        "ERROR: Unable to connect to proxy', OSError('Tunnel connection failed: "
        "402 Payment Required'))"
    )
    assert _is_proxy_provider_billing_error(err)
    assert not _is_proxy_provider_billing_error("login required")


def test_attempts_show_proxy_billing_failure() -> None:
    attempts = ["yt-dlp+cookies: proxy 1/5: proxy subscription expired (402 Payment Required)"]
    assert _attempts_show_proxy_billing_failure(attempts)


def test_format_ig_download_failure_proxy_402_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("META_AD_LIBRARY_PROXY", raising=False)
    monkeypatch.delenv("META_AD_LIBRARY_PROXIES", raising=False)
    monkeypatch.delenv("SCRAPER_HTTP_PROXY", raising=False)
    monkeypatch.setenv(
        "INSTAGRAM_PROXIES",
        "gate.example.com:8080:aa:1|gate.example.com:8080:bb:2",
    )
    msg = _format_ig_download_failure(
        shortcode="DZBpLYFukib",
        has_cookies=True,
        attempts=[
            "yt-dlp+cookies: proxy 1/2: proxy subscription expired (402 Payment Required)",
            "yt-dlp+cookies: skipped 1 more proxies (same provider billing error)",
        ],
    )
    assert "402 Payment Required" in msg
    assert "subscription expired" in msg.lower()
    assert "NodeMaven" in msg
    assert "did not retry all 2 proxies" in msg


def test_ytdlp_skips_proxies_after_402(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("META_AD_LIBRARY_PROXY", raising=False)
    monkeypatch.delenv("META_AD_LIBRARY_PROXIES", raising=False)
    monkeypatch.delenv("SCRAPER_HTTP_PROXY", raising=False)
    monkeypatch.setenv(
        "INSTAGRAM_PROXIES",
        "gate.example.com:8080:a:1|gate.example.com:8080:b:2|gate.example.com:8080:c:3",
    )
    attempts: list[str] = []
    billing_err = (
        "ERROR: Tunnel connection failed: 402 Payment Required"
    )

    with patch(
        "instagram_scraper._ytdlp_download_to_bytes",
        side_effect=[(None, billing_err), (b"video", "video/mp4")],
    ) as mock_dl:
        result = _ytdlp_download_with_proxy_rotation(
            "https://www.instagram.com/reel/ABC/",
            max_bytes=1024,
            label="yt-dlp+cookies",
            attempts=attempts,
            proxy_order=["http://a:1@gate:8080", "http://b:2@gate:8080", "http://c:3@gate:8080"],
        )

    assert result is None
    assert mock_dl.call_count == 1
    assert any("skipped 2 more proxies" in a for a in attempts)
