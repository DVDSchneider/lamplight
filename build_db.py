#!/usr/bin/env python3
"""One-time import: SWORD zText Bible modules -> SQLite with a full-text index.

Usage: python3 build_db.py            (reads data/sword, writes data/bible.db)
Reads any zText module in data/sword/mods.d, so other translations can be added
by dropping their conf + module files in and re-running.
"""
import html
import json
import re
import sqlite3
import struct
import sys
import zlib
from pathlib import Path

from books import BOOKS, OSIS_INDEX

ROOT = Path(__file__).resolve().parent
SWORD = ROOT / "data" / "sword"
DB = ROOT / "data" / "bible.db"

TAG = re.compile(r"<(/?)([A-Za-z]+)((?:\s+[\w:]+=\"[^\"]*\")*)\s*(/?)>|([^<]+)")
ATTR = re.compile(r"([\w:]+)=\"([^\"]*)\"")


def read_conf(path):
    conf, key = {}, None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("[") and line.endswith("]"):
            conf["_id"] = line[1:-1]
        elif "=" in line and not line.startswith((" ", "\t")):
            key, val = line.split("=", 1)
            conf.setdefault(key, val)
    return conf


def read_ztext(moddir, testament):
    """Yield the raw entry for every index slot of one testament, in order."""
    p = moddir / testament
    s = p.with_suffix(".bzs").read_bytes()
    v = p.with_suffix(".bzv").read_bytes()
    z = p.with_suffix(".bzz").read_bytes()
    blocks = {}
    for b, off, size in struct.iter_unpack("<IIH", v):
        if size == 0:
            yield ""
            continue
        if b not in blocks:
            o, sz, _ = struct.unpack_from("<III", s, b * 12)
            blocks[b] = zlib.decompress(z[o:o + sz])
        yield blocks[b][off:off + size].decode("utf-8", errors="replace")


def render(osis, notes):
    """Convert one entry of OSIS markup.

    Returns (heading_html, body_html, plain_text, markdown_text).
    Footnotes and cross-references are appended to `notes` and shown as
    markers in body_html. Text inside notes and titles never reaches plain/md.
    """
    head, body, plain, md = [], [], [], []
    stack = []          # open container tags: (name, attrs)
    note = None         # the note being collected: {"t":..., "n":..., "parts": [...], "refs": [...]}
    title = None        # the title being collected: (type, parts)
    ref = None

    def out_html(s):
        if note is not None:
            note["parts"].append(s)
        elif title is not None:
            title[1].append(s)
        else:
            body.append(s)

    def out_text(s):
        if note is None and title is None:
            plain.append(s)
            md.append(s)

    for m in TAG.finditer(osis):
        closing, name, attrs, selfclose, text = m.groups()
        if text is not None:
            t = html.unescape(text)
            if ref is not None:
                ref[1].append(t)
            caps = any(n == "divineName" or (n == "hi" and at.get("type") == "inscription") for n, at in stack)
            out_html(html.escape(t))
            out_text(t.upper() if caps else t)
            continue
        a = dict(ATTR.findall(attrs or ""))
        if closing:
            # pop to the matching open tag
            for i in range(len(stack) - 1, -1, -1):
                if stack[i][0] == name:
                    _, oa = stack[i]
                    del stack[i]
                    break
            else:
                continue
            if name == "note" and note is not None:
                text_html = "".join(note.pop("parts")).strip()
                if note["t"] == "fn":
                    note["html"] = text_html
                notes.append(note)
                idx = len(notes) - 1
                cls = "fn" if note["t"] == "fn" else "xr"
                note = None
                out_html(f'<sup class="{cls}" data-n="{idx}">{html.escape(notes[idx]["n"])}</sup>')
            elif name == "title" and title is not None:
                ttype, parts = title
                title = None
                inner = "".join(parts).strip()
                if ttype in ("x-Chapter", "x-Book"):
                    pass
                elif not "".join(body).strip():
                    head.append(f'<div class="h h-{ttype}">{inner}</div>')
                else:
                    body.append(f'<span class="h h-inline">{inner}</span>')
            elif name == "reference" and ref is not None:
                if note is not None:
                    note["refs"].append([ref[0], "".join(ref[1])])
                ref = None
            elif name == "transChange" and oa.get("type") == "added":
                out_html("</i>")
                if note is None and title is None:
                    md.append("*")
            elif name in ("divineName",):
                out_html("</span>")
            elif name == "q" and oa.get("who") == "Jesus":
                out_html("</span>")
            elif name == "hi":
                out_html({"italic": "</i>", "inscription": "</span>"}.get(oa.get("type"), ""))
            elif name == "SBI":
                out_html("</span>")
            continue

        if name == "note":
            stack.append((name, a))
            note = {"t": "fn" if a.get("type") != "crossReference" else "xr",
                    "n": a.get("n", "*"), "parts": [], "refs": []}
            continue
        if name == "title":
            stack.append((name, a))
            ttype = a.get("subType") if a.get("subType") in ("x-Chapter", "x-Book") else a.get("type", "section")
            title = (ttype, [])
            continue
        if name == "milestone":
            mt, st = a.get("type"), a.get("subType")
            if mt == "line" and st in ("x-PM",):
                out_html('<span class="pbr"></span>')
                out_text(" ")
            elif mt == "line" or mt == "x-Poetry" or mt == "x-HL":
                out_html('<span class="br"></span>' + ('<span class="ind"></span>' if mt == "x-Poetry" else ""))
                out_text(" ")
            elif mt == "cQuote" and st != "optional" and a.get("marker"):
                out_html(html.escape(a["marker"]))
                out_text(a["marker"])
            continue
        if selfclose:
            continue  # chapter/div/verse milestones, q sID/eID markers
        stack.append((name, a))
        if name == "reference":
            ref = (a.get("osisRef", ""), [])
        elif name == "transChange" and a.get("type") == "added":
            out_html("<i>")
            if note is None and title is None:
                md.append("*")
        elif name == "divineName":
            out_html('<span class="dn">')
        elif name == "q" and a.get("who") == "Jesus":
            out_html('<span class="j">')
        elif name == "hi":
            out_html({"italic": "<i>", "inscription": '<span class="dn">'}.get(a.get("type"), ""))
        elif name == "SBI":
            out_html('<span class="h h-inline">')

    def squash(parts):
        return re.sub(r"\s+", " ", "".join(parts)).strip()

    md_s = squash(md).replace("* *", " ").replace("**", "")
    md_s = re.sub(r"\*\s+([^*]*?)\s*\*", r"*\1*", md_s)
    return "".join(head), "".join(body).strip(), squash(plain), md_s


