"""Unit tests for virality scoring module."""

from pathlib import Path
from unittest.mock import patch

from virality_scoring.verdict import (
    apply_verdict,
    compute_concept_total,
    compute_episode_total,
    effective_virality_score,
    gate_total,
    is_concept_rubric,
    normalize_higgsfield_overall,
)


def test_apply_verdict_tiers():
    assert apply_verdict(80, 75) == "auto_approve"
    assert apply_verdict(70, 75) == "review"
    assert apply_verdict(50, 75) == "rework"


def test_compute_concept_total_weights():
    data = {
        "hook_score": 100,
        "retention_score": 100,
        "trend_score": 100,
        "brand_score": 100,
    }
    assert compute_concept_total(data) == 100


def test_compute_episode_total_weights():
    data = {
        "hook_strength": 80,
        "retention_score": 70,
        "visual_quality": 60,
        "trend_match": 50,
        "brand_voice": 40,
    }
    total = compute_episode_total(data)
    assert 50 <= total <= 70


def test_gate_total_prefers_total_score():
    assert gate_total({"total_score": 88, "composite": 40}) == 88.0
    assert gate_total({"composite": 72}) == 72.0


def test_gate_total_from_concept_axes():
    score = {
        "hook_score": 80,
        "retention_score": 80,
        "trend_score": 80,
        "brand_score": 80,
    }
    assert gate_total(score) == 80.0


def test_normalize_higgsfield_overall_fraction():
    assert normalize_higgsfield_overall(0.82) == 82.0
    assert normalize_higgsfield_overall(82) == 82.0


def test_is_concept_rubric():
    assert is_concept_rubric({"hook_score": 80, "total_score": 75}) is True
    assert is_concept_rubric({"hook_strength": 80, "composite": 75}) is False
    assert is_concept_rubric({"watched_video": True, "hook_score": 80}) is False


def test_effective_virality_score_prefers_video():
    ep = {
        "config": {
            "creative_score": {"hook_score": 90, "total_score": 90},
            "virality_score": {
                "composite": 72,
                "hook_strength": 75,
                "watched_video": True,
                "analysis_source": "video",
            },
        },
    }
    score = effective_virality_score(ep)
    assert score["watched_video"] is True
    assert score["composite"] == 72


def test_effective_virality_score_prefers_script_over_stale_concept():
    ep = {
        "config": {
            "creative_score": {"hook_score": 90, "total_score": 90},
            "virality_score": {
                "hook_score": 90,
                "total_score": 90,
            },
        },
    }
    score = effective_virality_score(ep)
    assert score.get("hook_score") == 90


def test_effective_virality_score_uses_episode_script():
    ep = {
        "config": {
            "creative_score": {"hook_score": 55, "total_score": 55},
            "virality_score": {
                "composite": 68,
                "hook_strength": 70,
                "analysis_source": "script",
            },
        },
    }
    score = effective_virality_score(ep)
    assert score["composite"] == 68


def test_ugc_pre_render_score_gate(monkeypatch):
    import server

    monkeypatch.setattr(server, "_virality_threshold", lambda: 75)
    ok, _ = server._ugc_pre_render_score_gate({"total_score": 80})
    assert ok is True
    ok, msg = server._ugc_pre_render_score_gate({"total_score": 60})
    assert ok is False
    assert "below threshold" in msg
    ok, _ = server._ugc_pre_render_score_gate({"total_score": 60}, force_build=True)
    assert ok is True


def test_publish_runs_after_post_render_qa(monkeypatch, tmp_path):
    import server

    out_dir = tmp_path / "output"
    monkeypatch.setattr(server, "OUTPUT_DIR", out_dir)
    ep_dir = out_dir / "episode_42"
    ep_dir.mkdir(parents=True)
    video = ep_dir / "final.mp4"
    video.write_bytes(b"\x00" * 2048)

    publish_calls: list[int] = []

    def fake_publish(eid, ep):
        publish_calls.append(eid)

    monkeypatch.setattr(server, "_persist_higgsfield_from_report", lambda *a, **k: None)
    monkeypatch.setattr(server, "_after_render_publish_handling", fake_publish)
    ep_stub = {"id": 42, "config": {}}
    monkeypatch.setattr(server.db, "get_episode_unscoped", lambda eid: ep_stub if eid == 42 else None)
    monkeypatch.setattr(server.db, "update_episode_config_unscoped", lambda *a, **k: None)

    with patch("virality_scoring.video.video_scoring_available", return_value=False):
        server._run_post_render_virality_qa(42, video, background=False)

    assert publish_calls == [42]


