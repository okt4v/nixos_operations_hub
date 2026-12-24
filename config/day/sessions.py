"""The day's time: study sessions at an hour, reminders, habits, the session that runs, and breaks.

Everything is one file, plan.json next to the day files, changed only inside change(); it stays on this machine.
  sessions   {id, date, start, min, subject, topic, repeat: ""|"weekly", skip: [date], marks: {date: {...}}}
             a mark is what became of one occurrence: state (done|skipped), rating, start (put off), nudged
  reminders  {id, date, time, text, repeat: ""|"daily"|"weekdays"|"weekly", fired: date, skip: [date]}
  habits     {id, name}       ticks  {date: [habit id]}
  run        {id, date, subject, started, end} of the session that runs
`day watch` calls tick(). Dates are the days of hours.day_of, so a session at 02:30 is the late night of its
date; a time you type is 05:00 to 23:59.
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
NOT_SAID = "-"  # a rating too: do not ask again


def path():
    return os.path.join(H.DATA, "day", "plan.json")


def read():
    try:
        with open(path()) as f:
            d = json.load(f)
    except FileNotFoundError:
        d = {}
    return {"sessions": [], "reminders": [], "habits": [], "ticks": {}, "run": None, "n": 0, **d}


KEPT = ("sessions", "reminders", "habits", "ticks")  # what can be taken back; not the session that runs
UNDO = 15  # minutes


@contextlib.contextmanager
def change(undo=""):
    """The plan as a dict; what is changed in it is written. A file that cannot be read is never written over. undo: what the
    change is called; the parts it changes are kept as they were, for take_back()."""
    os.makedirs(os.path.dirname(path()), mode=0o700, exist_ok=True)
    with open(path() + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = read()
        old = json.dumps(d, sort_keys=True)
        yield d
        if json.dumps(d, sort_keys=True) != old:
            if undo:
                was = json.loads(old)
                parts = {k: was[k] for k in KEPT if json.dumps(d[k], sort_keys=True) != json.dumps(was[k], sort_keys=True)}
                with open(path() + ".undo", "w") as f:
                    json.dump({"what": undo, "at": dt.datetime.now().timestamp(), "was": parts}, f, ensure_ascii=False)
            with open(path() + ".new", "w") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(path() + ".new", path())
            W.run("pkill", "-RTMIN+19", "waybar")


def take_back(now=None):
    """The last change made by hand, undone: what it was. Once, and only soon after: the plan has gone on since."""
    now = now or dt.datetime.now()
    with change() as d:
        try:
            with open(path() + ".undo") as f:
                u = json.load(f)
        except (OSError, ValueError):
            u = {"at": 0}
        if not 0 <= now.timestamp() - u["at"] <= UNDO * 60:
            raise ValueError("nothing to take back")
        if d["run"] and "sessions" in u["was"] and all(s["id"] != d["run"]["id"] for s in u["was"]["sessions"]):
            raise ValueError(f"{d['run']['subject']} is running: stop it first")
        d.update(u["was"])
        os.remove(path() + ".undo")
    return u["what"]


def new_id(d):
    d["n"] += 1
    return d["n"]


def mins(clock):
    """Minutes since the midnight the day began with: 02:30 is late at night, not early."""
    h, m = clock.split(":")
    return int(h) * 60 + int(m) + (24 * 60 if int(h) < H.STARTS else 0)


def minute(now):
    return mins(f"{now:%H:%M}")


def hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def clock(text, night=False):
    """night: not typed but measured, so it may be after midnight."""
    m = re.fullmatch(r"(\d{1,2})(?::|h)(\d\d)?", text.strip())
    if not m or not (0 if night else H.STARTS) <= int(m[1]) <= 23 or int(m[2] or 0) > 59:
        raise ValueError(f"'{text}': a time from 05:00 to 23:59, like 16:00")
    return f"{int(m[1]):02d}:{m[2] or '00'}"


def moment(date, at, night=False):
    """night: a time before 05:00 is the late night of that day, so of the next date."""
    return dt.datetime.combine(dt.date.fromisoformat(date) + dt.timedelta(days=night and mins(at) >= 24 * 60), dt.time.fromisoformat(at))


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
    return sorted(out, key=lambda o: mins(o["start"]))


def find(d, sid):
    s = next((s for s in d["sessions"] if s["id"] == sid), None)
    if s is None:
        raise ValueError(f"no session {sid}")
    return s


def make(date, start, minutes, subject, topic="", repeat="", night=False):
    """A session without an id; ValueError for what is none."""
    subject = " ".join(subject.split())
    if not subject:
        raise ValueError("what is it for?")
    if not 5 <= int(minutes) <= 480 or repeat not in ("", "weekly"):
        raise ValueError("a session is 5 to 480 minutes, once or weekly")
    return {"date": dt.date.fromisoformat(date).isoformat(), "start": clock(start, night), "min": int(minutes),
            "subject": subject, "topic": " ".join(topic.split()), "repeat": repeat, "skip": [], "marks": {}}


def add(d, date, start, minutes, subject, topic="", repeat="", night=False):
    s = make(date, start, minutes, subject, topic, repeat, night)
    d["sessions"].append({"id": new_id(d), **s})
    return d["n"]


def mark(d, sid, date, **new):
    find(d, sid)["marks"].setdefault(date, {}).update(new)


def reopen(d, sid, date):
    """Done or skipped by mistake: open again."""
    for key in ("state", "rating"):
        find(d, sid)["marks"].get(date, {}).pop(key, None)


def not_running(d, s, date, later):
    """The runner holds on to its session: that one stays as it is until it ends."""
    run = d["run"]
    if run and run["id"] == s["id"] and (not s["repeat"] or not date or run["date"] == date or (later and run["date"] > date)):
        raise ValueError(f"{run['subject']} is running: stop it first")


def remove(d, sid, date=None, later=False):
    """One occurrence of a weekly session (date), it and the later ones (later), else the whole of it."""
    s = find(d, sid)
    not_running(d, s, date, later)
    if date and s["repeat"] and not later:
        s["skip"].append(date)
    elif date and s["repeat"] and date > s["date"]:
        s["until"] = date  # what was before stays in the weeks it happened
    else:
        d["sessions"].remove(s)


def edit(d, sid, date, to, start, minutes, subject, topic="", repeat="", only=False):
    """Change the session as seen on `date`; it keeps what became of it. Of a weekly one `only` this one, else it and the
    later ones (no longer weekly: the series ends with it). The weeks before stay as they were."""
    s = find(d, sid)
    not_running(d, s, date, not only)
    old = s["marks"].get(date, {})
    was = old.get("start") or s["start"]
    only = only and bool(s["repeat"])
    n = make(to, start, minutes, subject, topic, "" if only else repeat, night=start == was)
    if (n["date"], n["start"]) != (date, was):
        old = {k: v for k, v in old.items() if k in ("state", "rating")}
    elif n["repeat"] and s["repeat"]:
        n["start"] = s["start"]  # put off this week, not for good
    else:
        old = {k: v for k, v in old.items() if k != "start"}
    if old:
        n["marks"][n["date"]] = old
    if only:
        s["skip"].append(date)
        s["marks"].pop(date, None)
    elif s["repeat"]:
        if n["repeat"]:  # what was said about the weeks to come goes along
            by = dt.date.fromisoformat(n["date"]) - dt.date.fromisoformat(date)

            def along(day):
                return (dt.date.fromisoformat(day) + by).isoformat()

            n["skip"] = [along(x) for x in s["skip"] if x > date]
            n["marks"].update({along(x): m for x, m in s["marks"].items() if x > date})
            if "until" in s:
                n["until"] = along(s["until"])
        if date > s["date"]:
            s["until"] = date
            s["marks"] = {x: m for x, m in s["marks"].items() if x < date}
    if only or (s["repeat"] and date > s["date"]):
        d["sessions"].append({"id": new_id(d), **n})
        return d["n"]
    d["sessions"][d["sessions"].index(s)] = {"id": sid, **n}
    return sid


def move(d, sid, date, to):
    """One occurrence to another day; of a weekly one only this one moves."""
    s = find(d, sid)
    return edit(d, sid, date, to, s["marks"].get(date, {}).get("start") or s["start"], s["min"], s["subject"], s["topic"], s["repeat"], only=True)


def missed(d, now):
    """Today's sessions whose time is over and that nobody did."""
    return [o for o in occurrences(d, H.day_of(now)) if o["state"] == "todo" and mins(o["start"]) + o["min"] <= minute(now)]


