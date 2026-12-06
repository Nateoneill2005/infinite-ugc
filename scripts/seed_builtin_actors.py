#!/usr/bin/env python3
"""Seed built-in actor portraits for Infinite UGC Actor Library.

Usage:
  # Pinterest curated set (default — no API key; uses data/avatars/builtin/pinterest_curated.json)
  python scripts/seed_builtin_actors.py
  python scripts/seed_builtin_actors.py --source pinterest --female 10 --male 10

  # Pexels licensed stock (requires PEXELS_API_KEY)
  python scripts/seed_builtin_actors.py --source pexels --female 12 --male 12

  # Replace manifest instead of merging
  python scripts/seed_builtin_actors.py --fresh

Pinterest list is hand-curated via MCP browser (see pinterest_curated.json).
Re-curate by editing that file or re-running browser collection workflow.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

import builtin_actors as ba


def main() -> int:
    p = argparse.ArgumentParser(description="Seed built-in actors (Pinterest curated or Pexels)")
    p.add_argument(
        "--source",
        choices=("pinterest", "pexels"),
        default="pinterest",
        help="Seed source (default: pinterest curated JSON)",
    )
    p.add_argument("--female", type=int, default=None, help="Max female portraits")
    p.add_argument("--male", type=int, default=None, help="Max male portraits")
    p.add_argument(
        "--fresh",
        action="store_true",
        help="Replace manifest instead of merging with existing entries",
    )
    p.add_argument(
        "--curated",
        type=Path,
        default=None,
        help="Path to pinterest_curated.json (default: data/avatars/builtin/pinterest_curated.json)",
    )
    args = p.parse_args()
    merge = not args.fresh

    try:
        if args.source == "pinterest":
            result = ba.seed_from_pinterest_curated(
                args.curated,
                merge_existing=merge,
                female_count=args.female,
                male_count=args.male,
            )
        else:
            key = os.environ.get("PEXELS_API_KEY", "").strip()
            if not key:
                print("ERROR: Set PEXELS_API_KEY (https://www.pexels.com/api/)", file=sys.stderr)
                return 1
            result = ba.seed_from_pexels(
                key,
                female_count=args.female if args.female is not None else 12,
                male_count=args.male if args.male is not None else 12,
                merge_existing=merge,
            )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Source: {result.get('source', args.source)}")
    print(f"Added {result['added']} actors (total in manifest: {result['total_builtin']})")
    if result.get("errors"):
        print("Warnings:")
        for err in result["errors"]:
            print(f"  - {err}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
