"""Check Spotify API access (run after enabling Premium on the developer account)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ENV = ROOT / ".env"
if ENV.exists():
    for line in ENV.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _fetch_token() -> tuple[str | None, str]:
    """Return (access_token, auth_mode)."""
    from music_selection import _spotify_token, _spotify_auth_mode, spotify_last_error

    mode = _spotify_auth_mode()
    tok = _spotify_token()
    if not tok:
        err = spotify_last_error() or {}
        print(f"Token failed ({mode}): {err.get('message', 'unknown')[:200]}")
        return None, mode
    print(f"Token OK ({mode})")
    return tok, mode


def main() -> int:
    cid = os.environ.get("SPOTIFY_CLIENT_ID", "")
    secret = os.environ.get("SPOTIFY_CLIENT_SECRET", "")
    if not cid or not secret:
        print("Missing SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET in .env")
        return 1

    refresh = os.environ.get("SPOTIFY_REFRESH_TOKEN", "").strip()
    if refresh:
        print("SPOTIFY_REFRESH_TOKEN set — using refresh_token auth (falls back to client_credentials)")

    tok, mode = _fetch_token()
    if not tok:
        return 1

    h = {"Authorization": f"Bearer {tok}"}

    checks = [
        ("Search tracks (house)", "/search", {"q": "house music viral", "type": "track", "limit": 2, "market": "US"}),
        ("Search playlists", "/search", {"q": "house viral", "type": "playlist", "limit": 1, "market": "US"}),
        ("Recommendations", "/recommendations", {"seed_genres": "house", "limit": 2, "market": "US"}),
    ]
    ok = 0
    for label, path, params in checks:
        r2 = requests.get(f"https://api.spotify.com/v1{path}", headers=h, params=params, timeout=15)
        print(f"{label}: {r2.status_code}")
        if r2.status_code == 200:
            ok += 1
            j = r2.json()
            if j.get("tracks", {}).get("items"):
                t = j["tracks"]["items"][0]
                print(f"  -> {t['name']} - {t['artists'][0]['name']} (preview: {bool(t.get('preview_url'))})")
        elif r2.status_code == 403:
            body = (r2.text or "").strip()
            print(f"  -> {body[:200]}")
            if "premium" in body.lower():
                print("  -> Premium must be on the Spotify Developer app owner email (not just any account).")
                print("  -> Propagation delay: can take a few hours after billing (e.g. next cycle 25/06/2026).")
                print("  -> Authorization Code / refresh token does NOT bypass app-owner Premium requirement.")
        elif r2.status_code == 404:
            print("  -> Endpoint blocked for new Spotify apps (Nov 2024 policy).")
        else:
            print(f"  -> {r2.text[:120]}")

    from music_selection import spotify_access_status, suggest_music

    status = spotify_access_status(probe=True)
    print(f"\nDiagnostics: ready={status.get('ready')} auth_mode={status.get('auth_mode')}")
    if status.get("hint"):
        print(f"  hint: {status['hint']}")
    if status.get("quota_docs_url"):
        print(f"  quota docs: {status['quota_docs_url']}")

    house = suggest_music(["house"], duration_s=15.0)
    fallback_ok = False
    if house.get("ok"):
        print(f"\nHouse suggest OK: {house.get('source')} — {house['track']['title']}")
        fallback_ok = house.get("source") != "spotify"
    elif house.get("error"):
        print(f"\nHouse suggest: {house['error'][:200]}")

    if ok:
        print("\nSpotify search/playlists are ready. Run: python scripts/test_house_music_mux.py")
        return 0
    if fallback_ok:
        print("\nSpotify API still blocked (403) — UGC uses iTunes/Last.fm fallback for house music.")
        print("Match Premium to developer dashboard email; see quota docs above.")
        return 0
    print("\nNot ready — no Spotify access and no fallback tracks found.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
