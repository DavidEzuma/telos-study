"""Text Comparison (word diff vs a base bible, difflib) and Copy Verses (templated plain/HTML/Markdown)."""
import html
import unicodedata
from difflib import SequenceMatcher

from telos import library
from telos.refs import RefError, format_ref, parse_refs

IGNORES = {"case", "punct", "marks"}
FORMATS = ("plain", "html", "markdown")
MAX_VERSES = 500


def _check_bibles(db, ids):
    known = {b["id"] for b in library.bibles(db)}
    if bad := [b for b in ids if b not in known]:
        raise ValueError(f"Unknown bible: {', '.join(bad)}")


def _norm(word, ignore):
    if "marks" in ignore:
        word = "".join(ch for ch in unicodedata.normalize("NFD", word) if not unicodedata.combining(ch))
    if "punct" in ignore:
        word = "".join(ch for ch in word if not unicodedata.category(ch).startswith("P"))
    return word.casefold() if "case" in ignore else word


def diff(base, other, ignore=()):
    """Word diff of other against base: {words (other's words), ops: [{op, base: [i, j], words: [k, l]}], percent}.
    op = equal | insert | delete | replace (difflib opcodes over whitespace words); percent = 100 * (1 - ratio)."""
    a, b = base.split(), other.split()
    sm = SequenceMatcher(None, [_norm(w, ignore) for w in a], [_norm(w, ignore) for w in b], autojunk=False)
    return {"words": b, "ops": [{"op": t, "base": [i1, i2], "words": [j1, j2]} for t, i1, i2, j1, j2 in sm.get_opcodes()],
            "percent": round(100 * (1 - sm.ratio()))}


def compare(db, ref, bibles, base=None, ignore=()):
    """Per verse of ref, every bible's text and its diff against base. ValueError on unknown bible/ignore flag."""
    if bad := set(ignore) - IGNORES:
        raise ValueError(f"Unknown ignore flag: {', '.join(sorted(bad))}")
    base = base or bibles[0]
    bibles = list(dict.fromkeys([base, *bibles]))
    _check_bibles(db, bibles)
    texts = {bid: {(r["chapter"], r["verse"]): r["text"] for r in library.passage(db, bid, ref, MAX_VERSES)}
             for bid in bibles}
    verses, totals = [], {bid: [] for bid in bibles}
    for c, v in sorted(set().union(*texts.values()))[:MAX_VERSES]:
        bt, row = texts[base].get((c, v)), {}
        for bid in bibles:
            t = texts[bid].get((c, v))
            if bid == base or t is None or bt is None:
                row[bid] = {"text": t, "words": t.split() if t else [], "ops": None, "percent": 0 if bid == base else None}
            else:
                row[bid] = {"text": t, **diff(bt, t, ignore)}
                totals[bid].append(row[bid]["percent"])
        vref = {"book": ref["book"], "chapter": c, "verse": v}
        verses.append({"chapter": c, "verse": v, "display": format_ref(vref), "texts": row})  # verse 0 = title
    return {"ref": ref, "display": format_ref(ref), "base": base, "bibles": bibles, "ignore": sorted(ignore),
            "verses": verses,
            "average": {b: 0 if b == base else round(sum(p) / len(p)) if p else None for b, p in totals.items()}}


def _block(rows, label, fmt, numbers, quotes, lines, ref_pos):
    first = rows[0]["chapter"]
    esc = html.escape if fmt == "html" else str
    num = {"plain": "{} ", "markdown": "**{}** ", "html": "<sup>{}</sup> "}[fmt]
    parts = [(num.format(v if c == first else f"{c}:{v}") if numbers and v else "") + esc(t)
             for c, v, t in ((r["chapter"], r["verse"], r["text"]) for r in rows)]
    body = {"plain": "\n", "markdown": "  \n", "html": "<br>"}[fmt].join(parts) if lines else " ".join(parts)
    if quotes:
        body = f"“{body}”"
    label = esc(label)
    if fmt == "html":
        cite = f"<cite>{label}</cite>"
        return f"<blockquote>{cite if ref_pos == 'before' else ''}<p>{body}</p>{cite if ref_pos == 'after' else ''}</blockquote>"
    if fmt == "markdown":
        quote = "> " + body.replace("\n", "\n> ")
        return f"**{label}**\n{quote}" if ref_pos == "before" else f"{quote}\n>\n> — {label}"
    sep = "\n" if lines else " "
    return f"{label}{sep}{body}" if ref_pos == "before" else f"{body}{sep}({label})"


def copy(db, refs, bible, fmt="plain", ref_pos="before", numbers=True, quotes=False, abbr=True, lines=False):
    """Copy Verses: refs = reference list text ('John 3:16-18; Rom 8:28, 31'). Returns {format, bible, refs, text}
    (+ plain for html, for the text/plain clipboard flavour). ValueError on bad input or no text."""
    if fmt not in FORMATS:
        raise ValueError(f"format: one of {', '.join(FORMATS)}")
    if ref_pos not in ("before", "after"):
        raise ValueError("refPosition: before | after")
    _check_bibles(db, [bible])
    try:
        parsed = parse_refs(refs)
    except RefError as e:
        raise ValueError(str(e))
    blocks, shown = [], []
    for ref in parsed:
        rows = library.passage(db, bible, ref, MAX_VERSES)
        if rows:
            label = format_ref(ref) + (f" {bible}" if abbr else "")
            blocks.append(_block(rows, label, fmt, numbers, quotes, lines, ref_pos))
            shown.append(format_ref(ref))
    if not blocks:
        raise ValueError(f"No text for {refs} in {bible}")
    out = {"format": fmt, "bible": bible, "refs": shown, "text": ("" if fmt == "html" else "\n\n").join(blocks)}
    if fmt == "html":
        out["plain"] = copy(db, refs, bible, "plain", ref_pos, numbers, quotes, abbr, lines)["text"]
    return out
