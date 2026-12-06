# [BRAND] 30-Second Reel — Full Production Guide

## Overview

This doc covers the complete pipeline for producing viral 30-second vertical reels for [BRAND].com in the ZackDFilms style: hyper-realistic 3D medical animation with a character, camera zooming into body parts, word-by-word captions, and AI voiceover.

---

## 1. STYLE REFERENCE

### ZackDFilms Style
- 3D animated character (clay-like, stylized, NOT Pixar — that gets content moderated)
- Camera starts on full character, then zooms INTO specific body parts
- Cross-section medical views showing internal organs, cells, tissue
- Alternates between character shots and medical cross-sections
- Glowing effects on targeted areas (orange/gold for active areas, teal background)
- Golden particle effects flowing through bloodstream
- Translucent body showing skeleton/organs
- Reference video: `IMG_6428.MP4` (ZackDFilms teeth/gums example)

### Visual Palette
- **Background:** Deep teal/dark medical
- **Active areas:** Glowing orange/gold
- **Particles:** Golden, flowing through body
- **Body:** Translucent, showing internal structures
- **Character:** Athletic male, grey t-shirt, hands positioned on target area

---

## 2. GROK VIDEO GENERATION

### Platform
- Grok Imagine: https://grok.com/imagine
- Mode: **Video**, **720p**, **10s**, **9:16** (vertical)

### Prompt Template (Avoid Content Moderation)
DO NOT use: "Pixar-style", "hyper-realistic human", or overly specific body descriptions.

DO use: "Stylized 3D animated", "clay-like 3D render", "medical animation style"

#### Reel 1 — General [BRAND] (Anti-aging)
```
Hyper-realistic 3D animated male character with short brown hair, athletic build, wearing grey t-shirt. Glowing blue brain visible through translucent skull, golden particles flowing down through body, skeleton and ribcage visible through translucent torso. Deep teal background with volumetric lighting. Clay-like 3D medical animation style.
```

#### Reel 2 — Fat Loss Angle
```
Stylized 3D animated male character, athletic build, grey t-shirt, standing with hands on stomach. Camera smoothly zooms into his midsection revealing cross-section of glowing orange belly fat cells beneath skin layers. Fat cells shrink and dissolve as golden energy particles flow through bloodstream. Translucent body showing internal organs. Deep teal medical background with volumetric lighting. Clay-like 3D hyper-realistic medical animation style.
```

### Extend Chain (10s → 30s)
Grok generates 10s max. To get 30s, use the **Extend** feature:

1. Generate base 10s clip
2. Click **More options** (three dots) → **Extend**
3. Select **+10s** → Click **Make video** (extends to 20s)
4. On the new post, repeat: **More options** → **Extend** → **+10s** → **Make video** (extends to 30s)
5. Download the final 30s clip

**CRITICAL:** Must use Extend (chains from previous clip), NOT generate separate clips.

### X AI API Equivalent
For automation via xAI API (Grok API):

```
Endpoint: https://api.x.ai/v1/images/generations (or video equivalent when available)
Model: grok-2-image (or grok-2-video when available)

Headers:
  Authorization: Bearer YOUR_XAI_API_KEY
  Content-Type: application/json

Body:
{
  "model": "grok-2-image",
  "prompt": "[prompt from above]",
  "n": 1,
  "response_format": "url",
  "size": "720x1280"
}
```

Note: As of April 2026, Grok video generation via API may require the Imagine endpoint. Check xAI docs for latest video generation API.

---

## 3. VOICEOVER GENERATION

### Tool
- **edge-tts** (Microsoft Edge Text-to-Speech, free, runs locally)
- Install: `pip install edge-tts`

### Voice Selection

| Voice | Style | Best For |
|-------|-------|----------|
| en-US-EricNeural | Rational, grounded | Fat loss angle (chosen) |
| en-US-AndrewNeural | Warm, confident | General/anti-aging (used in Reel 1) |
| en-US-AndrewMultilingualNeural | Most natural | Premium feel |
| en-US-GuyNeural | Passionate, narrative | Storytelling angles |
| en-US-BrianMultilingualNeural | Casual, human | Relatable angles |

### Rate Settings
- **Reel 1 (Andrew):** `--rate=-10% --pitch=-8Hz` (slower, deeper)
- **Reel 2 (Eric):** `--rate=+15%` (faster, punchier)
- General rule: faster rate = more content in 30s, sounds more energetic at 1.15x

