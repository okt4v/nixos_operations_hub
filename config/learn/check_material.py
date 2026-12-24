"""The self test of the material side of learn (books.py, pdfs.py, tables.py): run(same) from check.py, which has set up
LEARN_DIR in a folder of its own. Nothing reaches digi4school: its requests are stood in for."""

import json
import os
import shutil
import tempfile


def run(same):
    tmp = tempfile.mkdtemp()
    import books as B
    import pdfs
    import tables

    B.CACHE, B.JAR, pdfs.CACHE, tables.CACHE = tmp, os.path.join(tmp, "cookies.txt"), os.path.join(tmp, "pdfs"), os.path.join(tmp, "tables")
    marks_while_syncing(same, B)
    german_numbers(same, tables, tmp)
    one_page_twice(same, B)
    session_ran_out(same, B)
    search_all(same, pdfs, tmp)
    find_in_book(same, B)
    broken_marks(same, B)
    released_meanwhile(same, B)
    page_without_picture(same, B)
    sources_of_the_paper(same, tmp)
    word_text(same, tmp)
    phone_page(same)


def marks_while_syncing(same, B):
    """L21: a stroke drawn while a sync sends the page is kept, and sent the next time."""
    B.save_registry({"bk": {"kind": "d4s", "title": "Buch", "base": "https://example.invalid/bk/", "para_id": "bk", "pages": 3}})
    one, two = {"type": "path", "path": "M1,1L5,5"}, {"type": "path", "path": "M9,9L20,20"}
    B.set_mark("bk", 1, "sketch", [one])
    sent = []

    def para_call(_web, _b, what, data=None):
        if what == "set_para":
            sent.append(data["name"])
            if len(sent) == 1:  # the window: one more stroke while the request is on its way
                B.set_mark("bk", 1, "sketch", [one, two])
        return 200, "[]" if what == "get_para" else ""

    real, B.para_call = B.para_call, para_call
    try:
        B.sync("bk", web=object(), quiet=True)
        b = B.registry()["bk"]
        same("a stroke drawn during a sync stays", len(B.page_marks("bk", b, 1)["sketch"]), 2)
        same("and waits to be sent", B.waiting("bk"), 1)
        B.sync("bk", web=object(), quiet=True)
        same("the next sync sends it", (B.waiting("bk"), len(sent)), (0, 2))
        same("the marks file is whole", json.load(open(B.marks_path("bk")))["para"]["bkpg1"]["dirty"], False)
    finally:
        B.para_call = real


