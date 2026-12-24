"""day: the plan with its times (sessions.py), the morning's things for today, the evening close, the hours and the wind-down (bin/day has the commands).

Today's things (as many as you like) are taskwarrior tasks with the tag `next`, which puts them at the top of the tasks widget. What a
day was is ~/.local/share/hub/day/<day>.json: {opened, started, picks: [uuid], closed, line}; the evening also goes
into ~/doc/notes/daily/<day>.md. The window (config/apps/dayapp.py) reads `day json <page>` and writes
`day save <page>` (JSON on stdin).
"""

import concurrent.futures
import ctypes
import datetime as dt
import glob
import json
import os
import re
import select
import signal
import subprocess
import sys
import time

import hours as H
import school
import screen
import sessions as P
import wind as W

NOTES = os.environ.get("HUB_NOTES_DIR") or os.path.expanduser("~/doc/notes")
INBOX = os.path.join(NOTES, "inbox.md")
EVERY = 5  # seconds between two looks at the focused window
IDLE = 180  # seconds without a key or the pointer: nobody there


def die(msg):
    sys.exit(f"day: {msg}")


def out(cmd, **kw):
    """A program's output, "" when it is missing or fails."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, **kw)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def js(cmd, empty):
    try:
        return json.loads(out(cmd) or "null") or empty
    except ValueError:
        return empty


# ------------------------------------------------------------ what a day was --
def day_path(d):
    return os.path.join(H.DATA, "day", f"{d}.json")


def load(d=None):
    try:
        with open(day_path(d or H.day_of())) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def store(d=None, **new):
    p = day_path(d or H.day_of())
    os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
    data = load(d) | new
    with open(p + ".new", "w") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(p + ".new", p)


# ------------------------------------------------------------------- tasks --
def task(*args):
    """taskwarrior without questions; an error is ours."""
    r = subprocess.run(["task", "rc.confirmation=off", "rc.bulk=0", "rc.recurrence.confirmation=no", "rc.verbose=new-uuid", *args],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode:
        die(f"task {' '.join(args)}: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def tasks(*filt):
    return sorted(js(["task", "rc.verbose=nothing", "rc.json.array=on", *filt, "export"], []), key=lambda t: -t.get("urgency", 0))


def due(date):
    """A deadline: the end of that day (a date alone would be its first minute, overdue all day)."""
    return f"due:{date}T23:59"


def add_task(text, by, *attrs):
    """Its uuid. The text is taken as it is: "Psychologie: p. 12" must not become an attribute. by: the deadline, a
    date (every task has one; the hook in home/shell.nix refuses a task without)."""
    text = " ".join(text.split())
    m = re.search(r"[0-9a-f]{8}-[0-9a-f-]{27}", task("add", due(by), *attrs, "--", text))
    return m.group(0) if m else die(f"task did not say which task '{text}' became")


def local_day(stamp):
    """taskwarrior's 20261220T225900Z as the local day, 20261220; "" for none."""
    if not stamp:
        return ""
    return f"{dt.datetime.strptime(stamp, '%Y%m%dT%H%M%SZ').replace(tzinfo=dt.timezone.utc).astimezone():%Y%m%d}"


def slim(t):
    return {"uuid": t["uuid"], "text": t["description"], "done": t["status"] == "completed", "project": t.get("project", ""),
            "due": local_day(t.get("due", ""))}


def picks():
    """Today's things, else the ones carried over from before."""
    ids = load().get("picks")
    if ids is None:
        return [slim(t) for t in tasks("status:pending", "+next")]
    have = {t["uuid"]: t for t in tasks(*(" or ".join(f"uuid:{u}" for u in ids)).split())} if ids else {}
    return [slim(have[u]) for u in ids if u in have and have[u]["status"] != "deleted"]


# ------------------------------------------------------------- what is there --
def lessons():
    d = js([os.path.join(H.HUB, "bin", "learn"), "json", "widget", "lessons"], {})
    rows = [[c["t"] for c in r["c"]] for r in d.get("rows", [])]
    return {"when": rows[0][0], "rows": rows[1:]} if rows else {"when": "", "rows": []}


def agenda():
    today = H.day_of()
    return [{"time": e["start"], "title": e["title"]} for e in P.events(today, today)[today.isoformat()]]


def homework():
    rows = js([os.path.join(H.HUB, "bin", "learn"), "json", "homework"], {}).get("rows", [])
    r = [{"days": h["days"], "text": f"{h['show']}: " + " ".join((h["title"] or h["text"] or h["remark"] or h["src"]).split())[:90]}
         for h in rows if not h["done"] and -3 <= h["days"] <= 7]
    return sorted(r, key=lambda h: h["days"])[:8]