### Pronunciation
- [BRAND] spelled as: `sir morr lyn` (phonetic for TTS)
- Always test pronunciation with each voice — they handle phonetics differently

### Command
```bash
# Generate voiceover + word timings
edge-tts --voice en-US-EricNeural --rate=+15% \
  -f script.txt \
  --write-media voiceover.mp3 \
  --write-subtitles voiceover.vtt
```

### Script Template — Fat Loss Angle
```
This peptide is melting stubborn belly fat while you sleep. It's called sir morr lyn. Here's what happens inside your body. At night, it triggers your pituitary gland to flood your system with growth hormone. That growth hormone targets visceral fat. The fat wrapped around your organs. It breaks it down cell by cell. Your metabolism speeds up. Even at rest. It's not a stimulant. It's not ozempic. It's a peptide that tells your body to burn fat the way it did at 20. Doctors are prescribing it right now. Comment pep and I'll send it to you. Before they shut it down.
```

### Script Template — General Anti-Aging (Reel 1)
```
This peptide is making 40 year olds look 25. It's called sir morr lyn. Here's what it does to your body. It triggers your pituitary gland to release growth hormone. Naturally. Your skin tightens. Fat burns. Muscles recover like you're 20. It's not a steroid. It's not testosterone. It's a peptide that tells your body to make more growth hormone on its own. Doctors are prescribing it right now. But the FDA is watching. Get it at [BRAND] dot com. Before they shut it down.
```

### Script Structure (Viral Formula)
1. **Hook** (0-3s): Bold claim that stops scrolling
2. **Name drop** (3-5s): "It's called [BRAND]"
3. **Mechanism** (5-20s): What it does inside your body (visual match)
4. **Differentiation** (20-25s): "It's not X. It's not Y."
5. **Authority** (25-27s): "Doctors are prescribing it"
6. **CTA** (27-30s): "Comment pep" or URL
7. **Urgency** (28-30s): "Before they shut it down"

---

## 4. CAPTIONS (ASS FORMAT)

### Style Settings
```
Style: Default,Arial Black,72,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,5,30,30,0,1
```

Key parameters:
- **Font:** Arial Black, size 72
- **Color:** White (`&H00FFFFFF`)
- **Outline:** Black, thickness 5
- **Shadow:** 2
- **Alignment:** 5 (center of screen)
- **MarginV:** 0 (centered vertically)
- **Resolution:** 720x1280 (9:16)

### Word-by-Word Display
- One word at a time, centered on screen
- Key words highlighted: `{\b1\fs80\c&H00BBFF&}WORD{\r}` (orange, bold, larger)
- No hyphens in any word
- Timing derived from VTT word boundaries

### Highlighted Words (Per Angle)
Fat loss: peptide, belly, fat, sleep, [BRAND], pituitary, gland, growth, hormone, visceral, organs, cell, metabolism, speeds, stimulant, ozempic, burn, 20, Doctors, Comment, pep, shut

General: peptide, [BRAND], pituitary, growth, hormone, skin, fat, muscles, steroid, testosterone, Doctors, FDA, shut

### Caption Generation Script
```python
# Parse VTT for sentence timings
# Split sentences into words, distribute timing evenly
# Apply highlight overrides to key words
# Output ASS at normal speed AND speed-adjusted (divide timestamps by 1.15)
```

See: `build-fat-captions.py` for full implementation.

---

## 5. FFMPEG ASSEMBLY

### Tools
```
FFmpeg 8.0.1 (full build)
Path: C:/Users/adria/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-8.0.1-full_build/bin/ffmpeg.exe
```

### Assembly Formula

```bash
# Variables to calculate:
# SLOWDOWN = voiceover_duration / raw_video_duration
# Example: 38.83 / 29.04 = 1.3374 (fat loss reel)
# Example: 32.54 / 29.04 = 1.1205 (general reel)

SLOWDOWN=1.3374  # recalculate per video

ffmpeg -y \
  -i raw-video.mp4 \
  -i voiceover.mp3 \
  -filter_complex \
    "[0:v]setpts=PTS*${SLOWDOWN},fps=24[vslow]; \
     [vslow]setpts=PTS/1.15,ass=captions-fast.ass[vout]; \
     [1:a]atempo=1.15[aout]" \
  -map "[vout]" -map "[aout]" \
  -c:v libx264 -preset fast -crf 18 \
  -c:a aac -b:a 192k \
  -shortest -movflags +faststart \
  output-final.mp4
```

