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


def kit_from(res, files, bks, said, images):
    """Claude's choice ({files: [{id, why}], pages: [{book, from, to, why}], say}) as the test's kit: files and pages by what they are, not by id."""
    kit = {"files": [], "pages": [], "say": str(res.get("say") or ""), "said": said, "images": images, "at": dt.date.today().isoformat()}
    for f in res.get("files") or []:
        x = files.get(str(f.get("id")))
        if x and len(kit["files"]) < MOST_FILES and x["url"] not in [y["url"] for y in kit["files"]]:
            kit["files"].append({**x, "why": str(f.get("why") or "")})
    left = MOST_PAGES
    for p in res.get("pages") or []:
        key, b = bks.get(str(p.get("book")), (None, None))
        if not key or not p.get("from"):
            continue
        try:
            ns = B.pages_of(b, f"{p['from']}-{p.get('to') or p['from']}" if str(p.get("to") or p["from"]) != str(p["from"]) else str(p["from"]))[:left]
        except (SystemExit, KeyError, ValueError):
            continue
        ns = [n for n in ns if 1 <= n <= (b.get("pages") or 0)]
        if ns:
            left -= len(ns)
            kit["pages"].append({"book": key, "title": b["title"], "from": ns[0], "to": ns[-1], "label": B.span_label(b, ns), "why": str(p.get("why") or "")})
    return kit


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
    kit = kit_from(res, files, bks, said, images)
    tps = [x for x in res.get("topics") or [] if x in {r["slug"] for r in rows}]
    if not tps and not kit["files"] and not kit["pages"]:
        die("nothing was found for this test: choose its topics yourself")
    with planner.change() as d:
        was = d["tests"].get(t["key"]) or {}
        d["tests"][t["key"]] = {**was, "topics": tps if (said or images) and tps else was.get("topics") or tps, "kit": kit}  # topics you chose stay, unless you said more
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


# ---------------------------------------------------- a conversation about a test --
STOFF = os.path.expanduser("~/.cache/learn/stoff")
MOST_READS = 2  # times Claude may open files or pages before it answers
PREP_SYSTEM = """{tutor}
You and the student prepare for a test in {s}: "{title}" on {date} ({when}; today is {today}). {note} {speak}
This is a chat. First you find out together what the test covers and what of the student's material to study from; then you help them
learn it: explain, quiz them (one question at a time, then wait for their answer), check what they write, say what to do next. Be brief:
a few sentences or a short list, Markdown, formulas in $...$. Never invent what the test covers: say where you have it from (a file, the
homework, what the teacher wrote down, the student) and how sure you are. When you do not know, ask the student (what did the teacher say?
is there a photo of the Stoff?). A test covers what class did since the last one; a file or homework that names the test or its content
(Stoff, Schularbeit, Übungsschularbeit) says it best.

To look inside files and book pages, reply with only this line, and you get them to read (then answer):
READ: F2, F5, B1 S. 34-36
(ids from the list below, at most 4 files and 8 pages at once). Pictures the student pasted are named in their message: read them with the Read tool.

When you know better what the test covers and what to study from, or the student tells you, end your answer with one line
KIT: {{"topics": ["slug"], "files": [{{"id": "F1", "why": "a few words"}}], "pages": [{{"book": "B1", "from": "12", "to": "15", "why": "a few words"}}], "say": "one or two sentences: what it covers, how sure"}}
It replaces the whole choice: at most {files} files and {pages} pages, the ones worth studying from (the Stoff, summaries, worksheets, practice
tests with solutions; the pages that explain it, not a chapter of exercises), topic slugs only from the list. No KIT line when nothing changed.
When you quiz the student: one question at a time, wait, then say briefly what was right and what was missing. After you have checked
three or more of their answers on a topic, end that answer with one line (only then, once per topic and round):
SCORE: [{{"topic": "slug", "score": 0-100, "of": "3 questions"}}]
(how much of it they knew; it counts towards how ready they are, so be fair, not kind).
Last, always, one line with two to four short things the student might say next, in their language, or things to do, as objects:
NEXT: ["Frag mich ab", "Was ist auf S. 34?", {{"do": "make", "label": "Karten + Probetest machen"}}, {{"do": "blurt", "topic": "slug", "label": "Blurt: Säuren"}}]
The things to do: "make" (cards and a practice test from the chosen material: once it is chosen), "cards" (review the cards of a topic,
or of the subject without one), "blurt" (write down what they know of a topic), "sheet" (exercises with solutions on a topic), "learn"
(a topic new to them: guess first, then read). Offer one when it is the right next step, not every time.

=== the topics of {s} (slug: in class) ===
{topics}

=== chosen for this test so far ===
{kit}

=== what there is (ids: files F…, school books B…) ===
{evidence}"""


