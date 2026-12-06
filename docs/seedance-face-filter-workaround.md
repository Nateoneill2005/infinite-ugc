# Seedance 2.0 Face Filter Workaround

## The Problem

Seedance 2.0 (both Fast and Full) **rejects ALL photorealistic human faces** — real photos AND AI-generated faces that look too realistic. The filter runs at the ByteDance model layer and cannot be disabled by any API wrapper.

Error: `E005 — The input or output was flagged as sensitive`

## What Does NOT Work

- Cropping face from photo
- Adding sunglasses/hats/masks
- Blurring the face
- "Anime-fying" with Flux Kontext or other stylizers (still too photorealistic)
- Using `reference_images` param (always triggers face detection)
- ChatGPT Image outputs directly (too photorealistic)

## The Fix: Seedream → Seedance Pipeline

**Official ByteDance workaround**: Generate a fictional portrait with Seedream 5.0 Lite (ByteDance's own image model), then use it as a start frame for Seedance. Seedream outputs are **whitelisted** by Seedance's filter because they're from the same ecosystem.

### Pipeline

1. **Seedream 5.0 Lite** (`bytedance/seedream-5-lite`) → generates fictional portrait
2. Upload portrait to Replicate files API
3. **Seedance 2.0 Fast** with `image: avatar_url` (start frame mode, NOT `reference_images`)

### Code

```python
from pipeline import _replicate_run_model, replicate_run, _upload_to_replicate

# Step 1: Generate portrait with Seedream
seedream_pred = _replicate_run_model("bytedance/seedream-5-lite", {
    "prompt": "Photorealistic portrait of a young woman in her early 20s, "
              "East Asian mixed features, long dark hair in a messy bun, "
              "mauve crewneck sweater, gold pendant necklace, "
              "standing in a bright modern kitchen with white cabinets. "
              "Ultra realistic human skin texture with visible natural pores, "
              "subtle peach fuzz, facial asymmetry, faint under-eye darkness, "
              "no plastic skin, no AI glow. 9:16 vertical.",
    "aspect_ratio": "9:16",
    "output_format": "png",
}, timeout_seconds=120)

# Step 2: Save + upload
img_url = seedream_pred["output"][0]
portrait_path = Path("avatar_seedream.png")
portrait_path.write_bytes(requests.get(img_url).content)
avatar_url = _upload_to_replicate(portrait_path)

# Step 3: Use as Seedance start frame
seedance_pred = replicate_run("bytedance/seedance-2.0-fast", {
    "prompt": "She looks directly into the camera and says...",
    "image": avatar_url,       # START FRAME — not reference_images!
    "duration": 10,
    "aspect_ratio": "9:16",
    "generate_audio": True,
}, timeout_seconds=600)
```

### Critical: `image` vs `reference_images`

| Parameter | Mode | Face filter |
|-----------|------|-------------|
| `image` | Start frame (image-to-video) | **Bypassed with Seedream output** |
| `reference_images` | Character reference | **Always triggers face detection** |

Always use `image` (start frame mode) with Seedream-generated portraits.

## Alternative: Atlas Cloud Wan Unrestricted

Atlas Cloud's Wan "Spicy" models have **zero content filtering** — no face filter at all. This eliminates the need for the Seedream workaround entirely.

- Use real photos / ChatGPT Image outputs directly as start frames
- No E005 errors ever
- Models: `alibaba/wan-2.2-spicy/image-to-video` ($0.03/sec), `atlascloud/wan-2.2-turbo-spicy/image-to-video` ($0.02/sec)
- Trade-off: Wan 2.2 has no native audio (add TTS overlay), lower resolution than Seedance

See `docs/ai-model-stack.md` for full model comparison.

## Dual reference (Replicate only)

When you already have a **full-scene / body** reference and a separate **face-only cutout** (e.g. from Canva), dual-ref works on **Atlas** (`reference_images` + prompt tags) and **Replicate**; PoYo uses single image only.

| Slot | Replicate label | Source |
|------|-----------------|--------|
| Full scene / body still | `[Image1]` | Start frame + first `reference_images` entry |
| Face cutout PNG | `[Image2]` | Second `reference_images` entry |

### Pipeline (Replicate)

1. Upload scene still → `image` + `reference_images[0]`
2. Upload face cutout PNG → `reference_images[1]`
3. Prompt **must** start with explicit mapping (also supports `@Image1` / `@Image2`):

```
[Image1] is the full scene reference. [Image2] is the face identity reference only.
The person in [Image1] must have the exact face from [Image2].
…your motion/dialogue prompt…
```

### In Infinite UGC

- **UGC Studio → Build**: **Auto face cutout** (default ON) crops `[Image2]` from your normal scene reference — no Canva step.
- Optional **manual** face PNG still overrides auto (`face_reference_media` on `quick_build` / `start_build`).
- `seedance_generate_with_fallback()` applies dual-ref inputs **only** on `replicate_run(bytedance/seedance-2.0-fast, …)`.
- Atlas primary model: `bytedance/seedance-2.0-fast/reference-to-video` with `reference_images` for dual-ref.
- PoYo payloads remain single-image.

### Auto face cutout (Replicate only)

When `face_image_url` is not provided and `SEEDANCE_AUTO_FACE_CUTOUT=1` (default):

1. `face_cutout.extract_face_cutout()` runs on the scene still (`source_image_path` or downloaded ref).
2. OpenCV Haar frontal-face detection when available; otherwise center-upper heuristic crop (~20% padding).
3. Cached at `data/uploads/face_cutouts/{sha256-prefix}.png` (content-hash keyed).
4. Cutout uploaded via `_upload_to_replicate()` and used as `reference_images[1]`.
5. If detection or upload fails → **single-image** Replicate path (no error).

| Env / API | Default | Effect |
|-----------|---------|--------|
| `SEEDANCE_AUTO_FACE_CUTOUT` | `1` | Server-side auto cutout when no manual face |
| `auto_face_cutout` (build body) | `true` | UGC Studio / operator build flag |

Manual `face_reference_media` always wins over auto.

### API shape (Replicate branch only)

```python
replicate_run("bytedance/seedance-2.0-fast", {
    "prompt": "<dual-ref prefix> + motion/dialogue…",
    "image": scene_url,
    "reference_images": [scene_url, face_url],
    "duration": 10,
    "aspect_ratio": "9:16",
    "generate_audio": True,
})
```

Without dual-ref (no manual face and auto cutout off or failed), behavior is the single-image path.

## Skin Texture Keywords for Seedream

Include these in the Seedream portrait prompt for maximum realism:

```
Ultra realistic human skin texture with visible natural pores, subtle peach fuzz,
soft micro-details, realistic skin elasticity, gentle unevenness, natural blush tones,
physically accurate subsurface scattering, high dynamic range skin tones,
visible pores across forehead and nose, uneven skin texture with natural patchiness,
facial asymmetry with one eye slightly different from the other, faint under-eye
darkness, soft smile lines around the mouth, mild nose redness,
no plastic skin, no over-smoothing, no airbrushed effect, no AI glow
```
