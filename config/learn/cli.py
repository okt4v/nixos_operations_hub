#!/usr/bin/env python3
"""learn [command] — study: cards (spaced repetition), a daily plan, AI tutor tools, drills.
  learn                      today: the plan, cards due, streak (= learn today)
  learn go [n]               start the next block of the plan (or block n): a focus block + its activity
  learn plan [redo|skip|done|up|down <n>|add <kind> <subject>[/<topic>]]   change today's plan
  learn review [subject[/topic]]   cards due: Space shows the answer, 1 again 2 hard 3 good 4 easy, e edit, q stop
  learn add <subject>/<topic> "front :: back"   a card (or several lines on stdin)
  learn edit [subject[/topic]]     the topic file (cards and notes), or the subject's topics.md
  learn topics [subject]     mastery per topic (Matura topics marked M)
  learn stats                streak, XP, retention, the week ahead, time per subject
  learn err "what went wrong" [concept|memory|careless|method|time] [subject/topic]   the error log
  learn errors [days]        the error log (default 7 days)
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
Drills:
  learn drill [math|prob|fermi|ev] mental maths (120 s), or interview questions marked by Claude
  learn problem "<name or url>" [ok|fail]   a coding problem comes back to be solved again (coding/problems)
Phone and Anki:
  learn export [file]        cards for Anki (File > Import; updates cards imported before)
  learn sync                 swap with the phone page's server (server = in learn.conf)
  learn serve [port]         the phone page here;   learn deploy <user@host> [port]   on your server
Other: learn init (folders and topic lists), learn conf (settings), learn due [--bar], learn json <what>,
  learn rate <id> <1-4> [seconds], learn app [today|review|blurt|topics|stats] (the window, Super+Ctrl+L)
Files: ~/doc/learn (LEARN_DIR): <subject>/<topic>.md, <subject>/topics.md, learn.conf, .log/.
"""

import datetime as dt
import json
import os
import random
import re
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import time
import tty

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import learn as L  # noqa: E402

TTY = sys.stdout.isatty()
_claude = L.claude


def _claude_clear(*a, **k):  # the "Claude is …" line goes once the answer is there
    out = _claude(*a, **k)
    if TTY:
        print("\r\033[K", end="", flush=True)
    return out


L.claude = _claude_clear


def c(code, s):
    return f"\033[{code}m{s}\033[0m" if TTY else s


def dim(s):
    return c("2", s)


def bold(s):
    return c("1", s)


def acc(s):
    return c("1;33", s)


def ok(s):
    return c("32", s)


def bad(s):
    return c("31", s)


def busy(msg):
    if TTY:
        print(dim(msg), end="\r", flush=True)


def die(msg):
    print("learn: " + msg, file=sys.stderr)
    sys.exit(1)


def need_root():
    if not os.path.isdir(L.ROOT) or not L.subjects():
        made = L.init()
        if made:
            print(dim(f"made {L.ROOT}: " + ", ".join(made)))


def where_arg(a, need_topic=True):
    if not a:
        die("which topic? <subject>/<topic>, e.g. mathe/integralrechnung (learn topics lists them)")
    s, _, t = a.partition("/")
    if s not in L.subjects():
        close = [x for x in L.subjects() if x.startswith(s[:3])]
        die(f"no subject '{s}'" + (f" (did you mean {close[0]}?)" if close else f" ({' '.join(L.subjects())})"))
    if need_topic and not t:
        die(f"which topic of {s}? learn topics {s}")
    if t:
        names = {r["slug"]: r for r in L.topic_table(s)}
        if L.slug(t) not in names:
            hits = [k for k in names if L.slug(t) in k]
            if len(hits) == 1:
                t = hits[0]
            elif hits:
                die(f"'{t}' fits several: {' '.join(hits)}")
            else:
                t = L.slug(t)  # a new topic: its file is made when something is written to it
        else:
            t = L.slug(t)
    return s, t


def key():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    if ch == "\x03":
        raise KeyboardInterrupt
    return ch


