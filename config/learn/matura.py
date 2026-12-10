"""The Matura at an AHS: what may be chosen and what may not, the days that count, what a mark would make of the certificate. What you
plan (subjects, variants of the choice, marks you expect) is kept in ~/doc/learn/matura.json.

The rules are the Prüfungsordnung AHS (BGBl. II 174/2012, as in force in December 2026: § 2, 8-10, 12, 27, 28, 30) and SchUG § 34 and 38.
With an ABA 3 written and 3 oral exams, or 4 and 2; without one 3+4, 4+3 or 5+2. A new rule: change it here, and `HOW` below."""

import contextlib
import datetime as dt
import fcntl
import json
import math
import os
import sys

import learn as L

PATH = os.path.join(L.ROOT, "matura.json")
FORMS = {True: {3: 3, 4: 2}, False: {3: 4, 4: 3, 5: 2}}  # with an ABA or not: written exams, oral ones
HOURS = {2: 10, 3: 15, 4: 20}  # oral exams: the weekly hours their subjects need together, 5th to 8th year
NEED_WRITTEN = 10  # weekly hours a language needs for a written exam
# a subject: name, weekly hours in the upper school (a usual Gymnasium; yours are put in on the page), its written exam:
# "must", "lang" (one living language is compulsory), "more" (only as a further one), "" (oral only)
SUBJECTS = {
    "deutsch": ("Deutsch", 12, "must"), "mathe": ("Mathematik", 12, "must"), "englisch": ("Englisch", 12, "lang"), "französisch": ("Französisch", 12, "lang"),
    "latein": ("Latein", 12, "more"), "geschichte": ("Geschichte und Politische Bildung", 7, ""), "geografie": ("Geographie und wirtschaftliche Bildung", 7, ""),
    "biologie": ("Biologie und Umweltbildung", 6, ""), "chemie": ("Chemie", 4, ""), "physik": ("Physik", 6, ""), "psychologie": ("Psychologie und Philosophie", 4, ""),
    "religion": ("Religion", 8, ""), "musik": ("Musik", 7, ""), "wirtschaft": ("Wirtschaft (Wahlpflichtfach)", 4, ""),
}
CLOSE = [{"geografie", "wirtschaft"}]  # two oral exams have to differ in content: such a pair is for the school to allow
# the standardised written exams; `sure` False: the ministry's draft (October 2026), not yet in the Bundesgesetzblatt
EXAMS = {2027: (True, {"deutsch": "05-05", "mathe": "05-10", "englisch": "05-11", "latein": "05-12", "französisch": "05-13"}, ""),
         2028: (False, {"latein": "05-02", "deutsch": "05-03", "englisch": "05-09", "mathe": "05-11", "französisch": "05-12"}, "06-08"),
         2029: (False, {"deutsch": "05-08", "englisch": "05-09", "mathe": "05-14", "latein": "05-16", "französisch": "05-18"}, "06-07")}

HOW = [
    ("Three parts", "The ABA (a paper, then its presentation and discussion), the written exams (*Klausuren*) and the oral exams. Each part stands alone: a bad "
     "paper does not stop you from taking the orals."),
    ("How many", "With an ABA: 3 written and 3 oral, or 4 written and 2 oral. Without one: 3 + 4, 4 + 3 or 5 + 2. Whoever does not want to write an ABA tells the "
     "headteacher in writing by 15 January of the 7th year."),
    ("Written", "Deutsch, Mathematik and one living foreign language are compulsory. A further one can be a second living language or Latein (each with at least 10 "
     "weekly hours in the upper school); Physik, Biologie only at a Realgymnasium, and only where it has Schularbeiten."),
    ("Oral", "Free choice among the subjects you had, but together they need 10 weekly hours for two exams, 15 for three, 20 for four (5th to 8th year added up). They "
     "have to differ in content. A Wahlpflichtfach counts by itself from 4 weekly hours (attended at least up to the 7th year), or it adds its hours to its main subject. "
     "A subject can be both written and oral."),
    ("The draw", "The school sets 2 to 3 topics per weekly hour, 18 at most (14 for Latein or a language you had for four years), and publishes them by the end of "
     "November of the 8th year. You draw two blindly and choose one, get one task on it, at least 20 minutes to prepare (a living language: 15) and 10 to 20 minutes to speak."),
    ("Marks", "Your mark of the 8th year and the exam count half each; where that falls between two marks, the exam decides. A failed written exam counts together with "
     "the year's mark only from 30 % of the points; else there is the Kompensationsprüfung (25 minutes, oral), after which the exam is a 3 at best. The ABA has no year's mark."),
    ("The result", "*Ausgezeichneter Erfolg*: at least half of all areas with 1, the others with 2 (a 3 is made up for by one more 1 beyond the half). *Guter Erfolg*: "
     "nothing below 3, and at least as many 1s as 3s."),
    ("The choice", "You hand in your subjects by 15 January of the 8th year. Until then everything here is a plan."),
]
LINKS = [("Prüfungsordnung AHS (the law)", "https://www.ris.bka.gv.at/GeltendeFassung.wxe?Abfrage=Bundesnormen&Gesetzesnummer=20007845"),
         ("matura.gv.at: old exams, dates", "https://www.matura.gv.at/"), ("ahs-aba.at: everything on the ABA", "https://www.ahs-aba.at/"),
         ("oesterreich.gv.at: in short", "https://www.oesterreich.gv.at/de/themen/bildung_und_ausbildung/schulen/2/1/Seite.110037")]


