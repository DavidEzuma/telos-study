"""Factbook: one report per entity key; sections filtered by lens like the Logos client does.

Keys: person:<slug>, place:<slug>, event:<Theographic record id>, lemma:<Strong's>, book:<1-66>, topic:<slug> (Nave's).
person/place/event also accept a record id or a plain name ('person:Paul' -> the Paul with the most verses); topic a
plain name ('topic:Faith').
Lenses: a section lists the lenses it belongs to (None = every lens). A lens survives with >= 2 non-empty sections;
the lens bar is the surviving list (the client hides it when it has one entry).
Paging: first page 5 items, More pages of 50 (GET .../section/{id}?offset=5&limit=50), guides' limit+2 rule.
"""
import json
import re

from telos import guides, library, notes, pdfs, search
from telos.books import book
from telos.guides import page
from telos.refs import RefError, book_matches, find_book, format_ref, make_ref

FIRST, MORE = 5, 50
LENSES = ("biblical", "library")
SECTIONS = {}  # id -> {id, title, kinds, lenses, run(db, e, offset, limit)}
EMPTY = guides.EMPTY
MAX_SUGGEST = 12


def section(sid, title, kinds, lenses=("biblical",)):
    def deco(fn):
        SECTIONS[sid] = {"id": sid, "title": title, "kinds": kinds, "lenses": lenses, "run": fn}
        return fn
    return deco


# ---------------------------------------------------------------- keys

def _ids(v):
    return [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, str) and x.startswith("rec")]


def _card(r):
    return {"key": f"{r['kind']}:{r['slug'] or r['id']}", "kind": r["kind"], "name": r["name"],
            "verseCount": r["verse_count"]}


def _topic_card(r):
    return {"key": f"topic:{r['slug']}", "kind": "topic", "name": r["name"], "verseCount": r["ref_count"]}


def cards(db, ids):
    """Entity cards for Theographic record ids, in the given order."""
    ids = _ids(ids)
    rows = {r["id"]: r for r in db.execute("SELECT * FROM entities WHERE id IN (SELECT value FROM json_each(?))",
                                           (json.dumps(ids),))}
    return [_card(rows[i]) for i in dict.fromkeys(ids) if i in rows]


def aliases(db, name, *vals):
    """Alias names from comma-separated strings and Theographic record ids (-> entity names), without the entity's
    own name or duplicates."""
    out = []
    for v in vals:
        for x in v if isinstance(v, list) else [v]:
            out += ([c["name"] for c in cards(db, x)] if _ids(x) else
                    [a.strip() for a in x.split(",")] if isinstance(x, str) else [])
    return [a for a in dict.fromkeys(out) if a and a != name]


def resolve(db, key):
    """Key -> entity dict {key, kind, name, ...}. KeyError if unknown."""
    kind, _, val = (key or "").partition(":")
    val = val.strip()
    if kind in ("person", "place", "event") and library.has(db, "entities"):
        r = (db.execute("SELECT * FROM entities WHERE kind=? AND (slug=? OR id=?)", (kind, val, val)).fetchone()
             or db.execute("SELECT * FROM entities WHERE kind=? AND name=? COLLATE NOCASE ORDER BY verse_count DESC",
                           (kind, val)).fetchone())
        if r:
            return {**_card(r), "id": r["id"], "data": json.loads(r["data"])}
    elif kind == "lemma":
        lex = library.has(db, "lexicon") and library.lexicon(db, val)
        if lex:
            return {"key": f"lemma:{lex['strongs']}", "kind": "lemma", "name": lex["lemma"], "lexicon": lex}
    elif kind == "topic" and library.has(db, "topics"):
        r = db.execute("SELECT * FROM topics WHERE slug=? OR name=? COLLATE NOCASE", (val, val)).fetchone()
        if r:
            return {**_topic_card(r), "id": r["id"], "data": json.loads(r["data"])}
    elif kind == "book":
        try:
            b = book(int(val)) if val.isdigit() and 1 <= int(val) <= 66 else book(find_book(val))
            return {"key": f"book:{b.num}", "kind": "book", "name": b.name, "num": b.num}
        except RefError:
            pass
    raise KeyError(key)


