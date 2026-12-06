"""Probe Meta Ad Library HTML responses (diagnostic)."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from meta_ad_library_scraper import (  # noqa: E402
    _build_session,
    _library_referer,
    _session_get,
    _warm_session,
    WEB_API_BASES,
)
from urllib.parse import urlencode

QUERY = sys.argv[1] if len(sys.argv) > 1 else "arcads"
OUT = ROOT / "data"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    referer = _library_referer(country="US", query=QUERY)
    fb_ref = referer.replace("meta.com", "facebook.com")
    session = _build_session()
    tokens = _warm_session(session, referer)

    print("=== Warmup tokens ===")
    for k, v in tokens.items():
        if not k.startswith("_"):
            print(f"  {k}: {v[:60] if isinstance(v, str) else v}")

    try:
        cookies = session.cookies.get_dict()  # type: ignore[attr-defined]
    except Exception:
        cookies = {}
    print("=== Cookies ===", list(cookies.keys()))

    print("\n=== Seed facebook.com home ===")
    home = _session_get(
        session,
        "https://www.facebook.com/",
        timeout=45,
        headers={"Accept": "text/html,application/xhtml+xml"},
    )
    print(f"home status={home.status_code} len={len(home.text or '')}")

    print("\n=== Library page (facebook.com) ===")
    resp = _session_get(
        session,
        fb_ref,
        timeout=45,
        headers={"Accept": "text/html,application/xhtml+xml"},
    )
    html = resp.text or ""
    print(f"status={resp.status_code} len={len(html)}")
    path = OUT / "meta_library_page.html"
    path.write_text(html[:1_000_000], encoding="utf-8", errors="replace")
    print(f"saved {path}")

    for pat in (
        "ad_archive_id",
        "executeChallenge",
        "__rd_verify",
        "LSD",
        "Sorry, something went wrong",
        "Log in",
        "search_results",
    ):
        n = len(re.findall(re.escape(pat), html, re.I))
        if n:
            print(f"  {pat!r}: {n}")

    ids = re.findall(r'"ad_archive_id"\s*:\s*"(\d+)"', html)
    ids += re.findall(r'"ad_archive_id":"(\d+)"', html)
    print(f"  ad_archive_id matches: {len(ids)}", ids[:8])

    print("\n=== API endpoints ===")
    params = {
        "active_status": "active",
        "ad_type": "all",
        "country": "US",
        "media_type": "video",
        "limit": "10",
        "search_type": "keyword_unordered",
        "q": QUERY,
    }
    headers = {
        "Accept": "*/*",
        "Referer": fb_ref,
        "X-Requested-With": "XMLHttpRequest",
        "Origin": "https://www.facebook.com",
    }
    if tokens.get("lsd"):
        headers["X-FB-LSD"] = tokens["lsd"]
    if tokens.get("hsi"):
        headers["X-FB-Request-Analytics-Tags"] = "graphservice"

    for api_base in WEB_API_BASES:
        url = api_base + "?" + urlencode(params)
        r = _session_get(session, url, headers=headers, timeout=45)
        text = r.text or ""
        name = "fb" if "facebook.com" in api_base else "meta"
        p = OUT / f"meta_api_{name}.html"
        p.write_text(text[:200_000], encoding="utf-8", errors="replace")
        title = re.search(r"<title[^>]*>([^<]+)</title>", text, re.I)
        print(f"\n{api_base}")
        print(f"  status={r.status_code} len={len(text)} ct={r.headers.get('content-type','')}")
        print(f"  title={title.group(1) if title else 'n/a'}")
        print(f"  saved {p}")
        if "Sorry, something went wrong" in text:
            print("  >> Facebook generic error page")
        if text.strip().startswith("{"):
            print("  >> JSON response (good)")
            print("  head:", text[:200])


if __name__ == "__main__":
    main()
