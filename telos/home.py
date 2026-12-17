"""Home dashboard data: continue reading, plan readings, verse of the day, recent notes, pinned layouts, stats."""
import json
from datetime import date

from telos import library, notes, plans, userdata
from telos.refs import RefError, format_ref, parse_ref

# Curated well-known verses; the verse of the day is VOTD[date.toordinal() % len(VOTD)] (deterministic per date).
VOTD = """\
Gen 1:1;Gen 1:27;Gen 2:7;Gen 3:15;Gen 12:2-3;Gen 15:6;Gen 18:14;Gen 28:15;Gen 50:20;Exod 3:14;Exod 14:14;Exod 15:2;
Exod 20:3;Exod 33:14;Exod 34:6;Lev 19:18;Num 6:24-26;Num 23:19;Deut 6:4-5;Deut 7:9;Deut 8:3;Deut 31:6;Deut 31:8;
Deut 33:27;Josh 1:8;Josh 1:9;Josh 24:15;Judg 6:12;Ruth 1:16;1Sam 2:2;1Sam 12:24;1Sam 15:22;1Sam 16:7;1Sam 17:47;
2Sam 22:2-3;2Sam 22:31;1Kgs 8:23;1Kgs 18:21;2Kgs 6:16;1Chr 16:11;1Chr 16:34;1Chr 29:11;2Chr 7:14;2Chr 16:9;
2Chr 20:15;Ezra 7:10;Neh 8:10;Neh 9:6;Esth 4:14;Job 1:21;Job 19:25;Job 23:10;Job 38:4;Job 42:2;Ps 1:1-2;Ps 1:6;
Ps 4:8;Ps 5:3;Ps 8:3-4;Ps 9:10;Ps 16:8;Ps 16:11;Ps 18:2;Ps 19:1;Ps 19:14;Ps 23:1;Ps 23:4;Ps 23:6;Ps 24:1;Ps 25:4-5;
Ps 27:1;Ps 27:4;Ps 27:14;Ps 28:7;Ps 29:11;Ps 30:5;Ps 31:24;Ps 32:8;Ps 33:4;Ps 34:4;Ps 34:8;Ps 34:18;Ps 36:5;Ps 37:4;
Ps 37:5;Ps 37:7;Ps 40:1;Ps 42:1;Ps 42:11;Ps 46:1;Ps 46:10;Ps 51:10;Ps 51:12;Ps 55:22;Ps 56:3;Ps 59:16;Ps 61:2;
Ps 62:1;Ps 62:8;Ps 63:1;Ps 63:3;Ps 66:16;Ps 68:19;Ps 71:5;Ps 73:26;Ps 84:10;Ps 84:11;Ps 86:5;Ps 86:15;Ps 90:2;
Ps 90:12;Ps 91:1-2;Ps 91:11;Ps 94:19;Ps 95:6;Ps 96:1;Ps 100:4-5;Ps 103:1-2;Ps 103:8;Ps 103:12;Ps 107:1;Ps 111:10;
Ps 113:3;Ps 115:1;Ps 116:1;Ps 118:24;Ps 119:9;Ps 119:11;Ps 119:105;Ps 119:114;Ps 121:1-2;Ps 121:8;Ps 126:5;
Ps 127:1;Ps 133:1;Ps 136:1;Ps 138:8;Ps 139:14;Ps 139:23-24;Ps 143:8;Ps 145:3;Ps 145:18;Ps 147:3;Ps 150:6;Prov 1:7;
Prov 3:5-6;Prov 3:9;Prov 4:23;Prov 9:10;Prov 11:25;Prov 12:25;Prov 14:12;Prov 15:1;Prov 16:3;Prov 16:9;Prov 17:17;
Prov 18:10;Prov 19:21;Prov 22:6;Prov 27:17;Prov 31:30;Eccl 3:1;Eccl 3:11;Eccl 4:9-10;Eccl 12:13;Song 8:7;Isa 1:18;
Isa 6:8;Isa 9:6;Isa 12:2;Isa 25:1;Isa 26:3;Isa 30:15;Isa 30:21;Isa 40:8;Isa 40:29;Isa 40:31;Isa 41:10;Isa 41:13;
Isa 43:1;Isa 43:2;Isa 43:19;Isa 49:15;Isa 53:5;Isa 53:6;Isa 54:10;Isa 55:6;Isa 55:8-9;Isa 55:11;Isa 58:11;Isa 61:1;
Isa 64:8;Jer 1:5;Jer 17:7;Jer 29:11;Jer 29:13;Jer 31:3;Jer 32:17;Jer 33:3;Lam 3:22-23;Lam 3:25;Ezek 36:26;Dan 2:20;
Dan 3:17;Dan 12:3;Hos 6:3;Joel 2:13;Joel 2:28;Amos 5:24;Jonah 2:9;Mic 6:8;Mic 7:18;Nah 1:7;Hab 2:14;Hab 3:17-18;
Hab 3:19;Zeph 3:17;Hag 2:4;Zech 4:6;Mal 3:6;Mal 3:10;Matt 4:4;Matt 4:19;Matt 5:3;Matt 5:6;Matt 5:8;Matt 5:9;
Matt 5:14;Matt 5:16;Matt 5:44;Matt 6:9-10;Matt 6:21;Matt 6:33;Matt 6:34;Matt 7:7;Matt 7:12;Matt 9:37-38;Matt 11:28;
Matt 11:29-30;Matt 16:24;Matt 19:26;Matt 22:37-39;Matt 28:19-20;Mark 1:15;Mark 8:36;Mark 9:23;Mark 10:27;Mark 10:45;
Mark 11:24;Mark 12:30;Mark 16:15;Luke 1:37;Luke 1:46-47;Luke 2:10-11;Luke 2:14;Luke 6:31;Luke 6:38;Luke 9:23;
Luke 11:9;Luke 12:32;Luke 15:7;Luke 19:10;Luke 24:6;John 1:1;John 1:12;John 1:14;John 1:29;John 3:16;John 3:17;
John 3:30;John 4:24;John 5:24;John 6:35;John 6:37;John 8:12;John 8:32;John 8:36;John 10:10;John 10:11;
John 10:27-28;John 11:25-26;John 13:34-35;John 14:1;John 14:2;John 14:6;John 14:15;John 14:21;John 14:27;John 15:4;
John 15:5;John 15:7;John 15:12;John 15:13;John 16:24;John 16:33;John 17:3;John 17:17;John 20:31;Acts 1:8;Acts 2:38;
Acts 2:42;Acts 4:12;Acts 16:31;Acts 17:28;Acts 20:24;Acts 20:35;Rom 1:16;Rom 3:23;Rom 5:1;Rom 5:5;Rom 5:8;Rom 6:4;
Rom 6:23;Rom 8:1;Rom 8:18;Rom 8:26;Rom 8:28;Rom 8:31;Rom 8:37;Rom 8:38-39;Rom 10:9;Rom 10:17;Rom 12:1;Rom 12:2;
Rom 12:10;Rom 12:12;Rom 12:21;Rom 13:8;Rom 14:8;Rom 15:4;Rom 15:13;1Cor 1:18;1Cor 2:9;1Cor 6:19-20;1Cor 10:13;
1Cor 10:31;1Cor 13:4-5;1Cor 13:7;1Cor 13:13;1Cor 15:3-4;1Cor 15:57;1Cor 15:58;1Cor 16:13-14;2Cor 1:3-4;2Cor 3:17;
2Cor 4:16;2Cor 4:17-18;2Cor 5:7;2Cor 5:17;2Cor 5:21;2Cor 9:7;2Cor 9:8;2Cor 12:9;Gal 2:20;Gal 5:1;Gal 5:13;
Gal 5:22-23;Gal 6:2;Gal 6:9;Eph 1:3;Eph 1:7;Eph 2:8-9;Eph 2:10;Eph 3:20-21;Eph 4:2;Eph 4:29;Eph 4:32;Eph 5:1-2;
Eph 6:10;Phil 1:6;Phil 1:21;Phil 2:3-4;Phil 2:5;Phil 2:13;Phil 3:13-14;Phil 4:4;Phil 4:6-7;Phil 4:8;Phil 4:11;
Phil 4:13;Phil 4:19;Col 1:17;Col 2:6-7;Col 3:2;Col 3:12;Col 3:13;Col 3:15;Col 3:17;Col 3:23;Col 4:2;1Thess 5:11;
1Thess 5:16-18;1Thess 5:24;2Thess 3:3;2Thess 3:16;1Tim 1:15;1Tim 2:5;1Tim 4:12;1Tim 6:6;1Tim 6:12;2Tim 1:7;
2Tim 2:15;2Tim 3:16-17;2Tim 4:7;Titus 2:11-12;Titus 3:5;Phlm 6;Heb 4:12;Heb 4:15-16;Heb 10:23;Heb 10:24-25;Heb 11:1;
Heb 11:6;Heb 12:1-2;Heb 12:11;Heb 13:5;Heb 13:8;Heb 13:15;Heb 13:16;Jas 1:2-3;Jas 1:5;Jas 1:12;Jas 1:17;Jas 1:19;
Jas 1:22;Jas 2:17;Jas 4:7;Jas 4:8;Jas 4:10;Jas 5:16;1Pet 1:3;1Pet 1:24-25;1Pet 2:9;1Pet 2:24;1Pet 3:15;1Pet 4:8;
1Pet 4:10;1Pet 5:6-7;1Pet 5:10;2Pet 1:3;2Pet 3:9;2Pet 3:18;1John 1:5;1John 1:7;1John 1:9;1John 3:1;1John 3:16;
1John 3:18;1John 4:4;1John 4:7;1John 4:8;1John 4:10;1John 4:18;1John 4:19;1John 5:4;1John 5:14;2John 6;3John 2;
Jude 24-25;Rev 1:8;Rev 3:20;Rev 4:11;Rev 5:12;Rev 7:17;Rev 21:4;Rev 21:5;Rev 22:13;Rev 22:20""".replace("\n", "").split(";")


