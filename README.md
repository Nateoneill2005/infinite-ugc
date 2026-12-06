# Infinite UGC

**A free, self-hostable studio for AI short-form video.** Bring your own provider
keys, run it on your own machine, keep your data.

Infinite UGC is a Flask API with a React app on
top: it writes scripts, builds characters and avatars, generates images and video
through the providers you choose, adds voice and music, burns captions, scores
the result for virality, and exports vertical video for TikTok, Reels and Shorts.

This release has **no accounts, no login and no billing**. It boots straight into
a single local instance user. You pay providers directly for what you generate.

- **License:** AGPL-3.0
- **Stack:** Flask 3, SQLite, ffmpeg, React 19 + Vite + TypeScript, gunicorn
- **API:** 300+ routes behind one process
- **Telemetry:** none by default

![Settings: API keys](docs/screenshot-settings-keys.png)

![Dashboard](docs/screenshot-dashboard.png)

## Quickstart

```bash
docker compose up -d --build
```

Open **http://127.0.0.1:8080**. There is nothing to sign up for. On a fresh
install the first screen asks for your provider keys, which you can paste now or
skip and add later in Settings.

The service listens on loopback only. SQLite and generated media live in a
volume, so they survive `docker compose down`. The healthcheck hits
`/api/health`.

## Add your keys

Open **Settings → API Keys**. Paste a key, save it, and press **Test** to check it
against the provider's free endpoint. Nothing is generated and nothing is
charged by a test.

Keys are written to a dotenv file on the server and read at call time, so a
saved key works on the next request without restarting. The file is
`/app/config/.env` in the container (kept in the `drama-studio-config` volume),
or `config/.env` when you run the app directly; override with `BYOK_ENV_PATH`.

The app reads only that file. It never reads a repository `.env`, so a file you
keep for your own local setup can never become the app's provider keys. Real
environment variables set by you still take precedence.

You can also edit that file directly and restart. The Settings form is
convenient, not required.

### Minimum to generate

| You want | You need at least one of |
| --- | --- |
| A script, hook or concept | Anthropic or OpenAI |
| An image | PoYo, Replicate or OpenAI |
| A video | Atlas Cloud, Replicate or PoYo (plus a text and an image model) |
| Voiceover | ElevenLabs or Fish Audio |

Video generation checks these before it starts and tells you what is missing
instead of failing halfway through.

### All supported keys

| Key | Provider | Used for |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Anthropic | Scripts, hooks, concepts, virality scoring |
| `OPENAI_API_KEY` | OpenAI | Script fallback and GPT Image generation |
| `XAI_API_KEY` | xAI (Grok) | Optional prompt expansion for bulk avatars |
| `GEMINI_API_KEY` | Google Gemini | Watching reels and ads for scoring and analysis |
| `REPLICATE_API_TOKEN` | Replicate | GPT Image, Flux Kontext, Kling, Seedance |
| `POYO_API_KEY` | PoYo (Nano Banana) | Nano Banana images and Seedance video fallback |
| `ATLASCLOUD_API_KEY` | Atlas Cloud | Seedance 2.0 Fast and Wan video generation |
| `ELEVENLABS_API_KEY` | ElevenLabs | Text to speech and voice clones |
| `FISH_AUDIO_API_KEY` | Fish Audio | Alternative text to speech provider |
| `PEXELS_API_KEY` | Pexels | Licensed starter actor photos (optional) |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | Spotify | Trending track lookup for background music |
| `RAPIDAPI_KEY` | RapidAPI | Instagram scraping for the content scraper |

Only add the providers you plan to use. Generation that does not touch a given
capability does not need its key.

## What it costs

Prices below are the per-unit cost constants in the repository
(`credits_pricing.py`) at the time of release. They are what the app uses to
estimate a job. **They are not a quote.** Providers change prices; check your
provider's pricing page before a large run.

