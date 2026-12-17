"""Phase 4 (reading plans, compare, copy, home) and Phase 5 (assistant; Anthropic client mocked, no network)."""
import copy as deepcopy
import json
import sqlite3
from datetime import date
from types import SimpleNamespace as NS

import anthropic
import pytest
from anthropic.types.beta import BetaMessage
from fastapi.testclient import TestClient

from telos import assistant, home, library, plans, textops, userdata
from telos.importers import SCHEMA, build_search
from telos.refs import parse_refs
from telos.server import create_app

H = {"X-Telos-Token": "t"}
VERSES = [("BSB", 43, 3, 16, "For God so loved the world that He gave His one and only Son,"),
          ("BSB", 43, 3, 17, "For God did not send His Son into the world to condemn the world."),
          ("KJV", 43, 3, 16, "For God so loved the world, that he gave his only begotten Son,"),
          ("KJV", 43, 3, 17, "For God sent not his Son into the world to condemn the world;"),
          ("WEB", 43, 3, 16, "For God so loved the world, that he gave his one and only Son,"),
          ("BSB", 45, 8, 28, "And we know that God works all things together for the good"),
          ("BSB", 19, 23, 1, "The LORD is my shepherd; I shall not want.")]


@pytest.fixture
def paths(tmp_path):
    lib = tmp_path / "library.sqlite"
    db = sqlite3.connect(lib)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO bibles VALUES (?,?,'en',0,'PD')", [("BSB", "Berean"), ("KJV", "King James"),
                                                                   ("WEB", "World English")])
    db.executemany("INSERT INTO verses VALUES (?,?,?,?,?)", VERSES)
    db.execute("INSERT INTO lexicon VALUES ('G0026','ἀγάπη','agapē','love','<b>love</b>, goodwill')")
    db.execute("INSERT INTO bsb_words VALUES (43,3,16,4,'G0026','loved')")
    db.execute("INSERT INTO resources VALUES ('matthew-henry','Matthew Henry','commentary','PD','')")
    build_search(db)
    db.commit()
    db.close()
    user = tmp_path / "user.sqlite"
    userdata.init(user)
    return lib, user


@pytest.fixture
def client(paths):
    c = TestClient(create_app(*paths, "t"))
    c.headers.update(H)
    return c


@pytest.fixture
def dbs(paths):
    ldb, udb = library.connect(*paths), userdata.connect(paths[1])
    yield ldb, udb
    ldb.close()
    udb.close()


# ---------------------------------------------------------------- reading plans

def test_templates_generate():
    assert parse_refs("John 3:16, 18; Ps 23; 24, Jude 3") == [
        {"book": 43, "chapter": 3, "verse": 16}, {"book": 43, "chapter": 3, "verse": 18},
        {"book": 19, "chapter": 23}, {"book": 19, "chapter": 24}, {"book": 65, "chapter": 1, "verse": 3}]
    year = plans.sessions_for("bible-year")
    assert len(year) == 365 and year[0][0] == {"book": 1, "chapter": 1, "endChapter": 3}
    chapters = [(r["book"], c) for s in year for r in s for c in range(r["chapter"], r.get("endChapter", r["chapter"]) + 1)]
    assert len(chapters) == 1189 and chapters == sorted(chapters)  # every chapter once, canonical
    assert len(plans.sessions_for("nt-90")) == 90 and plans.sessions_for("nt-90")[0][0]["book"] == 40
    pp = plans.sessions_for("psalms-proverbs")
    assert len(pp) == 31 and pp[30][-1] == {"book": 20, "chapter": 31} and all(len(s) >= 2 for s in pp)
    mc = plans.sessions_for("mcheyne")
    assert len(mc) == 365 and mc[0] == [{"book": 1, "chapter": 1}, {"book": 40, "chapter": 1},
                                        {"book": 15, "chapter": 1}, {"book": 44, "chapter": 1}]
    assert mc[364] == [{"book": 14, "chapter": 36}, {"book": 66, "chapter": 22}, {"book": 39, "chapter": 4},
                       {"book": 43, "chapter": 21}]
    custom = plans.sessions_for("custom", "Matt-John", 10)
    assert len(custom) == 10 and custom[-1][-1]["endChapter"] == 21 and custom[-1][-1]["book"] == 43  # whole range
    assert len(plans.sessions_for("custom", "Jude", 5)) == 1  # never more sessions than chapters
    for bad in [("custom", "Rom", 0), ("custom", None, 5), ("chronological", None, None)]:
        with pytest.raises(ValueError):
            plans.sessions_for(*bad)


