"""Build `dist/Telos Study.exe` (one self-extracting file) and install it for this Windows user.

    uv run python packaging/build.py              # build, then install: Start menu + desktop shortcuts
    uv run python packaging/build.py --no-install # build only
    uv run python packaging/build.py --uninstall  # remove the installed exe and shortcuts (your data stays)

Installs to %LOCALAPPDATA%\\Programs\\Telos Study (no admin rights). The library and your notes live in
%LOCALAPPDATA%\\Telos, outside the app, so reinstalling or uninstalling never touches them.
"""
import base64
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from telos import splash  # noqa: E402

NAME = "Telos Study"
BUILD, DIST = ROOT / "build", ROOT / "dist"
INSTALL_DIR = Path(os.environ["LOCALAPPDATA"]) / "Programs" / NAME
EDGE = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe"

ICON_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
@font-face{font-family:L;unicode-range:U+0370-03FF;src:url(data:font/woff2;base64,%s)}
html,body{margin:0;background:transparent}
div{width:256px;height:256px;border-radius:56px;background:#5B3CF5;display:grid;place-items:center;position:relative}
div::before{content:"";position:absolute;inset:22px;border:5px solid #EEE9FF;border-radius:50%%;opacity:.55}
span{font:150px/1 L,Georgia,serif;color:#E2C27E;margin-top:-26px}
</style></head><body><div><span>τ</span></div></body></html>"""


def screenshot(html, out, width, height):
    """Render HTML with headless Edge (ships with Windows) and save a PNG."""
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(html, encoding="utf-8")
        subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--default-background-color=00000000",
                        f"--window-size={width},{height}", "--virtual-time-budget=2500", f"--screenshot={out}",
                        page.as_uri()], check=True, capture_output=True, timeout=60)


def assets():
    BUILD.mkdir(exist_ok=True)
    font = base64.b64encode((splash.HERE / "literata-greek-400-normal.woff2").read_bytes()).decode()
    screenshot(ICON_HTML % font, BUILD / "icon-full.png", 256, 256)
    Image.open(BUILD / "icon-full.png").crop((0, 0, 256, 256)).save(
        splash.HERE / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    # The bootloader shows this still while the one-file exe unpacks; then the window opens on the live version.
    page = splash.page(BUILD / "no-library", BUILD / "no-user").replace('"firstRun": true', '"firstRun": false')
    page = page.replace('"reducedMotion": "system"', '"reducedMotion": "on"')  # reduced motion = fully drawn at once
    w, h = splash.SIZE
    screenshot(page, BUILD / "splash-full.png", w, h)
    Image.open(BUILD / "splash-full.png").convert("RGB").crop((0, 0, w, h)).save(BUILD / "splash.png")


def build():
    subprocess.run("npm --prefix web run build", shell=True, cwd=ROOT, check=True)
    assets()
    import PyInstaller.__main__

    sep = os.pathsep
    PyInstaller.__main__.run([
        "--onefile", "--windowed", "--noconfirm", "--clean", "--name", NAME,
        "--icon", str(splash.HERE / "icon.ico"), "--splash", str(BUILD / "splash.png"),
        "--add-data", f"{ROOT / 'web' / 'dist'}{sep}web/dist",
        "--add-data", f"{ROOT / 'telos' / 'splash'}{sep}telos/splash",
        "--collect-submodules", "uvicorn", "--collect-submodules", "keyring.backends", "--copy-metadata", "keyring",
        "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"), "--specpath", str(BUILD),
        str(ROOT / "telos" / "__main__.py"),
    ])
    return DIST / f"{NAME}.exe"


def shortcuts():
    start = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs" / f"{NAME}.lnk"
    desktop = Path(os.path.expanduser("~")) / "Desktop" / f"{NAME}.lnk"
    return start, desktop


def install(exe):
    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    target = INSTALL_DIR / exe.name
    shutil.copy2(exe, target)
    for lnk in shortcuts():
        ps = (f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}'); $s.TargetPath = '{target}'; "
              f"$s.WorkingDirectory = '{INSTALL_DIR}'; $s.IconLocation = '{target},0'; $s.Description = '{NAME}'; $s.Save()")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    print(f"Installed {target}\nShortcuts: Start menu and desktop ({NAME})")


def uninstall():
    for lnk in shortcuts():
        lnk.unlink(missing_ok=True)
    shutil.rmtree(INSTALL_DIR, ignore_errors=True)
    print(f"Removed {INSTALL_DIR} and its shortcuts. Your library and notes in %LOCALAPPDATA%\\Telos are untouched.")


if __name__ == "__main__":
    if "--uninstall" in sys.argv:
        uninstall()
    else:
        exe = build()
        if "--no-install" not in sys.argv:
            install(exe)
