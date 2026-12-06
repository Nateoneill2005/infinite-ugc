"""Diagnose caption pipeline outcome for recent UGC episodes."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))

import psycopg2

EPISODES = [17, 18, 19, 20]


def ffprobe_audio(url: str) -> dict:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "stream=codec_type,codec_name,duration",
        "-of", "json",
        url,
    ]
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True)
        data = json.loads(out)
    except subprocess.CalledProcessError as e:
        return {"error": (e.output or str(e))[:300]}
    streams = data.get("streams") or []
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    video = [s for s in streams if s.get("codec_type") == "video"]
    return {
        "audio_streams": len(audio),
        "video_streams": len(video),
        "audio_codec": audio[0].get("codec_name") if audio else None,
        "duration_s": float(audio[0].get("duration") or 0) if audio else 0,
        "has_audio": bool(audio),
    }


def volumedetect(url: str, seconds: float = 45) -> dict:
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "info",
        "-i", url,
        "-t", str(seconds),
        "-af", "volumedetect",
        "-f", "null", "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
        text = proc.stderr
    except FileNotFoundError:
        return {"error": "ffmpeg not found"}
    out = {}
    for line in text.splitlines():
        if "mean_volume:" in line:
            out["mean_volume_db"] = line.split("mean_volume:")[-1].strip()
        if "max_volume:" in line:
            out["max_volume_db"] = line.split("max_volume:")[-1].strip()
    return out


def list_supabase_episode_files(base: str, eid: int) -> list[str]:
    """List objects under episodes/{id}/ via public listing if available."""
    import urllib.request
    prefix = f"{base.rstrip('/')}/episodes/{eid}/"
    # Supabase public bucket: try common artifact names
    names = [
        "stitched.mp4",
        "stitched_portrait.mp4",
        "final_captioned.mp4",
        "final.mp4",
        "caption_source.mp3",
        "subs_word.ass",
    ]
    found = []
    for name in names:
        url = prefix + name
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 200:
                    found.append(f"{name} ({resp.headers.get('Content-Length', '?')} bytes)")
        except Exception:
            pass
    return found


def main() -> None:
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = conn.cursor()
    supabase_base = (
        os.environ.get("SUPABASE_URL", "").rstrip("/")
        + "/storage/v1/object/public/output"
    )

    for eid in EPISODES:
        cur.execute(
            "SELECT title, status, config_json, output_path, created_at FROM episodes WHERE id=%s",
            (eid,),
        )
        row = cur.fetchone()
        if not row:
            print(f"Episode {eid}: not found")
            continue
        title, status, cfg_raw, output_path, created = row
        cfg = cfg_raw if isinstance(cfg_raw, dict) else json.loads(cfg_raw or "{}")
        out_file = (output_path or "").split("/")[-1]
        print("=" * 72)
        print(f"Episode {eid} | {status} | created {created}")
        print(f"Title: {(title or '')[:70]}")
        print(f"Output: {out_file}")
        print(f"num_sections: {cfg.get('num_sections')} | video_model: {cfg.get('video_model')}")
        print(f"music_mux_applied: {cfg.get('music_mux_applied', '—')}")

        if out_file == "stitched_portrait.mp4":
            print("Caption outcome: SKIPPED - raw portrait is the delivered file")
        elif out_file == "final_captioned.mp4":
            print("Caption outcome: BURNED - final_captioned delivered")
        elif out_file == "final.mp4":
            print("Caption outcome: BURNED + music muxed to final.mp4")
        else:
            print(f"Caption outcome: unknown ({out_file})")

        plan = cfg.get("ugc_plan") or {}
        sections = plan.get("sections") or []
        if sections:
            print(f"Plan sections: {len(sections)}")
            for i, sec in enumerate(sections[:6]):
                script = (sec.get("script") or "")[:80].replace("\n", " ")
                dur = sec.get("duration_s")
                print(f"  [{i+1}] {dur}s script: {script!r}")
        else:
            scenes = cfg.get("scenes") or []
            print(f"No ugc_plan in config; scenes: {len(scenes)}")

        if output_path:
            print("\nFFprobe (delivered file):")
            print(json.dumps(ffprobe_audio(output_path), indent=2))
            print("Volume (first 45s):")
            print(json.dumps(volumedetect(output_path), indent=2))

        if supabase_base:
            print("\nSupabase artifacts:")
            for item in list_supabase_episode_files(supabase_base, eid):
                print(f"  + {item}")
            if out_file == "stitched_portrait.mp4":
                cap_url = f"{supabase_base}/episodes/{eid}/final_captioned.mp4"
                print(f"  final_captioned exists: ", end="")
                try:
                    import urllib.request
                    urllib.request.urlopen(
                        urllib.request.Request(cap_url, method="HEAD"), timeout=10,
                    )
                    print("YES (unexpected)")
                except Exception:
                    print("no — confirms caption step never produced output")

        print()

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
