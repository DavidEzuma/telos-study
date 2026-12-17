"""Parallel passages.

- Gospels: the Eusebian canon tables (4th c., public domain) as transcribed with NRSV references by
  Kevin P. Edgecomb at tertullian.org ("All material on this page is in the public domain - copy freely").
  Canons I-IX each row = one parallel set of section numbers per gospel; Canon X (no parallels) is skipped.
  Section list cells look like '73.2&nbsp;&nbsp;9.12-17' (section.canon, ch.v-range; A/B/C verse parts dropped).
- OT: no clean open dataset found, so a small curated table of well-known Samuel/Kings/Chronicles,
  Psalms, Isaiah/Jeremiah and Decalogue parallels (CURATED below).
"""
import html
import re

from telos.refs import parse_ref, span

EUSEBIUS_URL = "https://www.tertullian.org/fathers/eusebius_canon_tables_01.htm"
GOSPELS = {"Mt": 40, "Mk": 41, "Lk": 42, "Jn": 43, "MATTHEW": 40, "MARK": 41, "LUKE": 42, "JOHN": 43}
CURATED = """\
Samuel – Chronicles|1 Sam 31|1 Chr 10:1-12
Samuel – Chronicles|2 Sam 5:1-10|1 Chr 11:1-9
Samuel – Chronicles|2 Sam 5:11-25|1 Chr 14
Samuel – Chronicles|2 Sam 6:1-11|1 Chr 13
Samuel – Chronicles|2 Sam 6:12-19|1 Chr 15:25-16:3
Samuel – Chronicles|2 Sam 7|1 Chr 17
Samuel – Chronicles|2 Sam 8|1 Chr 18
Samuel – Chronicles|2 Sam 10|1 Chr 19
Samuel – Chronicles|2 Sam 24|1 Chr 21
Samuel – Psalms|2 Sam 22|Ps 18
Kings – Chronicles|1 Kgs 3:4-15|2 Chr 1:3-13
Kings – Chronicles|1 Kgs 8|2 Chr 5:2-7:10
Kings – Chronicles|1 Kgs 10:1-13|2 Chr 9:1-12
Kings – Isaiah|2 Kgs 18:13-20:19|Isa 36-39
Kings – Jeremiah|2 Kgs 24:18-25:30|Jer 52
Chronicles – Ezra|2 Chr 36:22-23|Ezra 1:1-3
Chronicles – Psalms|1 Chr 16:8-22|Ps 105:1-15
Chronicles – Psalms|1 Chr 16:23-33|Ps 96
Psalms|Ps 14|Ps 53
Psalms|Ps 40:13-17|Ps 70
Psalms|Ps 108|Ps 57:7-11|Ps 60:5-12
Decalogue|Exod 20:1-17|Deut 5:6-21
Isaiah – Micah|Isa 2:2-4|Mic 4:1-3
"""


def _text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ")).strip()


def _range(s):
    """'1.1-16' / '2.19-3.22' / '6.63B-64A' -> (ch, v, end_ch, end_v)."""
    a, _, b = re.sub(r"[A-C]", "", s).partition("-")
    c, v = map(int, a.split("."))
    if not b:
        return c, v, c, v
    ec, ev = map(int, b.split(".")) if "." in b else (c, int(b))
    return c, v, ec, ev


def parse_eusebius(page):
    """page: HTML text. Yield (label, [(book, ch, v, end_ch, end_v), ...]) per canon row."""
    tables, _, lists = page.partition("Sections with NRSV References")
    sections, gospel = {}, None
    for tok in re.finditer(r"(MATTHEW|MARK|LUKE|JOHN) \(\d+\+?\)|(\d+)\.\d+(?:&nbsp;|\s)+([\d.ABC]+(?:-[\d.ABC]+)?)", lists):
        if tok[1]:
            gospel = GOSPELS[tok[1]]
        elif gospel:
            sections[gospel, int(tok[2])] = _range(tok[3])
    for chunk in re.split(r"CANON ", tables)[1:]:
        title = _text(chunk.split("</P>")[0].split("</p>")[0])
        num = title.split(":")[0].strip()
        if num == "X":
            continue
        rows = [[_text(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
                for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", chunk, re.S | re.I)]
        if not rows:
            continue
        head = rows[0]
        for row in rows[1:]:
            entry = []
            for lab, cell in zip(head + [""], row + [""]):
                if lab in GOSPELS and cell.isdigit() and (GOSPELS[lab], int(cell)) in sections:
                    entry.append((GOSPELS[lab], *sections[GOSPELS[lab], int(cell)]))
                elif lab not in GOSPELS:  # separator column ends one entry
                    if len(entry) > 1:
                        yield f"Eusebian Canon {num}", entry
                    entry = []
            if len(entry) > 1:
                yield f"Eusebian Canon {num}", entry


def parse_curated(text=CURATED):
    for line in text.splitlines():
        label, *refs = line.split("|")
        yield label, [span(parse_ref(r)) for r in refs]
