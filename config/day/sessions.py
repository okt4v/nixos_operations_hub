"""The day's time: study sessions at an hour, reminders, habits, the session that runs, and breaks.

Everything is one file, plan.json next to the day files, changed only inside change(); it stays on this machine.
  sessions   {id, date, start, min, subject, topic, repeat: ""|"weekly", skip: [date], marks: {date: {...}}}
             a mark is what became of one occurrence: state (done|skipped), rating, start (put off), nudged
  reminders  {id, date, time, text, repeat: ""|"daily"|"weekdays"|"weekly", fired: date}
  habits     {id, name}       ticks  {date: [habit id]}
  run        {id, date, subject, started, end} of the session that runs
`day watch` calls tick(). Dates are the days of hours.day_of; a time is 05:00 to 23:59.
"""

import contextlib
import datetime as dt
import fcntl
import json
import os
import re
import subprocess

import hours as H
import school
import wind as W

BIN = os.path.join(H.HUB, "bin")
DAY = os.path.join(BIN, "day")
PAUSE = 10  # minutes between two sessions, and the break after one
SOON = 10  # minutes before a session
SCREEN = 50  # minutes at the screen without a pause, then the nudge
WEEKDAYS = {w: i for i, ws in enumerate((("mon", "mo"), ("tue", "di"), ("wed", "mi"), ("thu", "do"), ("fri", "fr"), ("sat", "sa"), ("sun", "so"))) for w in ws}
RATINGS = ("good", "ok", "hard")


def path():
    return os.path.join(H.DATA, "day", "plan.json")


def read():
    try:
        with open(path()) as f:
            d = json.load(f)
    except FileNotFoundError:
        d = {}
    return {"sessions": [], "reminders": [], "habits": [], "ticks": {}, "run": None, "n": 0, **d}