def editor(text="", suffix=".md"):
    with tempfile.NamedTemporaryFile("w+", suffix=suffix, delete=False, encoding="utf-8") as f:
        f.write(text)
        path = f.name
    t0 = time.time()
    subprocess.run([os.environ.get("EDITOR", "nvim"), path])
    with open(path, encoding="utf-8") as f:
        out = f.read()
    os.unlink(path)
    lines = [ln for ln in out.splitlines() if not ln.startswith("%%")]
    return "\n".join(lines).strip(), time.time() - t0


def wrap(s, width=None):
    width = width or min(100, shutil.get_terminal_size((100, 20)).columns - 2)
    out = []
    for para in s.split("\n"):
        while len(para) > width:
            cut = para.rfind(" ", 0, width)
            cut = cut if cut > 20 else width
            out.append(para[:cut])
            para = para[cut:].lstrip()
        out.append(para)
    return "\n".join(out)


# ------------------------------------------------------------------ today --
def show_today(fresh=False):
    need_root()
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
    blocks = L.plan()
    if not args:
        return show_today()
    cmd = args[0]
    if cmd == "redo":
        done = [b for b in blocks if b["state"] != "todo"]
        gone = {(d["kind"], d["subject"], d["topic"]) for d in done}
        L.save_plan(done + [b for b in L.make_plan() if (b["kind"], b["subject"], b["topic"]) not in gone])
        return show_today()
    if cmd == "add":
        if len(args) < 3:
            die("learn plan add <review|test|weak|new|code|quant|blurt|sheet|feynman> <subject>[/<topic>] [minutes]")
        s, t = where_arg(args[2], need_topic=False)
        blocks.append({"kind": args[1], "subject": s, "topic": t or "", "state": "todo",
                       "min": int(args[3]) if len(args) > 3 else int(L.conf()["block"]), "why": "added by you"})
        L.save_plan(blocks)
        return show_today()
    if len(args) < 2 or not args[1].isdigit() or not 1 <= int(args[1]) <= len(blocks):
        die(f"learn plan {cmd} <block number 1-{len(blocks)}>")
    i = int(args[1]) - 1
    if cmd in ("skip", "done", "todo"):
        blocks[i]["state"] = {"skip": "skipped", "done": "done", "todo": "todo"}[cmd]
        if cmd == "done":
            L.log("events", {"kind": "block", "subject": blocks[i]["subject"], "topic": blocks[i]["topic"]})
    elif cmd in ("up", "down"):
        j = i - 1 if cmd == "up" else i + 1
        if 0 <= j < len(blocks):
            blocks[i], blocks[j] = blocks[j], blocks[i]
    else:
        die(f"learn plan: no '{cmd}'")
    L.save_plan(blocks)
    show_today()


def go(args):
    blocks = L.plan()
    if args and args[0].isdigit():
        b = blocks[int(args[0]) - 1]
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
    elif k in ("test", "weak", "matura") and b["topic"]:
        print(dim("blurt first (what do you remember?), then a practice sheet on what is weak"))
        blurt(where)
        if input("a practice sheet now? [Y/n] ").strip().lower() in ("", "y", "j"):
            sheet([where])
    elif k == "new" and b["topic"]:
        print(dim(f"read up on it (learn find {where} for resources), write notes and cards into the topic file"))
        r = L.material(b["subject"], b["topic"])
        if not r.strip() and input("find resources first? [Y/n] ").strip().lower() in ("", "y", "j"):
            find(where)
        subprocess.run([os.environ.get("EDITOR", "nvim"), L.topic_file(b["subject"], b["topic"])])
    elif k == "code":
        print("coding: solve a problem (learn problem \"<name>\" ok|fail logs it), or an exercise (exercism)")
        due, _ = L.queue("coding")
        if due:
            review("coding")
    elif k == "quant":
        drill(["prob" if random.random() < 0.5 else "math"])
    elif k in ("blurt", "feynman", "sheet"):
        {"blurt": blurt, "feynman": feynman, "sheet": lambda w: sheet([w])}[k](where)
    b["state"] = "done"
    L.save_plan(blocks)
    L.log("events", {"kind": "block", "subject": b["subject"], "topic": b["topic"]})
    print(ok(f"block {b['n']} done.") + dim(" learn: the plan; learn go: the next one"))