| Unit | Approx. cost |
| --- | --- |
| GPT Image 2, per image | $0.042 |
| Flux Kontext, per image | $0.040 |
| Seedance 2.0 Fast (Replicate), per second | $0.032 |
| Seedance 2.0 Fast 720p reference (PoYo), per second | $0.08 |
| Kling 2.5, per second | $0.07 |
| Kling v3, per second | $0.10 |
| Atlas Wan Turbo, per second | $0.02 |
| Atlas Wan Spicy, per second | $0.03 |
| ElevenLabs, per character | $0.00015 (≈ $0.15 per 1,000 characters) |
| Fish Audio, per character | $0.000015 |
| Script generation, per script | ≈ $0.04 |
| Gemini video analysis, per video | ≈ $0.05 |

A rough 20-second build: five images (≈ $0.21), twenty seconds of Seedance
(≈ $0.64), a few hundred characters of voiceover (≈ $0.05) and one script
(≈ $0.04) lands near **$0.95**. A single image through the pipeline is the
cheapest real test, around **$0.04**. The daily cost cap in Settings is the hard
stop.

## The studios

Each screen is a working studio, not a demo.

- **Pipeline**: visual builder for a full build, from concept and script through
  images, video, voice, music, subtitles and export.
- **UGC Studio**: ask, plan, build. A chat-driven path to a finished vertical
  video.
- **Avatars**: characters and cast, including a built-in actor library and bulk
  avatar generation.
- **Episodes**: every build, with per-stage logs, retries from a failed stage,
  and per-episode cost.
- **Library and Sequences**: image library with folders, and multi-beat story
  sequences with carousel export.
- **Angles and Hooks**: marketing angle analysis and hook variant generation.
- **Ad Creatives, Performance, Winning Ads**: build ad variants and track which
  ones earn their keep.
- **URL-to-Ad and Clone Reel**: deconstruct a landing page or a reel into a
  prompt and a build.
- **Slideshow and Video Editor**: carousel/slideshow generation and clip editing.
- **B-roll**: phone composite, screen record, text overlay, shorts and
  talking-head cutaway formats.
- **Content Scraper and Content Analyst**: pull organic posts and competitor
  ads, then analyse them with Gemini.
- **White Label and Clients**: per-client branding and portals.
- **Dubbing, Export, Publish Queue, Schedules**: localisation, platform variants,
  review before posting, and timed jobs.
- **Prompts**: the prompt knowledge base and per-format banks.
- **Settings**: keys, pipeline defaults, autonomy mode, cost cap.

## Self-hosting notes

A longer operations guide, covering volumes, backups, upgrades, reverse proxies
and running without Docker, is in [docs/SELF-HOSTED.md](docs/SELF-HOSTED.md).

- **Port:** the container serves on `8080`; compose publishes it on
  `127.0.0.1:8080`. Change the published side if you need a different port.
- **Data:** SQLite at `data/studio.db`, generated media under `data/`. Both are
  on the compose volume. Back them up together.
- **Keys:** saved through Settings into `BYOK_ENV_PATH` (default `.env`); the
  compose file keeps that path on a named config volume so keys survive a
  restart.
- **Exposure:** the app has no user authentication by design. Keep it on loopback,
  or put it behind a proxy that authenticates and terminates TLS.
- **Telemetry:** none by default. The code has optional Sentry error reporting,
  but it only activates if you set `SENTRY_DSN` yourself. There is no hosted
  billing, no accounts and no usage phone-home in this release.

## Development

Backend:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python server.py                        # 127.0.0.1:5055
```

Production-style:

```bash
gunicorn -w 1 --threads 8 -b 127.0.0.1:8080 server:app
```

Frontend:

```bash
cd frontend
npm ci
npm run dev                             # 127.0.0.1:5173, proxies /api
npm run build                           # writes frontend/dist, served by Flask
```

`ffmpeg` is required for rendering, muxing and caption burn-in.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: see
[SECURITY.md](SECURITY.md).

## License

GNU Affero General Public License v3.0. See [LICENSE](LICENSE).