def test_ensure_returns_running_when_qa_in_progress(monkeypatch):
    import server

    ep = {
        "id": 9,
        "status": "done",
        "config": {
            "virality_score": {"composite": 65, "hook_strength": 65},
            "qa_status": "running",
        },
    }
    monkeypatch.setattr(server, "_get_episode_for_request", lambda eid: ep if eid == 9 else None)
    monkeypatch.setattr(server, "_virality_qa_in_progress", lambda eid, ep=None: True)

    with server.app.test_request_context():
        resp = server.api_virality_score_ensure(9)
        data = resp.get_json()
        assert data.get("status") == "running"
        assert data.get("qa_status") == "running"


def test_virality_get_returns_higgsfield_payload(monkeypatch):
    import server

    ep = {
        "id": 11,
        "status": "done",
        "config": {
            "virality_score": {"composite": 80, "hook_strength": 82, "watched_video": True},
            "higgsfield_score": {"overall_score": 78, "prescore_delta": 3.0},
            "qa_status": "done",
        },
    }
    monkeypatch.setattr(server, "_get_episode_for_request", lambda eid: ep if eid == 11 else None)

    with server.app.test_request_context():
        resp = server.api_virality_score_get(11)
        data = resp.get_json()
        assert data["virality_score"]["composite"] == 80
        assert data["higgsfield_score"]["overall_score"] == 78
        assert data["qa_status"] == "done"


def test_episode_video_system_prompt():
    from virality_scoring.rubric import episode_video_system_prompt

    prompt = episode_video_system_prompt(studio="ugc", platform="tiktok")
    assert "hook_strength" in prompt
    assert "visual_quality" in prompt
    assert "ACTUALLY saw and heard" in prompt or "what you watched" in prompt
    assert "flaws" in prompt
    assert "segment_continuity" in prompt or "Multi-segment" in prompt
    assert "product_mismatch" in prompt or "Product" in prompt


def test_build_scoring_context_multi_segment():
    from virality_scoring.episode import build_scoring_context

    ep = {
        "config": {
            "product_name": "JBL Tune 770NC",
            "aspect_ratio": "9:16",
            "ugc_plan": {
                "sections": [
                    {
                        "label": "Hook",
                        "motion_prompt": "Walking selfie, holding iced coffee",
                        "product_ref": "jbl_ref.png",
                    },
                    {
                        "label": "Demo",
                        "motion_prompt": "Tripod desk shot, picks up headphones",
                    },
                ],
            },
        },
    }
    ctx = build_scoring_context(ep)
    assert "JBL" in ctx
    assert "SEGMENT_COUNT: 2" in ctx
    assert "product_ref: (none specified" in ctx


def test_apply_flaw_caps_critical_product():
    from virality_scoring.verdict import apply_flaw_caps

    flaws = [{
        "severity": "critical",
        "category": "product_mismatch",
        "title": "Wrong headphones in segment 2",
        "evidence": "Silver AirPods-like buds instead of black JBL",
        "fix": "Regenerate S2 with JBL product reference",
    }]
    capped, reasons = apply_flaw_caps(88, flaws)
    assert capped == 60
    assert len(reasons) == 1


def test_apply_flaw_caps_multiple_critical():
    from virality_scoring.verdict import apply_flaw_caps

    flaws = [
        {
            "severity": "critical",
            "category": "product_mismatch",
            "title": "Wrong product",
            "evidence": "x",
            "fix": "y",
        },
        {
            "severity": "critical",
            "category": "segment_continuity",
            "title": "Wardrobe change",
            "evidence": "Red shirt in S1, blue in S2",
            "fix": "Match wardrobe",
        },
    ]
    capped, _ = apply_flaw_caps(90, flaws)
    assert capped == 55


