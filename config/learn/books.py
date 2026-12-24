"""books: your school books in learn — digi4school (signed in with your account) and books on other websites.

Pages are fetched when you open them and kept in ~/.cache/learn/books (SVG with its images inside, and a PNG
for the window and for Claude). Your marks live in ~/doc/learn/books/<book>.json:
  "para":   digi4school's own per-page data, as its viewer keeps it (drawings `<id>pg<n>`, notes `<id>pg<n>notes`,
            text boxes `<id>pg<n>text`, stamps `<id>pg<n>stamps`, bookmarks `<id>d4sbookmarks`), each {val, t, dirty}.
            learn book sync swaps it with digi4school: the newer side wins per page and kind, so a drawing made in the
            browser shows here and one made here shows in the browser.
  Claude's marks (boxes, circles, arrows, labels) become digi4school marks too, tagged "by": "claude", so they show
            in the browser and can still be hidden or removed together. ("claude" holds older ones until converted.)
  A book can be released to the browser (only one place can have it open): learn then works from the pages kept
            here and queues marks until it is resumed.
The login (email, password) is kept encrypted with your age key (~/.config/sops/age/keys.txt), so nothing asks
again; learn book login sets it."""

import base64
import contextlib
import fcntl
import getpass
import glob
import hashlib
import html
import http.cookiejar
import json
import math
import os
import re
import shutil
import subprocess
import textwrap
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import keep  # noqa: E402
import learn as L  # noqa: E402
from ui import dim, die  # noqa: E402

D4S = "https://digi4school.at"
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"
CACHE = os.path.expanduser("~/.cache/learn/books")
CRED = os.path.expanduser("~/.config/learn/digi4school.age")
JAR = os.path.join(CACHE, "cookies.txt")
BOOKS = os.path.join(L.ROOT, "books")


def beside(path, ext=""):
    """A temporary name next to a file, of this process and thread alone: the window asks for the same page twice at times."""
    return f"{path}.{os.getpid()}-{threading.get_ident()}.tmp{ext}"


# ---------------------------------------------------------------- login --
def save_login(email, password):
    keep.seal(CRED, f"{email}\n{password}\n", "digi4school")


def load_login():
    email, password = (keep.unseal(CRED, "digi4school", "learn book login").split("\n") + ["", ""])[:2]
    return email, password


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Web:
    """A browser-like session: cookies kept on disk (0600), a normal User-Agent."""

    def __init__(self):
        os.makedirs(CACHE, exist_ok=True)
        self.jar = http.cookiejar.MozillaCookieJar(JAR)
        if os.path.exists(JAR):
            try:
                self.jar.load(ignore_discard=True, ignore_expires=True)
            except (OSError, http.cookiejar.LoadError):
                pass
        cp = urllib.request.HTTPCookieProcessor(self.jar)
        self.op = urllib.request.build_opener(cp)
        self.op_noredir = urllib.request.build_opener(cp, NoRedirect)

    def save(self):
        self.jar.save(ignore_discard=True, ignore_expires=True)
        os.chmod(JAR, 0o600)

    def req(self, url, data=None, headers=None, follow=True, raw=False):
        body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
        h = {"User-Agent": UA, "Accept-Language": "de-AT,de;q=0.9,en;q=0.5"}
        if isinstance(data, dict):
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        h.update(headers or {})
        r = urllib.request.Request(url, data=body, headers=h)
        try:
            resp = (self.op if follow else self.op_noredir).open(r, timeout=60)
        except urllib.error.HTTPError as e:
            if not follow and e.code in (301, 302, 303, 307):
                self.save()
                return e.code, e.headers.get("Location", ""), b""
            return e.code, e.geturl(), e.read()
        out = resp.read()
        self.save()
        return resp.status, resp.geturl(), out if raw else out


def text(b):
    return b.decode("utf-8", "replace") if isinstance(b, bytes) else b


def login(web=None):
    web = web or Web()
    email, password = load_login()
    st, _u, out = web.req(f"{D4S}/br/xhr/v2/login", {"email": email, "password": password, "indefinite": 1},
                          {"Origin": D4S, "Referer": D4S + "/login"})
    if st != 200 or not any(c.name == "digi4s" for c in web.jar):
        die(f"digi4school refused the login ({st}: {text(out).strip()[:120]}); learn book login sets it again")
    return web


def login_cmd():
    if not sys.stdin.isatty():  # from the window or Claude's prompt: ask in a terminal of its own
        p = subprocess.run(["kitty", "--class", "hub.learn.term", "--title", "digi4school login", "sh", "-c",
                            'learn book login; echo; printf "Enter closes this window. "; read -r _'])
        return p.returncode
    email = input("digi4school email: ").strip()
    password = getpass.getpass("password (kept encrypted with your age key): ")
    save_login(email, password)
    web = Web()
    web.jar.clear()
    login(web)
    books = shelf(web)
    print(f"signed in: {len(books)} books on your shelf. learn book list shows them")


# ---------------------------------------------------------------- shelf --
def synch(web=None, again=True):
    """What the digi4school app loads on start (br/xhr/v2/synch): {books, classes, user, tokens}."""
    web = web or Web()
    st, _url, out = web.req(f"{D4S}/br/xhr/v2/synch", headers={"Referer": D4S + "/overview", "Accept": "application/json"})
    try:
        data = json.loads(text(out)) if st == 200 else None
    except ValueError:
        data = None
    if (not data or "books" not in data) and again:
        login(web)
        return synch(web, False)
    if not data or "books" not in data:
        die(f"digi4school did not hand over the book list ({st})")
    return data


def shelf(web=None):
    """Your digi4school shelf: [{code, title, ...}] as the app gets it."""
    return synch(web)["books"]



# ----------------------------------------------------------------- open --
def form_of(page, base):
    m = re.search(r"<form\b([^>]*)>(.*?)</form>", page, re.S | re.I)
    if not m:
        return None, None
    act = re.search(r"""action=["']([^"']*)["']""", m.group(1))
    fields = {}
    for inp in re.finditer(r"<input\b([^>]*)>", m.group(2), re.I):
        a = inp.group(1)
        n = re.search(r"""name=["']([^"']*)["']""", a)
        v = re.search(r"""value=["']([^"']*)["']""", a)
        if n:
            fields[html.unescape(n.group(1))] = html.unescape(v.group(1)) if v else ""
    return urllib.parse.urljoin(base, html.unescape(act.group(1)) if act else base), fields


def launch(web, code, again=True):
    """The LTI steps from the shelf to the book (digi4school -> kat -> a.digi4school.at): (url, html) of the viewer,
    or of the book's folder page when it has parts (the book, a workbook, audio)."""
    st, url, out = web.req(f"{D4S}/ebook/{code}", headers={"Referer": f"{D4S}/overview"})
    page = text(out)
    for _ in range(3):
        action, fields = form_of(page, url)
        if not action:
            break
        st, loc, out = web.req(action, fields, {"Origin": D4S, "Referer": url}, follow=False)
        if st in (301, 302, 303, 307):
            if re.match(r"https?://digi4school\.at/err", loc):
                die(f"digi4school will not open this book ({loc})")
            loc = urllib.parse.urljoin(action, loc)
            st, url, out = web.req(loc, headers={"Referer": action})
        else:
            url = action
        page = text(out)
    if "IDRViewer" in page or 'id="content"' in page:
        return url, page
    if again:
        login(web)
        return launch(web, code, False)
    die("could not open the book (digi4school's sign-in steps changed?)")


def parts_of(page):
    """A book's folder page: its parts [(dir, title)] and audio [(href, title, folder)]."""
    parts, audio, folder = [], [], {}
    for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', page, re.S):
        attrs, inner = m.group(1), m.group(2)
        t = re.search(r"<h1[^>]*>(.*?)</h1>", inner, re.S)
        title = html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else ""
        href = re.search(r'href="([^"]*)"', attrs)
        href = href.group(1) if href else ""
        if 'class="directory"' in attrs:
            i = re.search(r'id="([^"]*)"', attrs)
            folder[i.group(1) if i else ""] = title
        elif re.match(r"[\w-]+/index\.html$", href):
            parts.append((href.split("/")[0], title))
        elif re.search(r"\.(mp3|m4a|ogg|wav)$", href, re.I):
            c = re.search(r'class="sub ([^"]*)"', attrs)
            audio.append({"href": href, "title": title, "folder": folder.get(c.group(1) if c else "", "")})
    return parts, audio


