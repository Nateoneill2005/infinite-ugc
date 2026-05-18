"""Drama Studio generation pipeline — full feature set.

Stages: images → video → vo (per-char voices) → stitch → music → subtitles → export

Features:
- Frame consistency: end frame is image-edit of start frame
- Per-character VO: each scene's line spoken by that character's cloned voice
- A/B variants: optional N variants per clip, best picked manually
- Checkpointing: each stage's outputs persist; pipeline resumes if re-run
- Cancellation: caller-supplied cancel_flag aborts between stages
- Music bed: auto-mix at 18% under VO
- Subtitles: faster-whisper word-level burn-in
- Platform export: TikTok/Reels/Shorts variants
- Phone-farm dropbox: copies to synced folder
"""
from __future__ import annotations

import base64
import json as _json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable

import requests

try:
    from PIL import Image as _PILImage
    _PIL_OK = True
except ImportError:
    _PIL_OK = False
import random as _random
import shutil as _shutil

from chatgpt_image import generate_image as chatgpt_generate_image
import music as music_mod
import subtitles as subs_mod
import platforms as platforms_mod

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
REPLICATE_API_TOKEN = os.environ.get("REPLICATE_API_TOKEN")
ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY")
FISH_AUDIO_API_KEY = os.environ.get("FISH_AUDIO_API_KEY")

KLING_MODEL = "kwaivgi/kling-v2.5-turbo-pro"
KLING_V3_MODEL = "kwaivgi/kling-v3-video"
KLING_LIP_SYNC_MODEL = "kwaivgi/kling-lip-sync"
SEEDANCE_FAST_MODEL = "bytedance/seedance-2.0-fast"
ELEVENLABS_MODEL = "eleven_multilingual_v2"
DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"  # Rachel

# Image models on Replicate
REPLICATE_GPT_IMAGE2 = "openai/gpt-image-2"
REPLICATE_FLUX_KONTEXT = "black-forest-labs/flux-kontext-pro"

# Pricing (per unit)
PRICE_GPT_IMAGE = 0.042        # per image
PRICE_FLUX_KONTEXT = 0.040     # per image (~$0.04 on Replicate)
PRICE_KLING_PER_SEC = 0.07     # per second of video (v2.5)
PRICE_KLING_V3_PER_SEC = 0.10  # per second of video (v3.0, native audio)
PRICE_KLING_LIP_SYNC = 0.10   # per lip-sync call (~$0.10 on Replicate)
PRICE_SEEDANCE_FAST_PER_SEC = 0.032  # per second of output video
PRICE_ELEVENLABS_PER_CHAR = 0.00015   # per character
PRICE_FISH_AUDIO_PER_CHAR = 0.000015  # per character (10x cheaper)

REPLICATE_BASE = "https://api.replicate.com/v1"
OPENAI_BASE = "https://api.openai.com/v1"
ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"
FISH_AUDIO_BASE = "https://api.fish.audio"

# Audio timing constants for natural conversation pacing
LINE_GAP_S = 0.35     # 350ms silence between dialogue lines within a scene
SCENE_GAP_S = 0.60    # 600ms silence between scenes

# Cached Kling version ID — resolved once per process, avoids per-call API lookup
_kling_version_cache: dict[str, str] = {}


class Cancelled(Exception):
    pass


def _run_ffmpeg(args: list[str], description: str = "") -> None:
    """ffmpeg wrapper that surfaces stderr on failure."""
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", *args],
            check=True, capture_output=True,
        )
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode(errors="replace")
        raise RuntimeError(
            f"ffmpeg {description} failed: {stderr[-600:] or '(no output)'}") from e


# ---------------------------------------------------------------------------
# OpenAI image — direct API (requires OPENAI_API_KEY)
# ---------------------------------------------------------------------------

def gpt_image(prompt: str, out_path: Path,
              reference_image: Path | None = None,
              size: str = "1024x1536") -> Path:
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set")
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
    if reference_image and Path(reference_image).exists():
        ref = Path(reference_image)
        files = {"image[]": (ref.name, ref.read_bytes(), "image/png")}
        data = {"model": "gpt-image-1", "prompt": prompt, "size": size, "n": "1"}
        r = requests.post(f"{OPENAI_BASE}/images/edits",
                          headers=headers, files=files, data=data, timeout=300)
    else:
        body = {"model": "gpt-image-1", "prompt": prompt, "size": size, "n": 1}
        r = requests.post(
            f"{OPENAI_BASE}/images/generations",
            headers={**headers, "Content-Type": "application/json"},
            json=body, timeout=300)
    r.raise_for_status()
    b64 = r.json()["data"][0]["b64_json"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(base64.b64decode(b64))
    return out_path


# ---------------------------------------------------------------------------
# Replicate image models  (GPT Image 2 + Flux Kontext)
# ---------------------------------------------------------------------------


def _replicate_run_model(model: str, inputs: dict, poll: int = 4,
                         timeout_seconds: int = 300) -> dict:
    """Call a Replicate model using the /models/{owner}/{name}/predictions endpoint.

    Newer Replicate-hosted models (like openai/gpt-image-2) use this route
    instead of the version-pinned /predictions endpoint.
    """
    if not REPLICATE_API_TOKEN:
        raise RuntimeError("REPLICATE_API_TOKEN not set")
    headers = {
        "Authorization": f"Bearer {REPLICATE_API_TOKEN}",
        "Content-Type": "application/json",
        "Prefer": "wait",          # ask Replicate to block up to 60s
    }
    owner, name = model.split("/", 1)
    url = f"{REPLICATE_BASE}/models/{owner}/{name}/predictions"
    r = requests.post(url, headers=headers, json={"input": inputs}, timeout=90)
    r.raise_for_status()
    pred = r.json()
    deadline = time.time() + timeout_seconds
    # Poll if not already done (Prefer: wait may return early)
    while pred.get("status") not in ("succeeded", "failed", "canceled"):
        if time.time() > deadline:
            raise TimeoutError(f"Replicate {model} >{timeout_seconds}s")
        time.sleep(poll)
        get_url = pred.get("urls", {}).get("get") or f"{REPLICATE_BASE}/predictions/{pred['id']}"
        r = requests.get(get_url, headers={"Authorization": f"Bearer {REPLICATE_API_TOKEN}"}, timeout=30)
        r.raise_for_status()
        pred = r.json()
    if pred.get("status") != "succeeded":
        raise RuntimeError(f"Replicate {model} {pred.get('status')}: {pred.get('error')}")
    return pred


def replicate_gpt_image(prompt: str, out_path: Path,
                        reference_image: Path | None = None,
                        size: str = "1024x1536",
                        quality: str = "high") -> Path:
    """Generate an image with GPT Image 2 via Replicate.

    Works with your existing REPLICATE_API_TOKEN — no separate OpenAI key needed.
    Supports reference images for character consistency (img2img mode).
    """
    inputs: dict = {
        "prompt": prompt,
        "size": size,
        "quality": quality,
        "n": 1,
        "output_format": "png",
    }
    if reference_image and Path(reference_image).exists():
        inputs["image"] = _data_uri(Path(reference_image))

    pred = _replicate_run_model(REPLICATE_GPT_IMAGE2, inputs)
    output = pred.get("output") or []
    # output is a list of URLs or a single URL string
    img_url = output[0] if isinstance(output, list) else output
    if not img_url:
        raise RuntimeError("GPT Image 2 (Replicate): no output URL in response")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(img_url, timeout=120)
    r.raise_for_status()
    out_path.write_bytes(r.content)
    return out_path


def flux_kontext_image(prompt: str, out_path: Path,
                       reference_image: Path | None = None,
                       aspect_ratio: str = "9:16") -> Path:
    """Generate an image with Flux Kontext Pro via Replicate.

    90-95% character fidelity when given a reference image.
    Uses the same REPLICATE_API_TOKEN — $0.04/image.
    """
    inputs: dict = {
        "prompt": prompt,
        "aspect_ratio": aspect_ratio,
        "output_format": "png",
        "safety_tolerance": 5,
    }
    if reference_image and Path(reference_image).exists():
        inputs["input_image"] = _data_uri(Path(reference_image))

    pred = _replicate_run_model(REPLICATE_FLUX_KONTEXT, inputs)
    output = pred.get("output") or []
    img_url = output[0] if isinstance(output, list) else output
    if not img_url:
        raise RuntimeError("Flux Kontext (Replicate): no output URL in response")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(img_url, timeout=120)
    r.raise_for_status()
    out_path.write_bytes(r.content)
    return out_path


# ---------------------------------------------------------------------------
# Replicate (Kling)
# ---------------------------------------------------------------------------

def _data_uri(path: Path) -> str:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def _resolve_version(model: str, headers: dict) -> str:
    """Resolve model slug → latest version id, cached per process."""
    if model not in _kling_version_cache:
        owner, name = model.split("/")
        r = requests.get(f"{REPLICATE_BASE}/models/{owner}/{name}",
                         headers=headers, timeout=30)
        r.raise_for_status()
        _kling_version_cache[model] = r.json()["latest_version"]["id"]
    return _kling_version_cache[model]


def replicate_run(model: str, inputs: dict[str, Any], poll: int = 5,
                  timeout_seconds: int = 600) -> dict:
    if not REPLICATE_API_TOKEN:
        raise RuntimeError("REPLICATE_API_TOKEN not set")
    headers = {
        "Authorization": f"Token {REPLICATE_API_TOKEN}",
        "Content-Type": "application/json",
    }
    version = _resolve_version(model, headers)
    r = requests.post(f"{REPLICATE_BASE}/predictions", headers=headers,
                      json={"version": version, "input": inputs}, timeout=60)
    r.raise_for_status()
    pred = r.json()
    deadline = time.time() + timeout_seconds
    while pred["status"] not in ("succeeded", "failed", "canceled"):
        if time.time() > deadline:
            raise TimeoutError(f"Replicate prediction >{timeout_seconds}s")
        time.sleep(poll)
        r = requests.get(pred["urls"]["get"], headers=headers, timeout=30)
        r.raise_for_status()
        pred = r.json()
    if pred["status"] != "succeeded":
        raise RuntimeError(f"Replicate {pred['status']}: {pred.get('error')}")
    return pred


def kling_i2v(start_img: Path, end_img: Path, prompt: str, out_path: Path,
              negative: str = "blurry, distorted face, extra fingers, deformed",
              duration: int = 5, aspect: str = "9:16",
              timeout_seconds: int = 900) -> Path:
    pred = replicate_run(KLING_MODEL, {
        "prompt": prompt,
        "negative_prompt": negative,
        "start_image": _data_uri(start_img),
        "end_image": _data_uri(end_img),
        "duration": duration,
        "aspect_ratio": aspect,
    }, timeout_seconds=timeout_seconds)
    out = pred["output"]
    video_url = out if isinstance(out, str) else out[0]
    r = requests.get(video_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


def kling_v3_i2v(start_img: Path, prompt: str, out_path: Path,
                 duration: int = 5, aspect: str = "9:16",
                 generate_audio: bool = False,
                 negative: str = "blurry, distorted face, extra fingers",
                 timeout_seconds: int = 900) -> Path:
    """Animate a still image with Kling 3.0 (native audio, up to 15s).

    Supports multi-shot via multi_prompt JSON array in prompt.
    Put dialogue in quotes in prompt for native lip sync.
    """
    inputs: dict[str, Any] = {
        "prompt": prompt,
        "negative_prompt": negative,
        "start_image": _data_uri(start_img),
        "duration": duration,
        "aspect_ratio": aspect,
        "generate_audio": generate_audio,
    }
    pred = _replicate_run_model(KLING_V3_MODEL, inputs,
                                timeout_seconds=timeout_seconds)
    out = pred.get("output")
    if not out:
        raise RuntimeError("Kling 3.0: no output in response")
    video_url = out if isinstance(out, str) else out[0]
    r = requests.get(video_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


def seedance_i2v(image_path: Path, prompt: str, out_path: Path,
                 duration: int = 5, aspect: str = "9:16",
                 timeout_seconds: int = 600) -> Path:
    """Animate a still image with Seedance 2.0 Fast.

    Supports native audio: put dialogue in double quotes in the prompt.
    Supports multimodal refs: use [Image1] in prompt with image input.
    """
    image_url = _upload_to_replicate(image_path)
    inputs: dict[str, Any] = {
        "prompt": prompt,
        "image": image_url,
        "duration": duration,
        "aspect_ratio": aspect,
    }
    pred = replicate_run(SEEDANCE_FAST_MODEL, inputs,
                         poll=5, timeout_seconds=timeout_seconds)
    out = pred["output"]
    video_url = out if isinstance(out, str) else out[0]
    r = requests.get(video_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


def _upload_to_replicate(path: Path) -> str:
    """Upload a file to Replicate's files API, return the GET URL."""
    if not REPLICATE_API_TOKEN:
        raise RuntimeError("REPLICATE_API_TOKEN not set")
    resp = requests.post(
        f"{REPLICATE_BASE}/files",
        headers={"Authorization": f"Token {REPLICATE_API_TOKEN}"},
        files={"content": (path.name, path.read_bytes())},
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["urls"]["get"]


def _ensure_lipsync_resolution(video_path: Path) -> Path:
    """Downscale video to 1080×1920 max if needed (Kling Lip Sync limit)."""
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams",
         str(video_path)],
        capture_output=True, text=True)
    streams = _json.loads(probe.stdout).get("streams", [])
    if not streams:
        return video_path
    w, h = int(streams[0]["width"]), int(streams[0]["height"])
    if w <= 1920 and h <= 1920:
        return video_path
    scaled = video_path.with_suffix(".lipsync_in.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video_path),
         "-vf", "scale='min(1080,iw)':'min(1920,ih)':force_original_aspect_ratio=decrease",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18",
         str(scaled)],
        capture_output=True, check=True)
    return scaled


def kling_lip_sync(video_path: Path, audio_path: Path, out_path: Path,
                   timeout_seconds: int = 600) -> Path:
    """Apply Kling Lip Sync: overlay mouth movement onto video using audio.

    Takes an existing video clip + character VO audio and returns a new video
    where the character's lips move in sync with the audio.
    """
    video_path = _ensure_lipsync_resolution(video_path)
    video_url = _upload_to_replicate(video_path)
    audio_url = _upload_to_replicate(audio_path)

    pred = replicate_run(KLING_LIP_SYNC_MODEL, {
        "video_url": video_url,
        "audio_file": audio_url,
    }, poll=5, timeout_seconds=timeout_seconds)

    out = pred["output"]
    vid_url = out if isinstance(out, str) else out[0]
    r = requests.get(vid_url, timeout=600, stream=True)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        for chunk in r.iter_content(chunk_size=65536):
            fh.write(chunk)
    return out_path


# ---------------------------------------------------------------------------
# ElevenLabs TTS
# ---------------------------------------------------------------------------

def elevenlabs_tts(text: str, out_path: Path,
                   voice_id: str = DEFAULT_VOICE_ID,
                   stability: float = 0.50,
                   similarity_boost: float = 0.75,
                   style: float = 0.45) -> Path:
    """Generate speech via ElevenLabs.

    style: 0.0 = flat monotone, 1.0 = maximum expressiveness.
    Default 0.45 gives natural dramatic delivery without over-acting.
    """
    if not ELEVENLABS_API_KEY:
        raise RuntimeError("ELEVENLABS_API_KEY not set")
    url = f"{ELEVENLABS_BASE}/text-to-speech/{voice_id}"
    headers = {"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json"}
    body = {
        "text": text, "model_id": ELEVENLABS_MODEL,
        "voice_settings": {"stability": stability,
                           "similarity_boost": similarity_boost,
                           "style": style,
                           "use_speaker_boost": True},
    }
    r = requests.post(url, headers=headers, json=body, timeout=120)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(r.content)
    return out_path


# ---------------------------------------------------------------------------
# Fish Audio TTS  (10x cheaper than ElevenLabs, comparable quality)
# ---------------------------------------------------------------------------

def fish_audio_tts(text: str, out_path: Path,
                   voice_id: str = "",
                   ) -> Path:
    """Generate speech via Fish Audio S2.

    voice_id = Fish Audio model/reference ID.  If empty, uses their default
    English narrator voice.  $0.015 per 1K chars vs ElevenLabs $0.15.
    """
    if not FISH_AUDIO_API_KEY:
        raise RuntimeError("FISH_AUDIO_API_KEY not set")
    url = f"{FISH_AUDIO_BASE}/v1/tts"
    headers = {
        "Authorization": f"Bearer {FISH_AUDIO_API_KEY}",
        "Content-Type": "application/json",
    }
    body: dict = {
        "text": text,
        "format": "mp3",
        "mp3_bitrate": 128,
        "latency": "normal",
    }
    if voice_id:
        body["reference_id"] = voice_id
    r = requests.post(url, headers=headers, json=body, timeout=120)
    r.raise_for_status()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(r.content)
    return out_path


# ---------------------------------------------------------------------------
# Unified TTS dispatcher
# ---------------------------------------------------------------------------

def tts_generate(text: str, out_path: Path,
                 voice_id: str = DEFAULT_VOICE_ID,
                 provider: str = "elevenlabs",
                 style: float = 0.45) -> Path:
    """Route TTS to the configured provider."""
    if provider == "fish_audio" and FISH_AUDIO_API_KEY:
        return fish_audio_tts(text, out_path, voice_id=voice_id)
    # Default: ElevenLabs
    return elevenlabs_tts(text, out_path, voice_id=voice_id, style=style)


# ---------------------------------------------------------------------------
# Stitch
# ---------------------------------------------------------------------------

def concat_clips(clips: list[Path], out: Path) -> Path:
    work = out.parent / "_tmp"
    work.mkdir(parents=True, exist_ok=True)
    list_file = work / "concat.txt"
    list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in clips))
    _run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(list_file),
                 "-c", "copy", "-an", str(out)], "concat clips")
    return out


