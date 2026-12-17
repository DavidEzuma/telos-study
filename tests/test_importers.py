import sqlite3

from telos.importers import SCHEMA, add_token_bible, bsb, ebible, helloao, openbible, parallels, stepbible, theographic
from telos.morph import label
from telos.refs import format_ref, make_ref, parse_ref, span


def test_bsb():
    lines = [
        "﻿The Holy Bible, Berean Standard Bible, BSB is produced in cooperation with ...\t",
        "Verse\tBerean Standard Bible",
        "Genesis 1:1\tIn the beginning God created the heavens and the earth.",
        "Song of Solomon 2:1\tI am a rose of Sharon,",
        "1 John 1:1\tThat which was from the beginning,\r\n",
        "Psalm 3:1\tO LORD, how my foes have increased!",
    ]
    assert list(bsb.parse(lines)) == [
        (1, 1, 1, "In the beginning God created the heavens and the earth."),
        (22, 2, 1, "I am a rose of Sharon,"),
        (62, 1, 1, "That which was from the beginning,"),
        (19, 3, 1, "O LORD, how my foes have increased!"),
    ]


def test_ebible():
    lines = [
        "GEN 1:1 In the beginning God created the heaven and the earth.",
        "TOB 1:1 The book of the words of Tobit",  # deuterocanon: skipped
        "JOH 3:16 ¶ For God so loved the world,",
        "JUD 1:25 To the only wise God our Saviour,",
        "ROM 16:25 ",  # empty verse: skipped
    ]
    assert list(ebible.parse(lines)) == [
        (1, 1, 1, "In the beginning God created the heaven and the earth."),
        (43, 3, 16, "For God so loved the world,"),
        (65, 1, 25, "To the only wise God our Saviour,"),
    ]


TAHOT = [
    "# Gen.1.1\tbe.re.Shit (בְּרֵאשִׁ֖ית)",
    "Eng (Heb) Ref & Type\tHebrew\tTransliteration\tTranslation\tdStrongs\tGrammar",
    "Gen.1.1#01=L\tבְּ/רֵאשִׁית\tbe./re.Shit\tin/ beginning\tH9003/{H7225G}"
    "\tHR/Ncfsa\t\t\tH7225G\t\t\tH9003=ב=in/{H7225G=רֵאשִׁית=: beginning}",
    "Gen.1.1#07=L\tהָ/אָרֶץ\\׃\tha./'A.retz\tthe/ earth\tH9009/{H0776G}"
    "\tHTd/Ncfsa\t\t\tH0776G\t\t\tH9009=ה=the/{H0776G=אֶרֶץ=: earth}",
    "Psa.3.0(3.1)#01=L\tמִזְמוֹר\tmiz.Mor\ta psalm\t{H4210}\tHNcmsa\t\t\tH4210\t\t\t{H4210=מִזְמוֹר=psalm}",
    "Mal.4.1(3.19)#01=L\tכִּי\tki\tfor\t{H3588A}\tHTc\t\t\tH3588A\t\t\t{H3588A=כִּי=for}",
    "1Sa.13.1#04=X\tשְׁלֹשִׁים\tshe.lo.Shim\tthirty\t{H7970}\tHAcbpa\t\t\t\t\t\t",
]


def test_tahot():
    rows = list(stepbible.parse_tahot(TAHOT))
    assert [r[:3] for r in rows] == [(1, 1, 1), (1, 1, 1), (19, 3, 0), (39, 4, 1)]  # Eng refs; X skipped
    b, c, v, surface, lemma, strongs, morph, gloss = rows[0]
    assert surface == "בְּרֵאשִׁית"
    assert (lemma, strongs, morph, gloss) == ("רֵאשִׁית", "H7225G", "HR/Ncfsa", "in beginning")
    assert rows[1][3].endswith("ץ׃") and "\\" not in rows[1][3]
    assert rows[3][5] == "H3588A"


TAGNT = [
    "# Mat.1.1\tΒίβλος \t",
    "Word & Type\tGreek\tEnglish translation\tdStrongs = Grammar\tDictionary form =  Gloss\teditions",
    "Mat.1.1#01=NKO\tΒίβλος (Biblos)\t[The] book\tG0976=N-NSF\tβίβλος=book\tNA28+TR",
    "Mat.1.1#06=NKO\tΔαυὶδ (Dauid)\tof David\tH1732|G1138«G1138=N-GSM-P\tΔαυίδ=David\tNA28",
    "Mat.1.1#09=K\tκαὶ (kai)\tand\tG2532=CONJ\tκαί=and\tTR",  # TR-only: skipped
    "Mat.3.6#06=no\tποταμῷ (potamō)\tRiver\tG4215=N-DSM\tποταμός=river\tNA28",
    "1Jn.2.14[2.13]#01=NKO\tγράφω.¶ (graphō)\tI write\tG1125=V-PAI-1S\tγράφω=to write\tNA28",
]


