#!/usr/bin/env python3
"""Verify Meta scrape rows have displayable media URLs (run after deploy or locally)."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from meta_ad_library_scraper import (  # noqa: E402
    meta_item_has_visual,
    scrape_meta_ads_by_keywords,
)


def main() -> int:
    query = (sys.argv[1] if len(sys.argv) > 1 else "earnin").strip()
    limit = int(os.environ.get("META_TEST_LIMIT", "6"))
    print(f"Scraping Meta Ad Library: query={query!r} limit={limit}")
    result = scrape_meta_ads_by_keywords([query], per_keyword_limit=limit)
    print(f"sources={result.sources} items={len(result.items)} blocked={result.blocked}")
    if result.errors:
        print("errors:", *result.errors[:5], sep="\n  ")
    ok = 0
    for i, item in enumerate(result.items):
        raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
        ad_id = raw.get("ad_archive_id") or f"idx_{i}"
        has = meta_item_has_visual(item)
        thumb = item.get("thumbnail_url") or raw.get("thumbnail_url") or raw.get("image_url")
        print(f"  [{ad_id}] visual={has} page={raw.get('page_name')!r}")
        if thumb:
            print(f"       {str(thumb)[:100]}")
            ok += 1
    print(f"displayable={ok}/{len(result.items)}")
    if result.items:
        print(json.dumps(result.items[0], indent=2)[:1500])
    return 0 if ok > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
