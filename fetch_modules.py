#!/usr/bin/env python3
"""Download SWORD Bible modules from a SWORD repository into data/sword.

  python3 fetch_modules.py                 # NASB 2020 + NASB 1995 from the Lockman Foundation repo
  python3 fetch_modules.py nasb lbla       # pick modules by conf name
  python3 fetch_modules.py --list          # list what the repo offers

The text stays under its publisher's license. It is downloaded to your machine
for personal use in this reader and is never part of this repository.
"""
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

REPO = "https://crosswire.org/ftpmirror/pub/sword/lockmanraw/"
DEFAULT = ["nasb", "nasb1995"]
DEST = Path(__file__).resolve().parent / "data" / "sword"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "scripture-reader"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def confs():
    """Return {name: conf text} for every module listed in the repo."""
    out = {}
    with tarfile.open(fileobj=io.BytesIO(get(REPO + "mods.d.tar.gz"))) as tf:
        for m in tf.getmembers():
            if m.isfile() and m.name.endswith(".conf"):
                out[Path(m.name).stem] = tf.extractfile(m).read().decode("utf-8", "replace")
    return out


def field(conf, key):
    for line in conf.splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    return ""


def main():
    available = confs()
    if "--list" in sys.argv:
        for name, c in sorted(available.items()):
            print(f"{name:12} {field(c, 'Description')}")
        return
    wanted = [a for a in sys.argv[1:] if not a.startswith("-")] or DEFAULT
    for name in wanted:
        conf = available.get(name)
        if conf is None:
            sys.exit(f"{name}: not in repository (try --list)")
        if field(conf, "ModDrv") != "zText":
            sys.exit(f"{name}: driver {field(conf, 'ModDrv')} is not supported")
        datapath = field(conf, "DataPath").lstrip("./").rstrip("/")
        print(f"downloading {name}: {field(conf, 'Description')}")
        (DEST / "mods.d").mkdir(parents=True, exist_ok=True)
        (DEST / "mods.d" / f"{name}.conf").write_text(conf, encoding="utf-8")
        target = DEST / datapath
        target.mkdir(parents=True, exist_ok=True)
        for t in ("ot", "nt"):
            for ext in ("bzs", "bzv", "bzz"):
                (target / f"{t}.{ext}").write_bytes(get(f"{REPO}{datapath}/{t}.{ext}"))
    print("done; now run: python3 build_db.py")


if __name__ == "__main__":
    main()
