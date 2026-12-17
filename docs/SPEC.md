# Telos Study — Product & Engineering Spec

Personal, cross-platform (Windows primary) Bible study app with a Logos-style workflow:
tiled panels, link sets, guides, factbook, library search, notes/highlights, AI study assistant.
Original visual design (no Logos/Faithlife names, icons, colors or assets).

UX research backing this spec: `C:/Users/David/Documents/Logos_UX_Research_20261216/research_report_20261216_logos_desktop_ux.md`
(read the sections relevant to your task; it lists guide sections, link-set behaviour, micro-interaction timings).

## Phases

1. **Foundation** — design system, workspace (tiling + float), link sets A/B/C, layouts, Go box, Bible panels (BSB/KJV/WEB + TAHOT/TAGNT), home placeholder, light/dark, all 10 micro-interactions.
2. **Guides** — section-plugin engine; Passage Guide; Bible Word Study.
3. **Library** — Factbook (Biblical + Library lenses, Theographic data), Search panel (Bible / Books / Morph; views Verses, Aligned, Grid, Analysis, Charts; Save as Passage List), notes + highlights, PDF import (FTS5 + auto Bible-reference tagging), Info panel, reverse interlinear.
4. **Tools** — reading plans, passage lists, text comparison, copy verses, visual copy, home dashboard cards.
5. **Assistant** — Claude panel (see Assistant below).
Out of scope: sermon builder, atlas, timeline, canvas, workflows, courses, device sync (later), installer (later).

## Stack

| Layer | Choice |
|---|---|
| Shell | `pywebview` window (WebView2 on Windows, WebKit on macOS) |
| Backend | Python 3.12 via `uv`, FastAPI + uvicorn on `127.0.0.1:<random free port>`, SQLite (stdlib `sqlite3`, FTS5) |
| Frontend | React 18+ + TypeScript + Vite in `web/`; `dockview` (workspace), `motion` (animation), `lucide-react` (icons), CSS custom properties (no Tailwind) |
| Fonts | UI: system stack (`"Segoe UI Variable", "Segoe UI", system-ui, -apple-system, sans-serif`). Scripture: Literata (`@fontsource/literata`, covers Greek). Hebrew: Noto Serif Hebrew (`@fontsource/noto-serif-hebrew`). |
| Tests | pytest for backend logic. No big frontend suite; a screenshot smoke check per phase. |

## Repository layout

```
pyproject.toml          # uv project "telos-study"; scripts: telos = telos.__main__:main, telos-import = telos.importers:main
telos/
  __main__.py           # launcher: pick port, make token, start uvicorn thread, open pywebview (or --dev / --browser)
  server.py             # create_app(library_db, user_db, token, static_dir) -> FastAPI
  paths.py              # platformdirs: data dir (%LOCALAPPDATA%/Telos), library.sqlite, user.sqlite
  books.py              # canonical 66-book table: num, osis, name, abbreviations, chapter counts, verse counts
  refs.py               # reference parser/formatter
  library.py            # read queries on library.sqlite
  userdata.py           # layouts, snapshots, settings in user.sqlite
  importers/            # download + build library.sqlite (ebible.py, bsb.py, stepbible.py, __init__.py:main)
tests/                  # pytest
web/                    # Vite React app; `npm run build` -> web/dist served by backend at /
docs/SPEC.md
```

Data never lives in the repo. `library.sqlite` (read-only content) and `user.sqlite` (user state) live in the data dir.

## Data sources (open licences; attribute in About)

- **BSB** — Berean Standard Bible, public domain (bereanbible.org text/TSV download).
- **KJV**, **WEB** — eBible.org (public domain).
- **TAHOT / TAGNT** — STEPBible-Data (CC BY 4.0): Hebrew/Greek words with Strong's (extended), morphology, gloss.
- **TBESH / TBESG** — STEPBible brief lexicons (CC BY 4.0).
- Later phases: OpenBible.info cross-references (CC BY), Theographic Bible Metadata (people/places/events), public-domain commentaries (e.g. Matthew Henry).

