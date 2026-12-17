"""End-to-end-encrypted device sync of user state through a Cloudflare Worker (sync-worker/, https://telos-sync.ezuma.dev).

A random 128-bit key, shown to the user as a phrase, lives in the OS keyring. HKDF derives from it the space id (the
server's storage key), an auth token (the server keeps only its SHA-256) and an AES-256-GCM key: the server only ever
sees ciphertext. One cycle: GET the blob, decrypt, merge into user.sqlite, export, PUT with If-Match; a 412 (another
device wrote first) restarts the cycle. Merge: last writer wins per item by `updated` (ties: larger JSON, so every
device picks the same row), deletions travel as tombstones, rows match by uid (layouts by name, settings per key) and
references (highlight -> style/notebook, note -> notebook) are remapped from uids to local ids.
Not synced: imported PDFs, Assistant conversations, snapshots, built-in layouts, settings in LOCAL_SETTINGS.
"""
import base64
import hashlib
import json
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

import keyring
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from telos import userdata

SERVICE, KEY_NAME = "telos-study", "sync-key"
URL = "https://telos-sync.ezuma.dev"
INTERVAL, TIMEOUT, RETRIES, KEEP_BACKUPS = 300, 20, 5, 3
# Synced tables, parents first: {column: referenced table}. Rows travel without their local integer ids.
TABLES = {"highlight_styles": {}, "notebooks": {}, "highlights": {"style": "highlight_styles", "notebook": "notebooks"},
          "notes": {"notebook": "notebooks"}, "passage_lists": {}, "reading_plans": {}, "layouts": {}}
LOCAL_SETTINGS = {"recentStyles"}  # local highlight style ids
state = {"lastSync": None, "error": None, "running": False}
_lock = threading.Lock()


# ---------------------------------------------------------------- key, phrase, encryption

def to_phrase(key):
    """16-byte key -> 'XXXX-XXXX-...' (base32 of key + 1 checksum byte, 7 groups of 4)."""
    s = base64.b32encode(key + hashlib.sha256(key).digest()[:1]).decode().rstrip("=")
    return "-".join(s[i:i + 4] for i in range(0, len(s), 4))


def from_phrase(text):
    s = "".join(c for c in str(text or "").upper() if c.isalnum())
    try:
        raw = base64.b32decode(s + "=" * (-len(s) % 8))
    except ValueError:
        raw = b""
    if len(raw) != 17 or hashlib.sha256(raw[:16]).digest()[:1] != raw[16:]:
        raise ValueError("That sync phrase is not valid. Check it for typos.")
    return raw[:16]


def derive(key):
    """key -> (space id: 32 hex chars, auth token: 64 hex chars, AES-256 key)."""
    def d(info, n):
        return HKDF(hashes.SHA256(), n, None, b"telos-sync " + info).derive(key)
    return d(b"space", 16).hex(), d(b"auth", 32).hex(), d(b"aes", 32)


def seal(aes, space, obj):
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(aes).encrypt(nonce, zlib.compress(json.dumps(obj).encode()), space.encode())


def unseal(aes, space, blob):
    return json.loads(zlib.decompress(AESGCM(aes).decrypt(blob[:12], blob[12:], space.encode())))


# ---------------------------------------------------------------- export / merge

def _key(t):
    return "name" if t == "layouts" else "uid"


def export(db):
    """user.sqlite -> {items: {table: {uid: row}}, tombstones: {table: {uid: deleted}}}; references as uids."""
    items = {}
    for t, refs in TABLES.items():
        uids = {c: {i: u for i, u in db.execute(f"SELECT id, uid FROM {p}")} for c, p in refs.items()}
        out = items[t] = {}
        for r in db.execute(f"SELECT * FROM {t}" + (" WHERE NOT builtin" if t == "layouts" else "")):
            row = {k: r[k] for k in r.keys() if k not in ("id", _key(t), "builtin")}
            out[r[_key(t)]] = {**row, **{c: m.get(row[c]) for c, m in uids.items()}}
    r = db.execute("SELECT data, stamps FROM settings WHERE id = 1").fetchone()
    stamps = json.loads(r and r["stamps"] or "{}")
    items["settings"] = {k: {"value": v, "updated": stamps.get(k)} for k, v in json.loads(r["data"] if r else "{}").items()
                         if k not in LOCAL_SETTINGS}
    tombs = {}
    for t, u, d in db.execute("SELECT tbl, uid, deleted FROM tombstones"):
        tombs.setdefault(t, {})[u] = d
    return {"v": 1, "items": items, "tombstones": tombs}


