"""User PDF books in user.sqlite: text per page (pdf_page + FTS5 pdf_fts) and the Bible references cited in it
(ref_index, one row per citation per chapter). Functions take a user.sqlite connection (or the library connection
with user.sqlite attached: table names are unique across both files, so unqualified names resolve).
"""
import re
from pathlib import Path

from pypdf import PdfReader

from telos.books import book
from telos.refs import RefError, parse_ref, span
from telos.userdata import now

# Candidate citation: [1-3|I-III] Book[.] chapter:verse[-verse | -chapter:verse]. parse_ref validates the rest.
CITE = re.compile(r"\b(?:(?:[123]|I{1,3})\s?)?[A-Z][a-z]{1,14}\.?\s+\d{1,3}[:.]\d{1,3}"
                  r"(?:\s*[-–]\s*\d{1,3}(?:[:.]\d{1,3})?)?")
# Chapter-only citation: 'Romans 8', 'Rom. 9–11', '1 John 3'. No verse may follow ('Rom 8:28' is CITE's).
CHAPTER = re.compile(r"(?<![\w:.])((?:[123]|I{1,3})\s?)?([A-Z][a-z]{1,14})\.?\s+\d{1,3}(?:\s*[-–]\s*\d{1,3})?"
                     r"(?![\d%:]|\.\d|\s*[-–]\s*\d)")
# Book names that are also everyday words or first names ('Mark 2 points', 'Job 1 of 3', 'John 3 years'):
# a bare chapter after one counts only in citation context, i.e. after '(', ';', 'cf.' or 'see'.
NAMEY = {"mark", "job", "acts", "numbers", "judges", "kings", "lamentations", "revelation", "song", "amos", "ruth",
         "daniel", "john", "jn", "james", "jude", "hosea", "joel", "jonah", "matthew", "luke", "peter", "timothy",
         "titus", "samuel", "esther", "ezra", "micah", "nahum", "joshua", "chronicles", "mal", "dan", "job"}
CONTEXT = re.compile(r"(?:\(|;|\bcf\.?|\bsee)\s*$", re.I)
EXCERPT = 300


def scan(text):
    """[(ref, char offset)] for every valid Bible reference in text, in text order."""
    out, taken = [], []
    for m in CITE.finditer(text):
        try:
            out.append((parse_ref(m[0]), m.start()))
            taken.append(m.span())
        except RefError:
            pass
    for m in CHAPTER.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in taken):
            continue
        if not m[1] and m[2].lower() in NAMEY and not CONTEXT.search(text[max(0, m.start() - 8):m.start()]):
            continue
        try:
            out.append((parse_ref(m[0]), m.start()))
        except RefError:
            pass
    return sorted(out, key=lambda x: x[1])


def _rows(bid, page, text):
    for ref, pos in scan(text):
        b, c, v, ec, ev = span(ref)
        for ch in range(c, ec + 1):  # cross-chapter citations: one row per chapter
            yield bid, page, b, ch, v if ch == c else 0, ev if ch == ec else book(b).verses[ch - 1], pos


def _text(page):
    try:
        return re.sub(r"[ \t]+", " ", page.extract_text() or "")
    except Exception:  # one broken page must not sink the import
        return ""


def import_pdf(db, path, title=None):
    """Read a local PDF, store its pages and citations. ValueError if it is not a readable PDF."""
    p = Path(path or "").expanduser()
    if p.suffix.lower() != ".pdf" or not p.is_file():
        raise ValueError(f"Not a PDF file: {path}")
    try:
        reader = PdfReader(p)
        pages = [_text(pg) for pg in reader.pages]
        title = title or (reader.metadata and reader.metadata.title) or p.stem
    except Exception as e:
        raise ValueError(f"Cannot read PDF: {e}")
    with db:
        bid = db.execute("INSERT INTO pdf_books(title, path, pages, added) VALUES (?,?,?,?)",
                         (title, str(p.resolve()), len(pages), now())).lastrowid
        db.executemany("INSERT INTO pdf_page(book, page, text) VALUES (?,?,?)",
                       [(bid, n, t) for n, t in enumerate(pages, 1)])
        db.execute("INSERT INTO pdf_fts(rowid, text) SELECT rowid, text FROM pdf_page WHERE book = ?", (bid,))
        db.executemany("INSERT INTO ref_index VALUES (?,?,?,?,?,?,?)",
                       [r for n, t in enumerate(pages, 1) for r in _rows(bid, n, t)])
    return get_book(db, bid)


def get_book(db, bid):
    r = db.execute("SELECT b.*, (SELECT count(*) FROM ref_index WHERE resource = b.id) refs FROM pdf_books b "
                   "WHERE id = ?", (bid,)).fetchone()
    return r and {**dict(r), "kind": "pdf"}


def list_books(db):
    return [{**dict(r), "kind": "pdf"} for r in db.execute("SELECT * FROM pdf_books ORDER BY title COLLATE NOCASE")]


def delete_book(db, bid):
    with db:
        db.execute("INSERT INTO pdf_fts(pdf_fts, rowid, text) SELECT 'delete', rowid, text FROM pdf_page WHERE book = ?",
                   (bid,))
        db.execute("DELETE FROM pdf_page WHERE book = ?", (bid,))
        db.execute("DELETE FROM ref_index WHERE resource = ?", (bid,))
        return db.execute("DELETE FROM pdf_books WHERE id = ?", (bid,)).rowcount > 0


def get_page(db, bid, n):
    """{book, title, page, pages, text, refs: [{ref, pos}]} or None."""
    b = get_book(db, bid)
    r = b and db.execute("SELECT text FROM pdf_page WHERE book = ? AND page = ?", (bid, n)).fetchone()
    if not r:
        return None
    return {"book": bid, "title": b["title"], "page": n, "pages": b["pages"], "text": r["text"],
            "refs": [{"ref": ref, "pos": pos} for ref, pos in scan(r["text"])]}


def excerpt(db, bid, page, pos):
    """~300 chars of page text around a character offset."""
    r = db.execute("SELECT text FROM pdf_page WHERE book = ? AND page = ?", (bid, page)).fetchone()
    t = r["text"] if r else ""
    a = max(0, pos - EXCERPT // 3)
    return ("…" if a else "") + " ".join(t[a:a + EXCERPT].split()) + ("…" if a + EXCERPT < len(t) else "")


def citing(db, b, lo, hi):
    """Pages citing any verse of book b in chapter*1000+verse range lo..hi; most citations of it first."""
    rows = db.execute(
        "SELECT r.resource, p.title, r.page, count(*) n, min(r.pos) pos FROM ref_index r "
        "JOIN pdf_books p ON p.id = r.resource WHERE r.book = ? AND r.chapter BETWEEN ? AND ? "
        "AND r.chapter*1000 + r.verse_end >= ? AND r.chapter*1000 + r.verse_start <= ? "
        "GROUP BY r.resource, r.page ORDER BY n DESC, p.title, r.page", (b, lo // 1000, hi // 1000, lo, hi))
    return [{"book": r["resource"], "title": r["title"], "page": r["page"], "count": r["n"], "pos": r["pos"]}
            for r in rows]


def fill(db, items):
    """Swap each item's citation offset for an excerpt (done after paging: excerpts cost a page read each)."""
    for it in items:
        it["excerpt"] = excerpt(db, it["book"], it["page"], it.pop("pos"))
    return items