def mux_audio_over_video(silent_video: Path, vo: Path, out: Path) -> Path:
    _run_ffmpeg(["-i", str(silent_video), "-i", str(vo),
                 "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                 "-shortest", str(out)], "audio mux")
    return out


def _gen_gap(out_path: Path, duration_s: float = 0.35) -> Path:
    """Generate a short silence mp3 for inter-line / inter-scene gaps."""
    _run_ffmpeg([
        "-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=44100",
        "-t", str(duration_s), "-c:a", "libmp3lame", "-b:a", "64k",
        str(out_path),
    ], f"gap {duration_s}s")
    return out_path


def concat_audios(audios: list[Path], out: Path, gap_s: float = 0.0) -> Path:
    """Concat audio files with optional silence gaps between segments.

    Re-encodes to ensure uniform format (required when mixing TTS outputs
    with generated silence gaps).
    """
    if not audios:
        return out
    work = out.parent / "_aud_tmp"
    work.mkdir(parents=True, exist_ok=True)

    segments: list[Path] = []
    gap_path: Path | None = None
    if gap_s > 0:
        gap_path = work / f"gap_{int(gap_s * 1000)}ms.mp3"
        if not gap_path.exists():
            _gen_gap(gap_path, gap_s)

    for i, a in enumerate(audios):
        segments.append(a)
        if gap_path and i < len(audios) - 1:
            segments.append(gap_path)

    list_file = work / "list.txt"
    list_file.write_text("\n".join(f"file '{p.resolve()}'" for p in segments))
    _run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(list_file),
                 "-ar", "44100", "-ac", "1",
                 "-c:a", "libmp3lame", "-b:a", "192k",
                 str(out)], "concat audio")
    return out


def _normalize_audio(in_path: Path, out_path: Path) -> Path:
    """Loudness normalize to -16 LUFS (optimized for mobile speakers)."""
    try:
        _run_ffmpeg([
            "-i", str(in_path),
            "-af", "loudnorm=I=-16:LRA=11:TP=-1.5",
            "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "192k",
            str(out_path),
        ], "normalize audio")
    except RuntimeError:
        _shutil.copy(str(in_path), str(out_path))
    return out_path


# ---------------------------------------------------------------------------
# Cancellation helper
# ---------------------------------------------------------------------------

def _check_cancel(cancel_flag: Callable[[], bool] | None):
    if cancel_flag and cancel_flag():
        raise Cancelled("user cancelled")


# ---------------------------------------------------------------------------
# Multi-character helpers
# ---------------------------------------------------------------------------

def composite_reference_images(paths: list, out_path, target_h: int = 1024):
    """Paste character reference images side-by-side on a dark canvas."""
    out_path = Path(out_path)
    if not _PIL_OK:
        _shutil.copy(str(paths[0]), str(out_path))
        return out_path
    imgs = []
    for p in paths:
        img = _PILImage.open(p).convert("RGB")
        ratio = target_h / img.height
        imgs.append(img.resize((int(img.width * ratio), target_h), _PILImage.LANCZOS))
    total_w = sum(i.width for i in imgs)
    canvas = _PILImage.new("RGB", (total_w, target_h), (20, 20, 20))
    x = 0
    for img in imgs:
        canvas.paste(img, (x, 0))
        x += img.width
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(out_path), "JPEG", quality=92)
    return out_path


def _resolve_scene_ref(sc: dict, ep_dir: Path, i: int,
                       characters_lookup) -> "Path | None":
    """Return the best reference image for a scene (single or composite)."""
    explicit = sc.get("reference_image")
    if explicit and Path(explicit).exists():
        return Path(explicit)
    char_ids = sc.get("character_ids") or (
        [sc["character_id"]] if sc.get("character_id") else []
    )
    ref_paths = []
    for cid in char_ids:
        if not characters_lookup:
            continue
        ch = characters_lookup(int(cid))
        if ch:
            rp = ch.get("reference_image_path")
            if rp and Path(rp).exists():
                ref_paths.append(Path(rp))
    if not ref_paths:
        return None
    if len(ref_paths) == 1:
        return ref_paths[0]
    out = ep_dir / f"s{i:02d}_composite_ref.jpg"
    if not out.exists():
        composite_reference_images(ref_paths, out)
    return out


def _silence(out_path: Path, duration: int = 5) -> None:
    """Generate a silent MP3 of the given duration via ffmpeg."""
    _run_ffmpeg([
        "-f", "lavfi", "-i",
        "anullsrc=channel_layout=mono:sample_rate=44100",
        "-t", str(duration), "-c:a", "libmp3lame", "-q:a", "9",
        str(out_path),
    ], f"silence {out_path.name}")


# ---------------------------------------------------------------------------
# Virality Scorer (Higgsfield brain_activity — free, 0 credits)
# ---------------------------------------------------------------------------

