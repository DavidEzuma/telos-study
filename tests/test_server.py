import sqlite3

import pytest
from fastapi.testclient import TestClient

from telos.importers import SCHEMA, build_word_index
from telos.server import create_app

H = {"X-Telos-Token": "t0k"}


@pytest.fixture
def client(tmp_path):
    lib = tmp_path / "library.sqlite"
    db = sqlite3.connect(lib)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO bibles VALUES (?,?,?,?,?)",
                   [("BSB", "Berean Standard Bible", "en", 0, "PD"), ("TAGNT", "Greek NT", "grc", 1, "CC BY")])
    db.executemany("INSERT INTO verses VALUES (?,?,?,?,?)", [
        ("BSB", 1, 1, 1, "In the beginning"), ("BSB", 43, 3, 16, "For God so loved"),
        ("BSB", 43, 3, 17, "For God did not send"), ("BSB", 43, 4, 1, "Now"),
        ("TAGNT", 43, 3, 16, "οὕτως γὰρ"), ("TAGNT", 40, 1, 1, "Βίβλος"),
    ])
    db.executemany("INSERT INTO tokens VALUES ('TAGNT',43,3,16,?,?,?,?,?,?)", [
        (1, "οὕτως", "οὕτω", "G3779", "ADV", "Thus"),
        (2, "γὰρ", "γάρ", "G1063", "CONJ", "for"),
    ])
    db.executemany("INSERT INTO lexicon VALUES (?,?,?,?,?)", [
        ("G0025", "ἀγαπάω", "agapaō", "to love", "def"),
        ("H0430G", "אֱלֹהִים", "e.lo.him", "God", "def"),
        ("G0026", "ἀγάπη", "agapē", "love", "def"),
        ("H2617A", "חֶ֫סֶד", "che.sed", "kindness", "def"), ("H2617B", "חֶ֫סֶד", "che.sed", "shame", "def"),
        ("H7462A", "בֵּית־עֵ֫קֶד הָרֹעִים", "bet-e.qed ha.ro.im", "House of Shepherds", "def"),
        ("H7462B", "רָעָה", "ra.ah", "to pasture", "def"),
        ("G5360", "φιλαδελφία", "philadelphia", "brotherly love", "def"),
    ])
    db.executemany("INSERT INTO bsb_words VALUES (?,?,?,?,?,?)", [
        (43, 3, 16, 1, "G0025", "loved"), (43, 13, 34, 1, "G0025", "love"), (43, 13, 35, 1, "G0026", "love"),
        (1, 21, 23, 1, "H2617", "kindness"), (19, 23, 6, 1, "H2617", "loving devotion"),
        (19, 136, 1, 1, "H2617", "loving devotion"), (19, 23, 1, 1, "H7462", "shepherd"),
        (1, 4, 2, 1, "H7462", "shepherds"),
    ])
    build_word_index(db)
    db.commit()
    db.close()
    static = tmp_path / "dist"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>app</html>")
    (static / "assets" / "app.js").write_text("js")
    return TestClient(create_app(lib, tmp_path / "user.sqlite", "t0k", static))


def get(c, url):
    r = c.get(url, headers=H)
    assert r.status_code == 200, (url, r.status_code, r.text)
    return r.json()


def test_token(client):
    assert client.get("/api/health").json()["ok"] is True
    assert client.get("/api/bibles").status_code == 401
    assert client.get("/api/bibles", headers={"X-Telos-Token": "nope"}).status_code == 401


def test_bibles_books_parse(client):
    assert get(client, "/api/bibles") == [
        {"id": "BSB", "name": "Berean Standard Bible", "language": "en", "hasTokens": False},
        {"id": "TAGNT", "name": "Greek NT", "language": "grc", "hasTokens": True},
    ]
    books = get(client, "/api/books")
    assert len(books) == 66 and books[42] == {"num": 43, "osis": "John", "name": "John", "abbr": "John", "chapters": 21}
    assert get(client, "/api/parse?q=1co 13:4-7") == {
        "ok": True, "ref": {"book": 46, "chapter": 13, "verse": 4, "endVerse": 7}, "display": "1 Corinthians 13:4–7"}
    assert get(client, "/api/parse?q=John 99")["ok"] is False


def test_chapter(client):
    ch = get(client, "/api/chapter?bible=BSB&book=43&chapter=3")
    assert ch["title"] == "John 3" and [v["v"] for v in ch["verses"]] == [16, 17]
    assert "tokens" not in ch["verses"][0]
    assert ch["prev"] == {"book": 1, "chapter": 1} and ch["next"] == {"book": 43, "chapter": 4}
    g = get(client, "/api/chapter?bible=TAGNT&book=43&chapter=3")
    assert g["verses"][0]["tokens"][1] == {"surface": "γὰρ", "lemma": "γάρ",
                                           "strongs": "G1063", "morph": "CONJ", "gloss": "for"}
    assert g["prev"] == {"book": 40, "chapter": 1} and g["next"] is None
    assert client.get("/api/chapter?bible=BSB&book=43&chapter=9", headers=H).status_code == 404


def test_lexicon(client):
    assert get(client, "/api/lexicon/G0025")["gloss"] == "to love"
    assert get(client, "/api/lexicon/G25")["strongs"] == "G0025"
    assert get(client, "/api/lexicon/G0025G")["strongs"] == "G0025"  # falls back to base number
    assert get(client, "/api/lexicon/H0430")["strongs"] == "H0430G"  # base -> first variant
    assert client.get("/api/lexicon/G9999", headers=H).status_code == 404


