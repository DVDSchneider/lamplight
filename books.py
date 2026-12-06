"""Book table and reference parsing shared by the importer and the server."""
import re

# (OSIS id, display name, short name for references, extra aliases)
BOOKS = [
    ("Gen", "Genesis", "Gen", "ge gn"),
    ("Exod", "Exodus", "Exod", "ex exo"),
    ("Lev", "Leviticus", "Lev", "le lv"),
    ("Num", "Numbers", "Num", "nu nm nb"),
    ("Deut", "Deuteronomy", "Deut", "de dt"),
    ("Josh", "Joshua", "Josh", "jos jsh"),
    ("Judg", "Judges", "Judg", "jdg jg jdgs"),
    ("Ruth", "Ruth", "Ruth", "ru rth"),
    ("1Sam", "1 Samuel", "1 Sam", "1sa 1s 1sm"),
    ("2Sam", "2 Samuel", "2 Sam", "2sa 2s 2sm"),
    ("1Kgs", "1 Kings", "1 Kings", "1ki 1kin 1kgs 1k"),
    ("2Kgs", "2 Kings", "2 Kings", "2ki 2kin 2kgs 2k"),
    ("1Chr", "1 Chronicles", "1 Chron", "1ch 1chr"),
    ("2Chr", "2 Chronicles", "2 Chron", "2ch 2chr"),
    ("Ezra", "Ezra", "Ezra", "ezr"),
    ("Neh", "Nehemiah", "Neh", "ne"),
    ("Esth", "Esther", "Esth", "est es"),
    ("Job", "Job", "Job", "jb"),
    ("Ps", "Psalms", "Ps", "psa psalm pss psm"),
    ("Prov", "Proverbs", "Prov", "pr prv pro"),
    ("Eccl", "Ecclesiastes", "Eccl", "ecc ec qoh"),
    ("Song", "Song of Solomon", "Song", "sos so songofsongs cant sng"),
    ("Isa", "Isaiah", "Isa", "is"),
    ("Jer", "Jeremiah", "Jer", "je jr"),
    ("Lam", "Lamentations", "Lam", "la"),
    ("Ezek", "Ezekiel", "Ezek", "eze ezk"),
    ("Dan", "Daniel", "Dan", "da dn"),
    ("Hos", "Hosea", "Hos", "ho"),
    ("Joel", "Joel", "Joel", "jl"),
    ("Amos", "Amos", "Amos", "am"),
    ("Obad", "Obadiah", "Obad", "ob"),
    ("Jonah", "Jonah", "Jonah", "jon jnh"),
    ("Mic", "Micah", "Mic", "mc"),
    ("Nah", "Nahum", "Nah", "na"),
    ("Hab", "Habakkuk", "Hab", "hb"),
    ("Zeph", "Zephaniah", "Zeph", "zep zp"),
    ("Hag", "Haggai", "Hag", "hg"),
    ("Zech", "Zechariah", "Zech", "zec zc"),
    ("Mal", "Malachi", "Mal", "ml"),
    ("Matt", "Matthew", "Matt", "mt mat"),
    ("Mark", "Mark", "Mark", "mk mrk mar"),
    ("Luke", "Luke", "Luke", "lk luk"),
    ("John", "John", "John", "jn jhn joh"),
    ("Acts", "Acts", "Acts", "ac act"),
    ("Rom", "Romans", "Rom", "ro rm"),
    ("1Cor", "1 Corinthians", "1 Cor", "1co"),
    ("2Cor", "2 Corinthians", "2 Cor", "2co"),
    ("Gal", "Galatians", "Gal", "ga"),
    ("Eph", "Ephesians", "Eph", "ephes"),
    ("Phil", "Philippians", "Phil", "php pp"),
    ("Col", "Colossians", "Col", "co"),
    ("1Thess", "1 Thessalonians", "1 Thess", "1th 1thes"),
    ("2Thess", "2 Thessalonians", "2 Thess", "2th 2thes"),
    ("1Tim", "1 Timothy", "1 Tim", "1ti"),
    ("2Tim", "2 Timothy", "2 Tim", "2ti"),
    ("Titus", "Titus", "Titus", "tit ti"),
    ("Phlm", "Philemon", "Philem", "philem phm"),
    ("Heb", "Hebrews", "Heb", ""),
    ("Jas", "James", "James", "jm jam"),
    ("1Pet", "1 Peter", "1 Pet", "1pe 1pt 1p"),
    ("2Pet", "2 Peter", "2 Pet", "2pe 2pt 2p"),
    ("1John", "1 John", "1 John", "1jn 1jo 1jhn"),
    ("2John", "2 John", "2 John", "2jn 2jo 2jhn"),
    ("3John", "3 John", "3 John", "3jn 3jo 3jhn"),
    ("Jude", "Jude", "Jude", "jud jd"),
    ("Rev", "Revelation", "Rev", "re rv revelations apocalypse"),
]
OSIS_INDEX = {b[0]: i + 1 for i, b in enumerate(BOOKS)}  # 1-based book numbers


