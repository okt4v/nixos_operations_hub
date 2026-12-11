"""Tables to look at: CSV, TSV, Excel (.xlsx) and the CSVs inside a zip, with the standard library. A sheet is read once into a small SQLite file in
~/.cache/learn/tables; after that a search, a sort or a column's numbers are a query, however big the file is. Nothing is ever written back.
No imports from the rest of learn: the window uses it itself (in threads)."""

import csv
import datetime as dt
import hashlib
import io
import itertools
import os
import re
import sqlite3
import threading
import xml.etree.ElementTree as ET
import zipfile

CACHE = os.path.expanduser("~/.cache/learn/tables")
KINDS = (".csv", ".tsv", ".xlsx", ".zip")
NUM = re.compile(r"[-+]?(?:0|[1-9]\d*|\d{1,3}(?:,\d{3})+)?(?:\.\d+)?(?:[eE][-+]?\d+)?")  # 007 stays text
NUM_DE = re.compile(r"[-+]?(?:0|[1-9]\d*|\d{1,3}(?:\.\d{3})+)?(?:,\d+)?(?:[eE][-+]?\d+)?")  # 1.234,5: German Excel, Statistik Austria
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MOST = 1900  # columns: SQLite's limit is 2000
lock = threading.Lock()


def value(s, comma=False):
    """A cell of a CSV: a number where it is one, None where it is empty. comma: the file writes 1,5 for one and a half."""
    s = s.strip()
    if not s:
        return None
    if s[-1].isdigit() and (NUM_DE if comma else NUM).fullmatch(s):
        x = s.replace(".", "").replace(",", ".") if comma else s.replace(",", "")
        return int(x) if x.lstrip("+-").isdigit() and len(x) < 16 else float(x) if len(x) < 25 else s
    return s


# --------------------------------------------------------------------- reading --
def sheets(path):
    """The tables in a file, by name; [""] where there is just one."""
    low = path.lower()
    if low.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            return [i.filename for i in sorted(z.infolist(), key=lambda i: -i.file_size) if i.filename.lower().endswith((".csv", ".tsv"))]
    if low.endswith(".xlsx"):
        with zipfile.ZipFile(path) as z:
            return [s.get("name") for s in ET.fromstring(z.read("xl/workbook.xml")).iter(NS + "sheet")]
    return [""]


def separator(lines):
    """The character between the cells: the one that splits the first line and (nearly) every other one into as many cells."""
    best, most = ",", 0
    for c in ",;\t|":
        n = [len(r) for r in csv.reader(lines, delimiter=c)]
        if n and n[0] > 1 and sum(k == n[0] for k in n) >= 0.9 * len(n) and n[0] > most:
            best, most = c, n[0]
    if not most:  # nothing that even: the one seen most, as before
        best = max(",;\t|", key=lambda c: (sum(min(ln.count(c), 50) for ln in lines), c == ","))
    return best


def decimal_comma(lines, sep):
    """Does the file write numbers the German way (1,5 and 1.234,5)? Only where the comma does not divide the cells,
    something looks like 1,5 and nothing like 1.5."""
    if sep == ",":
        return False
    cells = [c.strip() for r in csv.reader(lines, delimiter=sep) for c in r]
    de = any(re.fullmatch(r"[-+]?\d+,\d+|[-+]?\d{1,3}(?:\.\d{3})+,\d+", c) for c in cells)
    return de and not any(re.fullmatch(r"[-+]?\d*\.\d+", c) and not re.fullmatch(r"[-+]?\d{1,3}(?:\.\d{3})+", c) for c in cells)


def csv_rows(raw, said=None):
    """(line in the file, cells) of an open binary CSV; said gets what was guessed about it (sep, decimal)."""
    head = raw.read(65536)
    try:
        head.decode("utf-8-sig")
        enc = "utf-8-sig"
    except UnicodeDecodeError as e:
        enc = "utf-8-sig" if e.start > len(head) - 4 else "cp1252"  # only a letter cut in two at the end
    lines = [ln for ln in head.decode(enc, "replace").splitlines() if ln][:400]
    lines = lines[:-1] if len(lines) > 1 else lines  # the last may be cut off at the 64 KB
    sep = separator(lines[:30])
    comma = decimal_comma(lines, sep)
    if said is not None:
        said.update(sep=sep, decimal="," if comma else ".")
    csv.field_size_limit(10_000_000)
    rd = csv.reader(io.TextIOWrapper(Rest(head, raw), encoding=enc, errors="replace", newline=""), delimiter=sep)
    start = 1
    for cells in rd:
        yield start, [value(c, comma) for c in cells[:MOST]]
        start = rd.line_num + 1


