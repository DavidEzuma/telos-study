"""Claude study assistant: sign-in status (ant CLI / keyring API key), streamed chat with read-only library tools,
conversations in user.sqlite.

Chat is a manual tool loop over client.beta.messages.stream (we stream text, thinking summaries and tool progress
as SSE and persist every turn): adaptive thinking with summarized display, explicit effort, server-side refusal
fallbacks ("default") where the model supports them, strict + eager-streamed tools validated before they run.
History is append-only and assistant content is stored exactly as returned, so thinking blocks replay unchanged;
the system prompt and tool list never change between turns (per-request context goes in the user message).
"""
import json
import os
import re
import shutil
import subprocess
import sys

import anthropic
import keyring

from telos import factbook, guides, library, notes, search
from telos.refs import RefError, format_ref
from telos.userdata import now

SERVICE, KEY_NAME = "telos-study", "api-key"
MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2")
DEFAULT_MODEL = MODELS[0]
EFFORT = {"claude-fable-5-2": "high"}  # others: medium (Opus 5.5 / Haiku 5.5 default; Sonnet 5.5 for tool use)
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"}  # Haiku 5.5 has no server-side fallback
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 64000
MAX_TURNS = 12  # model requests per chat message (tool loop bound)
MAX_RESULT = 20000  # characters of one tool result
INSTALL = {
    "windows": "Install Go, then: go install github.com/anthropics/anthropic-cli/v2/cmd/ant@latest "
               "(or download a Windows zip from https://github.com/anthropics/anthropic-cli/releases, or use WSL)",
    "macos": "brew install anthropics/tap/ant",
    "linux": "See https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart",
    "go": "go install github.com/anthropics/anthropic-cli/v2/cmd/ant@latest",
}

SYSTEM = """\
You are the study assistant inside Telos Study, a personal Bible study app. You help the user read, understand \
and study Scripture with the resources in their local library: Bibles (BSB, KJV, WEB; TAHOT/TAGNT original-language \
texts with Strong's numbers and morphology), lexicons, cross references, commentaries, parallel passages, a factbook \
of biblical people, places and events, the user's imported PDF books, and the user's own notes.

Use the tools to ground your answers. Quote Scripture from get_passage rather than from memory, and say which \
Bible you quote. Use the passage guide, word study and factbook tools for background, and search_library when the \
user's own books may speak to the question. Distinguish what the text says from interpretation, and mention where \
Christian traditions read a passage differently.

Citations become links in the app, so use these exact forms:
- Bible passages: [[ref:John 3:16]], [[ref:Rom 8:28-30]], [[ref:Ps 23]] (one reference per token, English book names).
- Library resources: [[res:<id>|<label>]] with ids exactly as tools return them: a Bible or commentary id \
([[res:matthew-henry|Matthew Henry]]) or an imported PDF page as pdf:<book id>#<page> ([[res:pdf:3#12|Title, p. 12]]).

You can only read. You cannot create, edit or delete notes, highlights, plans or anything else, and you must never \
say that you have saved, written or changed anything. If the user wants a note, draft the text and tell them they \
can add it as a note themselves.

Before using tools, a short sentence about what you are looking up is welcome. Keep answers focused: short \
paragraphs, lists where they help, and the citations above."""


def _tool(name, description, props, required):
    return {"name": name, "description": description, "strict": True, "eager_input_streaming": True,
            "input_schema": {"type": "object", "properties": props, "required": required,
                             "additionalProperties": False}}


