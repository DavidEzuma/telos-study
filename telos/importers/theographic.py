"""Theographic Bible Metadata (CC BY-SA 4.0, Robert Rouse): Airtable-style JSON exports
[{id: 'rec…', fields: {…, verses: ['rec…']}}]. verses.json maps verse record ids to OSIS refs ('Gen.1.1').

Entities keep the Theographic record id (link fields in `data` refer to the same ids), so the Factbook can
follow father/mother/participants/locations later without a second import.
"""
import json
import re

from telos.refs import find_book

BASE = "https://raw.githubusercontent.com/robertrouse/theographic-bible-metadata/master/json/"
FILES = ("people", "places", "events", "verses")
KINDS = {"people": ("person", "displayTitle"), "places": ("place", "displayTitle"), "events": ("event", "title")}
# UTF-8 bytes read as cp1252 ('â€œ' for '“', 'Ã©' for 'é'): a lead byte + as many continuation bytes as it needs.
_CONT = ("[\u0080-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013\u2014\u2018-\u201e"
         "\u2020-\u2022\u2026\u2030\u2039\u203a\u20ac\u2122]")
_MOJIBAKE = re.compile(f"[\u00c2-\u00df]{_CONT}|[\u00e0-\u00ef]{_CONT}{{2}}|[\u00f0-\u00f4]{_CONT}{{3}}")


def _unmojibake(m):
    try:
        # chars cp1252 leaves undefined (\x81 \x8d \x8f \x90 \x9d) survive mis-decoding as themselves
        return bytes(ord(c) if ord(c) < 256 else c.encode("cp1252")[0] for c in m[0]).decode("utf-8")
    except UnicodeError:  # not actually double-encoded (e.g. a real 'Â»'): keep it
        return m[0]


def clean(x):
    """Repair double-encoded UTF-8 and the source's lost non-breaking spaces ('1\ufffdSamuel', U+00A0) -> ' '.
    Strings, and lists/dicts of them, recursively."""
    if isinstance(x, str):
        return _MOJIBAKE.sub(_unmojibake, x).replace("\ufffd", " ").replace("\xa0", " ")
    if isinstance(x, list):
        return [clean(v) for v in x]
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    return x


def parse(people, places, events, verses):
    """Each arg is the decoded JSON list. Return (entities, links):
    entities = [(id, kind, name, slug, verse_count, data_json)], links = [(entity, book, ch, v)]."""
    refs = {}
    for r in verses:
        b, c, v = r["fields"]["osisRef"].split(".")
        refs[r["id"]] = (find_book(b), int(c), int(v))
    entities, links = [], []
    for src, recs in (("people", people), ("places", places), ("events", events)):
        kind, name_field = KINDS[src]
        for r in recs:
            f = clean(r["fields"])
            vs = sorted({refs[x] for x in f.get("verses", []) if x in refs})
            data = {k: v for k, v in f.items() if k != "verses" and "(from" not in k}
            name = f.get(name_field) or f.get("name") or f.get("title") or r["id"]
            entities.append((r["id"], kind, name, f.get("slug") or f.get("personLookup") or f.get("placeLookup"),
                             len(vs), json.dumps(data, ensure_ascii=False)))
            links += [(r["id"], *ref) for ref in vs]
    return entities, links
