# Scripture

A fast local reader for the NASB (2020 and 1995). It lets you search, read, and copy passages as Markdown for Joplin.
It uses only the Python standard library and SQLite, with no internet access after setup.

## Setup

Requires Python 3.9+ with SQLite FTS5 (standard on current Linux distributions). No other packages are needed.

    python3 fetch_modules.py   # downloads NASB 2020 + 1995 from the Lockman Foundation's SWORD repository
    python3 build_db.py        # builds data/bible.db (about 7 seconds)

The Bible text is downloaded to your machine and is not part of this repository.

## Run

    python3 scripture.py          # starts the server and opens a reader window (Edge app mode)
    python3 scripture.py --serve  # server only; open http://127.0.0.1:8737

The "Scripture" entry in your app launcher does the same thing (`~/.local/share/applications/scripture-reader.desktop`).
Launching again while the server is running just opens another window.

## Use

- Type in the search box: a reference (`John 3:16-18`, `rom 8`, `1 cor 13:4-7; 1 John 4:8`) jumps to the passage.
  Anything else searches the text: words are ANDed, `"quotes"` match a phrase, and `redeem*` matches word forms.
- Click verses to select them. Shift+click selects a range and Ctrl+click adds one verse. Then press **C** (or Ctrl+C) to copy Markdown, or **R** to copy only the reference.
- Click a small letter marker to see its cross-references with their text. Click a number marker to see its footnote.
- Use ⚙ to choose the copy format (quote with the reference on top or below, inline, or plain), verse numbers, italics for supplied words, red letters, layout, and theme.
- Keys: `/` search, `G` book picker, `←/→` chapters, `Esc` clear, `Alt+←` back.

## Data

`data/sword/` holds the NASB modules from the Lockman Foundation's official SWORD repository
(crosswire.org/ftpmirror/pub/sword/lockmanraw). These are the same files BibleTime installs.
`build_db.py` converts every zText module in `data/sword/mods.d` into `data/bible.db`.
To add another translation, put its conf and module files in that folder and rerun `build_db.py`.

The NASB text is © The Lockman Foundation and distributed for use in SWORD software. `data/` is
git-ignored: don't commit or publish the downloaded modules or the database. Lockman's quotation
guidelines are at lockman.org.

## License

The code is MIT licensed (see LICENSE). The license covers only the code in this repository. Bible texts
downloaded by `fetch_modules.py` remain under their publishers' copyright and terms.
