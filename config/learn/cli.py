#!/usr/bin/env python3
"""learn [command] — study: cards (spaced repetition), a daily plan, AI tutor tools, drills.
  learn                      today: the plan, cards due, streak (= learn today)
  learn go [n]               start the next block of the plan (or block n): a focus block + its activity
  learn plan [redo|skip|done|up|down <n>|add <kind> <subject>[/<topic>]]   change today's plan
  learn review [subject[/topic]]   cards due: Space shows the answer, 1 again 2 hard 3 good 4 easy, e edit, q stop
  learn cram <subject>[/topic]     the night before a test: every card of it, the least sure first, due or not
  learn add <subject>/<topic> "front :: back"   a card (or several lines on stdin)
  learn edit [subject[/topic]]     the topic file (cards and notes), or the subject's topics.md
  learn topics [subject]     mastery per topic (Matura topics marked M)
  learn stats                streak, XP, retention, the week ahead, time per subject
  learn err "what went wrong" [concept|memory|careless|method|time] [subject/topic]   the error log
  learn errors [days]        the error log (default 7 days)
School:
  learn untis [week [n]|sync|login|logout]   WebUntis: your lessons with their changes, homework, tests, messages
  learn follow <subject>|all|undo <subject>   the topic list from what class really does (eduvidual, homework, books), with where class is
  learn prepare [subject|test]       what the next test covers: its files and book pages, then cards and a practice test from them
  learn prepare chat [test]          prepare for it in a conversation: Claude finds the material (opens files and book pages), explains, quizzes you
  learn homework [done|todo|rm <n>]  what is to do (WebUntis, eduvidual, yours); done also ticks it in today's plan
  learn homework add <day> <subject> <what>   one that was only said in class (day: 14.1., fri, morgen)
  learn edu [find|get|text <words>|sync|login|logout]   eduvidual: your courses, their material, assignments.
                             get: fetches a file and prints its path (learn cards "$(learn edu get integral skript)" mathe/integralrechnung)
  learn matura               the subjects you plan to take, whether the rules allow it, the days that count (the window: Matura)
  learn aba [log|ai|check|protocol]  your abschließende Arbeit: what is next, the Begleitprotokoll, every use of AI, what the paper lacks
  learn class [<subject>/<topic> [now|done|off]]   what class is doing (topics.md: - [>] now, - [x] taught);
                             the plan reviews today's class topic the same day and studies taught topics first
  learn brief [subject]   tests, lessons, homework: what an AI session reads    learn ai   who answered
  learn lesson <subject> ["what you did"|photos|file|url|-|clip]   today's lesson: notes into the right topic, cards, marked 'now'
  learn seed <subject>/<topic> [n]   starter cards from the curriculum (learn seed <subject>: every taught topic without cards)
  learn vocab <englisch|französisch|latein>[/topic] <file|photo|url|-|clip> [n]   vocabulary from a text, none twice
  learn translate <latein|französisch|englisch> [focus]   a passage to translate, marked per sense unit
  learn lint [subject[/topic]] [fix]   cards that are hard to learn for how they are written; fix: Claude rewrites
Books (digi4school; learn book login once):
  learn book list | open <book> [page] | ask <book> <page> "question" [--draw] | cards <book> <pages> <subject>/<topic> | find <book> <words>
  learn book chat <book> [clear] | release <book> [page] (so the browser can open it) | resume <book>
  learn book sync [book] | audio <book> [track] | offset <book> [n] | add <url> [subject] [title]   (the window: Books)
AI (claude -p; school subjects in German):
  learn cards <file|photo|url|-> <subject>/<topic> [n]   cards from material (PDF, notes, a photo of handwriting)
  learn blurt <subject>/<topic>    write everything you remember; Claude finds what is missing or wrong
  learn feynman <subject>/<topic>  explain it simply; Claude checks for gaps and jargon
  learn grade "<question>" [answer|-]   marks a worded answer
  learn sheet <subject>/<topic> [n]     a practice sheet (PDF, solutions on the last page)
  learn sheet check <subject>/<topic> <answers: photo or file>   marks your solutions to the last sheet
  learn tutor <subject>/<topic>    a Socratic session (asks, never just tells)
  learn find <subject>/<topic>     good resources from the web -> <subject>/resources.md
  learn ocr <photo> <subject>/<topic>   handwritten notes into the topic file
  learn pretest <subject>/<topic>  guess 5 questions before you read up (it makes the reading stick)
  learn sheet mixed [subject]      a mixed sheet over the last 4 weeks, no headings (which method fits?)
  learn essay <deutsch|englisch|französisch> [file]   marked by the Matura criteria, with a revised text
  learn exam <subject> [minutes]   a full mock Matura (PDF);  learn exam check <subject> <photos...>
  learn codecards <file|folder>    cards that train reading your own code
  learn move [symbol]        explain the watchlist's biggest move today; Claude checks the news
  learn coach                the weekly report: what went well, what slipped, three things for next week, settings to accept
Drills:
  learn drill math [basic|decimals|fractions|percent|80in8] [s]   mental maths
  learn drill mm             market making on hidden cards;  learn drill prob|ev|fermi|brain   interview questions
  learn drill conj [fr|la|en] [focus]   conjugation forms to type
  learn problem "<name or url>" [ok|fail]   a coding problem comes back to be solved again;  learn dsa   the Blind 75
Cards: typed answers (front ::= answer), image cards (learn occlude <image> <subject>/<topic>), learn say <lang> <text>,
  learn voices (natural French/English/German voices), learn leeches [fix] (cards that keep failing, rewritten),
  learn optimize (fit the scheduler to your reviews, after about 1000). Before the answer: j unsure k fairly l sure.
Phone and Anki:
  learn export [file]        cards for Anki (File > Import; updates cards imported before)
  learn sync [folder]        swap with the phone page's server (server = in learn.conf; also by itself every 4 hours)
School: learn marks [add <subject> <1-5> [what] [weight] | need <subject> <target>]   your marks and averages
  learn tests | learn test add <date> <subject> ["topics"] [SA|Test]   tests in the calendar (they shape the plan)
  learn suspend|unsuspend <card id>   set a card aside;  learn chat <subject>[/<topic>]   one tutor turn (the window)
  learn nudge morning|evening   the day's notifications (timers; look nudges off stops them)
  learn serve [port]         the phone page here;   learn deploy <user@host> [port]   on your server
Other: learn init (folders and topic lists), learn conf (settings), learn due [--bar], learn json <what>,
  learn rate <id> <1-4> [seconds], learn unrate <id> (takes the last grade back),
  learn app [today|planner|homework|timetable|review|practice|write|tutor|books|courses|aba|matura|topics|cards|images|library|grades|stats] (the window, Super+Ctrl+L)
Files: ~/doc/learn (LEARN_DIR): <subject>/<topic>.md, <subject>/topics.md, learn.conf, .log/.
"""

import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import learn as L  # noqa: E402



class Later:
    """A module loaded when something of it is first used: rate, next and due need none of these (half of a start)."""

    def __init__(self, name):
        self._name = name

    def __getattr__(self, k):
        import importlib
        return getattr(importlib.import_module(self._name), k)


M, P, planner, T, S, B, C, aba, matura = (Later(n) for n in ("more", "practice", "planner", "stats", "school", "books", "classroom", "aba", "matura"))
from ui import TTY, acc, bad, bold, busy, dim, die, editor, editor_cmd, key, known, need_root, ok, sent, wrap, where_arg, written  # noqa: E402


# ------------------------------------------------------------------ today --
def show_today(fresh=False):
    need_root()
    auto_sync()  # the phone's reviews first
    blocks = L.plan(fresh)
    pr = L.progress()
    due, new = L.queue()
    md = L.matura_days()
    head = f"{bold('today')}  {acc(str(len(due)))} due, {len(new)} new  ·  streak {acc(str(pr['streak']))}"
    head += ok(" ✓") if pr["today"] else dim(" (not yet today)")
    head += f"  ·  level {pr['level']} ({pr['xp']} xp)"
    if md is not None:
        head += f"  ·  Matura in {md} days"
    print(head)
    for t in L.tests(14):
        print(f"  {bad('●') if t['days'] <= 3 else acc('●')} {t['title']} {dim(t['date'])} ({t['days']} d)")
    print()
    for b in blocks:
        mark = ok("✓") if b["state"] == "done" else dim("–") if b["state"] == "skipped" else acc(str(b["n"]))
        what = f"{b['subject']}/{b['topic']}" if b["topic"] else (b["subject"] or "all subjects")
        line = f" {mark}  {b['min']:>2}m  {b['kind']:<7} {what}  {dim(b['why'])}"
        print(dim(line) if b["state"] != "todo" else line)
    nxt = next((b for b in blocks if b["state"] == "todo"), None)
    print()
    print(dim(f"learn go: start block {nxt['n']}" if nxt else "all done for today. learn plan add ... for more")
          + dim("  ·  learn plan skip|up|down <n>, redo"))


def do_plan(args):
    if not args:
        return show_today()
    cmd = args[0]
    if cmd == "redo":
        with L.change_plan() as blocks:
            done = [b for b in blocks if b["state"] != "todo"]
            what = lambda b: (b["kind"], b["subject"], b["topic"], b.get("hw"))  # noqa: E731
            gone = {what(b) for b in done}
            blocks[:] = done + [b for b in L.make_plan() if what(b) not in gone]
        return show_today()
    if cmd == "add":
        if len(args) < 3:
            die("learn plan add <review|test|weak|new|code|quant|blurt|sheet|feynman> <subject>[/<topic>] [minutes]")
        s, t = where_arg(args[2], need_topic=False)
        with L.change_plan() as blocks:
            blocks.append({"kind": args[1], "subject": s, "topic": t or "", "state": "todo",
                           "min": int(args[3]) if len(args) > 3 and args[3].isdigit() else int(L.conf()["block"]), "why": "added by you"})
        return show_today()
    hw = None
    with L.change_plan() as blocks:
        # a block by its number, or by its id (b3), which stays the same when another change moves it
        def at(x):
            return next((k for k, b in enumerate(blocks) if b["id"] == x), int(x) - 1 if x.isdigit() and 1 <= int(x) <= len(blocks) else None)

        i = at(args[1]) if len(args) > 1 else None
        if i is None:
            die(f"learn plan {cmd} <block number 1-{len(blocks)}, or its id>")
        if cmd in ("skip", "done", "todo"):
            blocks[i]["state"] = {"skip": "skipped", "done": "done", "todo": "todo"}[cmd]
            if cmd == "done":
                L.log("events", {"kind": "block", "subject": blocks[i]["subject"], "topic": blocks[i]["topic"], "why": blocks[i].get("why", "")})
        elif cmd == "up" and len(args) > 2 and (to := at(args[2])) is not None and to < i:  # learn plan up <n> <m>: to where m is
            blocks.insert(to, blocks.pop(i))
        elif cmd in ("up", "down"):
            js = range(i - 1, -1, -1) if cmd == "up" else range(i + 1, len(blocks))
            j = next((j for j in js if blocks[j]["state"] == "todo"), None)  # past the done ones: a swap with those changes nothing
            if j is not None:
                blocks[i], blocks[j] = blocks[j], blocks[i]
        else:
            die(f"learn plan: no '{cmd}'")
        if blocks[i].get("hw") and cmd in ("done", "todo"):
            hw = blocks[i]["hw"]
    if hw:  # after the change: tick changes the plan file too
        planner.tick([hw], cmd == "done")
    show_today()


