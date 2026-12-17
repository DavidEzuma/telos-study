import sqlite3

import pytest
from fastapi.testclient import TestClient

from telos import guides, library
from telos.importers import SCHEMA
from telos.server import create_app

H = {"X-Telos-Token": "t"}
XREF_TARGETS = [(45, 5, 8, 0, 0, 100), (62, 4, 9, 0, 0, 200), (43, 3, 17, 0, 0, 500),  # 3:17 is in-key for 3:16-17
                *[(19, 1, v, 0, 0, 10 - v) for v in range(1, 7)]]


@pytest.fixture
def lib(tmp_path):
    path = tmp_path / "library.sqlite"
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO verses VALUES ('BSB',?,?,?,?)", [
        (43, 3, 16, "For God so loved the world"), (43, 3, 17, "For God did not send His Son"),
        (45, 5, 8, "But God proves His love"), (62, 4, 9, "This is how God's love was revealed"),
        (62, 4, 8, "God is love."), (62, 4, 16, "God is love;"), (43, 13, 35, "By this all men will know")])
    toks = [(43, 3, 16, 1, "ἠγάπησεν", "ἀγαπάω", "G0025", "V-AAI-3S"), (43, 3, 16, 2, "ὁ", "ὁ", "G3588", "T-NSM"),
            (43, 3, 16, 3, "θεὸς", "θεός", "G2316", "N-NSM-T"), (43, 3, 17, 1, "θεὸς", "θεός", "G2316", "N-NSM-T"),
            *[(43, 3, 17, p, "λόγος", "λόγος", "G3056", "N-NSM") for p in range(2, 33)],  # 31x: hidden
            (62, 4, 8, 1, "ἀγάπη", "ἀγάπη", "G0026", "N-NSF"), (62, 4, 16, 1, "ἀγάπη", "ἀγάπη", "G0026", "N-NSF"),
            (43, 13, 35, 1, "ἀγάπην", "ἀγάπη", "G0026", "N-ASF")]
    db.executemany("INSERT INTO tokens VALUES ('TAGNT',?,?,?,?,?,?,?,?,'')", toks)
    db.executemany("INSERT INTO tokens VALUES ('TAHOT',?,?,?,?,?,?,?,?,'')", [
        (19, 136, 1, 1, "חַסְדּֽוֹ", "חֶסֶד", "H2617A", "HNcmsc/Sp3ms"), (1, 24, 12, 1, "חֶסֶד", "חֶסֶד", "H2617A", "HNcmsa"),
        (3, 20, 17, 1, "חֶסֶד", "חֶסֶד", "H2617B", "HNcmsa")])
    db.executemany("INSERT INTO lexicon VALUES (?,?,?,?,?)", [
        ("G0025", "ἀγαπάω", "agapaō", "to love", "<b>to love</b>"), ("G0026", "ἀγάπη", "agapē", "love", "<b>love</b> " * 300),
        ("G2316", "θεός", "theos", "God", "God"), ("H2617A", "חֶסֶד", "che.sed", "kindness", "goodness, see H2616"),
        ("H2617B", "חֶסֶד", "che.sed", "shame", "a reproach"), ("H2616", "חָסַד", "cha.sad", "be kind", "to be kind")])
    db.executemany("INSERT INTO bsb_words VALUES (?,?,?,?,?,?)", [
        (62, 4, 8, 3, "G0026", "love"), (62, 4, 16, 3, "G0026", "[the] love"), (43, 13, 35, 9, "G0026", "Love,"),
        (19, 136, 1, 5, "H2617", "loving devotion"), (1, 24, 12, 7, "H2617", "loving devotion"),
        (3, 20, 17, 4, "H2617", "a disgrace")])
    db.executemany("INSERT INTO resources VALUES (?,?,'commentary','PD','')",
                   [("matthew-henry", "Matthew Henry"), ("tyndale", "Tyndale Notes")])
    db.executemany("INSERT INTO commentary VALUES (?,?,?,?,?,?)", [
        ("tyndale", 43, 3, 16, 16, "3:16 loved"), ("matthew-henry", 43, 3, 1, 21, "Nicodemus"),
        ("matthew-henry", 43, 3, 0, 0, "intro"), ("matthew-henry", 43, 3, 22, 36, "Baptist")])
    db.executemany("INSERT INTO xrefs VALUES (43,3,16,?,?,?,?,?,?)", XREF_TARGETS)
    db.execute("INSERT INTO xrefs VALUES (43,3,17,45,5,8,0,0,7)")
    db.executemany("INSERT INTO parallels VALUES (?,?,?,?,?,?,?,?)", [
        (1, "eusebius", "Eusebian Canon I", 40, 3, 3, 3, 3), (1, "eusebius", "Eusebian Canon I", 43, 1, 23, 1, 23),
        (2, "curated-ot", "Samuel – Chronicles", 10, 7, 0, 7, 29), (2, "curated-ot", "Samuel – Chronicles", 13, 17, 0, 17, 27)])
    db.executemany("INSERT INTO entities VALUES (?,?,?,?,?,'{}')", [
        ("p1", "person", "Nicodemus", "nicodemus_2204", 5), ("p2", "person", "God", "god_1324", 4000),
        ("e1", "event", "Nicodemus visits", None, 21)])
    db.executemany("INSERT INTO entity_verses VALUES (?,43,3,?)",
                   [("p1", 1), ("p1", 4), ("p2", 16), ("p2", 17), ("p2", 1), *[("e1", v) for v in range(1, 22)]])
    db.commit()
    db.close()
    return path


