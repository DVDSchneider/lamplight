#!/usr/bin/env python3
"""Lamplight: a local Bible reader. Serves data/bible.db on http://127.0.0.1:8737 .

  python3 lamplight.py              start the server and open the reader window
  python3 lamplight.py --serve      start the server only
  python3 lamplight.py --install    add Lamplight to your desktop's app launcher
  python3 lamplight.py --uninstall  remove it from the app launcher

On Windows, run install.bat instead of --install (it creates a Start menu shortcut).
"""
import html
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from books import parse_refs  # noqa: E402

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "bible.db"
PAGE = ROOT / "static" / "index.html"
ICON = ROOT / "static" / "icon.svg"
HOST, PORT = "127.0.0.1", 8737
URL = f"http://{HOST}:{PORT}/"
WINDOWS = sys.platform == "win32"   # every Windows-specific branch below checks this

# One shared read-only connection, used by one request at a time. The server starts a thread per
# request; a connection per thread meant reopening the database and a fresh page cache every request,
# and the allocator kept that memory after each thread ended.
_db = None
DB_LOCK = threading.Lock()


def db():
    global _db
    if _db is None:
        uri = DB_PATH.as_uri() if WINDOWS else f"file:{DB_PATH}"  # file:///C:/... form on Windows
        _db = sqlite3.connect(f"{uri}?mode=ro", uri=True, check_same_thread=False)
        _db.row_factory = sqlite3.Row
    return _db


def load_meta():
    c = db()
    books = [dict(r) for r in c.execute("SELECT num, osis, name, short FROM books ORDER BY num")]
    vc = {}
    for r in c.execute("SELECT book, chapter, MAX(verse) n FROM verses WHERE mod=(SELECT MIN(id) FROM modules)"
                       " GROUP BY book, chapter ORDER BY book, chapter"):
        vc.setdefault(r["book"], []).append(r["n"])
    for b in books:
        b["vc"] = vc[b["num"]]
        b["chapters"] = len(b["vc"])
    mods = [dict(r) for r in c.execute("SELECT id, label, description, copyright FROM modules ORDER BY id")]
    return {"books": books, "modules": mods}


META = None
CHAPTER_COUNTS = None


def verse_row(r):
    return {"b": r["book"], "c": r["chapter"], "v": r["verse"], "heading": r["heading"], "html": r["html"],
            "text": r["text"], "md": r["md"], "notes": json.loads(r["notes"]) if r["notes"] else []}


def get_span(mod, span):
    book, c1, v1, c2, v2 = span
    lo = (c1, v1 or 1)
    hi = (c2, v2 or 999)
    rows = db().execute(
        "SELECT * FROM verses WHERE mod=? AND book=? AND (chapter > ? OR (chapter = ? AND verse >= ?))"
        " AND (chapter < ? OR (chapter = ? AND verse <= ?)) ORDER BY chapter, verse",
        (mod, book, lo[0], lo[0], lo[1], hi[0], hi[0], hi[1])).fetchall()
    return [verse_row(r) for r in rows]


def fts_query(q):
    """Turn user input into an FTS5 query: quoted phrases kept, other words ANDed, * allowed."""
    parts = re.findall(r'"[^"]+"|\S+', q)
    out = []
    for p in parts:
        if p.startswith('"'):
            words = re.findall(r"[\w']+", p)
            if words:
                out.append('"' + " ".join(words) + '"')
        elif p.upper() in ("OR", "NOT", "AND"):
            out.append(p.upper())
        else:
            star = p.endswith("*")
            for w in re.findall(r"\w+", p):
                out.append(f'"{w}"' + ("*" if star else ""))
    while out and out[0] in ("OR", "NOT", "AND"):
        out.pop(0)
    while out and out[-1] in ("OR", "NOT", "AND"):
        out.pop()
    return " ".join(out)


SCOPES = {"all": (1, 66), "ot": (1, 39), "nt": (40, 66)}


def search(mod, q, scope, limit=500):
    fq = fts_query(q)
    if not fq:
        return {"type": "search", "total": 0, "results": [], "query": q}
    if scope in SCOPES:
        b1, b2 = SCOPES[scope]
    else:
        b1 = b2 = int(scope)
    where = "verses_fts MATCH ? AND v.mod=? AND v.book BETWEEN ? AND ?"
    args = (fq, mod, b1, b2)
    c = db()
    try:
        total = c.execute(f"SELECT COUNT(*) FROM verses_fts JOIN verses v ON v.id=verses_fts.rowid WHERE {where}",
                          args).fetchone()[0]
        rows = c.execute(
            f"SELECT v.*, highlight(verses_fts, 0, char(1), char(2)) hl FROM verses_fts"
            f" JOIN verses v ON v.id=verses_fts.rowid WHERE {where}"
            f" ORDER BY v.book, v.chapter, v.verse LIMIT ?", args + (limit,)).fetchall()
    except sqlite3.OperationalError as e:
        return {"type": "search", "total": 0, "results": [], "query": q, "error": str(e)}
    results = []
    for r in rows:
        d = verse_row(r)
        d["hl"] = html.escape(r["hl"]).replace("\x01", "<mark>").replace("\x02", "</mark>")
        del d["html"], d["heading"], d["notes"]
        results.append(d)
    return {"type": "search", "total": total, "results": results, "query": q}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="application/json; charset=utf-8", code=200):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        with DB_LOCK:
            self.handle_get()

    def handle_get(self):
        u = urlparse(self.path)
        p = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/":
                return self.send(PAGE.read_bytes(), "text/html; charset=utf-8")
            if u.path == "/icon.svg":
                return self.send(ICON.read_bytes(), "image/svg+xml")
            if u.path == "/api/meta":
                return self.send(META)
            mod = p.get("mod", META["modules"][0]["id"])
            if mod not in {m["id"] for m in META["modules"]}:
                return self.send({"error": "unknown module"}, code=400)
            if u.path == "/api/chapter":
                b, c = int(p["b"]), int(p["c"])
                return self.send({"verses": get_span(mod, (b, c, None, c, None))})
            if u.path == "/api/query":
                q = p.get("q", "").strip()
                spans = parse_refs(q, CHAPTER_COUNTS) if q else None
                if spans:
                    return self.send({"type": "ref", "passages": [
                        {"span": s, "verses": get_span(mod, s)} for s in spans[:20]]})
                return self.send(search(mod, q, p.get("scope", "all")))
            if u.path == "/api/ping":
                return self.send({"ok": True})
            self.send({"error": "not found"}, code=404)
        except (KeyError, ValueError) as e:
            self.send({"error": f"bad request: {e}"}, code=400)