def test_tagnt():
    rows = list(stepbible.parse_tagnt(TAGNT))
    assert [r[:3] for r in rows] == [(40, 1, 1), (40, 1, 1), (40, 3, 6), (62, 2, 13)]  # [KJV] ref wins
    assert rows[0][3:] == ("Βίβλος", "βίβλος", "G0976", "N-NSF", "[The] book")
    assert rows[1][5:7] == ("G1138", "N-GSM-P")
    assert rows[3][3] == "γράφω."


def test_lexicon():
    lines = [
        "eStrong\tdStrong\tuStrong\tHebrew\tTransliteration\tMorph\tGloss\tMeaning",
        "H0001\tH0001G =\tH0001G\tאָב\tav\tH:N-M\tfather\t1) father<br>2) ancestor",
        "G0002\tG0002 = the Greek of\tH0175\tἈαρών\tAarōn\tN:N-M-P\tAaron\t <b>Aaron</b> ",
    ]
    assert list(stepbible.parse_lexicon(lines)) == [
        ("H0001G", "אָב", "av", "father", "1) father<br>2) ancestor"),
        ("G0002", "Ἀαρών", "Aarōn", "Aaron", "<b>Aaron</b>"),
    ]


def test_token_bible_builds_text_and_positions():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    add_token_bible(db, "TAGNT", "Greek", "grc", stepbible.parse_tagnt(TAGNT))
    assert db.execute("SELECT text FROM verses WHERE book=40 AND chapter=1 AND verse=1").fetchone()[0] == \
        "Βίβλος Δαυὶδ"
    assert [r[0] for r in db.execute("SELECT pos FROM tokens WHERE book=40 AND verse=1")] == [1, 2]


def test_span_make_ref_roundtrip():
    for text, sp in (("John 3", (43, 3, 0, 3, 36)), ("John 3:16", (43, 3, 16, 3, 16)), ("Gen 1-2", (1, 1, 0, 2, 25)),
                     ("John 3:16-4:2", (43, 3, 16, 4, 2)), ("Rom 8:28-30", (45, 8, 28, 8, 30))):
        ref = parse_ref(text)
        assert span(ref) == sp and make_ref(*sp) == ref, text
    assert format_ref(make_ref(19, 23, 0, 23, 0)) == "Psalm 23:1"  # verse 0 alone (a title) shows as verse 1


def test_openbible():
    lines = ["From Verse\tTo Verse\tVotes\t#www.openbible.info CC-BY 2026-12-14",
             "Gen.1.1\tJohn.1.1-John.1.3\t390", "Gen.1.1\tPs.90.2\t-3", "Jude.1.25\tRom.16.27-1Cor.1.2\t4"]
    assert list(openbible.parse(lines)) == [(1, 1, 1, 43, 1, 1, 1, 3, 390), (1, 1, 1, 19, 90, 2, 90, 2, -3),
                                            (65, 1, 25, 45, 16, 27, 16, 27, 4)]  # cross-book range cut


def test_helloao():
    ch = {"number": 3, "introduction": "Intro", "content": [
        {"type": "verse", "number": 1, "content": ["Nicodemus"]}, {"type": "heading", "content": ["x"]},
        {"type": "verse", "number": 22, "content": ["Baptist"]}]}
    assert list(helloao.parse("matthew-henry", [("JHN", ch)])) == [
        (43, 3, 0, 0, "Intro"), (43, 3, 1, 21, "Nicodemus"), (43, 3, 22, 36, "Baptist")]
    notes = {"number": 3, "content": [{"type": "verse", "number": 16, "content": ["3:16-18 God loved"]},
                                      {"type": "verse", "number": 20, "content": ["3:20 light"]}]}
    assert [r[2:4] for r in helloao.parse("tyndale", [("JHN", notes)])] == [(16, 18), (20, 20)]


def test_theographic():
    verses = [{"id": "v1", "fields": {"osisRef": "John.3.1"}}, {"id": "v2", "fields": {"osisRef": "John.3.4"}}]
    people = [{"id": "p1", "fields": {"displayTitle": "Nicodemus", "slug": "nicodemus_2204", "verses": ["v2", "v1"],
                                      "people (from verses)": ["x"], "gender": "Male"}}]
    events = [{"id": "e1", "fields": {"title": "Born again", "verses": ["v1"]}}]
    ents, links = theographic.parse(people, [], events, verses)
    assert ents == [("p1", "person", "Nicodemus", "nicodemus_2204", 2, '{"displayTitle": "Nicodemus", '
                     '"slug": "nicodemus_2204", "gender": "Male"}'), ("e1", "event", "Born again", None, 1, '{"title": "Born again"}')]
    assert links == [("p1", 43, 3, 1), ("p1", 43, 3, 4), ("e1", 43, 3, 1)]