def test_plan_schedule_groups_and_skip(dbs):
    _, db = dbs
    today = "2026-12-16"  # a Wednesday
    p = plans.create_plan(db, {"template": "nt-90", "start": "2026-12-14"}, today)
    assert p["sessions"][0]["date"] == "2026-12-14" and p["sessions"][0]["refs"][0]["display"] == "Matthew 1–4"
    assert p["group"] == "today" and p["behind"] == 2 and [s["day"] for s in p["due"]] == [1, 2, 3]
    assert plans.set_done(db, p["id"], 1, True)["done"] is True
    assert plans.get_day(db, p["id"], 91) is None and plans.set_done(db, p["id"], 0, True) is None
    s = plans.skip_to_latest(db, p["id"], today)
    assert s["sessions"][0]["date"] == "2026-12-14" and s["sessions"][1]["date"] == today and s["behind"] == 0
    assert s["sessions"][89]["date"] == "2027-03-14"

    mondays = plans.create_plan(db, {"template": "psalms-proverbs", "start": "2026-12-16", "days": [0]}, today)
    assert mondays["sessions"][0]["date"] == "2026-12-21" and mondays["group"] == "later"
    anytime = plans.create_plan(db, {"template": "custom", "range": "Jude", "sessions": 1, "start": None}, today)
    assert anytime["name"] == "Jude in 1 days" and anytime["group"] == "anytime" and anytime["end"] is None
    plans.update_plan(db, mondays["id"], {"archived": True, "name": "Wisdom"}, today)
    groups = plans.list_plans(db, today)
    assert [[p["name"] for p in groups[g]] for g in ("today", "anytime", "later", "archived")] == [
        ["New Testament in 90 Days"], ["Jude in 1 days"], [], ["Wisdom"]]
    plans.set_done(db, anytime["id"], 1, True)
    assert plans.list_plans(db, today)["archived"][0]["name"] == "Jude in 1 days"  # finished -> archived group
    with pytest.raises(ValueError):
        plans.create_plan(db, {"template": "nt-90", "days": [7]})


def test_plan_toggles_interleaved(dbs, paths, monkeypatch):
    """Toggle B starts (own connection, as each request has) while toggle A sits between its read and its write: B must
    wait for A instead of being overwritten by A's stale session list."""
    import threading
    from contextlib import closing
    _, db = dbs
    pid = plans.create_plan(db, {"template": "nt-90"})["id"]
    read, other = plans._row, []

    def row_then_toggle_b(conn, p):
        r = read(conn, p)
        if not other:  # first read = toggle A: start B now, give it time to finish if nothing blocks it
            def toggle_b():
                with closing(userdata.connect(paths[1])) as udb:
                    plans.set_done(udb, pid, 2, True)
            other.append(threading.Thread(target=toggle_b))
            other[0].start()
            other[0].join(0.5)
        return r
    monkeypatch.setattr(plans, "_row", row_then_toggle_b)
    assert plans.set_done(db, pid, 1, True)["done"] is True
    other[0].join()
    monkeypatch.setattr(plans, "_row", read)
    assert [s["done"] for s in plans.get_plan(db, pid)["sessions"][:3]] == [True, True, False]


def test_plan_routes(client):
    assert [t["id"] for t in client.get("/api/plans/templates").json()] == [
        "bible-year", "nt-90", "psalms-proverbs", "mcheyne", "chronological", "custom"]
    p = client.post("/api/plans", json={"template": "mcheyne", "bible": "KJV"}).json()
    assert p["total"] == 365 and p["start"] == date.today().isoformat() and p["group"] == "today"
    assert client.get("/api/plans").json()["today"][0]["id"] == p["id"]
    assert len(client.get(f"/api/plans/{p['id']}/day/1").json()["refs"]) == 4
    assert client.put(f"/api/plans/{p['id']}/day/1", json={"done": True}).json()["done"] is True
    assert client.get(f"/api/plans/{p['id']}").json()["done"] == 1
    assert client.post(f"/api/plans/{p['id']}/skip-to-latest").status_code == 200
    assert client.put(f"/api/plans/{p['id']}", json={"archived": True}).json()["group"] == "archived"
    assert client.post("/api/plans", json={"template": "nope"}).status_code == 400
    assert client.post("/api/plans", json={"template": "nt-90", "start": "soon"}).status_code == 400
    assert client.delete(f"/api/plans/{p['id']}").status_code == 204
    assert client.get(f"/api/plans/{p['id']}").status_code == 404


