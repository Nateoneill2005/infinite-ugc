"""Extract human-readable error hints from saved Meta HTML probes."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def scan(path: Path) -> None:
    if not path.exists():
        print(f"missing {path}")
        return
    html = path.read_text(encoding="utf-8", errors="replace")
    print(f"\n=== {path.name} ({len(html)} bytes) ===")
    title = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
    print("title:", (title.group(1) if title else "n/a")[:80])
    h1 = re.search(r"<h1[^>]*>([^<]+)</h1>", html, re.I)
    if h1:
        print("h1:", h1.group(1)[:120])
    for phrase in (
        "Sorry, something went wrong",
        "Log in to Facebook",
        "You must log in",
        "checkpoint",
        "consent",
        "executeChallenge",
        "__rd_verify",
        "DefaultErrorRootFallback",
        "ad_archive_id",
        "AdLibrarySearch",
    ):
        if phrase.lower() in html.lower():
            print("  found:", phrase)
    for script in re.finditer(
        r'<script type="application/json"[^>]*>(\{.*?\})</script>',
        html,
        re.DOTALL,
    ):
        blob = script.group(1)
        if len(blob) > 50000:
            continue
        if "error" in blob.lower() or "route" in blob.lower():
            try:
                data = json.loads(blob)
                text = json.dumps(data)[:500]
                print("  json snippet:", text)
            except json.JSONDecodeError:
                pass
        break


def main() -> None:
    for name in (
        "meta_api_fb.html",
        "meta_api_meta.html",
        "meta_library_page.html",
    ):
        scan(DATA / name)


if __name__ == "__main__":
    main()
