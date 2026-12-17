"""OpenBible.info cross references (CC BY): 'From Verse<TAB>To Verse<TAB>Votes', OSIS refs, e.g.
'Gen.1.1<TAB>John.1.1-John.1.3<TAB>390'. KJV versification."""
from telos.refs import RefError, find_book

URL = "https://a.openbible.info/data/cross-references.zip"
MEMBER = "cross_references.txt"


def _osis(s):
    b, c, v = s.split(".")
    return find_book(b), int(c), int(v)


def parse(lines):
    """Yield (book, ch, v, to_book, to_ch, to_v, to_end_ch, to_end_v, votes); cross-book ranges are cut at the start book."""
    for line in lines:
        f = line.rstrip("\r\n").split("\t")
        if len(f) < 3 or not f[2].lstrip("-").isdigit():
            continue  # header
        try:
            start, _, end = f[1].partition("-")
            tb, tc, tv = _osis(start)
            eb, ec, ev = _osis(end) if end else (tb, tc, tv)
            yield (*_osis(f[0]), tb, tc, tv, *((ec, ev) if eb == tb else (tc, tv)), int(f[2]))
        except (RefError, ValueError):
            continue
