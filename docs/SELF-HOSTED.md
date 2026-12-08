# Self-hosting Infinite UGC

Infinite UGC ships as one container: a Flask API (gunicorn) that also serves the
built React app from the same origin. There are no accounts, no sessions, no
billing and no hosted control plane. Provider keys are yours, stored on your
server, and read at call time.

This page is the operations guide. The short version, provider key list and cost
table are in the [README](../README.md).

## What you need

- Docker Engine 24 or newer with the Compose v2 plugin (`docker compose`).
- Disk for SQLite plus every image, video and audio file you generate. Media
  stays under the data volume until you delete it.
- Outbound network access to the providers you enable. Nothing else is called at
  runtime.

The image already contains `ffmpeg` and the Python and Node build steps, so no
host toolchain is required.

## Start it

```bash
git clone https://github.com/Nateoneill2005/infinite-ugc.git
cd infinite-ugc
docker compose up -d --build
```

Open **http://127.0.0.1:8080**. The first boot creates the SQLite database and
the local instance user. The first screen asks for provider keys; you can skip
it and add them later in **Settings → API Keys**.

Check that it is actually up:

```bash
docker compose ps
curl -s http://127.0.0.1:8080/api/health
```

The compose healthcheck calls the same route every 30 seconds. `docker compose ps`
shows `healthy` once the contact with the database succeeds.

