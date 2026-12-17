"""Highlight styles, highlights, notes, notebooks and passage lists in user.sqlite.

Anchor (API) = {bible: str | null, ref: Ref | "John 3:16"}; stored as (bible, book, start, end) with
start/end = chapter*1000+verse from refs.span. bible null = canonical anchor, shown in every bible.
Updates (PUT) merge the body over the stored record. Functions raise ValueError on bad input, return None if missing.
"""
import json

from telos.refs import RefError, _validate, format_ref, make_ref, parse_ref, span
from telos.userdata import now


def to_ref(r):
    """Ref dict or reference string -> validated Ref dict."""
    if isinstance(r, str):
        return parse_ref(r)
    try:
        ref = {k: int(r[k]) for k in ("book", "chapter", "verse", "endChapter", "endVerse") if r.get(k) is not None}
        if not 1 <= ref["book"] <= 66:
            raise RefError("Bad book")
        _validate(ref)
        return ref
    except (KeyError, TypeError, AttributeError, ValueError):
        raise RefError(f"Bad ref: {r!r}")


def to_span(a):
    """API anchor (or bare ref) -> (bible, book, start, end)."""
    a = a if isinstance(a, dict) and "ref" in a else {"ref": a}
    b, c, v, ec, ev = span(to_ref(a["ref"]))
    return a.get("bible"), b, c * 1000 + v, ec * 1000 + ev


