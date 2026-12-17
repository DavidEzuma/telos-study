"""Berean Standard Bible (public domain): plain text, one verse per line: 'Genesis 1:1<TAB>text'."""
import re

from telos.refs import find_book

URL = "https://bereanbible.com/bsb.txt"
_LINE = re.compile(r"^(.+?) (\d+):(\d+)\t(.*)$")


TABLES_URL = "https://bereanbible.com/bsb_tables.tsv"
_SKIP = {"", "-", "vvv", ". . ."}  # untranslated / rendered with a neighbouring word


def parse_tables(lines):
    """BSB interlinear tables (public domain), one original-language word per row in Hebrew/Greek order.
    Cols: 2 BSB Sort, 10 Str Heb, 11 Str Grk, 12 VerseId ('Genesis 1:1', only on a verse's first row),
    18 BSB version (the English rendering of this word). Yield (book, ch, v, bsb_sort, strongs, english)."""
    ref = None
    for line in lines:
        f = line.rstrip("\r\n").split("\t")
        if len(f) < 19 or not f[2].isdigit():
            continue
        if f[12]:
            m = re.match(r"^(.+?) (\d+):(\d+)$", f[12].strip())
            ref = (find_book(m[1]), int(m[2]), int(m[3]))
        s = f"H{int(f[10]):04d}" if f[10].isdigit() else f"G{int(f[11]):04d}" if f[11].isdigit() else None
        eng = f[18].strip()
        if ref and s and eng not in _SKIP:
            yield *ref, int(f[2]), s, eng


def parse(lines):
    """Yield (book, chapter, verse, text). BSB already uses English (KJV-style) versification."""
    for line in lines:
        m = _LINE.match(line.rstrip("\r\n"))
        if m and m[4].strip():
            yield find_book(m[1]), int(m[2]), int(m[3]), m[4].strip()
