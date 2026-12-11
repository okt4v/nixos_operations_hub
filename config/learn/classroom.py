"""What your class really does, from everything there is about a subject: the material on eduvidual, homework, tests, the teachers' lesson
entries and the contents of your school books. Two things come out of it: a topic list that follows the class (`learn follow`) and what a
test needs, its topics, files and book pages, then cards and a practice sheet from them (`learn prepare`)."""

import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys

import books as B
import edu as E
import learn as L
import more as M
import planner
import untis as U
from ui import acc, bold, busy, die, dim, known, where_arg

MOST_FILES, MOST_PAGES = 8, 24  # what one test is prepared from


# -------------------------------------------------------------- what there is --
def books_of(s):
    """This school year's books of a subject with their contents: [(key, book, toc)]"""
    reg = {k: b for k, b in B.registry().items() if b.get("subject") == s and b.get("kind") != "web"}
    newest = max((str(b.get("year") or "") for b in reg.values()), default="")
    out = []
    for k, b in reg.items():
        if str(b.get("year") or "") == newest:
            try:
                items = B.toc(k)
            except SystemExit:  # not signed in to digi4school, or offline
                items = []
            out.append((k, B.registry().get(k) or b, [x for x in items if x["n"] > 0]))
    return out


def evidence(s):
    """(text for Claude, {F1: file}, {B1: (key, book)}) of a subject; the text is "" where nothing is known."""
    parts, files, bks = [], {}, {}
    d = planner.courses()
    for c in d["courses"]:
        if c["subject"] != s or not c["live"]:
            continue
        lines = []
        for sec in c["sections"]:
            lines.append(f"## {sec['name']}" + (f": {sec['text'][:300]}" if sec["text"] else ""))
            for m in sec["mods"]:
                t = max([f["t"] for f in m["files"]], default=0)
                line = f"- {m['name'] or m['text'][:200]}" + (f" ({m['kind']}, {dt.date.fromtimestamp(t)})" if t else f" ({m['kind']})")
                if m["name"] and m["text"]:
                    line += ": " + " ".join(m["text"].split())[:200]
                for f in m["files"]:
                    if f["name"].lower().rsplit(".", 1)[-1] in E.READABLE:
                        files[i := f"F{len(files) + 1}"] = f
                        line += f" [{i} {f['name']}]"
                lines.append(line)
        if lines:
            parts.append(f"=== the course on eduvidual: {c['name']} (the date is when a file was last changed) ===\n" + "\n".join(lines)[:24000])
    hw = [f"- for {h['due'] or 'no date'}: {planner.what(h)[:260]}" for h in sorted(planner.homework(), key=lambda h: h["due"] or "") if h["subject"] == s]
    if hw:
        parts.append("=== homework ===\n" + "\n".join(hw[-40:]))
    un = U.cached()
    mine = planner.subject_names(un)
    notes = [f"- {p['date']}: {t}" for p in un.get("periods") or [] if mine.get(p["name"]) == s and (t := (un.get("topics") or {}).get(str(p["id"])))]
    if notes:
        parts.append("=== what the teacher wrote down for the last lessons ===\n" + "\n".join(dict.fromkeys(notes)))
    ex = [f"- {e['date']}: {e['title']} {e['text']}" for e in un.get("exams") or [] if mine.get(e["name"]) == s]
    if ex:
        parts.append("=== tests ===\n" + "\n".join(ex))
    log = [f"- {dt.date.fromtimestamp(e['t'])}: {e['topic']}" for e in L.read_log("events") if e.get("kind") == "lesson" and e.get("subject") == s and e.get("topic")]
    if log:
        parts.append("=== lessons the student put in ===\n" + "\n".join(log[-20:]))
    for k, b, items in books_of(s):
        bks[i := f"B{len(bks) + 1}"] = (k, b)
        lines = [f"{'  ' * x['depth']}{x['title']}: {x['label']}" for x in items if x["depth"] <= 2]
        parts.append(f"=== the school book {i}: {b['title']}, its contents with the printed pages ===\n" + ("\n".join(lines)[:9000] or "(no list of contents)"))
    return "\n\n".join(parts), files, bks


