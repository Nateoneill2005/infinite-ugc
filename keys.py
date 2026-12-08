"""BYOK key store — bring-your-own keys, editable at runtime.

Keys are written to a dotenv file (``BYOK_ENV_PATH``, default
``<repo>/config/.env``) and to ``os.environ`` in the same call, so a saved key is visible to the next
provider request without restarting the server.

Nothing here ever returns a full key value to a browser: :func:`status` masks
it. Provider calls read keys with :func:`get`, at call time, never at import.
"""
from __future__ import annotations

import base64
import os
import re
import threading
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent
_LOCK = threading.RLock()

# ── Key registry ────────────────────────────────────────────────
# group: used by the Settings UI to section the form.
# secret: mask the value in the UI (all provider keys are secret).
# validate: how /api/keys/<name>/test checks it. "live" = free provider
# endpoint; "probe" = authenticated GET that must not return 401/403;
# "format" = shape check only (provider offers no free account endpoint).

KEY_SPECS: dict[str, dict[str, Any]] = {
    "ANTHROPIC_API_KEY": {
        "label": "Anthropic",
        "group": "Text",
        "used_for": "Scripts, hooks, concepts, virality scoring",
        "docs": "https://console.anthropic.com/settings/keys",
        "validate": "live",
    },
    "OPENAI_API_KEY": {
        "label": "OpenAI",
        "group": "Text + Images",
        "used_for": "Script fallback and GPT Image generation",
        "docs": "https://platform.openai.com/api-keys",
        "validate": "live",
    },
    "XAI_API_KEY": {
        "label": "xAI (Grok)",
        "group": "Text",
        "used_for": "Optional prompt expansion for bulk avatars",
        "docs": "https://console.x.ai",
        "validate": "live",
    },
    "GEMINI_API_KEY": {
        "label": "Google Gemini",
        "group": "Video analysis",
        "used_for": "Watching reels and ads for scoring and analysis",
        "docs": "https://aistudio.google.com/apikey",
        "validate": "live",
    },
    "REPLICATE_API_TOKEN": {
        "label": "Replicate",
        "group": "Images + Video",
        "used_for": "GPT Image, Flux Kontext, Kling, Seedance",
        "docs": "https://replicate.com/account/api-tokens",
        "validate": "live",
    },
    "POYO_API_KEY": {
        "label": "PoYo (Nano Banana)",
        "group": "Images + Video",
        "used_for": "Nano Banana images and Seedance video fallback",
        "docs": "https://poyo.ai",
        "validate": "probe",
    },
    "ATLASCLOUD_API_KEY": {
        "label": "Atlas Cloud",
        "group": "Video",
        "used_for": "Seedance 2.0 Fast and Wan video generation",
        "docs": "https://www.atlascloud.ai",
        "validate": "probe",
    },
    "ELEVENLABS_API_KEY": {
        "label": "ElevenLabs",
        "group": "Voice",
        "used_for": "Text to speech and voice clones",
        "docs": "https://elevenlabs.io/app/settings/api-keys",
        "validate": "live",
    },
    "FISH_AUDIO_API_KEY": {
        "label": "Fish Audio",
        "group": "Voice",
        "used_for": "Alternative text to speech provider",
        "docs": "https://fish.audio/go-api/",
        "validate": "live",
    },
    "PEXELS_API_KEY": {
        "label": "Pexels",
        "group": "Assets",
        "used_for": "Licensed starter actor photos (optional)",
        "docs": "https://www.pexels.com/api/",
        "validate": "live",
    },
    "SPOTIFY_CLIENT_ID": {
        "label": "Spotify client ID",
        "group": "Music",
        "used_for": "Trending track lookup for background music",
        "docs": "https://developer.spotify.com/dashboard",
        "validate": "spotify",
    },
    "SPOTIFY_CLIENT_SECRET": {
        "label": "Spotify client secret",
        "group": "Music",
        "used_for": "Trending track lookup for background music",
        "docs": "https://developer.spotify.com/dashboard",
        "validate": "spotify",
    },
    "RAPIDAPI_KEY": {
        "label": "RapidAPI",
        "group": "Scraping",
        "used_for": "Instagram scraping for the content scraper",
        "docs": "https://rapidapi.com/",
        "validate": "format",
    },
}

# What a generation actually needs. "any of" semantics per capability.
GENERATION_REQUIREMENTS: dict[str, dict[str, tuple[str, ...]]] = {
    "script": {
        "a text model key (Anthropic or OpenAI)": ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"),
    },
    "image": {
        "an image model key (OpenAI, Replicate or PoYo)": (
            "POYO_API_KEY", "REPLICATE_API_TOKEN", "OPENAI_API_KEY",
        ),
    },
    "video": {
        "a text model key (Anthropic or OpenAI)": ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"),
        "an image model key (OpenAI, Replicate or PoYo)": (
            "POYO_API_KEY", "REPLICATE_API_TOKEN", "OPENAI_API_KEY",
        ),
        "a video model key (Replicate, Atlas Cloud or PoYo)": (
            "ATLASCLOUD_API_KEY", "REPLICATE_API_TOKEN", "POYO_API_KEY",
        ),
    },
}

