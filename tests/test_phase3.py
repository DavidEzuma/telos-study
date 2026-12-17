"""Phase 3: factbook, search, notes/highlights/notebooks/passage lists, PDF library, info + interlinear."""
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from telos import pdfs, search
from telos.importers import SCHEMA, build_search
from telos.server import create_app

H = {"X-Telos-Token": "t"}


def make_pdf(pages):
    """Minimal valid PDF (Helvetica text, one line per '\\n') - no PDF library needed to build test fixtures."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for text in pages:
        esc = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in text.split("\n")]
        stream = "BT /F1 11 Tf 14 TL 72 720 Td " + " T* ".join(f"({ln}) Tj" for ln in esc) + " ET"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objs)} 0 R "
                    "/Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(len(objs))
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


PAUL, JERUSALEM, COUNCIL, JESSE, DAVID = "recPaul", "recJer", "recCouncil", "recJesse", "recDavid"


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "library.sqlite"
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO bibles VALUES (?,?,?,?,?)", [
        ("BSB", "Berean", "en", 0, "PD"), ("KJV", "King James", "en", 0, "PD"), ("TAGNT", "Greek NT", "grc", 1, "CC")])
    db.executemany("INSERT INTO verses VALUES (?,?,?,?,?)", [
        ("BSB", 43, 3, 16, "For God so loved the world"), ("BSB", 43, 13, 34, "Love one another. As I have loved you"),
        ("BSB", 45, 13, 8, "Owe no one anything except to love one another"),
        ("BSB", 62, 4, 7, "Beloved, let us love one another"), ("BSB", 44, 15, 2, "Paul and Barnabas went up to Jerusalem"),
        ("BSB", 44, 9, 1, "Saul was still breathing threats"), ("BSB", 1, 1, 1, "In the beginning God created"),
        ("KJV", 43, 3, 16, "For God so loved the world"), ("KJV", 43, 13, 34, "That ye love one another"),
        ("TAGNT", 43, 3, 16, "οὕτως γὰρ ἠγάπησεν ὁ θεὸς"), ("TAGNT", 43, 13, 34, "ἀγαπᾶτε ἀλλήλους"),
        ("TAGNT", 62, 4, 7, "ἀγάπην ἀγαπῶμεν")])
    db.executemany("INSERT INTO tokens VALUES ('TAGNT',?,?,?,?,?,?,?,?,?)", [
        (43, 3, 16, 1, "οὕτως", "οὕτω", "G3779", "ADV", "Thus"), (43, 3, 16, 2, "γὰρ", "γάρ", "G1063", "CONJ", "for"),
        (43, 3, 16, 3, "ἠγάπησεν", "ἀγαπάω", "G0025", "V-AAI-3S", "loved"),
        (43, 3, 16, 4, "ὁ", "ὁ", "G3588", "T-NSM", "the"), (43, 3, 16, 5, "θεὸς", "θεός", "G2316", "N-NSM-T", "God"),
        (43, 13, 34, 1, "ἀγαπᾶτε", "ἀγαπάω", "G0025", "V-PAS-2P", "love"),
        (43, 13, 34, 2, "ἀλλήλους", "ἀλλήλων", "G0240", "C-APM", "one another"),
        (62, 4, 7, 1, "ἀγάπην", "ἀγάπη", "G0026", "N-ASF", "love"), (62, 4, 7, 2, "ἀγαπῶμεν", "ἀγαπάω", "G0025", "V-PAS-1P", "")])
    db.executemany("INSERT INTO lexicon VALUES (?,?,?,?,?)", [
        ("G0025", "ἀγαπάω", "agapaō", "to love", "<b>to love</b>"), ("G0026", "ἀγάπη", "agapē", "love", "love"),
        ("G2316", "θεός", "theos", "God", "God"), ("G3779", "οὕτω", "houtō", "thus", "thus"),
        ("G1063", "γάρ", "gar", "for", "for"), ("G3588", "ὁ", "ho", "the", "the")])
    db.executemany("INSERT INTO bsb_words VALUES (43,3,16,?,?,?)", [
        (1, "G1063", "For"), (2, "G2316", "God"), (3, "G3779", "so"), (4, "G0025", "loved"), (5, "G3588", "the")])
    db.execute("INSERT INTO xrefs VALUES (44,15,2,48,2,1,0,0,50)")
    ent = [(PAUL, "person", "Paul", "paul_1", 2, {"gender": "Male", "alsoCalled": "Saul", "father": [JESSE],
                                                  "birthPlace": [JERUSALEM], "dictionaryText": "Apostle to the Gentiles"}),
           (JESSE, "person", "Jesse", "jesse_1", 1, {"gender": "Male", "children": [PAUL, DAVID]}),
           (DAVID, "person", "David", "david_1", 0, {}),
           ("recPaul2", "person", "Paul", "paul_2", 1, {"gender": "Male"}),
           (JERUSALEM, "place", "Jerusalem", "jerusalem_1", 1, {"latitude": "31.77", "longitude": "35.23",
                                                               "featureType": "City", "dictText": ["[Holy](/x) city"],
                                                               "aliases": "Zion, Salem", "otherNames": ["recJebus"]}),
           ("recJebus", "place", "Jebus", "jebus_1", 0, {}),
           (COUNCIL, "event", "Jerusalem Council", None, 1, {"startDate": "0046", "participants": [PAUL],
                                                            "locations": [JERUSALEM], "sortKey": 46.4})]
    db.executemany("INSERT INTO entities VALUES (?,?,?,?,?,?)", [(*e[:5], json.dumps(e[5])) for e in ent])
    db.executemany("INSERT INTO entity_verses VALUES (?,?,?,?)", [
        (PAUL, 44, 15, 2), (PAUL, 44, 9, 1), (JERUSALEM, 44, 15, 2), (COUNCIL, 44, 15, 2), (JESSE, 1, 1, 1)])
    build_search(db)
    db.commit()
    db.close()
    pdf = tmp_path / "sermons.pdf"
    pdf.write_bytes(make_pdf(["Paul at Jerusalem: see Acts 15:2 and Gal 2:1.\nAlso John 3:16-18 and 1 Cor 13:4.",
                              "Love one another (John 13:34). Not a ref: Mark 2, At 3:30."]))
    c = TestClient(create_app(path, tmp_path / "user.sqlite", "t"))
    c.headers.update(H)
    c.pdf = pdf
    return c


def test_scan_refs():
    got = [(r["book"], r["chapter"], r.get("verse"), r.get("endVerse")) for r, _ in pdfs.scan(
        "See John 3:16 and 1 Cor. 13:4-7; Rom 8:28–30, I Cor 1:1, Mark 2 at 3:30 and Jn 99:1.")]
    assert got == [(43, 3, 16, None), (46, 13, 4, 7), (45, 8, 28, 30), (46, 1, 1, None)]


def test_scan_chapter_only_refs():
    got = [(r["book"], r["chapter"], r.get("endChapter")) for r, _ in pdfs.scan(
        "Read Romans 8 and Rom. 9–11, then Psalm 23. 1 John 3 says so (cf. Mark 4; see John 15). "
        "Mark 2 points, Job 1 of 3, Acts 2 times, Romans 8:28, 25% of Genesis 1000, Romans 8%.")]
    assert got == [(45, 8, None), (45, 9, 11), (19, 23, None), (62, 3, None), (41, 4, None), (43, 15, None),
                   (45, 8, None)]


def test_parse_range_and_query():
    assert search.parse_range("NT") == [(40000000, 66999999)]
    assert search.parse_range("Matt-John; Rom 8") == [(40000000, 43999999), (45008000, 45008039)]
    assert search.parse_range("John 3:16-18") == [(43003016, 43003018)]
    assert search.fts_query('love "one another" God\'s lov* NOT ( hate )') == \
        '"love" "one another" "God\'s" "lov"* NOT ( "hate" )'
    with pytest.raises(ValueError):
        search.fts_query('" ')


# ---------------------------------------------------------------- factbook

def test_factbook_suggest(client):
    s = client.get("/api/factbook/suggest", params={"q": "Paul"}).json()
    assert [x["key"] for x in s] == ["person:paul_1", "person:paul_2"]
    assert s[0]["detail"] == "son of Jesse · also called Saul · 2 verses"
    keys = [x["key"] for x in client.get("/api/factbook/suggest", params={"q": "Jerusalem"}).json()]
    assert keys == ["place:jerusalem_1", f"event:{COUNCIL}"]
    assert client.get("/api/factbook/suggest", params={"q": "John"}).json()[0]["key"] == "book:43"
    assert client.get("/api/factbook/suggest", params={"q": "g26"}).json()[0]["key"] == "lemma:G0026"


def test_factbook_person(client):
    r = client.get("/api/factbook/person:Paul").json()  # plain name -> the Paul with most verses
    assert r["key"] == "person:paul_1" and r["lenses"] == ["biblical"] and r["lens"] == "biblical"
    secs = {s["id"]: s for s in r["sections"]}
    assert list(secs) == ["summary", "keyverses", "family", "events", "places", "mentions"]
    sm = secs["summary"]["items"][0]
    assert sm["description"] == "Apostle to the Gentiles" and sm["birthPlace"]["key"] == "place:jerusalem_1"
    assert sm["aliases"] == ["Saul"]
    assert secs["family"]["items"] == [{"key": "person:jesse_1", "kind": "person", "name": "Jesse", "verseCount": 1,
                                        "relation": "father"}]
    assert secs["keyverses"]["items"][0]["display"] == "Acts 15:2"  # most cross-referenced first
    assert [x["display"] for x in secs["mentions"]["items"]] == ["Acts 9:1", "Acts 15:2"]
    assert secs["events"]["items"][0]["date"] == "AD 46" and secs["mentions"]["limit"] == 5
    assert client.get(f"/api/factbook/person:{PAUL}").json()["key"] == "person:paul_1"
    assert client.get("/api/factbook/person:jesse_1/section/family").json()["items"][1]["relation"] == "child"
    assert client.get("/api/factbook/person:Nobody").status_code == 404
    assert client.get("/api/factbook/person:paul_1/section/people").status_code == 404


def test_factbook_place_event_lemma_book(client):
    p = client.get("/api/factbook/place:jerusalem_1").json()
    sm = p["sections"][0]["items"][0]
    assert (sm["latitude"], sm["longitude"], sm["description"]) == (31.77, 35.23, "Holy city")
    assert sm["aliases"] == ["Zion", "Salem", "Jebus"]  # record ids resolved to names
    assert [s["id"] for s in p["sections"]] == ["summary", "keyverses", "events", "people", "mentions"]
    e = client.get(f"/api/factbook/event:{COUNCIL}").json()
    secs = {s["id"]: s["items"] for s in e["sections"]}
    assert secs["summary"][0]["date"] == "AD 46" and secs["places"][0]["name"] == "Jerusalem"
    assert secs["people"][0]["name"] == "Paul" and secs["mentions"][0]["display"] == "Acts 15:2"
    w = client.get("/api/factbook/lemma:G26").json()
    assert w["name"] == "ἀγάπη" and {"guide": "word", "key": "G0026", "section": "definition",
                                     "title": "Definition"} in w["sections"][1]["items"]
    b = client.get("/api/factbook/book:44").json()
    assert [s["id"] for s in b["sections"]] == ["summary", "bookpeople", "bookplaces", "bookevents"]
    assert b["sections"][1]["items"][0] == {"key": "person:paul_1", "kind": "person", "name": "Paul",
                                            "verseCount": 2, "count": 2}


def test_factbook_library_lens(client):
    client.post("/api/library/import", json={"path": str(client.pdf)})
    client.post("/api/notes", json={"title": "Council", "anchors": [{"ref": "Acts 15"}]})
    r = client.get("/api/factbook/person:paul_1").json()
    assert r["lenses"] == ["biblical", "library"] and r["lens"] == "biblical"
    lib = client.get("/api/factbook/person:paul_1", params={"lens": "library"}).json()
    secs = {s["id"]: s for s in lib["sections"]}
    assert list(secs) == ["summary", "yournotes", "yourcitations", "yourmentions"]
    assert secs["yourcitations"]["items"][0]["page"] == 1 and "Acts 15:2" in secs["yourcitations"]["items"][0]["excerpt"]
    assert secs["yourmentions"]["items"][0]["spans"]


# ---------------------------------------------------------------- search

def test_search_bible(client):
    r = client.get("/api/search", params={"q": "love one another", "bible": "BSB"}).json()
    hits = r["items"]
    assert [h["display"] for h in hits] == ["John 13:34", "Romans 13:8", "1 John 4:7"]
    assert r["total"] == 3 and r["facets"]["byBook"][0] == {"book": 43, "name": "John", "count": 1}
    h = hits[0]
    assert [h["text"][a:b] for a, b in h["spans"]] == ["Love", "one", "another"]
    q = lambda **p: client.get("/api/search", params=p).json()
    assert q(q='"love one another"', bible="BSB,KJV", range="John")["total"] == 2
    assert q(q="love one another", range="NT", parallel="KJV,TAGNT")["items"][0]["parallel"]["KJV"].startswith("That")
    assert q(q="lov*", bible="BSB")["total"] == 4
    assert q(q="loved NOT world", bible="BSB")["total"] == 1
    assert q(q="beginning OR threats", bible="BSB", range="Gen-Deut")["total"] == 1
    assert [x["bible"] for x in q(q="loved world")["facets"]["byBible"]] == ["BSB", "KJV"]
    p = q(q="love", bible="BSB", limit=1)
    assert p["more"] is True and len(p["items"]) == 1
    assert client.get("/api/search", params={"q": "love AND"}).status_code == 400
    assert client.get("/api/search", params={"q": "love", "range": "Hezekiah 3"}).status_code == 400
    assert client.get("/api/search", params={"q": "love", "kind": "nope"}).status_code == 404


def test_search_morph(client):
    q = lambda s: client.get("/api/search", params={"kind": "morph", "q": s}).json()
    r = q("G26 accusative")
    assert r["total"] == 1
    h = r["items"][0]
    assert (h["display"], h["surface"], h["label"]) == ("1 John 4:7", "ἀγάπην", "Noun accusative singular feminine")
    assert h["text"][slice(*h["spans"][0])] == "ἀγάπην"
    assert q("G25")["total"] == 3 and q("G25 subj")["total"] == 2 and q("verb aorist")["total"] == 1
    assert q("lemma:ἀγαπάω morph:V-PAS-*")["total"] == 2 and q("ἀγάπη")["total"] == 1
    assert q("G25")["items"][0]["english"] == "loved" and q("gloss:another")["total"] == 1
    assert q("G25")["facets"]["byBook"] == [{"book": 43, "name": "John", "count": 2},
                                            {"book": 62, "name": "1 John", "count": 1}]


TONOS, OXIA = "ἀγάπη", "ἀγάπη"  # typed vs STEPBible's code point for the same ά


def test_greek_input_normalised(client, tmp_path):
    # library as STEP ships it: lemmas with oxia
    with sqlite3.connect(tmp_path / "library.sqlite") as db:
        db.execute("UPDATE tokens SET lemma = ? WHERE strongs = 'G0026'", (OXIA,))
        db.execute("UPDATE lexicon SET lemma = ? WHERE strongs = 'G0026'", (OXIA,))
    lex = lambda q: [h["strongs"] for h in client.get("/api/lexicon/search", params={"q": q}).json()]
    morph = lambda q: client.get("/api/search", params={"kind": "morph", "q": q}).json()["total"]
    for q in (TONOS, OXIA, "αγαπη", "agape"):
        assert lex(q)[:1] == ["G0026"], q
    for q in (TONOS, OXIA, "αγαπη", f"lemma:{TONOS}"):
        assert morph(q) == 1, q
    assert morph("αγαπαω") == 3
    words = [s for s in client.get("/api/suggest", params={"q": TONOS}).json() if s["kind"] == "word"]
    assert words[0]["action"] == {"type": "wordstudy", "strongs": "G0026"}
    # the importer stores lemmas in NFC
    from telos.importers import normalize_lemmas
    with sqlite3.connect(tmp_path / "library.sqlite") as db:
        normalize_lemmas(db)
        assert {r[0] for r in db.execute("SELECT lemma FROM tokens WHERE strongs = 'G0026' UNION "
                                         "SELECT lemma FROM lexicon WHERE strongs = 'G0026'")} == {TONOS}


def test_passage_lists(client):
    pl = client.post("/api/passage-lists", json={"name": "Love", "search": {"q": "love one another"}}).json()
    assert [i["display"] for i in pl["items"]] == ["John 13:34", "Romans 13:8", "1 John 4:7"]  # BSB+KJV deduped
    pid = pl["id"]
    up = client.put(f"/api/passage-lists/{pid}", json={"items": [{"ref": "Rom 8:28", "note": "good"}]}).json()
    assert up["name"] == "Love" and up["items"] == [{"ref": {"book": 45, "chapter": 8, "verse": 28},
                                                    "display": "Romans 8:28", "note": "good"}]
    assert client.get("/api/passage-lists").json() == [{"id": pid, "name": "Love", "count": 1, "updated": up["updated"]}]
    assert client.post("/api/passage-lists", json={"name": "x", "items": ["Bogus 1"]}).status_code == 400
    assert client.delete(f"/api/passage-lists/{pid}").status_code == 204
    assert client.get(f"/api/passage-lists/{pid}").status_code == 404


# ---------------------------------------------------------------- notes & highlights

def test_highlights(client):
    styles = client.get("/api/highlight-styles").json()
    assert len(styles) == 7 and styles[0]["kind"] == "background"
    yellow = styles[0]["id"]
    nb = client.post("/api/notebooks", json={"name": "Study", "palette": "Default"}).json()
    h1 = client.post("/api/highlights", json={"style": yellow, "ref": "John 3:16-4:2"}).json()  # canonical
    assert h1["display"] == "John 3:16–4:2" and h1["bible"] is None and h1["notebook"] == nb["id"]
    h2 = client.post("/api/highlights", json={"style": yellow, "bible": "KJV",
                                              "ref": {"book": 43, "chapter": 3, "verse": 16}, "startWord": 2,
                                              "endWord": 3}).json()
    assert h2["startWord"] == 2 and h2["color"] == styles[0]["color"]
    paint = lambda **p: [h["id"] for h in client.get("/api/highlights", params={"book": 43, **p}).json()]
    assert paint(bible="BSB", chapter=3) == [h1["id"]]
    assert paint(bible="KJV", chapter=3) == [h1["id"], h2["id"]]
    assert paint(bible="KJV", chapter=4) == [h1["id"]] and paint(chapter=5) == []
    up = client.put(f"/api/highlights/{h2['id']}", json={"style": styles[1]["id"]}).json()
    assert up["kind"] == "background" and up["display"] == "John 3:16" and up["startWord"] == 2
    assert client.post("/api/highlights", json={"style": 999, "ref": "John 1"}).status_code == 400
    assert client.post("/api/highlights", json={"style": yellow, "ref": "John 99"}).status_code == 400
    assert client.post("/api/highlight-styles", json={"name": "x", "color": "#000", "kind": "glow"}).status_code == 400
    st = client.post("/api/highlight-styles", json={"name": "Box", "color": "#000", "kind": "underline"}).json()
    assert client.put(f"/api/highlight-styles/{st['id']}", json={"shortcut": "B"}).json()["shortcut"] == "B"
    assert client.delete(f"/api/highlight-styles/{yellow}").status_code == 204  # cascades to its highlights
    assert client.get(f"/api/highlights/{h1['id']}").status_code == 404


def test_notes_and_notebooks(client):
    nb = client.post("/api/notebooks", json={"name": "Romans"}).json()
    n = client.post("/api/notes", json={"title": "Love", "body": "**agape**", "notebook": nb["id"],
                                        "anchors": [{"ref": "John 3:16"}, {"bible": "KJV", "ref": "1 John 4:7-8"}]}).json()
    assert [a["display"] for a in n["anchors"]] == ["John 3:16", "1 John 4:7–8"] and n["anchors"][1]["bible"] == "KJV"
    ids = lambda **p: [x["id"] for x in client.get("/api/notes", params=p).json()]
    assert ids(ref="John 3") == [n["id"]] and ids(ref="1 John 4:8") == [n["id"]]
    assert ids(ref="John 4") == [] and ids(notebook=nb["id"]) == [n["id"]] and ids(q="agape") == [n["id"]]
    g = client.get("/api/guide/passage/section/notes", params={"key": "John 3:16-18"}).json()
    assert [x["title"] for x in g["items"]] == ["Love"]
    up = client.put(f"/api/notes/{n['id']}", json={"body": "edited"}).json()
    assert up["title"] == "Love" and up["body"] == "edited" and len(up["anchors"]) == 2
    assert client.post("/api/notes", json={"anchors": [{"ref": "Nope 1"}]}).status_code == 400
    assert client.put(f"/api/notebooks/{nb['id']}", json={"name": "Rom"}).json()["name"] == "Rom"
    assert client.delete(f"/api/notebooks/{nb['id']}").status_code == 204
    assert client.get(f"/api/notes/{n['id']}").json()["notebook"] is None  # ON DELETE SET NULL
    assert client.delete(f"/api/notes/{n['id']}").status_code == 204 and ids() == []


# ---------------------------------------------------------------- PDF library

def test_pdf_import(client):
    assert client.post("/api/library/import", json={"path": "C:/nope.pdf"}).status_code == 400
    b = client.post("/api/library/import", json={"path": str(client.pdf), "title": "Sermons"}).json()
    assert (b["title"], b["pages"], b["refs"]) == ("Sermons", 2, 5)
    lib = client.get("/api/library").json()
    assert [x["kind"] for x in lib] == ["bible", "bible", "bible", "pdf"]
    pg = client.get(f"/api/library/{b['id']}/page/2").json()
    assert "Love one another" in pg["text"] and [r["ref"] for r in pg["refs"]] == [
        {"book": 43, "chapter": 13, "verse": 34}] and pg["file"].endswith("#page=2")
    assert client.get(f"/api/library/{b['id']}/page/3").status_code == 404
    f = client.get(f"/api/library/{b['id']}/file", params={"t": "t"}, headers={"X-Telos-Token": ""})
    assert f.status_code == 200 and f.content.startswith(b"%PDF")
    g = client.get("/api/guide/passage/section/library", params={"key": "John 3:17"}).json()
    assert g["items"][0]["page"] == 1 and "John 3:16-18" in g["items"][0]["excerpt"]
    s = client.get("/api/search", params={"kind": "books", "q": "love one another"}).json()
    assert s["total"] == 1 and s["items"][0]["page"] == 2 and s["facets"]["byResource"][0]["count"] == 1
    assert client.delete(f"/api/library/{b['id']}").status_code == 204
    assert client.get("/api/search", params={"kind": "books", "q": "love"}).json()["total"] == 0
    assert client.get("/api/guide/passage/section/library", params={"key": "John 3:17"}).json()["items"] == []


def test_pdf_upload(client, tmp_path):
    up = lambda name, data, **form: client.post("/api/library/import", files={"file": (name, data)}, data=form)
    assert up("notes.txt", b"hello").status_code == 400
    assert up("bad.pdf", b"not a pdf").status_code == 400 and not (tmp_path / "books" / "bad.pdf").exists()
    b = up("sermons.pdf", client.pdf.read_bytes(), title="Uploaded").json()
    assert (b["title"], b["pages"], b["refs"]) == ("Uploaded", 2, 5)
    assert b["path"] == str((tmp_path / "books" / "sermons.pdf").resolve())
    b2 = up("C:\\x\\sermons.pdf", client.pdf.read_bytes()).json()  # same name: kept side by side, no path escape
    assert b2["path"] == str((tmp_path / "books" / "sermons (2).pdf").resolve()) and b2["title"] == "sermons (2)"
    assert client.get(f"/api/library/{b['id']}/page/2").json()["text"].startswith("Love one another")
    assert client.get("/api/library").headers["content-type"] == "application/json; charset=utf-8"


# ---------------------------------------------------------------- info + interlinear

def test_info(client):
    r = client.get("/api/info", params={"bible": "TAGNT", "ref": "John 3:16", "pos": 3}).json()
    assert r["token"]["lemma"] == "ἀγαπάω" and r["token"]["label"] == "Verb Aorist Active Indicative 3rd person singular"
    assert r["english"] == "loved" and r["lexicon"]["gloss"] == "to love" and r["display"] == "John 3:16"
    e = client.get("/api/info", params={"bible": "BSB", "ref": "John 3:16", "pos": 2}).json()
    assert e["english"] == "God" and e["token"]["surface"] == "θεὸς" and e["lexicon"]["strongs"] == "G2316"
    assert client.get("/api/info", params={"bible": "TAGNT", "ref": "John 3:16", "pos": 99}).status_code == 404
    assert client.get("/api/info", params={"bible": "BSB", "ref": "Jn 99", "pos": 1}).status_code == 400
    # unaligned English Bibles: the hovered word is matched to the verse's BSB words ("love" ~ "loved")
    k = client.get("/api/info", params={"bible": "KJV", "ref": "John 3:16", "pos": -1, "word": "loved,"}).json()
    assert k["approx"] and k["english"] == "loved" and k["token"]["lemma"] == "ἀγαπάω"
    assert client.get("/api/info", params={"bible": "KJV", "ref": "John 3:16", "pos": -1, "word": "Love"}).json()["english"] == "loved"
    assert client.get("/api/info", params={"bible": "KJV", "ref": "John 3:16", "pos": -1, "word": "the"}).status_code == 404


def test_interlinear(client):
    r = client.get("/api/interlinear", params={"book": 43, "chapter": 3}).json()
    v = r["verses"][0]
    assert v["v"] == 16 and v["text"] == "For God so loved the world"
    assert [(w["english"], w["strongs"], w["token"]["surface"]) for w in v["words"]][:4] == [
        ("For", "G1063", "γὰρ"), ("God", "G2316", "θεὸς"), ("so", "G3779", "οὕτως"), ("loved", "G0025", "ἠγάπησεν")]
    assert v["words"][3]["lemma"] == "ἀγαπάω" and v["words"][3]["token"]["morph"] == "V-AAI-3S"
    assert client.get("/api/interlinear", params={"book": 43, "chapter": 4}).status_code == 404