def test_suggest(client):
    s = get(client, "/api/suggest?q=jn 3:16")
    assert s[0]["kind"] == "reference" and s[0]["label"] == "John 3:16"
    assert [x["label"] for x in get(client, "/api/suggest?q=jo 3")] == ["Joshua 3", "Job 3", "Joel 3", "Jonah 3", "John 3"]
    s = get(client, "/api/suggest?q=open tagnt jn 3")
    assert s[-1]["kind"] == "command" and s[-1]["action"] == {"type": "open", "bible": "TAGNT",
                                                               "ref": {"book": 43, "chapter": 3}}
    assert [x["kind"] for x in get(client, "/api/suggest?q=bsb")] == ["bible"]
    assert get(client, "/api/suggest?q=two bibles")[0] == {
        "kind": "layout", "label": "Two Bibles side by side", "detail": "Layout",
        "action": {"type": "layout", "name": "Two Bibles side by side"}}
    assert get(client, "/api/suggest?q=") == []
    assert len(get(client, "/api/suggest?q=o")) <= 12


def test_layouts(client):
    names = [l["name"] for l in get(client, "/api/layouts")]
    assert len(names) == 8 and {"Reading focus", "Research", "Devotional"} <= set(names)
    assert get(client, "/api/layouts/Single Bible")["workspace"] is None
    r = client.put("/api/layouts/Research", json={"workspace": None, "pinned": True}, headers=H).json()
    assert r["builtin"] is True and r["pinned"] is True
    assert client.delete("/api/layouts/Devotional", headers=H).status_code == 403
    client.put("/api/layouts/Research", json={"workspace": None, "pinned": False}, headers=H)
    body = {"workspace": {"grid": 1}, "linkSets": {"A": {"book": 43, "chapter": 3}, "B": None, "C": None}}
    r = client.put("/api/layouts/Mine", json={**body, "pinned": True}, headers=H).json()
    assert r["workspace"] == {"grid": 1} and r["pinned"] is True
    client.put("/api/layouts/Mine", json=body, headers=H)  # pinned omitted -> kept
    assert get(client, "/api/layouts")[0] == {"name": "Mine", "builtin": False, "pinned": True,
                                              "updated": get(client, "/api/layouts")[0]["updated"]}
    assert client.delete("/api/layouts/Single Bible", headers=H).status_code == 403
    assert client.delete("/api/layouts/Mine", headers=H).status_code == 204
    assert client.delete("/api/layouts/Mine", headers=H).status_code == 404
    assert client.get("/api/layouts/Mine", headers=H).status_code == 404


def test_lexicon_search(client):
    s = get(client, "/api/lexicon/search?q=Love")
    # BSB renderings first (G0025: loved+love = 2, G0026: 1), then gloss-only matches; -ing idioms don't count
    assert [x["strongs"] for x in s] == ["G0025", "G0026", "G5360"]
    assert s[0] == {"strongs": "G0025", "lemma": "ἀγαπάω", "translit": "agapaō", "gloss": "to love",
                    "count": 2, "testament": "NT"}
    k = get(client, "/api/lexicon/search?q=kindness")
    assert k == [{"strongs": "H2617", "lemma": "חֶ֫סֶד", "translit": "che.sed", "gloss": "kindness",
                  "count": 3, "testament": "OT"}]
    sh = get(client, "/api/lexicon/search?q=shepherd")[0]  # proper-name sense skipped for display
    assert (sh["strongs"], sh["gloss"], sh["count"]) == ("H7462", "to pasture", 2)
    assert [x["strongs"] for x in get(client, "/api/lexicon/search?q=love&limit=1")] == ["G0025"]
    assert get(client, "/api/lexicon/search?q=g26")[0]["strongs"] == "G0026"
    assert get(client, "/api/lexicon/search?q=zzz") == get(client, "/api/lexicon/search?q=") == []
    assert get(client, "/api/lexicon/G26")["gloss"] == "love"  # /{strongs} route still reachable


def test_suggest_words(client):
    s = get(client, "/api/suggest?q=love")
    assert [x["kind"] for x in s] == ["word"] * 3
    assert s[0]["action"] == {"type": "wordstudy", "strongs": "G0025"}
    assert get(client, "/api/suggest?q=word shepherd")[0]["action"] == {"type": "wordstudy", "strongs": "H7462"}
    assert get(client, "/api/suggest?q=H2617")[0]["label"].startswith("H2617")
    assert "word" not in [x["kind"] for x in get(client, "/api/suggest?q=john")]  # book names stay references


def test_snapshots_keep_10(client):
    for i in range(12):
        client.post("/api/snapshots", json={"workspace": {"i": i}, "linkSets": {}}, headers=H)
    snaps = get(client, "/api/snapshots")
    assert len(snaps) == 10
    assert get(client, f"/api/snapshots/{snaps[0]['id']}")["workspace"] == {"i": 11}


def test_settings_merge(client):
    assert get(client, "/api/settings") == {"theme": "system", "railWide": False, "reducedMotion": "system"}
    client.put("/api/settings", json={"theme": "dark"}, headers=H)
    client.put("/api/settings", json={"railWide": True, "fontSize": 18}, headers=H)
    assert get(client, "/api/settings") == {"theme": "dark", "railWide": True, "reducedMotion": "system", "fontSize": 18}


def test_static_spa(client):
    assert client.get("/").text == "<html>app</html>"
    assert client.get("/assets/app.js").text == "js"
    assert client.get("/layouts/whatever").text == "<html>app</html>"  # SPA fallback
    assert client.get("/../pyproject.toml").text == "<html>app</html>"
    assert client.get("/api/nope", headers=H).status_code == 404
