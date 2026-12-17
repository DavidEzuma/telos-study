import sqlite3

from telos.importers import SCHEMA, add_token_bible, bsb, ebible, stepbible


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
