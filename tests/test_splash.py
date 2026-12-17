import json
import re
import sqlite3

from telos import importers, splash


def test_first_run_page_uses_fallback_and_inlines_everything(tmp_path):
    html = splash.page(tmp_path / "missing.sqlite", tmp_path / "missing-user.sqlite")
    assert "{{" not in html and "/*DATA*/" not in html
    data = json.loads(re.search(r"const DATA = (.*);", html).group(1))
    assert data["firstRun"] and data["verse"] == splash.FALLBACK and data["theme"] == "system"


def test_pick_verse_reads_text_lemma_and_key(tmp_path):
    db_path = tmp_path / "lib.sqlite"
    with sqlite3.connect(db_path) as db:
        db.executescript(importers.SCHEMA)
        db.execute("INSERT INTO verses VALUES ('BSB',66,21,6,?)", ("And He told me, “It is done! the Beginning and the End.",))
        db.execute("INSERT INTO lexicon VALUES ('G5056','τέλος','telos','end','')")
        db.execute("INSERT INTO bsb_words VALUES (66,21,6,9,'G5056','End')")
    v = splash.pick_verse(db_path, choice=lambda vs: next(x for x in vs if x[3] == "Rev 21:6"))
    assert v == {"ref": "Rev 21:6", "text": "And He told me, It is done! the Beginning and the End.",
                 "key": "End", "lemma": "τέλος", "num": "G5056"}


def test_step_count_matches_progress_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(importers, "progress", calls.append)
    src = open(importers.__file__, encoding="utf-8").read()
    # every step is one progress(...) call site; the two loops run once per source
    loops = len(importers.ebible.SOURCES) + len(importers.helloao.COMMENTARIES)
    assert src.count("    progress(") - 2 + loops == importers.step_count()
