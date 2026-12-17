"""Human-readable labels for STEPBible morphology codes.

TAHOT (OSHB style): language letter (H Hebrew / A Aramaic) + '/'-separated segments, e.g. HC/Vqw3ms, HTd/Ncfsa.
TAGNT (Robinson style): V-AAI-3S, V-PAP-NSM, N-NSM-T, P-1GS, ADV, PRT-N, N-PRI.
Unknown letters are passed through, so a label never fails.
"""

_P = {"1": "1st", "2": "2nd", "3": "3rd"}
_G = {"m": "masculine", "f": "feminine", "c": "common", "b": "both", "l": "location", "t": "title"}
_N = {"s": "singular", "p": "plural", "d": "dual"}
_S = {"a": "absolute", "c": "construct", "d": "determined"}
_HPOS = {"A": "Adjective", "C": "Conjunction", "c": "Conjunction (waw consecutive)", "D": "Adverb", "N": "Noun", "P": "Pronoun", "R": "Preposition",
         "S": "Suffix", "T": "Particle", "V": "Verb", "x": "Unknown"}
_HSUB = {
    "N": {"c": "common", "g": "gentilic", "p": "proper", "t": "title"},
    "A": {"a": "", "c": "cardinal", "g": "gentilic", "o": "ordinal"},
    "P": {"d": "demonstrative", "f": "indefinite", "i": "interrogative", "p": "personal", "r": "relative"},
    "S": {"d": "directional he", "h": "paragogic he", "n": "paragogic nun", "p": "pronominal"},
    "T": {"a": "affirmation", "c": "conjunction", "d": "article", "e": "exhortation", "i": "interrogative", "j": "interjection",
          "m": "demonstrative", "n": "negative", "o": "object marker", "r": "relative"},
    "R": {"d": "with article"},
}
_STEM_H = {"q": "Qal", "N": "Niphal", "p": "Piel", "P": "Pual", "h": "Hiphil", "H": "Hophal", "t": "Hithpael",
           "o": "Polel", "O": "Polal", "r": "Hithpolel", "m": "Poel", "M": "Poal", "k": "Palel", "K": "Pulal",
           "Q": "Qal passive", "l": "Pilpel", "L": "Polpal", "f": "Hithpalpel", "D": "Nithpael", "j": "Pealal",
           "i": "Pilel", "u": "Hothpaal", "c": "Tiphil", "v": "Hishtaphel", "w": "Nithpalel", "y": "Nithpoel",
           "z": "Hithpoel"}
_STEM_A = {"q": "Peal", "Q": "Peil", "u": "Hithpeel", "p": "Pael", "P": "Ithpaal", "M": "Hithpaal", "a": "Aphel",
           "h": "Haphel", "s": "Saphel", "e": "Shaphel", "H": "Hophal", "i": "Ithpeel", "t": "Hishtaphel",
           "v": "Ishtaphel", "w": "Hithaphel", "o": "Polel", "z": "Ithpoel", "r": "Hithpolel", "f": "Hithpalpel",
           "b": "Hephal", "c": "Tiphel", "m": "Poel", "l": "Palpel", "L": "Ithpalpel", "O": "Ithpolel", "G": "Ittaphal"}
_CONJ = {"p": "perfect", "q": "sequential perfect", "i": "imperfect", "w": "sequential imperfect",
         "u": "conjunctive imperfect",
         "h": "cohortative", "j": "jussive", "v": "imperative", "r": "participle", "s": "passive participle",
         "a": "infinitive absolute", "c": "infinitive construct"}
_HPREFIX = {"C", "c", "R", "Rd", "Td", "Ti"}


def _pgns(rest):
    """Person? gender number state? -> words."""
    out = []
    if rest[:1] in _P:
        out.append(_P[rest[0]])
        rest = rest[1:]
    for table, ch in zip((_G, _N, _S), rest):
        out.append(table.get(ch, ch))
    return [w for w in out if w]


def _hebrew_segment(seg, aramaic):
    pos = seg[:1]
    if pos == "V":
        stem = (_STEM_A if aramaic else _STEM_H).get(seg[1:2], seg[1:2])
        conj, rest = seg[2:3], seg[3:]
        tail = [_S.get(ch, ch) for ch in rest] if conj in "ac" and rest[:1] not in _P else _pgns(rest)  # infinitive: state
        return " ".join(dict.fromkeys(["Verb", stem, *_CONJ.get(conj, conj).split(), *tail]))  # no 'absolute absolute'
    sub = _HSUB.get(pos, {}).get(seg[1:2], seg[1:2]) if len(seg) > 1 else ""
    return " ".join(w for w in [_HPOS.get(pos, pos), sub, *_pgns(seg[2:])] if w)


