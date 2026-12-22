"""The wind-down, asked, never done by itself (`look wind`): at a time you set a notification asks whether
to wind down now (warm screen, the evening page; it lasts until 05:00), later, or not tonight. Nothing is blocked.
`day watch` calls tick(); `day wind ...` answers and changes the times.

Times: ~/.config/hub/wind, "<nights before a school day> <nights before a free day>". Whether the next day
has school: its lessons in the WebUntis cache (school.py); without them Friday and Saturday are the free nights. State (is it on, what the
night light was, put off until when, asked which night): ~/.local/state/hub/wind.json, changed only inside state().
"""

import contextlib
import datetime as dt
import fcntl
import json
import os
import re
import subprocess

from hours import STARTS, HUB, day_of

CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "hub", "wind")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "hub", "wind.json")
DAY = os.path.join(HUB, "bin", "day")


def run(*cmd):
    """A command whose failure does not matter: (ok, output)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        return r.returncode == 0, r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def hub(name, *args):
    return run(os.path.join(HUB, "bin", name), *args)


def notify(title, body=""):
    run("notify-send", "-a", "day", "-t", "15000", title, body)


def switch(name):
    """`look get`, without starting a shell every half minute: these switches are on unless the file says off."""
    try:
        with open(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "pal", "look")) as f:
            return f"{name}=off" not in f.read().split()
    except OSError:
        return True


def clock(text):
    m = re.fullmatch(r"(\d{1,2}):(\d\d)", text)
    if not m or int(m[1]) > 23 or int(m[2]) > 59 or STARTS <= int(m[1]) < 18:
        raise ValueError(f"'{text}': a time between 18:00 and 04:59, like 22:30")
    return f"{int(m[1]):02d}:{m[2]}"


def times():
    try:
        with open(CONF) as f:
            a, b = f.read().split()
            return clock(a), clock(b)
    except (OSError, ValueError):
        return "22:30", "23:30"


def set_times(school=None, free=None):
    a, b = times()
    a, b = clock(school) if school else a, clock(free) if free else b
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    with open(CONF, "w") as f:
        f.write(f"{a} {b}\n")


def school_next(d):
    """Is there school the day after d: True, False, or None where the WebUntis cache does not know."""
    import school  # here: school.py takes switch() from this file

    return school.has_lessons(d + dt.timedelta(days=1))


def night(now):
    """(start, end) of the wind-down of the day `now` is in."""
    d = day_of(now)
    school = school_next(d)
    free = d.weekday() in (4, 5) if school is None else not school
    h, m = map(int, times()[1 if free else 0].split(":"))
    start = dt.datetime.combine(d + dt.timedelta(days=h < STARTS), dt.time(h, m))
    return start, dt.datetime.combine(d + dt.timedelta(days=1), dt.time(STARTS))


@contextlib.contextmanager
def state():
    """The state as a dict; what is changed in it is written. Locked: the watcher and a command may both come."""
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            with open(STATE) as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        old = dict(d)
        yield d
        if d != old:
            with open(STATE + ".new", "w") as f:
                json.dump(d, f)
            os.replace(STATE + ".new", STATE)


def ask(title, body, actions, *cmd):
    """A notification with buttons; the one clicked runs `day <cmd...> <its key>`. Never waits."""
    script = 'day=$1 title=$2 body=$3 n=$4; shift 4; a=$(notify-send -a day -t 600000 "$@" -- "$title" "$body"); ' \
             '[ -z "$a" ] || exec "$day" $n "$a"'
    flags = [f for key, word in actions for f in ("-A", f"{key}={word}")]
    try:
        subprocess.Popen(["sh", "-c", script, "sh", DAY, title, body, " ".join(cmd), *flags],
                         start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def tick(now=None, fresh=False, can_ask=True):
    """Ask once a night when its time has come (and again after `later`); end it at 05:00. fresh: the watcher
    just started (a login), so a wind-down that is on gets its warm screen again. can_ask: somebody is there and
    no mode holds popups back. Returns whether it is on."""
    now = now or dt.datetime.now()
    start, end = night(now)
    night_id = str(day_of(now))
    with state() as d:
        if d.get("on") and not (d.get("since", 0) <= now.timestamp() < d.get("until", 0)):
            stop(d)  # the morning
        elif d.get("on") and fresh and hub("night", "status")[1] != "on":
            hub("night", "on")
        elif (can_ask and not d.get("on") and switch("wind") and start <= now < end and now.timestamp() >= d.get("later", 0)
              and d.get("asked") != night_id):
            d["asked"] = night_id
            ask("Wind down now?", "a warm screen and the evening page, until 05:00",
                (("now", "Wind down"), ("later", "30 min later"), ("skip", "Not tonight")), "wind")
        return bool(d.get("on"))


def begin(now=None):
    """Wind down now, at any hour of the evening: until the end of this night."""
    now = now or dt.datetime.now()
    _, end = night(now)
    with state() as d:
        if not d.get("on"):
            was = hub("night", "status")[1]
            d.update(on=True, since=now.timestamp(), until=end.timestamp(), night=was or "off", evening=False)
            if was != "on":
                hub("night", "on")


def stop(d=None):
    """End it: the night light back to what it was."""
    if d is None:
        with state() as d:
            return stop(d)
    if d.get("on"):
        d["on"] = False
        if d.get("night") != "on" and hub("night", "status")[1] == "on":
            hub("night", d.get("night") or "auto")


PID = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "hub-day.pid")


def watcher():
    """The running `day watch`, 0 if there is none."""
    try:
        with open(PID) as f:
            pid = int(f.read())
        with open(f"/proc/{pid}/cmdline") as f:
            return pid if f.read().endswith("day.py\0watch\0") else 0
    except (OSError, ValueError):
        return 0


def later(minutes=30):
    """Ask again in a while; None: not tonight. A wind-down that is on ends."""
    now = dt.datetime.now()
    start, end = night(now)
    until = end if minutes is None else min(end, max(now, start) + dt.timedelta(minutes=minutes))
    with state() as d:
        d["later"], d["asked"] = until.timestamp(), ""
        stop(d)
    return until


def info():
    now = dt.datetime.now()
    start, _ = night(now)
    with state() as d:
        a, b = times()
        return {"on": bool(d.get("on")), "school": a, "free": b, "tonight": f"{start:%H:%M}", "enabled": switch("wind"),
                "later": f"{dt.datetime.fromtimestamp(d['later']):%H:%M}" if d.get("later", 0) > now.timestamp() else ""}
