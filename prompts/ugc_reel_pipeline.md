# [BRAND] UGC Reel Pipeline — Full Stack & Automation Guide

End-to-end pipeline for producing the iMessage-style [BRAND] reveal Reels at scale.
Reference output: `videos/imessage_samples/reel_final.mp4`.

---

## 0. Final output spec

- **Format:** 9:16 vertical, 1080×1920, 30 fps, H.264, AAC stereo 44.1 kHz
- **Length:** ~28 s (4 s hook + 24 s iMessage chat reveal)
- **Three composited clips:** UGC selfie hook → animated iMessage UI → [BRAND] character video

---

## 1. Tech stack

| Layer | Tool | Version | Use |
|---|---|---|---|
| Scraping | Playwright (Python) | 1.x | Pull viral video URLs + view counts from TikTok profiles |
| Browser | Chrome (`channel="chrome"`) | system | H.264 playback inside Playwright (Chromium can't decode H.264 by default) |
| Video DL | yt-dlp | 2026.03.17 | Download source TikTok videos |
| Audio transcription | faster-whisper | latest | Word-level transcripts (verified [BRAND] dialogue) |
| OCR | easyocr | latest | On-screen caption extraction frame-by-frame |
| Frame & video ops | ffmpeg + ffprobe | 8.0.1 | Extract frames, scene-detect, drawtext, concat, overlay |
| Face swap (skipped — too low quality) | insightface + inswapper_128.onnx | latest | Optional, not used in final |
| AI hook video | Higgsfield (Kling 3.0 img2video) | web | Generate UGC selfie reaction clip from a face photo |
| AI character video | [BRAND] | web | Generate the dolphin/dobby/bear character monologue |
| Composition | ffmpeg | 8.0.1 | Overlay [BRAND] onto iMessage viewer rectangle |
| UI rendering | HTML + CSS + JS → Playwright `record_video` | n/a | Animate the iMessage chat / fullscreen viewer expand |

All Python deps are pip-installable. No GPU required for the rendering side; Whisper benefits from one if you scale.

---

## 2. Pipeline flow

```
TikTok scraper ──► viral video URLs + view counts
        │
        ▼
yt-dlp ──► raw .mp4 files
        │
        ▼
analyze_per_second.py ──► timeline.json (audio + per-second OCR + on-screen captions)
        │
        ▼  scripts compiled in docs/cantina_scripts.md
        │
        ▼
Higgsfield (Kling 3.0)  ◄──  prompt + face photo
        │
        ▼
hook.mp4   (4 s UGC selfie)
        │
        ▼
ffmpeg drawtext  ──►  hook_captioned.mp4   (text-overlay caption burned in)
        │
[BRAND]  ────►  [BRAND].mp4   (character voiceover ~22 s)
        │
        ▼
imessage.html + Playwright + ffmpeg overlay  ──►  sample_imessage.mp4
        │
        ▼
ffmpeg concat  ──►  reel_final.mp4
```

---

## 3. Per-step detail

### 3.1 Scrape viral videos

`scripts/scrape_tiktok_creators.py` (or live JS in Chrome MCP):
- Open `https://tiktok.com/@<creator>`
- Click "Popular" tab
- Scroll until lazy-load saturates
- For each `<a href="*/video/*">` walk parent for `[data-e2e=video-views]`
- Filter ≥ 400 K views

**Confirmed productive accounts:** `@buddychats`, `@bia.chats` (others have been deleted).

### 3.2 Download

```bash
python -m yt_dlp -a urls.txt -o "%(uploader)s_%(id)s.%(ext)s"
```

### 3.3 Analyze (verified script extraction)

`scripts/analyze_per_second.py` runs per video and produces a `<id>_analysis/timeline.json` with:
- Whisper word-level audio transcript (the ground-truth [BRAND] TTS dialogue)
- Per-second OCR of on-screen captions (creator hook overlay + [BRAND]'s auto-subtitles)

This caught what eyeball-OCR missed (e.g. real line: *"three tote bags, a dying plant, and emotional damage"*).

Compiled output → `docs/cantina_scripts.md`.

### 3.4 Generate the UGC hook in Higgsfield

**Tool:** Image-to-Video, Kling 3.0
**Start frame:** the selected face photo
**Length:** 4–5 s, 9:16
**Prompt template (Kling-3 detailed):**
```
Vertical 9:16 selfie shot on a front-facing iPhone, held at arm's length.
She looks straight into the lens, mouth opens slightly in disbelief, and
she blurts out "I'm dying — she just sent this." On the word "this", her
right hand sweeps up and presses flat against her mouth, fingers slightly
spread, as she breaks into a casual stifled laugh — shoulders bouncing
once, eyes squinting and going glassy, a tiny disbelieving head-shake.
Soft warm afternoon window light, slightly blurred bedroom interior
behind her with a framed picture on a beige wall. Natural handheld
micro-shake, candid amateur iPhone UGC quality, shallow front-camera
depth of field, ambient room tone, no music.
```
**Dialogue field (lip-sync slot):** the spoken hook line
**Negative:** `cinematic, studio lighting, professional, gimbal, smooth tracking, two people, crowd, 3d, cartoon, anime, makeup tutorial, perfect lighting, beauty filter, model pose`

### 3.5 Generate the [BRAND] character video

**Tool:** [BRAND] (web)
1. Pick a character (recurring viral picks: blue dolphin in princess dress, Dobby-style elf, Winnie-the-Pooh, muscular shark-demon)
2. Pick a setting that matches the script's vibe
3. Paste the **dialogue (sister voice-note register)** — sample below
4. Render → download MP4 (typically 720×1280, 22 s, AAC audio)

Sample dialogue used in `reel_final.mp4`:
> Ok I need you to stay calm. I joined a pyramid scheme, I have eight hundred and forty seven pairs of leggings in my car, I quit my job at the hospital, my apartment is gone, and I have a small horse named Kevin. I'm pulling into your driveway in ten minutes. Open the gate.

### 3.6 Burn the hook caption onto the UGC clip

Top-third caption in TikTok-default style (white Arial Bold + black 6 px stroke).

```bash
ffmpeg -y -i hook.mp4 \
  -vf "drawtext=fontfile='C\:/Windows/Fonts/arialbd.ttf':\
text='my sister just quit her job':fontsize=58:fontcolor=white:\
bordercolor=black:borderw=6:x=(w-text_w)/2:y=h*0.16,\
drawtext=fontfile='C\:/Windows/Fonts/arialbd.ttf':\
text='& sent THIS in the family chat':fontsize=58:fontcolor=white:\
bordercolor=black:borderw=6:x=(w-text_w)/2:y=h*0.16+78" \
  -c:v libx264 -pix_fmt yuv420p -crf 19 -c:a copy hook_captioned.mp4
```

### 3.7 Render the iMessage UI (chat + tap → fullscreen expand)

Located in `scripts/imessage_template/`:

| File | Purpose |
|---|---|
| `imessage.html` | Self-contained iMessage chat + fullscreen viewer with iPhone status bar (Dynamic Island, time pill, cellular/wifi SVGs, battery, home indicator) |
| `[BRAND].mp4` | The [BRAND]-generated character video (input — copied in by render) |
| `cantina_poster.jpg` | First frame of [BRAND], used as still placeholder while UI animates |
| `render.py` | Playwright headless Chrome `channel="chrome"` records UI → ffmpeg overlays [BRAND] + audio at the fullscreen rectangle |

Key timings (configurable in `render.py`):
- `TAP_MS = 1000`  — moment the simulated tap fires
- `EXPAND_MS = 450` — CSS expand animation
- `CANTINA_START = 1.45 s` — moment [BRAND] drops in fullscreen (TAP + EXPAND)

**Critical implementation note — sync:** Don't try to play the [BRAND] video inside the browser and capture it. Playwright's `record_video` captures hardware-decoded video unreliably. Instead:
1. Browser renders only the static UI (poster image as placeholder in the viewer)
2. ffmpeg `overlay` filter composites the actual [BRAND] video on top, scaled+cropped to fit the viewer rectangle (1080 × 1620 at y = 150)
3. Audio comes from the same [BRAND] source file — visual + audio are guaranteed bit-exact synced

```bash
python scripts/imessage_template/render.py
# → videos/imessage_samples/sample_imessage.mp4
```

### 3.8 Concat hook + iMessage

```bash
ffmpeg -y \
  -i hook_captioned.mp4 \
  -i sample_imessage.mp4 \
  -filter_complex "[0:v]scale=1080:1920,fps=30,setsar=1[v0];\
[1:v]scale=1080:1920,fps=30,setsar=1[v1];\
[0:a]aresample=44100,aformat=channel_layouts=stereo[a0];\
[1:a]aresample=44100,aformat=channel_layouts=stereo[a1];\
[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]" \
  -map "[v]" -map "[a]" \
  -c:v libx264 -pix_fmt yuv420p -crf 19 \
  -c:a aac -b:a 192k -movflags +faststart \
  reel_final.mp4
```

---

## 4. Folder layout

```
claude code/
├── docs/
│   ├── cantina_scripts.md            # verified per-video scripts + format rules
│   └── cantina_pipeline.md           # this file
├── scripts/
│   ├── analyze_per_second.py         # whisper + easyocr + ffmpeg per-video timeline
│   ├── faceswap_batch.py             # (legacy, abandoned approach)
│   └── imessage_template/
│       ├── imessage.html             # iPhone iMessage UI animation
│       ├── [BRAND].mp4               # current [BRAND] input
│       ├── cantina_poster.jpg        # poster frame for placeholder
│       ├── hook.mp4                  # current Higgsfield hook input
│       ├── hook_captioned.mp4        # caption burned-in
│       └── render.py                 # Playwright + ffmpeg compositor
└── videos/
    ├── cantina_faceswap_source/      # source TikTok downloads + per-video analysis
    ├── cantina_analysis/             # extracted frames per second
    └── imessage_samples/
        ├── sample_imessage.mp4       # iMessage segment only
        └── reel_final.mp4            # FINAL deliverable
```

---

## 5. Automation hooks (to scale)

To produce N videos per day:

1. **Script bank** — pull from `docs/cantina_scripts.md` + LLM-generated variants in the same register (sister voice-note style, specific weird detail dump, casual chaotic resolution)
2. **Hook bank** — generate K hook clips per face photo per week in Higgsfield, batched. Re-use across many scripts.
3. **[BRAND] queue** — [BRAND] has no official API. Either:
   - (a) Run the web UI through Playwright with a logged-in session, or
   - (b) Pay a virtual assistant to run the UI manually — it's the only step that's not headless-able
4. **Caption generator** — feed the chosen [BRAND] dialogue into an LLM prompted to "write a 6-word top-third hook caption matching the @bia.chats / @buddychats viral format". Always lowercase + 💀/😭 emoji.
5. **Trigger pipeline:** drop `hook.mp4`, `[BRAND].mp4`, `caption.txt` into a watch folder → `render.py` produces `reel_final.mp4` → upload via the IG Graph API or TikTok Content Posting API.

Practical bottleneck right now: [BRAND]'s rendering speed and rate limits. Plan the upstream queue around it.

---

## 6. Costs (rough, as of build)

| Item | Cost per output |
|---|---|
| Higgsfield Kling 3.0 (img2video, 5 s) | ~$0.30–0.60 / clip |
| [BRAND] | subscription (paid plan ~$25/mo, generous limits) |
| Compute (everything else) | local CPU, negligible |
| Whisper / OCR / ffmpeg | local, free |

Per-reel marginal cost ≈ Higgsfield credit + a [BRAND] render unit. ~$0.50–1.00 per finished reel at current pricing.

---

## 7. What was tried and abandoned

- **Face-swap on the original viral videos** (insightface + inswapper_128). Quality was unusable on mobile-captured UGC — face boundary artifacting, wrong skin tone match. Pivoted to fresh AI-generated hooks instead.
- **Playing [BRAND] video inside the page during Playwright recording.** Headless Chromium can't decode H.264 (need `channel="chrome"`), and even with Chrome, screencast captures hardware video unreliably and audio not at all. Solved by overlaying with ffmpeg post-capture.
- **`-itsoffset` audio mux with hardcoded delay.** Drift accumulated with browser play() latency. Solved by using one [BRAND] source file for both visual overlay and audio (one input, single offset, perfect sync).