### library.sqlite schema (Phase 1)

```sql
bibles(id TEXT PRIMARY KEY, name TEXT, language TEXT, has_tokens INTEGER, license TEXT)
verses(bible TEXT, book INTEGER, chapter INTEGER, verse INTEGER, text TEXT,
       PRIMARY KEY(bible, book, chapter, verse))
tokens(bible TEXT, book INTEGER, chapter INTEGER, verse INTEGER, pos INTEGER,
       surface TEXT, lemma TEXT, strongs TEXT, morph TEXT, gloss TEXT,
       PRIMARY KEY(bible, book, chapter, verse, pos))
lexicon(strongs TEXT PRIMARY KEY, lemma TEXT, translit TEXT, gloss TEXT, definition TEXT)
```
Book numbers 1–66 (Protestant canon order). Versification: KJV-style; source-specific differences (e.g. Hebrew Psalm titles, Malachi 4) are mapped in the importer and noted in comments.

## HTTP API (all JSON, prefix `/api`, header `X-Telos-Token: <token>` required except `/api/health`)

| Method & path | Response |
|---|---|
| `GET /api/health` | `{ok: true, version}` |
| `GET /api/bibles` | `[{id, name, language, hasTokens}]` |
| `GET /api/books` | `[{num, osis, name, abbr, chapters}]` |
| `GET /api/parse?q=jn 3:16` | `{ok: true, ref: Ref, display: "John 3:16"}` or `{ok: false, error}` |
| `GET /api/suggest?q=...` | `[{kind: "reference"\|"bible"\|"layout"\|"command", label, detail, action}]` — references first, then bibles/layouts/commands; max 12 |
| `GET /api/chapter?bible=BSB&book=43&chapter=3` | `{bible, book, chapter, title: "John 3", verses: [{v, text, tokens?: [{surface, lemma, strongs, morph, gloss}]}], prev: {book, chapter}\|null, next: ...}` |
| `GET /api/lexicon/{strongs}` | `{strongs, lemma, translit, gloss, definition}` |
| `GET /api/layouts` | `[{name, builtin, pinned, updated}]` |
| `GET /api/layouts/{name}` | `{name, workspace: <dockview JSON>, linkSets: {A: Ref\|null, B: ..., C: ...}}` |
| `PUT /api/layouts/{name}` | body same shape; upsert |
| `DELETE /api/layouts/{name}` | 204 (builtins cannot be deleted) |
| `POST /api/snapshots` | body layout shape; keeps newest 10 |
| `GET /api/snapshots` | `[{id, created}]`; `GET /api/snapshots/{id}` returns layout shape |
| `GET /api/settings` / `PUT /api/settings` | `{theme: "system"\|"light"\|"dark", railWide: bool, reducedMotion: "system"\|"on"\|"off", ...}` (free-form JSON object, merged on PUT) |

`Ref = {book, chapter, verse?, endChapter?, endVerse?}` (book is 1–66).

Backend details (Phase 1, additive):
- Suggest `action` shapes: `{type: "goto", ref}` (reference), `{type: "open", bible, ref}` (`open <bible> <ref>` command), `{type: "complete", text}` (partial `open …` → put `text` in the Go box), `{type: "open", bible}` (bible, no ref), `{type: "layout", name}`.
- Chapter: Hebrew Psalm superscriptions come back as verse `0` in TAHOT; `prev`/`next` skip to the nearest chapter that bible actually has (TAGNT Matthew 1 → `prev: null`). Missing chapter → 404.
- Lexicon: exact key (`H0430G`), else base number (`G3700G` → `G3700`), else first variant (`H0430` → `H0430G`); `G25` == `G0025`. Unknown → 404.
- Layouts: `GET /api/layouts/{name}` also returns `builtin`, `pinned`; `PUT` accepts optional `pinned` (omitted = unchanged) and keeps any extra keys (e.g. `thumbnail`). Built-ins are seeded with `workspace: null` (frontend builds them by name) and may be overwritten by `PUT`. `DELETE` of a built-in → 403, unknown → 404. Missing/bad token → 401.