def viewer_info(url, page):
    """Pages, sizes, labels and the para id, from a viewer's HTML."""
    meta = dict((m.group(1), html.unescape(m.group(2))) for m in re.finditer(r'<meta\s+name="([^"]+)"\s+content="([^"]*)"', page))
    n = re.search(r"IDRViewer\.makeNavBar\((\d+)", page)
    bounds = re.search(r"var bounds = (\[\[.*?\]\]);", page, re.S)
    sizes = json.loads(bounds.group(1)) if bounds else []
    common = max(set(map(tuple, sizes)), key=sizes.count) if sizes else (844, 1125)
    base = url.rsplit("/", 1)[0] + "/"
    m = re.search(r"/ebook/([^/]+)/", base)
    para_id = (m.group(1) if m else "") + (f"_{meta['resource_id']}" if meta.get("resource_id") else "")
    return {"base": base, "pages": int(n.group(1)) if n else len(sizes), "size": list(common),
            "sizes": {str(i + 1): s for i, s in enumerate(sizes) if tuple(s) != common},
            "labels": [x.strip() for x in meta["pageLabels"].split(",")] if meta.get("pageLabels") else [],
            "para_id": para_id}


# ---------------------------------------------------------------- books --
SUBJECT_WORDS = [("mathematik", "mathe"), ("big bang", "physik"), ("physik", "physik"), ("el-mo", "chemie"),
                 ("chemie", "chemie"), ("biologie", "biologie"), ("best shots", "englisch"), ("english", "englisch"),
                 ("nouvelles", "französisch"), ("français", "französisch"), ("zeilenrand", "deutsch"),
                 ("deutsch", "deutsch"), ("durchblick", "geografie"), ("geografie", "geografie"),
                 ("zeitgemäß", "geschichte"), ("geschichte", "geschichte"), ("latein", "latein"), ("lingua", "latein"),
                 ("psychologie", "psychologie"), ("philosophie", "psychologie"), ("leben - glauben", "religion"), ("religion", "religion"),
                 ("musik", "musik"), ("wirtschaft", "wirtschaft")]


def short_key(title):
    """A short name for a book: its words up to the first one with a digit (the year), at most five."""
    words = re.sub(r"\+ ?E-Book.*|\(.*?\)|'s\b", "", title).replace("/", " ").replace(".", " ").split()
    out = []
    for w in words:
        if w in ("-", "–", "+") or w.lower().strip(",") in ("ahs", "rg", "kompetent", "schülerbuch", "und", "e-book"):
            continue
        out.append(w)
        if re.search(r"\d", w) or len(out) >= 5:
            break
    return L.slug(" ".join(out))[:40].strip("-")


def guess_subject(title):
    t = title.lower()
    return next((s for w, s in SUBJECT_WORDS if w in t), "")


def registry():
    try:
        with open(os.path.join(BOOKS, "books.json"), encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {}
    except ValueError:
        set_aside(os.path.join(BOOKS, "books.json"))
        return {}


def set_aside(path):
    """A file of yours that cannot be read is kept beside: the next change would write over it."""
    to = f"{path}.broken-{int(time.time())}"
    with contextlib.suppress(OSError):
        os.replace(path, to)
        print(f"learn: {path} cannot be read; it is kept as {os.path.basename(to)}", file=sys.stderr)


def save_registry(reg):
    os.makedirs(BOOKS, exist_ok=True)
    tmp = beside(os.path.join(BOOKS, ".books.json"))
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(BOOKS, "books.json"))


def refresh(web=None):
    """The shelf into the registry: new books added, the rest kept (pages, subject, what you set)."""
    reg = registry()
    known = {b.get("code") for b in reg.values() if not b.get("part")}
    for b in shelf(web):
        if b["code"] in known:
            continue
        key = short_key(b["title"])
        while key in reg:
            key += "-2"
        reg[key] = {"kind": "d4s", "title": b["title"], "code": b["code"], "id": b["id"], "publisher": b.get("publisher", ""),
                    "year": "20" + b["code"][:2] if b["code"][:2].isdigit() else "", "subject": guess_subject(b["title"])}
    save_registry(reg)
    return reg


def find_book(name):
    reg = registry() or refresh()
    if name in reg:
        return name, reg[name]
    hits = [k for k, b in reg.items() if L.plain(name) in L.plain(k) or L.plain(name) in L.plain(b.get("title", ""))]
    if len(hits) > 1:  # the newest school year wins a tie (mathematik verstehen 7 over 6)
        newest = max(reg[k].get("year", "") for k in hits)
        hits = [k for k in hits if reg[k].get("year", "") == newest] if len({reg[k].get("year") for k in hits}) > 1 else hits
    if len(hits) == 1:
        return hits[0], reg[hits[0]]
    die(f"which book? {' '.join(hits) if hits else 'learn book list shows them'}")


def online(b, what="that"):
    """A released book is the browser's: learn does not reach digi4school for it (it would take the book back)."""
    if b.get("released"):
        die(f"{b.get('title', 'the book')} is released to the browser, so {what} waits: resume it (learn book resume, "
            "or Resume in the window) when you are done there")


def ensure_open(key, web=None, force=False):
    """The book's pages known (count, sizes, labels, base URL); a book with parts becomes one entry per part."""
    reg = registry()
    b = reg[key]
    if b.get("kind") != "d4s" or (b.get("base") and not force):
        return b
    online(b, "opening it")
    web = web or Web()
    code = b["code"] if not b.get("part") else reg[b["parent"]]["code"]
    url, page = launch(web, code)
    if "IDRViewer" in page:
        b.update(viewer_info(url, page))
    else:
        parts, audio = parts_of(page)
        root = url.rsplit("/", 1)[0] + "/"
        if not parts:
            die("this book has no pages to show (only extra material)")
        if b.get("part"):
            sub = b["part"]
        else:
            sub = parts[0][0]
            b["audio"] = [dict(a, href=urllib.parse.urljoin(root, a["href"])) for a in audio]
            for d, t in parts[1:]:
                k = f"{key}-{short_key(t) or d}"
                if not any(x.get("part") == d and x.get("parent") == key for x in reg.values()):
                    reg[k] = {"kind": "d4s", "title": t, "parent": key, "part": d, "subject": b.get("subject", ""),
                              "year": b.get("year", ""), "id": b.get("id")}
        st, vurl, out = web.req(f"{root}{sub}/index.html", headers={"Referer": root})
        b.update(viewer_info(vurl, text(out)))
    now = registry()  # again: opening took seconds, and meanwhile a book may have been released, or renamed
    for k, x in reg.items():
        now.setdefault(k, x)
    now[key] = {**b, **{k: now[key][k] for k in ("released", "subject", "title", "offset") if k in now[key]}}
    save_registry(now)
    return now[key]


def label_to_index(b, label):
    """The page as printed in the book (what your teacher says) -> the viewer's page number; #12 is the 12th page."""
    label = str(label).strip()
    if label.startswith("#") and label[1:].isdigit():
        return int(label[1:])
    if b.get("labels") and label in b["labels"]:
        return b["labels"].index(label) + 1
    if re.match(r"U\d+$", label) and not b.get("labels"):
        return int(label[1:])
    if label.isdigit():
        return min(max(int(label) + int(b.get("offset") or 0), 1), b.get("pages") or 10 ** 6)
    die(f"no page '{label}' in {b.get('title', 'the book')} (#12 means the 12th page of the file)")


def pages_of(b, label):
    """"43", "#12", "43-45" or "#12-#14" -> the viewer's page numbers."""
    label = str(label).strip().replace("–", "-")
    m = None if label in (b.get("labels") or []) else re.fullmatch(r"(#?[^#-]+)-(#?[^#-]+)", label)
    if not m:
        return [label_to_index(b, label)]
    return list(range(label_to_index(b, m.group(1).strip()), label_to_index(b, m.group(2).strip()) + 1))


def span_label(b, pages):
    """The printed numbers of some pages in a row: "72" or "72–73"."""
    return index_to_label(b, pages[0]) + (f"–{index_to_label(b, pages[-1])}" if len(pages) > 1 else "")


def index_to_label(b, n):
    if b.get("labels") and 0 < n <= len(b["labels"]):
        return b["labels"][n - 1]
    p = n - int(b.get("offset") or 0)
    return str(p) if p >= 1 else f"U{n}"


def page_size(b, n):
    return (b.get("sizes") or {}).get(str(n)) or b.get("size") or [844, 1125]


# ---------------------------------------------------------------- pages --
def book_dir(key):
    d = os.path.join(CACHE, key)
    os.makedirs(d, exist_ok=True)
    return d


def svg_url(web, key, b, n):
    """Where page n's SVG is: <n>.svg or <n>/<n>.svg, depending on the book. The first time, the page's HTML says
    (its <object data=...>); the answer is kept as the book's layout."""
    if b.get("layout") == "dir":
        return f"{b['base']}{n}/{n}.svg"
    if b.get("layout") == "flat":
        return f"{b['base']}{n}.svg"
    st, _u, out = web.req(f"{b['base']}{n}.html", headers={"Referer": b["base"]})
    m = re.search(r'<object[^>]*data="([^"]+\.svg)"', text(out)) if st == 200 else None
    if not m:
        return f"{b['base']}{n}.svg"
    layout = "dir" if "/" in m.group(1) else "flat"
    reg = registry()
    b["layout"] = layout
    reg.setdefault(key, b)["layout"] = layout
    save_registry(reg)
    return urllib.parse.urljoin(f"{b['base']}{n}.html", m.group(1))


