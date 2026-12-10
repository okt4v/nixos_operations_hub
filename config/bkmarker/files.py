"""Links in and out: a browser's exported file, its bookmarks directly, any text with links in it, and a copy of the library."""

import glob
import html
import json
import os
import shutil
import sqlite3
import tempfile
import time
from html.parser import HTMLParser

from bkmarker import fetch
from bkmarker.urls import extract

ROOTS = ("bookmarks bar", "bookmarks toolbar", "bookmarks menu", "other bookmarks", "mobile bookmarks", "bookmarks", "lesezeichen",
         "lesezeichenleiste", "lesezeichen-symbolleiste", "weitere lesezeichen")  # the browser's own folders say nothing


def filed(folders):
    """The outermost folder is the category, the ones inside are tags."""
    f = [x for x in (" ".join(x.split()) for x in folders) if x and x.lower() not in ROOTS]
    return {"category": f[0] if f else "", "tags": ",".join(x.replace(",", " ") for x in f[1:])}


class _Export(HTMLParser):
    """The bookmark file every browser writes."""

    def __init__(self):
        super().__init__()
        self.links, self.folders, self.name, self.into = [], [], "", None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "h3":
            self.name, self.into = "", "h3"
        elif tag == "dl":
            self.folders.append(self.name)
            self.name = ""
        elif tag == "a":
            f = filed(self.folders)
            when = a.get("add_date") or ""
            self.links.append({"url": a.get("href") or "", "title": "", "category": f["category"], "tags": f"{f['tags']},{a.get('tags') or ''}",
                               "added_at": int(when) if when.isdigit() and 0 < int(when) < time.time() else 0})
            self.into = "a"
        elif tag == "dd":
            self.into = "dd"
        elif tag == "dt":
            self.into = None

    def handle_endtag(self, tag):
        if tag == "dl" and self.folders:
            self.folders.pop()
        if tag in ("h3", "a", "dl"):
            self.into = None

    def handle_data(self, data):
        if self.into == "h3":
            self.name += data
        elif self.into == "a":
            self.links[-1]["title"] += data
        elif self.into == "dd" and self.links:
            self.links[-1]["notes"] = (self.links[-1].get("notes", "") + data).strip()


def read_export(text):
    p = _Export()
    p.feed(text)
    p.close()
    for x in p.links:  # the export writes the address for a link without a title: it has none
        if x["title"].strip() == x["url"]:
            x["title"] = ""
    return p.links


def read_text(text):
    """(links, what it was) from a file's text."""
    if "netscape-bookmark-file" in text[:600].lower():
        return read_export(text), "browser"
    if text.lstrip()[:1] == "[":
        try:
            j = json.loads(text)
            if j and all(isinstance(x, dict) and isinstance(x.get("url"), str) for x in j):
                return j, "copy"
        except ValueError:
            pass
    return [{"url": u} for u in extract(text)], "file"


def import_file(store, path):
    """-> (new ids, known ids)"""
    with open(os.path.expanduser(path), encoding="utf-8", errors="replace") as f:
        links, source = read_text(f.read())
    return store.add(links, source)


def import_stars(store, user):
    """-> (new ids, known ids, what went wrong)"""
    got, err = fetch.stars(user)
    return *store.add([{"url": g["url"], "title": g["name"], "tags": "github-star", "gh": g} for g in got], "github-stars"), err


# ---------------------------------------------------------------- browsers --
def browsers():
    """{name: its bookmarks file} for the browsers on this machine."""
    out = {}
    for name, pat in (("Zen", "~/.config/zen/*/places.sqlite"), ("Zen", "~/.zen/*/places.sqlite"), ("Firefox", "~/.mozilla/firefox/*/places.sqlite"),
                      ("Firefox", "~/.config/mozilla/firefox/*/places.sqlite"), ("LibreWolf", "~/.librewolf/*/places.sqlite"),
                      ("Chromium", "~/.config/chromium/*/Bookmarks"), ("Brave", "~/.config/BraveSoftware/Brave-Browser/*/Bookmarks"),
                      ("Chrome", "~/.config/google-chrome/*/Bookmarks")):
        for p in sorted(glob.glob(os.path.expanduser(pat))):
            out[name if name not in out else f"{name} ({os.path.basename(os.path.dirname(p))})"] = p
    return out