Token handoff: launcher opens `http://127.0.0.1:<port>/?t=<token>`; frontend stores it in `sessionStorage`, strips it from the URL, sends it on every request. Dev mode: `TELOS_TOKEN=dev`, Vite on :5173 proxies `/api` to the backend on a fixed port 8765.

## Reference parser (`telos/refs.py`)

Accepts, case-insensitive, with `:` or `.` separators and optional periods/spaces in book names:
`John`, `Jn 3`, `jn 3:16`, `Jhn 3.16`, `John 3:16-18`, `John 3:16-4:2`, `Gen 1-3`, `1 Cor 13`, `1co 13:4`, `I Cor 13`, `First Corinthians 13`, `Song 2`, `SoS 2`, `Ps 23`, `Psalm 23:1`, `Jude 5` (single-chapter books: number = verse), `Phil` vs `Phlm` disambiguation.
Validates chapter/verse against `books.py` counts. `format_ref(ref)` gives canonical display (`John 3:16–18`).
Must have thorough pytest coverage.

## Workspace (frontend)

- **dockview** tiling: tabs, split by drag, float a tab, maximize, close. Panel kinds: `bible`, `home`, `newtab`; later `guide`, `wordstudy`, `factbook`, `search`, `notes`, `assistant`, `info`.
- **Link sets** A/B/C (+ none). New Bible panels join **A** by default; guides/info follow A. Per-panel chooser in the tab (coloured letter badge). When any panel in a set navigates, the set's ref updates and every other panel in that set follows (Bible panels scroll to the verse). Link-set membership and current refs are saved inside layouts.
- **Layouts**: save / load / rename / delete (hold-to-confirm), pin favourites. Six built-ins (e.g. "Single Bible", "Two Bibles side by side", "Bible + Original", "Study (Bible + guide area)", "Three columns", "Reading focus"). Auto-snapshot on exit and every 5 minutes, newest 10 kept; "Restore last session" on start.
- Observed reference model (installed Logos `Documents/*/LayoutManager/layouts.db`): table `Layouts(Title, CreatedDate, Thumbnail, Xml, IsDeleted…)`; XML = `MainWindow` placement → `Tiles` on a 24×24 grid (`Column/Row/ColumnSpan/RowSpan`) → each tile a tab stack of `Panel(Kind, Id guid, ZOrder, Settings="k=v|k=v")` with settings like `Reference=bible+kjv.20.8.12`, `TextSize`, `AreInterlinearsVisible`. Exit snapshots are rows titled "Application Closed". Ours mirrors this: every panel = `{kind, id, params}` with `params` holding ref/bible/linkSet/textSize; dockview JSON replaces the tile grid; layouts also store a thumbnail (PNG data URL, optional).
- **Go box**: `Ctrl+K` (alias `Alt+D`). A search icon in the top bar that unrolls into the field. Empty state shows example chips (`John 3:16`, `Rom 8`, `open KJV Gen 1`, layout names). Grouped suggestions from `/api/suggest`; Enter on a reference navigates the active panel's link set (or the active panel if unlinked); `open <bible> <ref>` opens a new panel; a layout name loads that layout. Remembers last choice per query.
- **Left rail**: narrow (icons) / wide (icons + labels) toggle. Items: Home, Go, Bibles (flyout: open any bible), Layouts (flyout with search + pinned), Guides (disabled until Phase 2), Settings. Flyouts are origin-aware popovers.
- **Bible panel**: header with bible picker + reference button + prev/next chapter; serif text, verse numbers as small superscripts in accent colour, current verse marked; original-language bibles render word tokens (Hebrew RTL) with hover tooltip of gloss/strongs/morph from tokens + `/api/lexicon`.
- **Home**: placeholder page with greeting, "Continue reading" (last ref), quick buttons (magnetic), layouts list. Full dashboard cards come in Phase 4.