S = {"type": "string"}
TOOLS = [
    _tool("get_passage", "Text of a Bible passage in one Bible (at most 150 verses). Call this whenever you quote or "
          "discuss specific verses.", {"ref": {**S, "description": "Reference, e.g. 'John 3:16-21' or 'Ps 23'"},
                                       "bible": {**S, "description": "Bible id, default BSB (KJV, WEB, TAHOT, TAGNT)"}},
          ["ref"]),
    _tool("search_bible", "Full-text search of Bible text. Words are ANDed; supports \"exact phrase\", OR, NOT, "
          "prefix*. Call this to find where a word, name or phrase occurs.",
          {"query": S, "bible": {**S, "description": "Comma list of Bible ids, default all"},
           "range": {**S, "description": "Optional range: OT, NT, a book, 'Matt-John', 'Rom 8'"}}, ["query"]),
    _tool("passage_guide_section", "One section of the Passage Guide for a reference: commentaries, crossrefs, "
          "parallels, keywords (original-language key words), entities (people/places/events), notes (the user's "
          "notes), library (the user's PDF pages citing it). Call this for background on a passage.",
          {"ref": S, "section": {"type": "string", "enum": guides.GUIDES["passage"]}}, ["ref", "section"]),
    _tool("word_study", "Word study of a Hebrew/Greek word: lexicon definition, how the BSB translates it, which "
          "books use it. Call this for word meanings.",
          {"strongs_or_lemma": {**S, "description": "Strong's number (G26, H2617) or a lemma/transliteration/gloss"}},
          ["strongs_or_lemma"]),
    _tool("factbook_lookup", "Factbook entry for a biblical person, place, event, book, lemma or topic (Nave's): "
          "summary, family, events, key verses, topic subheadings. Call this for who/where/when questions.", {"query": S}, ["query"]),
    _tool("search_library", "Full-text search of the user's imported PDF books. Call this when the user's own "
          "books may address the question.", {"query": S}, ["query"]),
    _tool("list_notes", "The user's own notes anchored to a passage (read-only).", {"ref": S}, ["ref"]),
]


# ---------------------------------------------------------------- auth