def _year(s):
    m = re.match(r"\s*(-?)0*(\d+)", str(s or ""))
    return m and (f"{m[2]} BC" if m[1] else f"AD {m[2]}")


def _detail(db, r):
    d = json.loads(r["data"])
    n = f"{r['verse_count']} verse{'s' * (r['verse_count'] != 1)}"
    if r["kind"] == "person":
        rel = {"Male": "son", "Female": "daughter"}.get(d.get("gender"), "child")
        parents = [c["name"] for c in cards(db, _ids(d.get("father")) + _ids(d.get("mother")))]
        parts = [f"{rel} of {' and '.join(parents)}" if parents else d.get("gender"),
                 d.get("alsoCalled") and f"also called {d['alsoCalled'].replace(',', ', ')}"]
    elif r["kind"] == "place":
        parts = [d.get("featureType") or "Place"]
    else:
        parts = ["Event", _year(d.get("startDate"))]
    return " · ".join(p for p in [*parts, n] if p)


def suggest(db, q):
    """Disambiguation list: people/places/events by name (exact first, then most verses), up to 4 topics (same
    order, by references), books, lemmas."""
    q = library.nfc(q.strip())
    if not q:
        return []
    out, like = [], (f"{q}%", f"% {q}%", q)
    topics = [{**_topic_card(r), "detail": f"Topic (Nave's) · {r['ref_count']:,} reference{'s' * (r['ref_count'] != 1)}"}
              for r in db.execute("SELECT * FROM topics WHERE name LIKE ? OR name LIKE ? ORDER BY name = ? "
                                  "COLLATE NOCASE DESC, ref_count DESC LIMIT 4", like)] if library.has(db, "topics") else []
    if library.has(db, "entities"):
        for r in db.execute("SELECT * FROM entities WHERE verse_count > 0 AND (name LIKE ? OR name LIKE ?) "
                            "ORDER BY name = ? COLLATE NOCASE DESC, verse_count DESC LIMIT ?",
                            (*like, MAX_SUGGEST - len(topics))):
            out.append({**_card(r), "detail": _detail(db, r)})
    out = sorted(out + topics, key=lambda s: s["name"].lower() != q.lower())  # exact names of any kind first
    out += [{"key": f"book:{b.num}", "kind": "book", "name": b.name, "detail": f"Book of the Bible · {b.chapters} "
             f"chapter{'s' * (b.chapters > 1)}"} for b in book_matches(q)[:3]]
    if library.has(db, "lexicon"):
        lex = ([library.lexicon(db, q)] if re.fullmatch(r"[HGhg]\d{1,4}[A-Za-z]?", q) else
               [dict(r) for r in db.execute("SELECT * FROM lexicon WHERE lemma = ? OR translit = ? COLLATE NOCASE "
                                            "OR gloss = ? COLLATE NOCASE ORDER BY strongs LIMIT 4", (q, q, q))])
        out += [{"key": f"lemma:{x['strongs']}", "kind": "lemma", "name": x["lemma"],
                 "detail": f"{x['strongs']} · {x['translit']} · {x['gloss']}"} for x in lex if x]
    return out[:MAX_SUGGEST]


# ---------------------------------------------------------------- report

def report(db, key, lens=None):
    """Entity header + the sections of the chosen lens, each with its first page. KeyError: unknown key."""
    e = resolve(db, key)
    secs = []
    for s in SECTIONS.values():
        if e["kind"] in s["kinds"]:
            p = run_section(db, e, s["id"], 0, FIRST)
            if p["items"]:
                secs.append((s, p))
    lenses = [ln for ln in LENSES if sum(1 for s, _ in secs if s["lenses"] is None or ln in s["lenses"]) >= 2]
    lens = lens if lens in lenses else (lenses[0] if lenses else LENSES[0])
    return {"key": e["key"], "kind": e["kind"], "name": e["name"], "lens": lens, "lenses": lenses,
            "sections": [p for s, p in secs if s["lenses"] is None or lens in s["lenses"]]}


