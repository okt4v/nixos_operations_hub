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
    search_all(same, pdfs, tmp)
    find_in_book(same, B)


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


def search_all(same, pdfs, tmp):
    """M3, M4: a search lists hits of every document, not only of the first, and its snippet begins near the hit."""
    paths = []
    for name in ("a.md", "b.md"):
        paths.append(os.path.join(tmp, name))
        with open(paths[-1], "w") as f:
            f.write("Vorwort. " * 40 + "Der Haircut ist der Verlust der Gläubiger. " + "Mehr Text. " * 30)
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
