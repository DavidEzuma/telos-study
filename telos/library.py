"""Read-only queries on library.sqlite. Every function takes an open sqlite3 connection."""
import re
import sqlite3
import unicodedata
from pathlib import Path

from telos import morph
from telos.refs import format_ref, span


def connect(path, user=None):
    """Read-only; with user, user.sqlite is attached read-only as `u` (its table names never clash with ours,
    so guide/factbook/search queries reach notes and PDFs unqualified)."""
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False)
    db.row_factory = sqlite3.Row
    if user:
        db.execute("ATTACH DATABASE ? AS u", (Path(user).resolve().as_uri() + "?mode=ro",))
    return db


def has(db, table):
    """Table present in library.sqlite or the attached user.sqlite."""
    return db.execute("SELECT 1 FROM pragma_table_list WHERE name = ?", (table,)).fetchone() is not None


def bibles(db):
    return [{"id": r["id"], "name": r["name"], "language": r["language"], "hasTokens": bool(r["has_tokens"])}
            for r in db.execute("SELECT * FROM bibles ORDER BY has_tokens, rowid")]


def chapter(db, bible, book, ch):
    """Chapter with verses (+ tokens for original-language bibles), or None. Psalm titles may be verse 0."""
    rows = db.execute("SELECT verse, text FROM verses WHERE bible=? AND book=? AND chapter=? ORDER BY verse",
                      (bible, book, ch)).fetchall()
    if not rows:
        return None
    verses = {r["verse"]: {"v": r["verse"], "text": r["text"]} for r in rows}
    toks = db.execute("SELECT verse, surface, lemma, strongs, morph, gloss FROM tokens "
                      "WHERE bible=? AND book=? AND chapter=? ORDER BY verse, pos", (bible, book, ch))
    for t in toks:
        verses[t["verse"]].setdefault("tokens", []).append(
            {k: t[k] for k in ("surface", "lemma", "strongs", "morph", "gloss")})

    def neighbour(op, order):  # nearest chapter this bible actually has (TAGNT starts at Matthew)
        r = db.execute(f"SELECT book, chapter FROM verses WHERE bible=? AND (book, chapter) {op} (?, ?) "
                       f"ORDER BY book {order}, chapter {order} LIMIT 1", (bible, book, ch)).fetchone()
        return {"book": r["book"], "chapter": r["chapter"]} if r else None

    return {"bible": bible, "book": book, "chapter": ch, "title": format_ref({"book": book, "chapter": ch}),
            "verses": list(verses.values()), "prev": neighbour("<", "DESC"), "next": neighbour(">", "ASC")}


def passage(db, bible, ref, limit=None):
    """Verses of a Ref in one bible, canonical order: [{chapter, verse, text}] (whole chapters include verse 0)."""
    b, c, v, ec, ev = span(ref)
    return [dict(r) for r in db.execute(
        "SELECT chapter, verse, text FROM verses WHERE bible=? AND book=? AND chapter*1000+verse BETWEEN ? AND ? "
        "ORDER BY chapter, verse LIMIT ?", (bible, b, c * 1000 + v, ec * 1000 + ev, limit or -1))]


def lexicon(db, strongs):
    """Exact disambiguated Strong's (H0430G), else base number (G3700G -> G3700), else first G3700x. G25 == G0025."""
    m = re.fullmatch(r"([HG])0*(\d{1,4})([A-Z]?)", strongs.strip().upper())
    if not m:
        return None
    base = f"{m[1]}{int(m[2]):04d}"
    r = (db.execute("SELECT * FROM lexicon WHERE strongs IN (?, ?) ORDER BY strongs = ? DESC LIMIT 1",
                    (base + m[3], base, base + m[3])).fetchone()
         or db.execute("SELECT * FROM lexicon WHERE strongs LIKE ? ORDER BY strongs LIMIT 1", (base + "%",)).fetchone())
    return dict(r) if r else None


def _forms(w):
    """w plus simple inflections: love -> loves, loved; mercy -> mercies. No -ing: BSB's idiom "loving devotion"
    (H2617) would otherwise outrank every real "love" word."""
    f = {w, w + "s", w + "es", w + "d", w + "ed"}
    if w.endswith("y"):
        f |= {w[:-1] + "ies", w[:-1] + "ied"}
    return f


def nfc(s):
    """User input and stored lemmas compare in NFC (STEP writes oxia U+1F71, keyboards type tonos U+03AC; NFC maps
    the former to the latter)."""
    return unicodedata.normalize("NFC", s)


def fold(s):
    """Accent-, breathing-, vowel-point- and case-insensitive form: ἀγάπη, αγαπη and agapē -> αγαπη / agape."""
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).casefold()