def _norm(s):
    s = s.lower().replace(".", "").strip()
    s = re.sub(r"^(iii|3rd|third)\s*", "3", s)
    s = re.sub(r"^(ii|2nd|second)\s*", "2", s)
    s = re.sub(r"^(i|1st|first)\s+", "1", s)
    return re.sub(r"\s+", "", s)


_ALIAS = {}
for _i, (_osis, _name, _short, _extra) in enumerate(BOOKS, 1):
    for a in [_osis, _name, _short, *_extra.split()]:
        _ALIAS.setdefault(_norm(a), _i)
_FULL = [(_norm(b[1]), i) for i, b in enumerate(BOOKS, 1)]


def find_book(s):
    """Return a 1-based book number for a name or abbreviation, or None."""
    n = _norm(s)
    if not n:
        return None
    if n in _ALIAS:
        return _ALIAS[n]
    if len(n) >= 2:
        for full, i in _FULL:  # canonical order breaks ties ("ph" -> Philippians)
            if full.startswith(n):
                return i
    return None


_BOOK_RE = r"((?:[1-3]|i{1,3}|1st|2nd|3rd|first|second|third)?\s*[a-z][a-z .]*?)"
_REF_RE = re.compile(r"^\s*" + _BOOK_RE + r"\s*(\d.*)?$", re.I)


def parse_refs(q, chapter_counts):
    """Parse 'John 3:16-18; Rom 8; 1 Cor 13:4,7' into a list of spans.

    Each span is (book, ch1, v1, ch2, v2); v=None means the whole chapter.
    chapter_counts maps book number -> number of chapters, used to reject
    impossible references. Returns None when q does not look like a reference.
    """
    out = []
    book = None
    for part in re.split(r"[;\n]", q):
        part = part.strip()
        if not part:
            continue
        m = _REF_RE.match(part)
        rest = None
        if m and find_book(m.group(1)):
            book = find_book(m.group(1))
            rest = m.group(2)
        elif book and re.match(r"^\d", part):  # "John 3:16; 4:2" carries the book forward
            rest = part
        else:
            return None
        if not rest:
            out.append((book, 1, None, chapter_counts.get(book, 1), None))
            continue
        rest = rest.replace(" ", "").replace("–", "-").replace("—", "-")
        ch = None
        single = chapter_counts.get(book) == 1  # Jude 5 means Jude 1:5
        for piece in rest.split(","):
            m2 = re.fullmatch(r"(\d+)(?::(\d+))?(?:-(\d+)(?::(\d+))?)?", piece)
            if not m2:
                return None
            a, b, c, d = (int(x) if x else None for x in m2.groups())
            if b is None and ch is not None and ":" not in piece and not single:
                # bare number after a chapter:verse piece is another verse: "3:16,18"
                out.append((book, ch, a, ch, c if c else a))
                continue
            if single and b is None:
                out.append((book, 1, a, 1, c if c else a))
                ch = 1
            elif b is None:  # chapter or chapter range
                out.append((book, a, None, c if c else a, None))
                ch = None
            elif c is None:
                out.append((book, a, b, a, b))
                ch = a
            elif d is None:
                out.append((book, a, b, a, c))
                ch = a
            else:
                out.append((book, a, b, c, d))
                ch = c
    if not out:
        return None
    for bk, c1, _, c2, _ in out:
        if c1 < 1 or c2 < c1 or c2 > chapter_counts.get(bk, 0):
            return None
    return out