def run_section(db, e, sid, offset=0, limit=MORE):
    """One page of one section; e = key string or resolved entity. KeyError: unknown key/section."""
    e = resolve(db, e) if isinstance(e, str) else e
    s = SECTIONS[sid]
    if e["kind"] not in s["kinds"]:
        raise KeyError(sid)
    return {"id": sid, "title": s["title"], "offset": offset, "limit": limit, **s["run"](db, e, offset, limit)}


def _verse_items(db, rows):
    return [{"ref": (ref := make_ref(b, c, v)), "display": format_ref(ref), "text": guides._bsb(db, b, c, v)}
            for b, c, v in rows]


def _plain(t):
    if isinstance(t, list):
        t = "\n\n".join(t)
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t or "").strip(" =")


@section("summary", "Summary", ("person", "place", "event", "lemma", "book", "topic"), None)
def summary(db, e, offset, limit):
    """One item of facts about the entity (shown in every lens)."""
    if e["kind"] == "topic":
        return page([{"headings": sum(1 for s in e["data"] if s["title"]), "references": e["verseCount"],
                      "source": "Nave's Topical Bible"}], offset, limit)
    if e["kind"] == "lemma":
        lex = e["lexicon"]
        return page([{**lex, "excerpt": guides._plain(lex["definition"], 1000)}], offset, limit)
    if e["kind"] == "book":
        b = book(e["num"])
        return page([{"name": b.name, "osis": b.osis, "testament": "Old" if b.num <= 39 else "New",
                      "chapters": b.chapters, "verses": sum(b.verses)}], offset, limit)
    d = e["data"]
    one = lambda f: (cards(db, d.get(f)) or [None])[0]
    item = {"description": _plain(d.get("dictionaryText") or d.get("dictText")), "verseCount": e["verseCount"]}
    if e["kind"] == "person":
        item |= {"gender": d.get("gender"), "aliases": aliases(db, e["name"], d.get("alsoCalled")),
                 "birthYear": _year(d.get("birthYear")), "deathYear": _year(d.get("deathYear")),
                 "birthPlace": one("birthPlace"), "deathPlace": one("deathPlace")}
    elif e["kind"] == "place":
        lat, lon = d.get("latitude"), d.get("longitude")
        item |= {"featureType": d.get("featureType"),
                 "aliases": aliases(db, e["name"], d.get("aliases"), d.get("otherNames")),
                 "latitude": float(lat) if lat else None, "longitude": float(lon) if lon else None,
                 "partOf": cards(db, d.get("partOf"))}
    else:
        item |= {"date": _year(d.get("startDate")), "startDate": d.get("startDate"), "duration": d.get("duration"),
                 "partOf": cards(db, d.get("partOf")), "predecessor": cards(db, d.get("predecessor"))}
    return page([item], offset, limit)


ENTITY = ("person", "place", "event")


@section("keyverses", "Key Verses", ("person", "place"))
def keyverses(db, e, offset, limit):
    """Verses naming the entity, most cross-referenced (OpenBible votes) first."""
    rows = db.execute("SELECT book, chapter, verse FROM entity_verses ev WHERE entity = ? ORDER BY (SELECT "
                      "coalesce(sum(votes), 0) FROM xrefs x WHERE x.book = ev.book AND x.chapter = ev.chapter "
                      "AND x.verse = ev.verse) DESC, book, chapter, verse LIMIT ? OFFSET ?",
                      (e["id"], limit + 2, offset)).fetchall()
    res = guides.cut([tuple(r) for r in rows], limit, e["verseCount"])
    res["items"] = _verse_items(db, res["items"])
    return res