# ------------------------------------------------------- topics that follow class --
def used(s):
    """Topics something of yours hangs on: these never leave the list."""
    out = {c["topic"] for c in L.all_cards() if c["subject"] == s}
    out |= {e["topic"] for k in ("events", "errors") for e in L.read_log(k) if e.get("subject") == s and e.get("topic") and e.get("kind") not in L.BOOKKEEPING}
    for f in glob.glob(os.path.join(glob.escape(os.path.join(L.ROOT, s)), "*.md")):
        out.add(os.path.basename(f)[:-3])
    return out - {"topics", "resources", "mixed"}


def follow(s):
    """The subject's topic list made anew from what class does. {subject, n, new, gone, now, say}"""
    text, _f, _b = evidence(s)
    if not text:
        die(f"nothing is known about {s} yet: no eduvidual course, no homework and no school book has it as its subject")
    old = L.topics(s)
    path = os.path.join(L.ROOT, s, "topics.md")
    state = {"now": "[>] ", "done": "[x] "}
    busy(f"Claude is going through what {s} is doing…")
    res = L.ask({"topics": [{"name": str, "matura": bool, "state": str}], "say": str}, f"""{L.TUTOR}
Make the topic list of the subject "{s}" for this school year from what the class really does. Today is {dt.date.today()}; the school year began
in September and ends in June. {L.speak(s)}
A topic is what one would study and make flashcards on in one or two weeks: not a single worksheet, not a whole year. 8 to 25 of them, in the
order class takes them (what is still to come this year after that, from the book's contents), short names without numbers or teachers' shorthand.
- Keep the exact name of a topic of the present list that still fits. Those marked [matura] all stay, word for word: they are the pool of the final
  exam; add what class does beside them only where none of them covers it.
- The others of the present list are a general starter list: replace them by what class does, where they do not fit.
- state: "now" for what class is on at the moment (at most two), "done" for what it has finished this year or before, "" for the rest. Only say "now" or
  "done" where the material, homework, lesson entries or tests show it; being in the book shows nothing. A topic with a state keeps it unless
  class has clearly moved on.
- The course may hold material of earlier years: that is "done", and worth a topic only if it is still needed. Nothing organisational.
Reply with JSON only: {{"topics": [{{"name": "...", "matura": true, "state": "now|done|"}}], "say": "one short sentence: what class is doing now, and how you can tell"}}

=== the present list ===
{chr(10).join(f"- {state.get(t['cls'], '')}{t['name']}{' [matura]' if t['matura'] else ''}" for t in old) or '(none)'}

{text}""")
    rows, seen = [], set()
    for t in res.get("topics") or []:
        name = " ".join(str(t.get("name") or "").replace("[matura]", "").split()).strip("-* ")
        if name and L.slug(name) not in seen:
            seen.add(L.slug(name))
            rows.append({"name": name, "slug": L.slug(name), "matura": bool(t.get("matura")), "cls": t.get("state") if t.get("state") in state else ""})
    if len(rows) < 3:
        die("no topic list came back")
    was = {t["slug"]: t for t in old}
    for r in rows:  # the pool is what the list says, not what Claude thinks
        r["matura"] = was[r["slug"]]["matura"] if r["slug"] in was else False
    mine = used(s)
    rows += [t for t in old if t["slug"] not in seen and (t["matura"] or t["slug"] in mine)]
    try:
        with open(path, encoding="utf-8") as f:
            before = f.read()
    except OSError:
        before = f"# {planner.title(s)} — Themen\n"
    keep = os.path.join(L.LOG, f"topics-{s}-{dt.datetime.now():%Y%m%d-%H%M%S}.md")
    os.makedirs(L.LOG, exist_ok=True)
    with open(keep, "w", encoding="utf-8") as f:
        f.write(before)
    head = re.split(r"(?m)^\s*[-*]\s", before, maxsplit=1)[0].rstrip()
    with open(path + ".new", "w", encoding="utf-8") as f:
        f.write(head + "\n\n" + "".join(f"- {state.get(r['cls'], '')}{r['name']}{' [matura]' if r['matura'] else ''}\n" for r in rows))
    os.replace(path + ".new", path)
    L.log("events", {"kind": "follow", "subject": s, "n": len(rows)})
    now = {r["slug"] for r in rows}
    return {"subject": s, "n": len(rows), "new": [r["name"] for r in rows if r["slug"] not in was], "gone": [t["name"] for t in old if t["slug"] not in now],
            "now": [r["name"] for r in rows if r["cls"] == "now"], "say": str(res.get("say") or "")}


