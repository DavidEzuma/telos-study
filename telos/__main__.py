"""`telos`: open the app window on the launch screen, build the library on first run, start the API on 127.0.0.1,
then hand the window over to the app. `--browser` serves the app to the default browser instead."""
import argparse
import json
import os
import secrets
import socket
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

from telos.paths import DATA_DIR, LIBRARY_DB, USER_DB

# PyInstaller unpacks bundled files under sys._MEIPASS; from source they sit beside the package.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
WEB_DIST = ROOT / "web" / "dist"
DEV_PORT = 8765


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(dev):
    """Start uvicorn in a thread; returns the app URL (or raises)."""
    import uvicorn  # imported here so the window opens before the heavy imports

    from telos.server import create_app

    token = os.environ.get("TELOS_TOKEN") or secrets.token_urlsafe(24)
    port = DEV_PORT if dev else free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(LIBRARY_DB, USER_DB, token, WEB_DIST),
                                           host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    while not server.started and t.is_alive():
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError(f"The library service could not start on port {port}.")
    from telos import sync

    threading.Thread(target=sync.loop, args=(USER_DB,), daemon=True).start()  # no-op until sync is turned on
    url = f"http://localhost:5173/?t={token}" if dev else f"http://127.0.0.1:{port}/?t={token}"
    print(f"Telos Study API on http://127.0.0.1:{port}  ->  {url}")
    return url


def build_library(on_step):
    from telos import importers

    n, i = importers.step_count(), 0

    def step(label):
        nonlocal i
        i += 1
        print(label, flush=True)
        on_step(label, i, n)

    importers.progress = step
    importers.main()


class Api:
    """Exposed to the launch screen's JavaScript. Takes nothing from the page: it can only reveal the app window
    boot() created."""

    def __init__(self):
        self._splash = self._main = self._url = None  # underscored: pywebview does not expose them to JavaScript
        self._dark = False

    def open_app(self):
        if self._url and not self._main:  # after this call returns: the launch screen that asked is closed
            threading.Thread(target=self._swap, daemon=True).start()

    def _swap(self):
        """Open the app window under the (always-on-top) launch screen; close the screen once the app page loads.
        A hidden WebView2 window never loads, so the app window cannot be prepared out of sight."""
        import webview

        self._splash.on_top = True  # only now: during a long first-run import it should not cover other apps
        s = webview.screens[0]
        w, h = min(1400, s.width - 80), min(900, s.height - 80)
        self._main = webview.create_window("Telos Study", self._url, width=w, height=h, min_size=(900, 600),
                                           x=s.x + (s.width - w) // 2, y=s.y + (s.height - h) // 2,
                                           background_color="#151412" if self._dark else "#FAF8F4")
        self._main.events.loaded.wait(20)
        self._splash.destroy()

    def quit(self):
        self._splash.destroy()


def boot(splash_window, api, dev):
    """Runs on pywebview's worker thread once the launch screen exists."""
    import webview

    from telos import splash

    js = lambda fn, *a: splash_window.evaluate_js(f"telos.{fn}({', '.join(json.dumps(x) for x in a)})")
    try:
        import pyi_splash  # the bootloader's static splash, shown while the one-file exe unpacks

        pyi_splash.close()
    except ImportError:
        pass
    splash_window.events.shown.wait()
    # WinForms keeps the client size when the border is removed, so a frameless window comes out smaller than asked.
    w, h = splash.SIZE
    s = webview.screens[0]
    splash_window.resize(w, h)
    splash_window.move(s.x + (s.width - w) // 2, s.y + (s.height - h) // 2)
    splash_window.events.loaded.wait()
    try:
        if not LIBRARY_DB.exists():
            build_library(lambda label, i, n: js("step", label, i, n))
        api._dark = splash.read_settings(USER_DB).get("theme") == "dark"
        api._url = start_server(dev)
        js("ready")
    except Exception as e:  # shown on the launch screen: a windowed exe has no console
        traceback.print_exc()
        js("fail", f"Telos could not start: {e}. Check your internet connection for the first launch, "
                   f"then open Telos again. Data folder: {DATA_DIR}")


def main():
    ap = argparse.ArgumentParser(prog="telos")
    ap.add_argument("--dev", action="store_true", help="fixed port 8765; window points at Vite on :5173")
    ap.add_argument("--browser", action="store_true", help="open the default browser instead of a window")
    args = ap.parse_args()
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if args.browser:
        if not LIBRARY_DB.exists():
            print(f"No library at {LIBRARY_DB}.\nBuild it first:  uv run telos-import", file=sys.stderr)
            return 1
        url = start_server(args.dev)
        threading.Timer(0.5, webbrowser.open, [url]).start()
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            from telos import sync

            sync.final(USER_DB)
            return 0

    import webview

    from telos import splash

    api = Api()
    # Launch screen: a small frameless window (draggable), like a classic app splash; the app window opens later.
    w, h = splash.SIZE
    window = api._splash = webview.create_window("Telos Study", html=splash.page(LIBRARY_DB, USER_DB), js_api=api,
                                                 width=w, height=h, frameless=True, easy_drag=True,
                                                 resizable=False, background_color="#5B3CF5")
    # From source the title bar would show python.exe's icon; the packaged exe carries this one itself.
    webview.start(boot, (window, api, args.dev), icon=str(splash.HERE / "icon.ico"))
    if api._main:  # the app ran: one last sync of this session's edits
        from telos import sync

        sync.final(USER_DB)
    return 0


if __name__ == "__main__":
    sys.exit(main())