def _wins(a, b):
    """Does row a beat row b (None = absent)? Newer `updated` wins; a tie goes to the larger JSON."""
    def k(r):
        return r.get("updated") or "", json.dumps(r, sort_keys=True)
    return b is None or k(a) > k(b)


def merge(db, remote):
    """Apply a remote export to db without committing; returns the number of rows changed."""
    before, local = db.total_changes, export(db)
    for t, refs in TABLES.items():
        mine, dead = local["items"][t], local["tombstones"].get(t, {})
        for uid, row in remote["items"].get(t, {}).items():
            if not _wins(row, mine.get(uid)) or (uid not in mine and dead.get(uid, "") >= (row.get("updated") or "")):
                continue
            row = {**row}
            for c, p in refs.items():  # uid -> local id; a missing parent leaves null
                hit = row[c] and db.execute(f"SELECT id FROM {p} WHERE uid = ?", (row[c],)).fetchone()
                row[c] = hit and hit[0]
            if t == "highlights" and not row["style"]:
                continue
            cols = [*row, _key(t)]
            db.execute(f"INSERT INTO {t}({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))}) ON CONFLICT"
                       f"({_key(t)}) DO UPDATE SET {', '.join(f'{c} = excluded.{c}' for c in row)}", [*row.values(), uid])
            if uid in dead:
                db.execute("DELETE FROM tombstones WHERE tbl = ? AND uid = ?", (t, uid))
        for uid, ts in remote["tombstones"].get(t, {}).items():
            if uid in mine and (mine[uid].get("updated") or "") > ts:
                continue  # edited here after the other device deleted it: keep (its export resurrects it there)
            if uid in mine:
                db.execute(f"DELETE FROM {t} WHERE {_key(t)} = ?", (uid,))
            if dead.get(uid, "") < ts or uid in mine:
                db.execute("INSERT OR REPLACE INTO tombstones VALUES (?, ?, ?)", (t, uid, max(ts, dead.get(uid, ""))))
    win = {k: v for k, v in remote["items"].get("settings", {}).items()
           if k not in LOCAL_SETTINGS and _wins(v, local["items"]["settings"].get(k))}
    if win:
        r = db.execute("SELECT data, stamps FROM settings WHERE id = 1").fetchone()
        data, stamps = json.loads(r["data"] if r else "{}"), json.loads(r and r["stamps"] or "{}")
        data.update({k: v["value"] for k, v in win.items()})
        stamps.update({k: v["updated"] for k, v in win.items()})
        db.execute("INSERT OR REPLACE INTO settings(id, data, stamps) VALUES (1, ?, ?)", (json.dumps(data), json.dumps(stamps)))
    return db.total_changes - before


def backup(db, path):
    """Copy user.sqlite to user.sqlite.pre-sync-<n>, keeping the newest KEEP_BACKUPS."""
    path = Path(path)
    nums = sorted(int(n) for p in path.parent.glob(f"{path.name}.pre-sync-*") if (n := p.name.rsplit("-", 1)[1]).isdigit())
    dst = sqlite3.connect(path.parent / f"{path.name}.pre-sync-{(nums[-1] if nums else 0) + 1}")
    db.backup(dst)
    dst.close()
    for n in nums[:max(0, len(nums) + 1 - KEEP_BACKUPS)]:
        (path.parent / f"{path.name}.pre-sync-{n}").unlink(missing_ok=True)


