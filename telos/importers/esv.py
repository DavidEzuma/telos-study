"""ESV from the user's own PDF (Crossway "Portrait Journaling Edition" layout). Personal copy: never redistributed.

pypdf's extract_text() loses the curly quotes of these Type1 fonts, turns discretionary-hyphen spans into spaces and
keeps content-stream order (poetry pages emit all verse numbers first), so this walks the content stream itself and
classifies each text run by font:
  MercuryDisplay-Roman ~21pt   book title (GENESIS, 1 KINGS ...)    MercuryDisplay-Roman ~38pt  chapter number
  Helvetica-Bold 5pt           verse number (superscript)           Lexiconcb ~9.5pt            verse text
  Lexiconcb ~8.5pt             psalm title (kept, as other bibles)  LexiconNo1-ItalicA ~9.5pt   "Selah" (kept)
  everything else              running head, page number, section heading, footnote marker, footnote (dropped)
"""
import re
import unicodedata

from pypdf import PdfReader
from pypdf.generic import ContentStream

from telos.books import ALIASES, norm

GLYPHS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
          "eight": "8", "nine": "9", "fi": "fi", "fl": "fl", "space": " ", "hyphen": "-", "endash": "–",
          "emdash": "—", "quoteleft": "‘", "quoteright": "’", "quotedblleft": "“",
          "quotedblright": "”"}
SC = 0xE000  # small-cap glyphs decode into the private use area until we know which case they stand for
LINE = 18.0  # body line pitch; a chapter drop cap sits on its 2nd line, verse 1 starts on its 1st
# set in the verse font but not scripture: the psalter's BOOK ONE..FIVE and bracketed manuscript notes
SHY = "\N{SOFT HYPHEN}"
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
EDITORIAL = re.compile(r"BOOK (ONE|TWO|THREE|FOUR|FIVE)$|\[.*MANUSCRIPTS.*\]$")


def glyph(name):
    base, _, suffix = name.partition(".")
    if base.startswith("uni") and len(base) == 7:
        return chr(int(base[3:], 16))
    if "_" in base:  # ligature: f_f_i -> ffi
        return "".join(map(glyph, base.split("_")))
    ch = GLYPHS.get(base, base if len(base) == 1 else "\N{REPLACEMENT CHARACTER}")
    return "".join(chr(SC + ord(c)) for c in ch) if suffix == "sc" else ch


def smallcaps(text, upper):
    """In verse text small caps are capitals (L + ORD = LORD); in psalm titles they stand for lowercase letters."""
    def one(c):
        if not SC <= ord(c) < SC + 128:
            return c
        return chr(ord(c) - SC).upper() if upper else chr(ord(c) - SC)
    return "".join(map(one, text))


def font_table(font):
    """byte -> text for a simple (Type1/TrueType) font: WinAnsi base + /Differences glyph names."""
    table = {b: bytes([b]).decode("cp1252", "replace") for b in range(256)}
    enc = font.get("/Encoding")
    enc = enc.get_object() if enc is not None else None
    if hasattr(enc, "get") and "/Differences" in enc:
        code = 0
        for d in enc["/Differences"]:
            if isinstance(d, int):
                code = d
            else:
                table[code] = glyph(str(d)[1:])
                code += 1
    return table


def runs(page):
    """Yield (font, size, x, y, text) per shown string, in content-stream order. A marked-content span with
    /ActualText replaces its glyphs (once): the layout's discretionary hyphens come out as U+00AD."""
    fonts = {k: (str(f.get_object().get("/BaseFont", "")).split("+")[-1], font_table(f.get_object()))
             for k, f in page["/Resources"].get("/Font", {}).items()}
    font, table, fs, tl = "", {}, 1.0, 0.0
    tm = lm = [1, 0, 0, 1, 0, 0]
    spans = []  # per open marked-content span: [ActualText not yet shown] or None

    def move(tx, ty):
        nonlocal tm, lm
        a, b, c, d, e, f = lm
        lm = tm = [a, b, c, d, tx * a + ty * c + e, tx * b + ty * d + f]

    for args, op in ContentStream(page.get_contents(), page.pdf).operations:
        if op == b"BT":
            tm = lm = [1, 0, 0, 1, 0, 0]
        elif op == b"Tf":
            font, table = fonts.get(args[0], ("", {}))
            fs = float(args[1])
        elif op == b"Tm":
            tm = lm = [float(a) for a in args]
        elif op in (b"Td", b"TD"):
            move(float(args[0]), float(args[1]))
            if op == b"TD":
                tl = -float(args[1])
        elif op == b"TL":
            tl = float(args[0])
        elif op in (b"T*", b"'", b'"'):
            move(0, -tl)
        elif op in (b"BDC", b"BMC"):
            props = args[1] if len(args) > 1 and hasattr(args[1], "get") else {}
            spans.append([str(props["/ActualText"])] if "/ActualText" in props else None)
        elif op == b"EMC" and spans:
            spans.pop()
        if op in (b"Tj", b"TJ", b"'", b'"'):
            replaced = [s for s in spans if s is not None]
            if replaced:
                text = "".join(s[0] for s in replaced)
                for s in replaced:
                    s[0] = ""
            else:
                parts = args[-1] if op == b"TJ" else [args[-1]]
                text = "".join(table.get(b, "") for p in parts if isinstance(p, (bytes, str))
                               for b in (p.original_bytes if hasattr(p, "original_bytes") else p))
            if text:
                yield font, round(fs * abs(tm[3]), 2), round(tm[4], 1), round(tm[5], 1), text


