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
import school  # noqa: E402
import wind as W  # noqa: E402

school.CACHE = f"{T}/untis.json"  # none yet: the weekday decides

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
same("rule: the domain counts too", H.classify("zen-beta", "Some talk — Zen Browser", "", rs, "youtube.com"), ("distraction", "youtube"))
same("rule: x.com", H.classify("zen-beta", "Home — Zen Browser", "", rs, "x.com"), ("distraction", "x.com"))
same("rule: other web by its domain", H.classify("zen-beta", "Weather — Zen Browser", "", rs, "wetter.at"), ("other", "wetter.at"))
same("rule: an unknown page stays web", H.classify("zen-beta", "Weather — Zen Browser", "", rs, "other pages"), ("other", "web"))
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


asked = []
W.hub, W.notify, W.ask = fake_hub, lambda *a: said.append(a[0]), lambda title, body, acts, *cmd: asked.append((title, cmd))
same("Monday", W.night(at("2026-12-07T23:00")), (at("2026-12-07T22:30"), at("2026-12-08T05:00")))
same("Friday is free", W.night(at("2026-12-12T01:00"))[0], at("2026-12-11T23:30"))
W.set_times("22:00", "00:30")
same("after midnight", W.night(at("2026-12-11T20:00"))[0], at("2026-12-12T00:30"))
with open(school.CACHE, "w") as f:  # Friday 11th has lessons, Monday 14th none (a holiday), Tuesday 15th has
    json.dump({"from": "2026-12-07", "to": "2026-12-20", "periods": [{"date": "2026-12-11", "start": "08:00", "state": ""},
               {"date": "2026-12-15", "start": "08:00", "state": ""}, {"date": "2026-12-16", "start": "08:00", "state": "cancelled"}]}, f)
same("lessons tomorrow: school night", W.night(at("2026-12-10T20:00"))[0], at("2026-12-10T22:00"))
same("no lessons tomorrow: a free night", W.night(at("2026-12-13T20:00"))[0], at("2026-12-14T00:30"))
same("Monday night before lessons", W.night(at("2026-12-14T20:00"))[0], at("2026-12-14T22:00"))
same("only cancelled ones: free", W.night(at("2026-12-15T20:00"))[0], at("2026-12-16T00:30"))
same("past the cache: the weekday", W.night(at("2026-12-21T20:00"))[0], at("2026-12-21T22:00"))
os.remove(school.CACHE)
for bad in ("12:00", "25:00", "x"):
    try:
        W.set_times(bad)
        same(f"time {bad} refused", False, True)
    except ValueError:
        same(f"time {bad} refused", True, True)
same("before it: nothing", (W.tick(at("2026-12-07T21:50")), asked, light[0], said), (False, [], "auto", []))
same("at its time it only asks", (W.tick(at("2026-12-07T22:00")), asked, light[0]), (False, [("Wind down now?", ("wind",))], "auto"))
W.tick(at("2026-12-07T22:01"))
same("asked once a night", len(asked), 1)
asked.clear()
same("away or in a mode: no question", (W.tick(at("2026-12-08T22:05"), can_ask=False), asked), (False, []))
W.begin(at("2026-12-07T22:02"))
same("wind down: warm", (W.tick(at("2026-12-07T22:03")), light[0]), (True, "on"))
light[0] = "off"
W.tick(at("2026-12-07T23:01"))
same("a night light switched off stays off", light[0], "off")
W.tick(at("2026-12-07T23:02"), fresh=True)
same("a new login is warm again", light[0], "on")
same("over in the morning, as the login had it", (W.tick(at("2026-12-08T05:00")), light[0]), (False, "auto"))
same("never blocks sites", hasattr(W, "block"), False)
asked.clear()
with W.state() as d:
    d["later"], d["asked"] = at("2026-12-08T22:30").timestamp(), ""
same("later: quiet until then", (W.tick(at("2026-12-08T22:10")), asked), (False, []))
same("and asks again", (W.tick(at("2026-12-08T22:31")), len(asked)), (False, 1))
W.begin(at("2026-12-08T22:32"))
with open(f"{T}/config/pal/look", "w") as f:
    f.write("wind=off\n")
