"""eBible.org VPL zips (public domain): '<CODE> <ch>:<v> text' per line. Both use KJV versification."""
import re

# eBible's own book codes in canon order; deuterocanon codes (TOB, JDT, ...) are skipped.
CODES = (
    "GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SOL ISA JER LAM "
    "EZE DAN HOS JOE AMO OBA JON MIC NAH HAB ZEP HAG ZEC MAL MAT MAR LUK JOH ACT ROM 1CO 2CO GAL EPH PHI "
    "COL 1TH 2TH 1TI 2TI TIT PHM HEB JAM 1PE 2PE 1JO 2JO 3JO JUD REV"
).split()
NUM = {c: i for i, c in enumerate(CODES, 1)}
SOURCES = {  # bible id -> (eBible translation id, name)
    "KJV": ("eng-kjv", "King James Version"),
    "WEB": ("engwebp", "World English Bible"),
}
_LINE = re.compile(r"^(\w{3}) (\d+):(\d+) (.*)$")


def url(tid):
    return f"https://ebible.org/Scriptures/{tid}_vpl.zip"


def parse(lines):
    """Yield (book, chapter, verse, text)."""
    for line in lines:
        m = _LINE.match(line.rstrip("\r\n"))
        text = m and m[4].replace("¶", "").strip()  # drop KJV pilcrow paragraph marks
        if text and m[1] in NUM:
            yield NUM[m[1]], int(m[2]), int(m[3]), text