def classify(font, size, text):
    """-> 'book' | 'chapter' | 'verse' | 'text' | 'title' | None (dropped)."""
    if font == "MercuryDisplay-Roman":
        return "chapter" if size > 30 else "book" if size > 15 else None
    if font == "Helvetica-Bold":
        return "verse"
    if font == "Lexiconcb" and 8 <= size < 9:
        return "title"
    if font == "Lexiconcb" and 9 <= size < 10 or font == "LexiconNo1-ItalicA" and 9 <= size < 10:
        return "text"
    return None


def page_items(page_runs):
    """Classified runs of one page in reading order: lines top to bottom, each left to right."""
    items = []
    for font, size, x, y, text in page_runs:
        kind = classify(font, size, text)
        if kind is None or not text.strip() and kind != "text":
            continue
        base = y - 3.5 if kind == "verse" else y + LINE if kind == "chapter" else y  # superscript / drop cap
        # x is where a run starts; a lone space set a hair right of a line's first run belongs before it
        items.append([base, x - 1 if not text.strip() else x, kind, text])
    items.sort(key=lambda i: -i[0])
    line, prev = 0, None
    for it in items:  # cluster baselines within 2pt into one line
        if prev is not None and prev - it[0] > 2:
            line += 1
        prev = it[0]
        it[0] = line
    items.sort(key=lambda i: (i[0], i[1]))
    return items


def parse(pdf_path):
    """Yield (book, chapter, verse, text) from the ESV PDF."""
    return parse_pages(runs(p) for p in PdfReader(pdf_path).pages)


def parse_pages(pages):
    """pages: iterable of run lists (see runs()). Front matter before the first book title is skipped."""
    book = chapter = verse = 0
    pending = None  # chapter whose drop cap we passed but whose verse 1 has not started yet
    buf, last_line = [], None

    def flush():
        text = CONTROL.sub(" ", "".join(buf).replace(SHY, ""))  # a \x08 spacer sits before Selah
        text = " ".join(unicodedata.normalize("NFC", text).split())
        buf.clear()
        return (book, chapter, verse, text) if text and book else None

    for pno, page_runs in enumerate(pages):
        for line, _, kind, text in page_items(page_runs):
            if kind == "book":
                title = norm(text).removeprefix("the")  # THE PSALMS, THE SONG OF SOLOMON
                if title in ALIASES:
                    if row := flush():
                        yield row
                    book, chapter, verse, pending = ALIASES[title], 1, 1, None  # 1-chapter books: no number
            elif not book:
                continue  # front matter
            elif kind == "chapter":
                if row := flush():
                    yield row
                pending = [int(text.strip()), True]  # True: no verse number seen since the drop cap
            elif kind == "verse":
                n = int(text.strip())
                if pending and n == 1:
                    if row := flush():
                        yield row
                    chapter, verse, pending = pending[0], 1, None
                elif n != verse:  # psalms number verse 1 after the title; that continues the same verse
                    if row := flush():
                        yield row
                    verse = n
                    if pending:  # a paragraph that starts with the previous chapter's last verse (John 7:53)
                        pending[1] = False
            elif kind in ("text", "title"):
                text = smallcaps(text, upper=kind == "text")
                if EDITORIAL.match(text.strip()):
                    continue
                if pending and pending[1]:  # prose: verse 1 has no number
                    chapter, verse, pending = pending[0], 1, None
                key = (pno, line)
                if last_line is not None and key != last_line and buf:  # new line: join with a space, except
                    s = "".join(buf).rstrip()
                    if s.endswith(SHY):  # break marker after a real hyphen (Paddan-|aram) or none (Beer|sheba)
                        s = s[:-1].rstrip()
                    elif s.endswith("-"):  # hyphen the layout added (sepa-|rate, cov-|enant)
                        s = s[:-1].rstrip()
                    elif not s.endswith("—") and not text.startswith("—"):
                        s += " "
                    buf[:] = [s]
                last_line = key
                buf.append(text)
    if row := flush():
        yield row