_SECTION = "# ── Provider keys (BYOK) ──────────────────────────────────────"


def env_path() -> Path:
    """The key store this instance owns.

    Deliberately not the repository root ``.env``: that file is an operator's
    personal configuration and must never double as the app's provider keys.
    """
    override = (os.environ.get("BYOK_ENV_PATH") or "").strip()
    return Path(override) if override else ROOT / "config" / ".env"


def load_into_environment() -> None:
    """Expose the BYOK file to modules that read ``os.environ`` directly.

    Only known provider keys from the BYOK file are loaded, and a real
    environment variable always wins. No repository ``.env`` is ever read.
    """
    for name, value in _read_file().items():
        if name in KEY_SPECS and value and not (os.environ.get(name) or "").strip():
            os.environ[name] = value


def get(name: str, default: str = "") -> str:
    """Read a key at call time: process env first, then the saved dotenv file."""
    value = (os.environ.get(name) or "").strip()
    if value:
        return value
    return (_read_file().get(name) or default).strip()


def has(name: str) -> bool:
    return bool(get(name))


def missing(names: tuple[str, ...] | list[str]) -> list[str]:
    return [n for n in names if not has(n)]


def public_status() -> list[dict[str, Any]]:
    """Masked status of every known key. Safe to send to the browser."""
    file_vals = _read_file()
    out = []
    for name, spec in KEY_SPECS.items():
        value = get(name)
        out.append(
            {
                "name": name,
                "label": spec["label"],
                "group": spec["group"],
                "used_for": spec["used_for"],
                "docs": spec["docs"],
                "configured": bool(value),
                "masked": mask(value),
                "source": _source(name, file_vals),
                "validated": spec["validate"] not in ("format",),
            }
        )
    return out


def summary() -> dict[str, bool]:
    """Boolean map compatible with the old /api/system/env shape."""
    return {name: bool(get(name)) for name in KEY_SPECS} | {
        "spotify": bool(get("SPOTIFY_CLIENT_ID") and get("SPOTIFY_CLIENT_SECRET")),
    }


def mask(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:4]}{'•' * 8}{value[-4:]}"


def set_key(name: str, value: str) -> None:
    """Persist one key to the dotenv file and expose it to this process now."""
    if name not in KEY_SPECS:
        raise KeyError(name)
    value = (value or "").strip()
    with _LOCK:
        path = env_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        if not any(line.strip() == _SECTION for line in lines):
            lines.extend(["", _SECTION])
        pattern = re.compile(rf"^\s*{re.escape(name)}\s*=")
        replaced = False
        for i, line in enumerate(lines):
            if pattern.match(line):
                lines[i] = f"{name}={value}"
                replaced = True
                break
        if not replaced:
            lines.append(f"{name}={value}")
        path.write_text("\n".join(lines).rstrip("\n") + "\n", encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    if value:
        os.environ[name] = value
    else:
        os.environ.pop(name, None)


def clear_key(name: str) -> None:
    set_key(name, "")


def generation_key_names() -> list[str]:
    """Every key that can satisfy a generation requirement, in capability order.

    Derived from GENERATION_REQUIREMENTS so the onboarding form and the server
    can never drift apart.
    """
    out: list[str] = []
    for reqs in GENERATION_REQUIREMENTS.values():
        for alternatives in reqs.values():
            for name in alternatives:
                if name not in out:
                    out.append(name)
    return out


def require_generation_keys(kind: str) -> list[str]:
    """Return the capability labels still missing for a generation kind."""
    reqs = GENERATION_REQUIREMENTS.get(kind) or {}
    return [
        label
        for label, alternatives in reqs.items()
        if not any(has(alt) for alt in alternatives)
    ]


# ── Validation ──────────────────────────────────────────────────

_TIMEOUT = 8


def validate(name: str) -> dict[str, Any]:
    """Check one key against a free provider endpoint. Never spends credits."""
    if name not in KEY_SPECS:
        return {"ok": False, "message": "Unknown key"}
    value = get(name)
    if not value:
        return {"ok": False, "message": "No value saved"}

    mode = KEY_SPECS[name]["validate"]
    try:
        if mode == "format":
            return _format_check(name, value)
        if mode == "spotify":
            return _spotify_check()
        if mode == "probe":
            return _probe(name, value)
        return _live(name, value)
    except requests.RequestException as exc:
        return {"ok": False, "message": f"Network error: {type(exc).__name__}"}


def _live(name: str, value: str) -> dict[str, Any]:
    if name == "ANTHROPIC_API_KEY":
        r = requests.get(
            "https://api.anthropic.com/v1/models",
            headers={"x-api-key": value, "anthropic-version": "2023-06-01"},
            timeout=_TIMEOUT,
        )
    elif name == "OPENAI_API_KEY":
        base = (os.environ.get("OPENAI_BASE") or "https://api.openai.com/v1").rstrip("/")
        r = requests.get(
            f"{base}/models",
            headers={"Authorization": f"Bearer {value}"},
            timeout=_TIMEOUT,
        )
    elif name == "XAI_API_KEY":
        r = requests.get(
            "https://api.x.ai/v1/models",
            headers={"Authorization": f"Bearer {value}"},
            timeout=_TIMEOUT,
        )
    elif name == "GEMINI_API_KEY":
        r = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": value, "pageSize": 1},
            timeout=_TIMEOUT,
        )
    elif name == "REPLICATE_API_TOKEN":
        r = requests.get(
            "https://api.replicate.com/v1/account",
            headers={"Authorization": f"Token {value}"},
            timeout=_TIMEOUT,
        )
    elif name == "ELEVENLABS_API_KEY":
        r = requests.get(
            "https://api.elevenlabs.io/v1/user",
            headers={"xi-api-key": value},
            timeout=_TIMEOUT,
        )
    elif name == "FISH_AUDIO_API_KEY":
        r = requests.get(
            "https://api.fish.audio/model",
            params={"page_size": 1},
            headers={"Authorization": f"Bearer {value}"},
            timeout=_TIMEOUT,
        )
    elif name == "PEXELS_API_KEY":
        r = requests.get(
            "https://api.pexels.com/v1/search",
            params={"query": "portrait", "per_page": 1},
            headers={"Authorization": value},
            timeout=_TIMEOUT,
        )
    else:
        return _format_check(name, value)

    if r.status_code in (401, 403):
        return {"ok": False, "message": "Key rejected by provider"}
    if r.status_code == 429:
        return {"ok": True, "message": "Key accepted (provider rate limited)"}
    if r.ok:
        return {"ok": True, "message": "Key accepted"}
    return {"ok": False, "message": f"Provider returned HTTP {r.status_code}"}