def _run_virality_scorer(video_path: Path, ep_dir: Path) -> dict | None:
    """Run Higgsfield brain_activity on the final video. Returns scores dict or None."""
    import shutil
    hf_bin = shutil.which("higgsfield") or shutil.which("hf")
    if not hf_bin:
        return None

    report_path = ep_dir / "virality_report.json"

    create = subprocess.run(
        [hf_bin, "generate", "create", "brain_activity",
         "--video", str(video_path), "--json"],
        capture_output=True, text=True, timeout=120)
    if create.returncode != 0:
        raise RuntimeError(f"higgsfield create exit {create.returncode}: {create.stderr[:200]}")

    raw_create = create.stdout.strip()
    try:
        create_data = _json.loads(raw_create)
        if isinstance(create_data, list):
            job_id = create_data[0]
        elif isinstance(create_data, dict):
            job_id = create_data.get("id") or create_data.get("job_id")
        else:
            job_id = str(create_data)
    except (ValueError, _json.JSONDecodeError):
        job_id = raw_create.splitlines()[-1].strip()

    if not job_id:
        raise RuntimeError("higgsfield returned no job ID")

    wait = subprocess.run(
        [hf_bin, "generate", "wait", str(job_id),
         "--timeout", "5m", "--quiet", "--json"],
        capture_output=True, text=True, timeout=360)
    if wait.returncode != 0:
        raise RuntimeError(f"higgsfield wait exit {wait.returncode}: {wait.stderr[:200]}")

    raw = wait.stdout.strip()
    data = None
    try:
        data = _json.loads(raw)
    except (ValueError, _json.JSONDecodeError):
        for line in raw.splitlines():
            line = line.strip()
            if line.startswith("{"):
                data = _json.loads(line)
                break
    if not data:
        raise RuntimeError(f"Could not parse higgsfield output: {raw[:300]}")

    params = data.get("params", {}) if isinstance(data, dict) else {}
    analysis = params.get("analysis", {})
    summary = analysis.get("summary", {})

    scores = {
        "hook_strength": summary.get("peak_score"),
        "peak_attention_sec": summary.get("peak_second"),
        "sustain_score": summary.get("sustain_score"),
        "overall_score": summary.get("overall_score"),
        "distraction_risk": round(1.0 - summary["sustain_score"], 3) if summary.get("sustain_score") else None,
        "raw": data,
    }
    report_path.write_text(_json.dumps(scores, indent=2), encoding="utf-8")
    return scores


# ---------------------------------------------------------------------------
# Virality Feedback Analysis
# ---------------------------------------------------------------------------

VIRALITY_REGION_FIXES = {
    "visual_occipital": "more dramatic camera movement, close-up, expression change",
    "auditory_temporal": "stronger voice delivery, add dramatic pause",
    "language_frontotemporal": "sharper dialogue, add surprise or conflict",
    "frontoparietal_attention": "faster pacing, unexpected visual element",
    "default_mode": "add motion or conflict to keep viewer engaged",
}

VIRALITY_MIN_SCORE_DEFAULT = 0


def _analyze_virality_per_scene(
    virality: dict, scene_durations: list[float], log: Callable
) -> list[dict]:
    """Map per-second attention scores to scenes. Returns per-scene analysis."""
    raw = virality.get("raw", {})
    params = raw.get("params", {}) if isinstance(raw, dict) else {}
    analysis = params.get("analysis", {})
    frame_scores = analysis.get("global_scores_by_frame", [])
    timeline = analysis.get("timeline", {})
    time_secs = timeline.get("time_seconds", [])
    regions = {r["id"]: r for r in analysis.get("regions", [])}

    if not frame_scores or not scene_durations:
        return []

    scene_analyses = []
    cum_time = 0.0
    for i, dur in enumerate(scene_durations):
        scene_start = cum_time
        scene_end = cum_time + dur
        cum_time = scene_end

        frame_indices = [
            fi for fi, t in enumerate(time_secs)
            if scene_start <= t < scene_end
        ]
        if not frame_indices:
            scene_analyses.append({
                "scene": i + 1, "avg_score": None, "diagnosis": "no data",
                "weak_regions": [], "suggestion": ""})
            continue

        scene_scores = [frame_scores[fi] for fi in frame_indices]
        avg = sum(scene_scores) / len(scene_scores)

        weak_regions = []
        for rid, region in regions.items():
            vals = region.get("values_by_frame", [])
            r_scores = [vals[fi] for fi in frame_indices if fi < len(vals)]
            if not r_scores:
                continue
            r_avg = sum(r_scores) / len(r_scores)
            is_lower_better = region.get("lower_better", False)
            if is_lower_better:
                if r_avg > 0.6:
                    weak_regions.append((rid, r_avg, "high (viewer zoning out)"))
            else:
                if r_avg < 0.5:
                    weak_regions.append((rid, r_avg, "low"))

        suggestions = [VIRALITY_REGION_FIXES.get(wr[0], "") for wr in weak_regions]
        diagnosis = "strong" if avg >= 0.55 else "decent" if avg >= 0.45 else "weak"

        scene_analyses.append({
            "scene": i + 1,
            "avg_score": round(avg, 3),
            "diagnosis": diagnosis,
            "weak_regions": [(r, round(s, 3), note) for r, s, note in weak_regions],
            "suggestion": "; ".join(s for s in suggestions if s),
        })

    for sa in scene_analyses:
        if sa["avg_score"] is not None:
            log("virality", (
                f"  scene {sa['scene']}: {sa['avg_score']:.3f} "
                f"({sa['diagnosis']})"
                f"{' — ' + sa['suggestion'] if sa['suggestion'] else ''}"))

    return scene_analyses


def _invalidate_scene_downstream(ep_dir: Path, scene_idx: int) -> None:
    """Delete a scene's video clip + all downstream files to force regeneration."""
    i = scene_idx
    for pattern in [
        f"s{i:02d}.mp4", f"s{i:02d}_v*.mp4", f"s{i:02d}_lip.mp4",
        f"s{i:02d}.lipsync_in.mp4",
    ]:
        for f in ep_dir.glob(pattern):
            f.unlink(missing_ok=True)
    for name in ["concat_silent.mp4", "stitched.mp4", "with_music.mp4",
                  "final.mp4", "virality_report.json"]:
        (ep_dir / name).unlink(missing_ok=True)


def _enhance_motion_prompt(original: str, suggestion: str) -> str:
    """Add virality-boosting motion cues to an existing prompt."""
    if not suggestion:
        return original
    boost = suggestion.split(";")[0].strip()
    if boost.lower() in original.lower():
        return original
    return f"{original}, {boost}"


# ---------------------------------------------------------------------------
# Hybrid Mode — rapid-cut stills + selective i2v + character VO + word subs
# Replicates @lillemon3.5 format: mix of static image cuts and animated clips
# ---------------------------------------------------------------------------

# Ken Burns effect presets (ffmpeg zoompan filter strings)
# Each produces a 2-3s clip from a still image at 30fps, 720x1280 output
_KB_EFFECTS = [
    # Slow zoom in (center)
    "zoompan=z='min(zoom+0.0015,1.4)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=720x1280:fps=30",
    # Slow zoom out
    "zoompan=z='if(eq(on,1),1.4,max(zoom-0.0015,1.0))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=720x1280:fps=30",
    # Pan left to right + slight zoom
    "zoompan=z='min(zoom+0.0008,1.2)':x='if(eq(on,1),0,min(x+2,iw-iw/zoom))':y='ih/2-(ih/zoom/2)':d={frames}:s=720x1280:fps=30",
    # Pan right to left + slight zoom
    "zoompan=z='min(zoom+0.0008,1.2)':x='if(eq(on,1),iw,max(x-2,0))':y='ih/2-(ih/zoom/2)':d={frames}:s=720x1280:fps=30",
    # Zoom into upper third (face area)
    "zoompan=z='min(zoom+0.002,1.5)':x='iw/2-(iw/zoom/2)':y='ih/4-(ih/zoom/4)':d={frames}:s=720x1280:fps=30",
    # Slow push in bottom third
    "zoompan=z='min(zoom+0.0012,1.3)':x='iw/2-(iw/zoom/2)':y='ih*0.6-(ih/zoom*0.6)':d={frames}:s=720x1280:fps=30",
]


def _apply_ken_burns(image_path: Path, out_path: Path,
                     duration_s: float = 2.5) -> Path:
    """Apply a random Ken Burns zoom/pan effect to a still image."""
    frames = int(duration_s * 30)
    effect = _random.choice(_KB_EFFECTS).format(frames=frames)
    _run_ffmpeg([
        "-loop", "1", "-i", str(image_path),
        "-vf", effect,
        "-t", str(duration_s),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-r", "30",
        str(out_path),
    ], f"ken burns {out_path.name}")
    return out_path


def _get_audio_duration(path: Path) -> float:
    """Get duration of an audio file in seconds via ffprobe."""
    import subprocess, json
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_format", str(path)],
        capture_output=True, text=True,
    )
    info = json.loads(result.stdout)
    return float(info.get("format", {}).get("duration", 0))


