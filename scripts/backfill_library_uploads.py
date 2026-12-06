"""Upload local library images to Supabase uploads bucket (one-shot recovery)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import database as db  # noqa: E402
import storage as media_storage  # noqa: E402


def main() -> int:
    if not media_storage.use_supabase():
        print("Supabase not configured — nothing to backfill")
        return 0
    rows = db.list_library_images()
    uploaded = 0
    missing = 0
    for row in rows:
        fp = (row.get("file_path") or "").strip()
        if not fp:
            continue
        local = ROOT / fp
        if not local.is_file():
            missing += 1
            continue
        fname = local.name
        key = f"library/{fname}"
        try:
            media_storage.persist_local_file(
                media_storage.BUCKET_UPLOADS, local, key,
            )
            uploaded += 1
            print(f"  uploaded {row['id']}: {key}")
        except Exception as exc:
            print(f"  failed {row['id']}: {exc}")
    print(f"Done: {uploaded} uploaded, {missing} missing on disk")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
