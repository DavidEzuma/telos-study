"""Sync: key derivation, encryption, migration, merge, and the full cycle against an in-memory fake server."""
import json
import re
import sqlite3

import pytest
from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient

from telos import notes, sync, userdata
from telos.server import create_app


class FakeServer:
    """The Worker in memory: space -> (version, blob); If-Match / If-None-Match as sync-worker/src/index.js."""

    def __init__(self):
        self.spaces, self.puts, self.before_put = {}, 0, None

    def __call__(self, method, space, token, body=None, headers=None):
        headers = headers or {}
        if method == "GET":
            if space not in self.spaces:
                return 404, None, b""
            ver, blob = self.spaces[space]
            return 200, f'"{ver}"', blob
        if self.before_put:  # another device sneaks in a write
            hook, self.before_put = self.before_put, None
            hook()
        ver = self.spaces.get(space, (None,))[0]
        if ("If-Match" in headers and headers["If-Match"] != f'"{ver}"') or (headers.get("If-None-Match") == "*" and ver):
            return 412, None, b""
        self.puts += 1
        self.spaces[space] = ((ver or 0) + 1, body)
        return 204, f'"{(ver or 0) + 1}"', b""


@pytest.fixture
def server(monkeypatch):
    s = FakeServer()
    monkeypatch.setattr(sync, "_request", s)
    return s


@pytest.fixture
def devices(tmp_path):
    paths = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        p = tmp_path / name / "user.sqlite"
        userdata.init(p)
        paths.append(p)
    return paths


KEY = bytes(range(16))


def db_of(path):
    return userdata.connect(path)


def state(path):
    db = db_of(path)
    try:
        return sync.export(db)
    finally:
        db.close()


def test_phrase_and_derivation():
    p = sync.to_phrase(KEY)
    assert re.fullmatch(r"([A-Z2-7]{4}-){6}[A-Z2-7]{4}", p)
    assert sync.from_phrase(p) == KEY
    assert sync.from_phrase(" " + p.lower().replace("-", " ")) == KEY  # case, spaces and dashes don't matter
    bad = ("B" if p[0] != "B" else "C") + p[1:]
    with pytest.raises(ValueError):
        sync.from_phrase(bad)  # the checksum byte catches a typo
    with pytest.raises(ValueError):
        sync.from_phrase("hello")
    space, token, aes = sync.derive(KEY)
    assert re.fullmatch(r"[0-9a-f]{32}", space) and re.fullmatch(r"[0-9a-f]{64}", token) and len(aes) == 32
    assert sync.derive(KEY) == (space, token, aes)  # deterministic
    assert len({space, token, aes.hex()}) == 3 and space not in token
    other = sync.derive(bytes(16))
    assert other[0] != space and other[1] != token and other[2] != aes


def test_encrypt_roundtrip():
    space, _, aes = sync.derive(KEY)
    obj = {"items": {"notes": {"u": {"body": "Ἐν ἀρχῇ ἦν ὁ λόγος " * 50}}}}
    blob = sync.seal(aes, space, obj)
    assert sync.unseal(aes, space, blob) == obj
    assert b"logos" not in blob and "λόγος".encode() not in blob
    assert sync.seal(aes, space, obj) != blob  # fresh nonce every time
    with pytest.raises(InvalidTag):
        sync.unseal(aes, space, blob[:-1] + bytes([blob[-1] ^ 1]))
    with pytest.raises(InvalidTag):
        sync.unseal(aes, "0" * 32, blob)  # bound to its space
    with pytest.raises(InvalidTag):
        sync.unseal(sync.derive(bytes(16))[2], space, blob)


