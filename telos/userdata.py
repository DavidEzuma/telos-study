"""User state in user.sqlite: layouts, exit/auto snapshots (newest 10 kept), settings (JSON, merged on write)."""
import json
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS layouts(name TEXT PRIMARY KEY, builtin INTEGER DEFAULT 0, pinned INTEGER DEFAULT 0,
                                   updated TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT);
"""
# Built-ins are placeholders: workspace null -> the frontend constructs them by name (and may PUT over them).
BUILTINS = ["Single Bible", "Two Bibles side by side", "Bible + Original", "Study (Bible + guide area)",
            "Three columns", "Reading focus"]
DEFAULT_SETTINGS = {"theme": "system", "railWide": False, "reducedMotion": "system"}
EMPTY_LINKS = {"A": None, "B": None, "C": None}
KEEP_SNAPSHOTS = 10


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path):
    db = sqlite3.connect(path, check_same_thread=False)  # FastAPI may run deps and endpoint on different threads
    db.row_factory = sqlite3.Row
    return db


def init(path):
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT OR IGNORE INTO layouts(name, builtin, updated, data) VALUES (?, 1, ?, ?)",
                       [(n, now(), json.dumps({"workspace": None, "linkSets": EMPTY_LINKS})) for n in BUILTINS])
    db.close()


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
    merged = {**get_settings(db), **patch}
    with db:
        db.execute("INSERT OR REPLACE INTO settings VALUES (1, ?)", (json.dumps(merged),))
    return merged