def go(args):
    blocks = L.plan()
    if args:
        b = next((x for x in blocks if args[0] in (x["id"], str(x["n"]))), None)
        if not b:
            die(f"learn go <block number 1-{len(blocks)}>")
    else:
        b = next((x for x in blocks if x["state"] == "todo"), None)
        if not b:
            return print("all done for today. learn plan add ... for more")
    subj = b["subject"] or "cards"
    subprocess.run(["focus", str(b["min"]), subj], stderr=subprocess.DEVNULL)
    where = f"{b['subject']}/{b['topic']}" if b["topic"] else b["subject"]
    print(bold(f"block {b['n']}: {b['kind']} {where or 'all'}") + f" — {b['min']} minutes (focus is on)")
    k = b["kind"]
    if k == "review":
        review(where)
    elif k == "recheck" and b["topic"]:
        print(dim("this topic is due again: blurt it (from memory), Claude finds what has faded"))
        blurt(where)
    elif k == "homework":
        print(b["why"])
        if input("done? [Y/n] ").strip().lower() not in ("", "y", "j"):
            return print(dim(f"learn plan done {b['n']} when it is"))
    elif k == "unclear":
        print(acc("you noted: ") + b["why"])
        print(dim("clear it up: ask the tutor, or read and write it into the topic file"))
        if b["topic"]:
            if input("tutor now? [Y/n] ").strip().lower() in ("", "y", "j"):
                return tutor([where])
            subprocess.run([editor_cmd(), L.topic_file(b["subject"], b["topic"])])
    elif k == "mixed":
        M.sheet_mixed([b["subject"]])
    elif k == "cram":
        review(where, cram=True)
    elif k == "class" and b["topic"]:
        if not any(c["subject"] == b["subject"] and c["topic"] == b["topic"] for c in L.all_cards()):
            print(dim("no cards on it yet: put today's lesson in (photos of the board, or type keywords)"))
            if input("the lesson now (Enter), or starter cards from the curriculum (s)? ").strip().lower() == "s":
                S.seed([where])
            else:
                S.lesson([b["subject"]])
        print(dim("now blurt it: what do you remember from class?"))
        blurt(where)
        if any(L.queue(where)):
            review(where)
    elif k == "test" and b.get("do") in ("learn", "sheet") and b["topic"]:
        M.pretest(where) if b["do"] == "learn" else sheet([where])
    elif k in ("test", "weak", "matura") and b["topic"]:
        print(dim("blurt first (what do you remember?), then a practice sheet on what is weak"))
        blurt(where)
        if input("a practice sheet now? [Y/n] ").strip().lower() in ("", "y", "j"):
            sheet([where])
    elif k == "new" and b["topic"]:
        if not L.material(b["subject"], b["topic"]).strip() and shutil.which("claude"):
            M.pretest(where)  # guess first: the reading sticks better
            if input("starter cards from the curriculum too? [y/N] ").strip().lower() in ("y", "j"):
                S.seed([where])
        print(dim(f"read up on it (learn find {where} for resources), write notes and cards into the topic file"))
        r = L.material(b["subject"], b["topic"])
        if not r.strip() and input("find resources first? [Y/n] ").strip().lower() in ("", "y", "j"):
            find(where)
        subprocess.run([editor_cmd(), L.topic_file(b["subject"], b["topic"])])
    elif k == "code":
        print("coding: solve a problem (learn problem \"<name>\" ok|fail logs it), or an exercise (exercism)")
        M.dsa([])
        due, _ = L.queue("coding")
        if due:
            review("coding")
    elif k == "quant":
        drill([random.choice(["prob", "math", "mm", "ev"])])
    elif k == "aba":
        aba.show([])
        input("Enter when you are done with it ")
    elif k in ("blurt", "feynman", "sheet"):
        {"blurt": blurt, "feynman": feynman, "sheet": lambda w: sheet([w])}[k](where)
    with L.change_plan() as now:  # the plan as it is now: it may have changed in the 25 minutes
        for x in now:
            if x["id"] == b["id"]:
                x["state"] = "done"
    if b.get("hw"):
        planner.tick([b["hw"]], True)
    L.log("events", {"kind": "block", "subject": b["subject"], "topic": b["topic"], "why": b.get("why", "")})
    print(ok(f"block {b['n']} done."))
    M.reflect(b)
    print(dim("learn: the plan; learn go: the next one"))


# ----------------------------------------------------------------- review --
def review(where="", cram=False):
    need_root()
    if where:
        where = "/".join(where_arg(where, need_topic=False)).strip("/") if known(where.split("/")[0]) in L.subjects(every=True) else where
    if where and "/" not in where and where not in L.subjects(every=True):
        die(f"no subject '{where}'")
    cards = L.all_cards()
    st = L.states()
    due, new = L.queue(where, cards, st, cram=cram)
    if cram:
        print(acc(f"cram {where}: ") + dim("every card once, the ones you are least sure of first (spacing still counts it)"))
    if not due and not new:
        nxt = min((L.due_at(v) for v in st.values()), default=None)
        return print("nothing due" + (f" (next: {dt.datetime.fromtimestamp(nxt):%a %H:%M})" if nxt else
                                      ". Write cards into a topic file: learn edit <subject>/<topic>"))
    # interleave: a new card after every three due ones, subjects mixed
    random.shuffle(new)
    q, ni = [], 0
    for i, cd in enumerate(due):
        q.append(cd)
        if i % 3 == 2 and ni < len(new):
            q.append(new[ni])
            ni += 1
    q += new[ni:]
    done, again, t_start = 0, 0, time.time()
    kitty = bool(os.environ.get("KITTY_WINDOW_ID"))
    print(dim(f"{len(due)} due, {len(new)} new.  Space: answer, or first how sure: j unsure  k fairly  l sure"
              "  ·  then 1 again 2 hard 3 good 4 easy  ·  a say it  e edit  s skip  q stop"))
    try:
        while q:
            cd = q.pop(0)
            t0 = time.time()
            if cd["kind"] == "image" and not kitty:
                continue  # needs a picture: the app or the phone page show these
            print()
            print(dim(f"{cd['subject']} › {cd['topic']}" + (f" › {cd['section']}" if cd["section"] else "")
                      + f"   ({len(q) + 1} left)"))
            if cd["kind"] == "image":
                M.show_image(cd)
                print(bold("what is under the orange box?"))
            else:
                print(bold(wrap(L.pretty(cd["front"]))))
            g, conf = None, None
            if cd["kind"] == "explain" and TTY:
                print(dim("explain in your words, an empty line ends (Enter alone: just show the answer)"))
                lines = []
                while True:
                    ln = input("› ")
                    if not ln:
                        break
                    lines.append(ln)
                if lines:
                    res = P.grade_answer(cd["front"], "\n".join(lines), cd["back"], cd["subject"])
                    print(acc(f"{res.get('score', '?')}/100") + "  " + wrap(L.pretty(res.get("feedback", ""))))
                    g = res.get("rating")
                print(dim("model answer: ") + wrap(L.pretty(cd["back"])))
            elif cd["kind"] == "typed" and TTY:
                ans = input("› ").strip()
                g = M.typed_mark(ans, cd["back"])
                mark = {3: ok("right"), 2: acc("almost (accents or case)"), 1: bad("not quite")}[g]
                print(f"{mark}  {ok(cd['back'])}" + (dim(f"   you: {ans}") if g < 3 and ans else ""))
            else:
                while True:
                    ch = key()
                    if ch == "a":
                        M.say(cd["front"], cd["subject"])
                        continue
                    break
                if ch in ("q", "\x1b"):
                    break
                if ch == "s":
                    continue
                conf = {"j": 1, "k": 2, "l": 3}.get(ch)
                if conf:
                    print(dim(["", "(unsure)", "(fairly sure)", "(sure)"][conf]))
                print(ok(wrap(L.pretty(cd["back"]))))
            hint = f"   (Enter: {g}" + (", Claude's mark)" if cd["kind"] == "explain" else ")") if g else ""
            print(dim("1 again  2 hard  3 good  4 easy" + hint + "   a say  e edit  q stop"), end="", flush=True)
            while True:
                ch = key()
                if ch in "1234":
                    g = int(ch)
                    break
                if ch in ("\r", "\n") and g:
                    break
                if ch == "a":
                    M.say(cd["back"] if cd["kind"] != "cloze" else cd["front"].replace("[…]", cd["back"]), cd["subject"])
                if ch == "e":
                    subprocess.run([editor_cmd(), f"+{cd['line']}", cd["file"]])
                    print(dim("\n(edited: changes count from the next review)"), end="")
                if ch in ("q", "\x1b"):
                    raise StopIteration
            print("\r\033[K" if TTY else "", end="")
            rec = {"id": cd["id"], "g": g, "s": round(time.time() - t0), "sub": cd["subject"]}
            if conf:
                rec["conf"] = conf
            L.log("reviews", rec)
            done += 1
            if g == 1:
                again += 1
                q.insert(min(len(q), 4), cd)  # back in a few cards
                lapses = st.get(cd["id"], {}).get("lapses", 0) + 1
                print(bad("again: it comes back in a moment")
                      + (acc(f"  · forgotten {lapses} times: a leech. learn leeches fix rewrites it") if lapses >= L.LEECH else ""))
                if cd["id"] in st:
                    st[cd["id"]]["lapses"] = lapses
    except (StopIteration, KeyboardInterrupt, EOFError):
        print()
    mins = (time.time() - t_start) / 60
    print(f"\n{bold(str(done))} reviews in {mins:.0f} min" + (f", {again} again" if again else "") + ". "
          + dim(f"streak {L.progress()['streak']}"))
    subprocess.run(["pkill", "-RTMIN+15", "waybar"], stderr=subprocess.DEVNULL)


def add(args):
    if not args:
        die('learn add <subject>/<topic> "front :: back"')
    s, t = where_arg(args[0])
    lines = [" ".join(args[1:])] if len(args) > 1 else [ln for ln in sys.stdin.read().splitlines() if ln.strip()]
    good = [ln for ln in (L.clean_card(x) for x in lines) if ln]
    if not good:
        die("no card in that: front :: back, front ::: back, question ::? model answer, or {{cloze}}")
    good, have = L.fresh(s, t, good)
    for x in have:
        print(dim(f"you have it already: {x}"))
    if not good:
        return
    path = L.topic_file(s, t)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write(f"# {t.replace('-', ' ').title()}\n\n")
        f.write("\n".join(good) + "\n")
    print(f"{len(good)} card(s) -> {path}")


