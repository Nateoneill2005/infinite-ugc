"""Regression tests for Seedance provider fallback eligibility and Atlas single-ref."""
from __future__ import annotations

from pipeline import (
    _seedance_auto_face_url,
    _seedance_failure_is_fallback_eligible,
)


def test_atlas_400_client_error_is_fallback_eligible():
    err = (
        "400 Client Error: Bad Request for url: "
        "https://api.atlascloud.ai/api/v1/model/generateVideo"
    )
    assert _seedance_failure_is_fallback_eligible(err) is True


def test_atlas_cloud_http_error_is_fallback_eligible():
    err = 'Atlas Cloud HTTP 400 for bytedance/seedance-2.0-fast/reference-to-video: {"error":"bad"}'
    assert _seedance_failure_is_fallback_eligible(err) is True


def test_non_provider_error_not_fallback_eligible():
    assert _seedance_failure_is_fallback_eligible("file not found: /tmp/x.png") is False


def test_auto_face_cutout_respects_disabled_flag(monkeypatch, tmp_path):
    img = tmp_path / "scene.png"
    img.write_bytes(b"x")
    called: list = []

    def fake_cutout(path):
        called.append(path)
        out = tmp_path / "face.png"
        out.write_bytes(b"f")
        return out

    monkeypatch.setattr("face_cutout.extract_face_cutout", fake_cutout)
    assert _seedance_auto_face_url(img, auto_face_cutout=False) is None
    assert called == []
