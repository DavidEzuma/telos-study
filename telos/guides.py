"""Guide engine: Passage Guide and Bible Word Study as ordered lists of sections over library.sqlite.

A section is {id, title, kind ('passage' | 'word'), needs (tables), limit (default page size), run}.
run(db, key, offset, limit) -> {items, total (int | None), more, ...extra}. A section with no data for the key
returns no items and the frontend hides it. A section whose tables are missing is not listed (availability =
data presence). Paging follows the observed Logos rule: fetch limit + 2 and, if only one item would be left over,
show it inline instead of offering More.
"""
import re
from collections import Counter

from telos import library, morph, notes, pdfs
from telos.books import book
from telos.refs import RefError, format_ref, make_ref, parse_ref, span

SECTIONS = {}
GUIDES = {
    "passage": ["commentaries", "crossrefs", "parallels", "keywords", "entities", "topics", "notes", "library"],
    "word": ["definition", "translation", "books", "forms", "related", "verses"],
}
XREF_INLINE = 5  # targets shown per source verse before "More" (notes: top 5 + "all")
KEYWORD_MAX = 30  # Key Words hides lemmas occurring more than this many times in the passage
KEYWORD_POS = {"V", "N", "A", "ADV"}  # default part-of-speech filter (verb, noun, adjective, adverb)
CHART_TOP = 11  # Translation donut labels the top 11 renderings


def section(sid, title, kind, needs=(), limit=10):
    def deco(fn):
        SECTIONS[sid] = {"id": sid, "title": title, "kind": kind, "needs": needs, "limit": limit, "run": fn}
        return fn
    return deco


def cut(chunk, limit, total=None):
    """chunk = up to limit + 2 items from the current offset; a lone leftover item is shown, not paged."""
    more = len(chunk) > limit + 1
    return {"items": chunk[:limit] if more else chunk, "total": total, "more": more}


def page(items, offset, limit):
    return cut(items[offset:offset + limit + 2], limit, len(items))


def parse_key(kind, key):
    """passage: reference string -> span dict; word: Strong's ('G26', 'H2617A') -> strongs range. ValueError if bad."""
    if kind == "passage":
        try:
            ref = parse_ref(key)
        except RefError as e:
            raise ValueError(str(e))
        b, c, v, ec, ev = span(ref)
        return {"ref": ref, "book": b, "c1": c, "c2": ec, "lo": c * 1000 + v, "hi": ec * 1000 + ev,
                "display": format_ref(ref)}
    m = re.fullmatch(r"([HG])0*(\d{1,4})([A-Z]?)", (key or "").strip().upper())
    if not m:
        raise ValueError(f"Not a Strong's number: {key!r}")
    base = f"{m[1]}{int(m[2]):04d}"
    exact = base + m[3]
    return {"strongs": exact, "base": base, "lo": exact, "hi": exact if m[3] else base + "Z",
            "hebrew": m[1] == "H"}


RANGE = "book=? AND chapter BETWEEN ? AND ? AND chapter*1000+verse BETWEEN ? AND ?"


def _rng(k):
    return k["book"], k["c1"], k["c2"], k["lo"], k["hi"]


def _bsb(db, b, c, v):
    r = db.execute("SELECT text FROM verses WHERE bible='BSB' AND book=? AND chapter=? AND verse=?", (b, c, v)).fetchone()
    return r and r[0]


def _ref_item(ref, **extra):
    return {"ref": ref, "display": format_ref(ref), **extra}


def describe(db, guide, key):
    """Ordered section descriptors of a guide for this key. KeyError: unknown guide; ValueError: bad key."""
    ids = GUIDES[guide]
    k = parse_key(SECTIONS[ids[0]]["kind"], key)
    if guide == "word":
        lex = library.lexicon(db, k["strongs"]) if _has(db, "lexicon") else None
        k["display"] = f"{lex['lemma']} ({k['strongs']})" if lex else k["strongs"]
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return {"guide": guide, "key": key, "title": k["display"],
            "sections": [{"id": s["id"], "title": s["title"], "limit": s["limit"]}
                         for s in map(SECTIONS.get, ids) if set(s["needs"]) <= tables]}


_has = library.has


def run(db, guide, sid, key, offset=0, limit=None):
    """One page of one section. KeyError: unknown guide/section; ValueError: bad key."""
    if sid not in GUIDES[guide]:
        raise KeyError(sid)
    s = SECTIONS[sid]
    limit = limit or s["limit"]
    return {"id": sid, "title": s["title"], "offset": offset, "limit": limit,
            **s["run"](db, parse_key(s["kind"], key), offset, limit)}


# ---------------------------------------------------------------- Passage Guide

