#!/usr/bin/env python3
"""Local scripture reader. Serves data/bible.db on http://127.0.0.1:8737 .

  python3 scripture.py           start the server and open the reader window
  python3 scripture.py --serve   start the server only
"""
import html
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from books import parse_refs  # noqa: E402

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "bible.db"
PAGE = ROOT / "static" / "index.html"
HOST, PORT = "127.0.0.1", 8737
URL = f"http://{HOST}:{PORT}/"

_local = threading.local()


def db():
    if not hasattr(_local, "db"):
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        _local.db = conn
    return _local.db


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
        u = urlparse(self.path)
        p = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/":
                return self.send(PAGE.read_bytes(), "text/html; charset=utf-8")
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


def open_window():
    for exe in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser", "brave-browser"):
        if shutil.which(exe):
            subprocess.Popen([exe, f"--app={URL}", "--class=ScriptureReader"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return
    subprocess.Popen(["xdg-open", URL], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    global META, CHAPTER_COUNTS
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
    print(f"Scripture reader at {URL}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
