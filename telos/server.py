"""FastAPI app: JSON API under /api (token-protected except /api/health) + the built frontend at /."""
import re
import secrets
import sqlite3
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from telos import assistant, factbook, guides, home, library, notes, pdfs, plans, search, sync, textops, userdata
from telos.books import BOOKS
from telos.refs import RefError, book_matches, format_ref, parse_ref

MAX_SUGGEST = 12


class UTF8JSONResponse(JSONResponse):
    """Explicit charset: clients that don't default JSON to UTF-8 (PowerShell 5) otherwise show '“' as 'â€œ'."""
    media_type = "application/json; charset=utf-8"


def create_app(library_db, user_db, token, static_dir=None):
    userdata.init(user_db)
    app = FastAPI(title="Telos Study", docs_url=None, redoc_url=None, default_response_class=UTF8JSONResponse)

    @app.middleware("http")
    async def check_token(request: Request, call_next):
        p = request.url.path
        given = request.headers.get("x-telos-token") or request.query_params.get("t", "")  # ?t= for <iframe src>
        if p.startswith("/api/") and p != "/api/health" and not secrets.compare_digest(given, token):
            return JSONResponse({"detail": "bad token"}, status_code=401)
        return await call_next(request)

    def lib():
        db = library.connect(library_db, user_db)
        try:
            yield db
        finally:
            db.close()

    def usr():
        db = userdata.connect(user_db)
        try:
            yield db
        finally:
            db.close()

    Lib = Annotated[object, Depends(lib)]
    Usr = Annotated[object, Depends(usr)]

    def found(x):
        if x is None:
            raise HTTPException(404)
        return x

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": version("telos-study")}

    @app.get("/api/bibles")
    def bibles(db: Lib):
        return library.bibles(db)

    @app.get("/api/books")
    def books():
        return [{"num": b.num, "osis": b.osis, "name": b.name, "abbr": b.abbr, "chapters": b.chapters} for b in BOOKS]

    @app.get("/api/parse")
    def parse(q: str = ""):
        try:
            ref = parse_ref(q)
        except RefError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "ref": ref, "display": format_ref(ref)}

    @app.get("/api/suggest")
    def suggest(db: Lib, udb: Usr, q: str = ""):
        return suggestions(q, library.bibles(db), [l["name"] for l in userdata.list_layouts(udb)],
                           lambda w: library.lexicon_search(db, w, 3))

    @app.get("/api/chapter")
    def chapter(db: Lib, bible: str, book: int, chapter: int):
        return found(library.chapter(db, bible, book, chapter))

    @app.get("/api/lexicon/search")  # before /{strongs}
    def lexicon_search(db: Lib, q: str = "", limit: int = Query(10, ge=1, le=50)):
        return library.lexicon_search(db, q, limit)

    @app.get("/api/lexicon/{strongs}")
    def lexicon(db: Lib, strongs: str):
        return found(library.lexicon(db, strongs))

    def guide_call(fn, *args):
        try:
            return fn(*args)
        except KeyError:
            raise HTTPException(404, "Not found")
        except (ValueError, sqlite3.IntegrityError) as e:
            raise HTTPException(400, str(e))

    @app.get("/api/guide/{guide}")
    def guide(db: Lib, guide: str, key: str):
        return guide_call(guides.describe, db, guide, key)

    @app.get("/api/guide/{guide}/section/{sid}")
    def guide_section(db: Lib, guide: str, sid: str, key: str,
                      offset: int = Query(0, ge=0), limit: int | None = Query(None, ge=1, le=200)):
        return guide_call(guides.run, db, guide, sid, key, offset, limit)

    @app.get("/api/xrefs")
    def xrefs(db: Lib, ref: str, offset: int = Query(0, ge=0), limit: int = Query(guides.XREF_INLINE, ge=1, le=200)):
        return guide_call(lambda: guides.xrefs(db, guides.parse_key("passage", ref)["ref"], offset, limit))

    # ------------------------------------------------------------ Phase 3: factbook, search, library, notes

    @app.get("/api/factbook/suggest")
    def factbook_suggest(db: Lib, q: str = ""):
        return factbook.suggest(db, q)

    @app.get("/api/factbook/{key}")
    def factbook_report(db: Lib, key: str, lens: str | None = None):
        return guide_call(factbook.report, db, key, lens)

    @app.get("/api/factbook/{key}/section/{sid}")
    def factbook_section(db: Lib, key: str, sid: str, offset: int = Query(0, ge=0),
                         limit: int = Query(factbook.MORE, ge=1, le=200)):
        return guide_call(factbook.run_section, db, key, sid, offset, limit)

    @app.get("/api/search")
    def do_search(db: Lib, q: str, kind: str = "bible", bible: str | None = None, range: str | None = None,
                  parallel: str | None = None, offset: int = Query(0, ge=0),
                  limit: int = Query(search.LIMIT, ge=1, le=500)):
        return guide_call(search.search, db, kind, q, bible, range, offset, limit, parallel)

    @app.get("/api/info")
    def info(db: Lib, bible: str, ref: str, pos: int, word: str | None = None):
        return found(guide_call(lambda: library.info(db, bible, notes.to_ref(ref), pos, word)))

    @app.get("/api/interlinear")
    def interlinear(db: Lib, book: int, chapter: int, bible: str = "BSB"):
        return found(library.interlinear(db, book, chapter) if bible == "BSB" else None)

    @app.get("/api/library")
    def resources(db: Lib):
        return library.resources(db)

    @app.post("/api/library/import")
    async def import_pdf(db: Usr, request: Request):
        """JSON {path, title?} (local file) or multipart `file` (+ `title`): saved into <data>/books/, then imported."""
        if not request.headers.get("content-type", "").startswith("multipart/form-data"):
            body = await request.json()
            return await run_in_threadpool(guide_call, pdfs.import_pdf, db, body.get("path"), body.get("title"))
        form = await request.form()
        f = form.get("file")
        if not hasattr(f, "read") or not (f.filename or "").lower().endswith(".pdf"):
            raise HTTPException(400, "Upload a .pdf file as form field 'file'")
        books = Path(user_db).parent / "books"
        books.mkdir(parents=True, exist_ok=True)
        stem, dest, n = Path(Path(f.filename).name).stem, None, 0
        while dest is None or dest.exists():  # never overwrite an earlier upload
            n += 1
            dest = books / (f"{stem}.pdf" if n == 1 else f"{stem} ({n}).pdf")
        dest.write_bytes(await f.read())
        try:
            return await run_in_threadpool(guide_call, pdfs.import_pdf, db, dest, form.get("title"))
        except HTTPException:
            dest.unlink(missing_ok=True)
            raise

    @app.delete("/api/library/{bid}", status_code=204)
    def delete_pdf(db: Usr, bid: int):
        found(pdfs.delete_book(db, bid) or None)
        return Response(status_code=204)

    @app.get("/api/library/{bid}/page/{n}")
    def pdf_page(db: Usr, bid: int, n: int):
        return found(pdfs.get_page(db, bid, n)) | {"file": f"/api/library/{bid}/file#page={n}"}

    @app.get("/api/library/{bid}/file")
    def pdf_file(db: Usr, bid: int):
        b = found(pdfs.get_book(db, bid))
        return FileResponse(found(b["path"] if Path(b["path"]).is_file() else None), media_type="application/pdf")

    def crud(path, get, create, update, delete, lister):
        """GET list, POST, GET/PUT (merge)/DELETE by integer id for one user.sqlite record type."""
        app.get(f"/api/{path}")(lister)

        if create:
            @app.post(f"/api/{path}")
            def add(db: Usr, body: dict = Body(...)):
                return guide_call(create, db, body)

        @app.get(f"/api/{path}/{{rid}}")
        def one(db: Usr, rid: int):
            return found(get(db, rid))

        @app.put(f"/api/{path}/{{rid}}")
        def put(db: Usr, rid: int, body: dict = Body(...)):
            return found(guide_call(update, db, rid, body))

        @app.delete(f"/api/{path}/{{rid}}", status_code=204)
        def remove(db: Usr, rid: int):
            found(delete(db, rid) or None)
            return Response(status_code=204)

    def list_highlights(db: Usr, bible: str | None = None, book: int | None = None, chapter: int | None = None):
        return notes.list_highlights(db, bible, book, chapter)

    def list_notes(db: Usr, ref: str | None = None, notebook: int | None = None, q: str | None = None,
                   offset: int = Query(0, ge=0), limit: int | None = Query(None, ge=1)):
        return guide_call(notes.list_notes, db, ref, notebook, q, offset, limit)

    def list_styles(db: Usr):
        return notes.list_styles(db)

    def list_notebooks(db: Usr):
        return notes.list_notebooks(db)

    def list_passage_lists(db: Usr):
        return notes.list_passage_lists(db)

    crud("highlights", notes.get_highlight, notes.create_highlight, notes.update_highlight, notes.delete_highlight,
         list_highlights)
    crud("highlight-styles", notes.get_style, notes.create_style, notes.update_style, notes.delete_style, list_styles)
    crud("notes", notes.get_note, notes.create_note, notes.update_note, notes.delete_note, list_notes)
    crud("notebooks", notes.get_notebook, notes.create_notebook, notes.update_notebook, notes.delete_notebook,
         list_notebooks)
    crud("passage-lists", notes.get_passage_list, None, notes.update_passage_list, notes.delete_passage_list,
         list_passage_lists)

    @app.post("/api/passage-lists")
    def create_passage_list(db: Usr, ldb: Lib, body: dict = Body(...)):
        """{name, items: [{ref, note}]} or {name, search: {kind, q, bible?, range?}} (save search as passage list)."""
        if s := body.get("search"):
            body = {**body, "items": [{"ref": r} for r in guide_call(
                search.refs, ldb, s.get("kind", "bible"), s.get("q", ""), s.get("bible"), s.get("range"))]}
        return guide_call(notes.create_passage_list, db, body)

    # ------------------------------------------------------------ Phase 4: plans, compare, copy, home

    @app.get("/api/plans/templates")
    def plan_templates():
        return plans.templates()

    @app.get("/api/plans")
    def list_plans(db: Usr):
        return plans.list_plans(db)

    @app.post("/api/plans")
    def create_plan(db: Usr, ldb: Lib, body: dict = Body(...)):
        return guide_call(plans.create_plan, db, body, None, ldb)

    @app.get("/api/plans/{pid}")
    def get_plan(db: Usr, pid: int):
        return found(plans.get_plan(db, pid))

    @app.put("/api/plans/{pid}")
    def put_plan(db: Usr, pid: int, body: dict = Body(...)):
        return found(plans.update_plan(db, pid, body))

    @app.delete("/api/plans/{pid}", status_code=204)
    def delete_plan(db: Usr, pid: int):
        found(plans.delete_plan(db, pid) or None)
        return Response(status_code=204)

    @app.get("/api/plans/{pid}/day/{day}")
    def plan_day(db: Usr, pid: int, day: int):
        return found(plans.get_day(db, pid, day))

    @app.put("/api/plans/{pid}/day/{day}")
    def plan_day_done(db: Usr, pid: int, day: int, body: dict = Body(...)):
        return found(plans.set_done(db, pid, day, body.get("done", True)))

    @app.post("/api/plans/{pid}/skip-to-latest")
    def plan_skip(db: Usr, pid: int):
        return found(plans.skip_to_latest(db, pid))

    def csv(s):
        return [x.strip() for x in (s or "").split(",") if x.strip()]

    @app.get("/api/compare")
    def compare(db: Lib, ref: str, bibles: str = "BSB,KJV,WEB", base: str | None = None, ignore: str = ""):
        return guide_call(lambda: textops.compare(db, notes.to_ref(ref), csv(bibles), base, csv(ignore)))

    @app.get("/api/copy")
    def copy(db: Lib, ref: str, bible: str = "BSB", format: str = "plain", refPosition: str = "before",
             numbers: bool = True, quotes: bool = False, abbr: bool = True, layout: str = "paragraph"):
        return guide_call(textops.copy, db, ref, bible, format, refPosition, numbers, quotes, abbr, layout == "lines")

    @app.get("/api/home")
    def home_data(db: Lib, udb: Usr, bible: str = "BSB"):
        return home.home(db, udb, bible=bible)

    # ------------------------------------------------------------ Phase 5: Claude study assistant

    @app.get("/api/assistant/status")
    def assistant_status():
        return assistant.status()

    @app.post("/api/assistant/login")
    def assistant_login():
        if not assistant.login():
            raise HTTPException(409, "The ant CLI is not installed")
        return {"started": True}

    @app.post("/api/assistant/apikey")
    def assistant_set_key(body: dict = Body(...)):
        try:
            guide_call(assistant.set_key, body.get("key"))
        except assistant.keyring.errors.KeyringError:
            raise HTTPException(500, "No system keyring available")
        return {"stored": True}  # never echo the key

    @app.delete("/api/assistant/apikey", status_code=204)
    def assistant_delete_key():
        assistant.delete_key()
        return Response(status_code=204)

    @app.get("/api/assistant/conversations")
    def conversations(db: Usr):
        return assistant.list_conversations(db)

    @app.get("/api/assistant/conversations/{cid}")
    def conversation(db: Usr, cid: int):
        return found(assistant.get_conversation(db, cid))

    @app.delete("/api/assistant/conversations/{cid}", status_code=204)
    def delete_conversation(db: Usr, cid: int):
        found(assistant.delete_conversation(db, cid) or None)
        return Response(status_code=204)

    @app.post("/api/assistant/chat")
    def assistant_chat(db: Usr, body: dict = Body(...)):
        cid, model, history = guide_call(assistant.prepare, db, body)

        def events():  # own connections: request dependencies may close before the stream ends
            ldb, udb = library.connect(library_db, user_db), userdata.connect(user_db)
            try:
                yield from assistant.chat(ldb, udb, cid, model, history)
            finally:
                ldb.close()
                udb.close()
        return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    # ------------------------------------------------------------ Sync (telos/sync.py): phrases only enter here

    def keyring_call(fn, *args):
        try:
            return guide_call(fn, *args)
        except sync.keyring.errors.KeyringError:
            raise HTTPException(500, "No system keyring available")

    @app.get("/api/sync")
    def sync_status():
        return sync.status()

    @app.post("/api/sync/enable")
    def sync_enable():
        return {"phrase": keyring_call(sync.enable, user_db)}

    @app.post("/api/sync/join")
    def sync_join(body: dict = Body(...)):
        try:
            return keyring_call(sync.join, user_db, body.get("phrase"))
        except (OSError, RuntimeError) as e:  # network / server
            raise HTTPException(502, f"Could not reach the sync server: {e}")

    @app.post("/api/sync/now")
    def sync_now():
        return sync.run(user_db)

    @app.get("/api/sync/phrase")
    def sync_phrase():
        return {"phrase": found(sync.phrase())}

    @app.delete("/api/sync", status_code=204)
    def sync_off():
        sync.disable()
        return Response(status_code=204)

    @app.get("/api/layouts")
    def layouts(db: Usr):
        return userdata.list_layouts(db)

    @app.get("/api/layouts/{name}")
    def get_layout(db: Usr, name: str):
        return found(userdata.get_layout(db, name))

    @app.put("/api/layouts/{name}")
    def put_layout(db: Usr, name: str, body: dict = Body(...)):
        return userdata.put_layout(db, name, body)

    @app.delete("/api/layouts/{name}", status_code=204)
    def delete_layout(db: Usr, name: str):
        try:
            found(userdata.delete_layout(db, name) or None)
        except PermissionError:
            raise HTTPException(403, "Built-in layouts cannot be deleted")
        return Response(status_code=204)

    @app.post("/api/snapshots")
    def add_snapshot(db: Usr, body: dict = Body(...)):
        return userdata.add_snapshot(db, body)

    @app.get("/api/snapshots")
    def snapshots(db: Usr):
        return userdata.list_snapshots(db)

    @app.get("/api/snapshots/{sid}")
    def snapshot(db: Usr, sid: int):
        return found(userdata.get_snapshot(db, sid))

    @app.get("/api/settings")
    def settings(db: Usr):
        return userdata.get_settings(db)

    @app.put("/api/settings")
    def put_settings(db: Usr, body: dict = Body(...)):
        return userdata.put_settings(db, body)

    root = Path(static_dir).resolve() if static_dir else None
    if root and (root / "index.html").is_file():
        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                raise HTTPException(404)
            f = (root / path).resolve()
            return FileResponse(f if f.is_file() and root in f.parents else root / "index.html")

    return app


