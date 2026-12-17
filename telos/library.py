"""Read-only queries on library.sqlite. Every function takes an open sqlite3 connection."""
import re
import sqlite3
from pathlib import Path

from telos.refs import format_ref


def connect(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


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
