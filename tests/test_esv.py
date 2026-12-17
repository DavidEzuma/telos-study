"""ESV PDF importer on a tiny synthetic PDF that mimics the journaling-edition layout (made-up text only)."""
import sqlite3

from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject

from telos.importers import SCHEMA, build_esv, esv

SC = ["o", "r", "d", "s", "a", "l", "m", "i", "b", "k", "h", "e"]  # small-cap glyphs at codes 14.. of the verse font
FONTS = {"B": ("Lexiconcb", [f"{c}.sc" for c in SC]), "V": ("Helvetica-Bold", []), "C": ("MercuryDisplay-Roman", []),
         "H": ("LexiconNo1-ItalicC", []), "I": ("LexiconNo1-ItalicA", []), "R": ("LexiconNo1-RomanA", []),
         "F": ("MyriadPro-Regular", [])}


def sc(word):
    return bytes(SC.index(c) + 14 for c in word)


def t(font, size, x, y, s):
    return b"BT /%s 1 Tf %g 0 0 %g %g %g Tm (%s) Tj ET\n" % (font.encode(), size, size, x, y, s)


SHY = b"/Span <</ActualText <FEFF00AD>>> BDC BT /B 1 Tf 9.5 0 0 9.5 %g %g Tm ( ) Tj ET EMC\n"

PAGES = [
    t("C", 21, 200, 680, b"PREFACE") + t("B", 9.5, 61, 600, b"Front matter is skipped."),
    t("R", 9.5, 430, 758, b"GENESIS 1:1\x962:2") + t("R", 9.5, 480, 36, b"1")
    + t("C", 21, 200, 680, b"GENESIS") + t("H", 9.5, 61, 650, b"The Zebra Day")
    + t("C", 37.76, 60, 612, b"1") + t("B", 37.76, 80, 612, b"\xa0")
    + t("B", 9.5, 90, 630, b"Alpha words begin here,") + t("I", 6.2, 200, 633, b"1")  # footnote marker
    + t("B", 9.5, 203, 630, b" then more ")
    + t("B", 9.5, 90, 612, b"\x93quoted\x94 sepa") + t("B", 9.5, 359.8, 612, b"-")  # layout hyphen
    + t("B", 9.5, 61, 594, b"rate words. ") + t("V", 5, 150, 597.5, b"2") + t("B", 4.75, 153, 594, b"\xa0")
    + t("B", 9.5, 156, 594, b"The L" + sc("ord") + b" said cov") + SHY % (300, 594)  # mid-line break point
    + t("B", 9.5, 310, 594, b"enant to Paddan-") + SHY % (355, 594)  # real hyphen ending the line
    + t("B", 9.5, 61, 576, b"aram is far.")
    + t("F", 5.25, 61, 56, b"1") + t("F", 7.5, 64, 54, b"Or a made-up footnote"),
    # poetry: content stream emits the verse numbers first, then the lines
    t("C", 21, 200, 680, b"THE PSALMS") + t("B", 9.5, 183, 650, b"B" + sc("ook") + b" ONE")
    + t("C", 37.76, 60, 600, b"1") + t("V", 5, 61.2, 603.5, b"1") + t("V", 5, 61.2, 567.5, b"2")
    + t("B", 8.55, 80, 618, b"A P" + sc("salm") + b" of Z" + sc("ib") + b".")
    + t("B", 9.5, 70, 600, b"Happy is the zib") + t("B", 9.5, 80, 582, b"who hops all day.")
    + t("B", 9.5, 70, 564, b"It rests at night.") + t("I", 9.5, 300, 564, b"\x08Selah"),
    # a drop cap followed by the previous chapter's last verse, then a bracketed editorial note
    t("B", 9.5, 61, 450, b"[S" + sc("ome") + b" MANUSCRIPTS LACK 1:3.]")
    + t("C", 37.76, 60, 400, b"2") + t("V", 5, 80, 421.5, b"3") + t("B", 9.5, 84, 418, b"[[Late verse.")
    + t("V", 5, 200, 421.5, b"1") + t("B", 9.5, 204, 418, b"New chapter."),
    t("C", 21, 200, 680, b"OBADIAH") + t("B", 9.5, 90, 630, b"One chapter, no number."),
]


def make_pdf(path):
    w = PdfWriter()
    fonts = DictionaryObject()
    for key, (base, diffs) in FONTS.items():
        enc = DictionaryObject({NameObject("/BaseEncoding"): NameObject("/WinAnsiEncoding")})
        if diffs:
            enc[NameObject("/Differences")] = ArrayObject([NumberObject(14)] + [NameObject("/" + d) for d in diffs])
        fonts[NameObject("/" + key)] = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/ABCDEF+" + base), NameObject("/Encoding"): enc})
    for content in PAGES:
        page = w.add_blank_page(612, 792)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
        stream = DecodedStreamObject()
        stream.set_data(content)
        page.replace_contents(stream)
    w.write(path)
    return path


EXPECTED = [
    (1, 1, 1, "Alpha words begin here, then more “quoted” separate words."),
    (1, 1, 2, "The LORD said covenant to Paddan-aram is far."),
    (19, 1, 1, "A Psalm of Zib. Happy is the zib who hops all day."),
    (19, 1, 2, "It rests at night. Selah"),
    (19, 1, 3, "[[Late verse."),
    (19, 2, 1, "New chapter."),
    (31, 1, 1, "One chapter, no number."),
]


def test_parse_synthetic_pdf(tmp_path):
    assert list(esv.parse(make_pdf(tmp_path / "esv.pdf"))) == EXPECTED


def test_build_esv_replaces_in_place(tmp_path):
    pdf = make_pdf(tmp_path / "esv.pdf")
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA + "CREATE VIRTUAL TABLE verses_fts USING fts5(text, bible UNINDEXED, book UNINDEXED, "
                              "chapter UNINDEXED, verse UNINDEXED);")
    db.execute("INSERT INTO verses VALUES ('KJV', 1, 1, 1, 'Zib zab')")
    db.execute("INSERT INTO verses_fts VALUES ('Zib zab', 'KJV', 1, 1, 1)")
    build_esv(db, pdf)
    build_esv(db, pdf)  # a re-import replaces, never duplicates
    assert db.execute("SELECT name, has_tokens FROM bibles WHERE id='ESV'").fetchall() \
        == [("English Standard Version", 0)]
    assert "Crossway" in db.execute("SELECT license FROM bibles WHERE id='ESV'").fetchone()[0]
    assert db.execute("SELECT book, chapter, verse, text FROM verses WHERE bible='ESV' "
                      "ORDER BY book, chapter, verse").fetchall() == EXPECTED
    assert db.execute("SELECT bible, count(*) FROM verses_fts GROUP BY bible").fetchall() == [("ESV", 7), ("KJV", 1)]
    assert db.execute("SELECT book, chapter, verse FROM verses_fts WHERE verses_fts MATCH 'covenant'").fetchall() \
        == [(1, 1, 2)]
