"""Canonical 66-book table (Protestant order, KJV versification).

Row: OSIS | name | display abbr | extra parse aliases (normalised: lowercase, no spaces/periods) | verses per chapter.
OSIS id, normalised name and normalised abbr are aliases automatically.
Verse counts generated from eBible.org KJV (31,102 verses).
"""
import re
from typing import NamedTuple

_DATA = """\
Gen|Genesis|Gen|gn ge|31 25 24 26 32 22 24 22 29 32 32 20 18 24 21 16 27 33 38 18 34 24 20 67 34 35 46 22 35 43 55 32 20 31 29 43 36 30 23 23 57 38 34 34 28 34 31 22 33 26
Exod|Exodus|Exod|ex exo exd|22 25 22 31 23 30 25 32 35 29 10 51 22 31 27 36 16 27 25 26 36 31 33 18 40 37 21 43 46 38 18 35 23 35 35 38 29 31 43 38
Lev|Leviticus|Lev|le lv|17 16 17 35 19 30 38 36 24 20 47 8 59 57 33 34 16 30 37 27 24 33 44 23 55 46 34
Num|Numbers|Num|nu nm nb|54 34 51 49 31 27 89 26 23 36 35 16 33 45 41 50 13 32 22 29 35 41 30 25 18 65 23 31 40 16 54 42 56 29 34 13
Deut|Deuteronomy|Deut|dt deu de|46 37 29 49 33 25 26 20 29 22 32 32 18 29 23 22 20 22 21 20 23 30 25 22 19 19 26 68 29 20 30 52 29 12
Josh|Joshua|Josh|jos jsh|18 24 17 24 15 27 26 35 27 43 23 24 33 15 63 10 18 28 51 9 45 34 16 33
Judg|Judges|Judg|jdg jg jdgs|36 23 31 24 31 40 25 35 57 18 40 15 25 20 20 31 13 31 30 48 25
Ruth|Ruth|Ruth|rth ru rut|22 23 18 22
1Sam|1 Samuel|1 Sam|1sa 1sm 1s|28 36 21 22 12 21 17 22 27 27 15 25 23 52 35 23 58 30 24 42 15 23 29 22 44 25 12 25 11 31 13
2Sam|2 Samuel|2 Sam|2sa 2sm 2s|27 32 39 12 25 23 29 18 13 19 27 31 39 33 37 23 29 33 43 26 22 51 39 25
1Kgs|1 Kings|1 Kgs|1ki 1kg 1kin 1k|53 46 28 34 18 38 51 66 28 29 43 33 34 31 34 34 24 46 21 43 29 53
2Kgs|2 Kings|2 Kgs|2ki 2kg 2kin 2k|18 25 27 44 27 33 20 29 37 36 21 21 25 29 38 20 41 37 37 21 26 20 37 20 30
1Chr|1 Chronicles|1 Chr|1ch 1chron|54 55 24 43 26 81 40 40 44 14 47 40 14 17 29 43 27 17 19 8 30 19 32 31 31 32 34 21 30
2Chr|2 Chronicles|2 Chr|2ch 2chron|17 18 17 22 14 42 22 18 31 19 23 16 22 15 19 14 19 34 11 37 20 12 21 27 28 23 9 27 36 27 21 33 25 33 27 23
Ezra|Ezra|Ezra|ezr|11 70 13 24 17 22 28 36 15 44
Neh|Nehemiah|Neh|ne|11 20 32 23 19 19 73 18 38 39 36 47 31
Esth|Esther|Esth|est es|22 23 15 17 14 14 10 17 32 3
Job|Job|Job|jb|22 13 26 21 27 30 21 22 35 22 20 25 28 22 35 22 16 21 29 29 34 30 17 25 6 14 23 28 25 31 40 22 33 37 16 33 24 41 30 24 34 17
Ps|Psalms|Ps|psa psalm pss psm pslm|6 12 8 8 12 10 17 9 20 18 7 8 6 7 5 11 15 50 14 9 13 31 6 10 22 12 14 9 11 12 24 11 22 22 28 12 40 22 13 17 13 11 5 26 17 11 9 14 20 23 19 9 6 7 23 13 11 11 17 12 8 12 11 10 13 20 7 35 36 5 24 20 28 23 10 12 20 72 13 19 16 8 18 12 13 17 7 18 52 17 16 15 5 23 11 13 12 9 9 5 8 28 22 35 45 48 43 13 31 7 10 10 9 8 18 19 2 29 176 7 8 9 4 8 5 6 5 6 8 8 3 18 3 3 21 26 9 8 24 13 10 7 12 15 21 10 20 14 9 6
Prov|Proverbs|Prov|pr prv pro|33 22 35 27 23 35 27 36 18 32 31 28 25 35 33 33 28 24 29 30 31 29 35 34 28 28 27 28 27 33 31
Eccl|Ecclesiastes|Eccl|ec ecc eccles qoh|18 26 22 16 20 12 29 17 18 20 10 14
Song|Song of Solomon|Song|sos so ss sng sol songofsongs canticles cant|17 17 11 16 16 13 13 14
Isa|Isaiah|Isa|is|31 22 26 6 30 13 25 22 21 34 16 6 22 32 9 14 14 7 25 6 17 25 18 23 12 21 13 29 24 33 9 20 24 17 10 22 38 22 8 31 29 25 28 28 25 13 15 22 26 11 23 15 12 17 13 12 21 14 21 22 11 12 19 12 25 24
Jer|Jeremiah|Jer|je jr|19 37 25 31 31 30 34 22 26 25 23 17 27 22 21 21 27 23 15 18 14 30 40 10 38 24 22 17 32 24 40 44 26 22 19 32 21 28 18 16 18 22 13 30 5 28 7 47 39 46 64 34
Lam|Lamentations|Lam|la|22 22 66 22 22
Ezek|Ezekiel|Ezek|eze ezk|28 10 27 17 17 14 27 18 11 22 25 28 23 23 8 63 24 32 14 49 32 31 49 27 17 21 36 26 21 26 18 32 33 31 15 38 28 23 29 49 26 20 27 31 25 24 23 35
Dan|Daniel|Dan|da dn|21 49 30 37 31 28 28 27 27 21 45 13
Hos|Hosea|Hos|ho|11 23 5 19 15 11 16 14 17 15 12 14 16 9
Joel|Joel|Joel|jl joe jol|20 32 21
Amos|Amos|Amos|am amo|15 16 15 13 27 14 17 14 15
Obad|Obadiah|Obad|ob oba|21
Jonah|Jonah|Jonah|jon jnh|17 10 10 11
Mic|Micah|Mic|mi mc|16 13 12 13 15 16 20
Nah|Nahum|Nah|na nam|15 13 19
Hab|Habakkuk|Hab|hb|17 20 19
Zeph|Zephaniah|Zeph|zep zp|18 15 20
Hag|Haggai|Hag|hg|15 23
Zech|Zechariah|Zech|zec zc|21 13 10 14 11 15 14 23 17 12 17 14 9 21
Mal|Malachi|Mal|ml|14 17 18 6
Matt|Matthew|Matt|mt mat|25 23 17 25 48 34 29 34 38 42 30 50 58 36 39 28 27 35 30 34 46 46 39 51 46 75 66 20
Mark|Mark|Mark|mk mr mrk mar|45 28 35 41 43 56 37 38 50 52 33 44 37 72 47 20
Luke|Luke|Luke|lk lu luk|80 52 38 44 39 49 50 56 62 42 54 59 35 35 32 31 37 43 48 47 38 71 56 53
John|John|John|jn jhn joh|51 25 36 54 47 71 53 59 41 42 57 50 38 31 27 33 26 40 42 31 25
Acts|Acts|Acts|ac act|26 47 26 37 42 15 60 40 43 48 30 25 52 28 41 40 34 28 41 38 40 30 35 27 27 32 44 31
Rom|Romans|Rom|ro rm|32 29 31 25 21 23 25 39 33 21 36 21 14 23 33 27
1Cor|1 Corinthians|1 Cor|1co|31 16 23 21 13 20 40 13 27 33 34 31 13 40 58 24
2Cor|2 Corinthians|2 Cor|2co|24 17 18 18 21 18 16 24 15 18 33 21 14
Gal|Galatians|Gal|ga|24 21 29 31 26 18
Eph|Ephesians|Eph|ep|23 22 21 32 33 24
Phil|Philippians|Phil|php pp phi|30 30 21 23
Col|Colossians|Col||29 23 25 18
1Thess|1 Thessalonians|1 Thess|1th 1ths 1thes|10 20 13 18 28
2Thess|2 Thessalonians|2 Thess|2th 2ths 2thes|12 17 18
1Tim|1 Timothy|1 Tim|1ti 1tm|20 15 16 16 25 21
2Tim|2 Timothy|2 Tim|2ti 2tm|18 26 17 22
Titus|Titus|Titus|tit ti|16 15 15
Phlm|Philemon|Phlm|phm philem|25
Heb|Hebrews|Heb|he|14 18 19 16 14 20 28 13 28 39 40 29 25
Jas|James|Jas|jam jm jms|27 26 18 17 20
1Pet|1 Peter|1 Pet|1pe 1pt 1p|25 25 22 19 14
2Pet|2 Peter|2 Pet|2pe 2pt 2p|21 22 18
1John|1 John|1 John|1jn 1jo 1jhn 1j|10 29 24 21 21
2John|2 John|2 John|2jn 2jo 2jhn 2j|13
3John|3 John|3 John|3jn 3jo 3jhn 3j|14
Jude|Jude|Jude|jud jd|25
Rev|Revelation|Rev|re rv revelations apocalypse|20 29 22 11 14 17 17 13 21 11 19 17 18 20 8 21 18 24 21 15 27 21
"""


class Book(NamedTuple):
    num: int
    osis: str
    name: str
    abbr: str
    verses: tuple  # verses[i] = verse count of chapter i+1

    @property
    def chapters(self):
        return len(self.verses)


def norm(s):
    return re.sub(r"[\s.]", "", s.lower())


BOOKS = []  # index = num - 1
ALIASES = {}  # normalised alias -> num
for _num, _line in enumerate(_DATA.splitlines(), 1):
    _osis, _name, _abbr, _al, _v = _line.split("|")
    BOOKS.append(Book(_num, _osis, _name, _abbr, tuple(map(int, _v.split()))))
    for _a in [_osis, _name, _abbr, *_al.split()]:
        ALIASES[norm(_a)] = _num


def book(num):
    return BOOKS[num - 1]
