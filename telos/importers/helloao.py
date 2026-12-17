"""Public-domain / open commentaries from the Free Use Bible API (bible.helloao.org).

One JSON per chapter: {chapter: {number, introduction?, content: [{type: 'verse', number, content: [str, ...]}]}}.
An entry is keyed by its first verse only. Sectioned commentaries (span=True) run until the next entry starts;
Tyndale notes cover their own verse, or the range in their leading label ('3:16-18 ...').
Chapter introductions are stored as verse 0..0.
"""
import re

from telos.books import book
from telos.importers.theographic import clean
from telos.refs import find_book

API = "https://bible.helloao.org/api/c/"
# id -> (name, span, license, attribution)
COMMENTARIES = {
    "matthew-henry": ("Matthew Henry's Commentary", True, "Public domain",
                      "Matthew Henry, Commentary on the Whole Bible (1706); text via bible.helloao.org"),
    "jamieson-fausset-brown": ("Jamieson-Fausset-Brown Commentary", True, "Public domain",
                               "Jamieson, Fausset & Brown, Commentary Critical and Explanatory (1871); via bible.helloao.org"),
    "john-gill": ("John Gill's Exposition", True, "Public domain",
                  "John Gill, Exposition of the Bible (1746-63); via bible.helloao.org"),
    "tyndale": ("Tyndale Open Study Notes", False, "CC BY-SA 4.0",
                "Tyndale Open Study Notes, Tyndale House Publishers (tyndaleopenresources.com); via bible.helloao.org"),
}


def _clean(text):
    """Shared repair (double-encoded UTF-8, lost nbsp) + JFB's mangled broken bar: 'CÃ&brvbrsarea' = 'Ã¦' = 'æ'."""
    return clean(text.replace("&brvbr", "\u00a6"))


_LABEL = re.compile(r"^\s*\d+:(\d+)[-–](\d+)\b")


def parse(cid, chapters):
    """chapters: [(usfm book id, chapter json)]. Yield (book, ch, verse_start, verse_end, text)."""
    span = COMMENTARIES[cid][1]
    for usfm, data in chapters:
        b, ch = find_book(usfm), data["number"]
        last = book(b).verses[ch - 1] if ch <= book(b).chapters else 999
        if (intro := _clean(data.get("introduction") or "").strip()):
            yield b, ch, 0, 0, intro
        entries = [(e["number"], _clean("\n".join(x for x in e["content"] if isinstance(x, str))).strip())
                   for e in data["content"] if e.get("type") == "verse"]
        entries = [e for e in entries if e[1]]
        for i, (v, text) in enumerate(entries):
            if span:
                end = entries[i + 1][0] - 1 if i + 1 < len(entries) else last
            else:
                m = _LABEL.match(text)
                end = int(m[2]) if m and int(m[1]) == v else v
            yield b, ch, v, max(v, end), text
