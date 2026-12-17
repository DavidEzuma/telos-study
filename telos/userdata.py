"""User state in user.sqlite: layouts, exit/auto snapshots (newest 10 kept), settings (JSON, merged on write)."""
import json
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS layouts(name TEXT PRIMARY KEY, builtin INTEGER DEFAULT 0, pinned INTEGER DEFAULT 0,
                                   updated TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT);
-- Phase 3. Ref ranges: book + start/end = chapter*1000+verse (refs.span; whole chapter starts at verse 0).
CREATE TABLE IF NOT EXISTS highlight_styles(id INTEGER PRIMARY KEY, name TEXT NOT NULL, color TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'background' CHECK (kind IN ('background', 'underline', 'text')),
    shortcut TEXT, palette TEXT NOT NULL DEFAULT 'Default');
CREATE TABLE IF NOT EXISTS notebooks(id INTEGER PRIMARY KEY, name TEXT NOT NULL, palette TEXT, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS highlights(id INTEGER PRIMARY KEY,
    style INTEGER NOT NULL REFERENCES highlight_styles(id) ON DELETE CASCADE,
    notebook INTEGER REFERENCES notebooks(id) ON DELETE SET NULL, bible TEXT, book INTEGER, start INTEGER, end INTEGER,
    start_word INTEGER, end_word INTEGER, created TEXT, updated TEXT);
CREATE INDEX IF NOT EXISTS highlights_ref ON highlights(book, start);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, title TEXT, body TEXT,
    notebook INTEGER REFERENCES notebooks(id) ON DELETE SET NULL,
    anchors TEXT NOT NULL DEFAULT '[]', created TEXT, updated TEXT);  -- anchors: JSON [[bible|null, book, start, end]]
CREATE TABLE IF NOT EXISTS passage_lists(id INTEGER PRIMARY KEY, name TEXT NOT NULL, items TEXT NOT NULL DEFAULT '[]',
    created TEXT, updated TEXT);  -- items: JSON [{ref, note}]
CREATE TABLE IF NOT EXISTS pdf_books(id INTEGER PRIMARY KEY, title TEXT, path TEXT, pages INTEGER, added TEXT);
CREATE TABLE IF NOT EXISTS pdf_page(book INTEGER, page INTEGER, text TEXT, UNIQUE(book, page));
CREATE VIRTUAL TABLE IF NOT EXISTS pdf_fts USING fts5(text, content='pdf_page', tokenize='unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS ref_index(resource INTEGER, page INTEGER, book INTEGER, chapter INTEGER,
    verse_start INTEGER, verse_end INTEGER, pos INTEGER);  -- pos = character offset of the citation in the page text
