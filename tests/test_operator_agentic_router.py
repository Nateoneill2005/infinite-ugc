from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import auth
import database as db

# Avoid full schema init when importing server in unit tests (local DB may lag migrations).
db.init_db = lambda: ()

import server  # noqa: E402


@pytest.fixture(autouse=True)
def _set_user():
    auth.set_current_user(99003)


def test_llm_router_fallback_video_prompt(monkeypatch):
    def _fake_call_llm(messages, *, json_mode=False, **_kw):
        assert json_mode is True
        return (
            '{"action":"ugc_quick_build","input":{"concept":"a girl doing something funny"},'
            '"reasoning":"video request"}'
        )

    monkeypatch.setattr("script_generator.call_llm", _fake_call_llm)
    routed = server._operator_llm_route_action("make me a video of a girl doing something", {}, attachments=None)
    assert routed["action"] == "ugc_quick_build"
    assert "concept" in routed["input"]
    assert "girl" in str(routed["input"]["concept"]).lower()


def test_regex_fast_path_still_handles_credits():
    action, payload = server._operator_infer_action("check credits", {}, attachments=None)
    assert action == "check_credits"
    assert payload == {}

