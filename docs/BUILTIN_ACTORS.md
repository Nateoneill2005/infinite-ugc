# Built-in Actor Library

Infinite UGC ships a **built-in actor library** — diverse selfie-style face references ready on day one, separate from user uploads and AI-generated avatars.

## Why not Pinterest?

Bulk-scraping Pinterest violates their Terms of Service. Using random people's selfies as commercial AI face references raises **likeness and privacy** risk. Production does **not** include a Pinterest scraper in the default UX.

Licensed stock (Pexels) or AI-generated system avatars are the supported paths.

## Data layout

| Path | Purpose |
|------|---------|
| `data/avatars/builtin/` | Image files (`bi_f01.jpg`, …) |
| `data/avatars/builtin/manifest.json` | Metadata: gender, label, vibe, Pexels attribution |

Built-in actors use `source: "builtin"` and `user_id: 0` in API responses.

## API

- `GET /api/avatars/builtin` — list built-in actors (authenticated)
- `POST /api/admin/actors/seed-from-pexels` — super-admin only; body `{ "female_count": 12, "male_count": 12 }`

## Seed locally

```bash
# .env: PEXELS_API_KEY=your_key  (free at https://www.pexels.com/api/)
python scripts/seed_builtin_actors.py
# Or with counts:
python scripts/seed_builtin_actors.py --female 12 --male 12
```

## Seed on Railway

1. Set `PEXELS_API_KEY` in Railway service variables.
2. One-time: `railway run python scripts/seed_builtin_actors.py`  
   Or call `POST /api/admin/actors/seed-from-pexels` as a super-admin (120s cooldown between runs).

Images persist on the volume at `data/avatars/builtin/`; with Supabase configured, uploads also go to the `avatars` bucket under `builtin/`.

## Env vars

| Variable | Required | Description |
|----------|----------|-------------|
| `PEXELS_API_KEY` | For seeding only | Pexels API key |

## Attribution

When displaying built-in actors sourced from Pexels, honor [Pexels license](https://www.pexels.com/license/) (free use; credit photographers when practical). Manifest stores `photographer` and `pexels_url` per row.
