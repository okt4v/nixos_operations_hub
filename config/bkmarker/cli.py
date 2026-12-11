#!/usr/bin/env python3
"""bkmarker — the link library. See HELP."""

import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.remove(os.path.dirname(os.path.realpath(__file__))) if os.path.dirname(os.path.realpath(__file__)) in sys.path else None

from bkmarker import files, work  # noqa: E402
from bkmarker.store import Store, parse  # noqa: E402
from bkmarker.urls import extract  # noqa: E402

HELP = """bkmarker <words>            find links (by words and by meaning); filters: cat:x tag:x site:x is:star|later|unread|dead|failed
bkmarker app [page] [words] the window (Super+Ctrl+B): home links videos later ask discover add sort upkeep
bkmarker add [url …]        save links; without one, those in the clipboard (Super+Shift+B)
         --cat x --tags a,b --later --notify
bkmarker pick               choose from all links in a menu and open one (menu → bookmarks)
bkmarker open <number>      open a link found before
bkmarker ask <question>     Claude answers from your links
bkmarker import <file>      a browser's export, a copy made with export, or any text with links in it
bkmarker import zen|firefox|…      the bookmarks of a browser on this machine
bkmarker import stars [name]       GitHub stars (yours after `gh auth login`)
bkmarker export html|json [file]   for a browser | a copy of everything you wrote
bkmarker status             how many, and what is being worked on
bkmarker work | check       read new pages now | look for dead links
bkmarker icons <host> …     fetch the icons of these websites that were never fetched (the day window's Time page)"""


def flag(args, name, value=True):
    if name not in args:
        return "" if value else False
    i = args.index(name)
    got = args[i + 1] if value and i + 1 < len(args) else ("" if value else True)
    del args[i:i + 1 + bool(value)]
    return got


def find(store, text, limit=15):
    q, vec, em = parse(text), None, work.Embedder(store.data)
    if q["text"]:
        try:
            vec = em.query(q["text"])
        except work.NoModel:
            pass
        em.down()
    return store.search(q, vec)[:limit], vec


def show(rows):
    tty = sys.stdout.isatty()
    for r in rows:
        dim = " · ".join(x for x in (r["category"], r["url"], "gone" if r["dead"] else "") if x)
        print(f"{r['id']:>5}  {r['title'] or r['url']}\n       " + (f"\033[2m{dim}\033[0m" if tty else dim))
        if r.get("hit"):
            print("       " + (r["hit"].replace("\1", "\033[1m").replace("\2", "\033[0m") if tty else r["hit"].replace("\1", "").replace("\2", "")))


def said(new, known):
    return f"{len(new)} saved" + (f", {len(known)} already there" if known else "")


def cmd_add(store, args):
    cat, tags, later, notify = flag(args, "--cat"), flag(args, "--tags"), flag(args, "--later", False), flag(args, "--notify", False)
    text = "\n".join(a if "://" in a or "." not in a or " " in a else "https://" + a for a in args) or subprocess.run(["wl-paste", "-n", "-t", "text"], capture_output=True, text=True).stdout
    urls = extract(text)
    new, known = store.add([{"url": u, "category": cat, "tags": tags, "later": later} for u in urls])
    msg = said(new, known) if urls else "no link in the clipboard" if not args else "that is not a link"
    if new:
        work.start()
    if notify:
        subprocess.run(["notify-send", "-t", "4000", "-a", "bkmarker", "--", msg, urls[0] if len(urls) == 1 else ""])
    print(msg)
    return 0 if urls else 1


def cmd_pick(store):
    rows = store.rows("WHERE deleted_at=0 ORDER BY starred DESC, opened DESC, added_at DESC")
    lines = "\n".join("  ·  ".join(x for x in (("★ " if r["starred"] else "") + (" ".join(r["title"].split()) or r["url"])[:90], r["category"], r["host"]) if x) for r in rows)
    p = subprocess.run(["fuzzel", "--dmenu", "--index", "--width", "100", "--prompt", "bookmark> "], input=lines, capture_output=True, text=True)
    i = p.stdout.strip()
    if i.isdigit():
        store.open(rows[int(i)])


