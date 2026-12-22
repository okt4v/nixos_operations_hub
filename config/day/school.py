"""The school nudges, from WebUntis as `learn untis sync` left it. At the first lesson of a day a notification offers
mode school and do not disturb (`look lessons`); half an hour after the last one, one offers to write down what the
lessons were about, with what the teacher entered already (`look notes`; a button opens `learn lesson --period=<id>`).
Nothing happens unless you click."""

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


def after(periods, topics, now):
    """Half an hour after today's last lesson (until 21:00): up to three lessons to write about, those the teacher wrote a
    topic for first, one per subject: [(period id, name, topic)]; else []."""
    today = [p for p in periods if p.get("date") == now.date().isoformat() and p.get("name") and p.get("state") != "cancelled"]
    if not today:
        return []
    end = dt.datetime.combine(now.date(), dt.time.fromisoformat(max(p["end"] for p in today)))
    if not end + dt.timedelta(minutes=30) <= now < now.replace(hour=21, minute=0, second=0, microsecond=0):
        return []
    out, seen = [], set()
    for p in sorted(today, key=lambda p: (not topics.get(str(p["id"])), p["start"])):
        if p["name"] not in seen:
            seen.add(p["name"])
            out.append((str(p["id"]), p.get("long") or p["name"], topics.get(str(p["id"]), "")))
    return out[:3]


def notes_tick(now=None):
    """The after-school offer, once a day."""
    now = now or dt.datetime.now()
    if not switch("notes"):
        return
    seen = os.path.join(STATE, "notes-nudge")
    try:
        if os.path.exists(seen) and open(seen).read() == now.date().isoformat():
            return
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
        rows = after(c.get("periods") or [], c.get("topics") or {}, now)
        if not rows:
            return
        os.makedirs(STATE, exist_ok=True)
        with open(seen, "w") as f:
            f.write(now.date().isoformat())
    except (OSError, ValueError, KeyError):
        return
    body = "\n".join(f"{name}: {topic[:60]}" if topic else name for _, name, topic in rows)
    acts = [f for pid, name, _ in rows for f in ("-A", f"{pid}={name[:24]}")]
    # names and topics are the school's text: arguments, never part of the script; the key is a number
    script = ('a=$(notify-send -a day -t 600000 "$@" -- "What were today\'s lessons about?" "$0"); '
              'case $a in ""|*[!0-9]*) exit 0 ;; esac; exec kitty --title "learn lesson" learn lesson --period="$a"')
    subprocess.Popen(["sh", "-c", script, body, *acts], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def tick(now=None):
    now = now or dt.datetime.now()
    notes_tick(now)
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
