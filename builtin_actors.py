"""Built-in actor library — starter face refs for day-one UGC demos.

Sources (pick one when seeding):
- Pexels API (https://www.pexels.com/api/) — licensed stock; preferred for production.
- Pinterest curated set (``data/avatars/builtin/pinterest_curated.json``) — hand-picked
  via browser MCP for selfie/UGC-style portraits. Starter refs only; recommend users
  upload their own actors for production ads (ToS + likeness/privacy).

See ``scripts/seed_builtin_actors.py`` and docs/BUILTIN_ACTORS.md.
"""
from __future__ import annotations

import keys as _byok

import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent
BUILTIN_ACTORS_DIR = ROOT / "data" / "avatars" / "builtin"
MANIFEST_PATH = BUILTIN_ACTORS_DIR / "manifest.json"
PINTEREST_CURATED_PATH = BUILTIN_ACTORS_DIR / "pinterest_curated.json"
# Shipped with deploy (not under data/avatars — excluded by .railwayignore)
BUNDLED_ACTORS_DIR = ROOT / "assets" / "builtin_actors"
BUNDLED_MANIFEST_PATH = BUNDLED_ACTORS_DIR / "manifest.json"
BUNDLED_PINTEREST_CURATED_PATH = BUNDLED_ACTORS_DIR / "pinterest_curated.json"
BUILTIN_USER_ID = 0
BUILTIN_SOURCE = "builtin"
BUILTIN_ID_PREFIX = "bi_"

# Admin seed rate limit (in-process; resets on process restart)
_last_seed_at: float = 0.0
_SEED_COOLDOWN_S = 120.0

PEXELS_SEARCH = {
    "female": "woman selfie portrait face close-up",
    "male": "man selfie portrait face close-up",
}

DEFAULT_LABELS_F = [
    "Ava", "Mia", "Sofia", "Luna", "Zoe", "Emma", "Nina", "Chloe",
    "Aria", "Jade", "Ivy", "Ella", "Maya", "Lily", "Ruby", "Grace",
]
DEFAULT_LABELS_M = [
    "Leo", "Noah", "Ethan", "Liam", "Owen", "Mason", "Cole", "Ryan",
    "Alex", "Marcus", "Jake", "Kai", "Dean", "Finn", "Luke", "Oscar",
]


def _ensure_dirs() -> None:
    BUILTIN_ACTORS_DIR.mkdir(parents=True, exist_ok=True)


def _load_manifest_raw() -> dict[str, Any]:
    for path in (MANIFEST_PATH, BUNDLED_MANIFEST_PATH):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("actors"), list):
                return data
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("builtin_actors.manifest_read_failed path=%s err=%s", path, exc)
    return {"version": 1, "actors": []}


def _curated_list_path() -> Path | None:
    for path in (PINTEREST_CURATED_PATH, BUNDLED_PINTEREST_CURATED_PATH):
        if path.is_file():
            return path
    return None


def _save_manifest(data: dict[str, Any]) -> None:
    _ensure_dirs()
    MANIFEST_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _actor_filepath(filename: str) -> Path:
    return BUILTIN_ACTORS_DIR / Path(filename).name


def resolve_builtin_avatar_path(filename: str) -> Path | None:
    """Resolve a built-in avatar file under data/avatars/builtin/."""
    safe = Path(filename).name
    if safe != filename or ".." in filename:
        return None
    path = _actor_filepath(safe)
    if path.is_file():
        return path
    try:
        import storage as st
        return st.ensure_local_avatar(safe, subdir="builtin")
    except Exception:
        return None


def list_builtin_actors(*, include_missing_files: bool = False) -> list[dict[str, Any]]:
    """Return built-in actor metadata for API responses."""
    manifest = _load_manifest_raw()
    out: list[dict[str, Any]] = []
    for row in manifest.get("actors") or []:
        if not isinstance(row, dict):
            continue
        actor_id = str(row.get("id") or "").strip()
        filename = str(row.get("filename") or "").strip()
        if not actor_id or not filename:
            continue
        fp = _actor_filepath(filename)
        has_public_url = bool((row.get("public_url") or "").strip())
        if not fp.is_file() and not include_missing_files and not has_public_url:
            continue
        out.append(actor_row_to_api(row))
    return out