def _registry_path():
    """Windows: the user + system PATH as stored now. A process started before `ant` was installed (or by a parent
    with an old environment) still carries the old PATH."""
    try:
        import winreg
    except ImportError:
        return None
    parts = []
    for root, key in ((winreg.HKEY_CURRENT_USER, "Environment"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
        try:
            with winreg.OpenKey(root, key) as k:
                parts.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
        except OSError:
            pass
    return os.pathsep.join(parts) or None


# The packaged app has no console: without this every `ant` call flashes a terminal window on Windows.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _ant():
    """Path of Anthropic's `ant` CLI, or None (missing, or Apache Ant)."""
    path = shutil.which("ant") or ((p := _registry_path()) and shutil.which("ant", path=p))
    if not path:
        return None
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=10,
                             creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    return None if re.search(r"build\.xml|Apache Ant", out.stdout + out.stderr, re.I) else path


def parse_ant_status(text):
    """`ant auth status` output -> {signedIn, method, account}. Signed in only if the Credentials block has an
    `(active) *` row (later blocks have (active) rows even when nobody is signed in)."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().lower() == "credentials"), None)  # not "Credentials: <path>"
    active = None
    if start is not None:
        for ln in lines[start + 1:]:
            if not ln.strip() or not ln[:1].isspace():  # block ends at a blank or unindented line
                break
            if "(active) *" in ln:
                active = ln.split("(active) *", 1)[1].strip()
    account = {m[1].strip().lower(): m[2].strip() for m in
               (re.match(r"\s*(organization|org|email|workspace|profile)\s*[:=]\s*(.+)", ln, re.I) for ln in lines) if m}
    return {"signedIn": bool(active), "method": ("apikey" if active and "API_KEY" in active else "ant") if active else None,
            "account": account or None}


def _keyring_key():
    try:
        return keyring.get_password(SERVICE, KEY_NAME)
    except keyring.errors.KeyringError:
        return None


def status():
    ant, key = _ant(), _keyring_key()
    st = {"signedIn": False, "method": None, "account": None}
    if ant:
        try:
            out = subprocess.run([ant, "auth", "status"], capture_output=True, text=True, timeout=15,
                                 creationflags=NO_WINDOW)
            st = parse_ant_status(out.stdout + "\n" + out.stderr)
        except (OSError, subprocess.SubprocessError):
            pass
    if key:
        st = {**st, "signedIn": True, "method": "apikey"}  # an explicit keyring key wins (passed to the client)
    return {**st, "ant": {"installed": bool(ant)}, "keyring": bool(key), "install": None if ant else INSTALL,
            "models": list(MODELS), "defaultModel": DEFAULT_MODEL}


def login():
    """Start `ant auth login` in its own console; the user finishes in the browser. Nothing is captured here."""
    ant = _ant()
    if not ant:
        return False
    if sys.platform == "win32":
        subprocess.Popen([ant, "auth", "login"], creationflags=subprocess.CREATE_NEW_CONSOLE)
    else:  # ponytail: no terminal for the code-paste fallback; the browser callback flow covers the normal case
        subprocess.Popen([ant, "auth", "login"], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def set_key(key):
    if not isinstance(key, str) or not key.strip():
        raise ValueError("key required")
    keyring.set_password(SERVICE, KEY_NAME, key.strip())


def delete_key():
    try:
        keyring.delete_password(SERVICE, KEY_NAME)
    except keyring.errors.PasswordDeleteError:
        pass


def make_client():
    """Keyring API key if stored, else the zero-arg client (env key or the `ant auth login` profile)."""
    key = _keyring_key()
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


# ---------------------------------------------------------------- tools (read-only, over existing modules)

def _ref(text):
    try:
        return notes.to_ref(text)
    except RefError as e:
        raise ValueError(str(e))


def t_get_passage(ldb, udb, ref, bible="BSB"):
    r = _ref(ref)
    rows = library.passage(ldb, bible or "BSB", r, 150)
    return {"ref": format_ref(r), "bible": bible or "BSB", "verses": [
        {"v": f"{x['chapter']}:{x['verse']}", "text": x["text"]} for x in rows] or "No text in this Bible"}


def t_search_bible(ldb, udb, query, bible=None, range=None):
    res = search.search(ldb, "bible", query, bible, range, 0, 25)
    return {"total": res["total"], "hits": [{"ref": h["display"], "bible": h["bible"], "text": h["text"]}
                                            for h in res["items"]]}


def t_passage_guide_section(ldb, udb, ref, section):
    return guides.run(ldb, "passage", section, format_ref(_ref(ref)), 0, None)


def t_word_study(ldb, udb, strongs_or_lemma):
    key = strongs_or_lemma.strip()
    if not re.fullmatch(r"[HGhg]\d{1,4}[A-Za-z]?", key):
        hit = next((s["key"].split(":", 1)[1] for s in factbook.suggest(ldb, key) if s["kind"] == "lemma"), None)
        if not hit:  # 'agape' for 'agapē': compare without diacritics
            hit = next(iter(library.lemma_strongs(ldb, key)), None)
        if not hit:
            return {"error": f"No lexicon entry for {key!r}"}
        key = hit
    return {sid: guides.run(ldb, "word", sid, key, 0, None) for sid in ("definition", "translation", "books")}


def t_factbook_lookup(ldb, udb, query):
    keys = [query] if ":" in query else [s["key"] for s in factbook.suggest(ldb, query)]
    if not keys:
        return {"error": f"Nothing in the factbook for {query!r}"}
    return {**factbook.report(ldb, keys[0], "biblical"), "alternatives": keys[1:6]}


def t_search_library(ldb, udb, query):
    res = search.search(ldb, "books", query, None, None, 0, 10)
    return {"total": res["total"], "hits": [{"res": f"pdf:{h['book']}#{h['page']}", "title": h["title"],
                                             "page": h["page"], "snippet": h["snippet"]} for h in res["items"]]}


def t_list_notes(ldb, udb, ref):
    return [{"title": n["title"], "body": n["body"], "anchors": [a["display"] for a in n["anchors"]],
             "updated": n["updated"]} for n in notes.list_notes(udb, format_ref(_ref(ref)), limit=20)]


RUN = {t["name"]: globals()[f"t_{t['name']}"] for t in TOOLS}


def valid(name, args):
    """Strict-schema check (eager streaming skips server validation): required keys, no extras, strings, enums."""
    schema = next((t["input_schema"] for t in TOOLS if t["name"] == name), None)
    return bool(schema and isinstance(args, dict) and set(schema["required"]) <= set(args) <= set(schema["properties"])
                and all(isinstance(v, str) and v in schema["properties"][k].get("enum", [v]) for k, v in args.items()))


def run_tool(ldb, udb, name, args):
    """-> (content string, is_error)."""
    if not valid(name, args):
        return json.dumps({"INVALID_JSON": json.dumps(args, ensure_ascii=False)}), True
    try:
        out = json.dumps(RUN[name](ldb, udb, **args), ensure_ascii=False, default=str)
    except Exception as e:  # tool failures go back to the model as is_error results
        return f"{type(e).__name__}: {e}", True
    return (out[:MAX_RESULT] + " …[truncated]" if len(out) > MAX_RESULT else out), False


# ---------------------------------------------------------------- conversations

def _conv(r, full=False):
    out = {"id": r["id"], "title": r["title"], "model": r["model"], "created": r["created"], "updated": r["updated"]}
    return {**out, "messages": json.loads(r["messages"])} if full else out


def list_conversations(db):
    return [_conv(r) for r in db.execute("SELECT * FROM assistant_conversations ORDER BY updated DESC, id DESC")]


def get_conversation(db, cid):
    r = db.execute("SELECT * FROM assistant_conversations WHERE id = ?", (cid,)).fetchone()
    return r and _conv(r, True)


def delete_conversation(db, cid):
    with db:
        return db.execute("DELETE FROM assistant_conversations WHERE id = ?", (cid,)).rowcount > 0


def _save(db, cid, messages, model):
    with db:
        db.execute("UPDATE assistant_conversations SET messages = ?, model = ?, updated = ? WHERE id = ?",
                   (json.dumps(messages, ensure_ascii=False), model, now(), cid))


def _text(content):
    return content if isinstance(content, str) else " ".join(
        b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")


def prepare(db, body):
    """Validate a chat body before streaming. -> (conversation id, model, history incl. the new user turn).
    body {conversationId?, messages: [{role, content}], model?, context?: {ref?, word?, panelKinds?}}.
    New conversation: messages = its text history. Existing one: only the last (user) message is new.
    ValueError on bad input, KeyError for an unknown conversation."""
    model = body.get("model") or DEFAULT_MODEL
    if model not in MODELS:
        raise ValueError(f"model: one of {', '.join(MODELS)}")
    msgs = body.get("messages") or []
    if not msgs or not all(isinstance(m, dict) and m.get("role") in ("user", "assistant") and _text(m.get("content"))
                           for m in msgs) or msgs[-1]["role"] != "user":
        raise ValueError("messages must end with a user message with text")
    ctx = body.get("context") or {}
    bits = [f"current passage: {ctx['ref']}" if ctx.get("ref") else "",
            f"selected word: {ctx['word']}" if ctx.get("word") else "",
            f"open panels: {', '.join(map(str, ctx['panelKinds']))}" if ctx.get("panelKinds") else ""]
    note = "; ".join(b for b in bits if b)
    user = {"role": "user", "content": ([{"type": "text", "text": f"<app_context>{note}</app_context>"}] if note else [])
            + [{"type": "text", "text": _text(msgs[-1]["content"])}]}
    if cid := body.get("conversationId"):
        conv = get_conversation(db, cid)
        if not conv:
            raise KeyError(cid)
        history = conv["messages"] + [user]
    else:
        history = [{"role": m["role"], "content": _text(m["content"])} for m in msgs[:-1]] + [user]
        with db:
            cid = db.execute("INSERT INTO assistant_conversations(title, model, messages, created, updated) "
                             "VALUES (?,?,'[]',?,?)", (_text(msgs[-1]["content"])[:80], model, now(), now())).lastrowid
    _save(db, cid, history, model)
    return cid, model, history


# ---------------------------------------------------------------- chat loop

def _sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def echo(content):
    """Assistant content to replay. After a mid-output fallback, blocks before the last `fallback` block other than
    text are dropped (thinking / tool_use of the declined model); the fallback block itself stays in place."""
    blocks = [b if isinstance(b, dict) else b.to_dict() for b in content]
    cut = max((i for i, b in enumerate(blocks) if b["type"] == "fallback"), default=-1)
    return [b for i, b in enumerate(blocks) if i >= cut or b["type"] == "text"]


def request(model, history):
    params = {"model": model, "max_tokens": MAX_TOKENS, "system": SYSTEM, "tools": TOOLS, "messages": history,
              "thinking": {"type": "adaptive", "display": "summarized"},
              "output_config": {"effort": EFFORT.get(model, "medium")}, "cache_control": {"type": "ephemeral"}}
    if model in FALLBACK_MODELS:
        params |= {"betas": [FALLBACK_BETA], "fallbacks": "default"}
    return params


def chat(ldb, udb, cid, model, history):
    """SSE event stream: thinking {text} (summarized), text {text}, tool_use {id, name, input}, tool_result {id, name,
    isError}, fallback {from, to}, refusal {category, explanation}, error {kind, message}, done {conversationId,
    stopReason, model}. Every completed turn is persisted."""
    stop, served, bad_json = None, model, 0
    try:
        client = make_client()
        for _ in range(MAX_TURNS):
            try:
                with client.beta.messages.stream(**request(model, history)) as stream:
                    for ev in stream:
                        if ev.type == "content_block_start":
                            b = ev.content_block
                            if b.type == "fallback":
                                yield _sse("fallback", {"from": b.from_.model, "to": b.to.model})
                        elif ev.type == "content_block_delta":
                            d = ev.delta
                            if d.type == "thinking_delta" and d.thinking:
                                yield _sse("thinking", {"text": d.thinking})
                            elif d.type == "text_delta":
                                yield _sse("text", {"text": d.text})
                    msg = stream.get_final_message()
                bad_json = 0
            except ValueError:  # tool input JSON the SDK could not parse at all: no tool_use id to answer, re-issue
                bad_json += 1
                if bad_json > 2:
                    raise
                continue
            stop, served = msg.stop_reason, msg.model
            content = echo(msg.content)
            uses = [b for b in content if b["type"] == "tool_use"]
            if stop == "refusal":  # whole fallback chain declined: don't keep the partial turn
                sd = msg.stop_details
                yield _sse("refusal", {"category": sd and sd.category, "explanation": sd and sd.explanation})
                break
            if stop == "max_tokens" and uses:  # truncated tool input: never run it, don't keep an unanswered call
                yield _sse("error", {"kind": "max_tokens", "message": "The answer was cut off at the length limit."})
                break
            history.append({"role": "assistant", "content": content})
            _save(udb, cid, history, served)
            if stop == "pause_turn":
                continue
            if stop != "tool_use" or not uses:
                break
            results = []
            for u in uses:
                yield _sse("tool_use", {"id": u["id"], "name": u["name"], "input": u["input"]})
                out, err = run_tool(ldb, udb, u["name"], u["input"])
                results.append({"type": "tool_result", "tool_use_id": u["id"], "content": out, "is_error": err})
                yield _sse("tool_result", {"id": u["id"], "name": u["name"], "isError": err})
            history.append({"role": "user", "content": results})
            _save(udb, cid, history, served)
        else:
            stop = "max_turns"
    except anthropic.AuthenticationError:
        yield _sse("error", {"kind": "auth", "message": "Not signed in. Sign in with Anthropic or add an API key."})
    except anthropic.PermissionDeniedError as e:
        yield _sse("error", {"kind": "permission", "message": e.message})
    except anthropic.RateLimitError:
        yield _sse("error", {"kind": "rate_limit", "message": "Rate limited. Try again in a moment."})
    except anthropic.APIStatusError as e:
        yield _sse("error", {"kind": "api", "message": e.message})
    except anthropic.APIConnectionError:
        yield _sse("error", {"kind": "connection", "message": "Could not reach the Claude API."})
    except anthropic.AnthropicError as e:  # e.g. no credentials found at client creation / request time
        yield _sse("error", {"kind": "auth", "message": str(e)})
    except ValueError:
        yield _sse("error", {"kind": "bad_tool_json", "message": "The model produced unreadable tool input."})
    yield _sse("done", {"conversationId": cid, "stopReason": stop, "model": served})
