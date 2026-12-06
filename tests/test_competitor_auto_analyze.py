"""Unit tests for competitor ad auto-analyze helpers."""
from __future__ import annotations

import os
import sys

import pytest

# Repo root on path for `import server`
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402


@pytest.mark.parametrize(
    "value,default,expected",
    [
        (None, True, True),
        (None, False, False),
        (True, False, True),
        (False, True, False),
        ("false", True, False),
        ("0", True, False),
        ("yes", False, True),
    ],
)
def test_parse_auto_analyze_flag(value, default, expected):
    assert server._parse_auto_analyze_flag(value, default=default) is expected


def test_competitor_analyze_body_from_scrape():
    body = server._competitor_analyze_body_from_scrape(
        {
            "page_name": "Acme",
            "hook": "Stop scrolling",
            "text": "Full ad copy",
            "ad_snapshot_url": "https://example.com/ad",
            "media_url": "https://cdn.example.com/v.mp4",
            "media_type": "video",
            "raw": {"ad_archive_id": "123"},
        },
        client_id=7,
    )
    assert body["competitor_name"] == "Acme"
    assert body["hook_text"] == "Stop scrolling"
    assert body["client_id"] == 7
    assert body["media_type"] == "video"
    assert body["raw"]["ad_archive_id"] == "123"


def test_auto_analyze_cap_zero_means_all(monkeypatch):
    monkeypatch.setattr(server, "SCRAPER_AUTO_ANALYZE_MAX", 0)
    assert server._auto_analyze_cap(12) == 12


def test_auto_analyze_cap_respects_max(monkeypatch):
    monkeypatch.setattr(server, "SCRAPER_AUTO_ANALYZE_MAX", 3)
    assert server._auto_analyze_cap(10) == 3


def test_competitor_scrape_apply_auto_analyze_skips_when_disabled():
    entries = [{"competitor_ad_id": 1, "competitor_name": "X"}]
    assert server._competitor_scrape_apply_auto_analyze(entries, auto_analyze=False, scrape_limit=8) == {}


def test_auto_analyze_competitor_entries_no_llm(monkeypatch):
    monkeypatch.setattr(server, "_auto_analyze_cap", lambda n, **kw: n)

    def _no_llm():
        return False

    monkeypatch.setattr("script_generator.llm_available", _no_llm)
    analyzed, failed, errors, results = server._auto_analyze_competitor_entries(
        [{"competitor_ad_id": 1, "competitor_name": "Brand"}],
    )
    assert analyzed == 0
    assert failed == 1
    assert errors
    assert results[0]["status"] == "skipped"