def from_span(bible, b, s, e):
    ref = make_ref(b, s // 1000, s % 1000, e // 1000, e % 1000)
    return {"bible": bible, "ref": ref, "display": format_ref(ref)}


def _crud(table, cols, fix=lambda body: body):
    """get/list/create/update/delete for a flat table whose API keys equal its columns."""
    def get(db, rid):
        r = db.execute(f"SELECT * FROM {table} WHERE id = ?", (rid,)).fetchone()
        return r and dict(r)

    def create(db, body):
        body = fix({c: body.get(c) for c in cols if c in body})
        if "updated" in body:
            body["created"] = body["updated"]
        with db:
            rid = db.execute(f"INSERT INTO {table}({', '.join(body)}) VALUES ({', '.join('?' * len(body))})",
                             list(body.values())).lastrowid
        return get(db, rid)

    def update(db, rid, body):
        if not get(db, rid):
            return None
        body = fix({c: body[c] for c in cols if c in body})
        if body:
            with db:
                db.execute(f"UPDATE {table} SET {', '.join(f'{c} = ?' for c in body)} WHERE id = ?", [*body.values(), rid])
        return get(db, rid)

    def delete(db, rid):
        with db:
            return db.execute(f"DELETE FROM {table} WHERE id = ?", (rid,)).rowcount > 0
    return get, create, update, delete


get_style, create_style, update_style, delete_style = _crud(  # bad kind / missing name: IntegrityError
    "highlight_styles", ("name", "color", "kind", "shortcut", "palette"), lambda b: {**b, "updated": now()})
get_notebook, create_notebook, update_notebook, delete_notebook = _crud(
    "notebooks", ("name", "palette"), lambda b: {**b, "updated": now()})


def list_styles(db):
    return [dict(r) for r in db.execute("SELECT * FROM highlight_styles ORDER BY palette, id")]


def list_notebooks(db):
    return [dict(r) for r in db.execute("SELECT * FROM notebooks ORDER BY name COLLATE NOCASE")]


# ---------------------------------------------------------------- highlights

def _hl(r):
    return r and {"id": r["id"], "style": r["style"], "notebook": r["notebook"],
                  **from_span(r["bible"], r["book"], r["start"], r["end"]),
                  "startWord": r["start_word"], "endWord": r["end_word"], "color": r["color"], "kind": r["kind"],
                  "created": r["created"], "updated": r["updated"]}


HL = "SELECT h.*, s.color, s.kind FROM highlights h JOIN highlight_styles s ON s.id = h.style"


def get_highlight(db, hid):
    return _hl(db.execute(f"{HL} WHERE h.id = ?", (hid,)).fetchone())


def list_highlights(db, bible=None, book=None, chapter=None):
    """Highlights to paint: optionally one chapter (any overlap) of one bible (canonical anchors always match)."""
    where, args = ["1"], []
    if book:
        where.append("h.book = ?")
        args.append(book)
    if chapter:
        where.append("h.start <= ? AND h.end >= ?")
        args += [chapter * 1000 + 999, chapter * 1000]
    if bible:
        where.append("(h.bible IS NULL OR h.bible = ?)")
        args.append(bible)
    return [_hl(r) for r in db.execute(f"{HL} WHERE {' AND '.join(where)} ORDER BY h.book, h.start, h.id", args)]


def _hl_row(db, body):
    bible, b, s, e = to_span(body)
    style = body.get("style")
    st = style and db.execute("SELECT palette FROM highlight_styles WHERE id = ?", (style,)).fetchone()
    if not st:
        raise ValueError("Unknown highlight style")
    nb = body.get("notebook")
    if nb is None:  # a palette bound to a notebook files its highlights there
        r = db.execute("SELECT id FROM notebooks WHERE palette = ? ORDER BY id LIMIT 1", (st["palette"],)).fetchone()
        nb = r and r["id"]
    return [style, nb, bible, b, s, e, body.get("startWord"), body.get("endWord")]


def create_highlight(db, body):
    with db:
        hid = db.execute("INSERT INTO highlights(style, notebook, bible, book, start, end, start_word, end_word, "
                         "created, updated) VALUES (?,?,?,?,?,?,?,?,?,?)", [*_hl_row(db, body), now(), now()]).lastrowid
    return get_highlight(db, hid)


def update_highlight(db, hid, body):
    old = get_highlight(db, hid)
    if not old:
        return None
    with db:
        db.execute("UPDATE highlights SET style=?, notebook=?, bible=?, book=?, start=?, end=?, start_word=?, end_word=?, "
                   "updated=? WHERE id=?", [*_hl_row(db, {**old, **body}), now(), hid])
    return get_highlight(db, hid)


def delete_highlight(db, hid):
    with db:
        return db.execute("DELETE FROM highlights WHERE id = ?", (hid,)).rowcount > 0


# ---------------------------------------------------------------- notes

def _note(r):
    return r and {"id": r["id"], "title": r["title"], "body": r["body"], "notebook": r["notebook"],
                  "anchors": [from_span(*a) for a in json.loads(r["anchors"])],
                  "created": r["created"], "updated": r["updated"]}


def get_note(db, nid):
    return _note(db.execute("SELECT * FROM notes WHERE id = ?", (nid,)).fetchone())


OVERLAP = ("EXISTS (SELECT 1 FROM json_each(notes.anchors) a WHERE json_extract(a.value, '$[1]') = ? "
           "AND json_extract(a.value, '$[2]') <= ? AND json_extract(a.value, '$[3]') >= ?)")


def list_notes(db, ref=None, notebook=None, q=None, offset=0, limit=None):
    """Newest first; ref = notes with any anchor overlapping it; q = substring of title/body."""
    where, args = ["1"], []
    if ref:
        _, b, s, e = to_span(ref)
        where.append(OVERLAP)
        args += [b, e, s]
    if notebook:
        where.append("notebook = ?")
        args.append(notebook)
    if q:
        where.append("(title LIKE ? OR body LIKE ?)")
        args += [f"%{q}%"] * 2
    sql = f"SELECT * FROM notes WHERE {' AND '.join(where)} ORDER BY updated DESC, id DESC LIMIT ? OFFSET ?"
    return [_note(r) for r in db.execute(sql, [*args, -1 if limit is None else limit, offset])]


def _note_row(body):
    return [body.get("title") or "", body.get("body") or "", body.get("notebook"),
            json.dumps([to_span(a) for a in body.get("anchors") or []])]


def create_note(db, body):
    with db:
        nid = db.execute("INSERT INTO notes(title, body, notebook, anchors, created, updated) VALUES (?,?,?,?,?,?)",
                         [*_note_row(body), now(), now()]).lastrowid
    return get_note(db, nid)


def update_note(db, nid, body):
    old = get_note(db, nid)
    if not old:
        return None
    with db:
        db.execute("UPDATE notes SET title=?, body=?, notebook=?, anchors=?, updated=? WHERE id=?",
                   [*_note_row({**old, **body}), now(), nid])
    return get_note(db, nid)


def delete_note(db, nid):
    with db:
        return db.execute("DELETE FROM notes WHERE id = ?", (nid,)).rowcount > 0


# ---------------------------------------------------------------- passage lists

def _plist(r):
    return r and {**dict(r), "items": json.loads(r["items"])}


def _items(items):
    """[{ref, note?}] -> stored [{ref (validated dict), display, note}]."""
    out = []
    for it in items or []:
        ref = to_ref(it.get("ref") if isinstance(it, dict) else it)
        out.append({"ref": ref, "display": format_ref(ref), "note": (it.get("note") if isinstance(it, dict) else "") or ""})
    return json.dumps(out)


def list_passage_lists(db):
    return [{"id": r["id"], "name": r["name"], "count": r["n"], "updated": r["updated"]} for r in db.execute(
        "SELECT id, name, json_array_length(items) n, updated FROM passage_lists ORDER BY name COLLATE NOCASE")]


def get_passage_list(db, pid):
    return _plist(db.execute("SELECT * FROM passage_lists WHERE id = ?", (pid,)).fetchone())


def create_passage_list(db, body):
    if not body.get("name"):
        raise ValueError("name required")
    with db:
        pid = db.execute("INSERT INTO passage_lists(name, items, created, updated) VALUES (?,?,?,?)",
                         (body["name"], _items(body.get("items")), now(), now())).lastrowid
    return get_passage_list(db, pid)


def update_passage_list(db, pid, body):
    old = get_passage_list(db, pid)
    if not old:
        return None
    body = {**old, **body}
    with db:
        db.execute("UPDATE passage_lists SET name=?, items=?, updated=? WHERE id=?",
                   (body["name"], _items(body["items"]), now(), pid))
    return get_passage_list(db, pid)


def delete_passage_list(db, pid):
    with db:
        return db.execute("DELETE FROM passage_lists WHERE id = ?", (pid,)).rowcount > 0
