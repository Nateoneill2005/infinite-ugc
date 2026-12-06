"""Tests for built-in actor library (manifest + API helpers)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import builtin_actors as ba


@pytest.fixture
def builtin_dir(tmp_path, monkeypatch):
    d = tmp_path / "builtin"
    d.mkdir(parents=True)
    monkeypatch.setattr(ba, "BUILTIN_ACTORS_DIR", d)
    monkeypatch.setattr(ba, "MANIFEST_PATH", d / "manifest.json")
    missing_bundled = tmp_path / "no_bundled" / "manifest.json"
    monkeypatch.setattr(ba, "BUNDLED_MANIFEST_PATH", missing_bundled)
    monkeypatch.setattr(ba, "BUNDLED_PINTEREST_CURATED_PATH", tmp_path / "no_bundled" / "pinterest_curated.json")
    return d


def test_list_builtin_actors_empty(builtin_dir):
    assert ba.list_builtin_actors() == []


def test_list_builtin_actors_with_manifest(builtin_dir):
    img = builtin_dir / "bi_f01.jpg"
    img.write_bytes(b"\xff\xd8\xff")
    manifest = {
        "version": 1,
        "actors": [
            {
                "id": "bi_f01",
                "filename": "bi_f01.jpg",
                "label": "Ava",
                "gender": "female",
                "vibe": "friendly",
                "source": "builtin",
            }
        ],
    }
    (builtin_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    rows = ba.list_builtin_actors()
    assert len(rows) == 1
    assert rows[0]["id"] == "bi_f01"
    assert rows[0]["source"] == "builtin"
    assert rows[0]["url"] == "/api/avatars/img/bi_f01.jpg"


def test_resolve_builtin_avatar_path(builtin_dir):
    fp = builtin_dir / "bi_m01.jpg"
    fp.write_bytes(b"x")
    assert ba.resolve_builtin_avatar_path("bi_m01.jpg") == fp
    assert ba.resolve_builtin_avatar_path("../etc/passwd") is None


def test_seed_from_pexels_requires_key():
    with pytest.raises(ValueError, match="PEXELS_API_KEY"):
        ba.seed_from_pexels("", female_count=1, male_count=0)


def test_seed_from_pexels_mock(builtin_dir):
    fake_photo = {
        "id": 99,
        "url": "https://www.pexels.com/photo/99/",
        "photographer": "Test User",
        "src": {"portrait": "https://images.pexels.com/photos/99/portrait.jpg"},
    }

    def fake_get(_key, path, params):
        assert path == "search"
        return {"photos": [fake_photo, fake_photo]}

    with patch.object(ba, "_pexels_get", side_effect=fake_get):
        with patch.object(ba, "_download_url", return_value=b"\xff\xd8\xff"):
            result = ba.seed_from_pexels(
                "test-key",
                female_count=2,
                male_count=0,
                merge_existing=False,
                upload_supabase=False,
            )
    assert result["added"] == 2
    assert len(ba.list_builtin_actors()) == 2
    assert (builtin_dir / "manifest.json").is_file()


def test_seed_from_pinterest_curated_mock(builtin_dir, tmp_path):
    curated = tmp_path / "pinterest_curated.json"
    curated.write_text(
        json.dumps(
            {
                "actors": [
                    {
                        "gender": "female",
                        "label": "TestF",
                        "image_hash": "aa6c8501511d90899a72b40ae30550ad",
                        "source_url": "https://www.pinterest.com/pin/633387444461447/",
                        "pinterest_pin_id": "633387444461447",
                    },
                    {
                        "gender": "male",
                        "label": "TestM",
                        "image_hash": "9ad3db3554f0042648e05c0c97733a67",
                        "source_url": "https://www.pinterest.com/pin/19421842140155788/",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    with patch.object(ba, "_download_pinimg", return_value=(b"\xff\xd8\xff", ".jpg")):
        result = ba.seed_from_pinterest_curated(
            curated,
            merge_existing=False,
            upload_supabase=False,
        )
    assert result["added"] == 2
    assert result["source"] == "pinterest_curated"
    rows = ba.list_builtin_actors()
    assert len(rows) == 2
    assert rows[0]["source"] == "builtin"
    assert (builtin_dir / "bi_f01.meta.json").is_file()


def test_list_builtin_actors_from_bundled_manifest(builtin_dir, monkeypatch, tmp_path):
    """Bundled assets/manifest.json is used when data/avatars/builtin is empty on deploy."""
    bundled = tmp_path / "assets" / "builtin_actors"
    bundled.mkdir(parents=True)
    bundled_manifest = bundled / "manifest.json"
    bundled_manifest.write_text(
        json.dumps(
            {
                "version": 1,
                "actors": [
                    {
                        "id": "bi_m01",
                        "filename": "bi_m01.jpg",
                        "label": "Leo",
                        "gender": "male",
                        "source": "builtin",
                        "public_url": "https://cdn.example/bi_m01.jpg",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(ba, "BUNDLED_MANIFEST_PATH", bundled_manifest)
    rows = ba.list_builtin_actors()
    assert len(rows) == 1
    assert rows[0]["id"] == "bi_m01"


def test_list_builtin_actors_public_url_without_local_file(builtin_dir):
    """Production may ship manifest + Supabase URLs without image files on disk."""
    manifest = {
        "version": 1,
        "actors": [
            {
                "id": "bi_f01",
                "filename": "bi_f01.jpg",
                "label": "Ava",
                "gender": "female",
                "vibe": "friendly",
                "source": "builtin",
                "public_url": "https://example.supabase.co/storage/v1/object/public/avatars/builtin/bi_f01.jpg",
            }
        ],
    }
    (builtin_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    rows = ba.list_builtin_actors()
    assert len(rows) == 1
    assert rows[0]["public_url"].startswith("https://")


def test_builtin_api_is_public():
    """Built-in catalog must be readable without JWT (Actors page library tab)."""
    import server

    assert "/api/avatars/builtin" in server._AUTH_SKIP