same("look wind off: no question", (W.tick(at("2026-12-09T22:40")), len(asked)), (False, 1))
W.stop()
same("stop ends it", W.tick(at("2026-12-08T22:45")), False)

# today's things: no limit
D.refresh = lambda: None
D.save_morning({"picks": [{"text": "Psychologie: W1 due:friday +x"}, {"text": "run 5 km"}, {"text": ""}, {"text": "call"}, {"text": "a fourth"}]})
p = D.picks()
same("all of them, the text as typed", [x["text"] for x in p], ["Psychologie: W1 due:friday +x", "run 5 km", "call", "a fourth"])
D.save_morning({"picks": [p[0] | {"text": "Psychologie W1"}, {"text": "run 5 km"}]})
q = D.picks()
same("changed, not doubled", [x["text"] for x in q], ["Psychologie W1", "run 5 km"])
same("the ones taken off stay tasks", sorted(t["description"] for t in D.tasks("status:pending", "-next")), ["a fourth", "call"])
with open(D.INBOX, "w") as f:
    f.write("- 2026-12-06 10:00 buy ink\n- 2026-12-06 11:00 an idea: tax\n- 2026-12-06 12:00 old\n- keep me\n")
D.save_evening({"picks": {q[0]["uuid"]: "done"}, "line": "good  day", "inbox": {
    "- 2026-12-06 10:00 buy ink": "task", "- 2026-12-06 11:00 an idea: tax": "note", "- 2026-12-06 12:00 old": "delete"}})
same("inbox", D.inbox(), ["- keep me"])
same("tasks after", sorted(t["description"] for t in D.tasks("status:pending")), ["a fourth", "buy ink", "call", "run 5 km"])
dues = {t["description"]: D.local_day(t.get("due", "")) for t in D.tasks("status:pending")}
day0 = H.day_of()
same("every task has a deadline", sorted(k for k, v in dues.items() if not v), [])
same("a carried pick: tomorrow; an inbox line: in a week", (dues["run 5 km"], dues["buy ink"]),
     (f"{day0 + dt.timedelta(days=1):%Y%m%d}", f"{day0 + dt.timedelta(days=7):%Y%m%d}"))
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
def quick(text, key=None):
    kind, f = P.parse(text, now)
    return f if key is None else f[key] if isinstance(key, str) else tuple(f[k] for k in key)


same("quick: remind 5h is in five hours", quick("remind 5h tea", ("date", "time", "text")), ("2026-12-07", "20:00", "tea"))
same("quick: remind 1h30", quick("remind 1h30 tea", "time"), "16:30")
same("quick: a session of 5h", quick("mathe 16:00 5h", ("start", "minutes", "topic")), ("16:00", 300, ""))
same("quick: 1h30 is a length, 17h30 a time", quick("mathe 17h30 1h30", ("start", "minutes")), ("17:30", 90))
same("quick: so stays in the text", quick("englisch 17:30 so wie immer", ("date", "topic")), ("2026-12-07", "so wie immer"))
same("quick: do and mi too", quick("mathe 16:00 do mi kapitel", ("date", "topic")), ("2026-12-07", "do mi kapitel"))
same("quick: a short day right before the time", quick("englisch so 17:30 wie immer", ("date", "topic")), ("2026-12-13", "wie immer"))
same("quick: a short day first", quick("fr mathe 16:00", ("date", "subject")), ("2026-12-11", "mathe"))
same("quick: a short day last", quick("mathe 16:00 fr", "date"), "2026-12-11")
same("quick: a number away from the time is text", quick("mathe 16:00 kapitel 3", ("minutes", "topic")), (45, "kapitel 3"))
same("quick: a number beside the time is minutes", quick("mathe 30 16:00 kapitel 12", ("minutes", "topic")), (30, "kapitel 12"))
same("quick: an exercise is no date", quick("mathe 16:00 2.18 2.19", ("date", "topic")), ("2026-12-07", "2.18 2.19"))
same("quick: a reminder's text keeps its days", quick("remind 18:00 do homework so", ("date", "text")), ("2026-12-07", "do homework so"))
same("quick: a reminder on a day", quick("remind fri 17:30 leave", ("date", "time", "text")), ("2026-12-11", "17:30", "leave"))
same("quick: daily", quick("remind 07:00 daily vitamins", ("date", "repeat", "text")), ("2026-12-08", "daily", "vitamins"))
same("quick: said in words", P.day_word(dt.date(2026, 12, 11), mon), "on Friday")
same("quick: far away", P.day_word(dt.date(2026, 12, 18), mon), "on Friday, 18 December")
same("task: the deadline is the last word", quick("t buy paper friday"), {"text": "buy paper", "due": "2026-12-11"})
same("task: bis and a date", quick("t Mathe HÜ bis 20.12."), {"text": "Mathe HÜ", "due": "2026-12-20"})
same("task: due:", quick("task call grandma due:morgen"), {"text": "call grandma", "due": "2026-12-08"})
same("task: a day inside the text stays text", quick("t read 2.18 for mathe tomorrow")["text"], "read 2.18 for mathe")
for bad in ("t buy paper", "t friday", "t"):
    try:
        P.parse(bad, now)
        same(f"task: '{bad}' refused", False, True)
    except ValueError:
        same(f"task: '{bad}' refused", True, True)