def study():
    d = js([os.path.join(H.HUB, "bin", "learn"), "json", "today"], {})
    return {"due": d.get("due", 0), "tests": [{"days": t["days"], "title": t["title"]} for t in d.get("tests", [])][:4],
            "plan": [{"text": f"{b['subject'] or 'cards'}: {(b['topic'] or 'review').replace('-', ' ')}", "min": b["min"], "why": b.get("why", "")}
                     for b in d.get("plan", []) if b["state"] == "todo"][:6]}


def inbox():
    try:
        with open(INBOX) as f:
            return [ln.rstrip("\n") for ln in f if ln.startswith("- ") and ln.strip() != "-"]
    except OSError:
        return []


def commits():
    since, n = dt.datetime.combine(H.day_of(), dt.time(H.STARTS)).isoformat(), []
    for d in [*glob.glob(os.path.expanduser("~/dev/*/*/")), H.HUB]:
        if os.path.exists(os.path.join(d, ".git")):
            k = len(out(["git", "-C", d, "log", "--oneline", f"--since={since}"]).splitlines())
            if k:
                n.append({"name": "ophub" if d == H.HUB else os.path.basename(d.rstrip("/")), "n": k})
    return n


def together(**fs):
    """Every part at once: each asks a program that takes its time."""
    with concurrent.futures.ThreadPoolExecutor() as ex:
        fut = {k: ex.submit(f) for k, f in fs.items()}
        return {k: f.result() for k, f in fut.items()}


def morning():
    d = load()
    return {"day": str(H.day_of()), "started": bool(d.get("started")),
            **together(picks=picks, lessons=lessons, agenda=agenda, homework=homework, study=study,
                       tasks=lambda: [slim(t) for t in tasks("status:pending", "-WAITING")[:12]])}


def evening():
    d = load()
    start = dt.datetime.combine(H.day_of(), dt.time(H.STARTS)).strftime("%Y-%m-%dT%H:%M:%S")
    today, plan = H.day_of(), P.read()
    return {"day": str(today), "closed": d.get("closed", ""), "line": d.get("line", ""), "inbox": inbox(), "wind": W.info(),
            "time": H.summary(H.span()), "habits": P.habits(plan, today),
            "sessions": [{**o, "missed": o in P.missed(plan, dt.datetime.now())} for o in P.occurrences(plan, today)],
            **together(picks=picks, lessons=lessons, commits=commits, finished=lambda: [slim(t) for t in tasks("status:completed", f"end.after:{start}")])}


def time_page(which):
    days = H.span(which)
    return {**H.summary(days), "screen": screen.summary(days, top=12)}


# ---------------------------------------------------------------- saving it --
def refresh():
    """The tasks widget now, not in two minutes."""
    data = out([os.path.join(H.HUB, "bin", "widgets"), "data", "tasks"])
    if data:
        out(["timeout", "5", "eww", "update", f"d_tasks={data.strip()}"])


def save_morning(new):
    """new: {picks: [{text, uuid?}]}, as many as there are."""
    ids, have = [], {t["uuid"]: t for t in tasks("status:pending")}
    by_text = {t["description"]: t["uuid"] for t in have.values()}
    old = {p["uuid"]: p for p in picks()}
    for p in [p for p in new["picks"] if p["text"].strip()]:
        text, u = " ".join(p["text"].split()), p.get("uuid")
        if u in old and old[u]["done"]:
            ids.append(u)  # done already, still one of today's
            continue
        if u not in have:
            u = by_text.get(text) or add_task(text, H.day_of(), "+next")  # today's: due today
        elif have[u]["description"] != text:
            task(u, "modify", "--", text)
        if u in have and "next" not in have[u].get("tags", []):
            task(u, "modify", "+next")
        if u not in ids:
            ids.append(u)
    for u, t in have.items():
        if "next" in t.get("tags", []) and u not in ids:
            task(u, "modify", "-next")
    store(started=f"{dt.datetime.now():%H:%M}", picks=ids)
    refresh()


