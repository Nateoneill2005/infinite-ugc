"""Tests for video editor render helpers."""
from __future__ import annotations

import pytest

from video_editor_render import (
    _escape_drawtext,
    _segment_duration,
    _src_trim,
    editor_media_dir,
)


def test_escape_drawtext():
    assert _escape_drawtext("100% off") == "100\\% off"
    assert "\\" in _escape_drawtext("a\\b")


def test_segment_duration():
    assert _segment_duration({"start_s": 0, "end_s": 5}) == 5.0
    assert _segment_duration({"start_s": 2, "end_s": 2}) == 0.25


def test_src_trim_defaults():
    src_in, dur = _src_trim({"start_s": 0, "end_s": 4})
    assert src_in == 0.0
    assert dur == 4.0


def test_src_trim_effects():
    src_in, dur = _src_trim({
        "start_s": 0,
        "end_s": 6,
        "effects": {"src_in_s": 1.5},
    })
    assert src_in == 1.5
    assert dur == 6.0


def test_editor_media_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("video_editor_render.EDITOR_MEDIA", tmp_path / "editor")
    d = editor_media_dir(42)
    assert d.is_dir()
    assert d.name == "42"
