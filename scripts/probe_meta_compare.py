"""Compare curl_cffi vs requests and meta.com vs facebook.com."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

QUERY = sys.argv[1] if len(sys.argv) > 1 else "nike"
PROXY = os.environ.get("META_AD_LIBRARY_PROXY", "")

URLS = {
    "meta_lib": "https://www.meta.com/ads/library/?"
    + urlencode(
        {
            "active_status": "active",
            "ad_type": "all",
            "country": "US",
            "media_type": "all",
            "q": QUERY,
            "search_type": "keyword_unordered",
        }
    ),
    "fb_lib": "https://www.facebook.com/ads/library/?"
    + urlencode(
        {
            "active_status": "active",
            "ad_type": "all",
            "country": "US",
            "media_type": "all",
            "q": QUERY,
            "search_type": "keyword_unordered",
        }
    ),
}


def fetch(label: str, use_curl: bool) -> None:
    import requests

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml",
    }
    proxies = None
    if PROXY:
        proxies = {"http": PROXY, "https": PROXY}

    for name, url in URLS.items():
        try:
            if use_curl:
                from curl_cffi import requests as cr

                s = cr.Session(impersonate="chrome120")
                s.headers.update(headers)
                if proxies:
                    s.proxies.update(proxies)
                r = s.get(url, timeout=45)
            else:
                r = requests.get(url, headers=headers, proxies=proxies, timeout=45)
            html = r.text or ""
            lsd = bool(re.search(r'"LSD",\[\],\{"token":"([^"]+)"', html))
            ids = len(re.findall(r"ad_archive_id", html))
            sorry = "Sorry, something went wrong" in html
            err_store = "Meta Store" in html
            print(
                f"{label:12} {name:8} status={r.status_code} len={len(html):7} "
                f"lsd={lsd} ad_ids={ids} sorry={sorry} meta_err={err_store}"
            )
        except Exception as exc:
            print(f"{label:12} {name:8} EXC {exc}")


def main() -> None:
    print("proxy configured:", bool(PROXY))
    fetch("curl_cffi", True)
    fetch("requests", False)


if __name__ == "__main__":
    main()