@section("commentaries", "Commentaries", "passage", ("commentary", "resources"))
def commentaries(db, k, offset, limit):
    """Per resource (in resource order), every entry whose verse range overlaps the key."""
    rows = db.execute(
        "SELECT c.resource, r.name, c.chapter, c.verse_start, c.verse_end, c.text FROM commentary c "
        "JOIN resources r ON r.id = c.resource WHERE c.book=? AND c.chapter BETWEEN ? AND ? "
        "AND c.chapter*1000+c.verse_start <= ? AND c.chapter*1000+c.verse_end >= ? "
        "ORDER BY r.rowid, c.chapter, c.verse_start", (k["book"], k["c1"], k["c2"], k["hi"], k["lo"]))
    groups = {}
    for r in rows:
        g = groups.setdefault(r["resource"], {"resource": r["resource"], "name": r["name"], "entries": []})
        ref = (make_ref(k["book"], r["chapter"], r["verse_start"], r["chapter"], r["verse_end"])
               if r["verse_start"] else make_ref(k["book"], r["chapter"]))  # verse 0 = chapter introduction
        g["entries"].append(_ref_item(ref, intro=r["verse_start"] == 0, text=r["text"]))
    return page(list(groups.values()), offset, limit)


def _xref_rows(db, b, c1, c2, lo, hi):
    """Cross references from verses in the range, minus targets that start inside it; best votes first."""
    return [r for r in db.execute(f"SELECT * FROM xrefs WHERE {RANGE} ORDER BY chapter, verse, votes DESC, "
                                  "to_book, to_chapter, to_verse", (b, c1, c2, lo, hi))
            if not (r["to_book"] == b and lo <= r["to_chapter"] * 1000 + r["to_verse"] <= hi)]


def _target(db, r, votes):
    ref = make_ref(r["to_book"], r["to_chapter"], r["to_verse"], r["to_end_chapter"], r["to_end_verse"])
    return _ref_item(ref, votes=votes, text=_bsb(db, r["to_book"], r["to_chapter"], r["to_verse"]))


@section("crossrefs", "Cross References", "passage", ("xrefs",))
def crossrefs(db, k, offset, limit):
    """Groups per source verse; each shows the top 5 targets by votes (rest via GET /api/xrefs?ref=<verse>&offset=5)."""
    groups = {}
    for r in _xref_rows(db, *_rng(k)):
        groups.setdefault((r["chapter"], r["verse"]), []).append(r)
    res = page(list(groups.items()), offset, limit)
    items = []
    for (c, v), rows in res["items"]:
        p = cut(rows[:XREF_INLINE + 2], XREF_INLINE, len(rows))
        p["items"] = [_target(db, r, r["votes"]) for r in p["items"]]
        items.append(_ref_item(make_ref(k["book"], c, v), **p))
    res["items"] = items
    return res


def xrefs(db, ref, offset=0, limit=XREF_INLINE):
    """All cross references of a reference, targets merged across its verses (votes summed), best first."""
    b, c, v, ec, ev = span(ref)
    merged = {}
    for r in _xref_rows(db, b, c, ec, c * 1000 + v, ec * 1000 + ev):
        key = (r["to_book"], r["to_chapter"], r["to_verse"], r["to_end_chapter"], r["to_end_verse"])
        merged[key] = (merged[key][0] + r["votes"], r) if key in merged else (r["votes"], r)
    ranked = sorted(merged.items(), key=lambda kv: (-kv[1][0], kv[0]))
    res = page(ranked, offset, limit)
    res["items"] = [_target(db, r, votes) for _, (votes, r) in res["items"]]
    return res


@section("parallels", "Parallel Passages", "passage", ("parallels",))
def parallels(db, k, offset, limit):
    """Parallel sets (Eusebian canons, curated OT tables) with any passage overlapping the key."""
    ids = [r[0] for r in db.execute(
        "SELECT DISTINCT set_id FROM parallels WHERE book=? AND chapter <= ? AND end_chapter >= ? "
        "AND chapter*1000+verse <= ? AND end_chapter*1000+end_verse >= ? ORDER BY set_id",
        (k["book"], k["c2"], k["c1"], k["hi"], k["lo"]))]
    res = page(ids, offset, limit)
    items = []
    for sid in res["items"]:
        rows = db.execute("SELECT * FROM parallels WHERE set_id=? ORDER BY rowid", (sid,)).fetchall()
        items.append({"label": rows[0]["label"], "resource": rows[0]["resource"], "passages": [
            _ref_item(make_ref(r["book"], r["chapter"], r["verse"], r["end_chapter"], r["end_verse"]),
                      inKey=r["book"] == k["book"] and r["chapter"] * 1000 + r["verse"] <= k["hi"]
                      and r["end_chapter"] * 1000 + r["end_verse"] >= k["lo"]) for r in rows]})
    res["items"] = items
    return res


