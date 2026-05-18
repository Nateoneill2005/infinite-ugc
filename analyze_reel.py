"""Reel Analyzer — downloads Instagram reels and produces a full breakdown.

For each reel:
  1. Downloads video via yt-dlp
  2. Extracts metadata (duration, resolution, fps)
  3. Detects scene changes via ffmpeg scene filter
  4. Extracts keyframes at each scene cut
  5. Transcribes audio with word-level timestamps (faster-whisper)
  6. Outputs a structured report: timeline, scene durations, transcript

Usage:
  python analyze_reel.py <url1> [url2] [url3] ...
  python analyze_reel.py --all   (runs the 3 reference reels)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

WORK_DIR = Path(__file__).parent / "data" / "reel_analysis"
WORK_DIR.mkdir(parents=True, exist_ok=True)

REFERENCE_REELS = [
    "https://www.instagram.com/reels/DXyc4StTzKs/",
    "https://www.instagram.com/reels/DXzO-vADCZS/",
    "https://www.instagram.com/reels/DWn2n_1iEPa/",
]

SCENE_THRESHOLD = 0.30  # ffmpeg scene detection threshold (0-1, lower = more sensitive)


def download_reel(url: str, out_dir: Path) -> Path | None:
    """Download reel via yt-dlp. Returns path to mp4 or None."""
    out_dir.mkdir(parents=True, exist_ok=True)
    out_template = str(out_dir / "%(id)s.%(ext)s")
    try:
        result = subprocess.run(
            [
                sys.executable, "-m", "yt_dlp",
                "--no-warnings",
                "-f", "best[ext=mp4]/best",
                "-o", out_template,
                "--no-playlist",
                url,
            ],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            print(f"  [yt-dlp ERROR] {result.stderr[:300]}")
            return None
        # Find the downloaded file
        mp4s = sorted(out_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        if mp4s:
            return mp4s[0]
        # Try any video file
        vids = sorted(out_dir.glob("*.*"), key=lambda p: p.stat().st_mtime, reverse=True)
        return vids[0] if vids else None
    except Exception as e:
        print(f"  [download ERROR] {e}")
        return None


def get_video_metadata(video_path: Path) -> dict:
    """Use ffprobe to get duration, resolution, fps."""
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_format", "-show_streams", str(video_path),
            ],
            capture_output=True, text=True, timeout=30,
        )
        data = json.loads(result.stdout)
        video_stream = next(
            (s for s in data.get("streams", []) if s["codec_type"] == "video"), {})
        audio_stream = next(
            (s for s in data.get("streams", []) if s["codec_type"] == "audio"), {})

        fps_str = video_stream.get("r_frame_rate", "30/1")
        num, den = fps_str.split("/")
        fps = round(int(num) / max(int(den), 1), 2)

        return {
            "duration": float(data.get("format", {}).get("duration", 0)),
            "width": int(video_stream.get("width", 0)),
            "height": int(video_stream.get("height", 0)),
            "fps": fps,
            "video_codec": video_stream.get("codec_name", "?"),
            "audio_codec": audio_stream.get("codec_name", "?"),
            "aspect_ratio": f"{video_stream.get('width', 0)}:{video_stream.get('height', 0)}",
            "filesize_mb": round(video_path.stat().st_size / 1_048_576, 2),
        }
    except Exception as e:
        print(f"  [ffprobe ERROR] {e}")
        return {}


def detect_scene_changes(video_path: Path, threshold: float = SCENE_THRESHOLD) -> list[float]:
    """Detect scene cuts using ffmpeg's scene filter. Returns timestamps."""
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-i", str(video_path),
                "-vf", f"select='gt(scene,{threshold})',showinfo",
                "-vsync", "vfr", "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=60,
        )
        # Parse showinfo output for timestamps
        import re
        timestamps = []
        for line in result.stderr.split("\n"):
            m = re.search(r"pts_time:(\d+\.?\d*)", line)
            if m:
                timestamps.append(float(m.group(1)))
        return sorted(set(timestamps))
    except Exception as e:
        print(f"  [scene detect ERROR] {e}")
        return []


