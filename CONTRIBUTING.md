# Contributing

Thanks for taking a look. This is a self-hosted, bring-your-own-key application:
most useful contributions are bug fixes, provider adapters, and clearer
documentation.

## Development setup

Backend (Python 3.12+):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python server.py            # http://127.0.0.1:5055
```

Frontend (Node 20+):

```bash
cd frontend
npm ci
npm run dev                 # http://127.0.0.1:5173, proxies /api to the backend
```

`ffmpeg` must be on `PATH` for anything that renders or muxes media.

The SQLite database is created at `data/studio.db` on first boot. There is no
migration step for local development.

You need provider keys to exercise generation. Add them in **Settings → API
Keys**; they are written to `.env` at runtime. Unit-level work that does not call
a provider needs no keys.

## Before you open a pull request

- Run `python -m py_compile` on every Python file you changed, and `cd frontend
  && npx tsc --noEmit` for TypeScript changes.
- Run the focused tests that cover the area you touched (`pytest tests/` if the
  suite runs in your environment). Say in the PR which checks you ran and which
  you could not.
- Keep the change scoped. Do not reformat unrelated files.
- Match the surrounding style. The backend is plain Flask with SQLite helpers in
  `database.py`; the frontend is React 19 + TypeScript + Tailwind.
- New provider keys go in `keys.py` (`KEY_SPECS`) so the Settings form and the
  generation gate see them. Provider calls must read keys with `keys.get(...)`
  at call time, never at import.

## Never commit secrets

`.env`, cookie jars, downloaded provider tokens and anything under `data/` that
contains customer media must stay out of commits. If you think you have committed
a secret, say so in the PR instead of quietly rewriting history.

## Sign-off

By contributing you agree that your contribution is licensed under the project's
license (AGPL-3.0) and that you have the right to submit it. Add a sign-off line
to your commits:

```
Signed-off-by: Your Name <you@example.com>
```

`git commit -s` adds it for you.

## Conduct

Be direct and technical. Critique the code, not the person. Harassment or
personal attacks are not welcome.
