"""The self test of the material side of learn (books.py, pdfs.py, tables.py): run(same) from check.py, which has set up
LEARN_DIR in a folder of its own. Nothing reaches digi4school: its requests are stood in for."""

import json
import os
import tempfile


def run(same):
    tmp = tempfile.mkdtemp()
    import books as B
    import pdfs
    import tables

    B.CACHE, B.JAR, pdfs.CACHE, tables.CACHE = tmp, os.path.join(tmp, "cookies.txt"), os.path.join(tmp, "pdfs"), os.path.join(tmp, "tables")
    marks_while_syncing(same, B)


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
