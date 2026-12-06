# B-roll server extensions (Infinite UGC)

Mounted from `dist/index.js` via `require('../extensions')`.

## Snapchat captions

- `POST /api/captions/analyze` — vision + optional Whisper transcript → 3–5 hook captions
- `POST /api/auto-edit/:avatarId/batch` — mass gen with `captionVariantsPerVideo`, `analyzeVideos`
- `PATCH /api/auto-edit/:id/caption` — pick a variant before render
- `POST /api/auto-edit/:id/caption-suggest` — regenerate suggestions

## Env

Uses existing broll server `.env`: `XAI_API_KEY` (preferred vision), `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` (Whisper).

## Tests

```bash
cd server && npm test
```
