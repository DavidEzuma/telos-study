"""Reading plans in user.sqlite. Templates are generated in code; a plan stores its sessions with explicit dates so
"skip to latest" can reschedule the unread ones. Session = {day (1-based), date (ISO) | null, refs: [Ref], done}.
A plan without a start date is "anytime" (read at your own pace). Groups, as in the Logos plan manager:
today (a session due today or overdue), anytime, later (nothing due yet), archived (archived or finished).
No chronological template: no open chronological ordering of the whole Bible was found (Theographic dates cover
events, not books like Psalms or the epistles).
"""
import json
from bisect import bisect_left
from datetime import date, timedelta
from itertools import accumulate

from telos.books import BOOKS, book
from telos.refs import format_ref, parse_ref
from telos.search import parse_range
from telos.userdata import now

# Robert Murray M'Cheyne's calendar (1842, public domain), 365 days x 4 tracks (Family 1/2, Secret 1/2), transcribed
# from github.com/speric/mcheyne-api plan.json. Token "+Gen 1-8" = one chapter per day; otherwise one day's reading,
# "&" joins two passages of one day.
MCHEYNE = [
    "+Gen 1-8;Gen 9-10;+Gen 11-34;Gen 35-36;+Gen 37-50;+Exod 1-10;Exod 11:1-12:21;Exod 12:22-51;+Exod 13-40;Lev 1;"
    "Lev 2-3;+Lev 4-10;Lev 11-12;+Lev 13-27;+Num 1-11;Num 12-13;+Num 14-16;Num 17-18;+Num 19-36;+Deut 1-12;"
    "Deut 13-14;+Deut 15-26;Deut 27:1-28:19;Deut 28:20-68;+Deut 29-32;Deut 33-34;+Josh 1-4;Josh 5:1-6:5;Josh 6:6-27;"
    "+Josh 7-11;Josh 12-13;Josh 14-15;Josh 16-17;Josh 18-19;Josh 20-21;+Josh 22-24;+Judg 1-9;Judg 10:1-11:11;"
    "Judg 11:12-40;+Judg 12-21;+Ruth 1-2;Ruth 3-4;+1Sam 1-4;1Sam 5-6;1Sam 7-8;+1Sam 9-20;1Sam 21-22;+1Sam 23-28;"
    "1Sam 29-30;1Sam 31;+2Sam 1-3;2Sam 4-5;+2Sam 6-7;2Sam 8-9;+2Sam 10-24;+1Kgs 1-3;1Kgs 4-5;+1Kgs 6-22;+2Kgs 1-10;"
    "2Kgs 11-12;+2Kgs 13-25;1Chr 1-2;1Chr 3-4;1Chr 5-6;1Chr 7-8;1Chr 9-10;1Chr 11-12;1Chr 13-14;+1Chr 15-18;"
    "1Chr 19-20;+1Chr 21-23;1Chr 24-25;1Chr 26-27;+1Chr 28-29;+2Chr 1-2;2Chr 3-4;2Chr 5:1-6:11;2Chr 6:12-42;"
    "+2Chr 7-10;2Chr 11-12;2Chr 13;2Chr 14-15;+2Chr 16-18;2Chr 19-20;2Chr 21;2Chr 22-23;+2Chr 24-26;2Chr 27-28;"
    "+2Chr 29-36",
    "+Matt 1-28;+Mark 1-16;Luke 1:1-38;Luke 1:39-80;+Luke 2-24;+John 1-21;Ps 1-2;Ps 3-4;Ps 5-6;Ps 7-8;+Ps 9-10;"
    "Ps 11-12;Ps 13-14;Ps 15-16;+Ps 17-19;Ps 20-21;Ps 22;Ps 23-24;Ps 25;Ps 26-27;Ps 28-29;+Ps 30-39;Ps 40-41;"
    "Ps 42-43;+Ps 44-45;Ps 46-47;+Ps 48-51;Ps 52-54;Ps 55;Ps 56-57;Ps 58-59;Ps 60-61;Ps 62-63;Ps 64-65;Ps 66-67;"
    "+Ps 68-69;Ps 70-71;+Ps 72-74;Ps 75-76;Ps 77;Ps 78:1-37;Ps 78:38-72;+Ps 79-80;Ps 81-82;Ps 83-84;Ps 85;Ps 86-87;"
    "+Ps 88-91;Ps 92-93;Ps 94;Ps 95-96;Ps 97-98;Ps 99-101;+Ps 102-107;Ps 108-109;Ps 110-111;Ps 112-113;Ps 114-115;"
    "Ps 116;Ps 117-118;Ps 119:1-24;Ps 119:25-48;Ps 119:49-72;Ps 119:73-96;Ps 119:97-120;Ps 119:121-144;"
    "Ps 119:145-176;Ps 120-122;Ps 123-125;Ps 126-128;Ps 129-131;Ps 132-134;Ps 135-136;Ps 137-138;Ps 139;Ps 140-141;"
    "Ps 142-143;+Ps 144-145;Ps 146-147;Ps 148;Ps 149-150;+Acts 1-28;+Rom 1-16;+1Cor 1-16;+2Cor 1-13;+Gal 1-6;"
    "+Eph 1-6;+Phil 1-4;+Col 1-4;+1Thess 1-5;+2Thess 1-3;+1Tim 1-6;+2Tim 1-4;+Titus 1-3;Phlm;+Heb 1-13;+Jas 1-5;"
    "+1Pet 1-5;+2Pet 1-3;+1John 1-5;2John;3John;Jude;+Rev 1-22",
    "+Ezra 1-10;+Neh 1-13;+Esth 1-8;Esth 9-10;+Job 1-15;Job 16-17;+Job 18-24;Job 25-26;+Job 27-42;+Prov 1-31;"
    "+Eccl 1-12;+Song 1-8;+Isa 1-2;Isa 3-4;+Isa 5-7;Isa 8:1-9:7;Isa 9:8-10:4;Isa 10:5-34;Isa 11-12;+Isa 13-16;"
    "Isa 17-18;Isa 19-20;+Isa 21-66;+Jer 1-29;Jer 30-31;+Jer 32-35;Jer 36&Jer 45;+Jer 37-44;+Jer 46-52;+Lam 1-5;"
    "+Ezek 1-48;+Dan 1-12;+Hos 1-2;Hos 3-4;Hos 5-6;+Hos 7-14;+Joel 1-3;+Amos 1-9;Obad;+Jonah 1-4;+Mic 1-7;+Nah 1-3;"
    "+Hab 1-3;+Zeph 1-3;+Hag 1-2;+Zech 1-11;Zech 12:1-13:1;Zech 13:2-9;Zech 14;+Mal 1-4",
    "+Acts 1-28;+Rom 1-16;+1Cor 1-16;+2Cor 1-13;+Gal 1-6;+Eph 1-6;+Phil 1-4;+Col 1-4;+1Thess 1-5;+2Thess 1-3;"
    "+1Tim 1-6;+2Tim 1-4;+Titus 1-3;Phlm;+Heb 1-13;+Jas 1-5;+1Pet 1-5;+2Pet 1-3;+1John 1-5;2John;3John;Jude;"
    "+Rev 1-22;+Matt 1-28;+Mark 1-16;Ps 1-2;Ps 3-4;Ps 5-6;Ps 7-8;+Ps 9-10;Ps 11-12;Ps 13-14;Ps 15-16;+Ps 17-19;"
    "Ps 20-21;Ps 22;Ps 23-24;Ps 25;Ps 26-27;Ps 28-29;+Ps 30-39;Ps 40-41;Ps 42-43;+Ps 44-45;Ps 46-47;+Ps 48-51;"
    "Ps 52-54;Ps 55;Ps 56-57;Ps 58-59;Ps 60-61;Ps 62-63;Ps 64-65;Ps 66-67;+Ps 68-69;Ps 70-71;+Ps 72-74;Ps 75-76;"
    "Ps 77;Ps 78:1-37;Ps 78:38-72;+Ps 79-80;Ps 81-82;Ps 83-84;+Ps 85-86;Ps 87-88;+Ps 89-91;Ps 92-93;Ps 94;Ps 95-96;"
    "Ps 97-98;Ps 99-101;+Ps 102-107;Ps 108-109;Ps 110-111;Ps 112-113;Ps 114-115;Ps 116;Ps 117-118;Ps 119:1-24;"
    "Ps 119:25-48;Ps 119:49-72;Ps 119:73-96;Ps 119:97-120;Ps 119:121-144;Ps 119:145-176;Ps 120-122;Ps 123-125;"
    "Ps 126-128;Ps 129-131;Ps 132-134;Ps 135-136;Ps 137-138;Ps 139;Ps 140-141;+Ps 142-145;Ps 146-147;Ps 148-150;"
    "Luke 1:1-38;Luke 1:39-80;+Luke 2-24;+John 1-21",
]