@section("keywords", "Key Words", "passage", ("tokens", "lexicon"))
def keywords(db, k, offset, limit):
    """Original-language lemmas in the passage: verbs/nouns/adjectives/adverbs occurring at most 30 times in it,
    most frequent first (ties: order of first appearance)."""
    hebrew = k["book"] <= 39
    bible = "TAHOT" if hebrew else "TAGNT"
    counts, lemmas = Counter(), {}
    for r in db.execute(f"SELECT strongs, lemma, morph FROM tokens WHERE bible=? AND {RANGE} ORDER BY chapter, verse, pos",
                        (bible, *_rng(k))):
        if r["strongs"] and morph.pos(r["morph"], hebrew) in KEYWORD_POS:
            counts[r["strongs"]] += 1
            lemmas.setdefault(r["strongs"], r["lemma"])
    words = [s for s, n in sorted(counts.items(), key=lambda kv: -kv[1]) if n <= KEYWORD_MAX]
    res = page(words, offset, limit)
    items = []
    for s in res["items"]:
        lex = library.lexicon(db, s) or {}
        items.append({"strongs": s, "lemma": lex.get("lemma") or lemmas[s], "translit": lex.get("translit"),
                      "gloss": lex.get("gloss"), "count": counts[s],
                      "bibleCount": db.execute("SELECT count(*) FROM tokens WHERE strongs=?", (s,)).fetchone()[0]})
    res["items"] = items
    return res


@section("entities", "People, Places & Events", "passage", ("entities", "entity_verses"))
def entities(db, k, offset, limit):
    """Theographic people/places/events named in the passage, most verses in the passage first."""
    rows = db.execute(
        f"SELECT e.id, e.kind, e.name, e.slug, e.verse_count, count(*) n FROM (SELECT entity FROM entity_verses "
        f"WHERE {RANGE}) v JOIN entities e ON e.id = v.entity GROUP BY e.id ORDER BY n DESC, e.verse_count DESC, e.name",
        _rng(k)).fetchall()
    return page([{"id": r["id"], "kind": r["kind"], "name": r["name"], "slug": r["slug"], "count": r["n"],
                  "verseCount": r["verse_count"]} for r in rows], offset, limit)


@section("topics", "Topics", "passage", ("topics", "topic_verses"))
def topics(db, k, offset, limit):
    """Nave's topics citing a reference that overlaps the passage, most citations first."""
    rows = db.execute(
        "SELECT t.slug, t.name, t.ref_count, count(*) n FROM topic_verses v JOIN topics t ON t.id = v.topic "
        "WHERE v.book = ? AND v.chapter <= ? AND v.end_chapter >= ? AND v.chapter*1000+v.verse <= ? "
        "AND v.end_chapter*1000+v.end_verse >= ? GROUP BY t.id ORDER BY n DESC, t.ref_count DESC, t.name",
        (k["book"], k["c2"], k["c1"], k["hi"], k["lo"])).fetchall()
    return page([{"key": f"topic:{r['slug']}", "name": r["name"], "count": r["n"], "verseCount": r["ref_count"]}
                 for r in rows], offset, limit)


EMPTY = {"items": [], "total": 0, "more": False}


@section("notes", "Your Notes", "passage")
def your_notes(db, k, offset, limit):
    """User notes with an anchor overlapping the key, newest first (needs user.sqlite attached)."""
    if not _has(db, "notes"):
        return EMPTY
    return page(notes.list_notes(db, k["ref"]), offset, limit)


@section("library", "Your Library", "passage")
def your_library(db, k, offset, limit):
    """Pages of imported PDFs citing the key, most citations of it first, with an excerpt at the first citation."""
    if not _has(db, "ref_index"):
        return EMPTY
    res = page(pdfs.citing(db, k["book"], k["lo"], k["hi"]), offset, limit)
    pdfs.fill(db, res["items"])
    return res


# ---------------------------------------------------------------- Bible Word Study

STRONGS = "strongs BETWEEN ? AND ?"


def _plain(html, n):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()[:n]


@section("definition", "Definition", "word", ("lexicon",), limit=6)
def definition(db, k, offset, limit):
    """Lexicon entries for the key (all disambiguations of a bare number); 1000-char plain excerpt + full HTML."""
    rows = db.execute(f"SELECT * FROM lexicon WHERE {STRONGS} ORDER BY strongs", (k["lo"], k["hi"])).fetchall()
    return page([{**dict(r), "excerpt": _plain(r["definition"], 1000)} for r in rows], offset, limit)


_LEAD = re.compile(r"^(?:(?:the|a|an|of|in|to|for|from|by|with|and|his|her|its|my|your|our|their|thy|thine)\s+)+")


def _norm(english):
    """Grouping key for BSB renderings: drop [supplied words], braces, edge punctuation/quotes, case, and leading
    articles/prepositions/possessives the BSB folds into the word ('his loving devotion' -> 'loving devotion')."""
    e = re.sub(r"[{}()]", "", re.sub(r"\[[^\]]*\]", "", english))
    e = re.sub(r"\s+", " ", e).strip(" .,;:!?“”‘’\"'—").lower()
    return _LEAD.sub("", e) or e


