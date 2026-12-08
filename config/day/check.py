"""day test: the parts that decide something, in a folder of their own with their own tasks; no command reaches the machine."""

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile

tmp = tempfile.TemporaryDirectory()
T = tmp.name
os.environ.update(HUB_DAY_DIR=f"{T}/data", HUB_NOTES_DIR=f"{T}/notes", XDG_CONFIG_HOME=f"{T}/config", XDG_STATE_HOME=f"{T}/state",
                  XDG_RUNTIME_DIR=T, TASKDATA=f"{T}/task", TASKRC=f"{T}/taskrc")
os.makedirs(f"{T}/notes")
os.makedirs(f"{T}/config/pal")
open(f"{T}/taskrc", "w").close()

import day as D  # noqa: E402
import hours as H  # noqa: E402
import wind as W  # noqa: E402

fails = 0


def same(name, got, want):
    global fails
    if got != want:
        fails += 1
        print(f"FAIL  {name}: {got!r}, not {want!r}")
    else:
        print(f"ok    {name}")


def at(text):
    return dt.datetime.fromisoformat(text)


# hours
rs = H.rules()
for app, title, proj, want in (
        ("zen-beta", "lofi - YouTube — Zen Browser", "", ("distraction", "youtube")),
        ("zen-beta", "Someone on X: \"hi\" / X — Zen Browser", "", ("distraction", "x")),
        ("zen-beta", "Integral – Wikipedia — Zen Browser", "", ("study", "wikipedia")),
        ("zen-beta", "Weather — Zen Browser", "", ("other", "web")),
        ("kitty", "nvim .", "opcan", ("code", "opcan")), ("kitty", "~", "", ("code", "terminal")),
        ("hub.learn", "Learn", "", ("study", "hub.learn")), ("steam_app_570", "Dota", "", ("distraction", "steam_app_570")),
        ("gimp", "x.png", "", ("other", "gimp"))):
    same(f"rule: {app}, {title[:24]}", H.classify(app, title, proj, rs), want)
same("rules file", H.broken(), [])
same("a late night is the day before", str(H.day_of(at("2026-12-08T04:59"))), "2026-12-07")
same("05:00 is a new day", str(H.day_of(at("2026-12-08T05:00"))), "2026-12-08")
same("project of a path", H.project_of(os.path.expanduser("~/dev/active/opcan/src")), "opcan")
log, t = H.Log(), at("2026-12-07T10:00")
for i in range(20):
    log.add(("kitty", "code", "a") if i < 15 else ("zen", "distraction", "youtube"), 10, t + dt.timedelta(seconds=10 * i))
log.flush()
s = H.summary([dt.date(2026, 12, 7)])
same("counted", (s["cats"]["code"], s["cats"]["distraction"], s["total"]), (150, 50, 200))

# wind: nothing reaches the machine
said, light, blocked = [], ["auto"], [False]


def fake_hub(name, *a):
    if a[0] != "status":
        light[0] = a[0]
    return True, light[0]


W.hub, W.notify, W.block = fake_hub, lambda *a: said.append(a[0]), lambda on: blocked.__setitem__(0, on)
same("Monday", W.night(at("2026-12-07T23:00")), (at("2026-12-07T22:30"), at("2026-12-08T05:00")))
same("Friday is free", W.night(at("2026-12-12T01:00"))[0], at("2026-12-11T23:30"))
W.set_times("22:00", "00:30")
same("after midnight", W.night(at("2026-12-11T20:00"))[0], at("2026-12-12T00:30"))
for bad in ("12:00", "25:00", "x"):
    try:
        W.set_times(bad)
        same(f"time {bad} refused", False, True)
    except ValueError:
        same(f"time {bad} refused", True, True)
same("before it", (W.tick(at("2026-12-07T21:50")), said[-1:], light[0]), (False, ["Wind-down at 22:00"], "auto"))
W.tick(at("2026-12-07T21:51"))
same("warned once", len(said), 1)
same("on", (W.tick(at("2026-12-07T22:00")), light[0], blocked[0]), (True, "on", True))
blocked[0] = False
W.tick(at("2026-12-07T23:00"))
same("blocked again after focus stop", (blocked[0], len(said)), (True, 2))
light[0] = "off"
W.tick(at("2026-12-07T23:01"))
same("a night light switched off stays off", light[0], "off")
W.tick(at("2026-12-07T23:02"), fresh=True)
same("a new login is warm again", light[0], "on")
same("over in the morning, as the login had it", (W.tick(at("2026-12-08T05:00")), light[0], blocked[0]), (False, "off", False))
with W.state() as d:
    d["later"] = at("2026-12-08T22:30").timestamp()
same("put off", W.tick(at("2026-12-08T22:10")), False)
same("and back", W.tick(at("2026-12-08T22:31")), True)
with open(f"{T}/config/pal/look", "w") as f:
    f.write("wind=off\n")
same("look wind off ends it", (W.tick(at("2026-12-08T22:40")), blocked[0], light[0]), (False, False, "off"))