# ----------------------------------------------------------------- review --
def review(where=""):
    need_root()
    if where and "/" not in where and where not in L.subjects():
        die(f"no subject '{where}'")
    cards = L.all_cards()
    st = L.states()
    due, new = L.queue(where, cards, st)
    if not due and not new:
        nxt = min((v["due"] for v in st.values()), default=None)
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
    print(dim(f"{len(due)} due, {len(new)} new.  Space/Enter: answer  ·  1 again 2 hard 3 good 4 easy  ·  e edit  s skip  q stop"))
    try:
        while q:
            cd = q.pop(0)
            t0 = time.time()
            print()
            print(dim(f"{cd['subject']} › {cd['topic']}" + (f" › {cd['section']}" if cd["section"] else "")
                      + f"   ({len(q) + 1} left)"))
            print(bold(wrap(L.pretty(cd["front"]))))
            g = None
            if cd["kind"] == "explain" and TTY:
                print(dim("explain in your words, an empty line ends (Enter alone: just show the answer)"))
                lines = []
                while True:
                    ln = input("› ")
                    if not ln:
                        break
                    lines.append(ln)
                if lines:
                    res = grade_answer(cd["front"], "\n".join(lines), cd["back"], cd["subject"])
                    print(acc(f"{res.get('score', '?')}/100") + "  " + wrap(L.pretty(res.get("feedback", ""))))
                    g = res.get("rating")
                print(dim("model answer: ") + wrap(L.pretty(cd["back"])))
            else:
                ch = key()
                if ch in ("q", "\x1b"):
                    break
                if ch == "s":
                    continue
                print(ok(wrap(L.pretty(cd["back"]))))
            print(dim("1 again  2 hard  3 good  4 easy" + (f"   (Enter: {g}, Claude's mark)" if g else "") + "   e edit  q stop"), end="", flush=True)
            while True:
                ch = key()
                if ch in "1234":
                    g = int(ch)
                    break
                if ch in ("\r", "\n") and g:
                    break
                if ch == "e":
                    subprocess.run([os.environ.get("EDITOR", "nvim"), f"+{cd['line']}", cd["file"]])
                    print(dim("\n(edited: changes count from the next review)"), end="")
                if ch in ("q", "\x1b"):
                    raise StopIteration
            print("\r\033[K" if TTY else "", end="")
            L.log("reviews", {"id": cd["id"], "g": g, "s": round(time.time() - t0)})
            done += 1
            if g == 1:
                again += 1
                q.insert(min(len(q), 4), cd)  # back in a few cards
                print(bad("again: it comes back in a moment"))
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
    os.execvp(os.environ.get("EDITOR", "nvim"), [os.environ.get("EDITOR", "nvim"), path])


def show_topics(args):
    need_root()
    mast = L.mastery()
    for s in ([where_arg(args[0], False)[0]] if args else L.subjects()):
        rows = L.topic_table(s, mast)
        if not rows:
            continue
        print(bold(s))
        for r in rows:
            m = r["m"]
            bar = dim("·" * 10) if m is None else (ok if m >= 80 else acc if m >= 50 else bad)("█" * round(m / 10)) + dim("·" * (10 - round(m / 10)))
            cards = f"{r['cards'] or 0} cards" + (f", {r['due']} due" if r["due"] else "")
            print(f"  {acc('M') if r['matura'] else ' '} {bar} {('–' if m is None else str(m) + '%'):>4}  {r['slug']:<44} {dim(cards)}")
        print()