# ---------------------------------------------------------------- compare + copy

def test_diff():
    d = textops.diff("For God so loved the world", "For God so loved the World,")
    assert d["ops"] == [{"op": "equal", "base": [0, 5], "words": [0, 5]}, {"op": "replace", "base": [5, 6], "words": [5, 6]}]
    assert d["percent"] == 17
    assert textops.diff("For God so loved the world", "for God so loved the World,", {"case", "punct"})["percent"] == 0
    assert textops.diff("λόγος", "λογος", {"marks"})["percent"] == 0
    assert textops.diff("a b c", "a c")["ops"][1] == {"op": "delete", "base": [1, 2], "words": [1, 1]}


def test_compare_route(client):
    r = client.get("/api/compare", params={"ref": "John 3:16-17", "bibles": "BSB,KJV,WEB", "base": "BSB"}).json()
    assert r["display"] == "John 3:16–17" and r["bibles"] == ["BSB", "KJV", "WEB"] and len(r["verses"]) == 2
    v16, v17 = r["verses"]
    assert v16["texts"]["BSB"]["percent"] == 0 and v16["texts"]["BSB"]["ops"] is None
    assert 0 < v16["texts"]["WEB"]["percent"] < v16["texts"]["KJV"]["percent"]
    assert v17["texts"]["WEB"] == {"text": None, "words": [], "ops": None, "percent": None}  # WEB lacks 3:17
    loose = client.get("/api/compare", params={"ref": "John 3:16", "bibles": "BSB,WEB", "ignore": "case,punct"}).json()
    assert loose["verses"][0]["texts"]["WEB"]["percent"] < v16["texts"]["WEB"]["percent"]
    assert loose["average"]["WEB"] == loose["verses"][0]["texts"]["WEB"]["percent"]
    assert client.get("/api/compare", params={"ref": "John 3:16", "bibles": "BSB,XYZ"}).status_code == 400
    assert client.get("/api/compare", params={"ref": "John 3:16", "ignore": "vowels"}).status_code == 400
    assert client.get("/api/compare", params={"ref": "Jn 99"}).status_code == 400


def test_copy(client, dbs):
    ldb, _ = dbs
    plain = textops.copy(ldb, "John 3:16-17", "BSB")
    assert plain["text"].startswith("John 3:16–17 BSB 16 For God so loved") and " 17 For God did not" in plain["text"]
    after = textops.copy(ldb, "John 3:16", "BSB", ref_pos="after", numbers=False, quotes=True, abbr=False)
    assert after["text"] == "“For God so loved the world that He gave His one and only Son,” (John 3:16)"
    lines = textops.copy(ldb, "John 3:16-17; Ps 23:1", "BSB", lines=True)
    assert lines["refs"] == ["John 3:16–17", "Psalm 23:1"] and "\n\nPsalm 23:1 BSB\n1 The LORD" in lines["text"]
    md = textops.copy(ldb, "Rom 8:28", "BSB", "markdown")
    assert md["text"] == "**Romans 8:28 BSB**\n> **28** And we know that God works all things together for the good"
    html = client.get("/api/copy", params={"ref": "John 3:16", "format": "html", "refPosition": "after"}).json()
    assert html["text"].startswith("<blockquote><p><sup>16</sup> For God") and html["text"].endswith(
        "<cite>John 3:16 BSB</cite></blockquote>") and html["plain"].endswith("(John 3:16 BSB)")
    for bad in [{"ref": "John 3:16", "format": "pdf"}, {"ref": "Gen 1:1"}, {"ref": "John 3:16", "bible": "XYZ"},
                {"ref": "nonsense"}]:
        assert client.get("/api/copy", params=bad).status_code == 400


# ---------------------------------------------------------------- home