@section("family", "Family", ("person",))
def family(db, e, offset, limit):
    d = e["data"]
    rels = [("father", "father"), ("mother", "mother"), ("partners", "spouse"), ("siblings", "sibling"),
            ("halfSiblingsSameFather", "half-sibling"), ("halfSiblingsSameMother", "half-sibling"),
            ("children", "child")]
    return page([{**c, "relation": rel} for f, rel in rels for c in cards(db, d.get(f))], offset, limit)


def _event_rows(db, field, eid):
    """Events whose participants/locations list contains eid, timeline order."""
    return db.execute("SELECT * FROM entities WHERE kind = 'event' AND EXISTS (SELECT 1 FROM json_each(data, ?) "
                      "WHERE value = ?) ORDER BY json_extract(data, '$.sortKey')", (f"$.{field}", eid)).fetchall()


def _linked(rows, field):
    return [i for r in rows for i in _ids(json.loads(r["data"]).get(field))]


@section("events", "Events", ("person", "place"))
def events(db, e, offset, limit):
    """Events the person took part in / that happened at the place, in timeline order."""
    rows = _event_rows(db, "participants" if e["kind"] == "person" else "locations", e["id"])
    return page([_card(r) | {"date": _year(json.loads(r["data"]).get("startDate"))} for r in rows], offset, limit)


@section("places", "Places", ("person", "event"))
def places(db, e, offset, limit):
    """Event: its locations. Person: birth/death places, then the places of their events."""
    d = e["data"]
    if e["kind"] == "event":
        return page(cards(db, d.get("locations")), offset, limit)
    ids = _ids(d.get("birthPlace")) + _ids(d.get("deathPlace")) + _linked(_event_rows(db, "participants", e["id"]),
                                                                           "locations")
    return page(cards(db, ids), offset, limit)


@section("people", "People", ("place", "event"))
def people(db, e, offset, limit):
    """Event: its participants. Place: people born/died/present there, then participants of events there."""
    d = e["data"]
    if e["kind"] == "event":
        return page(cards(db, d.get("participants")), offset, limit)
    ids = _ids(d.get("peopleBorn")) + _ids(d.get("peopleDied")) + _ids(d.get("hasBeenHere"))
    return page(cards(db, ids + _linked(_event_rows(db, "locations", e["id"]), "participants")), offset, limit)


@section("mentions", "All Mentions", ENTITY)
def mentions(db, e, offset, limit):
    """Every verse linked to the entity, canonical order (for an event: its passages)."""
    rows = db.execute("SELECT book, chapter, verse FROM entity_verses WHERE entity = ? ORDER BY book, chapter, verse "
                      "LIMIT ? OFFSET ?", (e["id"], limit + 2, offset)).fetchall()
    res = guides.cut([tuple(r) for r in rows], limit, e["verseCount"])
    res["items"] = _verse_items(db, res["items"])
    return res


def _in_book(kind):
    def run(db, e, offset, limit):
        rows = db.execute("SELECT e.*, count(*) n FROM entity_verses v JOIN entities e ON e.id = v.entity "
                          "WHERE v.book = ? AND e.kind = ? GROUP BY e.id ORDER BY n DESC, e.name", (e["num"], kind))
        return page([_card(r) | {"count": r["n"]} for r in rows], offset, limit)
    return run


section("bookpeople", "People in this Book", ("book",))(_in_book("person"))
section("bookplaces", "Places in this Book", ("book",))(_in_book("place"))
section("bookevents", "Events in this Book", ("book",))(_in_book("event"))


@section("outline", "Outline", ("topic",))
def outline(db, e, offset, limit):
    """The topic's subheadings in source order, each with its references and 'see' topics."""
    res = page(list(enumerate(e["data"])), offset, limit)
    refs = {}
    for r in db.execute("SELECT * FROM topic_verses WHERE topic = ? AND section IN (SELECT value FROM json_each(?)) "
                        "ORDER BY rowid", (e["id"], json.dumps([i for i, _ in res["items"]]))):
        ref = make_ref(r["book"], r["chapter"], r["verse"], r["end_chapter"], r["end_verse"])
        refs.setdefault(r["section"], []).append({"ref": ref, "display": format_ref(ref)})
    res["items"] = [{"title": s["title"], "level": s["level"], "refs": refs.get(i, []), "see": _topic_cards(db, s["see"])}
                    for i, s in res["items"]]
    return res


