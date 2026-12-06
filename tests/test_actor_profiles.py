"""Tests for durable actor profiles and media URL helpers."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database as db
import storage as st


@pytest.fixture(autouse=True)
def _isolate_db(tmp_path, monkeypatch):
    """Use a fresh SQLite DB per test."""
    db_path = tmp_path / "test_studio.db"
    monkeypatch.setattr(db, "DATABASE_URL", None)
    monkeypatch.setattr(db, "_USE_PG", False)
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    yield


def test_create_and_list_actor_profiles():
    db.create_actor_profile(
        "abc12345",
        user_id=7,
        filename="abc12345.png",
        public_url="https://example.supabase.co/storage/v1/object/public/avatars/abc12345.png",
        label="Test Actor",
        source="upload",
    )
    rows = db.list_actor_profiles(user_id=7)
    assert len(rows) == 1
    assert rows[0]["id"] == "abc12345"
    assert rows[0]["public_url"].startswith("https://")
    assert rows[0]["label"] == "Test Actor"


def test_get_actor_profile_by_filename():
    db.create_actor_profile(
        "face01",
        user_id=1,
        filename="face01.jpg",
        public_url="https://cdn.example/face01.jpg",
    )
    found = db.get_actor_profile_by_filename("face01.jpg", user_id=1)
    assert found is not None
    assert found["filename"] == "face01.jpg"


def test_create_media_asset_video_ref():
    aid = db.create_media_asset(
        user_id=3,
        asset_type="video_ref",
        public_url="https://cdn.example/clip.mp4",
        storage_bucket="output",
        storage_key="ugc_studio_build/x/section_0.mp4",
        mime_type="video/mp4",
        duration_s=8.0,
        metadata={"section_idx": 0},
    )
    assert aid > 0
    assets = db.list_media_assets(user_id=3, asset_type="video_ref")
    assert len(assets) == 1
    assert assets[0]["public_url"].endswith(".mp4")


def test_ensure_public_url_https_passthrough():
    url = "https://already.public/file.png"
    assert st.ensure_public_url(url) == url


def test_ensure_public_url_uploads_local_avatar(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "_USE_SUPABASE", True)
    monkeypatch.setattr(st, "SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setattr(st, "SUPABASE_SERVICE_KEY", "test-key")
    avatar = tmp_path / "avatars"
    avatar.mkdir(parents=True)
    img = avatar / "actor1.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    monkeypatch.setattr(st, "LOCAL_DATA", tmp_path)

    expected = "https://proj.supabase.co/storage/v1/object/public/avatars/actor1.png"
    with patch.object(st, "upload_local_file", return_value=expected) as mock_up:
        out = st.ensure_public_url("/api/avatars/img/actor1.png")
    assert out == expected
    mock_up.assert_called_once()


def test_save_avatar_file_persists_db_row(tmp_path, monkeypatch):
    import auth
    import server

    avatars = tmp_path / "avatars"
    avatars.mkdir(parents=True)
    monkeypatch.setattr(server, "_avatars_dir", lambda: avatars)
    monkeypatch.setattr(auth, "current_user_id", lambda: 42)
    monkeypatch.setattr(st, "use_supabase", lambda: False)
    monkeypatch.setattr(auth, "is_production", lambda: False)

    saved = server._save_avatar_file(
        "xyz98765.png",
        b"\x89PNG",
        "image/png",
        profile_id="xyz98765",
        label="Hero",
        source="generate",
    )
    assert saved["id"] == "xyz98765"
    assert saved["url"] == "/api/avatars/img/xyz98765.png"
    rows = db.list_actor_profiles(user_id=42)
    assert len(rows) == 1
    assert rows[0]["filename"] == "xyz98765.png"


def test_save_avatar_file_requires_supabase_in_production(tmp_path, monkeypatch):
    import auth
    import server

    avatars = tmp_path / "avatars"
    avatars.mkdir(parents=True)
    monkeypatch.setattr(server, "_avatars_dir", lambda: avatars)
    monkeypatch.setattr(st, "use_supabase", lambda: False)
    monkeypatch.setattr(auth, "is_production", lambda: True)

    with pytest.raises(RuntimeError, match="Supabase storage is required"):
        server._save_avatar_file("a.png", b"x", "image/png")


def test_persist_ugc_section_clip_records_asset(tmp_path, monkeypatch):
    import auth
    import server

    vid = tmp_path / "section_0.mp4"
    vid.write_bytes(b"fake-mp4")
    pub = "https://cdn.example/section_0.mp4"
    monkeypatch.setattr(st, "use_supabase", lambda: True)
    monkeypatch.setattr(st, "is_http_url", lambda u: str(u).startswith("https://"))
    monkeypatch.setattr(st, "persist_local_file", lambda *a, **k: pub)
    monkeypatch.setattr(auth, "current_user_id", lambda: 5)

    meta: dict = {}
    out = server._persist_ugc_section_clip(
        vid,
        section_idx=0,
        build_tag="build01",
        user_id=5,
        duration_s=8.0,
        clip_meta=meta,
    )
    assert out == pub
    assert meta["public_url"] == pub
    assets = db.list_media_assets(user_id=5, asset_type="video_ref")
    assert len(assets) == 1
