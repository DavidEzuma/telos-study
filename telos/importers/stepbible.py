"""STEPBible-Data (CC BY 4.0, STEPBible.org): TAHOT / TAGNT word-by-word files, TBESH / TBESG lexicons.

Word line: '<Bk>.<ch>.<v>[alt refs]#<nn>=<type><TAB>...'.
- TAHOT ref is 'Eng(Heb)', e.g. Psa.51.1(51.3) -> we keep the English (KJV) ref. Psalm superscriptions are
  English verse 0 (Psa.3.0(3.1)) and are kept as verse 0. Type X (LXX-based additions) is skipped.
- TAGNT ref is NRSV numbering with the KJV ref in [..] where it differs -> we use the [KJV] ref.
  Only words in the NA28/NA27 text are kept (type starts with N/n); TR/Byzantine-only words are dropped.
"""
import re

from telos.refs import find_book

BASE = "https://raw.githubusercontent.com/STEPBible/STEPBible-Data/master/"
TAHOT = [f"Translators Amalgamated OT+NT/TAHOT {r} - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt"
         for r in ("Gen-Deu", "Jos-Est", "Job-Sng", "Isa-Mal")]
TAGNT = [f"Translators Amalgamated OT+NT/TAGNT {r} - Translators Amalgamated Greek NT - STEPBible.org CC-BY.txt"
         for r in ("Mat-Jhn", "Act-Rev")]
LEXICONS = [
    "Lexicons/TBESH - Translators Brief lexicon of Extended Strongs for Hebrew - STEPBible.org CC BY.txt",
    "Lexicons/TBESG - Translators Brief lexicon of Extended Strongs for Greek - STEPBible.org CC BY.txt",
]

_REF = re.compile(r"^(\w{3})\.(\d+)\.(\d+)([^#]*)#\d+=(\S+)$")
_KJV = re.compile(r"\[(\d+)\.(\d+)")


def _words(lines):
    """Yield (book, chapter, verse, type, fields) for word lines."""
    for line in lines:
        f = line.rstrip("\r\n").split("\t")
        m = _REF.match(f[0])
        if not m or len(f) < 6:
            continue
        ch, v = m[2], m[3]
        if k := _KJV.search(m[4]):
            ch, v = k[1], k[2]
        yield find_book(m[1]), int(ch), int(v), m[5], f


def parse_tahot(lines):
    """Yield (book, ch, v, surface, lemma, strongs, morph, gloss)."""
    for b, c, v, typ, f in _words(lines):
        if typ.startswith("X"):
            continue
        s = re.search(r"\{(H\d+\w?)\}", f[4]) or re.search(r"(H\d+\w?)", f[4])
        x = f[11] if len(f) > 11 else ""
        lem = re.search(r"\{H\w+=([^=}]+)", x) or re.search(r"H\w+=([^=/]+)", x)
        yield (b, c, v, re.sub(r"[/\\]", "", f[1]), lem and lem[1], s and s[1],
               f[5], f[3].replace("/ ", " ").replace("/", ""))


def parse_tagnt(lines):
    """Yield (book, ch, v, surface, lemma, strongs, morph, gloss)."""
    for b, c, v, typ, f in _words(lines):
        if typ[0] not in "Nn":
            continue
        strongs, _, morph = f[3].partition("=")
        yield (b, c, v, f[1].split(" (")[0].replace("¶", ""), f[4].split("=")[0],
               strongs.split("«")[-1], morph, f[2])


def parse_lexicon(lines):
    """Yield (strongs, lemma, translit, gloss, definition) keyed by disambiguated Strong's (e.g. H0001G)."""
    for line in lines:
        f = line.rstrip("\r\n").split("\t")
        if len(f) > 7 and re.match(r"[HG]\d{4}", f[0]):
            yield f[1].split("=")[0].strip(), f[3], f[4], f[6], f[7].strip()
