"""Nave's topics: ThML parser, importer, Factbook topic pages and the Passage Guide's Topics section."""
import sqlite3

from fastapi.testclient import TestClient

from telos import importers
from telos.importers import SCHEMA, topics
from telos.server import create_app

H = {"X-Telos-Token": "t"}


def ref(osis, c, v, ec=0, ev=0, text="x"):
    return f'<scripRef passage="{text}" parsed="|{osis}|{c}|{v}|{ec}|{ev}" osisRef="Bible:x">{text}</scripRef>'


THML = f"""<ThML><ThML.body><glossary>
<term id="1">FAITH</term>
<def type="Scripture References" id="2">
<p class="index2" id="3">–General scriptures concerning {ref("John", 3, 16)}; {ref("Rom", 5, 1, 5, 2)}; {ref("Ps", 23, 0)}</p>
<p class="index2" id="4">–See <a href="bible.l.html?term=love" id="4.1">LOVE</a></p>
<p class="index2" id="5">–INSTANCES OF</p>
<p class="index3" id="6">.Abraham {ref("Gen", 15, 6)}; {ref("Wis", 1, 1)}; {ref("Gen", 99, 1)}</p>
</def>
<term id="7">LOVE</term>
<def type="Scripture References" id="8">
<p class="index2" id="9">–OF <a href="bible.g.html?term=faith,+of+abraham" id="9.1">FAITH</a> {ref("John", 3, 16)}</p>
<p class="index2" id="10">–See <a href="bible.x.html?term=nowhere" id="10.1">NOWHERE</a></p>
</def>
<term id="11">LORD’S SUPPER</term>
<def type="Scripture References" id="12"><p class="index2" id="13">–Instituted {ref("Matt", 26, 26, 26, 28)}</p></def>
</glossary></ThML.body></ThML>"""


def test_parse():
    t = {name: (slug, secs) for name, slug, secs in topics.parse(THML)}
    assert list(t) == ["Faith", "Love", "Lord’s Supper"] and t["Lord’s Supper"][0] == "lord-s-supper"
    faith = t["Faith"][1]
    assert faith[0] == {"title": "General scriptures concerning", "level": 1, "see": [],
                        "refs": [(43, 3, 16, 3, 16), (45, 5, 1, 5, 2), (19, 23, 0, 23, 6)]}
    assert faith[1] == {"title": "", "level": 1, "see": ["love"], "refs": []}  # pure pointer
    assert faith[3] == {"title": "Abraham", "level": 2, "see": [], "refs": [(1, 15, 6, 15, 6)]}  # apocrypha, bad ch dropped
    love = t["Love"][1]
    assert love[0]["title"] == "OF FAITH" and love[0]["see"] == ["faith"]  # 'faith, of abraham' -> Faith
    assert love[1] == {"title": "See NOWHERE", "level": 1, "see": [], "refs": []}  # unresolved: text kept


def make_client(tmp_path, monkeypatch):
    xml = tmp_path / "naves.xml"
    xml.write_text(THML, encoding="utf-8")
    monkeypatch.setattr(importers, "fetch", lambda url, name=None: xml)
    path = tmp_path / "library.sqlite"
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
        db.execute("INSERT INTO verses VALUES ('BSB',43,3,16,'For God so loved the world')")
        importers.build_topics(db)
        importers.build_topics(db)  # refresh in place
        assert db.execute("SELECT count(*) FROM topics").fetchone()[0] == 3
        assert db.execute("SELECT license FROM resources WHERE id='naves'").fetchone()[0] == "Public domain"
    c = TestClient(create_app(path, tmp_path / "user.sqlite", "t"))
    c.headers.update(H)
    return c


def test_factbook_topic(tmp_path, monkeypatch):
    c = make_client(tmp_path, monkeypatch)
    s = c.get("/api/factbook/suggest", params={"q": "faith"}).json()
    assert s[0]["key"] == "topic:faith" and s[0]["kind"] == "topic" and s[0]["detail"] == "Topic (Nave's) · 4 references"
    r = c.get("/api/factbook/topic:Faith").json()
    assert r["key"] == "topic:faith" and r["name"] == "Faith" and r["lenses"] == ["biblical"]
    secs = {s["id"]: s for s in r["sections"]}
    assert list(secs) == ["summary", "outline", "related"]
    assert secs["summary"]["items"] == [{"headings": 3, "references": 4, "source": "Nave's Topical Bible"}]
    first = secs["outline"]["items"][0]
    assert [x["display"] for x in first["refs"]] == ["John 3:16", "Romans 5:1\u20132", "Psalm 23"]
    assert secs["outline"]["items"][1]["see"] == [{"key": "topic:love", "kind": "topic", "name": "Love", "verseCount": 1}]
    assert [x["key"] for x in secs["related"]["items"]] == ["topic:love"]
    page = c.get("/api/factbook/topic:faith/section/outline", params={"offset": 3, "limit": 50}).json()
    assert page["items"][0]["title"] == "Abraham" and page["items"][0]["refs"][0]["display"] == "Genesis 15:6"
    assert c.get("/api/factbook/topic:nope").status_code == 404


def test_passage_guide_topics(tmp_path, monkeypatch):
    c = make_client(tmp_path, monkeypatch)
    assert "topics" in [s["id"] for s in c.get("/api/guide/passage", params={"key": "John 3:16"}).json()["sections"]]
    items = c.get("/api/guide/passage/section/topics", params={"key": "John 3"}).json()["items"]
    assert [(t["key"], t["count"]) for t in items] == [("topic:faith", 1), ("topic:love", 1)]
    assert [t["key"] for t in c.get("/api/guide/passage/section/topics", params={"key": "Ps 23:4"}).json()["items"]] \
        == ["topic:faith"]  # whole-chapter ref covers the verse
    assert c.get("/api/guide/passage/section/topics", params={"key": "Gen 1:1"}).json()["items"] == []
