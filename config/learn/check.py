"""learn selftest: what would silently damage the study history if it broke (card parsing and ids,
the replay of the review logs, merging devices, taking a grade back), and the cases that broke once,
in a folder of its own: its own home, and a claude, khal and editor that only pretend (nothing leaves the machine)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile

tmp = tempfile.TemporaryDirectory()
home = tempfile.TemporaryDirectory()
fake = os.path.join(home.name, "bin")
os.makedirs(fake)
STUBS = {  # FAKE_OUT: what claude answers, FAKE_CODE: how it ends; KHAL_OUT: what khal lists; EDIT_TEXT: what you "type"
    "claude": 'printf "%s\\n" "$@" >"$HOME/prompt"; cat "$FAKE_OUT" 2>/dev/null; exit "${FAKE_CODE:-0}"',
    "khal": 'case "$1" in list) cat "$KHAL_OUT" 2>/dev/null;; printcalendars) echo home;; esac',
    "edit": 'cat "$EDIT_TEXT" >>"$1"',
    "pkill": "exit 0", "notify-send": "exit 0", "look": "exit 1", "focus": "exit 0", "xdg-open": "exit 0",
}
for name, body in STUBS.items():
    with open(os.path.join(fake, name), "w") as f:
        f.write(f"#!/bin/sh\n{body}\n")
    os.chmod(os.path.join(fake, name), 0o755)
os.environ.update(LEARN_DIR=tmp.name, LEARN_DEVICE="a", HOME=home.name, XDG_RUNTIME_DIR=home.name, EDITOR="edit",
                  PATH=fake + os.pathsep + os.environ.get("PATH", ""), FAKE_OUT=os.path.join(home.name, "answer"),
                  KHAL_OUT=os.path.join(home.name, "khal"), EDIT_TEXT=os.path.join(home.name, "typed"))
os.environ.pop("LEARN_MODEL", None)
HERE = os.path.dirname(os.path.realpath(__file__))

import learn as L  # noqa: E402

fails = 0


def same(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"ok    {name}" if ok else f"FAIL  {name}: {got!r}, not {want!r}")


os.makedirs(f"{tmp.name}/mathe")
path = f"{tmp.name}/mathe/vektoren.md"
with open(path, "w", encoding="utf-8") as f:
    f.write("""# Vektoren
## Grundlagen
- Betrag :: Länge des Vektors
- Hund ::: dog
- Warum? ::? darum
- 2+2 ::= 4
Die {{Summe}} und das {{Produkt}}.
Q: erste Zeile
zweite
A: Antwort