def save_prep(key, c):
    c["log"] = c["log"][-200:]
    path = planner.prep_path(key)
    with open(f"{path}.{os.getpid()}", "w", encoding="utf-8") as f:
        json.dump({**c, "key": key}, f, ensure_ascii=False)
    os.replace(f"{path}.{os.getpid()}", path)


def kit_text(kit, files, bks):
    """The kit as Claude sees it: by the ids of this turn's list."""
    if not kit:
        return "(nothing yet)"
    ids = {f["url"]: i for i, f in files.items()}
    bid = {k: i for i, (k, _b) in bks.items()}
    out = [f"said: {kit['say']}"] if kit.get("say") else []
    out += [f"- {ids.get(f['url'], '(gone)')} {f['name']}: {f.get('why', '')}" for f in kit.get("files") or []]
    out += [f"- {bid.get(p['book'], p['book'])} {p['title']} S. {p['label']}: {p.get('why', '')}" for p in kit.get("pages") or []]
    out += [f"the student said what comes: {kit['said']}"] if kit.get("said") else []
    return "\n".join(out)


def opened(line, files, bks):
    """READ: F2, B1 S. 34-36 -> (paths for Claude, what was opened: [{name, url} | {name, book, n}], what could not be)."""
    paths, names, missing = [], [], []
    for i in dict.fromkeys(re.findall(r"\bF\d+\b", line))[:4]:
        f = files.get(i)
        try:
            if not f:
                raise E.Refused("", "no such file")
            paths.append(f"- {i} {f['name']}: {E.readable(E.get(f['url']))}")
            names.append({"name": f["name"], "url": f["url"]})
        except (E.Refused, U.Refused) as e:
            missing.append(f"{i} ({e})")
    left = 8
    for m in re.finditer(r"\b(B\d+)\s*(?:S\.|p\.|pp?\.|Seiten?)?\s*(#?[\w]+(?:\s*[-–]\s*#?[\w]+)?)", line):
        key, b = bks.get(m.group(1), (None, None))
        try:
            if not key:
                raise SystemExit
            ns = [n for n in B.pages_of(b, re.sub(r"\s+", "", m.group(2))) if 1 <= n <= (b.get("pages") or 0)][:left]
            for n in ns:
                paths.append(f"- {m.group(1)} S. {B.index_to_label(b, n)}: {B.fetch_page(key, n)[1]}")
            if ns:
                left -= len(ns)
                names.append({"name": f"{b['title']} S. {B.span_label(b, ns)}", "book": key, "n": ns[0]})
        except SystemExit:
            missing.append(f"{m.group(1)} {m.group(2)}")
    return paths, names, missing


DOES = ("make", "cards", "blurt", "sheet", "learn")