def hebrew_main(code):
    """The segment describing the word itself (not its conjunction/preposition/article prefixes or suffixes)."""
    segs = code[1:].split("/")
    core = [s for s in segs if s not in _HPREFIX and not s.startswith("S")]
    return (core or [s for s in segs if not s.startswith("S")] or segs)[0]


_GPOS = {"N": "Noun", "A": "Adjective", "T": "Article", "V": "Verb", "P": "Personal pronoun",
         "R": "Relative pronoun", "C": "Reciprocal pronoun", "D": "Demonstrative pronoun",
         "K": "Correlative pronoun", "I": "Interrogative pronoun", "X": "Indefinite pronoun",
         "Q": "Correlative pronoun", "F": "Reflexive pronoun", "S": "Possessive pronoun", "ADV": "Adverb",
         "CONJ": "Conjunction", "COND": "Conditional", "PREP": "Preposition", "PRT": "Particle",
         "INJ": "Interjection", "HEB": "Hebrew word", "ARAM": "Aramaic word"}
_TENSE = {"P": "Present", "I": "Imperfect", "F": "Future", "A": "Aorist", "R": "Perfect", "L": "Pluperfect"}
_VOICE = {"A": "Active", "M": "Middle", "P": "Passive", "E": "Middle or Passive", "D": "Middle deponent",
          "O": "Passive deponent", "N": "Middle or Passive deponent", "Q": "Impersonal active", "X": "No voice"}
_MOOD = {"I": "Indicative", "S": "Subjunctive", "O": "Optative", "M": "Imperative", "N": "Infinitive",
         "P": "Participle", "R": "Imperative participle"}
_CASE = {"N": "nominative", "G": "genitive", "D": "dative", "A": "accusative", "V": "vocative"}
_GN = {"S": "singular", "P": "plural"}
_GG = {"M": "masculine", "F": "feminine", "N": "neuter"}
_EXTRA = {"PRI": "proper indeclinable", "NUI": "numeral indeclinable", "LI": "letter", "OI": "indeclinable",
          "T": "title", "L": "location", "C": "comparative", "S": "superlative", "N": "negative",
          "I": "interrogative", "K": "crasis", "ATT": "Attic", "P": "person", "HEB": "Hebrew", "ARAM": "Aramaic"}


def _cng(s):
    """[person] case number gender, e.g. NSM, 1GS, 3ASM."""
    out = []
    if s[:1] in _P:
        out.append(_P[s[0]] + " person")
        s = s[1:]
    for table, ch in zip((_CASE, _GN, _GG), s):
        out.append(table.get(ch, ch))
    return out


def greek(code):
    parts = code.split(" + ")[0].split("-")  # 'PREP + G4155=V-AAI-3P' (crasis): label the first word
    pos, rest = parts[0], parts[1:]
    words = [_GPOS.get(pos, pos)]
    if pos == "V" and rest:
        tvm = rest[0]
        second = tvm.startswith("2")
        tvm = tvm.lstrip("2")
        words.append(("2nd " if second else "") + _TENSE.get(tvm[:1], tvm[:1]))
        words += [_VOICE.get(tvm[1:2], tvm[1:2]), _MOOD.get(tvm[2:3], tvm[2:3])]
        if len(rest) > 1:
            pn = rest[1]
            words += _cng(pn) if tvm[2:3] in "PR" else [_P.get(pn[:1], pn[:1]) + " person", _GN.get(pn[1:2], pn[1:2])]
        rest = rest[2:]
    elif rest and rest[0] not in _EXTRA:
        if pos == "S" and len(rest[0]) == 5:  # possessive: possessor person+number, then case/number/gender
            words.append(f"{_P.get(rest[0][0], rest[0][0])} {_GN.get(rest[0][1], '')} possessor")
            rest[0] = rest[0][2:]
        words += _cng(rest[0])
        rest = rest[1:]
    words += [_EXTRA.get(x, x) for x in rest]
    return " ".join(w for w in words if w).replace("  ", " ")


def label(code, hebrew):
    """Readable label for a TAHOT (hebrew=True; main word segment only) or TAGNT morph code."""
    if not code:
        return ""
    return _hebrew_segment(hebrew_main(code), code[0] == "A") if hebrew else greek(code)


def form(code, hebrew):
    """Grouping key for the Forms section: Hebrew main segment (prefixes/suffixes dropped), Greek code as-is."""
    return code[0] + hebrew_main(code) if hebrew and code else code


def pos(code, hebrew):
    """Coarse part of speech: 'V', 'N', 'A', 'ADV' or something else; used by the Key Words filter."""
    if not code:
        return ""
    if hebrew:
        p = hebrew_main(code)[:1]
        return "ADV" if p == "D" else p
    return code.split("-")[0]