def test_finalize_episode_score_caps_high_axes():
    from virality_scoring.verdict import finalize_episode_score

    llm_response = {
        "hook_strength": 85,
        "retention_score": 82,
        "visual_quality": 40,
        "trend_match": 70,
        "brand_voice": 45,
        "dimensions": [
            {
                "key": "visual_quality",
                "label": "Visual quality",
                "score": 40,
                "evidence": "Segment 2 shows silver earbuds, not black JBL over-ear",
            },
        ],
        "flaws": [
            {
                "severity": "critical",
                "category": "product_mismatch",
                "title": "Wrong headphones in segment 2",
                "evidence": "S1: black JBL over-ear on desk; S2: silver AirPods-like buds on head",
                "fix": "Regenerate segment 2 with JBL product reference attached",
                "segment": "S2",
            },
            {
                "severity": "critical",
                "category": "segment_continuity",
                "title": "Avatar and wardrobe drift",
                "evidence": "Different hair, outfit, and setting between segments",
                "fix": "Use same avatar seed and wardrobe prompt for both segments",
            },
            {
                "severity": "critical",
                "category": "format_incoherence",
                "title": "Walking format with desk actions",
                "evidence": "S1 walking selfie but S2 static tripod desk pickup",
                "fix": "Pick one format — walking selfie throughout or seated demo",
            },
        ],
        "strengths": ["Hook line delivered with energy in first 2 seconds"],
        "suggestion": "Generic B-roll advice",
    }
    out = finalize_episode_score(llm_response, threshold=75, watched_video=True)
    assert out["raw_composite"] > 60
    assert out["composite"] <= 55
    assert out["verdict"] == "rework"
    assert len(out["flaws"]) == 3
    assert out["flaws"][0]["severity"] == "critical"
    assert "Regenerate segment 2" in out["suggestion"]
    assert out["suggestion"] != "Generic B-roll advice"
    assert len(out["dimensions"]) == 5
    assert out["dimensions"][2]["key"] == "visual_quality"


def test_score_episode_video_applies_flaw_caps():
    from virality_scoring.video import score_episode_video

    ep = {
        "id": 99,
        "title": "JBL Headphones UGC",
        "config": {
            "product_name": "JBL Tune 770NC",
            "ugc_plan": {
                "sections": [
                    {"label": "Hook", "motion_prompt": "Walking selfie outdoors"},
                    {"label": "Demo", "motion_prompt": "Tripod desk shot"},
                ],
            },
        },
    }
    gemini_response = {
        "hook_strength": 80,
        "retention_score": 75,
        "visual_quality": 35,
        "trend_match": 65,
        "brand_voice": 40,
        "flaws": [
            {
                "severity": "critical",
                "category": "product_mismatch",
                "title": "Two different headphone models",
                "evidence": "Black JBL in S1, silver buds in S2",
                "fix": "Regenerate S2 with correct JBL reference",
            },
        ],
        "strengths": ["Clear voiceover"],
        "dimensions": [],
    }
    with patch("virality_scoring.video._analyze_video_with_gemini", return_value=gemini_response):
        with patch("database.update_episode_config_unscoped"):
            result = score_episode_video(ep, b"\x00" * 2048, persist=True)
    assert result["composite"] == 60
    assert result["watched_video"] is True
    assert len(result["flaws"]) == 1


def test_score_episode_script_flags_planned_continuity_risks():
    from virality_scoring.episode import score_episode

    ep = {
        "id": 2,
        "title": "JBL ad",
        "config": {
            "product_name": "JBL Tune 770NC",
            "ugc_plan": {
                "sections": [
                    {"label": "Hook", "motion_prompt": "Walking selfie, iced coffee in hand"},
                    {"label": "Demo", "motion_prompt": "Tripod desk, picks up headphones"},
                ],
            },
        },
    }
    fake_out = {
        "hook_strength": 72,
        "retention_score": 68,
        "visual_quality": 45,
        "trend_match": 55,
        "brand_voice": 50,
        "flaws": [
            {
                "severity": "critical",
                "category": "format_incoherence",
                "title": "Walking + desk format clash in plan",
                "evidence": "S1 walking selfie with coffee; S2 tripod desk pickup",
                "fix": "Use consistent walking selfie format or seated demo throughout",
            },
        ],
        "strengths": [],
        "suggestion": "Fix format before render",
    }
    with patch("virality_scoring.episode.score_with_json", return_value=fake_out):
        with patch("database.update_episode_config"):
            result = score_episode(ep, persist=False)
    assert result["composite"] <= 65
    assert result["analysis_source"] == "script"
    assert len(result["flaws"]) >= 1
    assert result["flaws"][0]["severity"] == "critical"