def fetch_page(key, n, web=None):
    """The page as an SVG with its images inside (cached), then a PNG at twice the size: (svg, png)."""
    b = ensure_open(key, web)
    if not 1 <= n <= (b.get("pages") or 0):
        die(f"{key} has pages 1–{b.get('pages')}")
    svg = os.path.join(book_dir(key), f"{n}.svg")
    png = os.path.join(book_dir(key), f"{n}.png")
    if not os.path.exists(svg):
        online(b, f"page {index_to_label(b, n)} (not kept here)")
        web = web or Web()
        url = svg_url(web, key, b, n)
        st, _u, out = web.req(url, headers={"Referer": b["base"]})
        if st != 200 or b"<svg" not in out[:2000]:
            b = ensure_open(key, web, force=True)  # the book's session ran out (its sign-in form comes back, also with 200): open it again
            url = svg_url(web, key, b, n)
            st, _u, out = web.req(url, headers={"Referer": b["base"]})
        if st != 200 or b"<svg" not in out[:2000]:
            die(f"could not load page {n} ({st})")
        body = text(out)

        def inline(m):
            href = html.unescape(m.group(2))
            if href.startswith(("#", "data:")):
                return m.group(0)
            for _ in range(2):
                ist, _iu, data = web.req(urllib.parse.urljoin(url, href), headers={"Referer": b["base"]})
                if ist == 200 and not data[:200].lstrip().lower().startswith((b"<!doctype html", b"<html", b"<form")):
                    break
            else:
                if ist not in (404, 410):  # kept, the page would lack its picture for ever
                    die(f"a picture of page {n} could not be loaded ({ist}): try again")
                return m.group(0)
            mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg" if data[:2] == b"\xff\xd8" else "image/svg+xml"
            return f'{m.group(1)}"data:{mime};base64,{base64.b64encode(data).decode()}"'

        body = re.sub(r'(<image\b[^>]*?(?:xlink:)?href=)"([^"]*)"', inline, body)
        tmp = beside(svg)
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(body)
        os.replace(tmp, svg)
    if not os.path.exists(png):
        # one drawing at a time: magick hands SVGs to inkscape, and inkscapes started side by side fail
        with open(os.path.join(CACHE, ".draw.lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not os.path.exists(png):  # drawn meanwhile by whoever had it
                tmp = beside(png, ".png")  # magick goes by the ending
                p = subprocess.run(["magick", "-density", "192", svg, "-background", "white", "-flatten", tmp],
                                   capture_output=True, text=True)
                if p.returncode != 0:
                    die("could not draw the page: " + p.stderr.strip()[:200])
                os.replace(tmp, png)
    return svg, png


def fetch_many(web, jobs, threads=6):
    """[(url, referer, path)] fetched side by side, each only once (thumbnails, covers)."""
    from concurrent.futures import ThreadPoolExecutor

    def one(job):
        url, ref, path = job
        if os.path.exists(path):
            return path
        st, _u, data = web.req(url, headers={"Referer": ref})
        if st == 200 and (data[:2] == b"\xff\xd8" or data[:4] == b"\x89PNG"):
            with open(beside(path), "wb") as f:
                f.write(data)
            os.replace(beside(path), path)
            return path
        return None

    with ThreadPoolExecutor(threads) as ex:
        return list(ex.map(one, jobs))


def covers(web=None):
    """Each book's cover (digi4school's thumbnail) in the cache: {key: path}."""
    web = web or Web()
    reg = registry()
    jobs, keys = [], []
    for k, b in reg.items():
        if b.get("kind") != "d4s":
            continue
        path = os.path.join(book_dir(k), "cover.jpg")
        url = f"{b['base']}thumbnails/1.jpg" if b.get("part") and b.get("base") else f"https://a.digi4school.at/thumb/{b.get('id')}"
        jobs.append((url, "https://digi4school.at/", path))
        keys.append(k)
    got = fetch_many(web, jobs)
    return {k: p for k, p in zip(keys, got) if p}


def thumbs(key, first, last, web=None):
    """Page thumbnails first..last (the viewer's own small JPEGs): [{n, label, path}]."""
    b = ensure_open(key, web)
    web = web or Web()
    first, last = max(1, first), min(b.get("pages") or 1, last)
    if b.get("released"):  # only what is kept here
        out = []
        for n in range(first, last + 1):
            pth = os.path.join(book_dir(key), f"t{n}.jpg")
            out.append({"n": n, "label": index_to_label(b, n), "path": pth if os.path.exists(pth) else None})
        return out
    jobs = [(f"{b['base']}thumbnails/{n}.jpg", b["base"], os.path.join(book_dir(key), f"t{n}.jpg")) for n in range(first, last + 1)]
    got = fetch_many(web, jobs)
    if not any(got) and jobs:  # the session ran out
        b = ensure_open(key, web, force=True)
        got = fetch_many(web, jobs)
    return [{"n": n, "label": index_to_label(b, n), "path": p} for n, p in zip(range(first, last + 1), got)]


def toc(key, web=None):
    """The book's table of contents (the viewer's bookmarks.js), cached: [{title, n, label, depth}]."""
    b = ensure_open(key, web)
    path = os.path.join(book_dir(key), "toc.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return [{**x, "label": index_to_label(b, x["n"]) if x["n"] else ""} for x in json.load(f)]
    if b.get("released"):
        return []
    web = web or Web()
    st, _u, out = web.req(f"{b['base']}bookmarks/bookmarks.js", headers={"Referer": b["base"]})
    m = re.search(r"=\s*(\[.*\])\s*;?\s*$", text(out), re.S) if st == 200 else None
    items = []

    def walk(nodes, depth):
        for x in nodes:
            n = int(x.get("page") or 0)
            items.append({"title": x.get("title", "").replace(" ? ", " – "), "n": n, "label": index_to_label(b, n) if n else "",
                          "depth": depth})
            walk(x.get("children") or [], depth + 1)

    try:
        walk(json.loads(m.group(1)) if m else [], 0)
    except ValueError:
        pass
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False)
    return items


def marked_pages(key, b):
    """Pages with marks of yours or Claude's: {n: "mine"|"claude"|"both"}."""
    m = load_marks(key)
    out = {}
    for name, v in m["para"].items():
        mm = re.match(re.escape(str(b.get("para_id"))) + r"pg(\d+)", name)
        if not mm or v.get("val") in (None, "", "[]"):
            continue
        try:
            items = json.loads(v["val"])
        except ValueError:
            continue
        n = int(mm.group(1))
        for x in items:
            who = "claude" if isinstance(x, dict) and x.get("by") == "claude" else "mine"
            out[n] = who if out.get(n) in (None, who) else "both"
    for n, items in m["claude"].items():
        if items:
            out[int(n)] = "both" if out.get(int(n)) == "mine" else "claude"
    return out


# ---------------------------------------------------------------- marks --
KINDS = ("", "notes", "text", "stamps")  # para name suffixes: drawing, notes, text boxes, stamps


def marks_path(key):
    return os.path.join(BOOKS, f"{key}.json")


def load_marks(key):
    try:
        with open(marks_path(key), encoding="utf-8") as f:
            m = json.load(f)
    except OSError:
        m = {}
    except ValueError:
        set_aside(marks_path(key))
        m = {}
    m.setdefault("para", {})
    m.setdefault("claude", {})
    return m


def save_marks(key, m):
    os.makedirs(BOOKS, exist_ok=True)
    tmp = beside(marks_path(key))
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    os.replace(tmp, marks_path(key))


@contextlib.contextmanager
def changing(key):
    """with changing(key) as m: a book's marks read, changed and written by one process at a time (the window marks
    while a sync runs). Nothing slow inside: no request to digi4school."""
    os.makedirs(BOOKS, exist_ok=True)
    with open(os.path.join(BOOKS, f".{key}.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        m = load_marks(key)
        yield m
        save_marks(key, m)


# digi4school's viewer reads text boxes, notes and stamps with patterns that expect the keys in this order
# (loadText: {"left":…,"top":…,"size":…,"color":…,"text":…}); anything else is silently not shown in the browser.
ORDER = {"text": ("left", "top", "size", "color", "text", "font-family"),
         "notes": ("left", "top", "open", "color", "tWidth", "tHeight", "text"),
         "stamps": ("left", "top", "size", "color", "stamp")}
D4S_COLORS = {"red": "#e32c00", "blue": "#3333ff", "green": "#058a1b", "orange": "#f39500"}


def in_order(kind, item):
    keys = ORDER.get(kind)
    if not keys:
        return item
    out = {k: item[k] for k in keys if k in item}
    out.update({k: v for k, v in item.items() if k not in out})
    return out


def claude_native(marks):
    """Claude's marks as digi4school's own: strokes for boxes, circles, lines and arrows, text boxes for labels.
    Each carries "by": "claude", so they can be hidden or removed together (the browser shows them as any other)."""
    sketch, texts = [], []

    def stroke(path, col, width=2.5, opacity=1.0):
        sketch.append({"type": "path", "fill": "none", "stroke": col, "path": path, "stroke-opacity": opacity,
                       "stroke-width": width, "stroke-linecap": "round", "stroke-linejoin": "round", "transform": [], "by": "claude"})

    for c in marks:
        col = D4S_COLORS.get(c.get("color"), D4S_COLORS["red"])
        try:
            x, y, w, h = (float(c.get(k) or 0) for k in ("x", "y", "w", "h"))
        except (TypeError, ValueError):
            continue
        kind = c.get("kind", "box")
        if kind == "box":
            x0, y0, x1, y1 = x - 2, y - 2, x + w + 2, y + h + 2
            stroke(f"M{x0:.1f},{y0:.1f}L{x1:.1f},{y0:.1f}L{x1:.1f},{y1:.1f}L{x0:.1f},{y1:.1f}L{x0:.1f},{y0:.1f}", col)
        elif kind == "circle":
            cx, cy, rx, ry = x + w / 2, y + h / 2, w / 2 + 4, h / 2 + 4
            pts = [(cx + rx * math.cos(2 * math.pi * i / 36), cy + ry * math.sin(2 * math.pi * i / 36)) for i in range(37)]
            stroke("M" + "L".join(f"{a:.1f},{b_:.1f}" for a, b_ in pts), col)
        elif kind == "underline":
            stroke(f"M{x:.1f},{y + h + 2:.1f}L{x + w:.1f},{y + h + 2:.1f}", col)
        elif kind == "highlight":
            stroke(f"M{x:.1f},{y + h / 2:.1f}L{x + w:.1f},{y + h / 2:.1f}", "#ffff00", max(h, 8), 0.4)
        elif kind == "arrow":
            x2, y2 = x + w, y + h
            a = math.atan2(y2 - y, x2 - x)
            heads = "".join(f"M{x2:.1f},{y2:.1f}L{x2 + 12 * math.cos(a + d):.1f},{y2 + 12 * math.sin(a + d):.1f}" for d in (2.6, -2.6))
            stroke(f"M{x:.1f},{y:.1f}L{x2:.1f},{y2:.1f}" + heads, col)
        if c.get("text"):
            tx, ty = (x, y) if kind == "note" else (x - 4, y - 18) if kind == "arrow" else (x + w + 6, y)
            r, g, b_ = (int(col[i:i + 2], 16) for i in (1, 3, 5))
            texts.append(in_order("text", {"left": f"{tx:.1f}px", "top": f"{ty:.1f}px", "size": "13px",
                                           "color": f"rgb({r}, {g}, {b_})", "text": enc(html.escape(str(c["text"]))),
                                           "font-family": "Arial", "by": "claude"}))
    return sketch, texts


def add_native(key, b, n, sketch, texts):
    """Append strokes and text boxes to a page's digi4school marks (to be synced); the marks as they are now."""
    with changing(key) as m:
        add_items(m, b, n, sketch, texts)
    return m


def add_items(m, b, n, sketch, texts):
    for kind, items in (("sketch", sketch), ("text", texts)):
        if not items:
            continue
        name = f"{b.get('para_id')}pg{n}{'' if kind == 'sketch' else kind}"
        prev = m["para"].get(name, {})
        try:
            cur = json.loads(prev.get("val") or "[]")
        except ValueError:
            cur = []
        m["para"][name] = {"val": json.dumps(cur + items, ensure_ascii=False, separators=(",", ":")), "t": time.time() * 1000,
                           "dirty": True, "server_t": prev.get("server_t", 0)}


def page_marks(key, b, n, m=None):
    """Everything on page n: {sketch, notes, text, stamps} in digi4school's own form (Claude's among them, "by": "claude")."""
    m = m or load_marks(key)
    if m["claude"].get(str(n)):  # Claude's marks from before they went to digi4school: there now
        with changing(key) as m:
            if m["claude"].get(str(n)):
                add_items(m, b, n, *claude_native(m["claude"].pop(str(n))))
    out = {}
    for k in KINDS:
        v = m["para"].get(f"{b.get('para_id')}pg{n}{k}")
        try:
            out[k or "sketch"] = json.loads(v["val"]) if v and v.get("val") else []
        except ValueError:
            out[k or "sketch"] = []
    for k in ("notes", "text"):  # their text is URL-encoded HTML
        for x in out[k]:
            x["plain"] = re.sub(r"<br\s*/?>|</div>", "\n", urllib.parse.unquote(x.get("text", "")))
            x["plain"] = html.unescape(re.sub(r"<[^>]+>", "", x["plain"])).strip()
    out["claude"] = []
    return out


def set_mark(key, n, kind, items):
    """Replace one kind of mark on a page (the window sends the whole list), to be synced."""
    b = registry()[key]
    with changing(key) as m:
        change_mark(m, b, n, kind, items)


def change_mark(m, b, n, kind, items):
    items = [in_order(kind, {k: v for k, v in x.items() if k != "plain" and not k.startswith("_")}) for x in items]
    name = f"{b.get('para_id')}pg{n}{'' if kind == 'sketch' else kind}"
    if kind == "claude":  # "remove Claude's marks": his strokes and text boxes off the page
        m["claude"].pop(str(n), None)
        for k in ("", "text"):
            nm = f"{b.get('para_id')}pg{n}{k}"
            v = m["para"].get(nm)
            if not v:
                continue
            try:
                cur = json.loads(v.get("val") or "[]")
            except ValueError:
                continue
            keep = [x for x in cur if not (isinstance(x, dict) and x.get("by") == "claude")]
            if len(keep) != len(cur):
                m["para"][nm] = {"val": json.dumps(keep, ensure_ascii=False, separators=(",", ":")), "t": time.time() * 1000,
                                 "dirty": True, "server_t": v.get("server_t", 0)}
    else:
        prev = m["para"].get(name, {})
        m["para"][name] = {"val": json.dumps(items, ensure_ascii=False, separators=(",", ":")), "t": time.time() * 1000,
                           "dirty": True, "server_t": prev.get("server_t", 0)}


def para_call(web, b, what, data=None):
    st, _u, out = web.req(b["base"] + what, data if data is not None else b"",
                          {"Referer": b["base"], "X-Requested-With": "XMLHttpRequest", "Origin": "https://a.digi4school.at"})
    return st, text(out)


def enc(s):  # JavaScript's encodeURIComponent
    return urllib.parse.quote(s, safe="-_.!~*'()")


def sync(key, web=None, quiet=False):
    """Swap marks with digi4school: per page and kind, the side changed last wins. (pulled, pushed)"""
    b = ensure_open(key, web)
    if b.get("released"):
        return 0, 0
    web = web or Web()
    st, body = para_call(web, b, "get_para")
    try:
        server = json.loads(body) if st == 200 else None
    except ValueError:
        server = None
    if server is None:  # session gone: open the book again once
        b = ensure_open(key, web, force=True)
        st, body = para_call(web, b, "get_para")
        try:
            server = json.loads(body)
        except ValueError:
            die(f"digi4school did not hand over your marks ({st})")
    para_call(web, b, "code_request")  # the viewer asks this first; set_para wants it
    pulled = pushed = 0
    with changing(key) as m:
        for it in server:
            name = it.get("name", "")
            if "pg" not in name:
                continue
            t = float(it.get("timestamp") or 0)
            mine = m["para"].get(name)
            if mine and mine.get("dirty") and mine["t"] >= t:
                continue  # ours is newer: pushed below
            if not mine or t > mine.get("server_t", 0) or mine.get("dirty"):
                m["para"][name] = {"val": urllib.parse.unquote(it.get("val", "")), "t": t, "server_t": t, "dirty": False}
                pulled += 1
        out = {name: dict(mine) for name, mine in m["para"].items() if mine.get("dirty")}
    sent = {}
    for name, mine in out.items():  # the requests take a while: meanwhile a mark may change again
        st, said = para_call(web, b, "set_para", {"name": name, "val": enc(enc(mine["val"]))})
        if st == 200:
            sent[name] = mine["t"]
        elif not quiet:
            print(f"could not save {name} ({st}: {said[:80]})", file=sys.stderr)
    with changing(key) as m:
        for name, t in sent.items():
            now = m["para"].get(name)
            if now and now.get("t") == t:  # still what was sent; a newer one stays to be sent
                now.update(dirty=False, server_t=time.time() * 1000)
            pushed += 1
        m["synced"] = time.time()
    return pulled, pushed


# --------------------------------------------------------------- claude --
def grid_png(png, b, n):
    """A copy of the page with a light grid every 50 page units, numbered, so Claude can say where things are."""
    w, h = page_size(b, n)
    out = png.replace(".png", ".grid.png")
    if os.path.exists(out):
        return out
    sx = 2  # the PNG is drawn at 192 dpi: two pixels per page unit
    draw = []
    for x in range(0, int(w) + 1, 50):
        draw += ["-stroke", "#ff000060" if x % 100 else "#ff0000a0", "-draw", f"line {x * sx},0 {x * sx},{int(h) * sx}"]
        if x % 100 == 0:
            draw += ["-stroke", "none", "-fill", "#d00000", "-pointsize", "18", "-draw", f"text {x * sx + 3},20 '{x}'"]
    for y in range(0, int(h) + 1, 50):
        draw += ["-stroke", "#0000ff60" if y % 100 else "#0000ffa0", "-draw", f"line 0,{y * sx} {int(w) * sx},{y * sx}"]
        if y % 100 == 0:
            draw += ["-stroke", "none", "-fill", "#0000d0", "-pointsize", "18", "-draw", f"text 3,{y * sx - 4} '{y}'"]
    subprocess.run(["magick", png, "-strokewidth", "1"] + draw + [out], capture_output=True)
    return out


def describe_marks(pm):
    out = []
    for kind, what in (("text", "text"), ("notes", "sticky note")):
        for x in pm[kind]:
            who = "your (the tutor's) own" if x.get("by") == "claude" else "the student's"
            out.append(f"- {who} {what} at ({px(x.get('left')):.0f},{px(x.get('top')):.0f}): {x['plain']}")
    tutor = sum(1 for s in pm["sketch"] if s.get("by") == "claude")
    if len(pm["sketch"]) > tutor:
        out.append(f"- {len(pm['sketch']) - tutor} pen strokes, boxes or highlights of the student's (drawn on the image)")
    if tutor:
        out.append(f"- {tutor} strokes of your (the tutor's) own from earlier")
    return "\n".join(out)


def px(v):
    try:
        return float(str(v).replace("px", ""))
    except ValueError:
        return 0.0


def text_lines(svg):
    """Where the lines of text are on a page, from its glyphs: [(x0, x1, baseline, size)]. (The glyphs have no letters,
    so this says where text is, not what it says.)"""
    try:
        with open(svg, encoding="utf-8") as f:
            body = f.read()
    except OSError:
        return []
    num = r"(-?[\d.]+(?:e-?\d+)?)"
    rows = {}
    for m in re.finditer(r"<use\b[^>]*matrix\(" + r"[ ,]+".join([num] * 6) + r"\)", body):
        a, b_, _c, d, x, y = (float(v) for v in m.groups())
        if a > 0 and abs(b_) < 0.01 and abs(d) >= 5:  # upright, big enough to be text
            rows.setdefault((round(y), round(abs(d))), []).append((x, y, abs(d)))
    out = []
    for glyphs in rows.values():
        glyphs.sort()
        run = [glyphs[0]]
        for g in glyphs[1:] + [(10 ** 9, 0, 0)]:
            if g[0] - run[-1][0] > 2.2 * run[-1][2]:  # a gap: another column
                out.append((run[0][0], run[-1][0] + 0.6 * run[-1][2], run[0][1], run[0][2]))
                run = []
            run.append(g)
    return out


def snap(marks, lines):
    """Claude reads positions off a grid, a few units wrong: put underlines and highlights on the lines of text they mean."""
    out = []
    for c in marks:
        try:
            x, y, w, h = (float(c.get(k) or 0) for k in ("x", "y", "w", "h"))
        except (TypeError, ValueError):
            continue
        near = [ln for ln in lines if min(ln[1], x + w) - max(ln[0], x) > 0.4 * w] if c.get("kind") in ("underline", "highlight") else []
        if c.get("kind") == "highlight":
            hit = [ln for ln in near if y <= ln[2] - 0.35 * ln[3] <= y + h]  # every line whose middle is inside
            if not hit and near:
                ln = min(near, key=lambda q: abs(q[2] - 0.35 * q[3] - y - h / 2))
                hit = [ln] if abs(ln[2] - 0.35 * ln[3] - y - h / 2) < 14 else []
            for i, (x0, x1, base, size) in enumerate(sorted(hit, key=lambda q: q[2])):
                a, z = max(x, x0), min(x + w, x1)
                out.append({**c, "x": a, "w": z - a, "y": base - 0.85 * size, "h": 1.1 * size, "text": c.get("text") if i == 0 else ""})
            if hit:
                continue
        elif near:
            ln = min(near, key=lambda q: abs(q[2] - y - h))
            if abs(ln[2] - y - h) < 14:
                c = {**c, "y": ln[2], "h": 1}
        out.append(c)
    return out


# ------------------------------------------------------- ask, conversation --
def chat_path(key):
    return os.path.join(book_dir(key), "chat.json")


def load_chat(key):
    """The conversation about a book, kept on this machine: {"sid": claude's session, "seen": {page: what it looked like},
    "log": [{who: me|ai, text, label, n}]}."""
    try:
        with open(chat_path(key), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"sid": "", "seen": {}, "log": []}


def save_chat(key, c):
    c["log"] = c["log"][-200:]
    with open(beside(chat_path(key)), "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False)
    os.replace(beside(chat_path(key)), chat_path(key))


# asking for marks, as a request ("markier …", "please circle …"), not the nouns (Beschriftung, the circle's area)
WANTS_MARKS = re.compile(r"(?:^|[.!?,;:]\s*|\b(?:please|and|you|bitte|und|du)\s+)(?:mark|circle|underline|highlight|draw|label|fill in|show me where|"
                         r"markiere?|unterstreiche?|umkreise?|zeichne|beschrifte|zeig(?:e)? mir,? wo|(?:kreise?|trage?|zeichne)\b[^.?!]*\bein)\b", re.I)
ASK_SYSTEM = """{tutor}
You sit next to the student, who studies with their school book "{title}"{subj}. {speak}
With every message you get what is on their screen: one page or the two pages of the open book, as images (their own pen
strokes, texts and notes are drawn on them). Read the images with the Read tool before you answer; one named as
unchanged you have read already in this conversation. When two pages are open, use both.

Answer like a good tutor: exact, short, and Socratic when they ask about a task (a hint first, the full solution only when
they ask for it). Check solutions step by step and name the first wrong step. Markdown, formulas in $...$. Name a page
of the book as "S. 72" (in English "p. 72"): the student can click it.

Other pages of the book: when the answer needs one that you have not seen (a definition it refers to, the solutions at the back, another
chapter), reply with only this line and you get them:
PAGES: 43, 44
(the printed numbers, at most 6). Do not guess what is on a page you have not read. The book's contents:
{toc}"""


def look(key, b, n):
    """Page n for Claude: (the image with the marks drawn on it, what is marked, a fingerprint of both)."""
    _svg, png = fetch_page(key, n)
    pm = page_marks(key, b, n)
    return page_png_with_marks(key, b, n, png), describe_marks(pm), hashlib.sha1(json.dumps(pm, sort_keys=True).encode()).hexdigest()[:12]


def ask(key, label, question, draw=None, as_json=False, chat=False, area=None, live=False):
    """Claude reads the page or the open pages (and your marks) and answers; it can look up other pages of the book and
    put marks on the ones you see. chat: go on with the book's conversation (the window). area: (page, x, y, w, h) you
    selected. live: print the answer as it grows, a JSON line each."""
    b = ensure_open(key)
    if b.get("kind") == "web":
        out = L.claude(f"""{L.TUTOR}
The student studies with the online book "{b['title']}" at {b['url']} (page or section: {label}). Read it there.
{L.speak(b.get('subject') or '') if b.get('subject') else 'Answer in the language of the question.'}
Their question: {question}""", ["WebFetch"])
        return print(json.dumps({"answer": out, "marks": []}, ensure_ascii=False) if as_json else out)
    pages = pages_of(b, label)
    if not 1 <= len(pages) <= 6:
        die("ask about one to six pages: 43 or 43-44")
    subj = b.get("subject") or ""
    c = load_chat(key) if chat else {"sid": "", "seen": {}, "log": []}
    want_draw = draw if draw is not None else bool(WANTS_MARKS.search(question))

    def say(**kw):
        if live:
            print(json.dumps(kw, ensure_ascii=False), flush=True)

    def growing(t):
        t = t.lstrip()
        if t and not "PAGES:".startswith(t[:6]):
            say(text=re.split(r"\n?`*(?:json)?\n?MARKS:", t)[0])

    def images(ns):
        out = []
        for n in ns:
            img, marks, sig = look(key, b, n)
            known = c["seen"].get(str(n)) == sig
            c["seen"][str(n)] = sig
            out.append(f"- page {index_to_label(b, n)}: {img}" + (" (unchanged, you have read it)" if known else "")
                       + ("\n  Marks on it:\n  " + marks.replace("\n", "\n  ") if marks and not known else ""))
        return "\n".join(out)

    def prompt():
        msg = f"Open on the screen: page{'s' if len(pages) > 1 else ''} {span_label(b, pages)}.\n{images(pages)}\n"
        if area:
            n, x, y, w, h = area
            msg += (f"The student selected a part of page {index_to_label(b, int(n))}, enlarged in {crop(key, b, int(n), x, y, w, h)} "
                    "(read it): the question is about this part; the page around it is the context.\n")
        if want_draw:
            msg += "They may want you to mark things on the page. Copies of the pages with a grid in page units:\n"
            for n in pages:
                w, h = page_size(b, n)
                msg += f"- page {index_to_label(b, n)}: {grid_png(fetch_page(key, n)[1], b, n)} (x 0–{w}, red numbers; y 0–{h} downwards, blue numbers)\n"
            msg += """Read the copies. Put marks only where they help, precisely on the thing meant. After your answer, on the last line:
MARKS: [{"page": "the printed number", "kind": "box|circle|underline|highlight|arrow|note", "x": 0, "y": 0, "w": 0, "h": 0, "text": "", "color": "red|blue|green|orange"}]
(x, y the top left corner in page units; w, h the size of the thing; for an arrow x,y is where it starts and x+w,y+h where
it points; "note" writes its text on the page at x,y, for a label or to fill something in; for the others a text is an optional short label.)
"""
        else:
            msg += "(Nothing is to be marked on the page now: no MARKS line.)\n"
        return msg + f"\nThe student: {question}"

    contents = "\n".join(f"{'  ' * x['depth']}{x['title']}: {x['label']}" for x in toc(key) if x["label"])
    system = ASK_SYSTEM.format(tutor=L.TUTOR, title=b["title"], subj=f" ({subj})" if subj else "",
                               speak=L.speak(subj) if subj else "Answer in the language of the question.",
                               toc=contents[:9000] or "(none)")
    if not as_json:
        print(dim("Claude is reading the page…"), end="\r", flush=True)
    say(status=f"reading page{'s' if len(pages) > 1 else ''} {span_label(b, pages)}…")

    def turn(msg):
        out, c["sid"] = L.talk(msg, system, c["sid"], ["Read"], [book_dir(key)], growing if live else None)
        return out.strip()

    try:
        out = turn(prompt())
    except SystemExit as e:
        if not c["sid"] or "No conversation found" not in str(e):
            raise
        c.update(sid="", seen={})  # claude no longer has the conversation: a new one, told what was said
        said = "\n".join(f"{'Student' if x['who'] == 'me' else 'You'} (p. {x['label']}): {x['text'][:1500]}" for x in c["log"][-8:])
        out = turn(f"What was said before:\n{said}\n\n{prompt()}")
    looked = []
    for _ in range(2):  # pages it asks for
        m = re.match(r"`*\s*PAGES:\s*(.+)", out)
        if not m:
            break
        more, missing = [], []
        for lab in re.split(r"\s*,\s*", m.group(1).strip("` .")):
            try:
                more += pages_of(b, re.sub(r"^(S\.|p\.)\s*", "", lab))
            except SystemExit:
                missing.append(lab)
        more = [n for n in dict.fromkeys(more) if 1 <= n <= (b.get("pages") or 0)][:6]
        say(status="looking at page " + ", ".join(index_to_label(b, n) for n in more) + "…")
        got = []
        for n in more:
            try:
                got.append(images([n]))
                looked.append(index_to_label(b, n))
            except SystemExit:
                missing.append(index_to_label(b, n))
        out = turn("The pages:\n" + ("\n".join(got) or "(none)") + (f"\nNot available: {', '.join(missing)}" if missing else "")
                   + "\nRead them, then answer the student's question (with the MARKS line only if marks were wanted).")
    if out.startswith("PAGES:"):
        out = "I could not find it on the pages I looked at: " + ", ".join(looked)
    answer, _, tail = out.partition("MARKS:")
    answer = re.sub(r"\n?```\w*\s*$", "", answer).strip()
    marks = []
    if tail and want_draw:
        try:
            marks = json.loads(tail[tail.index("["):tail.rindex("]") + 1], strict=False)
        except ValueError:
            answer += "\n\n(The marks could not be read.)"
    by_page = {}
    for x in marks:
        if isinstance(x, dict) and "x" in x and "y" in x:
            n = next((p for p in pages if index_to_label(b, p) == str(x.get("page"))), pages[0] if len(pages) == 1 else None)
            if n:
                by_page.setdefault(n, []).append(x)
    for n, items in by_page.items():  # into digi4school's own marks, so they show in the browser too
        sk, tx = claude_native(snap(items, text_lines(fetch_page(key, n)[0])))
        add_native(key, b, n, sk, tx)
        c["seen"].pop(str(n), None)  # it looks different now
    count = sum(len(v) for v in by_page.values())
    if count and not as_json and not b.get("released"):  # the window syncs by itself, once it shows them
        try:
            sync(key, quiet=True)
        except SystemExit:
            pass
    lab = span_label(b, pages)
    if chat:
        at = int(area[0]) if area else pages[0]
        c["log"] += [{"who": "me", "text": question, "label": index_to_label(b, at) if area else lab, "n": at, "area": bool(area)},
                     {"who": "ai", "text": answer or "(no answer)", "label": lab, "n": pages[0], "looked": looked}]
        save_chat(key, c)
    L.log("events", {"kind": "book", "subject": subj, "topic": "", "book": key, "page": pages[0], "q": question[:200]})
    if as_json:
        return print(json.dumps({"answer": answer or "(no answer)", "marks": count, "pages": sorted(by_page), "label": lab, "looked": looked},
                                ensure_ascii=False))
    print("\033[K" + L.pretty(answer or "(no answer)"))
    if count:
        print(dim(f"{count} marks on the page (learn app books shows them; learn book clear {key} {index_to_label(b, min(by_page))} removes them)"))


def crop(key, b, n, x, y, w, h):
    """A part of page n (page units) with its marks, enlarged, for Claude."""
    img = look(key, b, n)[0]
    out = os.path.join(book_dir(key), f"area-{n}-{x:.0f}-{y:.0f}-{w:.0f}-{h:.0f}.png")
    size = f"{max(8, round(w * 2))}x{max(8, round(h * 2))}+{max(0, round(x * 2))}+{max(0, round(y * 2))}"
    for old in glob.glob(os.path.join(book_dir(key), "area-*.png")):
        if time.time() - os.path.getmtime(old) > 86400:
            os.unlink(old)
    p = subprocess.run(["magick", img, "-crop", size, "+repage", "-resize", "1400x1400<", out], capture_output=True, text=True)
    if p.returncode != 0:
        die("could not cut that part out: " + p.stderr.strip()[:200])
    return out


def page_png_with_marks(key, b, n, png):
    """The page with your own pen strokes and text drawn on, for Claude (only when there are any)."""
    pm = page_marks(key, b, n)
    if not (pm["sketch"] or pm["text"] or pm["notes"]):
        return png
    out = png.replace(".png", ".marked.png")
    hand = subprocess.run(["fc-match", "-f", "%{file}", "Klee One"], capture_output=True, text=True).stdout if shutil.which("fc-match") else ""
    draw = ["-font", hand] if hand else []  # without one magick writes in a bitmap font that has no umlauts
    for s in pm["sketch"]:
        if s.get("path"):
            draw += ["-fill", "none", "-stroke", s.get("stroke", "#0000ff"), "-strokewidth", str(float(s.get("stroke-width", 2))),
                     "-draw", f"stroke-opacity {float(s.get('stroke-opacity', 1) or 1)} scale 2,2 path '{s['path']}'"]
    for kind, x in [("text", x) for x in pm["text"]] + [("notes", x) for x in pm["notes"]]:
        try:
            lx, ty = float(x["left"][:-2]), float(x["top"][:-2])
        except (KeyError, ValueError):
            continue
        size = float(str(x.get("size", "15px")).replace("px", "") or 15)
        per_line = max(6, int(((page_size(b, n)[0]) - lx - 6) / (size * 0.55)))  # wraps at the page's edge, as on screen
        lines = [w for para in x["plain"].replace("'", "’").split("\n") for w in (textwrap.wrap(para, per_line) or [""])][:12]
        for k, ln in enumerate(lines):
            draw += ["-stroke", "none", "-fill", x["color"] if kind == "text" and x.get("color") else "#0000ff", "-pointsize", str(round(size * 2)),
                     "-draw", f"text {lx * 2},{(ty + size * (1.448 * k + 1.16)) * 2} '{ln}'"]  # Klee One's own line height and ascent
    subprocess.run(["magick", png] + draw + [out], capture_output=True)
    return out if os.path.exists(out) else png


def drafted(s, t, out, cards, head):
    """Cards to be looked at before they are kept; without a topic Claude named one in its first lines."""
    if not t:
        m = re.search(r"TOPIC:\s*`?([^\n`]+)", out)
        t = L.slug(m.group(1).strip()) if m else ""
        cards = [c for c in cards if not c.startswith("TOPIC:")]
    return {"subject": s, "topic": t, "cards": cards, "heading": head}


def cards(key, labels, where, n=0, draft=False):
    """Cards from book pages into a topic (draft: as JSON, to be looked at first; then the topic may be missing)."""
    b = ensure_open(key)
    s, _, t = where.partition("/")
    if s not in L.subjects(every=True) or (not t and not draft):
        die("learn book cards <book> <pages> <subject>/<topic>")
    t = L.slug(t) if t else ""
    pages = []
    for lab in labels:
        pages += pages_of(b, lab)
    if not pages:
        die("which pages? 43 or 43-45")
    if len(pages) > 24:
        die(f"{len(pages)} pages are too many at once: 24 at most")
    have = [c["front"] for c in L.all_cards() if c["subject"] == s and t in ("", c["topic"])]
    lines, first = [], ""
    for i in range(0, len(pages), 8):  # eight pages at a time: more and Claude reads them less closely
        pngs = [fetch_page(key, p)[1] for p in pages[i:i + 8]]
        topic = f'the topic "{t}" ({s})' if t else s
        ask = "" if t else ("First line: TOPIC: and the slug of the topic these pages belong to, from this list (a new short name only if none fits): "
                            + ", ".join(x["slug"] for x in L.topics(s)))
        out = L.claude(f"""{L.TUTOR}
Make at most {n or min(6 + 2 * len(pngs), 20)} flashcards for {topic} from these pages of the school book "{b['title']}":
{chr(10).join(pngs)}
Read each image. {L.speak(s)} One fact per card; definitions, rules and formulas the pages teach; a few "why"
questions as  question ::? model answer; formulas in $...$. Not the exercises themselves. Skip what exists already:
{chr(10).join((have + lines)[-200:]) or '(none yet)'}
{ask}
Write ONLY the cards, one per line:  front :: back  (or  question ::? model answer, or a sentence with a {{{{gap}}}}).""",
                       ["Read"], pngs)
        first = first or out
        if not t:
            t = drafted(s, "", out, [], "")["topic"]
        lines += [x for x in (L.clean_card(ln) for ln in out.splitlines()) if x]
    if not lines:
        die("no cards came back")
    head = f"{'Karten aus' if L.lang(s) == 'de' else 'Cards from'} {b['title']}, S. {span_label(b, pages)}"
    if draft:
        return print(json.dumps(drafted(s, t, first, lines, head), ensure_ascii=False))
    path = L.append_cards(s, t, lines, head)
    print("\n".join("  " + x for x in lines))
    print(dim(f"{len(lines)} cards -> {path}"))


def detect_offset(key):
    """Claude reads the printed page number of the file's 20th page: printed + offset = file page."""
    b = ensure_open(key)
    n = min(20, b.get("pages") or 20)
    png = fetch_page(key, n)[1]
    res = L.json_from(L.claude(f"""Read the image {png}: a page of a school book. Which page number is printed on it (usually
in a corner at the top or bottom)? Reply with JSON only: {{"printed": <the number, or null if none is printed>}}""",
                               ["Read"], [png])) or {}
    if not isinstance(res.get("printed"), int):
        die("no page number found on that page; set it: learn book offset <book> <n> (file page minus printed page)")
    return n - res["printed"]


def release(key, around=None):
    """Hand the book to the browser: first keep the chapter you are in (and its thumbnails) here, then stop reaching
    digi4school for it. Your marks keep working and wait to be synced."""
    b = ensure_open(key)
    if b.get("released"):
        return []
    kept = []
    if around:
        items = [x for x in toc(key) if x["n"] > 0]
        starts = sorted({x["n"] for x in items})
        first = max([s_ for s_ in starts if s_ <= around] or [around])
        nxt = min([s_ for s_ in starts if s_ > around] or [first + 30])
        last = min(nxt - 1, first + 59, b.get("pages") or first)
        web = Web()
        sync(key, web, quiet=True)
        for n in range(max(1, min(first, around)), max(last, around) + 1):
            try:
                fetch_page(key, n, web)
                kept.append(n)
            except SystemExit:
                break
        thumbs(key, 1, b.get("pages") or 1, web)
    reg = registry()
    reg[key]["released"] = True
    save_registry(reg)
    return kept


def resume(key):
    """Take the book back: open it again (the browser's tab loses it) and swap the marks made meanwhile."""
    reg = registry()
    reg[key]["released"] = False
    save_registry(reg)
    ensure_open(key, force=True)
    return sync(key)


# ----------------------------------------------------------------- find --
OCR_LANG = {"englisch": "eng", "französisch": "fra", "latein": "lat", "spanisch": "spa", "italienisch": "ita"}


def page_words(key, b, n):
    """The words of a page kept here, read off its picture (the book's SVGs have no letters, only shapes):
    [[x, y, w, h, word, line]] in page units; kept beside the page. None: the page is not kept here."""
    png = os.path.join(book_dir(key), f"{n}.png")
    out = os.path.join(book_dir(key), f"{n}.words.json")
    if os.path.exists(out):
        with open(out, encoding="utf-8") as f:
            return json.load(f)
    if not os.path.exists(png):
        return None
    lang = "+".join(dict.fromkeys([OCR_LANG.get(b.get("subject") or "", "deu"), "deu", "eng"]))
    p = subprocess.run(["tesseract", png, "-", "-l", lang, "tsv"], capture_output=True, text=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    if p.returncode != 0:
        die("could not read the page: " + p.stderr.strip()[-200:])
    words, k = [], 0.5  # the PNG is drawn at twice the page units
    for ln in p.stdout.splitlines()[1:]:
        c = ln.split("\t")
        if len(c) == 12 and c[0] == "5" and c[11].strip():
            words.append([round(int(c[6]) * k, 1), round(int(c[7]) * k, 1), round(int(c[8]) * k, 1), round(int(c[9]) * k, 1), c[11], f"{c[2]}.{c[3]}.{c[4]}"])
    with open(beside(out), "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False)
    os.replace(beside(out), out)
    return words


def find(key, words):
    """Pages kept here that have all the words: {"hits": [{n, label, around, boxes}], "pages": how many were looked at,
    "of": the book's pages}. Only what was fetched once (opened, or kept by Release) can be searched."""
    from concurrent.futures import ThreadPoolExecutor

    b = ensure_open(key)
    if not shutil.which("tesseract"):
        die("searching a book needs tesseract (home/desktop.nix has it)")
    want = [L.plain(w) for w in words.split() if L.plain(w)]
    if not want:
        die("which words?")
    kept = sorted(int(f[:-4]) for f in os.listdir(book_dir(key)) if re.fullmatch(r"\d+\.png", f))
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as ex:  # the first time: a second or two a page
        pages = dict(zip(kept, ex.map(lambda n: page_words(key, b, n), kept)))
    hits = []
    for n, ws in pages.items():
        plain = [L.plain(w[4]) for w in ws or []]
        at = [[i for i, x in enumerate(plain) if q in x] for q in want]
        if not ws or not all(at):
            continue
        first = at[0][0]
        around = " ".join(w[4] for w in ws[max(0, first - 8):first + 16])
        boxes = [ws[i][:4] for xs in at for i in xs]
        hits.append({"n": n, "label": index_to_label(b, n), "around": ("… " if first > 8 else "") + around + " …", "boxes": boxes})
    return {"hits": hits, "pages": len(kept), "of": b.get("pages") or 0}


def waiting(key):
    return sum(1 for v in load_marks(key)["para"].values() if v.get("dirty"))


# ---------------------------------------------------------------- audio --
def audio(key, which):
    b = ensure_open(key)
    tracks = b.get("audio") or []
    if not tracks:
        die("this book has no audio")
    if not which:
        for i, a in enumerate(tracks, 1):
            print(f"  {i:>3}  {a['title']}" + (dim(f"  ({a['folder']})") if a.get("folder") else ""))
        return
    hits = [a for i, a in enumerate(tracks, 1) if which == str(i) or which.lower() in a["title"].lower()]
    if not hits:
        die(f"no track '{which}'")
    a = hits[0]
    path = os.path.join(book_dir(key), "audio", os.path.basename(urllib.parse.urlparse(a["href"]).path))
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        web = Web()
        st, _u, data = web.req(a["href"], headers={"Referer": b["base"]})
        if st != 200 or data[:15].lstrip().startswith(b"<"):
            b = ensure_open(key, web, force=True)
            st, _u, data = web.req(a["href"], headers={"Referer": b["base"]})
        if st != 200 or data[:15].lstrip().startswith(b"<"):
            die(f"could not load the track ({st})")
        with open(beside(path), "wb") as f:
            f.write(data)
        os.replace(beside(path), path)
    print(path)
    subprocess.Popen(["mpv", "--force-window=no", path] if shutil.which("mpv") else ["xdg-open", path], start_new_session=True)


# ------------------------------------------------------------ web books --
def add_web(args):
    """A book on another website: learn book add <url> [subject] [title]."""
    if not args or not re.match(r"https?://", args[0]):
        die("learn book add <url> [subject] [title]")
    url = args[0]
    subj = args[1] if len(args) > 1 and args[1] in L.subjects(every=True) else ""
    title = " ".join(args[2:] if subj else args[1:]) or urllib.parse.urlparse(url).netloc
    reg = registry()
    key = L.slug(title)[:40] or "web"
    reg[key] = {"kind": "web", "title": title, "url": url, "subject": subj}
    save_registry(reg)
    print(f"added {key}: {url}")


# ----------------------------------------------------------------- main --
def book_json(key, b, n=None):
    cover = os.path.join(CACHE, key, "cover.jpg")
    out = {"key": key, **{k: b.get(k) for k in ("title", "kind", "subject", "year", "pages", "url", "parent", "released")},
           "audio": len(b.get("audio") or []), "cover": cover if os.path.exists(cover) else None}
    if n:
        w, h = page_size(b, n)
        out.update(n=n, label=index_to_label(b, n), w=w, h=h)
    return out


def main(args, as_json=False, draft=False):
    sub, rest = (args[0], args[1:]) if args else ("list", [])
    if sub == "login":
        login_cmd()
    elif sub == "list":
        reg = registry() if registry() and "--refresh" not in rest else refresh()
        if as_json:
            return print(json.dumps([book_json(k, b) for k, b in sorted(reg.items(), key=lambda kb: (-int(kb[1].get("year") or 0), kb[0]))], ensure_ascii=False))
        for k, b in sorted(reg.items(), key=lambda kb: (-int(kb[1].get("year") or 0), kb[0])):
            subj = f"{b.get('subject') or '·':<13}"
            print(f"  {k:<36} {dim(subj)} {b['title'][:60]}" + (dim(f"  {b['pages']} p.") if b.get("pages") else ""))
    elif sub == "open":  # learn book open <book> [page]: the window on that page
        key, b = find_book(rest[0]) if rest else (None, None)
        if key:
            b = ensure_open(key)
            os.makedirs(os.path.dirname(OPEN_NEXT), exist_ok=True)
            with open(OPEN_NEXT, "w") as f:
                json.dump({"key": key, "n": label_to_index(b, rest[1]) if len(rest) > 1 else 0}, f)
        os.execvp("learn", ["learn", "app", "books"])
    elif sub == "page":  # learn book page <book> <page>: the PNG's path (for any tool)
        key, b = find_book(rest[0])
        b = ensure_open(key)
        n = label_to_index(b, rest[1] if len(rest) > 1 else "#1")
        _svg, png = fetch_page(key, n)
        if as_json:
            return print(json.dumps({**book_json(key, b, n), "png": png,
                                     "guessed": not b.get("labels") and b.get("offset") is None,  # no printed numbers known yet
                                     "marks": page_marks(key, b, n), "waiting": waiting(key)},
                                    ensure_ascii=False))
        print(png)
    elif sub == "mark":  # learn book mark <book> <n> <sketch|notes|text|stamps|claude>  < json list (the window)
        key, _b = find_book(rest[0])
        set_mark(key, int(rest[1]), rest[2], json.load(sys.stdin))
    elif sub == "sync":
        keys = [find_book(rest[0])[0]] if rest else [k for k, b in registry().items() if b.get("kind") == "d4s" and b.get("base")]
        web = Web()
        for k in keys:
            pulled, pushed = sync(k, web, quiet=as_json)
            if not as_json:
                print(f"{k}: {pulled} from digi4school, {pushed} to it")
        if as_json:
            print(json.dumps({"ok": True}))
    elif sub == "ask":  # learn book ask <book> <page> "question" [--draw]
        if len(rest) < 3:
            die('learn book ask <book> <page> "question"')
        key, _b = find_book(rest[0])
        area = next((a[7:].split(",") for a in sys.argv if a.startswith("--area=")), None)  # page,x,y,w,h (the window)
        ask(key, rest[1], " ".join(rest[2:]), True if "--draw" in sys.argv else None, as_json, "--chat" in sys.argv,
            [float(v) for v in area] if area else None, "--live" in sys.argv)
    elif sub == "chat":  # learn book chat <book> [clear]: the conversation about a book
        key, _b = find_book(rest[0])
        if rest[1:] == ["clear"]:
            save_chat(key, {"sid": "", "seen": {}, "log": []})
        log = load_chat(key)["log"]
        if as_json:
            return print(json.dumps(log, ensure_ascii=False))
        for x in log:
            print(dim(f"{'you' if x['who'] == 'me' else 'Claude'}, p. {x['label']}") + "\n" + L.pretty(x["text"]) + "\n")
    elif sub == "clear":  # Claude's marks off a page
        key, b = find_book(rest[0])
        n = label_to_index(ensure_open(key), rest[1])
        set_mark(key, n, "claude", [])
    elif sub == "cards":  # learn book cards <book> <pages...> <subject>/<topic>
        if len(rest) < 3:
            die("learn book cards <book> <page or 12-15> <subject>/<topic>")
        cards(find_book(rest[0])[0], rest[1:-1], rest[-1], draft=draft)
    elif sub == "subject":
        key, _b = find_book(rest[0])
        reg = registry()
        reg[key]["subject"] = rest[1] if len(rest) > 1 else ""
        save_registry(reg)
    elif sub == "offset":  # printed page p is file page p+offset (books without page labels); alone: Claude reads it
        key, _b = find_book(rest[0])
        off = int(rest[1]) if len(rest) > 1 else detect_offset(key)
        reg = registry()
        reg[key]["offset"] = off
        save_registry(reg)
        print(f"{key}: printed page p is page {'p' if not off else f'p{off:+d}'} of the file")
    elif sub == "audio":
        audio(find_book(rest[0])[0], " ".join(rest[1:]))
    elif sub == "release":  # learn book release <book> [page you are on]: the browser may have it now
        key, b = find_book(rest[0])
        b = ensure_open(key)
        kept = release(key, label_to_index(b, rest[1]) if len(rest) > 1 else None)
        msg = f"{key} is released: open it in the browser. " + (f"Pages {index_to_label(b, kept[0])}–{index_to_label(b, kept[-1])} are kept here. " if kept else "")
        print(json.dumps({"kept": kept}) if as_json else msg + "learn book resume takes it back.")
    elif sub == "resume":
        key, _b = find_book(rest[0])
        pulled, pushed = resume(key)
        print(json.dumps({"pulled": pulled, "pushed": pushed}) if as_json else
              f"{key} is back: {pulled} from digi4school, {pushed} to it (close it in the browser: only one place can have it)")
    elif sub == "covers":
        print(json.dumps(covers(), ensure_ascii=False) if as_json else "\n".join(covers().values()))
    elif sub == "thumbs":  # learn book thumbs <book> <first> <last>
        key, _b = find_book(rest[0])
        print(json.dumps(thumbs(key, int(rest[1]), int(rest[2])), ensure_ascii=False))
    elif sub == "toc":  # contents, and the pages with marks
        key, b = find_book(rest[0])
        b = ensure_open(key)
        items = toc(key)
        if as_json:
            marked = {n: {"kind": k, "label": index_to_label(b, n)} for n, k in marked_pages(key, b).items()}
            return print(json.dumps({"toc": items, "marked": marked}, ensure_ascii=False))
        for x in items:
            print(f"{'  ' * x['depth']}{x['title']}  {dim(x['label'])}")
    elif sub == "find":  # learn book find <book> <words>: pages kept here that have them
        if len(rest) < 2:
            die("learn book find <book> <words>")
        got = find(find_book(rest[0])[0], " ".join(rest[1:]))
        if as_json:
            return print(json.dumps(got, ensure_ascii=False))
        for h in got["hits"]:
            print(f"  S. {h['label']:<6} {h['around']}")
        print(dim(f"{len(got['hits'])} of the {got['pages']} pages kept here (of {got['of']}); open more pages to search them too"))
    elif sub == "add":
        add_web(rest)
    elif sub == "shelf":
        for b in shelf():
            print(f"  {b['code']:<14} {b['title']}")
    else:
        die("learn book login|list [--refresh]|open <book> [page]|page <book> <page>|ask <book> <page or 43-44> \"question\"|chat <book> [clear]|"
            "cards <book> <pages> <subject>/<topic>|sync [book]|clear <book> <page>|audio <book> [track]|"
            "subject <book> <subject>|offset <book> <n>|find <book> <words>|add <url> [subject] [title]")


OPEN_NEXT = os.path.expanduser("~/.cache/learn/book-open.json")  # learn book open hands the page to the window
