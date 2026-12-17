# Telos Study — Product & Engineering Spec

Personal, cross-platform (Windows primary) Bible study app with a Logos-style workflow:
tiled panels, link sets, guides, factbook, library search, notes/highlights, AI study assistant.
Original visual design (no Logos/Faithlife names, icons, colors or assets).

## Features (as built, Phases 1–5)

- **Workspace**: dockview tabs/splits/floats, link sets A/B/C + Follow, eight built-in layouts plus saved/pinned ones,
  auto-snapshots and "Restore last session", light/dark/system theme, narrow/wide rail.
- **Go box**: references, `open <bible> <ref>`, layout names, `guide|word|search|factbook|compare|copy|visual|ask <…>`,
  and `notes|library|info|lists|plans|assistant`.
- **Bibles**: BSB, KJV, WEB, TAHOT (Hebrew), TAGNT (Greek) with word tooltips; reverse interlinear under BSB.
- **Guides**: Passage Guide (commentaries, cross references, parallels, key words, people/places/events, your notes,
  library hits) and Bible Word Study (definition, translations, books, forms, related words, verses).
- **Factbook**: people, places, events (Theographic), topics (Nave's Topical Bible) and lemmas, with aliases and verse lists.
- **Search**: Bible / Morph / Books (imported PDFs); Verses, Aligned, Grid, Analysis and Charts views; save as Passage List.
- **Notes & highlights**: canonical or bible-specific highlights, styles with shortcuts, notes in notebooks, Passage Lists.
- **Library**: PDF import with full-text search and automatic Bible-reference tagging; Information panel.
- **Tools**: Home dashboard cards, reading plans (Bible in a Year, NT in 90 days, Psalms & Proverbs, M'Cheyne,
  custom), Text Comparison, Copy Verses, Visual Copy (PNG).
- **Assistant**: Claude chat with read-only tools over the library (passages, guides, factbook, PDF search, your
  notes), signed in with `ant auth login` or an API key kept in the OS keyring.

## Keyboard shortcuts

| Keys | Action |
|---|---|
| `Ctrl+K` / `Alt+D` | Go box |
| `Ctrl+G` | Passage Guide for the active reference |
| `Ctrl+T` / `Ctrl+W` | New tab / close active tab |
| `Ctrl+Shift+F` | Search |
| `Ctrl+Shift+E` | Compare |
| `Ctrl+Shift+C` | Copy Verses (with a Bible selection: copy that selection) |
| `Ctrl+Shift+L` | Reading Plans |
| `Ctrl+Shift+A` | Assistant |
| `Ctrl+Shift+R` | Toggle reverse interlinear (BSB) |
| `H` / digit | With a Bible selection: highlight with the last-used style / the style with that shortcut (defaults 1–7) |
| `N` / `R` | With a Bible selection: new note / remove overlapping highlights |
| `Ctrl` (hold) | Freeze the Information panel on the current word |
| `Ctrl+Enter` | Save the note being edited |
| `Enter` / `Shift+Enter` | Assistant: send / new line |

UX research backing this spec: `C:/Users/David/Documents/Logos_UX_Research_20261216/research_report_20261216_logos_desktop_ux.md`
(read the sections relevant to your task; it lists guide sections, link-set behaviour, micro-interaction timings).

## Phases

1. **Foundation** — design system, workspace (tiling + float), link sets A/B/C, layouts, Go box, Bible panels (BSB/KJV/WEB + TAHOT/TAGNT), home placeholder, light/dark, all 10 micro-interactions.
2. **Guides** — section-plugin engine; Passage Guide; Bible Word Study.
3. **Library** — Factbook (Biblical + Library lenses, Theographic data), Search panel (Bible / Books / Morph; views Verses, Aligned, Grid, Analysis, Charts; Save as Passage List), notes + highlights, PDF import (FTS5 + auto Bible-reference tagging), Info panel, reverse interlinear.
4. **Tools** — reading plans, passage lists, text comparison, copy verses, visual copy, home dashboard cards.
5. **Assistant** — Claude panel (see Assistant below).
Out of scope: sermon builder, atlas, timeline, canvas, workflows, courses, installer (later). (Device sync: `telos/sync.py`, see README.)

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
  guides.py             # guide engine: section registry, paging rule, Passage Guide + Word Study sections
  morph.py              # TAHOT/TAGNT morphology code -> readable label
  userdata.py           # user.sqlite schema; layouts, snapshots, settings
  notes.py              # highlight styles, highlights, notes, notebooks, passage lists (user.sqlite)
  pdfs.py               # PDF import (pypdf): pages + FTS5 + Bible-reference index (user.sqlite)
  search.py             # Bible (FTS5) / Morph (tokens) / Books (PDF FTS5) search
  factbook.py           # Factbook: entity keys, suggest, lens-filtered section reports
  plans.py              # reading plans: templates (incl. embedded M'Cheyne table), schedule, groups (user.sqlite)
  textops.py            # Text Comparison (difflib word diff) + Copy Verses (plain/HTML/Markdown)
  home.py               # Home dashboard data + curated verse-of-the-day list
  assistant.py          # Claude study assistant: auth status, tool loop + SSE, read-only tools, conversations
  importers/            # download + build library.sqlite (ebible, bsb, stepbible, openbible, helloao,
                        #   theographic, parallels; __init__.py:main)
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
- **BSB interlinear tables** — bereanbible.com `bsb_tables.tsv`, public domain: Strong's number + English rendering per original word.
- **Cross references** — OpenBible.info `cross-references.zip` (CC BY), ~345k pairs with votes.
- **Commentaries** — Free Use Bible API (bible.helloao.org, one JSON per chapter): Matthew Henry, Jamieson-Fausset-Brown, John Gill (public domain); Tyndale Open Study Notes (CC BY-SA 4.0, Tyndale House Publishers).
- **Theographic Bible Metadata** — github.com/robertrouse/theographic-bible-metadata (CC BY-SA 4.0): people, places, events with verse links.
- **Parallel passages** — Eusebian canon tables I–IX with NRSV refs (public domain transcription, Kevin P. Edgecomb, tertullian.org); plus a small curated OT table in `importers/parallels.py` (Samuel/Kings ↔ Chronicles, Psalms doublets, 2 Kgs ↔ Isa/Jer, Decalogue, Isa 2 ↔ Mic 4) because no clean open OT dataset was found.

Every Phase 2 dataset has a row in `resources` (licence + attribution for About). Downloads are cached in `<data>/downloads`
(commentaries as one `helloao-<id>.json` per commentary).

### library.sqlite schema (Phase 1)

```sql
bibles(id TEXT PRIMARY KEY, name TEXT, language TEXT, has_tokens INTEGER, license TEXT)
verses(bible TEXT, book INTEGER, chapter INTEGER, verse INTEGER, text TEXT,
       PRIMARY KEY(bible, book, chapter, verse))
tokens(bible TEXT, book INTEGER, chapter INTEGER, verse INTEGER, pos INTEGER,
       surface TEXT, lemma TEXT, strongs TEXT, morph TEXT, gloss TEXT,
       PRIMARY KEY(bible, book, chapter, verse, pos))
lexicon(strongs TEXT PRIMARY KEY, lemma TEXT, translit TEXT, gloss TEXT, definition TEXT)
-- Phase 2 (+ index tokens(strongs))
resources(id TEXT PRIMARY KEY, name TEXT, kind TEXT, license TEXT, attribution TEXT)  -- kind: commentary|crossrefs|parallels|entities|interlinear
commentary(resource, book, chapter, verse_start, verse_end, text)        -- verse 0..0 = chapter introduction
xrefs(book, chapter, verse, to_book, to_chapter, to_verse, to_end_chapter, to_end_verse, votes)
parallels(set_id, resource, label, book, chapter, verse, end_chapter, end_verse)  -- one row per passage of a set
entities(id TEXT PRIMARY KEY, kind TEXT, name TEXT, slug TEXT, verse_count INTEGER, data TEXT)  -- person|place|event; data = Theographic fields JSON (link fields hold entity ids) for the Phase 3 Factbook
entity_verses(entity, book, chapter, verse)
topics(id INTEGER PRIMARY KEY, name, slug UNIQUE, ref_count, data)  -- Nave's; data = [{title, level 1-3, see: [slug]}] subheadings
topic_verses(topic, section, book, chapter, verse, end_chapter, end_verse)  -- one row per reference; section = index into data; verse 0 = whole chapter
bsb_words(book, chapter, verse, pos, strongs, english)                  -- strongs = base number (H0430, G0026)
-- Phase 3 (`telos-import --index` adds/rebuilds these in an existing library; `--entities` / `--commentaries` / `--topics` re-import Theographic / commentaries / Nave's topics)
verses_fts USING fts5(text, bible UNINDEXED, book UNINDEXED, chapter UNINDEXED, verse UNINDEXED)  -- unicode61, diacritics folded
bsb_english(word, strongs, n, PRIMARY KEY(word, strongs))               -- lowercased words of bsb_words.english -> rendering count
```

### user.sqlite schema (Phase 3 additions; full DDL in `userdata.SCHEMA`)

```sql
highlight_styles(id, name, color, kind background|underline|text, shortcut, palette DEFAULT 'Default')  -- 7 seeded
notebooks(id, name, palette, created, updated)          -- palette: highlights in that palette auto-file here
highlights(id, style → styles ON DELETE CASCADE, notebook → notebooks ON DELETE SET NULL,
           bible NULL = canonical, book, start, end, start_word, end_word, created, updated)
notes(id, title, body (markdown), notebook, anchors JSON [[bible|null, book, start, end], ...], created, updated)
passage_lists(id, name, items JSON [{ref, display, note}], created, updated)
pdf_books(id, title, path, pages, added); pdf_page(book, page, text); pdf_fts (fts5, external content = pdf_page)
ref_index(resource → pdf_books.id, page, book, chapter, verse_start, verse_end, pos)  -- one row per citation per chapter
-- Phase 4/5
reading_plans(id, name, template, start ISO|NULL (= anytime), days JSON [0-6, 0 = Monday], bible,
              sessions JSON [{day, date|null, refs: [Ref], done}], archived, created, updated)
assistant_conversations(id, title, model, messages JSON (Messages API turns; assistant content stored as returned), created, updated)
```
The library connection attaches user.sqlite read-only as `u`; table names never clash, so guides/factbook/search
query notes and PDFs unqualified (writes always go through the user connection).
Book numbers 1–66 (Protestant canon order). Versification: KJV-style; source-specific differences (e.g. Hebrew Psalm titles, Malachi 4) are mapped in the importer and noted in comments.

## HTTP API (all JSON, prefix `/api`, header `X-Telos-Token: <token>` required except `/api/health`)

| Method & path | Response |
|---|---|
| `GET /api/health` | `{ok: true, version}` |
| `GET /api/bibles` | `[{id, name, language, hasTokens}]` |
| `GET /api/books` | `[{num, osis, name, abbr, chapters}]` |
| `GET /api/parse?q=jn 3:16` | `{ok: true, ref: Ref, display: "John 3:16"}` or `{ok: false, error}` |
| `GET /api/suggest?q=...` | `[{kind: "reference"\|"bible"\|"layout"\|"command"\|"word", label, detail, action}]` — references first, then commands, words, bibles, layouts; max 12. Up to 3 `word` items (`action: {type: "wordstudy", strongs}`, from `/api/lexicon/search`) for `word <english>`, a Strong's number, or a lone English word (≥3 letters) that is not a book name |
| `GET /api/chapter?bible=BSB&book=43&chapter=3` | `{bible, book, chapter, title: "John 3", verses: [{v, text, tokens?: [{surface, lemma, strongs, morph, gloss}]}], prev: {book, chapter}\|null, next: ...}` |
| `GET /api/lexicon/search?q=love&limit=10` | `[{strongs, lemma, translit, gloss, count, testament: "OT"\|"NT"}]` — English word → base Strong's across the whole Bible, ranked by how often BSB renders it with q (or q+s/es/d/ed, y→ies/ied; no -ing), then lexicon gloss match, then `count` (total BSB occurrences). lemma/gloss from the first non-name sense, preferring a gloss matching q. A Strong's number (`G26`) returns that entry. limit 1–50. Needs `bsb_english` (`telos-import --index`) |
| `GET /api/lexicon/{strongs}` | `{strongs, lemma, translit, gloss, definition}` |
| `GET /api/guide/{guide}?key=...` | `{guide, key, title, sections: [{id, title, limit}]}` — ordered sections whose data is present. `guide`: `passage` (key = reference, e.g. `John 3:16-18`) or `word` (key = Strong's, `G26`, `H157`, `H2617A`). Bad key → 400, unknown guide → 404 |
| `GET /api/guide/{guide}/section/{id}?key=...&offset=0&limit=` | `{id, title, offset, limit, items, total, more, ...extra}` (see Guide engine). Unknown section → 404 |
| `GET /api/xrefs?ref=...&offset=0&limit=5` | `{items: [{ref, display, votes, text}], total, more}` — all cross references of a ref (targets merged across its verses, votes summed); backs "More" inside a Cross References group |
| `GET /api/factbook/suggest?q=` | `[{key, kind: person\|place\|event\|topic\|book\|lemma, name, detail, verseCount?}]` — people/places/events and topics by name (exact first, then most verses), books, lemmas (Strong's, lemma, translit or gloss); max 12 |
| `GET /api/factbook/{key}?lens=biblical\|library` | `{key (canonical), kind, name, lens, lenses: [surviving], sections: [{id, title, offset, limit: 5, items, total, more}]}` — unknown key → 404 |
| `GET /api/factbook/{key}/section/{id}?offset=5&limit=50` | one page of one section |
| `GET /api/search?kind=bible\|morph\|books&q=&bible=BSB,KJV&range=&parallel=KJV,WEB&offset=0&limit=50` | `{kind, q, offset, limit, items, total, more, facets}` (see Search). Bad query/range → 400, unknown kind → 404 |
| `GET /api/passage-lists` · `POST` · `GET/PUT/DELETE /api/passage-lists/{id}` | list `[{id, name, count, updated}]`; record `{id, name, items: [{ref, display, note}], created, updated}`. POST `{name, items: [{ref, note?}]}` or `{name, search: {kind, q, bible?, range?}}` (save search as passage list: distinct verse refs, ≤ 5000) |
| `GET /api/highlights?bible=&book=&chapter=` | highlights to paint (any overlap with the chapter; canonical ones match every bible): `[{id, style, notebook, bible, ref, display, startWord, endWord, color, kind, created, updated}]` |
| `POST /api/highlights` · `GET/PUT/DELETE /api/highlights/{id}` | body `{style, ref, bible?, startWord?, endWord?, notebook?}` |
| `GET/POST /api/highlight-styles` · `GET/PUT/DELETE /{id}` | `{id, name, color, kind, shortcut, palette}`; deleting a style deletes its highlights |
| `GET /api/notes?ref=&notebook=&q=&offset=&limit=` | notes newest first; `ref` = any anchor overlapping it; `q` = title/body substring. Record `{id, title, body, notebook, anchors: [{bible, ref, display}], created, updated}` |
| `POST /api/notes` · `GET/PUT/DELETE /api/notes/{id}` | body `{title, body, notebook?, anchors: [{ref, bible?}]}` |
| `GET/POST /api/notebooks` · `GET/PUT/DELETE /{id}` | `{id, name, palette, created, updated}`; deleting a notebook keeps its notes/highlights (notebook → null) |
| `GET /api/library` | `[{id, kind: bible\|commentary\|pdf, title, ...}]` — pdf rows: `{id (int), path, pages, added}` |
| `POST /api/library/import` | JSON `{path, title?}` (local PDF), or `multipart/form-data` with `file` (a `.pdf`) + optional `title` — the upload is saved to `<data>/books/` (same name → `name (2).pdf`) and imported from there (removed again if unreadable) → `{id, kind: "pdf", title, path, pages, added, refs}`; not a readable PDF → 400 |
| `GET /api/library/{id}/page/{n}` | `{book, title, page, pages, text, refs: [{ref, pos}], file: "/api/library/{id}/file#page=n"}` |
| `GET /api/library/{id}/file` · `DELETE /api/library/{id}` | the original PDF (token may be `?t=` for `<iframe src>`); delete removes pages, FTS rows and citations |
| `GET /api/info?bible=TAGNT&ref=John 3:16&pos=1` | `{bible, ref, display, pos, token: {pos, surface, lemma, strongs, morph, label, gloss}\|null, english (BSB rendering), bsbPos, lexicon}`. Token bibles: `pos` = token pos; English bibles: `pos` = BSB word `pos` from `/api/interlinear`. Unknown word → 404 |
| `GET /api/interlinear?bible=BSB&book=43&chapter=3` | `{bible, book, chapter, title, verses: [{v, text, words: [{pos, english, strongs, lemma, translit, gloss, token: {…}\|null}]}]}` — BSB words in English order aligned to TAHOT/TAGNT tokens. Only BSB; else 404 |
| `GET /api/plans/templates` | `[{id: bible-year\|nt-90\|psalms-proverbs\|mcheyne\|custom, name, description, sessions}]` |
| `GET /api/plans` | `{today: [Plan], anytime: [...], later: [...], archived: [...]}` (see Reading plans) |
| `POST /api/plans` | body `{template, name?, start? (ISO, default today; null = anytime), days? [0-6], bible?, range? + sessions? (custom)}` → Plan + `sessions`; bad template/range/date → 400 |
| `GET/PUT/DELETE /api/plans/{id}` | Plan + `sessions: [Session]`; PUT `{name?, bible?, archived?}` |
| `GET /api/plans/{id}/day/{n}` · `PUT` `{done: bool}` | one Session `{day, date, refs: [{ref, display}], done}` |
| `POST /api/plans/{id}/skip-to-latest` | reschedules every unread session from today on the reading days → Plan |
| `GET /api/compare?ref=&bibles=BSB,KJV,WEB&base=BSB&ignore=case,punct,marks` | `{ref, display, base, bibles, ignore, average: {bible: %}, verses: [{chapter, verse, display, texts: {bible: {text, words, ops: [{op: equal\|insert\|delete\|replace, base: [i, j], words: [k, l]}] \| null, percent}}}]}` — `ops` index whitespace words of base/this text; base and missing verses have `ops: null` (missing: `text: null, percent: null`) |
| `GET /api/copy?ref=&bible=BSB&format=plain\|html\|markdown&refPosition=before\|after&numbers=true&quotes=false&abbr=true&layout=paragraph\|lines` | `{format, bible, refs: [display], text, plain? (html only)}`; `ref` is a reference list (`John 3:16-18; Rom 8:28, 31`) |
| `GET /api/home?bible=BSB` | `{continueReading: {ref, display, bible, source: settings\|snapshot}\|null, plans: [Plan] (today + anytime), verseOfDay: {date, ref, display, bible, text}, recentNotes: [Note ≤ 5], pinnedLayouts, stats: {bibles, commentaries, pdfs, notes, highlights, plans}}`. `continueReading` = `settings.lastRef` (`{ref, bible?}` or a plain ref, written by the frontend via `PUT /api/settings`) when set, else link set A of the newest snapshot |
| `GET /api/assistant/status` | `{signedIn, method: "ant"\|"apikey"\|null, account: {organization?, email?, workspace?, profile?}\|null, ant: {installed}, keyring: bool, install: {windows, macos, linux, go}\|null, models, defaultModel}` |
| `POST /api/assistant/login` | starts `ant auth login` in its own console (user finishes in the browser) → `{started: true}`; no `ant` → 409 |
| `POST /api/assistant/apikey` `{key}` · `DELETE` | stores/removes the key in the OS keyring (service `telos-study`) → `{stored: true}` / 204; the key is never returned or logged |
| `GET /api/assistant/conversations` · `GET/DELETE /{id}` | list `[{id, title, model, created, updated}]`; record adds `messages` (Messages API turns, content blocks by `type`) |
| `POST /api/assistant/chat` | body `{conversationId?, messages: [{role, content}], model?, context?: {ref?, word?, panelKinds?}}` → `text/event-stream` (see Assistant). Bad model/messages → 400, unknown conversation → 404 |
| `GET /api/layouts` | `[{name, builtin, pinned, updated}]` |
| `GET /api/layouts/{name}` | `{name, workspace: <dockview JSON>, linkSets: {A: Ref\|null, B: ..., C: ...}}` |
| `PUT /api/layouts/{name}` | body same shape; upsert |
| `DELETE /api/layouts/{name}` | 204 (builtins cannot be deleted) |
| `POST /api/snapshots` | body layout shape; keeps newest 10 |
| `GET /api/snapshots` | `[{id, created}]`; `GET /api/snapshots/{id}` returns layout shape |
| `GET /api/settings` / `PUT /api/settings` | `{theme: "system"\|"light"\|"dark", railWide: bool, reducedMotion: "system"\|"on"\|"off", ...}` (free-form JSON object, merged on PUT) |
| `GET /api/sync` | `{on, lastSync: ISO\|null, error: str\|null, running}` |
| `POST /api/sync/enable` · `POST /api/sync/join` `{phrase}` | enable → `{phrase}` (new key in the keyring, service `telos-study`, user `sync-key`; first sync starts in the background); join → status + `changed` (400 bad phrase / nothing synced, 502 server unreachable). Phrases enter only here and are never logged |
| `POST /api/sync/now` · `GET /api/sync/phrase` · `DELETE /api/sync` | sync now → status + `changed`; phrase → `{phrase}` (404 when off); delete forgets the key on this device (204) |

`Ref = {book, chapter, verse?, endChapter?, endVerse?}` (book is 1–66).

## Guide engine (`telos/guides.py`, Phase 2)

Sections are registered with `@section(id, title, kind, needs, limit)`; a guide is an ordered list of section ids.
`run(db, key, offset, limit) -> {items, total, more, ...}`. A section with nothing for the key returns `items: []`
(frontend hides it); a section whose tables (`needs`) are missing is left out of the descriptor list.
No cross-key cache: the frontend asks per section, only when it is expanded.

**Paging rule** (observed Logos idiom): read `limit + 2` items; if only one would be left over, return it inline
(`more: false`) instead of a More link. Next page = `offset + items.length`.

| Guide | Section `id` | Default limit | Items / extras | Data |
|---|---|---|---|---|
| passage | `commentaries` | 10 resources | `{resource, name, entries: [{ref, display, intro, text}]}` — entries overlapping the key, resource order | `commentary` |
| passage | `crossrefs` | 10 source verses | `{ref, display, items: [{ref, display, votes, text}], total, more}` — per source verse the top 5 targets by votes (then canonical); targets inside the key dropped; More → `/api/xrefs?ref=<verse>&offset=5` | `xrefs` |
| passage | `parallels` | 10 sets | `{label, resource, passages: [{ref, display, inKey}]}` | `parallels` |
| passage | `keywords` | 10 | `{strongs, lemma, translit, gloss, count, bibleCount}` — TAHOT/TAGNT lemmas in the passage, verbs/nouns/adjectives/adverbs only, lemmas occurring > 30× in the passage hidden; by count in passage, then first appearance | `tokens`, `lexicon` |
| passage | `entities` | 10 | `{id, kind: person\|place\|event, name, slug, count, verseCount}` — by verses in the passage | `entities` |
| passage | `topics` | 10 | `{key: topic:<slug>, name, count, verseCount}` — Nave's topics citing a reference overlapping the key, most citations first | `topics`, `topic_verses` |
| passage | `notes` | 10 | user notes (see `/api/notes`) with an anchor overlapping the key, newest first | user.sqlite |
| passage | `library` | 10 | `{book, title, page, count, excerpt}` — imported PDF pages citing the key, most citations of it first; excerpt around the first one | user.sqlite |
| word | `definition` | 6 (first + 5) | lexicon rows for the key (a bare number returns all its disambiguations) + `excerpt` (plain text, 1000 chars) | `lexicon` |
| word | `translation` | 11 | `{rendering, count}`; extras `occurrences`, `chart` (top 11 + "other") — BSB renderings of the base Strong's, normalised (supplied `[words]`, leading articles/prepositions/possessives dropped; no stemming) | `bsb_words` |
| word | `books` | 66 | `{book, name, count}` canonical order; extra `occurrences` | `tokens` |
| word | `forms` | 10 | `{morph, label, count}` — Hebrew prefixes/suffixes folded into the main word's code; labels from `morph.py` | `tokens` |
| word | `related` | 10 | `{strongs, lemma, translit, gloss, relation: variant\|cited}` — other senses of the same number + Strong's cited in the definition (TBESH/TBESG have no root data) | `lexicon` |
| word | `verses` | 10 | `{ref, display, surface, text (BSB), english: [BSB renderings]}` canonical order | `tokens`, `bsb_words` |

Word keys: `G26` == `G0026` and covers `G0026*` variants; `H2617A` is exact. BSB tables do not disambiguate, so
`translation` always uses the base number.

Backend details (Phase 1, additive):
- Suggest `action` shapes: `{type: "goto", ref}` (reference), `{type: "open", bible, ref}` (`open <bible> <ref>` command), `{type: "complete", text}` (partial `open …` → put `text` in the Go box), `{type: "open", bible}` (bible, no ref), `{type: "layout", name}`.
- Chapter: Hebrew Psalm superscriptions come back as verse `0` in TAHOT; `prev`/`next` skip to the nearest chapter that bible actually has (TAGNT Matthew 1 → `prev: null`). Missing chapter → 404.
- Lexicon: exact key (`H0430G`), else base number (`G3700G` → `G3700`), else first variant (`H0430` → `H0430G`); `G25` == `G0025`. Unknown → 404.
- Layouts: `GET /api/layouts/{name}` also returns `builtin`, `pinned`; `PUT` accepts optional `pinned` (omitted = unchanged) and keeps any extra keys (e.g. `thumbnail`). Built-ins ("Single Bible", "Two Bibles side by side", "Bible + Original", "Study (Bible + guide area)", "Three columns", "Reading focus", "Research", "Devotional") are seeded with `workspace: null` (frontend builds them by name) and may be overwritten by `PUT` (e.g. to pin). `DELETE` of a built-in → 403, unknown → 404. Missing/bad token → 401.

Token handoff: launcher opens `http://127.0.0.1:<port>/?t=<token>`; frontend stores it in `sessionStorage`, strips it from the URL, sends it on every request. API calls may also pass the token as `?t=<token>` (for `<iframe>`/`<img>` URLs such as `/api/library/{id}/file`). Dev mode: `TELOS_TOKEN=dev`, Vite on :5173 proxies `/api` to the backend on a fixed port 8765.

## Factbook (`telos/factbook.py`, Phase 3)

Keys: `person:<slug>` (`person:paul_2479`), `place:<slug>`, `event:<Theographic record id>`, `lemma:<Strong's>`
(`lemma:G26` → canonical `lemma:G0026`), `book:<1-66>` (or a book name). person/place/event also accept the record id or a
plain name (`person:Paul` → the Paul with most verses). Responses always carry the canonical key.

| Section | Kinds | Lens | Items |
|---|---|---|---|
| `summary` | all | every lens | one facts item: person `{description, aliases: [name], gender, birthYear, deathYear, birthPlace, deathPlace, verseCount}`; place `{description, featureType, aliases: [name] (record ids resolved to names), latitude, longitude, partOf}`; event `{date, startDate, duration, partOf, predecessor}`; lemma = lexicon row + excerpt; book `{name, testament, chapters, verses}` |
| `keyverses` | person, place | biblical | `{ref, display, text}` most cross-referenced (OpenBible votes) first |
| `family` | person | biblical | entity card + `relation` (father, mother, spouse, sibling, half-sibling, child) |
| `events` | person, place | biblical | event cards + `date`, timeline order |
| `places` / `people` | person, event / place, event | biblical | entity cards (event locations/participants; birth/death places, people born/died there, via events) |
| `mentions` | person, place, event | biblical | every linked verse, canonical (event: its passages) |
| `bookpeople`, `bookplaces`, `bookevents` | book | biblical | cards + `count` of verses in the book |
| `outline` | topic | biblical | subheadings in source order `{title, level, refs: [{ref, display}], see: [topic card]}` (a pure "See X" line has `title: ""`) |
| `related` | topic | biblical | topic cards the subheadings point to |
| `wordstudy` | lemma | biblical | `{guide: "word", key, section, title}` links into the Word Study |
| `yournotes`, `yourcitations`, `yourmentions` | entities, book (+ lemma for mentions) | library | notes on the entity's verses; PDF pages citing them (`{book, title, page, count, excerpt}`); PDF pages containing the name (`{book, title, page, snippet, spans}`) |

Entity card = `{key, kind, name, verseCount}`. Lens filtering (client rule, done server-side): a section shows in its
lenses (`summary` in all); a lens survives with ≥ 2 non-empty sections; `lenses` lists survivors (one → hide the bar);
an unavailable `lens` falls back to the first survivor. Empty sections are dropped. Paging: 5 first, More pages of 50.
Topics: `topic:<slug>` (`topic:faith`; a plain name also resolves), from Nave's Topical Bible (1896, public domain; CCEL ThML
`https://www.ccel.org/ccel/nave/bible.xml`, the source of CrossWire's public-domain Nave module). Summary = `{headings,
references, source}`; Library lens = `yourmentions`. Suggest lists up to 4 topics; exact names of any kind sort first.
Passage reports are not implemented.

## Search (`telos/search.py`, Phase 3)

One response serves every view: `items` are hits in canonical order (books: FTS rank), `facets.byBook` drives Charts.
- **Bible** (`verses_fts`): words are ANDed; `"exact phrase"`, `AND` / `OR` / `NOT` (uppercase), `( )`, `prefix*`.
  Anything else is quoted, so punctuation is safe. `bible` = comma list (default: all bibles); hit
  `{bible, ref, display, text, spans: [[start, end]]}` (match offsets for highlighting); `parallel=KJV,WEB` adds
  `parallel: {KJV: text, …}` per hit (Aligned view); facets `byBook [{book, name, count}]`, `byBible [{bible, count}]`.
- **Morph** (tokens; all terms must hold for one word): `G26` / `H2617A` / `strongs:G26` (bare number covers variants),
  `lemma:ἀγάπη` or any non-Latin word, `morph:V-AAI-*` (code glob), `gloss:love`; other words match the decoded
  morphology label as word prefixes (`noun acc`, `aorist imperative passive`). Hit = verse hit + Grid/Analysis columns
  `{pos, surface, lemma, strongs, morph, label, gloss, english (BSB rendering)}`; spans mark the word in the verse.
- **Books** (`pdf_fts`): Bible syntax; hit `{book, title, page, snippet, spans}`; facets `byResource [{book, title, count}]`.
- `range` (bible/morph): `;`-separated `OT`, `NT`, a book (`Rom`), book range (`Matt-John`, `1 Cor-2 Cor`) or reference
  (`John 3`, `Gen 1-3`, `John 3:16-4:2`).
Not supported: NEAR/WITHIN/BEFORE, multi-word morph patterns, Logos field labels beyond the morph ones above.

## Notes, highlights, notebooks (Phase 3)

Anchor = `{bible?, ref}` (`ref` = Ref dict or reference string), stored as `book` + `start`/`end` = `chapter*1000+verse`
(`refs.span`: a whole chapter starts at verse 0). `bible` null = canonical anchor, shown in every bible; set = that
bible only. Highlights have one anchor plus optional `startWord`/`endWord` (word offsets within the first/last verse);
notes have any number of anchors. Overlap queries (`/api/highlights?book&chapter`, `/api/notes?ref=`) match any
intersection. A style's `palette` bound to a notebook (`notebooks.palette`) files new highlights there when no notebook
is given. PUT merges the body over the stored record. Partial erase (splitting a highlight) is left to the client
(update + create) for now.

PDF import: pypdf (pure Python, no deps; PyMuPDF 2.x pulls onnxruntime/numpy) extracts text per page. Citations are
found by regex (`[1-3|I-III] Book[.] c:v[-v|-c:v]`), parsed and validated by `refs.parse_ref`; chapter-only refs and
continuations (`; 4:2`, `v. 5`) are skipped to avoid false positives. The original PDF stays where it is (path stored).

## Reference parser (`telos/refs.py`)

Accepts, case-insensitive, with `:` or `.` separators and optional periods/spaces in book names:
`John`, `Jn 3`, `jn 3:16`, `Jhn 3.16`, `John 3:16-18`, `John 3:16-4:2`, `Gen 1-3`, `1 Cor 13`, `1co 13:4`, `I Cor 13`, `First Corinthians 13`, `Song 2`, `SoS 2`, `Ps 23`, `Psalm 23:1`, `Jude 5` (single-chapter books: number = verse), `Phil` vs `Phlm` disambiguation.
Validates chapter/verse against `books.py` counts. `format_ref(ref)` gives canonical display (`John 3:16–18`).
Must have thorough pytest coverage.

## Workspace (frontend)

- **dockview** tiling: tabs, split by drag, float a tab, maximize, close. Panel kinds: `bible`, `home`, `newtab`; later `guide`, `wordstudy`, `factbook`, `search`, `notes`, `assistant`, `info`.
- **Link sets** A/B/C (+ none). New Bible panels join **A** by default; guides/info follow A. Per-panel chooser in the tab (coloured letter badge). When any panel in a set navigates, the set's ref updates and every other panel in that set follows (Bible panels scroll to the verse). Link-set membership and current refs are saved inside layouts.
- **Layouts**: save / load / rename / delete (hold-to-confirm), pin favourites. Eight built-ins ("Single Bible", "Two Bibles side by side", "Bible + Original", "Study (Bible + guide area)", "Three columns", "Reading focus", "Research", "Devotional"). Auto-snapshot on exit and every 5 minutes, newest 10 kept; "Restore last session" on start.
- Observed reference model (installed Logos `Documents/*/LayoutManager/layouts.db`): table `Layouts(Title, CreatedDate, Thumbnail, Xml, IsDeleted…)`; XML = `MainWindow` placement → `Tiles` on a 24×24 grid (`Column/Row/ColumnSpan/RowSpan`) → each tile a tab stack of `Panel(Kind, Id guid, ZOrder, Settings="k=v|k=v")` with settings like `Reference=bible+kjv.20.8.12`, `TextSize`, `AreInterlinearsVisible`. Exit snapshots are rows titled "Application Closed". Ours mirrors this: every panel = `{kind, id, params}` with `params` holding ref/bible/linkSet/textSize; dockview JSON replaces the tile grid; layouts also store a thumbnail (PNG data URL, optional).
- **Go box**: `Ctrl+K` (alias `Alt+D`). A search icon in the top bar that unrolls into the field. Empty state shows example chips (`John 3:16`, `Rom 8`, `open KJV Gen 1`, layout names). Grouped suggestions from `/api/suggest`; Enter on a reference navigates the active panel's link set (or the active panel if unlinked); `open <bible> <ref>` opens a new panel; a layout name loads that layout. Remembers last choice per query.
- **Left rail**: narrow (icons) / wide (icons + labels) toggle. Items: Home, Go, Bibles (flyout: open any bible), Layouts (flyout with search + pinned), Guides (disabled until Phase 2), Settings. Flyouts are origin-aware popovers.
- **Bible panel**: header with bible picker + reference button + prev/next chapter; serif text, verse numbers as small superscripts in accent colour, current verse marked; original-language bibles render word tokens (Hebrew RTL) with hover tooltip of gloss/strongs/morph from tokens + `/api/lexicon`.
- **Home**: placeholder page with greeting, "Continue reading" (last ref), quick buttons (magnetic), layouts list. Full dashboard cards come in Phase 4.

### Phase 2 frontend notes (supersede the Phase 1 link-set bullet above)

- **Link sets = pull model** (`web/src/linking.ts`, logos-architecture-notes §1). Every panel owns its location in params (`ref`, `word: {strongs, lemma?}`); there is no per-set ref. A panel calls `publish(id, 'nav' | 'select')` (select debounced 250 ms, nav immediate); each follower gets a request coalesced per (source, target) for 30 ms, then *pulls* the source's location. Guards: suppressed follower (100 ms, used so a guide that sends its Bible to a clicked reference keeps its own key), the re-entrancy rule (refuse while a request from another source is pending), kind compatibility (Bible ← Bible/Passage Guide; Passage Guide ← Bible; Word Study ← Bible/Passage Guide, word only). Applying a pulled location never re-publishes.
- Modes: `A | B | C | 'follow' | null`. **Follow** = first panel in the MRU list (activation moves it to the front) that the follower can consume, recomputed on activation/open/close. Joining a set pulls from its most recently active member. Defaults: `bible`, `passageGuide`, `wordStudy` → `A`; layouts store `params.linkSet` only when it differs (Study layout: Word Study = `follow`). Layout `linkSets` is written empty and read only to upgrade Phase 1 layouts.
- Bible panels publish their ref on navigation; clicking a word in an original-language Bible selects it (publishes `word`, debounced) and pins a card with **Word Study**. Right-click a verse → "Passage Guide for this verse".
- **Guide panels** (`passageGuide`, `wordStudy`, `web/src/panels/GuidePanel.tsx` + `sections.tsx`): key field (passage: `/api/parse` + reference suggestions; word: Strong's, or a lemma/English gloss matched in the current chapter's original text, suggestions = the passage's key words), link badge, section cards. Key change remounts all sections and aborts requests; a section fetches on first expand; empty sections are hidden; "More" pages with `offset = items.length`. Per-guide arrangement in settings: `guides.{passage|word} = {order, removed, open}`.
- Entry points: rail **Guides** flyout, `Ctrl+G` (Passage Guide for the active reference), Go box `guide|passage guide|study <ref>` and `word|wordstudy <G26|H2617|word>`. An existing guide of that kind is reused; given a location it leads its set.
- Charts (`web/src/ui/charts.tsx`): hand-written SVG, one accent hue + neutrals, 4px rounded data ends, hover tooltip per mark; translation = ranked bars (top 11 + neutral "other"), books = 66-slot canon strip with a table toggle.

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

Backend (`telos/assistant.py`):
- **Status**: `ant` = `shutil.which("ant")` unless `--version` names Apache Ant; `ant auth status` is parsed and counts as
  signed in only with an `(active) *` row inside its `Credentials` block. A keyring key wins (method `apikey`) and is
  passed as `api_key`; otherwise the zero-arg client resolves `ANTHROPIC_API_KEY` or the `ant` profile. No `ant`:
  `install` carries guidance (Windows: `go install …/anthropic-cli/v2/cmd/ant@latest`, release zips or WSL; macOS: brew;
  Linux: the quickstart page — the docs give no winget package).
- **Request** (`client.beta.messages.stream`, manual tool loop ≤ 12 requests per message): `max_tokens` 64000,
  `thinking: {type: adaptive, display: summarized}`, `output_config.effort` medium (Fable 5.2: high), top-level
  `cache_control: ephemeral`; Opus 5.5 / Sonnet 5.5 / Fable 5.2 add `betas: [server-side-fallback-2026-07-01]` +
  `fallbacks: "default"` (refusal fallbacks routed by Anthropic; Haiku 5.5 has none). System prompt and tool list are
  constant; per-request context (`ref`, `word`, `panelKinds`) is an `<app_context>` text block in the user turn.
- **Tools** (all `strict: true`, `eager_input_streaming: true`, validated locally before running; failures return
  `is_error` results): `get_passage(ref, bible?)`, `search_bible(query, bible?, range?)`,
  `passage_guide_section(ref, section)`, `word_study(strongs_or_lemma)`, `factbook_lookup(query)`,
  `search_library(query)` (PDFs; hits carry `res: pdf:<book>#<page>`), `list_notes(ref)`. Results capped at 20k chars.
- **Stop reasons**: `tool_use` → run tools, loop; `pause_turn` → re-send; `refusal` (whole fallback chain declined) →
  `refusal` event, turn not kept; `max_tokens` with a tool call → error event, turn not kept; unparseable tool JSON →
  re-issue (≤ 2). History is append-only; assistant content is stored as returned (thinking replays unchanged); after a
  mid-output fallback, non-text blocks before the last `fallback` block are dropped, the block stays.
- **SSE events** (`event: <type>\ndata: <json>`): `thinking {text}` (summary deltas), `text {text}`,
  `tool_use {id, name, input}`, `tool_result {id, name, isError}`, `fallback {from, to}`,
  `refusal {category, explanation}`, `error {kind: auth|permission|rate_limit|api|connection|max_tokens|bad_tool_json,
  message}`, then always `done {conversationId, stopReason, model}`. The frontend POSTs with `fetch` (token header) and
  reads the body stream.
- **Link tokens** in answers: `[[ref:John 3:16]]`, `[[res:<id>|<label>]]` (`<id>` = bible/commentary id or
  `pdf:<book>#<page>`).

## Reading plans, Text Comparison, Copy Verses, Home (Phase 4)

- **Plans** (`telos/plans.py`): templates are generated, chapters split into sessions balanced by verse count
  (Bible in a Year 365, NT in 90 days, Psalms & Proverbs 31 = Proverbs n + a share of Psalms, Custom = any `range`
  (Search range syntax) over `sessions`). M'Cheyne is embedded as a compact table (365 days × 4 tracks, transcribed from
  github.com/speric/mcheyne-api, public-domain 1842 calendar). No Chronological template: no open whole-Bible
  chronological ordering found (Theographic dates cover events, not Psalms/epistles). Sessions carry explicit dates on
  the chosen weekdays. Plan = `{id, name, template, start, end, days, bible, total, done, percent, behind, due: [Session]
  (today + overdue), next, group, archived, created, updated}`; groups: today (something due), anytime (no start),
  later, archived (archived or finished).
- **Text Comparison** (`telos/textops.py`): `difflib.SequenceMatcher` over whitespace words, normalised per `ignore`
  (case = casefold, punct = drop Unicode P*, marks = drop combining marks); percent = `100 × (1 − ratio)`.
- **Copy Verses**: verse numbers (`16` plain, `**16**` md, `<sup>` html; `c:v` after a chapter change), quotes, label
  `John 3:16 BSB` before (`label text`) or after (`text (label)`); lines layout puts each verse on its own line; Markdown
  is a blockquote, HTML a `<blockquote>` with `<cite>`.
- **Home**: continue reading = `settings.lastRef` (`{ref, bible?}`, the frontend may PUT it) else link set A of the
  newest snapshot; verse of the day = `home.VOTD[date.toordinal() % len]` (468 curated refs), text from `bible`.
- Visual Copy (verse → image) is frontend-only.

## Phase 3 frontend (Factbook, Search, highlights & notes, Library, Info, Passage Lists)

- **Panel kinds** added: `factbook` (params `fb` = entity key, e.g. `person:paul`, `lemma:G26`), `search` (`search:
  {kind, q, bibles?, range?, parallel?, view}`, view = verses | aligned | grid | charts), `notes` (`note?` id),
  `passageList` (`list?` id), `library`, `book` (`pdf` id, `page`), `info`. `workspace.openTool(kind, params)` keeps one
  panel per kind (retargets it) else adds one right of the active group. Factbook consumes link-set word/passage changes
  (`word` → `fb: lemma:<strongs>`); entity chips in the Passage Guide open it.
- **Factbook** reuses the Guide `SectionStack` (exported; `load(id, offset)`, `initial` = first page from the report,
  pluggable renderers, no drag). Lens bar shows only with >1 lens. Aliases arrive as a list of names (the backend resolves
  Theographic record ids); coordinates link to OpenStreetMap.
- **Highlight anchors / word index**: verse text renders as `[data-v=n] [data-w=i]` spans, words = `/\S+\s*/g`
  (original-language bibles: token index). A selection covering whole verses saves a **canonical** highlight
  (`bible: null`, verse range) that paints in every bible; a partial selection saves a bible-specific one with
  `startWord/endWord`. Kinds: background (color-mix), underline, text colour. Keys with a selection: **H** last-used
  style, digit = style `shortcut`, **N** new note, **R** delete overlapping highlights (no partial split). The floating
  toolbar shows the 6 most recently used styles (`settings.recentStyles`).
- **Notes**: margin icon per verse opens the note popover/editor (title, anchors with add-by-reference, Markdown
  write/preview — small escaped subset, notebook select, hold-to-delete, Ctrl+Enter saves).
- **Info** follows the hovered word (90 ms); holding Ctrl freezes it. Token bibles send `pos = index+1`; BSB words are
  aligned to `/api/interlinear` by locating each `english` gloss in order in the verse's letters-only stream
  (`alignWords`). KJV/WEB have no word data. **Ctrl+Shift+R** toggles the reverse interlinear under BSB (rows in
  `settings.interRows`).
- **Library**: import is a path field (backend `POST /library/import {path,title}`) or a file upload (multipart `file`). Book reader linkifies
  `refs` (`pos` + CITE regex length) and shows the original via `/api/library/{id}/file?t=`.
- **Word lookups** (`word love`, Word Study key field, Go-box `word` suggestions) use `/api/lexicon/search`
  Bible-wide; Strong's numbers pass straight through.
- **Go box**: `search <q>`/`find`, `factbook <q>`/`fb <q>` (first suggest hit), `notes`, `library`, `info`, `lists`.
  Rail: Search (Ctrl+Shift+F), Factbook, Info, Notes, Passage Lists, Library. Verse context menu is two columns
  (clicked verse/word | highlight styles, note, Guide, Word Study, Factbook, Search, Copy).
- **Research** layout (Bible | Search over Factbook, Info under Bible) is built client-side: it is not seeded by the
  backend, so pin/rename of it 404s until it is.

## Phase 4 + 5 frontend (Home, Reading plans, Text Comparison, Copy / Visual Copy, Assistant)

- **Panel kinds** added: `plans` (`plan?: id | 'new'`), `compare` (`ref`, `cmp: {bibles, base?, ignore}`; link set A,
  consumes Bible / Passage Guide), `copy` (`copy: {ref (reference list), bible?, image?, text?}`), `assistant`
  (`conv?`, `ask?`; link set A, consumes Bible / Passage Guide / Word Study for its context only). Openers in
  `workspace.ts`: `openPlans`, `openCompare(ref?)`, `openCopy({...})`, `openAssistant(ask?)` (one panel per kind).
- **Entry points**: rail items Reading Plans, Compare, Copy Verses, Assistant; keys Ctrl+Shift+L / E / C / A
  (Ctrl+Shift+C with a Bible selection copies the selection: the Bible panel handles it first and stops it); Go box
  `plans`, `compare <ref>`, `copy <refs>`, `visual <refs>`, `ask <question>` (prefills the composer, never sends by
  itself), `assistant`. Verse context menu: Copy verses…, Visual Copy, Compare translations. Built-in layout
  **Devotional** = Home | Bible | Reading plan.
- **Continue reading**: `setLocation` writes `settings.lastRef` (a bare Ref) whenever a set-A panel moves; the PUT is
  debounced by `setSettings`.
- **Home**: CSS grid, columns `settings.homeCols` (`3|4|5|auto`, auto = `auto-fill minmax(250px)`); order
  `settings.homeCards`, removed `settings.homeHidden` (Add card menu brings them back). Cards drag by their grip
  (motion drag + `layout="position"`, the card under the pointer swaps live, velocity tilt); the ⋯ menu also offers
  Move earlier/later (keyboard path) and Remove card. Cards: Continue reading, Today's reading (inline check-off via
  `PUT /plans/{id}/day/{n}`), Verse of the day (Copy / image), Quick guide (passage → Passage Guide, else word lookup),
  Recent notes, Layouts (pinned + restore), Your library (stats; tiles open the matching panel). Reloads on `marks`.
- **Plans**: manager (groups with a progress `Ring`), wizard (template cards, custom range + sessions, Anytime toggle
  or start date + weekday chips, name, Bible), plan view (rename inline, Bible select, archive, hold-to-delete, "Skip
  to latest" when behind, one Toggle per session, today/overdue marked, scrolls to the first unread). Reading refs
  navigate the linked Bible.
- **Compare**: chips choose Bibles (click = make base), Ignore chips, `/api/compare` per change (aborted on the next);
  summary bar with average % bars; per verse a grid row per Bible: inserted words tinted, replaced words underlined
  (tooltip = base words), omitted base words as a small dot (tooltip). Clicking a Bible id opens it at that verse.
- **Copy**: options in `settings.copyOpts`; preview from `/api/copy` (150 ms debounce); HTML previews in a
  `sandbox=""` iframe and copies as `text/html` + `text/plain`. **Visual Copy** draws to a canvas (fonts awaited via
  `document.fonts.load`): templates Paper / Frame / Band / Quiet × light/dark (SPEC palette, independent of the app
  theme) × 16:9 (1600×900) / 1:1 / 9:16; text = `/api/copy` plain without numbers/labels, or the exact words of a
  partial selection. Save PNG (download) and Copy image (`ClipboardItem`, disabled where unsupported). Settings in
  `settings.visualCopy`.
- **Assistant**: `/assistant/status` decides sign-in card vs chat. Sign-in: "Sign in with Anthropic" (disabled
  without `ant`; the backend's `install` text is shown), status re-polled every 3 s for 2 min after login starts; API
  key form (password field, cleared after save, never shown again); remove key = hold-to-confirm in the header.
  Model picker with descriptors, stored in `settings.assistantModel`. Chat: `fetch` POST, body read as SSE
  (`event:`/`data:` blocks); thinking in a collapsible block, tool chips (running / done / error), fallback note,
  refusal and error notes, Stop = `AbortController`. Answers render through `chatMd` (escape first; fenced code,
  headings, lists, quotes, rules; `[[ref:…]]` → button navigating the linked Bible via `navigateFrom` with a hover
  verse preview, `[[res:id|label]]` → PDF page / Factbook key / Bible / Library). Partial link tokens are held back
  while streaming. Context chip (current ref · selected word) toggles sharing. Conversation sidebar: new, open
  (history blocks folded back into messages, `<app_context>` hidden), hold-to-delete.
  **Simulated stream** (dev builds only, `import.meta.env.DEV`; state in `localStorage['telos-mock-chat']`): a header toggle that
  answers with a local fake SSE stream ("refuse" / "error" in the question show those states) and lets the chat open
  while signed out; it never calls the backend.

## Conventions

- Lazy-senior style: smallest working code, stdlib first, no speculative abstractions. One runnable check for non-trivial logic.
- Backend modules stay framework-light; SQL is plain parameterised `sqlite3`.
- Frontend: function components + hooks; state in a tiny store module (zustand allowed). No CSS framework.
- Never commit data files, `web/node_modules`, `web/dist`, `.venv`.
