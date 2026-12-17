"""`telos-import`: download open datasets (cached in <data>/downloads) and build <data>/library.sqlite.
`telos-import --index` only (re)builds the search + English word indexes of an existing library;
`telos-import --entities` / `--commentaries` / `--topics` only re-import the Theographic people/places/events /
commentaries / Nave's topics;
`telos-import --normalize` only NFC-normalises the lemma columns;
`telos-import --esv <pdf>` (re)imports the ESV from the user's own PDF (see importers/esv.py)."""
import io
import json
import os
import re
import sqlite3
import sys
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

from telos.importers import bsb, ebible, esv, helloao, openbible, parallels, stepbible, theographic, topics
from telos.paths import DOWNLOADS, LIBRARY_DB

SCHEMA = """
CREATE TABLE bibles(id TEXT PRIMARY KEY, name TEXT, language TEXT, has_tokens INTEGER, license TEXT);
CREATE TABLE verses(bible TEXT, book INTEGER, chapter INTEGER, verse INTEGER, text TEXT,
                    PRIMARY KEY(bible, book, chapter, verse)) WITHOUT ROWID;
CREATE TABLE tokens(bible TEXT, book INTEGER, chapter INTEGER, verse INTEGER, pos INTEGER,
                    surface TEXT, lemma TEXT, strongs TEXT, morph TEXT, gloss TEXT,
                    PRIMARY KEY(bible, book, chapter, verse, pos)) WITHOUT ROWID;
CREATE TABLE lexicon(strongs TEXT PRIMARY KEY, lemma TEXT, translit TEXT, gloss TEXT, definition TEXT);
CREATE INDEX tokens_strongs ON tokens(strongs);
CREATE TABLE resources(id TEXT PRIMARY KEY, name TEXT, kind TEXT, license TEXT, attribution TEXT);
CREATE TABLE commentary(resource TEXT, book INTEGER, chapter INTEGER, verse_start INTEGER, verse_end INTEGER, text TEXT);
CREATE INDEX commentary_ref ON commentary(book, chapter, verse_start);
CREATE TABLE xrefs(book INTEGER, chapter INTEGER, verse INTEGER, to_book INTEGER, to_chapter INTEGER, to_verse INTEGER,
                   to_end_chapter INTEGER, to_end_verse INTEGER, votes INTEGER);
CREATE INDEX xrefs_from ON xrefs(book, chapter, verse);
CREATE TABLE parallels(set_id INTEGER, resource TEXT, label TEXT, book INTEGER, chapter INTEGER, verse INTEGER,
                       end_chapter INTEGER, end_verse INTEGER);
CREATE INDEX parallels_ref ON parallels(book, chapter);
CREATE TABLE entities(id TEXT PRIMARY KEY, kind TEXT, name TEXT, slug TEXT, verse_count INTEGER, data TEXT);
CREATE TABLE entity_verses(entity TEXT, book INTEGER, chapter INTEGER, verse INTEGER,
                           PRIMARY KEY(book, chapter, verse, entity)) WITHOUT ROWID;
CREATE INDEX entity_verses_entity ON entity_verses(entity);
CREATE TABLE bsb_words(book INTEGER, chapter INTEGER, verse INTEGER, pos INTEGER, strongs TEXT, english TEXT,
                       PRIMARY KEY(book, chapter, verse, pos)) WITHOUT ROWID;
CREATE INDEX bsb_words_strongs ON bsb_words(strongs);
"""
PD = "Public domain"
ESV_LICENSE = ("ESV® Bible, © Crossway. Imported from the user's own personal copy for private study; "
               "not for redistribution.")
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


