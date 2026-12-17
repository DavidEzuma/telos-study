# Telos Study

A personal desktop Bible study app with a tiled, Logos-style workflow: Bibles (BSB, KJV, WEB, Hebrew and Greek with
Strong's), linked panels, a Passage Guide and Bible Word Study, a Factbook of people, places and events, Bible and
library search, notes and highlights, reading plans, text comparison, Copy and Visual Copy, and an optional Claude
study assistant. Everything runs locally: a Python backend on 127.0.0.1 serving a React frontend in a desktop window.

Feature list and keyboard shortcuts: [`docs/SPEC.md`](docs/SPEC.md).

## Setup

Requirements: [uv](https://docs.astral.sh/uv/) (installs Python 3.12) and Node.js 22 or newer.

```bash
uv sync
uv run telos-import              # downloads the open datasets once and builds library.sqlite (several minutes)
npm --prefix web install
npm --prefix web run build
uv run telos                     # desktop window; `uv run telos --browser` opens it in your browser instead
```

### Windows app

```bash
uv run python packaging/build.py   # builds dist/Telos Study.exe and installs it with Start menu and desktop shortcuts
```

One self-extracting exe, installed per user in `%LOCALAPPDATA%/Programs/Telos Study` (no admin rights). On first launch
it downloads the open datasets and builds the library, showing progress on the launch screen. `--no-install` only
builds; `--uninstall` removes the exe and shortcuts and leaves your data alone.

Data lives in `%LOCALAPPDATA%/Telos` on Windows (the platform data dir elsewhere; override with `TELOS_DATA_DIR`):
`library.sqlite` (rebuildable), `user.sqlite` (your notes, highlights, layouts, plans) and `downloads/`.

### Assistant (optional)

The Assistant panel calls Claude with your own Anthropic account. Either:

- install Anthropic's `ant` CLI and run `ant auth login` (or press **Sign in with Anthropic** in the panel), or
- paste an Anthropic API key into the panel; it is stored in the OS keyring, never in the app's files.

Nothing is sent anywhere until you ask the Assistant a question.

### Sync (optional)

Settings → Sync keeps notes, highlights and highlight styles, notebooks, passage lists, reading plans with their
progress, your saved layouts and settings in step across your devices. Imported PDFs, Assistant conversations,
snapshots and the library stay on each device.

- **Turn on sync** on the first device. It shows a sync phrase (`XXXX-XXXX-…`); keep it somewhere safe.
- On each other device choose **Join with a phrase** and enter it.

The phrase is a random 128-bit key, kept in the OS keyring. Everything is encrypted on your device (AES-256-GCM) before
it leaves, so the relay at `telos-sync.ezuma.dev` (a Cloudflare Worker, `sync-worker/`) only stores ciphertext. There are no
accounts: if you lose the phrase, nobody can recover the synced copy, but the data on your devices is unaffected.
Sync runs at launch, every 5 minutes, on close and with **Sync now**. When two devices change the same item, the later
change wins. Before applying changes from another device, Telos copies `user.sqlite` to `user.sqlite.pre-sync-<n>`
(the newest 3 are kept).

## Development

See [`CLAUDE.md`](CLAUDE.md) for the dev workflow, partial library rebuilds and tests (`uv run pytest`).

## Data licences and attribution

| Data | Licence |
|---|---|
| Berean Standard Bible (text and interlinear tables) | Public domain |
| King James Version, World English Bible (eBible.org) | Public domain |
| STEPBible Data: TAHOT, TAGNT, TBESH, TBESG (Tyndale House, Cambridge) | CC BY 4.0 |
| OpenBible.info cross references | CC BY |
| Theographic Bible Metadata (Robert Rouse) | CC BY-SA 4.0 |
| Nave's Topical Bible (Orville J. Nave, 1896; ThML edition from ccel.org) | Public domain |
| Tyndale Open Study Notes (Tyndale House Publishers, via bible.helloao.org) | CC BY-SA 4.0 |
| Matthew Henry, Jamieson-Fausset-Brown, John Gill commentaries (via bible.helloao.org) | Public domain |
| Eusebian canon tables (transcription by Kevin P. Edgecomb) | Public domain |

Each dataset's licence and attribution is also stored in the library and listed in the Library panel. The code is GPL-3.0
(see `LICENSE`).
