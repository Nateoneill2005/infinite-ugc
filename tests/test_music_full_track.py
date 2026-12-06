"""Unit tests for YouTube full-track download helpers."""
from __future__ import annotations

import unittest

import music_full_track as mft


class TestMusicFullTrack(unittest.TestCase):
    def test_build_youtube_search_queries_dedupes(self):
        queries = mft.build_youtube_search_queries("Drake", "God's Plan (feat. X)")
        self.assertTrue(queries)
        self.assertIn("official audio", queries[0].lower())
        self.assertEqual(len(queries), len(set(q.lower() for q in queries)))

    def test_clean_title_strips_feat(self):
        self.assertEqual(
            mft._clean_title("Song Title (feat. Artist B)"),
            "Song Title",
        )

    def test_duration_matches_within_tolerance(self):
        self.assertTrue(mft._duration_matches(210.0, 205.0))
        self.assertFalse(mft._duration_matches(210.0, 120.0))

    def test_search_youtube_query_primary(self):
        q = mft.search_youtube_query("Sabrina Carpenter", "Espresso")
        self.assertIn("Espresso", q)
        self.assertIn("official audio", q.lower())

    def test_proxy_billing_error_detected(self):
        self.assertTrue(mft._proxy_is_billing_error("Tunnel connection failed: 402 Payment Required"))

    def test_summarize_yt_dlp_error_strips_traceback_carets(self):
        raw = (
            "^^^^^^^^^^^^^^^\n"
            'File "/opt/venv/lib/python3.12/site-packages/yt_dlp/__init__.py", line 981, in _real_main\n'
            "ERROR: [youtube] Sign in to confirm you're not a bot\n"
        )
        msg = mft.summarize_yt_dlp_error(raw)
        self.assertIn("bot", msg.lower())
        self.assertNotIn("^", msg)

    def test_youtube_proxy_attempt_order_direct_first(self):
        with unittest.mock.patch.object(mft, "load_all_youtube_proxies", return_value=["http://a", "http://b"]):
            order = mft.youtube_proxy_attempt_order()
        self.assertEqual(order[0], None)
        self.assertEqual(len(order), 3)

    def test_resolve_impersonate_target_off_by_default(self):
        with unittest.mock.patch.object(mft, "YOUTUBE_IMPERSONATE", ""):
            self.assertIsNone(mft.resolve_impersonate_target())

    def test_resolve_impersonate_target_skips_unavailable(self):
        with unittest.mock.patch.object(mft, "YOUTUBE_IMPERSONATE", "chrome"), \
             unittest.mock.patch.object(mft, "list_available_impersonate_targets", return_value=[]):
            self.assertIsNone(mft.resolve_impersonate_target())

    def test_is_impersonate_error(self):
        self.assertTrue(mft._is_impersonate_error('Impersonate target "chrome" is not available'))

    def test_lookup_cached_full_track_miss(self):
        hit = mft.lookup_cached_full_track(
            artist="__pytest_missing__",
            title="__no_such_track__",
        )
        self.assertFalse(hit.get("ok"))

    def test_write_netscape_from_json(self):
        raw = [{
            "domain": ".youtube.com",
            "name": "TESTCOOKIE",
            "value": "abc123",
            "path": "/",
            "secure": True,
            "httpOnly": True,
            "expirationDate": 2000000000,
        }]
        from music import MUSIC_DIR
        out = MUSIC_DIR.parent / "data" / "_pytest_yt_cookies.txt"
        try:
            self.assertTrue(mft.write_netscape_cookies_from_json(raw, out))
            text = out.read_text(encoding="utf-8")
            self.assertIn("TESTCOOKIE", text)
            self.assertIn("abc123", text)
        finally:
            out.unlink(missing_ok=True)
        hit = mft.lookup_cached_full_track(
            artist="__pytest_missing__",
            title="__no_such_track__",
        )
        self.assertFalse(hit.get("ok"))

    def test_full_track_relative_path(self):
        from music import MUSIC_DIR

        sample = MUSIC_DIR / ".full_tracks" / "_pytest_abc.m4a"
        sample.parent.mkdir(parents=True, exist_ok=True)
        sample.write_bytes(b"\x00" * 64)
        try:
            rel = mft.full_track_relative_path(sample)
            self.assertEqual(rel, ".full_tracks/_pytest_abc.m4a")
        finally:
            sample.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