The published port is `127.0.0.1:8080:8080` on purpose. The application has no
user authentication, so the default install is reachable only from the machine
that runs it. See [Exposing it beyond loopback](#exposing-it-beyond-loopback)
before changing that.

## Where your state lives

Two named volumes, both required:

| Volume | Container path | Contents |
| --- | --- | --- |
| `drama-studio-config` | `/app/config` | Saved provider keys (`/app/config/.env`) |
| `drama-studio-data` | `/app/data` | `studio.db`, uploads, generated output, work files, extracted frames |

The volume names are deliberately still `drama-studio-*`. Renaming them in
`docker-compose.yml` does not migrate anything: Compose would create two new empty
volumes and your existing database, media and keys would appear to vanish while
still sitting on disk under the old names. If you must rename them, copy the data
first and update the volume keys in the same change.

Inside `/app/data` the app writes:

- `studio.db`: the SQLite database.
- `output/`: finished renders and exports.
- `uploads/`: files you upload.
- `work/`: intermediate files from generation and editing.
- `scene_frames/`: frames extracted from source video.

`DATA_DIR` moves `studio.db` with the media: the SQLite file, the four folders
above and the avatar folder all live under it. Point it at a path inside a
mounted volume or bind mount, or at a larger disk:

```bash
docker run -d --name infinite-ugc \
  -p 127.0.0.1:8080:8080 \
  -e DATA_DIR=/srv/infinite-ugc/data \
  -v /srv/infinite-ugc:/srv/infinite-ugc \
  infinite-ugc:selfhosted
```

`UPLOAD_DIR`, `OUTPUT_DIR`, `WORK_DIR` and `SCENE_FRAMES_DIR` override the
individual media paths, which is how you keep media on a different disk from the
database. Relative values resolve against the app directory (`/app` in the
image), so prefer absolute paths. All five are read once at boot; restart the
container after changing them.

## PostgreSQL instead of SQLite

Compose runs no database service. Point the app at a server you already operate;
the two volumes stay in place for media and keys.

```yaml
services:
  infinite-ugc:
    environment:
      DATABASE_URL: postgresql://user:password@db-host:5432/infinite_ugc
```

`psycopg2` is in the image. On first boot the app applies `migrations/*.sql` in
sorted order and skips them once `public.users` exists, so let the app own the
schema. TLS is negotiated with `sslmode=prefer` unless the DSN sets its own
`sslmode`: a server with TLS is used over TLS, and a plain one still connects.

The migrations were written for Supabase and enable row level security plus
grants to its `authenticated` and `anon` roles. On a server without those roles
the app skips exactly those policy and grant statements and applies the rest, so
the schema still comes up; a single-tenant install has nothing to isolate.

The role in `DATABASE_URL` has to be allowed to create objects in the schema it
uses: `CONNECT` on the database and, for the default setup, `USAGE` plus `CREATE`
on `public`. Migrations run as that role, so it also becomes the owner of every
table. A role without `CREATE` makes the first boot exit with a permission error
and create nothing, because all migrations commit in a single transaction. Grant
it and restart:

```sql
GRANT CREATE ON SCHEMA public TO infinite_ugc;
```

Later boots skip migrations once `public.users` exists, so restarts do not touch
existing rows.

Verified against a plain `postgres:16-alpine` with no TLS: the app booted, health
reported `"backend": "postgresql"` with `"ok": true`, the migrations created 68
tables, and creating and listing an episode worked. A non-superuser role with
`CREATE` produced the same 68 tables, owned by that role. A second boot against
that schema kept 68 tables, the episode created between boots, and one instance
user row, with no migration output.

## Provider keys

Two ways to get keys in. Only the first one writes to the volume:

1. **Settings → API Keys** in the running app. A save writes the key to
   `BYOK_ENV_PATH` (set to `/app/config/.env` by compose, inside the config
   volume) with owner-only permissions, and later requests pick it up without a
   restart. **Test** calls a free provider endpoint and spends nothing.
2. **Seed before first boot.** Copy `.env.example` to `./config/.env` on the
   host, fill in the keys you want, and uncomment the `env_file` block in
   `docker-compose.yml`. Compose passes those entries to the container as
   environment variables; the file itself is not copied into the config volume.

An environment variable wins over the file, and the Settings page names the
source it used: `Configured (environment variable)` or
`Configured (saved in Settings)`. A key seeded through `env_file` therefore keeps
overriding a newer value saved in Settings until you remove its line from
`./config/.env` and recreate the container. Pick one mechanism per key, or drop
the `env_file` block once the app has its keys.

`GET /api/keys` returns masked values only: the browser never receives a full key.
The generation gate reads `keys.py` before a job starts and returns the missing
capabilities instead of failing midway.

## Backups

Stop the stack first. A clean shutdown checkpoints the SQLite write-ahead log into
`studio.db`, so the single file in the archive is consistent; copying it while the
app is running can capture a half-written database.

Read the volumes with `docker compose run`, not `docker compose exec`. `exec`
enters the existing container, which is gone once the stack is stopped, and fails
with `service "infinite-ugc" is not running` plus an empty archive.

```bash
docker compose stop
docker compose run --rm --no-deps -T --entrypoint tar infinite-ugc czf - -C /app config data > infinite-ugc-$(date +%F).tgz
docker compose start
```

That single archive holds the database, all generated media and the key file,
which is why both volumes are backed up together. Confirm it is readable before
you rely on it:

```bash
tar tzf infinite-ugc-2026-12-06.tgz | head
```

If media can be regenerated and you only want the database and keys, archive those
paths instead, in the same stopped window:

```bash
docker compose stop
docker compose run --rm --no-deps -T --entrypoint tar infinite-ugc czf - -C /app config data/studio.db > infinite-ugc-db-$(date +%F).tgz
docker compose start
```

Restore into a stopped stack, in the same order:

```bash
docker compose stop
docker compose run --rm --no-deps -T --entrypoint tar infinite-ugc xzf - -C /app < infinite-ugc-2026-12-06.tgz
docker compose start
```

A restore overwrites the files in the archive but does not delete files created
after the backup. `docker compose start` brings the stack back with its existing
volumes, and the healthcheck reports `healthy` once the database answers.

Keep the archive off the host you are backing up. It contains your provider keys
in plain text.

## Upgrading

```bash
git pull
docker compose up -d --build --remove-orphans
```

`--remove-orphans` matters once: the compose service used to be named
`drama-studio`. After the rename to `infinite-ugc`, the old container is an
orphan and Compose will warn about it. Removing it does not touch the volumes,
and the same volumes reattach to the new service, so database, media and keys
carry over.

Schema handling is automatic and additive:

- SQLite: on boot the app creates missing tables (`CREATE TABLE IF NOT EXISTS`)
  and adds missing columns through idempotent `ensure_*` helpers in
  `database.py`. An existing `studio.db` keeps working across upgrades.
- PostgreSQL: see [PostgreSQL instead of SQLite](#postgresql-instead-of-sqlite).
  Migrations run in sorted order and only while the schema is absent.

Take a backup before a version jump you care about. There is no downgrade path.

## Exposing it beyond loopback

The app does not authenticate users. To reach it from other machines, terminate
TLS and authentication at a proxy and keep the app on loopback.

`deploy/nginx.selfhosted.conf` is a working single-host example. It serves
`/var/www/infinite-ugc/dist` (copy `frontend/dist` there) and proxies `/api/`,
`/broll-api/` and `/broll-storage/` to `127.0.0.1:8080` with a 1200 second read
timeout so long renders are not cut off. Set `server_name` to your domain and
`root` to wherever you copied the build, then validate and reload:

```bash
nginx -t && nginx -s reload
```

The example listens on port 80 only. It does not terminate TLS: there is no 443
server and no certificate path in it. Either put a TLS terminator in front of it,
or add a `listen 443 ssl;` server with your `ssl_certificate` and
`ssl_certificate_key`, before you point an `https://` URL at it.

When the public URL differs from the loopback default, set both variables on the
`infinite-ugc` service in `docker-compose.yml` so links and origin checks use the
external address:

```yaml
services:
  infinite-ugc:
    environment:
      APP_URL: https://ugc.example.com
      CORS_ORIGINS: https://ugc.example.com
```

Apply them with `docker compose up -d`, which recreates the container. Data and
saved keys survive because they live in the volumes.

Uploads are capped twice: nginx's `client_max_body_size` (50 MB, and 500 MB under
`/broll-api/`) and the app's own limit, `MAX_UPLOAD_MB`, which defaults to 50. The
app limit wins, so a 60 MB b-roll upload still gets a 413 from the app until you
raise it:

```yaml
services:
  infinite-ugc:
    environment:
      MAX_UPLOAD_MB: 500
```

Keep `client_max_body_size` in the nginx config at or above whatever you set, and
apply the change with `docker compose up -d`; no rebuild is needed.

Keep the shipped port mapping, `- "127.0.0.1:8080:8080"`. It publishes the app on
loopback only, which is what lets nginx reach it without exposing the
unauthenticated app on every interface.

## Running without Docker

The container is a convenience, not a requirement. You need Python 3.12 or newer,
Node 20 or newer for the frontend build, and `ffmpeg` on `PATH`. Run every command
from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd frontend && npm ci && npm run build && cd ..
gunicorn server:app --bind 127.0.0.1:8080 --workers 1 --threads 8 --timeout 600
```

Stop the Docker container first if you were running it. Both bind port 8080, and
while the container holds it gunicorn retries the bind for a few seconds, logging
`Connection in use`, then gives up with `Can't connect to ('127.0.0.1', 8080)`.

`frontend/dist` must exist before the server can serve the UI. Without it `/`
returns `503 Frontend build not found`.

Bare metal keeps its own state inside the repository: the database and media under
`<repo>/data`, saved keys in `<repo>/config/.env`. It does not read the two Docker
volumes, so a host that has only run the container boots with an empty database.
To reuse that data, copy it out of the volumes and point `DATA_DIR` and
`BYOK_ENV_PATH` at the copies.

Keep `--workers 1`. The job queue and scheduler live in process memory; a second
worker would start its own copy of both and duplicate timed jobs. Threads are what
keep the API responsive during long generations.

For development, run the API with `python server.py` (port 5055) and the Vite dev
server with `npm run dev` (port 5173, proxies `/api` to the backend). The Vite
server is not part of the shipped app.

## Configuration reference

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `5055` (`8080` in the image) | Port `python server.py` and the internal callbacks use; gunicorn's bind comes from `--bind` |
| `APP_URL` | unset | Absolute base URL used in generated links and emails |
| `CORS_ORIGINS` | unset | Comma-separated allowed browser origins |
| `MAX_UPLOAD_MB` | `50` | Largest request body the app accepts; keep nginx `client_max_body_size` at or above it |
| `BYOK_ENV_PATH` | `<repo>/config/.env` | Dotenv file holding saved provider keys (`/app/config/.env` in the container) |
| `DATA_DIR` | `<repo>/data` | Root for the database and media subdirectories |
| `INSTANCE_USER_NAME` | `Local Owner` | Display name used only when no user row exists yet |
| `INSTANCE_USER_EMAIL` | `owner@localhost` | Email used only when no user row exists yet; a normal first boot already creates `Local Dev <dev@localhost.local>`, so these two are ignored then |
| `SCHEDULER_ENABLED` | `1` | Set `0` to disable timed jobs |
| `DATABASE_URL` | unset | PostgreSQL DSN instead of SQLite; TLS defaults to `sslmode=prefer` |
| `SENTRY_DSN` | unset | Optional error reporting, off unless you set it |

Provider keys are listed in the [README](../README.md#all-supported-keys) and
described with their capabilities in `.env.example`.

## Troubleshooting

**`503 Frontend build not found`.** The server is running but `frontend/dist` is
missing. Build the frontend, or use the Docker image, which builds it during the
image build.

**The container restarts and the logs show `PermissionError` under `/app/data`.**
The app creates `uploads/`, `output/`, `work/`, `scene_frames/` and its SQLite
file while it imports, so an unwritable data directory stops it before it can
listen: gunicorn's worker exits with code 3 and `/api/health` never answers. This
is the usual result of bind-mounting a host directory that uid 1000 cannot
write. Make the host path writable by the container user and restart:

```bash
sudo chown -R 1000:1000 ./data
```

A read-only mount, or one owned by another uid, fails the same way.

**`docker compose up` warns about an orphan container.** The line is `Found orphan
containers ([drama_studio-drama-studio-1]) for this project.` That is the
container from the old `drama-studio` service name. `docker compose up -d
--remove-orphans` stops and removes it; the volumes are untouched.

**Port 8080 is already taken.** Compose reports `Bind for 127.0.0.1:8080 failed:
port is already allocated`. Change the left side of the mapping in
`docker-compose.yml`, for example `127.0.0.1:8090:8080`, and open that port. Keep
`APP_URL` in step with it: `/api/health` reports the value it is using under
`deployment.app_url`.

**A long render dies at a round number of seconds.** A proxy in front of the app
is timing out. `proxy_read_timeout 1200s` is already set in the example nginx
config; match it in whatever you actually use.

**Generation stops and asks for keys.** That is the gate in `keys.py`, not a bug.
It names the capabilities the job needs. Add one provider for each and retry.

**Disk keeps growing.** `data/work` and `data/scene_frames` hold intermediates.
Clearing them is safe between jobs; `data/output` and `data/uploads` hold work you
likely wanted to keep.

## What this release does not have

No sign-up, login, passwords or sessions. No plans, credits or paywalls. No admin
panel behind a role check. No usage reporting to the authors. One instance, one
local user, your keys, your data, AGPL-3.0.