def lemma_strongs(db, q):
    """Strong's numbers whose lemma or transliteration equals q ignoring accents ('ἀγάπη', 'αγαπη', 'agape').
    ponytail: full lexicon scan (~22k rows, ~0.1 s); add a folded column at import if it drags."""
    want = fold(q.strip())
    return [s for s, lemma, tr in db.execute("SELECT strongs, lemma, translit FROM lexicon ORDER BY strongs")
            if want in (fold(lemma or ""), fold((tr or "").replace(".", "")))]


def lexicon_search(db, q, limit=10):
    """English word -> Strong's: ranked by how often BSB renders the number with q (or an inflection),
    then by lexicon gloss match, then total BSB occurrences. A Strong's number (G26) returns that entry; a lemma or
    transliteration (any accents) returns its entries. Base numbers (H2617); lemma/gloss from the first non-name
    sense, preferring one whose gloss matches q."""
    w = nfc(q).strip().lower()
    m = re.fullmatch(r"([hg])0*(\d{1,4})[a-z]?", w)
    if m:
        hits, glossed, match = {f"{m[1].upper()}{int(m[2]):04d}": 0}, set(), lambda g: False
    elif w and not w.isascii():  # Greek/Hebrew lemma
        glossed, match = {s[:5] for s in lemma_strongs(db, w)}, lambda g: False
        hits = dict.fromkeys(glossed, 0)
    elif w:
        forms = _forms(w)
        gloss_re = re.compile(r"\b(" + "|".join(map(re.escape, forms)) + r")\b")
        match = lambda g: bool(gloss_re.search(g.lower()))
        hits = {}  # base strongs -> BSB renderings matching q
        if re.fullmatch(r"[a-z]+", w) and has(db, "bsb_english"):
            hits = dict(db.execute(f"SELECT strongs, sum(n) FROM bsb_english WHERE word IN "
                                   f"({','.join('?' * len(forms))}) GROUP BY strongs", list(forms)))
        stem = w[:-1] if len(w) > 3 and w[-1] in "ey" else w
        glossed = {s[:5] for s, g in db.execute("SELECT strongs, gloss FROM lexicon WHERE gloss LIKE ?", (f"%{stem}%",))
                   if match(g)}
        if not hits and not glossed:  # not English: a transliteration ('agape')
            glossed = {s[:5] for s in lemma_strongs(db, w)}
        for s in glossed:
            hits.setdefault(s, 0)
    else:
        return []
    # ponytail: candidates capped before the per-number lookups; common words ("the") stay fast
    cands = sorted(hits, key=lambda s: (-hits[s], s not in glossed))[:limit * 3]
    out = []
    for s in cands:
        rows = db.execute("SELECT * FROM lexicon WHERE strongs >= ? AND strongs < ?", (s, s + "~")).fetchall()
        best = min(rows, key=lambda r: (r["gloss"][:1].isupper(), not match(r["gloss"]), r["strongs"]), default=None)
        if not best and not hits[s]:
            continue
        count = db.execute("SELECT count(*) FROM bsb_words WHERE strongs = ?", (s,)).fetchone()[0]
        out.append({"strongs": s, "lemma": best and best["lemma"], "translit": best and best["translit"],
                    "gloss": best and best["gloss"], "count": count, "testament": "OT" if s[0] == "H" else "NT"})
    out.sort(key=lambda r: (-hits[r["strongs"]], r["strongs"] not in glossed, -r["count"]))
    return out[:limit]


def resources(db):
    """Everything in the library: bibles, commentaries and (when user.sqlite is attached) imported PDFs."""
    out = [{"id": b["id"], "kind": "bible", "title": b["name"], "language": b["language"], "hasTokens": b["hasTokens"]}
           for b in bibles(db)]
    if has(db, "resources"):
        out += [{"id": r["id"], "kind": "commentary", "title": r["name"], "license": r["license"],
                 "attribution": r["attribution"]} for r in db.execute("SELECT * FROM resources WHERE kind='commentary'")]
    if has(db, "pdf_books"):
        out += [{**dict(r), "kind": "pdf"} for r in db.execute("SELECT * FROM pdf_books ORDER BY title COLLATE NOCASE")]
    return out


def _align(words, toks):
    """Pair each BSB word (English order) with the next unused original token of the same base Strong's.
    ponytail: BSB rows keep only English order, so a lemma repeated in a verse pairs by occurrence order."""
    queues = {}
    for t in toks:
        queues.setdefault((t["strongs"] or "")[:5], []).append(t)
    pairs = []
    for w in words:
        q = queues.get(w["strongs"])
        pairs.append((w, q.pop(0) if q else None))
    return pairs


