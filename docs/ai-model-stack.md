# AI Model Stack — Infinite UGC

## Current Models (all via Replicate unless noted)

### Video Generation

| Model | Replicate ID | Cost | Best For | Audio |
|-------|-------------|------|----------|-------|
| **Seedance 2.0 Fast** | `bytedance/seedance-2.0-fast` | ~$0.10/sec | UGC talking-head, native lip-sync | Native |
| **Seedance 2.0** (full) | `bytedance/seedance-2.0` | ~$0.15/sec | Final renders | Native |
| **Seedance 2.0 Lite** | `seedance-ai/seedance-2-lite` | ~$0.03/sec | Ad generator batch runs | No |
| **Kling 3.0** | `kwaivgi/kling-v3-video` | $0.10/sec | Best lip-sync + native audio (default) | Native |
| **Kling 2.5 Turbo Pro** | `kwaivgi/kling-v2.5-turbo-pro` | $0.07/sec | Lower cost video | No |

### Image Generation

| Model | Replicate ID | Cost | Best For |
|-------|-------------|------|----------|
| **Seedream 5.0 Lite** | `bytedance/seedream-5-lite` | ~$0.01/img | Avatar portraits (bypasses Seedance face filter) |
| **Flux Kontext Pro** | `black-forest-labs/flux-kontext-pro` | $0.04/img | Character refs, scene start frames |
| **Flux Kontext Max** | `black-forest-labs/flux-kontext-max` | ~$0.06/img | Ad generator (higher fidelity) |
| **GPT Image 2** | `openai/gpt-image-2` | $0.04/img | High-quality image gen, carousels |

### Voice / TTS

| Model | API | Cost | Best For |
|-------|-----|------|----------|
| **ElevenLabs v2** | Direct (`ELEVENLABS_API_KEY`) | $0.15/1K chars | Premium voiceover, multilingual |
| **Fish Audio S2** | Direct (`FISH_AUDIO_API_KEY`) | $0.015/1K chars | Budget voiceover (10x cheaper) |

---

## Atlas Cloud Models (alternative provider)

**API Base**: `https://api.atlascloud.ai/api/v1`
**Auth**: `Authorization: Bearer $ATLASCLOUD_API_KEY`
**Billing**: Pay-per-second, no subscription

### Seedance on Atlas Cloud

| Model | Atlas Model ID | Cost | Promo (until Jun 15) |
|-------|---------------|------|---------------------|
| **Seedance 2.0 Fast Ref2V (canonical)** | `bytedance/seedance-2.0-fast/reference-to-video` | $0.090/sec | **$0.076/sec** |
| Seedance 2.0 Fast T2V | `bytedance/seedance-2.0-fast/text-to-video` | $0.090/sec | $0.076/sec |
| Seedance 2.0 Fast I2V | `bytedance/seedance-2.0-fast/image-to-video` | $0.090/sec | $0.076/sec |
| Seedance 2.0 Ref2V | `bytedance/seedance-2.0/reference-to-video` | $0.112/sec | $0.096/sec |

UGC Studio / pipeline use **only** `bytedance/seedance-2.0-fast/reference-to-video` for `seedance_2.0_fast`.

### Wan Unrestricted ("Spicy") on Atlas Cloud — NO CONTENT FILTER

These have **zero content filtering** — no face rejection, no moderation errors.

| Model | Atlas Model ID | Cost | Resolution | Duration |
|-------|---------------|------|-----------|----------|
| **Wan 2.7 I2V** | `alibaba/wan-2.7/image-to-video` | $0.10/sec | 1080p | 5s | 
| **Wan 2.7 T2V** | `alibaba/wan-2.7/text-to-video` | $0.10/sec | 1080p | 5s |
| **Wan 2.7 Ref-to-Video** | `alibaba/wan-2.7/reference-to-video` | $0.10/sec | 1080p | — |
| **Wan 2.2 Spicy I2V** | `alibaba/wan-2.2-spicy/image-to-video` | **$0.03/sec** | 720p | 5-8s |
| Wan 2.2 Spicy + LoRA | `alibaba/wan-2.2-spicy/image-to-video-lora` | $0.04/sec | 720p | 5-8s |
| **Wan 2.2 Turbo Spicy I2V** | `atlascloud/wan-2.2-turbo-spicy/image-to-video` | **$0.02/sec** | 480-1080p | 5-8s |
| Wan 2.2 Turbo Spicy + LoRA | `atlascloud/wan-2.2-turbo-spicy/image-to-video-lora` | $0.026/sec | 480-1080p | 5-8s |
| Wan 2.2 Turbo Spicy Infinite | `atlascloud/wan-2.2-turbo-spicy/infinite-image-to-video` | $0.02/sec | 1080p | Long-form |
| Seedance v1.5 Spicy I2V | `bytedance/seedance-v1.5-pro/image-to-video-spicy` | $0.049/sec | 720p | — |

