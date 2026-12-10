"""The wind-down: from a time you set until 05:00 the screen is warm, the focus sites are blocked
and the evening page opens (`look wind`). `day watch` calls tick(); `day wind ...` changes the times.

Times: ~/.config/hub/wind, "<nights before a school day> <nights before a free day>". Whether the next day
has school: its lessons in the WebUntis cache (school.py); without them Friday and Saturday are the free nights. State (is it on, what the
night light was, put off until when): ~/.local/state/hub/wind.json, changed only inside state().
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
WARN = 15  # minutes before it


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


def focus_runs():
    """A focus block has the sites blocked too: not ours to open then."""
    try:
        with open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "hub-focus")) as f:
            return int(f.read()) > dt.datetime.now().timestamp()
    except (OSError, ValueError):
        return False


def block(on):
    active = run("systemctl", "is-active", "-q", "focus-block")[0]
    if on != active:
        # the two commands sudo allows without a password (modules/network.nix)
        run("sudo", "-n", "systemctl", "start" if on else "stop", "focus-block")


def tick(now=None, fresh=False):
    """Bring the machine to what the clock says. fresh: the watcher just started (a login), so the night light is
    the session's own again. Returns whether it is on."""
    now = now or dt.datetime.now()
    start, end = night(now)
    with state() as d:
        want = switch("wind") and start <= now < end and now.timestamp() >= d.get("later", 0)
        if want and (fresh or not d.get("on")):
            was = hub("night", "status")[1]
            if not d.get("on"):
                d.update(on=True, asked=False, night=was or "off")
                notify("Wind-down", "the screen is warm, the focus sites are blocked until 05:00. 30 more minutes: day wind later")
            if was and was != "on":
                if fresh:
                    d["night"] = was  # after a reboot, not what the last session had
                hub("night", "on")
        if want:
            block(True)  # every time: `focus stop` opens the sites
        elif d.get("on"):
            d["on"] = False
            if d.get("night") != "on" and hub("night", "status")[1] == "on":
                hub("night", d.get("night") or "auto")
            if not focus_runs():
                block(False)
        elif switch("wind") and start - dt.timedelta(minutes=WARN) <= now < start and d.get("warned") != str(day_of(now)):
            d["warned"] = str(day_of(now))
            notify(f"Wind-down at {start:%H:%M}", "finish what you are doing")
        return want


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


def now_please():
    """A change takes effect at once; without the watcher nothing is started that nobody would end."""
    with state() as d:
        on = d.get("on")
    if on or watcher():
        tick()


def later(minutes=30):
    """Put it off; None: not tonight."""
    now = dt.datetime.now()
    start, end = night(now)
    until = end if minutes is None else min(end, max(now, start) + dt.timedelta(minutes=minutes))
    with state() as d:
        d["later"] = until.timestamp()
    now_please()
    return until


def info():
    now = dt.datetime.now()
    start, _ = night(now)
    with state() as d:
        a, b = times()
        return {"on": bool(d.get("on")), "school": a, "free": b, "tonight": f"{start:%H:%M}", "enabled": switch("wind"),
                "later": f"{dt.datetime.fromtimestamp(d['later']):%H:%M}" if d.get("later", 0) > now.timestamp() else ""}