def back(s):
    """The list as it was before the last `follow`."""
    kept = sorted(glob.glob(os.path.join(glob.escape(L.LOG), f"topics-{glob.escape(s)}-*.md")))
    if not kept:
        die(f"the topics of {s} have not been changed by learn follow")
    shutil.copy(kept[-1], os.path.join(L.ROOT, s, "topics.md"))
    os.unlink(kept[-1])


def follow_cmd(args, as_json=False):
    """learn follow <subject>... | all | undo <subject>"""
    if not args:
        die("learn follow <subject> | all | undo <subject>")
    if args[0] == "undo":
        back(where_arg(args[1] if len(args) > 1 else "", False)[0])
        return print("{}" if as_json else "the list is as it was")
    subs = [s for s in L.subjects() if L.in_space(s, "school")] if args[0] == "all" else [where_arg(a, False)[0] for a in args]
    for s in subs:
        try:
            r = follow(s)
        except SystemExit as e:
            if len(subs) == 1:
                raise
            if e.code not in (None, 0, 1):
                print(e.code)
            continue
        if as_json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            print(f"{bold(s)}  {r['n']} topics, {len(r['new'])} new" + (acc("  now: " + ", ".join(r["now"])) if r["now"] else "") + f"\n  {dim(r['say'])}", flush=True)


# -------------------------------------------------------------- what a test needs --
def the_test(words):
    """A test by its key, its subject or words of its title: the next one that fits."""
    ts = [t for t in planner.tests(60) if t["subject"]]
    w = words.strip()
    hit = next((t for t in ts if t["key"] == w), None) or next((t for t in ts if t["subject"] == known(w)), None) \
        or next((t for t in ts if w and w.lower() in t["title"].lower()), None)
    if not hit:
        die("which test? " + (", ".join(f"{t['title']} ({t['date']})" for t in ts) or "there is none in the calendar or in WebUntis"))
    return hit


