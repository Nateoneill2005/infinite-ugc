"""Unit tests for adaptive music volume analysis."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import music_volume_analyzer as mva


class TestMusicVolumeScoring(unittest.TestCase):
    def test_loud_dialogue_low_volume(self):
        vol, reason, speech = mva._score_volume(
            has_audio=True,
            integrated_lufs=-16.0,
            loudness_range_lu=8.0,
            mean_volume_db=-18.0,
            max_volume_db=-8.0,
            duration_s=30.0,
        )
        self.assertTrue(speech)
        self.assertLessEqual(vol, 0.15)
        self.assertIn("speech", reason.lower())

    def test_silent_high_volume(self):
        vol, reason, speech = mva._score_volume(
            has_audio=True,
            integrated_lufs=-38.0,
            loudness_range_lu=4.0,
            mean_volume_db=-40.0,
            max_volume_db=-20.0,
            duration_s=30.0,
        )
        self.assertFalse(speech)
        self.assertGreaterEqual(vol, 0.30)
        self.assertIn("silent", reason.lower())

    def test_no_audio_track(self):
        vol, reason, speech = mva._score_volume(
            has_audio=False,
            integrated_lufs=None,
            loudness_range_lu=None,
            mean_volume_db=None,
            max_volume_db=None,
            duration_s=15.0,
        )
        self.assertFalse(speech)
        self.assertGreaterEqual(vol, 0.35)

    def test_short_clip_boost(self):
        vol_quiet, _, _ = mva._score_volume(
            has_audio=True,
            integrated_lufs=-30.0,
            loudness_range_lu=6.0,
            mean_volume_db=None,
            max_volume_db=None,
            duration_s=8.0,
        )
        vol_long, _, _ = mva._score_volume(
            has_audio=True,
            integrated_lufs=-30.0,
            loudness_range_lu=6.0,
            mean_volume_db=None,
            max_volume_db=None,
            duration_s=60.0,
        )
        self.assertGreater(vol_quiet, vol_long)

    def test_clamp_bounds(self):
        self.assertEqual(mva._clamp_volume(0.05), 0.10)
        self.assertEqual(mva._clamp_volume(0.99), 0.45)


class TestAnalyzeVideoMocked(unittest.TestCase):
    def test_missing_file_returns_default(self):
        result = mva.analyze_video_for_music_volume("/nonexistent/video.mp4")
        self.assertFalse(result["ok"])
        self.assertEqual(result["recommended_volume"], 0.20)

    def test_analyze_with_mocked_ffmpeg(self):
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
            path = Path(tmp.name)
        try:
            path.write_bytes(b"\x00")
            with patch.object(mva, "_probe_has_audio", return_value=True), patch.object(
                mva, "_probe_duration", return_value=10.0,
            ), patch.object(
                mva, "_measure_ebur128",
                return_value={"integrated_lufs": -17.0, "loudness_range_lu": 9.0},
            ), patch.object(
                mva, "_measure_volumedetect",
                return_value={"mean_volume_db": -20.0, "max_volume_db": -5.0},
            ):
                result = mva.analyze_video_for_music_volume(path)
            self.assertTrue(result["ok"])
            self.assertLessEqual(result["recommended_volume"], 0.15)
            self.assertTrue(result["has_speech"])
        finally:
            path.unlink(missing_ok=True)


@unittest.skipUnless(
    subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode == 0,
    "ffmpeg not installed",
)
class TestSeedanceFixture(unittest.TestCase):
    def test_seedance_sample_if_present(self):
        root = Path(__file__).resolve().parents[1]
        video = root / "data" / "output" / "seedance_fast_single_test" / "seedance_20_fast_test.mp4"
        if not video.is_file():
            self.skipTest("seedance test video not present")
        result = mva.analyze_video_for_music_volume(video)
        self.assertTrue(result["ok"])
        self.assertGreaterEqual(result["recommended_volume"], mva.VOLUME_MIN)
        self.assertLessEqual(result["recommended_volume"], mva.VOLUME_MAX)
        if result.get("has_speech"):
            self.assertLessEqual(result["recommended_volume"], 0.15)


if __name__ == "__main__":
    unittest.main()