def test_migration(tmp_path):
    """A pre-sync user.sqlite gets uids (defaults shared, others random), styles timestamps, triggers; idempotent."""
    p = tmp_path / "user.sqlite"
    db = sqlite3.connect(p)
    db.executescript(userdata.SCHEMA)  # the old tables (no sync columns)
    db.executemany("INSERT INTO highlight_styles(name, color, kind, shortcut) VALUES (?,?,?,?)", userdata.DEFAULT_STYLES)
    db.execute("INSERT INTO highlight_styles(name, color) VALUES ('Mine', '#000')")
    db.execute("INSERT INTO notebooks(name) VALUES ('Sermons')")
    db.execute("INSERT INTO notes(title, body) VALUES ('a', 'b'), ('c', 'd')")
    db.execute("INSERT INTO settings VALUES (1, '{\"theme\": \"dark\"}')")
    db.commit()
    db.close()
    userdata.init(p)
    db = db_of(p)
    uids = {r[0]: r[1] for r in db.execute("SELECT name, uid FROM highlight_styles")}
    assert uids["Yellow"] == "default-1" and uids["Bold red text"] == "default-7" and re.fullmatch(r"[0-9a-f]{32}", uids["Mine"])
    note_uids = [r[0] for r in db.execute("SELECT uid FROM notes")]
    assert len(set(note_uids)) == 2 and all(note_uids)
    assert userdata.get_settings(db)["theme"] == "dark"
    db.close()
    userdata.init(p)  # again: nothing changes
    db = db_of(p)
    assert [r[0] for r in db.execute("SELECT uid FROM notes")] == note_uids
    n = notes.create_note(db, {"title": "new"})
    uid = db.execute("SELECT uid FROM notes WHERE id = ?", (n["id"],)).fetchone()[0]
    assert re.fullmatch(r"[0-9a-f]{32}", uid)
    st = notes.update_style(db, 8, {"color": "#111"})
    assert st["updated"] and st["uid"] == uids["Mine"]
    notes.delete_note(db, n["id"])
    assert [tuple(r) for r in db.execute("SELECT tbl, uid FROM tombstones")] == [("notes", uid)]
    userdata.put_settings(db, {"theme": "light"})
    stamps = json.loads(db.execute("SELECT stamps FROM settings").fetchone()[0])
    assert list(stamps) == ["theme"]
    db.close()


def test_new_devices_share_default_styles(devices, server):
    for p in devices:
        sync.cycle(p, KEY)
    sync.cycle(devices[0], KEY)
    db = db_of(devices[0])
    assert db.execute("SELECT count(*) FROM highlight_styles").fetchone()[0] == 7
    db.close()
    assert state(devices[0]) == state(devices[1])


def test_two_devices_converge_with_uid_remapping(devices, server):
    a, b = map(db_of, devices)
    # B has a notebook of its own first, so the same records get different integer ids on each device
    notes.create_notebook(b, {"name": "B only"})
    nb = notes.create_notebook(a, {"name": "Romans"})
    st = notes.create_style(a, {"name": "Purple", "color": "#800080"})
    notes.create_highlight(a, {"ref": "Rom 8:28", "style": st["id"], "notebook": nb["id"]})
    notes.create_note(a, {"title": "Called", "body": "according to his purpose", "notebook": nb["id"],
                          "anchors": [{"ref": "Rom 8:28"}]})
    notes.create_passage_list(a, {"name": "Hope", "items": [{"ref": "Rom 5:5"}]})
    userdata.put_layout(a, "Mine", {"workspace": {"x": 1}})
    userdata.put_settings(a, {"theme": "dark", "recentStyles": [st["id"]]})
    for db in (a, b):
        db.close()
    for p in (devices[0], devices[1], devices[0]):
        sync.cycle(p, KEY)
    assert state(devices[0]) == state(devices[1])
    b = db_of(devices[1])
    nb_b = b.execute("SELECT id FROM notebooks WHERE name = 'Romans'").fetchone()[0]
    st_b = b.execute("SELECT id FROM highlight_styles WHERE name = 'Purple'").fetchone()[0]
    assert (nb_b, st_b) != (nb["id"], st["id"])  # different local ids ...
    hl = notes.list_highlights(b)[0]
    assert (hl["style"], hl["notebook"], hl["display"]) == (st_b, nb_b, "Romans 8:28")  # ... references remapped
    assert notes.list_notes(b)[0]["notebook"] == nb_b
    assert [p["name"] for p in notes.list_passage_lists(b)] == ["Hope"]
    assert userdata.get_layout(b, "Mine")["workspace"] == {"x": 1}
    s = userdata.get_settings(b)
    assert s["theme"] == "dark" and "recentStyles" not in s  # local style ids stay local
    assert len(list(devices[1].parent.glob("user.sqlite.pre-sync-*"))) == 1  # backed up before applying
    b.close()
    puts = server.puts
    for p in devices:
        assert sync.cycle(p, KEY) is False
    assert server.puts == puts  # nothing new: no writes