def test_home(client, dbs):
    ldb, udb = dbs
    assert len(home.VOTD) >= 365
    n, base = len(home.VOTD), date(2026, 12, 16).toordinal()
    day = date.fromordinal(base - base % n + home.VOTD.index("John 3:16"))
    assert home.verse_of_day(ldb, day)["text"].startswith("For God so loved")
    assert home.verse_of_day(ldb, day) == home.verse_of_day(ldb, day)

    h = client.get("/api/home").json()
    assert h["continueReading"] is None and h["plans"] == [] and h["verseOfDay"]["date"] == date.today().isoformat()
    assert h["stats"] == {"bibles": 3, "commentaries": 1, "pdfs": 0, "notes": 0, "highlights": 0, "plans": 0}
    client.post("/api/snapshots", json={"workspace": {}, "linkSets": {"A": {"book": 43, "chapter": 3}}})
    assert client.get("/api/home").json()["continueReading"]["display"] == "John 3"
    client.put("/api/settings", json={"lastRef": {"ref": "Rom 8:28", "bible": "KJV"}})
    client.post("/api/notes", json={"title": "Grace", "body": "x", "anchors": [{"ref": "John 3:16"}]})
    client.post("/api/plans", json={"template": "nt-90"})
    client.put("/api/layouts/Mine", json={"workspace": {}, "pinned": True})
    h = client.get("/api/home").json()
    assert h["continueReading"] == {"ref": {"book": 45, "chapter": 8, "verse": 28}, "display": "Romans 8:28",
                                    "bible": "KJV", "source": "settings"}
    assert h["plans"][0]["due"][0]["refs"][0]["display"] == "Matthew 1–4"
    assert h["recentNotes"][0]["title"] == "Grace" and [l["name"] for l in h["pinnedLayouts"]] == ["Mine"]
    assert h["stats"]["notes"] == 1 and h["stats"]["plans"] == 1
    client.put("/api/settings", json={"lastRef": "John 3:16"})  # a plain ref also works; still beats the snapshot
    assert client.get("/api/home").json()["continueReading"] == {"ref": {"book": 43, "chapter": 3, "verse": 16},
                                                                 "display": "John 3:16", "bible": None,
                                                                 "source": "settings"}


# ---------------------------------------------------------------- assistant: tools

def test_tools(dbs):
    ldb, udb = dbs
    p = assistant.t_get_passage(ldb, udb, "John 3:16-17", "KJV")
    assert p["ref"] == "John 3:16–17" and p["verses"][0] == {"v": "3:16", "text": VERSES[2][4]}
    assert assistant.t_search_bible(ldb, udb, "loved world", "BSB")["hits"][0]["ref"] == "John 3:16"
    w = assistant.t_word_study(ldb, udb, "agapē")
    assert w["definition"]["items"][0]["strongs"] == "G0026" and w["translation"]["items"][0]["rendering"] == "loved"
    assert assistant.t_word_study(ldb, udb, "Agape")["definition"]["items"][0]["strongs"] == "G0026"  # no macron
    assert assistant.t_word_study(ldb, udb, "nothing")["error"]
    assert assistant.t_passage_guide_section(ldb, udb, "John 3:16", "crossrefs")["items"] == []
    assert assistant.t_factbook_lookup(ldb, udb, "John")["key"] == "book:43"
    assert assistant.t_search_library(ldb, udb, "grace") == {"total": 0, "hits": []}
    from telos import notes
    notes.create_note(udb, {"title": "N", "body": "b", "anchors": [{"ref": "John 3:16"}]})
    assert assistant.t_list_notes(ldb, udb, "John 3")[0]["anchors"] == ["John 3:16"]

    assert assistant.valid("get_passage", {"ref": "John 3:16"})
    assert not assistant.valid("get_passage", {"ref": "John 3:16", "x": "1"})  # extra key
    assert not assistant.valid("get_passage", {"bible": "BSB"})  # missing required
    assert not assistant.valid("passage_guide_section", {"ref": "John 3", "section": "sermons"})  # enum
    out, err = assistant.run_tool(ldb, udb, "get_passage", {"ref": 3})
    assert err and json.loads(out) == {"INVALID_JSON": '{"ref": 3}'}
    out, err = assistant.run_tool(ldb, udb, "get_passage", {"ref": "Jn 99"})
    assert err and out.startswith("ValueError")
    assert all(t["strict"] and t["eager_input_streaming"] and t["input_schema"]["additionalProperties"] is False
               for t in assistant.TOOLS)


