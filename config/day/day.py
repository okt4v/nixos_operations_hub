"""day: the morning's three things, the evening close, the hours and the wind-down (bin/day has the commands).

The three things are taskwarrior tasks with the tag `next`, which puts them at the top of the tasks widget. What a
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


def add_task(text, *attrs):
    """Its uuid. The text is taken as it is: "Psychologie: p. 12" must not become an attribute."""
    text = " ".join(text.split())
    m = re.search(r"[0-9a-f]{8}-[0-9a-f-]{27}", task("add", *attrs, "--", text))
    return m.group(0) if m else die(f"task did not say which task '{text}' became")


def slim(t):
    return {"uuid": t["uuid"], "text": t["description"], "done": t["status"] == "completed", "project": t.get("project", "")}


def picks():
    """Today's things, else the ones carried over from before."""
    ids = load().get("picks")
    if ids is None:
        return [slim(t) for t in tasks("status:pending", "+next")[:3]]
    have = {t["uuid"]: t for t in tasks(*(" or ".join(f"uuid:{u}" for u in ids)).split())} if ids else {}
    return [slim(have[u]) for u in ids if u in have and have[u]["status"] != "deleted"]


# ------------------------------------------------------------- what is there --
def lessons():
    d = js([os.path.join(H.HUB, "bin", "learn"), "json", "widget", "lessons"], {})
    rows = [[c["t"] for c in r["c"]] for r in d.get("rows", [])]
    return {"when": rows[0][0], "rows": rows[1:]} if rows else {"when": "", "rows": []}