def build_episode_hybrid(
    config: dict, out_dir: Path,
    characters_lookup=None,
    log: Callable = lambda *a: None,
    cost: Callable = lambda *a: None,
    cancel_flag=None,
    tts_provider: str = "elevenlabs",
    music_volume: float = 0.18,
    burn_subtitles: bool = True,
    video_model: str = "kling-v3",
) -> Path:
    """Hybrid pipeline: i2v with native audio for every scene.

    Replicates @lillemon3.5 / Fruit Love Island format:
    - 1 start-frame image per scene (Flux Kontext)
    - Kling 3.0 i2v with generate_audio=True for EVERY scene
    - Characters talk via dialogue in quotes in the prompt
    - Native lip sync + audio generated by Kling in one pass
    - No separate TTS — Kling does audio natively
    - Stitch clips → add subtitles → add music bed

    Scene config:
      image_prompt: str  — prompt for the start frame image
      motion_prompt: str — prompt for Kling i2v (include dialogue in quotes)
      duration: int      — clip length in seconds (5-10)
    """
    ep_dir = out_dir / config.get("slug", "episode")
    ep_dir.mkdir(parents=True, exist_ok=True)
    scenes = config["scenes"]

    def _ck(flag):
        if flag and callable(flag) and flag():
            raise Cancelled()
        if flag and hasattr(flag, "is_set") and flag.is_set():
            raise Cancelled()

    # ── 1. IMAGES — 1 start frame per scene ──
    log("images", "running")
    flux_count = 0
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        img_path = ep_dir / f"s{si:02d}.png"
        if not img_path.exists():
            prompt = sc.get("image_prompt", sc.get("start_prompt", ""))
            ref = _resolve_scene_ref(sc, ep_dir, si, characters_lookup)
            log("images", f"scene {si}/{len(scenes)}")
            try:
                flux_kontext_image(prompt, img_path, ref)
                flux_count += 1
            except Exception as e:
                log("images", f"ERR s{si}: {e}")
    if flux_count:
        cost("replicate", "flux-kontext", flux_count, "images",
             flux_count * PRICE_FLUX_KONTEXT)
    log("images", f"done — {flux_count} generated")

    # ── 2. ANIMATE — i2v with native audio for EVERY scene ──
    use_model = config.get("video_model", video_model)
    log("animate", f"running ({use_model})")
    gen_secs = 0
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        vid_path = ep_dir / f"s{si:02d}_vid.mp4"
        img_path = ep_dir / f"s{si:02d}.png"
        if vid_path.exists() or not img_path.exists():
            if vid_path.exists():
                log("animate", f"scene {si} cached")
            continue
        dur = int(sc.get("duration", 5))
        motion = sc.get("motion_prompt", sc.get("start_prompt", ""))
        log("animate", f"scene {si}/{len(scenes)} → {use_model} {dur}s")
        try:
            if use_model == "seedance":
                seedance_i2v(img_path, motion, vid_path, duration=dur)
            else:
                kling_v3_i2v(img_path, motion, vid_path,
                             duration=dur, generate_audio=True)
            gen_secs += dur
        except Exception as e:
            err_msg = str(e).lower()
            if use_model == "seedance" and "copyright" in err_msg:
                log("animate", f"s{si} copyright block → fallback Kling 3.0")
                try:
                    kling_v3_i2v(img_path, motion, vid_path,
                                 duration=dur, generate_audio=True)
                    gen_secs += dur
                except Exception as e2:
                    log("animate", f"ERR s{si} Kling fallback: {e2}, Ken Burns")
                    _apply_ken_burns(img_path, vid_path, duration_s=float(dur))
            else:
                log("animate", f"ERR s{si}: {e}, fallback Ken Burns")
                _apply_ken_burns(img_path, vid_path, duration_s=float(dur))
    if gen_secs:
        price = (PRICE_SEEDANCE_FAST_PER_SEC if use_model == "seedance"
                 else PRICE_KLING_V3_PER_SEC)
        cost("replicate", use_model, gen_secs, "seconds", gen_secs * price)
    log("animate", f"done — {len(scenes)} scenes, {gen_secs}s video")

    # ── 2.5. TTS DIALOGUE — per-character ElevenLabs voices ──
    tts_mode = config.get("tts_voiceover", False)
    if tts_mode:
        log("tts", "generating dialogue")
        scene_vos: list[Path] = []
        for si, sc in enumerate(scenes, 1):
            vo_path = ep_dir / f"s{si:02d}_vo.mp3"
            if not vo_path.exists():
                dialogue = sc.get("dialogue") or []
                if dialogue:
                    line_paths: list[Path] = []
                    for j, entry in enumerate(dialogue):
                        text = (entry.get("line") or "").strip()
                        if not text:
                            continue
                        line_p = ep_dir / f"s{si:02d}_line{j:02d}.mp3"
                        if not line_p.exists():
                            voice = DEFAULT_VOICE_ID
                            cid = entry.get("character_id")
                            if cid and characters_lookup:
                                ch = characters_lookup(int(cid))
                                if ch and ch.get("voice_id"):
                                    voice = ch["voice_id"]
                            tts_generate(text, line_p, voice_id=voice,
                                         provider=tts_provider)
                        line_paths.append(line_p)
                    if line_paths:
                        if len(line_paths) == 1:
                            _shutil.copy(str(line_paths[0]), str(vo_path))
                        else:
                            concat_audios(line_paths, vo_path, gap_s=0.2)
                    else:
                        _silence(vo_path, int(sc.get("duration", 4)))
                else:
                    # Fallback: single vo_text (narrator style)
                    vo_text = sc.get("vo_text", "")
                    if vo_text:
                        voice = sc.get("voice_id") or config.get("voice_id") or DEFAULT_VOICE_ID
                        tts_generate(vo_text, vo_path, voice_id=voice,
                                     provider=tts_provider)
                    else:
                        _silence(vo_path, int(sc.get("duration", 4)))
            scene_vos.append(vo_path)
        # Concat all scene VOs into one track
        full_vo = ep_dir / "tts_voiceover.mp3"
        if not full_vo.exists():
            concat_audios(scene_vos, full_vo, gap_s=0.15)
        log("tts", "done")

    # ── 3. STITCH — trim dead space + normalize + concat all clips ──
    log("stitch", "assembling")
    segments: list[Path] = []
    for si in range(1, len(scenes) + 1):
        _ck(cancel_flag)
        vid_path = ep_dir / f"s{si:02d}_vid.mp4"
        seg_path = ep_dir / f"seg_{si:02d}.mp4"
        if not seg_path.exists() and vid_path.exists():
            # Strip Kling audio if we're using TTS voiceover
            audio_args = (["-an"] if tts_mode
                         else ["-c:a", "aac", "-b:a", "192k", "-ar", "44100"])
            # Trim leading silence (dead space) from Kling clips —
            # detect audio start and skip to 50ms before first sound
            trim_args: list[str] = []
            if not tts_mode:
                try:
                    import subprocess as _sp
                    detect = _sp.run([
                        "ffmpeg", "-i", str(vid_path), "-af",
                        "silencedetect=noise=-35dB:d=0.15",
                        "-f", "null", "-"
                    ], capture_output=True, text=True, timeout=30)
                    stderr = detect.stderr
                    # Find first silence_end (= where audio actually starts)
                    import re as _re
                    ends = _re.findall(r"silence_end:\s*([\d.]+)", stderr)
                    if ends and float(ends[0]) > 0.1:
                        start = max(0, float(ends[0]) - 0.05)
                        if start < 1.5:  # Only trim if <1.5s dead space
                            trim_args = ["-ss", f"{start:.3f}"]
                except Exception:
                    pass  # Skip trim on error, use full clip
            _run_ffmpeg([
                *trim_args,
                "-i", str(vid_path),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                "-vf", "scale=720:1280:force_original_aspect_ratio=decrease,"
                       "pad=720:1280:(ow-iw)/2:(oh-ih)/2",
                *audio_args,
                str(seg_path),
            ], f"normalize seg {si}")
        if seg_path.exists():
            segments.append(seg_path)

    stitched = ep_dir / "stitched.mp4"
    if not stitched.exists() and segments:
        concat_file = ep_dir / "seg_concat.txt"
        with open(concat_file, "w") as f:
            for seg in segments:
                f.write(f"file '{seg.resolve()}'\n")
        _run_ffmpeg([
            "-f", "concat", "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy", str(stitched),
        ], "concat segments")
    log("stitch", f"done — {len(segments)} clips")

    # ── 4. EXTRACT AUDIO — for subtitles + music mixing ──
    extracted_audio = ep_dir / "extracted_vo.mp3"
    if tts_mode:
        # In TTS mode, use the pre-generated TTS voiceover
        tts_vo = ep_dir / "tts_voiceover.mp3"
        if tts_vo.exists():
            _shutil.copy(str(tts_vo), str(extracted_audio))
    elif not extracted_audio.exists() and stitched.exists():
        _run_ffmpeg([
            "-i", str(stitched), "-vn",
            "-c:a", "libmp3lame", "-b:a", "192k",
            str(extracted_audio),
        ], "extract audio")

    # ── 5. SUBTITLES — word-by-word from extracted audio ──
    final_path = ep_dir / "final.mp4"
    if not final_path.exists() and burn_subtitles and extracted_audio.exists():
        log("subtitles", "word-by-word burn")
        try:
            words = subs_mod.transcribe_to_words(extracted_audio)
            if words:
                ass_path = ep_dir / "subs_word.ass"
                _build_word_subs_ass(words, ass_path)
                subs_mod.burn_subtitles(stitched, ass_path, final_path)
                log("subtitles", "done")
            else:
                _shutil.copy(str(stitched), str(final_path))
                log("subtitles", "no words detected")
        except Exception as e:
            log("subtitles", f"error: {e}")
            _shutil.copy(str(stitched), str(final_path))
    elif not final_path.exists():
        _shutil.copy(str(stitched), str(final_path))

    # ── 6. SFX — shutter between cuts, riser before climax ──
    if final_path.exists() and len(scenes) > 1:
        sfx_out = ep_dir / "final_sfx.mp4"
        if not sfx_out.exists():
            try:
                _add_sfx_at_cuts(final_path, sfx_out, scenes)
                _shutil.move(str(sfx_out), str(final_path))
                log("sfx", "done — shutter + riser")
            except Exception as e:
                log("sfx", f"skip: {e}")

    # ── 7. MUSIC BED — mix under existing audio ──
    if final_path.exists():
        music_out = ep_dir / "final_music.mp4"
        if not music_out.exists():
            try:
                track = music_mod.pick_track(config.get("music_track") or config.get("template_id"))
                if track and extracted_audio.exists():
                    music_mod.mix_music_under_vo(
                        final_path, extracted_audio, track,
                        music_out, music_volume=music_volume)
                    _shutil.move(str(music_out), str(final_path))
                    log("music", f"done — {track.name}")
                else:
                    log("music", "skip — no tracks in music_library/")
            except Exception as e:
                log("music", f"skip: {e}")

    log("done", str(final_path))
    return final_path


# Keep montage as alias for backward compat
build_episode_montage = build_episode_hybrid

# SFX asset paths
SFX_DIR = Path(__file__).parent / "music_library" / "sfx"
SFX_SHUTTER = SFX_DIR / "shutter.mp3"
SFX_RISER = SFX_DIR / "riser.mp3"


def _add_sfx_at_cuts(video_in: Path, video_out: Path,
                     scenes: list[dict]) -> Path:
    """Overlay shutter SFX at scene transition points + riser before last scene.

    Works with existing video audio (doesn't strip it).
    Calculates cut timestamps from scene durations.
    """
    if not SFX_SHUTTER.exists():
        _shutil.copy(str(video_in), str(video_out))
        return video_out

    # Calculate timestamps where scenes transition
    cut_times: list[float] = []
    t = 0.0
    for sc in scenes[:-1]:
        t += float(sc.get("duration", 5))
        cut_times.append(t)

    if not cut_times:
        _shutil.copy(str(video_in), str(video_out))
        return video_out

    # Build ffmpeg filter: overlay SFX at each cut point
    inputs = ["-i", str(video_in), "-i", str(SFX_SHUTTER)]
    filter_parts = ["[0:a]aformat=sample_fmts=fltp:sample_rates=44100[main]"]

    # Shutter at each cut
    for i, ct in enumerate(cut_times):
        delay_ms = int(ct * 1000)
        filter_parts.append(
            f"[1:a]adelay={delay_ms}|{delay_ms},aformat=sample_fmts=fltp:sample_rates=44100[shutter{i}]"
        )

    # Riser before last scene (1.5s before the last cut)
    riser_idx = None
    if SFX_RISER.exists() and len(cut_times) >= 2:
        inputs.extend(["-i", str(SFX_RISER)])
        riser_time = max(0, cut_times[-1] - 1.5)
        riser_ms = int(riser_time * 1000)
        riser_idx = len(cut_times)
        filter_parts.append(
            f"[2:a]adelay={riser_ms}|{riser_ms},aformat=sample_fmts=fltp:sample_rates=44100[riser]"
        )

    # Mix all together
    mix_inputs = "[main]"
    for i in range(len(cut_times)):
        mix_inputs += f"[shutter{i}]"
    if riser_idx is not None:
        mix_inputs += "[riser]"
    n_inputs = 1 + len(cut_times) + (1 if riser_idx is not None else 0)
    filter_parts.append(f"{mix_inputs}amix=inputs={n_inputs}:duration=first:dropout_transition=0[out]")

    filter_complex = ";".join(filter_parts)
    _run_ffmpeg([
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "0:v", "-map", "[out]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", str(video_out),
    ], "add SFX at cuts")
    return video_out


