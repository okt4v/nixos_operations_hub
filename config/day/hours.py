"""Where the hours go: the focused window, sampled by `day watch`, counted by config/day/rules.

A day runs from 05:00 to 05:00, so a late night belongs to the day it ends. What is kept
(~/.local/share/hub/time/<day>.jsonl) is the time, the app, the category and one word (the project,
the site a rule named, else the website's domain): never a window's title, which may say anything.
"""

import datetime as dt
import json
import os
import re
import socket
import struct
import subprocess

HUB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
DATA = os.environ.get("HUB_DAY_DIR") or os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "hub")
RULES = os.path.join(HUB, "config", "day", "rules")
CATS = ("study", "code", "talk", "distraction", "other")
STARTS = 5  # the hour a day starts
WEB = r"zen|firefox|librewolf|chrom|brave|vivaldi"
TERM = r"kitty|foot|alacritty|^pad-|settings-term"


def day_of(t=None):
    return ((t or dt.datetime.now()) - dt.timedelta(hours=STARTS)).date()


def human(s):
    m = round(s / 60)
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


# ---------------------------------------------------------------- counting --
def rules(path=RULES):
    out = []
    try:
        with open(path) as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for ln in lines:
        p = ln.split(None, 2)
        if len(p) < 2 or p[0] not in CATS:
            continue
        app = {"web": WEB, "term": TERM, "any": ""}.get(p[1], p[1])
        try:
            out.append((p[0], p[1], re.compile(app, re.I), re.compile(p[2].rstrip("\n"), re.I) if len(p) > 2 else None))
        except re.error:
            continue  # a broken pattern must not stop the counting (`day rules` names it)
    return out


def broken(path=RULES):
    """The lines of the rules file that count for nothing, with why."""
    out = []
    with open(path) as f:
        for n, ln in enumerate(f, 1):
            p = ln.split(None, 2)
            if not p or p[0].startswith("#"):
                continue
            if len(p) < 2 or p[0] not in CATS:
                out.append(f"line {n}: <{'|'.join(CATS)}> <app> [<title>]")
                continue
            for x in p[1:]:
                try:
                    re.compile(x.strip())
                except re.error as e:
                    out.append(f"line {n}: {x.strip()}: {e}")
    return out


def classify(app, title, project="", rs=None, site=""):
    """(category, one word) of a window. site: the domain of the page in a browser (screen.page), which the rules
    match too: a YouTube video's title need not say YouTube."""
    web, term = re.search(WEB, app, re.I), re.search(TERM, app, re.I)
    known = site if web and "." in site else ""  # not "other pages", "local files"
    for cat, _kind, a, t in rules() if rs is None else rs:
        if not a.search(app):
            continue
        m = (t.search(title) or (known and t.search(known))) if t else None
        if t and not m:
            continue
        if term:
            return cat, project or (m.group(0).strip().lower() if m else "terminal")
        return cat, m.group(0).strip(" /").lower() if m else app
    return "other", (known or "web") if web else project or app


def project_of(path):
    home = os.path.expanduser("~")
    if (path + "/").startswith(HUB + "/"):
        return "ophub"
    p = os.path.relpath(path, home).split(os.sep)
    return p[2] if len(p) > 2 and p[0] == "dev" else ""  # ~/dev/<status>/<project>


def children(pid):
    out, todo = [], [pid]
    while todo and len(out) < 200:
        p = todo.pop()
        try:
            with open(f"/proc/{p}/task/{p}/children") as f:
                kids = [int(x) for x in f.read().split()]
        except OSError:
            continue
        out += kids
        todo += kids
    return out


def terminal_project(pid):
    """The project a terminal is in: its tmux session's pane, or where its shell is."""
    kids = children(pid)
    try:
        r = subprocess.run(["tmux", "list-clients", "-F", "#{client_pid}\t#{pane_current_path}"], capture_output=True, text=True, timeout=2)
        for ln in r.stdout.splitlines():
            p, _, path = ln.partition("\t")
            if p.isdigit() and int(p) in kids:
                return project_of(path)
    except (OSError, subprocess.TimeoutExpired):
        pass
    for p in kids:
        try:
            if name := project_of(os.readlink(f"/proc/{p}/cwd")):
                return name
        except OSError:
            continue
    return ""