CREATE INDEX IF NOT EXISTS ref_index_ref ON ref_index(book, chapter);
-- Phase 4/5. sessions: JSON [{day, date|null, refs: [Ref], done}]; messages: JSON Messages API turns, content blocks
-- stored exactly as the API returned them (replayed unchanged).
CREATE TABLE IF NOT EXISTS reading_plans(id INTEGER PRIMARY KEY, name TEXT NOT NULL, template TEXT, start TEXT,
    days TEXT NOT NULL DEFAULT '[0,1,2,3,4,5,6]', bible TEXT, sessions TEXT NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0, created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS assistant_conversations(id INTEGER PRIMARY KEY, title TEXT, model TEXT,
    messages TEXT NOT NULL DEFAULT '[]', created TEXT, updated TEXT);
-- Sync (telos/sync.py): migrate() adds uid to SYNCED tables, created/updated to highlight_styles, settings.stamps.
CREATE TABLE IF NOT EXISTS tombstones(tbl TEXT, uid TEXT, deleted TEXT, PRIMARY KEY (tbl, uid));
"""
# Synced tables matched across devices by uid (layouts by name). Inserts without a uid get a random one (trigger);
# deletes leave a tombstone (trigger), so every write path is covered.
SYNCED = ("highlight_styles", "notebooks", "highlights", "notes", "passage_lists", "reading_plans")
NOW_SQL = "strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')"  # same text as now()
DEFAULT_STYLES = [("Yellow", "#F4D35E", "background", "1"), ("Green", "#A8D5A2", "background", "2"),
                  ("Blue", "#9CC3E6", "background", "3"), ("Pink", "#F2A7C3", "background", "4"),
                  ("Orange", "#F6B26B", "background", "5"), ("Red underline", "#C0392B", "underline", "6"),
                  ("Bold red text", "#B03A2E", "text", "7")]
# Built-ins are placeholders: workspace null -> the frontend constructs them by name (and may PUT over them).
BUILTINS = ["Single Bible", "Two Bibles side by side", "Bible + Original", "Study (Bible + guide area)",
            "Three columns", "Reading focus", "Research", "Devotional"]
DEFAULT_SETTINGS = {"theme": "system", "railWide": False, "reducedMotion": "system"}
EMPTY_LINKS = {"A": None, "B": None, "C": None}
KEEP_SNAPSHOTS = 10


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path):
    db = sqlite3.connect(path, check_same_thread=False)  # FastAPI may run deps and endpoint on different threads
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def init(path):
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT OR IGNORE INTO layouts(name, builtin, updated, data) VALUES (?, 1, ?, ?)",
                       [(n, now(), json.dumps({"workspace": None, "linkSets": EMPTY_LINKS})) for n in BUILTINS])
        if not db.execute("SELECT 1 FROM highlight_styles").fetchone():
            db.executemany("INSERT INTO highlight_styles(name, color, kind, shortcut) VALUES (?,?,?,?)", DEFAULT_STYLES)
        migrate(db)
    db.close()


def migrate(db):
    """Idempotent sync migration: add missing columns, fill uids of existing rows, create the triggers."""
    add = {**{t: ["uid"] for t in SYNCED}, "highlight_styles": ["uid", "created", "updated"], "settings": ["stamps"]}
    for t, cols in add.items():
        have = {r[1] for r in db.execute(f"PRAGMA table_info({t})")}
        for c in cols:
            if c not in have:
                db.execute(f"ALTER TABLE {t} ADD COLUMN {c} TEXT")
    for t in SYNCED:
        db.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS {t}_uid ON {t}(uid)")
    for i, (name, *_) in enumerate(DEFAULT_STYLES, 1):  # every device's default styles share uids: no duplicates
        db.execute("UPDATE OR IGNORE highlight_styles SET uid = ? WHERE uid IS NULL AND name = ?", (f"default-{i}", name))
    for t in SYNCED:
        db.execute(f"UPDATE {t} SET uid = lower(hex(randomblob(16))) WHERE uid IS NULL")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_uid AFTER INSERT ON {t} WHEN NEW.uid IS NULL BEGIN "
                   f"UPDATE {t} SET uid = lower(hex(randomblob(16))) WHERE rowid = NEW.rowid; END")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_tomb AFTER DELETE ON {t} BEGIN "
                   f"INSERT OR REPLACE INTO tombstones VALUES ('{t}', OLD.uid, {NOW_SQL}); END")
    db.execute(f"CREATE TRIGGER IF NOT EXISTS layouts_tomb AFTER DELETE ON layouts WHEN NOT OLD.builtin BEGIN "
               f"INSERT OR REPLACE INTO tombstones VALUES ('layouts', OLD.name, {NOW_SQL}); END")


def _layout(body):
    """Normalise a layout body; extra keys (thumbnail, ...) are kept."""
    return {**body, "workspace": body.get("workspace"), "linkSets": body.get("linkSets") or EMPTY_LINKS}


def list_layouts(db):
    return [{"name": r["name"], "builtin": bool(r["builtin"]), "pinned": bool(r["pinned"]), "updated": r["updated"]}
            for r in db.execute("SELECT * FROM layouts ORDER BY pinned DESC, builtin DESC, name COLLATE NOCASE")]


def get_layout(db, name):
    r = db.execute("SELECT * FROM layouts WHERE name = ?", (name,)).fetchone()
    return r and {**json.loads(r["data"]), "name": r["name"], "builtin": bool(r["builtin"]),
                  "pinned": bool(r["pinned"])}


def put_layout(db, name, body):
    body = _layout(body)
    pinned = body.pop("pinned", None)
    for k in ("name", "builtin"):
        body.pop(k, None)
    with db:
        db.execute("INSERT INTO layouts(name, pinned, updated, data) VALUES (?, ?, ?, ?) ON CONFLICT(name) DO UPDATE "
                   "SET pinned = coalesce(?, pinned), updated = excluded.updated, data = excluded.data",
                   (name, bool(pinned), now(), json.dumps(body), None if pinned is None else bool(pinned)))
    return get_layout(db, name)


def delete_layout(db, name):
    """True if deleted; False if missing; raises PermissionError for built-ins."""
    r = db.execute("SELECT builtin FROM layouts WHERE name = ?", (name,)).fetchone()
    if r and r["builtin"]:
        raise PermissionError(name)
    with db:
        return db.execute("DELETE FROM layouts WHERE name = ?", (name,)).rowcount > 0


def add_snapshot(db, body):
    created = now()
    with db:
        cur = db.execute("INSERT INTO snapshots(created, data) VALUES (?, ?)", (created, json.dumps(_layout(body))))
        db.execute("DELETE FROM snapshots WHERE id NOT IN (SELECT id FROM snapshots ORDER BY id DESC LIMIT ?)",
                   (KEEP_SNAPSHOTS,))
    return {"id": cur.lastrowid, "created": created}


def list_snapshots(db):
    return [dict(r) for r in db.execute("SELECT id, created FROM snapshots ORDER BY id DESC")]


def get_snapshot(db, sid):
    r = db.execute("SELECT data FROM snapshots WHERE id = ?", (sid,)).fetchone()
    return r and json.loads(r["data"])


def get_settings(db):
    r = db.execute("SELECT data FROM settings WHERE id = 1").fetchone()
    return {**DEFAULT_SETTINGS, **(json.loads(r["data"]) if r else {})}


def put_settings(db, patch):
    """Merge patch over the stored settings; stamps = {key: last written} for sync's per-key last writer wins."""
    merged = {**get_settings(db), **patch}
    r = db.execute("SELECT stamps FROM settings WHERE id = 1").fetchone()
    stamps = {**json.loads(r and r["stamps"] or "{}"), **dict.fromkeys(patch, now())}
    with db:
        db.execute("INSERT OR REPLACE INTO settings(id, data, stamps) VALUES (1, ?, ?)",
                   (json.dumps(merged), json.dumps(stamps)))
    return merged
