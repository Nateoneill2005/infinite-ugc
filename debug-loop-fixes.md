# Debug loop fixes

## Fix 1 — Atlas dual-ref HTTP 400 (pipeline.py + server.py)
**Root cause:** UGC builds with explicit avatar face passed `face_image_path` to Atlas as a second `reference_images` slot (`dual_face_ref=true` in Railway logs). Atlas Seedance r2v rejects dual scene+face refs even with Supabase URLs.

**Change:** `_try_atlas` always uses single scene ref + `extra_reference_urls` for avatar identity. Server skips `face_for_video` when Atlas is primary and includes avatar in `extra_refs`.

## Fix 2 — PoYo never attempted after Atlas 400 (pipeline.py)
**Root cause:** Railway deployment lacked fallback-eligibility match for `400 Client Error: ... atlascloud.ai`. Primary exception re-raised before `SEEDANCE_FALLBACK_CHAIN`.

**Change:** Expanded `_seedance_failure_is_fallback_eligible`; `_atlas_run_model` raises `RuntimeError` with HTTP status + response body (logged via `atlas.generate.error`).

## Fix 3 — Replicate CDN refs for Atlas/PoYo (pipeline.py)
**Root cause:** HTTP face URLs from Replicate CDN could reach Atlas/PoYo without re-hosting.

**Change:** `seedance_r2v` re-downloads and re-uploads Replicate CDN face URLs via `_upload_seedance_reference`. `_upload_to_poyo` prefers Supabase `public_url_for_local_file` like Atlas.

## Fix 4 — Regression tests (tests/test_seedance_fallback_eligible.py)
Added tests for Atlas 400 fallback eligibility, Atlas HTTP error body form, and auto-face-cutout disabled flag.
