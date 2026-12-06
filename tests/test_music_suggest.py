"""Smoke tests for music_selection (no live Spotify calls unless credentials set)."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

import music_selection as ms


class TestMusicSelection(unittest.TestCase):
    def test_normalize_genres(self):
        self.assertEqual(ms._normalize_genres(["Pop", "hip-hop", "pop"]), ["pop", "hip_hop"])

    def test_vibe_targets_hype(self):
        ctx = ms.VibeContext.from_dict({"mood": "hype", "pace": "fast"})
        targets = ms._vibe_targets(ctx)
        self.assertGreaterEqual(targets["target_energy"], 0.75)
        self.assertGreaterEqual(targets["target_tempo"], 125.0)

    def test_vibe_targets_speech_lowers_energy(self):
        ctx = ms.VibeContext.from_dict({
            "mood": "calm",
            "has_speech": True,
            "dance_energy": 0.1,
            "content_type": "talking_head",
        })
        targets = ms._vibe_targets(ctx)
        self.assertLessEqual(targets["target_energy"], 0.58)
        self.assertLessEqual(targets["target_danceability"], 0.52)

    def test_title_penalty_club_track_under_speech(self):
        ctx = ms.VibeContext.from_dict({"has_speech": True, "dance_energy": 0.1})
        club = {"title": "House Music (Edit)", "artist": "Boris Brejcha", "popularity": 65}
        chill = {"title": "Chill Lofi Beats Instrumental", "artist": "Studio", "popularity": 55}
        targets = ms._vibe_targets(ctx)
        club_score = ms._vibe_score(club, {}, targets, vibe=ctx)
        chill_score = ms._vibe_score(chill, {}, targets, vibe=ctx)
        self.assertGreater(chill_score, club_score)

    def test_lofi_genre_penalizes_disney_soundtrack(self):
        ctx = ms.VibeContext.from_dict({"has_speech": True})
        targets = ms._vibe_targets(ctx)
        hakuna = {
            "title": "Hakuna Matata",
            "artist": "Disney",
            "popularity": 92,
            "preview_url": "http://example/preview",
        }
        lofi = {
            "title": "Lofi Study Beats (Instrumental)",
            "artist": "Chill Hop",
            "popularity": 58,
            "preview_url": "http://example/preview2",
        }
        hakuna_score = ms._vibe_score(hakuna, {}, targets, vibe=ctx, genres=["lofi"])
        lofi_score = ms._vibe_score(lofi, {}, targets, vibe=ctx, genres=["lofi"])
        self.assertGreater(lofi_score, hakuna_score)

    def test_suggest_lofi_prefers_bed_over_hakuna(self):
        candidates = [
            {
                "id": "s1",
                "spotify_id": "aaa",
                "title": "Hakuna Matata",
                "artist": "Disney",
                "popularity": 92,
                "preview_url": "http://x",
                "source": "spotify",
                "duration_s": 180,
            },
            {
                "id": "s2",
                "spotify_id": "bbb",
                "title": "Lofi Study Beats (Instrumental)",
                "artist": "Chill Hop",
                "popularity": 58,
                "preview_url": "http://y",
                "source": "spotify",
                "duration_s": 180,
            },
        ]
        with patch.object(ms, "_spotify_configured", return_value=True), \
             patch.object(ms, "_spotify_search_tracks", return_value=candidates), \
             patch.object(ms, "_spotify_viral_tracks", return_value=[]), \
             patch.object(ms, "_spotify_recommend", return_value=[]), \
             patch.object(ms, "_lastfm_trending", return_value=[]), \
             patch.object(ms, "_spotify_audio_features", return_value={}), \
             patch.object(ms, "_spotify_audio_analysis", return_value=None), \
             patch("music_full_track.lookup_cached_full_track", return_value={"ok": False}), \
             patch("music_full_track.youtube_full_enabled", return_value=False), \
             patch.object(ms, "spotify_access_status", return_value={"ready": True}), \
             patch.object(ms, "random") as mock_random:
            mock_random.choice.side_effect = lambda xs: xs[0]
            result = ms.suggest_music(["lofi"], duration_s=30, vibe={"has_speech": True})
        self.assertEqual(result["track"]["title"], "Lofi Study Beats (Instrumental)")

    def test_derive_search_queries_ugc_not_generic_house(self):
        ctx = ms.VibeContext.from_dict({"has_speech": True, "content_type": "talking_head"})
        video = {
            "ok": True,
            "has_speech": True,
            "dance_energy": 0.12,
            "search_terms": ["chill lofi beats instrumental", "soft vlog background music"],
            "avoid_genres": ["house"],
        }
        queries = ms._derive_search_queries(["house"], ctx, video)
        self.assertTrue(any("lofi" in q.lower() or "chill" in q.lower() for q in queries))
        self.assertFalse(queries == ["house music", "tech house"])

    def test_pick_segment_heuristic(self):
        seg = ms.pick_segment(180.0, 30.0, energy=0.8)
        self.assertEqual(seg.duration_s, 30.0)
        self.assertIn(seg.label, ("hook", "chorus", "middle", "drop", "highlight"))

    def test_segment_from_analysis_prefers_loud_section(self):
        analysis = {
            "sections": [
                {"start": 0.0, "duration": 20.0, "loudness": -18.0, "confidence": 0.5},
                {"start": 45.0, "duration": 25.0, "loudness": -8.0, "confidence": 0.9},
                {"start": 90.0, "duration": 20.0, "loudness": -12.0, "confidence": 0.7},
            ]
        }
        seg = ms.pick_segment(120.0, 30.0, analysis=analysis)
        self.assertGreaterEqual(seg.start_s, 40.0)
        self.assertLessEqual(seg.start_s, 50.0)
        self.assertTrue(seg.reason)

    def test_suggest_without_spotify_returns_error(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("SPOTIFY_CLIENT_ID", None)
            os.environ.pop("SPOTIFY_CLIENT_SECRET", None)
            os.environ.pop("MUSIC_ALLOW_DEMO_FALLBACK", None)
            result = ms.suggest_music(["pop"], duration_s=30.0)
        self.assertIn("error", result)
        self.assertTrue(result.get("requires_spotify"))

    def test_suggest_demo_fallback_labeled(self):
        with patch.dict(os.environ, {"MUSIC_ALLOW_DEMO_FALLBACK": "1"}, clear=False):
            os.environ.pop("SPOTIFY_CLIENT_ID", None)
            os.environ.pop("SPOTIFY_CLIENT_SECRET", None)
            result = ms.suggest_music(["trap"], duration_s=20.0, allow_demo_fallback=True)
        self.assertTrue(result.get("ok"))
        self.assertEqual(result.get("source"), "curated")
        self.assertIn("demo", (result.get("source_label") or "").lower())

    @patch("music_selection.spotify_access_status", return_value={"configured": True, "ready": True})
    @patch("music_selection._spotify_configured", return_value=True)
    @patch("music_selection._spotify_search_tracks")
    @patch("music_selection._spotify_viral_tracks")
    @patch("music_selection._spotify_recommend")
    @patch("music_selection._lastfm_trending")
    @patch("music_selection._spotify_audio_features")
    @patch("music_selection._spotify_audio_analysis")
    def test_suggest_spotify_path(
        self,
        mock_analysis,
        mock_features,
        mock_lastfm,
        mock_recommend,
        mock_viral,
        mock_search,
        _mock_cfg,
        _mock_status,
    ):
        mock_search.return_value = [{
            "id": "spotify_abc",
            "spotify_id": "abc",
            "genres": ["pop"],
            "title": "Search Hit",
            "artist": "Artist",
            "popularity": 90,
            "duration_s": 200.0,
            "preview_url": "https://example.com/preview.mp3",
            "external_url": "https://open.spotify.com/track/abc",
            "source": "spotify",
            "source_detail": "spotify_track_search",
            "local_file": None,
        }]
        mock_viral.return_value = []
        mock_recommend.return_value = []
        mock_lastfm.return_value = []
        mock_features.return_value = {
            "abc": {
                "energy": 0.85,
                "valence": 0.7,
                "danceability": 0.8,
                "tempo": 128.0,
            }
        }
        mock_analysis.return_value = {
            "sections": [
                {"start": 50.0, "duration": 30.0, "loudness": -7.0, "confidence": 0.95},
            ]
        }

        result = ms.suggest_music(
            ["pop"],
            duration_s=30.0,
            vibe={"mood": "hype", "hook_text": "you won't believe this"},
        )
        self.assertTrue(result.get("ok"))
        self.assertEqual(result.get("source"), "spotify")
        self.assertEqual(result["track"]["title"], "Search Hit")
        self.assertIn("segment_reason", result)
        self.assertIsNotNone(result.get("vibe_match_score"))
        mock_search.assert_called()

    @patch("music_selection.spotify_access_status", return_value={"configured": True, "ready": False})
    @patch("music_selection._spotify_configured", return_value=True)
    @patch("music_selection._spotify_search_tracks", return_value=[])
    @patch("music_selection._spotify_viral_tracks", return_value=[])
    @patch("music_selection._spotify_recommend", return_value=[])
    @patch("music_selection._lastfm_trending", return_value=[])
    @patch("music_selection._itunes_search_tracks")
    def test_suggest_itunes_fallback_when_spotify_empty(
        self, mock_itunes, *_mocks,
    ):
        mock_itunes.return_value = [{
            "id": "itunes_1",
            "itunes_id": 1,
            "genres": ["house"],
            "title": "House Track",
            "artist": "DJ",
            "popularity": 65,
            "duration_s": 180.0,
            "preview_url": "https://example.com/itunes.mp3",
            "source": "itunes",
            "source_detail": "itunes_search",
        }]
        result = ms.suggest_music(["house"], duration_s=20.0)
        self.assertTrue(result.get("ok"))
        self.assertEqual(result.get("source"), "itunes")

    @patch("music_selection._itunes_preview_for_track")
    @patch("music_full_track.resolve_full_track_for_selection")
    @patch("music_full_track.youtube_full_enabled", return_value=True)
    @patch("music_selection.spotify_access_status", return_value={"configured": True, "ready": True})
    @patch("music_selection._spotify_configured", return_value=True)
    @patch("music_selection._spotify_search_tracks")
    @patch("music_selection._spotify_viral_tracks")
    @patch("music_selection._spotify_recommend")
    @patch("music_selection._lastfm_trending")
    @patch("music_selection._spotify_audio_features")
    @patch("music_selection._spotify_audio_analysis")
    def test_spotify_no_preview_falls_back_to_itunes_after_youtube_fail(
        self,
        mock_analysis,
        mock_features,
        mock_lastfm,
        mock_recommend,
        mock_viral,
        mock_search,
        _mock_cfg,
        _mock_status,
        _yt_on,
        mock_resolve_full,
        mock_itunes_preview,
    ):
        mock_search.return_value = [{
            "id": "spotify_xyz",
            "spotify_id": "xyz",
            "genres": ["pop"],
            "title": "Espresso",
            "artist": "Sabrina Carpenter",
            "popularity": 95,
            "duration_s": 195.0,
            "preview_url": "",
            "external_url": "https://open.spotify.com/track/xyz",
            "source": "spotify",
            "source_detail": "spotify_track_search",
            "local_file": None,
        }]
        mock_viral.return_value = []
        mock_recommend.return_value = []
        mock_lastfm.return_value = []
        mock_features.return_value = {}
        mock_analysis.return_value = None
        mock_resolve_full.return_value = {
            "ok": False,
            "error": "ERROR: [youtube] Sign in to confirm you're not a bot",
        }
        mock_itunes_preview.return_value = {
            "id": "itunes_99",
            "itunes_id": 99,
            "genres": ["pop"],
            "title": "Espresso",
            "artist": "Sabrina Carpenter",
            "preview_url": "https://example.com/itunes.mp3",
            "duration_s": 195.0,
            "source": "itunes",
            "source_detail": "itunes_track_match",
        }

        result = ms.suggest_music(["pop"], duration_s=30.0)
        self.assertTrue(result.get("ok"))
        self.assertEqual(result["track"]["preview_url"], "https://example.com/itunes.mp3")
        self.assertIn("iTunes 30s preview", result.get("mux_note") or "")
        mock_itunes_preview.assert_called_once()

    def test_spotify_access_status_unconfigured(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("SPOTIFY_CLIENT_ID", None)
            os.environ.pop("SPOTIFY_CLIENT_SECRET", None)
            status = ms.spotify_access_status(probe=False)
        self.assertFalse(status.get("configured"))


class TestMusicPipeline(unittest.TestCase):
    @patch("music.download_spotify_preview")
    @patch("music.extract_segment")
    def test_pick_track_from_config_spotify_preview(self, mock_extract, mock_dl):
        import tempfile
        import music as music_mod

        with tempfile.TemporaryDirectory() as tmp:
            preview = __import__("pathlib").Path(tmp) / "preview.mp3"
            preview.write_bytes(b"fake")
            mock_dl.return_value = preview
            seg_out = __import__("pathlib").Path(tmp) / "seg.m4a"
            mock_extract.return_value = seg_out

            cfg = {
                "music_selection": {
                    "source": "spotify",
                    "track_id": "spotify_abc",
                    "spotify_id": "abc",
                    "preview_url": "https://example.com/preview.mp3",
                    "segment": {"start_s": 45.0, "duration_s": 30.0},
                }
            }
            path = music_mod.pick_track_from_config(cfg)
            self.assertIsNotNone(path)
            mock_dl.assert_called_once()
            mock_extract.assert_called_once()


if __name__ == "__main__":
    unittest.main()