class Rest(io.RawIOBase):
    """What was read of a stream already, then the stream (a zip's member cannot always go back)."""

    def __init__(self, head, raw):
        self.head, self.raw = head, raw

    def readable(self):
        return True

    def readinto(self, b):
        got, self.head = (self.head[:len(b)], self.head[len(b):]) if self.head else (self.raw.read(len(b)), b"")
        b[:len(got)] = got
        return len(got)


def day_styles(z):
    """Which cell styles of a workbook are dates: Excel keeps a date as a number."""
    try:
        root = ET.fromstring(z.read("xl/styles.xml"))
    except KeyError:
        return set()
    own = {int(n.get("numFmtId")): re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", n.get("formatCode") or "") for n in root.iter(NS + "numFmt")}
    xfs = root.find(NS + "cellXfs")
    out = set()
    for i, xf in enumerate(xfs if xfs is not None else []):
        n = int(xf.get("numFmtId") or 0)
        if 14 <= n <= 17 or n == 22 or re.search(r"y|d", own.get(n, ""), re.I):
            out.add(i)
    return out


def text_in(e):
    """The text of a string element; the phonetic help of Japanese ones is none of it."""
    return "".join(t.text or "" for r in ([e] + e.findall(NS + "r")) for t in r.findall(NS + "t"))


def xlsx_rows(z, sheet):
    book = ET.fromstring(z.read("xl/workbook.xml"))
    rid = next(s.get(REL) for s in book.iter(NS + "sheet") if s.get("name") == sheet)
    pr = book.find(NS + "workbookPr")
    epoch = dt.datetime(1904, 1, 1) if pr is not None and pr.get("date1904") in ("1", "true") else dt.datetime(1899, 12, 30)
    target = next(r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")) if r.get("Id") == rid)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        with z.open("xl/sharedStrings.xml") as f:
            for _ev, e in ET.iterparse(f):
                if e.tag == NS + "si":
                    shared.append(text_in(e))
                    e.clear()
    days, n = day_styles(z), 0
    with z.open(target.lstrip("/") if target.startswith("/") else "xl/" + target) as f:
        root = None
        for ev, e in ET.iterparse(f, ("start", "end")):
            if root is None:
                root = e
            if ev != "end" or e.tag != NS + "row":
                continue
            n = int(e.get("r") or n + 1)
            cells, at = [], -1
            for c in e.findall(NS + "c"):
                ref = re.match(r"[A-Z]+", c.get("r") or "")
                at = at + 1
                if ref:
                    at = 0
                    for ch in ref.group():
                        at = at * 26 + ord(ch) - 64
                    at -= 1
                if at >= MOST:
                    break
                v, t = c.findtext(NS + "v"), c.get("t")
                if t == "s":
                    v = shared[int(v)] if v else None
                elif t == "inlineStr":
                    v = text_in(c.find(NS + "is")) if c.find(NS + "is") is not None else None
                elif v is not None and t == "b":
                    v = "TRUE" if v == "1" else "FALSE"
                elif v is not None and t in (None, "n"):
                    x = float(v)
                    if int(c.get("s") or 0) in days and 0 < x < 2958466:
                        d = epoch + dt.timedelta(days=x)
                        v = d.strftime("%Y-%m-%d") if x == int(x) else d.strftime("%Y-%m-%d %H:%M")
                    else:
                        v = int(x) if x == int(x) and abs(x) < 1e15 else x
                elif v is not None and t == "str":
                    v = value(v)
                cells += [None] * (at - len(cells)) + [(v.strip() or None) if isinstance(v, str) else v]
            yield n, cells
            e.clear()
            root.clear()


def rows_of(path, sheet, said=None):
    low = path.lower()
    if low.endswith(".xlsx"):
        with zipfile.ZipFile(path) as z:
            yield from xlsx_rows(z, sheet)
    elif low.endswith(".zip"):
        with zipfile.ZipFile(path) as z, z.open(sheet) as f:
            yield from csv_rows(f, said)
    else:
        with open(path, "rb") as f:
            yield from csv_rows(f, said)


def header_of(first):
    """The row with the names of the columns: the first that is filled as far as the table goes, with words (or years) that differ. 0: none."""
    if not first:
        return 0
    full = max(sum(v is not None for v in r) for _n, r in first)
    for n, r in first:
        got = [v for v in r if v is not None]
        words = [v for v in got if isinstance(v, str) or (isinstance(v, int) and 1800 <= v <= 2100)]
        if len(got) >= max(0.6 * full, 1) and len(words) >= 0.9 * len(got) and any(isinstance(v, str) for v in got) and len({str(v) for v in got}) >= 0.8 * len(got):
            return n
    return 0


def build(path, sheet, out):
    said = {"sep": "", "decimal": "."}
    rows = iter(rows_of(path, sheet, said))
    first = list(itertools.islice(rows, 400))
    wide = max([len(r) for _n, r in first] or [0]) or 1
    tmp = f"{out}.{os.getpid()}.{threading.get_ident()}"
    db = sqlite3.connect(tmp)
    try:
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("PRAGMA synchronous=OFF")
        db.execute(f"CREATE TABLE t (n INTEGER PRIMARY KEY, {', '.join(f'c{i}' for i in range(wide))})")
        db.executemany(f"INSERT OR REPLACE INTO t VALUES ({','.join('?' * (wide + 1))})",
                       ((n, *(r[:wide] + [None] * (wide - len(r)))) for n, r in itertools.chain(first, rows) if any(v is not None for v in r)))
        db.execute("CREATE TABLE meta (head INTEGER, wide INTEGER, sep TEXT, decimal TEXT)")
        db.execute("INSERT INTO meta VALUES (?, ?, ?, ?)", (header_of(first[:60]), wide, said["sep"], said["decimal"]))
        db.commit()
    except BaseException:
        db.close()
        os.unlink(tmp)
        raise
    db.close()
    os.replace(tmp, out)


# --------------------------------------------------------------------- looking --
def show(v):
    """A value as it stands in a cell."""
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.0f}" if v == int(v) and abs(v) < 1e15 else f"{v:.6g}"
    return str(v)


class Table:
    """One sheet. `find` and the filters hold for everything that is asked: rows, numbers, charts."""

    def __init__(self, path, sheet="", head=None):
        os.makedirs(CACHE, mode=0o700, exist_ok=True)
        st = os.stat(path)
        # 3|: the copy knows the decimal sign; older ones read 1,381 as 1381 and go
        self.file = os.path.join(CACHE, hashlib.sha1(f"3|{os.path.realpath(path)}|{sheet}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:20] + ".db")
        with lock:  # two clicks: not twice
            if not os.path.exists(self.file):
                clean()
                build(path, sheet, self.file)
        os.utime(self.file)
        self.db = sqlite3.connect(self.file, check_same_thread=False)
        self.use = threading.Lock()
        self.guess, self.wide, self.sep, self.decimal = self.db.execute("SELECT head, wide, sep, decimal FROM meta").fetchone()
        self.find, self.only, self.sort, self.down = "", {}, None, False
        self.set_head(self.guess if head is None else head)

    def ask(self, sql, args=()):
        with self.use:
            return self.db.execute(sql, args).fetchall()

    def set_head(self, n):
        """The row with the column names; what is above it is not part of the table."""
        self.head = n
        row = self.ask("SELECT * FROM t WHERE n = ?", (n,))
        names = [" ".join(show(v).split()) for v in row[0][1:]] if row else [""] * self.wide
        self.names = [x or letters(i) for i, x in enumerate(names)]
        self.total = self.ask("SELECT count(*) FROM t WHERE n > ?", (n,))[0][0]
        self.above = [" ".join(show(v) for v in r[1:] if v is not None) for r in self.ask("SELECT * FROM t WHERE n < ? ORDER BY n LIMIT 30", (n,))]

    def where(self, find=None):
        sql, args = ["n > ?"], [self.head]
        for word in (self.find if find is None else find).split():
            sql.append("(" + " OR ".join(f"c{i} LIKE ? ESCAPE '\\'" for i in range(self.wide)) + ")")
            args += ["%" + re.sub(r"([%_\\])", r"\\\1", word) + "%"] * self.wide
        for c, v in self.only.items():
            sql.append(f"c{c} IS ?")
            args.append(v)
        return " AND ".join(sql), args

    def count(self):
        w, a = self.where()
        return self.ask(f"SELECT count(*) FROM t WHERE {w}", a)[0][0]

    def rows(self, at, n=200):
        """[(line, v, v, …)]; empty cells are last, whichever way it is sorted."""
        w, a = self.where()
        by = f"c{self.sort} IS NULL, typeof(c{self.sort}) = 'text', c{self.sort} {'DESC' if self.down else ''}, n" if self.sort is not None else "n"
        return self.ask(f"SELECT * FROM t WHERE {w} ORDER BY {by} LIMIT ? OFFSET ?", (*a, n, at))

    def column(self, c):
        """What a column holds: {n, empty, kinds, numbers: how many, min, max, mean, median, top: [(value, n)], bins: [(from, to, n)],
        days: (the first, the last) where its text is dates (2024-05-31, 31.05.2024)}."""
        w, a = self.where()
        col = f"c{c}"
        n, kinds = self.ask(f"SELECT count({col}), count(DISTINCT {col}) FROM t WHERE {w}", a)[0]
        out = {"n": n, "empty": self.count() - n, "kinds": kinds, "numbers": 0, "bins": [],
               "top": self.ask(f"SELECT {col}, count(*) k FROM t WHERE {w} AND {col} IS NOT NULL GROUP BY {col} ORDER BY k DESC, {col} LIMIT 12", a)}
        days = [v for v, _k in out["top"] if isinstance(v, str) and re.match(r"\d{4}-\d\d-\d\d|\d\d?\.\d\d?\.\d{4}", v)]
        if out["top"] and len(days) == len(out["top"]):
            iso = f"CASE WHEN {col} LIKE '__.__.____%' THEN substr({col}, 7, 4) || '-' || substr({col}, 4, 2) || '-' || substr({col}, 1, 2) ELSE {col} END"
            out["days"] = self.ask(f"SELECT min({iso}), max({iso}) FROM t WHERE {w} AND typeof({col}) = 'text'", a)[0]
        xs = sorted(x for x, in self.ask(f"SELECT {col} FROM t WHERE {w} AND typeof({col}) IN ('integer', 'real')", a))
        if xs and len(xs) >= 0.5 * n:
            k = len(xs)
            out.update(numbers=k, min=xs[0], max=xs[-1], mean=sum(xs) / k, median=(xs[(k - 1) // 2] + xs[k // 2]) / 2, bins=bins(xs))
        return out

    def pairs(self, x, y, most=4000):
        """The rows where both columns are numbers: [(x, y, line)]."""
        w, a = self.where()
        num = "typeof({}) IN ('integer', 'real')"
        return self.ask(f"SELECT c{x}, c{y}, n FROM t WHERE {w} AND {num.format(f'c{x}')} AND {num.format(f'c{y}')} ORDER BY n LIMIT ?", (*a, most))

    def groups(self, by, y, most=24):
        """The mean of a column per value of another: [(value, mean, n)], the biggest first."""
        w, a = self.where()
        return self.ask(f"SELECT c{by}, avg(c{y}) m, count(*) FROM t WHERE {w} AND c{by} IS NOT NULL AND typeof(c{y}) IN ('integer', 'real') GROUP BY c{by} ORDER BY m DESC LIMIT ?", (*a, most))

    def numeric(self):
        """The columns that are mostly numbers."""
        w, a = self.where("")
        sums = ", ".join(f"sum(typeof(c{i}) IN ('integer', 'real')), count(c{i})" for i in range(self.wide))
        got = self.ask(f"SELECT {sums} FROM (SELECT * FROM t WHERE {w} LIMIT 3000)", a)[0] if self.wide <= 900 else [0] * (2 * self.wide)
        return [i for i in range(self.wide) if got[2 * i] and got[2 * i] >= 0.5 * got[2 * i + 1]]

    def years(self, row):
        """A row whose columns are years, as a line: [(year, value)]; [] where there are none."""
        out = [(int(m.group(1)), v) for name, v in zip(self.names, row[1:]) if (m := re.match(r"(1[89]\d\d|20\d\d)(?:\.0)?(?:\s*\[YR\d{4}\])?$", name)) and isinstance(v, (int, float))]
        return sorted(out) if len(out) >= 4 else []


def bins(xs, most=20):
    """Equal steps between round numbers: [(from, to, n)]."""
    lo, hi = xs[0], xs[-1]
    if lo == hi:
        return [(lo, hi, len(xs))]
    import math
    k = min(most, max(5, round(math.sqrt(len(xs)))))
    raw = (hi - lo) / k
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw * 0.999)
    start = math.floor(lo / step)
    got = {}
    for x in xs:
        b = math.floor(x / step + 1e-9)
        got[b] = got.get(b, 0) + 1
    return [(b * step, (b + 1) * step, got.get(b, 0)) for b in range(start, max(got) + 1)]


def fit(pts):
    """The straight line through points and how closely they lie along it: (slope, intercept, r), or None."""
    n = len(pts)
    if n < 3:
        return None
    mx, my = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    sxx, syy, sxy = sum((p[0] - mx) ** 2 for p in pts), sum((p[1] - my) ** 2 for p in pts), sum((p[0] - mx) * (p[1] - my) for p in pts)
    if not sxx or not syy:
        return None
    return sxy / sxx, my - sxy / sxx * mx, sxy / (sxx * syy) ** 0.5


def letters(i):
    """Excel's name of a column: A, B, … AA."""
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def clean(most=600_000_000):
    """The oldest copies go when they take too much room."""
    files = sorted((os.path.join(CACHE, f) for f in os.listdir(CACHE)), key=os.path.getmtime, reverse=True)
    size = 0
    for f in files:
        size += os.path.getsize(f)
        if size > most:
            os.unlink(f)
