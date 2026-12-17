"""Search: Bible text (FTS5 verses_fts, library.sqlite), Morph (tokens), Books (pdf_fts, attached user.sqlite).

One response serves every view: {kind, q, offset, limit, total, more, items (hits), facets: {byBook, byBible|byResource}}.
Bible/morph items: {bible, ref, display, text, spans: [[start, end]] (match offsets in text), ...}; aligned texts in
`parallel` when asked; morph hits add the word columns for Grid/Analysis. Errors in the query raise ValueError.
"""
import json
import re
import sqlite3

from telos import library, morph
from telos.books import book
from telos.guides import cut, parse_key
from telos.refs import RefError, find_book, format_ref, make_ref, parse_ref, span

LIMIT = 50
MAX_LIST = 5000  # most refs saved by "save search as passage list"
LINEAR = "(book*1000000 + chapter*1000 + verse)"


def parse_range(text):
    """'OT' | 'NT' | 'Matt-John' | 'Rom' | any reference, ';'-separated -> [(lo, hi)] in book*1e6+chapter*1000+verse."""
    out = []
    for part in filter(None, (p.strip() for p in (text or "").split(";"))):
        books = {"OT": (1, 39), "NT": (40, 66)}.get(part.upper())
        if not books:
            try:
                xs = [find_book(x) for x in re.split(r"\s*[-–]\s*", part)]
                books = (xs[0], xs[-1]) if len(xs) <= 2 else None
            except RefError:  # 'Gen 1-3', 'John 3:16': a reference
                pass
        if books:
            out.append((books[0] * 1000000, books[1] * 1000000 + 999999))
        else:
            b, c, v, ec, ev = span(parse_ref(part))
            out.append((b * 1000000 + c * 1000 + v, b * 1000000 + ec * 1000 + ev))
    return out


def _filters(bible, rng):
    """SQL conditions + args for a comma-separated bible list and a range string."""
    where, args = [], []
    if bibles := [b.strip() for b in (bible or "").split(",") if b.strip()]:
        where.append(f"bible IN ({','.join('?' * len(bibles))})")
        args += bibles
    if spans := parse_range(rng):
        where.append("(" + " OR ".join(f"{LINEAR} BETWEEN ? AND ?" for _ in spans) + ")")
        args += [x for s in spans for x in s]
    return where, args


_TOK = re.compile(r'"[^"]*"|[()]|[^\s()"]+')


def fts_query(q):
    """User query -> safe FTS5 query: "phrases", AND/OR/NOT (uppercase), ( ), prefix*; other words quoted."""
    out = []
    for t in _TOK.findall(q or ""):
        if t in ("AND", "OR", "NOT", "(", ")") or (t.startswith('"') and len(t) > 2):
            out.append(t)
        elif t.endswith("*") and t.strip("*"):
            out.append('"' + t.strip("*").replace('"', "") + '"*')
        elif t.strip('"'):
            out.append('"' + t.replace('"', "") + '"')
    if not out:
        raise ValueError("Empty query")
    return " ".join(out)


def unmark(s):
    """Text with \\x01 … \\x02 match markers -> (plain text, [[start, end]])."""
    text, spans, start = "", [], 0
    for part in re.split("([\x01\x02])", s):
        if part == "\x01":
            start = len(text)
        elif part == "\x02":
            spans.append([start, len(text)])
        else:
            text += part
    return text, spans


def _by_book(rows):
    counts = {}
    for r in rows:
        counts[r["book"]] = counts.get(r["book"], 0) + r["n"]
    return [{"book": b, "name": book(b).name, "count": n} for b, n in sorted(counts.items())]


def _by(rows, key):
    counts = {}
    for r in rows:
        counts[r[key]] = counts.get(r[key], 0) + r["n"]
    return [{key: k, "count": n} for k, n in sorted(counts.items(), key=lambda kv: -kv[1])]


def _parallel(db, hits, parallel):
    bids = [b.strip() for b in (parallel or "").split(",") if b.strip()]
    for h in hits if bids else []:
        r = h["ref"]
        h["parallel"] = {b: t for b, t in db.execute(
            f"SELECT bible, text FROM verses WHERE bible IN ({','.join('?' * len(bids))}) AND book=? AND chapter=? "
            "AND verse=?", (*bids, r["book"], r["chapter"], r["verse"]))}