def test_video_scoring_exports():
    from virality_scoring import score_episode_video, video_scoring_available

    assert callable(score_episode_video)
    assert callable(video_scoring_available)


def test_score_episode_marks_script_source():
    from virality_scoring.episode import score_episode

    ep = {
        "id": 1,
        "title": "Test",
        "config": {"concept": "Buy this product now", "scenes": [{"dialogue": "Hook line here"}]},
    }
    fake_out = {
        "hook_strength": 70,
        "retention_score": 65,
        "visual_quality": 60,
        "trend_match": 55,
        "brand_voice": 50,
        "suggestion": "Sharpen hook",
    }
    with patch("virality_scoring.llm.score_with_json", return_value=fake_out):
        with patch("database.update_episode_config"):
            result = score_episode(ep, persist=True)
    assert result["analysis_source"] == "script"
    assert result["watched_video"] is False


def test_score_episode_accepts_hook_without_concept():
    from virality_scoring.episode import score_episode

    ep = {
        "id": 24,
        "title": "UGC ad",
        "config": {"hook": "Stop scrolling — this changed my routine"},
    }
    fake_out = {
        "hook_strength": 72,
        "retention_score": 68,
        "visual_quality": 65,
        "trend_match": 60,
        "brand_voice": 55,
        "suggestion": "Tighten CTA",
    }
    with patch("virality_scoring.llm.score_with_json", return_value=fake_out):
        with patch("database.update_episode_config"):
            result = score_episode(ep, persist=False)
    assert result["composite"] > 0
    assert result["analysis_source"] == "script"


def test_build_script_text_from_ugc_plan_motion_only():
    from virality_scoring.episode import build_script_text

    ep = {
        "config": {
            "ugc_plan": {
                "sections": [
                    {"label": "Hook", "motion_prompt": "Creator walks toward camera, excited"},
                ],
            },
        },
    }
    text = build_script_text(ep)
    assert "Creator walks" in text


def test_resolve_episode_output_file_fallback(tmp_path, monkeypatch):
    import server

    out_dir = tmp_path / "output"
    monkeypatch.setattr(server, "OUTPUT_DIR", out_dir)
    ep_dir = out_dir / "episode_99"
    ep_dir.mkdir(parents=True)
    final = ep_dir / "final.mp4"
    final.write_bytes(b"\x00" * 2048)

    resolved = server._resolve_episode_output_file(99, None)
    assert resolved == final


def test_compute_virality_score_prefers_video(monkeypatch, tmp_path):
    import server

    out_dir = tmp_path / "output"
    monkeypatch.setattr(server, "OUTPUT_DIR", out_dir)
    ep_dir = out_dir / "episode_7"
    ep_dir.mkdir(parents=True)
    video = ep_dir / "final.mp4"
    video.write_bytes(b"\x00" * 2048)

    ep = {
        "id": 7,
        "status": "done",
        "title": "UGC Ad",
        "output_path": str(video),
        "config": {
            "concept": "Test concept",
            "virality_score": {"composite": 60, "hook_strength": 60, "analysis_source": "script"},
        },
    }
    video_result = {
        "hook_strength": 80,
        "retention_score": 75,
        "visual_quality": 70,
        "trend_match": 65,
        "brand_voice": 60,
        "composite": 72,
        "verdict": "review",
        "suggestion": "Strong hook",
        "watched_video": True,
        "analysis_source": "video",
    }

    with patch("virality_scoring.video.video_scoring_available", return_value=True):
        with patch("virality_scoring.video.score_episode_video", return_value=video_result) as mock_video:
            result = server._compute_virality_score(ep)
            mock_video.assert_called_once()
            call_kw = mock_video.call_args
            assert call_kw.kwargs.get("script_prescore") is not None
            assert result["watched_video"] is True


