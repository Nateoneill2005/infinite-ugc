"""Unit tests for Operator slideshow generation."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import auth
import database as db
import slideshow_generator
from slideshow_generator import (
    _concept_wants_casual_scenes,
    _slideshow_scene_diversity_block,
    apply_text_overlay,
    normalize_platform,
    plan_slides,
    validate_slide_plan,
)

db.init_db = lambda: None


def _valid_plan(count: int = 3) -> dict:
    slides = []
    for i in range(count):
        slides.append({
            "image_prompt": f"UGC photo scene {i + 1}, natural light, no text.",
            "on_image_text": f"HEADLINE {i + 1}",
            "caption": f"Slide {i + 1} note",
        })
    return {"slides": slides}


def test_validate_slide_plan_accepts_object_and_array():
    obj = validate_slide_plan(_valid_plan(2))
    assert len(obj) == 2
    assert obj[0]["on_image_text"] == "HEADLINE 1"

    arr = validate_slide_plan(_valid_plan(1)["slides"])
    assert len(arr) == 1


def test_validate_slide_plan_rejects_missing_keys():
    with pytest.raises(ValueError, match="missing keys"):
        validate_slide_plan({"slides": [{"image_prompt": "x"}]})


def test_validate_slide_plan_rejects_empty_on_image_text():
    bad = _valid_plan(1)
    bad["slides"][0]["on_image_text"] = "  "
    with pytest.raises(ValueError, match="on_image_text"):
        validate_slide_plan(bad)


def test_normalize_platform_aliases():
    assert normalize_platform("instagram") == "ig_carousel"
    assert normalize_platform("tiktok_slideshow") == "tiktok"
    assert normalize_platform("unknown") == "ig_carousel"


def test_casual_photo_dump_scene_guidance():
    assert _concept_wants_casual_scenes("casual monthly photo dump")
    block = _slideshow_scene_diversity_block("casual monthly photo dump")
    assert "NO office" in block or "NO office desks" in block
    assert not _concept_wants_casual_scenes("B2B SaaS dashboard demo for CFOs")


def test_plan_slides_parses_llm_json(monkeypatch):
    payload = _valid_plan(5)

    def fake_llm(*_a, **_k):
        return json.dumps(payload)

    monkeypatch.setattr("script_generator._llm", fake_llm)
    slides = plan_slides("Coaqua hydration tips", slide_count=5, platform="tiktok")
    assert len(slides) == 5
    assert all(s["image_prompt"] for s in slides)


def test_apply_text_overlay_writes_file(tmp_path):
    from PIL import Image

    src = tmp_path / "base.png"
    Image.new("RGB", (400, 500), color=(40, 40, 40)).save(src)
    out = apply_text_overlay(src, "Swipe for more", width=400, height=500)
    assert out.exists()
    with Image.open(out) as im:
        assert im.size == (400, 500)


def test_create_slideshow_operator_smoke(tmp_path, monkeypatch):
    import server

    auth.set_current_user(99003)
    plan = _valid_plan(2)

    monkeypatch.setattr(slideshow_generator, "plan_slides", lambda *a, **k: plan["slides"])
    monkeypatch.setattr(slideshow_generator, "_require_image_provider_for_slideshow", lambda: None)

    anchor = tmp_path / "anchor.png"
    anchor.write_bytes(b"fake")

    def fake_anchor(style_ref, *, concept, tmp_dir, preset):
        return style_ref if style_ref and Path(style_ref).exists() else anchor

    monkeypatch.setattr(slideshow_generator, "_ensure_slideshow_style_anchor", fake_anchor)

    def fake_generate(prompt, out_path, *, preset, reference_image=None):
        from PIL import Image

        out_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (108, 135), color=(100, 100, 100)).save(out_path)
        return out_path

    monkeypatch.setattr(slideshow_generator, "_generate_slide_image", fake_generate)

    def fake_save(source_path, prompt, overlay_text, **kwargs):
        target = kwargs["upload_dir"] / "library" / "test_slide.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        from PIL import Image

        Image.new("RGB", (108, 135), color=(100, 100, 100)).save(target)
        apply_text_overlay(target, overlay_text, width=108, height=135)
        return 90001

    monkeypatch.setattr(slideshow_generator, "_save_slide_image", fake_save)
    monkeypatch.setattr(db, "create_sequence", lambda *a, **k: 42)
    monkeypatch.setattr(db, "update_sequence_beats", lambda *a, **k: None)
    monkeypatch.setattr(db, "log_cost", lambda *a, **k: None)

    result = server._operator_action_create_slideshow({
        "concept": "5 reasons to try sparkling coconut water",
        "slide_count": 2,
        "platform": "ig_carousel",
    })
    assert result["sequence_id"] == 42
    assert result["generated"] == 2
    assert "/api/sequences/42/export" in result["export_path"]
    assert "gpt-image-2-edit" in result["model"]
    assert "poyo" in result["model"]
    assert "create_slideshow" not in result["message"].lower() or "Slideshow" in result["message"]


def test_resolve_slideshow_reference_face_media(tmp_path, monkeypatch):
    import server

    face_file = tmp_path / "face.png"
    face_file.write_bytes(b"fake")
    payload = {
        "face_reference_media": {
            "url": "/api/avatars/img/test_face.png",
            "server_path": str(face_file),
        },
    }
    resolved = server._ugc_studio_resolve_slideshow_reference_path(payload)
    assert resolved == face_file.resolve()


def test_resolve_slideshow_reference_avatar_id(tmp_path, monkeypatch):
    import server

    avatars = tmp_path / "avatars"
    avatars.mkdir()
    avatar_file = avatars / "abc12345.png"
    avatar_file.write_bytes(b"fake")
    monkeypatch.setattr(server, "AVATARS_DIR", avatars)
    resolved = server._ugc_studio_resolve_slideshow_reference_path({"avatar_id": "abc12345"})
    assert resolved == avatar_file.resolve()


def test_resolve_slideshow_reference_avatars_url(tmp_path, monkeypatch):
    import server

    avatars = tmp_path / "avatars"
    avatars.mkdir()
    actor_file = avatars / "bi_f01.jpg"
    actor_file.write_bytes(b"fake")

    def fake_resolve(filename):
        if filename == "bi_f01.jpg":
            return actor_file
        return None

    monkeypatch.setattr(server, "_resolve_avatar_filepath", fake_resolve)
    resolved = server._ugc_studio_resolve_slideshow_reference_path({
        "reference_avatars": [{"url": "/api/avatars/img/bi_f01.jpg", "label": "Ava"}],
    })
    assert resolved == actor_file.resolve()


def test_operator_apply_ugc_context_merges_avatar_refs():
    import server

    ctx = {
        "concept": "Hydration tips",
        "face_reference_media": {
            "url": "/api/avatars/img/actor.png",
            "server_path": "data/avatars/actor.png",
        },
        "reference_avatars": [{"id": "avatar-x", "url": "/api/avatars/img/actor.png"}],
        "slide_count": 7,
        "platform": "tiktok",
    }
    merged = server._operator_apply_ugc_context({"concept": "override"}, ctx)
    assert merged["face_reference_media"]["url"] == "/api/avatars/img/actor.png"
    assert merged["reference_avatars"][0]["id"] == "avatar-x"
    assert merged["slide_count"] == 7
    assert merged["platform"] == "tiktok"


def test_create_slideshow_operator_uses_context_avatar(tmp_path, monkeypatch):
    import server

    auth.set_current_user(99004)
    plan = _valid_plan(2)
    face_file = tmp_path / "actor_ref.png"
    face_file.write_bytes(b"fake")

    monkeypatch.setattr(
        server,
        "_ugc_studio_resolve_slideshow_reference_path",
        lambda payload: face_file if payload.get("face_reference_media") else None,
    )
    monkeypatch.setattr(slideshow_generator, "plan_slides", lambda *a, **k: plan["slides"])
    monkeypatch.setattr(slideshow_generator, "_require_image_provider_for_slideshow", lambda: None)
    monkeypatch.setattr(
        slideshow_generator,
        "_ensure_slideshow_style_anchor",
        lambda style_ref, **kw: style_ref if style_ref and Path(style_ref).exists() else face_file,
    )

    captured_refs: list = []

    def fake_generate(prompt, out_path, *, preset, reference_image=None):
        from PIL import Image

        captured_refs.append(reference_image)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (108, 135), color=(100, 100, 100)).save(out_path)
        return out_path

    monkeypatch.setattr(slideshow_generator, "_generate_slide_image", fake_generate)

    def fake_save(source_path, prompt, overlay_text, **kwargs):
        target = kwargs["upload_dir"] / "library" / "test_slide.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        from PIL import Image

        Image.new("RGB", (108, 135), color=(100, 100, 100)).save(target)
        apply_text_overlay(target, overlay_text, width=108, height=135)
        return 90002

    monkeypatch.setattr(slideshow_generator, "_save_slide_image", fake_save)
    monkeypatch.setattr(db, "create_sequence", lambda *a, **k: 43)
    monkeypatch.setattr(db, "update_sequence_beats", lambda *a, **k: None)
    monkeypatch.setattr(db, "log_cost", lambda *a, **k: None)

    payload = {"concept": "Actor carousel", "slide_count": 2}
    context = {
        "face_reference_media": {"url": "/api/avatars/img/actor.png", "server_path": str(face_file)},
    }
    merged = server._operator_apply_ugc_context(payload, context)
    result = server._operator_action_create_slideshow(merged)
    assert result["sequence_id"] == 43
    assert result["reference_resolved"] is True
    assert captured_refs and captured_refs[0] == face_file
    assert "actor/avatar" in result["message"].lower() or result["reference_resolved"]