for bad in ("mathe", "mathe 03:00", "", "mathe 5h 16:00 17:00"):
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
# changing a series: the weeks before stay as they were
with P.change() as d:
    w = P.add(d, "2026-12-01", "16:00", 30, "physik", repeat="weekly")
    P.rate(d, w, "2026-12-01", "good")
    P.mark(d, w, "2026-12-22", state="skipped")
    P.edit(d, w, "2026-12-08", "2026-12-08", "16:00", 90, "physik", repeat="weekly")
d = P.read()


def mins_on(day):
    return [(o["min"], o["state"]) for o in P.occurrences(d, dt.date.fromisoformat(day)) if o["subject"] == "physik"]


same("from here on: the week before keeps 30 min", [mins_on(x) for x in ("2026-12-01", "2026-12-08", "2026-12-15", "2026-12-22")],
     [[(30, "done")], [(90, "todo")], [(90, "todo")], [(90, "skipped")]])
with P.change() as d:
    w2 = next(s["id"] for s in d["sessions"] if s["subject"] == "physik" and s["date"] == "2026-12-08")
    P.edit(d, w2, "2026-12-15", "2026-12-16", "17:00", 90, "physik", repeat="weekly", only=True)
d = P.read()
same("only this one", [mins_on(x) for x in ("2026-12-15", "2026-12-16", "2026-12-23", "2026-12-22")], [[], [(90, "todo")], [], [(90, "skipped")]])
with P.change() as d:
    P.edit(d, w2, "2026-12-29", "2026-12-29", "16:00", 90, "physik", repeat="")
d = P.read()
same("unticked weekly: the series ends there", [mins_on(x) for x in ("2026-12-22", "2026-12-29", "2027-01-05")], [[(90, "skipped")], [(90, "todo")], []])
with P.change() as d:
    one = P.add(d, "2026-12-09", "10:00", 45, "chemie")
    P.rate(d, one, "2026-12-09", "ok")
    same("a once one keeps its id when moved", P.edit(d, one, "2026-12-09", "2026-12-10", "11:00", 45, "chemie"), one)
d = P.read()
same("and its state", [(o["start"], o["state"], o["rating"]) for o in P.occurrences(d, dt.date(2026, 12, 10)) if o["subject"] == "chemie"], [("11:00", "done", "ok")])
with P.change() as d:
    P.reopen(d, one, "2026-12-10")
    P.rate(d, one, "2026-12-10", P.NOT_SAID)
same("done, not said how", [(o["state"], o["rating"]) for o in P.occurrences(P.read(), dt.date(2026, 12, 10)) if o["subject"] == "chemie"], [("done", "-")])
with P.change() as d:
    P.reopen(d, one, "2026-12-10")
