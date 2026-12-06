# Security Policy

## Supported versions

The `main` branch is the supported version. Self-hosted installs are expected to
run the current release; fixes are not backported to older tags.

## Reporting a vulnerability

Email **nathanieloneill3@gmail.com** with:

- what you found and where (file, route or screen),
- the impact you believe it has,
- steps to reproduce, and
- any suggested fix.

Please do not open a public issue for a vulnerability before it has been
addressed. You will get an acknowledgement, and credit in the fix commit if you
want it.

## How this release handles secrets

Infinite UGC is bring-your-own-key. Provider keys belong to the operator and are
stored server-side only:

- Keys are written to a dotenv file on the server (`BYOK_ENV_PATH`, default
  `.env` in the repository root) and to the server process environment.
- The browser never receives a full key. `GET /api/keys` returns a masked form
  (first four and last four characters) and a boolean.
- Provider calls read keys at call time in `keys.py`. No key is captured into a
  module global at import.
- `/api/keys/<name>/test` calls free provider endpoints and never spends
  credits.
- No telemetry, analytics or crash reporting is sent anywhere by default.

There are no accounts, sessions or passwords in this release: the app runs as a
single local instance user. It is designed to be bound to loopback
(`127.0.0.1`) behind your own network boundary. If you expose it publicly, put
it behind a reverse proxy with authentication and TLS; the application itself
does not authenticate users.

## What is out of scope

- Denial of service from your own generation jobs.
- Costs incurred at your providers.
- Vulnerabilities in third-party provider APIs.
- Anything requiring physical access to the host.