### Why Wan Unrestricted matters

1. **No face filter** — use real/ChatGPT photos directly as start frames. No Seedream workaround needed.
2. **No E005 moderation errors** — ever.
3. **LoRA support** — train custom character consistency via Civitai/HuggingFace.
4. **3-5x cheaper** than Seedance 2.0 Fast.

### Trade-offs vs Seedance

- Wan 2.2 has **no native audio** — pair with ElevenLabs/Fish Audio TTS overlay
- Wan 2.7 has audio sync + voice cloning but costs same as Seedance
- Wan 2.2 Turbo starts at 480p (VSR upscale to 1080p) — Seedance renders native high-res
- Seedance has better lip-sync quality and more natural talking-head motion
- Wan needs more prompt tuning for photorealistic UGC style

---

## Cost Comparison: 60s UGC Video (6 × 10s clips)

| Pipeline | Per-clip | 6 clips | Avatar step | **Total** |
|----------|---------|---------|------------|-----------|
| Replicate Seedance 2.0 Fast | $1.00 | $6.00 | $0.01 (Seedream) | **$6.01** |
| Atlas Seedance 2.0 Fast (promo) | $0.76 | $4.56 | — | **$4.56** |
| Atlas Wan 2.2 Spicy | $0.30 | $1.80 | $0 (no filter) | **$1.80** |
| Atlas Wan 2.2 Turbo Spicy | $0.20 | $1.20 | $0 (no filter) | **$1.20** |

---

## API Integration Pattern

### Replicate (current)
```python
# Uses raw HTTP — Replicate SDK broken on Python 3.14 (pydantic v1)
from pipeline import _replicate_run_model, replicate_run

# Image gen (models endpoint)
pred = _replicate_run_model("bytedance/seedream-5-lite", {"prompt": "..."})

# Video gen — Atlas primary (UGC default)
from pipeline import _atlas_run_model, ATLAS_SEEDANCE_FAST_REF2V
data = _atlas_run_model(ATLAS_SEEDANCE_FAST_REF2V, {
    "prompt": "...", "image": url, "reference_images": [url],
    "duration": 10, "aspect_ratio": "9:16", "resolution": "720p",
})

# Replicate fallback only
pred = replicate_run("bytedance/seedance-2.0-fast", {"prompt": "...", "image": url})
```

### Atlas Cloud
```python
# Standard async polling pattern
import requests

API_KEY = os.environ["ATLASCLOUD_API_KEY"]
BASE = "https://api.atlascloud.ai/api/v1"

# Submit
resp = requests.post(f"{BASE}/model/generateVideo", headers={
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}, json={
    "model": "atlascloud/wan-2.2-turbo-spicy/image-to-video",
    "input": {"prompt": "...", "image": "https://..."}
})
request_id = resp.json()["id"]

# Poll
while True:
    status = requests.get(f"{BASE}/model/prediction/{request_id}/get",
        headers={"Authorization": f"Bearer {API_KEY}"}).json()
    if status["status"] == "completed":
        video_url = status["output"]["video_url"]
        break
    time.sleep(5)
```

---

## Environment Variables

```bash
REPLICATE_API_TOKEN=r8_...
ATLASCLOUD_API_KEY=apikey-...
ELEVENLABS_API_KEY=...
FISH_AUDIO_API_KEY=...
OPENAI_API_KEY=...
```