@section("translation", "Translation", "word", ("bsb_words",), limit=CHART_TOP)
def translation(db, k, offset, limit):
    """How the BSB renders the lemma (base Strong's: BSB does not disambiguate), most frequent first.
    ponytail: normalised-text grouping, no stemming (Logos stems); add a stemmer if plurals split groups noticeably."""
    counts = Counter()
    for (e,) in db.execute("SELECT english FROM bsb_words WHERE strongs=?", (k["base"],)):
        if n := _norm(e):
            counts[n] += 1
    ranked = [{"rendering": e, "count": n} for e, n in counts.most_common()]
    chart = ranked[:CHART_TOP]
    if rest := sum(x["count"] for x in ranked[CHART_TOP:]):
        chart = chart + [{"rendering": "other", "count": rest}]
    return {**page(ranked, offset, limit), "occurrences": sum(counts.values()), "chart": chart}


@section("books", "Occurrences by Book", "word", ("tokens",), limit=66)
def books(db, k, offset, limit):
    """Occurrences per book in canonical order (chart-ready)."""
    rows = db.execute(f"SELECT book, count(*) n FROM tokens WHERE {STRONGS} GROUP BY book ORDER BY book",
                      (k["lo"], k["hi"])).fetchall()
    return {**page([{"book": r["book"], "name": book(r["book"]).name, "count": r["n"]} for r in rows], offset, limit),
            "occurrences": sum(r["n"] for r in rows)}


@section("forms", "Forms", "word", ("tokens",))
def forms(db, k, offset, limit):
    """Morphological forms of the lemma, most frequent first (Hebrew prefixes/suffixes folded away)."""
    counts = Counter()
    for r in db.execute(f"SELECT morph, count(*) n FROM tokens WHERE {STRONGS} GROUP BY morph", (k["lo"], k["hi"])):
        counts[morph.form(r["morph"], k["hebrew"])] += r["n"]
    return page([{"morph": m, "label": morph.label(m, k["hebrew"]), "count": n} for m, n in counts.most_common()],
                offset, limit)


@section("related", "Root & Related", "word", ("lexicon",))
def related(db, k, offset, limit):
    """What the brief lexicon supports: other senses of the same Strong's number, and Strong's numbers
    cited in the definition (names in genealogies, source words). No root data in TBESH/TBESG."""
    own = db.execute(f"SELECT strongs, definition FROM lexicon WHERE {STRONGS}", (k["lo"], k["hi"])).fetchall()
    mine = {r["strongs"] for r in own}
    items = [dict(r, relation="variant") for r in db.execute(
        "SELECT strongs, lemma, translit, gloss FROM lexicon WHERE strongs BETWEEN ? AND ? ORDER BY strongs",
        (k["base"], k["base"] + "Z")) if r["strongs"] not in mine]
    seen = mine | {x["strongs"] for x in items}
    for s in dict.fromkeys(re.findall(r"\b([HG]\d{4}[A-Z]?)\b", " ".join(r["definition"] or "" for r in own))):
        lex = library.lexicon(db, s)
        if lex and lex["strongs"] not in seen:
            seen.add(lex["strongs"])
            items.append({k2: lex[k2] for k2 in ("strongs", "lemma", "translit", "gloss")} | {"relation": "cited"})
    return page(items, offset, limit)


@section("verses", "Verses", "word", ("tokens",))
def verses(db, k, offset, limit):
    """Every verse containing the lemma, canonical order, with BSB text and the BSB rendering of the word."""
    args = (k["lo"], k["hi"])
    total = db.execute(f"SELECT count(*) FROM (SELECT DISTINCT book, chapter, verse FROM tokens WHERE {STRONGS})",
                       args).fetchone()[0]
    rows = db.execute(f"SELECT book, chapter, verse, group_concat(surface, ' ') words FROM tokens WHERE {STRONGS} "
                      "GROUP BY book, chapter, verse ORDER BY book, chapter, verse LIMIT ? OFFSET ?",
                      (*args, limit + 2, offset)).fetchall()
    res, bsb = cut(rows, limit, total), _has(db, "bsb_words")
    res["items"] = [_ref_item(make_ref(r["book"], r["chapter"], r["verse"]), surface=r["words"],
                              text=_bsb(db, r["book"], r["chapter"], r["verse"]),
                              english=[e for (e,) in db.execute(
                                  "SELECT english FROM bsb_words WHERE book=? AND chapter=? AND verse=? AND strongs=? "
                                  "ORDER BY pos", (r["book"], r["chapter"], r["verse"], k["base"]))] if bsb else [])
                    for r in res["items"]]
    return res