def extract_keyframes(video_path: Path, timestamps: list[float],
                      out_dir: Path) -> list[Path]:
    """Extract a frame at each scene-change timestamp."""
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    # Always extract first frame
    all_ts = [0.0] + timestamps
    for i, ts in enumerate(all_ts):
        out_path = out_dir / f"scene_{i:02d}_{ts:.2f}s.png"
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-ss", str(ts), "-i", str(video_path),
                    "-frames:v", "1", "-q:v", "2", str(out_path),
                ],
                check=True, capture_output=True, timeout=30,
            )
            if out_path.exists() and out_path.stat().st_size > 1000:
                frames.append(out_path)
        except Exception:
            pass
    return frames


def transcribe_audio(video_path: Path) -> list[dict]:
    """Extract audio and transcribe with word-level timestamps."""
    audio_path = video_path.parent / f"{video_path.stem}_audio.wav"
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-i", str(video_path),
                "-vn", "-ac", "1", "-ar", "16000", str(audio_path),
            ],
            check=True, capture_output=True, timeout=30,
        )
    except Exception as e:
        print(f"  [audio extract ERROR] {e}")
        return []

    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, info = model.transcribe(
            str(audio_path), word_timestamps=True, beam_size=3)

        words = []
        for seg in segments:
            for w in (seg.words or []):
                words.append({
                    "word": w.word.strip(),
                    "start": round(w.start, 3),
                    "end": round(w.end, 3),
                })
        return words
    except Exception as e:
        print(f"  [transcribe ERROR] {e}")
        return []


def build_scene_timeline(duration: float, scene_cuts: list[float]) -> list[dict]:
    """Build scene timeline from cut timestamps."""
    boundaries = [0.0] + scene_cuts + [duration]
    scenes = []
    for i in range(len(boundaries) - 1):
        start = boundaries[i]
        end = boundaries[i + 1]
        scenes.append({
            "scene": i + 1,
            "start": round(start, 2),
            "end": round(end, 2),
            "duration": round(end - start, 2),
        })
    return scenes


def assign_words_to_scenes(words: list[dict], scenes: list[dict]) -> list[dict]:
    """Assign transcribed words to their respective scenes."""
    for scene in scenes:
        scene_words = [
            w for w in words
            if w["start"] >= scene["start"] and w["start"] < scene["end"]
        ]
        scene["transcript"] = " ".join(w["word"] for w in scene_words)
        scene["word_count"] = len(scene_words)
    return scenes


