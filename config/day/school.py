"""The school nudge: at the first lesson of a day (WebUntis, as `learn untis sync` left it) a notification
offers mode school and do not disturb. Nothing switches unless you click it (`look lessons`)."""

import datetime as dt
import json
import os
import subprocess

from hours import HUB
from wind import switch

CACHE = os.path.expanduser("~/.cache/learn/untis.json")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "hub")
LATE = 30  # minutes after the first lesson began, it is not offered any more


def has_lessons(date):
    """True if a lesson takes place that day, False if none does, None where the cache does not reach (or there is none)."""
    try:
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        return None
    if not c.get("periods") or not c.get("from", "9") <= date.isoformat() <= (c.get("to") or "0"):
        return None
    return any(p.get("date") == date.isoformat() and p.get("state") != "cancelled" for p in c["periods"])


def due(periods, now):
    """The first lesson of today, while it is starting; else None."""
    today = [p for p in periods if p.get("date") == now.date().isoformat() and p.get("name") and p.get("state") != "cancelled"]
    if not today:
        return None
    first = min(today, key=lambda p: p["start"])
    start = dt.datetime.combine(now.date(), dt.time.fromisoformat(first["start"]))
    return first if start <= now < start + dt.timedelta(minutes=LATE) else None


def tick(now=None):
    now = now or dt.datetime.now()
    if not switch("lessons"):
        return
    try:
        with open(CACHE, encoding="utf-8") as f:
            lesson = due(json.load(f).get("periods") or [], now)
        seen = os.path.join(STATE, "lesson-nudge")
        if not lesson or (os.path.exists(seen) and open(seen).read() == now.date().isoformat()):
            return
        with open(os.path.join(STATE, "mode")) if os.path.exists(os.path.join(STATE, "mode")) else open(os.devnull) as f:
            if f.read().strip() == "school":
                return
        os.makedirs(STATE, exist_ok=True)
        with open(seen, "w") as f:
            f.write(now.date().isoformat())
    except (OSError, ValueError, KeyError):
        return
    # the lesson's name is the school's text: an argument, never part of the script
    script = 'a=$(notify-send -a day -t 120000 -A "default=school mode, do not disturb" -- "$1" "Click for school mode and do not disturb."); [ "$a" = default ] || exit 0; "$2" school; makoctl mode -a dnd'
    subprocess.Popen(["sh", "-c", script, "sh", f"{lesson['name']} at {lesson['start']}", os.path.join(HUB, "bin", "mode")],
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