same("reopened", [(o["state"], o["rating"]) for o in P.occurrences(P.read(), dt.date(2026, 12, 10)) if o["subject"] == "chemie"], [("todo", "")])
same("week counts no '-'", P.week(P.read(), dt.date(2026, 12, 10), mon)["subjects"][0]["subject"] != "", True)
with P.change() as d:
    d["sessions"] = [s for s in d["sessions"] if s["subject"] not in ("physik", "chemie")]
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
for change in (lambda d: P.edit(d, sid, "2026-12-07", "2026-12-07", "16:30", 45, "mathe", repeat="weekly"),
               lambda d: P.remove(d, sid, "2026-12-07"), lambda d: P.remove(d, sid)):
    try:
        with P.change() as d:
            change(d)
        same("the running one is not changed", True, False)
    except ValueError as e:
        same("the running one is not changed", str(e), "mathe is running: stop it first")
with P.change() as d:
    P.remove(d, sid, "2026-12-14")  # another week's is fine
same("runs", (ran[-1], P.bar(at("2026-12-07T16:12"))["text"]), (("focus", "45"), "● mathe 35m"))
P.tick(at("2026-12-07T16:48"))
same("ends by itself", (P.read()["run"], P.occurrences(P.read(), mon)[0]["state"], asked[-1]), (None, "done", "mathe done"))
with P.change() as d:  # a run whose session is gone (as old versions left it) must not jam the rest
    d["run"] = {"id": 999, "date": "2026-12-07", "subject": "ghost", "started": at("2026-12-07T16:50").timestamp(), "end": at("2026-12-07T16:55").timestamp()}
P.tick(at("2026-12-07T16:56"))
same("a ghost run ends", (P.read()["run"], asked[-1]), (None, "ghost done"))
with P.change() as d:
    d["run"] = {"id": 999, "date": "2026-12-07", "subject": "ghost", "started": at("2026-12-07T16:00").timestamp(), "end": at("2026-12-07T18:55").timestamp()}
P.stop(at("2026-12-07T16:57"))
same("and stops", P.read()["run"], None)
late = P.start(None, None, "", 25, now=at("2026-12-08T02:30"))
same("after midnight: the night of the day before", [(o["start"], o["state"]) for o in P.occurrences(P.read(), mon) if o["subject"] == "focus"], [("02:30", "running")])
same("and it comes last", P.occurrences(P.read(), mon)[-1]["subject"], "focus")
P.stop(at("2026-12-08T02:31"))
same("the day's minute after midnight", (P.mins("02:30"), P.minute(at("2026-12-08T02:30"))), (1590, 1590))
with P.change() as d:
    P.remind(d, "2026-12-07", "17:00", "tea")
    P.remind(d, "2026-12-07", "17:00", "water", "daily")
asked.clear()
P.tick(at("2026-12-07T17:01"), held=True)
same("held back in a meeting", asked, [])
P.tick(at("2026-12-07T17:05"))
P.tick(at("2026-12-07T17:06"))
same("reminders come once, a one-off then goes", (asked, [r["text"] for r in P.read()["reminders"]]), (["Reminder", "Reminder"], ["water"]))
water = P.read()["reminders"][0]["id"]
with P.change() as d:
    P.unremind(d, water, "2026-12-08")
d = P.read()
same("a daily one: only that day goes", [P.reminds_on(d["reminders"][0], dt.date(2026, 12, n)) for n in (7, 8, 9)], [True, False, True])
with P.change() as d:
    P.edit_reminder(d, water, "2026-12-07", "18:30", "more water", at("2026-12-07T18:00"))
asked.clear()
P.tick(at("2026-12-07T18:31"))
same("a changed hour comes again that day", (asked, P.read()["reminders"][0]["text"]), (["Reminder"], "more water"))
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

# one khal for a week: days by their headings, all-day ones without a time
W.run = lambda *a: (True, "07.12.2026\n||07.12.2026|07.12.2026| Holiday\n14:00|15:00|07.12.2026|07.12.2026|Physio\n14:00|15:00|07.12.2026|07.12.2026|Physio\n"
                        "a second line of it\n09.12.2026\n19:00|03:00|09.12.2026|10.12.2026|Late | one\n"
                        "10.12.2026\n19:00|03:00|09.12.2026|10.12.2026|Late | one\n10:00|15:00|10.12.2026|12.12.2026|Trip\n"
                        "11.12.2026\n10:00|15:00|10.12.2026|12.12.2026|Trip\n12.12.2026\n10:00|15:00|10.12.2026|12.12.2026|Trip\n"
                        "02:00|03:00|12.12.2026|12.12.2026|Bar\n20:00|00:00|12.12.2026|13.12.2026|Film\n13.12.2026\n20:00|00:00|12.12.2026|13.12.2026|Film\n")
