# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the App

```bash
# GUI mode (Qt desktop app)
python uniquebible/uba.py gui

# Terminal/CLI mode
python uniquebible/uba.py terminal

# HTTP server mode (web browser interface)
python uniquebible/uba.py http-server

# API server mode (REST API)
python uniquebible/uba.py api-server
```

`uba.py` is the top-level launcher. It delegates to `uniquebible/main.py`, which reads `config.runMode` and branches accordingly. On Windows, `uba.py` spawns `main.py` as a subprocess; on other platforms it execs it inline for CLI modes.

## Tests

```bash
pytest                          # run all tests (tests/ directory)
pytest tests/test_uba.py        # run a single test file
```

The test suite is currently minimal — `tests/test_uba.py` is a stub. Functional tests live in `uniquebible/testing/` and are run manually, not via pytest.

## Installing Dependencies

```bash
pip install -r uniquebible/requirements.txt
```

Key runtime dependencies: `pyside6` (Qt GUI), `apsw` (SQLite), `prompt_toolkit` (terminal UI), `requests`, `gdown`, `openai`, `mistralai`, `groq`.

---

## Architecture

### Global Config (`uniquebible/config.py`)

`config.py` is **always empty** — it is a blank module used as a global namespace. All config attributes are set dynamically at runtime by `ConfigUtil.setup()` and various modules via `config.<attr> = value`. Never write persistent values directly into `config.py`; user config is backed up to `~/UniqueBible/config.py.bk`.

The user's runtime data (notes, macros, marvelData databases, audio, webstorage) lives in `~/UniqueBible/`, not in the package directory. On first run, `uniquebible/__init__.py` copies skeleton directories there.

### Entry Point → Run Mode Dispatch

```
uba.py          # parses sys.argv[1] as runMode, delegates to main.py
  └── main.py   # reads config.runMode, sets config.noQt / config.enableCli
        ├── GUI mode    → gui/MainWindow.py
        ├── Terminal    → terminal_mode/TerminalMode.py
        ├── HTTP server → network/HttpServer.py
        └── API server  → network/ApiServer.py
```

### Qt GUI Layer (`uniquebible/gui/`)

- **`MainWindow.py`** — top-level `QMainWindow`. Hosts the toolbar, menus, and `CentralWidget`. Also the hub for signal/slot wiring across all panels.
- **`CentralWidget.py`** — manages the three-pane splitter layout: Main panel, Study panel, Instant panel.
- **`WebEngineView.py`** — custom `QWebEngineView` that renders all Bible HTML content. **This is the Python/JS bridge**: the frontend communicates back to Python by setting `document.title` to a command string (e.g. `"John 3:16"`, `"CHAT:::query"`, `"_note:::..."`) which `WebEnginePage.titleChanged` intercepts and routes to `TextCommandParser`.
- **`Styles.py`** — generates Qt stylesheets from `config` color values. Qt chrome theming lives here; Bible content theming lives in CSS.

### Command Dispatcher (`uniquebible/util/TextCommandParser.py`)

The central "brain" — 2782 lines. Every text command typed in the command bar or triggered by a link in the web view is routed here. It parses the command string, queries the appropriate database(s), calls `HtmlGeneratorMixin` to build HTML, and returns the result to the calling panel.

### HTML Generation (`uniquebible/util/HtmlGeneratorMixin.py`)

1241 lines. Mixed into the main application object. Generates all Bible content HTML (verses, commentaries, dictionaries, cross-references, etc.) that gets injected into `WebEngineView`.

### Database Layer (`uniquebible/db/`)

All databases are SQLite, accessed via `apsw`. Key classes:
- `BibleSqlite` / `BiblesSqlite` — Bible text queries
- `ToolsSqlite` — commentaries, dictionaries, encyclopedias, cross-references
- `NoteSqlite` / `NotesSqlite` — user notes
- `HighlightSqlite` — verse highlights

### Plugin System (`~/UniqueBible/plugins/`)

