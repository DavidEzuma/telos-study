import pytest

from telos.books import ALIASES, BOOKS, _DATA, norm
from telos.refs import RefError, book_matches, find_book, format_ref, parse_ref


def R(book, chapter, **kw):
    return {"book": book, "chapter": chapter, **kw}


@pytest.mark.parametrize(
    "q, ref, display",
    [
        ("John", R(43, 1), "John 1"),
        ("Jn 3", R(43, 3), "John 3"),
        ("jn 3:16", R(43, 3, verse=16), "John 3:16"),
        ("Jhn 3.16", R(43, 3, verse=16), "John 3:16"),
        ("JOHN 3 : 16", R(43, 3, verse=16), "John 3:16"),
        ("John 3:16-18", R(43, 3, verse=16, endVerse=18), "John 3:16–18"),
        ("John 3:16–18", R(43, 3, verse=16, endVerse=18), "John 3:16–18"),
        ("John 3:16-4:2", R(43, 3, verse=16, endChapter=4, endVerse=2), "John 3:16–4:2"),
        ("John 3:16-3:18", R(43, 3, verse=16, endVerse=18), "John 3:16–18"),
        ("John 3-4:2", R(43, 3, verse=1, endChapter=4, endVerse=2), "John 3:1–4:2"),
        ("Gen 1-3", R(1, 1, endChapter=3), "Genesis 1–3"),
        ("1 Cor 13", R(46, 13), "1 Corinthians 13"),
        ("1co 13:4", R(46, 13, verse=4), "1 Corinthians 13:4"),
        ("1 Cor. 13:4-7", R(46, 13, verse=4, endVerse=7), "1 Corinthians 13:4–7"),
        ("I Cor 13", R(46, 13), "1 Corinthians 13"),
        ("II Kings 2", R(12, 2), "2 Kings 2"),
        ("iii jn 4", R(64, 1, verse=4), "3 John 4"),
        ("First Corinthians 13", R(46, 13), "1 Corinthians 13"),
        ("2nd Tim 3:16", R(55, 3, verse=16), "2 Timothy 3:16"),
        ("Song 2", R(22, 2), "Song of Solomon 2"),
        ("SoS 2", R(22, 2), "Song of Solomon 2"),
        ("Song of Songs 2:1", R(22, 2, verse=1), "Song of Solomon 2:1"),
        ("Ps 23", R(19, 23), "Psalm 23"),
        ("Psalm 23:1", R(19, 23, verse=1), "Psalm 23:1"),
        ("Psalms 119:105", R(19, 119, verse=105), "Psalm 119:105"),
        ("Ps 23-25", R(19, 23, endChapter=25), "Psalms 23–25"),
        ("Jude 5", R(65, 1, verse=5), "Jude 5"),
        ("Jude 3-5", R(65, 1, verse=3, endVerse=5), "Jude 3–5"),
        ("Jude 1:5", R(65, 1, verse=5), "Jude 5"),
        ("Jude", R(65, 1), "Jude"),
        ("Obad 21", R(31, 1, verse=21), "Obadiah 21"),
        ("Phlm 6", R(57, 1, verse=6), "Philemon 6"),
        ("Phil 4:13", R(50, 4, verse=13), "Philippians 4:13"),
        ("Rev. 22:21", R(66, 22, verse=21), "Revelation 22:21"),
        ("genes 1:1", R(1, 1, verse=1), "Genesis 1:1"),
    ],
)
def test_parse_and_format(q, ref, display):
    assert parse_ref(q) == ref
    assert format_ref(ref) == display


@pytest.mark.parametrize(
    "name, num",
    [
        ("Phil", 50), ("Php", 50), ("Phlm", 57), ("Phm", 57), ("Philem", 57), ("Phile", 57),
        ("Jude", 65), ("Jud", 65), ("Judg", 7), ("Jdg", 7), ("Judges", 7),
        ("Jn", 43), ("Jhn", 43), ("Jon", 32), ("Jonah", 32), ("Job", 18), ("Joel", 29),
        ("Jas", 59), ("Jam", 59), ("Ezk", 26), ("Sng", 22), ("Mrk", 41), ("1Jn", 62), ("Nam", 34),
    ],
)
def test_find_book(name, num):
    assert find_book(name) == num


@pytest.mark.parametrize(
    "q",
    [
        "", "   ", "3:16", "Foo 3", "Jo 3", "Ph 1",  # unknown / ambiguous
        "John 22", "John 3:37", "John 0", "John 3:0", "Gen 51",  # out of range
        "John 3:18-16", "Gen 3-1", "John 4:1-3:16",  # backwards
        "Jude 26", "Jude 2:1", "Jude 3-1:5",  # single-chapter limits
        "John 3:16-4:99", "John 3:16:4",
    ],
)
def test_invalid(q):
    with pytest.raises(RefError):
        parse_ref(q)


def test_aliases_unambiguous():
    seen = {}
    for num, line in enumerate(_DATA.splitlines(), 1):
        osis, name, abbr, al, _ = line.split("|")
        for a in {norm(x) for x in [osis, name, abbr, *al.split()]}:
            assert seen.setdefault(a, num) == num, f"alias {a} maps to {seen[a]} and {num}"
    assert len(BOOKS) == 66 and sum(sum(b.verses) for b in BOOKS) == 31102
    assert ALIASES["ps"] == 19


def test_book_matches():
    assert [b.osis for b in book_matches("jo")] == ["Josh", "Job", "Joel", "Jonah", "John"]
    assert book_matches("") == []