def save_evening(new):
    """new: {picks: {uuid: done|tomorrow|later}, inbox: {line: task|note|delete}, line}."""
    day, now = H.day_of(), dt.datetime.now()
    mine = picks()
    for p in mine:
        what = new.get("picks", {}).get(p["uuid"], "tomorrow")
        if p["done"]:
            p["became"] = "done"
            continue
        p["became"] = what
        if what == "done":
            task(p["uuid"], "done")
        else:  # still to do: its deadline no earlier than tomorrow, or in a week for one put off
            by = day + dt.timedelta(days=1 if what == "tomorrow" else 7)
            if (p["due"] or "99") < f"{by:%Y%m%d}":
                task(p["uuid"], "modify", due(by))
            if what == "later":
                task(p["uuid"], "modify", "-next")
    note = []
    gone = set()
    for ln, what in new.get("inbox", {}).items():
        if ln not in inbox() or what not in ("task", "note", "delete"):
            continue
        text = re.sub(r"^- (\d{4}-\d\d-\d\d \d\d:\d\d )?", "", ln)
        if what == "task":  # by the day at its end (t ... friday), else in a week
            try:
                f = P.task_line(text.split(), day)
            except ValueError:
                f = {"text": text, "due": day + dt.timedelta(days=7)}
            add_task(f["text"], f["due"])
        elif what == "note":
            note.append(f"- {text}")
        gone.add(ln)
    if gone:
        with open(INBOX) as f:  # read again: `cap` may have added a line
            keep = [ln for ln in f if ln.rstrip("\n") not in gone]
        with open(INBOX, "w") as f:
            f.writelines(keep)
    line = " ".join(new.get("line", "").split())
    t = H.summary(H.span())
    text = [f"## Evening, {now:%H:%M}", ""]
    text += [f"- [{'x' if p['became'] == 'done' else ' '}] {p['text']}" + ("" if p["became"] == "done" else f" ({p['became']})") for p in mine]
    text += note
    if t["total"] >= 60:
        text += ["", "Time: " + ", ".join(f"{c} {H.human(s)}" for c, s in t["cats"].items() if s >= 60)]
    if line:
        text += ["", line]
    p = os.path.join(NOTES, "daily", f"{day}.md")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    old = os.path.exists(p) and os.path.getsize(p) > 0
    with open(p, "a") as f:
        f.write(("\n" if old else "") + "\n".join(text) + "\n")
    store(closed=f"{now:%H:%M}", line=line)
    refresh()


# ---------------------------------------------------------------- the plan --
def learn(what, empty):
    return js([os.path.join(H.HUB, "bin", "learn"), "json", what], empty)


def day_of_plan(d, date, today, events, now=None):
    """Everything with a time on one day."""
    now = now or dt.datetime.now()
    late, gone = P.bedtime(date), P.missed(d, now) if date == today else []
    sessions = [{**o, "late": P.mins(o["start"]) + o["min"] > late, "missed": o in gone} for o in P.occurrences(d, date)]
    return {"date": date.isoformat(), "today": date == today, "lessons": P.lessons(date), "events": events.get(date.isoformat(), []), "sessions": sessions,
            "bedtime": P.hm(late % (24 * 60)),
            "reminders": sorted(({"id": r["id"], "time": r["time"], "text": r["text"], "repeat": r["repeat"], "date": r["date"]}
                                 for r in d["reminders"] if P.reminds_on(r, date)), key=lambda r: r["time"])}


def plan_page(which=""):
    today = H.day_of()
    date = dt.date.fromisoformat(which) if which else today
    monday, d = date - dt.timedelta(days=date.weekday()), P.read()
    events = P.events(monday, monday + dt.timedelta(days=6))
    return {"monday": monday.isoformat(), "today": today.isoformat(),
            "days": [day_of_plan(d, monday + dt.timedelta(days=i), today, events) for i in range(7)]}


def suggest(which=""):
    """Plan my day: what should be in it, placed into the free time. Nothing is saved."""
    now, today = dt.datetime.now(), H.day_of()
    date = dt.date.fromisoformat(which) if which else today
    if date < today:
        return {"date": date.isoformat(), "rows": [], "left": 0}
    d = P.read()
    want = P.wanted(date, today, learn("today", {}).get("plan", []) if date == today else [],
                    learn("planner", {}).get("tests", []) if date != today else [], P.occurrences(d, date))
    placed, left = P.place(want, P.free(d, date, now, P.lessons(date), P.events(date, date)[date.isoformat()]))
    return {"date": date.isoformat(), "rows": placed, "left": len(left)}


def card(now, day, run, pause):
    """The one thing to do now."""
    if run:
        return {"kind": "running", "title": run["subject"], "sub": f"{max(0, int(run['end'] - now.timestamp() + 59) // 60)} minutes left"}
    at = P.minute(now)
    if lesson := next((p for p in day["lessons"] if P.mins(p["start"]) <= at < P.mins(p["end"])), None):
        return {"kind": "lesson", "title": lesson["title"], "sub": f"until {lesson['end']}  {lesson['room']}".strip()}
    todo = [o for o in day["sessions"] if o["state"] == "todo"]
    if o := next((o for o in todo if P.mins(o["start"]) - P.SOON <= at < P.mins(o["start"]) + o["min"]), None):
        return {"kind": "session", "title": f"{o['subject']}  {o['topic']}".strip(), "sub": f"{o['start']} · {o['min']} min", "id": o["id"], "date": o["date"]}
    if e := next((e for e in day["events"] if e["start"] and P.mins(e["start"]) <= at < max(P.mins(e["end"]), P.mins(e["start"]) + 1)), None):
        return {"kind": "event", "title": e["title"].strip(), "sub": f"until {e['end']}"}
    if pause:
        return {"kind": "break", "title": "Break", "sub": f"{max(1, int(pause - now.timestamp() + 59) // 60)} minutes: get up, drink something"}
    coming = [(o["start"], o["subject"]) for o in todo] + [(p["start"], p["title"]) for p in day["lessons"]] + [
        (e["start"], e["title"]) for e in day["events"] if e["start"]]
    if later := min((c for c in coming if P.mins(c[0]) > at), default=None, key=lambda c: P.mins(c[0])):
        return {"kind": "free", "title": f"Free until {later[0]}", "sub": f"then {later[1]}"}
    if at < 18 * 60:
        return {"kind": "free", "title": "Nothing planned from here on", "sub": "start a session, or let the free time be free"}
    return {"kind": "done", "title": "Nothing else planned", "sub": "start a session, plan one, or call it a day"}


