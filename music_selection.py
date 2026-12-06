"""Genre-based music suggestion — real trending tracks + smart segment windows.

Primary discovery (when SPOTIFY_CLIENT_ID + SPOTIFY_CLIENT_SECRET are set):
  - Viral / chart playlists on Spotify (social-style trending picks)
  - Recommendations with audio-feature vibe targets
  - Optional Last.fm tag charts (LASTFM_API_KEY)

Spotify deprecated 30s preview_url for most dev apps (Nov 2024). Full beds use YouTube
(MUSIC_YOUTUBE_FULL + yt-dlp). When YouTube fails, iTunes Search supplies 30s preview URLs.

Segment selection uses Spotify audio-analysis sections (loudness peaks ≈ chorus/hook/drop).

Without Spotify credentials, returns an explicit error unless MUSIC_ALLOW_DEMO_FALLBACK=1
(curated music_library/ tracks, clearly labeled offline demo).
"""
from __future__ import annotations

import keys as _byok

import base64
import os
import random
import time
from dataclasses import dataclass, asdict
from typing import Any

import requests

from music import MUSIC_DIR

# Spotify seed_genre ids (subset of documented seeds)
GENRES: list[dict[str, str]] = [
    {"id": "pop", "label": "Pop", "spotify_seed": "pop"},
    {"id": "hip_hop", "label": "Hip-Hop", "spotify_seed": "hip-hop"},
    {"id": "trap", "label": "Trap", "spotify_seed": "trap"},
    {"id": "rnb", "label": "R&B", "spotify_seed": "r-n-b"},
    {"id": "electronic", "label": "Electronic", "spotify_seed": "electronic"},
    {"id": "dance", "label": "Dance / EDM", "spotify_seed": "dance"},
    {"id": "house", "label": "House", "spotify_seed": "house"},
    {"id": "indie", "label": "Indie", "spotify_seed": "indie"},
    {"id": "rock", "label": "Rock", "spotify_seed": "rock"},
    {"id": "latin", "label": "Latin", "spotify_seed": "latin"},
    {"id": "ambient", "label": "Ambient", "spotify_seed": "ambient"},
    {"id": "cinematic", "label": "Cinematic", "spotify_seed": "soundtrack"},
    {"id": "lofi", "label": "Lo-Fi", "spotify_seed": "chill"},
]

GENRE_IDS = {g["id"] for g in GENRES}
GENRE_BY_ID = {g["id"]: g for g in GENRES}

# Genre → Spotify playlist search queries (viral / social-style charts)
VIRAL_PLAYLIST_QUERIES: dict[str, list[str]] = {
    "pop": ["viral pop hits", "tiktok viral pop", "top 50 global"],
    "hip_hop": ["viral hip hop", "rap caviar", "tiktok rap hits"],
    "trap": ["trap nation", "viral trap", "tiktok trap"],
    "rnb": ["r&b viral", "chill r&b hits", "tiktok rnb"],
    "electronic": ["viral edm", "electronic dance hits", "tiktok edm"],
    "dance": ["viral dance", "club hits viral", "tiktok dance"],
    "house": ["house music viral", "tech house hits", "tiktok house edm"],
    "indie": ["indie viral", "indie pop hits", "tiktok indie"],
    "rock": ["viral rock", "rock hits", "alternative hits"],
    "latin": ["latin viral hits", "reggaeton viral", "baila reggaeton"],
    "ambient": ["ambient focus", "chill ambient", "lofi beats"],
    "cinematic": ["epic cinematic", "movie soundtrack hits", "trailer music"],
    "lofi": ["lofi hip hop beats", "chill lofi study", "lofi beats instrumental", "jazz lofi"],
}

# Curated library tracks — offline demo only (never presented as trending)
CURATED_TRACKS: list[dict[str, Any]] = [
    {
        "id": "trap_808",
        "genres": ["trap", "hip_hop"],
        "title": "808 Trap Groove",
        "artist": "Studio Library",
        "popularity": 82,
        "duration_s": 48,
        "chorus_start_s": 12,
        "energy": 0.88,
        "valence": 0.55,
        "danceability": 0.82,
        "local_file": "trap_808_beat.mp3",
    },
    {
        "id": "hood_bounce",
        "genres": ["hip_hop", "rnb", "trap", "pop", "dance"],
        "title": "Hood Bounce",
        "artist": "Studio Library",
        "popularity": 79,
        "duration_s": 48,
        "chorus_start_s": 10,
        "energy": 0.85,
        "valence": 0.58,
        "danceability": 0.80,
        "local_file": "hood_bounce_beat.mp3",
    },
    {
        "id": "dark_ambient",
        "genres": ["ambient", "cinematic", "electronic", "lofi"],
        "title": "Dark Ambient Loop",
        "artist": "Studio Library",
        "popularity": 71,
        "duration_s": 60,
        "chorus_start_s": 18,
        "energy": 0.42,
        "valence": 0.25,
        "danceability": 0.35,
        "local_file": "dark_ambient_loop.mp3",
    },
]

SPOTIFY_QUOTA_DOCS = "https://developer.spotify.com/documentation/web-api/concepts/quota-modes"
SPOTIFY_PREMIUM_DOCS = "https://developer.spotify.com/documentation/web-api"

_spotify_token_cache: tuple[str, float, str] | None = None  # (token, expires_at, auth_mode)
_spotify_last_error: dict[str, Any] | None = None  # last failed API call (for diagnostics)


@dataclass
class MusicSegment:
    start_s: float
    end_s: float
    duration_s: float
    label: str  # e.g. "chorus", "hook", "high-energy drop"
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Title keywords that clash with speech-heavy UGC beds
_CLUB_BANGER_WORDS = (
    "techno", "minimal techno", "tech house", "festival", "club mix", "nightclub",
    "bass boost", "hardstyle", "psytrance", "rave", "drop mix", "banger",
)
_HEAVY_EDM_WORDS = ("house music", "edm drop", "big room", "progressive house")
_UGC_BED_WORDS = (
    "chill", "lofi", "lo-fi", "acoustic", "ambient", "soft", "gentle", "mellow",
    "underscore", "background", "study", "vlog", "piano", "instrumental",
    "lifestyle", "bed", "calm", "relax",
)
_SOUNDTRACK_VOCAL_WORDS = (
    "soundtrack", "disney", "musical", "theme song", "broadway", "karaoke",
    "hakuna", "matata", "lion king", "frozen", "moana", "encanto", "pixar",
    "cast of", "original motion picture", "movie version",
)
_LOFI_BED_WORDS = (
    "lofi", "lo-fi", "lo fi", "chill hop", "chillhop", "study beats", "beats to",
    "jazz hop", "instrumental", "no copyright", "background music", "sleep beats",
)


@dataclass
class VibeContext:
    mood: str = ""
    energy: float | None = None  # 0–1 or inferred from mood/pace
    pace: str = ""  # slow | medium | fast
    hook_text: str = ""
    visual_vibe: str = ""
    content_type: str = ""
    has_speech: bool = False
    dance_energy: float | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> VibeContext:
        if not data:
            return cls()
        energy = data.get("energy")
        if energy is not None:
            try:
                energy = float(energy)
                if energy > 1.0:
                    energy = energy / 100.0
                energy = max(0.0, min(1.0, energy))
            except (TypeError, ValueError):
                energy = None
        dance = data.get("dance_energy")
        if dance is not None:
            try:
                dance = max(0.0, min(1.0, float(dance)))
            except (TypeError, ValueError):
                dance = None
        return cls(
            mood=str(data.get("mood") or "").strip(),
            energy=energy,
            pace=str(data.get("pace") or "").strip().lower(),
            hook_text=str(data.get("hook_text") or data.get("hook") or "").strip(),
            visual_vibe=str(data.get("visual_vibe") or "").strip(),
            content_type=str(data.get("content_type") or "").strip().lower(),
            has_speech=bool(data.get("has_speech")),
            dance_energy=dance,
        )