def build_episode_flashloop(
    config: dict, out_dir: Path,
    characters_lookup=None,
    log: Callable = lambda *a: None,
    cost: Callable = lambda *a: None,
    cancel_flag=None,
    tts_provider: str = "elevenlabs",
    music_volume: float = 0.18,
    video_model: str = "kling-v3",
) -> Path:
    """Flashloop-style pipeline: per-character TTS + i2v + ASS captions + SFX.

    Replicates the exact Flashloop drama workflow:
    1. IMAGES  — Flux Kontext keyframe per scene (with character refs)
    2. VIDEO   — Kling 3.0 i2v animation (audio stripped, video only)
    3. VOICE   — Per-character ElevenLabs TTS dialogue
    4. CAPTION — TikTok-style bouncing ASS subtitles (Whisper alignment)
    5. SFX     — Shutter between cuts, riser before climax
    6. MUSIC   — BGM ducked under voice at music_volume
    7. ASSEMBLY — ffmpeg stitch: video(muted) + TTS + captions + SFX + music

    Scene config:
      image_prompt: str        — Flux prompt for start frame
      motion_prompt: str       — Kling i2v prompt (motion/action only)
      duration: int            — clip length (5-10s)
      dialogue: list[dict]     — [{"line": str, "character_id": int}, ...]
    """
    ep_dir = out_dir / config.get("slug", "episode")
    ep_dir.mkdir(parents=True, exist_ok=True)
    scenes = config["scenes"]

    def _ck(flag):
        if flag and callable(flag) and flag():
            raise Cancelled()
        if flag and hasattr(flag, "is_set") and flag.is_set():
            raise Cancelled()

    # ── 1. IMAGES — per-scene keyframes ──
    log("images", "running")
    flux_count = 0
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        img_path = ep_dir / f"s{si:02d}.png"
        if not img_path.exists():
            prompt = sc.get("image_prompt", "")
            ref = _resolve_scene_ref(sc, ep_dir, si, characters_lookup)
            log("images", f"scene {si}/{len(scenes)}")
            try:
                flux_kontext_image(prompt, img_path, ref)
                flux_count += 1
            except Exception as e:
                log("images", f"ERR s{si}: {e}")
    if flux_count:
        cost("replicate", "flux-kontext", flux_count, "images",
             flux_count * PRICE_FLUX_KONTEXT)
    log("images", f"done — {flux_count} generated")

    # ── 2. VIDEO — animate keyframes (Kling i2v, audio NOT used) ──
    use_model = config.get("video_model", video_model)
    log("animate", f"running ({use_model})")
    gen_secs = 0
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        vid_path = ep_dir / f"s{si:02d}_vid.mp4"
        img_path = ep_dir / f"s{si:02d}.png"
        if vid_path.exists() or not img_path.exists():
            continue
        dur = int(sc.get("duration", 8))
        motion = sc.get("motion_prompt", "")
        log("animate", f"scene {si}/{len(scenes)} → {use_model} {dur}s")
        try:
            kling_v3_i2v(img_path, motion, vid_path,
                         duration=dur, generate_audio=True)
            gen_secs += dur
        except Exception as e:
            log("animate", f"ERR s{si}: {e}, fallback Ken Burns")
            _apply_ken_burns(img_path, vid_path, duration_s=float(dur))
    if gen_secs:
        price = PRICE_KLING_V3_PER_SEC
        cost("replicate", use_model, gen_secs, "seconds", gen_secs * price)
    log("animate", f"done — {len(scenes)} scenes, {gen_secs}s video")

    # ── 3. VOICE — per-character ElevenLabs TTS dialogue ──
    log("voice", "generating per-character dialogue")
    scene_vos: list[Path] = []
    tts_chars = 0
    for si, sc in enumerate(scenes, 1):
        _ck(cancel_flag)
        vo_path = ep_dir / f"s{si:02d}_vo.mp3"
        if not vo_path.exists():
            dialogue = sc.get("dialogue") or []
            if dialogue:
                line_paths: list[Path] = []
                for j, entry in enumerate(dialogue):
                    text = (entry.get("line") or "").strip()
                    if not text:
                        continue
                    line_p = ep_dir / f"s{si:02d}_line{j:02d}.mp3"
                    if not line_p.exists():
                        voice = DEFAULT_VOICE_ID
                        cid = entry.get("character_id")
                        if cid and characters_lookup:
                            ch = characters_lookup(int(cid))
                            if ch and ch.get("voice_id"):
                                voice = ch["voice_id"]
                        tts_generate(text, line_p, voice_id=voice,
                                     provider=tts_provider)
                        tts_chars += len(text)
                    line_paths.append(line_p)
                if line_paths:
                    if len(line_paths) == 1:
                        _shutil.copy(str(line_paths[0]), str(vo_path))
                    else:
                        concat_audios(line_paths, vo_path, gap_s=LINE_GAP_S)
                else:
                    _silence(vo_path, int(sc.get("duration", 5)))
            else:
                vo_text = sc.get("vo_text", "")
                if vo_text:
                    voice = (sc.get("voice_id") or config.get("voice_id")
                             or DEFAULT_VOICE_ID)
                    tts_generate(vo_text, vo_path, voice_id=voice,
                                 provider=tts_provider)
                    tts_chars += len(vo_text)
                else:
                    _silence(vo_path, int(sc.get("duration", 5)))
        scene_vos.append(vo_path)
    if tts_chars:
        cost("elevenlabs", "tts", tts_chars, "characters",
             tts_chars * PRICE_ELEVENLABS_PER_CHAR)
    # Full VO track (all scenes concatenated)
    full_vo = ep_dir / "tts_full.mp3"
    if not full_vo.exists() and scene_vos:
        concat_audios(scene_vos, full_vo, gap_s=SCENE_GAP_S)
    log("voice", f"done — {len(scene_vos)} scenes, {tts_chars} chars")

    # ── 4. STITCH — normalize video segments (strip audio) ──
    log("stitch", "assembling (video only, audio stripped)")
    segments: list[Path] = []
    for si in range(1, len(scenes) + 1):
        _ck(cancel_flag)
        vid_path = ep_dir / f"s{si:02d}_vid.mp4"
        seg_path = ep_dir / f"seg_{si:02d}.mp4"
        if not seg_path.exists() and vid_path.exists():
            _run_ffmpeg([
                "-i", str(vid_path),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                "-vf", "scale=720:1280:force_original_aspect_ratio=decrease,"
                       "pad=720:1280:(ow-iw)/2:(oh-ih)/2",
                "-an",  # STRIP audio — we use TTS instead
                str(seg_path),
            ], f"normalize seg {si}")
        if seg_path.exists():
            segments.append(seg_path)
    stitched = ep_dir / "stitched_mute.mp4"
    if not stitched.exists() and segments:
        concat_file = ep_dir / "seg_concat.txt"
        with open(concat_file, "w") as f:
            for seg in segments:
                f.write(f"file '{seg.resolve()}'\n")
        _run_ffmpeg([
            "-f", "concat", "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy", str(stitched),
        ], "concat muted segments")
    log("stitch", f"done — {len(segments)} clips")

    # ── 5. CAPTIONS — TikTok-style bouncing ASS from TTS audio ──
    ass_path = ep_dir / "subs_tiktok.ass"
    subbed = ep_dir / "subbed.mp4"
    if not subbed.exists() and stitched.exists() and full_vo.exists():
        log("captions", "generating TikTok-style ASS")
        try:
            words = subs_mod.transcribe_to_words(full_vo)
            if words:
                _build_word_subs_ass(words, ass_path, style="tiktok")
                subs_mod.burn_subtitles(stitched, ass_path, subbed)
                log("captions", "done")
            else:
                _shutil.copy(str(stitched), str(subbed))
                log("captions", "no words detected")
        except Exception as e:
            log("captions", f"error: {e}")
            _shutil.copy(str(stitched), str(subbed))
    elif not subbed.exists():
        if stitched.exists():
            _shutil.copy(str(stitched), str(subbed))

    # ── 6. SFX — shutter between cuts, riser before climax ──
    sfx_vo = ep_dir / "vo_with_sfx.mp3"
    if not sfx_vo.exists() and full_vo.exists():
        log("sfx", "adding shutter + riser")
        try:
            _mix_sfx_into_vo(scene_vos, full_vo, sfx_vo, scenes)
            log("sfx", "done")
        except Exception as e:
            log("sfx", f"skip: {e}")
            _shutil.copy(str(full_vo), str(sfx_vo))
    elif not sfx_vo.exists() and full_vo.exists():
        _shutil.copy(str(full_vo), str(sfx_vo))

    # ── 7. ASSEMBLY — mux video + TTS(+SFX) + music ──
    final_path = ep_dir / "final.mp4"
    audio_track = sfx_vo if sfx_vo.exists() else full_vo
    if not final_path.exists() and subbed.exists():
        log("assembly", "final mix: video + voice + music")
        track = music_mod.pick_track(
            config.get("music_track") or config.get("template_id"))
        if track and audio_track.exists():
            _run_ffmpeg([
                "-i", str(subbed),          # 0: captioned video (no audio)
                "-i", str(audio_track),     # 1: TTS dialogue + SFX
                "-i", str(track),           # 2: music
                "-filter_complex",
                f"[2:a]volume={music_volume}[m];"
                f"[1:a][m]amix=inputs=2:duration=first:"
                f"dropout_transition=2[a]",
                "-map", "0:v", "-map", "[a]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest", str(final_path),
            ], "final assembly: video + voice + music")
            log("music", f"done — {track.name}")
        elif audio_track.exists():
            _run_ffmpeg([
                "-i", str(subbed),
                "-i", str(audio_track),
                "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest", str(final_path),
            ], "final assembly: video + voice (no music)")
        else:
            _shutil.copy(str(subbed), str(final_path))
    elif not final_path.exists():
        if subbed.exists():
            _shutil.copy(str(subbed), str(final_path))

    log("done", str(final_path))
    return final_path


def _mix_sfx_into_vo(scene_vos: list[Path], full_vo: Path,
                      out_path: Path, scenes: list[dict]) -> Path:
    """Insert shutter SFX between scene dialogue and riser before last scene."""
    if not SFX_SHUTTER.exists():
        _shutil.copy(str(full_vo), str(out_path))
        return out_path

    # Build a concat list: vo1 + shutter + vo2 + shutter + ... + riser + voN
    parts: list[Path] = []
    for i, vo in enumerate(scene_vos):
        if not vo.exists():
            continue
        # Add riser before the last scene
        is_last = (i == len(scene_vos) - 1)
        if is_last and SFX_RISER.exists() and len(scene_vos) > 2:
            parts.append(SFX_RISER)
        parts.append(vo)
        # Add shutter between scenes (not after last)
        if not is_last and SFX_SHUTTER.exists():
            parts.append(SFX_SHUTTER)

    if not parts:
        _shutil.copy(str(full_vo), str(out_path))
        return out_path

    concat_file = out_path.parent / "sfx_concat.txt"
    with open(concat_file, "w") as f:
        for p in parts:
            f.write(f"file '{p.resolve()}'\n")
    _run_ffmpeg([
        "-f", "concat", "-safe", "0",
        "-i", str(concat_file),
        "-c:a", "libmp3lame", "-b:a", "192k",
        str(out_path),
    ], "concat VO + SFX")
    return out_path


def _build_word_subs_ass(words: list[dict], out_path: Path,
                         style: str = "tiktok") -> Path:
    """Build ASS subtitle file with TikTok-style bouncing karaoke captions.

    Styles:
      - 'tiktok': Bold white text with pop-in scale animation + yellow highlight
      - 'basic': Simple white Impact text (legacy)
    """
    if style == "basic":
        header = (
            "[Script Info]\nScriptType: v4.00+\n"
            "PlayResX: 720\nPlayResY: 1280\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,Impact,72,&H00FFFFFF,&H000000FF,&H00000000,"
            "&H80000000,1,0,0,0,100,100,0,0,1,4,0,5,10,10,10,1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, "
            "MarginL, MarginR, MarginV, Effect, Text\n"
        )
        events = []
        for w in words:
            word = w["word"].upper()
            if not word:
                continue
            start, end = w["start"], w["end"]
            events.append(
                f"Dialogue: 0,{_ass_ts(start)},{_ass_ts(end)},"
                f"Default,,0,0,0,,{word}\n"
            )
        out_path.write_text(header + "".join(events), encoding="utf-8")
        return out_path

    # TikTok bouncing karaoke style
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        "PlayResX: 720\nPlayResY: 1280\n"
        "WrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # Main word style: bold white, thick black outline, centered
        "Style: Word,Montserrat,78,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H00000000,1,0,0,0,100,100,2,0,1,5,2,5,10,10,60,1\n"
        # Highlight style: yellow pop for active word
        "Style: Active,Montserrat,78,&H0000FFFF,&H000000FF,&H00000000,"
        "&H00000000,1,0,0,0,100,100,2,0,1,5,2,5,10,10,60,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, "
        "MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events = []
    # Pop-in + scale animation: {\fscx110\fscy110\t(0,80,\fscx100\fscy100)}
    POP_IN = r"{\fscx115\fscy115\t(0,60,\fscx100\fscy100)}"
    for w in words:
        word = w["word"].upper()
        if not word:
            continue
        start, end = w["start"], w["end"]
        ts_s, ts_e = _ass_ts(start), _ass_ts(end)
        # Active word with pop-in animation (yellow highlight)
        events.append(
            f"Dialogue: 1,{ts_s},{ts_e},Active,,0,0,0,,{POP_IN}{word}\n"
        )
    out_path.write_text(header + "".join(events), encoding="utf-8")
    return out_path