def tail(out, slugs=()):
    """Claude's answer split: (the text for the student, the KIT object or None, the NEXT list, the SCORE list). The lines for learn
    are at the end, in any order. NEXT holds texts and {do, topic, label} (things the window does)."""
    kit, nxt, scores = None, [], []
    lines = out.rstrip().splitlines()
    while lines:
        ln = lines[-1].strip()
        m = re.match(r"`*\s*(KIT|NEXT|SCORE):\s*(.+?)\s*`*$", ln)
        if not ln or re.fullmatch(r"```\w*", ln):
            lines.pop()
            continue
        if not m:
            break
        lines.pop()
        kind, val = m.groups()
        if kind == "KIT":
            kit = L.json_from(val)
        elif kind == "SCORE":
            for x in L.json_from(val, list) or []:
                sc = L.score(x.get("score")) if isinstance(x, dict) else None
                if sc is not None and x.get("topic") in slugs:
                    scores.append({"topic": x["topic"], "score": max(0, min(100, int(sc))), "of": str(x.get("of") or "")[:40]})
        else:
            for x in L.json_from(val, list) or []:
                if isinstance(x, dict) and x.get("do") in DOES and (not x.get("topic") or x["topic"] in slugs):
                    nxt.append({"do": x["do"], "topic": str(x.get("topic") or ""), "label": str(x.get("label") or x["do"])[:60]})
                elif isinstance(x, str) and x.strip():
                    nxt.append(x.strip()[:80])
            nxt = nxt[:5]
    out = "\n".join(lines)
    return re.sub(r"\n?```\w*\s*$", "", out).strip(), kit, nxt, scores


def chat(t, msg, images=(), live=False):
    """One turn of the test's conversation: {reply, next, kit (the new one, or None), read}. live: JSON lines as it grows."""
    key, s = t["key"], t["subject"]
    if not s:
        die("the test has no subject: give it one (⋯ › subject)")
    c = planner.load_prep(key)
    images = [p for p in images if os.path.isfile(p)]
    c["images"] = list(dict.fromkeys([*c.get("images", []), *images]))

    def say(**kw):
        if live:
            print(json.dumps(kw, ensure_ascii=False), flush=True)

    def growing(x):
        x = x.lstrip()
        if x and not "READ:".startswith(x[:5]):
            say(text=re.split(r"\n?`*\s*(?:KIT|NEXT|SCORE):", x)[0])

    say(status="going through your material…")
    text, files, bks = evidence(s)
    rows = L.topics(s)
    kit = t.get("kit") or {}
    system = PREP_SYSTEM.format(
        tutor=L.TUTOR, s=s, title=t["title"], date=t["date"], today=dt.date.today(), note=t.get("note") or "", speak=L.speak(s),
        when="today" if t["days"] <= 0 else "tomorrow" if t["days"] == 1 else f"in {t['days']} days", files=MOST_FILES, pages=MOST_PAGES,
        topics="\n".join(f"{r['slug']}: {({'now': 'now', 'done': 'taught'}).get(r['cls'], 'not yet')}" + (" (chosen for the test)" if r["slug"] in [x["slug"] for x in t["rows"]] and not t["guess"] else "")
                         for r in rows) or "(none)",
        kit=kit_text(kit, files, bks), evidence=text or "(no material is known: no eduvidual course, homework or school book of the subject)")
    first = msg + (("\nPictures I pasted (read them): " + ", ".join(images)) if images else "")
    dirs = [d for d in (E.FILES, B.CACHE, STOFF) if os.path.isdir(d)]

    def turn(m):
        out, c["sid"] = L.talk(m, system, c["sid"], ["Read"], dirs, growing if live else None)
        return out.strip()

    try:
        out = turn(first)
    except SystemExit as e:
        if not c["sid"] or "No conversation found" not in str(e):
            raise
        c["sid"] = ""  # claude no longer has it: a new one, told what was said
        said = "\n".join(f"{'Student' if x['who'] == 'me' else 'You'}: {x['text'][:1500]}" for x in c["log"][-10:])
        out = turn(f"What was said before:\n{said}\n\n{first}")
    read = []
    for _ in range(MOST_READS):
        m = re.match(r"`*\s*READ:\s*(.+)", out)
        if not m:
            break
        say(status="opening " + m.group(1).strip("` .")[:80] + "…", text="")
        paths, names, missing = opened(m.group(1), files, bks)
        read += names
        out = turn("Here they are, read each:\n" + ("\n".join(paths) or "(none)") + (f"\nNot available: {', '.join(missing)}" if missing else "")
                   + "\nNow answer the student (with KIT and NEXT lines as said).")
    if out.startswith("READ:"):
        out = "I could not open what I needed: " + (", ".join(x["name"] for x in read) or "nothing came")
    reply, new, nxt, scores = tail(out, {r["slug"] for r in rows})
    if new is not None:
        new = L.fit(new, {"topics": [str], "files": [{"id": str, "why": str}], "pages": [{"book": str, "from": str, "to": str, "why": str}], "say": str})
        tps = [x for x in new["topics"] if x in {r["slug"] for r in rows}]
        new = kit_from(new, files, bks, kit.get("said", ""), list(dict.fromkeys([*kit.get("images", []), *c["images"]])))
        with planner.change() as d:
            was = d["tests"].get(key) or {}
            d["tests"][key] = {**was, "topics": tps or was.get("topics") or [], "kit": new}
    now = int(dt.datetime.now().timestamp())
    c["log"] += [{"who": "me", "text": msg, "t": now, **({"images": images} if images else {})},
                 {"who": "ai", "text": reply, "t": now, "next": nxt, **({"read": read} if read else {}), **({"kit": True} if new is not None else {})}]
    save_prep(key, c)
    for x in scores:  # the quiz in the chat counts like a blurt: mastery, readiness, when the topic is due again
        L.log("events", {"kind": "quiz", "subject": s, "topic": x["topic"], "score": x["score"], "test": t["title"]})
    if scores:
        c["log"][-1]["scores"] = [{**x, "name": next((r["name"] for r in rows if r["slug"] == x["topic"]), x["topic"])} for x in scores]
        save_prep(key, c)
    L.log("events", {"kind": "prep-chat", "subject": s, "topic": "", "test": t["title"]})
    res = {"reply": reply, "next": nxt, "kit": new, "read": read, "scores": c["log"][-1].get("scores", [])}
    say(**res)
    return res


