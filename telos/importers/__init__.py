"""`telos-import`: download open datasets (cached in <data>/downloads) and build <data>/library.sqlite."""
import io
import os
import sqlite3
import sys
import urllib.parse
import urllib.request
import zipfile

from telos.importers import bsb, ebible, stepbible
from telos.paths import DOWNLOADS, LIBRARY_DB

SCHEMA = """
CREATE TABLE bibles(id TEXT PRIMARY KEY, name TEXT, language TEXT, has_tokens INTEGER, license TEXT);
CREATE TABLE verses(bible TEXT, book INTEGER, chapter INTEGER, verse INTEGER, text TEXT,
                    PRIMARY KEY(bible, book, chapter, verse)) WITHOUT ROWID;
CREATE TABLE tokens(bible TEXT, book INTEGER, chapter INTEGER, verse INTEGER, pos INTEGER,
                    surface TEXT, lemma TEXT, strongs TEXT, morph TEXT, gloss TEXT,
                    PRIMARY KEY(bible, book, chapter, verse, pos)) WITHOUT ROWID;
CREATE TABLE lexicon(strongs TEXT PRIMARY KEY, lemma TEXT, translit TEXT, gloss TEXT, definition TEXT);
"""
PD = "Public domain"
STEP = "CC BY 4.0, STEPBible.org (Tyndale House Cambridge)"


def fetch(url, name=None):
    """Download url into DOWNLOADS once; return the cached path."""
    path = DOWNLOADS / (name or urllib.parse.unquote(url.rsplit("/", 1)[-1]))
    if not path.exists():
        print(f"  downloading {url}", flush=True)
        req = urllib.request.Request(url, headers={"User-Agent": "telos-study-importer"})
        with urllib.request.urlopen(req, timeout=120) as r:
            path.with_suffix(".part").write_bytes(r.read())
        os.replace(path.with_suffix(".part"), path)
    return path


def read_lines(path, member=None):
    if member:
        return io.TextIOWrapper(zipfile.ZipFile(path).open(member), encoding="utf-8-sig").readlines()
    return path.read_text(encoding="utf-8-sig").splitlines()


def step_lines(paths):
    for p in paths:
        yield from read_lines(fetch(stepbible.BASE + urllib.parse.quote(p)))


def add_text_bible(db, bid, name, rows):
    db.execute("INSERT INTO bibles VALUES (?,?,?,0,?)", (bid, name, "en", PD))
    db.executemany(f"INSERT OR REPLACE INTO verses VALUES ('{bid}',?,?,?,?)", rows)


def add_token_bible(db, bid, name, lang, rows):
    """rows: (book, ch, v, surface, lemma, strongs, morph, gloss); builds tokens + readable verse text."""
    db.execute("INSERT INTO bibles VALUES (?,?,?,1,?)", (bid, name, lang, STEP))
    words, toks = {}, []
    for b, c, v, surface, *rest in rows:
        w = words.setdefault((b, c, v), [])
        w.append(surface)
        toks.append((b, c, v, len(w), surface, *rest))
    db.executemany(f"INSERT INTO tokens VALUES ('{bid}',?,?,?,?,?,?,?,?,?)", toks)
    db.executemany(f"INSERT INTO verses VALUES ('{bid}',?,?,?,?)",
                   ((*k, " ".join(w).replace("־ ", "־")) for k, w in words.items()))  # maqaf joins


def build(db):
    db.executescript(SCHEMA)
    print("BSB", flush=True)
    add_text_bible(db, "BSB", "Berean Standard Bible", bsb.parse(read_lines(fetch(bsb.URL))))
    for bid, (tid, name) in ebible.SOURCES.items():
        print(bid, flush=True)
        add_text_bible(db, bid, name, ebible.parse(read_lines(fetch(ebible.url(tid)), f"{tid}_vpl.txt")))
    print("TAHOT", flush=True)
    add_token_bible(db, "TAHOT", "Hebrew OT (STEPBible TAHOT)", "hbo",
                    stepbible.parse_tahot(step_lines(stepbible.TAHOT)))
    print("TAGNT", flush=True)
    add_token_bible(db, "TAGNT", "Greek NT (STEPBible TAGNT)", "grc",
                    stepbible.parse_tagnt(step_lines(stepbible.TAGNT)))
    print("lexicon", flush=True)
    db.executemany("INSERT OR IGNORE INTO lexicon VALUES (?,?,?,?,?)",
                   stepbible.parse_lexicon(step_lines(stepbible.LEXICONS)))


def main():
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    tmp = LIBRARY_DB.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    try:
        build(db)
        db.commit()
        for bid, n in db.execute("SELECT bible, count(*) FROM verses GROUP BY bible"):
            t = db.execute("SELECT count(*) FROM tokens WHERE bible=?", (bid,)).fetchone()[0]
            print(f"  {bid}: {n} verses, {t} tokens")
        print(f"  lexicon: {db.execute('SELECT count(*) FROM lexicon').fetchone()[0]} entries")
    finally:
        db.close()
    os.replace(tmp, LIBRARY_DB)
    print(f"Wrote {LIBRARY_DB} ({LIBRARY_DB.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