def test_last_writer_wins_and_tombstones(devices, server):
    a = db_of(devices[0])
    n1 = notes.create_note(a, {"title": "one"})
    n2 = notes.create_note(a, {"title": "two"})
    a.close()
    sync.cycle(devices[0], KEY)
    sync.cycle(devices[1], KEY)
    a, b = map(db_of, devices)
    uid1 = a.execute("SELECT uid FROM notes WHERE id = ?", (n1["id"],)).fetchone()[0]
    uid2 = a.execute("SELECT uid FROM notes WHERE id = ?", (n2["id"],)).fetchone()[0]
    with a:  # both edit note one; B's edit is later
        a.execute("UPDATE notes SET body = 'from A', updated = '2030-01-01T00:00:00+00:00' WHERE uid = ?", (uid1,))
    with b:
        b.execute("UPDATE notes SET body = 'from B', updated = '2030-01-02T00:00:00+00:00' WHERE uid = ?", (uid1,))
    nid2_b = b.execute("SELECT id FROM notes WHERE uid = ?", (uid2,)).fetchone()[0]
    notes.delete_note(b, nid2_b)
    a.close()
    b.close()
    for p in (devices[0], devices[1], devices[0]):
        sync.cycle(p, KEY)
    for p in devices:
        db = db_of(p)
        assert [(n["title"], n["body"]) for n in notes.list_notes(db)] == [("one", "from B")]
        assert db.execute("SELECT count(*) FROM tombstones WHERE uid = ?", (uid2,)).fetchone()[0] == 1
        db.close()
    assert state(devices[0]) == state(devices[1])
    # A deletes note one, but B edits it later: the edit wins and the note comes back on A
    a, b = map(db_of, devices)
    with a:
        a.execute("DELETE FROM notes WHERE uid = ?", (uid1,))
        a.execute("UPDATE tombstones SET deleted = '2030-02-01T00:00:00+00:00' WHERE uid = ?", (uid1,))
    with b:
        b.execute("UPDATE notes SET body = 'kept', updated = '2030-03-01T00:00:00+00:00' WHERE uid = ?", (uid1,))
    a.close()
    b.close()
    for p in (devices[0], devices[1], devices[0]):
        sync.cycle(p, KEY)
    for p in devices:
        db = db_of(p)
        assert [n["body"] for n in notes.list_notes(db)] == ["kept"]
        assert not db.execute("SELECT 1 FROM tombstones WHERE uid = ?", (uid1,)).fetchone()
        db.close()


def test_deleting_a_style_removes_its_highlights_everywhere(devices, server):
    a = db_of(devices[0])
    st = notes.create_style(a, {"name": "Temp", "color": "#123456"})
    notes.create_highlight(a, {"ref": "John 1:1", "style": st["id"]})
    a.close()
    for p in (devices[0], devices[1]):
        sync.cycle(p, KEY)
    b = db_of(devices[1])
    assert len(notes.list_highlights(b)) == 1
    notes.delete_style(b, b.execute("SELECT id FROM highlight_styles WHERE name = 'Temp'").fetchone()[0])
    b.close()
    for p in (devices[1], devices[0], devices[1]):
        sync.cycle(p, KEY)
    for p in devices:
        db = db_of(p)
        assert notes.list_highlights(db) == [] and len(notes.list_styles(db)) == 7
        db.close()
    assert state(devices[0]) == state(devices[1])