def _verse_words(db, b, c, v=None):
    """(bsb_words rows, original-language token rows) of a chapter, or one verse."""
    orig = "TAHOT" if b <= 39 else "TAGNT"
    where, args = "book=? AND chapter=?" + (" AND verse=?" if v is not None else ""), (b, c, *(() if v is None else (v,)))
    words = db.execute(f"SELECT * FROM bsb_words WHERE {where} ORDER BY verse, pos", args).fetchall()
    toks = db.execute(f"SELECT * FROM tokens WHERE bible=? AND {where} ORDER BY verse, pos", (orig, *args)).fetchall()
    return words, toks


def _tok(t):
    return t and {"pos": t["pos"], "surface": t["surface"], "lemma": t["lemma"], "strongs": t["strongs"],
                  "morph": t["morph"], "label": morph.label(t["morph"], t["bible"] == "TAHOT"), "gloss": t["gloss"]}


STOP = set("a an the and or but nor of to in on at by for from with as is was be are were been it its he him his she "
           "her they them their we us our you your ye thee thou thy i me my that this these those which who whom what not "
           "no so then there unto upon shall will".split())


def _match_bsb(words, word):
    """The verse's BSB word whose English best matches `word` from another translation: the same word, else one
    sharing its first four letters ('loved' ~ 'love'). None for little words and misses."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if len(w) < 3 or w in STOP:
        return None

    def score(row):
        eng = re.findall(r"[a-z]+", (row["english"] or "").lower())
        return 2 if w in eng else int(len(w) >= 4 and any(len(e) >= 4 and e[:4] == w[:4] for e in eng))

    best = max(words, key=score, default=None)
    return best if best is not None and score(best) else None


def info(db, bible, ref, pos, word=None):
    """Everything about one hovered word. Token bibles: pos = token pos. BSB: pos = BSB word pos (from
    /api/interlinear). Other English bibles have no alignment: `word` (the hovered text) is matched to the verse's
    BSB words instead, and the result says approx. None if the word is unknown."""
    b, c, v = ref["book"], ref["chapter"], ref.get("verse") or 1
    words, toks = _verse_words(db, b, c, v)
    pairs = _align(words, toks)
    tokbible = db.execute("SELECT has_tokens FROM bibles WHERE id=?", (bible,)).fetchone()
    if tokbible and tokbible[0]:
        t = db.execute("SELECT * FROM tokens WHERE bible=? AND book=? AND chapter=? AND verse=? AND pos=?",
                       (bible, b, c, v, pos)).fetchone()
        w = next((w for w, pt in pairs if pt and t and pt["pos"] == t["pos"] and pt["bible"] == bible), None)
    else:
        approx = word is not None and bible != "BSB"
        w = _match_bsb(words, word) if approx else next((w for w in words if w["pos"] == pos), None)
        t = next((pt for pw, pt in pairs if pw is w), None) if w else None
    if not (t or w):
        return None
    strongs = t["strongs"] if t else w["strongs"]
    vref = {"book": b, "chapter": c, "verse": v}
    return {"bible": bible, "ref": vref, "display": format_ref(vref), "pos": pos, "token": _tok(t),
            "english": w and w["english"], "bsbPos": w and w["pos"], "lexicon": lexicon(db, strongs) if strongs else None,
            "approx": bool(not (tokbible and tokbible[0]) and word is not None and bible != "BSB")}


def interlinear(db, b, c):
    """Reverse interlinear for a BSB chapter: per verse the English words in BSB order, each aligned to its
    Strong's/lemma/morph. None if the chapter has no BSB table rows."""
    words, toks = _verse_words(db, b, c)
    if not words:
        return None
    by_verse, lex = {}, {}
    for t in toks:
        by_verse.setdefault(t["verse"], []).append(t)
    verses = {}
    for w in words:
        verses.setdefault(w["verse"], []).append(w)
    texts = dict(db.execute("SELECT verse, text FROM verses WHERE bible='BSB' AND book=? AND chapter=?", (b, c)).fetchall())
    out = []
    for v, ws in verses.items():
        items = []
        for w, t in _align(ws, by_verse.get(v, [])):
            s = t["strongs"] if t else w["strongs"]
            if s not in lex:
                lex[s] = lexicon(db, s) or {}
            items.append({"pos": w["pos"], "english": w["english"], "strongs": s, "lemma": lex[s].get("lemma"),
                          "translit": lex[s].get("translit"), "gloss": lex[s].get("gloss"), "token": _tok(t)})
        out.append({"v": v, "text": texts.get(v), "words": items})
    return {"bible": "BSB", "book": b, "chapter": c, "title": format_ref({"book": b, "chapter": c}), "verses": out}
