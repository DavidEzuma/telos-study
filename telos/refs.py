"""Bible reference parser/formatter. Ref = {book, chapter, verse?, endChapter?, endVerse?}."""
import re

from telos.books import ALIASES, BOOKS, book, norm

_ORD = {"first": "1", "second": "2", "third": "3", "1st": "1", "2nd": "2", "3rd": "3", "i": "1", "ii": "2", "iii": "3"}
_RX = re.compile(
    r"^\s*(?:(first|second|third|1st|2nd|3rd|iii|ii|i)\s+|([123])\s*)?"  # ordinal prefix
    r"([a-z][a-z.\s]*?)\.?\s*"  # book name
    r"(?:(\d+)(?:\s*[:.]\s*(\d+))?"  # chapter[:verse]
    r"(?:\s*[-–—]\s*(\d+)(?:\s*[:.]\s*(\d+))?)?)?\s*$",  # -end[:verse]
    re.I,
)


class RefError(ValueError):
    pass


def find_book(text):
    """Book number for a name/abbreviation, or raise RefError."""
    key = norm(text)
    if key in ALIASES:
        return ALIASES[key]
    hits = [b.num for b in BOOKS if norm(b.name).startswith(key)] if key else []
    if len(hits) == 1:
        return hits[0]
    raise RefError(f"Ambiguous book: {text}" if hits else f"Unknown book: {text}")


def book_matches(prefix):
    """Books whose name/alias starts with prefix (for suggestions)."""
    key = norm(prefix)
    if not key:
        return []
    nums = {n for a, n in ALIASES.items() if a.startswith(key)}
    return [b for b in BOOKS if b.num in nums]


def parse_ref(text):
    m = _RX.match(text or "")
    if not m:
        raise RefError(f"Not a reference: {text!r}")
    ordw, digit, name, a, b, c, d = m.groups()
    prefix = _ORD[ordw.lower()] if ordw else (digit or "")
    num = find_book(prefix + name)
    bk = book(num)
    a, b, c, d = (int(x) if x else None for x in (a, b, c, d))

    if a is None:
        ref = {"book": num, "chapter": 1}
    elif bk.chapters == 1 and b is None:  # Jude 5, Jude 3-5: numbers are verses
        ref = {"book": num, "chapter": 1, "verse": a}
        if c is not None:
            if d is not None:
                raise RefError("Bad range")
            ref["endVerse"] = c
    elif b is None:  # chapter, chapter-range, or chapter-chapter:verse
        ref = {"book": num, "chapter": a}
        if c is not None and d is None:
            ref["endChapter"] = c
        elif c is not None:
            ref.update(verse=1, endChapter=c, endVerse=d)
    else:
        ref = {"book": num, "chapter": a, "verse": b}
        if c is not None and d is None:
            ref["endVerse"] = c
        elif c is not None:
            ref.update(endChapter=c, endVerse=d)
    if ref.get("endChapter") == ref["chapter"] and "endVerse" in ref:
        del ref["endChapter"]
    _validate(ref)
    return ref


def parse_refs(text):
    """'John 3:16, 18; Rom 8' -> [Ref]. Bare numbers continue the previous book (and chapter, after a verse)."""
    out = []
    for part in filter(None, (p.strip() for p in re.split(r"[;,]", text or ""))):
        if out and re.fullmatch(r"[\d:.\s\-–—]+", part):
            prev, bk = out[-1], book(out[-1]["book"])
            if not re.search(r"[:.]", part) and prev.get("verse") is not None and bk.chapters > 1:
                part = f"{prev.get('endChapter', prev['chapter'])}:{part}"
            part = f"{bk.name} {part}"
        out.append(parse_ref(part))
    if not out:
        raise RefError("Empty reference")
    return out


def _validate(ref):
    bk = book(ref["book"])

    def check(ch, v):
        if not 1 <= ch <= bk.chapters:
            raise RefError(f"{bk.name} has {bk.chapters} chapter(s)")
        if v is not None and not 1 <= v <= bk.verses[ch - 1]:
            raise RefError(f"{bk.name} {ch} has {bk.verses[ch - 1]} verses")

    ch, v = ref["chapter"], ref.get("verse")
    check(ch, v)
    ech, ev = ref.get("endChapter", ch), ref.get("endVerse")
    if "endChapter" in ref or ev is not None:
        check(ech, ev)
        if (ech, ev or 0) < (ch, v or 0):
            raise RefError("Range end before start")


def span(ref):
    """(book, chapter, verse, endChapter, endVerse) with whole chapters filled in; chapters start at verse 0
    so Psalm titles and chapter introductions are included."""
    bk = book(ref["book"])
    ch, v = ref["chapter"], ref.get("verse")
    ech = ref.get("endChapter", ch)
    if v is None:
        return bk.num, ch, 0, ech, bk.verses[ech - 1]
    return bk.num, ch, v, ech, ref.get("endVerse") or (bk.verses[ech - 1] if "endChapter" in ref else v)


def make_ref(b, c, v=0, ec=None, ev=None):
    """Inverse of span(): Ref dict from columns; verse 0 through the last verse = whole chapter(s)."""
    ec = ec or c
    if not v and (ev is None or ev >= book(b).verses[ec - 1]):
        return {"book": b, "chapter": c, **({"endChapter": ec} if ec != c else {})}
    ref = {"book": b, "chapter": c, "verse": v or 1}
    if ec != c:
        ref.update(endChapter=ec, endVerse=ev)
    elif ev and ev != ref["verse"]:
        ref["endVerse"] = ev
    return ref


def format_ref(ref):
    bk = book(ref["book"])
    ch, v = ref["chapter"], ref.get("verse")
    ech, ev = ref.get("endChapter"), ref.get("endVerse")
    single = bk.chapters == 1
    name = "Psalm" if bk.osis == "Ps" and not ech else bk.name
    if v is None:
        s = name if single else f"{name} {ch}"
        return f"{s}–{ech}" if ech else s
    s = f"{name} {v}" if single else f"{name} {ch}:{v}"
    if ech and ech != ch:
        return f"{s}–{ech}:{ev}"
    return f"{s}–{ev}" if ev else s