def test_compute_virality_score_falls_back_to_text(monkeypatch):
    import server

    ep = {
        "id": 8,
        "status": "planning",
        "title": "Draft",
        "config": {"concept": "Hook me", "scenes": [{"dialogue": "Line"}]},
    }
    text_result = {
        "hook_strength": 70,
        "retention_score": 65,
        "visual_quality": 60,
        "trend_match": 55,
        "brand_voice": 50,
        "composite": 62,
        "verdict": "review",
        "suggestion": "Fix hook",
        "analysis_source": "script",
        "watched_video": False,
    }

    with patch("virality_scoring.score_episode", return_value=text_result) as mock_text:
        result = server._compute_virality_score(ep)
        mock_text.assert_called_once()
        assert result["analysis_source"] == "script"


def test_ensure_returns_cached_script_score_on_done_episode(monkeypatch):
    import server

    cached = {
        "composite": 72,
        "hook_strength": 74,
        "analysis_source": "script",
        "watched_video": False,
    }
    ep = {
        "id": 6,
        "status": "done",
        "config": {"concept": "Real hook", "scenes": [{"dialogue": "Buy now"}]},
    }
    ep["config"]["virality_score"] = cached

    monkeypatch.setattr(server, "_get_episode_for_request", lambda eid: ep if eid == 6 else None)
    with patch.object(server, "_compute_virality_score") as mock_compute:
        with server.app.test_request_context():
            resp = server.api_virality_score_ensure(6)
            mock_compute.assert_not_called()
            assert resp.get_json()["composite"] == 72


def test_ensure_upgrades_text_score_when_video_exists(monkeypatch, tmp_path):
    import server

    out_dir = tmp_path / "output"
    monkeypatch.setattr(server, "OUTPUT_DIR", out_dir)
    ep_dir = out_dir / "episode_5"
    ep_dir.mkdir(parents=True)
    video = ep_dir / "final.mp4"
    video.write_bytes(b"\x00" * 2048)

    ep = {
        "id": 5,
        "status": "done",
        "output_path": str(video),
        "config": {
            "virality_score": {
                "composite": 65,
                "hook_strength": 65,
                "analysis_source": "script",
                "watched_video": False,
            },
        },
    }

    monkeypatch.setattr(server, "_get_episode_for_request", lambda eid: ep if eid == 5 else None)
    with patch("virality_scoring.video.video_scoring_available", return_value=True):
        with patch.object(server, "_compute_virality_score") as mock_compute:
            with server.app.test_request_context():
                resp = server.api_virality_score_ensure(5)
                mock_compute.assert_not_called()
                assert resp.get_json()["composite"] == 65


def test_patch_episode_config_preserves_virality_score(tmp_path, monkeypatch):
    import database as db

    monkeypatch.setattr(db, "conn", db.conn)
    uid = db.create_user("patch_test@example.com", "hash")
    eid = db.create_episode("Patch test", {"concept": "hook"}, user_id=uid)
    from auth import set_current_user

    set_current_user(uid)
    db.patch_episode_config(eid, {
        "virality_score": {
            "composite": 88,
            "hook_strength": 90,
            "watched_video": True,
            "analysis_source": "video",
        },
    })
    db.patch_episode_config(eid, {"qa_status": "done"})
    ep = db.get_episode(eid)
    assert ep["config"]["virality_score"]["composite"] == 88
    assert ep["config"]["qa_status"] == "done"


def test_virality_payload_tolerates_string_config(monkeypatch):
    import server

    ep = {
        "id": 12,
        "status": "done",
        "config": '{"virality_score": {"composite": 72, "hook_strength": 70, "watched_video": true, "analysis_source": "video"}}',
    }
    monkeypatch.setattr(server, "_get_episode_for_request", lambda eid: ep if eid == 12 else None)

    with server.app.test_request_context():
        resp = server.api_virality_score_get(12)
        data = resp.get_json()
        assert data["virality_score"]["composite"] == 72
        assert data["qa_status"] == "done"


