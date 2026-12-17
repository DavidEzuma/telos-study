"""Theographic Bible Metadata (CC BY-SA 4.0, Robert Rouse): Airtable-style JSON exports
[{id: 'rec…', fields: {…, verses: ['rec…']}}]. verses.json maps verse record ids to OSIS refs ('Gen.1.1').

Entities keep the Theographic record id (link fields in `data` refer to the same ids), so the Factbook can
follow father/mother/participants/locations later without a second import.
"""
import json

from telos.refs import find_book

BASE = "https://raw.githubusercontent.com/robertrouse/theographic-bible-metadata/master/json/"
FILES = ("people", "places", "events", "verses")
KINDS = {"people": ("person", "displayTitle"), "places": ("place", "displayTitle"), "events": ("event", "title")}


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
            f = r["fields"]
            vs = sorted({refs[x] for x in f.get("verses", []) if x in refs})
            data = {k: v for k, v in f.items() if k != "verses" and "(from" not in k}
            name = f.get(name_field) or f.get("name") or f.get("title") or r["id"]
            entities.append((r["id"], kind, name, f.get("slug") or f.get("personLookup") or f.get("placeLookup"),
                             len(vs), json.dumps(data, ensure_ascii=False)))
            links += [(r["id"], *ref) for ref in vs]
    return entities, links