def _verse_hit(r, **extra):
    ref = make_ref(r["book"], r["chapter"], r["verse"])
    return {"bible": r["bible"], "ref": ref, "display": format_ref(ref), **extra}


def bible(db, q, bible=None, rng=None, offset=0, limit=LIMIT, parallel=None):
    where, args = _filters(bible, rng)
    cond = " AND ".join(["verses_fts MATCH ?", *where])
    args = [fts_query(q), *args]
    try:
        groups = db.execute(f"SELECT book, bible, count(*) n FROM verses_fts WHERE {cond} GROUP BY book, bible",
                            args).fetchall()
        rows = db.execute(f"SELECT bible, book, chapter, verse, highlight(verses_fts, 0, char(1), char(2)) h "
                          f"FROM verses_fts WHERE {cond} ORDER BY book, chapter, verse, bible LIMIT ? OFFSET ?",
                          (*args, limit + 2, offset)).fetchall()
    except sqlite3.OperationalError as e:  # FTS5 syntax error, e.g. a dangling AND
        raise ValueError(f"Bad query: {e}")
    res = cut(rows, limit, sum(g["n"] for g in groups))
    res["items"] = [_verse_hit(r, **dict(zip(("text", "spans"), unmark(r["h"])))) for r in res["items"]]
    _parallel(db, res["items"], parallel)
    return {"facets": {"byBook": _by_book(groups), "byBible": _by(groups, "bible")}, **res}


def _morph_words(db, words, where, args):
    """Morph codes (among tokens matching where) whose readable label contains every word, as a word prefix
    ('acc' = accusative). ponytail: label-only queries scan all tokens (~0.4 s); cache labels per code if it drags."""
    out, cond = [], " AND ".join(["morph != ''", *where])
    for bid, code in db.execute(f"SELECT DISTINCT bible, morph FROM tokens WHERE {cond}", args):
        label = morph.label(code, bid == "TAHOT").lower().split()
        if all(any(l.startswith(w) for l in label) for w in words):
            out.append(code)
    return out


def _lemmas(db, val):
    """Token lemmas equal to val: the exact (NFC) lemma when typed with accents, else every lemma that matches
    ignoring accents/breathings ('αγαπη'). ponytail: DISTINCT scan of tokens (~0.1 s); index lemma if it drags."""
    want, exact = library.fold(val), library.nfc(val)
    found = [l for (l,) in db.execute("SELECT DISTINCT lemma FROM tokens") if l and library.fold(l) == want]
    return [l for l in found if library.nfc(l) == exact] or found


def morph_filter(db, q, where=(), args=()):
    """Morph query -> SQL conditions over tokens. Terms (all must hold for one word):
    G26 / H2617A / strongs:G26 (Strong's; bare number covers its variants), lemma:ἀγάπη or any non-Latin word (lemma),
    morph:V-AAI-* (code glob), gloss:love (gloss substring), other words match the decoded label (noun, accusative)."""
    where, args, words = list(where), list(args), []
    if not q.split():
        raise ValueError("Empty query")
    for t in q.split():
        field, _, val = t.partition(":") if ":" in t else ("", "", t)
        field = field.lower()
        if field == "strongs" or (not field and re.fullmatch(r"[HGhg]\d{1,4}[A-Za-z]?", t)):
            k = parse_key("word", val)
            where.append("strongs BETWEEN ? AND ?")
            args += [k["lo"], k["hi"]]
        elif field == "lemma" or (not field and not val.isascii()):
            where.append("lemma IN (SELECT value FROM json_each(?))")
            args.append(json.dumps(_lemmas(db, val)))
        elif field == "morph":
            where.append("morph GLOB ?")
            args.append(val)
        elif field == "gloss":
            where.append("gloss LIKE ?")
            args.append(f"%{val}%")
        else:
            words.append(t.lower())
    if words:
        codes = _morph_words(db, words, where, args)
        where.append("morph IN (SELECT value FROM json_each(?))")
        args.append(json.dumps(codes))
    return where, args