def list_genres() -> list[dict[str, str]]:
    return [{"id": g["id"], "label": g["label"]} for g in GENRES]


def _normalize_genres(genres: list[str]) -> list[str]:
    aliases = {"edm": "dance", "house_music": "house", "lo_fi": "lofi", "lofi_hip_hop": "lofi"}
    out: list[str] = []
    for g in genres:
        gid = (g or "").strip().lower().replace(" ", "_").replace("-", "_")
        gid = aliases.get(gid, gid)
        if gid in GENRE_IDS and gid not in out:
            out.append(gid)
    return out


def _demo_fallback_allowed() -> bool:
    return os.environ.get("MUSIC_ALLOW_DEMO_FALLBACK", "").strip().lower() in (
        "1", "true", "yes",
    )


def _spotify_configured() -> bool:
    return bool(_byok.get("SPOTIFY_CLIENT_ID") and _byok.get("SPOTIFY_CLIENT_SECRET"))


def _spotify_refresh_configured() -> bool:
    return bool(_spotify_configured() and os.environ.get("SPOTIFY_REFRESH_TOKEN", "").strip())


def _lastfm_configured() -> bool:
    return bool(os.environ.get("LASTFM_API_KEY"))


def _spotify_auth_mode() -> str:
    return "refresh_token" if _spotify_refresh_configured() else "client_credentials"


def _spotify_token_client_credentials() -> str | None:
    cid = os.environ["SPOTIFY_CLIENT_ID"]
    secret = os.environ["SPOTIFY_CLIENT_SECRET"]
    auth = base64.b64encode(f"{cid}:{secret}".encode()).decode()
    try:
        r = requests.post(
            "https://accounts.spotify.com/api/token",
            headers={"Authorization": f"Basic {auth}"},
            data={"grant_type": "client_credentials"},
            timeout=12,
        )
        r.raise_for_status()
        data = r.json()
        token = data["access_token"]
        expires = time.time() + int(data.get("expires_in", 3600))
        global _spotify_token_cache
        _spotify_token_cache = (token, expires, "client_credentials")
        return token
    except Exception as exc:
        global _spotify_last_error
        _spotify_last_error = {
            "path": "/api/token",
            "status": 0,
            "message": f"client_credentials_failed: {exc}"[:300],
        }
        return None


def _spotify_token_via_refresh() -> str | None:
    refresh = os.environ.get("SPOTIFY_REFRESH_TOKEN", "").strip()
    if not refresh:
        return None
    cid = os.environ["SPOTIFY_CLIENT_ID"]
    secret = os.environ["SPOTIFY_CLIENT_SECRET"]
    try:
        r = requests.post(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh,
                "client_id": cid,
                "client_secret": secret,
            },
            timeout=12,
        )
        r.raise_for_status()
        data = r.json()
        token = data["access_token"]
        expires = time.time() + int(data.get("expires_in", 3600))
        global _spotify_token_cache
        _spotify_token_cache = (token, expires, "refresh_token")
        return token
    except Exception as exc:
        global _spotify_last_error
        _spotify_last_error = {
            "path": "/api/token",
            "status": 0,
            "message": f"refresh_token_failed: {exc}"[:300],
        }
        return None


def _spotify_token() -> str | None:
    global _spotify_token_cache
    if not _spotify_configured():
        return None
    if _spotify_token_cache and _spotify_token_cache[1] > time.time() + 30:
        return _spotify_token_cache[0]

    if _spotify_refresh_configured():
        token = _spotify_token_via_refresh()
        if token:
            return token
    return _spotify_token_client_credentials()


def spotify_last_error() -> dict[str, Any] | None:
    """Last Spotify Web API failure (status + response body snippet)."""
    return dict(_spotify_last_error) if _spotify_last_error else None


def spotify_access_status(*, probe: bool = True) -> dict[str, Any]:
    """Token + optional search probe for UI/diagnostics."""
    if not _spotify_configured():
        return {"configured": False, "ready": False}
    auth_mode = _spotify_auth_mode()
    refresh_configured = _spotify_refresh_configured()
    token = _spotify_token()
    if not token:
        err = spotify_last_error()
        return {
            "configured": True,
            "ready": False,
            "token_ok": False,
            "auth_mode": auth_mode,
            "refresh_token_configured": refresh_configured,
            "error": (err or {}).get("message", "token_request_failed"),
            "quota_docs_url": SPOTIFY_QUOTA_DOCS,
        }
    out: dict[str, Any] = {
        "configured": True,
        "token_ok": True,
        "ready": False,
        "auth_mode": auth_mode,
        "refresh_token_configured": refresh_configured,
        "quota_docs_url": SPOTIFY_QUOTA_DOCS,
    }
    if _spotify_token_cache:
        out["auth_mode"] = _spotify_token_cache[2]
    if not probe:
        return out
    data = _spotify_get("/search", {"q": "test", "type": "track", "limit": 1, "market": "US"})
    if data is not None:
        out["ready"] = True
        return out
    err = spotify_last_error() or {}
    out["status"] = err.get("status")
    out["error"] = err.get("message", "search_failed")
    if err.get("status") == 403:
        out["premium_required"] = True
        out["hint"] = (
            "Spotify Premium must be on the same email as your Spotify Developer dashboard "
            "app owner (not just your consumer Premium account). Propagation can take a few "
            "hours after billing. SPOTIFY_REFRESH_TOKEN does not bypass this requirement."
        )
        out["help"] = (
            "Match Premium to the developer dashboard email, or request Extended Quota Mode "
            "for production apps."
        )
    elif err.get("status") == 404:
        out["endpoint_blocked"] = True
        out["hint"] = (
            "Recommendations/playlists may be blocked for new Development Mode apps "
            "(Nov 2024 policy). Track search + iTunes fallback still work when Premium unlocks."
        )
    return out


def _spotify_get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    global _spotify_last_error
    token = _spotify_token()
    if not token:
        _spotify_last_error = {"path": path, "status": 0, "message": "no_access_token"}
        return None
    try:
        r = requests.get(
            f"https://api.spotify.com/v1{path}",
            headers={"Authorization": f"Bearer {token}"},
            params=params or {},
            timeout=15,
        )
        if r.status_code != 200:
            body = (r.text or "").strip()
            _spotify_last_error = {
                "path": path,
                "status": r.status_code,
                "message": body[:500] if body else r.reason,
            }
            return None
        _spotify_last_error = None
        return r.json()
    except Exception as exc:
        _spotify_last_error = {"path": path, "status": 0, "message": str(exc)[:300]}
        return None


