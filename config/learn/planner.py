"""What the Planner page keeps and counts: tests (their topics, how ready you are, a schedule up to the day), the
timetable (which lesson is not put in yet, what is tomorrow) and goals. Kept in ~/doc/learn/planner.json."""

import contextlib
import datetime as dt
import fcntl
import json
import os

import learn as L

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
STEPS = {"learn": "learn it", "blurt": "write down what you know", "sheet": "practice tasks", "recheck": "check it once more", "cram": "every card once more"}
GOALS = {  # kind: (what is counted, per week or by a date)
    "time": ("minutes studied", "week"), "reviews": ("cards reviewed", "week"), "work": ("exercises", "week"),
    "questions": ("interview questions", "week"), "begun": ("Matura topics begun", "date"), "mastery": ("% mastery", "date"),
    "problems": ("Blind 75 problems solved", "date"),
}


def load():
    try:
        with open(os.path.join(L.ROOT, "planner.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    return {"timetable": d.get("timetable") or {}, "tests": d.get("tests") or {}, "goals": d.get("goals") or []}


@contextlib.contextmanager
def change():
    """with change() as d: the file read, changed and written by one process at a time (the window starts several)."""
    path = os.path.join(L.ROOT, "planner.json")
    os.makedirs(L.LOG, exist_ok=True)
    with open(os.path.join(L.LOG, "planner.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        d = load()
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


def tests(days=60, mast=None):
    """The tests of the calendar with their topics, readiness and schedule."""
    mast = mast if mast is not None else L.mastery()
    out = []
    for t in L.tests(days):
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
        out.append({**t, "key": key(t), "rows": rows, "guess": guess, "ready": ready(rows),
                    "steps": [{"in": d, "day": (today() + dt.timedelta(days=d)).isoformat(), "do": w, "say": STEPS[w], "topic": s} for d, w, s in steps]})
    return out


def set_topics(k, topics):
    with change() as d:
        d["tests"][k] = {"topics": topics}
        d["tests"] = {x: v for x, v in d["tests"].items() if x[:10] >= (today() - dt.timedelta(days=30)).isoformat()}


def test_blocks(mast, block):
    """Today's steps of the tests, for the day's plan."""
    out = []
    for t in tests(21, mast):
        when = "today" if t["days"] <= 0 else "tomorrow" if t["days"] == 1 else f"in {t['days']} days"
        for st in t["steps"]:
            if st["in"] == 0:
                cram = st["do"] == "cram"
                out.append({"kind": "cram" if cram else "test", "subject": t["subject"], "topic": st["topic"], "min": 15 if cram else block, "do": st["do"],
                            "why": f"{t['title']} {when}: {st['say']}"})
    return out


# --------------------------------------------------------------- timetable --
def lessons():
    """{today: subjects, todo: the ones whose lesson is not put in, next: the next school day's subjects, next_day}"""
    tt, d = load()["timetable"], today()
    known = set(L.subjects())
    of = lambda x: [s for s in dict.fromkeys(tt.get(DAYS[x.weekday()]) or []) if s in known]  # noqa: E731
    start = L.day_start()
    done = {e.get("subject") for e in L.read_log("events") if e["t"] >= start and e.get("kind") in ("lesson", "nolesson")}
    nxt = next((d + dt.timedelta(days=i) for i in range(1, 8) if of(d + dt.timedelta(days=i))), None)
    return {"set": any(tt.values()), "today": of(d), "todo": [s for s in of(d) if s not in done],
            "next": of(nxt) if nxt else [], "next_day": nxt.isoformat() if nxt else None, "next_in": (nxt - d).days if nxt else None}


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
        by = L.parse_date(g.get("by") or "")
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
            "lessons": lessons(), "goals": [g for g in goals() if not space or not g["of"] or g["of"] == space or (g["of"] not in ("school", "quant") and L.in_space(g["of"], space))],
            "kinds": {k: {"unit": u, "per": p} for k, (u, p) in GOALS.items()}}
