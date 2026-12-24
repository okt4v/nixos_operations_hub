"""`bkmarker test`: what can be checked without the network, a model or your library."""

import os
import sqlite3
import struct
import tempfile
import time

from bkmarker import ai, fetch, files
from bkmarker.store import Store, fts, fuse, parse, symbols, vote
from bkmarker.urls import duration, extract, github_repo, host_of, is_local, normalize, same_key, youtube_id

EXPORT = """<!DOCTYPE NETSCAPE-Bookmark-file-1><TITLE>Bookmarks</TITLE><H1>Bookmarks</H1><DL><p>
<DT><H3 PERSONAL_TOOLBAR_FOLDER="true">Bookmarks Toolbar</H3><DL><p><DT><H3>Dev</H3><DL><p><DT><A HREF="https://a.com/x/" ADD_DATE="1700000000" TAGS="One">A &amp; B</A><DD>a note
<DT><H3>C, plus</H3><DL><p><DT><A HREF="https://b.com">B</A></DL><p></DL><p></DL><p><DT><A HREF="javascript:alert(1)">no</A><DT><A HREF="https://c.com">C</A></DL>"""


def check_urls():
    for a, b in {"HTTPS://Example.COM:443/Path/?utm_source=x&b=2#top": "https://example.com/Path?b=2", "http://a.com": "http://a.com", "http://a.com/#/route": "http://a.com#/route",
                 "https://youtu.be/dQw4w9WgXcQ?t=3": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "javascript:alert(1)": None, "-o/etc/x": None, "http:///x": None,
                 "https://a.com/b c": None, "https://m.youtube.com/watch?list=x&v=dQw4w9WgXcQ": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "file:///etc/passwd": None}.items():
        assert normalize(a) == b, (a, normalize(a))
    assert youtube_id("https://www.youtube.com/watch?v=short") == "" and youtube_id("https://youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract("(see http://a.com/x). www.b.org/y_(z), http://a.com/x and xhttp://no.com <https://c.io>") == ["http://a.com/x", "https://www.b.org/y_(z)", "https://c.io"]
    assert host_of("https://me:pw@www.a.com:8080/x") == "a.com:8080"
    assert same_key("http://www.A.com/index.html") == same_key("https://a.com")
    assert same_key("https://a.com/?v=aB") != same_key("https://a.com/?v=Ab")
    assert extract("http://localhost:8085/x, http://homelab:3000 http://word http://[::1]:80/") == ["http://localhost:8085/x", "http://homelab:3000", "http://[::1]"]
    for u, local in {"http://192.168.1.4": 1, "http://100.122.1.2:80/x": 1, "http://nas": 1, "http://[::1]:80": 1, "https://me:pw@a.com/x": 1, "http://nas.local:81": 1,
                     "https://a.com/x": 0, "https://a.com/?q=@b": 0, "http://1.1.1.1": 0}.items():
        assert is_local(u) == bool(local), u
    assert github_repo("https://github.com/a/b.git") == ("a", "b") and not github_repo("https://github.com/a/b/issues") and not github_repo("https://github.com/topics/x")
    assert (duration(75), duration(3700)) == ("1:15", "1:01:40")


def check_reading():
    d = fetch.read_html("<html><head><title>T &amp; U</title><link rel='shortcut icon' href='/i.png'><meta name=description content='D  d'></head><body><nav>menu</nav>"
                        "<script>x<y</script><svg><title>no</title></svg><main>" + "words " * 100 + "</main><footer>foot</footer>rest</body>")
    assert d["title"] == "T & U" and d["description"] == "D d" and d["icon"] == "/i.png" and d["body"].startswith("words") and "rest" not in d["body"], d
    d = fetch.read_html("<p>a</p><article>b</article><p>c")
    assert d["body"] == "a b c" and d["title"] == ""
    assert fetch.read_markdown("[![badge](x)](y) # Hi\n[link](http://z) <img src=q> a < b <!-- no -->") == "Hi link a < b", fetch.read_markdown("[![badge](x)](y) # Hi\n[link](http://z) <img src=q> a < b <!-- no -->")
    d, cap = fetch.read_video({"title": "V", "channel": "C", "upload_date": "20240102", "duration": 61.5, "automatic_captions": {"en": [{"ext": "vtt", "url": "a"}, {"ext": "json3", "url": "b"}]}})
    assert cap == "b" and d["video"] == {"channel": "C", "published": "2024-01-02", "seconds": 61}
    assert fetch.read_captions({"events": [{"segs": [{"utf8": "a\n"}, {"utf8": "b"}]}, {}]}) == "a b"
    assert fetch.read_captions({"events": [{"segs": [{"utf8": "a 3."}]}, {"segs": [{"utf8": "It's"}]}]}) == "a 3. It's"
    # pages nobody wrote with care, or with bad intentions
    assert "all the text" in fetch.read_html("<title>T</title><nav>menu<main>all the text</main>")["body"]
    assert "x" not in fetch.read_html("<p>a<script>x")["body"]
    for kind in ("undefined", "idna", "nonsense"):
        assert fetch.Reply(200, 0, f"text/html; charset={kind}", 0, b"<title>x\xff").text().startswith("<title>x"), kind
    was, t0 = fetch.http, time.monotonic()
    fetch.http = lambda url, **_kw: fetch.Reply(200, 0, "text/html", 0, b'<title>Good</title><link rel=icon href="http://[bad">')
    try:
        assert fetch.page("https://a.com")["title"] == "Good"
        assert fetch.archived({"url": "http://192.168.1.4/x", "http_status": 0})["status"] == "failed"  # never asked archive.org
    finally:
        fetch.http = was
    for text in ("<!--" * 50000, "![" * 50000, "<a" * 50000):
        fetch.read_markdown(text)
    fetch.read_html("<nav>" * 100000 + "</p>" * 3000)
    assert time.monotonic() - t0 < 20, "a hostile page takes too long"
    assert fetch.Reply(404).dead and not fetch.Reply(403).dead and not fetch.Reply(0, 28).dead and fetch.Reply(0, 6).dead
    ico = struct.pack("<HHH", 0, 1, 2) + struct.pack("<BBBBHHII", 16, 16, 0, 0, 1, 32, 3, 38) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, 5, 41)
    assert fetch.one_size(ico + b"abc\x89PNG!") == b"\x89PNG!" and fetch.one_size(ico[:9]) == ico[:9]
    assert ai.read_json('Sure:\n```json\n[{"id": 1}]\n```') == [{"id": 1}] and ai.read_json("no") is None


def check_files():
    got = files.read_export(EXPORT)
    assert [x["title"] for x in got] == ["A & B", "B", "no", "C"], got
    assert got[0]["category"] == "Dev" and got[0]["notes"] == "a note" and got[0]["added_at"] == 1700000000 and got[1]["tags"].startswith("C  plus") and got[3]["category"] == "", got
    db = sqlite3.connect(":memory:")
    db.executescript("""CREATE TABLE moz_bookmarks(id, type, fk, parent, title, dateAdded, guid); CREATE TABLE moz_places(id, url);
        INSERT INTO moz_bookmarks VALUES(1,2,0,0,'',0,'root________'),(2,2,0,1,'menu',0,'menu________'),(3,2,0,1,'tags',0,'tags________'),(4,2,0,2,'Dev',0,'abc'),
        (5,1,9,4,'T',1700000000000000,'d'),(6,2,0,3,'cool',0,'e'),(7,1,9,6,'',0,'f'); INSERT INTO moz_places VALUES(9,'https://a.com/');""")
    assert files.read_places(db) == [{"url": "https://a.com/", "title": "T", "added_at": 1700000000, "category": "Dev", "tags": ",cool"}]


def check_store(tmp):
    s = Store(tmp)
    new, known = s.add(files.read_export(EXPORT))
    for text in ("is:site", "is:tag", "is:cat", "is:section", "is:text", "is:", "x\0y", "NEAR(", '"', "_"):  # typed letter by letter
        s.search(parse(text) | {"section": "links"})
    assert (len(new), len(known)) == (3, 0)
    a, b, c = new
    assert s.add([{"url": "https://a.com/x#y", "tags": "two"}]) == ([], [a])
    assert s.get(a)["tags"] == "one,two" and s.get(b)["tags"] == "c plus" and s.get(a)["notes"] == "a note"
    s.fetched(a, {"status": "ok", "title": "other", "body": "fermentation of cabbage and cowork", "http": 200})
    assert s.get(a)["title"] == "A & B"  # the title you gave stays
    ids = lambda t, **k: [r["id"] for r in s.search(parse(t) | k)]  # noqa: E731
    assert ids("cabbages") == [a] and ids("cabb") == [] and set(ids('cat:"dev"')) == {a, b}
    assert ids("tag:one") == [a] and ids("site:b.com") == [b] and ids("cat:none") == [c] and ids('") OR *') == [] and ids("", category="") == [c]
    assert ids("is:failed") == [] and ids("is:unread tag:two") == [a]
    va, vb = [1.0, 0.0], [0.6, 0.8]
    s.embedded(a, va)
    s.embedded(b, vb)
    assert [r["id"] for r in s.search(parse("sauerkraut"), [1.0, 0.0])] == [a]  # only its meaning fits
    assert s.search(parse("sauerkraut"), [0.0, 0.7]) == []  # a best score of 0.56 and no word in common: nothing fits
    assert [r["id"] for r in s.search(parse("cabbage"), [0.0, 0.7])] == [a, b]
    assert [r["id"] for r in s.related(a)[0]] == [b] and s.related(a, among={a})[0] == []  # among: only these may be near
    assert s.search(parse("cabbage"))[0]["hit"] == "fermentation of \1cabbage\2 and cowork"
    old = s.snapshot([a, b])
    s.edit(a, category="x", tags="y", later=1)
    s.trash([a, b])
    s.put_back(old)
    assert s.snapshot([a, b]) == old and a in ids("")
    old = s.snapshot([a], ["category"])
    s.edit(a, category="x")
    s.edit(a, notes="since")
    s.put_back(old)
    assert s.get(a)["notes"] == "since" and s.get(a)["category"] == "Dev"
    s.edit(a, notes="a note")
    s.again([a], "archive")
    assert s.counts()["fetching"] == 4 - 1 and not s.counts()["archive_waits"], s.counts()
    s.set_meta("archive_until", 9e9.__int__())
    assert s.counts()["fetching"] == 2 and s.counts()["archive_waits"] == 1
    s.fetched(a, {"status": "failed", "http": 403})
    s.db.execute("UPDATE links SET dead=1 WHERE id=?", (a,))
    s.fetched(a, {"status": "ok", "archived": 1})
    assert s.get(a)["dead"] and s.get(a)["archived"]  # its copy can be read, the page is still gone
    s.fetched(a, {"status": "ok"})
    assert not s.get(a)["dead"] and not s.get(a)["archived"]
    s.embedded(a, va)
    s.edit(c, category="dEv")
    assert s.categories() == [("Dev", 3)]
    s.rename_category("dev", "DEV")
    assert s.categories() == [("DEV", 3)]
    s.trash([a])
    assert ids("") and a not in ids("") and s.by_url("https://a.com/x") is None and s.counts()["trash"] == 1
    s.add([{"url": "https://a.com/x"}])
    assert a in ids("")  # saving it again takes it out of the trash
    d = s.add([{"url": "http://www.a.com/x", "tags": "three", "notes": "more"}])[0][0]
    assert [[r["id"] for r in g] for g in s.duplicates()] == [[a, d]]
    s.merge([a, d])
    assert s.get(a)["tags"] == "one,two,three" and s.get(a)["notes"] == "a note\nmore" and not s.duplicates()
    s.rename_tag("three", "two")
    assert s.get(a)["tags"] == "one,two"
    s.add([{"url": "https://untitled.example"}])
    s.edit(a, summary="what Claude wrote")
    s.db.execute("UPDATE links SET opened=3, opened_at=1700000000 WHERE id=?", (a,))
    for kind in ("html", "json"):
        with tempfile.TemporaryDirectory() as t2:
            s2 = Store(t2)
            s2.add(files.read_text(files.export(s, kind))[0])
            pick = lambda st: sorted((r["url"], r["title"], r["category"], r["tags"], r["notes"], r["added_at"]) for r in st.search(parse("")) if r["title"])  # noqa: E731
            assert pick(s) == pick(s2), (pick(s), pick(s2))
            if kind == "json":
                every = lambda st: sorted((r["url"], r["summary"], r["opened"], r["opened_at"]) for r in st.search(parse("")))  # noqa: E731
                assert every(s) == every(s2) and any(x[1] and x[2] for x in every(s)), every(s)
            else:  # a link without a title comes back without one, so that reading its page can fill it in
                assert [r["title"] for r in s2.search(parse("")) if r["url"] == "https://untitled.example"] == [""]
            s2.db.close()
    s.db.close()


def check_search(tmp):
    """Short and odd words must not find every page; the same title on one site is a guess, the same address is not."""
    s = Store(tmp)
    new, _ = s.add([{"url": "https://a.org/1", "title": "C++ primer for everyone"}, {"url": "https://a.org/2", "title": "Cooking with C and rice"},
                    {"url": "https://a.org/docs/x", "title": "Documentation - Foo"}, {"url": "https://a.org/docs/y", "title": "Documentation - Foo"},
                    {"url": "http://www.b.org/z", "title": "Zebra stripes"}, {"url": "https://b.org/z", "title": "Zebra stripes"}])
    for i in new:
        s.fetched(i, {"status": "ok", "body": "a page about c and many other things"})
    ids = lambda t: [r["id"] for r in s.search(parse(t))]  # noqa: E731
    assert ids("c++") == [new[0]] and sorted(ids("c")) == sorted(new[:2]), (ids("c++"), ids("c"))
    assert ids("c#") == [] and len(ids("zebra")) == 2
    assert [[r["id"] for r in g] for g in s.duplicates()] == [new[4:]]
    assert [[r["id"] for r in g] for g in s.same_title()] == [new[2:4]]
    s.db.close()


def main():
    assert fts('a "bc') == '"a" AND ("""bc" OR {title tags category url} : """bc"*)' and fts("***") == ""
    assert fts("x b") == '"x" AND {title tags} : "b"*' and fts("c++") == "" and symbols("a c++ f# node.js c#sharp") == ["c++", "f#"]
    assert fuse([1, 2], [2, 3]) == [2, 1, 3] and vote([("a", .7)] * 4 + [("b", .99)] * 3 + [("b", .5)]) == "a" and vote([("a", .9)] * 3) == ""
    assert parse('x cat:"a b" is:star tag:t http://y') == {"text": "x http://y", "cat": "a b", "star": True, "tag": "t"}
    check_urls()
    check_reading()
    check_files()
    with tempfile.TemporaryDirectory() as tmp:
        check_store(tmp)
    with tempfile.TemporaryDirectory() as tmp:
        check_search(tmp)
    print("bkmarker: all good")
    return 0


if __name__ == "__main__":
    os._exit(main())