def _track_from_spotify_item(t: dict[str, Any], genres: list[str]) -> dict[str, Any] | None:
    track = t.get("track") if "track" in t else t
    if not track or track.get("is_local"):
        return None
    dur_ms = track.get("duration_ms") or 180000
    return {
        "id": f"spotify_{track['id']}",
        "spotify_id": track["id"],
        "genres": genres,
        "title": track.get("name", "Unknown"),
        "artist": ", ".join(a["name"] for a in (track.get("artists") or [])[:2]),
        "popularity": track.get("popularity") or 50,
        "duration_s": dur_ms / 1000.0,
        "preview_url": (track.get("preview_url") or ""),
        "external_url": (track.get("external_urls") or {}).get("spotify"),
        "local_file": None,
        "source": "spotify",
        "source_detail": "spotify",
    }


def _spotify_search_viral_playlists(genres: list[str], limit: int = 3) -> list[str]:
    """Return playlist IDs for viral/trending searches per genre."""
    market = os.environ.get("SPOTIFY_MARKET", "US")
    playlist_ids: list[str] = []
    seen: set[str] = set()

    for genre in genres[:2]:
        for query in VIRAL_PLAYLIST_QUERIES.get(genre, ["viral hits"])[:2]:
            data = _spotify_get("/search", {
                "q": query,
                "type": "playlist",
                "limit": limit,
                "market": market,
            })
            if not data:
                continue
            for pl in (data.get("playlists") or {}).get("items") or []:
                if not pl:
                    continue
                pid = pl.get("id")
                if pid and pid not in seen:
                    seen.add(pid)
                    playlist_ids.append(pid)
    return playlist_ids[:5]


def _spotify_playlist_tracks(playlist_id: str, genres: list[str], limit: int = 25) -> list[dict[str, Any]]:
    market = os.environ.get("SPOTIFY_MARKET", "US")
    data = _spotify_get(
        f"/playlists/{playlist_id}/tracks",
        {"limit": limit, "market": market, "fields": "items(track(id,name,artists,duration_ms,popularity,preview_url,external_urls,is_local))"},
    )
    if not data:
        return []
    min_pop = int(os.environ.get("SPOTIFY_MIN_POPULARITY", "55"))
    out: list[dict[str, Any]] = []
    for item in data.get("items") or []:
        row = _track_from_spotify_item(item, genres)
        if row and (row.get("popularity") or 0) >= min_pop:
            row["source_detail"] = "spotify_viral_playlist"
            out.append(row)
    return out


def _spotify_viral_tracks(genres: list[str]) -> list[dict[str, Any]]:
    """Tracks from Spotify viral/chart playlists (social-style trending)."""
    playlist_ids = _spotify_search_viral_playlists(genres)
    tracks: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for pid in playlist_ids:
        for t in _spotify_playlist_tracks(pid, genres):
            sid = t.get("spotify_id")
            if sid and sid not in seen_ids:
                seen_ids.add(sid)
                tracks.append(t)
    return tracks


def _vibe_targets(vibe: VibeContext) -> dict[str, float]:
    """Map clip context → Spotify recommendation / scoring targets."""
    mood = (vibe.mood or vibe.visual_vibe or "").lower()
    pace = vibe.pace
    hook = (vibe.hook_text or "").lower()

    valence = 0.55
    energy = vibe.energy if vibe.energy is not None else 0.65
    danceability = 0.6
    tempo = 120.0

    mood_map = {
        "happy": (0.85, 0.75, 0.75, 128.0),
        "joy": (0.85, 0.75, 0.75, 128.0),
        "excited": (0.8, 0.85, 0.8, 130.0),
        "hype": (0.7, 0.9, 0.85, 140.0),
        "energetic": (0.75, 0.88, 0.82, 135.0),
        "sad": (0.25, 0.35, 0.4, 90.0),
        "melancholy": (0.3, 0.4, 0.35, 85.0),
        "dark": (0.25, 0.55, 0.5, 100.0),
        "moody": (0.35, 0.5, 0.45, 95.0),
        "calm": (0.6, 0.35, 0.45, 80.0),
        "chill": (0.65, 0.4, 0.5, 85.0),
        "romantic": (0.75, 0.45, 0.55, 95.0),
        "aggressive": (0.35, 0.92, 0.7, 145.0),
        "funny": (0.75, 0.7, 0.7, 120.0),
        "inspirational": (0.7, 0.75, 0.65, 115.0),
    }
    for key, (v, e, d, t) in mood_map.items():
        if key in mood or key in hook:
            valence, energy, danceability, tempo = v, e, d, t
            break

    if pace == "slow":
        tempo = min(tempo, 95.0)
        energy = min(energy, 0.5)
        danceability = min(danceability, 0.55)
    elif pace == "fast":
        tempo = max(tempo, 125.0)
        energy = max(energy, 0.75)
        danceability = max(danceability, 0.7)

    # visual vibe keywords
    vis = vibe.visual_vibe.lower()
    if any(w in vis for w in ("neon", "club", "party", "dance")):
        danceability = max(danceability, 0.75)
        energy = max(energy, 0.7)
    if any(w in vis for w in ("soft", "warm", "cozy", "aesthetic")):
        valence = max(valence, 0.55)
        energy = min(energy, 0.55)

    if vibe.has_speech and (vibe.dance_energy is None or vibe.dance_energy < 0.35):
        energy = min(energy, 0.55)
        danceability = min(danceability, 0.5)
        tempo = min(tempo, 105.0)
    if vibe.content_type in ("talking_head", "testimonial", "product_demo"):
        energy = min(energy, 0.58)
        danceability = min(danceability, 0.52)

    return {
        "target_energy": round(energy, 2),
        "target_valence": round(valence, 2),
        "target_danceability": round(danceability, 2),
        "target_tempo": round(tempo, 1),
    }


def _apply_video_vibe_to_context(vibe_ctx: VibeContext, video_vibe: dict[str, Any] | None) -> VibeContext:
    """Merge analyzed video vibe into selection context (video wins over generic hints)."""
    if not video_vibe or not video_vibe.get("ok"):
        return vibe_ctx
    merged = {
        "mood": video_vibe.get("mood") or vibe_ctx.mood,
        "energy": video_vibe.get("energy", vibe_ctx.energy),
        "pace": video_vibe.get("pace") or vibe_ctx.pace,
        "visual_vibe": video_vibe.get("visual_vibe") or vibe_ctx.visual_vibe,
        "hook_text": vibe_ctx.hook_text,
        "content_type": video_vibe.get("content_type") or vibe_ctx.content_type,
        "has_speech": video_vibe.get("has_speech", vibe_ctx.has_speech),
        "dance_energy": video_vibe.get("dance_energy", vibe_ctx.dance_energy),
    }
    return VibeContext.from_dict(merged)


def _genre_mismatch_warning(genres: list[str], video_vibe: dict[str, Any] | None) -> str | None:
    if not video_vibe or not video_vibe.get("ok"):
        return None
    avoid = {str(g).lower() for g in (video_vibe.get("avoid_genres") or [])}
    heavy = avoid | {"dance", "trap"}
    if video_vibe.get("has_speech") and float(video_vibe.get("dance_energy") or 0) < 0.35:
        heavy.add("house")
    picked_heavy = [g for g in genres if g in heavy]
    if not picked_heavy:
        return None
    fit = video_vibe.get("music_style_fit") or ["lofi", "ambient", "pop"]
    return (
        f"Video looks like {video_vibe.get('content_type', 'UGC')} with speech — "
        f"{', '.join(picked_heavy)} may overpower dialogue. "
        f"Search biased toward {', '.join(fit[:3])} beds; your genres kept as soft preference."
    )