def read_browser(path):
    if os.path.basename(path) == "Bookmarks":
        with open(path, encoding="utf-8") as f:
            roots = json.load(f)["roots"]
        out = []

        def walk(node, folders):
            for c in node.get("children", []):
                if c.get("type") == "url":
                    out.append({"url": c["url"], "title": c.get("name", "")} | filed(folders))
                else:
                    walk(c, [*folders, c.get("name", "")])

        for r in roots.values():
            if isinstance(r, dict):
                walk(r, [])
        return out
    with tempfile.TemporaryDirectory() as tmp:  # the open browser holds its file locked
        for ext in ("", "-wal"):
            if os.path.exists(path + ext):
                shutil.copy(path + ext, os.path.join(tmp, "p.sqlite" + ext))
        db = sqlite3.connect(os.path.join(tmp, "p.sqlite"))
        try:
            return read_places(db)
        finally:
            db.close()


def read_places(db):
    """Firefox and its relatives: folders are rows with parents; a tag is a folder under the tags root."""
    nodes = {i: (parent, kind, title or "", guid) for i, parent, kind, title, guid in db.execute("SELECT id, parent, type, title, guid FROM moz_bookmarks")}
    tagroot = next((i for i, n in nodes.items() if n[3] == "tags________"), None)
    out, tags = {}, {}
    for fk, parent, title, when, url in db.execute("SELECT b.fk, b.parent, b.title, b.dateAdded, p.url FROM moz_bookmarks b "
                                                   "JOIN moz_places p ON p.id=b.fk WHERE b.type=1 ORDER BY b.id"):
        if parent in nodes and nodes[parent][0] == tagroot:
            tags.setdefault(fk, []).append(nodes[parent][2])
            continue
        folders, at = [], parent
        while at in nodes and not nodes[at][3].endswith("_____"):  # the roots: menu________, toolbar_____ …
            folders.insert(0, nodes[at][2])
            at = nodes[at][0]
        if url.startswith("http"):
            out.setdefault(fk, {"url": url, "title": title or "", "added_at": int((when or 0) / 1e6)} | filed(folders))
    for fk, t in tags.items():
        if fk in out:
            out[fk]["tags"] = ",".join([out[fk]["tags"], *t])
    return list(out.values())


# --------------------------------------------------------------------- out --
def export(store, kind):
    """html: for any browser, categories as folders. json: everything you wrote, for another bkmarker."""
    rows = store.rows("WHERE deleted_at=0 ORDER BY category COLLATE NOCASE, added_at")
    if kind == "json":
        keep = ("url", "title", "category", "tags", "notes", "starred", "later", "added_at", "source", "summary", "opened", "opened_at")
        return json.dumps([{k: r[k] for k in keep} for r in rows], ensure_ascii=False, indent=1) + "\n"
    e = html.escape
    out = ["<!DOCTYPE NETSCAPE-Bookmark-file-1>", '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">', "<TITLE>Bookmarks</TITLE>",
           "<H1>Bookmarks</H1>", "<DL><p>"]
    cat = ""
    for r in rows:
        if r["category"].lower() != cat.lower():
            out += ["</DL><p>"] * bool(cat) + [f"<DT><H3>{e(r['category'])}</H3>", "<DL><p>"]
            cat = r["category"]
        out.append(f'<DT><A HREF="{e(r["url"])}" ADD_DATE="{r["added_at"]}" TAGS="{e(r["tags"])}">{e(r["title"] or r["url"])}</A>')
        if r["notes"]:
            out.append(f"<DD>{e(r['notes'])}")
    return "\n".join(out + ["</DL><p>"] * bool(cat) + ["</DL><p>"]) + "\n"


def save_export(store, kind, path=""):
    path = os.path.expanduser(path or time.strftime(f"~/dl/bookmarks-%Y-%m-%d.{kind}"))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(export(store, kind))
    return path