def stats(as_json=False):
    need_root()
    pr = L.progress()
    rs = L.retention_stats()
    tw = L.tracked(7)
    errs = [e for e in L.read_log("errors") if e["t"] > L.NOW - 7 * L.DAY]
    data = {**{k: v for k, v in pr.items() if k != "days"}, **rs, "week": tw, "errors": len(errs),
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
    if errs:
        print(bold("errors") + f" {len(errs)} this week: learn errors")


def err(args):
    if not args:
        die('learn err "what went wrong" [concept|memory|careless|method|time] [subject/topic]')
    why, s, t = "", "", ""
    for a in args[1:]:
        if a in L.WHY:
            why = a
        elif "/" in a or a in L.subjects():
            s, t = where_arg(a, need_topic=False)
    if not why and TTY:
        print(dim("why? c concept (did not understand)  m memory (forgot)  k careless  t method  z time  Enter: skip"))
        why = {"c": "concept", "m": "memory", "k": "careless", "t": "method", "z": "time"}.get(key(), "")
    L.add_error(args[0], why, s, t)
    print(f"logged{' (' + why + ')' if why else ''}. " + dim("learn errors: the log; the weekly review shows it"))


def errors(args, as_json=False):
    days = int(args[0]) if args and args[0].isdigit() else 7
    es = [e for e in L.read_log("errors") if e["t"] > L.NOW - days * L.DAY]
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
def grade_answer(question, answer, model_answer, subject, quiet=False):
    prompt = f"""{L.TUTOR}
Mark this answer to a study question. {L.speak(subject)}
Question: {question}
Model answer (what a full answer contains): {model_answer or '(none given: use your own knowledge)'}
Student's answer: {answer}

Reply with JSON only: {{"score": 0-100, "rating": 1-4, "correct": true|false, "missing": ["..."], "wrong": ["..."],
"feedback": "two or three sentences: what was right, what is missing or wrong, the one thing to remember"}}
rating: 1 = wrong or mostly missing, 2 = partly right, 3 = right, 4 = complete and precise. Be strict but fair:
wording does not matter, content does."""
    if not quiet:
        busy("marking…")
    res = L.json_from(L.claude(prompt)) or {}
    if res.get("rating") not in (1, 2, 3, 4):
        res["rating"] = 3 if res.get("correct") else 1
    return res


def grade(args):
    if not args:
        die('learn grade "<question>" [answer|-]')
    q = args[0]
    ans = sys.stdin.read() if len(args) > 1 and args[1] == "-" else " ".join(args[1:]) if len(args) > 1 else editor(f"%% {q}\n%% your answer below; lines starting with %% are ignored\n\n")[0]
    res = grade_answer(q, ans, "", "deutsch" if re.search(r"[äöüß]|\b(der|die|das|und|ist)\b", q, re.I) else "coding")
    print(acc(f"{res.get('score', '?')}/100") + "  " + wrap(res.get("feedback", "")))
    for m in res.get("missing", []):
        print(dim("  missing: ") + m)
    for w in res.get("wrong", []):
        print(bad("  wrong: ") + w)
    L.log("events", {"kind": "grade", "score": res.get("score")})


def check_text(kind, where, text, secs, yes=False, as_json=False):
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
    res = L.json_from(L.claude(prompt)) or {"feedback": "(no answer I could read)", "score": None}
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
            text, secs = f.read(), 0
    else:
        text, secs = editor(f"%% Blurt: {t} ({s})\n%% Write down EVERYTHING you know about it, without looking: facts, "
                            "formulas, examples, connections.\n%% Save and quit when done. Lines starting with %% are ignored.\n\n")
    if len(text) < 20:
        die("too little to check (nothing written?)")
    check_text("blurt", (s, t), text, secs, yes, as_json)


def feynman(where, text_file=None, yes=False, as_json=False):
    s, t = where_arg(where) if isinstance(where, str) else where
    if text_file:
        with open(text_file, encoding="utf-8") as f:
            text, secs = f.read(), 0
    else:
        text, secs = editor(f"%% Feynman: {t} ({s})\n%% Explain it as you would to a 12-year-old: simple words, no jargon, "
                            "an example. Where you get stuck is what to study.\n\n")
    if len(text) < 20:
        die("too little to check")
    check_text("feynman", (s, t), text, secs, yes, as_json)


def is_media(p):
    return p.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".heic"))