def card_page():
    """What changes by the minute: the card, today by the hour, the habits. No learn, so it is quick."""
    now, today, d = dt.datetime.now(), H.day_of(), P.read()
    day = day_of_plan(d, today, today, P.events(today, today), now)
    return {"day": today.isoformat(), "card": card(now, day, d["run"], d.get("pause", 0)), "timeline": day, "habits": P.habits(d, today),
            "strip": H.strip(today, now) if W.switch("track") else [], "rate": next((o for o in reversed(day["sessions"]) if o["state"] == "done" and not o["rating"]), None)}


def now_page():
    now, today, d = dt.datetime.now(), H.day_of(), P.read()
    tomorrow = today + dt.timedelta(days=1)
    events = P.events(today, tomorrow)
    got = together(picks=picks, homework=homework, study=study, tasks=lambda: [slim(t) for t in tasks("status:pending", "-next", "-WAITING")[:6]])
    day = day_of_plan(d, today, today, events, now)
    return {"day": today.isoformat(), "card": card(now, day, d["run"], d.get("pause", 0)),
            "strip": H.strip(today, now) if W.switch("track") else [],
            "rate": next((o for o in reversed(day["sessions"]) if o["state"] == "done" and not o["rating"]), None),
            "habits": P.habits(d, today), "modes": [os.path.basename(f)[:-3] for f in sorted(glob.glob(os.path.join(H.HUB, "config", "mode", "*.sh")))],
            "timeline": day, "tomorrow": day_of_plan(d, tomorrow, today, events, now), "picks": got["picks"], "tasks": got["tasks"],
            "homework": got["homework"], "tests": got["study"]["tests"], "due": got["study"]["due"]}


def week_page(which=""):
    today = H.day_of()
    date = dt.date.fromisoformat(which) if which else today
    d = P.week(P.read(), date, today)
    days = [dt.date.fromisoformat(x) for x in d["days"] if x <= today.isoformat()]
    return {**d, "time": H.summary(days) if days else None, "tests": study()["tests"]}


def save_plan(new):
    """new: {op, ...}: one change from the window."""
    op = new.pop("op", "")
    if op == "start":
        return P.start(new.get("id"), new.get("date"), new.get("subject", ""), new.get("minutes", 25))
    if op == "stop":
        return P.stop()
    if op == "quick":
        return quick(new["text"])
    if op == "pick":  # one of today's things, ticked on Now
        if load().get("picks") is None:
            store(picks=[p["uuid"] for p in picks()])  # a done one stays one of today's
        task(new["uuid"], "done") if new["done"] else task(new["uuid"], "modify", "status:pending")
        return refresh()
    if op == "undo":
        return f"taken back: {P.take_back()}"
    said = {"add": "added", "edit": "changed", "delete": "deleted", "skip": "skipped", "done": "done", "reopen": "open again", "tomorrow": "moved to tomorrow",
            "unremind": "reminder removed", "reminder": "changed", "unhabit": "habit removed"}.get(op, "")
    with P.change(undo=said) as d:
        if op == "add":
            for row in new["rows"]:
                P.add(d, row["date"], row["start"], row["min"], row["subject"], row.get("topic", ""), row.get("repeat", ""))
        elif op == "edit":
            P.edit(d, new["id"], new["date"], new["to"], new["start"], new["min"], new["subject"], new.get("topic", ""), new.get("repeat", ""),
                   new.get("only", False))
        elif op == "delete":
            P.remove(d, new["id"], new.get("date"), new.get("later", False))
        elif op in ("done", "skip"):
            P.mark(d, new["id"], new["date"], state="done" if op == "done" else "skipped")
        elif op == "reopen":
            P.reopen(d, new["id"], new["date"])
        elif op == "rate":
            P.rate(d, new["id"], new["date"], new["rating"])
        elif op == "tomorrow":
            P.move(d, new["id"], new["date"], (dt.date.fromisoformat(new["date"]) + dt.timedelta(days=1)).isoformat())
        elif op == "again":
            P.again(d, new["id"], new["date"])
        elif op == "unremind":
            P.unremind(d, new["id"], new.get("date"))
        elif op == "reminder":
            P.edit_reminder(d, new["id"], new["to"], new["time"], new["text"], dt.datetime.now())
        elif op == "habit":
            P.habit(d, new["name"])
        elif op == "unhabit":
            d["habits"] = [h for h in d["habits"] if h["id"] != new["id"]]
        elif op == "tick":
            P.tick_habit(d, new["id"], new["date"], new["done"])
        else:
            raise ValueError(f"no such change: {op}")
    return f"{said}   (Ctrl+Z takes it back)" if said else None