```
nicht :: eine Karte
```
""")
cards = L.parse_file(path, "mathe", "vektoren")
same("kinds", [c["kind"] for c in cards], ["basic", "basic", "basic", "explain", "typed", "cloze", "cloze", "basic"])
same("both directions", (cards[2]["front"], cards[2]["back"]), ("dog", "Hund"))
same("cloze blanks one gap", (cards[5]["front"], cards[5]["back"]), ("Die […] und das Produkt.", "Summe"))
same("question over lines", (cards[7]["front"], cards[7]["back"]), ("erste Zeile\nzweite", "Antwort"))
same("the section", cards[0]["section"], "Grundlagen")
# the id is what ties a card to its history: it must never change for the same card
same("id is stable", cards[0]["id"], "".join(__import__("hashlib").sha1("mathe/vektoren|basic|Betrag".encode()).hexdigest()[:12]))
same("ids differ", len({c["id"] for c in cards}), len(cards))

cid, t = cards[0]["id"], 1_800_000_000
L.log("reviews", {"id": cid, "g": 3}, t)
L.DEVICE = "b"
L.log("reviews", {"id": cid, "g": 3}, t + 5 * L.DAY)
L.log("reviews", {"id": cid, "g": 1}, t + 30 * L.DAY)
st = L.states()[cid]
same("both devices count", (st["reps"], st["lapses"]), (3, 1))
same("forgotten: back in five minutes", st["due"], t + 30 * L.DAY + 300)
# merging is copying files: the order they are read in must not matter
shutil.copy(f"{L.LOG}/reviews-a.jsonl", f"{L.LOG}/reviews-z.jsonl.part")
os.rename(f"{L.LOG}/reviews-a.jsonl", f"{L.LOG}/reviews-c.jsonl")
same("any file order", L.states()[cid], st)
os.rename(f"{L.LOG}/reviews-c.jsonl", f"{L.LOG}/reviews-a.jsonl")
with open(f"{L.LOG}/reviews-a.jsonl", "a") as f:
    f.write('{"t": 18000')  # a copy that was cut off
same("a broken line is skipped", L.states()[cid], st)
same("taken back", L.unrate(cid), True)
after = L.states()[cid]
same("it counts no more", (after["reps"], after["lapses"]), (2, 0))
same("the log is only added to", sum(1 for _ in open(f"{L.LOG}/reviews-b.jsonl")), 3)
good = L.step(None, 3, t, 0.9)
same("easier waits longer", L.step(good, 4, good["due"], 0.9)["due"] > L.step(good, 2, good["due"], 0.9)["due"], True)



def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def learn(*args, stdin="", answer=None, code=0, typed=None):
    """bin/learn in a process of its own: (exit code, stdout, stderr). answer: what the pretend claude says."""
    put(os.environ["FAKE_OUT"], answer if answer is not None else "")
    if typed is not None:
        put(os.environ["EDIT_TEXT"], typed)
    p = subprocess.run([sys.executable, "-B", os.path.join(HERE, "cli.py"), *args], input=stdin, capture_output=True, text=True,
                       env={**os.environ, "FAKE_CODE": str(code)})
    return p.returncode, p.stdout, p.stderr


put(f"{tmp.name}/learn.conf", "ai = claude\n")  # never the free models

import planner  # noqa: E402

L.DEVICE = "a"

# L4: one homework ticked by its id, not by its characters; the junk an old version wrote is dropped
planner.tick("12345", True)
same("a homework id is one id", sorted(planner.load()["homework"]), ["12345"])
put(f"{tmp.name}/planner.json", json.dumps({"homework": {"1": "x", "2": "x", "12345": "2026-12-08"}}))
same("one-character keys are dropped", sorted(planner.load()["homework"]), ["12345"])
put(L.plan_path(), json.dumps([{"kind": "homework", "subject": "mathe", "topic": "", "min": 20, "hw": "67890", "why": "x", "n": 1, "state": "todo"}]))
learn("plan", "done", "1")
same("done in the plan ticks the homework", "67890" in planner.load()["homework"], True)

# L5: a score Claude wrote as text is a number in the log, and an old line with one breaks nothing
same("scores as text", [L.score(x) for x in ("85", "85 %", "70/100", "7,5", 120, "viel", True, None)], [85, 85, 70, 8, 100, None, None, None])
with open(f"{L.LOG}/events-old.jsonl", "w") as f:
    f.write(json.dumps({"t": L.NOW - 100, "kind": "blurt", "subject": "mathe", "topic": "vektoren", "score": "85"}) + "\n")
learn("blurt", "mathe/vektoren", "--text-file=" + path, answer='{"score": "90", "feedback": "gut"}')
code, out, err = learn("json", "dashboard")
same("a text score breaks nothing", (code, err), (0, ""))
same("and counts as a number", L.read_log("events")[-1]["score"], 90)
os.unlink(f"{L.LOG}/events-old.jsonl")

# L18: an error of claude (not logged in, a limit) is no answer: nothing is logged, the window gets exit 1
n = len(L.read_log("events"))
code, out, err = learn("chat", "mathe/vektoren", stdin="Was ist ein Vektor?",
                       answer='{"type": "result", "subtype": "success", "is_error": true, "result": "Not logged in", "session_id": "x"}')
same("a claude error is no tutor answer", (code, out, "Not logged in" in err, len(L.read_log("events"))), (1, "", True, n))
code, out, err = learn("chat", "mathe/vektoren", stdin="Was ist ein Vektor?", answer='{"type": "result", "subtype": "success", "result": "Eine Pfeilklasse.", "session_id": "s1"}')
same("a real answer is one", (code, json.loads(out)["reply"], len(L.read_log("events"))), (0, "Eine Pfeilklasse.", n + 1))

# L16, L17: an essay typed in the editor survives a failing claude, and its task reaches claude
essay = "%% task: Leserbrief zum Handyverbot\n" + "Ein Handyverbot an Schulen ist sinnvoll, weil wir uns besser konzentrieren. " * 6
code, out, err = learn("essay", "deutsch", typed=essay, code=1)
kept = os.listdir(f"{home.name}/.cache/learn/unsent")
same("a failed essay is kept", (code, len(kept), "learn essay deutsch" in err), (1, 1, True))
code, out, err = learn("essay", "deutsch", f"{home.name}/.cache/learn/unsent/{kept[0]}", answer='{"grade": "2", "score": 80}')
same("its task goes to claude", "Task: Leserbrief zum Handyverbot" in open(f"{home.name}/prompt").read(), True)
same("and once stored, the copy goes", (code, os.listdir(f"{home.name}/.cache/learn/unsent")), (0, []))

# L6-L9, L29: how a line is read
def one(line):
    return [(c["kind"], c["front"], c["back"]) for c in L.parse_lines([line], "geschichte", "t", "/x/t.md")]


same("a number is part of the front", one("1. Weltkrieg :: 1914–1918") + one("2. Weltkrieg :: 1939–1945"),
     [("basic", "1. Weltkrieg", "1914–1918"), ("basic", "2. Weltkrieg", "1939–1945")])
same("a list mark is not", one("- Betrag :: Länge"), [("basic", "Betrag", "Länge")])
same("a minus stays", L.clean_card("-5 °C in Kelvin :: 268,15 K"), "-5 °C in Kelvin :: 268,15 K")
same("bold stays", L.clean_card("- **Photosynthese** :: Licht zu Zucker"), "**Photosynthese** :: Licht zu Zucker")
same("a gap with braces in it", one("Die Ableitung ist {{$e^{x^{2}}$}} hier"), [("cloze", "Die Ableitung ist […] hier", "$e^{x^{2}}$")])
same("LaTeX braces are no gap", one("$\\frac{{1}}{2}$ ist ein Bruch"), [])
same("a gap in a formula", one("$E = {{mc^2}}$"), [("cloze", "$E = […]$", "$mc^2$")])
same("a gap and Anki's numbers", one("{{c1::Wien}} ist die Hauptstadt"), [("cloze", "[…] ist die Hauptstadt", "Wien")])
same("an image with a space in its name", one("[[occlude images/mein bild.png 0.1 0.2 0.3 0.4]] :: Herz")[0][:2],
     ("image", "images/mein bild.png#0.1,0.2,0.3,0.4"))
same("#include is a card, # Title a heading", one("#include <x> :: bindet ein") + one("# Titel"), [("basic", "#include <x>", "bindet ein")])
qa = [(c["front"], c["back"], c["line"]) for c in L.parse_lines(["Q: eins", "A: 1", "Q: zwei", "A: 2"], "s", "t")]
same("Q:/A: without a blank line", qa, [("eins", "1", 1), ("zwei", "2", 3)])
put(f"{tmp.name}/latein/wörter.md", "- anfangen ::: begin\n")
same("a card you have is said", L.fresh("latein", "wörter", ["anfangen ::: begin", "anfangen ::: start", "gehen :: ire", "gehen :: ire"]),
     (["anfangen ::: start", "gehen :: ire"], ["anfangen ::: begin", "gehen :: ire"]))
# S5: keeping drafts skips the cards you have; the drafts show them
put(f"{home.name}/.cache/learn/drafts.json", json.dumps([{"subject": "latein", "topic": "wörter", "heading": "x", "cards": ["anfangen ::: begin", "laufen :: currere"]}]))
code, out, err = learn("json", "drafts")
same("drafts know what you have", [c["have"] for c in json.loads(out)[0]["cards"]], [True, False])
code, out, err = learn("practice", "keep", stdin=json.dumps({"subject": "latein", "topic": "wörter", "cards": ["anfangen ::: begin", "laufen :: currere"]}))
same("keep skips them", {k: v for k, v in json.loads(out).items() if k != "file"}, {"n": 1, "skipped": 1})
put(f"{tmp.name}/learn.conf", "ai = claude\nnew = viele\n")
code, out, err = learn("due")
same("a setting that is no number", (code, "new = viele" in err), (0, True))
put(f"{tmp.name}/learn.conf", "ai = claude\n")

# L12: FSRS-5 with its damping: a card forgotten twice gets back to long intervals
st, ivl = None, []
for g in (3, 3, 1, 3, 3, 1, 3, 3, 3, 3, 3):
    t = st["due"] if st else 0
    st = L.step(st, g, t, 0.9, L.W_DEFAULT)
    ivl.append(round((st["due"] - t) / L.DAY))
same("FSRS-5 intervals", (ivl, round(st["d"], 1)), ([3, 11, 0, 3, 9, 0, 3, 7, 16, 35, 73], 7.7))

# L10, L11: due on its whole day; graded "again" at the end, it comes back
put(f"{tmp.name}/mathe/fällig.md", "- eins :: 1\n- zwei :: 2\n")
one_, two_ = (c["id"] for c in L.parse_file(f"{tmp.name}/mathe/fällig.md", "mathe", "fällig"))
late = {"g": 3, "due": L.day_start() + L.DAY - 3600}  # due at 3 at night, at the end of this day
same("due the whole day it falls on", (L.is_due(late), L.is_due({**late, "due": L.day_start() + L.DAY + 60})), (True, False))
same("again: when its minutes are up", L.is_due({"g": 1, "due": L.NOW + 60}), False)
L.log("reviews", {"id": two_, "g": 1}, L.NOW - 60)
code, out, err = learn("json", "next", "mathe/fällig")
left = json.loads(out)
same("an 'again' comes back at the end", (left["card"]["id"] if left["card"] else None, left["left"] >= 1), (one_, True))
L.log("reviews", {"id": one_, "g": 3}, L.NOW)
code, out, err = learn("json", "next", "mathe/fällig")
same("and is shown when nothing else is left", (json.loads(out)["card"] or {}).get("id"), two_)

# L26: vectors, matrices, cases and roots in plain text
same("a vector", L.pretty(r"$\begin{pmatrix}1\\2\end{pmatrix}$"), "(1 | 2)")
same("a matrix", L.pretty(r"$\begin{bmatrix}1&2\\3&4\end{bmatrix}$"), "[1; 2 | 3; 4]")
same("cases", L.pretty(r"$\begin{cases}x & x>0\\-x & \text{sonst}\end{cases}$"), "{ x, x>0 ; -x, sonst")
same("roots and arrows", L.pretty(r"$\sqrt[3]{x}$, $\overrightarrow{AB}$"), "³√x, AB\u20d7")

# L19: answers of an unexpected shape are read as far as they go, never a traceback
for name, answer in (("a list", '[{"score": 70, "wrong": ["falsch: x"], "feedback": ["a", "b"]}]'), ("no JSON", "Ich kann das nicht."),
                     ("LaTeX", 'Gut. {"score": 60, "feedback": "$\\underline{x} \\notin \\nu$", "cards": ["$\\vec{a}$ :: ein Vektor"]}')):
    code, out, err = learn("blurt", "mathe/vektoren", "--text-file=" + path, "--json", answer=answer)
    same(f"an answer as {name}", (code, "Traceback" in err), (0, False))
same("its LaTeX read", json.loads(out)["feedback"], "$\\underline{x} \\notin \\nu$")

# interface of the window: a file that cannot be read is skipped and named; a crash is one line and exit 1
with open(f"{tmp.name}/mathe/kaputt.md", "wb") as f:
    f.write(b"- a :: \xff\xfe\n")
code, out, err = learn("json", "next")
same("an unreadable card file is skipped and named", (code, json.loads(out)["problems"]), (0, ["mathe/kaputt.md: not UTF-8 text"]))
code, out, err = learn("json", "dashboard")
same("also on the dashboard", (code, json.loads(out)["problems"]), (0, ["mathe/kaputt.md: not UTF-8 text"]))
os.unlink(f"{tmp.name}/mathe/kaputt.md")
was = open(f"{tmp.name}/planner.json").read()
put(f"{tmp.name}/planner.json", "{kaputt")
code, out, err = learn("practice", "topics", stdin='{"key": "2026-12-12|Mathe SA", "topics": []}')
same("a broken planner.json is never written over", (code, err.count("\n"), "planner.json" in err, open(f"{tmp.name}/planner.json").read()),
     (1, 1, True, "{kaputt"))
put(f"{tmp.name}/planner.json", was)

# L13, L14, L31, S8: tests from the calendar: the subject from the title, every line of the description, khal once
# while the calendar is unchanged; your own can be moved and removed, the same one is not added twice
import datetime as dt  # noqa: E402

same("the subject from the title", [L.subject_of(t, d) for t, d in (("Geschichte Test", "Kapitel 3 d und e"), ("Physik Test", "S. 4-9, M3"),
                                                                      ("Test", "Kapitel 3 d und e"), ("Matheschularbeit", ""), ("D SA", ""))],
     ["geschichte", "physik", "", "mathe", "deutsch"])
same("what is a test", [bool(L.TESTWORDS.search(x)) for x in ("Protestmarsch", "latest news", "Attest holen", "Vokabeltest", "Mathe SA", "Exam")],
     [False, False, False, True, True, True])
cal = f"{home.name}/cal/home"
put(f"{home.name}/.config/khal/config", f"[calendars]\n[[cal]]\npath = {home.name}/cal/*\ntype = discover\n")
day = dt.date.today() + dt.timedelta(days=5)
put(f"{cal}/t1.ics", f"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:t1\r\nDTSTART;VALUE=DATE:{day:%Y%m%d}\r\nDTEND;VALUE=DATE:{day + dt.timedelta(days=1):%Y%m%d}\r\n"
    "SUMMARY:Chemie Test\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
put(f"{tmp.name}/chemie/topics.md", "- Atombau und Periodensystem\n- Chemische Bindung\n- Säuren\n")
put(os.environ["KHAL_OUT"], json.dumps([{"start-date-long": f"{day:%d.%m.%Y}", "title": "Chemie Test", "uid": "t1", "calendar": "home",
                                         "description": "Stoff:\nAtombau und Periodensystem\nChemische Bindung"}]) + "\n")
t = next((x for x in L.tests(21) if x["title"] == "Chemie Test"), {})
same("every line of the description", (t.get("subject"), t.get("topics"), t.get("own"), t.get("key")),
     ("chemie", ["atombau-und-periodensystem", "chemische-bindung"], True, f"{day}|Chemie Test"))
# L35: a picture pasted where you say what comes reaches claude (it may read it) and stays with the test for "find again"
pic = f"{home.name}/.cache/learn/stoff/chemie.png"
put(pic, "png")
code, out, err = learn("prepare", "find", t.get("key", ""), "--json", stdin=json.dumps({"said": "Kapitel 3", "images": [pic]}),
                       answer='{"topics": ["chemische-bindung"], "files": [], "pages": [], "say": "Bindungen"}')
sent = open(f"{home.name}/prompt").read()
same("a pasted picture goes to claude", (code, pic in sent, "--allowedTools\nRead" in sent, json.loads(out or "{}").get("images")), (0, True, True, [pic]))
# L37: the test's conversation: streamed as JSON lines, the KIT line changes what is chosen for it (topics too), NEXT are replies, the log stays
reply = ("Laut deinem Foto: Bindungen und Säuren.\nKIT: {\"topics\": [\"säuren\", \"gibt-es-nicht\"], \"files\": [], \"pages\": [], \"say\": \"Bindungen, Säuren\"}"
         "\nSCORE: [{\"topic\": \"säuren\", \"score\": 60}, {\"topic\": \"gibt-es-nicht\", \"score\": 90}]"
         "\nNEXT: [\"Frag mich ab\", \"Was fehlt mir?\", {\"do\": \"blurt\", \"topic\": \"säuren\", \"label\": \"Blurt\"}, {\"do\": \"rm -rf\"}]")
code, out, err = learn("prepare", "chat", t.get("key", ""), "--live", stdin=json.dumps({"msg": "Was kommt?", "images": [pic]}),
                       answer=json.dumps({"type": "result", "subtype": "success", "result": reply, "session_id": "p1"}) + "\n")
last = json.loads((out.strip().splitlines() or ["{}"])[-1])
same("the test's chat answers", (code, last.get("reply"), last.get("next"), (last.get("kit") or {}).get("say")),
     (0, "Laut deinem Foto: Bindungen und Säuren.", ["Frag mich ab", "Was fehlt mir?", {"do": "blurt", "topic": "säuren", "label": "Blurt"}], "Bindungen, Säuren"))
same("a quiz in the chat counts for its topic only", [(e["topic"], e["score"]) for e in L.read_log("events") if e.get("kind") == "quiz"], [("säuren", 60)])
same("its KIT chooses the topics there are", planner.load()["tests"][t["key"]]["topics"], ["säuren"])
code, out, err = learn("prepare", "log", t.get("key", ""), "--json")
same("and the conversation is kept", [(x["who"], x.get("images")) for x in json.loads(out)["log"]], [("me", [pic]), ("ai", None)])
put(os.environ["KHAL_OUT"], "")
same("khal once while the calendar is unchanged", [x["title"] for x in L.tests(21)], ["Chemie Test"])
put(os.environ["KHAL_OUT"], json.dumps([{"start-date-long": f"{day:%d.%m.%Y}", "title": "Chemie Test", "uid": "t1", "calendar": "home", "description": ""}]) + "\n")
code, out, err = learn("test", "add", day.isoformat(), "chemie", "", "Test")
same("the same test twice is refused", (code, "already" in err), (1, True))
later = day + dt.timedelta(days=2)
code, out, err = learn("test", "move", f"{day}|Chemie Test", later.isoformat())
same("a test moved", (code, f"DTSTART;VALUE=DATE:{later:%Y%m%d}" in open(f"{cal}/t1.ics").read()), (0, True))
put(os.environ["KHAL_OUT"], json.dumps([{"start-date-long": f"{later:%d.%m.%Y}", "title": "Chemie Test", "uid": "t1", "calendar": "home", "description": ""}]) + "\n")
# L36: ⋯ › change: your own test's name and note in its file (escaped, folded), the topics chosen for it go along
learn("json", "planner")
planner.set_topics(f"{later}|Chemie Test", ["säuren"])
code, out, err = learn("test", "edit", f"{later}|Chemie Test", "--title=Chemie SA", f"--date={later}", "--note=Raum 12, 2. Stunde; " + "lang " * 20, "--subject=chemie")
ics = open(f"{cal}/t1.ics").read()
same("an own test changed in its file", (code, "SUMMARY:Chemie SA" in ics, "Raum 12\\, 2. Stunde\\;" in ics, max(len(x.encode()) for x in ics.splitlines()) <= 75),
     (0, True, True, True))
same("its topics go along", planner.load()["tests"].get(f"{later}|Chemie SA", {}).get("topics"), ["säuren"])
put(os.environ["KHAL_OUT"], json.dumps([{"start-date-long": f"{later:%d.%m.%Y}", "title": "Chemie SA", "uid": "t1", "calendar": "home", "description": ""}]) + "\n")
code, out, err = learn("test", "rm", f"{later}|Chemie SA")
same("and removed", (code, os.path.exists(f"{cal}/t1.ics")), (0, False))
put(os.environ["KHAL_OUT"], "")

# L37: a WebUntis test is changed and removed only here (hidden), and shown again
exam = {"name": "CH", "long": "Chemie", "kind": "SA", "title": "", "date": day.isoformat(), "start": "", "end": "", "room": "", "text": ""}
put(f"{home.name}/.cache/learn/untis.json", json.dumps({"exams": [exam]}))
wk = next((t["key"] for t in L.tests(21) if not t["own"]), "")
code, out, err = learn("test", "edit", wk, "--title=Chemie Wiederholung", f"--date={later}", "--note=nur Kapitel 3")
t = next((t for t in L.tests(21) if t["key"] == wk), {})
same("a WebUntis test changed here", (code, t.get("title"), t.get("date"), t.get("note")), (0, "Chemie Wiederholung", later.isoformat(), "nur Kapitel 3"))
code, out, err = learn("test", "rm", wk)
same("removing one hides it", (code, [x["key"] for x in L.tests(21)], [x["key"] for x in L.tests(21, hidden=True)]), (0, [], [wk]))
learn("test", "show", "all")
same("and show brings it back", [x["key"] for x in L.tests(21)], [wk])
os.unlink(f"{home.name}/.cache/learn/untis.json")
put(os.environ["KHAL_OUT"], "")

# L38: never nano, even where the system says so (NixOS sets EDITOR=nano for what zsh did not start)
import ui  # noqa: E402

was_editor = os.environ["EDITOR"]
os.environ["EDITOR"] = "/run/current-system/sw/bin/nano"
same("nano is never the editor", ui.editor_cmd(), "nvim")
os.environ["EDITOR"] = was_editor
same("another one is", ui.editor_cmd(), was_editor)

# L32: the bar's drafts count, without Python
if shutil.which("jq"):
    put(f"{home.name}/.cache/learn/drafts.json", json.dumps([{"cards": ["a :: b", "c :: d"]}, {"cards": ["e :: f"]}]))
    bar = subprocess.run([os.path.join(L.HUB, "bin", "learn"), "draftsbar"], capture_output=True, text=True).stdout
    same("drafts in the bar", json.loads(bar)["text"], "drafts 3")

# L33: a grade and the next card in one start
code, out, err = learn("rate", one_, "3", "4", "", "mathe", "--next", "mathe/fällig", "")
same("rate --next is json next after the grade", (code, json.loads(out)["card"]["id"] if code == 0 else err), (0, two_))
same("and the grade is kept", max(r["t"] for r in L.read_log("reviews") if r["id"] == one_) > L.NOW, True)

# L20: changes to today's plan at once all count; an empty plan file is made anew
put(L.plan_path(), json.dumps([{"kind": "new", "subject": "mathe", "topic": f"t{i}", "min": 25, "why": "", "n": i + 1, "state": "todo"} for i in range(6)]))
procs = [subprocess.Popen([sys.executable, "-B", os.path.join(HERE, "cli.py"), "plan", "done", str(i + 1)], stdout=subprocess.DEVNULL) for i in range(6)]
for p_ in procs:
    p_.wait()
same("six ticks at once", [b["state"] for b in json.load(open(L.plan_path()))], ["done"] * 6)
put(L.plan_path(), "")
code, out, err = learn("json", "today")
same("an empty plan file", (code, isinstance(json.loads(out)["plan"], list)), (0, True))

# L24: a full day keeps the steps for tomorrow's test before homework for the day after
soon = (dt.date.today() + dt.timedelta(days=2)).isoformat()
put(f"{home.name}/.cache/learn/untis.json", json.dumps({"homework": [
    {"id": f"h{i}", "name": "E", "long": "Englisch", "due": soon, "given": soon, "done": False, "text": f"Aufgabe {i}", "remark": "", "files": []}
    for i in range(4)]}))
tomorrow = dt.date.today() + dt.timedelta(days=1)
put(os.environ["KHAL_OUT"], json.dumps([{"start-date-long": f"{tomorrow:%d.%m.%Y}", "title": "Chemie Test", "uid": "t2", "calendar": "home",
                                         "description": "Atombau und Periodensystem, Chemische Bindung"}]) + "\n")
os.unlink(L.KHAL)
blocks = L.make_plan()
same("tomorrow's test before homework of the day after", (sum(b["kind"] == "test" for b in blocks), sum(b["kind"] == "homework" for b in blocks) < 4), (2, True))
put(os.environ["KHAL_OUT"], "")
os.unlink(f"{home.name}/.cache/learn/untis.json")

# L23: what an exercise showed fades, and a topic once done is never "not started"
def faded(age):
    L.log("events", {"kind": "blurt", "subject": "biologie", "topic": f"alt-{age}", "score": 95}, L.NOW - age * L.DAY)
    return L.mastery([], {})[("biologie", f"alt-{age}")]["m"]


m1, m60, m91 = faded(1), faded(60), faded(91)
same("a blurt fades", (m1 > m60 > m91, m91 is not None), (True, True))

# readiness: what you would remember on the test's day, and how many cards it takes to get there
fake = [{"id": f"r{i}", "subject": "rtest", "topic": "a", "kind": "basic"} for i in range(10)]
st = {f"r{i}": {"last": L.NOW - L.DAY, "s": 30.0} for i in range(5)}  # half studied yesterday, well known
r = L.readiness({"subject": "rtest", "topics": [], "days": 7}, cards=fake, st=st)
same("readiness: unstudied cards count 0", (40 <= r["pct"] <= 50, r["cards"], r["need"]), (True, 10, 5))
same("readiness: all known is ready", L.readiness({"subject": "rtest", "days": 1}, cards=fake[:5], st=st)["need"], 0)
same("readiness: no subject, no number", L.readiness({"subject": "", "days": 1}, cards=fake, st=st), None)

# L22: a line cut off in this device's log stops neither undo nor the next line
with open(f"{L.LOG}/reviews-a.jsonl", "a") as f:
    f.write('{"t": 17')
L.log("reviews", {"id": one_, "g": 2})
same("the next line after a cut-off one", json.loads(open(f"{L.LOG}/reviews-a.jsonl").read().splitlines()[-1])["id"], one_)
same("undo after a cut-off line", L.unrate(one_), True)

# L1: a sync never replaces a newer log by an older copy, the phone's or this device's own
if shutil.which("rsync"):
    srv = tempfile.mkdtemp(dir=home.name)
    put(f"{srv}/.log/reviews-web.jsonl", '{"t": 1, "id": "p1", "g": 3}\n{"t": 2, "id": "p2", "g": 3}\n')
    put(f"{L.LOG}/reviews-web.jsonl", '{"t": 1, "id": "p1", "g": 3}\n')  # the copy of the last sync
    code, out, err = learn("sync", srv)
    same("the phone's new reviews come here", (code, len(open(f"{L.LOG}/reviews-web.jsonl").readlines()), len(open(f"{srv}/.log/reviews-web.jsonl").readlines())),
         (0, 2, 2))
    with open(f"{srv}/.log/reviews-a.jsonl", "a") as f:
        f.write('{"t": 3, "id": "p3", "g": 3}\n')  # there it is longer: this machine lost lines (a new install)
    n = len(open(f"{srv}/.log/reviews-a.jsonl").readlines())
    learn("sync", srv)
    same("a longer log there is not cut", len(open(f"{srv}/.log/reviews-a.jsonl").readlines()), n)
    os.unlink(f"{L.LOG}/reviews-web.jsonl")
    # L15: the sync runs by itself when the last one is old
    shutil.rmtree(srv)
    os.unlink(f"{L.LOG}/synced")
    put(f"{tmp.name}/learn.conf", f"ai = claude\nserver = {srv}\n")
    learn("untis", "sync", "--quiet")
    same("the timer syncs by itself", os.path.exists(f"{srv}/.log/reviews-a.jsonl"), True)
    put(f"{tmp.name}/learn.conf", "ai = claude\n")

# L2: the files learn deploy copies are all the phone page needs
import cli  # noqa: E402

page = tempfile.mkdtemp(dir=home.name)
for f in cli.WEB_FILES:
    shutil.copy(os.path.join(HERE, f), page)
p_ = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, '.'); import web, planner"], cwd=page, capture_output=True, text=True)
same("the deployed page starts", p_.stderr.strip().splitlines()[-1:] if p_.returncode else [], [])

# L3, L34: the phone's grades: sent twice, kept once; taken back, gone
import web  # noqa: E402

T0 = round(L.NOW - 100, 1)
g = {"id": "ph1", "g": 3, "t": T0}
same("a grade sent twice counts once", (web.rate_batch([g, g]), web.rate_batch([g])), (1, 0))
web.rate_batch([{"id": "ph1", "undo": T0, "t": L.NOW}])
same("taken back on the phone", [r for r in L.read_log("reviews") if r["id"] == "ph1"], [])
web.rate_batch([g])
same("and stays so when the grade comes again", [r for r in L.read_log("reviews") if r["id"] == "ph1"], [])
# L39: a slash can be part of the answer (km/h, 1/2), not only between two right ones
import more as M  # noqa: E402

same("a slash in a typed answer", [M.typed_mark(a, r) for a, r in (("km/h", "km/h"), ("1/2", "1/2"), ("begin", "begin / start"), ("franzosisch", "Französisch"), ("m/s", "km/h"))],
     [3, 3, 3, 2, 1])

# L40: a review from a device whose clock runs ahead breaks nothing
same("a clock that runs ahead", L.retrievability(-0.2, 0.01), 1.0)

# L41: the plan takes no topic that is only a drill, a score without a topic, or a subject you do not have yet
for s_, t_ in (("quant", "interview"), ("mathe", ""), ("biologie", "zelle")):
    L.log("events", {"kind": "drill" if s_ == "quant" else "exam-result", "subject": s_, "topic": t_, "score": 5}, L.NOW - 3 * L.DAY)
put(f"{tmp.name}/quant/topics.md", "- Wahrscheinlichkeit\n")
put(f"{tmp.name}/biologie/topics.md", "- Zelle\n")
put(f"{tmp.name}/learn.conf", "ai = claude\nlater.biologie = 2099-09-01\ngoal = 600\nmatura = 2020-05-03\n")
got = [(b["kind"], b["subject"], b["topic"]) for b in L.make_plan()]
same("weak spots are topics", [b for b in got if b[0] in ("weak", "recheck") and b[1:] in (("quant", "interview"), ("mathe", ""), ("biologie", "zelle"))], [])
same("no Matura topics once it is over", [b for b in got if b[0] == "matura"], [])
put(f"{tmp.name}/learn.conf", "ai = claude\n")

# L42: marks count for their school year (September to August)
y = L.school_year()
L.log("marks", {"subject": "chemie", "grade": 5, "what": "alt", "weight": 1}, dt.datetime(y.year, 6, 1).timestamp())
L.log("marks", {"subject": "chemie", "grade": 1, "what": "neu", "weight": 1})
same("last year's marks are not in the average", (L.marks()["chemie"]["avg"], L.marks(every=True)["chemie"]["avg"]), (1.0, 3.0))
same("the school year begins in September", [L.school_year(dt.date(*d)) for d in ((2026, 12, 31), (2027, 1, 1), (2027, 8, 31), (2027, 9, 1))],
     [dt.date(2026, 9, 1)] * 3 + [dt.date(2027, 9, 1)])

# L43: a block is moved by its id, whatever its place is by then
put(L.plan_path(), json.dumps([{"kind": "new", "subject": "mathe", "topic": f"t{i}", "min": 25, "why": "", "id": f"b{i}", "state": "todo"} for i in range(1, 5)]))
learn("plan", "up", "b4", "b2")
same("up to another block, by id", [b["id"] for b in json.load(open(L.plan_path()))], ["b1", "b4", "b2", "b3"])
code, out, err = learn("go", "9")
same("a block that is not there", (code, "Traceback" in err), (1, False))

# L44: days as they are typed: a date without a year is the next one, over New Year too
base = dt.date(2026, 12, 24)  # a Thursday
same("days as you type them", [str(L.parse_day(x, base)) for x in ("14.1.", "14.01", "24.12.", "fri", "Do", "morgen", "29.2.", "2027-01-14", "31.2.", "bald")],
     ["2027-01-14", "2027-01-14", "2026-12-24", "2026-12-25", "2026-12-31", "2026-12-25", "2028-02-29", "2027-01-14", "None", "None"])

# L45: homework that was only said in class: in the list and the plan, ticked like the others, a WebUntis tick leaves it, removed again
put(L.plan_path(), "[]")
code, out, err = learn("homework", "add", "morgen", "mathe", "S. 45,", "3a–d")
h = next((x for x in planner.homework() if x["src"] == "yours"), {})
same("homework by hand", (code, h.get("text"), h.get("subject"), 0 < h.get("days", 0) <= 2), (0, "S. 45, 3a–d", "mathe", True))
same("it is in the plan", [b.get("hw") for b in L.plan()], [h["id"]])
planner.tick([h["id"]], True)
put(f"{home.name}/.cache/learn/untis.json", json.dumps({"homework": [{"id": "u1", "name": "E", "long": "Englisch", "due": base.isoformat(), "given": "", "done": False, "text": "x", "remark": "", "files": []}]}))
planner.tick(["u1"], True)
same("another tick leaves its own", next(x["done"] for x in planner.homework() if x["id"] == h["id"]), True)
os.unlink(f"{home.name}/.cache/learn/untis.json")
planner.drop_homework(h["id"])
same("and removed", [x for x in planner.homework() if x["src"] == "yours"], [])
code, out, err = learn("homework", "add", "gestern", "mathe", "x")
same("a day that is none is refused", (code, "Traceback" in err), (1, False))

# L46: the review block says what is due now, not what was due when the plan was made
put(L.plan_path(), json.dumps([{"kind": "review", "subject": "", "topic": "", "min": 10, "why": "999 due, 0 new", "id": "r1", "state": "todo"}]))
code, out, err = learn("json", "dashboard")
same("the review block is up to date", (code, "999" in json.loads(out)["plan"][0]["why"]), (0, False))
__import__("check_material").run(same)  # books, PDFs, tables

print(f"{fails} failed" if fails else "learn: all good")
sys.exit(1 if fails else 0)