@contextlib.contextmanager
def change():
    """The plan as a dict; what is changed in it is written. A file that cannot be read is never written over."""
    os.makedirs(os.path.dirname(path()), mode=0o700, exist_ok=True)
    with open(path() + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = read()
        old = json.dumps(d, sort_keys=True)
        yield d
        if json.dumps(d, sort_keys=True) != old:
            with open(path() + ".new", "w") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(path() + ".new", path())
            subprocess.run(["pkill", "-RTMIN+19", "waybar"], capture_output=True)


def new_id(d):
    d["n"] += 1
    return d["n"]


def mins(clock):
    h, m = clock.split(":")
    return int(h) * 60 + int(m)


def hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def clock(text):
    m = re.fullmatch(r"(\d{1,2})(?::|h)(\d\d)?", text.strip())
    if not m or not 5 <= int(m[1]) <= 23 or int(m[2] or 0) > 59:
        raise ValueError(f"'{text}': a time from 05:00 to 23:59, like 16:00")
    return f"{int(m[1]):02d}:{m[2] or '00'}"


def moment(date, at):
    return dt.datetime.combine(dt.date.fromisoformat(date), dt.time.fromisoformat(at))


# ---------------------------------------------------------------- sessions --
def occurrences(d, date):
    """The sessions of one day, by their start."""
    out, day = [], date.isoformat()
    for s in d["sessions"]:
        first = dt.date.fromisoformat(s["date"])
        if not (first == date or (s["repeat"] == "weekly" and first < date and first.weekday() == date.weekday())) or day in s["skip"] or day >= s.get("until", "9999"):
            continue
        mark = s["marks"].get(day, {})
        run = d["run"] and (d["run"]["id"], d["run"]["date"]) == (s["id"], day)
        out.append({"id": s["id"], "date": day, "start": mark.get("start") or s["start"], "min": s["min"], "subject": s["subject"],
                    "topic": s["topic"], "repeat": s["repeat"], "state": "running" if run else mark.get("state", "todo"),
                    "rating": mark.get("rating", "")})
    return sorted(out, key=lambda o: o["start"])


def find(d, sid):
    s = next((s for s in d["sessions"] if s["id"] == sid), None)
    if s is None:
        raise ValueError(f"no session {sid}")
    return s


def add(d, date, start, minutes, subject, topic="", repeat=""):
    subject = " ".join(subject.split())
    if not subject:
        raise ValueError("what is it for?")
    if not 5 <= int(minutes) <= 480 or repeat not in ("", "weekly"):
        raise ValueError("a session is 5 to 480 minutes, once or weekly")
    s = {"id": new_id(d), "date": dt.date.fromisoformat(date).isoformat(), "start": clock(start), "min": int(minutes),
         "subject": subject, "topic": " ".join(topic.split()), "repeat": repeat, "skip": [], "marks": {}}
    d["sessions"].append(s)
    return s["id"]


def mark(d, sid, date, **new):
    find(d, sid)["marks"].setdefault(date, {}).update(new)


def remove(d, sid, date=None, later=False):
    """One occurrence of a weekly session (date), it and the later ones (later), else the whole of it."""
    s = find(d, sid)
    if date and s["repeat"] and not later:
        s["skip"].append(date)
    elif date and s["repeat"] and date > s["date"]:
        s["until"] = date  # what was before stays in the weeks it happened
    else:
        d["sessions"].remove(s)


def edit(d, sid, date, to, start, minutes, subject, topic="", repeat=""):
    """Change the session as seen on `date`. A weekly one that stays weekly changes from there on; made once,
    only that one changes."""
    s = find(d, sid)
    new = add(d, to, start, minutes, subject, topic, repeat)  # refuses what is not a session, before anything goes
    now = s["marks"].get(date, {}).get("start") or s["start"]
    if (to, clock(start)) == (date, now) and repeat == s["repeat"]:  # only what it is: the same one still
        n = d["sessions"].pop()
        s.update(subject=n["subject"], topic=n["topic"], min=n["min"])
        return sid
    if s["repeat"] and not repeat:
        remove(d, sid, date)
    elif s["repeat"]:
        remove(d, sid, date, later=True)
    else:
        remove(d, sid)
    return new


def move(d, sid, date, to, start=None):
    """One occurrence to another day or hour; of a weekly one only this one moves."""
    s = find(d, sid)
    start = clock(start or s["marks"].get(date, {}).get("start") or s["start"])
    if s["repeat"]:
        s["skip"].append(date)
        return add(d, to, start, s["min"], s["subject"], s["topic"])
    s.update(date=dt.date.fromisoformat(to).isoformat(), start=start, marks={})
    return sid


def rate(d, sid, date, rating):
    if rating not in RATINGS:
        raise ValueError("good, ok or hard")
    mark(d, sid, date, state="done", rating=rating)


def again(d, sid, date):
    """The same once more in two days, at the same hour."""
    s = find(d, sid)
    to = (dt.date.fromisoformat(date) + dt.timedelta(days=2)).isoformat()
    if not any(o["subject"] == s["subject"] and o["topic"] == s["topic"] for o in occurrences(d, dt.date.fromisoformat(to))):
        add(d, to, s["start"], s["min"], s["subject"], s["topic"])
    return to


# --------------------------------------------------------- what is in a day --
def lessons(date):
    try:
        with open(school.CACHE, encoding="utf-8") as f:
            periods = json.load(f).get("periods") or []
    except (OSError, ValueError):
        return []
    return sorted(({"start": p["start"], "end": p["end"], "title": p.get("name") or "lesson", "room": p.get("room") or ""}
                   for p in periods if p.get("date") == date.isoformat() and p.get("state") != "cancelled"), key=lambda p: p["start"])


def events(date):
    day = date.strftime("%d.%m.%Y")
    ok, text = W.run("khal", "list", day, day, "--day-format", "", "--format", "{start-time}|{end-time}|{title}")
    rows = [ln.split("|", 2) for ln in text.splitlines() if ln.count("|") >= 2] if ok else []
    return [{"start": a, "end": b, "title": t} for a, b, t in rows]


def gaps(busy, first, last):
    """The free (from, to) in minutes between first and last; busy is [(from, to)]."""
    out, at = [], first
    for a, b in sorted(busy):
        if a - at >= 15 and at < last:
            out.append((at, min(a, last)))
        at = max(at, b)
    if last - at >= 15:
        out.append((at, last))
    return out


def bedtime(date):
    """The minute of the day at which the wind-down starts."""
    start, _ = W.night(dt.datetime.combine(date, dt.time(12)))
    return mins(f"{start:%H:%M}") + (24 * 60 if start.date() > date else 0)


def free(d, date, now, school_rows, calendar):
    """Where study fits: after school (an hour to get home) or from 10:00, until 21:30 or the wind-down."""
    first = mins(max(p["end"] for p in school_rows)) + 60 if school_rows else mins("10:00")
    if date == now.date():
        first = max(first, (now.hour * 60 + now.minute + 9) // 5 * 5)
    busy = [(mins(e["start"]), mins(e["end"]) if e["end"] > e["start"] else 24 * 60) for e in calendar if e["start"] and e["end"]]  # past midnight: to the end
    busy += [(mins(o["start"]) - PAUSE, mins(o["start"]) + o["min"] + PAUSE) for o in occurrences(d, date) if o["state"] != "skipped"]
    return gaps(busy, first, min(mins("21:30"), bedtime(date)))


def place(wanted, room):
    """Each wanted {min, ...} into the first gap it fits, with a pause after it: ([placed], [left over])."""
    room, placed, left = [list(g) for g in room], [], []
    for w in wanted:
        g = next((g for g in room if g[1] - g[0] >= w["min"]), None)
        if g is None:
            left.append(w)
            continue
        placed.append({**w, "start": hm(g[0])})
        g[0] += w["min"] + PAUSE
    return placed, left


def wanted(date, today, plan, tests, have):
    """What a day should hold: today learn's plan, another day the steps of the tests. have: sessions there already."""
    taken = {(o["subject"].lower(), o["topic"].lower()) for o in have}
    out = []
    if date == today:
        out = [{"subject": b["subject"] or "cards", "topic": (b["topic"] or b["kind"]).replace("-", " "), "min": b["min"], "why": b.get("why", "")}
               for b in plan if b["state"] == "todo"]
    else:
        for t in tests:
            out += [{"subject": t["subject"], "topic": st["topic"].replace("-", " ") or st["say"], "min": 25, "why": f"{t['title']}: {st['say']}"}
                    for st in t["steps"] if st["day"] == date.isoformat() and t["subject"]]
    return [w for w in out if (w["subject"].lower(), w["topic"].lower()) not in taken]


# --------------------------------------------------------------- quick add --
def when(word, today):
    """A day said in a word: today, morgen, fri, 12.12. — or None."""
    w = word.lower().rstrip(",")
    if w in ("today", "heute"):
        return today
    if w in ("tomorrow", "morgen"):
        return today + dt.timedelta(days=1)
    full = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
            "montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6}
    n = full.get(w, WEEKDAYS.get(w))
    if n is not None:
        return today + dt.timedelta(days=(n - today.weekday()) % 7 or 7)
    if m := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.?", w):
        d = dt.date(today.year, int(m[2]), int(m[1]))
        return d if d >= today else d.replace(year=today.year + 1)
    if re.fullmatch(r"\d{4}-\d\d-\d\d", w):
        return dt.date.fromisoformat(w)
    return None


def parse(text, now):
    """"mathe 16:00 45", "englisch fri 17:30 1h weekly", "remind 18:00 call mum", "remind 20m tea", "habit read",
    "t buy paper" -> (kind, fields)."""
    words = text.split()
    if not words:
        raise ValueError("nothing there")
    head = words[0].lower()
    if head in ("t", "task"):
        return "task", {"text": " ".join(words[1:])}
    if head == "habit":
        return "habit", {"name": " ".join(words[1:])}
    kind = "reminder" if head in ("remind", "r") else "session"
    words = words[kind == "reminder":]
    today = H.day_of(now)
    date, at, minutes, repeat, rest = None, None, None, "", []
    for w in words:
        low = w.lower()
        if kind == "reminder" and rest:
            rest.append(w)  # the text of a reminder is taken as it is
        elif date is None and when(w, today):
            date = when(w, today)
        elif at is None and re.fullmatch(r"\d{1,2}:\d\d|\d{1,2}h(\d\d)?", low) and not (low.endswith("h") and int(low[:-1]) < 5):
            at = clock(low)
        elif kind == "reminder" and at is None and (m := re.fullmatch(r"(\d+)(m|min|h)", low)):
            t = now + dt.timedelta(minutes=int(m[1]) * (60 if m[2] == "h" else 1))
            at, date = f"{t:%H:%M}", t.date()
        elif kind == "session" and minutes is None and (m := re.fullmatch(r"(\d+)(m|min|h)?", low)):
            minutes = int(m[1]) * (60 if m[2] == "h" else 1)
        elif low in ("weekly", "wöchentlich"):
            repeat = "weekly"
        elif kind == "reminder" and low in ("daily", "weekdays", "täglich"):
            repeat = "daily" if low == "täglich" else low
        else:
            rest.append(w)
    if at is None:
        raise ValueError("when? say a time, like 16:00")
    if date is None:
        date = today if moment(today.isoformat(), at) > now else today + dt.timedelta(days=1)
    if kind == "reminder":
        return kind, {"date": date.isoformat(), "time": at, "text": " ".join(rest), "repeat": repeat}
    return kind, {"date": date.isoformat(), "start": at, "minutes": minutes or 45, "subject": " ".join(rest[:1]),
                  "topic": " ".join(rest[1:]), "repeat": repeat}


def remind(d, date, time, text, repeat=""):
    if not text.strip() or repeat not in ("", "daily", "weekdays", "weekly"):
        raise ValueError("remind <when> <text>")
    d["reminders"].append({"id": new_id(d), "date": date, "time": time, "text": " ".join(text.split()), "repeat": repeat, "fired": ""})


def reminds_on(r, date):
    first = dt.date.fromisoformat(r["date"])
    if date < first:
        return False
    return {"": date == first, "daily": True, "weekdays": date.weekday() < 5, "weekly": date.weekday() == first.weekday()}[r["repeat"]]


# ------------------------------------------------------------------ habits --
def habit(d, name):
    name = " ".join(name.split())
    if not name:
        raise ValueError("a habit needs a name")
    d["habits"].append({"id": new_id(d), "name": name})


def tick_habit(d, hid, date, done):
    ids = set(d["ticks"].get(date, []))
    ids.add(hid) if done else ids.discard(hid)
    d["ticks"][date] = sorted(ids)


def habits(d, today):
    out = []
    for h in d["habits"]:
        done = h["id"] in d["ticks"].get(today.isoformat(), [])
        n, day = int(done), today - dt.timedelta(days=1)  # today still open does not end a streak
        while h["id"] in d["ticks"].get(day.isoformat(), []):
            n, day = n + 1, day - dt.timedelta(days=1)
        out.append({**h, "done": done, "streak": n})
    return out


# -------------------------------------------------------------- the runner --
def start(sid=None, date=None, subject="", minutes=25, now=None):
    """A session begins: a planned one (sid, date), else one made now."""
    now = now or dt.datetime.now()
    today = H.day_of(now).isoformat()
    with change() as d:
        if d["run"]:
            raise ValueError(f"{d['run']['subject']} still runs: day session stop")
        if sid is None:
            sid, date = add(d, today, clock(f"{max(now.hour, 5)}:{now.minute:02d}"), minutes, subject or "focus"), today
        s = find(d, sid)
        d["run"] = {"id": sid, "date": date or today, "subject": s["subject"], "started": now.timestamp(),
                    "end": now.timestamp() + s["min"] * 60}
        d.pop("pause", None)
        run, length = d["run"], s["min"]
    W.hub("focus", str(length), run["subject"])
    return run


def stop(now=None):
    """End it early. Under five minutes it was no session."""
    now = now or dt.datetime.now()
    with change() as d:
        run = d["run"]
        if not run:
            return None
        d["run"] = None
        if now.timestamp() - run["started"] >= 300:
            mark(d, run["id"], run["date"], state="done")
    W.hub("focus", "stop")
    return run


def ask(title, body, actions, sid, date, urgent=False):
    """A notification with buttons; the one clicked runs `day session <it> <id> <date>`. Never waits."""
    # the texts are somebody's own: arguments, never part of the script
    script = 'day=$1 sid=$2 date=$3 title=$4 body=$5; shift 5; a=$(notify-send -a day "$@" -- "$title" "$body"); [ -z "$a" ] || exec "$day" session "$a" "$sid" "$date"'
    flags = ["-u", "critical"] if urgent else ["-t", "120000"]
    for key, word in actions:
        flags += ["-A", f"{key}={word}"]
    subprocess.Popen(["sh", "-c", script, "sh", DAY, str(sid), date, title, body, *flags],
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


RATE = (("good", "good"), ("ok", "ok"), ("hard", "hard"))


def tick(now=None, here=True, held=False):
    """What the clock brings: the end of the session, the end of the break, the reminders, the next session."""
    now = now or dt.datetime.now()
    today = H.day_of(now)
    day, minute = today.isoformat(), now.hour * 60 + now.minute
    say = []  # outside the lock
    with change() as d:
        run = d["run"]
        if run and now.timestamp() >= run["end"]:
            d["run"] = None
            mark(d, run["id"], run["date"], state="done")
            d["pause"] = now.timestamp() + PAUSE * 60
            say.append((f"{run['subject']} done", f"{PAUSE} minutes of break. How did it go?", RATE, run["id"], run["date"]))
        elif d.get("pause") and now.timestamp() >= d["pause"]:
            del d["pause"]
            if not held:
                W.notify("Break over", "")
        if here and not held:
            for r in list(d["reminders"]):
                # a one-off that was due while the machine was off still comes, late
                due = r["date"] if not r["repeat"] else day
                if r["fired"] != due and reminds_on(r, dt.date.fromisoformat(due)) and moment(due, r["time"]) <= now:
                    say.append(("Reminder", r["text"], (), 0, due, True))
                    r["fired"] = due
                    if not r["repeat"]:
                        d["reminders"].remove(r)
        if here and not held and not d["run"] and W.switch("sessions"):
            missed = []
            for o in occurrences(d, today):
                if o["state"] != "todo":
                    continue
                begin = mins(o["start"])
                nudged = find(d, o["id"])["marks"].get(day, {}).get("nudged", "")
                what = f"{o['subject']} {o['topic']}".strip()
                acts = (("start", "Start"), ("later", "+10 min"), ("skip", "Skip"))
                if begin <= minute < begin + 15 and nudged != f"now {o['start']}":
                    mark(d, o["id"], day, nudged=f"now {o['start']}")
                    say.append((f"Time for {what}", f"{o['min']} minutes", acts, o["id"], day))
                elif begin - SOON <= minute < begin and not nudged.endswith(o["start"]):
                    mark(d, o["id"], day, nudged=f"soon {o['start']}")
                    say.append((f"{what} at {o['start']}", f"in {begin - minute} minutes", acts[1:], o["id"], day))
                elif minute >= begin + o["min"]:
                    missed.append(o)
            if missed and now.hour >= 18 and d.get("missed") != day:
                d["missed"] = day
                say.append((f"{len(missed)} session{'s' * (len(missed) > 1)} missed", ", ".join(o["subject"] for o in missed),
                            (("tomorrow", "Move to tomorrow"),), 0, day))
    for s in say:
        ask(*s)


class Screen:
    """Time at the screen since the last pause; one nudge each SCREEN minutes."""

    def __init__(self):
        self.on, self.off = 0, 0

    def add(self, here, secs, held=False):
        if here:
            self.on, self.off = self.on + secs, 0
        else:
            self.off += secs
            if self.off >= 120:  # on top of the idle time before "away"
                self.on = 0
        if self.on >= SCREEN * 60 and not held:
            self.on = 0
            if W.switch("breaks"):
                W.notify(f"{SCREEN} minutes at the screen", "stand up, look far away for a while, drink some water")
                return True
        return False


# ------------------------------------------------------------------ the bar --
def bar(now=None):
    now = now or dt.datetime.now()
    d = read()
    if run := d["run"]:
        return {"text": f"● {run['subject']} {max(0, int(run['end'] - now.timestamp() + 59) // 60)}m", "class": "on"}
    minute = now.hour * 60 + now.minute
    o = next((o for o in occurrences(d, H.day_of(now)) if o["state"] == "todo" and mins(o["start"]) + 15 > minute), None)
    return {"text": f"{o['subject']} {o['start']}", "class": "next"} if o else {"text": "", "class": "off"}


# ------------------------------------------------------------------ a week --
def week(d, date, today):
    monday = date - dt.timedelta(days=date.weekday())
    days = [monday + dt.timedelta(days=i) for i in range(7)]
    subjects = {}
    for day in days:
        for o in occurrences(d, day):
            s = subjects.setdefault(o["subject"], {"subject": o["subject"], "planned": 0, "done": 0, "good": 0, "ok": 0, "hard": 0})
            s["planned"] += o["min"] if o["state"] != "skipped" else 0
            s["done"] += o["min"] if o["state"] == "done" else 0
            if o["rating"]:
                s[o["rating"]] += 1
    return {"monday": monday.isoformat(), "days": [x.isoformat() for x in days],
            "subjects": sorted(subjects.values(), key=lambda s: -s["planned"]),
            "habits": [{**h, "week": [h["id"] in d["ticks"].get(x.isoformat(), []) for x in days]} for h in habits(d, today)]}