def cards_from(args, as_json=False):
    if len(args) < 2:
        die("learn cards <file|photo|url|-> <subject>/<topic> [how many]")
    src, (s, t) = args[0], where_arg(args[1])
    n = int(args[2]) if len(args) > 2 and args[2].isdigit() else 15
    tools, files, body = [], [], ""
    if src == "-":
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
    existing = "\n".join(c["front"] for c in L.all_cards() if c["subject"] == s and c["topic"] == t)
    prompt = f"""{L.TUTOR}
Make at most {n} flashcards for the topic "{t}" ({s}) from the material below. {L.speak(s)}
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
    out = L.claude(prompt, tools, files)
    cards = [x for x in (L.clean_card(ln) for ln in out.splitlines()) if x]
    if not cards:
        die("no cards came back:\n" + out[:500])
    name = {"-": "Text", "clip": "Zwischenablage"}.get(src, os.path.basename(src.rstrip("/")))
    head = (f"Karten aus {name} ({dt.date.today()})" if L.lang(s) == "de" else f"Cards from {name} ({dt.date.today()})")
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
             "franzoesisch": "tasks like the French Matura (B1): grammar, vocabulary, a short writing task",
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
    sheets = sorted(f for f in os.listdir(d) if f.startswith(t + "-") and f.endswith(".md")) if os.path.isdir(d) else []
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
    res = L.json_from(L.claude(prompt, ["Read"], [sh, ans])) or {}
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
    args2 = ["claude", "--append-system-prompt", sysprompt, "--add-dir", os.path.join(L.ROOT, s)]
    if L.conf()["model"]:
        args2 += ["--model", L.conf()["model"]]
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
        return drill_math(int(args[1]) if len(args) > 1 and args[1].isdigit() else 120)
    if kind not in ("prob", "fermi", "ev", "brain"):
        die("learn drill [math [seconds]|prob|fermi|ev|brain]")
    what = {"prob": "a probability question (dice, cards, coins, conditional probability, expected value)",
            "fermi": "a Fermi estimation question (order of magnitude)",
            "ev": "an expected-value / betting game question as asked in trading interviews",
            "brain": "a logic brainteaser as asked in quant interviews"}[kind]
    seen = [e.get("q", "") for e in L.read_log("events") if e.get("kind") == "drill" and e.get("q")][-30:]
    rounds, total = 0, 0
    while True:
        busy("Claude is thinking of a question…")
        qj = L.json_from(L.claude(f"""{L.TUTOR}