def test_conflict_412_retries_the_cycle(devices, server):
    a = db_of(devices[0])
    notes.create_note(a, {"title": "from A"})
    a.close()
    sync.cycle(devices[0], KEY)
    b = db_of(devices[1])
    notes.create_note(b, {"title": "from B"})
    b.close()
    a = db_of(devices[0])
    notes.create_note(a, {"title": "A again"})
    a.close()
    # while A is merging, B syncs first: A's PUT gets 412, so A starts over from B's newer blob
    server.before_put = lambda: sync.cycle(devices[1], KEY)
    sync.cycle(devices[0], KEY)
    assert server.spaces[sync.derive(KEY)[0]][0] == 3  # A, B, then A's retry
    sync.cycle(devices[1], KEY)
    for p in devices:
        db = db_of(p)
        assert sorted(n["title"] for n in notes.list_notes(db)) == ["A again", "from A", "from B"]
        db.close()


def test_412_forever_gives_up(devices, monkeypatch):
    monkeypatch.setattr(sync, "_request", lambda m, *a, **k: (404, None, b"") if m == "GET" else (412, None, b""))
    with pytest.raises(RuntimeError):
        sync.cycle(devices[0], KEY)


def test_backups_keep_newest_three(devices):
    db = db_of(devices[0])
    for _ in range(5):
        sync.backup(db, devices[0])
    db.close()
    assert sorted(p.name for p in devices[0].parent.glob("*.pre-sync-*")) == [
        "user.sqlite.pre-sync-3", "user.sqlite.pre-sync-4", "user.sqlite.pre-sync-5"]


def test_sync_routes(tmp_path, server, monkeypatch):
    store = {}
    monkeypatch.setattr(sync.keyring, "get_password", lambda s, k: store.get((s, k)))
    monkeypatch.setattr(sync.keyring, "set_password", lambda s, k, v: store.__setitem__((s, k), v))
    monkeypatch.setattr(sync.keyring, "delete_password", lambda s, k: store.pop((s, k), None))
    monkeypatch.setattr(sync, "state", {"lastSync": None, "error": None, "running": False})
    H = {"X-Telos-Token": "t"}
    c = TestClient(create_app(tmp_path / "library.sqlite", tmp_path / "user.sqlite", "t"))
    assert c.get("/api/sync", headers=H).json()["on"] is False
    assert c.get("/api/sync/phrase", headers=H).status_code == 404
    assert c.post("/api/sync/join", headers=H, json={"phrase": "nope"}).status_code == 400
    r = c.post("/api/sync/join", headers=H, json={"phrase": sync.to_phrase(KEY)})
    assert r.status_code == 400 and "Nothing is synced" in r.json()["detail"] and not store
    phrase = c.post("/api/sync/enable", headers=H).json()["phrase"]
    assert store == {("telos-study", "sync-key"): phrase}
    assert c.post("/api/sync/enable", headers=H).status_code == 400
    assert c.get("/api/sync/phrase", headers=H).json() == {"phrase": phrase}
    st = c.post("/api/sync/now", headers=H).json()
    assert st["on"] and st["lastSync"] and st["error"] is None
    assert c.delete("/api/sync", headers=H).status_code == 204 and not store
    # a second device joins with the phrase
    c2 = TestClient(create_app(tmp_path / "library.sqlite", tmp_path / "user2.sqlite", "t"))
    st = c2.post("/api/sync/join", headers=H, json={"phrase": phrase.lower()}).json()
    assert st["on"] and store == {("telos-study", "sync-key"): phrase}