def already_running():
    try:
        with urllib.request.urlopen(URL + "api/ping", timeout=0.5) as r:
            return r.status == 200
    except OSError:
        return False


# Chromium-based browsers in --app mode, with the prefix of the window id they report.
# The window id is "<prefix>-<host>__-<profile>" (Wayland app_id / X11 WM_CLASS); the launcher's
# StartupWMClass must match it for the desktop to show Lamplight's icon on the running window.
BROWSERS = [("microsoft-edge", "msedge"), ("google-chrome", "chrome"), ("chromium", "chromium"),
            ("chromium-browser", "chromium-browser"), ("brave-browser", "brave")]


# Windows browsers are rarely on PATH: look in their standard install folders.
WINDOWS_BROWSERS = [r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe",
                    r"BraveSoftware\Brave-Browser\Application\brave.exe"]


def find_windows_browser():
    bases = [os.environ.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for rel in WINDOWS_BROWSERS:
        for base in filter(None, bases):
            exe = Path(base) / rel
            if exe.is_file():
                return str(exe), None
    exe = shutil.which("msedge")
    return (exe, None) if exe else (None, None)


def find_browser():
    if WINDOWS:
        return find_windows_browser()
    for exe, prefix in BROWSERS:
        if shutil.which(exe):
            return exe, prefix
    return None, None


def open_window():
    exe, _ = find_browser()
    if WINDOWS and not exe:
        webbrowser.open(URL)
        return
    cmd = [exe, f"--app={URL}"] if exe else ["xdg-open", URL]
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
DESKTOP_FILE = DATA_HOME / "applications" / "lamplight.desktop"
ICON_FILE = DATA_HOME / "icons" / "hicolor" / "scalable" / "apps" / "lamplight.svg"


def install():
    _, prefix = find_browser()
    wm_class = f"{prefix}-{HOST}__-Default" if prefix else "lamplight"
    ICON_FILE.parent.mkdir(parents=True, exist_ok=True)
    ICON_FILE.write_bytes(ICON.read_bytes())
    DESKTOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    DESKTOP_FILE.write_text(f"""[Desktop Entry]
Type=Application
Name=Lamplight
GenericName=Bible Reader
Comment=Read and search the Bible; copy passages to your notes
Keywords=Bible;Scripture;NASB;Verse;Study;Devotional;
Exec={sys.executable} {ROOT / "lamplight.py"}
Icon=lamplight
Terminal=false
Categories=Education;Literature;
StartupWMClass={wm_class}
""", encoding="utf-8")
    print(f"installed {DESKTOP_FILE}\n          {ICON_FILE}")
    if not prefix:
        print("note: no Chromium-based browser found; Lamplight will open in your default browser")


def uninstall():
    for f in (DESKTOP_FILE, ICON_FILE):
        if f.exists():
            f.unlink()
            print(f"removed {f}")


def main():
    global META, CHAPTER_COUNTS
    if WINDOWS and (sys.stdout is None or sys.stderr is None):
        # pythonw (used by the Start menu shortcut) has no console: keep messages in a log instead
        log = open(ROOT / "data" / "lamplight.log", "a", encoding="utf-8", buffering=1)
        sys.stdout, sys.stderr = sys.stdout or log, sys.stderr or log
    if WINDOWS and ("--install" in sys.argv or "--uninstall" in sys.argv):
        sys.exit("On Windows, run install.bat (or install.bat -Uninstall) instead.")
    if "--install" in sys.argv:
        return install()
    if "--uninstall" in sys.argv:
        return uninstall()
    serve_only = "--serve" in sys.argv
    if already_running():
        if not serve_only:
            open_window()
        return
    if not DB_PATH.exists():
        sys.exit(f"{DB_PATH} not found; run build_db.py first")
    META = load_meta()
    CHAPTER_COUNTS = {b["num"]: b["chapters"] for b in META["books"]}
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    if not serve_only:
        threading.Timer(0.2, open_window).start()
    print(f"Lamplight at {URL}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
