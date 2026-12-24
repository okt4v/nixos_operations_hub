"""What the Planner page keeps and counts: tests (their topics, how ready you are, a schedule up to the day), the
timetable (which lesson is not put in yet, what is tomorrow), homework (WebUntis and eduvidual) and goals. Kept in ~/doc/learn/planner.json.
Timetable, homework and exams come from WebUntis when you are signed in (untis.py; here only its cache is read); else the
timetable is the one you clicked together."""

import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import sys

import edu as E
import learn as L
import untis as U

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
STEPS = {"learn": "learn it", "blurt": "write down what you know", "sheet": "practice tasks", "recheck": "check it once more", "cram": "every card once more"}
GOALS = {  # kind: (what is counted, per week or by a date)
    "time": ("minutes studied", "week"), "reviews": ("cards reviewed", "week"), "work": ("exercises", "week"),
    "questions": ("interview questions", "week"), "begun": ("Matura topics begun", "date"), "mastery": ("% mastery", "date"),
    "problems": ("Blind 75 problems solved", "date"),
}


def load(strict=False):
    """strict: a file that cannot be read stops (change() must never write over it); else it is said and taken as empty."""
    path = os.path.join(L.ROOT, "planner.json")
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            raise ValueError("not a JSON object")
    except FileNotFoundError:
        d = {}
    except (OSError, ValueError) as e:
        if strict:
            sys.exit(f"learn: {path} cannot be read: {e}")
        L.problem(path, e)
        d = {}
    return {"timetable": d.get("timetable") or {}, "tests": d.get("tests") or {}, "goals": d.get("goals") or [],
            "own": [h for h in d.get("own") or [] if isinstance(h, dict) and h.get("id") and h.get("due")],  # homework you put in yourself: {id, subject, text, due, given}
            # one-character keys: an old bug ticked the digits of an id one by one
            "homework": {k: v for k, v in (d.get("homework") or {}).items() if len(k) > 1},  # homework you ticked off (WebUntis, eduvidual): its id, the day
            "names": d.get("names") or {}}  # WebUntis subject, or edu:<course>: yours ("": none of them), where the guess is wrong