def test_ensure_skips_non_dict_cached_score(monkeypatch):
    import server

    ep = {
        "id": 13,
        "status": "planning",
        "config": {"virality_score": "stale", "concept": "Hook line here", "scenes": [{"dialogue": "test"}]},
    }
    computed = {
        "composite": 65,
        "hook_strength": 66,
        "retention_score": 60,
        "visual_quality": 55,
        "trend_match": 50,
        "brand_voice": 45,
        "verdict": "review",
        "suggestion": "ok",
        "analysis_source": "script",
        "watched_video": False,
    }
    monkeypatch.setattr(server, "_get_episode_for_request", lambda eid: ep if eid == 13 else None)
    monkeypatch.setattr(server, "_virality_qa_in_progress", lambda eid, ep=None: False)
    with patch.object(server, "_compute_virality_score", return_value=computed) as mock_compute:
        with server.app.test_request_context():
            resp = server.api_virality_score_ensure(13)
            mock_compute.assert_called_once()
            assert resp.get_json()["composite"] == 65


def test_build_scoring_context_non_product_skips_product_ref_warning():
    from virality_scoring.episode import build_scoring_context

    ep = {
        "config": {
            "ugc_plan": {
                "sections": [
                    {"label": "Hook", "motion_prompt": "Walking selfie, talking to camera"},
                    {"label": "Story", "motion_prompt": "Same creator, emotional beat"},
                ],
            },
        },
    }
    ctx = build_scoring_context(ep)
    assert "non-product UGC" in ctx
    assert "product_ref: (none specified" not in ctx


def test_scoring_concept_skips_recovered_placeholder_title():
    from virality_scoring.episode import _scoring_concept, build_script_text

    ep = {
        "title": "Recovered UGC build #18",
        "config": {"recovered_from_storage": True},
    }
    assert _scoring_concept(ep["config"], ep) == ""
    assert build_script_text(ep) == ""


def test_collect_scenes_from_top_level_sections():
    from virality_scoring.episode import build_script_text

    ep = {
        "config": {
            "sections": [
                {"label": "Hook", "script": "Stop scrolling — this changed everything"},
                {"label": "Payoff", "motion_prompt": "Creator shows result on phone"},
            ],
        },
    }
    text = build_script_text(ep)
    assert "Stop scrolling" in text
    assert "Creator shows result" in text


def test_episode_remote_output_url_includes_storage():
    import server

    ep = {
        "config": {
            "storage_output_url": "https://example.supabase.co/storage/v1/object/public/output/episodes/18/final.mp4",
        },
    }
    url = server._episode_remote_output_url(ep)
    assert url == ep["config"]["storage_output_url"]


def test_resolve_episode_video_source_uses_http_output_path(monkeypatch):
    import server

    ep = {
        "id": 18,
        "status": "done",
        "output_path": "https://cdn.example.com/episodes/18/final.mp4",
        "config": {"recovered_from_storage": True},
    }
    monkeypatch.setattr(server, "_resolve_episode_output_file", lambda eid, raw: None)
    source = server._resolve_episode_video_source(18, ep)
    assert source == ep["output_path"]


def test_virality_stale_placeholder_detects_recovered_build():
    import server

    ep = {
        "id": 18,
        "status": "done",
        "title": "Recovered UGC build #18",
        "config": {
            "recovered_from_storage": True,
            "virality_score": {
                "composite": 0,
                "analysis_source": "script",
                "watched_video": False,
                "suggestion": "No product identified",
            },
        },
    }
    assert server._virality_score_is_stale_placeholder(ep, ep["config"]["virality_score"])


def test_episode_system_prompt_non_product_skips_product_checks():
    from virality_scoring.rubric import episode_system_prompt

    prompt = episode_system_prompt(studio="ugc", platform="tiktok", has_product=False)
    assert "SKIP for this content" in prompt or "non-product UGC" in prompt
    assert "Do NOT flag" in prompt or "Do NOT penalize" in prompt


def test_ensure_returns_cached_video_score_without_recompute(monkeypatch):
    import server

    cached = {
        "composite": 80,
        "hook_strength": 82,
        "watched_video": True,
        "analysis_source": "video",
    }
    ep = {"id": 3, "status": "done", "config": {"virality_score": cached}}

    monkeypatch.setattr(server, "_get_episode_for_request", lambda eid: ep)
    with patch.object(server, "_compute_virality_score") as mock_compute:
        with server.app.test_request_context():
            resp = server.api_virality_score_ensure(3)
            mock_compute.assert_not_called()
            assert resp.get_json()["composite"] == 80