def edit(args):
    need_root()
    if not args:
        path = os.path.join(L.ROOT, "learn.conf")
    else:
        s, t = where_arg(args[0], need_topic=False)
        path = L.topic_file(s, t) if t else os.path.join(L.ROOT, s, "topics.md")
        if t and not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"# {t.replace('-', ' ').title()}\n\n<!-- notes, and cards: front :: back | front ::: back | "
                        "question ::? model answer | a {{gap}} -->\n\n")
    os.execvp(editor_cmd(), [editor_cmd(), path])


def show_topics(args):
    need_root()
    mast = L.mastery()
    tdue = L.topic_due()
    for s in ([where_arg(args[0], False)[0]] if args else L.subjects()):
        rows = L.topic_table(s, mast)
        if not rows:
            continue
        print(bold(s))
        for r in rows:
            m = r["m"]
            bar = dim("·" * 10) if m is None else (ok if m >= 80 else acc if m >= 50 else bad)("█" * round(m / 10)) + dim("·" * (10 - round(m / 10)))
            cards = f"{r['cards'] or 0} cards" + (f", {r['due']} due" if r["due"] else "")
            td = tdue.get((s, r["slug"]))
            again = (acc("  blurt again now") if td["due"] < L.day_start() + L.DAY else dim(f"  again {dt.date.fromtimestamp(td['due']):%d.%m}")) if td else ""
            print(f"  {acc('M') if r['matura'] else ' '} {bar} {('–' if m is None else str(m) + '%'):>4}  {r['slug']:<44} {dim(cards)}{again}")
        print()