def apply(db, path, remote):
    """Merge remote into db, backing user.sqlite up first if anything changes (found by a rolled-back dry run)."""
    changed = merge(db, remote)
    db.rollback()
    if changed:
        backup(db, path)
        merge(db, remote)
        db.commit()
    return bool(changed)


# ---------------------------------------------------------------- server

def _request(method, space, token, body=None, headers=None):
    """-> (status, etag, body). 404/412 are returned; other HTTP errors raise RuntimeError."""
    req = urllib.request.Request(f"{URL}/space/{space}", body, method=method, headers={
        "Authorization": f"Bearer {token}", "User-Agent": "TelosStudy", "Content-Type": "application/octet-stream",
        **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.headers.get("ETag"), r.read()
    except urllib.error.HTTPError as e:
        if e.code in (404, 412):
            return e.code, None, b""
        raise RuntimeError(f"Sync server error {e.code}")


def cycle(path, key, must_exist=False):
    """One sync of user.sqlite at path; True if local data changed. ValueError if must_exist and nothing is synced."""
    space, token, aes = derive(key)
    changed = False
    for _ in range(RETRIES):
        status, etag, blob = _request("GET", space, token)
        if status == 404 and must_exist:
            raise ValueError("Nothing is synced with that phrase yet. Turn on sync on your other device first.")
        remote = unseal(aes, space, blob) if status == 200 else None
        db = userdata.connect(path)
        try:
            changed |= bool(remote) and apply(db, path, remote)
            mine = export(db)
        finally:
            db.close()
        if mine == remote:
            return changed
        status, _, _ = _request("PUT", space, token, seal(aes, space, mine),
                                {"If-Match": etag} if etag else {"If-None-Match": "*"})
        if status != 412:
            return changed
    raise RuntimeError("Another device kept syncing at the same time. Try again.")


# ---------------------------------------------------------------- app: keyring, status, schedule

def phrase():
    try:
        return keyring.get_password(SERVICE, KEY_NAME)
    except keyring.errors.KeyringError:
        return None


def status():
    return {"on": bool(phrase()), **state}


def run(path):
    """Sync if sync is on; records the outcome in `state` and never raises. -> status + {changed}."""
    p, changed = phrase(), False
    if p:
        with _lock:
            state["running"] = True
            try:
                changed = cycle(path, from_phrase(p))
                state.update(lastSync=userdata.now(), error=None)
            except Exception as e:  # messages never include the key or phrase
                state["error"] = str(e) or type(e).__name__
            finally:
                state["running"] = False
    return {**status(), "changed": changed}


def enable(path):
    """Create a key, keep it in the keyring, start a first sync in the background; -> the phrase."""
    if phrase():
        raise ValueError("Sync is already on")
    p = to_phrase(secrets.token_bytes(16))
    keyring.set_password(SERVICE, KEY_NAME, p)
    threading.Thread(target=run, args=(path,), daemon=True).start()
    return p


def join(path, text):
    """Sync with an existing space; the key is kept only once that worked. Raises ValueError / OSError / RuntimeError."""
    key = from_phrase(text)
    with _lock:
        changed = cycle(path, key, must_exist=True)
        keyring.set_password(SERVICE, KEY_NAME, to_phrase(key))
        state.update(lastSync=userdata.now(), error=None)
    return {**status(), "changed": changed}


def disable():
    """Forget the key on this device (local data and the synced copy stay)."""
    try:
        keyring.delete_password(SERVICE, KEY_NAME)
    except keyring.errors.PasswordDeleteError:
        pass
    state.update(lastSync=None, error=None)


def loop(path):
    """Background thread: sync at launch, then every INTERVAL seconds."""
    while True:
        run(path)
        time.sleep(INTERVAL)


def final(path, seconds=10):
    """One last sync on close, given at most `seconds`."""
    if phrase():
        t = threading.Thread(target=run, args=(path,), daemon=True)
        t.start()
        t.join(seconds)
