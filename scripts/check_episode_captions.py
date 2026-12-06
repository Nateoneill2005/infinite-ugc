"""Inspect recent episode configs for caption-related flags."""
import json
import os
from pathlib import Path

for line in Path(".env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))

import psycopg2

conn = psycopg2.connect(os.environ["DATABASE_URL"])
cur = conn.cursor()
cur.execute(
    """
    SELECT id, title, status, config_json, output_path, created_at
    FROM episodes
    WHERE id >= 15
    ORDER BY id DESC
    LIMIT 10
    """
)
keys = (
    "auto_edit",
    "burn_subtitles",
    "captions_burned",
    "ugc_studio_build",
    "use_native_audio",
    "build_error",
    "music_mux_applied",
    "music_mux_note",
    "raw_preview_relpath",
    "music_selection",
)
for eid, title, status, cfg_raw, output_path, created in cur.fetchall():
    cfg = cfg_raw if isinstance(cfg_raw, dict) else json.loads(cfg_raw or "{}")
    print(f"--- Episode {eid} | {(title or '')[:55]} | {status} | {created}")
    for k in keys:
        if k in cfg:
            print(f"  {k}: {cfg[k]}")
    print(f"  num_sections: {cfg.get('num_sections')}")
    print(f"  video_model: {cfg.get('video_model')}")
    out_name = (output_path or "").split("/")[-1] if output_path else ""
    if out_name == "stitched_portrait.mp4":
        caption_status = "SKIPPED (raw portrait uploaded — Whisper found no speech or caption step failed)"
    elif out_name == "final_captioned.mp4":
        caption_status = "BURNED (final_captioned uploaded)"
    elif out_name == "final.mp4":
        caption_status = "BURNED + music muxed to final.mp4"
    else:
        caption_status = f"unknown artifact: {out_name}"
    print(f"  output_path: {output_path}")
    print(f"  caption_status: {caption_status}")
    print()

cur.close()
conn.close()
