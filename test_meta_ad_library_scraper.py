#!/usr/bin/env python3
"""Local smoke test for Meta Ad Library scraper (no auth required to run)."""
from __future__ import annotations

import json
import os
import sys

from meta_ad_library_scraper import (
    CURL_CFFI_AVAILABLE,
    META_ACCESS_TOKEN,
    META_PROXY,
    meta_scraper_enabled,
    scrape_meta_ads_by_keywords,
)


def main() -> int:
    query = (sys.argv[1] if len(sys.argv) > 1 else "nike").strip()
    limit = int(os.environ.get("META_TEST_LIMIT", "5"))
    print(f"META_AD_LIBRARY_ENABLED={meta_scraper_enabled()}")
    print(f"curl_cffi={CURL_CFFI_AVAILABLE}")
    print(f"META_AD_LIBRARY_PROXY configured={bool(META_PROXY)}")
    print(f"META_ACCESS_TOKEN configured={bool(META_ACCESS_TOKEN)}")
    print(f"Searching keyword={query!r} limit={limit}")
    if not META_PROXY:
        print(
            "NOTE: No META_AD_LIBRARY_PROXY — datacenter IPs are usually blocked; "
            "set a residential proxy in .env for production."
        )

    result = scrape_meta_ads_by_keywords([query], per_keyword_limit=limit)
    print(f"sources={result.sources}")
    print(f"blocked={result.blocked}")
    if result.errors:
        print("errors:")
        for e in result.errors:
            print(f"  - {e}")
    print(f"items={len(result.items)}")
    from meta_ad_library_scraper import meta_item_has_visual

    with_media = sum(1 for it in result.items if meta_item_has_visual(it))
    print(f"items_with_media_urls={with_media}/{len(result.items)}")
    for item in result.items[:3]:
        raw = item.get("raw") or {}
        thumb = item.get("thumbnail_url") or raw.get("thumbnail_url") or raw.get("image_url")
        print(
            f"  - {raw.get('page_name')}: {item.get('hook', '')[:60]} "
            f"({raw.get('days_running')}d) media={bool(thumb)}"
        )
        if thumb:
            print(f"      thumb: {str(thumb)[:80]}...")
    if result.items:
        print(json.dumps(result.items[0], indent=2)[:1200])
        return 0
    return 1 if result.blocked or result.errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