TEMPLATES = {
    "bible-year": {"name": "Bible in a Year", "description": "Genesis to Revelation in canonical order", "sessions": 365},
    "nt-90": {"name": "New Testament in 90 Days", "description": "Matthew to Revelation", "sessions": 90},
    "psalms-proverbs": {"name": "Psalms & Proverbs", "description": "A chapter of Proverbs and a share of the Psalms "
                        "each day; both books every month", "sessions": 31},
    "mcheyne": {"name": "M'Cheyne Calendar", "description": "Robert Murray M'Cheyne's four daily readings: the Old "
                "Testament once, the New Testament and Psalms twice in a year", "sessions": 365},
    "chronological": {"name": "Chronological (approximate)", "description": "The whole Bible in a year, books ordered by "
                      "the dates of their events (Theographic Bible Metadata); books with few dated events follow the "
                      "book before them, Psalms sits with David and Solomon's books with Solomon", "sessions": 365},
    "custom": {"name": "Custom plan", "description": "Any book range over the number of sessions you choose",
               "sessions": None},
}
MAX_SESSIONS = 2000


def _chapters(lo, hi):
    """Chapters of canonical books lo..hi -> [(book, chapter)]."""
    return [(b.num, c) for b in BOOKS[lo - 1:hi] for c in range(1, b.chapters + 1)]


