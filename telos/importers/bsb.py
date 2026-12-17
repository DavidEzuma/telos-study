"""Berean Standard Bible (public domain): plain text, one verse per line: 'Genesis 1:1<TAB>text'."""
import re

from telos.refs import find_book

URL = "https://bereanbible.com/bsb.txt"
_LINE = re.compile(r"^(.+?) (\d+):(\d+)\t(.*)$")


def parse(lines):
    """Yield (book, chapter, verse, text). BSB already uses English (KJV-style) versification."""
    for line in lines:
        m = _LINE.match(line.rstrip("\r\n"))
        if m and m[4].strip():
            yield find_book(m[1]), int(m[2]), int(m[3]), m[4].strip()