def test_ant_found_on_fresh_path(monkeypatch):
    """A stale process PATH without `ant` still finds it on the PATH stored now (registry on Windows)."""
    monkeypatch.setattr(assistant.shutil, "which", lambda name, path=None: path and r"C:\ant\ant.exe")
    monkeypatch.setattr(assistant, "_registry_path", lambda: r"C:\ant")
    monkeypatch.setattr(assistant.subprocess, "run", lambda *a, **k: NS(stdout="ant 2.21.0", stderr=""))
    assert assistant._ant() == r"C:\ant\ant.exe"
    monkeypatch.setattr(assistant, "_registry_path", lambda: None)
    assert assistant._ant() is None


def test_ant_status_parse():
    # ant 2.21 layout: a "Credentials: <path>" header line comes before the Credentials block
    signed = ("Active profile:  default\nConfig dir:      C:\\Users\\x\\AppData\\Roaming\\Anthropic\n"
              "Credentials:     C:\\Users\\x\\AppData\\Roaming\\Anthropic\\credentials\\default.json\n\nCredentials\n"
              "  Logged in to Acme as x@example.com\n  (active) * Profile (user_oauth)   default\n"
              "      organization:   Acme\n\nBase URL\n  (active) * SDK default   https://api.anthropic.com\n")
    st = assistant.parse_ant_status(signed)
    assert st["signedIn"] and st["method"] == "ant" and st["account"]["organization"] == "Acme"
    nobody = "Credentials\n  (profile \"default\" not configured)\n\nProfiles\n  (active) * default\n"
    assert assistant.parse_ant_status(nobody)["signedIn"] is False
    key = "Credentials\n  (active) * ANTHROPIC_API_KEY\n"
    assert assistant.parse_ant_status(key)["method"] == "apikey"


def test_auth_routes(client, monkeypatch):
    store = {}
    monkeypatch.setattr(assistant.shutil, "which", lambda name, path=None: None)
    monkeypatch.setattr(assistant.keyring, "get_password", lambda s, k: store.get((s, k)))
    monkeypatch.setattr(assistant.keyring, "set_password", lambda s, k, v: store.__setitem__((s, k), v))
    def delete(s, k):
        if store.pop((s, k), None) is None:
            raise assistant.keyring.errors.PasswordDeleteError(k)
    monkeypatch.setattr(assistant.keyring, "delete_password", delete)
    st = client.get("/api/assistant/status").json()
    assert st["signedIn"] is False and st["ant"] == {"installed": False} and "go install" in st["install"]["go"]
    assert st["defaultModel"] == "claude-opus-5-5" and len(st["models"]) == 4
    assert client.post("/api/assistant/login").status_code == 409
    r = client.post("/api/assistant/apikey", json={"key": " sk-ant-secret "})
    assert r.json() == {"stored": True} and "secret" not in r.text and store[("telos-study", "api-key")] == "sk-ant-secret"
    st = client.get("/api/assistant/status").json()
    assert st["signedIn"] and st["method"] == "apikey" and "secret" not in json.dumps(st)
    assert client.post("/api/assistant/apikey", json={"key": ""}).status_code == 400
    assert client.delete("/api/assistant/apikey").status_code == 204 and not store
    assert client.delete("/api/assistant/apikey").status_code == 204  # idempotent


# ---------------------------------------------------------------- assistant: chat (mocked client)

def ev(kind, **kw):
    return NS(type=kind, **kw)


def text(t):
    return ev("content_block_delta", delta=NS(type="text_delta", text=t))


def thinking(t):
    return ev("content_block_delta", delta=NS(type="thinking_delta", thinking=t))


def message(content, stop, model="claude-opus-5-5", stop_details=None):
    return BetaMessage.model_validate({"id": "msg", "type": "message", "role": "assistant", "model": model,
                                       "content": content, "stop_reason": stop, "stop_sequence": None,
                                       "stop_details": stop_details, "usage": {"input_tokens": 1, "output_tokens": 1}})


class FakeStream:
    def __init__(self, events, msg):
        self.events, self.msg = events, msg

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(self.events)

    def get_final_message(self):
        return self.msg


