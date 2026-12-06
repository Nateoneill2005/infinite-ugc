#!/usr/bin/env bash
# Railway / self-hosted: run Node broll server alongside Flask (proxied via /broll-api).
set -euo pipefail

BROLL_DIR="broll_server"
BROLL_PORT="${BROLL_SERVER_PORT:-3001}"
export BROLL_SERVER_URL="${BROLL_SERVER_URL:-http://127.0.0.1:${BROLL_PORT}}"

if [[ -f "${BROLL_DIR}/dist/index.js" ]]; then
  echo "Starting B-roll Node server on ${BROLL_PORT} (proxy target ${BROLL_SERVER_URL})..."
  (
    cd "${BROLL_DIR}"
    export DIRECT_URL="${DIRECT_URL:-${DATABASE_URL:-}}"
    mkdir -p storage/clips storage/phone-composite storage/output
    if [[ -n "${DATABASE_URL:-}" ]]; then
      echo "Syncing B-roll Prisma schema (adds broll tables only; never drops Flask tables)..."
      # Do NOT pass --accept-data-loss on production — it can destructive-sync shared Postgres.
      npx prisma db push --skip-generate 2>&1 || echo "WARN: prisma db push failed — B-roll DB tables may be missing"
    fi
    PORT="${BROLL_PORT}" node dist/index.js
  ) &
  sleep 2
else
  echo "WARN: B-roll server not found at ${BROLL_DIR}; /broll-api will return 502 until deployed."
fi

exec gunicorn server:app \
  --bind "0.0.0.0:${PORT:-8080}" \
  --workers 4 \
  --threads 8 \
  --timeout 1200 \
  --preload
