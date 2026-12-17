"""FastAPI app: JSON API under /api (token-protected except /api/health) + the built frontend at /."""
import re
import secrets
from importlib.metadata import version
from pathlib import Path
from typing import Annotated

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from telos import guides, library, userdata
from telos.books import BOOKS
from telos.refs import RefError, book_matches, format_ref, parse_ref

MAX_SUGGEST = 12


def create_app(library_db, user_db, token, static_dir=None):
    userdata.init(user_db)
    app = FastAPI(title="Telos Study", docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def check_token(request: Request, call_next):
        p = request.url.path
        if p.startswith("/api/") and p != "/api/health" and not secrets.compare_digest(
                request.headers.get("x-telos-token", ""), token):
            return JSONResponse({"detail": "bad token"}, status_code=401)
        return await call_next(request)

    def lib():
        db = library.connect(library_db)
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
        return suggestions(q, library.bibles(db), [l["name"] for l in userdata.list_layouts(udb)])

    @app.get("/api/chapter")
    def chapter(db: Lib, bible: str, book: int, chapter: int):
        return found(library.chapter(db, bible, book, chapter))

    @app.get("/api/lexicon/{strongs}")
    def lexicon(db: Lib, strongs: str):
        return found(library.lexicon(db, strongs))

    def guide_call(fn, *args):
        try:
            return fn(*args)
        except KeyError:
            raise HTTPException(404, "Unknown guide or section")
        except ValueError as e:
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


def suggestions(q, bibles, layouts):
    """References first (exact parse, else book-prefix completions), then commands, bibles, layouts."""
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

    out += [{"kind": "bible", "label": b["id"], "detail": b["name"], "action": {"type": "open", "bible": b["id"]}}
            for b in bibles if low in b["id"].lower() or low in b["name"].lower()]
    out += [{"kind": "layout", "label": n, "detail": "Layout", "action": {"type": "layout", "name": n}}
            for n in layouts if low in n.lower()]
    return out[:MAX_SUGGEST]
