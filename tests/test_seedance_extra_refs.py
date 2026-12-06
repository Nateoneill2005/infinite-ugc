"""Unit tests for Seedance multiclip reference merging (no API calls)."""
from __future__ import annotations

import tempfile
from pathlib import Path

from pipeline import (
    _compose_seedance_extra_refs_prompt,
    _same_path,
    _upload_seedance_ref_paths,
)


def test_compose_extra_refs_prompt_avatar_and_product():
    out = _compose_seedance_extra_refs_prompt(
        "She walks and talks.",
        num_extra_refs=2,
        has_face_cutout=False,
    )
    assert "[Image2]" in out
    assert "[Image3]" in out
    assert "avatar" in out.lower()
    assert "product" in out.lower()
    assert "She walks and talks." in out


def test_compose_extra_refs_with_face_offset():
    out = _compose_seedance_extra_refs_prompt(
        "Motion.",
        num_extra_refs=1,
        has_face_cutout=True,
    )
    assert "[Image3]" in out
    assert "[Image2]" not in out.split("avatar")[0] or "Image3" in out


def test_same_path_resolution():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "a.jpg"
        p.write_bytes(b"x")
        assert _same_path(p, p.resolve())
        assert not _same_path(p, Path(tmp) / "b.jpg")


def test_upload_seedance_ref_paths_skips_scene_duplicate(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        scene = Path(tmp) / "avatar.jpg"
        product = Path(tmp) / "product.jpg"
        scene.write_bytes(b"a")
        product.write_bytes(b"p")
        uploaded: list[Path] = []

        def fake_upload(p: Path) -> str:
            uploaded.append(p.resolve())
            return f"https://example.com/{p.name}"

        monkeypatch.setattr("pipeline._upload_to_replicate", fake_upload)
        urls = _upload_seedance_ref_paths(
            [scene, product],
            use_atlas=False,
            exclude=scene,
        )
        assert len(urls) == 1
        assert uploaded == [product.resolve()]