def _derive_search_queries(
    genres: list[str],
    vibe: VibeContext,
    video_vibe: dict[str, Any] | None,
) -> list[str]:
    """Build iTunes/Spotify search terms from video vibe, not generic genre labels."""
    if video_vibe and video_vibe.get("search_terms"):
        terms = list(video_vibe["search_terms"])
        for g in genres[:2]:
            if g in ("house", "dance", "electronic") and video_vibe.get("has_speech"):
                terms.extend([
                    f"chill {g.replace('_', ' ')} instrumental",
                    f"soft {g.replace('_', ' ')} vocal",
                ])
            elif g not in (video_vibe.get("avoid_genres") or []):
                terms.append(f"{g.replace('_', ' ')} instrumental background")
        seen: set[str] = set()
        out: list[str] = []
        for t in terms:
            key = t.lower().strip()
            if key and key not in seen:
                seen.add(key)
                out.append(t.strip())
        return out[:10]

    queries: list[str] = []
    mood = (vibe.mood or "").lower()
    if vibe.has_speech or vibe.content_type in ("talking_head", "testimonial"):
        queries.extend([
            "chill lofi beats instrumental",
            "soft vlog background music",
            "ugc ad underscore",
        ])
    for genre in genres[:2]:
        base = TRACK_SEARCH_QUERIES.get(genre, [genre.replace("_", " ")])
        if vibe.has_speech and genre in ("house", "dance", "electronic", "trap"):
            queries.extend([
                f"chill {genre.replace('_', ' ')} instrumental",
                f"tropical {genre.replace('_', ' ')} soft",
            ])
        else:
            queries.extend(base[:2])
    if mood in ("calm", "chill"):
        queries.extend(["ambient chill instrumental", "lofi study beats"])
    seen: set[str] = set()
    out = []
    for q in queries:
        k = q.lower()
        if k not in seen:
            seen.add(k)
            out.append(q)
    return out[:10] or ["chill instrumental background"]


# Direct track search (works when Premium unlocks search; playlists/recs may 404 on new apps)
TRACK_SEARCH_QUERIES: dict[str, list[str]] = {
    "house": ["house music", "tech house", "fred again", "viral house tiktok"],
    "dance": ["edm viral", "dance pop hits", "tiktok dance song"],
    "electronic": ["edm hits", "electronic dance viral"],
    "pop": ["viral pop tiktok", "top pop hits"],
    "hip_hop": ["viral rap", "tiktok rap"],
    "trap": ["trap beats viral", "tiktok trap"],
    "rnb": ["rnb viral", "tiktok rnb"],
    "indie": ["indie viral tiktok"],
    "rock": ["viral rock hits"],
    "latin": ["reggaeton viral", "latin hits tiktok"],
    "ambient": ["ambient chill"],
    "cinematic": ["epic cinematic music"],
    "lofi": ["lofi hip hop beats", "chill lofi study", "lofi beats to relax", "jazz lofi instrumental"],
}