Plugins live in the **user directory**, not the package. Categories and their execution points:
- `startup/` — executed once at app launch
- `menu/` — appear as menu items; executed on demand
- `event/` — executed on timer events (e.g. `onTimerUpdate.py`)
- `shutdown/` — executed on app close
- `context/` — right-click context menu actions
- `text_editor/` — text editor actions

Each plugin is a plain `.py` file that runs in the app's namespace (has access to `config` and the main window object).

---

## Frontend Design

### CSS Themes

Bible content styling (fonts, colors, Hebrew/Greek markup, verse numbers, annotations) is in:
- `uniquebible/htmlResources/css/default.css` — light theme (524 lines)
- `uniquebible/htmlResources/css/dark.css` — dark theme (207 lines, mirrors default with inverted palette)
- `uniquebible/htmlResources/css/http_server.css` — HTTP server web interface
- `uniquebible/htmlResources/css/Terminal.css` / `Terminal_dark.css` — terminal UI

Qt widget chrome (toolbars, menus, dialogs) is styled separately via `gui/Styles.py`.

### JavaScript

- `uniquebible/htmlResources/js/unique.js` (2483 lines) — core GUI frontend: Bible navigation, link handling, annotation tooltips, audio playback, Hebrew/Greek popups. Communicates to Python exclusively via `document.title = "COMMAND:::args"`.
- `uniquebible/htmlResources/js/http_server.js` (1131 lines) — HTTP server web interface frontend.
- `uniquebible/htmlResources/js/ubaCommands.js` (1014 lines) — command definitions exposed to the web interface.

### Python → Browser Flow

Python generates HTML via `HtmlGeneratorMixin`, then calls `WebEngineView.setHtml()` or `page().runJavaScript()` to update the view. There is no template engine — HTML is assembled by string concatenation in Python.

---

## Planned Work (Future Sessions)

### 1. Remove AI Features

The AI layer is spread across these locations — remove in this order to avoid broken imports:

1. **`uniquebible/__init__.py`** — contains `getChatResponse()`, `isLLMReady()`, `chatContent()`, `getAiFeatureDisclaimer()` and all LLM client imports (`openai`, `mistralai`, `groq`). This is the primary removal target.
2. **`uniquebible/llama_index/`** — LlamaIndex RAG index data and `LlamaIndexer.py`. Safe to delete entirely.
3. **`uniquebible/plugins/chatGPT/`** (in `~/UniqueBible/plugins/`) — AI chat plugin.
4. **`uniquebible/plugins/startup/googleTranslation.py`** — calls Google Translate API.
5. **`uniquebible/gui/WorkerThread.py`** — contains `ChatGPTResponse` Qt worker thread class. Remove that class; keep `Worker` and `WorkerSignals` which are used for non-AI background tasks.
6. **`unique.js`** — `bibleChat()` function and `CHAT:::` command handling.
7. **`uniquebible/requirements.txt`** — remove `openai`, `mistralai`, `groq`, `llama-index*` entries.
8. **`config` attributes** — search for `config.openaiApi_key`, `config.groqApi_key`, `config.mistralApi_key`, `config.azureApi_key`, `config.grokApi_key`, `config.googleaiApi_key`, `config.llm_backend`, `config.llm_backends`, `config.chatMessages` throughout the codebase.

After removal, grep for `getChatResponse`, `isLLMReady`, `chatContent`, `llm_backend`, `LlamaIndexer` to confirm all call sites are cleaned up.

### 2. Frontend Design Improvements

Start with `uniquebible/htmlResources/css/default.css` and `dark.css` for Bible content presentation. The CSS uses custom classes for linguistic markup (`.interlinear`, `.hl1`–`.hl5` for highlights, `.exlbl` for map labels). Qt chrome changes go through `gui/Styles.py` — modify the color variables sourced from `config` to affect the widget appearance.

To trace how any piece of content is rendered: find the command in `TextCommandParser.py`, follow it to the `HtmlGeneratorMixin` method that builds the HTML, then find the CSS class applied to that content in `default.css`.