def fetch_helloao(cid):
    """All chapters of one bible.helloao.org commentary, cached as one JSON file: [[usfm, chapter json], ...]."""
    path = DOWNLOADS / f"helloao-{cid}.json"
    if not path.exists():
        def get(u):
            req = urllib.request.Request(helloao.API + u, headers={"User-Agent": "telos-study-importer"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code == 404:  # commentaries skip some chapters
                    return None
                raise

        urls = [f"{cid}/{b['id']}/{c}.json" for b in get(f"{cid}/books.json")["books"]
                for c in range(b["firstChapterNumber"], b["lastChapterNumber"] + 1)]
        print(f"  downloading {len(urls)} chapters of {cid}", flush=True)
        with ThreadPoolExecutor(8) as pool:
            chapters = [[u.split("/")[1], d["chapter"]] for u, d in zip(urls, pool.map(get, urls)) if d]
        path.with_suffix(".part").write_text(json.dumps(chapters, ensure_ascii=False), encoding="utf-8")
        os.replace(path.with_suffix(".part"), path)
    return json.loads(path.read_text(encoding="utf-8"))


def read_lines(path, member=None):
    if member:
        return io.TextIOWrapper(zipfile.ZipFile(path).open(member), encoding="utf-8-sig").readlines()
    return path.read_text(encoding="utf-8-sig").splitlines()


def step_lines(paths):
    for p in paths:
        yield from read_lines(fetch(stepbible.BASE + urllib.parse.quote(p)))


def add_text_bible(db, bid, name, rows, license=PD):
    db.execute("INSERT INTO bibles VALUES (?,?,?,0,?)", (bid, name, "en", license))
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


def _print_step(label):
    print(label, flush=True)


progress = _print_step  # one call per build step; the app swaps in its launch screen


def step_count():
    """How many progress() calls a full build makes."""
    return 11 + len(ebible.SOURCES) + len(helloao.COMMENTARIES)


def build(db):
    db.executescript(SCHEMA)
    progress("Berean Standard Bible")
    add_text_bible(db, "BSB", "Berean Standard Bible", bsb.parse(read_lines(fetch(bsb.URL))))
    for bid, (tid, name) in ebible.SOURCES.items():
        progress(name)
        add_text_bible(db, bid, name, ebible.parse(read_lines(fetch(ebible.url(tid)), f"{tid}_vpl.txt")))
    progress("Hebrew Old Testament")
    add_token_bible(db, "TAHOT", "Hebrew OT (STEPBible TAHOT)", "hbo",
                    stepbible.parse_tahot(step_lines(stepbible.TAHOT)))
    progress("Greek New Testament")
    add_token_bible(db, "TAGNT", "Greek NT (STEPBible TAGNT)", "grc",
                    stepbible.parse_tagnt(step_lines(stepbible.TAGNT)))
    progress("Lexicon")
    db.executemany("INSERT OR IGNORE INTO lexicon VALUES (?,?,?,?,?)",
                   stepbible.parse_lexicon(step_lines(stepbible.LEXICONS)))
    normalize_lemmas(db)
    build_phase2(db)


def normalize_lemmas(db):
    """NFC the lemma columns, so stored lemmas match typed Greek (STEP has oxia U+1F71, keyboards tonos U+03AC)."""
    db.create_function("nfc", 1, lambda s: s and unicodedata.normalize("NFC", s), deterministic=True)
    for t in ("tokens", "lexicon"):
        db.execute(f"UPDATE {t} SET lemma = nfc(lemma) WHERE lemma != nfc(lemma)")


def build_phase2(db):
    res = lambda *r: db.execute("INSERT INTO resources VALUES (?,?,?,?,?)", r)
    progress("Interlinear tables")
    res("bsb-tables", "BSB interlinear tables", "interlinear", PD, "Berean Standard Bible tables, bereanbible.com")
    db.executemany("INSERT OR REPLACE INTO bsb_words VALUES (?,?,?,?,?,?)",
                   bsb.parse_tables(read_lines(fetch(bsb.TABLES_URL))))
    progress("Cross references")
    res("openbible-xrefs", "OpenBible.info Cross References", "crossrefs", "CC BY",
        "Cross references from OpenBible.info (www.openbible.info), CC BY")
    db.executemany("INSERT INTO xrefs VALUES (?,?,?,?,?,?,?,?,?)",
                   openbible.parse(read_lines(fetch(openbible.URL), openbible.MEMBER)))
    progress("Parallel passages")
    res("eusebius", "Eusebian Canon Tables", "parallels", PD,
        "Eusebian canon tables with NRSV references, Kevin P. Edgecomb, tertullian.org (public domain)")
    res("curated-ot", "Old Testament Parallels", "parallels", PD, "Curated by Telos Study")
    sets = [("eusebius", *s) for s in parallels.parse_eusebius(
        fetch(parallels.EUSEBIUS_URL, "eusebian-canons.htm").read_text(encoding="latin-1"))]
    sets += [("curated-ot", *s) for s in parallels.parse_curated()]
    db.executemany("INSERT INTO parallels VALUES (?,?,?,?,?,?,?,?)",
                   ((i, r, label, *p) for i, (r, label, ps) in enumerate(sets, 1) for p in ps))
    res("theographic", "Theographic Bible Metadata", "entities", "CC BY-SA 4.0",
        "Theographic Bible Metadata, Robert Rouse (github.com/robertrouse/theographic-bible-metadata), CC BY-SA 4.0")
    build_entities(db)
    build_topics(db)
    for cid, (name, _, lic, attribution) in helloao.COMMENTARIES.items():
        res(cid, name, "commentary", lic, attribution)
    build_commentaries(db)
    build_search(db)


def build_entities(db):
    """Theographic people/places/events -> entities + entity_verses (replaced in place)."""
    progress("People, places and events")
    data = [json.loads(fetch(theographic.BASE + f + ".json", f"theographic-{f}.json").read_text(encoding="utf-8"))
            for f in theographic.FILES]
    entities, links = theographic.parse(*data)
    db.executescript("DELETE FROM entities; DELETE FROM entity_verses;")
    db.executemany("INSERT INTO entities VALUES (?,?,?,?,?,?)", entities)
    db.executemany("INSERT OR IGNORE INTO entity_verses VALUES (?,?,?,?)", links)


def build_topics(db):
    """Nave's Topical Bible -> topics + topic_verses (replaced in place). topic_verses.section indexes the topic's
    data list of subheadings [{title, level, see: [slug]}]; a row is one reference (verse 0 = whole chapter)."""
    progress("Topics")
    db.execute("INSERT OR REPLACE INTO resources VALUES (?,?,?,?,?)", (
        "naves", "Nave's Topical Bible", "topics", PD,
        "Nave's Topical Bible, Orville J. Nave (1896), public domain; ThML edition from the Christian Classics "
        "Ethereal Library (ccel.org)"))
    db.executescript("""DROP TABLE IF EXISTS topics; DROP TABLE IF EXISTS topic_verses;
        CREATE TABLE topics(id INTEGER PRIMARY KEY, name TEXT, slug TEXT UNIQUE, ref_count INTEGER, data TEXT);
        CREATE TABLE topic_verses(topic INTEGER, section INTEGER, book INTEGER, chapter INTEGER, verse INTEGER,
                                  end_chapter INTEGER, end_verse INTEGER);
        CREATE INDEX topic_verses_topic ON topic_verses(topic, section);
        CREATE INDEX topic_verses_ref ON topic_verses(book, chapter);""")
    for i, (name, slug, secs) in enumerate(topics.parse(fetch(topics.URL, "naves-topical-bible.xml")
                                                        .read_text(encoding="utf-8")), 1):
        db.execute("INSERT INTO topics VALUES (?,?,?,?,?)", (i, name, slug, sum(len(s["refs"]) for s in secs),
                                                            json.dumps([{k: s[k] for k in ("title", "level", "see")}
                                                                        for s in secs], ensure_ascii=False)))
        db.executemany("INSERT INTO topic_verses VALUES (?,?,?,?,?,?,?)",
                       ((i, j, *r) for j, s in enumerate(secs) for r in s["refs"]))


def build_commentaries(db):
    """helloao commentaries -> commentary rows (replaced in place)."""
    db.execute("DELETE FROM commentary")
    for cid, (name, *_) in helloao.COMMENTARIES.items():
        progress(name)
        db.executemany(f"INSERT INTO commentary VALUES ('{cid}',?,?,?,?,?)", helloao.parse(cid, fetch_helloao(cid)))


def build_search(db):
    """Phase 3: FTS5 index over every bible's verses (Bible search). Rebuilt from scratch."""
    progress("Search index")
    db.executescript("DROP TABLE IF EXISTS verses_fts; CREATE VIRTUAL TABLE verses_fts USING fts5(text, "
                     "bible UNINDEXED, book UNINDEXED, chapter UNINDEXED, verse UNINDEXED, "
                     "tokenize='unicode61 remove_diacritics 2');")
    db.execute("INSERT INTO verses_fts SELECT text, bible, book, chapter, verse FROM verses ORDER BY book, chapter, verse")
    build_word_index(db)


def build_esv(db, pdf):
    """The user's own ESV PDF -> bible 'ESV' (replaced in place) + its rows of the search index."""
    rows = list(esv.parse(pdf))  # not a full-build step, so no progress() (see step_count)
    if not rows:
        raise SystemExit(f"no ESV verses found in {pdf}")
    db.execute("DELETE FROM bibles WHERE id='ESV'")
    db.execute("DELETE FROM verses WHERE bible='ESV'")
    add_text_bible(db, "ESV", "English Standard Version", rows, ESV_LICENSE)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='verses_fts'").fetchone():
        db.execute("DELETE FROM verses_fts WHERE bible='ESV'")
        db.execute("INSERT INTO verses_fts SELECT text, bible, book, chapter, verse FROM verses WHERE bible='ESV' "
                   "ORDER BY book, chapter, verse")
    print(f"  ESV: {len(rows)} verses")


def build_word_index(db):
    """English word -> Strong's index from the BSB interlinear (`/api/lexicon/search`). Rebuilt from scratch."""
    progress("Word index")
    db.executescript("DROP TABLE IF EXISTS bsb_english; CREATE TABLE bsb_english(word TEXT, strongs TEXT, n INTEGER, "
                     "PRIMARY KEY(word, strongs)) WITHOUT ROWID;")
    counts = {}
    for s, eng, n in db.execute("SELECT strongs, english, count(*) FROM bsb_words GROUP BY strongs, english"):
        for w in set(re.findall(r"[a-z]+", eng.lower())):
            counts[w, s] = counts.get((w, s), 0) + n
    db.executemany("INSERT INTO bsb_english VALUES (?,?,?)", ((w, s, n) for (w, s), n in counts.items()))


def main():
    parts = {"--index": build_search, "--entities": build_entities, "--commentaries": build_commentaries,
             "--topics": build_topics, "--normalize": normalize_lemmas}
    if "--esv" in sys.argv:
        i = sys.argv.index("--esv") + 1
        if i >= len(sys.argv) or not os.path.isfile(sys.argv[i]):
            raise SystemExit("usage: telos-import --esv <path to your ESV pdf>")
        parts["--esv"] = lambda db: build_esv(db, sys.argv[i])
    if any(a in parts for a in sys.argv):  # refresh part(s) of an existing library in place
        with sqlite3.connect(LIBRARY_DB) as db:
            for a in sys.argv:
                if a in parts:
                    parts[a](db)
        return 0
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
        for t in ("lexicon", "bsb_words", "xrefs", "parallels", "entities", "entity_verses", "commentary", "topics",
                  "topic_verses"):
            print(f"  {t}: {db.execute(f'SELECT count(*) FROM {t}').fetchone()[0]} rows")
    finally:
        db.close()
    os.replace(tmp, LIBRARY_DB)
    print(f"Wrote {LIBRARY_DB} ({LIBRARY_DB.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
