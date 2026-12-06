# Seedance 2.0 Fast — Video Generation Workflow

## Canonical model (Atlas Cloud)

- **Primary** (when `ATLASCLOUD_API_KEY` is set): `bytedance/seedance-2.0-fast/reference-to-video`
- **API**: `POST https://api.atlascloud.ai/api/v1/model/generateVideo`
- **Auth**: `Authorization: Bearer $ATLASCLOUD_API_KEY`
- **Official page**: https://www.atlascloud.ai/models/bytedance/seedance-2.0-fast/reference-to-video

## Fallback providers

Fail over on eligible errors (moderation, guardrail, failed/canceled):

| Order | Provider | Model ID |
|-------|----------|----------|
| Primary | Atlas Cloud | `bytedance/seedance-2.0-fast/reference-to-video` |
| Fallback | PoYo | `POYO_VIDEO_MODEL` (default `seedance-2-fast`) |
| Fallback | Replicate | `bytedance/seedance-2.0-fast` |

Without `ATLASCLOUD_API_KEY`, primary is Replicate; Atlas is still tried per `SEEDANCE_FALLBACK_CHAIN`.

Environment toggles:

- `ATLASCLOUD_API_KEY` — Atlas primary for UGC Seedance builds
- `ATLAS_SEEDANCE_MODEL` — must be `bytedance/seedance-2.0-fast/reference-to-video` (legacy i2v paths are remapped)
- `ATLAS_VIDEO_RESOLUTION` — defaults to `720p`
- `SEEDANCE_FALLBACK_CHAIN` — default `atlascloud,poyo,replicate`
- `SEEDANCE_FORCE_FALLBACK=1` — skip primary, test failover only
- `REPLICATE_API_TOKEN` — Replicate fallback
- `POYO_API_KEY` / `POYO_VIDEO_MODEL` — PoYo fallback
- `SEEDANCE_SOURCE_IMAGE_SOURCE` — optional keyframe override (`replicate|flux|openai|chatgpt`)

### One-command GPT Image 2 → Seedance test

```bash
python run_seedance_fast_single_test.py --source gpt-image-2 --gpt-image-prompt "Photorealistic vertical selfie frame of a woman in a bright kitchen, natural phone camera look, 9:16"
```

This generates a source frame via GPT Image 2 (Replicate), then runs Seedance with PoYo fallback enabled if configured.

## Key Parameters
| Param | Type | Notes |
|-------|------|-------|
| `prompt` | string | Detailed scene description. Use [Image1], [Video1], [Audio1] to reference inputs |
| `reference_images` | list[url] | Up to 9 images. Use for character/style consistency |
| `reference_videos` | list[url] | Up to 3 video clips. Use for motion transfer |
| `reference_audios` | list[url] | Up to 3 audio files. Model syncs lip/movement to audio |
| `duration` | int | Seconds (4-15). Use -1 for auto. |
| `resolution` | string | "480p", "720p" |
| `aspect_ratio` | string | "16:9", "9:16", "4:3", "3:4", "21:9", "1:1", "adaptive" |
| `generate_audio` | bool | Native audio generation (dialogue, SFX, music) |

## Face Reference (Character Consistency)

### ⚠️ CRITICAL: ByteDance Face Filter
Seedance 2.0 **rejects ALL photorealistic human faces** (real OR AI-generated that look too real).
The filter runs at model layer — cannot be disabled by any wrapper.

### The Fix: Seedream → Seedance Pipeline
**Official ByteDance workaround** (source: seedance2.so/blog/seedance-2-real-face-workaround):

1. Generate a fictional portrait with **Seedream 5.0 Lite** (`bytedance/seedream-5-lite`)
2. Use descriptive prompt matching desired character features
3. Feed the Seedream output as `image` param (start frame) to Seedance
4. Seedream outputs are **whitelisted** by Seedance filter (same ecosystem)

```python
# Step 1: Generate portrait with Seedream
seedream_pred = _replicate_run_model("bytedance/seedream-5-lite", {
    "prompt": "Photorealistic editorial portrait of a young woman...",
    "aspect_ratio": "9:16",
    "output_format": "png",
})

# Step 2: Upload + use as Seedance start frame
avatar_url = _upload_to_replicate(portrait_path)
seedance_pred = replicate_run("bytedance/seedance-2.0-fast", {
    "prompt": "She talks to camera...",
    "image": avatar_url,  # START FRAME, not reference_images!
    "duration": 10,
    "aspect_ratio": "9:16",
    "generate_audio": True,
})
```

### What does NOT work:
- Cropping face from photo
- Adding sunglasses/hats
- Blurring the face
- "Anime-fying" with filters (Flux Kontext included)
- Using `reference_images` param (always triggers face detection)

### What DOES work:
- `image` param (start frame / image-to-video mode)
- Seedream-generated portraits (whitelisted by filter)
- Any AI-generated image that doesn't have camera-sensor pixel patterns

## Dialogue
- Put speech in double quotes in the prompt
- Model generates lip-synced audio natively
- Tip: also describe the audio/tone: "speaking casually, natural voice"

## UGC TikTok Format
- **Aspect ratio**: "9:16" (vertical)
- **Duration**: 10s per clip (max practical for fast model)
- **Resolution**: "720p"
- **Style anchors**: "selfie camera, natural window light, phone camera quality, slightly grainy, authentic UGC aesthetic"

## Limits
- Max 15s per generation
- For 60s videos: generate 4-6 clips → stitch with ffmpeg
- Each clip costs ~$0.10-0.30 on fast model

## Example Python Call
```python
import replicate

output = replicate.run(
    "bytedance/seedance-2.0-fast",
    input={
        "prompt": "...",
        "reference_images": ["https://...face.png"],
        "duration": 10,
        "resolution": "720p",
        "aspect_ratio": "9:16",
        "generate_audio": True,
    }
)
```