def _spotify_search_tracks(
    genres: list[str],
    limit: int = 15,
    *,
    search_queries: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Search tracks by name/keyword — fallback when playlist/recommendations are blocked."""
    market = os.environ.get("SPOTIFY_MARKET", "US")
    min_pop = int(os.environ.get("SPOTIFY_MIN_POPULARITY", "55"))
    seen: set[str] = set()
    out: list[dict[str, Any]] = []

    queries = search_queries or []
    if not queries:
        for genre in genres[:2]:
            queries.extend(TRACK_SEARCH_QUERIES.get(genre, [genre.replace("_", " ")])[:2])

    for query in queries[:6]:
            data = _spotify_get("/search", {
                "q": query,
                "type": "track",
                "limit": min(limit, 10),
                "market": market,
            })
            if not data:
                continue
            for t in (data.get("tracks") or {}).get("items") or []:
                row = _track_from_spotify_item(t, genres)
                if not row:
                    continue
                sid = row.get("spotify_id")
                if sid and sid in seen:
                    continue
                if (row.get("popularity") or 0) < min_pop:
                    continue
                seen.add(sid)
                row["source_detail"] = "spotify_track_search"
                out.append(row)
    return out[:limit]


def _spotify_recommend(genres: list[str], vibe: VibeContext, limit: int = 12) -> list[dict[str, Any]]:
    token = _spotify_token()
    if not token:
        return []

    seeds = []
    for g in genres[:3]:
        if g == "lofi":
            seeds.extend(["chill", "ambient"])
        else:
            seed = GENRE_BY_ID.get(g, {}).get("spotify_seed")
            if seed:
                seeds.append(seed)
    if not seeds:
        seeds = ["pop"]
    # dedupe preserve order
    seen_seeds: set[str] = set()
    seeds = [s for s in seeds if not (s in seen_seeds or seen_seeds.add(s))]

    targets = _vibe_targets(vibe)
    if "lofi" in genres:
        targets = {
            **targets,
            "target_energy": min(targets.get("target_energy", 0.65), 0.42),
            "target_valence": min(targets.get("target_valence", 0.55), 0.50),
            "target_danceability": min(targets.get("target_danceability", 0.6), 0.48),
            "target_tempo": min(targets.get("target_tempo", 120.0), 92.0),
        }
    params: dict[str, Any] = {
        "seed_genres": ",".join(seeds),
        "limit": limit,
        "min_popularity": int(os.environ.get("SPOTIFY_MIN_POPULARITY", "55")),
        **targets,
    }
    market = os.environ.get("SPOTIFY_MARKET", "US")
    if market:
        params["market"] = market

    data = _spotify_get("/recommendations", params)
    if not data:
        return []

    out: list[dict[str, Any]] = []
    for t in data.get("tracks") or []:
        if not t:
            continue
        row = _track_from_spotify_item(t, genres)
        if row:
            row["source_detail"] = "spotify_recommendations"
            out.append(row)
    return out


def _track_from_itunes_item(t: dict[str, Any], genres: list[str]) -> dict[str, Any] | None:
    tid = t.get("trackId")
    if not tid or not t.get("previewUrl"):
        return None
    dur_ms = t.get("trackTimeMillis") or 180000
    return {
        "id": f"itunes_{tid}",
        "itunes_id": tid,
        "genres": genres,
        "title": t.get("trackName", "Unknown"),
        "artist": t.get("artistName", "Unknown"),
        "popularity": 65,
        "duration_s": dur_ms / 1000.0,
        "preview_url": t.get("previewUrl") or "",
        "external_url": t.get("trackViewUrl"),
        "local_file": None,
        "source": "itunes",
        "source_detail": "itunes_search",
    }


def _itunes_search_tracks(
    genres: list[str],
    limit: int = 12,
    *,
    search_queries: list[str] | None = None,
) -> list[dict[str, Any]]:
    """iTunes Search API fallback — no auth; 30s preview URLs for mux."""
    seen: set[int] = set()
    out: list[dict[str, Any]] = []
    queries = search_queries or []
    if not queries:
        for genre in genres[:2]:
            queries.extend(TRACK_SEARCH_QUERIES.get(genre, [genre.replace("_", " ")])[:2])
    for query in queries[:8]:
            try:
                r = requests.get(
                    "https://itunes.apple.com/search",
                    params={
                        "term": query,
                        "media": "music",
                        "entity": "song",
                        "limit": min(limit, 10),
                    },
                    timeout=12,
                )
                r.raise_for_status()
                for t in r.json().get("results") or []:
                    row = _track_from_itunes_item(t, genres)
                    if not row:
                        continue
                    tid = row.get("itunes_id")
                    if tid in seen:
                        continue
                    seen.add(tid)
                    out.append(row)
            except Exception:
                continue
    return out[:limit]


def _itunes_preview_for_track(
    artist: str,
    title: str,
    genres: list[str] | None = None,
) -> dict[str, Any] | None:
    """Resolve a 30s iTunes preview for a known artist+title (YouTube full-bed fallback)."""
    artist = (artist or "").strip()
    title = (title or "").strip()
    if not artist and not title:
        return None
    term = f"{artist} {title}".strip()
    try:
        r = requests.get(
            "https://itunes.apple.com/search",
            params={"term": term, "media": "music", "entity": "song", "limit": 8},
            timeout=12,
        )
        r.raise_for_status()
        results = r.json().get("results") or []
    except Exception:
        return None
    title_low = title.lower()
    artist_low = artist.lower()
    fallback_item: dict[str, Any] | None = None
    for t in results:
        if not t.get("previewUrl"):
            continue
        if fallback_item is None:
            fallback_item = t
        tname = (t.get("trackName") or "").lower()
        tartist = (t.get("artistName") or "").lower()
        title_ok = not title_low or title_low in tname or tname in title_low
        artist_ok = not artist_low or artist_low in tartist or tartist in artist_low
        if title_ok and artist_ok:
            row = _track_from_itunes_item(t, genres or [])
            if row:
                row["source_detail"] = "itunes_track_match"
            return row
    if fallback_item:
        row = _track_from_itunes_item(fallback_item, genres or [])
        if row:
            row["source_detail"] = "itunes_track_match"
        return row
    return None


def _lastfm_tag_tracks(genres: list[str], limit: int = 10) -> list[dict[str, Any]]:
    """Last.fm tag.gettoptracks — raw name/artist pairs."""
    if not _lastfm_configured():
        return []
    api_key = os.environ["LASTFM_API_KEY"]
    tag = genres[0] if genres else "pop"
    tag_map = {"hip_hop": "hip-hop", "rnb": "rnb", "lofi": "lofi"}
    tag = tag_map.get(tag, tag.replace("_", "-"))
    try:
        r = requests.get(
            "https://ws.audioscrobbler.com/2.0/",
            params={
                "method": "tag.gettoptracks",
                "tag": tag,
                "api_key": api_key,
                "format": "json",
                "limit": limit,
            },
            timeout=12,
        )
        r.raise_for_status()
        return (r.json().get("tracks") or {}).get("track") or []
    except Exception:
        return []


def _lastfm_trending_itunes(genres: list[str], limit: int = 8) -> list[dict[str, Any]]:
    """Last.fm trending → iTunes preview lookup (when Spotify search is blocked)."""
    if not _lastfm_configured():
        return []
    out: list[dict[str, Any]] = []
    for lt in _lastfm_tag_tracks(genres, limit=limit):
        name = lt.get("name", "")
        artist = (lt.get("artist") or {}).get("name", "")
        if not name or not artist:
            continue
        try:
            r = requests.get(
                "https://itunes.apple.com/search",
                params={"term": f"{name} {artist}", "media": "music", "entity": "song", "limit": 3},
                timeout=12,
            )
            r.raise_for_status()
            for t in r.json().get("results") or []:
                if name.lower() not in (t.get("trackName") or "").lower():
                    continue
                row = _track_from_itunes_item(t, genres)
                if row:
                    row["source_detail"] = "lastfm_itunes"
                    out.append(row)
                    break
        except Exception:
            continue
    return out


def _lastfm_trending(genres: list[str], limit: int = 10) -> list[dict[str, Any]]:
    """Resolve Last.fm top tracks for genre tags → Spotify search (when both keys set)."""
    if not _lastfm_configured() or not _spotify_configured():
        return []

    out: list[dict[str, Any]] = []
    tracks = _lastfm_tag_tracks(genres, limit=limit)
    market = os.environ.get("SPOTIFY_MARKET", "US")
    for lt in tracks:
        name = lt.get("name", "")
        artist = (lt.get("artist") or {}).get("name", "")
        if not name or not artist:
            continue
        q = f"track:{name} artist:{artist}"
        data = _spotify_get("/search", {"q": q, "type": "track", "limit": 1, "market": market})
        items = (data or {}).get("tracks", {}).get("items") or []
        if not items:
            continue
        row = _track_from_spotify_item(items[0], genres)
        if row:
            row["source_detail"] = "lastfm_trending"
            out.append(row)
    return out


def _spotify_audio_features(track_ids: list[str]) -> dict[str, dict[str, Any]]:
    if not track_ids:
        return {}
    # API accepts up to 100 ids
    ids = ",".join(track_ids[:50])
    data = _spotify_get("/audio-features", {"ids": ids})
    if not data:
        return {}
    features = data.get("audio_features") or []
    return {
        f["id"]: f for f in features if f and f.get("id")
    }


def _title_keyword_adjustment(
    track: dict[str, Any],
    vibe: VibeContext,
    video_vibe: dict[str, Any] | None,
) -> float:
    """-0.35..+0.15 adjustment from track title/artist keywords vs video vibe."""
    text = f"{track.get('title', '')} {track.get('artist', '')}".lower()
    adj = 0.0
    speech = vibe.has_speech or bool((video_vibe or {}).get("has_speech"))
    dance = vibe.dance_energy
    if dance is None and video_vibe:
        dance = float(video_vibe.get("dance_energy") or 0.2)
    low_dance = (dance or 0.2) < 0.35

    if speech and low_dance:
        for w in _CLUB_BANGER_WORDS:
            if w in text:
                adj -= 0.12
        for w in _HEAVY_EDM_WORDS:
            if w in text:
                adj -= 0.15
        for w in _UGC_BED_WORDS:
            if w in text:
                adj += 0.06
        if "instrumental" in text or "no vocals" in text:
            adj += 0.04
        if "feat." in text and "vocal" not in text and "acoustic" not in text:
            adj -= 0.03
    elif (dance or 0) >= 0.6:
        for w in ("house", "edm", "dance", "club", "remix"):
            if w in text:
                adj += 0.04

    return max(-0.35, min(0.15, adj))


def _genre_title_adjustment(track: dict[str, Any], genres: list[str] | None) -> float:
    """Boost/penalize titles that clearly match (or clash with) picked genres."""
    if not genres:
        return 0.0
    text = f"{track.get('title', '')} {track.get('artist', '')}".lower()
    adj = 0.0
    if any(g in ("lofi", "ambient") for g in genres):
        for w in _LOFI_BED_WORDS:
            if w in text:
                adj += 0.14
        for w in _SOUNDTRACK_VOCAL_WORDS:
            if w in text:
                adj -= 0.40
        if "instrumental" not in text and "beats" not in text and "lofi" not in text and "lo-fi" not in text:
            if (track.get("popularity") or 0) >= 82:
                adj -= 0.12
    return max(-0.5, min(0.25, adj))


def _vibe_score(
    track: dict[str, Any],
    features: dict[str, Any],
    targets: dict[str, float],
    *,
    vibe: VibeContext | None = None,
    video_vibe: dict[str, Any] | None = None,
    genres: list[str] | None = None,
) -> float:
    """0–1 fit score vs clip vibe (higher = better)."""
    pop = (track.get("popularity") or 50) / 100.0
    te = targets.get("target_energy", 0.65)
    tv = targets.get("target_valence", 0.55)
    td = targets.get("target_danceability", 0.6)
    tt = targets.get("target_tempo", 120.0)

    if features:
        e = features.get("energy", te)
        v = features.get("valence", tv)
        d = features.get("danceability", td)
        tempo = features.get("tempo", tt)
        tempo_delta = min(abs(tempo - tt) / 80.0, 1.0)
        fit = 1.0 - (
            0.35 * abs(e - te)
            + 0.25 * abs(v - tv)
            + 0.25 * abs(d - td)
            + 0.15 * tempo_delta
        )
    else:
        e = track.get("energy")
        v = track.get("valence")
        d = track.get("danceability")
        if e is None and v is None:
            fit = 0.52
        else:
            e = e if e is not None else te
            v = v if v is not None else tv
            d = d if d is not None else td
            fit = 1.0 - (
                0.4 * abs(float(e) - te)
                + 0.3 * abs(float(v) - tv)
                + 0.3 * abs(float(d) - td)
            )

    fit += _title_keyword_adjustment(track, vibe or VibeContext(), video_vibe)
    fit += _genre_title_adjustment(track, genres)
    fit = max(0.0, min(1.0, fit))

    # Boost viral playlist picks slightly; prefer tracks with preview for UX/mux
    detail = track.get("source_detail", "")
    viral_boost = 0.05 if "viral" in detail or "lastfm" in detail else 0.0
    preview_boost = 0.08 if track.get("preview_url") else 0.0
    pop_weight = 0.2 if (vibe and vibe.has_speech) else 0.35
    if genres and any(g in ("lofi", "ambient") for g in genres):
        pop_weight = 0.08
    return max(0.0, min(1.0, 0.55 * fit + pop_weight * pop + viral_boost + preview_boost))


def _build_vibe_match_reason(
    track: dict[str, Any],
    vibe: VibeContext,
    video_vibe: dict[str, Any] | None,
    score: float | None,
    search_queries: list[str],
) -> str:
    parts: list[str] = []
    if video_vibe and video_vibe.get("summary"):
        parts.append(video_vibe["summary"])
    elif vibe.visual_vibe:
        parts.append(vibe.visual_vibe)
    title = track.get("title", "Track")
    artist = track.get("artist", "")
    parts.append(f"Picked «{title}» by {artist}".strip())
    if video_vibe and video_vibe.get("has_speech"):
        parts.append("bed music under speech")
    if search_queries:
        parts.append(f"searched: {search_queries[0]}")
    if score is not None:
        parts.append(f"match {int(round(score * 100))}%")
    return " — ".join(parts)


def pick_segment(
    track_duration_s: float,
    target_duration_s: float,
    *,
    chorus_start_s: float | None = None,
    energy: float = 0.7,
    analysis: dict[str, Any] | None = None,
) -> MusicSegment:
    """Pick clip window aligned to video length; prefers chorus/hook/drop via analysis."""
    target = max(5.0, min(float(target_duration_s), 60.0))
    dur = max(target, float(track_duration_s or target))

    if analysis and analysis.get("sections"):
        return _segment_from_analysis(analysis, target, dur)

    if chorus_start_s is not None:
        start = max(0.0, float(chorus_start_s) - target * 0.15)
        return MusicSegment(
            start_s=round(start, 2),
            end_s=round(min(dur, start + target), 2),
            duration_s=round(min(target, dur - start), 2),
            label="chorus",
            reason="Curated chorus marker",
        )

    if energy >= 0.75:
        start = max(0.0, dur * 0.22 - target * 0.5)
        label, reason = "hook", "High-energy hook zone (heuristic)"
    else:
        start = max(0.0, (dur * 0.38) - target * 0.5)
        label, reason = "middle", "Mid-track bed (heuristic)"

    if start + target > dur:
        start = max(0.0, dur - target)
    end = min(dur, start + target)
    return MusicSegment(
        start_s=round(start, 2),
        end_s=round(end, 2),
        duration_s=round(end - start, 2),
        label=label,
        reason=reason,
    )


def _segment_from_analysis(
    analysis: dict[str, Any],
    target: float,
    track_dur: float,
) -> MusicSegment:
    """Use Spotify audio-analysis sections — loudness × confidence peaks ≈ chorus/drop."""
    sections = analysis.get("sections") or []
    if not sections:
        return pick_segment(track_dur, target, energy=0.7)

    scored: list[tuple[float, dict[str, Any], str, str]] = []
    for i, sec in enumerate(sections):
        start = float(sec.get("start", 0))
        sec_dur = float(sec.get("duration", 0))
        loudness = float(sec.get("loudness", -20))  # dB, closer to 0 = louder
        confidence = float(sec.get("confidence", 0.5))
        rel_pos = start / max(track_dur, 1.0)

        loud_norm = max(0.0, min(1.0, (loudness + 25) / 20.0))
        score = loud_norm * confidence

        # Prefer chorus zone (25–70%) for UGC; early peaks = hook; loudest late = drop
        if rel_pos < 0.28:
            label, reason = "hook", "Early high-energy hook (Spotify analysis)"
            score *= 1.15
        elif 0.25 <= rel_pos <= 0.72:
            label, reason = "chorus", "Chorus / peak section (Spotify analysis)"
            score *= 1.25
        elif rel_pos > 0.72:
            label, reason = "drop", "Late drop / climax (Spotify analysis)"
            score *= 1.1
        else:
            label, reason = "highlight", "High-energy highlight (Spotify analysis)"

        if sec_dur >= target * 0.5:
            scored.append((score, sec, label, reason))

    if not scored:
        # Fall back to loudest single section
        for sec in sections:
            loudness = float(sec.get("loudness", -20))
            confidence = float(sec.get("confidence", 0.5))
            loud_norm = max(0.0, min(1.0, (loudness + 25) / 20.0))
            scored.append((loud_norm * confidence, sec, "highlight", "Loudest section (Spotify analysis)"))

    scored.sort(key=lambda x: x[0], reverse=True)
    best_score, best_sec, label, reason = scored[0]

    start = float(best_sec.get("start", 0))
    # Center target window on section start (lead-in before drop/chorus)
    lead = min(target * 0.2, 4.0)
    start = max(0.0, start - lead)
    if start + target > track_dur:
        start = max(0.0, track_dur - target)
    end = min(track_dur, start + target)

    return MusicSegment(
        start_s=round(start, 2),
        end_s=round(end, 2),
        duration_s=round(end - start, 2),
        label=label,
        reason=reason,
    )


def _spotify_audio_analysis(track_id: str) -> dict[str, Any] | None:
    return _spotify_get(f"/audio-analysis/{track_id}")


def _curated_for_genres(genres: list[str]) -> list[dict[str, Any]]:
    if not genres:
        return list(CURATED_TRACKS)
    matched = [t for t in CURATED_TRACKS if any(g in t["genres"] for g in genres)]
    return matched or list(CURATED_TRACKS)


def _best_curated(genres: list[str]) -> dict[str, Any]:
    pool = _curated_for_genres(genres)
    return max(pool, key=lambda t: t.get("popularity", 0))


def _source_label(track: dict[str, Any]) -> str:
    detail = track.get("source_detail", track.get("source", ""))
    labels = {
        "spotify_viral_playlist": "Trending on Spotify (viral playlist)",
        "spotify_recommendations": "Trending on Spotify (recommendations)",
        "spotify_track_search": "Trending on Spotify (search)",
        "lastfm_trending": "Trending on Last.fm → Spotify",
        "lastfm_itunes": "Trending on Last.fm → iTunes preview",
        "itunes_search": "Trending chart (iTunes preview)",
        "itunes_track_match": "iTunes preview (matched track)",
        "spotify": "Trending on Spotify",
        "itunes": "Trending chart (iTunes preview)",
        "curated": "Offline demo library",
    }
    return labels.get(detail, labels.get(track.get("source", ""), "Spotify"))


def suggest_music(
    genres: list[str],
    duration_s: float = 30.0,
    *,
    vibe: dict[str, Any] | None = None,
    video_vibe: dict[str, Any] | None = None,
    video_path: str | None = None,
    youtube_url: str | None = None,
    allow_demo_fallback: bool | None = None,
) -> dict[str, Any]:
    """Pick a performing track + segment for genres, video length, and clip vibe."""
    normalized = _normalize_genres(genres)
    if not normalized:
        return {"error": "Select at least one genre", "genres_available": list_genres()}

    analyzed_vibe: dict[str, Any] | None = video_vibe
    if video_path and not (analyzed_vibe and analyzed_vibe.get("ok")):
        try:
            from video_vibe_analyzer import analyze_video_for_music_vibe
            analyzed_vibe = analyze_video_for_music_vibe(video_path)
        except Exception:
            analyzed_vibe = None

    vibe_ctx = _apply_video_vibe_to_context(VibeContext.from_dict(vibe), analyzed_vibe)
    targets = _vibe_targets(vibe_ctx)
    search_queries = _derive_search_queries(normalized, vibe_ctx, analyzed_vibe)
    genre_warning = _genre_mismatch_warning(normalized, analyzed_vibe)
    demo_ok = allow_demo_fallback if allow_demo_fallback is not None else _demo_fallback_allowed()

    if not _spotify_configured():
        if not demo_ok:
            return {
                "error": (
                    "Spotify credentials required for real trending music. "
                    "Set SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET in your environment. "
                    "Optional: MUSIC_ALLOW_DEMO_FALLBACK=1 for offline demo tracks only."
                ),
                "spotify_configured": False,
                "requires_spotify": True,
            }
        track = _best_curated(normalized)
        segment = pick_segment(
            track.get("duration_s", duration_s),
            duration_s,
            chorus_start_s=track.get("chorus_start_s"),
            energy=float(track.get("energy", 0.7)),
        )
        local_file = track.get("local_file")
        local_exists = bool(local_file and (MUSIC_DIR / local_file).exists())
        return {
            "ok": True,
            "source": "curated",
            "source_label": "Offline demo library (not viral)",
            "spotify_configured": False,
            "requires_spotify": True,
            "genres": normalized,
            "vibe_targets": targets,
            "track": {
                "id": track["id"],
                "title": track["title"],
                "artist": track["artist"],
                "popularity": track.get("popularity"),
                "duration_s": track.get("duration_s"),
                "preview_url": None,
                "external_url": None,
                "local_file": local_file if local_exists else None,
                "spotify_id": None,
            },
            "segment": segment.to_dict(),
            "segment_reason": segment.reason or segment.label,
            "vibe_match_score": None,
            "message": "Offline demo track — add Spotify keys for real trending songs",
            "mux_note": "Local demo file used for episode mix.",
            "preview_limited": False,
        }

    # ── Real music path: viral playlists + recommendations + optional Last.fm ──
    candidates: list[dict[str, Any]] = []
    candidates.extend(_spotify_search_tracks(normalized, search_queries=search_queries))
    candidates.extend(_spotify_viral_tracks(normalized))
    candidates.extend(_spotify_recommend(normalized, vibe_ctx))
    candidates.extend(_lastfm_trending(normalized))

    # Dedupe by spotify_id
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for t in candidates:
        sid = t.get("spotify_id")
        if sid and sid not in seen:
            seen.add(sid)
            unique.append(t)
    candidates = unique

    if not candidates:
        # Spotify keys set but search blocked (403) or recs 404 — iTunes + optional Last.fm
        candidates.extend(_itunes_search_tracks(normalized, search_queries=search_queries))
        candidates.extend(_lastfm_trending_itunes(normalized))
        seen_it: set[str] = set()
        unique_it: list[dict[str, Any]] = []
        for t in candidates:
            key = str(t.get("itunes_id") or t.get("id"))
            if key and key not in seen_it:
                seen_it.add(key)
                unique_it.append(t)
        candidates = unique_it

    if not candidates:
        if demo_ok:
            track = _best_curated(normalized)
            track = dict(track)
            track["source"] = "curated"
            track["source_detail"] = "curated"
        else:
            err = spotify_last_error() or {}
            msg = "No trending tracks found for selected genres. Try different genres or lower SPOTIFY_MIN_POPULARITY."
            if err.get("status") == 403:
                msg = (
                    "Spotify API blocked: Premium required on the Spotify Developer app owner account "
                    "(same email as dashboard). Propagation can take a few hours after billing. "
                    f"See {SPOTIFY_QUOTA_DOCS}"
                )
            return {
                "error": msg,
                "spotify_configured": True,
                "spotify_status": spotify_access_status(probe=False),
                "spotify_last_error": err or None,
                "fallback_note": "iTunes + Last.fm previews used when Spotify search is blocked.",
            }
    else:
        spotify_ids = [t["spotify_id"] for t in candidates if t.get("spotify_id")]
        features_map = _spotify_audio_features(spotify_ids)

        for t in candidates:
            sid = t.get("spotify_id")
            feat = features_map.get(sid or "", {})
            if feat:
                t["energy"] = feat.get("energy", 0.65)
                t["valence"] = feat.get("valence", 0.55)
                t["danceability"] = feat.get("danceability", 0.6)
                t["tempo"] = feat.get("tempo", 120.0)
            t["_vibe_score"] = _vibe_score(
                t, feat, targets, vibe=vibe_ctx, video_vibe=analyzed_vibe, genres=normalized,
            )

        ranked = sorted(
            candidates,
            key=lambda x: (
                x.get("_vibe_score", 0),
                1 if x.get("preview_url") else 0,
            ),
            reverse=True,
        )
        muxable = [t for t in ranked if t.get("preview_url")]
        if muxable:
            pick_pool = muxable[:5]
        elif ranked:
            # Spotify preview_url is usually null (API deprecation) — keep Spotify
            # identity for YouTube full-bed download; do not replace pick with iTunes here.
            pick_pool = ranked[:5]
        else:
            itunes_extra = _itunes_search_tracks(
                normalized, search_queries=search_queries,
            )
            for t in itunes_extra:
                if t.get("preview_url"):
                    t["_vibe_score"] = _vibe_score(
                        t, {}, targets, vibe=vibe_ctx, video_vibe=analyzed_vibe, genres=normalized,
                    )
            pick_pool = sorted(
                [t for t in itunes_extra if t.get("preview_url")],
                key=lambda x: x.get("_vibe_score", 0),
                reverse=True,
            )[:5]
        if vibe_ctx.has_speech or (analyzed_vibe and analyzed_vibe.get("has_speech")):
            track = pick_pool[0]
        else:
            track = random.choice(pick_pool[:3]) if len(pick_pool) > 1 else pick_pool[0]

    track_source = track.get("source", "spotify")
    source_label = _source_label(track)
    vibe_match = track.get("_vibe_score")

    analysis = None
    spotify_id = track.get("spotify_id")
    if spotify_id:
        analysis = _spotify_audio_analysis(spotify_id)

    local_file = track.get("local_file")
    local_exists = bool(local_file and (MUSIC_DIR / local_file).exists())
    has_preview = bool(track.get("preview_url"))

    from pathlib import Path as _Path
    from music_full_track import (
        full_track_relative_path,
        resolve_full_track_for_selection,
        summarize_yt_dlp_error,
        youtube_full_enabled,
    )

    full_track_meta: dict[str, Any] = {}
    full_local_rel: str | None = None
    yt_full_on = youtube_full_enabled()
    try:
        if yt_full_on and track_source in ("spotify", "itunes"):
            sel_probe = {
                "artist": track.get("artist"),
                "title": track.get("title"),
                "spotify_id": spotify_id,
                "youtube_url": (youtube_url or "").strip() or None,
                "expected_duration_s": track.get("duration_s"),
            }
            full_track_meta = resolve_full_track_for_selection(sel_probe)
            if full_track_meta.get("ok") and full_track_meta.get("path"):
                p = _Path(full_track_meta["path"])
                full_local_rel = full_track_meta.get("full_track_path") or full_track_relative_path(p)
    except Exception as exc:
        full_track_meta = {"ok": False, "error": str(exc)}

    itunes_preview_fallback = False
    if (
        not full_local_rel
        and not has_preview
        and track_source == "spotify"
        and yt_full_on
        and full_track_meta.get("error")
    ):
        itunes_match = _itunes_preview_for_track(
            track.get("artist", ""),
            track.get("title", ""),
            normalized,
        )
        if itunes_match and itunes_match.get("preview_url"):
            track["preview_url"] = itunes_match["preview_url"]
            if itunes_match.get("duration_s"):
                track["duration_s"] = itunes_match["duration_s"]
            has_preview = True
            itunes_preview_fallback = True

    track_duration_for_segment = float(track.get("duration_s") or duration_s)
    if full_track_meta.get("ok") and full_track_meta.get("duration_s"):
        track_duration_for_segment = float(full_track_meta["duration_s"])

    segment = pick_segment(
        track_duration_for_segment,
        duration_s,
        chorus_start_s=track.get("chorus_start_s"),
        energy=float(track.get("energy", targets.get("target_energy", 0.7))),
        analysis=analysis,
    )

    has_full = bool(full_local_rel)
    yt_failed = bool(
        yt_full_on
        and not has_full
        and full_track_meta.get("error"),
    )

    if has_full:
        search_note = ""
        if full_track_meta.get("search_query") and full_track_meta.get("search_query") != "direct_url":
            search_note = f" Matched via “{full_track_meta['search_query']}”."
        mux_note = (
            "Full track resolved via YouTube audio download."
            f"{search_note} "
            f"Segment {segment.label} trimmed from full song ({segment.start_s:.0f}s–{segment.end_s:.0f}s). "
            "You must have sync rights for commercial UGC."
        )
    elif yt_failed and has_preview and itunes_preview_fallback:
        yt_err = summarize_yt_dlp_error(full_track_meta.get("error") or "")
        mux_note = (
            f"YouTube full track unavailable ({yt_err}). "
            "Using iTunes 30s preview for the same track. "
            "Paste a YouTube URL or renew MUSIC_YOUTUBE_PROXIES for full-length beds."
        )
    elif yt_failed and has_preview:
        yt_err = summarize_yt_dlp_error(full_track_meta.get("error") or "")
        preview_label = "Spotify" if track_source == "spotify" else "iTunes"
        mux_note = (
            f"YouTube full track unavailable ({yt_err}). "
            f"Falling back to {preview_label} 30s preview for episode mix."
        )
    elif has_preview and track_source == "spotify":
        mux_note = (
            "Spotify 30s preview clip (rare — most tracks have no preview_url). "
            "Segment timing uses full-track analysis when available."
        )
    elif track_source == "spotify" and not has_preview and not has_full:
        yt_err = summarize_yt_dlp_error(full_track_meta.get("error") or "unknown")
        mux_note = (
            "Spotify discovery only (preview_url unavailable from API). "
            f"YouTube full track failed: {yt_err}. "
            "Set MUSIC_YOUTUBE_COOKIES_FILE or MUSIC_YOUTUBE_COOKIES_BROWSER=chrome, "
            "renew MUSIC_YOUTUBE_PROXIES credits, or paste a direct YouTube URL. "
            "No iTunes preview matched this artist/title."
        )
    elif has_preview and track_source == "itunes":
        mux_note = "Episode mix uses iTunes 30s preview clip (licensing)."
    elif local_exists:
        mux_note = "Local file used for full segment trim."
    else:
        mux_note = "No preview or full track — mix may skip music."

    preview_limited = bool(has_preview and not has_full and track_source in ("spotify", "itunes"))

    vibe_match_reason = _build_vibe_match_reason(
        track, vibe_ctx, analyzed_vibe, vibe_match, search_queries,
    )

    result: dict[str, Any] = {
        "ok": True,
        "source": track_source,
        "source_label": source_label,
        "spotify_configured": True,
        "spotify_status": spotify_access_status(probe=False),
        "requires_spotify": False,
        "genres": normalized,
        "vibe_targets": targets,
        "search_queries": search_queries,
        "vibe_context": {
            "mood": vibe_ctx.mood,
            "energy": vibe_ctx.energy,
            "pace": vibe_ctx.pace,
            "hook_text": vibe_ctx.hook_text[:120] if vibe_ctx.hook_text else "",
            "visual_vibe": vibe_ctx.visual_vibe,
            "content_type": vibe_ctx.content_type,
            "has_speech": vibe_ctx.has_speech,
            "dance_energy": vibe_ctx.dance_energy,
        },
        "video_vibe_analysis": analyzed_vibe if analyzed_vibe and analyzed_vibe.get("ok") else None,
        "genre_hint_warning": genre_warning,
        "vibe_match_reason": vibe_match_reason,
        "track": {
            "id": track["id"],
            "title": track["title"],
            "artist": track["artist"],
            "popularity": track.get("popularity"),
            "duration_s": track.get("duration_s"),
            "preview_url": track.get("preview_url") or None,
            "external_url": track.get("external_url"),
            "local_file": local_file if local_exists else None,
            "spotify_id": spotify_id,
            "energy": track.get("energy"),
            "valence": track.get("valence"),
            "danceability": track.get("danceability"),
        },
        "segment": segment.to_dict(),
        "segment_reason": segment.reason or segment.label,
        "vibe_match_score": round(vibe_match, 3) if vibe_match is not None else None,
        "message": source_label,
        "mux_note": mux_note,
        "preview_limited": preview_limited,
        "full_track_resolved": has_full,
        "full_track_path": full_local_rel,
        "youtube_url": full_track_meta.get("youtube_url") if has_full else None,
        "youtube_full_enabled": yt_full_on,
        "full_track_download": full_track_meta if full_track_meta else None,
    }
    return result