def find(t, said="", images=None):
    """Claude picks what the test is about: its topics, files and pages. Kept with the test. said: what you know of it (the Stoff);
    images: pictures of it (a photo of the Stoff on the board, a screenshot of the teacher's message), None: the ones it had."""
    said = said.strip() or (t.get("kit") or {}).get("said", "")
    images = [p for p in ((t.get("kit") or {}).get("images", []) if images is None else images) if os.path.isfile(p)]
    s = t["subject"]
    text, files, bks = evidence(s)
    rows = L.topics(s)
    busy("Claude is looking for what the test is about…")
    res = L.ask({"topics": [str], "files": [{"id": str, "why": str}], "pages": [{"book": str, "from": str, "to": str, "why": str}], "say": str}, f"""{L.TUTOR}
The student has a test in {s}: "{t['title']}" on {t['date']} (today is {dt.date.today()}). {t.get('note') or ''} {L.speak(s)}
{f'What the student knows about it, which decides: {said}' if said else ''}
{'Pictures of what comes, which decide too (read each first: the Stoff as the teacher gave it, a photo, a screenshot): ' + ', '.join(images) if images else ''}
Find out what it covers, and what of their material to study for it. A test covers what class did since the last one; a file or homework that
names the test or its content (Stoff, Schularbeit, Übungsschularbeit) says it best. Choose little and fitting:
- topics: slugs from the list below, the ones the test covers.
- files: at most {MOST_FILES}, by their ids (F1 …), the ones worth studying from: the Stoff, summaries, worksheets, practice tests with solutions. Nothing from earlier tests.
- pages: from the school books (B1 …), printed page numbers, at most {MOST_PAGES} pages in all, the ones that explain it, not a whole chapter of exercises.
- say: two sentences at most: what the test covers and how sure you are. If nothing tells you, say so and choose what class is doing now.
Reply with JSON only: {{"topics": ["slug"], "files": [{{"id": "F1", "why": "in a few words"}}], "pages": [{{"book": "B1", "from": "12", "to": "15", "why": "in a few words"}}], "say": "..."}}

=== the topics ===
{chr(10).join(f"{r['slug']} ({ {'now': 'in class now', 'done': 'taught'}.get(r['cls'], 'not yet')})" for r in rows)}

{text or '(no material is known)'}""", *((["Read"], images) if images else ()))
    slugs = {r["slug"] for r in rows}
    kit = {"files": [], "pages": [], "say": str(res.get("say") or ""), "said": said, "images": images, "at": dt.date.today().isoformat()}
    for f in res.get("files") or []:
        x = files.get(str(f.get("id")))
        if x and len(kit["files"]) < MOST_FILES and x["url"] not in [y["url"] for y in kit["files"]]:
            kit["files"].append({**x, "why": str(f.get("why") or "")})
    left = MOST_PAGES
    for p in res.get("pages") or []:
        key, b = bks.get(str(p.get("book")), (None, None))
        if not key:
            continue
        try:
            ns = B.pages_of(b, f"{p['from']}-{p.get('to') or p['from']}" if str(p.get("to") or p["from"]) != str(p["from"]) else str(p["from"]))[:left]
        except (SystemExit, KeyError, ValueError):
            continue
        ns = [n for n in ns if 1 <= n <= (b.get("pages") or 0)]
        if ns:
            left -= len(ns)
            kit["pages"].append({"book": key, "title": b["title"], "from": ns[0], "to": ns[-1], "label": B.span_label(b, ns), "why": str(p.get("why") or "")})
    tps = [x for x in res.get("topics") or [] if x in slugs]
    if not tps and not kit["files"] and not kit["pages"]:
        die("nothing was found for this test: choose its topics yourself")
    with planner.change() as d:
        was = d["tests"].get(t["key"]) or {}
        d["tests"][t["key"]] = {"topics": tps if (said or images) and tps else was.get("topics") or tps, "kit": kit}  # topics you chose stay, unless you said more
    return kit


def make(t, files, pages, own=()):
    """Cards (one draft per topic) and a practice sheet from the chosen material: ([draft], the sheet's path)."""
    s, srcs, pngs = t["subject"], [], []
    for f in files:
        try:
            srcs.append((f["name"], E.readable(E.get(f["url"]))))
        except (E.Refused, U.Refused) as e:
            print(dim(f"{f['name']}: {e}"), file=sys.stderr)
    for path in own:
        if os.path.isfile(path):
            srcs.append((os.path.basename(path), E.readable(path, os.path.join(E.FILES, "own"))))
    for p in pages:
        for n in range(p["from"], p["to"] + 1):
            pngs.append((f"{p['title']}, page {n}", B.fetch_page(p["book"], n)[1]))
    if not srcs and not pngs:
        die("no material: tick a file or some pages")
    rows = [r for r in L.topics(s) if r["slug"] in [x["slug"] for x in t["rows"]]] or L.topics(s)
    have, by = [c["front"] for c in L.all_cards() if c["subject"] == s], {}
    todo = srcs + pngs
    step = 10
    for i in range(0, len(todo), step):  # more at once and Claude reads them less closely
        part = todo[i:i + step]
        busy(f"Claude is making cards ({i + 1}–{i + len(part)} of {len(todo)})…")
        out = L.claude(f"""{L.TUTOR}
The student has a test in {s}: "{t['title']}" in {t['days']} days. Make flashcards from this material for it, at most {min(8 + 3 * len(part), 30)}. {L.speak(s)}
Read each of these files:
{chr(10).join(f'{name}: {path}' for name, path in part)}
One fact per card, precise questions with one clear answer: the definitions, rules, formulas, words and facts the test can ask for, a few "why" questions as
question ::? model answer; what has to be produced letter by letter (forms, vocabulary) as  front ::= answer; formulas in $...$. Not the exercises themselves.
Skip what exists already:
{chr(10).join(have[-250:]) or '(none yet)'}

Group them: a line  TOPIC: slug  before the cards of each topic, with slugs from this list only: {', '.join(r['slug'] for r in rows)}
Write ONLY these lines and the cards, one per line:  front :: back""", ["Read"], [p for _n, p in part])
        cur = rows[0]["slug"] if rows else "test"
        for ln in out.splitlines():
            m = re.match(r"\W*TOPIC:\s*`?([^\s`*]+)", ln)
            if m:
                cur = m.group(1) if m.group(1) in [r["slug"] for r in rows] else cur
            elif c := L.clean_card(ln):
                by.setdefault(cur, []).append(c)
                have.append(c.split(" ::")[0])
    head = f"{'Für' if L.lang(s) == 'de' else 'For'} {t['title']} ({t['date'][8:]}.{t['date'][5:7]}.)"
    drafts = [{"subject": s, "topic": k, "cards": v, "heading": head} for k, v in by.items()]
    return drafts, sheet(t, todo, rows)