def _ref_item(ref, detail="Go to reference"):
    return {"kind": "reference", "label": format_ref(ref), "detail": detail, "action": {"type": "goto", "ref": ref}}


def suggestions(q, bibles, layouts, lookup=lambda w: []):
    """References first (exact parse, else book-prefix completions), then commands, word studies, bibles, layouts.
    lookup(english or Strong's) -> lexicon_search rows; used for 'word <english>', a lone word or a Strong's number."""
    q = q.strip()
    if not q:
        return []
    low = q.lower()
    out = []
    try:
        out.append(_ref_item(parse_ref(q)))
    except RefError:
        m = re.fullmatch(r"(.*?[a-z.])\s*(\d[\d\s:.\-–]*)?", low)
        for b in book_matches(m[1]) if m else []:
            try:
                out.append(_ref_item(parse_ref(f"{b.name} {m[2] or ''}"), b.name))
            except RefError:
                pass

    ids = {b["id"].lower(): b for b in bibles}
    words = low.split(maxsplit=2)
    if words[0] == "open" or "open".startswith(low):
        bid = words[1] if len(words) > 1 else ""
        rest = words[2] if len(words) > 2 else ""
        if bid in ids and rest:
            try:
                ref = parse_ref(rest)
                b = ids[bid]
                out.append({"kind": "command", "label": f"open {b['id']} {format_ref(ref)}",
                            "detail": f"Open {b['name']} in a new panel",
                            "action": {"type": "open", "bible": b["id"], "ref": ref}})
            except RefError:
                pass
        else:
            for b in bibles:
                if b["id"].lower().startswith(bid) and not rest:
                    out.append({"kind": "command", "label": f"open {b['id']} …", "detail": f"Open {b['name']}",
                                "action": {"type": "complete", "text": f"open {b['id']} "}})

    m = re.fullmatch(r"(?:word\s+)?([a-z]{3,}|[hg]\d{1,4}[a-z]?|[^\x00-\x7f\s]{2,})", low)  # last: Greek/Hebrew lemma
    if m and m[1] != "word" and (low.startswith("word") or not out):  # a book name isn't an English word
        out += [{"kind": "word", "label": f"{w['strongs']} {w['lemma'] or ''}".strip(),
                 "detail": f"Word study · {w['translit'] or ''} “{w['gloss'] or ''}” · {w['count']}×",
                 "action": {"type": "wordstudy", "strongs": w["strongs"]}} for w in lookup(m[1])]

    out += [{"kind": "bible", "label": b["id"], "detail": b["name"], "action": {"type": "open", "bible": b["id"]}}
            for b in bibles if low in b["id"].lower() or low in b["name"].lower()]
    out += [{"kind": "layout", "label": n, "detail": "Layout", "action": {"type": "layout", "name": n}}
            for n in layouts if low in n.lower()]
    return out[:MAX_SUGGEST]