ev = P.events(mon, mon + dt.timedelta(days=6))
same("events of a week", (len(ev), ev["2026-12-07"], ev["2026-12-08"], ev["2026-12-09"][0]["title"]),
     (7, [{"start": "", "end": "", "title": " Holiday"}, {"start": "14:00", "end": "15:00", "title": "Physio"}], [], "Late | one"))

rows = {k[-2:]: [(e["start"], e["end"], e["title"]) for e in v] for k, v in ev.items()}
same("over midnight: only with its evening", (rows["09"], rows["13"]), ([("19:00", "03:00", "Late | one")], []))
same("over days: from, all day, until", (rows["10"], rows["11"], rows["12"]),
     ([("10:00", "05:00", "Trip")], [("", "", "Trip"), ("02:00", "03:00", "Bar")], [("05:00", "15:00", "Trip"), ("20:00", "00:00", "Film")]))
same("free around them", [P.free({"sessions": [], "run": None}, dt.date(2026, 12, n), at("2026-12-07T08:00"), [], ev[f"2026-12-{n:02d}"]) for n in (10, 12)],
     [[], [(900, 1200)]])
same("a gap ends with the day", P.gaps([(1300, 1400)], 1280, 1290), [])

# taking back
with P.change() as d:
    keep = json.dumps(d["sessions"], sort_keys=True)
D.save_plan({"op": "add", "rows": [{"date": "2026-12-20", "start": "10:00", "min": 30, "subject": "undo"}]})
same("taken back", (D.save_plan({"op": "undo"}), json.dumps(P.read()["sessions"], sort_keys=True) == keep), ("taken back: added", True))
for name, when_ in (("once only", None), ("not much later", dt.datetime.now() + dt.timedelta(hours=1))):
    if when_:
        D.save_plan({"op": "add", "rows": [{"date": "2026-12-20", "start": "10:00", "min": 30, "subject": "undo"}]})
    try:
        P.take_back(when_)
        same(f"taken back {name}", False, True)
    except ValueError as e:
        same(f"taken back {name}", str(e), "nothing to take back")
P.take_back()

# reminders: one that is over is no reminder, and 00:10 is late at night
for bad in ("remind today 09:00 x", "remind 2026-12-01 09:00 x", "remind 99999999999h x"):
    try:
        P.parse(bad, now)
        same(f"'{bad}' refused", False, True)
    except ValueError:
        same(f"'{bad}' refused", True, True)
night = P.parse("remind 20m daily pills", at("2026-12-07T23:50"))[1]
same("daily after midnight", (night["date"], night["time"]), ("2026-12-07", "00:10"))
with P.change() as d:
    d["reminders"] = []
    P.remind(d, **night)
asked.clear()
P.tick(at("2026-12-08T00:05"))
P.tick(at("2026-12-08T00:11"))
P.tick(at("2026-12-08T05:01"))
same("comes at 00:10, not at 05:00", asked, ["Reminder"])
with P.change() as d:
    d["reminders"] = []
same("one odd tab does not hide the others", S.tabs_of({"windows": [{"tabs": [{"entries": [{"title": t, "url": u}]} for t, u in (("a", "https://a.com"), ("b", "http://[x"))]}]}),
     {"a": "a.com", "b": "other pages"})
busy_day = {"lessons": [], "sessions": [], "events": [{"start": "14:00", "end": "15:30", "title": "Physio"}, {"start": "", "end": "", "title": "Holiday"}]}
same("an appointment is what is on", [D.card(at(f"2026-12-07T{t}"), busy_day, None, 0)["title"] for t in ("13:00", "14:30", "16:00")],
     ["Free until 14:00", "Physio", "Nothing planned from here on"])