def split(chapters, n):
    """[(book, chapter)] -> n non-empty sessions of consecutive chapters, balanced by verse count -> [[Ref]]."""
    n = max(1, min(n, len(chapters)))
    cum = list(accumulate(book(b).verses[c - 1] for b, c in chapters))
    cuts, prev = [], 0
    for k in range(1, n):
        target = cum[-1] * k / n
        j = bisect_left(cum, target)  # chapters [0, j] reach the target; stop before j if that is closer
        i = j if j and target - cum[j - 1] < cum[j] - target else j + 1
        prev = max(prev + 1, min(i, len(chapters) - (n - k)))
        cuts.append(prev)
    bounds = [0, *cuts, len(chapters)]
    return [_group(chapters[a:z]) for a, z in zip(bounds, bounds[1:])]


def _group(chs):
    """Consecutive chapters of one book -> one Ref."""
    out = []
    for b, c in chs:
        if out and out[-1]["book"] == b and out[-1].get("endChapter", out[-1]["chapter"]) == c - 1:
            out[-1]["endChapter"] = c
        else:
            out.append({"book": b, "chapter": c})
    return out


def _track(spec):
    out = []
    for tok in spec.split(";"):
        if tok[0] == "+":
            r = parse_ref(tok[1:])
            out += [[{"book": r["book"], "chapter": c}] for c in range(r["chapter"], r.get("endChapter", r["chapter"]) + 1)]
        else:
            out.append([parse_ref(x) for x in tok.split("&")])
    return out


def _zip(*tracks):
    return [sum(day, []) for day in zip(*tracks)]


CHRONO_MIN_LINKS = 20  # a book needs this many dated event links to place itself
CHRONO_WITH = {19: 10, 20: 11, 21: 11, 22: 11}  # Psalms with David (2 Samuel); Proverbs, Ecclesiastes, Song with Solomon


