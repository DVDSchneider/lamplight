# Lamplight

A lightweight Bible reader for Linux (and, untested, Windows): fast search, clean reading, and one-key copying of passages as
Markdown for your notes (Joplin, Obsidian, or anything else that takes Markdown).

![Lamplight showing Psalm 23 with verses 1-3 selected](docs/screenshot.png)

<sub>Scripture quotations taken from the (NASB®) New American Standard Bible®, Copyright © 1960, 1971,
1977, 1995, 2020 by The Lockman Foundation. Used by permission. All rights reserved. lockman.org</sub>

It reads standard SWORD Bible modules (the format BibleTime and Xiphos use) and comes set up for the
NASB 2020 and NASB 1995. It uses only the Python standard library and SQLite, with nothing else to
install and no internet access after setup.

## Install

### Linux

Requires Python 3.9+ (standard on current distributions) and, for the app-style window, a Chromium-based
browser such as Edge, Chrome, Chromium, or Brave. Without one it opens in your default browser.

    git clone https://github.com/DVDSchneider/lamplight.git
    cd lamplight
    python3 fetch_modules.py      # download NASB 2020 + 1995 from the Lockman Foundation's SWORD repository
    python3 build_db.py           # build the search database (about 7 seconds)
    python3 lamplight.py --install

`--install` adds Lamplight to your app launcher with its icon. Search for "Lamplight" or "Bible".
`python3 lamplight.py --uninstall` removes it again.

### Windows 10/11 (untested)

> The Windows installer is new and hasn't been tested on a real Windows machine yet. Reports welcome.

1. Install Python 3.9 or newer from [python.org](https://www.python.org/downloads/), or run
   `winget install Python.Python.3.13`.
2. Download this repository (Code → Download ZIP, then extract it, or `git clone`) and put the folder
   somewhere permanent. The shortcut points to it.
3. Double-click `install.bat`. It downloads the Bible texts, builds the database, adds Lamplight to the
   Start menu, and opens it. It runs in Edge's app mode, which every copy of Windows includes.

To remove it, run `install.bat -Uninstall` from a terminal, then delete the folder. Add `-Desktop` to
also get a desktop shortcut. If the window doesn't open, `data\lamplight.log` records any errors.

## Run

Open Lamplight from your app launcher, or:

    python3 lamplight.py          # start the server and open the reader window
    python3 lamplight.py --serve  # server only; then browse to http://127.0.0.1:8737

The server keeps running in the background after you close the window, so the next launch opens instantly.

## Use

- **Go to a passage:** type a reference in the search box: `John 3:16-18`, `rom 8`, `1 cor 13:4-7; 1 John 4:8`.
- **Search:** anything else searches the text. Every word must appear in the verse. `"quotes"` match an
  exact phrase, and `redeem*` matches word forms. You can limit a search to the OT, the NT, or the current book.
- **Copy:** click verses to select them (Shift+click for a range, Ctrl+click to add one). Press **C** or
  Ctrl+C to copy Markdown, or **R** to copy only the reference:

      > **Ps 23:1-3 (NASB)**
      >
      > ¹ The LORD is my shepherd, I will not be in need. ² He lets me lie down in green pastures; ...

- **Notes:** click a letter marker to see its cross-references with their text, or a number marker for its footnote.
- **Settings (⚙):** copy style, verse numbers, italics for supplied words, red letters, layout, text size, theme.
- **Keys:** `/` search, `G` book picker, `←/→` chapters, `Esc` clear, `Alt+←` back.

## Memory use

Lamplight's own server is small: about 20-30 MB, steady over long sessions. The reader window is a
browser window (Edge, Chrome, Chromium, or Brave in app mode), and that's where most of the memory goes:

- If your browser is already running, the Lamplight window adds roughly what one more tab costs.
- If Lamplight is the only thing using that browser, starting it launches the whole browser, which
  typically uses 350-400 MB by itself (more with extensions, and more over a long session).

On a machine with 4 GB of RAM or less, that can be noticeable. You can close the window whenever
you're done: the server stays running and the next launch reopens quickly. Or use
`python3 lamplight.py --serve` and open http://127.0.0.1:8737 as a tab in the browser you already have open.

## Bible texts

`fetch_modules.py --list` shows what the Lockman repository offers (NASB 2020, NASB 1995, LBLA, NBLA).
`build_db.py` imports every zText module in `data/sword/mods.d`, so other SWORD Bibles that use KJV
versification can be added by dropping their files there and rerunning it.

The texts are downloaded to your machine under their publishers' terms and are never part of this
repository. `data/` is git-ignored: don't commit or publish the downloaded modules or the database.

## License

The code is MIT licensed (see LICENSE). The license covers only the code in this repository, not the
Bible texts, which remain under their publishers' copyright.