## Visual design

Own identity. Warm neutrals + **muted gold** accent; one accent only.

| Token | Light | Dark |
|---|---|---|
| `--bg` | `#FAF8F4` | `#151412` |
| `--surface` | `#FFFFFF` | `#1D1B18` |
| `--surface-2` | `#F2EFE8` | `#25231F` |
| `--border` | `#E4DFD4` | `#34312B` |
| `--text` | `#1F1D1A` | `#ECE8E0` |
| `--text-muted` | `#6B655A` | `#A39C8E` |
| `--accent` (fills, indicators) | `#B08D3E` | `#C9A75A` |
| `--accent-text` (links/text on bg, AA) | `#7D6224` | `#D9BC7A` |
| `--accent-soft` | `#F3EAD3` | `#3A3222` |
| `--link-a/b/c` badges | `#B08D3E` / `#5E7F8C` / `#8A6A8F` | lighter variants |

Spacing 4/8 grid; radius 6 (controls) / 10 (cards); 1px borders, very soft shadows; density comfortable-compact (rows ~32px). Theme follows OS by default (`prefers-color-scheme`), overridable in settings. Lucide icons at 16/18px, stroke 1.75.

## Micro-interactions (all honour `prefers-reduced-motion` and the reducedMotion setting → instant transitions)

| # | Interaction | Where (Phase 1) | Spec |
|---|---|---|---|
| 1 | Toggle squash | Settings switches | Knob stretches (scaleX ~1.3) mid-slide, lands round; ~220 ms spring |
| 2 | Hold to confirm | Delete layout (later: notes, highlights) | Fill sweeps over ~1.5–2 s while pressed; release early → drains back in ~200 ms; completes → action |
| 3 | Magnetic button | Home primary buttons | Button translates ≤6px toward cursor within ~60px radius; label ≤10px (leans further); springs back |
| 4 | Tab pill glide | Rail active indicator, segmented controls, dockview active-tab underline | Shared-layout indicator; leading edge moves first, trailing edge catches up (two springs / staggered) |
| 5 | Skeleton handoff | Chapter load, suggestions | Skeleton lines shimmer; content fades/masks in through the shimmer, no hard swap; show skeleton only if load >150 ms |
| 6 | Button to progress | Save layout, (later imports/downloads) | Label fades, button narrows into a progress bar/spinner, returns to label with ✓ |
| 7 | Origin-aware menu | Every menu/popover/flyout | `transform-origin` computed from trigger rect; scale 0.96→1 + fade, ~160 ms |
| 8 | Search expand | Go box | Icon unrolls into the field (width + radius morph), icon slides to the left edge |
| 9 | Velocity tilt | Dragging tabs/cards (home cards; dockview drag ghost if feasible) | Rotate proportional to horizontal drag velocity, clamp ±8°, spring to 0 |
| 10 | Liquid heart | Favourite/pin (pin layout; later favourite verse) | SVG fill rises like liquid with a slosh wave, settles; ~600 ms |

## Assistant (Phase 5)

- Sign-in: "Sign in with Anthropic" runs `ant auth login` (Claude Console browser sign-in; billed to the Console org). Fallback: paste an API key, stored with `keyring` (Windows Credential Manager). Python SDK zero-arg `anthropic.Anthropic()` resolves either.
- Model default `claude-opus-5-5`; picker: `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2`. Adaptive thinking, streaming.
- Read-only tools over the library (search Bible, get passage, get guide section, search PDFs); answers cite refs/resources as clickable links that open panels. Never writes notes/highlights without explicit confirmation.

## Conventions

- Lazy-senior style: smallest working code, stdlib first, no speculative abstractions. One runnable check for non-trivial logic.
- Backend modules stay framework-light; SQL is plain parameterised `sqlite3`.
- Frontend: function components + hooks; state in a tiny store module (zustand allowed). No CSS framework.
- Never commit data files, `web/node_modules`, `web/dist`, `.venv`.
