# Infinite UGC - AI Hood Cartoon Video Pipeline

One-click pipeline that generates viral 35-45 second AI drama videos for TikTok/Reels/Shorts.
Characters talk with native lip sync, no separate voiceover needed. ~$3.77 per episode.

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Install ffmpeg (required for video assembly)
#    Windows: choco install ffmpeg  OR  download from https://ffmpeg.org
#    Mac: brew install ffmpeg

# 3. Set up API keys
cp .env.example .env
#    Edit .env with your keys (see below)

# 4. Set up characters (first time only)
python _setup_hood_chars.py

# 5. Start the server
python server.py
#    Opens on http://127.0.0.1:5055
```

## API Keys Needed

| Key | Where to Get | Required? |
|-----|-------------|-----------|
| `REPLICATE_API_TOKEN` | https://replicate.com/account/api-tokens | YES |
| `ELEVENLABS_API_KEY` | https://elevenlabs.io/settings/api-keys | YES |
| `OPENAI_API_KEY` | https://platform.openai.com/api-keys | Optional (uses templates if missing) |

---

## How It Works

### Generate an Episode (API)

```bash
curl -X POST http://127.0.0.1:5055/api/generate_script \
  -H "Content-Type: application/json" \
  -d '{"concept": "Shrek catches Fiona texting Donkey at 2am",
       "characters": ["Hood Shrek", "Hood Donkey"],
       "auto_generate": true}'
```

Or use the Web UI at `http://127.0.0.1:5055`.

### What Happens Under the Hood

1. **SCRIPT** — LLM (or template fallback) generates 8-scene storyboard with dialogue
2. **IMAGE** — Flux Kontext generates a start-frame image per scene (9:16, 3D Pixar style)
3. **VIDEO** — Kling 3.0 animates each image with native audio + lip sync (5s per clip)
4. **TRIM** — Dead space (silence) trimmed from start of each clip
5. **STITCH** — All clips concatenated into one video
6. **SUBTITLES** — TikTok-style bouncing word-by-word captions (via Whisper)
7. **SFX** — Shutter sound between cuts + riser before climax
8. **MUSIC** — Background music bed mixed at low volume

### Episode Structure (8 beats, 35-45s)

| Beat | Time | Purpose |
|------|------|---------|
| HOOK | 0-5s | Drop viewer MID-CRISIS, no setup |
| CONTEXT | 5-10s | One line explains the situation |
| ESCALATION | 10-15s | Stakes get higher |
| REACTION | 15-20s | Emotional response |
| TWIST | 20-25s | Unexpected turn |
| CONFRONTATION | 25-30s | Direct face-to-face |
| PEAK | 30-40s | Biggest emotional moment |
| CLIFFHANGER | 40-45s | Cut mid-sentence — demands Part 2 |

---

## Cost Per Episode

| Item | Cost |
|------|------|
| 8 Flux images | $0.32 |
| Kling 3.0 video (~35s) | $3.45 |
| Subtitles / SFX / Music | $0.00 |
| **Total** | **~$3.77** |

---

## Core Files

```
infinite-ugc/
  server.py              # Flask API + Web UI (port 5055)
  pipeline.py            # Video generation pipeline (hybrid mode)
  script_generator.py    # LLM + template-based script generation
  database.py            # SQLite DB for episodes + characters
  subtitles.py           # TikTok-style ASS subtitle generation
  music.py               # Background music mixing
  .env                   # API keys (DO NOT SHARE)
  .env.example           # Template for API keys
  data/
    studio.db            # Episode database
    characters/          # Character reference images
    output/              # Generated episodes (ep001/, ep002/, etc.)
  music_library/
    sfx/                 # SFX assets (shutter.mp3, riser.mp3)
    *.mp3                # Background music tracks
  templates/index.html   # Web UI
  static/app.js          # Frontend JS
  _setup_hood_chars.py   # Character setup script (run once)
```

---

## Characters (Hood Series)

Pre-loaded characters with reference images and detailed appearance descriptions:
- Hood Shrek, Hood Fiona, Hood Donkey, Hood Puss in Boots
- Hood SpongeBob, Hood Patrick, Hood Squidward, Hood Sandy
- Hood Peter Griffin, Hood Stewie, Hood Mr Garrison
- Hood Grinch, Hood Goku, and more

Run `python _setup_hood_chars.py` to set them up.

---

## Viral Content Rules

- **Relationship drama ONLY** — cheating, betrayal, revenge, love triangles
- **Hood slang, punchy dialogue** — every line could be a TikTok comment
- **BRIGHT colorful scenes** — bright = more views
- **Same characters across episodes** — builds brand recognition
- **40-50s pre-monetization** → 1min+ after hitting 10K followers