### What Each Filter Does
1. `setpts=PTS*SLOWDOWN` — Slows video to match voiceover duration
2. `fps=24` — Normalizes frame rate
3. `setpts=PTS/1.15` — Speeds everything up 1.15x for engagement
4. `ass=captions-fast.ass` — Burns in speed-adjusted captions
5. `atempo=1.15` — Speeds up audio to match 1.15x video

### Speed Math
- Raw video: ~29s (from Grok)
- Voiceover: varies (32-39s depending on voice/rate)
- Slowdown factor: voiceover_duration / video_duration
- Final duration: voiceover_duration / 1.15
- 1.15x speed adds energy without sounding unnatural

---

## 6. OUTPUT SPECS

| Property | Value |
|----------|-------|
| Resolution | 720x1280 |
| Aspect Ratio | 9:16 (vertical) |
| Frame Rate | 24fps |
| Video Codec | H.264 (libx264) |
| Audio Codec | AAC 192kbps |
| CRF | 18 (high quality) |
| Duration | ~28-34s (varies by voiceover length) |
| Target | Instagram Reels, TikTok, YouTube Shorts |

---

## 7. FILE INVENTORY

### Reel 1 — General Anti-Aging
- `serm30-vo.mp3` — Voiceover (Andrew, 32.54s)
- `serm30-captions.ass` — Normal speed captions
- `sc30fast.ass` — Speed-adjusted captions
- `serm30-raw.mp4` — Raw Grok video (29s)
- `[BRAND]-30s-final.mp4` — Final assembled reel (28.16s)

### Reel 2 — Fat Loss
- `serm-fat-script.txt` — Script text
- `serm-fat-eric2.mp3` — Voiceover (Eric +15%, 38.83s)
- `serm-fat-eric2.vtt` — Word timings
- `serm-fat-captions.ass` — Normal speed captions
- `serm-fat-captions-fast.ass` — Speed-adjusted captions
- `serm-fat-raw.mp4` — Raw Grok video (29s)
- `[BRAND]-fat-final.mp4` — Final assembled reel (33.75s)

### Voice Samples (in Downloads)
- `serm-fat-andrew2.mp3` — Andrew Multilingual
- `serm-fat-eric2.mp3` — Eric (chosen for Reel 2)
- `serm-fat-guy.mp3` — Guy
- `serm-fat-brian2.mp3` — Brian Multilingual
- `serm-fat-chris.mp3` — Christopher

---

## 8. QUICK REPRODUCE CHECKLIST

1. Write script following viral formula (hook → mechanism → differentiation → CTA → urgency)
2. Use phonetic "sir morr lyn" for [BRAND]
3. Generate voiceover: `edge-tts --voice en-US-EricNeural --rate=+15% -f script.txt --write-media vo.mp3 --write-subtitles vo.vtt`
4. Generate Grok video with 3D medical prompt (avoid "Pixar", use "stylized 3D", "clay-like")
5. Extend twice: 10s → 20s → 30s via Grok Extend feature
6. Download 30s clip
7. Build ASS captions from VTT (word-by-word, key words highlighted orange)
8. Create speed-adjusted captions (divide all timestamps by 1.15)
9. Calculate slowdown: `voiceover_duration / video_duration`
10. Assemble with FFmpeg: slowdown → 1.15x speed → captions → output
11. Review and iterate

---

## 9. ANGLES FOR FUTURE REELS

| Angle | Hook | Key Visuals |
|-------|------|-------------|
| Fat Loss | "Melting stubborn belly fat while you sleep" | Fat cells shrinking, visceral fat dissolving |
| Anti-Aging | "Making 40 year olds look 25" | Skin tightening, collagen rebuilding |
| Deep Sleep | "Giving people the deepest sleep of their lives" | Brain waves, neurons, melatonin cascade |
| Muscle Recovery | "Cutting recovery time in half" | Muscle fibers repairing, protein synthesis |
| Skin | "Reversing wrinkles from the inside out" | Skin layers, collagen fibers, elastin |
| Energy | "Waking up with energy you haven't felt since 20" | Mitochondria, cellular energy, ATP |

### CTA Options
- "Comment pep and I'll send it to you" (engagement bait)
- "Get it at [BRAND] dot com" (direct)
- "Link in bio" (platform standard)
- "Before they shut it down" (urgency closer — always end with this)