def rate(d, sid, date, rating):
    if rating not in (*RATINGS, NOT_SAID):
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


def iso(text):
    """khal's 07.12.2026 (or 2026-12-07) as 2026-12-07, None for anything else."""
    m = re.fullmatch(r"(\d\d)\.(\d\d)\.(\d{4})|\d{4}-\d\d-\d\d", text.strip())
    return m and (f"{m[3]}-{m[2]}-{m[1]}" if m[1] else m[0])


def events(first, last):
    """{date: [{start, end, title}]} of the calendar, "" as the start of an all-day one. One khal for all days: it takes its time.
    khal names an event on every day it touches, always with its first and last hour: here each day has its own part of it. A time
    before 05:00 belongs to the night of the day before, and the same event in two calendars is one."""
    out = {(first + dt.timedelta(days=i)).isoformat(): [] for i in range((last - first).days + 1)}
    ok, text = W.run("khal", "list", f"{first:%d.%m.%Y}", f"{last + dt.timedelta(days=1):%d.%m.%Y}", "--day-format", "{date-long}",
                     "--format", "{start-time}|{end-time}|{start-date-long}|{end-date-long}|{title}")
    day = None
    for ln in text.splitlines() if ok else []:
        if ln.count("|") >= 4:
            start, end, a, b, title = ln.split("|", 4)
            a, b, on = iso(a) or day, iso(b) or day, day
            if day is None:
                continue
            if start and a < b:  # over midnight
                if on != a:
                    if on == b and mins(end) >= 24 * 60 or end == "00:00" and on == b:
                        continue  # its end after midnight: it stands with the evening it began
                    start, end = ("", "") if on < b else (hm(H.STARTS * 60), end)
                elif (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days > 1 or H.STARTS <= int(end[:2]):
                    end = hm(H.STARTS * 60)  # the whole of the rest of this day
            if start and mins(start) >= 24 * 60:
                on = (dt.date.fromisoformat(on) - dt.timedelta(days=1)).isoformat()
            e = {"start": start, "end": end, "title": title}
            if on in out and e not in out[on]:
                out[on].append(e)
        elif got := iso(ln):  # a title may have lines of its own
            day = got
    return {day: sorted(es, key=lambda e: mins(e["start"]) if e["start"] else -1) for day, es in out.items()}


def gaps(busy, first, last):
    """The free (from, to) in minutes between first and last; busy is [(from, to)]."""
    out, at = [], first
    for a, b in sorted(busy):
        if min(a, last) - at >= 15:
            out.append((at, min(a, last)))
        at = max(at, b)
    if last - at >= 15:
        out.append((at, last))
    return out


def bedtime(date):
    """The minute of the day at which the wind-down starts."""
    start, _ = W.night(dt.datetime.combine(date, dt.time(12)))
    return minute(start)


def free(d, date, now, school_rows, calendar):
    """Where study fits: after school (an hour to get home) or from 10:00, until 21:30 or the wind-down."""
    first = mins(max(p["end"] for p in school_rows)) + 60 if school_rows else mins("10:00")
    if date == H.day_of(now):
        first = max(first, (minute(now) + 9) // 5 * 5)
    busy = [(mins(e["start"]), mins(e["end"]) if mins(e["end"]) > mins(e["start"]) else 24 * 60) for e in calendar if e["start"] and e["end"]]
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


def fit(by, minutes, subject, topic="", now=None, calendar=None):
    """A session in the first free time from now until the day before `by` (on `by` itself when that is today or
    tomorrow and nothing else fits): (date, start), or None when there is no room. calendar: {date: events}, else khal."""
    now = now or dt.datetime.now()
    today = H.day_of(now)
    last = max(today, by - dt.timedelta(days=1))
    days = [today + dt.timedelta(days=i) for i in range((last - today).days + 1)]
    if by > today and (by - today).days <= 1:
        days.append(by)
    calendar = calendar if calendar is not None else events(today, days[-1])
    with change() as d:
        for date in days:
            placed, _ = place([{"min": int(minutes)}], free(d, date, now, lessons(date), calendar.get(date.isoformat(), [])))
            if placed:
                add(d, date.isoformat(), placed[0]["start"], minutes, subject, topic)
                return date, placed[0]["start"]
    return None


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
    """A day said in a word: today, morgen, friday, fri, 12.12. — or None."""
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
    try:
        if m := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.?", w):
            d = dt.date(today.year, int(m[2]), int(m[1]))
            return d if d >= today else d.replace(year=today.year + 1)
        return dt.date.fromisoformat(w) if re.fullmatch(r"\d{4}-\d\d-\d\d", w) else None
    except ValueError:  # 2.18 is an exercise
        return None


def maybe_day(word):
    """"so", "do", "mi", "sat", "2.11" may be a day or a word of the text."""
    w = word.lower().rstrip(",")
    return w in WEEKDAYS or bool(re.fullmatch(r"\d{1,2}\.\d{1,2}", w))


def length(word):
    """Minutes of 45m, 45min, 5h, 1h30, or None."""
    m = re.fullmatch(r"(\d+)(?:m|min)|(\d+)h(\d\d)?", word.lower())
    return int(m[1] or 0) + int(m[2] or 0) * 60 + int(m[3] or 0) if m else None


def kind_of(word, reminder):
    """What a word of a quick line can be: time, length, number, repeat, day or text."""
    w = word.lower()
    n = length(w)
    # 16:00 and 17h30. 5h is a length; so is 17h in a reminder, but no session is that long
    if re.fullmatch(r"\d{1,2}:\d\d", w) or (n is not None and "h" in w and not reminder and n > 480):
        return "time"
    if re.fullmatch(r"\d{1,2}h\d\d", w) and n >= H.STARTS * 60:  # 17h30; 1h30 is a length
        return "time"
    if n is not None:
        return "length"
    if not reminder and w.isdecimal() and 5 <= int(w) <= 480:
        return "number"
    if w in ("weekly", "wöchentlich") or (reminder and w in ("daily", "täglich", "weekdays")):
        return "repeat"
    return "text"


NO_DUE = "by when? end it with a day: t buy paper friday (or morgen, 20.12., 2026-12-20)"


def task_line(words, today):
    """"buy paper friday", "Mathe HÜ bis 20.12." -> {text, due}: every task has a deadline, the line's last word
    (due:fri and a "by"/"bis" before it are fine too). No day there: ValueError(NO_DUE)."""
    words = list(words)
    due = when(words[-1].removeprefix("due:"), today) if words else None
    if due is None:
        raise ValueError(NO_DUE)
    words.pop()
    if words and words[-1].lower() in ("by", "bis", "until", "due"):
        words.pop()
    if not words:
        raise ValueError("t <what> <day>")
    return {"text": " ".join(words), "due": due.isoformat()}


def parse(text, now):
    """"mathe 16:00 45", "englisch fri 17:30 1h weekly", "remind 18:00 call mum", "remind 20m tea", "habit read",
    "t buy paper friday" -> (kind, fields)."""
    words = text.split()
    if not words:
        raise ValueError("nothing there")
    head = words[0].lower()
    if head in ("t", "task"):
        return "task", task_line(words[1:], H.day_of(now))
    if head == "habit":
        return "habit", {"name": " ".join(words[1:])}
    reminder = head in ("remind", "r")
    words = words[reminder:]
    today = H.day_of(now)
    kinds = [kind_of(w, reminder) for w in words]
    # a day: surely (friday, morgen, 12.12.), or a short word at the start, right before the time and its like, or the last one
    day_at = next((i for i, w in enumerate(words) if when(w, today) and (not maybe_day(w) or i == 0 or all(k != "text" for k in kinds[i + 1:i + 2]))), None)
    if reminder:  # its text is taken as it is, from the first word that says no time
        ends = next((i for i, k in enumerate(kinds) if k == "text" and i != day_at), len(words))
        kinds[ends:] = ["text"] * (len(words) - ends)
        day_at = day_at if day_at is not None and day_at < ends else None
    if day_at is not None:
        kinds[day_at] = "day"
    date = when(words[day_at], today) if day_at is not None else None
    times, lengths = ([i for i, k in enumerate(kinds) if k == what] for what in ("time", "length"))
    if len(times) > 1:
        raise ValueError(f"two times, {words[times[0]]} and {words[times[1]]}: which one?")
    if reminder and lengths and not times:
        if length(words[lengths[0]]) > 366 * 24 * 60:
            raise ValueError(f"{words[lengths[0]]}: that is more than a year")
        t = now + dt.timedelta(minutes=length(words[lengths[0]]))
        # one that repeats counts days as the plan does: 00:10 is the late night of the day before
        at, date = f"{t:%H:%M}", H.day_of(t) if "repeat" in kinds else t.date()
    elif times:
        at = clock(words[times[0]].lower())
    else:
        raise ValueError("when? say a time, like 16:00")
    if date is None:
        date = today if moment(today.isoformat(), at) > now else today + dt.timedelta(days=1)
    repeat = next((w.lower() for w, k in zip(words, kinds) if k == "repeat"), "")
    repeat = {"täglich": "daily", "wöchentlich": "weekly"}.get(repeat, repeat)
    if reminder and times and not repeat and moment(date.isoformat(), at) <= now:
        raise ValueError(f"{words[day_at]} {at} is over")
    if reminder:
        return "reminder", {"date": date.isoformat(), "time": at, "text": " ".join(w for w, k in zip(words, kinds) if k == "text"), "repeat": repeat}
    minutes = length(words[lengths[0]]) if lengths else None
    if minutes is None:  # a bare number beside the time (a day or "weekly" may stand between); elsewhere it is "chapter 12"
        for step in (1, -1):
            i = times[0] + step
            while 0 <= i < len(words) and kinds[i] in ("day", "repeat"):
                i += step
            if 0 <= i < len(words) and kinds[i] == "number":
                minutes, kinds[i] = int(words[i]), "length"
                break
    rest = [w for w, k in zip(words, kinds) if k in ("text", "number")]
    return "session", {"date": date.isoformat(), "start": at, "minutes": minutes or 45, "subject": " ".join(rest[:1]),
                       "topic": " ".join(rest[1:]), "repeat": repeat}


def day_word(date, today):
    """today, tomorrow, on Friday, on Friday, 18 December."""
    n = (date - today).days
    return "today" if n == 0 else "tomorrow" if n == 1 else f"on {date:%A}" if 1 < n < 7 else f"on {date:%A}, {date.day} {date:%B}"


def remind(d, date, time, text, repeat=""):
    if not text.strip() or repeat not in ("", "daily", "weekdays", "weekly"):
        raise ValueError("remind <when> <text>")
    d["reminders"].append({"id": new_id(d), "date": date, "time": time, "text": " ".join(text.split()), "repeat": repeat, "fired": "", "skip": []})


def unremind(d, rid, date=None):
    """The whole of it, or of one that repeats only the one on `date`."""
    r = next((r for r in d["reminders"] if r["id"] == rid), None)
    if r and r["repeat"] and date:
        r.setdefault("skip", []).append(date)
    elif r:
        d["reminders"].remove(r)


def edit_reminder(d, rid, to, time, text, now):
    """Its text and hour (of one that repeats: each time), and the day of one that does not."""
    r = next((r for r in d["reminders"] if r["id"] == rid), None)
    if r is None or not text.strip():
        raise ValueError("it is gone already" if r is None else "what is it about?")
    if time != r["time"]:
        r["time"] = clock(time)
        today = H.day_of(now).isoformat()
        r["fired"] = today if r["repeat"] and moment(today, r["time"]) <= now else ""  # not at once for an hour gone by
    r["text"] = " ".join(text.split())
    if not r["repeat"]:
        r["date"] = dt.date.fromisoformat(to).isoformat()


def reminds_on(r, date):
    first = dt.date.fromisoformat(r["date"])
    if date < first or date.isoformat() in r.get("skip", []):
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
            sid, date = add(d, today, f"{now:%H:%M}", minutes, subject or "focus", night=True), today
        s = find(d, sid)
        d["run"] = {"id": sid, "date": date or today, "subject": s["subject"], "started": now.timestamp(),
                    "end": now.timestamp() + s["min"] * 60}
        d.pop("pause", None)
        run, length = d["run"], s["min"]
    W.hub("focus", str(length), run["subject"])
    return run


def ended(d, run):
    """Nothing runs any more; True if its session was still there to be marked done."""
    d["run"] = None
    if there := any(s["id"] == run["id"] for s in d["sessions"]):
        mark(d, run["id"], run["date"], state="done")
    return there


def stop(now=None):
    """End it early. Under five minutes it was no session."""
    now = now or dt.datetime.now()
    with change() as d:
        run = d["run"]
        if not run:
            return None
        d["run"] = None
        if now.timestamp() - run["started"] >= 300:
            ended(d, run)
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
    day, at = today.isoformat(), minute(now)
    say = []  # outside the lock
    with change() as d:
        run = d["run"]
        if run and now.timestamp() >= run["end"]:
            there = ended(d, run)
            d["pause"] = now.timestamp() + PAUSE * 60
            say.append((f"{run['subject']} done", f"{PAUSE} minutes of break." + " How did it go?" * there, RATE if there else (), run["id"], run["date"]))
        elif d.get("pause") and now.timestamp() >= d["pause"]:
            del d["pause"]
            if not held:
                W.notify("Break over", "")
        if here and not held:
            for r in list(d["reminders"]):
                # a one-off that was due while the machine was off still comes, late
                due = r["date"] if not r["repeat"] else day
                if r["fired"] != due and reminds_on(r, dt.date.fromisoformat(due)) and moment(due, r["time"], bool(r["repeat"])) <= now:
                    say.append(("Reminder", r["text"], (), 0, due, True))
                    r["fired"] = due
                    if not r["repeat"]:
                        d["reminders"].remove(r)
        if here and not held and not d["run"] and W.switch("sessions"):
            for o in occurrences(d, today):
                if o["state"] != "todo":
                    continue
                begin = mins(o["start"])
                nudged = find(d, o["id"])["marks"].get(day, {}).get("nudged", "")
                what = f"{o['subject']} {o['topic']}".strip()
                acts = (("start", "Start"), ("later", "+10 min"), ("skip", "Skip"))
                if begin <= at < begin + 15 and nudged != f"now {o['start']}":
                    mark(d, o["id"], day, nudged=f"now {o['start']}")
                    say.append((f"Time for {what}", f"{o['min']} minutes", acts, o["id"], day))
                elif begin - SOON <= at < begin and not nudged.endswith(o["start"]):
                    mark(d, o["id"], day, nudged=f"soon {o['start']}")
                    say.append((f"{what} at {o['start']}", f"in {begin - at} minutes", acts[1:], o["id"], day))
            gone = missed(d, now)
            if gone and now.hour >= 18 and d.get("missed") != day:
                d["missed"] = day
                say.append((f"{len(gone)} session{'s' * (len(gone) > 1)} missed", ", ".join(o["subject"] for o in gone),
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
    o = next((o for o in occurrences(d, H.day_of(now)) if o["state"] == "todo" and mins(o["start"]) + 15 > minute(now)), None)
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
            if o["rating"] in RATINGS:
                s[o["rating"]] += 1
    return {"monday": monday.isoformat(), "days": [x.isoformat() for x in days],
            "subjects": sorted(subjects.values(), key=lambda s: -s["planned"]),
            "habits": [{**h, "week": [h["id"] in d["ticks"].get(x.isoformat(), []) for x in days]} for h in habits(d, today)]}