@pytest.fixture
def db(lib):
    d = library.connect(lib)
    yield d
    d.close()


def run(db, guide, sid, key, offset=0, limit=None):
    return guides.run(db, guide, sid, key, offset, limit)


def test_paging_rule():
    assert guides.page(list(range(11)), 0, 10) == {"items": list(range(11)), "total": 11, "more": False}
    p = guides.page(list(range(12)), 0, 10)
    assert p["items"] == list(range(10)) and p["more"] is True and p["total"] == 12
    assert guides.page(list(range(12)), 10, 10)["items"] == [10, 11]


def test_keys():
    assert guides.parse_key("word", "g26")["lo"] == "G0026" and guides.parse_key("word", "G26")["hi"] == "G0026Z"
    assert guides.parse_key("word", "H2617A")["hi"] == "H2617A"
    k = guides.parse_key("passage", "John 3")
    assert (k["lo"], k["hi"]) == (3000, 3036)
    for kind, bad in (("word", "agape"), ("passage", "Nope 3:16")):
        with pytest.raises(ValueError):
            guides.parse_key(kind, bad)


def test_describe(db):
    d = guides.describe(db, "passage", "John 3:16")
    assert d["title"] == "John 3:16"
    assert [s["id"] for s in d["sections"]] == [x for x in guides.GUIDES["passage"] if x != "topics"]  # no topic tables
    assert guides.describe(db, "word", "G26")["title"] == "ἀγάπη (G0026)"
    with pytest.raises(KeyError):
        guides.describe(db, "topic", "x")


def test_availability_is_data_presence(lib):
    d = sqlite3.connect(lib)
    d.execute("DROP TABLE commentary")
    d.commit()
    d.close()
    with library.connect(lib) as d:
        assert "commentaries" not in [s["id"] for s in guides.describe(d, "passage", "John 3:16")["sections"]]


def test_commentaries(db):
    r = run(db, "passage", "commentaries", "John 3:16")
    assert [g["resource"] for g in r["items"]] == ["matthew-henry", "tyndale"]
    assert [e["display"] for e in r["items"][0]["entries"]] == ["John 3:1–21"]
    ch = run(db, "passage", "commentaries", "John 3")["items"][0]["entries"]
    assert ch[0]["intro"] is True and ch[0]["display"] == "John 3" and len(ch) == 3


def test_crossrefs(db):
    g = run(db, "passage", "crossrefs", "John 3:16")["items"]
    assert len(g) == 1 and g[0]["display"] == "John 3:16" and g[0]["total"] == 9 and g[0]["more"] is True
    assert [t["display"] for t in g[0]["items"][:3]] == ["John 3:17", "1 John 4:9", "Romans 5:8"]
    assert g[0]["items"][1]["text"] == "This is how God's love was revealed" and len(g[0]["items"]) == 5
    r = run(db, "passage", "crossrefs", "John 3:16-17")["items"]  # in-key target John 3:17 dropped
    assert [x["display"] for x in r] == ["John 3:16", "John 3:17"] and r[0]["total"] == 8
    m = guides.xrefs(db, {"book": 43, "chapter": 3, "verse": 16, "endVerse": 17})
    assert m["items"][0]["display"] == "1 John 4:9" and m["items"][1]["votes"] == 107  # 100 + 7 merged