def _ass_ts(seconds: float) -> str:
    """Format seconds as ASS timestamp H:MM:SS.CC."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


# ---------------------------------------------------------------------------
# Comic Grid Mode — 9-panel storyboard + Seedance 2.0 Fast animation
# ---------------------------------------------------------------------------

def build_comic_grid_prompt(scenes: list[dict], characters_lookup) -> str:
    """Build a GPT Image 2 prompt for a 3x3 nine-panel comic page."""
    panel_descriptions = []
    positions = [
        "top-left", "top-center", "top-right",
        "middle-left", "middle-center", "middle-right",
        "bottom-left", "bottom-center", "bottom-right",
    ]
    for i, sc in enumerate(scenes[:9]):
        pos = positions[i] if i < len(positions) else f"panel {i+1}"
        char_names = []
        char_ids = sc.get("character_ids") or (
            [sc["character_id"]] if sc.get("character_id") else []
        )
        for cid in char_ids:
            if characters_lookup:
                ch = characters_lookup(int(cid))
                if ch:
                    char_names.append(ch.get("name", f"Character {cid}"))
        chars_str = " and ".join(char_names) if char_names else "the character"
        dialogue = sc.get("dialogue", [])
        line = dialogue[0]["line"] if dialogue else ""
        scene_desc = sc.get("end_prompt", sc.get("start_prompt", ""))
        panel_descriptions.append(
            f"Panel {i+1} ({pos}): {chars_str} — {scene_desc}"
            + (f' Saying: "{line}"' if line else "")
        )
    panels_text = "\n".join(panel_descriptions)
    return (
        f"A cinematic 3x3 comic book page with {len(scenes[:9])} panels depicting "
        f"a hood drama scene. Read order: left-to-right, top-to-bottom.\n\n"
        f"{panels_text}\n\n"
        "Style: 3D Pixar-style cartoon, dramatic cinematic lighting, "
        "bold black panel borders with thin white gutters, "
        "consistent character appearance across all panels, "
        "each character is visually distinct and recognizable, "
        "urban hood aesthetic, gold chains, streetwear, dramatic expressions, "
        "9:16 vertical aspect ratio, high resolution, hyperrealistic detail."
    )


def build_comic_grid_motion_prompt(scenes: list[dict]) -> str:
    """Build a Seedance motion prompt with native audio dialogue."""
    parts = []
    for i, sc in enumerate(scenes[:9]):
        dialogue = sc.get("dialogue", [])
        if dialogue:
            line = dialogue[0]["line"]
            parts.append(f'Panel {i+1}: Character says: "{line}"')
        motion = sc.get("motion_prompt", "")
        if motion:
            parts.append(f"Panel {i+1} camera: {motion}")
    motion_text = " ".join(parts)
    return (
        "Cinematic comic drama animation. Each panel comes alive sequentially. "
        "Dramatic camera movements between panels. Characters move, emote, and talk. "
        f"{motion_text} "
        "Style: 3D Pixar cartoon, dramatic lighting, urban hood aesthetic, "
        "smooth transitions between panels, cinematic energy."
    )


def build_episode_comic_grid(
    config: dict, out_dir: Path,
    characters_lookup=None,
    log: Callable = lambda *a: None,
    cost: Callable = lambda *a: None,
    cancel_flag=None,
) -> Path:
    """Comic grid pipeline: 1 storyboard image + 1 Seedance video = 1 episode.

    Much cheaper and faster than per-scene pipeline. Solves character
    consistency and multi-character framing automatically.
    """
    ep_dir = out_dir / config.get("slug", "episode")
    ep_dir.mkdir(parents=True, exist_ok=True)
    scenes = config["scenes"]

    def _check_cancel(flag):
        if flag and callable(flag) and flag():
            raise Cancelled()
        if flag and hasattr(flag, 'is_set') and flag.is_set():
            raise Cancelled()

    # ----- 1. Generate 9-panel storyboard with GPT Image 2 -----
    grid_path = ep_dir / "storyboard_grid.png"
    if not grid_path.exists():
        log("grid", "generating 9-panel storyboard")
        _check_cancel(cancel_flag)
        grid_prompt = build_comic_grid_prompt(scenes, characters_lookup)
        # Use character reference images as input
        ref_paths = []
        seen_chars = set()
        for sc in scenes[:9]:
            char_ids = sc.get("character_ids") or (
                [sc["character_id"]] if sc.get("character_id") else []
            )
            for cid in char_ids:
                if cid in seen_chars:
                    continue
                seen_chars.add(cid)
                if characters_lookup:
                    ch = characters_lookup(int(cid))
                    if ch:
                        rp = ch.get("reference_image_path")
                        if rp and Path(rp).exists():
                            ref_paths.append(Path(rp))
        # Composite all character refs into one reference sheet
        composite_ref = None
        if ref_paths:
            if len(ref_paths) == 1:
                composite_ref = ref_paths[0]
            else:
                composite_ref = ep_dir / "char_ref_composite.jpg"
                if not composite_ref.exists():
                    composite_reference_images(ref_paths, composite_ref)
        # Generate grid with GPT Image 2
        replicate_gpt_image(grid_prompt, grid_path, composite_ref)
        cost("replicate", "gpt-image-2", 1, "images", PRICE_GPT_IMAGE)
        log("grid", "storyboard done")
    else:
        log("grid", "storyboard exists, skipping")

    # ----- 2. Generate VO audio (still use ElevenLabs for quality control) -----
    vo_path = ep_dir / "vo_combined.mp3"
    if not vo_path.exists():
        log("audio", "generating character VO")
        _check_cancel(cancel_flag)
        vo_parts = []
        total_chars = 0
        for i, sc in enumerate(scenes, 1):
            scene_vo = ep_dir / f"s{i:02d}_vo.mp3"
            if not scene_vo.exists():
                dialogue = sc.get("dialogue", [])
                if not dialogue:
                    _silence(scene_vo, 3)
                    continue
                line_audios = []
                for d in dialogue:
                    char_id = d.get("character_id")
                    voice = DEFAULT_VOICE_ID
                    if char_id and characters_lookup:
                        ch = characters_lookup(int(char_id))
                        if ch and ch.get("voice_id"):
                            voice = ch["voice_id"]
                    text = d["line"]
                    total_chars += len(text)
                    line_path = ep_dir / f"s{i:02d}_line{len(line_audios)}.mp3"
                    if not line_path.exists():
                        elevenlabs_tts(text, line_path, voice_id=voice)
                    line_audios.append(line_path)
                if len(line_audios) == 1:
                    _shutil.copy(str(line_audios[0]), str(scene_vo))
                else:
                    concat_list = ep_dir / f"s{i:02d}_concat.txt"
                    with open(concat_list, "w") as f:
                        for la in line_audios:
                            f.write(f"file '{la.name}'\n")
                    _run_ffmpeg([
                        "-f", "concat", "-safe", "0",
                        "-i", str(concat_list), "-c", "copy", str(scene_vo)
                    ], f"concat scene {i} VO")
            vo_parts.append(scene_vo)
        # Combine all scene VOs with gaps
        concat_all = ep_dir / "vo_concat.txt"
        gap_path = ep_dir / "scene_gap.mp3"
        _silence(gap_path, int(SCENE_GAP_S))
        with open(concat_all, "w") as f:
            for j, vp in enumerate(vo_parts):
                f.write(f"file '{vp.name}'\n")
                if j < len(vo_parts) - 1:
                    f.write(f"file '{gap_path.name}'\n")
        _run_ffmpeg([
            "-f", "concat", "-safe", "0",
            "-i", str(concat_all), "-c", "copy", str(vo_path)
        ], "concat all VO")
        if total_chars:
            cost("elevenlabs", ELEVENLABS_MODEL, total_chars, "characters",
                 total_chars * PRICE_ELEVENLABS_PER_CHAR)
        log("audio", "done")
    else:
        log("audio", "VO exists, skipping")

    # ----- 3. Animate storyboard with Kling (Seedance has copyright filter) -----
    video_path = ep_dir / "grid_animated.mp4"
    if not video_path.exists():
        log("video", "animating storyboard with Kling")
        _check_cancel(cancel_flag)
        motion_prompt = build_comic_grid_motion_prompt(scenes)
        duration = 10 if len(scenes) <= 6 else 10
        # Kling i2v needs start + end image — use same grid for both
        kling_i2v(grid_path, grid_path, motion_prompt, video_path,
                  duration=duration, aspect="9:16")
        cost("replicate", "kling-v2.5-turbo-pro", duration, "seconds",
             duration * PRICE_KLING_PER_SEC)
        log("video", "done")
    else:
        log("video", "video exists, skipping")

    # ----- 4. Mux VO onto video -----
    final_path = ep_dir / "final.mp4"
    if not final_path.exists():
        log("stitch", "muxing VO + video")
        _run_ffmpeg([
            "-i", str(video_path), "-i", str(vo_path),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", str(final_path),
        ], "mux VO onto Seedance video")
        log("stitch", "done")

    # ----- 5. Subtitles -----
    subbed_path = ep_dir / "final_subbed.mp4"
    if not subbed_path.exists() and final_path.exists():
        log("subtitles", "running")
        try:
            subs_mod.burn_subtitles(final_path, subbed_path)
            # Replace final with subbed version
            _shutil.move(str(subbed_path), str(final_path))
        except Exception as e:
            log("subtitles", f"error: {e}")
    log("subtitles", "done")

    # ----- 6. Platform export -----
    log("export", "running")
    export_dir = ep_dir / "exports"
    export_dir.mkdir(exist_ok=True)
    platforms_mod.export_all(final_path, export_dir)
    log("export", "done")

    return final_path


# ---------------------------------------------------------------------------
# Pre-Generation Virality Optimization
# ---------------------------------------------------------------------------

HOOK_MOTION_BOOSTS = [
    "sudden dramatic zoom in",
    "quick whip pan reveal",
    "slam cut to close-up",
    "fast push in with camera shake",
]

MID_MOTION_BOOSTS = [
    "slow dramatic dolly",
    "smooth arc around subject",
    "tension-building creep forward",
    "slow reveal pan",
]

PEAK_MOTION_BOOSTS = [
    "explosive camera pull-back",
    "dramatic crash zoom",
    "fast tracking shot with energy",
    "snap zoom to reaction face",
]

VISUAL_KEYWORDS_HIGH_ENGAGEMENT = [
    "extreme close-up", "dramatic lighting contrast",
    "emotional expression", "sudden movement",
    "eye contact with camera", "dynamic pose change",
]


def _virality_preoptimize(scenes: list[dict], log: Callable) -> list[dict]:
    """Boost all scene prompts with virality-proven patterns BEFORE generation.

    Uses attention curve science:
      - Scene 1 (hook): needs pattern interrupt in first 2s — fast dramatic motion
      - Mid scenes: sustain via tension, slower cinematic movement
      - Final scene: peak payoff — explosive or emotional climax
    """
    n = len(scenes)
    if n == 0:
        return scenes

    import random
    random.seed(hash(str(scenes[0].get("end_prompt", ""))) % 2**32)

    for i, sc in enumerate(scenes):
        motion = sc.get("motion_prompt", "")
        end_prompt = sc.get("end_prompt", "")

        if i == 0:
            # HOOK — first scene must grab in <2s
            if not any(kw in motion.lower() for kw in ["zoom", "slam", "whip", "crash", "fast"]):
                boost = random.choice(HOOK_MOTION_BOOSTS)
                motion = f"{boost}, {motion}" if motion else boost
                log("virality-prep", f"  scene 1 (hook): +{boost}")

            # Visual prompt: ensure dramatic framing
            if not any(kw in end_prompt.lower() for kw in ["close-up", "extreme", "dramatic"]):
                end_prompt = f"{end_prompt}, dramatic close-up framing, intense expression"
                log("virality-prep", f"  scene 1: visual boost → dramatic close-up")

        elif i == n - 1:
            # PEAK/CLIMAX — last scene needs payoff energy
            if not any(kw in motion.lower() for kw in ["zoom", "explosive", "crash", "dramatic", "fast"]):
                boost = random.choice(PEAK_MOTION_BOOSTS)
                motion = f"{boost}, {motion}" if motion else boost
                log("virality-prep", f"  scene {i+1} (climax): +{boost}")

        else:
            # MID — sustain attention with cinematic tension
            if not any(kw in motion.lower() for kw in ["dolly", "arc", "creep", "reveal", "tracking"]):
                boost = random.choice(MID_MOTION_BOOSTS)
                motion = f"{boost}, {motion}" if motion else boost
                log("virality-prep", f"  scene {i+1} (mid): +{boost}")

        # Universal: ensure every scene has some movement keyword
        if not any(kw in motion.lower() for kw in ["zoom", "pan", "dolly", "push", "pull", "track", "arc", "tilt", "whip"]):
            motion = f"{motion}, subtle camera drift" if motion else "subtle camera drift"

        sc["motion_prompt"] = motion
        sc["end_prompt"] = end_prompt

    return scenes


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def build_episode(config: dict, out_dir: Path,
                  log: Callable[[str, str], None] = lambda s, m: None,
                  cost: Callable[[str, str, float, str, float], None] = lambda *a: None,
                  cancel_flag: Callable[[], bool] | None = None,
                  characters_lookup: Callable[[int], dict] | None = None,
                  variants_per_clip: int = 1,
                  music_volume: float = 0.18,
                  burn_subtitles: bool = True,
                  platforms: list[str] | None = None,
                  phone_farm_dropbox: str | None = None,
                  chatgpt_preset_url: str | None = None,
                  chatgpt_inject_persona: bool = False,
                  tts_provider: str = "elevenlabs",
                  video_mode: str = "animated",
                  virality_min_score: int = 0,
                  virality_max_retries: int = 2) -> Path:
    """Run the full pipeline. Returns path to the final mp4 (pre-platform export)."""
    ep_dir = out_dir / config.get("slug", "episode")
    ep_dir.mkdir(parents=True, exist_ok=True)
    scenes = config["scenes"]

    # ----- 0. pre-gen virality optimization (free — boosts prompts before any API calls) -----
    if virality_min_score > 0:
        log("virality-prep", "optimizing prompts for max engagement")
        scenes = _virality_preoptimize(scenes, log)
        config["scenes"] = scenes

    # ----- 1. images (chained frame generation) -----
    #
    # Strategy for fast-paced UGC (new scene every 3-5s):
    #   Scene 1 : GPT Image 2 generates start frame (from character portrait)
    #             GPT Image 2 generates end frame   (from start frame)
    #   Scene N : start frame = Scene N-1 end frame (free copy, no generation)
    #             GPT Image 2 generates end frame   (from start frame = prev end)
    #
    # Result: N scenes = N+1 GPT Image 2 calls (not 2N).
    # Kling animates start→end for each scene, giving seamless visual continuity.
    # Generation is sequential within this stage (each frame depends on prev),
    # but Kling clips can still be parallelised in stage 2.
    # ---------------------------------------------------------------------------
    log("images", "running")
    _check_cancel(cancel_flag)
    replicate_img_count = 0
    flux_img_count = 0
    openai_img_count = 0
    chatgpt_img_count = 0
    manual_count = 0

    def _gen_image(src, prompt, ref, out_path, prior=None):
        """Generate one frame. prior overrides ref when it exists.
        Falls back to Flux Kontext if GPT Image 2 hits content filter.
        """
        nonlocal replicate_img_count, flux_img_count, openai_img_count, chatgpt_img_count
        ref_to_use = Path(prior) if (prior and Path(prior).exists()) else (ref if ref else None)
        if src == "flux":
            flux_kontext_image(prompt, out_path, ref_to_use)
            flux_img_count += 1
        elif src == "replicate":
            try:
                replicate_gpt_image(prompt, out_path, ref_to_use)
                replicate_img_count += 1
            except RuntimeError as e:
                if "flagged as sensitive" in str(e) or "E005" in str(e):
                    log("images", f"GPT Image 2 content filter, falling back to Flux")
                    flux_kontext_image(prompt, out_path, ref_to_use)
                    flux_img_count += 1
                else:
                    raise
        elif src == "openai":
            gpt_image(prompt, out_path, ref_to_use)
            openai_img_count += 1
        else:  # chatgpt
            chatgpt_generate_image(
                prompt, out_path,
                reference_image=ref_to_use if (ref_to_use and ref_to_use != prior) else ref,
                prior_image=Path(prior) if (prior and Path(prior).exists()) else None,
                preset_url=chatgpt_preset_url,
                inject_persona=chatgpt_inject_persona,
            )
            chatgpt_img_count += 1

    for i, sc in enumerate(scenes, 1):
        _check_cancel(cancel_flag)
        src = sc.get("image_source", "replicate")
        ref = _resolve_scene_ref(sc, ep_dir, i, characters_lookup)
        start_path = ep_dir / f"s{i:02d}_start.png"
        end_path   = ep_dir / f"s{i:02d}_end.png"
        prev_end   = ep_dir / f"s{i-1:02d}_end.png" if i > 1 else None

        if src == "manual":
            for src_key, dst in [("manual_start_image", start_path),
                                 ("manual_end_image", end_path)]:
                m = sc.get(src_key)
                if not m or not Path(m).exists():
                    raise RuntimeError(f"Scene {i}: manual mode but {src_key} missing")
                if not dst.exists():
                    dst.write_bytes(Path(m).read_bytes())
            manual_count += 2
            continue

        # --- start frame ---
        if not start_path.exists():
            # Only chain from previous scene if the character is the same
            prev_char = scenes[i - 2].get("character_id") if i > 1 else None
            cur_char = sc.get("character_id")
            same_char = prev_char and cur_char and str(prev_char) == str(cur_char)
            if same_char and prev_end and prev_end.exists():
                # Chain: reuse previous scene's end frame as this scene's start (free)
                _shutil.copy(str(prev_end), str(start_path))
            else:
                # New character or scene 1: generate fresh from character ref
                log("images", f"scene {i} start frame")
                _gen_image(src, sc.get("start_prompt", sc.get("end_prompt", "")),
                           ref, start_path)

        # --- end frame: generated from the start frame for this scene ---
        if not end_path.exists():
            log("images", f"scene {i} end frame")
            _gen_image(src, sc.get("end_prompt", sc.get("start_prompt", "")),
                       ref, end_path, prior=str(start_path))

    if replicate_img_count:
        cost("replicate", "gpt-image-2", replicate_img_count, "images",
             replicate_img_count * PRICE_GPT_IMAGE)
    if flux_img_count:
        cost("replicate", "flux-kontext-pro", flux_img_count, "images",
             flux_img_count * PRICE_FLUX_KONTEXT)
    if openai_img_count:
        cost("openai", "gpt-image-1", openai_img_count, "images",
             openai_img_count * PRICE_GPT_IMAGE)
    if chatgpt_img_count:
        cost("chatgpt", "playwright", chatgpt_img_count, "images", 0.0)
    if manual_count:
        cost("manual", "uploaded", manual_count, "images", 0.0)
    log("images", "done")

    # ----- 2. VO first — duration drives clip length -----
    # Generate all voiceovers before Kling so we can measure actual audio
    # duration and set Kling clip length to match.
    # Also builds a dialogue timeline for character-attributed subtitles.
    log("audio", "running")
    _check_cancel(cancel_flag)
    scene_vos: list[Path] = []
    scene_durations: list[int] = []   # actual Kling durations (5 or 10) per scene
    scene_line_data: list[list[dict]] = []  # per-scene timeline entries
    total_chars = 0

    def _audio_duration(path: Path) -> float:
        """Return audio duration in seconds via ffprobe."""
        try:
            r = subprocess.run([
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(path)
            ], capture_output=True, text=True, timeout=15)
            return float(r.stdout.strip())
        except Exception:
            return 5.0

    def _kling_duration(secs: float) -> int:
        """Round audio duration up to nearest Kling-supported clip length."""
        if secs <= 5.0:
            return 5
        return 10

    for i, sc in enumerate(scenes, 1):
        vo_p = ep_dir / f"s{i:02d}_vo.mp3"
        entries: list[dict] = []  # timeline entries for this scene

        if not vo_p.exists():
            dialogue = sc.get("dialogue") or []
            if dialogue:
                line_paths: list[Path] = []
                local_time = 0.0
                valid_count = sum(1 for e in dialogue
                                  if (e.get("line") or "").strip())
                for j, entry in enumerate(dialogue):
                    text = entry.get("line", "").strip()
                    if not text:
                        continue
                    line_p = ep_dir / f"s{i:02d}_line{j:02d}.mp3"
                    if not line_p.exists():
                        voice = config.get("voice_id") or DEFAULT_VOICE_ID
                        cid = entry.get("character_id")
                        if cid and characters_lookup:
                            ch = characters_lookup(int(cid))
                            if ch and ch.get("voice_id"):
                                voice = ch["voice_id"]
                        tts_generate(text, line_p, voice_id=voice,
                                     provider=tts_provider)
                        total_chars += len(text)
                    line_paths.append(line_p)
                    dur = _audio_duration(line_p)

                    # Resolve character info for timeline
                    char_name = ""
                    cid = entry.get("character_id")
                    if cid and characters_lookup:
                        ch = characters_lookup(int(cid))
                        if ch:
                            char_name = ch.get("name", "")
                    entries.append({
                        "text": text,
                        "character_id": str(cid) if cid else None,
                        "character_name": char_name,
                        "local_start": local_time,
                        "local_end": local_time + dur,
                    })
                    local_time += dur
                    # Add gap before next speaker (not after last line)
                    if len(line_paths) < valid_count:
                        local_time += LINE_GAP_S

                if line_paths:
                    if len(line_paths) == 1:
                        _shutil.copy(str(line_paths[0]), str(vo_p))
                    else:
                        concat_audios(line_paths, vo_p, gap_s=LINE_GAP_S)
                else:
                    _silence(vo_p, sc.get("duration", 4))
            else:
                text = sc.get("vo_line", "").strip()
                if not text:
                    _silence(vo_p, sc.get("duration", 4))
                else:
                    voice = config.get("voice_id") or DEFAULT_VOICE_ID
                    cid = sc.get("character_id")
                    if cid and characters_lookup:
                        ch = characters_lookup(int(cid))
                        if ch and ch.get("voice_id"):
                            voice = ch["voice_id"]
                    tts_generate(text, vo_p, voice_id=voice,
                                 provider=tts_provider)
                    total_chars += len(text)
                    dur = _audio_duration(vo_p)
                    # Track narrator VO in timeline
                    char_name = ""
                    if cid and characters_lookup:
                        ch = characters_lookup(int(cid))
                        if ch:
                            char_name = ch.get("name", "")
                    entries.append({
                        "text": text,
                        "character_id": str(cid) if cid else None,
                        "character_name": char_name or "Narrator",
                        "local_start": 0.0,
                        "local_end": dur,
                    })

        scene_vos.append(vo_p)
        scene_line_data.append(entries)
        # Measure actual audio duration → set Kling clip length
        explicit_dur = sc.get("duration")
        if explicit_dur and str(explicit_dur) != "auto":
            kling_dur = _kling_duration(float(explicit_dur))
        else:
            kling_dur = _kling_duration(_audio_duration(vo_p))
        scene_durations.append(kling_dur)

    # Build global dialogue timeline (offsets per scene for subtitles)
    global_offset = 0.0
    dialogue_timeline: list[dict] = []
    for scene_entries, vo_p in zip(scene_line_data, scene_vos):
        for e in scene_entries:
            dialogue_timeline.append({
                "text": e["text"],
                "character_id": e.get("character_id"),
                "character_name": e.get("character_name", ""),
                "start": global_offset + e["local_start"],
                "end": global_offset + e["local_end"],
            })
        global_offset += _audio_duration(vo_p) + SCENE_GAP_S

    timeline_path = ep_dir / "dialogue_timeline.json"
    timeline_path.write_text(_json.dumps(dialogue_timeline, indent=2))

    if tts_provider == "fish_audio" and FISH_AUDIO_API_KEY:
        cost("fish_audio", "fish-s2", total_chars, "chars",
             total_chars * PRICE_FISH_AUDIO_PER_CHAR)
    else:
        cost("elevenlabs", ELEVENLABS_MODEL, total_chars, "chars",
             total_chars * PRICE_ELEVENLABS_PER_CHAR)
    log("audio", "done")

    # ----- 3. kling i2v — clip duration set per-scene from VO length -----
    log("video", "running")
    _check_cancel(cancel_flag)
    final_clips: list[Path] = []
    total_secs = 0
    for i, sc in enumerate(scenes, 1):
        start_img = ep_dir / f"s{i:02d}_start.png"
        end_img = ep_dir / f"s{i:02d}_end.png"
        chosen = ep_dir / f"s{i:02d}.mp4"
        kling_dur = scene_durations[i - 1]  # measured from VO above
        if chosen.exists():
            final_clips.append(chosen)
            total_secs += kling_dur
            continue
        n = max(1, variants_per_clip)
        variant_paths = []
        with ThreadPoolExecutor(max_workers=min(2, n)) as pool:
            futs = []
            for v in range(n):
                vp = ep_dir / f"s{i:02d}_v{v:02d}.mp4"
                variant_paths.append(vp)
                futs.append(pool.submit(
                    kling_i2v, start_img, end_img,
                    sc.get("motion_prompt", ""), vp,
                    duration=kling_dur))
            for f in as_completed(futs):
                f.result()
        if not chosen.exists():
            try:
                variant_paths[0].rename(chosen)
            except OSError:
                chosen.write_bytes(variant_paths[0].read_bytes())
        final_clips.append(chosen)
        total_secs += kling_dur * n
    cost("replicate", "kling-v2.5-turbo-pro", total_secs, "seconds",
         total_secs * PRICE_KLING_PER_SEC)
    log("video", "done")

    # ----- 3.5 lip sync (optional — applies mouth movement per scene) -----
    if video_mode == "lipsync":
        log("lipsync", "running")
        _check_cancel(cancel_flag)
        lip_clips: list[Path] = []
        lip_count = 0
        for i, sc in enumerate(scenes, 1):
            scene_clip = ep_dir / f"s{i:02d}.mp4"
            scene_vo = ep_dir / f"s{i:02d}_vo.mp3"
            lip_out = ep_dir / f"s{i:02d}_lip.mp4"
            if lip_out.exists():
                lip_clips.append(lip_out)
                lip_count += 1
                continue
            if not scene_clip.exists() or not scene_vo.exists():
                lip_clips.append(scene_clip)
                continue
            _check_cancel(cancel_flag)
            log("lipsync", f"scene {i}")
            try:
                kling_lip_sync(scene_clip, scene_vo, lip_out)
                lip_clips.append(lip_out)
                lip_count += 1
            except Exception as e:
                log("lipsync", f"scene {i} failed: {e} — using original")
                lip_clips.append(scene_clip)
        final_clips = lip_clips
        if lip_count:
            cost("replicate", "kling-lip-sync", lip_count, "clips",
                 lip_count * PRICE_KLING_LIP_SYNC)
        log("lipsync", "done")

    # ----- 4. stitch (concat clips + concat per-scene VOs + mux) -----
    log("stitch", "running")
    _check_cancel(cancel_flag)
    silent = ep_dir / "concat_silent.mp4"
    if not silent.exists():
        concat_clips(final_clips, silent)
    full_vo = ep_dir / "narrator.mp3"
    if not full_vo.exists():
        concat_audios(scene_vos, full_vo, gap_s=SCENE_GAP_S)
    # Loudness normalize across all characters / narrator
    full_vo_norm = ep_dir / "narrator_norm.mp3"
    if not full_vo_norm.exists():
        _normalize_audio(full_vo, full_vo_norm)
    base_video = ep_dir / "stitched.mp4"
    if not base_video.exists():
        mux_audio_over_video(silent, full_vo_norm, base_video)
    log("stitch", "done")

    current = base_video

    # ----- 5. music bed (optional) -----
    track = music_mod.pick_track(config.get("template_id"))
    if track:
        log("music", "running")
        _check_cancel(cancel_flag)
        with_music = ep_dir / "with_music.mp4"
        if not with_music.exists():
            music_mod.mix_music_under_vo(current, full_vo_norm, track,
                                         with_music, music_volume=music_volume)
        current = with_music
        cost("music", track.name, 1, "track", 0.0)
        log("music", "done")
    else:
        log("music", "skipped (no tracks in music_library/)")

    # ----- 6. subtitles (character-attributed if timeline available) -----
    if burn_subtitles:
        log("subtitles", "running")
        _check_cancel(cancel_flag)
        with_subs = ep_dir / "final.mp4"
        if not with_subs.exists():
            try:
                tl_path = ep_dir / "dialogue_timeline.json"
                if tl_path.exists():
                    tl = _json.loads(tl_path.read_text())
                    if tl:
                        subs_mod.add_subtitles_from_timeline(
                            current, tl, with_subs)
                    else:
                        subs_mod.add_subtitles(
                            current, full_vo_norm, with_subs)
                else:
                    subs_mod.add_subtitles(current, full_vo_norm, with_subs)
            except Exception as e:
                log("subtitles", f"error: {e}")
                with_subs.write_bytes(current.read_bytes())
        current = with_subs
        log("subtitles", "done")
    else:
        final = ep_dir / "final.mp4"
        if not final.exists():
            final.write_bytes(current.read_bytes())
        current = final

    # ----- 6.5 virality feedback loop (Higgsfield brain_activity — free) -----
    virality_pass = False
    for attempt in range(1, (virality_max_retries or 1) + 2):
        try:
            _check_cancel(cancel_flag)
            log("virality", f"scoring (attempt {attempt})")
            virality = _run_virality_scorer(current, ep_dir)
            if not virality:
                log("virality", "skipped (higgsfield CLI not available)")
                virality_pass = True
                break

            overall = virality.get("overall_score") or 0
            log("virality", (
                f"overall={overall}/100 "
                f"hook={virality.get('hook_strength', '?'):.3f} "
                f"sustain={virality.get('sustain_score', '?'):.3f} "
                f"distraction={virality.get('distraction_risk', '?')}"))

            if virality_min_score <= 0 or overall >= virality_min_score:
                log("virality", f"PASS ({overall} >= {virality_min_score})")
                virality_pass = True
                break

            if attempt > virality_max_retries:
                log("virality", (
                    f"BELOW THRESHOLD ({overall} < {virality_min_score}) "
                    f"after {virality_max_retries} retries — publishing anyway"))
                break

            log("virality", f"BELOW THRESHOLD ({overall} < {virality_min_score}) — analyzing scenes")
            scene_fb = _analyze_virality_per_scene(virality, scene_durations, log)

            weak = [s for s in scene_fb if s["diagnosis"] == "weak" and s["suggestion"]]
            if not weak:
                log("virality", "no actionable weak scenes found — accepting score")
                break

            for ws in weak:
                si = ws["scene"]
                old_prompt = scenes[si - 1].get("motion_prompt", "")
                new_prompt = _enhance_motion_prompt(old_prompt, ws["suggestion"])
                if new_prompt != old_prompt:
                    scenes[si - 1]["motion_prompt"] = new_prompt
                    log("virality", f"  scene {si}: prompt boosted → {new_prompt[:80]}")
                _invalidate_scene_downstream(ep_dir, si)
                log("virality", f"  scene {si}: invalidated — will regenerate")

            log("virality", "regenerating weak scenes")
            _check_cancel(cancel_flag)

            for i, sc in enumerate(scenes, 1):
                clip = ep_dir / f"s{i:02d}.mp4"
                if clip.exists():
                    continue
                start_img = ep_dir / f"s{i:02d}_start.png"
                end_img = ep_dir / f"s{i:02d}_end.png"
                kling_dur = scene_durations[i - 1]
                log("virality", f"  re-generating scene {i} video ({kling_dur}s)")
                vp = ep_dir / f"s{i:02d}_v00.mp4"
                kling_i2v(start_img, end_img,
                          sc.get("motion_prompt", ""), vp,
                          duration=kling_dur)
                try:
                    vp.rename(clip)
                except OSError:
                    clip.write_bytes(vp.read_bytes())
                cost("replicate", "kling-v2.5-turbo-pro", kling_dur, "seconds",
                     kling_dur * PRICE_KLING_PER_SEC)

            if video_mode == "lipsync":
                for i, sc in enumerate(scenes, 1):
                    lip_out = ep_dir / f"s{i:02d}_lip.mp4"
                    scene_clip = ep_dir / f"s{i:02d}.mp4"
                    scene_vo = ep_dir / f"s{i:02d}_vo.mp3"
                    if lip_out.exists() or not scene_clip.exists() or not scene_vo.exists():
                        continue
                    try:
                        kling_lip_sync(scene_clip, scene_vo, lip_out)
                        cost("replicate", "kling-lip-sync", 1, "clips", PRICE_KLING_LIP_SYNC)
                    except Exception:
                        pass

            final_clips_retry = []
            for i in range(1, len(scenes) + 1):
                lip = ep_dir / f"s{i:02d}_lip.mp4"
                clip = ep_dir / f"s{i:02d}.mp4"
                final_clips_retry.append(lip if lip.exists() else clip)

            silent_r = ep_dir / "concat_silent.mp4"
            concat_clips(final_clips_retry, silent_r)
            full_vo_norm_r = ep_dir / "narrator_norm.mp3"
            base_r = ep_dir / "stitched.mp4"
            mux_audio_over_video(silent_r, full_vo_norm_r, base_r)

            current = base_r
            if track:
                wm = ep_dir / "with_music.mp4"
                music_mod.mix_music_under_vo(current, full_vo_norm_r, track,
                                             wm, music_volume=music_volume)
                current = wm

            final_r = ep_dir / "final.mp4"
            if burn_subtitles:
                try:
                    tl_path = ep_dir / "dialogue_timeline.json"
                    if tl_path.exists():
                        tl = _json.loads(tl_path.read_text())
                        if tl:
                            subs_mod.add_subtitles_from_timeline(current, tl, final_r)
                        else:
                            subs_mod.add_subtitles(current, full_vo_norm_r, final_r)
                    else:
                        subs_mod.add_subtitles(current, full_vo_norm_r, final_r)
                except Exception:
                    final_r.write_bytes(current.read_bytes())
            else:
                final_r.write_bytes(current.read_bytes())
            current = final_r
            log("virality", f"rebuild complete — re-scoring")

        except Exception as e:
            log("virality", f"error: {e}")
            break

    # ----- 7. platform exports -----
    if platforms:
        log("export", "running")
        export_dir = ep_dir / "exports"
        for plat in platforms:
            try:
                exported = platforms_mod.export_platform(current, plat, export_dir)
                if phone_farm_dropbox:
                    platforms_mod.copy_to_phone_farm(
                        exported, phone_farm_dropbox, account_subfolder=plat)
            except Exception as e:
                log("export", f"{plat} error: {e}")
        log("export", "done")
    elif phone_farm_dropbox:
        platforms_mod.copy_to_phone_farm(current, phone_farm_dropbox)

    return current