def verse_of_day(db, day, bible="BSB"):
    ref = parse_ref(VOTD[day.toordinal() % len(VOTD)])
    return {"date": day.isoformat(), "ref": ref, "display": format_ref(ref), "bible": bible,
            "text": " ".join(r["text"] for r in library.passage(db, bible, ref, 10))}


def continue_reading(udb):
    """settings.lastRef ({ref, bible?} or a ref; the frontend may PUT it), else link set A of the newest snapshot."""
    last, source = userdata.get_settings(udb).get("lastRef"), "settings"
    if not last:
        snap = udb.execute("SELECT data FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
        last, source = snap and (json.loads(snap["data"]).get("linkSets") or {}).get("A"), "snapshot"
    if not last:
        return None
    last = last if isinstance(last, dict) and "ref" in last else {"ref": last}
    try:
        ref = notes.to_ref(last["ref"])
    except RefError:
        return None
    return {"ref": ref, "display": format_ref(ref), "bible": last.get("bible"), "source": source}


def _count(db, table, where="1"):
    return db.execute(f"SELECT count(*) FROM {table} WHERE {where}").fetchone()[0] if library.has(db, table) else 0


def home(ldb, udb, today=None, bible="BSB"):
    today = today or date.today()
    groups = plans.list_plans(udb, today.isoformat())
    return {"continueReading": continue_reading(udb),
            "plans": groups["today"] + groups["anytime"],  # each with `due` (today + overdue) and `next`
            "verseOfDay": verse_of_day(ldb, today, bible),
            "recentNotes": notes.list_notes(udb, limit=5),
            "pinnedLayouts": [l for l in userdata.list_layouts(udb) if l["pinned"]],
            "stats": {"bibles": _count(ldb, "bibles"), "commentaries": _count(ldb, "resources", "kind = 'commentary'"),
                      "pdfs": _count(udb, "pdf_books"), "notes": _count(udb, "notes"),
                      "highlights": _count(udb, "highlights"), "plans": sum(len(g) for g in groups.values())}}