def chat_cmd(args, as_json):
    """learn prepare chat <test> (stdin: {msg, images} or the text), prepare log|forget <test>; in the terminal a conversation."""
    sub, words = args[0], " ".join(args[1:])
    t = the_test(words)
    if sub == "log":
        c = planner.load_prep(t["key"])
        return print(json.dumps({"log": c["log"], "images": c.get("images", [])}, ensure_ascii=False))
    if sub == "forget":
        c = planner.load_prep(t["key"])
        save_prep(t["key"], {"sid": "", "log": [], "images": c.get("images", [])})
        return print(json.dumps({"ok": True}) if as_json else "the conversation about it is forgotten (the material chosen for it stays)")
    live = "--live" in sys.argv
    if as_json or live:
        given = sys.stdin.read() if not sys.stdin.isatty() else ""
        g = json.loads(given) if given.lstrip().startswith("{") else {"msg": given}
        if not str(g.get("msg") or "").strip() and not g.get("images"):
            die("say something")
        res = chat(t, str(g.get("msg") or "").strip() or "(a picture)", [str(p) for p in g.get("images") or []], live)
        return None if live else print(json.dumps(res, ensure_ascii=False))
    print(bold(t["title"]) + f"  {t['date']}  " + dim("(Enter on an empty line ends it)"))
    while True:
        try:
            msg = input(acc("you: ")).strip()
        except (EOFError, KeyboardInterrupt):
            return print()
        if not msg:
            return
        busy("Claude is thinking…")
        res = chat(the_test(t["key"]), msg)
        print(L.pretty(res["reply"]))
        if res["kit"]:
            print(dim(f"material: {len(res['kit']['files'])} files, {len(res['kit']['pages'])} page spans — {res['kit']['say']}"))
        if res["next"]:
            print(dim("  · ".join(res["next"])))


def prepare(args, as_json=False):
    """learn prepare [<subject or test>]: find, then make. The window: `prepare find <key>`, `prepare make` with {key, files, pages} on stdin,
    `prepare chat <key> --live` (the test's conversation), `prepare log|forget <key>`."""
    try:
        if args and args[0] in ("chat", "log", "forget"):
            return chat_cmd(args, as_json)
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