@contextlib.contextmanager
def change():
    """with change() as d: the file read, changed and written by one process at a time (the window starts several)."""
    path = os.path.join(L.ROOT, "planner.json")
    os.makedirs(L.LOG, exist_ok=True)
    with open(os.path.join(L.LOG, "planner.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        d = load(strict=True)
        yield d
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(path + ".new", path)


def today():
    return dt.date.fromtimestamp(L.day_start() + 12 * 3600)  # a day ends at 4 am


# ------------------------------------------------------------------- tests --
def key(t):
    return f"{t['date']}|{t['title']}"


def ready(rows):
    """How ready: the mean mastery of the test's topics, one not begun counts 0."""
    return round(sum(r["m"] or 0 for r in rows) / len(rows)) if rows else None


def schedule(days, rows, has_cards=True, per_day=2):
    """The steps for a test, spread over the days up to it: [(days from now, step, topic slug)]. A weak topic gets more
    of them. It is made anew from today's mastery every time, so it follows how the preparation goes."""
    need = []
    for r in sorted(rows, key=lambda r: r["m"] or 0):
        m = r["m"]
        need.append((r["slug"], ["learn", "blurt", "sheet"] if m is None and not r["cards"] else ["blurt", "sheet", "recheck"] if (m or 0) < 50
                     else ["sheet", "recheck"] if m < 75 else ["recheck"]))
    rounds = [(need[i][1][k], need[i][0]) for k in range(3) for i in range(len(need)) if k < len(need[i][1])]
    if days <= 0:
        return [(0, "cram", "")] if has_cards else []
    room = days - 1 if days > 1 and has_cards else days  # the last day is for everything once more
    steps = rounds[:room * per_day]
    out, used = [], {}
    for i, (what, slug) in enumerate(steps):
        d = i * room // len(steps)
        while used.get(d, 0) >= per_day:
            d += 1
        used[d] = used.get(d, 0) + 1
        out.append((d, what, slug))
    return out + ([(days - 1, "cram", "")] if has_cards else [])


PREP = os.path.expanduser("~/.cache/learn/prep")  # a test's conversation (classroom.chat), a file per test: {sid, log: [...], images}


def prep_path(k):
    os.makedirs(PREP, exist_ok=True)
    return os.path.join(PREP, hashlib.sha1(k.encode()).hexdigest()[:16] + ".json")


def load_prep(k):
    try:
        with open(prep_path(k), encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) and isinstance(c.get("log"), list) else {"sid": "", "log": [], "images": []}
    except (OSError, ValueError):
        return {"sid": "", "log": [], "images": []}


def talk(k):
    """Where the test's conversation stands: {n, last, t}, or None."""
    log = [m for m in load_prep(k)["log"] if isinstance(m, dict) and m.get("who") == "ai" and not m.get("err")]
    return {"n": len(log), "last": " ".join(str(log[-1].get("text", "")).split())[:160], "t": log[-1].get("t", 0)} if log else None


def tests(days=60, mast=None):
    """The tests of the calendar with their topics, readiness and schedule."""
    mast = mast if mast is not None else L.mastery()
    out, kept = [], load()["tests"]
    for t in L.tests(days):
        t = {**t, "kit": (kept.get(key(t)) or {}).get("kit")}  # what was found for it (classroom.py)
        if not t["subject"]:  # a test of a subject nobody knows: it is shown, nothing more
            out.append({**t, "key": key(t), "rows": [], "guess": False, "ready": None, "steps": []})
            continue
        table = L.topic_table(t["subject"], mast)
        rows = [r for r in table if r["slug"] in t["topics"]]
        guess = not rows
        if guess:  # nothing said: what class is doing, else what it did last
            rows = [r for r in table if r.get("cls") == "now"] or [r for r in table if r.get("cls") == "done"][-2:] \
                or sorted((r for r in table if r["m"] is not None), key=lambda r: r["m"])[:2] or table[:2]
        rows = [{k: r.get(k) for k in ("slug", "name", "m", "cards", "due")} for r in rows]
        steps = schedule(t["days"], rows, any(r["cards"] for r in rows))
        out.append({**t, "key": key(t), "rows": rows, "guess": guess, "ready": ready(rows), "talk": talk(key(t)),
                    "steps": [{"in": d, "day": (today() + dt.timedelta(days=d)).isoformat(), "do": w, "say": STEPS[w], "topic": s} for d, w, s in steps]})
    return out


def test_page(k):
    """One test's own page: the test (as tests() has it), and what is there for it: what you made for it (sheets,
    mock exams, blurts of its topics or with its name, of the last two months) and the subject's open homework."""
    t = next((x for x in tests(400) if x["key"] == k), None)
    if not t:
        sys.exit("learn: that test is not in the calendar or WebUntis any more")
    s, tag, tops = t["subject"], L.slug(t["title"])[:40], [r["slug"] for r in t["rows"]]
    since = L.NOW - 60 * L.DAY
    made = [e for e in L.library() if s and e["subject"] == s and e["kind"] in ("sheets", "exams", "blurts", "essays") and e["t"] >= since
            and (tag in e["name"] or any(x in e["name"] for x in tops))] if s else []
    return {**t, "ready": L.readiness(t), "made": made[:20], "homework": [h for h in open_homework() if s and h["subject"] == s][:8], "lang": L.lang(s) if s else "en"}


def set_topics(k, topics):
    with change() as d:
        d["tests"][k] = {**(d["tests"].get(k) or {}), "topics": topics}
        d["tests"] = {x: v for x, v in d["tests"].items() if x[:10] >= (today() - dt.timedelta(days=30)).isoformat()}


def test_blocks(mast, block):
    """Today's steps of the tests, for the day's plan."""
    out = []
    for t in tests(21, mast):
        when = "today" if t["days"] <= 0 else "tomorrow" if t["days"] == 1 else f"in {t['days']} days"
        for st in t["steps"]:
            if st["in"] == 0:
                cram = st["do"] == "cram"
                out.append({"kind": "cram" if cram else "test", "subject": t["subject"], "topic": st["topic"], "min": 15 if cram else block, "do": st["do"], "days": t["days"],
                            "why": f"{t['title']} {when}: {st['say']}"})
    return out


# --------------------------------------------------------------- timetable --
def lessons():
    """{today: subjects, todo: the ones whose lesson is not put in, next: the next school day's subjects, next_day}"""
    tt, d = load()["timetable"], today()
    known = set(L.subjects())
    un = U.cached()
    mine = subject_names()
    live = lambda x: bool(un.get("to")) and un["from"] <= x.isoformat() <= un["to"]  # noqa: E731

    def had(x):  # WebUntis: the lessons of a day that take place
        return [p for p in U.during([p for p in un["periods"] if p["date"] == x.isoformat()]) if p["state"] != "cancelled" and not p["under"]]

    def of(x):
        return [s for s in dict.fromkeys([mine.get(p["name"]) for p in had(x)] if live(x) else tt.get(DAYS[x.weekday()]) or []) if s in known]
    start = L.day_start()
    done = {e.get("subject") for e in L.read_log("events") if e["t"] >= start and e.get("kind") in ("lesson", "nolesson")}
    nxt = next((d + dt.timedelta(days=i) for i in range(1, 8 if not un.get("to") else 22) if of(d + dt.timedelta(days=i))), None)
    if live(d):  # only what is over; with what the teacher wrote down
        clock = dt.datetime.now().isoformat()[:16]
        over = {mine.get(p["name"]) for p in had(d) if f"{p['date']}T{p['end']}" <= clock}
        what = {}
        for p in had(d):
            t = (un.get("topics") or {}).get(str(p["id"]))
            if t and t not in what.setdefault(mine.get(p["name"]) or "", []):
                what[mine.get(p["name"]) or ""].append(t)
    else:
        over, what = None, {}
    return {"set": any(tt.values()) or bool(un.get("to")), "live": live(d), "topics": {k: "\n".join(v) for k, v in what.items() if v},
            "today": of(d), "todo": [s for s in of(d) if s not in done and (over is None or s in over)],
            "next": of(nxt) if nxt else [], "next_day": nxt.isoformat() if nxt else None, "next_in": (nxt - d).days if nxt else None}


# ---------------------------------------------------------------- WebUntis --
def subject_names(un=None):
    """{WebUntis subject: yours, or ""}: what you said, else a guess."""
    un = un if un is not None else U.cached()
    said = load()["names"]
    every = {x["name"]: x["long"] for k in ("periods", "homework", "exams") for x in un.get(k) or [] if x["name"]}
    return {n: said[n] if n in said else U.guess(n, long_) for n, long_ in every.items()}


def title(s):
    """A subject as a heading."""
    return s.upper() if s == "epwa" else s.capitalize()


def nice_name(x, mine=None):
    """A subject as it is shown: WebUntis' long name, shortened where it is a whole sentence."""
    return x["long"] if x["long"] and len(x["long"]) <= 22 else title((mine or {}).get(x["name"], "")) or x["name"] or x["long"] or x.get("note") or "lesson"  # a trip has only its note


def say(p):
    """What is special about a lesson (from U.during)."""
    if p["under"]:
        return f"during: {p['under']}"
    if not p["name"] and p["state"] != "cancelled":
        return p["note"]
    return U.change_word(p) if p["state"] in ("cancelled", "changed") else p["note"]


NO_DATE = 9999  # the days left of an assignment without a date: after everything else


def what(h):
    """A homework in words, on one line."""
    return " ".join((": ".join(x for x in (h["title"], h["text"]) if x) or h["remark"] or f"see {h['src']}").split())


def one_each(rows):
    """Teachers announce an eduvidual assignment in WebUntis too: one row then, the assignment, with what WebUntis says. It has to be the same
    subject and day, and WebUntis' text has to speak of eduvidual or handing in, or share a word with the assignment; in doubt both stay."""
    words = lambda t: {w[:7] for w in re.findall(r"[^\W\d_]{6,}", t.lower())}  # noqa: E731
    gone, uses = set(), {}
    for u in rows:
        if u["src"] != "WebUntis" or not u["subject"]:
            continue
        fits = [e for e in rows if e["src"] == "eduvidual" and (e["subject"], e["due"]) == (u["subject"], u["due"])
                and (words(u["text"]) & words(e["title"]) or re.search(r"eduvidual|moodle|hochladen|upload|abgabe|abgeben", u["text"], re.I))]
        if len(fits) > 1:
            fits = [e for e in fits if words(u["text"]) & words(e["title"])]
        if len(fits) == 1:
            uses.setdefault(fits[0]["id"], []).append(u)
            gone.add(u["id"])
    return [{**h, "done": h["done"] or any(u["done"] for u in uses[h["id"]]), "with": [u["id"] for u in uses[h["id"]]],
             "remark": "\n".join(x for x in (h["remark"], *(f"WebUntis: {u['text']}" for u in uses[h["id"]])) if x)} if h["id"] in uses else {**h, "with": []}
            for h in rows if h["id"] not in gone]


def homework(un=None, both=True):
    """Homework from WebUntis and eduvidual, what is still to do first: each with its subject, the days left and whether it is done."""
    un = un if un is not None else U.cached()
    mine, kept, out = subject_names(un), load(), []
    ticked = kept["homework"]
    for h in un.get("homework") or []:
        d = (dt.date.fromisoformat(h["due"]) - today()).days
        out.append({**h, "subject": mine.get(h["name"], ""), "show": nice_name(h, mine), "days": d, "done": bool(ticked[h["id"]]) if h["id"] in ticked else h["done"],
                    "src": "WebUntis", "title": "", "url": "", "time": "", "attached": []})
    ed = E.cached() if both else {}
    subs, names = E.course_subjects(kept["names"], ed), {c["id"]: c["name"] for c in ed.get("courses") or []}
    for t in ed.get("tasks") or []:
        s = subs.get(t["course"], "")
        out.append({"id": t["id"], "name": "", "long": names.get(t["course"], ""), "given": t["given"], "due": t["due"], "time": t["time"], "title": t["title"], "text": t["text"], "files": [],
                    "attached": t["files"], "remark": "  ·  ".join(x for x in (t["grade"], t["said"]) if x), "url": t["url"], "src": "eduvidual", "subject": s,
                    "show": title(s) or names.get(t["course"], "eduvidual"), "days": (dt.date.fromisoformat(t["due"]) - today()).days if t["due"] else NO_DATE,
                    "done": bool(ticked[t["id"]]) if t["id"] in ticked else t["done"]})
    for h in kept["own"] if both else []:
        out.append({"id": h["id"], "name": "", "long": "", "given": h.get("given", ""), "due": h["due"], "time": "", "title": "", "text": h.get("text", ""), "files": [], "attached": [],
                    "remark": "", "url": "", "src": "yours", "subject": h.get("subject", ""), "show": title(h.get("subject", "")) or "Homework",
                    "days": (dt.date.fromisoformat(h["due"]) - today()).days, "done": bool(ticked.get(h["id"]))})
    out = one_each(out)
    return sorted(out, key=lambda h: (h["done"], abs(h["days"]) if h["done"] or h["days"] < 0 else h["days"]))


def open_homework():
    """Still to do: what is due, and what was due in the last days (it may have been forgotten)."""
    return [h for h in homework() if not h["done"] and h["days"] >= -3]


def tick(which, done):
    """Homework ticked off or not, by their ids (one that is in both places counts in both)."""
    if isinstance(which, str):  # one id, not its characters
        which = [which]
    which = list(which) + [w for h in homework() if h["id"] in which for w in h["with"]]
    with change() as d:
        d["homework"].update({i: today().isoformat() if done else "" for i in which})
        un, ed = [{h["id"] for h in x} for x in (U.cached().get("homework") or [], E.cached().get("tasks") or [])]
        mine = {h["id"] for h in d["own"]}
        d["homework"] = {k: v for k, v in d["homework"].items() if k in which or k in mine or k in un or k in ed or not (ed if k.startswith("edu-") else un)}
    if os.path.exists(L.plan_path()):
        with L.change_plan() as blocks:
            for b in blocks:
                if b.get("hw") in which and b["state"] != "skipped":
                    b["state"] = "done" if done else "todo"


def add_homework(subject, text, due):
    """Homework said in class that is in no WebUntis: what went wrong, or ""."""
    text, day = " ".join((text or "").split()), L.parse_day(due or "")
    if not text:
        return "what is it?"
    if not day or day < today():
        return "a day still to come: 14.1., fri or morgen"
    with change() as d:
        old = (today() - dt.timedelta(days=60)).isoformat()
        d["own"] = [h for h in d["own"] if h["due"] >= old]
        d["own"].append({"id": f"own-{L.time.time_ns() // 1000000}", "subject": subject or "", "text": text, "due": day.isoformat(), "given": today().isoformat()})
    plan_homework()
    return ""


def drop_homework(i):
    """One you put in yourself is gone, from today's plan too."""
    with change() as d:
        d["own"] = [h for h in d["own"] if h["id"] != i]
        d["homework"].pop(i, None)
    if os.path.exists(L.plan_path()):
        with L.change_plan() as blocks:
            blocks[:] = [b for b in blocks if b.get("hw") != i or b["state"] == "done"]


def homework_blocks():
    """Homework due by the day after tomorrow, as blocks of the day's plan."""
    out = []
    for h in open_homework():
        if 0 <= h["days"] <= 2 and len(out) < 4:
            when = ("today", "tomorrow", "in 2 days")[h["days"]]
            out.append({"kind": "homework", "subject": h["subject"] or L.slug(h["show"]) or "school", "topic": "", "min": 20, "hw": h["id"], "days": h["days"],
                        "why": f"due {when}{' ' + h['time'] if h['time'] else ''}: {what(h)[:160]}"})
    return out


def follow(old, new):
    """After a sync: today's plan takes in new homework, and a test that was moved keeps the topics you chose."""
    was = {e["id"]: e for e in old.get("exams") or []}
    mine = {**subject_names(old), **subject_names(new)}
    moved = {key(exam_row(was[e["id"]], mine)): key(exam_row(e, mine)) for e in new["exams"] if e["id"] in was}
    moved = {a: b for a, b in moved.items() if a != b}
    if any(a in load()["tests"] for a in moved):
        with change() as d:
            d["tests"] = {moved.get(k, k): v for k, v in d["tests"].items()}
    plan_homework()


def plan_homework():
    """Today's plan takes in new homework; what was handed in on eduvidual is done there too."""
    if os.path.exists(L.plan_path()):
        rows, new = homework(), homework_blocks()
        with L.change_plan() as blocks:
            have = {b.get("hw") for b in blocks}
            sent = {i for h in rows if h["done"] for i in (h["id"], *h["with"])}
            have |= {h["id"] for h in rows if have & set(h["with"])}  # planned before its assignment appeared
            for b in blocks:
                if b.get("hw") in sent and b["state"] == "todo":
                    b["state"] = "done"
            more = [{**b, "state": "todo"} for b in new if b["hw"] not in have]
            at = next((i for i, b in enumerate(blocks) if b["state"] == "todo" and b["kind"] != "review"), len(blocks))
            blocks[at:at] = more


def exam_row(e, mine):
    """An exam as a test: "Mathe SA: 1. Schularbeit", nothing twice."""
    s = mine.get(e["name"], "")
    name = title(s) or e["long"] or e["name"]
    for x in (e["kind"], e["title"]):
        if x and x.lower() not in name.lower():
            name += f" {x}"
    return {"date": e["date"], "title": name.strip() or "Test", "subject": s}


def school_tests(days):
    un = U.cached()
    mine, out = subject_names(un), []
    for e in un.get("exams") or []:
        n = (dt.date.fromisoformat(e["date"]) - dt.date.today()).days
        if 0 <= n <= days:
            note = "  ·  ".join(x for x in (f"{e['start']}–{e['end']}" if e["start"] not in ("", "00:00") else "", e["room"], e["text"]) if x)
            out.append({**exam_row(e, mine), "days": n, "note": note, "src": "WebUntis", "text": f"{e['title']} {e['text']}"})
    return out


def school():
    """What the window shows of WebUntis: {on: False}, or everything there is."""
    un = U.cached()
    if not os.path.exists(U.CRED):
        return {"on": False}
    mine = subject_names(un)
    every = U.during(un.get("periods") or [])
    every = U.join([p for p in every if p["state"] == "exam"]) + [p for p in every if p["state"] != "exam"]  # a test over three lessons is one
    ps = [{**p, "subject": mine.get(p["name"], ""), "show": nice_name(p, mine), "topic": (un.get("topics") or {}).get(str(p["id"]), ""),
           "say": say(p)} for p in every]
    longs = {x["name"]: x["long"] for k in ("periods", "homework", "exams") for x in un.get(k) or []}
    return {"on": True, "at": un.get("at") or 0, "tried": un.get("tried") or 0, "error": un.get("error") or "", "again": bool(un.get("again")), "user": un.get("user") or "",
            "school": un.get("school") or "", "from": un.get("from") or "", "to": un.get("to") or "", "hidden": un.get("hidden") or [],
            "periods": ps, "homework": homework(un, False), "absences": un.get("absences") or [], "messages": un.get("messages") or [], "holidays": un.get("holidays") or [],
            "names": [{"name": n, "long": longs.get(n, ""), "subject": s} for n, s in sorted(mine.items())]}


def edu():
    """eduvidual's state, for the window."""
    if not os.path.exists(E.CRED):
        return {"on": False}
    d = E.cached()
    return {"on": True, **{k: d.get(k) or v for k, v in (("at", 0), ("tried", 0), ("error", ""), ("again", False), ("user", ""), ("missing", []))}}


def courses():
    """The eduvidual page: your courses with their material, what is new, whose subject each is."""
    d = E.cached()
    subs, week = E.course_subjects(load()["names"], d), L.NOW - 7 * L.DAY
    first = d.get("first") or {}
    out = []
    for c in d.get("courses") or []:
        got = (d.get("contents") or {}).get(str(c["id"]))
        secs = [{**s, "mods": [{**m, "new": first.get(str(m["id"]), 0) > week} for m in s["mods"]]} for s in (got or {}).get("sections") or []]
        out.append({**c, "url": f"{E.SITE}/course/view.php?id={c['id']}", "subject": subs[c["id"]], "read": bool(got), "sections": secs, "new": sum(m["new"] and m["kind"] != "label" for s in secs for m in s["mods"])})
    return {"edu": edu(), "courses": sorted(out, key=lambda c: (not c["live"], c["name"].lower()))}


def homework_page():
    sc = school()
    return {"rows": homework(), "edu": edu(), "school": {k: sc.get(k) for k in ("on", "at", "tried", "error", "again", "user", "hidden")}}


def school_day():
    """For Today, the widget and the terminal: the lessons of today while there are any left, else of the next school day."""
    un = U.cached()
    if not un.get("periods"):
        return None
    mine, clock = subject_names(un), dt.datetime.now().isoformat()[:16]
    left = [p for p in un["periods"] if f"{p['date']}T{p['end']}" > clock]
    day = next((p["date"] for p in left if p["state"] != "cancelled"), None)
    if not day:
        return None
    ps = U.join(U.during([p for p in un["periods"] if p["date"] == day]))
    return {"date": day, "when": U.day_word(day), "in": (dt.date.fromisoformat(day) - dt.date.today()).days,
            "lessons": [{"start": p["start"], "end": p["end"], "show": nice_name(p, mine), "room": p["room"] or ("" if p["name"] else f"until {p['end']}"), "state": p["state"], "under": p["under"], "say": say(p),
                         "now": f"{day}T{p['start']}" <= clock < f"{day}T{p['end']}", "over": f"{day}T{p['end']}" <= clock} for p in ps]}


# ------------------------------------------------------------------- goals --
def goal_now(g):
    """What a goal counts, now."""
    import stats as T
    of = g.get("of") or ""
    space = of if of in ("school", "quant") else ""
    mine = lambda s: L.in_space(s, space) if not of or space else s == of  # noqa: E731
    week = today() - dt.timedelta(days=today().weekday())
    base = dt.datetime(week.year, week.month, week.day, 4).timestamp()
    k = g["kind"]
    if k == "time":
        return round(sum(v for day in T.study_time(today().weekday() + 1) for s, v in day.items() if mine(s)) / 60)
    if k == "reviews":
        return sum(r["t"] >= base and mine(r["sub"]) for r in L.reviews())
    evs = [e for e in L.read_log("events") if e["t"] >= base and mine(e.get("subject") or "")]
    if k == "work":
        return sum(e.get("kind") in T.WORK for e in evs)
    if k == "questions":
        return sum(e.get("topic") == "interview" for e in evs)
    if k == "problems":
        import more as M
        solved = M.solved_problems()
        return sum(solved.get(p, 0) >= 100 for ps in M.BLIND75.values() for p in ps.split())
    sm = [e for s, e in T.subject_mastery().items() if mine(s)]
    if k == "begun":
        return sum(e["matura_begun"] for e in sm)
    ms = [e["m"] for e in sm if e["m"] is not None]
    return round(sum(ms) / len(ms)) if ms else 0


def goals():
    out = []
    for g in load()["goals"]:
        if g.get("kind") not in GOALS:
            continue
        now, per = goal_now(g), GOALS[g["kind"]][1]
        if per == "week":
            should = g["target"] * (today().weekday() + 1) / 7
            left = 6 - today().weekday()
            say = f"{left + 1} days left this week" if left else "the week ends today"
        else:
            a, b = dt.date.fromisoformat(g["from"]), dt.date.fromisoformat(g["by"])
            part = min(max((today() - a).days / max((b - a).days, 1), 0), 1)
            should = g["start"] + (g["target"] - g["start"]) * part
            left = (b - today()).days
            say = f"{left} days left" if left > 0 else "the day is here" if not left else "the day has passed"
        out.append({**g, "now": now, "unit": GOALS[g["kind"]][0], "per": per, "should": round(should), "left": say,
                    "state": "done" if now >= g["target"] else "behind" if now < 0.85 * should else "on track"})
    return out


def add_goal(g):
    if g.get("kind") not in GOALS or not int(g.get("target") or 0) > 0:
        return "a goal and a number"
    new = {"id": str(int(L.NOW * 10)), "kind": g["kind"], "of": g.get("of") or "", "target": int(g["target"]), "from": today().isoformat()}
    if GOALS[g["kind"]][1] == "date":
        by = L.parse_day(g.get("by") or "")
        if not by or by <= today():
            return "a date that is still to come"
        new.update(by=by.isoformat(), start=goal_now(new))
        if new["start"] >= new["target"]:
            return f"that is reached already ({new['start']})"
    with change() as d:
        d["goals"].append(new)
    return ""


def drop_goal(i):
    with change() as d:
        d["goals"] = [g for g in d["goals"] if g["id"] != i]


def overview(space=""):
    """The Planner page, and what Today shows of it."""
    return {"tests": [t for t in tests(60) if L.in_space(t["subject"] or "school", space)] if space != "quant" else [], "timetable": load()["timetable"],
            "hidden": [{k: t[k] for k in ("key", "title", "date")} for t in L.tests(60, hidden=True)] if space != "quant" else [],
            "school": school() if space != "quant" else {"on": False}, "day": school_day() if space != "quant" else None, "homework": open_homework() if space != "quant" else [],
            "edu": edu(), "lessons": lessons(), "goals": [g for g in goals() if not space or not g["of"] or g["of"] == space or (g["of"] not in ("school", "quant") and L.in_space(g["of"], space))],
            "kinds": {k: {"unit": u, "per": p} for k, (u, p) in GOALS.items()}}