# the three things
D.refresh = lambda: None
D.save_morning({"picks": [{"text": "Psychologie: W1 due:friday +x"}, {"text": "run 5 km"}, {"text": ""}, {"text": "call"}, {"text": "a fourth"}]})
p = D.picks()
same("three, the text as typed", [x["text"] for x in p], ["Psychologie: W1 due:friday +x", "run 5 km", "call"])
D.save_morning({"picks": [p[0] | {"text": "Psychologie W1"}, {"text": "run 5 km"}]})
q = D.picks()
same("changed, not doubled", [x["text"] for x in q], ["Psychologie W1", "run 5 km"])
same("the one taken off stays a task", sorted(t["description"] for t in D.tasks("status:pending", "-next")), ["call"])
with open(D.INBOX, "w") as f:
    f.write("- 2026-12-06 10:00 buy ink\n- 2026-12-06 11:00 an idea: tax\n- 2026-12-06 12:00 old\n- keep me\n")
D.save_evening({"picks": {q[0]["uuid"]: "done"}, "line": "good  day", "inbox": {
    "- 2026-12-06 10:00 buy ink": "task", "- 2026-12-06 11:00 an idea: tax": "note", "- 2026-12-06 12:00 old": "delete"}})
same("inbox", D.inbox(), ["- keep me"])
same("tasks after", sorted(t["description"] for t in D.tasks("status:pending")), ["buy ink", "call", "run 5 km"])
with open(f"{T}/notes/daily/{H.day_of()}.md") as f:
    text = f.read()
same("the note", [x in text for x in ("- [x] Psychologie W1", "- [ ] run 5 km (tomorrow)", "- an idea: tax", "\ngood day\n")], [True] * 4)
same("closed", (bool(D.load()["closed"]), D.load()["line"]), (True, "good day"))
os.remove(D.day_path(H.day_of()))  # the next morning
same("carried over", [x["text"] for x in D.picks()], ["run 5 km"])
r = subprocess.run([sys.executable, os.path.join(H.HUB, "config/day/day.py"), "json", "widget", "study code total"], capture_output=True, text=True)
same("widget", "rows" in json.loads(r.stdout), True)
import school  # noqa: E402

day = [{"date": "2026-12-07", "name": n, "start": s, "state": st} for n, s, st in (("M", "07:50", "cancelled"), ("D", "08:40", ""), ("E", "09:35", ""))]
same("nudge: the first lesson that takes place", (school.due(day, at("2026-12-07T08:45")) or {}).get("name"), "D")
same("nudge: not before it", school.due(day, at("2026-12-07T08:00")), None)
same("nudge: not at the second", school.due(day, at("2026-12-07T09:36")), None)

import screen as S  # noqa: E402

# "abcabcabc!": three literals, a match of six that overlaps itself, one literal
same("lz4", S.lz4(bytes([0x32]) + b"abc" + bytes([3, 0, 0x10]) + b"!"), b"abcabcabc!")
session = {"windows": [{"tabs": [{"index": 2, "entries": [{"url": "https://old.example/", "title": "old"}, {"url": "https://www.youtube.com/watch?v=x", "title": "A long video - YouTube"}]},
                                 {"index": 1, "entries": [{"url": "file:///x.pdf", "title": "x.pdf"}]}]}]}
tabs = S.tabs_of(session)
same("tabs: the page that is shown, no address kept", tabs, {"A long video - YouTube": "youtube.com", "x.pdf": "local files"})
same("window title to domain", S.page("A long video - YouTube — Zen Browser", tabs), "youtube.com")
same("player title to domain", S.page("A long video", tabs), "youtube.com")
same("not a tab", S.page("something private — Zen Browser", tabs), S.UNKNOWN)
S.terminal_programs, S.program_in = lambda: {"claude"}, lambda pid: "nvim"
zen = {"app": "zen-beta", "title": "A long video - YouTube — Zen Browser", "pid": 1}
kitty = {"app": "kitty", "title": "~", "pid": 2}
song = [("spotify", "a song", "")]
v = S.sample(kitty, {"kitty", "spotify"}, True, song, tabs)
same("music while in a terminal", (v["program"], v["playing"], v["background"], v["open"]), ("nvim", {"spotify"}, {"spotify"}, {"kitty", "spotify", "claude"}))
v = S.sample(zen, {"zen-beta"}, False, [("firefox", "A long video", "")], tabs)
same("a video watched without a touch counts", (v["focus"], v["site"], v["background"]), ("zen-beta", "youtube.com", set()))
v = S.sample(kitty, {"kitty"}, False, song, tabs)
same("away: nothing in front, music in the background", (v["focus"], v["program"], v["background"]), ("", "", {"spotify"}))
book, when = S.Day(), at("2026-12-07T10:00")
for i, who in enumerate((kitty, kitty, zen, kitty)):
    book.add(S.sample(who, set(), True, [], tabs), 30, when + dt.timedelta(seconds=30 * i))
book.save()
got = S.summary([H.day_of(when)])
same("added up", (got["total"], got["switches"], got["longest"], got["site"], got["hours"][10]), (120, 2, [60, "kitty"], [["youtube.com", 30]], 120))

# the plan: sessions, gaps, quick add, reminders, the runner
import sessions as P  # noqa: E402

