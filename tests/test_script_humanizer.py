"""Tests for script humanizer post-pass."""

from __future__ import annotations

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from script_humanizer import (
    humanize_enabled,
    humanize_episode_script,
    humanize_slideshow_slides,
    _extract_motion_dialogues,
    _humanize_motion_prompt,
)


def test_humanize_enabled_env_default_off(monkeypatch):
    monkeypatch.delenv("HUMANIZE_SCRIPTS", raising=False)
    assert humanize_enabled() is False
    assert humanize_enabled(None) is False


def test_humanize_enabled_env_on(monkeypatch):
    monkeypatch.setenv("HUMANIZE_SCRIPTS", "true")
    assert humanize_enabled() is True


def test_humanize_enabled_override_beats_env(monkeypatch):
    monkeypatch.setenv("HUMANIZE_SCRIPTS", "true")
    assert humanize_enabled(False) is False
    monkeypatch.setenv("HUMANIZE_SCRIPTS", "0")
    assert humanize_enabled(True) is True


def test_extract_motion_dialogues():
    mp = (
        'Bright room. [Character on the left: green ogre, angry voice]: '
        '"Nah... this cannot be real." Phone buzz.'
    )
    spans = _extract_motion_dialogues(mp)
    assert len(spans) == 1
    assert spans[0][2] == "Nah... this cannot be real."


def test_humanize_motion_prompt_replaces_dialogue(monkeypatch):
    mp = '[Character on the left: ogre, quiet voice]: "Additionally, this is crucial."'
    humanized_map = {"d0": "Yeah no, this is wild."}

    def fake_llm(fields):
        return humanized_map

    monkeypatch.setattr("script_humanizer._humanize_fields_llm", fake_llm)
    out = _humanize_motion_prompt(mp)
    assert "Additionally" not in out
    assert "Yeah no, this is wild." in out
    assert "[Character on the left: ogre, quiet voice]" in out


def test_humanize_episode_script_only_touches_motion_dialogue(monkeypatch):
    script = {
        "title": "Additionally crucial episode",
        "scenes": [
            {
                "image_prompt": "Additionally vibrant bedroom scene",
                "motion_prompt": (
                    '[Character on the left: ogre, angry]: "Additionally, this is crucial."'
                ),
            }
        ],
    }

    def fake_llm(fields):
        return {k: v.replace("Additionally", "Look,") for k, v in fields.items()}

    monkeypatch.setattr("script_humanizer._humanize_fields_llm", fake_llm)
    out = humanize_episode_script(script)
    assert "Additionally vibrant" in out["scenes"][0]["image_prompt"]
    assert "Additionally crucial" in out["title"]
    assert "Look," in out["scenes"][0]["motion_prompt"]


def test_humanize_slideshow_slides_preserves_image_prompt(monkeypatch):
    slides = [
        {
            "image_prompt": "Additionally vibrant UGC kitchen photo",
            "on_image_text": "Additionally crucial tip",
            "caption": "Additionally seamless advice",
        }
    ]

    def fake_llm(fields):
        return {k: v.replace("Additionally", "Real talk:") for k, v in fields.items()}

    monkeypatch.setattr("script_humanizer._humanize_fields_llm", fake_llm)
    out = humanize_slideshow_slides(slides)
    assert "Additionally vibrant" in out[0]["image_prompt"]
    assert out[0]["on_image_text"] == "Real talk: crucial tip"
    assert out[0]["caption"] == "Real talk: seamless advice"


def test_generate_script_respects_humanize_flag(monkeypatch):
    from script_generator import generate_script

    llm_script = {
        "title": "Test",
        "cast": [],
        "scenes": [
            {
                "beat": "HOOK",
                "image_prompt": "Scene",
                "motion_prompt": '[Character on the left: ogre]: "Additionally crucial line."',
                "duration": 5,
            }
        ],
    }

    monkeypatch.setattr(
        "script_generator.call_llm",
        lambda *a, **k: json.dumps(llm_script),
    )
    monkeypatch.setattr("script_generator.llm_available", lambda: True)

    calls = []

    def fake_humanize(script):
        calls.append(True)
        script = dict(script)
        scenes = list(script["scenes"])
        scenes[0] = dict(scenes[0])
        scenes[0]["motion_prompt"] = scenes[0]["motion_prompt"].replace(
            "Additionally", "Look,"
        )
        script["scenes"] = scenes
        return script

    monkeypatch.setattr("script_humanizer.humanize_enabled", lambda override=None: True)
    monkeypatch.setattr("script_humanizer.humanize_episode_script", fake_humanize)

    config = generate_script("test concept", humanize=True)
    assert calls
    assert "Look," in config["scenes"][0]["motion_prompt"]


def test_server_resolve_humanize_flag():
    import server

    assert server._resolve_humanize_flag({"humanize": True}) is True
    assert server._resolve_humanize_flag({"humanize": "false"}) is False
    assert server._resolve_humanize_flag({}) is None
    assert server._resolve_humanize_flag({"humanize": "1"}, {"humanize": "off"}) is True