# ------------------------------------------------------------------ the file --
def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:  # never take a broken file for an empty one: the next change would write over it
        sys.exit(f"learn: {path} cannot be read: {e}")


@contextlib.contextmanager
def change(path=PATH):
    """with change() as d: read, changed and written by one process at a time (the window starts several). Also aba.py's file."""
    os.makedirs(L.LOG, exist_ok=True)
    with open(os.path.join(L.LOG, os.path.basename(path) + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        d = read(path)
        yield d
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(path + ".new", path)


def subjects(d=None):
    """{id: {name, hours, written, pool, like, note}}: the usual ones with what you said about them, and your own."""
    said = (read(PATH) if d is None else d).get("subjects") or {}
    out = {}
    for s in [*SUBJECTS, *(x for x in said if x not in SUBJECTS)]:
        mine = said.get(s) or {}
        name, hours, written = SUBJECTS.get(s, (s.capitalize(), 4, ""))
        e = {"name": name, "hours": hours, "written": written, "pool": 0, "like": 0, "note": "", "off": False, **mine}
        out[s] = {**e, "topics": pool(s, e)}
    return out


def pool(s, e):
    """How many topics an oral exam has: (least, most)."""
    if e["pool"]:
        return (e["pool"], e["pool"])
    if s == "religion":
        return (8, 18)
    return (min(2 * e["hours"], 18), min(3 * e["hours"], 18))


def plans(d=None):
    d = read(PATH) if d is None else d
    return d.get("plans") or [{"id": "a", "name": "Plan A", "aba": True, "written": ["deutsch", "mathe", "englisch"], "oral": [], "marks": {}}]


def chosen(d=None):
    """The plan that counts: the one you marked, else the first."""
    d = read(PATH) if d is None else d
    ps = plans(d)
    return next((p for p in ps if p["id"] == d.get("pick")), ps[0])


# ------------------------------------------------------------------ the rules --
def check(p, subs):
    """What the law says about a plan: [{ok: True | False | None (ask the school), say}]."""
    out = []
    say = lambda ok, text: out.append({"ok": ok, "say": text})  # noqa: E731
    w, o = [s for s in p["written"] if s in subs], [s for s in p["oral"] if s in subs]
    name = lambda s: subs[s]["name"]  # noqa: E731
    forms = FORMS[bool(p["aba"])]
    allowed = " or ".join(f"{a} + {b}" for a, b in forms.items())
    if forms.get(len(w)) == len(o):
        say(True, f"{len(w)} written and {len(o)} oral exams{' and the ABA' if p['aba'] else ''}")
    else:
        more = f": {abs(n)} oral {'too few' if n > 0 else 'too many'}" if len(w) in forms and (n := forms[len(w)] - len(o)) else ""
        say(False, f"{len(w)} written and {len(o)} oral: {'with' if p['aba'] else 'without'} an ABA it has to be {allowed}{more}")
    gone = [name(s) for s, e in subs.items() if e["written"] == "must" and s not in w]
    langs = [s for s in w if subs[s]["written"] == "lang"]
    if gone or not langs:
        say(False, "written and missing: " + ", ".join(gone + ([] if langs else ["a living foreign language"])))
    else:
        say(True, f"Deutsch, Mathematik and a living language ({name(langs[0])}) are written")
    for s in w:
        e = subs[s]
        if not e["written"]:
            say(False, f"{e['name']} has no written exam at your type of school")
        elif e["written"] != "must" and e["hours"] < NEED_WRITTEN:
            say(False, f"{e['name']}: a written exam needs {NEED_WRITTEN} weekly hours, you have {e['hours']}")
    if o:
        total, need = sum(subs[s]["hours"] for s in o), HOURS.get(forms.get(len(w)) or len(o), 0)
        say(total >= need, f"the oral subjects have {total} weekly hours, they need {need}")
    for s in o:
        if subs[s]["hours"] < 4:
            say(None, f"{name(s)} has only {subs[s]['hours']} weekly hours: ask whether it can be taken alone")
    for pair in CLOSE:
        if pair <= set(o):
            say(None, f"{' and '.join(sorted(name(s) for s in pair))} are close to each other: the exams have to differ in content, ask your school first")
    return out


def valid(p, subs):
    return all(c["ok"] is not False for c in check(p, subs))


def final(year, exam):
    """The mark on the certificate: half the year, half the exam; in between, the exam's side."""
    if not year or not exam:
        return exam or 0
    x = year + exam
    return x // 2 if x % 2 == 0 else (x + 1) // 2 if exam > year else x // 2


def result(marks):
    """The words on the certificate for these marks (SchUG § 38 Abs. 6)."""
    n, one, three = len(marks), marks.count(1), marks.count(3)
    if not n or 0 in marks:
        return ""
    if 5 in marks:
        return "nicht bestanden"
    if 4 not in marks and 2 * one >= n and one - math.ceil(n / 2) >= three:
        return "mit ausgezeichnetem Erfolg bestanden"
    if 4 not in marks and one >= three:
        return "mit gutem Erfolg bestanden"
    return "bestanden"


def luck(n, k):
    """The chance in % that at least one of the two topics you draw of n is one of the k you prepared."""
    return 100 if k >= n - 1 else round(100 * (1 - math.comb(n - k, 2) / math.comb(n, 2)))


# ------------------------------------------------------------------- the days --
def year():
    """The calendar year of your Matura (learn.conf: matura)."""
    try:
        return dt.date.fromisoformat(L.conf()["matura"]).year
    except ValueError:
        return dt.date.today().year + (dt.date.today().month > 6)


def first_monday(y, m):
    d = dt.date(y, m, 1)
    return d + dt.timedelta(days=-d.weekday() % 7)


def dates(d=None):
    """The days that count, in order: [{id, date, title, what, of: aba|matura, sure, mine, days}]. The ones you corrected are yours."""
    d = read(PATH) if d is None else d
    y, p, subs = year(), chosen(d), subjects(d)
    sure, exams, comp = EXAMS.get(y, (True, {}, ""))
    term = first_monday(y, 2) + dt.timedelta(days=7)  # Vienna, Lower Austria: the holidays are the week of February's first Monday
    rows = [("aba-agree", first_monday(y - 1, 2) - dt.timedelta(days=3), "Topic agreed with your supervisor", "in the first semester of the 7th year", "aba", True),
            ("aba-out", dt.date(y - 1, 1, 15), "Last day to decide against the ABA", "in writing to the headteacher; with an ABA there is nothing to do", "aba", True),
            ("aba-topic", dt.date(y - 1, 3, 31), "Topic in the ABA portal", "with the Erwartungshorizont and the signed declaration; your school may want it earlier", "aba", True),
            ("aba-ok", dt.date(y - 1, 4, 30), "The headteacher approves the topic", "or sets a new date for another one", "aba", True),
            ("pools", dt.date(y - 1, 11, 30), "The topics of the oral exams are published", "at the latest; now you know what to prepare", "matura", True),
            ("choice", dt.date(y, 1, 15), "Hand in your subjects", "which exams are written, which are oral", "matura", True),
            ("aba-in", term + dt.timedelta(days=4), "Hand in the ABA", "PDF and Begleitprotokoll in the portal, two printed copies; the end of the second semester's first week (Vienna)", "aba", False),
            ("aba-talk", first_monday(y, 3) + dt.timedelta(days=14), "Presentation and discussion of the ABA", "about now, at most 25 minutes; your school sets the day", "aba", False),
            ("orals", (dt.date.fromisoformat(f"{y}-{comp}") if comp else dt.date(y, 6, 8)) + dt.timedelta(days=5), "Oral exams", "about now; your school sets the days", "matura", False)]
    for s, day in exams.items():
        if s in subs:
            mine = s in p["written"]
            rows.append((f"exam-{s}", dt.date.fromisoformat(f"{y}-{day}"), f"Written exam: {subs[s]['name']}", "" if mine else "not in your plan", "matura" if mine else "", sure))
    if comp:
        rows.append(("comp", dt.date.fromisoformat(f"{y}-{comp}"), "Kompensationsprüfungen", "oral, only after a failed written exam", "matura", sure))
    own, out = d.get("dates") or {}, []
    for i, day, title, what, of, ok in rows:
        if of == "aba" and not p["aba"] and i != "aba-out":
            continue
        day = dt.date.fromisoformat(own[i]) if i in own else day
        if day.weekday() > 4 and i in ("choice", "aba-topic", "aba-out"):
            what += f". It is a {day:%A}: hand it in the Friday before"
        out.append({"id": i, "date": day.isoformat(), "title": title, "what": what, "of": of, "sure": ok or i in own, "mine": i in own, "days": (day - dt.date.today()).days})
    return sorted(out, key=lambda r: r["date"])


def soon(days=30):
    """What is to do by a day that is near: for Today and the reminders."""
    import aba
    done = aba.finished()
    return [r for r in dates() if 0 <= r["days"] <= days and r["of"] and r["id"] not in done and not (r["id"] == "aba-out" and chosen()["aba"])]


# ------------------------------------------------------------------- the page --
def overview():
    import stats as T
    d = read(PATH)
    subs, marks, mast = subjects(d), L.marks(), T.subject_mastery()
    for s, e in subs.items():
        e["mark"] = (marks.get(s) or {}).get("avg")
        e["m"] = (mast.get(s) or {}).get("m")
    ps = []
    for p in plans(d):
        areas = ([("aba", "ABA")] if p["aba"] else []) + [(f"w-{s}", f"{subs[s]['name']}, written") for s in p["written"] if s in subs] + [(f"o-{s}", f"{subs[s]['name']}, oral") for s in p["oral"] if s in subs]
        rows = []
        for i, name in areas:
            y_, x = (p.get("marks") or {}).get(i) or [0, 0]
            rows.append({"id": i, "name": name, "year": y_, "exam": x, "final": x if i == "aba" else final(y_, x) if y_ and x else 0})
        o = [subs[s] for s in p["oral"] if s in subs]
        ps.append({**p, "checks": check(p, subs), "valid": valid(p, subs), "areas": rows, "result": result([r["final"] for r in rows]),
                   "hours": sum(e["hours"] for e in o), "topics": [sum(e["topics"][i] for e in o) for i in (0, 1)]})
    return {"subjects": subs, "plans": ps, "pick": chosen(d)["id"], "dates": dates(d), "year": year(), "after": d.get("after") or "", "advice": d.get("advice"),
            "how": HOW, "links": LINKS}


def do(g):
    """One change from the window: {do: plan|drop|pick|subject|date|after|advice, …}. Returns the page's data anew."""
    what = g.get("do")
    if what == "advice":
        advise(g.get("after") or "")
        return overview()
    with change() as d:
        d["plans"] = plans(d)
        if what == "plan":  # changed, or a new one
            keep = {k: g["plan"][k] for k in ("id", "name", "aba", "written", "oral", "marks") if k in g["plan"]}
            old = next((p for p in d["plans"] if p["id"] == keep.get("id")), None)
            if old:
                old.update(keep)
            else:
                d["plans"].append({"name": "Plan", "aba": True, "written": [], "oral": [], "marks": {}, **keep, "id": str(int(L.NOW * 10))})
        elif what == "drop":
            d["plans"] = [p for p in d["plans"] if p["id"] != g["id"]]
        elif what == "pick":
            d["pick"] = g["id"]
        elif what == "subject":
            mine = d.setdefault("subjects", {}).setdefault(L.slug(g["id"]), {})
            mine.update({k: g[k] for k in ("name", "hours", "written", "pool", "like", "note", "off") if k in g})
        elif what == "date":
            day = L.parse_date(g.get("date") or "")
            if g.get("date") and not day:
                sys.exit("learn: not a date: 18.02.2028")
            if day:
                d.setdefault("dates", {})[g["id"]] = day.isoformat()
            else:
                (d.get("dates") or {}).pop(g["id"], None)
        elif what == "after":
            d["after"] = g.get("after") or ""
        else:
            sys.exit(f"learn: matura cannot do {what}")
    return overview()


def advise(after):
    """Claude compares what you could choose: {at, say, plans: the ones the rules allow}."""
    with change() as d:
        d["after"] = after
    o = overview()
    subs = {s: e for s, e in o["subjects"].items() if not e["off"]}
    rows = "\n".join(f"- {s}: {e['name']}, {e['hours']} weekly hours, written exam: {e['written'] or 'no'}, oral topics {e['topics'][0]}–{e['topics'][1]}, average mark now "
                     f"{e['mark'] or 'unknown'} (1 best, 5 worst), mastery in their study system {'unknown' if e['m'] is None else str(e['m']) + '%'}, likes it "
                     f"{str(e['like']) + ' of 5' if e['like'] else 'not said'}{', note: ' + e['note'] if e['note'] else ''}" for s, e in subs.items())
    mine = "\n".join(f"- {p['name']}: {'ABA' if p['aba'] else 'no ABA'}, written {', '.join(p['written'])}; oral {', '.join(p['oral']) or 'none yet'}" for p in o["plans"])
    res = L.ask({"say": str, "plans": [{"name": str, "aba": bool, "written": [str], "oral": [str], "why": str, "risk": str}]}, f"""{L.TUTOR}
They have to choose their subjects for the Matura {o['year']} at an Austrian Gymnasium. Help them compare; they decide.

The rules:
{chr(10).join(f'{a}: {b}' for a, b in HOW)}

Their subjects (use these ids):
{rows}

Their plans so far:
{mine}

After school they want: {after or '(not said)'}

Propose two or three different choices that keep every rule (count the weekly hours of the oral subjects), the one you would take first. Weigh marks, what they like, how
much there is to learn (number of topics; a subject both written and oral saves work), and what fits their plans after school. Universities in Austria do not ask which
subjects the Matura was in, so do not claim that they do. Where a mark or a liking is unknown, say that the proposal rests on little and what they should fill in. Simple English, short.

Reply with JSON only: {{"say": "three or four sentences: what matters most in their case, and what is missing", "plans": [{{"name": "two or three words", "aba": true,
"written": ["id"], "oral": ["id"], "why": "one or two sentences", "risk": "one sentence"}}]}}""")
    good = []
    for p in res.get("plans") or []:
        p = {"name": str(p.get("name") or "Plan")[:40], "aba": bool(p.get("aba")), "written": [s for s in dict.fromkeys(p.get("written") or []) if s in subs],
             "oral": [s for s in dict.fromkeys(p.get("oral") or []) if s in subs], "why": str(p.get("why") or ""), "risk": str(p.get("risk") or "")}
        if valid(p, subs):
            good.append(p)
    if not res.get("say"):
        sys.exit("learn: Claude's answer could not be read, try again")
    with change() as d:
        d["advice"] = {"at": dt.date.today().isoformat(), "say": str(res["say"]), "plans": good}


def show(args):
    """learn matura: your plan and the days that count."""
    from ui import acc, bad, bold, dim, ok
    o = overview()
    p = next(x for x in o["plans"] if x["id"] == o["pick"])
    n = lambda ss: ", ".join(o["subjects"][s]["name"] for s in ss if s in o["subjects"]) or "–"  # noqa: E731
    print(bold(f"Matura {o['year']}") + dim(f"  ·  {p['name']}" + (f"  ·  {len(o['plans'])} plans (learn app matura)" if len(o["plans"]) > 1 else "")))
    print(f"  written  {n(p['written'])}\n  oral     {n(p['oral'])}\n  ABA      {'yes' if p['aba'] else 'no'}")
    for c in p["checks"]:
        print("  " + (ok("✓") if c["ok"] else bad("✗") if c["ok"] is False else acc("?")) + f" {c['say']}")
    for r in o["dates"]:
        if r["days"] >= 0 and r["of"]:
            print(f"  {acc(r['date'])} {r['days']:>4} d  {r['title']}" + dim("" if r["sure"] else "  (not certain yet)"))
