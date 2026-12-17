# Telos Study

Personal Logos-style Bible study app. Full spec (stack, API contract, design tokens, phases): `docs/SPEC.md` — read it first.

## Run

```bash
uv sync                          # Python 3.12 env
uv run telos-import              # full build: download open datasets (cached in <data>/downloads), write library.sqlite
npm --prefix web install
npm --prefix web run build       # tsc --noEmit + vite build -> web/dist, served by the backend
uv run telos                     # desktop window (pywebview), random free port, random token
uv run telos --browser           # same app in the default browser
```

Windows app: `uv run python packaging/build.py` (web build, icon + splash still via headless Edge, PyInstaller
one-file exe in `dist/`, then installs to `%LOCALAPPDATA%/Programs/Telos Study` with shortcuts; `--no-install`,
`--uninstall`). Launch flow: a frameless 760x488 launch window (`splash.SIZE`) opens on `telos/splash/index.html` (fonts
inlined), `__main__.boot` builds the library on first run (importers' `progress` hook drives the step line), starts the
API, then the page asks `Api.open_app()`, which opens the app window on the app URL (never from JavaScript) under the
now-topmost launch window and closes it once the app page loads (hidden WebView2 windows never load).

Refresh part of an existing library in place (no full rebuild; flags combine):
`uv run telos-import --index` (search FTS + word index), `--entities` (Theographic people/places/events),
`--commentaries` (helloao commentaries: Matthew Henry, JFB, Gill, Tyndale notes), `--topics` (Nave's
Topical Bible from CCEL, `telos/importers/topics.py`), `--esv <pdf>` (the user's own
ESV PDF, Crossway journaling-edition layout, `telos/importers/esv.py`; replaces bible `ESV` and its search rows. Personal
copy: never commit ESV text, not even in tests).

Dev (hot reload): `TELOS_TOKEN=dev uv run telos --dev --browser` (API on fixed port 8765) and
`npm --prefix web run dev` (Vite on :5173, proxies `/api` to :8765; dev builds send token `dev`). Without a backend:
`npm --prefix web run dev:mock` (answers `/api` from `web/src/api/mock.ts`). Dev builds also show the Assistant's
simulated-stream toggle; production builds never do.

`TELOS_DATA_DIR=<dir>` overrides the data dir (library.sqlite, user.sqlite, downloads). Use it, or a scratch
user.sqlite, for experiments: never test against the real `user.sqlite`.

Tests: `uv run pytest` (backend; tests/ builds tiny fixture DBs, no network, Anthropic client mocked) and
`npm --prefix web run build` (type check). No frontend test suite: smoke the built app in a browser.

## Sync

E2E-encrypted device sync: `telos/sync.py` (key in keyring `telos-study`/`sync-key`, HKDF -> space id / auth token /
AES-GCM key) through the Worker in `sync-worker/` (`https://telos-sync.ezuma.dev`, KV binding `SPACES`; redeploy:
`cd sync-worker && npx wrangler deploy`). Synced: notes, highlights, styles, notebooks, passage lists, plans,
non-built-in layouts, settings (per key, minus `recentStyles`). Rows match by `uid` (layouts by name); triggers from
`userdata.migrate()` (run by `init()`) fill uids and write `tombstones` on delete, so new write paths only need to keep
`updated` current. Never log keys or phrases; tests monkeypatch `sync._request` and keyring (`tests/test_sync.py`).

## Layout

- `telos/` — Python backend (FastAPI on 127.0.0.1, sqlite3). `refs.py` reference parser, `books.py` canon table, `library.py` content queries, `userdata.py` layouts/settings, `importers/` dataset builders.
- `web/` — React + TS + Vite frontend; dockview workspace, link sets A/B/C, Go box, micro-interactions.
- Data lives in the OS data dir (`%LOCALAPPDATA%/Telos`), never in the repo.

## History

This repo replaced UniqueBible (commit `8ac66550b` on `main` is the last UniqueBible state). Branch `telos` holds the new app.