# -------------------------------------------------------------------- sway --
def windows():
    """(the focused window {app, title, pid} or {}, the apps that have a window). OSError: sway is gone."""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(os.environ.get("SWAYSOCK", ""))
        s.sendall(b"i3-ipc" + struct.pack("=II", 0, 4))  # get_tree

        def read(n):
            b = b""
            while len(b) < n:
                x = s.recv(n - len(b))
                if not x:
                    raise OSError("sway closed the connection")
                b += x
            return b

        size, _kind = struct.unpack("=II", read(14)[6:])
        todo = [json.loads(read(size))]
    focus, apps = {}, set()
    while todo:
        n = todo.pop()
        if n.get("pid") and n.get("type") in ("con", "floating_con"):
            app = n.get("app_id") or (n.get("window_properties") or {}).get("class") or "?"
            apps.add(app)
            if n.get("focused"):
                focus = {"app": app, "title": n.get("name") or "", "pid": n["pid"]}
        todo += n.get("nodes", []) + n.get("floating_nodes", [])
    return focus, apps


def focused():
    return windows()[0]


def look_at(w, rs=None, site=""):
    """What a window counts as: (category, word)."""
    return classify(w["app"], w["title"], terminal_project(w["pid"]) if re.search(TERM, w["app"], re.I) else "", rs, site)


# --------------------------------------------------------------- the files --
def path(day):
    return os.path.join(DATA, "time", f"{day}.jsonl")


class Log:
    """Adds up seconds of the same thing, and writes them when it changes or every minute."""

    def __init__(self):
        self.cur, self.start, self.s = None, None, 0.0

    def add(self, what, secs, now=None):
        now = now or dt.datetime.now()
        if what != self.cur or (self.start and day_of(self.start) != day_of(now)):
            self.flush()
            self.cur = what
        if self.start is None:
            self.start = now
        self.s += secs
        if self.s >= 60:
            self.flush()

    def flush(self):
        if self.cur and self.s >= 1:
            app, cat, word = self.cur
            p = path(day_of(self.start))
            os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
            with open(p, "a") as f:
                f.write(json.dumps({"t": int(self.start.timestamp()), "s": round(self.s), "app": app, "cat": cat, "what": word}, ensure_ascii=False) + "\n")
        self.start, self.s = None, 0.0


def entries(day):
    out = []
    try:
        with open(path(day)) as f:
            for ln in f:
                try:
                    e = json.loads(ln)
                    out.append((e["cat"] if e["cat"] in CATS else "other", e["what"], e["s"]))
                except (ValueError, KeyError):
                    continue  # cut off by a crash
    except OSError:
        pass
    return out


def strip(day, now=None, step=30):
    """The day as slots of `step` minutes, from the first counted minute (at the earliest the day's start, 05:00) to now:
    [{at: "HH:MM", cat: the category with most seconds or "", s}]. For the day window's timeline and the time widget."""
    now = now or dt.datetime.now()
    start = dt.datetime.combine(day, dt.time(STARTS))
    end = min(now, start + dt.timedelta(days=1))
    slots = {}
    try:
        with open(path(day)) as f:
            for ln in f:
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                k = int((e.get("t", 0) - start.timestamp()) // (step * 60))
                if k >= 0:
                    per = slots.setdefault(k, {})
                    cat = e.get("cat") if e.get("cat") in CATS else "other"
                    per[cat] = per.get(cat, 0) + e.get("s", 0)
    except OSError:
        pass
    if not slots:
        return []
    first, last = min(slots), max(max(slots), int((end - start).total_seconds() // (step * 60)))
    out = []
    for k in range(first, last + 1):
        per = slots.get(k, {})
        cat = max(per, key=per.get) if per and sum(per.values()) >= step * 6 else ""  # a tenth of the slot at least
        out.append({"at": f"{start + dt.timedelta(minutes=k * step):%H:%M}", "cat": cat, "s": sum(per.values())})
    return out


def summary(days):
    """{total, cats: {category: s}, what: [{cat, what, s}], days: [{day, cats}]} over these days."""
    cats, whats, per = dict.fromkeys(CATS, 0), {}, []
    for d in days:
        mine = dict.fromkeys(CATS, 0)
        for cat, what, s in entries(d):
            mine[cat] += s
            cats[cat] += s
            whats[cat, what] = whats.get((cat, what), 0) + s
        per.append({"day": str(d), "cats": mine})
    top = sorted(whats.items(), key=lambda x: -x[1])
    return {"total": sum(cats.values()), "cats": cats, "what": [{"cat": c, "what": w, "s": s} for (c, w), s in top if s >= 60][:15], "days": per}


def span(which="today"):
    """The days of `today`, `yesterday`, `week` (the last seven) or a date."""
    d = day_of()
    if which == "today":
        return [d]
    if which == "yesterday":
        return [d - dt.timedelta(days=1)]
    if which in ("week", "month"):
        return [d - dt.timedelta(days=i) for i in range(6 if which == "week" else 29, -1, -1)]
    return [dt.date.fromisoformat(which)]