def quick(text):
    """One line, typed: a session, a reminder, a habit or a task. Returns what became of it, in words."""
    now = dt.datetime.now()
    kind, f = P.parse(text, now)
    if kind == "task":
        if not f["text"]:
            raise ValueError("t <what>")
        add_task(f["text"], f["due"])
        refresh()
        return f"a task: {f['text']}, due {P.day_word(dt.date.fromisoformat(f['due']), H.day_of(now)).removeprefix('on ')}"
    with P.change(undo=f"“{text}”") as d:
        if kind == "habit":
            P.habit(d, f["name"])
            return f"a habit: {f['name']}"
        if kind == "reminder":
            P.remind(d, **f)
            every = {"daily": "every day", "weekdays": "every weekday", "weekly": "every week"}.get(f["repeat"], "")
            return f"a reminder {P.day_word(dt.date.fromisoformat(f['date']), H.day_of(now))} at {f['time']}{', ' + every if every else ''}: {f['text']}"
        P.add(d, **f)
    on = f"every {dt.date.fromisoformat(f['date']):%A} from {P.day_word(dt.date.fromisoformat(f['date']), H.day_of(now)).removeprefix('on ')}" \
        if f["repeat"] else P.day_word(dt.date.fromisoformat(f["date"]), H.day_of(now))
    return f"{f['subject']} {on}, {f['start']}, {f['minutes']} min" + (f": {f['topic']}" if f["topic"] else "")