def agenda():
    rows = out(["khal", "list", "today", "today", "--day-format", "", "--format", "{start-time}|{title}"])
    return [dict(zip(("time", "title"), ln.split("|", 1))) for ln in rows.splitlines() if "|" in ln]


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
    return {"day": str(H.day_of()), "closed": d.get("closed", ""), "line": d.get("line", ""), "inbox": inbox(), "wind": W.info(),
            "time": H.summary(H.span()),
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
    """new: {picks: [{text, uuid?}]}, at most three."""
    ids, have = [], {t["uuid"]: t for t in tasks("status:pending")}
    by_text = {t["description"]: t["uuid"] for t in have.values()}
    old = {p["uuid"]: p for p in picks()}
    for p in [p for p in new["picks"] if p["text"].strip()][:3]:
        text, u = " ".join(p["text"].split()), p.get("uuid")
        if u in old and old[u]["done"]:
            ids.append(u)  # done already, still one of today's
            continue
        if u not in have:
            u = by_text.get(text) or add_task(text, "+next")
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
        elif what == "later":
            task(p["uuid"], "modify", "-next")
    note = []
    gone = set()
    for ln, what in new.get("inbox", {}).items():
        if ln not in inbox() or what not in ("task", "note", "delete"):
            continue
        text = re.sub(r"^- (\d{4}-\d\d-\d\d \d\d:\d\d )?", "", ln)
        if what == "task":
            add_task(text)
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
    """Open the morning or the evening page, each once, when somebody is there."""
    now, d = dt.datetime.now(), load()
    if held():
        return
    with W.state() as w:
        evening_now = w.get("on") and not w.get("asked")
        if evening_now and not d.get("closed"):
            w["asked"] = app("evening")
    if W.switch("day") and not d.get("opened") and not d.get("started") and not w.get("on") and H.STARTS <= now.hour < 18 and app("morning"):
        store(opened=f"{now:%H:%M}")


def watch():
    if old := W.watcher():  # a newer one takes over
        os.kill(old, signal.SIGTERM)
    with open(W.PID, "w") as f:
        f.write(str(os.getpid()))
    log, rs, seen = H.Log(), H.rules(), 0
    times, tabs = screen.Day(), screen.Tabs()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    die_with_us = lambda: ctypes.CDLL(None).prctl(1, signal.SIGTERM)  # noqa: E731  PR_SET_PDEATHSIG
    idle = subprocess.Popen(["swayidle", "-C", "/dev/null", "timeout", str(IDLE), "echo idle", "resume", "echo back"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, preexec_fn=die_with_us)
    fd, away, fresh, n, last = idle.stdout.fileno(), False, True, 0, time.time()
    try:
        while True:
            if select.select([fd], [], [], EVERY)[0]:
                said = os.read(fd, 4096).decode().split()
                if not said:
                    break  # swayidle ended: so did sway
                away = said[-1] == "idle"
            now = time.time()
            secs, last = min(now - last, 2 * EVERY), now  # after a suspend: not the whole night
            here = not away and not locked()
            try:
                w, apps = H.windows()
            except OSError:
                break
            there = False
            if W.switch("track"):
                try:
                    open_tabs = tabs.all()
                    now_seen = screen.sample(w, apps, here, screen.players(), open_tabs)
                    times.add(now_seen, secs)
                    there = bool(now_seen["focus"])  # also a video watched without a touch
                except Exception as e:  # counting must never stop the wind-down
                    print(f"day: screen time: {e}", file=sys.stderr)
            if there:
                log.add((w["app"], *H.look_at(w, rs)), secs)
            else:
                log.flush()
            n += 1
            if n % 6 == 1:
                W.tick(fresh=fresh)
                if here:
                    school.tick()
                fresh = False
                if here:
                    ask()
                if os.path.exists(H.RULES) and os.path.getmtime(H.RULES) != seen:
                    rs, seen = H.rules(), os.path.getmtime(H.RULES)
    finally:
        times.save()
        log.flush()
        idle.terminate()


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
    print(json.dumps({"rows": rows, "empty": "nothing counted yet today" if W.switch("track") else "look track is off"}, ensure_ascii=False))


def show():
    d = load()
    for p in picks():
        print(f"{'✓' if p['done'] else '○'} {p['text']}")
    if not d.get("started"):
        print("the day has no plan yet: day morning")
    w = W.info()
    print(f"wind-down {'off (look wind)' if not w['enabled'] else 'is on' if w['on'] else 'put off until ' + w['later'] if w['later'] else 'at ' + w['tonight']}")
    print(f"closed {d['closed']}" if d.get("closed") else "not closed yet: day close")
    print()
    show_time([])


def wind_cmd(args):
    what = args[0] if args else "status"
    try:
        if what == "at" and len(args) > 1:
            W.set_times(args[1], args[2] if len(args) > 2 else None)
            W.now_please()
        elif what == "free" and len(args) > 1:
            W.set_times(None, args[1])
            W.now_please()
        elif what == "tick":  # look wind
            return W.now_please()
        elif what == "later":
            print(f"until {W.later(int(args[1]) if len(args) > 1 else 30):%H:%M}")
            return
        elif what == "skip":
            W.later(None)
            return print("not tonight")
        elif what == "json":
            return print(json.dumps(W.info()))
        elif what != "status":
            die("wind [at <22:30> [<Friday and Saturday>] | free <23:30> | later [minutes] | skip]")
    except ValueError as e:
        die(str(e))
    i = W.info()
    print(f"wind-down at {i['school']}, Friday and Saturday at {i['free']}, until 05:00" + ("" if i["enabled"] else " — switched off (look wind on)")
          + ("; on now" if i["on"] else "") + (f"; put off until {i['later']}" if i["later"] else ""))


def main(args):
    what, rest = (args[0] if args else "app"), args[1:]
    if what in ("app", "morning", "close", "evening"):
        page = {"close": "evening", "app": rest[0] if rest else ""}.get(what, what)
        if not page:  # the one that fits the hour
            page = "evening" if load().get("started") and not H.STARTS <= dt.datetime.now().hour < 18 else "morning"
        if not app(page):
            die("the window comes with the next hub switch; here: day show")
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
        cat, word = H.look_at(w)
        print(f"app    {w['app']}\ntitle  {w['title']}\ncounts as {cat}, {word}")
    elif what == "rules":
        bad = H.broken()
        print("\n".join(bad) if bad else f"{len(H.rules())} rules, all fine: {H.RULES}")
        sys.exit(bool(bad))
    elif what == "wind":
        wind_cmd(rest)
    elif what == "test":
        os.execv(sys.executable, [sys.executable, os.path.join(H.HUB, "config", "day", "check.py")])
    elif what == "watch":
        watch()
    elif what == "json":
        page = rest[0] if rest else ""
        if page == "widget":
            return widget(rest[1] if len(rest) > 1 else "study code distraction total")
        f = {"morning": morning, "evening": evening, "time": lambda: time_page(rest[1] if len(rest) > 1 else "today")}.get(page)
        print(json.dumps(f() if f else die("json morning|evening|time [span]|widget [fields]"), ensure_ascii=False))
    elif what == "save":
        f = {"morning": save_morning, "evening": save_evening}.get(rest[0] if rest else "")
        f(json.load(sys.stdin)) if f else die("save morning|evening (JSON on stdin)")
    else:
        return False
    return True


if __name__ == "__main__":
    if main(sys.argv[1:]) is False:
        sys.exit(2)