def ensure_builtin_library() -> None:
    """On cold deploy, seed built-in actors when manifest is empty but curated list ships with the app."""
    if list_builtin_actors(include_missing_files=True):
        return
    curated = _curated_list_path()
    if not curated:
        logger.info("builtin_actors.ensure_skip no_curated_list")
        return
    try:
        result = seed_from_pinterest_curated(curated, merge_existing=True)
        logger.info(
            "builtin_actors.ensure_seeded added=%s total=%s errors=%s",
            result.get("added"),
            result.get("total_builtin"),
            len(result.get("errors") or []),
        )
    except Exception as exc:
        logger.warning("builtin_actors.ensure_failed err=%s", exc)


def actor_row_to_api(row: dict[str, Any]) -> dict[str, Any]:
    actor_id = str(row.get("id") or "").strip()
    filename = str(row.get("filename") or "").strip()
    public_url = (row.get("public_url") or "").strip() or None
    return {
        "id": actor_id,
        "filename": filename,
        "url": f"/api/avatars/img/{filename}",
        "label": (row.get("label") or actor_id).strip(),
        "gender": (row.get("gender") or "").strip(),
        "vibe": (row.get("vibe") or "friendly").strip(),
        "setting": (row.get("setting") or "home").strip(),
        "age_range": (row.get("age_range") or "26-35").strip(),
        "ethnicity": (row.get("ethnicity") or "").strip(),
        "source": BUILTIN_SOURCE,
        "user_id": BUILTIN_USER_ID,
        "photographer": (row.get("photographer") or "").strip() or None,
        "pexels_id": row.get("pexels_id"),
        "pexels_url": (row.get("pexels_url") or "").strip() or None,
        "pinterest_pin_id": (row.get("pinterest_pin_id") or "").strip() or None,
        "pinterest_url": (row.get("pinterest_url") or row.get("source_url") or "").strip() or None,
        "curated_from": (row.get("curated_from") or "").strip() or None,
        **({"public_url": public_url} if public_url else {}),
    }