def _topic_cards(db, slugs):
    rows = {r["slug"]: r for r in db.execute("SELECT * FROM topics WHERE slug IN (SELECT value FROM json_each(?))",
                                             (json.dumps(slugs),))}
    return [_topic_card(rows[s]) for s in slugs if s in rows]


@section("related", "Related Topics", ("topic",))
def related(db, e, offset, limit):
    """Topics the subheadings point to ('See ...'), first mention order."""
    return page(_topic_cards(db, list(dict.fromkeys(x for s in e["data"] for x in s["see"]))), offset, limit)


@section("wordstudy", "Bible Word Study", ("lemma",))
def wordstudy(db, e, offset, limit):
    """Links into the Word Study guide's sections for this lemma."""
    key = e["lexicon"]["strongs"]
    return page([{"guide": "word", "key": key, "section": s["id"], "title": s["title"]}
                 for s in guides.describe(db, "word", key)["sections"]], offset, limit)


# ---------------------------------------------------------------- Library lens (user.sqlite attached)

@section("yournotes", "Your Notes", ("person", "place", "event", "book"), ("library",))
def your_notes(db, e, offset, limit):
    """Notes anchored on any verse naming the entity (any verse of the book), newest first."""
    if not library.has(db, "notes"):
        return EMPTY
    b, s, x = (f"json_extract(a.value, '$[{i}]')" for i in (1, 2, 3))
    on = (f"JOIN entity_verses ev ON ev.entity = ? AND ev.book = {b} AND ev.chapter*1000 + ev.verse BETWEEN {s} AND {x}"
          if e["kind"] != "book" else f"WHERE {b} = ?")
    ids = [r[0] for r in db.execute(f"SELECT DISTINCT notes.id, notes.updated FROM notes, json_each(notes.anchors) a "
                                    f"{on} ORDER BY notes.updated DESC", (e.get("id") or e.get("num"),))]
    return page([notes.get_note(db, i) for i in ids], offset, limit)


@section("yourcitations", "Your Books: Citing these Passages", ("person", "place", "event", "book"), ("library",))
def your_citations(db, e, offset, limit):
    """PDF pages citing verses that name the entity (or any verse of the book), most citations first."""
    if not library.has(db, "ref_index"):
        return EMPTY
    on = ("JOIN entity_verses ev ON ev.entity = ? AND ev.book = r.book AND ev.chapter = r.chapter "
          "AND ev.verse BETWEEN r.verse_start AND r.verse_end WHERE 1" if e["kind"] != "book" else "WHERE r.book = ?")
    rows = db.execute(f"SELECT r.resource, p.title, r.page, count(*) n, min(r.pos) pos FROM ref_index r "
                      f"JOIN pdf_books p ON p.id = r.resource {on} GROUP BY r.resource, r.page "
                      f"ORDER BY n DESC, p.title, r.page", (e.get("id") or e.get("num"),))
    res = page([{"book": r["resource"], "title": r["title"], "page": r["page"], "count": r["n"], "pos": r["pos"]}
                for r in rows], offset, limit)
    pdfs.fill(db, res["items"])
    return res


@section("yourmentions", "Your Books: Mentions", ("person", "place", "event", "book", "lemma", "topic"), ("library",))
def your_mentions(db, e, offset, limit):
    """PDF pages containing the entity's name as a phrase, best match first."""
    if not library.has(db, "pdf_fts"):
        return EMPTY
    r = search.books_search(db, '"' + e["name"].replace('"', "") + '"', offset=offset, limit=limit)
    return {k: r[k] for k in ("items", "total", "more")}