def _probe(name: str, value: str) -> dict[str, Any]:
    """Authenticated GET that cannot bill; 401/403 means a bad key."""
    if name == "POYO_API_KEY":
        url = "https://api.poyo.ai/api/generate/status/byok-validation-probe"
    elif name == "ATLASCLOUD_API_KEY":
        url = "https://api.atlascloud.ai/api/v1/model/prediction/byok-validation-probe"
    else:
        return _format_check(name, value)
    r = requests.get(
        url, headers={"Authorization": f"Bearer {value}"}, timeout=_TIMEOUT
    )
    if r.status_code in (401, 403):
        return {"ok": False, "message": "Key rejected by provider"}
    if r.status_code in (404, 400, 422):
        return {"ok": True, "message": "Key accepted"}
    if r.ok:
        return {"ok": True, "message": "Key accepted"}
    return {"ok": False, "message": f"Provider returned HTTP {r.status_code}"}


def _spotify_check() -> dict[str, Any]:
    cid = get("SPOTIFY_CLIENT_ID")
    secret = get("SPOTIFY_CLIENT_SECRET")
    if not cid or not secret:
        return {"ok": False, "message": "Set both the client ID and secret"}
    basic = base64.b64encode(f"{cid}:{secret}".encode()).decode()
    r = requests.post(
        "https://accounts.spotify.com/api/token",
        data={"grant_type": "client_credentials"},
        headers={"Authorization": f"Basic {basic}"},
        timeout=_TIMEOUT,
    )
    if r.ok:
        return {"ok": True, "message": "Client credentials accepted"}
    if r.status_code in (400, 401):
        return {"ok": False, "message": "Client ID or secret rejected"}
    return {"ok": False, "message": f"Spotify returned HTTP {r.status_code}"}


def _format_check(name: str, value: str) -> dict[str, Any]:
    if len(value) < 8 or any(ch.isspace() for ch in value):
        return {"ok": False, "message": "Value does not look like an API key"}
    return {
        "ok": True,
        "message": "Format looks valid — this provider has no free check endpoint",
    }


# ── dotenv helpers ──────────────────────────────────────────────

def _read_file() -> dict[str, str]:
    path = env_path()
    if not path.exists():
        return {}
    out: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k:
                out[k] = v
    except OSError:
        return {}
    return out


def _source(name: str, file_vals: dict[str, str]) -> str:
    """Where the value in use came from, in the same precedence as :func:`get`.

    An environment variable wins over the dotenv file, so reporting the file
    first would label a seeded value as if it had been saved in Settings.
    """
    if (os.environ.get(name) or "").strip():
        return "environment variable"
    if (file_vals.get(name) or "").strip():
        return "saved in Settings"
    return ""
