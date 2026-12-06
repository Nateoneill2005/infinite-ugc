"""Pick house trending track + mux onto a sample video (video-aware vibe matching)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ENV = ROOT / ".env"
if ENV.exists():
    for line in ENV.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

VIDEO_IN = ROOT / "data" / "output" / "seedance_fast_single_test" / "seedance_20_fast_test.mp4"
OUT_DIR = ROOT / "data" / "output" / "music_house_test"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Previous bad pick (generic "house music" iTunes search + wrong manual vibe)
OLD_TRACK = {"title": "House Music (feat. Arctic Lake) [Edit]", "artist": "Boris Brejcha"}


def probe_duration(path: Path) -> float:
    r = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return max(5.0, min(60.0, float(r.stdout.strip() or 15)))


def main() -> int:
    if not VIDEO_IN.exists():
        print(f"Missing video: {VIDEO_IN}")
        return 1

    from music_selection import suggest_music
    from video_vibe_analyzer import analyze_video_for_music_vibe
    import music as music_mod

    dur = probe_duration(VIDEO_IN)
    print(f"Video: {VIDEO_IN.name} ({dur:.1f}s)")

    video_vibe = analyze_video_for_music_vibe(VIDEO_IN)
    print("Video vibe:", json.dumps(video_vibe, indent=2))

    result = suggest_music(
        ["house"],
        duration_s=dur,
        video_path=str(VIDEO_IN),
    )
    if result.get("error"):
        print("suggest error:", result["error"])
        if not os.environ.get("MUSIC_ALLOW_DEMO_FALLBACK"):
            os.environ["MUSIC_ALLOW_DEMO_FALLBACK"] = "1"
            print("Retrying with MUSIC_ALLOW_DEMO_FALLBACK=1 ...")
            result = suggest_music(
                ["house"],
                duration_s=dur,
                video_path=str(VIDEO_IN),
                allow_demo_fallback=True,
            )

    track = result.get("track") or {}
    print(f"\nOld track: {OLD_TRACK['title']} — {OLD_TRACK['artist']}")
    print(f"New track: {track.get('title')} — {track.get('artist')}")
    print(f"Vibe match reason: {result.get('vibe_match_reason', '')}")
    if result.get("genre_hint_warning"):
        print(f"Genre warning: {result['genre_hint_warning']}")

    meta_path = OUT_DIR / "selection.json"
    meta_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("Selection written:", meta_path)

    print(f"Source: {result.get('source')} | Segment: {result.get('segment_reason', '')[:80]}")
    print(f"Preview: {bool(track.get('preview_url'))}")

    from music_volume_analyzer import analyze_video_for_music_volume

    vol_analysis = analyze_video_for_music_volume(VIDEO_IN)
    print("Volume analysis:", json.dumps(vol_analysis, indent=2))

    result.setdefault("auto_volume", True)
    result["recommended_volume"] = vol_analysis.get("recommended_volume", 0.20)
    result["volume_reason"] = vol_analysis.get("reason")
    result["volume_analysis"] = vol_analysis

    config = {"music_selection": result}
    music_path = music_mod.pick_track_from_config(config)
    if not music_path or not music_path.exists():
        print("No music file resolved for mux.")
        return 1
    print("Music file:", music_path)

    eff_vol = music_mod.resolve_music_volume(config, VIDEO_IN, default=0.20)
    print(f"Mux music volume: {eff_vol:.0%} ({config['music_selection'].get('volume_reason', '')})")

    out = OUT_DIR / f"{VIDEO_IN.stem}_house_bgm.mp4"
    music_mod.mix_music_on_video(VIDEO_IN, music_path, out, music_volume=eff_vol)
    print("Output:", out)
    return 0 if out.exists() else 1


if __name__ == "__main__":
    raise SystemExit(main())
