# Self-hosted & local development (Infinite UGC / Drama Studio)

Run the same stack on **localhost** for development or **on-premises** for enterprise customers. Production SaaS uses **Vercel (frontend)** + **Railway (API)**; self-hosted uses one API process plus a static frontend (or Vite dev proxy).

## Architecture

| Mode | Frontend | API | Auth |
|------|----------|-----|------|
| **Local dev** | Vite `http://localhost:5173` | Flask `http://127.0.0.1:5055` | JWT in `localStorage` |
| **Production SaaS** | `https://infiniteugc.io` | Railway (proxied via `/api`) | JWT + cookies |
| **Self-hosted** | Nginx static or `vite preview` | Gunicorn/Docker `:8080` | JWT; set `APP_URL` + `CORS_ORIGINS` |

The frontend always calls `/api/...` unless `VITE_API_URL` is set at **build time** (required when the UI and API are on different origins without a reverse proxy).

## Quick start — localhost

### 1. Environment

```powershell
cd drama_studio
copy .env.template .env
# Required minimum:
#   DATABASE_URL, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, JWT_SECRET
#   GEMINI_API_KEY  (Clone Reel, content analyst)
# Local-friendly defaults:
#   PORT=5055
#   CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
#   APP_URL=http://localhost:5173
```

### 2. Start API + frontend

```powershell
.\scripts\dev-local.ps1
```

Or manually:

```powershell
# Terminal 1 — API (must be this repo's server.py)
$env:PORT = "5055"
python server.py

# Terminal 2 — UI
cd frontend
copy .env.development.example .env.development
npm install
npm run dev
```

Open http://localhost:5173 → sign up → **Marketing → Clone Reel**.

### 3. Verify

```powershell
.\scripts\verify-local.ps1
```

Health must include `llm.gemini: true` and `features.clone_reel: true` for Clone Reel.

**Port conflicts:** If `5055` returns `{"status":"ok"}` without `music` / `llm`, another app is bound to that port. Set `$env:PORT = "5199"` and `VITE_DEV_API_PORT=5199` in `frontend/.env.development`.

## Self-hosted (on-prem / private cloud)

### Option A — Docker Compose

```powershell
copy .env.template .env
# Fill DATABASE_URL, JWT_SECRET, GEMINI_API_KEY, etc.

docker compose up -d --build
# (uses Dockerfile.selfhosted)
```

- API: http://localhost:5055  
- Build UI once, serve with nginx (see `deploy/nginx.selfhosted.conf`).

### Option B — Bare metal

```powershell
pip install -r requirements.txt
$env:PORT = "8080"
$env:CORS_ORIGINS = "https://ugc.yourcompany.com"
$env:APP_URL = "https://ugc.yourcompany.com"
gunicorn server:app --bind 0.0.0.0:8080 --workers 4 --threads 8 --timeout 1200
```

Build frontend pointing at your API:

```powershell
cd frontend
$env:VITE_API_URL = "https://api.yourcompany.com"
npm run build
# Serve dist/ behind nginx; proxy /api → gunicorn if using same host (leave VITE_API_URL empty)
```

### Reverse proxy (recommended)

Use `deploy/nginx.selfhosted.conf` as a template:

- `/` → `frontend/dist`
- `/api/` → `http://127.0.0.1:8080`

Same-origin means **no** `VITE_API_URL` needed.

## Clone Reel requirements

| Variable | Required | Notes |
|----------|----------|--------|
| `GEMINI_API_KEY` | Yes | Video deconstruction + prompt |
| `GEMINI_MODEL` | No | Default `gemini-3.5-flash` |
| `GEMINI_MAX_VIDEO_BYTES` | No | Default 24MB |
| `INSTAGRAM_COOKIES` | For IG URLs | Otherwise upload `.mp4` |

Skill file path (checked in order):

1. `.cursor/skills/seedance-ugc-prompts/SKILL.md`
2. `new skill/SKILL.md`

Commit at least one of these in your deployment artifact.

## Production SaaS deploy

See [DEPLOY-CLI.md](../DEPLOY-CLI.md):

```powershell
railway up --detach          # API
cd frontend; npx vercel --prod   # UI
```

Ensure Railway has `GEMINI_API_KEY`, `CORS_ORIGINS` including your Vercel domain, and `APP_URL=https://infiniteugc.io`.

## Enterprise checklist

- [ ] Postgres (`DATABASE_URL`) — Supabase or self-managed
- [ ] `JWT_SECRET` unique per environment
- [ ] `CORS_ORIGINS` lists exact UI origins (not `*` in production)
- [ ] `APP_URL` matches user-facing URL (password reset emails)
- [ ] `GEMINI_API_KEY` for Clone Reel / analyst
- [ ] Optional: `ATLASCLOUD_API_KEY` / `REPLICATE_API_TOKEN` for video generation
- [ ] `INSTAGRAM_COOKIES` if scraping IG reels by URL
- [ ] Gunicorn timeout ≥ 300s for long Clone Reel requests (default 1200s in Procfile)
- [ ] Ship `.cursor/skills/seedance-ugc-prompts/SKILL.md` in the deploy bundle