def test_theographic_clean():
    # double-encoded UTF-8 (incl. cp1252-undefined \x9d), the source's U+FFFD/U+00A0 for a non-breaking space
    assert theographic.clean("in â€œthe wildernessâ€\x9d, Paulâ€™s ([2\ufffdSamuel 17:1])\xa0RENÃ†US") == \
        "in “the wilderness”, Paul’s ([2 Samuel 17:1]) RENÆUS"
    ok = "Liège, Sfântu, café” “Zion” – é»"  # genuine accents / punctuation are left alone
    assert theographic.clean(ok) == ok
    people = [{"id": "p1", "fields": {"displayTitle": "David", "dictText": ["at 1\ufffdSam â€œking"]}}]
    assert theographic.parse(people, [], [], [])[0][0][5] == '{"displayTitle": "David", "dictText": ["at 1 Sam “king"]}'



def test_helloao_clean():
    ch = {"number": 10, "introduction": "At CÃ&brvbrsarea", "content": [
        {"type": "verse", "number": 1, "content": ["IRENÃ†US: â€œto bring\xa0them", "HorÃ&brvbr Paulin\u00e6"]}]}
    assert [r[4] for r in helloao.parse("john-gill", [("ACT", ch)])] == [
        "At Cæsarea", "IRENÆUS: “to bring them\nHoræ Paulinæ"]


EUSEBIUS = """<P align="center">CANON I: The Four Gospels</P></B><TABLE><TR>
<TD><B>Mt</B></TD><TD>Mk</TD><TD>Lk</TD><TD>Jn</TD><TD>&nbsp;</TD><TD>Mt</TD><TD>Mk</TD><TD>Lk</TD><TD>Jn</TD></TR>
<TR><TD>8</TD><TD>2</TD><TD>7</TD><TD>10</TD><TD>&nbsp;</TD><TD></TD><TD></TD><TD></TD><TD></TD></TR></TABLE>
<P>CANON X: In Matthew Only</P><TABLE><TR><TD>Mt</TD></TR><TR><TD>2</TD></TR></TABLE>
<p><b>Note: Eusebian Sections with NRSV References</b></p>
<td><p>MATTHEW (355)</b></p></td><td><p>8.1&nbsp;&nbsp;&nbsp;&nbsp;3.3</p></td>
<td><p>MARK (233+)</b></p></td><td><p>2.1&nbsp;&nbsp;1.3</p></td>
<td><p>LUKE (342)</b></p></td><td><p>7.1&nbsp;&nbsp;3.3B-6</p></td>
<td><p>JOHN (232)</b></p></td><td><p>10.1&nbsp;&nbsp;1.22-2.1A</p></td>"""


def test_parallels():
    assert list(parallels.parse_eusebius(EUSEBIUS)) == [
        ("Eusebian Canon I", [(40, 3, 3, 3, 3), (41, 1, 3, 1, 3), (42, 3, 3, 3, 6), (43, 1, 22, 2, 1)])]
    cur = list(parallels.parse_curated("Psalms|Ps 14|Ps 53:1-3"))
    assert cur == [("Psalms", [(19, 14, 0, 14, 7), (19, 53, 1, 53, 3)])]
    assert len(list(parallels.parse_curated())) == len(parallels.CURATED.splitlines())  # every curated ref parses


def test_bsb_tables():
    head = "Heb Sort\tGreek Sort\tBSB Sort\tVerse\tLanguage\t" + "\t".join(f"c{i}" for i in range(5, 23))
    row = lambda bsb, heb, grk, ref, eng: "\t".join(["1", "0", bsb, "1", "x", *[""] * 5, heb, grk, ref, *[""] * 5, eng, "", "", "", ""])
    lines = [head, row("1", "7225", "", "Genesis 1:1", " In the beginning "), row("2", "430", "", "", " God "),
             row("3", "853", "", "", " - "), row("4", "", "", "", ""), row("5", "", "26", "1 John 4:8", " love ")]
    assert list(bsb.parse_tables(lines)) == [(1, 1, 1, 1, "H7225", "In the beginning"), (1, 1, 1, 2, "H0430", "God"),
                                             (62, 4, 8, 5, "G0026", "love")]


def test_morph_labels():
    assert label("HC/Vqw3ms", True) == "Verb Qal sequential imperfect 3rd masculine singular"
    assert label("HTd/Ncfsa", True) == "Noun common feminine singular absolute"
    assert label("HVqaa", True) == "Verb Qal infinitive absolute"
    assert label("AVqp3ms", True).startswith("Verb Peal perfect")
    assert label("V-PAP-NSM", False) == "Verb Present Active Participle nominative singular masculine"
    assert label("V-2AMS-3S", False) == "Verb 2nd Aorist Middle Subjunctive 3rd person singular"
    assert label("N-NSM-T", False) == "Noun nominative singular masculine title"
    assert label("P-1GS", False) == "Personal pronoun 1st person genitive singular"
    assert label("PRT-N", False) == "Particle negative" and label("ADV", False) == "Adverb"