Give {what}, interview level (Jane Street / Optiver / SIG style), solvable in 2–5 minutes without a computer.
Not one of these: {'; '.join(seen[-15:])}
Reply with JSON only: {{"q": "the question", "answer": "the exact answer (a number or short phrase)",
"solution": "the full solution, short", "hint": "a hint that does not give it away"}}""")) or {}
        if not qj.get("q"):
            die("no question came back")
        print(bold("\n" + wrap(qj["q"])))
        t0 = time.time()
        ans = input(dim("your answer (h hint, Enter skip, q stop)") + "\n› ").strip()
        if ans == "h":
            print(dim(qj.get("hint", "")))
            ans = input("› ").strip()
        if ans == "q":
            break
        secs = round(time.time() - t0)
        if not ans:
            sc = 0
            print(acc("answer: ") + qj["answer"] + "\n" + wrap(qj.get("solution", "")))
        else:
            res = grade_answer(qj["q"], ans, f"{qj['answer']} — {qj.get('solution', '')}", "quant", quiet=True)
            sc = res.get("score") or 0
            print((ok("right") if res.get("correct") else bad("not quite")) + f" ({sc}/100, {secs}s)  " + wrap(res.get("feedback", "")))
            print(dim("answer: " + qj["answer"] + " — " + qj.get("solution", "")))
        L.log("events", {"kind": "drill", "subject": "quant", "topic": "interview", "score": sc, "q": qj["q"][:120], "secs": secs})
        if sc < 60:
            L.add_error(f"{qj['q'][:160]} → {qj['answer']}", "method", "quant", "interview", "drill")
        rounds += 1
        total += sc
        if input(dim("another? [Y/n] ")).strip().lower() not in ("", "y", "j"):
            break
    if rounds:
        print(f"{rounds} question(s), average {total // rounds}/100")


def drill_math(secs):
    best = max((e.get("n", 0) for e in L.read_log("events") if e.get("kind") == "drill" and e.get("topic") == "mental-math"), default=0)
    print(bold(f"mental maths, {secs} s") + dim(f"  (best {best})  type the answer, it moves on by itself; Esc stops"))
    end, n = time.time() + secs, 0
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        while time.time() < end:
            op = random.choice("+-×÷")
            a, b = random.randint(2, 100), random.randint(2, 100)
            if op == "+":
                q, r = f"{a} + {b}", a + b
            elif op == "-":
                q, r = f"{a + b} − {a}", b
            elif op == "×":
                a = random.randint(2, 12)
                q, r = f"{a} × {b}", a * b
            else:
                a = random.randint(2, 12)
                q, r = f"{a * b} ÷ {a}", b
            typed = ""
            while time.time() < end:
                left = int(end - time.time())
                sys.stdout.write(f"\r\033[K{dim(str(left).rjust(3))}  {bold(q)} = {typed}")
                sys.stdout.flush()
                if not select.select([fd], [], [], 0.25)[0]:
                    continue
                for ch in os.read(fd, 64).decode(errors="ignore"):  # raw: keys typed fast are not lost in a buffer
                    if ch == "\x1b":
                        end = 0
                    elif ch in ("\x7f", "\b"):
                        typed = typed[:-1]
                    elif ch.isdigit() or ch == "-":
                        typed += ch
                if typed == str(r):
                    n += 1
                    break
                if end == 0:
                    break
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    print(f"\r\033[K{bold(str(n))} right" + (acc("  new best!") if n > best else dim(f"  (best {best})")))
    L.log("events", {"kind": "drill", "subject": "quant", "topic": "mental-math", "n": n, "secs": secs})


def problem(args):
    if not args:
        die('learn problem "<name or url>" [ok|fail]')
    name, res = args[0], (args[1] if len(args) > 1 else "")
    if res not in ("ok", "fail"):
        res = "ok" if input("solved it? [y/n] ").strip().lower() in ("y", "j") else "fail"
    idea = input("the key idea, in one line (what makes it work): ").strip() or "?"
    front = f"Solve again: {name} — outline the approach and its complexity"
    path = L.topic_file("coding", "problems")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write("# Problems\nCoding problems to solve again. `learn problem` adds them; review asks for the approach.\n\n")
        f.write(f"{front} ::? {idea}\n")
    cid = L.card_id("coding", "problems", "explain", front)
    L.log("reviews", {"id": cid, "g": 3 if res == "ok" else 1, "s": 0})
    L.log("events", {"kind": "problem", "subject": "coding", "topic": "problems", "score": 100 if res == "ok" else 30})
    if res == "fail":
        L.add_error(f"could not solve {name}: {idea}", "method", "coding", "problems", "problem")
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


def sync(quiet=False):
    srv = L.conf()["server"]
    if not srv:
        die("no server: set  server = user@host:path  in learn.conf (learn conf), or learn deploy <user@host>")
    if not shutil.which("rsync"):
        die("rsync is missing")
    root = L.ROOT.rstrip("/") + "/"
    steps = [["rsync", "-az", "--delete", "--exclude", ".log", "--exclude", "*.pdf", root, srv.rstrip("/") + "/"],
             ["rsync", "-az", root + ".log/", srv.rstrip("/") + "/.log/"],
             ["rsync", "-az", srv.rstrip("/") + "/.log/", root + ".log/"]]
    subprocess.run(["ssh", srv.split(":")[0], "mkdir", "-p", srv.split(":", 1)[1] + "/.log"], check=False)
    for cmd in steps:
        if subprocess.run(cmd).returncode != 0:
            die("sync failed: " + " ".join(cmd))
    if not quiet:
        print(f"synced with {srv}")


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
    subprocess.run(["rsync", "-az", os.path.join(here, "learn.py"), os.path.join(here, "web.py"), f"{host}:{app}/"], check=True)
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
    name = host.split("@")[-1]
    print(f"phone page: http://{name}:{port}/?k={token}\n" + dim("open it on the phone (over Tailscale), add to home screen. "
          "learn sync swaps reviews (the plan runs it when it starts)"))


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


def jdump(x):
    print(json.dumps(x, ensure_ascii=False))


def json_cmd(args):
    what = args[0] if args else "today"
    need_root()
    if what == "today":
        pr = L.progress()
        due, new = L.queue()
        jdump({"plan": L.plan(), "due": len(due), "new": len(new), "streak": pr["streak"], "done": pr["today"],
               "level": pr["level"], "xp": pr["xp"], "matura": L.matura_days(), "tests": L.tests(14)})
    elif what == "next":
        where = args[1] if len(args) > 1 else ""
        due, new = L.queue(where)
        q = due + new
        card = dict(q[0], pfront=L.pretty(q[0]["front"]), pback=L.pretty(q[0]["back"])) if q else None
        jdump({"left": len(q), "due": len(due), "new": len(new), "card": card})
    elif what == "stats":
        stats(as_json=True)
    elif what == "topics":
        mast = L.mastery()
        jdump({s: L.topic_table(s, mast) for s in L.subjects()})
    elif what == "errors":
        errors(args[1:], as_json=True)
    elif what == "grade":  # learn json grade <card id>, the answer on stdin (the app's explain cards)
        cd = next((x for x in L.all_cards() if x["id"] == (args[1] if len(args) > 1 else "")), None)
        if not cd:
            die("no such card")
        jdump(grade_answer(cd["front"], sys.stdin.read(), cd["back"], cd["subject"], quiet=True))
    elif what == "widget":
        widget(args[1] if len(args) > 1 else "due streak plan tests")
    else:
        die("learn json today|next [where]|stats|topics|errors|grade <id>|widget [fields]")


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
            for t in L.tests(14)[:3]:
                rows.append({"c": [{"t": f"{t['days']}d", "c": "down" if t["days"] <= 3 else "warn"}, {"t": t["title"][:30]}]})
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


def rate(args):
    if len(args) < 2 or args[1] not in "1234":
        die("learn rate <card id> <1-4> [seconds]")
    L.log("reviews", {"id": args[0], "g": int(args[1]), "s": int(args[2]) if len(args) > 2 else 0})
    subprocess.run(["pkill", "-RTMIN+15", "waybar"], stderr=subprocess.DEVNULL)


# ------------------------------------------------------------------- main --
def main(argv):
    cmd, args = (argv[0], argv[1:]) if argv else ("today", [])
    flags = {a for a in args if a.startswith("--")}
    args = [a for a in args if not a.startswith("--")]
    opt = {f.split("=", 1)[0]: f.split("=", 1)[1] for f in flags if "=" in f}
    yes, as_json = "--yes" in flags, "--json" in flags
    if cmd in ("today", "t"):
        show_today("--fresh" in flags)
    elif cmd == "go":
        go(args)
    elif cmd == "plan":
        do_plan(args)
    elif cmd in ("review", "r"):
        review(args[0] if args else "")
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
        cards_from(args, as_json)
    elif cmd == "blurt":
        blurt(args[0] if args else "", opt.get("--text-file"), yes, as_json)
    elif cmd == "feynman":
        feynman(args[0] if args else "", opt.get("--text-file"), yes, as_json)
    elif cmd == "grade":
        grade(args)
    elif cmd == "sheet":
        sheet_check(args[1:], as_json) if args and args[0] == "check" else sheet(args)
    elif cmd == "tutor":
        tutor(args)
    elif cmd == "find":
        find(args[0] if args else "")
    elif cmd == "ocr":
        ocr(args)
    elif cmd == "drill":
        drill(args)
    elif cmd == "problem":
        problem(args)
    elif cmd == "export":
        export(args)
    elif cmd == "sync":
        sync()
    elif cmd == "serve":
        os.execvp(sys.executable, [sys.executable, os.path.join(os.path.dirname(os.path.realpath(__file__)), "web.py")] + args)
    elif cmd == "deploy":
        deploy(args)
    elif cmd == "due":
        due_cmd(args + list(flags))
    elif cmd == "json":
        json_cmd(args)
    elif cmd == "rate":
        rate(args)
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


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        print()
        sys.exit(130)
