"""`telos`: start the API on 127.0.0.1 and open the app window (pywebview), or the browser with --browser."""
import argparse
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from telos.paths import DATA_DIR, LIBRARY_DB, USER_DB
from telos.server import create_app

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
DEV_PORT = 8765


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    ap = argparse.ArgumentParser(prog="telos")
    ap.add_argument("--dev", action="store_true", help="fixed port 8765; window points at Vite on :5173")
    ap.add_argument("--browser", action="store_true", help="open the default browser instead of a window")
    args = ap.parse_args()

    if not LIBRARY_DB.exists():
        print(f"No library at {LIBRARY_DB}.\nBuild it first:  uv run telos-import", file=sys.stderr)
        return 1
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    token = os.environ.get("TELOS_TOKEN") or secrets.token_urlsafe(24)
    port = DEV_PORT if args.dev else free_port()
    app = create_app(LIBRARY_DB, USER_DB, token, WEB_DIST)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    url = f"http://localhost:5173/?t={token}" if args.dev else f"http://127.0.0.1:{port}/?t={token}"
    print(f"Telos Study API on http://127.0.0.1:{port}  ->  {url}")

    if args.browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
        server.run()  # blocks; Ctrl+C stops
        return 0

    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    while not server.started and t.is_alive():
        time.sleep(0.05)
    if not server.started:
        print(f"Server failed to start on port {port}", file=sys.stderr)
        return 1
    import webview  # imported late: heavy, and not needed for --browser

    webview.create_window("Telos Study", url, width=1400, height=900)
    webview.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