def chronological_chapters(ldb):
    """Every chapter, books ordered by the median sortKey of their Theographic events, chapters in canonical order.
    A book with few dated events (letters, most poetry) follows the book before it in canonical order, except the
    wisdom books in CHRONO_WITH, which sit with their traditional authors."""
    found = {}
    for b, k in ldb.execute("SELECT ev.book, json_extract(e.data, '$.sortKey') FROM entity_verses ev "
                            "JOIN entities e ON e.id = ev.entity WHERE e.kind = 'event'"):
        if k is not None:
            found.setdefault(b, []).append(k)
    key, last = {}, -1e9
    for bk in BOOKS:
        ks = sorted(found.get(bk.num, []))
        key[bk.num] = last = ks[len(ks) // 2] if len(ks) >= CHRONO_MIN_LINKS else last
    key.update({b: key[w] for b, w in CHRONO_WITH.items()})
    # ties: a CHRONO_WITH book sorts right after its anchor book, others canonically
    return sorted(_chapters(1, 66), key=lambda bc: (key[bc[0]], CHRONO_WITH.get(bc[0], bc[0]), bc[0], bc[1]))


def sessions_for(template, rng=None, count=None, ldb=None):
    """Template -> [[Ref]] (one list per session). ValueError on an unknown template or bad custom range/count.
    The chronological template needs the library connection (ldb)."""
    if template == "bible-year":
        return split(_chapters(1, 66), 365)
    if template == "nt-90":
        return split(_chapters(40, 66), 90)
    if template == "psalms-proverbs":
        return _zip(split(_chapters(19, 19), 31), [[{"book": 20, "chapter": d}] for d in range(1, 32)])
    if template == "mcheyne":
        return _zip(*map(_track, MCHEYNE))
    if template == "chronological":
        if ldb is None:
            raise ValueError("the chronological plan needs the library")
        return split(chronological_chapters(ldb), 365)
    if template == "custom":
        if not isinstance(count, int) or not 1 <= count <= MAX_SESSIONS:
            raise ValueError(f"sessions must be 1-{MAX_SESSIONS}")
        spans = parse_range(rng)  # (lo, hi) in book*1e6 + chapter*1000 + verse
        chs = [(b, c) for b, c in _chapters(1, 66)
               if any(lo <= b * 1000000 + c * 1000 + 999 and b * 1000000 + c * 1000 <= hi for lo, hi in spans)]
        if not chs:
            raise ValueError("range required")
        return split(chs, count)
    raise ValueError(f"Unknown template: {template}")


def _schedule(start, days, n):
    """n ISO dates from start (inclusive) on the given weekdays (0 = Monday)."""
    out, d = [], start
    while len(out) < n:
        if d.weekday() in days:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def templates():
    return [{"id": k, **v} for k, v in TEMPLATES.items()]


def _session(s):
    return {**s, "refs": [{"ref": r, "display": format_ref(r)} for r in s["refs"]]}


def _summary(r, today):
    s = json.loads(r["sessions"])
    done = sum(x["done"] for x in s)
    due = [x for x in s if not x["done"] and x["date"] and x["date"] <= today]
    nxt = next((x for x in s if not x["done"]), None)
    group = ("archived" if r["archived"] or done == len(s) else "anytime" if not r["start"] else
             "today" if due else "later")
    return {"id": r["id"], "name": r["name"], "template": r["template"], "start": r["start"], "end": s[-1]["date"],
            "days": json.loads(r["days"]), "bible": r["bible"], "total": len(s), "done": done,
            "percent": round(100 * done / len(s)), "behind": sum(x["date"] < today for x in due),
            "due": [_session(x) for x in due], "next": nxt and _session(nxt), "group": group,
            "archived": bool(r["archived"]), "created": r["created"], "updated": r["updated"]}


def _today(today=None):
    return today or date.today().isoformat()


def create_plan(db, body, today=None, ldb=None):
    """body {template, name?, start? (ISO; default today; null = anytime), days? [0-6], bible?, range?, sessions?}."""
    t = body.get("template")
    sess = sessions_for(t, body.get("range"), body.get("sessions"), ldb)
    days = sorted(set(body.get("days") or range(7)))
    if not all(isinstance(d, int) and 0 <= d <= 6 for d in days):
        raise ValueError("days: weekdays 0 (Monday) - 6")
    start = body.get("start", _today(today))
    dates = _schedule(date.fromisoformat(start), set(days), len(sess)) if start else [None] * len(sess)
    name = body.get("name") or (f"{body['range']} in {len(sess)} days" if t == "custom" else TEMPLATES[t]["name"])
    items = [{"day": i, "date": d, "refs": refs, "done": False} for i, (d, refs) in enumerate(zip(dates, sess), 1)]
    with db:
        pid = db.execute("INSERT INTO reading_plans(name, template, start, days, bible, sessions, created, updated) "
                         "VALUES (?,?,?,?,?,?,?,?)", (name, t, start, json.dumps(days), body.get("bible"),
                                                      json.dumps(items), now(), now())).lastrowid
    return get_plan(db, pid, today)


def _row(db, pid):
    return db.execute("SELECT * FROM reading_plans WHERE id = ?", (pid,)).fetchone()


def get_plan(db, pid, today=None):
    """Summary + every session, or None."""
    r = _row(db, pid)
    return r and {**_summary(r, _today(today)), "sessions": [_session(s) for s in json.loads(r["sessions"])]}


def list_plans(db, today=None):
    groups = {"today": [], "anytime": [], "later": [], "archived": []}
    for r in db.execute("SELECT * FROM reading_plans ORDER BY updated DESC, id DESC"):
        s = _summary(r, _today(today))
        groups[s["group"]].append(s)
    return groups


def get_day(db, pid, day):
    r = _row(db, pid)
    s = r and json.loads(r["sessions"])
    return _session(s[day - 1]) if s and 1 <= day <= len(s) else None


def _edit(db, pid, fn):
    """Read-modify-write a plan's sessions in one BEGIN IMMEDIATE transaction: the write lock is taken before the read,
    so a concurrent edit (two quick day toggles) waits for this one instead of overwriting it with a stale list.
    fn(row, sessions) mutates sessions in place; a truthy result is saved and returned. None if the plan is missing."""
    with db:  # commit, or roll back on error
        db.execute("BEGIN IMMEDIATE")
        r = _row(db, pid)
        s = r and json.loads(r["sessions"])
        out = s and fn(r, s)
        if out:
            db.execute("UPDATE reading_plans SET sessions = ?, updated = ? WHERE id = ?", (json.dumps(s), now(), pid))
    return out or None


def set_done(db, pid, day, done):
    def mark(r, s):
        if 1 <= day <= len(s):
            s[day - 1]["done"] = bool(done)
            return _session(s[day - 1])
    return _edit(db, pid, mark)


def skip_to_latest(db, pid, today=None):
    """Reschedule every unread session from today on the plan's reading days (read sessions keep their dates)."""
    def skip(r, s):
        todo = [x for x in s if not x["done"]]
        if r["start"] and todo:
            for x, d in zip(todo, _schedule(date.fromisoformat(_today(today)), set(json.loads(r["days"])), len(todo))):
                x["date"] = d
            return True
    _edit(db, pid, skip)
    return get_plan(db, pid, today)


def update_plan(db, pid, body, today=None):
    """PUT {name?, bible?, archived?}."""
    if not _row(db, pid):
        return None
    cols = {k: body[k] for k in ("name", "bible") if k in body}
    if "archived" in body:
        cols["archived"] = int(bool(body["archived"]))
    if cols:
        with db:
            db.execute(f"UPDATE reading_plans SET {', '.join(f'{k} = ?' for k in cols)}, updated = ? WHERE id = ?",
                       [*cols.values(), now(), pid])
    return get_plan(db, pid, today)


def delete_plan(db, pid):
    with db:
        return db.execute("DELETE FROM reading_plans WHERE id = ?", (pid,)).rowcount > 0
