"""PDFs to read: their pages as pictures, the words with their places (to select text), the contents, a search over many of them, and which page
number is printed on a page (a quote needs that one). All of it is poppler's command line tools. No imports from the rest of learn: the window
uses it itself (in threads)."""

import functools
import hashlib
import html
import os
import re
import subprocess
import unicodedata
from collections import Counter

CACHE = os.path.expanduser("~/.cache/learn/pdfs")


def run(*args):
    p = subprocess.run(args, capture_output=True, timeout=120)
    return p.stdout


def whole(s):
    """ä as one letter: many PDFs (LaTeX, macOS) have it as an a and two dots, which no search for ä finds."""
    return unicodedata.normalize("NFC", s)


def key(path):
    st = os.stat(path)
    return hashlib.sha1(f"{os.path.realpath(path)}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:20]


def sizes(path):
    """The pages' sizes in points: [(w, h)]; [] when it is no PDF that can be read."""
    out = []
    got = run("pdfinfo", "-f", "1", "-l", "9999", path).decode("utf-8", "replace")
    for m in re.finditer(r"^Page\s+\d+ size:\s+([\d.]+) x ([\d.]+).*\n(?:Page\s+\d+ rot:\s+(\d+))?", got, re.M):
        w, h = float(m.group(1)), float(m.group(2))
        out.append((h, w) if m.group(3) in ("90", "270") else (w, h))
    return out


def picture(path, n, width):
    """Page n as PNG, that many pixels wide."""
    return run("pdftoppm", "-f", str(n), "-l", str(n), "-scale-to-x", str(int(width)), "-scale-to-y", "-1", "-png", "-hide-annotations", path)


@functools.lru_cache(maxsize=64)
def words(path, n, _key=""):
    """The words of page n in the order they are read: [(x0, y0, x1, y1, word, line)], in points."""
    raw = run("pdftotext", "-f", str(n), "-l", str(n), "-bbox-layout", path, "-").decode("utf-8", "replace")
    out, line = [], 0
    for m in re.finditer(r'<line |<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>', raw):  # not always XML a parser takes
        if m.group(1) is None:
            line += 1
        elif m.group(5).strip():
            out.append((*(float(m.group(k)) for k in (1, 2, 3, 4)), whole(html.unescape(m.group(5))), line))
    return out


def joined(ws):
    """Words as running text: a word divided at the end of a line is whole again."""
    s = ""
    for i, w in enumerate(ws):
        new = i and w[5] != ws[i - 1][5]
        if new and re.search(r"\w[-­‐]$", s) and w[4][:1].islower():
            s = s[:-1] + w[4]
        else:
            s += (" " if s else "") + w[4]
    return s.replace("­", "")  # soft hyphens inside a line


def lines(ws):
    """The strips behind selected words, one a line: [[x0, y0, x1, y1]]."""
    out = {}
    for x0, y0, x1, y1, _t, ln in ws:
        r = out.setdefault(ln, [x0, y0, x1, y1])
        r[:] = [min(r[0], x0), min(r[1], y0), max(r[2], x1), max(r[3], y1)]
    return [[round(v, 1) for v in r] for r in out.values()]


def text(path):
    """The text of every page: [str]. Kept, so that a search over all papers is quick. A note is one page."""
    if not path.lower().endswith(".pdf"):
        with open(path, encoding="utf-8", errors="replace") as fh:
            return [whole(fh.read())]
    os.makedirs(CACHE, mode=0o700, exist_ok=True)
    f = os.path.join(CACHE, key(path) + ".txt")
    if not os.path.exists(f):
        raw = run("pdftotext", path, "-")
        with open(f"{f}.{os.getpid()}", "wb") as out:
            out.write(raw)
        os.replace(f"{f}.{os.getpid()}", f)
    with open(f, encoding="utf-8", errors="replace") as fh:
        return whole(fh.read()).split("\f")[:-1] or [""]


def offset(path):
    """PDF page minus printed page: what most of the numbers at the top or bottom of the pages say; None where they say nothing."""
    votes, pages = Counter(), text(path)
    for n, t in enumerate(pages, 1):
        ls = [ln.strip() for ln in t.splitlines() if ln.strip()]
        for ln in {*ls[:2], *ls[-2:]}:
            m = re.fullmatch(r"[-–—\s|]*(?:(?:page|seite|p\.|s\.)\s*)?(\d{1,4})[-–—\s|]*", ln, re.I)
            if m:
                votes[n - int(m.group(1))] += 1
    best = votes.most_common(1)
    return best[0][0] if best and best[0][1] >= max(3, 0.25 * len(pages)) or (best and len(pages) < 8 and best[0][1] >= 2) else None


def contents(path):
    """The PDF's own contents: [(depth, title, page)]."""
    raw = run("pdftohtml", "-xml", "-i", "-stdout", "-f", "1", "-l", "1", path).decode("utf-8", "replace")
    out, depth = [], 0
    for m in re.finditer(r"<(/?)outline>|<item page=\"(\d+)\">(.*?)</item>", raw):
        if m.group(2):
            out.append((depth - 1, " ".join(html.unescape(re.sub(r"<[^>]+>", "", m.group(3))).split()), int(m.group(2))))
        else:
            depth += -1 if m.group(1) else 1
    return out


def search(paths, find, each=20):
    """Where words stand, in several PDFs: ([(path, page, the text around it, where the hit is in that text: (a, b))], {path: pages
    found}); at most `each` pages of a document are listed, every document is searched. Several words: a page that has them all,
    "in quotes" as it is."""
    want = [a or b for a, b in re.findall(r'"([^"]+)"|(\S+)', whole(find))]
    if not want:
        return [], {}
    rx = [re.compile(r"\s+".join(re.escape(x) for x in w.split()), re.I) for w in want]
    out, count = [], {}
    for p in paths:
        try:
            pages = text(p)
        except OSError:  # moved or deleted since the list was read: the others are searched all the same
            continue
        for n, t in enumerate(pages, 1):
            t = re.sub(r"(\w)[-­‐]\n(?=[a-zäöüß])", r"\1", t)
            m = rx[0].search(t)
            if m and all(r.search(t) for r in rx[1:]):
                count[p] = count.get(p, 0) + 1
                if count[p] <= each:
                    out.append((p, n, *around(t, m.start(), m.end())))
    return out, count


def around(t, a, b):
    """A little before a hit and more after it, in one line: (text, (where the hit starts, ends) in it)."""
    start = max(0, a - 30)
    start = t.find(" ", start, a) + 1 if start and " " in t[start:a] else start  # a whole word first
    head, hit, tail = " ".join(t[start:a].split()), " ".join(t[a:b].split()), " ".join(t[b:b + 160].split())
    head = ("… " if start else "") + head + (" " if head and t[a - 1:a].isspace() else "")
    tail = (" " if t[b:b + 1].isspace() and tail else "") + tail
    return head + hit + tail, (len(head), len(head) + len(hit))