def session_cmd(args):
    """The buttons of the notifications, the bar and the terminal."""
    what = args[0] if args else "list"
    # a notification's: <what> <id> <date>; the terminal's: start <subject> [minutes]
    planned = len(args) > 2 and args[1].isdigit() and re.fullmatch(r"\d{4}-\d\d-\d\d", args[2])
    sid, date = (int(args[1]), args[2]) if planned else (None, None)
    if what == "bar":
        print(json.dumps(P.bar(), ensure_ascii=False))
    elif what == "list":
        for o in P.occurrences(P.read(), H.day_of()):
            print(f"{o['id']:>3}  {o['start']}  {o['min']:>3} min  {o['subject']} {o['topic']}  ({o['state']})")
    elif what == "start":
        if sid is None and len(args) > 1:
            if len(args) > 2 and not args[2].isdigit():
                die("session start <subject> [minutes]")
            P.start(subject=args[1], minutes=int(args[2]) if len(args) > 2 else 25)
        else:
            P.start(sid, date)
        subprocess.Popen([os.path.join(H.HUB, "bin", "learn"), "app"], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif what == "stop":
        P.stop()
    elif what == "tomorrow":
        with P.change() as d:
            to = (H.day_of() + dt.timedelta(days=1)).isoformat()
            for o in P.missed(d, dt.datetime.now()):
                P.move(d, o["id"], o["date"], to)
    elif sid is None:
        die("session [list|start [<subject> [minutes]]|stop|bar]")
    else:
        with P.change() as d:
            if what == "later":
                o = next(o for o in P.occurrences(d, dt.date.fromisoformat(date)) if o["id"] == sid)
                at = min(max(P.minute(dt.datetime.now()), P.mins(o["start"])) + 10, (24 + H.STARTS) * 60 - 1)  # still this night
                P.mark(d, sid, date, start=P.clock(P.hm(at % (24 * 60)), night=True))
            elif what == "skip":
                P.mark(d, sid, date, state="skipped")
            elif what == "again":
                P.again(d, sid, date)
            elif what in P.RATINGS:
                P.rate(d, sid, date, what)
            else:
                die(f"session: no '{what}'")
        if what == "hard":
            P.ask("That was hard", "Once more in two days?", (("again", "Plan it"),), sid, date)


def remind_cmd(args):
    if not args or args[0] == "list":
        for r in P.read()["reminders"]:
            print(f"{r['id']:>3}  {r['date']} {r['time']}  {r['repeat'] or 'once':<8} {r['text']}")
    elif args[0] == "rm" and len(args) > 1:
        with P.change() as d:
            d["reminders"] = [r for r in d["reminders"] if str(r["id"]) != args[1]]
    else:
        # `remind "2026-12-01 09:00" text` and `remind 10m text`
        print(quick("remind " + " ".join(args)))


# ---------------------------------------------------------------- the window --
def app(page):
    """Open the window on a page; False when its launcher is not there yet."""
    try:
        subprocess.Popen(["day-app", page], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except FileNotFoundError:
        return False


# --------------------------------------------------------------- the watcher --
def locked():
    for p in glob.glob("/proc/[0-9]*/comm"):
        try:
            with open(p) as f:
                if "swaylock" in f.read():
                    return True
        except OSError:
            continue
    return False


def held():
    """No window may pop up now."""
    try:
        with open(os.path.join(os.path.dirname(W.STATE), "mode")) as f:
            return f.read().strip() in ("present", "meet", "game")
    except OSError:
        return False


def ask():
    """Offer the morning page and on Sundays the week, each once, when somebody is there: a notification
    with a button, never a window that opens by itself."""
    now, d = dt.datetime.now(), load()
    if held() or not W.switch("day"):
        return
    if not d.get("opened") and not d.get("started") and H.STARTS <= now.hour < 18:
        store(opened=f"{now:%H:%M}")
        W.ask("Plan today?", "what is due, what you want to get done", (("morning", "Open the morning page"),), "app")
    today = H.day_of(now)
    if today.weekday() == 6 and 17 <= now.hour < 22:
        with W.state() as w:
            if w.get("week") != today.isoformat():
                w["week"] = today.isoformat()
                W.ask("Look at the week?", "how this one went, what the next one holds", (("week", "Open the week"),), "app")


class Idle:
    """Is somebody there: swayidle says. When it ends it is started again, at most every EVERY seconds."""

    def __init__(self):
        self.p, self.away = None, False

    def start(self):
        die_with_us = lambda: ctypes.CDLL(None).prctl(1, signal.SIGTERM)  # noqa: E731  PR_SET_PDEATHSIG
        try:
            self.p = subprocess.Popen(["swayidle", "-C", "/dev/null", "timeout", str(IDLE), "echo idle", "resume", "echo back"],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, preexec_fn=die_with_us)
        except OSError as e:
            print(f"day: swayidle: {e}", file=sys.stderr)

    def wait(self, secs):
        """Up to secs; what swayidle said meanwhile."""
        if self.p is None:
            self.start()
            if self.p is None:
                return time.sleep(secs)
        fd = self.p.stdout.fileno()
        if select.select([fd], [], [], secs)[0]:
            said = os.read(fd, 4096).decode().split()
            if said:
                self.away = said[-1] == "idle"
                return None
            self.stop()  # it ended: started anew in the next round
            self.away = False
            time.sleep(secs)
        return None

    def stop(self):
        if self.p:
            self.p.kill()
            self.p.wait()
            self.p.stdout.close()
            self.p = None


GONE = 6  # rounds in a row without sway's socket: sway has ended, and so does the watcher


def sway_gone(e):
    """An error of H.windows() that means sway is not there any more (not just slow)."""
    return isinstance(e, (FileNotFoundError, ConnectionRefusedError)) or not os.path.exists(os.environ.get("SWAYSOCK", ""))


def safely(what, f, *a, **kw):
    """One part of a round; whatever goes wrong in it, the others still run."""
    try:
        return f(*a, **kw)
    except Exception as e:  # the watcher has to keep going: reminders and the wind-down hang on it
        print(f"day: {what}: {e}", file=sys.stderr)
        return None


def watch():
    if old := W.watcher():  # a newer one takes over
        os.kill(old, signal.SIGTERM)
    with open(W.PID, "w") as f:
        f.write(str(os.getpid()))
    log, rs, seen = H.Log(), H.rules(), 0
    times, tabs = screen.Day(), screen.Tabs()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    idle, pauses = Idle(), P.Screen()
    fresh, n, last, gone = True, 0, time.time(), 0
    try:
        while gone < GONE:
            idle.wait(EVERY)
            now = time.time()
            secs, last = min(now - last, 2 * EVERY), now  # after a suspend: not the whole night
            try:
                (w, apps), gone, ok = H.windows(), 0, True
            except Exception as e:  # a slow answer (suspend, load) is no reason to stop
                w, apps, ok = {}, set(), False
                gone = gone + 1 if sway_gone(e) else 0
            here = ok and not idle.away and not locked()
            pauses.add(here, secs, held())
            site = ""
            if W.switch("track"):
                now_seen = safely("screen time", lambda: screen.sample(w, apps, here, screen.players(), tabs.all()))
                if now_seen:
                    safely("screen time", times.add, now_seen, secs)  # a full disk is no reason to stop reminding
                    site = now_seen["site"]
                there = bool(now_seen and now_seen["focus"])  # also a video watched without a touch
                if there:
                    safely("hours", lambda: log.add((w["app"], *H.look_at(w, rs, site)), secs))
                else:
                    safely("hours", log.flush)
            n += 1
            if n % 6 == 1:
                safely("wind-down", W.tick, fresh=fresh, can_ask=here and not held())
                if here:
                    safely("school", school.tick)
                safely("plan", P.tick, here=here, held=held())
                fresh = False
                if here:
                    safely("pages", ask)
                if os.path.exists(H.RULES) and os.path.getmtime(H.RULES) != seen:
                    rs, seen = H.rules(), os.path.getmtime(H.RULES)
    finally:
        safely("screen time", times.save)
        safely("hours", log.flush)
        idle.stop()


# ------------------------------------------------------------ the terminal --
SECTIONS = (("focus", "in front"), ("program", "by program"), ("site", "websites"), ("playing", "played"),
            ("background", "played while you did something else"), ("open", "running"))


def show_screen(args):
    which = args[0] if args else "today"
    try:
        t = screen.summary(H.span(which), top=12)
    except ValueError:
        die("screen today|yesterday|week|month|<2026-12-24>")
    if not t["total"] and not t["open"]:
        return print("nothing counted" + ("" if W.switch("track") else " (look track is off)"))
    print(f"screen time {H.human(t['total'])}  ·  {t['switches']} app changes  ·  longest stay {H.human(t['longest'][0])} {t['longest'][1]}")
    for kind, title in SECTIONS:
        if t[kind]:
            print(f"\n{title}")
            for name, s in t[kind]:
                print(f"  {H.human(s):>7}  {name:<28.28} {bar(s, t[kind][0][1])}")


def bar(s, most, width=24):
    return "━" * max(1 if s else 0, round(width * s / most)) if most else ""


def show_time(args):
    which = args[0] if args else "today"
    try:
        t = H.summary(H.span(which))
    except ValueError:
        die("time today|yesterday|week|<2026-12-24>")
    if not t["total"]:
        return print("nothing counted" + ("" if W.switch("track") else " (look track is off)"))
    most = max(t["cats"].values())
    for c, s in t["cats"].items():
        if s >= 60:
            print(f"{c:<12} {H.human(s):>7}  {bar(s, most)}")
    print(f"{'together':<12} {H.human(t['total']):>7}\n")
    for w in t["what"][:10]:
        print(f"  {H.human(w['s']):>7}  {w['what']}  ({w['cat']})")


STRIP_COLOUR = {"study": "up", "code": "acc", "talk": "warn", "distraction": "down", "other": "dim", "": "dim"}


def strip_rows(slots):
    """The timeline as widget rows: one block a slot, runs of one colour in one cell (eww gives a row 14 cells)."""
    if not slots:
        return []
    while True:
        runs = []
        for s in slots:
            mark = "▆" if s["cat"] else "·"
            if runs and runs[-1][0] == s["cat"]:
                runs[-1][1] += mark
            else:
                runs.append([s["cat"], mark])
        if len(runs) <= 14 or len(slots) < 2:
            break
        slots = [max(pair, key=lambda x: x["s"]) | {"at": pair[0]["at"]} for pair in zip(slots[::2], slots[1::2] + slots[-1:])]
    return [{"c": [{"t": text, "c": STRIP_COLOUR[cat]} for cat, text in runs], "tight": True},
            {"c": [{"t": slots[0]["at"], "c": "dim"}, {"t": "now", "c": "dim", "r": True}]}]


def widget(fields):
    t = H.summary(H.span())
    good, rows = t["cats"]["study"] + t["cats"]["code"], []
    most = max(t["cats"].values())
    for f in fields.split():
        if f in t["cats"] and t["cats"][f] >= 60:
            s = t["cats"][f]
            col = {"study": "up", "code": "acc", "distraction": "down" if s > good else "warn"}.get(f, "")
            rows.append({"c": [{"t": f, "c": "dim"}, {"t": H.human(s), "r": True}, {"t": bar(s, most, 12), "c": col or "dim"}]})
        elif f == "total" and t["total"] >= 60:
            rows.append({"c": [{"t": "together", "c": "dim"}, {"t": H.human(t["total"]), "r": True, "c": "b"}]})
        elif f == "top":
            rows += [{"c": [{"t": w["what"][:14]}, {"t": H.human(w["s"]), "r": True, "c": "dim"}]} for w in t["what"][:3]]
        elif f == "strip":  # the day as a line of blocks, a colour per kind (at most 14 cells a row: runs of the same)
            rows += strip_rows(H.strip(H.day_of(dt.datetime.now())))
    print(json.dumps({"rows": rows, "empty": "nothing counted yet today" if W.switch("track") else "look track is off"}, ensure_ascii=False))


def show():
    d = load()
    for p in picks():
        print(f"{'✓' if p['done'] else '○'} {p['text']}")
    if not d.get("started"):
        print("the day has no plan yet: day morning")
    w = W.info()
    print(f"wind-down {'off (look wind)' if not w['enabled'] else 'is on' if w['on'] else 'asks again at ' + w['later'] if w['later'] else 'asks at ' + w['tonight']}")
    print(f"closed {d['closed']}" if d.get("closed") else "not closed yet: day close")
    print()
    show_time([])


def wind_cmd(args):
    what = args[0] if args else "status"
    try:
        if what == "at" and len(args) > 1:
            W.set_times(args[1], args[2] if len(args) > 2 else None)
        elif what == "free" and len(args) > 1:
            W.set_times(None, args[1])
        elif what == "tick":  # look wind: switched off ends one that is on
            return None if W.switch("wind") else W.stop()
        elif what == "now":
            W.begin()
            if not load().get("closed"):
                app("evening")
            return print("winding down until 05:00 (day wind stop ends it)")
        elif what == "stop":
            W.stop()
            return print("ended")
        elif what == "later":
            print(f"until {W.later(int(args[1]) if len(args) > 1 else 30):%H:%M}")
            return
        elif what == "skip":
            W.later(None)
            return print("not tonight")
        elif what == "json":
            return print(json.dumps(W.info()))
        elif what != "status":
            die("wind [now | stop | later [minutes] | skip | at <22:30> [<before a free day>] | free <23:30>]")
    except ValueError as e:
        die(str(e))
    i = W.info()
    print(f"asks to wind down at {i['school']}, before a free day at {i['free']}" + ("" if i["enabled"] else " — switched off (look wind on)")
          + ("; on now" if i["on"] else "") + (f"; asks again at {i['later']}" if i["later"] else ""))


def main(args):
    what, rest = (args[0] if args else "app"), args[1:]
    if what in ("app", "morning", "close", "evening", "plan", "week"):
        page = {"close": "evening", "app": rest[0] if rest else ""}.get(what, what) or "now"
        if not app(page):
            die("the window comes with the next hub switch; here: day show")
    elif what in ("session", "add", "remind"):
        try:
            if what == "session":
                session_cmd(rest)
            elif what == "remind":
                remind_cmd(rest)
            else:
                print(quick(" ".join(rest)))
        except (ValueError, StopIteration) as e:
            die(str(e) or "no such session")
    elif what == "undo":
        try:
            print(f"taken back: {P.take_back()}")
        except ValueError as e:
            die(str(e))
    elif what == "show":
        show()
    elif what == "time":
        show_time(rest)
    elif what == "screen":
        show_screen(rest)
    elif what == "now":
        print("3 seconds: go to the window you mean", file=sys.stderr)
        time.sleep(3)
        w = H.focused()
        if not w:
            return print("no window")
        cat, word = H.look_at(w, site=screen.page(w["title"], screen.Tabs().all()) if re.search(H.WEB, w["app"], re.I) else "")
        print(f"app    {w['app']}\ntitle  {w['title']}\ncounts as {cat}, {word}")
    elif what == "rules":
        bad = H.broken()
        print("\n".join(bad) if bad else f"{len(H.rules())} rules, all fine: {H.RULES}")
        sys.exit(bool(bad))
    elif what == "wind":
        wind_cmd(rest)
    elif what == "fit":  # day fit <subject> <due YYYY-MM-DD> [minutes] [topic…]: the first free time before it
        if len(rest) < 2:
            die("day fit <subject> <due date YYYY-MM-DD> [minutes] [topic]")
        try:
            by = dt.date.fromisoformat(rest[1])
            n = int(rest[2]) if len(rest) > 2 and rest[2].isdigit() else 30
            topic = " ".join(rest[3:] if len(rest) > 2 and rest[2].isdigit() else rest[2:])
            got = P.fit(by, n, rest[0], topic)
        except ValueError as e:
            die(str(e))
        told = not sys.stdout.isatty()  # a notification's button: the answer as a notification too
        if not got:
            told and W.notify("No free time", f"{rest[0]} before {by:%a %d.%m.}: put it in by hand (Super+Ctrl+T, Plan)")
            die(f"no free time before {by}")
        said = f"{rest[0]} {topic}".strip() + f": {P.day_word(got[0], H.day_of(dt.datetime.now()))} {got[1]}, {n} min"
        told and W.notify("Planned", said)
        print(said)
    elif what == "test":
        os.execv(sys.executable, [sys.executable, os.path.join(H.HUB, "config", "day", "check.py")])
    elif what == "watch":
        if rest[:1] == ["running"]:  # for hub health: does it run? exit code only
            sys.exit(0 if W.watcher() else 1)
        watch()
    elif what == "json":
        page = rest[0] if rest else ""
        if page == "widget":
            return widget(rest[1] if len(rest) > 1 else "study code distraction total")
        arg = rest[1] if len(rest) > 1 else ""
        f = {"now": now_page, "card": card_page, "plan": lambda: plan_page(arg), "suggest": lambda: suggest(arg), "week": lambda: week_page(arg),
             "morning": morning, "evening": evening, "time": lambda: time_page(arg or "today")}.get(page)
        print(json.dumps(f() if f else die("json now|card|plan [date]|suggest [date]|week [date]|morning|evening|time [span]|widget [fields]"), ensure_ascii=False))
    elif what == "save":
        f = {"morning": save_morning, "evening": save_evening, "plan": save_plan}.get(rest[0] if rest else "")
        if not f:
            die("save morning|evening|plan (JSON on stdin)")
        try:
            said = f(json.load(sys.stdin))
            if isinstance(said, str):
                print(said)  # what a quick line became, for the window to say
        except ValueError as e:
            die(str(e))
    else:
        return False
    return True


if __name__ == "__main__":
    if main(sys.argv[1:]) is False:
        sys.exit(2)