def _pexels_get(api_key: str, path: str, params: dict[str, str]) -> dict[str, Any]:
    q = "&".join(f"{k}={urllib.request.quote(str(v))}" for k, v in params.items())
    url = f"https://api.pexels.com/v1/{path}?{q}"
    req = urllib.request.Request(
        url,
        headers={"Authorization": api_key.strip()},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_url(url: str, timeout: int = 90, *, referer: str | None = None) -> bytes:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _pick_portrait_photo(photo: dict[str, Any]) -> str | None:
    src = photo.get("src") or {}
    for key in ("portrait", "large", "large2x", "medium", "original"):
        u = (src.get(key) or "").strip()
        if u:
            return u
    return None


def _new_actor_id(gender: str, index: int) -> str:
    g = "f" if gender == "female" else "m"
    return f"{BUILTIN_ID_PREFIX}{g}{index:02d}"


def seed_from_pexels(
    api_key: str,
    *,
    female_count: int = 12,
    male_count: int = 12,
    per_page: int = 15,
    merge_existing: bool = True,
    upload_supabase: bool = True,
) -> dict[str, Any]:
    """Download portrait photos from Pexels and write manifest + files.

    Requires PEXELS_API_KEY. Respects in-process cooldown for repeated admin calls.
    """
    global _last_seed_at
    now = time.time()
    if _last_seed_at and (now - _last_seed_at) < _SEED_COOLDOWN_S:
        wait = int(_SEED_COOLDOWN_S - (now - _last_seed_at))
        raise RuntimeError(f"Seed cooldown active — retry in {wait}s")

    key = (api_key or _byok.get("PEXELS_API_KEY") or "").strip()
    if not key:
        raise ValueError("PEXELS_API_KEY is required to seed built-in actors")

    female_count = max(0, min(int(female_count), 24))
    male_count = max(0, min(int(male_count), 24))
    if female_count + male_count < 1:
        raise ValueError("female_count + male_count must be at least 1")

    _ensure_dirs()
    manifest = _load_manifest_raw() if merge_existing else {"version": 1, "actors": []}
    existing_ids = {str(a.get("id")) for a in manifest.get("actors") or [] if isinstance(a, dict)}
    added: list[dict[str, Any]] = []
    errors: list[str] = []

    try:
        import storage as st
    except ImportError:
        st = None  # type: ignore

    for gender, count in (("female", female_count), ("male", male_count)):
        if count < 1:
            continue
        labels = DEFAULT_LABELS_F if gender == "female" else DEFAULT_LABELS_M
        try:
            data = _pexels_get(
                key,
                "search",
                {
                    "query": PEXELS_SEARCH[gender],
                    "per_page": str(max(count, per_page)),
                    "orientation": "portrait",
                },
            )
        except urllib.error.HTTPError as exc:
            errors.append(f"pexels search {gender}: HTTP {exc.code}")
            continue
        except Exception as exc:
            errors.append(f"pexels search {gender}: {exc}")
            continue

        photos = data.get("photos") or []
        idx = 0
        for photo in photos:
            if idx >= count:
                break
            if not isinstance(photo, dict):
                continue
            img_url = _pick_portrait_photo(photo)
            if not img_url:
                continue
            actor_id = _new_actor_id(gender, idx + 1)
            while actor_id in existing_ids:
                actor_id = f"{BUILTIN_ID_PREFIX}{uuid.uuid4().hex[:8]}"
            ext = ".jpg"
            if ".png" in img_url.lower():
                ext = ".png"
            filename = f"{actor_id}{ext}"
            try:
                img_bytes = _download_url(img_url)
            except Exception as exc:
                errors.append(f"download {actor_id}: {exc}")
                continue

            fp = _actor_filepath(filename)
            fp.write_bytes(img_bytes)
            public_url = None
            if upload_supabase and st and st.use_supabase():
                try:
                    mime = "image/png" if ext == ".png" else "image/jpeg"
                    public = st.upload_local_file(
                        st.BUCKET_AVATARS,
                        fp,
                        f"builtin/{filename}",
                        content_type=mime,
                    )
                    if st.is_http_url(public):
                        public_url = public
                except Exception as exc:
                    logger.warning("builtin.supabase_upload_failed id=%s err=%s", actor_id, exc)

            label = labels[idx % len(labels)]
            row = {
                "id": actor_id,
                "filename": filename,
                "label": label,
                "gender": gender,
                "vibe": "friendly",
                "setting": "home",
                "age_range": "26-35",
                "source": BUILTIN_SOURCE,
                "user_id": BUILTIN_USER_ID,
                "pexels_id": photo.get("id"),
                "pexels_url": photo.get("url"),
                "photographer": photo.get("photographer"),
                "photographer_url": photo.get("photographer_url"),
            }
            if public_url:
                row["public_url"] = public_url

            manifest.setdefault("actors", []).append(row)
            existing_ids.add(actor_id)
            added.append(actor_row_to_api(row))
            idx += 1

    _save_manifest(manifest)
    _last_seed_at = time.time()
    return {
        "added": len(added),
        "actors": added,
        "total_builtin": len(list_builtin_actors(include_missing_files=True)),
        "errors": errors,
    }


def _pinimg_urls_for_hash(image_hash: str) -> list[str]:
    """Build Pinterest CDN URLs (736x first — originals often 403 off-browser)."""
    h = (image_hash or "").strip().lower()
    h = re.sub(r"\.(jpg|jpeg|png|webp)$", "", h)
    if not re.fullmatch(r"[0-9a-f]{32}", h):
        return []
    path = f"{h[0:2]}/{h[2:4]}/{h[4:6]}/{h}.jpg"
    return [
        f"https://i.pinimg.com/736x/{path}",
        f"https://i.pinimg.com/474x/{path}",
        f"https://i.pinimg.com/236x/{path}",
        f"https://i.pinimg.com/originals/{path}",
    ]


def _download_pinimg(image_hash: str) -> tuple[bytes, str]:
    """Download image bytes from Pinterest CDN; returns (bytes, ext)."""
    last_err: Exception | None = None
    referer = "https://www.pinterest.com/"
    for url in _pinimg_urls_for_hash(image_hash):
        try:
            data = _download_url(url, referer=referer)
            if len(data) < 2048:
                continue
            ext = ".png" if ".png" in url.lower() or data[:8] == b"\x89PNG\r\n\x1a\n" else ".jpg"
            return data, ext
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Could not download pinimg for {image_hash}: {last_err}")


def _write_actor_sidecar(filename: str, meta: dict[str, Any]) -> None:
    """Write per-actor metadata JSON next to the image file."""
    stem = Path(filename).stem
    sidecar = BUILTIN_ACTORS_DIR / f"{stem}.meta.json"
    sidecar.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def seed_from_pinterest_curated(
    curated_path: Path | None = None,
    *,
    merge_existing: bool = True,
    upload_supabase: bool = True,
    female_count: int | None = None,
    male_count: int | None = None,
) -> dict[str, Any]:
    """Seed built-in actors from hand-curated Pinterest portrait list.

    Reads ``pinterest_curated.json`` (populated via MCP browser curation).
    Does not scrape Pinterest at runtime — only downloads pre-selected CDN URLs.
    """
    path = curated_path or _curated_list_path()
    if not path or not path.is_file():
        raise FileNotFoundError(
            f"Pinterest curated list not found: {curated_path or PINTEREST_CURATED_PATH}"
        )

    raw = json.loads(path.read_text(encoding="utf-8"))
    entries = raw.get("actors") or []
    if not isinstance(entries, list) or not entries:
        raise ValueError("pinterest_curated.json has no actors")

    _ensure_dirs()
    manifest = _load_manifest_raw() if merge_existing else {"version": 1, "actors": []}
    existing_ids = {str(a.get("id")) for a in manifest.get("actors") or [] if isinstance(a, dict)}
    existing_hashes = {
        str(a.get("image_hash") or "").strip().lower()
        for a in manifest.get("actors") or []
        if isinstance(a, dict) and a.get("image_hash")
    }

    try:
        import storage as st
    except ImportError:
        st = None  # type: ignore

    added: list[dict[str, Any]] = []
    errors: list[str] = []
    f_idx = m_idx = 0

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        gender = (entry.get("gender") or "").strip().lower()
        if gender not in ("female", "male"):
            continue
        if gender == "female":
            if female_count is not None and f_idx >= female_count:
                continue
            f_idx += 1
            slot = f_idx
        else:
            if male_count is not None and m_idx >= male_count:
                continue
            m_idx += 1
            slot = m_idx

        image_hash = str(entry.get("image_hash") or "").strip().lower()
        if not image_hash or image_hash in existing_hashes:
            continue

        actor_id = _new_actor_id(gender, slot)
        while actor_id in existing_ids:
            actor_id = f"{BUILTIN_ID_PREFIX}{uuid.uuid4().hex[:8]}"

        try:
            img_bytes, ext = _download_pinimg(image_hash)
        except Exception as exc:
            errors.append(f"download {image_hash}: {exc}")
            continue

        filename = f"{actor_id}{ext}"
        fp = _actor_filepath(filename)
        fp.write_bytes(img_bytes)

        public_url = None
        if upload_supabase and st and st.use_supabase():
            try:
                mime = "image/png" if ext == ".png" else "image/jpeg"
                public = st.upload_local_file(
                    st.BUCKET_AVATARS,
                    fp,
                    f"builtin/{filename}",
                    content_type=mime,
                )
                if st.is_http_url(public):
                    public_url = public
            except Exception as exc:
                logger.warning("builtin.supabase_upload_failed id=%s err=%s", actor_id, exc)

        label = (entry.get("label") or "").strip() or (
            DEFAULT_LABELS_F[(slot - 1) % len(DEFAULT_LABELS_F)]
            if gender == "female"
            else DEFAULT_LABELS_M[(slot - 1) % len(DEFAULT_LABELS_M)]
        )
        source_url = (entry.get("source_url") or "").strip()
        pin_id = (entry.get("pinterest_pin_id") or "").strip() or None

        row = {
            "id": actor_id,
            "filename": filename,
            "label": label,
            "gender": gender,
            "vibe": (entry.get("vibe") or "friendly").strip(),
            "setting": (entry.get("setting") or "home").strip(),
            "age_range": (entry.get("age_range") or "26-35").strip(),
            "source": BUILTIN_SOURCE,
            "user_id": BUILTIN_USER_ID,
            "curated_from": "pinterest",
            "image_hash": image_hash,
            "pinterest_url": source_url or None,
            "pinterest_pin_id": pin_id,
            "search_query": (entry.get("search_query") or "").strip() or None,
        }
        if public_url:
            row["public_url"] = public_url

        sidecar_meta = {
            "id": actor_id,
            "filename": filename,
            "gender": gender,
            "label": label,
            "source_url": source_url,
            "pinterest_pin_id": pin_id,
            "image_hash": image_hash,
            "curated_from": "pinterest",
            "search_query": row.get("search_query"),
        }
        _write_actor_sidecar(filename, sidecar_meta)

        manifest.setdefault("actors", []).append(row)
        existing_ids.add(actor_id)
        existing_hashes.add(image_hash)
        added.append(actor_row_to_api(row))

    _save_manifest(manifest)
    return {
        "added": len(added),
        "actors": added,
        "total_builtin": len(list_builtin_actors(include_missing_files=True)),
        "errors": errors,
        "source": "pinterest_curated",
    }
