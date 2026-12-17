# Telos Study

Personal Logos-style Bible study app. Full spec (stack, API contract, design tokens, phases): `docs/SPEC.md` — read it first.

## Run

```bash
uv sync                          # Python 3.12 env
uv run telos-import              # download open datasets, build library.sqlite in the data dir
npm --prefix web install
npm --prefix web run build       # web/dist, served by the backend
uv run telos                     # desktop window (pywebview)
uv run telos --browser           # same app in the default browser
# dev: TELOS_TOKEN=dev uv run telos --dev   +   npm --prefix web run dev  (Vite :5173 proxies /api to :8765)
uv run pytest
```

## Layout

- `telos/` — Python backend (FastAPI on 127.0.0.1, sqlite3). `refs.py` reference parser, `books.py` canon table, `library.py` content queries, `userdata.py` layouts/settings, `importers/` dataset builders.
- `web/` — React + TS + Vite frontend; dockview workspace, link sets A/B/C, Go box, micro-interactions.
- Data lives in the OS data dir (`%LOCALAPPDATA%/Telos`), never in the repo.

## History

This repo replaced UniqueBible (commit `8ac66550b` on `main` is the last UniqueBible state). Branch `telos` holds the new app.
