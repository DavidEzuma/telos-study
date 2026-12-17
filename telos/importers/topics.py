"""Nave's Topical Bible (Orville J. Nave, 1896; public domain): CCEL's ThML edition, the same file CrossWire's
public-domain Nave module (v3.0) is built from.

<term>NAME</term><def> holds <p class="index2|3|4"> subheadings ('–Lineage of', '.Daily, in the morning'); their
<scripRef parsed="|Exod|6|16|6|20"> carry OSIS refs (0 = none, so '|Ps|24|0|0|0' is the whole chapter) and their
<a href="bible.c.html?term=children"> link other topics ('See CHILDREN'). Apocrypha refs (Wis, PrAzar) are dropped.
"""
import html
import re
import urllib.parse

from telos.books import BOOKS
from telos.refs import RefError, _validate, make_ref, span

URL = "https://www.ccel.org/ccel/nave/bible.xml"
_OSIS = {b.osis: b.num for b in BOOKS}
_SMALL = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with"}
_ENTRY = re.compile(r"<term[^>]*>(.*?)</term>\s*<def[^>]*>(.*?)</def>", re.S)
_PARA = re.compile(r'<p class="index(\d)"[^>]*>(.*?)</p>', re.S)
_REF = re.compile(r'<scripRef[^>]*parsed="\|(\w+)\|(\d+)\|(\d+)\|(\d+)\|(\d+)"[^>]*>.*?</scripRef>', re.S)
_LINK = re.compile(r'<a href="[^"]*[?&]term=([^"&]*)"[^>]*>(.*?)</a>', re.S)


def _text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def title(name):
    """'GOD, LOVE OF' -> 'God, Love of'; "LORD'S SUPPER" -> "Lord's Supper"."""
    return re.sub(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)?",
                  lambda m: m[0].lower() if m.start() and m[0].lower() in _SMALL else m[0].capitalize(), name)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _span(osis, c, v, ec, ev):
    """parsed="|Book|c|v|ec|ev" fields -> (book, chapter, verse, end_chapter, end_verse), None if not canonical."""
    if osis not in _OSIS:
        return None
    try:
        ref = make_ref(_OSIS[osis], int(c), int(v), int(ec) or None, int(ev) or None)
        _validate(ref)
        return span(ref)
    except (RefError, IndexError):
        return None


def _label(p):
    """Subheading text (what precedes its first reference; after it come only refs and 'with' joins), and whether
    it is only a 'See X' pointer."""
    t = re.sub(r"^[–\-.\s]+|[\s;,:]+$", "", _text(p.split("<scripRef", 1)[0]))
    bare = _text(_LINK.sub("", _REF.sub("", p)))
    return t, bool(_LINK.search(p)) and bool(re.fullmatch(r"(\W|see|also|and)*", bare, re.I))


def parse(text):
    """ThML -> [(name, slug, sections)], sections = [{title, level (1-3), see: [slug], refs: [span]}].
    Entries with the same name merge; links resolve to a topic by name, else by the part before the first comma
    ('priest, high' -> Priest). A pure 'See X' line keeps no title once X resolves."""
    topics = {}
    for term, body in _ENTRY.findall(text):
        secs = topics.setdefault(title(_text(term)), [])
        for level, p in _PARA.findall(body):
            refs = [s for s in (_span(*m) for m in _REF.findall(p)) if s]
            links = [urllib.parse.unquote_plus(t).strip().lower() for t, _ in _LINK.findall(p)]
            label, pointer = _label(p)
            secs.append({"title": label, "level": max(int(level) - 1, 1), "see": links, "refs": refs, "ptr": pointer})
    names = {n.lower(): slug(n) for n in topics}
    for secs in topics.values():
        for s in secs:
            s["see"] = list(dict.fromkeys(
                x for x in (names.get(t) or names.get(t.split(",")[0].strip()) for t in s["see"]) if x))
            if s.pop("ptr") and s["see"]:
                s["title"] = ""
    return [(n, slug(n), [s for s in secs if s["title"] or s["see"] or s["refs"]]) for n, secs in topics.items()]
