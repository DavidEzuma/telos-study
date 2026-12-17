"""Launch screen: one self-contained HTML page (fonts inlined) shown in the app window while Telos starts."""
import base64
import json
import random
import re
import sqlite3
from pathlib import Path

HERE = Path(__file__).parent
FONTS = ("literata-latin", "literata-greek", "literata-greek-ext", "noto-serif-hebrew")

# (book, chapter, verse, label, Strong's) - each verse's key word is that Strong's number.
VERSES = [
    (58, 4, 12, "Heb 4:12", "G3056"), (43, 1, 1, "John 1:1", "G3056"), (43, 1, 14, "John 1:14", "G3056"),
    (43, 17, 17, "John 17:17", "G3056"), (40, 24, 35, "Matt 24:35", "G3056"), (66, 21, 6, "Rev 21:6", "G5056"),
    (45, 10, 4, "Rom 10:4", "G5056"), (54, 1, 5, "1 Tim 1:5", "G5056"), (1, 1, 1, "Gen 1:1", "H7225"),
    (19, 33, 6, "Ps 33:6", "H1697"), (19, 119, 105, "Ps 119:105", "H1697"), (23, 40, 8, "Isa 40:8", "H1697"),
]
FALLBACK = {"ref": "Gen 1:1", "text": "In the beginning God created the heavens and the earth.",
            "key": "beginning", "lemma": "רֵאשִׁית", "num": "H7225"}  # BSB, public domain: first run has no library yet


def pick_verse(library_db, choice=random.choice):
    """A random curated verse from the library: BSB text, the lexicon lemma, and the BSB word(s) to highlight."""
    if not Path(library_db).exists():
        return FALLBACK
    b, c, v, ref, strongs = choice(VERSES)
    try:
        with sqlite3.connect(f"file:{library_db}?mode=ro", uri=True) as db:
            text = db.execute("SELECT text FROM verses WHERE bible='BSB' AND book=? AND chapter=? AND verse=?",
                              (b, c, v)).fetchone()[0]
            lemma = db.execute("SELECT lemma FROM lexicon WHERE strongs LIKE ? ORDER BY strongs",
                               (strongs + "%",)).fetchone()[0]
            eng = db.execute("SELECT english FROM bsb_words WHERE book=? AND chapter=? AND verse=? AND strongs LIKE ?",
                             (b, c, v, strongs + "%")).fetchone()
    except (sqlite3.Error, TypeError):
        return FALLBACK
    if text.count("“") != text.count("”"):  # a quotation that runs on past this verse
        text = text.replace("“", "").replace("”", "")
    words = re.findall(r"[A-Za-z]+", eng[0]) if eng else []
    return {"ref": ref, "text": text, "key": words[-1] if words else "", "lemma": lemma, "num": strongs}


SIZE = (760, 488)  # launch window; packaging/build.py renders the bootloader still at the same size


def read_settings(user_db):
    try:
        with sqlite3.connect(f"file:{user_db}?mode=ro", uri=True) as db:
            return json.loads(db.execute("SELECT data FROM settings WHERE id = 1").fetchone()[0])
    except (sqlite3.Error, TypeError):
        return {}


def page(library_db, user_db):
    s = read_settings(user_db)
    data = {"verse": pick_verse(library_db), "firstRun": not Path(library_db).exists(),
            "theme": s.get("theme", "system"), "reducedMotion": s.get("reducedMotion", "system")}
    html = (HERE / "index.html").read_text(encoding="utf-8")
    for f in FONTS:
        html = html.replace("{{%s}}" % f, base64.b64encode((HERE / f"{f}-400-normal.woff2").read_bytes()).decode())
    # </ cannot appear inside the inline script
    return html.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