def analyze_reel(url: str, index: int = 0) -> dict:
    """Full analysis of a single reel."""
    print(f"\n{'='*60}")
    print(f"REEL {index + 1}: {url}")
    print(f"{'='*60}")

    reel_dir = WORK_DIR / f"reel_{index + 1:02d}"
    reel_dir.mkdir(parents=True, exist_ok=True)

    # 1. Download
    print("  [1/5] Downloading...")
    video_path = download_reel(url, reel_dir)
    if not video_path:
        print("  FAILED: Could not download reel")
        return {"url": url, "error": "download_failed"}

    print(f"  Downloaded: {video_path.name} ({video_path.stat().st_size / 1_048_576:.1f} MB)")

    # 2. Metadata
    print("  [2/5] Extracting metadata...")
    meta = get_video_metadata(video_path)
    print(f"  Duration: {meta.get('duration', 0):.1f}s | {meta.get('width')}x{meta.get('height')} | {meta.get('fps')} fps")

    # 3. Scene detection
    print("  [3/5] Detecting scene changes...")
    scene_cuts = detect_scene_changes(video_path)
    print(f"  Found {len(scene_cuts)} scene cuts → {len(scene_cuts) + 1} scenes")

    # 4. Extract keyframes
    print("  [4/5] Extracting keyframes...")
    frames_dir = reel_dir / "frames"
    frames = extract_keyframes(video_path, scene_cuts, frames_dir)
    print(f"  Extracted {len(frames)} keyframes")

    # 5. Transcribe
    print("  [5/5] Transcribing audio...")
    words = transcribe_audio(video_path)
    print(f"  Transcribed {len(words)} words")

    # Build analysis
    scene_timeline = build_scene_timeline(meta.get("duration", 0), scene_cuts)
    scene_timeline = assign_words_to_scenes(words, scene_timeline)

    full_transcript = " ".join(w["word"] for w in words)

    report = {
        "url": url,
        "video_file": str(video_path),
        "metadata": meta,
        "scene_cuts": scene_cuts,
        "num_scenes": len(scene_cuts) + 1,
        "scenes": scene_timeline,
        "full_transcript": full_transcript,
        "word_count": len(words),
        "words_per_second": round(len(words) / max(meta.get("duration", 1), 1), 2),
        "keyframes": [str(f) for f in frames],
    }

    # Save report
    report_path = reel_dir / "analysis.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    # Print summary
    print(f"\n  {'─'*50}")
    print(f"  SUMMARY:")
    print(f"  Duration: {meta.get('duration', 0):.1f}s")
    print(f"  Resolution: {meta.get('width')}x{meta.get('height')} ({meta.get('aspect_ratio')})")
    print(f"  Scenes: {len(scene_timeline)}")
    print(f"  Words: {len(words)} ({report['words_per_second']} wps)")
    print(f"  Transcript: \"{full_transcript[:200]}\"")
    print(f"\n  SCENE BREAKDOWN:")
    for sc in scene_timeline:
        print(f"    Scene {sc['scene']}: {sc['start']:.1f}s → {sc['end']:.1f}s ({sc['duration']:.1f}s) "
              f"| \"{sc['transcript'][:60]}\"")
    print(f"  {'─'*50}")

    return report


def main():
    urls = sys.argv[1:]
    if not urls or urls == ["--all"]:
        urls = REFERENCE_REELS

    print("╔══════════════════════════════════════════════════════════╗")
    print("║          DRAMA STUDIO — REEL ANALYZER                   ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"Analyzing {len(urls)} reel(s)...")
    print(f"Output: {WORK_DIR}")

    reports = []
    for i, url in enumerate(urls):
        report = analyze_reel(url, i)
        reports.append(report)

    # Cross-reel comparison
    if len(reports) > 1:
        print(f"\n{'='*60}")
        print("CROSS-REEL COMPARISON")
        print(f"{'='*60}")
        for r in reports:
            if "error" in r:
                print(f"  {r['url']}: ERROR - {r['error']}")
                continue
            m = r["metadata"]
            print(f"  Reel: {m.get('duration', 0):.0f}s | {r['num_scenes']} scenes | "
                  f"{r['word_count']} words | {r['words_per_second']} wps | "
                  f"{m.get('width')}x{m.get('height')}")

        # Average metrics
        valid = [r for r in reports if "error" not in r]
        if valid:
            avg_dur = sum(r["metadata"]["duration"] for r in valid) / len(valid)
            avg_scenes = sum(r["num_scenes"] for r in valid) / len(valid)
            avg_wps = sum(r["words_per_second"] for r in valid) / len(valid)
            avg_scene_dur = avg_dur / avg_scenes if avg_scenes else 0
            print(f"\n  AVERAGES:")
            print(f"    Duration: {avg_dur:.1f}s")
            print(f"    Scenes: {avg_scenes:.1f}")
            print(f"    Avg scene duration: {avg_scene_dur:.1f}s")
            print(f"    Words per second: {avg_wps:.1f}")
            print(f"    Aspect ratios: {set(r['metadata'].get('aspect_ratio', '?') for r in valid)}")

    # Save combined report
    combined_path = WORK_DIR / "combined_analysis.json"
    combined_path.write_text(json.dumps(reports, indent=2), encoding="utf-8")
    print(f"\nFull analysis saved to: {combined_path}")


if __name__ == "__main__":
    main()