class FakeClient:
    def __init__(self, turns):
        self.turns, self.calls = list(turns), []
        self.beta = NS(messages=NS(stream=self.stream))

    def stream(self, **kw):
        self.calls.append(deepcopy.deepcopy(kw))
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return FakeStream(*turn)


def sse(resp):
    out = []
    for chunk in resp.text.strip().split("\n\n"):
        head, data = chunk.split("\n", 1)
        out.append((head.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


@pytest.fixture
def fake(monkeypatch):
    def install(*turns):
        c = FakeClient(turns)
        monkeypatch.setattr(assistant, "make_client", lambda: c)
        return c
    return install


THINK = {"type": "thinking", "thinking": "Need the verse.", "signature": "sig"}
USE = {"type": "tool_use", "id": "tu1", "name": "get_passage", "input": {"ref": "John 3:16"}}
ANSWER = {"type": "text", "text": "God loved the world [[ref:John 3:16]]."}


def test_chat_tool_loop_and_persistence(client, fake):
    c = fake(([thinking("Need the verse."), ev("content_block_start", content_block=NS(type="tool_use"))],
              message([THINK, USE], "tool_use")),
             ([text("God loved "), text("the world [[ref:John 3:16]].")], message([ANSWER], "end_turn")))
    r = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "What does John 3:16 say?"}],
                                                  "context": {"ref": "John 3:16", "panelKinds": ["bible", "guide"]}})
    assert r.headers["content-type"].startswith("text/event-stream")
    events = sse(r)
    assert [e for e, _ in events] == ["thinking", "tool_use", "tool_result", "text", "text", "done"]
    assert events[1][1] == {"id": "tu1", "name": "get_passage", "input": {"ref": "John 3:16"}}
    assert events[2][1]["isError"] is False and events[-1][1]["stopReason"] == "end_turn"

    first, second = c.calls
    assert first["model"] == "claude-opus-5-5" and first["max_tokens"] == 64000
    assert first["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert first["output_config"] == {"effort": "medium"}
    assert first["betas"] == ["server-side-fallback-2026-07-01"] and first["fallbacks"] == "default"
    assert first["system"] == second["system"] and first["tools"] == second["tools"]  # stable prefix
    assert "<app_context>current passage: John 3:16; open panels: bible, guide</app_context>" in \
        first["messages"][0]["content"][0]["text"]
    result = second["messages"][2]["content"][0]
    assert result["tool_use_id"] == "tu1" and "For God so loved" in result["content"] and not result["is_error"]
    assert second["messages"][1]["content"] == [THINK, USE]  # assistant content replayed exactly as returned

    cid = events[-1][1]["conversationId"]
    assert client.get("/api/assistant/conversations").json()[0]["title"] == "What does John 3:16 say?"
    stored = client.get(f"/api/assistant/conversations/{cid}").json()["messages"]
    assert len(stored) == 4 and stored[3]["content"] == [ANSWER]

    c2 = fake(([text("Yes.")], message([{"type": "text", "text": "Yes."}], "end_turn", "claude-haiku-5-5")))
    client.post("/api/assistant/chat", json={"conversationId": cid, "model": "claude-haiku-5-5",
                                             "messages": [{"role": "user", "content": "Sure?"}]})
    call = c2.calls[0]
    assert call["messages"][:4] == stored and call["messages"][4]["content"] == [{"type": "text", "text": "Sure?"}]
    assert "betas" not in call and "fallbacks" not in call  # no server-side fallback for Haiku 5.5
    assert client.get(f"/api/assistant/conversations/{cid}").json()["model"] == "claude-haiku-5-5"
    assert client.delete(f"/api/assistant/conversations/{cid}").status_code == 204
    assert client.get(f"/api/assistant/conversations/{cid}").status_code == 404


def test_chat_refusal_fallback_and_errors(client, fake, monkeypatch):
    fake(([text("partial")], message([{"type": "text", "text": "partial"}], "refusal",
                                     stop_details={"type": "refusal", "category": "bio", "explanation": "x"})))
    events = sse(client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Hi"}]}))
    assert events[-2] == ("refusal", {"category": "bio", "explanation": "x"}) and events[-1][1]["stopReason"] == "refusal"
    cid = events[-1][1]["conversationId"]
    assert len(client.get(f"/api/assistant/conversations/{cid}").json()["messages"]) == 1  # refused turn not kept

    fb = {"type": "fallback", "from": {"model": "claude-opus-5-5"}, "to": {"model": "claude-opus-5"},
          "trigger": {"type": "refusal", "category": "cyber"}}
    c = fake(([ev("content_block_start", content_block=NS(type="fallback", from_=NS(model="claude-opus-5-5"),
                                                           to=NS(model="claude-opus-5"))), text("Answer")],
              message([THINK, {"type": "text", "text": "Par"}, fb, ANSWER], "end_turn", "claude-opus-5")))
    events = sse(client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Hi"}]}))
    assert events[0] == ("fallback", {"from": "claude-opus-5-5", "to": "claude-opus-5"})
    assert events[-1][1]["model"] == "claude-opus-5"
    stored = client.get(f"/api/assistant/conversations/{events[-1][1]['conversationId']}").json()["messages"]
    assert stored[-1]["content"] == [{"type": "text", "text": "Par"}, fb, ANSWER]  # thinking before boundary dropped

    fake(([], message([{**USE, "input": {"ref": "John 3:16", "extra": "x"}}], "tool_use")),
         ([], message([ANSWER], "end_turn")))
    events = sse(client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Hi"}]}))
    assert ("tool_result", {"id": "tu1", "name": "get_passage", "isError": True}) in events

    fake(([], message([{"type": "text", "text": "x"}, USE], "max_tokens")))
    events = sse(client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Hi"}]}))
    assert events[0][1]["kind"] == "max_tokens" and ("tool_use" not in [e for e, _ in events])

    c = fake(ValueError("bad json"), ([], message([ANSWER], "end_turn")))
    events = sse(client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Hi"}]}))
    assert len(c.calls) == 2 and events[-1][1]["stopReason"] == "end_turn"  # unparseable tool JSON: re-issued

    def no_creds():
        raise anthropic.AnthropicError("Could not resolve authentication method")
    monkeypatch.setattr(assistant, "make_client", no_creds)
    events = sse(client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "Hi"}]}))
    assert events[0][0] == "error" and events[0][1]["kind"] == "auth" and events[-1][0] == "done"

    assert client.post("/api/assistant/chat", json={"model": "gpt-4", "messages": [{"role": "user", "content": "x"}]
                                                    }).status_code == 400
    assert client.post("/api/assistant/chat", json={"messages": []}).status_code == 400
    assert client.post("/api/assistant/chat", json={"messages": [{"role": "assistant", "content": "x"}]}).status_code == 400
    assert client.post("/api/assistant/chat", json={"conversationId": 999,
                                                    "messages": [{"role": "user", "content": "x"}]}).status_code == 404


def test_chronological_plan_orders_books_by_event_dates():
    ldb = sqlite3.connect(":memory:")
    ldb.executescript(SCHEMA)
    ev = lambda i, key, book, n: [ldb.execute("INSERT INTO entity_verses VALUES (?,?,?,?)", (f"e{i}", book, 1, v))
                                  for v in range(1, n + 1)] + [ldb.execute(
        "INSERT INTO entities VALUES (?, 'event', ?, ?, 0, ?)", (f"e{i}", f"E{i}", f"e{i}", json.dumps({"sortKey": key})))]
    ev(1, -4000, 1, 25)   # Genesis: anchored early
    ev(2, -2000, 18, 25)  # Job: patriarchal
    ev(3, -1000, 10, 25)  # 2 Samuel
    ev(4, 30, 40, 25)     # Matthew
    ev(5, -3000, 58, 3)   # Hebrews: too few links to place itself, follows Philemon
    chs = plans.chronological_chapters(ldb)
    order = list(dict.fromkeys(b for b, _ in chs))
    assert len(chs) == 1189 and order[:10] == [*range(1, 10), 18]  # undated Exodus-1 Samuel follow Genesis
    assert order.index(19) == order.index(10) + 1  # Psalms beside 2 Samuel, not beside Job
    assert order.index(58) == order.index(57) + 1 and order[-1] == 66
    assert len(plans.sessions_for("chronological", ldb=ldb)) == 365
    with pytest.raises(ValueError):
        plans.sessions_for("chronological")
