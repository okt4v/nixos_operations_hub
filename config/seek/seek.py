"""seek: one list of everything with a name (documents and notes, projects, saved links, cards) in fuzzel.
Standard library only; learn and bkmarker are read through their own engines."""

import concurrent.futures
import contextlib
import glob
import hashlib
import os
import subprocess
import sys

HUB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
HOME = os.path.expanduser("~")
sys.path[:0] = [os.path.join(HUB, "config", "learn"), os.path.join(HUB, "config")]
SKIP = {"node_modules", "__pycache__", "target", "venv"}
TEXT = (".md", ".txt", ".tex", ".typ", ".py", ".csv", ".json", ".toml", ".nix", ".sh")


def spawn(*cmd):
    subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def edit(path, line=0):
    spawn("kitty", "nvim", *([f"+{line}"] if line else []), "--", path)


def files():
    # learn's own folder is found as cards
    learn = os.path.realpath(os.environ.get("LEARN_DIR", f"{HOME}/doc/learn"))
    n = 0
    for here, dirs, names in os.walk(f"{HOME}/doc"):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP and os.path.realpath(os.path.join(here, d)) != learn)
        for name in sorted(names):
            if name.startswith("."):
                continue
            path = os.path.join(here, name)
            open_it = (lambda p=path: edit(p)) if name.lower().endswith(TEXT) else (lambda p=path: spawn("xdg-open", p))
            yield "file", os.path.relpath(path, f"{HOME}/doc"), open_it
            n += 1
            if n >= 20000:  # ponytail: a bigger folder needs an index, not a walk (1,300 files take 50 ms in Dec 2026)
                print("seek: ~/doc has more than 20000 files, the rest are not listed", file=sys.stderr)
                return


def projects():
    for path in sorted(glob.glob(f"{HOME}/dev/*/*/")):
        name = os.path.basename(path.rstrip("/"))
        yield "project", name, lambda n=name: spawn("kitty", "pj", "-j", n)


def links():
    from bkmarker import store as B
    s = B.Store()
    for r in s.rows("WHERE deleted_at=0 ORDER BY starred DESC, opened DESC, added_at DESC"):
        # fuzzel matches only what it shows, so the category and the tags are shown; `main` cuts at 130, hence the title gives way
        extra = " ".join(x for x in (r["category"], " ".join(t for t in r["tags"].split(",") if t)) if x)[:50]
        yield "link", f"{(r['title'] or r['url'])[:130 - len(r['host']) - len(extra) - 8]}  ·  {r['host']}" + (f"  ·  {extra}" if extra else ""), lambda r=r: s.open(r)


def cards():
    import learn as L
    for c in L.all_cards():
        yield "card", f"{c['subject']} · {c['front']}", lambda c=c: edit(c["file"], c["line"])


def entries():
    out = []
    for source in (projects, files, links, cards):
        try:
            out += list(source())
        except Exception as e:  # one source that cannot be read must not take the others with it
            print(f"seek: {source.__name__}: {e}", file=sys.stderr)
    return out


def ask(prompt, lines="", *more):
    p = subprocess.run(["fuzzel", "--dmenu", "--width", "100", "--prompt", prompt, *more], input=lines, capture_output=True, text=True)
    return p.stdout.rstrip("\n")


def grep(words):
    """Lines of the text files in ~/doc that hold the words (any case): (path, line number, text)."""
    p = subprocess.run(["rg", "--null", "--line-number", "--no-heading", "--ignore-case", "--fixed-strings", "--max-count=5",
                        "--max-columns=200", "--glob=!.*", "--iglob=!*.pdf", "--", words, f"{HOME}/doc"], capture_output=True, text=True, errors="replace")
    out = []
    for row in p.stdout.split("\n"):
        path, sep, rest = row.partition("\0")
        n, colon, text = rest.partition(":")
        if sep and colon and n.isdigit():
            out.append((path, int(n), text.strip()))
    def age(hit):
        try:
            return -os.stat(hit[0]).st_mtime
        except OSError:
            return 0

    return sorted(out, key=age)[:2000]  # a word in many files: the newest, not the first in the alphabet


PDFS = os.path.join(os.environ.get("XDG_CACHE_HOME") or f"{HOME}/.cache", "hub", "seek")


def pdf_texts():
    """{text file: pdf} of the PDFs in ~/doc, each turned into text once (again when it changes)."""
    os.makedirs(PDFS, mode=0o700, exist_ok=True)
    out, new = {}, []
    for pdf in glob.glob(f"{glob.escape(HOME)}/doc/**/*.[pP][dD][fF]", recursive=True):
        try:
            st = os.stat(pdf)
        except OSError:
            continue
        if st.st_size > 100_000_000:
            continue
        name = hashlib.sha1(f"{pdf}\0{st.st_mtime_ns}".encode(errors="surrogateescape")).hexdigest()
        txt = os.path.join(PDFS, name + ".txt")
        out[txt] = pdf
        if not os.path.exists(txt):
            new.append((pdf, txt))
    if len(new) > 5:
        spawn("notify-send", "-t", "6000", "search", f"reading {len(new)} new PDFs once, then it is quick")

    def read(job):
        pdf, txt = job
        try:
            subprocess.run(["pdftotext", "-q", pdf, txt + ".new"], timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if not os.path.exists(txt + ".new"):
            open(txt + ".new", "w").close()  # a scan or a broken file: not tried again
        os.replace(txt + ".new", txt)

    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        list(pool.map(read, new))
    for old in glob.glob(os.path.join(glob.escape(PDFS), "*.txt")):  # of a PDF that changed or is gone
        if old not in out:
            with contextlib.suppress(OSError):
                os.remove(old)
    return out


def grep_pdfs(words):
    """(pdf, page, line) for the words, from the texts pdf_texts made."""
    texts, low, out = pdf_texts(), words.lower(), []
    for txt, pdf in texts.items():
        try:
            with open(txt, encoding="utf-8", errors="replace") as f:
                pages = f.read().split("\f")
        except OSError:
            continue
        hits = [(pdf, n, ln.strip()) for n, page in enumerate(pages, 1) for ln in page.split("\n") if low in ln.lower()]
        out += hits[:5]
    return out


def inside():
    words = ask("inside files> ", "", "--lines", "0").strip()
    if not words:
        return
    hits = [(p, n, t, False) for p, n, t in grep(words)] + [(p, n, t, True) for p, n, t in grep_pdfs(words)]
    if not hits:
        return spawn("notify-send", "-t", "4000", "search", "nothing in ~/doc holds that")
    i = ask("line> ", "\n".join(f"{os.path.relpath(p, f'{HOME}/doc')}{f', page {n}' if pdf else f':{n}'}  {' '.join(t.split())[:120]}" for p, n, t, pdf in hits)
            .encode("utf-8", "replace").decode(), "--index")
    if i.isdigit():
        path, n, _text, pdf = hits[int(i)]
        spawn("xdg-open", path) if pdf else edit(path, n)


def main():
    if "--inside" in sys.argv:
        return inside()
    found = [("inside", "search the text of files…", inside), *entries()]
    lines = "\n".join(f"{kind:<8} {' '.join(text.split())[:130]}" for kind, text, _ in found)
    lines = lines.encode("utf-8", "replace").decode()  # a file name need not be UTF-8
    if "--list" in sys.argv:
        return print(lines)
    p = subprocess.run(["fuzzel", "--dmenu", "--index", "--width", "100", "--prompt", "search> "], input=lines, capture_output=True, text=True)
    i = p.stdout.strip()
    if i.isdigit():
        found[int(i)][2]()


if __name__ == "__main__":
    main()