def german_numbers(same, tables, tmp):
    """L25: Statistik Austria, OeNB and German Excel write 1,381 for 1.381 and divide cells with ;."""
    def table(name, text):
        path = os.path.join(tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return tables.Table(path)

    t = table("inflation.csv", "Jahr;Inflation;Wachstum\n2020;1,381;-6,3\n2021;2,8;4,8\n2022;8,6;1.234,5\n")
    same("decimal comma", t.rows(0, 5)[0][1:], (2020, 1.381, -6.3))
    same("thousands with a dot", t.rows(0, 5)[2][3], 1234.5)
    same("it says so", t.decimal, ",")
    t = table("drei.csv", "a;b;c\n1,5;2,5;3,5\n4;5;6\n")
    same("not split at the comma", (t.names, t.rows(0, 5)[0][1:]), (["a", "b", "c"], (1.5, 2.5, 3.5)))
    t = table("english.csv", "country,debt,rate\nGhana,\"1,381\",2.5\nZambia,900,0.75\n")
    same("English stays English", t.rows(0, 5)[0][1:], ("Ghana", 1381, 2.5))
    t = table("semi.csv", "x;y\n1.5;2\n1,000;3\n")
    same("a dot decimal: the comma is no decimal", t.rows(0, 5)[0][1], 1.5)
    t = table("days.csv", "Tag;Wert\n31.12.2023;1\n2024-03-01;2\n05.01.2024;3\n")
    same("M15: the first and the last day of a column", t.column(0)["days"], ("2023-12-31", "2024-03-01"))


def one_page_twice(same, B):
    """M2: the same page asked for by several at once (turning fast: the page and its prefetch) is drawn, not lost."""
    import threading

    reg = B.registry()
    reg["two"] = {"kind": "d4s", "title": "Zwei", "base": "https://example.invalid/two/", "para_id": "two", "pages": 2}
    B.save_registry(reg)
    with open(os.path.join(B.book_dir("two"), "1.svg"), "w") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="50"><rect width="20" height="20" fill="red"/></svg>')
    bad = []

    def get():
        try:
            B.fetch_page("two", 1)
        except (OSError, SystemExit) as e:
            bad.append(str(e))

    if not shutil.which("magick"):
        print("skip  one page asked for six times at once: no magick")
        ts = []
    else:
        ts = [threading.Thread(target=get) for _ in range(6)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    if ts:
        same("one page asked for six times at once", (bad, os.path.exists(os.path.join(B.book_dir("two"), "1.png"))), ([], True))


def session_ran_out(same, B):
    """M5: when the book's session has run out, digi4school answers a page with its sign-in form (200, starting with <):
    the book is opened again and the page fetched, never taken for the page or given up on."""
    reg = B.registry()
    reg["late"] = {"kind": "d4s", "title": "Spät", "base": "https://example.invalid/late/", "para_id": "late", "pages": 2, "layout": "flat"}
    B.save_registry(reg)
    opened = []

    class Web:
        def req(self, url, data=None, headers=None, follow=True, raw=False):
            if not opened:
                return 200, "https://example.invalid/br/find/late/2.svg", b"<form style='display:none' id='lti' action='https://kat.example.invalid/lti'></form>"
            return 200, url, b'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="50"><rect width="20" height="20"/></svg>'

    real = B.ensure_open
    B.ensure_open = lambda key, web=None, force=False: (opened.append(1) if force else None, real(key, web))[1]
    try:
        try:
            svg = open(B.fetch_page("late", 2, Web())[0]).read() if shutil.which("magick") else ""
        except SystemExit as e:
            svg = str(e)
        if shutil.which("magick"):
            same("a run-out session: the book is opened again", (opened, "<svg" in svg), ([1], True))
    finally:
        B.ensure_open = real


def search_all(same, pdfs, tmp):
    """M3, M4: a search lists hits of every document, not only of the first, and its snippet begins near the hit."""
    paths = []
    for name in ("a.md", "b.md"):
        paths.append(os.path.join(tmp, name))
        with open(paths[-1], "w") as f:
            f.write("Vorwort. " * 40 + "Der Haircut ist der Verlust der Gläubiger. " + "Mehr Text. " * 30)
    note = os.path.join(tmp, "nfd.md")
    with open(note, "w", encoding="utf-8") as f:
        f.write("Die Pru\u0308fung")
    same("a search finds ü written as u and dots, and goes on after a file that is gone",
         [h[0] for h in pdfs.search([os.path.join(tmp, "gone.pdf"), note], "Prüfung")[0]], [note])
    hits, count = pdfs.search(paths, "haircut", each=1)
    same("every document is searched", (len(hits), count), (2, {paths[0]: 1, paths[1]: 1}))
    text, (a, b) = hits[0][2], hits[0][3]
    same("the snippet shows the hit", (text[a:b], a < 40), ("Haircut", True))


def find_in_book(same, B):
    """M17: a word on a page kept here is found, with where it stands on the page."""
    import subprocess

    if not shutil.which("tesseract"):
        return print("skip  searching a book: no tesseract")
    png = os.path.join(B.book_dir("two"), "2.png")
    subprocess.run(["magick", "-size", "900x240", "xc:white", "-fill", "black", "-pointsize", "44", "-annotate", "+40+120",
                    "Der Differentialquotient", png], check=True, capture_output=True)
    got = B.find("two", "differentialquotient")
    hit = got["hits"][0] if got["hits"] else {}
    same("a word in a book is found", (hit.get("n"), got["pages"]), (2, 2))
    same("where it stands", bool(hit) and 50 < hit["boxes"][0][0] < 130, True)  # page units: half the pixels
    same("nothing where nothing is", B.find("two", "Integral")["hits"], [])


def broken_marks(same, B):
    """A marks file that cannot be read is kept beside, not written over by the next mark."""
    import contextlib
    import io

    path = B.marks_path("two")
    with open(path, "w") as f:
        f.write('{"para": {"twopg1": ')
    with contextlib.redirect_stderr(io.StringIO()):
        B.set_mark("two", 1, "sketch", [{"type": "path", "path": "M1,1L5,5"}])
    kept = [n for n in os.listdir(B.BOOKS) if n.startswith("two.json.broken")]
    same("a broken marks file is kept", (len(kept), len(B.load_marks("two")["para"])), (1, 1))


def released_meanwhile(same, B):
    """Opening a book takes seconds; one released meanwhile stays released, and another book's change is not undone."""
    reg = B.registry()
    reg["slow"] = {"kind": "d4s", "title": "Langsam", "code": "x", "id": "1"}
    reg["other"] = {"kind": "d4s", "title": "Anderes", "base": "https://example.invalid/o/", "pages": 1, "subject": ""}
    B.save_registry(reg)

    def launch(_web, _code):
        now = B.registry()
        now["other"]["subject"] = "chemie"
        now["slow"]["released"] = True
        B.save_registry(now)
        return "https://example.invalid/slow/", "IDRViewer"

    real = B.launch, B.viewer_info
    B.launch, B.viewer_info = launch, lambda url, _page: {"base": url, "pages": 7}
    try:
        B.ensure_open("slow", web=object())
    finally:
        B.launch, B.viewer_info = real
    now = B.registry()
    same("changes made while a book opens stay", (now["other"]["subject"], now["slow"].get("released"), now["slow"]["pages"]), ("chemie", True, 7))


def page_without_picture(same, B):
    """A picture that did not load is no reason to keep the page without it for ever."""
    reg = B.registry()
    reg["pics"] = {"kind": "d4s", "title": "Bilder", "base": "https://example.invalid/pics/", "para_id": "pics", "pages": 2, "layout": "flat"}
    B.save_registry(reg)

    class Web:
        def req(self, url, data=None, headers=None, follow=True, raw=False):
            if url.endswith(".svg"):
                return 200, url, b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="9" height="9"><image xlink:href="1.png"/></svg>'
            return 503, url, b""

    try:
        B.fetch_page("pics", 1, Web())
        said = False
    except SystemExit:
        said = True
    same("a page whose picture is missing is not kept", (said, os.path.exists(os.path.join(B.book_dir("pics"), "1.svg"))), (True, False))


def sources_of_the_paper(same, tmp):
    """The .bib and the .tex files of a paper."""
    import aba

    got = aba.entries("""@book{a2020,
  title = {{Schulden in {{Griechenland}}, neu verhandelt}},
  author = "Müller, Anna and Ünal, Can",
  note = {year = 1999, nothing},
  year = 2020
}
@article{b, title={Kurz}, date={2021-05-01}, author={{OECD, Paris}}}
""")
    same("a .bib entry's fields", [(e["title"], e["author"], e["year"]) for e in got],
         [("Schulden in Griechenland, neu verhandelt", "Müller, Anna and Ünal, Can", "2020"), ("Kurz", "OECD, Paris", "2021")])
    same("a row of the AI log without its last |", aba.cells("| a | b \\| c | d | e"), ["a", "b | c", "d", "e"])
    d = os.path.join(tmp, "aba")
    os.makedirs(os.path.join(d, "paper"))
    real = aba.folder
    aba.folder = lambda: os.path.realpath(d)
    try:
        for name, text in (("paper.tex", "\\documentclass{article}\\begin{document}\\section{Eins}\\input{zwei}\\end{document}"), ("zwei.tex", "\\section{Zwei} Text TODO mehr"),
                           ("paper.pdf", "x")):
            with open(os.path.join(d, "paper", name), "w") as f:
                f.write(text)
        for name, t in (("paper.tex", 1000), ("paper.pdf", 2000), ("zwei.tex", 3000)):
            os.utime(os.path.join(d, "paper", name), (t, t))
        p = aba.paper()
        say = {c["say"]: c for c in p["checks"]}
        same("a chapter in a file of its own counts", ([c["name"] for c in p["chapters"]], p["edited"]), (["Eins", "Zwei"], 3000.0))
        same("its TODO is found", next((c["why"] for s, c in say.items() if "TODO" in s), "")[:16], "zwei.tex, line 1")
        same("a PDF older than a chapter is old", any("older than the text" in s for s in say), True)
    finally:
        aba.folder = real


def word_text(same, tmp):
    """A tab in a Word file is a tab, not a new line; a long file name still fits."""
    import zipfile

    import edu

    path = os.path.join(tmp, "blatt.docx")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", "<w:p><w:t>Name:</w:t><w:tab/><w:t>Anna</w:t></w:p><w:p><w:t>B</w:t></w:p>")
    with open(edu.readable(path)) as f:
        same("tabs of a Word file", f.read(), "Name:\tAnna\nB\n")
    name = edu.short_name("ä" * 200 + ".pdf")
    same("a long file name", (len(name.encode()) <= 180, name.endswith("ä.pdf")), (True, True))


def phone_page(same):
    """The phone page's server: who may ask, and for what."""
    import http.client
    import http.server
    import threading

    import learn as L
    import web

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), web.H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    os.makedirs(L.ROOT, exist_ok=True)
    for name in ("geheim.conf", "bild.png"):
        with open(os.path.join(L.ROOT, name), "w") as f:
            f.write("x")

    def ask(method, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
        c.request(method, path, body, {k.replace("_", "-"): v for k, v in head.items()})
        return c.getresponse().status

    here = f"127.0.0.1:{srv.server_port}"
    real, web.TOKEN = web.TOKEN, "t0ken"
    try:
        same("the phone page wants its token", [ask("GET", "/"), ask("GET", "/?k=%C3%A4"), ask("GET", "/", Cookie="lk=t0kenx"), ask("GET", "/?k=t0ken"), ask("GET", "/", Cookie="a=b; lk=t0ken")], [403, 403, 403, 200, 200])
        web.TOKEN = ""
        same("it hands out pictures only", [ask("GET", "/img?p=geheim.conf"), ask("GET", "/img?p=../../etc/passwd"), ask("GET", "/img?p=bild.png")], [404, 404, 200])
        same("another website cannot send grades", [ask("POST", "/api/rate-batch", '{"items": []}', Origin=o) for o in ("https://evil.example", "http://" + here)], [403, 200])
        same("a length that is none", ask("POST", "/api/rate-batch", None, Content_Length="-5"), 413)
    finally:
        web.TOKEN = real
        srv.shutdown()
        for name in ("geheim.conf", "bild.png"):
            os.unlink(os.path.join(L.ROOT, name))