def import_module(db, conf_path):
    conf = read_conf(conf_path)
    if conf.get("ModDrv") != "zText":
        print(f"skip {conf_path.name}: driver {conf.get('ModDrv')} not supported")
        return
    if conf.get("Versification", "KJV") != "KJV":
        print(f"skip {conf_path.name}: versification {conf['Versification']} not supported")
        return
    mod = conf["_id"]
    moddir = (SWORD / conf["DataPath"]).resolve()
    print(f"importing {mod}: {conf.get('Description')}")
    rows = []
    for testament in ("ot", "nt"):
        book = chapter = verse = 0
        for i, raw in enumerate(read_ztext(moddir, testament)):
            if i < 2:
                continue  # module and testament header slots
            bm = re.search(r'<div (?=[^>]*\ssID=)(?=[^>]*type="book")[^>]*osisID="([^"]+)"', raw)
            cm = re.search(r'<chapter (?=[^>]*\ssID=)[^>]*osisID="([^".]+)\.(\d+)"', raw)
            if bm:
                book, chapter, verse = OSIS_INDEX[bm.group(1)], 0, 0
                continue
            if cm:
                assert OSIS_INDEX[cm.group(1)] == book, (mod, raw[:80])
                chapter, verse = int(cm.group(2)), 0
                continue
            verse += 1
            notes = []
            head, body, plain, md = render(raw, notes)
            rows.append((mod, book, chapter, verse, head, body, plain, md,
                         json.dumps(notes, ensure_ascii=False) if notes else None))
    books = {r[1] for r in rows}
    chapters = {(r[1], r[2]) for r in rows}
    print(f"  {len(books)} books, {len(chapters)} chapters, {len(rows)} verses")
    if (len(books), len(chapters), len(rows)) != (66, 1189, 31102):
        sys.exit("  unexpected verse map; refusing to import")
    db.executemany("INSERT INTO verses(mod,book,chapter,verse,heading,html,text,md,notes)"
                   " VALUES (?,?,?,?,?,?,?,?,?)", rows)
    db.execute("INSERT INTO modules VALUES (?,?,?,?)",
               (mod, conf.get("Abbreviation", mod).replace("1995", " 1995"),
                conf.get("Description", mod), conf.get("ShortCopyright", "").replace("\\", "")))


def main():
    tmp = DB.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("""
        CREATE TABLE modules(id TEXT PRIMARY KEY, label TEXT, description TEXT, copyright TEXT);
        CREATE TABLE books(num INTEGER PRIMARY KEY, osis TEXT, name TEXT, short TEXT);
        CREATE TABLE verses(id INTEGER PRIMARY KEY, mod TEXT, book INT, chapter INT, verse INT,
                            heading TEXT, html TEXT, text TEXT, md TEXT, notes TEXT);
    """)
    db.executemany("INSERT INTO books VALUES (?,?,?,?)",
                   [(i, b[0], b[1], b[2]) for i, b in enumerate(BOOKS, 1)])
    for conf in sorted((SWORD / "mods.d").glob("*.conf")):
        import_module(db, conf)
    db.executescript("""
        CREATE UNIQUE INDEX verses_ref ON verses(mod, book, chapter, verse);
        CREATE VIRTUAL TABLE verses_fts USING fts5(text, content='verses', content_rowid='id',
                                                   tokenize='porter unicode61 remove_diacritics 2');
        INSERT INTO verses_fts(rowid, text) SELECT id, text FROM verses;
        INSERT INTO verses_fts(verses_fts) VALUES ('optimize');
    """)
    db.commit()
    db.execute("VACUUM")
    db.close()
    tmp.replace(DB)
    print(f"wrote {DB} ({DB.stat().st_size // 1024 // 1024} MB)")


if __name__ == "__main__":
    main()