# fit: the first free time before the date, after school; none when the days are full
fit_day = dt.date(2026, 12, 9)  # a Wednesday, nothing in the cache
got = P.fit(fit_day, 30, "mathe", "Hausübung", now=at("2026-12-07T09:00"), calendar={})
same("fit: Monday 10:00", got, (dt.date(2026, 12, 7), "10:00"))
got = P.fit(fit_day, 30, "mathe", "", now=at("2026-12-07T09:00"), calendar={})
same("fit: the next one after it and its pause", got[1] > "10:30", True)
full = {f"2026-12-{d:02d}": [{"start": "05:00", "end": "23:59", "title": "busy"}] for d in (7, 8, 9)}
same("fit: no room", P.fit(fit_day, 30, "mathe", "", now=at("2026-12-07T09:00"), calendar=full), None)

# after school: the lessons to write about, half an hour after the last one, described ones first, one per subject
import school as SC  # noqa: E402
lessons = [{"id": 1, "date": "2026-12-07", "name": "M", "long": "Mathematik", "start": "08:00", "end": "08:50", "state": ""},
           {"id": 2, "date": "2026-12-07", "name": "D", "long": "Deutsch", "start": "09:00", "end": "09:50", "state": ""},
           {"id": 3, "date": "2026-12-07", "name": "M", "long": "Mathematik", "start": "12:00", "end": "12:50", "state": ""},
           {"id": 4, "date": "2026-12-07", "name": "E", "long": "Englisch", "start": "13:00", "end": "13:50", "state": "cancelled"}]
same("notes: not during school", SC.after(lessons, {}, at("2026-12-07T13:00")), [])
same("notes: after it, described first", SC.after(lessons, {"3": "Integrale"}, at("2026-12-07T13:30")),
     [("3", "Mathematik", "Integrale"), ("2", "Deutsch", "")])
same("notes: not late at night", SC.after(lessons, {}, at("2026-12-07T21:30")), [])

# the commands
import contextlib  # noqa: E402
import io  # noqa: E402

popen, subprocess.Popen = subprocess.Popen, lambda *a, **k: None  # the study window it opens
D.session_cmd(["start", "mathe", "25"])
subprocess.Popen = popen
same("session start mathe 25", (P.read()["run"]["subject"], int(P.read()["run"]["end"] - P.read()["run"]["started"]) // 60), ("mathe", 25))
D.session_cmd(["stop"])
D.save_plan({"op": "habit", "name": "x"})
said = D.save_plan({"op": "quick", "text": "englisch fri 17:00 weekly"})
same("a quick line says what it became", said.split(" from ")[0], "englisch every Friday")

# the watcher: a slow sway and a dead swayidle are no reason to stop; sway gone is
os.makedirs(f"{T}/bin")
with open(f"{T}/bin/swayidle", "w") as f:
    f.write(f"#!/bin/sh\necho x >>{T}/idle\n")
os.chmod(f"{T}/bin/swayidle", 0o755)
os.environ["PATH"] = f"{T}/bin:" + os.environ["PATH"]
os.environ["SWAYSOCK"] = f"{T}/sway.sock"
open(os.environ["SWAYSOCK"], "w").close()
rounds = []


def windows():
    rounds.append(1)
    if len(rounds) in (2, 3):
        raise TimeoutError("timed out")
    if len(rounds) >= 6:
        os.path.exists(os.environ["SWAYSOCK"]) and os.remove(os.environ["SWAYSOCK"])
        raise FileNotFoundError("gone")
    return {}, set()


D.EVERY, D.H.windows, D.locked = 0.05, windows, lambda: False
with contextlib.redirect_stderr(io.StringIO()):
    D.watch()
with open(f"{T}/idle") as f:
    idles = len(f.read().split())
same("watcher: went on after a slow sway, ended when it was gone", len(rounds), 5 + D.GONE)
same("watcher: swayidle started again", idles > 1, True)
r = subprocess.run([sys.executable, os.path.join(H.HUB, "config/day/day.py"), "watch", "running"], capture_output=True, text=True)
same("watch running: not now", (r.returncode, r.stdout), (1, ""))

print("all fine" if not fails else f"{fails} failed")
sys.exit(bool(fails))