def morph_search(db, q, bible=None, rng=None, offset=0, limit=LIMIT, parallel=None):
    where, args = morph_filter(db, q, *_filters(bible, rng))
    cond = " AND ".join(where)
    groups = db.execute(f"SELECT book, bible, count(*) n FROM tokens WHERE {cond} GROUP BY book, bible", args).fetchall()
    rows = db.execute(f"SELECT * FROM tokens WHERE {cond} ORDER BY book, chapter, verse, bible, pos LIMIT ? OFFSET ?",
                      (*args, limit + 2, offset)).fetchall()
    res = cut(rows, limit, sum(g["n"] for g in groups))
    items = []
    for r in res["items"]:
        vt = db.execute("SELECT text FROM verses WHERE bible=? AND book=? AND chapter=? AND verse=?",
                        (r["bible"], r["book"], r["chapter"], r["verse"])).fetchone()
        text = vt[0] if vt else ""
        at = text.find(r["surface"])
        en = db.execute("SELECT english FROM bsb_words WHERE book=? AND chapter=? AND verse=? AND strongs=? ORDER BY pos",
                        (r["book"], r["chapter"], r["verse"], (r["strongs"] or "")[:5])).fetchone()
        items.append(_verse_hit(r, text=text, spans=[[at, at + len(r["surface"])]] if at >= 0 else [], pos=r["pos"],
                                surface=r["surface"], lemma=r["lemma"], strongs=r["strongs"], morph=r["morph"],
                                label=morph.label(r["morph"], r["bible"] == "TAHOT"), gloss=r["gloss"],
                                english=en and en[0]))
    res["items"] = items
    _parallel(db, items, parallel)
    return {"facets": {"byBook": _by_book(groups), "byBible": _by(groups, "bible")}, **res}


def books_search(db, q, offset=0, limit=LIMIT, **_):
    """Imported PDFs; best FTS5 rank first. Hits: {book, title, page, snippet, spans}."""
    if not db.execute("SELECT 1 FROM pragma_table_list WHERE name='pdf_fts'").fetchone():
        return {"items": [], "total": 0, "more": False, "facets": {"byResource": []}}
    fq = fts_query(q)
    try:
        groups = db.execute("SELECT p.book, b.title, count(*) n FROM pdf_fts JOIN pdf_page p ON p.rowid = pdf_fts.rowid "
                            "JOIN pdf_books b ON b.id = p.book WHERE pdf_fts MATCH ? GROUP BY p.book", (fq,)).fetchall()
        rows = db.execute("SELECT p.book, b.title, p.page, snippet(pdf_fts, 0, char(1), char(2), '…', 32) s "
                          "FROM pdf_fts JOIN pdf_page p ON p.rowid = pdf_fts.rowid JOIN pdf_books b ON b.id = p.book "
                          "WHERE pdf_fts MATCH ? ORDER BY rank LIMIT ? OFFSET ?", (fq, limit + 2, offset)).fetchall()
    except sqlite3.OperationalError as e:
        raise ValueError(f"Bad query: {e}")
    res = cut(rows, limit, sum(g["n"] for g in groups))
    res["items"] = [{"book": r["book"], "title": r["title"], "page": r["page"],
                     **dict(zip(("snippet", "spans"), unmark(r["s"])))} for r in res["items"]]
    return {"facets": {"byResource": [{"book": g["book"], "title": g["title"], "count": g["n"]} for g in groups]}, **res}


KINDS = {"bible": bible, "morph": morph_search, "books": books_search}


def search(db, kind, q, bible=None, rng=None, offset=0, limit=LIMIT, parallel=None):
    """KeyError: unknown kind; ValueError: bad query or range."""
    res = KINDS[kind](db, q, bible=bible, rng=rng, offset=offset, limit=limit, parallel=parallel)
    return {"kind": kind, "q": q, "offset": offset, "limit": limit, **res}


def refs(db, kind, q, bible=None, rng=None):
    """Distinct verse refs of a bible/morph search, canonical order (for "save search as passage list")."""
    if kind == "books":
        raise ValueError("Book hits have no Bible references")
    hits = search(db, kind, q, bible, rng, 0, MAX_LIST)["items"]
    return list({h["display"]: h["ref"] for h in hits}.values())