def test_parallels(db):
    r = run(db, "passage", "parallels", "John 1:23")["items"]
    assert r[0]["label"] == "Eusebian Canon I" and [p["inKey"] for p in r[0]["passages"]] == [False, True]
    assert run(db, "passage", "parallels", "1 Chr 17:5")["items"][0]["passages"][0]["display"] == "2 Samuel 7"
    assert run(db, "passage", "parallels", "John 3:16")["items"] == []


def test_keywords(db):
    r = run(db, "passage", "keywords", "John 3:16-17")
    assert [(w["strongs"], w["count"]) for w in r["items"]] == [("G2316", 2), ("G0025", 1)]  # article + 31x hidden
    assert r["items"][1] | {} == {"strongs": "G0025", "lemma": "ἀγαπάω", "translit": "agapaō", "gloss": "to love",
                                  "count": 1, "bibleCount": 1}


def test_entities_and_placeholders(db):
    r = run(db, "passage", "entities", "John 3:1-4")["items"]
    assert [(e["name"], e["count"]) for e in r] == [("Nicodemus visits", 4), ("Nicodemus", 2), ("God", 1)]
    assert run(db, "passage", "notes", "John 3:16")["items"] == []


def test_definition_and_related(db):
    d = run(db, "word", "definition", "H2617")["items"]
    assert [x["strongs"] for x in d] == ["H2617A", "H2617B"]
    assert len(run(db, "word", "definition", "G26")["items"][0]["excerpt"]) == 1000
    rel = run(db, "word", "related", "H2617A")["items"]
    assert [(x["strongs"], x["relation"]) for x in rel] == [("H2617B", "variant"), ("H2616", "cited")]
    assert run(db, "word", "related", "G26")["items"] == []


def test_translation(db):
    r = run(db, "word", "translation", "G26")
    assert r["items"] == [{"rendering": "love", "count": 3}] and r["occurrences"] == 3
    h = run(db, "word", "translation", "H2617A")  # BSB keys the base number
    assert h["items"][0] == {"rendering": "loving devotion", "count": 2} and len(h["chart"]) == 2


def test_books_forms_verses(db):
    b = run(db, "word", "books", "G26")
    assert [(x["name"], x["count"]) for x in b["items"]] == [("John", 1), ("1 John", 2)] and b["occurrences"] == 3
    f = run(db, "word", "forms", "H2617")["items"]
    assert f == [{"morph": "HNcmsa", "label": "Noun common masculine singular absolute", "count": 2},
                 {"morph": "HNcmsc", "label": "Noun common masculine singular construct", "count": 1}]
    v = run(db, "word", "verses", "G26", limit=1)
    assert v["total"] == 3 and v["more"] is True and v["items"][0]["display"] == "John 13:35"
    assert v["items"][0]["english"] == ["Love,"] and v["items"][0]["surface"] == "ἀγάπην"
    assert len(run(db, "word", "verses", "G26", offset=1, limit=1)["items"]) == 2  # lone leftover shown


def test_api(lib, tmp_path):
    c = TestClient(create_app(lib, tmp_path / "user.sqlite", "t"))
    d = c.get("/api/guide/word?key=G26", headers=H).json()
    assert d["sections"][0] == {"id": "definition", "title": "Definition", "limit": 6}
    s = c.get("/api/guide/passage/section/crossrefs?key=John 3:16", headers=H).json()
    assert s["id"] == "crossrefs" and s["offset"] == 0 and s["items"][0]["more"] is True
    x = c.get("/api/xrefs?ref=John 3:16&offset=5", headers=H).json()
    assert x["total"] == 9 and len(x["items"]) == 4 and x["more"] is False
    assert c.get("/api/guide/passage?key=Nope", headers=H).status_code == 400
    assert c.get("/api/guide/passage/section/definition?key=John 3:16", headers=H).status_code == 404
    assert c.get("/api/guide/word/section/verses?key=G26&limit=0", headers=H).status_code == 422