def cmd_import(store, args):
    what = args[0] if args else ""
    err = ""
    here = {k.lower(): v for k, v in files.browsers().items()}
    if what == "stars":
        new, known, err = files.import_stars(store, args[1] if len(args) > 1 else "")
    elif what.lower() in here and not os.path.exists(what):
        new, known = store.add(files.read_browser(here[what.lower()]), "browser")
    elif what and os.path.isfile(os.path.expanduser(what)):
        new, known = files.import_file(store, what)
    else:
        sys.exit(f"bkmarker: no such file or browser: {what or '(none given)'} (browsers here: {', '.join(here) or 'none'})")
    if new:
        work.start()
    print(said(new, known) + (f"; {err}" if err else ""))
    return 1 if err else 0


def cmd_ask(store, question):
    from bkmarker import ai
    em = work.Embedder(store.data)
    try:
        vec = em.query(question)
    except work.NoModel:
        vec = None
    em.down()
    rows = store.for_question(question, vec)
    try:
        answer = ai.ask(question, rows, cats=[c for c, _n in store.categories()])
    except ai.AIError as e:
        sys.exit(f"bkmarker: {e}")
    print(answer + "\n")
    show(r for r in rows if f"#{r['id']}]" in answer)


def cmd_icons(hosts):
    """Each host's icon into the library's icons (the one its page names, else /favicon.ico); once per host."""
    import re
    from concurrent.futures import ThreadPoolExecutor

    from bkmarker import fetch
    from bkmarker.store import DATA
    hosts = {h for h in hosts if re.fullmatch(r"(?=.{4,253}$)([a-z0-9-]+\.)+[a-z]{2,}", h) and not os.path.exists(fetch.icon_path(DATA, h))}

    def one(h):
        fetch.icon(DATA, {"host": h}, fetch.page(f"https://{h}/").get("icon", ""))

    if not hosts or not fetch.online():  # offline every site would get "no icon" for good
        return
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, sorted(hosts)[:40]))


def main(args):
    cmd = args[0] if args else ""
    if cmd in ("", "help", "-h", "--help"):
        return print(HELP)
    if cmd == "app":
        os.execvp("bkmarker-app", ["bkmarker-app", *args[1:]])
    if cmd == "test":
        from bkmarker import check
        return check.main()
    if cmd == "icons":
        return cmd_icons(args[1:])
    store = Store()
    if cmd == "add":
        return cmd_add(store, args[1:])
    if cmd == "pick":
        return cmd_pick(store)
    if cmd == "open" and len(args) == 2 and args[1].isdigit():
        r = store.get(int(args[1]))
        return store.open(r) if r else sys.exit("bkmarker: no such link")
    if cmd == "ask" and len(args) > 1:
        return cmd_ask(store, " ".join(args[1:]))
    if cmd == "import":
        return cmd_import(store, args[1:])
    if cmd == "export" and len(args) > 1 and args[1] in ("html", "json"):
        return print(files.save_export(store, args[1], args[2] if len(args) > 2 else ""))
    if cmd == "work" and len(args) == 1:
        return work.work(store)
    if cmd == "check" and len(args) == 1:
        return print(work.check(store))
    if cmd == "status" and len(args) == 1:
        c = store.counts()
        print(f"{c['total']} links ({c['videos']} videos), {c['later']} for later, {c['unsorted']} without a category, {c['dead']} gone, {c['failed']} unreadable")
        print(f"to read {c['fetching']}, to index {c['indexing']}, waiting for GitHub {c['limited']}")
        print("last check:", time.strftime("%d.%m.%Y", time.localtime(c["checked"])) if c["checked"] else "never")
        return print(*filter(None, (store.meta("state"), store.meta("check"))), sep="\n")
    rows, _vec = find(store, " ".join(args[1:] if cmd == "find" else args))
    if not rows:
        sys.exit("nothing found")
    show(rows)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