def sheet(t, todo, rows):
    s = t["subject"]
    busy("Claude is writing the practice test…")
    md = M.clean_md(L.claude(f"""{L.TUTOR}
Write a practice test for {s} like the one the student will have: "{t['title']}" on {t['date']}. Topics: {', '.join(r['name'] for r in rows[:12])}. {L.speak(s)}
Read the material; if there is an earlier or practice test in it, take its form, length and kinds of tasks, with new content:
{chr(10).join(f'{name}: {path}' for name, path in todo[:16])}
Points per task in brackets. Markdown for pandoc, maths in $...$, no HTML, no images:
# <title>
<one line: time, total points>
## 1 … (each task)
\\newpage
## Lösungen / Solutions (worked, with the marking points)
Reply with the Markdown only.""", ["Read"], [p for _n, p in todo[:16]]))
    d = os.path.join(L.ROOT, s, "sheets")
    os.makedirs(d, exist_ok=True)
    base = os.path.join(d, f"mixed-{dt.datetime.now():%Y-%m-%d-%H%M}-{L.slug(t['title'])[:40]}.md")
    with open(base, "w", encoding="utf-8") as f:
        f.write(md + "\n")
    L.log("events", {"kind": "sheet-made", "subject": s, "topic": "mixed", "file": base})
    return M.pdf(base, L.lang(s))


def prepare(args, as_json=False):
    """learn prepare [<subject or test>]: find, then make. The window: `prepare find <key>`, `prepare make` with {key, files, pages} on stdin."""
    try:
        if as_json and args and args[0] == "find":
            given = sys.stdin.read() if not sys.stdin.isatty() else ""
            g = json.loads(given) if given.lstrip().startswith("{") else {"said": given}  # the window: {said, images}
            return print(json.dumps(find(the_test(" ".join(args[1:])), str(g.get("said") or ""), g.get("images")), ensure_ascii=False))
        if as_json:
            given = json.loads(sys.stdin.read())
            t = the_test(given["key"])
            kit = (planner.load()["tests"].get(t["key"]) or {}).get("kit") or {"files": [], "pages": []}
            drafts, pdf = make(t, [f for f in kit["files"] if f["url"] in given["files"]], [p for i, p in enumerate(kit["pages"]) if i in given["pages"]], given.get("own") or [])
            return print(json.dumps({"drafts": drafts, "pdf": pdf}, ensure_ascii=False))
        t = the_test(" ".join(args))
        print(bold(t["title"]) + f"  {t['date']}")
        kit = find(t, input("what do you know about it? (the Stoff; Enter: nothing) "))
        print(kit["say"])
        for f in kit["files"]:
            print(f"  {f['name']}  {dim(f['why'])}")
        for p in kit["pages"]:
            print(f"  {p['title']}, S. {p['label']}  {dim(p['why'])}")
        if input("make cards and a practice test from it? [Y/n] ").strip().lower() not in ("", "y", "j"):
            return
        drafts, pdf = make(the_test(t["key"]), kit["files"], kit["pages"])
        for d in drafts:
            L.append_cards(d["subject"], d["topic"], d["cards"], d["heading"])
            print(f"{len(d['cards'])} cards -> {d['subject']}/{d['topic']}")
        print(f"practice test -> {pdf}")
        subprocess.Popen(["xdg-open", pdf], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (E.Refused, U.Refused) as e:
        die(str(e))