def stats(as_json=False):
    need_root()
    pr = L.progress()
    rs = L.retention_stats()
    tw = L.tracked(7)
    errs = [e for e in L.read_log("errors") if e["t"] > L.NOW - 7 * L.DAY]
    data = {**{k: v for k, v in pr.items() if k != "days"}, **rs, "week": tw, "errors": len(errs),
            "confidence": L.calibration(), "drills": L.drill_best(), "leeches": len(L.leeches()),
            "matura": L.matura_days(), "heat": [pr["days"].get((dt.date.today() - dt.timedelta(days=i)).isoformat(), 0)
                                                 for i in range(83, -1, -1)]}
    if as_json:
        return print(json.dumps(data))
    print(f"{bold('level')} {pr['level']}  {pr['xp']} xp ({pr['next'] - pr['xp']} to the next)  ·  "
          f"streak {acc(str(pr['streak']))} (best {pr['best']})")
    print(f"{bold('cards')} {rs['learned']} learned, {rs['mature']} mature (21+ days)  ·  remembered "
          + (acc(f"{rs['retention']}%") + dim(f" of {rs['checked']} (30 days)") if rs["retention"] is not None else dim("–")))
    days = ["today"] + [(dt.date.today() + dt.timedelta(days=i)).strftime("%a") for i in range(1, 7)]
    print(bold("ahead ") + "  ".join(f"{d} {n}" for d, n in zip(days, rs["forecast"])))
    if tw:
        print(bold("week  ") + "  ".join(f"{k} {v // 60}h{v % 60:02d}" for k, v in sorted(tw.items(), key=lambda kv: -kv[1])))
    heat = " ▁▂▃▄▅▆▇█"
    print(bold("12 wk ") + "".join(heat[min(8, (n + 9) // 10)] if n else dim("·") for n in data["heat"]))
    cal = L.calibration()
    if any(v["n"] for v in cal.values()):
        print(bold("sure? ") + "  ".join(f"{name} → knew it {v['ok']}% ({v['n']})" for name, v in
                                         zip(("unsure", "fairly", "sure"), cal.values()) if v["n"])
              + dim("  (well calibrated: unsure low, sure near 100)"))
    best = L.drill_best()
    if best:
        print(bold("drills") + "  ".join(f" {k.replace('mental-', '')} best {v['best']} last {v['last']}" for k, v in best.items()))
    lc = L.leeches()
    if lc:
        print(bold("leech ") + f"{len(lc)} cards keep failing: learn leeches fix")
    if errs:
        print(bold("errors") + f" {len(errs)} this week: learn errors")


def err(args):
    if not args:
        die('learn err "what went wrong" [concept|memory|careless|method|time] [subject/topic]')
    why, s, t = "", "", ""
    for a in args[1:]:
        if a in L.WHY:
            why = a
        elif "/" in a or known(a) in L.subjects(every=True):
            s, t = where_arg(a, need_topic=False)
    if not why and TTY:
        print(dim("why? c concept (did not understand)  m memory (forgot)  k careless  t method  z time  Enter: skip"))
        why = {"c": "concept", "m": "memory", "k": "careless", "t": "method", "z": "time"}.get(key(), "")
    L.add_error(args[0], why, s, t)
    print(f"logged{' (' + why + ')' if why else ''}. " + dim("learn errors: the log; the weekly review shows it"))


def errors(args, as_json=False, space=""):
    days = int(args[0]) if args and args[0].isdigit() else 7
    es = [e for e in L.read_log("errors") if e["t"] > L.NOW - days * L.DAY and L.in_space(e.get("subject"), space)]
    if as_json:
        return print(json.dumps(es[::-1], ensure_ascii=False))
    if not es:
        return print(f"no errors logged in {days} days. learn err \"...\" when something goes wrong")
    by = {}
    for e in es:
        by[e.get("why") or "?"] = by.get(e.get("why") or "?", 0) + 1
    print(bold(f"{len(es)} errors, {days} days: ") + "  ".join(f"{k} {v}" for k, v in sorted(by.items(), key=lambda kv: -kv[1])))
    for e in es[::-1]:
        when = dt.datetime.fromtimestamp(e["t"]).strftime("%a %d.%m")
        where = f"{e['subject']}/{e['topic']}" if e.get("topic") else e.get("subject", "")
        print(f"  {dim(when)} {acc(e.get('why') or '?'):<10} {wrap(L.pretty(e['what']))}  {dim(where)}")


# --------------------------------------------------------------------- AI --
def grade(args):
    if not args:
        die('learn grade "<question>" [answer|-]')
    q = args[0]
    ans = sys.stdin.read() if len(args) > 1 and args[1] == "-" else " ".join(args[1:]) if len(args) > 1 else editor(f"%% {q}\n%% your answer below; lines starting with %% are ignored\n\n",
                                                                                                         again=f'learn grade "{q}" - <{{path}}')[0]
    res = P.grade_answer(q, ans, "", "deutsch" if re.search(r"[äöüß]|\b(der|die|das|und|ist)\b", q, re.I) else "coding")
    print(acc(f"{res.get('score', '?')}/100") + "  " + wrap(L.pretty(res.get("feedback", ""))))
    for m in res.get("missing", []):
        print(dim("  missing: ") + m)
    for w in res.get("wrong", []):
        print(bad("  wrong: ") + w)
    L.log("events", {"kind": "grade", "score": res.get("score")})
    sent()


def check_text(kind, where, text, secs, yes=False, as_json=False, text_file=None):
    """The shared end of blurt and feynman: send, show, log, offer cards for the gaps."""
    s, t = where
    mat = L.material(s, t)
    if kind == "blurt":
        task = f"""The student wrote down everything they remember about the topic "{t}" ({s}) without looking (a "blurt").
Compare it with their own material below (and, where it is thin, with what the Austrian AHS curriculum expects).
Find what they got right, what important points are missing, and what is wrong."""
    else:
        task = f"""The student explained the topic "{t}" ({s}) in simple words, as to a 12-year-old (the Feynman technique).
Check it: where is it wrong, where do they hide behind jargon or skip a step, which part of the explanation is
vague (a sign they do not understand it yet)? Their material is below."""
    prompt = f"""{L.TUTOR}
{task} {L.speak(s)}

=== their material ===
{mat or '(no notes yet: judge against the curriculum)'}

=== what they wrote ({round(secs / 60)} minutes) ===
{text}

Reply with JSON only:
{{"score": 0-100 (how complete and correct), "right": ["short points they got right"], "missing": ["important points
missing, most important first"], "wrong": [{{"said": "what they wrote", "correct": "what is right"}}],
"feedback": "three to five sentences: the big picture, what to study next",
"cards": ["flashcards for the missing and wrong points, in the form  front :: back  (or  question ::? model answer
for things to explain); at most 8"]}}"""
    busy("Claude is reading it…")
    res = L.ask({"score": "score", "right": [str], "missing": [str], "wrong": [{"said": str, "correct": str}], "feedback": str, "cards": [str]}, prompt)
    if res["score"] is None and not res["feedback"]:
        res["feedback"] = "(no answer I could read)"
    out_dir = os.path.join(L.ROOT, s, "blurts")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{t}-{kind}-{dt.datetime.now():%Y-%m-%d-%H%M}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# {kind}: {t} ({dt.date.today()})\n\n{text}\n\n## Feedback ({res.get('score')}/100)\n\n{res.get('feedback', '')}\n\n")
        for k in ("right", "missing"):
            if res.get(k):
                f.write(f"### {k}\n" + "".join(f"- {x}\n" for x in res[k]) + "\n")
        if res.get("wrong"):
            f.write("### wrong\n" + "".join(f"- {w.get('said')} → {w.get('correct')}\n" for w in res["wrong"]) + "\n")
    L.log("events", {"kind": kind, "subject": s, "topic": t, "score": res.get("score"), "file": path})
    sent(text_file)
    for w in res.get("wrong") or []:
        L.add_error(f"{w.get('said')} → {w.get('correct')}", "concept", s, t, kind)
    cards = [x for x in (L.clean_card(x) for x in res.get("cards") or []) if x]
    if as_json:
        if yes and cards:
            L.append_cards(s, t, cards, f"Aus dem {kind} ({dt.date.today()})" if L.lang(s) == "de" else f"From the {kind} ({dt.date.today()})")
        return print(json.dumps({**res, "file": path, "cards": cards}, ensure_ascii=False))
    print(f"{bold(kind)} {acc(str(res.get('score')) + '/100')}  " + dim(path))
    print(wrap(res.get("feedback", "")))
    for x in res.get("right") or []:
        print(ok("  ✓ ") + x)
    for x in res.get("missing") or []:
        print(acc("  + ") + x)
    for w in res.get("wrong") or []:
        print(bad("  ✗ ") + f"{w.get('said')}  →  {w.get('correct')}")
    if cards:
        print(bold(f"\n{len(cards)} cards for the gaps:"))
        for x in cards:
            print("  " + x)
        if yes or input("add them? [Y/n] ").strip().lower() in ("", "y", "j"):
            p = L.append_cards(s, t, cards, f"Aus dem {kind} ({dt.date.today()})" if L.lang(s) == "de" else f"From the {kind} ({dt.date.today()})")
            print(dim(f"-> {p}"))


def blurt(where, text_file=None, yes=False, as_json=False):
    s, t = where_arg(where) if isinstance(where, str) else where
    if text_file:
        with open(text_file, encoding="utf-8") as f:
            text, secs = written(f.read()), 0
    else:
        text, secs = editor(f"%% Blurt: {t} ({s})\n%% Write down EVERYTHING you know about it, without looking: facts, "
                            "formulas, examples, connections.\n%% Save and quit when done. Lines starting with %% are ignored.\n\n",
                            again=f"learn blurt {s}/{t} --text-file={{path}}")
    if len(text) < 20:
        die("too little to check (nothing written?)")
    check_text("blurt", (s, t), text, secs, yes, as_json, text_file)


def feynman(where, text_file=None, yes=False, as_json=False):
    s, t = where_arg(where) if isinstance(where, str) else where
    if text_file:
        with open(text_file, encoding="utf-8") as f:
            text, secs = written(f.read()), 0
    else:
        text, secs = editor(f"%% Feynman: {t} ({s})\n%% Explain it as you would to a 12-year-old: simple words, no jargon, "
                            "an example. Where you get stuck is what to study.\n\n", again=f"learn feynman {s}/{t} --text-file={{path}}")
    if len(text) < 20:
        die("too little to check")
    check_text("feynman", (s, t), text, secs, yes, as_json, text_file)


def is_media(p):
    return p.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".heic"))


def pick_topic(s):
    """For a prompt that has to find the topic itself."""
    return "First line: TOPIC: and the slug of the topic the material belongs to, from this list (a new short name only if none fits): " + ", ".join(t["slug"] for t in L.topics(s))


def cards_from(args, as_json=False, draft=False, given=None):
    """given: the text itself (learn grab), which a free model may turn into cards."""
    if len(args) < 2:
        die("learn cards <file|photo|url|-> <subject>/<topic> [how many]")
    src, (s, t) = args[0], where_arg(args[1], need_topic=not draft)
    n = int(args[2]) if len(args) > 2 and args[2].isdigit() else 15
    tools, files, body = [], [], ""
    if given is not None:
        body = given
    elif src == "-":
        body = sys.stdin.read()
    elif src == "clip":
        body = subprocess.run(["wl-paste", "-n"], capture_output=True, text=True).stdout
    elif re.match(r"https?://", src):
        tools, body = ["WebFetch"], f"(read this page: {src})"
    elif os.path.exists(src):
        if is_media(src):
            tools, files = ["Read"], [src]
            body = f"(read the file {os.path.abspath(src)}: a document or a photo of notes, possibly handwritten)"
        else:
            with open(src, encoding="utf-8", errors="replace") as f:
                body = f.read()[:60000]
    else:
        die(f"no such file: {src}")
    existing = "\n".join(c["front"] for c in L.all_cards() if c["subject"] == s and t in ("", c["topic"]))
    prompt = f"""{L.TUTOR}
Make at most {n} flashcards for {f'the topic "{t}" ({s})' if t else s} from the material below. {L.speak(s)}
{'' if t else pick_topic(s)}
Rules for good cards: one fact per card; precise questions with one clear answer; definitions and formulas as cloze
or front/back; "why" and "explain" questions as  question ::? model answer  (at most a quarter of them); no cards
on trivia; keep formulas in $...$. Do not repeat cards that exist already:
{existing or '(none yet)'}

Write ONLY the cards, one per line, each in one of these forms:
front :: back
question ::? model answer
a sentence with a {{{{gap}}}} to fill in

=== material ===
{body}"""
    busy("Claude is making cards…")
    out = L.claude(prompt, tools, files, free=s if given is not None else None)
    cards = [x for x in (L.clean_card(ln) for ln in out.splitlines()) if x]
    if not cards:
        die("no cards came back:\n" + out[:500])
    if given is not None:
        return B.drafted(s, t, out, cards, f"Karten aus einer Markierung ({dt.date.today()})" if L.lang(s) == "de" else f"Cards from a selection ({dt.date.today()})")
    name = {"-": "Text", "clip": "Zwischenablage"}.get(src, os.path.basename(src.rstrip("/")))
    head = (f"Karten aus {name} ({dt.date.today()})" if L.lang(s) == "de" else f"Cards from {name} ({dt.date.today()})")
    if draft:
        return jdump(B.drafted(s, t, out, cards, head))
    path = L.append_cards(s, t, cards, head)
    if as_json:
        return print(json.dumps({"cards": cards, "file": path}, ensure_ascii=False))
    for x in cards:
        print("  " + x)
    print(f"{len(cards)} cards -> {path}  " + dim("(learn edit " + f"{s}/{t} to fix or delete some)"))


def sheet(args):
    if args and args[0] == "check":
        return sheet_check(args[1:])
    if not args:
        die("learn sheet <subject>/<topic> [number of tasks]")
    s, t = where_arg(args[0])
    n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 6
    weak = [e["what"] for e in L.read_log("errors") if e.get("subject") == s and e.get("topic") == t][-8:]
    style = {"mathe": "like the Austrian SRP (Mathematik-Matura): some Teil-1 tasks (Grundkompetenzen, short) and one "
             "Teil-2 task with several parts",
             "deutsch": "like the SRP Deutsch: a task with a text type (Textsorte), its operators and word count",
             "englisch": "like the Austrian English Matura: language-in-use and a writing task with word count",
             "latein": "translation and grammar tasks like the Latin Matura",
             "französisch": "tasks like the French Matura (B1): grammar, vocabulary, a short writing task",
             "coding": "programming tasks: small functions to write, predict-the-output, complexity questions",
             "quant": "quant problems: calculations, probability, short derivations, interview-style questions"
             }.get(s, "exam-style tasks, from easy to hard")
    prompt = f"""{L.TUTOR}
Make a practice sheet with {n} tasks on "{t}" ({s}), {style}. {L.speak(s)}
Order from easy to hard. Points per task in brackets. Use the student's material (below) so the tasks fit what they
learned. {('They recently got these wrong, so include tasks on them: ' + '; '.join(weak)) if weak else ''}

Write Markdown for pandoc (maths in $...$ and $$...$$, no HTML). Structure exactly:
# <title>
<one line: topic, time to allow, total points>
## Aufgabe 1 / Task 1 ... (each task)
\\newpage
## Lösungen / Solutions
(full worked solutions, with the marking points)

=== their material ===
{L.material(s, t)[:15000] or '(none: use the curriculum)'}"""
    busy("Claude is writing the sheet…")
    md = L.claude(prompt)
    md = re.sub(r"^```(?:markdown|md)?\s*\n|\n```\s*$", "", md.strip())
    out_dir = os.path.join(L.ROOT, s, "sheets")
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, f"{t}-{dt.datetime.now():%Y-%m-%d-%H%M}")
    with open(base + ".md", "w", encoding="utf-8") as f:
        f.write(md + "\n")
    pdf = base + ".pdf"
    engine = "xelatex" if shutil.which("xelatex") else None
    if engine and shutil.which("pandoc"):
        p = subprocess.run(["pandoc", base + ".md", "-o", pdf, f"--pdf-engine={engine}", "-V", "geometry:margin=2cm",
                            "-V", "mainfont=DejaVu Sans", "-V", f"lang={'de-AT' if L.lang(s) == 'de' else 'en'}"],
                           capture_output=True, text=True)
        if p.returncode != 0:
            print(dim("PDF failed, the Markdown is there: " + p.stderr.strip()[-300:]))
            pdf = base + ".md"
    else:
        pdf = base + ".md"
    L.log("events", {"kind": "sheet-made", "subject": s, "topic": t, "file": base + ".md"})
    print(f"sheet -> {pdf}\n" + dim(f"solve it on paper, then: learn sheet check {s}/{t} <photo of your solutions>"))
    subprocess.Popen(["xdg-open", pdf], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def sheet_check(args, as_json=False):
    if len(args) < 2:
        die("learn sheet check <subject>/<topic> <photo or file of your solutions> [sheet.md]")
    s, t = where_arg(args[0])
    ans = args[1]
    if not os.path.exists(ans):
        die(f"no such file: {ans}")
    d = os.path.join(L.ROOT, s, "sheets")
    # <topic>-<date>-<time>.md: "vektoren" must not find the sheets of "vektoren-in-der-ebene"
    sheets = sorted(f for f in os.listdir(d) if re.fullmatch(re.escape(t) + r"-\d{4}-\d\d-\d\d-\d{4}.*\.md", f)) if os.path.isdir(d) else []
    sh = args[2] if len(args) > 2 else (os.path.join(d, sheets[-1]) if sheets else None)
    if not sh:
        die(f"no sheet for {s}/{t} yet: learn sheet {s}/{t}")
    prompt = f"""{L.TUTOR}
Mark the student's solutions to the practice sheet {sh} (it contains the solutions at the end). Their work is in
{os.path.abspath(ans)} (read it; it may be a photo of handwriting). {L.speak(s)}
For each task: points given / possible, what was right, the exact mistake if any, and why it happened (concept,
method, careless). Then a total.
Reply with JSON only: {{"score": 0-100, "tasks": [{{"task": "1", "points": "3/4", "comment": "..."}}],
"mistakes": [{{"what": "...", "why": "concept|method|careless|memory"}}], "feedback": "what to practise next",
"cards": ["front :: back cards for the mistakes, at most 5"]}}"""
    busy("Claude is marking…")
    res = L.ask({"score": "score", "tasks": [{"task": str, "points": str, "comment": str}], "mistakes": [{"what": str, "why": str}], "feedback": str, "cards": [str]}, prompt, ["Read"], [sh, ans])
    L.log("events", {"kind": "sheet", "subject": s, "topic": t, "score": res.get("score"), "file": sh})
    for m in res.get("mistakes") or []:
        L.add_error(m.get("what", ""), m.get("why", ""), s, t, "sheet")
    if as_json:
        return print(json.dumps(res, ensure_ascii=False))
    print(bold("sheet ") + acc(f"{res.get('score')}/100"))
    for tk in res.get("tasks") or []:
        print(f"  {tk.get('task'):>3}  {acc(tk.get('points', '')):<8} {wrap(tk.get('comment', ''))}")
    print(wrap(res.get("feedback", "")))
    cards = [x for x in (L.clean_card(x) for x in res.get("cards") or []) if x]
    if cards and input(f"add {len(cards)} cards for the mistakes? [Y/n] ").strip().lower() in ("", "y", "j"):
        print(dim("-> " + L.append_cards(s, t, cards, f"Fehler aus dem Übungsblatt ({dt.date.today()})")))


def tutor(args):
    s, t = where_arg(args[0] if args else "")
    L.log("events", {"kind": "tutor", "subject": s, "topic": t})
    sysprompt = f"""{L.TUTOR}
You are a Socratic tutor for the topic "{t}" ({s}). {L.speak(s)}
Never just give the answer. Ask one question at a time, starting from what the student already knows, and lead
them to the idea with hints. When they are wrong, ask a question that shows the contradiction. Every few
exchanges, have them summarise in their own words. When they have it, give a harder question or a transfer task.
If they say "card", write a flashcard for the last point (front :: back) and append it to {L.topic_file(s, t)}.
Their material:
{L.material(s, t)[:20000] or '(none yet)'}"""
    first = ("Hallo! Frag mich ab — beginne mit einer Frage, was ich schon weiß." if L.lang(s) == "de"
             else "Hi! Quiz me, start by finding out what I already know.")
    args2 = ["claude", "--append-system-prompt", f"{sysprompt}\n{L.GERMAN}", "--add-dir", os.path.join(L.ROOT, s)]
    if L.claude_model():
        args2 += ["--model", L.claude_model()]
    os.execvp("claude", args2 + [first])


def find(where):
    s, t = where_arg(where) if isinstance(where, str) else where
    prompt = f"""{L.TUTOR}
Find the best free resources to learn "{t}" ({s}) for a 7th-year AHS student{' in Austria (German-language sources first, e.g. mathago, Matura task pools of the BMBWF / aufgabenpool.at, serlo, simpleclub, Studyflix)' if L.lang(s) == 'de' else ''}{', aiming at quant finance' if s == 'quant' else ''}.
Search the web. Pick 5–8: one clear explanation (text), one good video, practice problems with solutions, and one
deeper resource. Check that links work.
Write Markdown only: a list, each line  - [title](url) — what it is, why it is good, how long it takes"""
    busy("Claude is searching…")
    out = L.claude(prompt, ["WebSearch", "WebFetch"])
    path = os.path.join(L.ROOT, s, "resources.md")
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n## {t} ({dt.date.today()})\n\n{out}\n")
    print(out + "\n" + dim(f"-> {path}"))


def ocr(args):
    if len(args) < 2:
        die("learn ocr <photo> <subject>/<topic>")
    img, (s, t) = args[0], where_arg(args[1])
    if not os.path.exists(img):
        die(f"no such file: {img}")
    prompt = f"""Read {os.path.abspath(img)}: photographed or scanned notes, possibly handwritten. Transcribe them into clean
Markdown: headings, lists, maths in $...$, tables where there are tables. Keep the student's language. Mark words
you cannot read as [?]. Then, after a line '---cards---', write up to 10 flashcards (front :: back) for the key
points. Output only that."""
    busy("Claude is reading the photo…")
    out = L.claude(prompt, ["Read"], [img])
    notes, _, cards = out.partition("---cards---")
    path = L.topic_file(s, t)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n## Notizen aus {os.path.basename(img)} ({dt.date.today()})\n\n{notes.strip()}\n")
    cl = [x for x in (L.clean_card(ln) for ln in cards.splitlines()) if x]
    print(notes.strip()[:1500])
    if cl:
        L.append_cards(s, t, cl, f"Karten aus {os.path.basename(img)}")
    print(dim(f"-> {path} ({len(cl)} cards)"))


# ----------------------------------------------------------------- drills --
def drill(args):
    kind = args[0] if args else "math"
    if kind == "math":
        mode = next((a for a in args[1:] if not a.isdigit()), "basic")
        secs = next((int(a) for a in args[1:] if a.isdigit()), 120)
        return M.drill_math(mode, secs)
    if kind == "mm":
        return M.drill_mm(args[1:])
    if kind == "conj":
        return M.conj(args[1:])
    if kind not in P.ASK:
        die("learn drill [math [basic|decimals|fractions|percent|80in8] [seconds]|mm|conj [fr|la|en]|prob|fermi|ev|brain]")
    rounds, total = 0, 0
    while True:
        busy("Claude is thinking of a question…")
        q = P.question(kind)
        print(bold("\n" + wrap(L.pretty(q["q"]))))
        t0 = time.time()
        ans = input(dim("your answer (h hint, Enter skip, q stop)") + "\n› ").strip()
        if ans == "h":
            print(dim(wrap(L.pretty(q.get("hint", "")))))
            ans = input("› ").strip()
        if ans == "q":
            break
        if ans:
            busy("marking…")
        res = P.mark(q, ans, round(time.time() - t0))
        if ans:
            print((ok("right") if res["correct"] else bad("not quite")) + f" ({res['score']}/100, {res['secs']}s)\n" + wrap(L.pretty(res["feedback"])))
        print(acc("\nanswer: ") + wrap(L.pretty(q["answer"])))
        for i, st in enumerate(q["steps"], 1):
            print(dim(f"{i}. ") + wrap(L.pretty(st)))
        rounds += 1
        total += res["score"]
        if input(dim("\nanother? [Y/n] ")).strip().lower() not in ("", "y", "j"):
            break
    if rounds:
        print(f"{rounds} question(s), average {total // rounds}/100")


def problem(args):
    if not args:
        die('learn problem "<name or url>" [ok|fail]')
    name, res = args[0], (args[1] if len(args) > 1 else "")
    if res not in ("ok", "fail"):
        res = "ok" if input("solved it? [y/n] ").strip().lower() in ("y", "j") else "fail"
    idea = input("the key idea, in one line (what makes it work): ").strip() or "?"
    P.log_problem(name, res, idea)
    print(f"logged ({res}); it comes back " + ("in a few days" if res == "ok" else "soon"))


# ----------------------------------------------------------- export, sync --
def export(args):
    path = os.path.expanduser(args[0]) if args else os.path.join(L.ROOT, "anki-export.txt")

    def h(s):  # Anki: maths as \( \) and \[ \] (MathJax), lines as <br>
        s = re.sub(r"\$\$(.+?)\$\$", r"\\[\1\\]", s, flags=re.S)
        s = re.sub(r"\$(.+?)\$", r"\\(\1\\)", s)
        return s.replace("\t", " ").replace("\n", "<br>")

    cards = L.all_cards()
    with open(path, "w", encoding="utf-8") as f:
        f.write("#separator:tab\n#html:true\n#guid column:1\n#notetype column:2\n#deck column:3\n#tags column:6\n")
        for cd in cards:
            deck = f"learn::{cd['subject']}::{cd['topic']}"
            f.write("\t".join([cd["id"], "Basic", deck, h(cd["front"]), h(cd["back"]), f"learn {cd['kind']}"]) + "\n")
    print(f"{len(cards)} cards -> {path}\n" + dim("Anki: File > Import, pick the file (cards imported before are updated, not doubled)"))


WEB_FILES = ("learn.py", "formulas.py", "router.py", "planner.py", "untis.py", "edu.py", "web.py")  # what web.py imports, and what they import


def own_logs():
    """This device's own files in .log: its logs and plans. The exact names: "hub" must not take "dev-hub"'s."""
    return sorted(f for f in (os.listdir(L.LOG) if os.path.isdir(L.LOG) else [])
                  if re.fullmatch(rf"(?:[a-z]+|plan-\d{{4}}-\d\d-\d\d)-{re.escape(L.DEVICE)}\.jsonl?", f))


def sync(quiet=False, srv=None):
    """Swap with the phone page's server (or a folder: srv). Each side sends only its own files, so a newer copy is never
    replaced by an older one: first the others' logs come here (not this device's, unless it has lost its own), then this
    device's go there, logs only by appending (a longer copy there is left alone)."""
    srv = srv or L.conf()["server"]
    if not srv:
        die("no server: set  server = user@host:path  in learn.conf (learn conf), or learn deploy <user@host>")
    if not shutil.which("rsync"):
        die("rsync is missing")
    root, dst = L.ROOT.rstrip("/") + "/", srv.rstrip("/") + "/"
    remote = ":" in srv.split("/")[0]
    ssh = ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes"]
    rs = ["rsync", "-a", "-z"] + (["-e", " ".join(ssh)] if remote else [])
    if remote:
        if subprocess.run(ssh + [srv.split(":")[0], "mkdir", "-p", srv.split(":", 1)[1] + "/.log"], capture_output=True).returncode != 0:
            die(f"cannot reach {srv.split(':')[0]}")
    else:
        os.makedirs(dst + ".log", exist_ok=True)
    os.makedirs(L.LOG, exist_ok=True)
    mine = own_logs()
    steps = [(rs + ["--delete", "--exclude", ".log", "--exclude", "*.pdf", root, dst], None),
             (rs + [x for f in mine for x in ("--exclude", f)] + ["--include", "*.jsonl", "--exclude", "*", dst + ".log/", root + ".log/"], None),
             (rs + ["--append-verify", "--files-from=-", root + ".log/", dst + ".log/"], "\n".join(f for f in mine if f.endswith(".jsonl"))),
             (rs + ["--files-from=-", root + ".log/", dst + ".log/"], "\n".join(f for f in mine if f.endswith(".json")))]
    for cmd, given in steps:
        if subprocess.run(cmd, input=given, text=True, stdout=subprocess.DEVNULL).returncode != 0:
            die("sync failed: " + " ".join(cmd))
    with open(os.path.join(L.LOG, "synced"), "w") as f:
        f.write(dt.datetime.now().isoformat())
    if not quiet:
        print(f"synced with {srv}")


def auto_sync(hours=4):
    """The phone's reviews come over by themselves: from learn and the WebUntis timer, when the last sync is that old."""
    if not L.conf()["server"]:
        return
    try:
        if time.time() - os.path.getmtime(os.path.join(L.LOG, "synced")) < hours * 3600:
            return
    except OSError:
        pass
    try:
        sync(quiet=True)
    except SystemExit:
        print(dim("(could not reach the phone page's server; learn sync later)"), file=sys.stderr)


def deploy(args):
    if not args:
        die("learn deploy <user@host> [port]   (the host needs python3 and rsync; systemd for the service)")
    host, port = args[0], (args[1] if len(args) > 1 else "8765")
    here = os.path.dirname(os.path.realpath(__file__))
    app = ".local/share/learn-web"
    token = L.conf().get("token") or os.urandom(9).hex()
    unit = f"""[Unit]
Description=learn: the phone review page
After=network.target

[Service]
Environment=LEARN_DIR=%h/learn LEARN_DEVICE=web LEARN_TOKEN={token}
ExecStart=/usr/bin/env python3 %h/{app}/web.py {port}
Restart=on-failure

[Install]
WantedBy=default.target
"""
    subprocess.run(["ssh", host, f"mkdir -p {app} learn/.log .config/systemd/user"], check=True)
    subprocess.run(["rsync", "-az", *(os.path.join(here, f) for f in WEB_FILES), f"{host}:{app}/"], check=True)
    subprocess.run(["ssh", host, "cat > .config/systemd/user/learn-web.service"], input=unit, text=True, check=True)
    cf = os.path.join(L.ROOT, "learn.conf")
    with open(cf, encoding="utf-8") as f:
        text = f.read()
    for k, v in (("server", f"{host}:learn"), ("token", token)):
        if not re.search(rf"^{k}\s*=", text, re.M):
            text += f"{k} = {v}\n"
    with open(cf, "w", encoding="utf-8") as f:
        f.write(text)
    sync(quiet=True)
    r = subprocess.run(["ssh", host, "systemctl --user daemon-reload && systemctl --user enable --now learn-web "
                        "&& systemctl --user restart learn-web; loginctl show-user $USER -p Linger"], capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())
    if "Linger=no" in r.stdout:
        print(acc("it stops when you log out of the server: ") + f"ssh {host} sudo loginctl enable-linger $USER")
    # does it answer? (a missing file only shows when it starts: it would restart over and over)
    probe = ("import time,urllib.request\nfor i in range(10):\n try:\n  urllib.request.urlopen('http://127.0.0.1:%s/manifest.json',timeout=2);print('ok');break\n"
             " except Exception:\n  time.sleep(1)" % port)
    if "ok" not in subprocess.run(["ssh", host, "python3", "-c", f'"{probe}"'], capture_output=True, text=True).stdout:
        log = subprocess.run(["ssh", host, "journalctl --user -u learn-web -n 8 --no-pager"], capture_output=True, text=True).stdout
        die(f"the page does not answer on {host}:{port}. The service says:\n{log.strip()}")
    name = host.split("@")[-1]
    print(f"phone page: http://{name}:{port}/?k={token}\n" + dim("open it on the phone (over Tailscale), add to home screen; "
          "learn sync swaps cards and reviews.\nReviews work offline once the cards are loaded. For the page itself to open "
          f"offline, serve it over HTTPS: ssh {host} tailscale serve --bg {port}, then https://<server>.<tailnet>.ts.net/?k={token}"))


# ---------------------------------------------------------- bar, widget, app --
def due_cmd(args):
    due, new = L.queue()
    if args and args[0] == "--bar":
        pr = L.progress()
        n = len(due)
        tip = f"{n} cards due, {len(new)} new\\nstreak {pr['streak']}" + (" (done today)" if pr["today"] else "")
        print(json.dumps({"text": f"cards {n}" if n else "", "class": "on" if n else "off",
                          "tooltip": tip.replace("\\n", "\n")}))
    else:
        print(len(due))


def drafts_bar():
    """The bar: drafted cards nobody has decided on yet."""
    try:
        with open(os.path.expanduser("~/.cache/learn/drafts.json"), encoding="utf-8") as f:
            n = sum(len(d["cards"]) for d in json.load(f))
    except (OSError, ValueError, KeyError, TypeError):
        n = 0
    jdump({"text": f"drafts {n}" if n else "", "class": "on" if n else "off",
           "tooltip": f"{n} drafted cards wait: keep the good ones, then they are reviewed"})


DRAFTS = os.path.expanduser("~/.cache/learn/drafts.json")


def drafts():
    """[{subject, topic, heading, cards: [{line, have}]}]: drafts.json as the window keeps it (cards as plain lines)."""
    try:
        with open(DRAFTS, encoding="utf-8") as f:
            ds = json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        die(f"{DRAFTS} cannot be read: {e}")
    out = []
    for d in ds if isinstance(ds, list) else []:
        if not isinstance(d, dict) or not isinstance(d.get("cards"), list):
            continue
        lines = [str(x) for x in d["cards"]]
        _new, have = L.fresh(d.get("subject") or "", d.get("topic") or "", lines) if d.get("subject") and d.get("topic") else (lines, [])
        out.append({**d, "cards": [{"line": x, "have": x in have} for x in lines]})
    return out


def jdump(x):
    print(json.dumps(x, ensure_ascii=False))


def json_cmd(args, space=""):
    what = args[0] if args else "today"
    need_root()
    if what == "today":
        pr = L.progress()
        due, new = L.queue()
        jdump({"plan": L.plan(), "due": len(due), "new": len(new), "streak": pr["streak"], "done": pr["today"],
               "level": pr["level"], "xp": pr["xp"], "matura": L.matura_days(), "tests": L.tests(14)})
    elif what == "next":
        where = args[1] if len(args) > 1 else ""
        q, due, new = L.next_up(where, cram="cram" in args[2:])
        card = dict(q[0], pfront=L.pretty(q[0]["front"]), pback=L.pretty(q[0]["back"]), ivl=L.preview(q[0]["id"])) if q else None
        jdump({"left": len(q), "due": len(due), "new": len(new), "card": card, "problems": L.PROBLEMS})
    elif what == "stats":
        stats(as_json=True)
    elif what == "drafts":  # the drafted cards waiting in drafts.json, each line with whether you have that card already
        jdump(drafts())
    elif what == "topics":
        mast = L.mastery()
        tdue = L.topic_due()
        out = {}
        for s in (x for x in L.subjects() if L.in_space(x, space)):
            rows = L.topic_table(s, mast)
            for r in rows:
                td = tdue.get((s, r["slug"]))
                r["again"] = td["due"] if td else None
            out[s] = rows
        jdump(out)
    elif what == "errors":
        errors(args[1:], as_json=True, space=space)
    elif what == "grade":  # learn json grade <card id>, the answer on stdin (the app's explain cards)
        cd = next((x for x in L.all_cards() if x["id"] == (args[1] if len(args) > 1 else "")), None)
        if not cd:
            die("no such card")
        jdump(P.grade_answer(cd["front"], sys.stdin.read(), cd["back"], cd["subject"], quiet=True))
    elif what == "dashboard":
        d = T.dashboard(space)
        jdump({**d, "problems": L.PROBLEMS})
    elif what == "homework":
        jdump(planner.homework_page())
    elif what == "aba":
        jdump(aba.overview())
    elif what == "matura":
        jdump(matura.overview())
    elif what == "courses":
        jdump(planner.courses())
    elif what == "planner":
        jdump(planner.overview(space))
    elif what == "test":  # one test's page: learn json test <key>
        jdump(planner.test_page(args[1] if len(args) > 1 else ""))
    elif what == "overview":
        jdump(T.overview(int(args[1]) if len(args) > 1 else 30, space))
    elif what == "cards":  # the card browser: every card with its state
        st, off = L.states(), L.suspended()
        out = []
        for c in (x for x in L.all_cards() if L.in_space(x["subject"], space)):
            v = st.get(c["id"])
            out.append({k: c.get(k) for k in ("id", "subject", "topic", "section", "kind", "front", "back", "file", "line")}
                       | {"due": L.due_at(v) if v else None, "reps": v["reps"] if v else 0, "lapses": v["lapses"] if v else 0,
                          "stab": round(v["s"], 1) if v else None, "susp": c["id"] in off,
                          "pfront": L.pretty(c["front"]), "pback": L.pretty(c["back"])})
        jdump(out)
    elif what == "library":
        jdump([e for e in L.library() if L.in_space(e["subject"], space)])
    elif what == "marks":
        now, old = L.marks(), {}
        for s_, m in L.marks(every=True).items():
            es = [e for e in m["entries"] if e not in now.get(s_, {}).get("entries", [])]
            if w := sum(e.get("weight", 1) for e in es):
                old[s_] = round(sum(e["grade"] * e.get("weight", 1) for e in es) / w, 2)
        y = L.school_year().year
        jdump({"marks": now, "year": f"{y}/{(y + 1) % 100:02d}", "earlier": old, "subjects": [s_ for s_ in L.subjects() if L.in_space(s_, "school")]})
    elif what == "masked":  # learn json masked <card id>: the image card as a PNG (boxes drawn)
        cd = next((x for x in L.all_cards() if x["id"] == (args[1] if len(args) > 1 else "")), None)
        if not cd or cd["kind"] != "image":
            die("no such image card")
        jdump({"png": M.masked(cd)})
    elif what == "lint":
        jdump([{"id": c["id"], "subject": c["subject"], "topic": c["topic"], "front": L.pretty(c["front"]), "why": why,
                "file": c["file"], "line": c["line"]} for c, why in S.lint_cards(args[1] if len(args) > 1 else "") if L.in_space(c["subject"], space)])
    elif what == "class":
        jdump({s_: [r for r in L.topics(s_) if r["cls"] == "now"] for s_ in L.subjects()})
    elif what == "widget":
        widget(args[1] if len(args) > 1 else "due streak plan tests")
    else:
        die("learn json planner|homework|aba|matura|courses|overview [days]|today|next [where [cram]]|stats|topics|errors|grade <id>|lint [where]|class|widget [fields]")


def widget(fields):
    """Rows for the wallpaper widget (widgets data study): cells {t, c}."""
    pr = L.progress()
    due, new = L.queue()
    rows = []
    for f in fields.split():
        if f == "due":
            rows.append({"c": [{"t": "cards", "c": "dim"}, {"t": str(len(due)), "c": "acc b" if due else "up"},
                               {"t": f"due  {len(new)} new", "c": "dim"}]})
        elif f == "streak":
            rows.append({"c": [{"t": "streak", "c": "dim"}, {"t": str(pr["streak"]), "c": "up" if pr["today"] else "warn"},
                               {"t": f"lvl {pr['level']}  {pr['xp']} xp", "c": "dim"}]})
        elif f == "matura":
            md = L.matura_days()
            if md is not None:
                rows.append({"c": [{"t": "Matura", "c": "dim"}, {"t": f"{md} days", "c": "warn" if md < 120 else ""}]})
        elif f == "tests":
            cards, st = L.all_cards(), L.states()
            for t in L.tests(14)[:3]:
                r = L.readiness(t, cards=cards, st=st)
                rows.append({"c": [{"t": f"{t['days']}d", "c": "down" if t["days"] <= 3 else "warn"}, {"t": t["title"][:26]}]
                             + ([{"t": f"{r['pct']}%", "c": "up" if r["pct"] >= r["target"] else "down" if r["pct"] < 50 else "warn", "r": True}] if r else [])})
        elif f == "lessons":
            day = planner.school_day()
            for p in (day or {"lessons": []})["lessons"]:
                off = p["state"] == "cancelled"
                rows.append({"c": [{"t": p["start"], "c": "acc" if p["now"] else "dim"}, {"t": p["show"][:22], "c": "dim" if off or p["over"] or p["under"] else "b" if p["now"] else ""},
                                   {"t": "cancelled" if off else p["room"], "c": "down" if off else "warn" if p["state"] == "changed" else "dim"}]})
            if day:
                rows.insert(len(rows) - len(day["lessons"]), {"c": [{"t": f"school {day['when']}", "c": "dim"}]})
        elif f == "homework":
            for h in planner.open_homework()[:4]:
                rows.append({"c": [{"t": "late" if h["days"] < 0 else f"{h['days']}d", "c": "down" if h["days"] <= 1 else "warn"}, {"t": f"{h['show']}: {planner.what(h)}"[:34]}]})
        elif f == "plan":
            for b in L.plan()[:6]:
                what = b["topic"] or b["subject"] or "cards"
                rows.append({"c": [{"t": "✓" if b["state"] == "done" else "–" if b["state"] == "skipped" else str(b["n"]),
                                    "c": "up" if b["state"] == "done" else "dim"},
                                   {"t": b["kind"], "c": "dim" if b["state"] != "todo" else "acc"},
                                   {"t": what[:26], "c": "dim" if b["state"] != "todo" else ""}]})
        elif f == "weak":
            mast = L.mastery()
            for (s, t), e in sorted(((k, e) for k, e in mast.items() if e["m"] is not None), key=lambda ke: ke[1]["m"])[:3]:
                rows.append({"c": [{"t": f"{e['m']}%", "c": "down" if e["m"] < 50 else "warn"}, {"t": f"{s}/{t}"[:30]}]})
    for r in rows:
        r["f"] = True  # free rows: no lining up in columns
    print(json.dumps({"rows": rows, "empty": "learn init"}, ensure_ascii=False))


def rate(args, nxt=None):
    """learn rate <id> <1-4> [seconds] [confidence] [subject] [--next [where [cram]]]: with --next it prints what
    `learn json next <where> [cram]` would print then, in the same process (the window waits for one start, not two)."""
    if len(args) < 2 or args[1] not in "1234":
        die("learn rate <card id> <1-4> [seconds] [confidence 1-3]")
    rec = {"id": args[0], "g": int(args[1]), "s": int(args[2]) if len(args) > 2 else 0}
    if len(args) > 4 and args[4]:
        rec["sub"] = args[4]  # its subject: the stats keep it when the card is gone
    if len(args) > 3 and args[3] in ("1", "2", "3"):
        rec["conf"] = int(args[3])  # how sure before the answer
    L.log("reviews", rec)
    subprocess.Popen(["pkill", "-RTMIN+15", "waybar"], stderr=subprocess.DEVNULL)  # the bar's count, not waited for
    if nxt is not None:
        L.NOW = time.time()
        json_cmd(["next", *nxt])


# ------------------------------------------------------------ school marks --
def marks_cmd(args):
    """learn marks                       averages per subject
    learn marks add <subject> <1-5> [what] [weight]   e.g. learn marks add mathe 2 "SA 1" 2
    learn marks rm <subject> <n>         remove the n-th entry of a subject
    learn marks need <subject> <target> [weight]      what the next one must be for that average"""
    if not args:
        ms = L.marks()
        if not ms:
            return print('no marks yet: learn marks add mathe 2 "SA 1" 2   (weight: how much it counts)')
        for s_, m in sorted(ms.items()):
            col = ok if m["avg"] < 2.5 else acc if m["avg"] < 3.5 else bad
            print(f"  {s_:<14} {col(f'{m['avg']:.2f}')}  " + dim("  ".join(f"{e['grade']}{'×' + str(e['weight']) if e.get('weight', 1) != 1 else ''} {e.get('what', '')}".strip()
                                                                      for e in m["entries"])))
        return
    if args[0] == "add" and len(args) >= 3 and args[2].isdigit() and 1 <= int(args[2]) <= 5:
        s_ = where_arg(args[1], need_topic=False)[0]
        w = float(args[4]) if len(args) > 4 else 1
        w = int(w) if w == int(w) else w
        L.log("marks", {"subject": s_, "grade": int(args[2]), "what": args[3] if len(args) > 3 else "", "weight": w})
        m = L.marks()[s_]
        return print(f"{s_}: now {m['avg']:.2f}")
    if len(args) > 1:
        args[1] = known(args[1])
    if args[0] == "rm" and len(args) == 3 and args[2].isdigit():
        es = L.marks().get(args[1], {}).get("entries", [])
        i = int(args[2]) - 1
        if not 0 <= i < len(es):
            die(f"{args[1]} has {len(es)} entries")
        L.log("marks", {"rm": es[i]["t"]})
        return print("removed")
    if args[0] == "need" and len(args) >= 3:
        n = L.need_for(args[1], float(args[2]), float(args[3]) if len(args) > 3 else 1)
        if n is None:
            die(f"no marks for {args[1]}")
        return print(f"the next one needs {n:.2f} or better" if 1 <= n <= 5 else
                     ("already safe, even with a 5" if n > 5 else "not reachable with one more mark"))
    die("learn marks [add <subject> <1-5> [what] [weight] | rm <subject> <n> | need <subject> <target> [weight]]")


def test_cmd(args, opt=None):
    """learn tests: the next 3 weeks;  learn test add <date> <subject> ["topics"] [SA|Test|PÜ];  learn test rm <key>;
    learn test move <key> <YYYY-MM-DD>;  learn test edit <key> [--title=…] [--date=…] [--subject=…] [--note=…];  learn test show <key>|all
    (key: date|title, as learn json planner gives it. Your own calendar's tests are changed in their file; WebUntis' only here:
    rm hides one, show brings it back)"""
    if args and args[0] == "show":
        good, msg = L.show_test(args[1] if len(args) > 1 else "all")
        return print(msg) if good else die(msg)
    if args and args[0] == "edit":
        if len(args) < 2:
            die("learn test edit <key> [--title=…] [--date=…] [--subject=…] [--note=…]")
        o = {k[2:]: v for k, v in (opt or {}).items()}
        day = None
        if o.get("date", "").strip():
            day = L.parse_day(o["date"])
            if not day:
                die(f"not a date: {o['date']} (2027-01-14, 14.1. or fri)")
        subject = o.get("subject")
        if subject and subject.strip():
            subject = where_arg(subject.strip(), need_topic=False)[0]
        good, msg = L.edit_test(args[1], o.get("title"), day, subject, o.get("note"))
        return print(msg) if good else die(msg)
    if args and args[0] in ("rm", "move"):
        if len(args) < (2 if args[0] == "rm" else 3):
            die("learn test rm <key>   or   learn test move <key> <YYYY-MM-DD>   (key: 2026-12-15|Mathe SA)")
        if args[0] == "move":
            day = L.parse_day(args[2])
            if not day:
                die(f"not a date: {args[2]} (2027-01-14, 14.1. or fri)")
            good, msg = L.move_test(args[1], day)
        else:
            good, msg = L.remove_test(args[1])
        return print(msg) if good else die(msg)
    if not args or args[0] != "add":
        ts = L.tests(int(args[0]) if args and args[0].isdigit() else 21)
        if not ts:
            return print("no tests in the calendar for the next 3 weeks. learn test add 2027-01-14 mathe \"Integrale, Ableitungen\"")
        cards, st = L.all_cards(), L.states()
        for t in ts:
            r = L.readiness(t, cards=cards, st=st)
            ready = f"  {r['pct']}% ready" + (f", {r['need']} cards to {r['target']}%: learn cram {r['where']}" if r["need"] else "") if r else ""
            print(f"  {(bad if t['days'] <= 3 else acc)(t['date'])}  {t['days']:>2} d  {t['title']}  {dim(t['subject'] + ' ' + ' '.join(t['topics']))}{ready}")
        return
    if len(args) < 3:
        die('learn test add <YYYY-MM-DD> <subject> ["topics, comma-separated"] [SA|Test|PÜ]')
    date = L.parse_day(args[1])
    if not date:
        die(f"not a date: {args[1]} (2027-01-14, 14.1. or fri)")
    s_ = where_arg(args[2], need_topic=False)[0]
    good, msg = L.add_test(date.isoformat(), s_, args[3] if len(args) > 3 else "", args[4] if len(args) > 4 else "SA")
    print(msg) if good else die(msg)


def selected():
    """The text selected anywhere, else the clipboard's."""
    for flag in (["--primary"], []):
        text = subprocess.run(["wl-paste", "-n", *flag], capture_output=True, text=True).stdout.strip()
        if text:
            return text
    return ""


GERMAN_WORDS = set(("der die das und ist nicht ich ein eine einen zu mit auf für den dem des von sich es wir sie "
                    "ihr er aber auch wie wenn dass oder sind war hat haben wird werden bei nach aus noch nur so schon").split())


def german(text):
    """Is it German: umlauts and ß, or enough of its most common words."""
    words = re.findall(r"[a-zäöüß]+", text.lower())
    if not words:
        return False
    return bool(re.search(r"[äöüß]", text.lower())) and len(words) < 4 or sum(w in GERMAN_WORDS for w in words) / len(words) > 0.12


def tr(args):
    """learn tr [language]: the selected text (else the clipboard) translated by a free model first: into German, or into
    English when it is German; or into the language named. The answer comes as a notification with a Copy button."""
    from more import notify, offer
    text = selected()
    if not text:
        notify("Nothing selected", "select some text first, then Super+Shift+Y")
        die("nothing selected")
    to = " ".join(args) or ("English" if german(text) else "German")  # decided here: models ignore an either-or
    want = f"into {to}"
    # the text between markers: what follows the prompt (router.py adds a line about umlauts) is not to be translated
    out = L.claude(f"""Translate the text between <text> and </text> {want}. Keep its meaning, tone and line breaks. For a
single word or a short phrase, add after the translation, on its own line, the most useful other meaning, if there is one.
Reply with the translation only: no markers, no quotes, no notes, nothing else.

<text>
{text[:6000]}
</text>""", free=True, timeout=120).strip()
    out = re.sub(r"</?text>", "", out).strip()
    if not out:
        notify("No translation", "the models did not answer")
        die("no translation")
    print(out)
    offer("Translation", out[:600], "Copy", ["sh", "-c", 'printf %s "$0" | wl-copy', out])


def grab(args):
    """learn grab [subject]: the text selected anywhere (else the clipboard) becomes drafted cards, which wait on the drafts
    page to be checked (Super+Shift+G). Without a subject a menu asks for it. Says what happened as notifications."""
    from more import notify, offer
    text = selected()
    if not text:
        notify("Nothing selected", "select some text first, then Super+Shift+G")
        die("nothing selected")
    s = args[0] if args else ""
    if not s:
        names = "\n".join(L.subjects())
        s = subprocess.run(["fuzzel", "--dmenu", "--prompt", "cards for: ", "--lines", "10"], input=names, capture_output=True, text=True).stdout.strip()
        if not s:
            return
    notify("Making cards…", text[:120] + ("…" if len(text) > 120 else ""))
    d = cards_from(["-", s, "5"], draft=True, given=text[:8000])
    try:
        with open(DRAFTS, encoding="utf-8") as f:
            have = json.load(f)
    except (OSError, ValueError):
        have = []
    os.makedirs(os.path.dirname(DRAFTS), exist_ok=True)
    with open(DRAFTS + ".new", "w", encoding="utf-8") as f:
        json.dump(have + [d], f, ensure_ascii=False)
    os.replace(DRAFTS + ".new", DRAFTS)
    subprocess.run(["pkill", "-RTMIN+18", "waybar"], stderr=subprocess.DEVNULL)  # custom/drafts
    n = len(d["cards"])
    offer(f"{n} card{'s' * (n != 1)} drafted", "\n".join(d["cards"][:3]), "Check them", ["learn", "app", "draft"])
    print("\n".join(d["cards"]))


def chat(args, opt):
    """learn chat <subject>/<topic> [--session=ID] [--mode=socratic|explain|quiz] [--file=PATH]: one turn, the message on stdin,
    JSON {reply, session} out (the window's tutor; a session continues with --resume)."""
    s_, t_ = where_arg(args[0] if args else "", need_topic=False)
    msg = sys.stdin.read().strip()
    if not msg:
        die("the message comes on stdin")
    mode = opt.get("--mode", "socratic")
    sid, src = opt.get("--session", ""), os.path.abspath(opt["--file"]) if opt.get("--file") else ""
    style = {"socratic": "Never just give the answer: ask one question at a time and lead the student to it with hints.",
             "explain": "Explain clearly and briefly, with one example, then check understanding with one question.",
             "quiz": "Quiz the student: one question at a time, mark each answer (right / partly / wrong, why), then the next, getting harder."}[mode]
    topic = f'"{t_}" ({s_})' if t_ else s_
    reply, new = L.talk(msg, f"{L.TUTOR}\nYou tutor {topic}. {style} {L.speak(s_)} Keep answers short (it is a chat). "
                        f"Use $...$ for maths.\nTheir material:\n{L.material(s_, t_)[:15000] if t_ else ''}" + (
                        f"\nThe conversation is about this file from their school; read it first: {src}" if src else ""), sid, ("Read",) if src else (), (os.path.dirname(src),) if src else ())
    if not sid:
        L.log("events", {"kind": "tutor", "subject": s_, "topic": t_})
    jdump({"reply": reply, "text": L.pretty(reply), "session": new})


# ------------------------------------------------------------------- main --
def next_test_bar():
    """The bar's text: the nearest test of the coming week (look exams)."""
    on = subprocess.run([os.path.join(L.HUB, "bin", "look"), "on", "exams"]).returncode == 0
    ts = L.tests(7) if on else []
    if not ts:
        return print(json.dumps({"text": "", "class": "off"}))
    def when(t):
        return {0: "today", 1: "tomorrow"}.get(t["days"], f"{t['days']}d")
    first = ts[0]
    cards, st = L.all_cards(), L.states()
    ready = {t["key"]: L.readiness(t, cards=cards, st=st) for t in ts}

    def line(t):
        r = ready[t["key"]]
        return f"{when(t)}: {t['title']}" + (f" — {r['pct']}% ready" + (f", {r['need']} cards to {r['target']}% (learn cram {r['where']})" if r["need"] else "") if r else "")

    tip = "\n".join(line(t) for t in ts).replace("&", "&amp;").replace("<", "&lt;")
    r = ready[first["key"]]
    text = f"{first['subject'] or first['title'][:16]} {when(first)}" + (f" {r['pct']}%" if r else "")
    print(json.dumps({"text": text, "class": "on" if not r or r["pct"] >= r["target"] else "low", "tooltip": tip}, ensure_ascii=False))


def main(argv):
    if argv[:1] == ["rate"] and "--next" in argv:  # what follows --next are next's own words, "" among them
        i = argv.index("--next")
        return rate(argv[1:i], argv[i + 1:])
    cmd, args = (argv[0], argv[1:]) if argv else ("today", [])
    flags = {a for a in args if a.startswith("--")}
    args = [a for a in args if not a.startswith("--")]
    opt = {f.split("=", 1)[0]: f.split("=", 1)[1] for f in flags if "=" in f}
    yes, as_json = "--yes" in flags, "--json" in flags
    if cmd == "draftsbar":
        drafts_bar()
    elif cmd == "nexttest":
        next_test_bar()
    elif cmd == "selftest":
        sys.exit(subprocess.run([sys.executable, "-B", os.path.join(L.HUB, "config", "learn", "check.py")]).returncode)
    elif cmd in ("today", "t"):
        show_today("--fresh" in flags)
    elif cmd == "go":
        go(args)
    elif cmd == "plan":
        do_plan(args)
    elif cmd in ("review", "r"):
        review(args[0] if args else "")
    elif cmd == "cram":
        if not args:
            die("learn cram <subject>[/topic]   (every card of it, due or not)")
        review(args[0], cram=True)
    elif cmd == "class":
        need_root()
        S.class_cmd(args)
    elif cmd == "untis":
        try:
            S.untis(args, flags, as_json)
        finally:
            if args[:1] == ["sync"] and "--quiet" in flags:  # the timer, every half hour: the phone's reviews come along
                auto_sync()
    elif cmd == "follow":
        need_root()
        C.follow_cmd(args, as_json)
    elif cmd == "prepare":
        need_root()
        C.prepare(args, as_json)
    elif cmd in ("edu", "eduvidual"):
        S.edu(args, flags, as_json)
    elif cmd == "aba":
        need_root()
        aba.show(args)
    elif cmd == "matura":
        need_root()
        matura.show(args)
    elif cmd in ("homework", "hw"):
        S.homework_cmd(args)
    elif cmd == "seed":
        S.seed(args, yes, as_json, "--draft" in flags)
    elif cmd == "brief":
        need_root()
        S.brief(args)
    elif cmd == "ai":
        c = L.conf()
        print(f"easy tasks: {'free models first, then Claude' if c['ai'] == 'auto' and not L.claude_model() else 'Claude'}; "
              f"always Claude for: {c['hard']}")
        for r in L.router.recent():
            print(f"  {time.strftime('%d.%m. %H:%M', time.localtime(r['t']))}  {'ok ' if r['ok'] else 'no '} {r['who']}  {r['why']}")
    elif cmd == "lesson":
        S.lesson(args, opt.get("--text-file"), as_json, opt.get("--period"))
    elif cmd == "vocab":
        S.vocab(args, as_json)
    elif cmd == "translate":
        S.translate(args)
    elif cmd == "lint":
        S.lint(args)
    elif cmd in ("book", "books"):
        B.main(args, as_json, "--draft" in flags)
    elif cmd == "add":
        add(args)
    elif cmd == "edit":
        edit(args)
    elif cmd == "topics":
        show_topics(args)
    elif cmd == "stats":
        stats(as_json)
    elif cmd == "err":
        err(args)
    elif cmd == "errors":
        errors(args, as_json)
    elif cmd == "cards":
        cards_from(args, as_json, "--draft" in flags)
    elif cmd == "grab":
        grab(args)
    elif cmd == "tr":
        tr(args)
    elif cmd == "blurt":
        blurt(args[0] if args else "", opt.get("--text-file"), yes, as_json)
    elif cmd == "feynman":
        feynman(args[0] if args else "", opt.get("--text-file"), yes, as_json)
    elif cmd == "grade":
        grade(args)
    elif cmd == "sheet":
        if args and args[0] == "check":
            sheet_check(args[1:], as_json)
        elif args and args[0] == "mixed":
            M.sheet_mixed(args[1:])
        else:
            sheet(args)
    elif cmd == "tutor":
        tutor(args)
    elif cmd == "find":
        find(args[0] if args else "")
    elif cmd == "ocr":
        ocr(args)
    elif cmd == "drill":
        drill(args)
    elif cmd == "practice":  # the window's Practice page: one step, JSON in (stdin) and out
        P.main(args)
    elif cmd in ("suspend", "unsuspend"):
        if not args:
            die(f"learn {cmd} <card id>")
        L.log("events", {"kind": cmd, "id": args[0]})
        print(f"{cmd}ed {args[0]}")
    elif cmd == "marks":
        marks_cmd(args)
    elif cmd in ("test", "tests"):
        test_cmd(args, opt)
    elif cmd == "chat":
        chat(args, opt)
    elif cmd == "leeches":
        M.leeches(args)
    elif cmd == "pretest":
        M.pretest(args[0] if args else "")
    elif cmd == "essay":
        M.essay(args, opt.get("--text-file"), as_json, yes)
    elif cmd == "exam":
        M.exam(args)
    elif cmd == "occlude":
        M.occlude(args)
    elif cmd == "occlusions":  # the window: learn occlusions <img> <subject/topic> < boxes.json
        print(M.add_occlusions(args[0], args[1], json.load(sys.stdin)))
    elif cmd == "say":
        M.say(" ".join(args[1:]) if len(args) > 1 else "", args[0] if args else "")
    elif cmd == "voices":
        M.voices()
    elif cmd == "dsa":
        M.dsa(args)
    elif cmd == "codecards":
        M.codecards(args)
    elif cmd == "move":
        M.move(args)
    elif cmd == "coach":
        M.coach(args, as_json)
    elif cmd == "optimize":
        M.optimize(args)
    elif cmd == "nudge":
        M.nudge(args)
    elif cmd == "problem":
        problem(args)
    elif cmd == "export":
        export(args)
    elif cmd == "sync":
        sync(srv=args[0] if args else None)
    elif cmd == "serve":
        os.execvp(sys.executable, [sys.executable, os.path.join(os.path.dirname(os.path.realpath(__file__)), "web.py")] + args)
    elif cmd == "deploy":
        deploy(args)
    elif cmd == "due":
        due_cmd(args + list(flags))
    elif cmd == "json":
        json_cmd(args, opt.get("--space", ""))
    elif cmd == "rate":
        rate(args)
    elif cmd == "unrate":
        if not args or not L.unrate(args[0]):
            die("learn unrate <card id>   (takes back its last grade from this device)")
        subprocess.run(["pkill", "-RTMIN+15", "waybar"], stderr=subprocess.DEVNULL)
        print("grade taken back")
    elif cmd == "init":
        made = L.init()
        print("made: " + ", ".join(made) if made else f"{L.ROOT} is set up already")
    elif cmd == "conf":
        need_root()
        edit([])
    elif cmd == "app":
        if not shutil.which("learn-app"):
            die("the window comes with the next hub switch (learn-app); everything works in the terminal meanwhile")
        os.execvp("learn-app", ["learn-app"] + args[:1])
    elif cmd in ("-h", "--help", "help"):
        print((__doc__ or "").strip())
    else:
        print((__doc__ or "").strip(), file=sys.stderr)
        sys.exit(1)


def crashed(e):
    """One readable line instead of a traceback (the window shows stderr); the traceback goes to crash.log."""
    import traceback
    log = os.path.expanduser("~/.cache/learn/crash.log")
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} learn {' '.join(sys.argv[1:])[:300]}\n{traceback.format_exc()}")
    except OSError:
        pass
    where = getattr(e, "filename", None) or ""
    what = "a file of yours is not UTF-8 text" if isinstance(e, UnicodeDecodeError) else str(e) or type(e).__name__
    print(f"learn: {what}{f' ({where})' if where else ''} (the details: {log})", file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        print()
        sys.exit(130)
    except Exception as e:  # noqa: BLE001
        if os.environ.get("LEARN_DEBUG"):
            raise
        crashed(e)