asked, ran = [], []
P.ask = lambda title, *a: asked.append(title)
W.hub = lambda name, *a: (ran.append((name, a[0])), (True, ""))[1]
W.run = lambda *a: (False, "")
open(f"{T}/config/pal/look", "w").close()
mon = dt.date(2026, 12, 7)
now = at("2026-12-07T15:00")
same("quick: a session", P.parse("mathe 16:00 45 weekly", now),
     ("session", {"date": "2026-12-07", "start": "16:00", "minutes": 45, "subject": "mathe", "topic": "", "repeat": "weekly"}))
same("quick: a day and hours", P.parse("englisch fri 17h 1h reading", now)[1] | {"repeat": ""},
     {"date": "2026-12-11", "start": "17:00", "minutes": 60, "subject": "englisch", "topic": "reading", "repeat": ""})
same("quick: a time gone by is tomorrow", P.parse("d 09:00", now)[1]["date"], "2026-12-08")
same("quick: a reminder keeps its words", P.parse("remind 18:00 call mum at 5", now)[1]["text"], "call mum at 5")
same("quick: in 20 minutes", P.parse("remind 20m tea", now)[1]["time"], "15:20")
for bad in ("mathe", "mathe 03:00", ""):
    try:
        P.parse(bad, now)
        same(f"quick: '{bad}' refused", False, True)
    except ValueError:
        same(f"quick: '{bad}' refused", True, True)
with P.change() as d:
    sid = P.add(d, "2026-12-07", "16:00", 45, "mathe", repeat="weekly")
d = P.read()
same("weekly", [len(P.occurrences(d, mon + dt.timedelta(days=n))) for n in (-7, 0, 1, 7)], [0, 1, 0, 1])
with P.change() as d:
    P.move(d, sid, "2026-12-14", "2026-12-15")
d = P.read()
same("one of them moved", [len(P.occurrences(d, mon + dt.timedelta(days=n))) for n in (7, 8, 14)], [0, 1, 1])
with P.change() as d:
    gym = P.add(d, "2026-12-09", "18:00", 30, "gym", repeat="weekly")
    P.edit(d, gym, "2026-12-16", "2026-12-16", "19:00", 30, "gym", repeat="weekly")
d = P.read()
same("a series changed from one week on", [[o["start"] for o in P.occurrences(d, dt.date(2026, 12, n))] for n in (9, 16, 23)], [["18:00"], ["19:00"], ["19:00"]])
with P.change() as d:
    d["sessions"] = [s for s in d["sessions"] if s["subject"] != "gym"]
same("gaps", P.gaps([(600, 660), (630, 700), (900, 960)], 540, 1000), [(540, 600), (700, 900), (960, 1000)])
placed, left = P.place([{"min": 25}, {"min": 45}, {"min": 90}], [(840, 900), (960, 1030)])
same("placed with pauses", ([p["start"] for p in placed], len(left)), (["14:00", "16:00"], 1))
same("room after school and around a session", P.free(P.read(), mon, at("2026-12-07T08:00"), [{"end": "13:00"}], [])[:2], [(840, 950), (1015, 1290)])
P.tick(at("2026-12-07T15:52"))
P.tick(at("2026-12-07T15:53"))
P.tick(at("2026-12-07T16:00"))
P.tick(at("2026-12-07T16:01"))
same("said before it and at it, once each", asked, ["mathe at 16:00", "Time for mathe"])
P.start(sid, "2026-12-07", now=at("2026-12-07T16:02"))
same("runs", (ran[-1], P.bar(at("2026-12-07T16:12"))["text"]), (("focus", "45"), "● mathe 35m"))
P.tick(at("2026-12-07T16:48"))
same("ends by itself", (P.read()["run"], P.occurrences(P.read(), mon)[0]["state"], asked[-1]), (None, "done", "mathe done"))
with P.change() as d:
    P.remind(d, "2026-12-07", "17:00", "tea")
    P.remind(d, "2026-12-07", "17:00", "water", "daily")
asked.clear()
P.tick(at("2026-12-07T17:01"), held=True)
same("held back in a meeting", asked, [])
P.tick(at("2026-12-07T17:05"))
P.tick(at("2026-12-07T17:06"))
same("reminders come once, a one-off then goes", (asked, [r["text"] for r in P.read()["reminders"]]), (["Reminder", "Reminder"], ["water"]))
with P.change() as d:
    P.habit(d, "read")
    h = d["habits"][0]["id"]
    for day in ("2026-12-05", "2026-12-06"):
        P.tick_habit(d, h, day, True)
same("a streak lasts through an open day", P.habits(P.read(), mon)[0]["streak"], 2)
w = P.week(P.read(), mon, mon)["subjects"][0]
same("week", (w["subject"], w["planned"], w["done"]), ("mathe", 45, 45))
pauses = P.Screen()
same("break nudge", [pauses.add(True, 1500), pauses.add(False, 200), pauses.add(True, 1500), pauses.add(True, 1500)], [False, False, False, True])

print("all fine" if not fails else f"{fails} failed")
sys.exit(bool(fails))
