#!/usr/bin/env python3
"""learn — the study system (bin/learn runs this). Standard library only.

Material lives in ~/doc/learn (LEARN_DIR): one folder per subject, one Markdown
file per topic, `topics.md` per subject (the topic list, `[matura]` marks the
Matura pool; `- [>] topic` is being taught in class now, `- [x] topic` was taught). Cards are lines in the topic files:

    front :: back            a card
    front ::: back           two cards, both directions
    front ::? model answer   explain it in words; Claude marks your answer
    front ::= answer         type the answer (spelling counts: vocabulary, conjugations)
    [[occlude img.png x y w h]] :: label   an image card: name the hidden part (the app, the phone)
    text with {{a gap}}      a cloze card per {{gap}}
    Q: front                 several lines: Q: then A:, up to a blank line
    A: back

A card is known by its subject, topic and front: change the back freely,
changing the front makes it a new card. What you did is kept as append-only
logs, one per device (.log/<kind>-<device>.jsonl), so the phone page and two
machines merge by copying files. Card state is the replay of the review log
through FSRS-5 (the scheduler Anki uses), worked out each run.
"""

import contextlib
import datetime as dt
import hashlib
import json
import math
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from formulas import pretty  # noqa: E402, F401  (L.pretty everywhere)

import router

HUB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
os.environ["PONYTAIL_DEFAULT_MODE"] = "off"  # the Claude Code plugin for lean code: not for a tutor
ROOT = os.path.expanduser(os.environ.get("LEARN_DIR", "~/doc/learn"))
LOG = os.path.join(ROOT, ".log")
DEVICE = os.environ.get("LEARN_DEVICE") or socket.gethostname().split(".")[0]
NOW = time.time()
DAY = 86400

# ---------------------------------------------------------------- settings --
DEFAULTS = {
    "matura": "2028-05-03",  # first day of the written Matura: Deutsch, which everyone has (matura.py has the other days)
    "aba": "~/doc/school/ABA",  # the folder of your abschließende Arbeit (aba.py)
    "goal": "120",  # minutes a day the plan fills
    "block": "25",  # minutes per block
    "new": "20",  # new cards a day
    "cap": "150",  # reviews a day at most: new cards wait while this many are due (so a pile of AI cards cannot bury you)
    "retention": "0.9",  # how sure you want to be to remember a card when it comes up
    "server": "",  # user@host:path of the phone page (learn sync)
    "ai": "auto",  # auto: free models for easy tasks (router.py); claude: always Claude
    "hard": router.HARD,  # subjects whose cards and notes always go to Claude
    "model": "",  # claude model for the AI tools: fable, opus, sonnet, haiku or a full name (empty: claude's default)
}
SUBJECTS = {  # folder: (language, names used in calendar entries)
    "mathe": ("de", "mathe mathematik m am"),
    "deutsch": ("de", "deutsch d"),
    "englisch": ("en", "englisch english e"),
    "latein": ("de", "latein l lat"),
    "französisch": ("de", "französisch franzoesisch franz f fr"),
    "physik": ("de", "physik ph"),
    "chemie": ("de", "chemie ch"),
    "biologie": ("de", "biologie bio bu bub biuk buk"),
    "geschichte": ("de", "geschichte gsp gs gsk gpb gspb"),
    "geografie": ("de", "geografie geographie gw geo gwk gwb"),
    "wirtschaft": ("de", "wirtschaft wi wige vwl bwl"),  # after geografie, which is "Geographie und Wirtschaft" in some schools
    "psychologie": ("de", "psychologie philosophie psychol philos pup psy"),
    "religion": ("de", "religion rk rel"),
    "musik": ("de", "musik mu mus"),
    "epwa": ("de", "epwa vwa wissenschaftliche wissenschaftliches"),
    "coding": ("en", "coding programming informatik inf"),
    "quant": ("en", "quant finance"),
}


def conf():
    c = dict(DEFAULTS)
    try:
        with open(os.path.join(ROOT, "learn.conf")) as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    c[k.strip()] = v.strip()
    except OSError:
        pass
    for k in ("goal", "block", "new", "cap", "retention"):  # a number that is none would stop everything: the default, said once
        v = c[k].replace(",", ".")
        try:
            good = 0.5 <= float(v) < 1 if k == "retention" else int(v) >= (1 if k == "block" else 0)
        except ValueError:
            good = False
        if good:
            c[k] = v
        else:
            if k not in _said:
                _said.add(k)
                print(f"learn: {k} = {c[k]} in learn.conf is not a number that works; {DEFAULTS[k]} for now", file=sys.stderr)
            c[k] = DEFAULTS[k]
    return c


_said = set()


def set_conf(key, value):
    """One setting in learn.conf: the line replaced (or uncommented), else added."""
    path = os.path.join(ROOT, "learn.conf")
    try:
        with open(path) as f:
            lines = f.read().splitlines()
    except OSError:
        lines = []
    for i, line in enumerate(lines):
        if re.match(rf"\s*#?\s*{re.escape(key)}\s*=", line):
            lines[i] = f"{key} = {value}"
            break
    else:
        lines.append(f"{key} = {value}")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def lang(subject):
    c = conf()
    return c.get("lang." + subject) or SUBJECTS.get(subject, ("en", ""))[0]


def slug(s):
    """A name as a file or folder: säuren-und-basen. Letters stay as they are written (ä ö ü ß é)."""
    return re.sub(r"[\W_]+", "-", unicodedata.normalize("NFC", s).lower()).strip("-")


def plain(s):
    """Only to compare what was typed: "franzoesisch" finds französisch."""
    s = slug(s)
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return s


# ------------------------------------------------------------------- cards --
OCCLUDE = re.compile(r"\[\[occlude (\S.*?) ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+)\]\]\s*::\s*(.+)")  # the name may have spaces
BULLET = re.compile(r"^\s*(?:[-*+]\s+|•\s*)")  # a list's mark; never a number ("1. Weltkrieg") or a minus ("-5 °C")
MATHS = re.compile(r"\$\$.+?\$\$|(?<![\\$])\$(?!\s)(?:[^$\\]|\\.)+?(?<!\s)\$(?!\d)")


def gaps(line):
    """The {{gaps}} of a cloze line: [(start, end, the text in it)]. Braces inside a gap count ({{$e^{x^{2}}$}}),
    and inside a formula only a {{ that stands alone is a gap: \\frac{{1}}{2} is LaTeX."""
    maths = [m.span() for m in MATHS.finditer(line)]
    out, i = [], 0
    while (i := line.find("{{", i)) >= 0:
        inside = next((a for a, b in maths if a < i < b), None)
        if inside is not None and (line[i - 1].isalpha() or line[i - 1] in "^_}"):  # an argument: \\frac{{1}}, x^{{2}}
            i += 2
            continue
        depth, j = 0, i
        while j < len(line):
            if line[j] == "\\":
                j += 2
                continue
            depth += (line[j] == "{") - (line[j] == "}")
            j += 1
            if depth == 0:
                break
        body = line[i + 2:j - 2]
        if depth or line[j - 2:j] != "}}" or not body.strip():
            i += 2
            continue
        out.append((i, j, re.sub(r"^c\d+::", "", body)))
        i = j
    return out


def card_id(subject, topic, kind, front):
    return hashlib.sha1(f"{subject}/{topic}|{kind}|{front}".encode()).hexdigest()[:12]


def parse_lines(lines, subject, topic, path=""):
    """The cards in the lines of a topic file. A card's "line" is where it begins."""
    cards, section, fence = [], "", False
    i = 0
    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        i += 1
        start = i
        if line.startswith("```"):
            fence = not fence
            continue
        if fence or not line or line.startswith("<!--"):
            continue
        if re.match(r"#{1,6}(\s|$)", line):  # a heading; "#include :: …" is a card
            section = line.lstrip("#").strip() if line.startswith("##") else ""
            continue
        line = BULLET.sub("", line)

        def add(kind, front, back, n=0):
            cards.append({"id": card_id(subject, topic, kind, front if not n else f"{front}#{n}"), "subject": subject,
                          "topic": topic, "section": section, "kind": kind, "front": front, "back": back,
                          "file": path, "line": start})

        if line.startswith("Q:"):
            front, back, into = [line[2:].strip()], [], "q"
            while i < len(lines) and lines[i].strip() and not lines[i].strip().startswith("Q:"):  # the next Q: begins the next card
                l2 = lines[i].strip()
                if l2.startswith("A:"):
                    into = "a"
                    l2 = l2[2:].strip()
                (front if into == "q" else back).append(l2)
                i += 1
            if back:
                add("basic", "\n".join(front), "\n".join(back))
            continue
        m = OCCLUDE.match(line)
        if m:
            img = os.path.normpath(os.path.join(os.path.dirname(path), m.group(1)))
            box = [float(m.group(k)) for k in (2, 3, 4, 5)]
            add("image", f"{m.group(1)}#{','.join(m.group(k) for k in (2, 3, 4, 5))}", m.group(6).strip())
            cards[-1].update(img=img, box=box)
            continue
        if " ::= " in line:
            front, back = line.split(" ::= ", 1)
            add("typed", front.strip(), back.strip())
        elif " ::? " in line:
            front, back = line.split(" ::? ", 1)
            add("explain", front.strip(), back.strip())
        elif " ::: " in line:
            front, back = line.split(" ::: ", 1)
            add("basic", front.strip(), back.strip())
            add("basic", back.strip(), front.strip())
        elif " :: " in line:
            front, back = line.split(" :: ", 1)
            add("basic", front.strip(), back.strip())
        else:
            found = gaps(line)
            for n, (a, b, text) in enumerate(found, 1):
                front, at = "", 0
                for k, (a2, b2, t2) in enumerate(found, 1):
                    front += line[at:a2] + ("[…]" if k == n else t2)
                    at = b2
                inside = any(x < a < y for x, y in (m.span() for m in MATHS.finditer(line)))
                add("cloze", front + line[at:], f"${text}$" if inside else text, n)  # a gap in a formula is maths too
    return cards


_parsed = {}  # path -> (size, mtime, its cards): a command asks for the cards several times, the phone page all day


def parse_file(path, subject, topic):
    st = os.stat(path)
    key = (st.st_size, st.st_mtime_ns, subject, topic)
    if _parsed.get(path, (None,))[0] != key:
        with open(path, encoding="utf-8") as f:
            _parsed[path] = (key, parse_lines(f.read().splitlines(), subject, topic, path))
    return _parsed[path][1]


PROBLEMS = []  # files of yours that could not be read this run ("mathe/x.md: not UTF-8"): skipped, and said where it can be said


def problem(path, e):
    why = "not UTF-8 text" if isinstance(e, UnicodeDecodeError) else getattr(e, "strerror", None) or str(e)
    msg = f"{os.path.relpath(path, ROOT) if path.startswith(ROOT) else path}: {why}"
    if msg not in PROBLEMS:
        PROBLEMS.append(msg)


NOT_SUBJECTS = {"coach", "books"}  # folders in ~/doc/learn that hold something else


def parse_safe(path, subject, topic):
    """One file that cannot be read must not stop the others."""
    try:
        return parse_file(path, subject, topic)
    except (OSError, UnicodeDecodeError) as e:
        problem(path, e)
        return []


def subjects(every=False):
    """Your subjects. One you do not have yet (learn.conf: later.biologie = 2027-09-06, the day it starts) is in no list and
    no plan until then; every: with those, for what you already have of it (cards, books, files)."""
    if not os.path.isdir(ROOT):
        return []
    c, today = conf(), dt.date.today().isoformat()
    return sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)) and not d.startswith(".")
                  and d not in NOT_SUBJECTS and (every or c.get("later." + d, "") <= today))


def all_cards():
    out = []
    for s in subjects(every=True):
        for dirpath, dirs, files in os.walk(os.path.join(ROOT, s)):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("sheets", "blurts")]
            for f in sorted(files):
                if f.endswith(".md") and f not in ("topics.md", "resources.md"):
                    out += parse_safe(os.path.join(dirpath, f), s, f[:-3])
    inbox = os.path.join(ROOT, "inbox.md")
    if os.path.exists(inbox):
        out += parse_safe(inbox, "inbox", "inbox")
    seen, uniq = set(), []
    for c in out:
        if c["id"] not in seen:
            seen.add(c["id"])
            uniq.append(c)
    boxes = {}
    for c in uniq:
        if c["kind"] == "image":
            boxes.setdefault(c["img"], []).append(c["box"])
    for c in uniq:
        if c["kind"] == "image":
            c["boxes"] = boxes[c["img"]]
    return uniq


CLASS = {" ": "", "x": "done", "X": "done", ">": "now"}  # - [>] taught in class now, - [x] taught already


def topics(subject):
    """The subject's topic list: [{name, slug, matura, cls}] from topics.md (lines `- name`, `- [x] name`, `- [>] name`)."""
    out = []
    try:
        with open(os.path.join(ROOT, subject, "topics.md"), encoding="utf-8") as f:
            for line in f:
                m = re.match(r"\s*[-*]\s+(?:\[(.)\]\s+)?(.+)", line)
                if m:
                    name = m.group(2).strip()
                    matura = "[matura]" in name
                    name = name.replace("[matura]", "").strip()
                    out.append({"name": name, "slug": slug(name), "matura": matura, "cls": CLASS.get(m.group(1) or " ", "")})
    except FileNotFoundError:
        pass
    except (OSError, UnicodeDecodeError) as e:
        problem(os.path.join(ROOT, subject, "topics.md"), e)
    return out


def set_class(subject, topic, state):
    """Where school is with a topic: state "now" (- [>]), "done" (- [x]) or "" (not yet). A topic not in the list is added.
    "now" moves the subject's earlier "now" topics to "done": class moves on."""
    path = os.path.join(ROOT, subject, "topics.md")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
    except OSError:
        lines = [f"# {subject}", ""]
    box = {"now": "[>] ", "done": "[x] ", "": ""}[state]
    found = None
    for i, line in enumerate(lines):
        m = re.match(r"(\s*[-*]\s+)(?:\[(.)\]\s+)?(.+)", line)
        if not m:
            continue
        if slug(m.group(3).replace("[matura]", "")) == slug(topic):
            lines[i] = m.group(1) + box + m.group(3)
            found = m.group(3).replace("[matura]", "").strip()
        elif state == "now" and m.group(2) == ">":
            lines[i] = m.group(1) + "[x] " + m.group(3)
    if found is None:
        found = topic.replace("-", " ").capitalize()
        while lines and not lines[-1].strip():
            lines.pop()
        lines += [f"- {box}{found}", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    log("events", {"kind": "class", "subject": subject, "topic": slug(topic), "state": state})
    return found


# ------------------------------------------------------------------- logs --
def score(x):
    """A score as a number 0-100, or None: Claude sometimes writes "85", "85%" or "85/100"."""
    if isinstance(x, bool):
        return None
    if isinstance(x, str):
        m = re.fullmatch(r"\s*(-?\d+(?:[.,]\d+)?)\s*(?:%|/\s*100)?\s*", x)
        x = float(m.group(1).replace(",", ".")) if m else None
    if not isinstance(x, (int, float)) or x != x:  # x != x: NaN
        return None
    return min(100, max(0, round(x)))


def log(kind, rec, t=None):
    os.makedirs(LOG, exist_ok=True)
    rec = {"t": round(t or time.time(), 1), **rec}
    if "score" in rec:
        rec["score"] = score(rec["score"])
    path = os.path.join(LOG, f"{kind}-{DEVICE}.jsonl")
    with open(path, "ab") as f:
        if f.tell():
            with open(path, "rb") as r:
                r.seek(-1, 2)
                if r.read(1) != b"\n":  # a line cut off (power lost): it must not swallow this one
                    f.write(b"\n")
        f.write((json.dumps(rec, ensure_ascii=False) + "\n").encode())
    return rec


_logs = {}  # kind -> (the names, sizes and times of its files, the records): read once per change, not 40 times a command


def read_log(kind):
    """Every device's records of a kind, oldest first. The same list is handed out again while the files are unchanged:
    callers must not change it or its records."""
    if not os.path.isdir(LOG):
        return []
    files = sorted((e.name, e.stat().st_size, e.stat().st_mtime_ns) for e in os.scandir(LOG)
                   if e.name.startswith(kind + "-") and e.name.endswith(".jsonl"))
    if _logs.get(kind, (None,))[0] != files:
        _logs[kind] = (files, _read_log(kind, [f for f, _s, _t in files]))
    return _logs[kind][1]


def _read_log(kind, names):
    out = []
    for f in names:
        try:
            with open(os.path.join(LOG, f), encoding="utf-8", errors="replace") as fh:  # a broken byte costs its line, not the log
                lines = fh.readlines()
        except OSError:
            continue
        for line in lines:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict):
                if "score" in r:  # lines written before score() was there
                    r["score"] = score(r["score"])
                out.append(r)
    if kind == "reviews":
        gone = {(r.get("id"), r["undo"]) for r in out if r.get("undo")}  # a grade taken back (learn unrate) counts nowhere
        seen, keep = set(), []
        for r in out:  # the same grade sent twice (the phone page, before it knew better) counts once
            k = (r.get("id"), r.get("t"), r.get("undo"))
            if k not in seen and not r.get("undo") and (r.get("id"), r.get("t")) not in gone:
                keep.append(r)
            seen.add(k)
        out = keep
    return sorted(out, key=lambda r: r.get("t", 0))


QUANT = ("quant", "coding")


def in_space(subject, space):
    """The window's two halves: quant (with coding) and school (everything else, and the inbox). "" is both."""
    return not space or (bool(subject) and (subject in QUANT) == (space == "quant"))


def reviews(space=""):
    """The review log, each with its subject; of one space."""
    subject_of = {c["id"]: c["subject"] for c in all_cards()}
    out = []
    for r in read_log("reviews"):
        if r.get("id") and r.get("g") in (1, 2, 3, 4):
            sub_ = subject_of.get(r["id"]) or r.get("sub") or ""  # a card that is gone: what was noted with the grade
            if in_space(sub_, space):
                out.append(r if r.get("sub") == sub_ else {**r, "sub": sub_})
    return out


def events(space=""):
    return [e for e in read_log("events") if in_space(e.get("subject"), space)]


def unrate(cid):
    """Take back this device's last grade of a card (the log is append-only: a line that names it). True if there was one."""
    mine = os.path.join(LOG, f"reviews-{DEVICE}.jsonl")
    times = set()
    try:
        with open(mine, encoding="utf-8", errors="replace") as f:
            for ln in f:
                with contextlib.suppress(ValueError, AttributeError):  # a broken line is skipped, as read_log does
                    times.add(json.loads(ln).get("t"))
    except OSError:
        return False
    last = next((r for r in reversed(read_log("reviews")) if r.get("id") == cid and r["t"] in times), None)
    if last:
        log("reviews", {"id": cid, "undo": last["t"]})
    return bool(last)


# ------------------------------------------------------------------ FSRS-5 --
W_DEFAULT = [0.40255, 1.18385, 3.173, 15.69105, 7.1949, 0.5345, 1.4604, 0.0046, 1.54575, 0.1192, 1.01925,
             1.9395, 0.11, 0.29605, 2.2698, 0.2315, 2.9898, 0.51655, 0.6621]
DECAY, FACTOR = -0.5, 19 / 81
FORMULA = "fsrs5"  # what fsrs.json was fitted to
LEECH = 4  # forgotten this often: the card itself is the problem


def load_w():
    """The scheduler's 19 weights: fitted to your reviews (learn optimize -> fsrs.json) or FSRS-5's defaults."""
    try:
        with open(os.path.join(ROOT, "fsrs.json")) as f:
            d = json.load(f)
        w = d["w"]
        if len(w) == 19 and d.get("formula") == FORMULA:  # weights fitted before the damping (L12) fit another formula
            return [float(x) for x in w]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return list(W_DEFAULT)


W = load_w()


def retrievability(elapsed_days, s):
    return (1 + FACTOR * max(elapsed_days, 0) / s) ** DECAY  # below 0: a phone whose clock runs ahead


def interval(s, r):
    return s / FACTOR * (r ** (1 / DECAY) - 1)


def d0(g, w=None):
    w = w or W
    return min(10, max(1, w[4] - math.exp(w[5] * (g - 1)) + 1))


def step(st, g, t, r_want, w=None):
    """One review (grade 1 again, 2 hard, 3 good, 4 easy) at time t; returns the new state."""
    W = w or globals()["W"]  # noqa: N806
    if st is None or st.get("s") is None:
        s, d = W[g - 1], d0(g, W)
        lapses = 0
    else:
        elapsed = (t - st["last"]) / DAY
        s, d, lapses = st["s"], st["d"], st["lapses"]
        if elapsed < 0.5:  # the same day: short-term stability
            s = s * math.exp(W[17] * (g - 3 + W[18]))
        else:
            r = retrievability(elapsed, s)
            if g == 1:
                s = min(s, W[11] * d ** -W[12] * ((s + 1) ** W[13] - 1) * math.exp(W[14] * (1 - r)))
                lapses += 1
            else:
                s = s * (1 + math.exp(W[8]) * (11 - d) * s ** -W[9] * (math.exp(W[10] * (1 - r)) - 1)
                         * (W[15] if g == 2 else 1) * (W[16] if g == 4 else 1))
        d = d - W[6] * (g - 3) * (10 - d) / 9  # FSRS-5's linear damping: near 10 it moves less
        d = W[7] * d0(4, W) + (1 - W[7]) * d
        d = min(10, max(1, d))
    s = max(s, 0.01)
    if g == 1:
        due = t + 5 * 60  # again: back in this session
    else:
        due = t + max(1, min(36500, round(interval(s, r_want)))) * DAY
    return {"s": s, "d": d, "last": t, "due": due, "lapses": lapses,
            "reps": (st or {}).get("reps", 0) + 1, "first": (st or {}).get("first", t), "g": g}


_states = {}


def states():
    """Card id -> state, from every device's review log (replayed once per change of the log)."""
    r_want = float(conf()["retention"])
    revs = read_log("reviews")
    key = (id(revs), r_want, tuple(W))
    if _states.get("key") != key:
        st = {}
        for rv in revs:
            if rv.get("id") and rv.get("g") in (1, 2, 3, 4):
                st[rv["id"]] = step(st.get(rv["id"]), rv["g"], rv["t"], r_want)
        _states.update(key=key, st=st)
    return dict(_states["st"])


def day_start(t=None):
    d = dt.datetime.fromtimestamp(t or NOW)
    d -= dt.timedelta(days=d.hour < 4)  # a day ends at 4 am, by the clock on the wall (summer time or not)
    return dt.datetime(d.year, d.month, d.day, 4).timestamp()


def is_due(s):
    """A card graded again is due when its minutes are up; any other on the whole day it falls on (a day from 4 to 4),
    not only from the hour of its last review: else what was studied in the evening is missing in the afternoon."""
    return s["due"] <= NOW if s.get("g") == 1 else s["due"] < day_start() + DAY


def due_at(s):
    """When a card is due, as is_due counts it."""
    return s["due"] if s.get("g") == 1 else day_start(s["due"])


def queue(where="", cards=None, st=None, limit_new=True, cram=False):
    """Cards to review now: due ones (most overdue first), then new ones up to today's allowance.
    The allowance shrinks while many cards are due (cap). cram: every card of `where`, the least sure first (before a test)."""
    cards = cards if cards is not None else all_cards()
    st = st if st is not None else states()
    off = suspended()
    pick = [c for c in cards if match(c, where) and c["id"] not in off]
    if cram:
        seen = sorted((c for c in pick if c["id"] in st and (st[c["id"]]["last"] < NOW - 1800 or st[c["id"]]["g"] == 1)),  # not the ones just done well
                      key=lambda c: retrievability((NOW - st[c["id"]]["last"]) / DAY, st[c["id"]]["s"]))
        return seen, [c for c in pick if c["id"] not in st]
    due = sorted((c for c in pick if c["id"] in st and is_due(st[c["id"]])), key=lambda c: due_at(st[c["id"]]))
    new = [c for c in pick if c["id"] not in st]
    if limit_new:
        new = new[:new_allowance(st)]
    return due, new


def new_allowance(st=None):
    """New cards still allowed today: `new` a day, fewer while the due pile is near `cap`."""
    st = st if st is not None else states()
    c = conf()
    today = day_start()
    started = sum(1 for v in st.values() if v["first"] >= today)
    off = suspended()
    due = sum(1 for k, v in st.items() if is_due(v) and k not in off)
    room = int(c["cap"]) - due
    return max(0, min(int(c["new"]) - started, room // 4))


def suspended():
    """Card ids set aside (learn suspend <id>; learn unsuspend <id>), from the event log."""
    off = set()
    for ev in read_log("events"):
        if ev.get("kind") == "suspend":
            off.add(ev.get("id"))
        elif ev.get("kind") == "unsuspend":
            off.discard(ev.get("id"))
    return off


def human_days(d):
    if d < 1 / 24:
        return f"{max(1, round(d * 1440))}m"
    if d < 1:
        return f"{round(d * 24)}h"
    if d < 30:
        return f"{round(d)}d"
    if d < 365:
        return f"{d / 30:.1f}mo".replace(".0mo", "mo")
    return f"{d / 365:.1f}y"


def next_up(where="", cram=False):
    """What review shows next: (the queue, due, new). When nothing else is left, the cards just graded "again" whose minutes
    are nearly up come back (as Anki does): else the last ones failed are never answered."""
    cards, st = all_cards(), states()
    due, new = queue(where, cards, st, cram=cram)
    q = due + new
    if cram:  # the ones just failed last, the rest first
        q.sort(key=lambda c: st.get(c["id"], {}).get("g") == 1 and st[c["id"]]["last"] >= NOW - 1800)
    else:
        off, have = suspended(), {c["id"] for c in q}
        q += sorted((c for c in cards if match(c, where) and c["id"] not in off and c["id"] not in have and c["id"] in st
                     and st[c["id"]]["g"] == 1 and st[c["id"]]["due"] <= NOW + 1200), key=lambda c: st[c["id"]]["due"])
    return q, due, new


def preview(card_id, st=None):
    """What each grade would do: {1: '5m', 2: '2d', 3: '9d', 4: '21d'}."""
    st = st if st is not None else states()
    r_want = float(conf()["retention"])
    cur = st.get(card_id)
    return {g: human_days((step(cur, g, NOW, r_want)["due"] - NOW) / DAY) for g in (1, 2, 3, 4)}


def match(c, where):
    if not where:
        return True
    if where.startswith("@"):  # a whole space: @school, @quant
        return in_space(c["subject"], where[1:])
    s, _, t = where.partition("/")
    return c["subject"] == s and (not t or c["topic"] == t or c["topic"] == slug(t))


# ----------------------------------------------------------------- mastery --
def mastery(cards=None, st=None):
    """(subject, topic) -> {m: 0-100 or None, cards, due, seen, score}: how well you know it now.
    Cards count by how likely you remember them today; blurts, sheets and Feynman checks by their score,
    fading over 30 days."""
    cards = cards if cards is not None else all_cards()
    st = st if st is not None else states()
    out = {}
    for c in cards:
        k = (c["subject"], c["topic"])
        e = out.setdefault(k, {"cards": 0, "seen": 0, "due": 0, "rs": [], "scores": []})
        e["cards"] += 1
        s = st.get(c["id"])
        if s:
            e["seen"] += 1
            e["rs"].append(retrievability((NOW - s["last"]) / DAY, s["s"]))
            if is_due(s):
                e["due"] += 1
    streak = {}
    for ev in read_log("events"):
        if ev.get("score") is None or not ev.get("subject"):
            continue
        k = (ev["subject"], ev.get("topic") or "")
        e = out.setdefault(k, {"cards": 0, "seen": 0, "due": 0, "rs": [], "scores": []})
        age = max(0, (NOW - ev["t"]) / DAY)
        streak[k] = streak.get(k, 0) + 1 if ev["score"] >= 70 else 0
        # what was known then fades like a card, as fast as topic_due brings it back; the weight only says how much it
        # counts beside newer work, and never reaches 0: a topic once done is never "not started" again
        e["scores"].append((ev["score"] * retrievability(age, spacing(ev["score"], streak[k])), max(math.exp(-age / 30), 0.02)))
    for e in out.values():
        parts, weights = [], []
        if e["rs"]:
            parts.append(100 * sum(e["rs"]) / len(e["rs"]) * e["seen"] / max(e["cards"], 1))
            weights.append(1.0)
        for sc, w in e["scores"][-3:]:
            parts.append(sc * w)
            weights.append(w)
        e["m"] = round(sum(parts) / sum(weights)) if weights else None
        e["score"] = e["scores"][-1][0] if e["scores"] else None
        del e["rs"], e["scores"]
    return out


SCORED = ("blurt", "feynman", "sheet", "exam", "pretest", "essay", "translate", "quiz")


def spacing(sc, n):
    """Days until a topic with this score (n good ones in a row) is due again: a weak one in 2 days, a good one in a week or
    two, doubling while you keep it up."""
    return (2 if sc < 50 else 4 if sc < 70 else 7 if sc < 85 else 12) * 2 ** min(max(n - 1, 0), 4)


def topic_due():
    """(subject, topic) -> {due, score, n}: when a topic is due for another blurt or sheet. Spaced like cards:
    a weak score brings it back in 2 days, a good one in a week or two, doubling while you keep it up."""
    out = {}
    for ev in read_log("events"):
        if ev.get("kind") in SCORED and ev.get("score") is not None and ev.get("topic") and ev.get("subject"):
            e = out.setdefault((ev["subject"], ev["topic"]), {"n": 0})
            sc = ev["score"]
            e["n"] = e["n"] + 1 if sc >= 70 else 0
            e.update(score=sc, last=ev["t"], due=day_start(ev["t"] + spacing(sc, e["n"]) * DAY))  # the whole day, as cards
    return out


def by_hour(space=""):
    """When in the day you remember best: per 3-hour slot, reviews of cards seen a day or more before and how many
    you knew (last 60 days). [{h: 6, n, ok}] for 6-9, 9-12, ... A slot needs about 30 reviews to mean anything."""
    last, slots = {}, {}  # only the time of the card's review before is needed, no replay
    for rv in reviews(space):
        prev = last.get(rv["id"])
        if prev and rv["t"] - prev > 0.5 * DAY and rv["t"] > NOW - 60 * DAY:
            h = dt.datetime.fromtimestamp(rv["t"]).hour // 3 * 3
            e = slots.setdefault(h, [0, 0])
            e[0] += 1
            e[1] += rv["g"] > 1
        last[rv["id"]] = rv["t"]
    return [{"h": h, "n": slots.get(h, [0, 0])[0], "ok": round(100 * slots[h][1] / slots[h][0]) if slots.get(h, [0])[0] else None}
            for h in range(0, 24, 3)]


def calibration(space=""):
    """How sure you said you were before the answer (1 unsure, 2 fairly, 3 sure) against how often you knew it."""
    by = {1: [0, 0], 2: [0, 0], 3: [0, 0]}
    for rv in reviews(space):
        c = rv.get("conf")
        if c in by:
            by[c][0] += 1
            by[c][1] += rv.get("g", 1) > 1
    return {k: {"n": n, "ok": round(100 * ok / n) if n else None} for k, (n, ok) in by.items()}


def leeches(cards=None, st=None):
    cards = cards if cards is not None else all_cards()
    st = st if st is not None else states()
    return [dict(c, lapses=st[c["id"]]["lapses"]) for c in cards if c["id"] in st and st[c["id"]]["lapses"] >= LEECH]


def history(days=90, space=""):
    """Per day (oldest first): reviews, remembered % of the ones after a gap, minutes spent reviewing."""
    base = day_start() - (days - 1) * DAY
    out = [{"day": dt.date.fromtimestamp(base + i * DAY + 3600).isoformat(), "n": 0, "ok": 0, "checked": 0, "secs": 0}
           for i in range(days)]
    last = {}
    for rv in reviews(space):
        prev = last.get(rv["id"])
        i = int((rv["t"] - base) // DAY)
        if 0 <= i < days:
            e = out[i]
            e["n"] += 1
            e["secs"] += min(rv.get("s") or 0, 300)
            if prev and rv["t"] - prev > 0.5 * DAY:
                e["checked"] += 1
                e["ok"] += rv["g"] > 1
        last[rv["id"]] = rv["t"]
    for e in out:
        e["ret"] = round(100 * e["ok"] / e["checked"]) if e["checked"] else None
        e["min"] = round(e["secs"] / 60)
        del e["secs"]
    return out


ACHIEVEMENTS = [  # id, name, how
    ("first", "First steps", "your first review"),
    ("r100", "Hundred", "100 reviews"),
    ("r1000", "Thousand", "1000 reviews"),
    ("r10000", "Ten thousand", "10000 reviews"),
    ("s7", "A week", "a 7-day streak"),
    ("s30", "A month", "a 30-day streak"),
    ("s100", "Unbroken", "a 100-day streak"),
    ("blurt90", "Clear head", "a blurt with 90% or more"),
    ("feynman", "Teacher", "a Feynman check with 80% or more"),
    ("exam", "Examiner", "a mock Matura marked"),
    ("exam1", "Sehr gut", "a mock Matura with Note 1"),
    ("essay5", "Writer", "5 essays marked"),
    ("math40", "Quick maths", "40 right in the 120-second drill"),
    ("mm", "Market maker", "a market-making game with a profit"),
    ("deep", "Deep work", "6 plan blocks done in one day"),
    ("calib", "Calibrated", "50 'sure' answers, 90% of them right"),
    ("mature100", "Long memory", "100 cards remembered for 3 weeks or more"),
    ("dsa25", "Grinder", "25 coding problems solved"),
]


def achievements():
    revs = read_log("reviews")
    evs = read_log("events")
    pr = progress()
    rs = retention_stats()
    cal = calibration()[3]
    blocks_by_day = {}
    for e in evs:
        if e.get("kind") == "block":
            d = dt.date.fromtimestamp(e["t"]).isoformat()
            blocks_by_day[d] = blocks_by_day.get(d, 0) + 1
    kinds = lambda k, f=lambda e: True: [e for e in evs if e.get("kind") == k and f(e)]  # noqa: E731
    have = {
        "first": len(revs) >= 1, "r100": len(revs) >= 100, "r1000": len(revs) >= 1000, "r10000": len(revs) >= 10000,
        "s7": pr["best"] >= 7, "s30": pr["best"] >= 30, "s100": pr["best"] >= 100,
        "blurt90": bool(kinds("blurt", lambda e: (e.get("score") or 0) >= 90)),
        "feynman": bool(kinds("feynman", lambda e: (e.get("score") or 0) >= 80)),
        "exam": bool(kinds("exam-result")), "exam1": bool(kinds("exam-result", lambda e: str(e.get("grade", "")).startswith("1"))),
        "essay5": len(kinds("essay")) >= 5,
        "math40": bool(kinds("drill", lambda e: e.get("topic") == "mental-math" and (e.get("n") or 0) >= 40)),
        "mm": bool(kinds("drill", lambda e: e.get("topic") == "market-making" and (e.get("n") or 0) > 0)),
        "deep": max(blocks_by_day.values(), default=0) >= 6,
        "calib": cal["n"] >= 50 and (cal["ok"] or 0) >= 90,
        "mature100": rs["mature"] >= 100,
        "dsa25": len({e.get("name") for e in kinds("problem", lambda e: (e.get("score") or 0) >= 100)}) >= 25,
    }
    return [{"id": i, "name": n, "how": h, "got": have.get(i, False)} for i, n, h in ACHIEVEMENTS]


def school_year(day=None):
    """The day the school year began (1 September) that a day is in."""
    d = day or dt.date.today()
    return dt.date(d.year - (d.month < 9), 9, 1)


def marks(every=False):
    """School marks (learn marks add) of this school year: per subject the entries and the weighted average (1 best, 5 worst).
    every: those of the years before too."""
    since = 0 if every else dt.datetime.combine(school_year(), dt.time()).timestamp()
    gone = {e.get("rm") for e in read_log("marks") if e.get("rm")}
    out = {}
    for e in read_log("marks"):
        if e.get("rm") or e["t"] in gone or not e.get("subject") or e["t"] < since:
            continue
        out.setdefault(e["subject"], []).append(e)
    res = {}
    for s_, es in out.items():
        w = sum(e.get("weight", 1) for e in es)
        avg = sum(e["grade"] * e.get("weight", 1) for e in es) / w if w else None
        res[s_] = {"entries": es, "avg": round(avg, 2) if avg else None, "weight": w}
    return res


def need_for(subject, target, weight=1):
    """The mark the next entry (of this weight) needs so the average reaches the target (or better)."""
    m = marks().get(subject)
    if not m:
        return None
    total = sum(e["grade"] * e.get("weight", 1) for e in m["entries"])
    return round((target * (m["weight"] + weight) - total) / weight, 2)


def library():
    """What you made: sheets, mock exams, essays, blurts, resources, coach notes, topic files."""
    out = []
    for sub in subjects(every=True):
        d = os.path.join(ROOT, sub)
        for kind in ("sheets", "exams", "essays", "blurts"):
            k = os.path.join(d, kind)
            if os.path.isdir(k):
                names = sorted(os.listdir(k))
                for f in names:
                    if (f.endswith(".md") and f[:-3] + ".pdf" in names) or f.endswith("-antwort.txt"):
                        continue  # the PDF stands for it
                    out.append({"kind": kind, "subject": sub, "name": f, "path": os.path.join(k, f),
                                "t": os.path.getmtime(os.path.join(k, f))})
        if os.path.exists(os.path.join(d, "resources.md")):
            out.append({"kind": "resources", "subject": sub, "name": "resources.md", "path": os.path.join(d, "resources.md"),
                        "t": os.path.getmtime(os.path.join(d, "resources.md"))})
        for f in sorted(os.listdir(d)):
            if f.endswith(".md") and f not in ("topics.md", "resources.md"):
                out.append({"kind": "notes", "subject": sub, "name": f, "path": os.path.join(d, f), "t": os.path.getmtime(os.path.join(d, f))})
    cd = os.path.join(ROOT, "coach")
    if os.path.isdir(cd):
        for f in sorted(os.listdir(cd)):
            out.append({"kind": "coach", "subject": "", "name": f, "path": os.path.join(cd, f), "t": os.path.getmtime(os.path.join(cd, f))})
    return sorted(out, key=lambda e: -e["t"])


def calendars():
    """khal's calendars (folder names); the one for tests: learn.conf calendar = …, else home/school-like, else the first."""
    try:
        out = subprocess.run(["khal", "printcalendars"], capture_output=True, text=True, timeout=10).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return [], None
    pref = conf().get("calendar", "")
    pick = pref if pref in out else next((c for c in out if c.lower() in ("schule", "school", "home", "personal", "privat")), out[0] if out else None)
    return out, pick


def add_test(date, subject, topics_text="", kind="SA"):
    cals, cal = calendars()
    if not cal:
        return False, "no calendar (khal printcalendars)"
    title = f"{subject.capitalize() if subject != 'mathe' else 'Mathe'} {kind}"
    d = dt.date.fromisoformat(date)
    if any(e["date"] == date and e["title"].casefold() == title.casefold() for e in calendar_events(max(60, (d - dt.date.today()).days), fresh=True)):
        return False, f"{title} on {d:%d.%m.%Y} is in the calendar already"
    p = None
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"):  # khal reads dates in its configured format
        args = ["khal", "new", "-a", cal, d.strftime(fmt), title] + (["::", topics_text] if topics_text else [])
        p = subprocess.run(args, capture_output=True, text=True)
        if p.returncode == 0 and "Could not parse" not in p.stderr:
            return True, f"{title} on {d:%d.%m.%Y} in the calendar '{cal}'"
    return False, (p.stderr or p.stdout).strip()[:300]


def focus_left():
    """Minutes left in the running focus block (bin/focus keeps its end time), or 0."""
    try:
        with open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "hub-focus")) as f:
            return max(0, (int(f.read().strip()) - time.time()) / 60)
    except (OSError, ValueError):
        return 0


def drill_best():
    """Best and last result per drill (mental maths kinds, 80-in-8, market making)."""
    out = {}
    for ev in read_log("events"):
        if ev.get("kind") == "drill" and ev.get("n") is not None:
            k = ev.get("topic", "")
            e = out.setdefault(k, {"best": 0, "last": 0, "runs": 0})
            e["best"] = max(e["best"], ev["n"])
            e["last"] = ev["n"]
            e["runs"] += 1
    return out


def optimize(log_=print, passes=30):
    """Fit the scheduler's weights to your reviews: the log-loss of 'would you remember it' at every review
    after a gap of half a day or more, by coordinate search. Saves fsrs.json only when it predicts better."""
    seqs = {}
    for rv in read_log("reviews"):
        if rv.get("g") in (1, 2, 3, 4) and rv.get("id"):
            seqs.setdefault(rv["id"], []).append(rv)
    seqs = [v for v in seqs.values() if len(v) > 1]

    def loss(w):
        tot, n = 0.0, 0
        for seq in seqs:
            st = None
            for rv in seq:
                if st is not None:
                    el = (rv["t"] - st["last"]) / DAY
                    if el >= 0.5:
                        r = min(max(retrievability(el, st["s"]), 1e-4), 1 - 1e-4)
                        tot -= math.log(r) if rv["g"] > 1 else math.log(1 - r)
                        n += 1
                st = step(st, rv["g"], rv["t"], 0.9, w)
        return (tot / n if n else float("inf")), n

    w = list(W)
    best, n = loss(w)
    start = best
    if n < 200:
        return {"ok": False, "n": n, "why": f"only {n} reviews after a gap so far; about 1000 make a good fit"}
    h = 0.2
    for p in range(passes):
        better = False
        for i in range(19):
            for f in (1 + h, 1 - h):
                trial = list(w)
                trial[i] = max(1e-4, w[i] * f)
                if i < 4:
                    trial[i] = min(trial[i], 365)
                lo, _ = loss(trial)
                if lo < best - 1e-6:
                    w, best, better = trial, lo, True
                    break
        log_(f"  pass {p + 1}: log-loss {best:.4f}")
        if not better:
            h /= 2
            if h < 0.01:
                break
    res = {"ok": best < start, "n": n, "before": round(start, 4), "after": round(best, 4), "w": [round(x, 5) for x in w]}
    if best < start:
        with open(os.path.join(ROOT, "fsrs.json"), "w") as f:
            json.dump({"w": res["w"], "formula": FORMULA, "fitted": dt.date.today().isoformat(), "reviews": n,
                       "logloss": {"default_or_old": res["before"], "now": res["after"]}}, f, indent=1)
    return res


def topic_table(subject, mast=None):
    """Every topic of a subject: the list in topics.md, plus topic files not in it."""
    mast = mast if mast is not None else mastery()
    rows, seen = [], set()
    for t in topics(subject):
        e = mast.get((subject, t["slug"])) or mast.get((subject, t["name"])) or {}
        rows.append({"subject": subject, **t, **{k: e.get(k) for k in ("m", "cards", "due", "seen", "score")}})
        seen.add(t["slug"])
    for (s, top), e in sorted(mast.items()):
        if s == subject and top and top not in seen and slug(top) not in seen:
            rows.append({"subject": s, "name": top, "slug": top, "matura": False, "cls": "",
                         **{k: e.get(k) for k in ("m", "cards", "due", "seen", "score")}})
    return rows


# ------------------------------------------------------------- xp, streak --
BOOKKEEPING = {"nolesson", "draft", "class", "suspend", "unsuspend", "seed", "vocab", "follow"}  # events that are not studying: no xp, no streak
XP = {"review": 1, "blurt": 15, "feynman": 15, "sheet": 25, "grade": 3, "drill": 10, "tutor": 15, "block": 5, "problem": 10, "translate": 15,
      "lesson": 10, "quiz": 15, "prep-chat": 2}


def progress(space=""):
    days, xp = {}, 0
    for rv in reviews(space):
        d = dt.date.fromtimestamp(day_start(rv["t"]) + 3600).isoformat()
        days[d] = days.get(d, 0) + 1
        xp += 1 + (rv.get("g", 1) >= 3)
    for ev in events(space):
        if ev.get("kind") in BOOKKEEPING:
            continue
        d = dt.date.fromtimestamp(day_start(ev["t"]) + 3600).isoformat()
        days[d] = days.get(d, 0) + 10
        xp += XP.get(ev.get("kind"), 5) + round((ev.get("score") or 0) / 10)
    today = dt.date.fromtimestamp(day_start() + 3600)
    streak, d = 0, today
    if days.get(d.isoformat(), 0) < 10:  # today not done yet: the streak still counts up to yesterday
        d -= dt.timedelta(days=1)
    while days.get(d.isoformat(), 0) >= 10:
        streak += 1
        d -= dt.timedelta(days=1)
    best, run = 0, 0
    for i in range(400):
        x = today - dt.timedelta(days=i)
        run = run + 1 if days.get(x.isoformat(), 0) >= 10 else 0
        best = max(best, run)
    level = int(math.sqrt(xp / 50)) + 1
    return {"xp": xp, "level": level, "next": 50 * level * level, "this": 50 * (level - 1) ** 2, "streak": streak,
            "best": best, "today": days.get(today.isoformat(), 0) >= 10, "days": days}


def retention_stats(st=None, space=""):
    """How often you remembered a card that was due after a day or more (last 30 days), and reviews a day ahead."""
    last, ok, n = {}, 0, 0
    for rv in reviews(space):
        prev = last.get(rv["id"])
        if prev and rv["t"] - prev > 0.5 * DAY and rv["t"] > NOW - 30 * DAY:
            n += 1
            ok += rv["g"] > 1
        last[rv["id"]] = rv["t"]
    if st is None:
        st = {k: v for k, v in states().items() if k in last}
    fc = [0] * 7
    base = day_start()
    for v in st.values():
        i = int((v["due"] - base) // DAY)
        if i <= 0:
            fc[0] += 1
        elif i < 7:
            fc[i] += 1
    return {"retention": round(100 * ok / n) if n else None, "checked": n, "forecast": fc,
            "learned": len(st), "mature": sum(1 for v in st.values() if v["s"] >= 21)}


def tracked(days=7):
    """Minutes per subject from timewarrior's focus blocks (focus <min> <subject>)."""
    try:
        out = subprocess.run(["timew", "export", f":{'week' if days == 7 else 'day'}" if days in (1, 7) else f"{days}d"],
                             capture_output=True, text=True, timeout=10).stdout
        data = json.loads(out or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    res = {}
    for iv in data:
        tags = [t for t in iv.get("tags", []) if t != "focus"]
        if not tags:
            continue
        a = dt.datetime.strptime(iv["start"], "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc).timestamp()
        b = (dt.datetime.strptime(iv["end"], "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc).timestamp()
             if "end" in iv else NOW)
        res[tags[0]] = res.get(tags[0], 0) + (b - a) / 60
    return {k: round(v) for k, v in res.items()}


# ------------------------------------------------------------------ errors --
WHY = ("concept", "memory", "careless", "method", "time")


def add_error(what, why="", subject="", topic="", source="you"):
    return log("errors", {"what": what, "why": why if why in WHY else "", "subject": subject, "topic": topic, "source": source})


# -------------------------------------------------------------- calendar --
# a test: "Schularbeit", "SA", "Mathetest", but not "Protest", "latest" or "Attest"
TESTWORDS = re.compile(r"schularbeit|\bsa\b|\b(?!(?:pro|at|la|con|grea|de)tests?\b)\w*tests?\b|prüfung|pruefung|klausur|quiz|wiederholung|matura"
                       r"|\bexams?\b|ssa|\bpü\b", re.I)
KHAL = os.path.expanduser("~/.cache/learn/khal.json")


def subject_of(title, text=""):
    """Which subject a calendar entry is: its title first, long names before short ones; in the description only long ones
    ("Kapitel 3 d und e" is no Deutsch test). A long name may begin a word: "Matheschularbeit"."""
    names = [(n, s_) for s_, (_l, ns) in SUBJECTS.items() for n in ns.split()]

    def find(where, pick):
        where = where.lower()
        for n, s_ in pick:
            if re.search(rf"(?<![a-zäöüß]){re.escape(n)}(?![a-zäöüß])", where) or (
                    len(n) > 3 and re.search(rf"(?<![a-zäöüß]){re.escape(n)}(?=schularbeit|test|prüfung|wiederholung|klausur|quiz)", where)):
                return s_
        return ""
    long_ = [x for x in names if len(x[0]) > 2]
    return find(title, long_) or find(title, [x for x in names if len(x[0]) <= 2]) or find(text, long_)


def khal_dirs():
    """The folders khal reads its calendars from (its config's path = lines), or [] if that cannot be told."""
    import glob
    cfg = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "khal", "config")
    try:
        with open(cfg, encoding="utf-8") as f:
            paths = re.findall(r"(?m)^\s*path\s*=\s*(.+?)\s*$", f.read())
    except OSError:
        return []
    return sorted(d for p in paths for d in glob.glob(os.path.expanduser(p)) if os.path.isdir(d))


def khal_sig(dirs):
    """What changes when an event is added, changed or deleted in those folders."""
    out = []
    for d in dirs:
        try:
            es = list(os.scandir(d))
            out.append([d, os.stat(d).st_mtime_ns, len(es), max((e.stat().st_mtime_ns for e in es), default=0)])
        except OSError:
            out.append([d, 0, 0, 0])
    return out


def calendar_events(days=60, fresh=False):
    """[{date, title, description, uid, calendar}] of khal from today on. khal takes about 0.4 s: the list is kept in
    ~/.cache/learn/khal.json for the day, while the calendar folders are unchanged."""
    today, dirs = dt.date.today().isoformat(), khal_dirs()
    sig = khal_sig(dirs) if dirs else None
    want = max(days, 60)
    if sig and not fresh:
        try:
            with open(KHAL, encoding="utf-8") as f:
                c = json.load(f)
            if c["day"] == today and c["sig"] == sig and c["days"] >= days:
                return [e for e in c["events"] if (dt.date.fromisoformat(e["date"]) - dt.date.today()).days <= days]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    try:
        out = subprocess.run(["khal", "list", "--once", "today", f"{want}d"] + [x for k in ("uid", "start-date-long", "title", "description", "calendar")
                                                                                for x in ("--json", k)],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    events = []
    for line in out.splitlines():  # one JSON list per day; a description's lines stay inside it
        try:
            day = json.loads(line)
        except ValueError:
            continue
        for e in day if isinstance(day, list) else []:
            when = parse_date(str(e.get("start-date-long") or ""))
            if when:
                events.append({"date": when.isoformat(), "title": str(e.get("title") or "").strip(), "description": str(e.get("description") or ""),
                               "uid": str(e.get("uid") or ""), "calendar": str(e.get("calendar") or "")})
    if sig:
        with contextlib.suppress(OSError):
            os.makedirs(os.path.dirname(KHAL), exist_ok=True)
            with open(KHAL + ".new", "w", encoding="utf-8") as f:
                json.dump({"day": today, "sig": sig, "days": want, "events": events}, f, ensure_ascii=False)
            os.replace(KHAL + ".new", KHAL)
    return [e for e in events if (dt.date.fromisoformat(e["date"]) - dt.date.today()).days <= days]


def tests(days=21, hidden=False):
    """Upcoming tests from khal and WebUntis: [{date, days, title, subject, topics, key, own}]. own: an entry of your calendar
    (learn test edit|rm change it), not one of WebUntis, whose changes are kept in planner.json under its key (title, date,
    subject, note; `hidden`: removed here). hidden: only the hidden ones."""
    import planner
    res = []
    for e in calendar_events(days):
        if not TESTWORDS.search(e["title"]):
            continue
        when = dt.date.fromisoformat(e["date"])
        subj = subject_of(e["title"], e["description"])
        text = f"{e['title']} {e['description']}".lower()
        tps = [t["slug"] for t in topics(subj) if t["name"].lower() in text] if subj else []
        res.append({"date": e["date"], "days": (when - dt.date.today()).days, "title": e["title"], "subject": subj, "topics": tps, "own": True,
                    "note": " ".join(e["description"].split())})
    for t in planner.school_tests(days):
        text = t.pop("text")
        tps = [x["slug"] for x in topics(t["subject"]) if x["name"].lower() in text.lower()] if t["subject"] else []
        same = next((x for x in res if t["subject"] and (x["date"], x["subject"]) == (t["date"], t["subject"])), None)
        if same:  # you put it into the calendar too
            same["topics"] = same["topics"] or tps
            same.update(note=t["note"], src=t["src"])
        else:
            res.append({**t, "topics": tps, "own": False})
    chosen = planner.load()["tests"]  # topics picked on the Planner page, and what you changed of a test
    for t in res:
        t["key"] = planner.key(t)  # stays what it was: the changes are kept under it
        c = chosen.get(t["key"]) or {}
        t.update({f: c[f] for f in ("title", "date", "subject", "note") if isinstance(c.get(f), str) and (c[f] or f == "note")})
        t["days"] = (dt.date.fromisoformat(t["date"]) - dt.date.today()).days
        t["hidden"] = bool(c.get("hidden"))
        t["topics"] = c.get("topics") or t["topics"]
    res = sorted((t for t in res if t["hidden"] == hidden and (hidden or t["days"] >= 0)), key=lambda t: t["date"])
    seen, uniq = set(), []
    for t in res:
        if (t["date"], t["title"]) not in seen:
            seen.add((t["date"], t["title"]))
            uniq.append(t)
    return uniq


def readiness(t, target=0.85, cards=None, st=None):
    """How much of a test's cards you would remember on its day, if you studied nothing more: {pct, cards, need, where, target}.
    A card never studied counts 0. need: how many of the weakest you would review (each then about 0.9 on the day) to reach
    target. None when the test has no subject or no cards."""
    if not t.get("subject"):
        return None
    cards = cards if cards is not None else all_cards()
    st = st if st is not None else states()
    off, tops = suspended(), set(t.get("topics") or ())
    mine = [c for c in cards if c["subject"] == t["subject"] and c["id"] not in off and (not tops or c["topic"] in tops)]
    if not mine:
        return None
    ahead = max(0, t.get("days", 0))
    rs = sorted(retrievability((NOW - st[c["id"]]["last"]) / DAY + ahead, st[c["id"]]["s"]) if c["id"] in st else 0.0 for c in mine)
    total, need = sum(rs), 0
    while need < len(rs) and total / len(rs) < target:
        total += max(0.0, 0.9 - rs[need])
        need += 1
    where = t["subject"] + (f"/{next(iter(tops))}" if len(tops) == 1 else "")
    return {"pct": round(100 * sum(rs) / len(rs)), "cards": len(rs), "need": need, "where": where, "target": round(100 * target)}


def own_test(key):
    """The calendar file of one of your tests (by its key): (path, its text), or a reason why it cannot be changed here."""
    e = next((e for e in calendar_events(400, fresh=True) if f"{e['date']}|{e['title']}" == key and TESTWORDS.search(e["title"])), None)
    if not e:
        return None, "no such test in your calendar (one of WebUntis is changed there)"
    for d in khal_dirs():
        if os.path.basename(d.rstrip("/")) != e["calendar"]:
            continue
        for f in sorted(os.listdir(d)):
            path = os.path.join(d, f)
            try:
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
            except (OSError, UnicodeDecodeError):
                continue
            if re.search(rf"(?m)^UID:{re.escape(e['uid'])}\r?$", text.replace("\r\n ", "").replace("\n ", "")):
                if re.search(r"(?m)^(RRULE|RECURRENCE-ID)[:;]", text) or text.count("BEGIN:VEVENT") > 1:
                    return None, "it repeats: change it in the calendar itself"
                return path, text
    return None, "its calendar file was not found"


def ics_text(v):
    return v.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_fold(ln):
    """A line of at most 75 bytes, the rest on lines that begin with a space (never inside a letter)."""
    out, cur = [], ""
    for ch in ln:
        if len((cur + ch).encode()) > (75 if not out else 74):
            out.append(cur)
            cur = ""
        cur += ch
    return "\r\n ".join(out + [cur])


def edit_test(key, title=None, day=None, subject=None, note=None):
    """A test changed: one of your calendar in its file (title, day: its times stay; note: the description), one of WebUntis
    in planner.json under its key; subject in planner.json for both. The topics chosen for it go along."""
    import planner
    path, text = own_test(key)
    if not path:
        if not any(t["key"] == key for t in tests(400) + tests(400, hidden=True)):
            return False, f"no test {key}"
        with planner.change() as d:
            c = d["tests"].setdefault(key, {})
            for f, v in (("title", title), ("date", day.isoformat() if day else None), ("subject", subject), ("note", note)):
                if v is not None:
                    c[f] = v.strip()
        return True, "changed here (WebUntis keeps its own)"
    old_day, old_title = dt.date.fromisoformat(key[:10]), key[11:]
    shift = (day - old_day).days if day else 0
    title = title.strip() if title and title.strip() else old_title
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = re.sub(r"\r?\n[ \t]", "", text).splitlines()  # unfolded
    out, inside, seq = [], False, False
    for ln in lines:
        if ln.startswith("BEGIN:VEVENT"):
            inside = True
        elif ln.startswith("END:VEVENT"):
            if not seq:
                out.append("SEQUENCE:1")
            if title != old_title:
                out.append("SUMMARY:" + ics_text(title))
            if note is not None and note.strip():
                out.append("DESCRIPTION:" + ics_text(note.strip()))
            inside = False
        elif inside:  # only the event: a time zone has its own DTSTART
            m = re.match(r"(DTSTART|DTEND)([^:]*):(\d{8})(.*)$", ln)
            if m:
                d = dt.datetime.strptime(m.group(3), "%Y%m%d").date() + dt.timedelta(days=shift)
                ln = f"{m.group(1)}{m.group(2)}:{d:%Y%m%d}{m.group(4)}"
            elif re.match(r"(DTSTAMP|LAST-MODIFIED)[:;]", ln):
                ln = ln.split(":", 1)[0] + ":" + now
            elif ln.startswith("SEQUENCE:"):
                seq = True
                ln = f"SEQUENCE:{int(ln[9:].strip() or 0) + 1}"
            elif (title != old_title and re.match(r"SUMMARY[:;]", ln)) or (note is not None and re.match(r"DESCRIPTION[:;]", ln)):
                continue
        out.append(ln)
    with open(path + ".new", "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(ics_fold(x) for x in out) + "\r\n")
    os.replace(path + ".new", path)
    new = f"{(day or old_day).isoformat()}|{title}"
    with planner.change() as d:
        if key in d["tests"] and new != key:
            d["tests"][new] = d["tests"].pop(key)
        if subject is not None:
            d["tests"].setdefault(new, {})["subject"] = subject.strip()
    return True, f"{title} on {(day or old_day):%d.%m.%Y}"


def move_test(key, day):
    return edit_test(key, day=day)


def remove_test(key):
    """One of your calendar: its file goes. One of WebUntis: hidden here (show_test brings it back)."""
    import planner
    path, why = own_test(key)
    if not path:
        if not any(t["key"] == key for t in tests(400)):
            return False, why
        with planner.change() as d:
            d["tests"].setdefault(key, {})["hidden"] = True
        return True, f"{key[11:]} is hidden here (WebUntis keeps it): learn test show brings it back"
    os.unlink(path)
    with planner.change() as d:
        d["tests"].pop(key, None)
    return True, f"{key[11:]} on {dt.date.fromisoformat(key[:10]):%d.%m.%Y} is gone from the calendar"


def show_test(key):
    """A hidden test shown again (key, or all)."""
    import planner
    with planner.change() as d:
        n = 0
        for k, c in d["tests"].items():
            if (key in (k, "all")) and c.get("hidden"):
                c.pop("hidden")
                n += 1
    return (True, f"{n} shown again") if n else (False, f"no hidden test {key}")


def parse_date(s):
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%m/%d/%Y", "%d/%m/%Y", "%d.%m.%y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


WEEKDAYS = (("mon", "montag", "mo"), ("tue", "dienstag", "di"), ("wed", "mittwoch", "mi"), ("thu", "donnerstag", "do"),
            ("fri", "freitag", "fr"), ("sat", "samstag", "sa"), ("sun", "sonntag", "so"))


def parse_day(s, base=None):
    """A day as you type it: what parse_date reads, 14.1. (the next one: in December that is next year's), today, morgen, fri, Freitag."""
    s, base = s.strip().lower(), base or dt.date.today()
    if d := parse_date(s):
        return d
    near = {"today": 0, "heute": 0, "tomorrow": 1, "morgen": 1, "übermorgen": 2, "uebermorgen": 2}
    if s in near:
        return base + dt.timedelta(days=near[s])
    for i, (en, de, short) in enumerate(WEEKDAYS):
        if s.startswith(en) or s in (de, short):
            return base + dt.timedelta(days=(i - base.weekday() - 1) % 7 + 1)
    if m := re.fullmatch(r"(\d{1,2})\.\s*(\d{1,2})\.?", s):
        for y in range(base.year, base.year + 9):  # 29.2. may be some years away
            try:
                d = dt.date(y, int(m.group(2)), int(m.group(1)))
            except ValueError:
                continue
            if d >= base:
                return d
    return None


def matura_days():
    try:
        return (dt.date.fromisoformat(conf()["matura"]) - dt.date.today()).days
    except ValueError:
        return None


# -------------------------------------------------------------- the plan --
ACTS = {
    "review": "cards due",
    "test": "test prep: blurt, then a practice sheet",
    "weak": "weak spot: Feynman or a sheet",
    "new": "something new: read, make cards",
    "matura": "Matura topic not covered yet",
    "code": "coding: a problem, or an exercise",
    "recheck": "a topic due again: blurt it, check the gaps",
    "unclear": "something you noted as unclear",
    "mixed": "a mixed sheet over recent topics",
    "quant": "quant: a drill or a problem",
    "class": "taught in class now: make it stick today",
    "cram": "the test is tomorrow: every card of it once more",
    "homework": "homework due soon (WebUntis, eduvidual)",
    "aba": "your abschließende Arbeit: the next step",
}


def make_plan():
    c = conf()
    goal, block = int(c["goal"]), int(c["block"])
    cards, st = all_cards(), states()
    mast = mastery(cards, st)
    due, new = queue("", cards, st)
    blocks = []
    # 1. the cards: about 8 s a card, split into blocks per subject group
    by = {}
    for x in due + new:
        by[x["subject"]] = by.get(x["subject"], 0) + 1
    n = len(due) + len(new)
    if n:
        mins = max(10, min(block, round(n * 8 / 60)))
        blocks.append({"kind": "review", "subject": "", "topic": "", "min": mins,
                       "why": f"{len(due)} due, {len(new)} new (" + ", ".join(f"{k} {v}" for k, v in sorted(by.items(), key=lambda kv: -kv[1])[:4]) + ")"})
    # 2. tests coming up: the closer, the more
    import planner  # it needs this module
    blocks += planner.homework_blocks()
    blocks += planner.test_blocks(mast, block)
    import aba
    blocks += aba.blocks()
    # 2a. what class is doing now: the same day it sticks best (only while it is not known well yet)
    now = [r for s in subjects() for r in topic_table(s, mast) if r.get("cls") == "now" and (r["m"] is None or r["m"] < 80)]
    random.Random(dt.date.today().toordinal() + 2).shuffle(now)
    school = planner.lessons()
    now.sort(key=lambda r: (r["subject"] not in school["today"], r["subject"] not in school["next"]))  # had today, then what is next
    for r in now[:2]:
        blocks.append({"kind": "class", "subject": r["subject"], "topic": r["slug"], "min": block,
                       "why": ("you had it today" if r["subject"] in school["today"] else "you have it " + ("tomorrow" if school["next_in"] == 1 else "next")
                               if r["subject"] in school["next"] else "in class now") + (f", mastery {r['m']}%" if r["m"] is not None else ", nothing done yet")})
    # 2b. topics due for another blurt or sheet (spaced like cards)
    # what can be blurted: topics of subjects you have, listed, with cards or blurted before; not a drill's score, nor one without a topic
    have = set(subjects())
    mine = {(s, t["slug"]) for s in have for t in topics(s)} | {(x["subject"], x["topic"]) for x in cards} \
        | {(e.get("subject"), e["topic"]) for e in read_log("events") if e.get("topic") and e.get("kind") in ("blurt", "feynman", "sheet", "quiz", "pretest")}
    mine = {k for k in mine if k[0] in have}
    for (s, tp), e in sorted(((k, e) for k, e in topic_due().items() if e["due"] <= NOW and k in mine), key=lambda ke: ke[1]["due"])[:2]:
        blocks.append({"kind": "recheck", "subject": s, "topic": tp, "min": block,
                       "why": f"blurt it again: last {e['score']}%"})
    # 2c. what you wrote down as unclear after a block, not cleared up yet
    cleared = {ev.get("why") for ev in read_log("events") if ev.get("kind") == "block"}
    for ev in reversed(read_log("events")[-200:]):
        if ev.get("kind") == "reflect" and ev.get("unclear") and ev["t"] > NOW - 7 * DAY and ev["unclear"] not in cleared:
            blocks.append({"kind": "unclear", "subject": ev.get("subject", ""), "topic": ev.get("topic", ""),
                           "min": 15, "why": ev["unclear"]})
            break
    # 2d. Sundays: a mixed sheet over the last weeks (which method fits, without a heading telling you)
    if dt.date.today().weekday() == 6:
        recent = {}
        for ev in read_log("events"):
            if ev["t"] > NOW - 28 * DAY and ev.get("subject") and ev["subject"] not in ("coding", "quant", "inbox") \
                    and ev.get("kind") not in BOOKKEEPING:
                recent[ev["subject"]] = recent.get(ev["subject"], 0) + 1
        if recent:
            s = max(recent, key=recent.get)
            blocks.append({"kind": "mixed", "subject": s, "topic": "", "min": 40, "why": "weekly mixed sheet, the last 4 weeks"})
    # 3. the weakest topics you have started
    weak = sorted(((k, e) for k, e in mast.items() if e["m"] is not None and e["m"] < 70 and k in mine),
                  key=lambda ke: ke[1]["m"])
    for (s, tp), e in weak[:2]:
        blocks.append({"kind": "weak", "subject": s, "topic": tp, "min": block, "why": f"mastery {e['m']}%"})
    # 4. Matura topics nobody has touched yet (more as the date comes closer)
    md = matura_days()
    untouched = [r for s in subjects() for r in topic_table(s, mast) if r["matura"] and r["m"] is None]
    if untouched and md is not None and md >= 0:
        k = 2 if md < 200 else 1
        random.Random(dt.date.today().toordinal()).shuffle(untouched)
        untouched.sort(key=lambda r: r.get("cls") != "done")  # taught in class but never studied: those first
        for r in untouched[:k]:
            blocks.append({"kind": "matura", "subject": r["subject"], "topic": r["slug"], "min": block,
                           "why": f"Matura in {md} days, " + ("taught in class, not studied yet" if r.get("cls") == "done" else "not started")})
    # 5. coding and quant, alternating by day
    alt = dt.date.today().toordinal() % 2
    blocks.append({"kind": "code" if alt else "quant", "subject": "coding" if alt else "quant", "topic": "", "min": block,
                   "why": "every day, a bit"})
    # 6. fill to the goal with new material from the subjects with the least done lately
    if sum(b["min"] for b in blocks) < goal:
        cand = [r for s in subjects() if s not in ("coding", "quant") for r in topic_table(s, mast) if r["m"] is None or r["m"] < 50]
        random.Random(dt.date.today().toordinal() + 1).shuffle(cand)
        cand.sort(key=lambda r: {"now": 0, "done": 1}.get(r.get("cls"), 2))  # what school has reached comes first
        taken = {(b["subject"], b["topic"]) for b in blocks}
        for r in cand:
            if sum(b["min"] for b in blocks) >= goal:
                break
            if (r["subject"], r["slug"]) in taken:
                continue
            taken.add((r["subject"], r["slug"]))
            blocks.append({"kind": "new", "subject": r["subject"], "topic": r["slug"], "min": block,
                           "why": "next up" if r["m"] is None else f"mastery {r['m']}%"})
    # one block per topic (except tests close by), cut to the goal; then interleave: no subject twice in a row
    seen, uniq = set(), []
    for b in blocks:
        if b["topic"] and (b["subject"], b["topic"]) in seen and b["kind"] != "test":
            continue
        seen.add((b["subject"], b["topic"]))
        uniq.append(b)
    blocks = uniq
    # cut to the goal. Never cut: the cards, homework due by tomorrow, the steps of a test in two days or less;
    # what is left fills the rest in order (homework for the day after tomorrow too, only if it fits)
    def must(b):
        return b["kind"] == "review" or (b["kind"] == "homework" and b.get("days", 0) <= 1) or (b["kind"] in ("test", "cram") and b.get("days", 9) <= 2)
    total = sum(b["min"] for b in blocks if must(b))
    taken = set()
    for i, b in enumerate(blocks):
        if not must(b) and total + b["min"] <= goal + block // 2:
            taken.add(i)
            total += b["min"]
    keep = [b for i, b in enumerate(blocks) if must(b) or i in taken]
    order, rest = [], keep[1:] if keep and keep[0]["kind"] == "review" else keep[:]
    if keep and keep[0]["kind"] == "review":
        order.append(keep[0])
    while rest:
        last = order[-1]["subject"] if order else None
        i = next((j for j, b in enumerate(rest) if b["subject"] != last), 0)
        order.append(rest.pop(i))
    for i, b in enumerate(order):
        b["n"], b["state"] = i + 1, "todo"
    return order


def plan_path(day=None):
    return os.path.join(LOG, f"plan-{day or dt.date.fromtimestamp(day_start() + 3600).isoformat()}-{DEVICE}.json")


@contextlib.contextmanager
def _plan_lock():
    import fcntl
    os.makedirs(LOG, exist_ok=True)
    with open(os.path.join(LOG, "plan.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _read_plan():
    """Today's plan from its file, every block with an id ("b3"), or None when there is none or it cannot be read
    (power lost while it was written): then a new one is made."""
    try:
        with open(plan_path(), encoding="utf-8") as f:
            blocks = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(blocks, list) or not all(isinstance(b, dict) for b in blocks):
        return None
    _ids(blocks)
    return blocks


def _ids(blocks):
    """A block is named by its id, not its place, which another change may move (files of older versions: by their place)."""
    top = max((int(b["id"][1:]) for b in blocks if re.fullmatch(r"b\d+", str(b.get("id")))), default=0)
    for b in blocks:
        if not re.fullmatch(r"b\d+", str(b.get("id"))):
            top += 1
            b["id"] = f"b{top}"


def _write_plan(blocks):
    _ids(blocks)
    for i, b in enumerate(blocks):
        b["n"] = i + 1
    with open(plan_path() + ".new", "w", encoding="utf-8") as f:
        json.dump(blocks, f, ensure_ascii=False, indent=1)
    os.replace(plan_path() + ".new", plan_path())


def plan(fresh=False):
    if not fresh and (blocks := _read_plan()) is not None:
        return blocks
    with _plan_lock():
        if not fresh and (blocks := _read_plan()) is not None:  # another process made it meanwhile
            return blocks
        blocks = make_plan()
        _write_plan(blocks)
        return blocks


@contextlib.contextmanager
def change_plan():
    """with change_plan() as blocks: today's plan read, changed and written by one process at a time (the window starts
    several learn at once, the WebUntis timer adds homework). Never call plan() inside it."""
    with _plan_lock():
        blocks = _read_plan()
        if blocks is None:
            blocks = make_plan()
        yield blocks
        _write_plan(blocks)


# --------------------------------------------------------------------- AI --
def claude_model():
    """The model for Claude: LEARN_MODEL (the window's picker sets it), else `model` in learn.conf, else claude's own."""
    return os.environ.get("LEARN_MODEL") or conf()["model"]


GERMAN = "Whenever you write German, write ä, ö, ü and ß, never ae, oe, ue or ss in their place, also in headings, topic names and JSON."


def claude(prompt, tools=(), files=(), timeout=600, free=None):
    """One answer from `claude -p`. tools: claude's tools it may use (Read, WebSearch, WebFetch).
    free: the subject (or True) of an easy task, which a free model may answer instead (router.py)."""
    c = conf()
    if free and not tools and not files and c["ai"] == "auto" and not claude_model() and router.wants_free(free, c["hard"]):
        out = router.free(f"{prompt}\n\n{GERMAN}", lambda x: "JSON" not in prompt or json_from(x) is not None)
        if out:
            return out
    if not shutil.which("claude"):
        sys.exit("learn: claude is not installed (it comes with the dev feature)")
    args = ["claude", "-p", prompt, "--append-system-prompt", GERMAN, "--output-format", "text"]
    model = claude_model()
    if model:
        args += ["--model", model]
    if tools:
        args += ["--allowedTools", ",".join(tools)]
    for f in files:
        args += ["--add-dir", os.path.dirname(os.path.abspath(f))]
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,  # it reads stdin otherwise
                           cwd=ROOT if os.path.isdir(ROOT) else None)
    except subprocess.TimeoutExpired:
        sys.exit("learn: claude took too long")
    if p.returncode != 0:
        sys.exit("learn: claude failed: " + (p.stderr or p.stdout).strip()[:400])
    return p.stdout.strip()


# \frac, \text … in JSON without the second backslash: JSON would read \f, \t, \n, \b, \r and \u as escapes. \b, \f and \r before a
# letter are never meant as such; \n and \t only before these names (\ne) is not "\n" + "e)", a list's item); \u without four hex digits is no escape
TEX = re.compile(r"(?<!\\)\\(?=[bfr][A-Za-z]|u(?![0-9a-fA-F]{4})|n(?:abla|otin|ot|eq|eg|u|e|i)(?![A-Za-z).])"
                 r"|t(?:frac|ext|imes|heta|au|an|riangle|ilde)|to\b|top\b|forall)")
JSONISH = re.compile(r'\{\s*["}]|\[\s*[\[{"\d\-\]]')  # where a JSON value may begin


def json_from(text, shape=dict):
    """The first JSON value of that type in Claude's text (an object by default), or None. LaTeX whose backslashes are
    not doubled is repaired; text around it, a fence, another value after it do not matter."""
    raw = TEX.sub(r"\\\\", text or "")
    dec = json.JSONDecoder(strict=False)
    for x in (raw, re.sub(r'(?<!\\)\\(?![\\"/bfnrtu])', r"\\\\", raw)):  # then any lone backslash (\approx)
        i = 0
        while m := JSONISH.search(x, i):
            try:
                v, end = dec.raw_decode(x, m.start())
            except ValueError:
                if x[m.start()] == "{":  # an object that is broken: never take a piece of it instead
                    break
                i = m.start() + 1
                continue
            if shape is dict and isinstance(v, list) and len(v) == 1 and isinstance(v[0], dict):
                v = v[0]
            if isinstance(v, shape):
                return v
            i = end
    return None


def fit(x, shape):
    """Claude's answer in the shape the code reads: {key: str | int | bool | "score" | [shape] | {..}}. Missing parts are
    empty, a wrong type becomes the right one (a text where a list of objects was asked is the first field of one)."""
    if isinstance(shape, dict):
        if not isinstance(x, dict):
            x = {next(iter(shape)): x} if shape and isinstance(x, (str, int, float)) and not isinstance(x, bool) else {}
        return {**x, **{k: fit(x.get(k), sh) for k, sh in shape.items()}}
    if isinstance(shape, list):
        xs = x if isinstance(x, list) else [] if x in (None, "") else [x]
        return [fit(e, shape[0]) for e in xs if e not in (None, "")]
    if shape == "score":
        return score(x)
    if shape is int:
        n = score(x) if isinstance(x, (int, float, str)) and not isinstance(x, bool) else None
        return n if n is None else int(n)
    if shape is bool:
        return x is True or (isinstance(x, str) and x.lower() in ("true", "yes", "ja"))
    if x is None:
        return ""
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) if isinstance(x, (dict, list)) else str(x)


def ask(shape, prompt, *args, **kw):
    """Claude's JSON answer to a prompt, in that shape (fit). An answer that cannot be read is asked once more;
    then the shape comes back empty, which every caller can show."""
    res = json_from(claude(prompt, *args, **kw))
    if res is None:
        res = json_from(claude(prompt + "\n\nYour last answer could not be read as JSON. Reply with the JSON object only.", *args, **kw))
    return fit(res or {}, shape)


def talk(msg, system, sid="", tools=(), dirs=(), live=None, deny=()):
    """One turn of a conversation with Claude: (reply, session id). The system prompt goes with every turn: a resumed
    session does not keep it. tools, dirs: what it may use and read; deny: what it may not. live(text): called with the reply as it grows."""
    cmd = ["claude", "-p", msg, "--append-system-prompt", f"{system}\n{GERMAN}", "--output-format"]
    cmd += ["stream-json", "--verbose", "--include-partial-messages"] if live else ["json"]
    if claude_model():
        cmd += ["--model", claude_model()]
    if tools:
        cmd += ["--allowedTools", ",".join(tools)]
    if deny:
        cmd += ["--disallowedTools", ",".join(deny)]
    for d in dirs:
        cmd += ["--add-dir", d]
    if sid:
        cmd += ["--resume", sid]
    cwd = ROOT if os.path.isdir(ROOT) else None
    try:
        if live:
            r, err = talk_live(cmd, cwd, live)
        else:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL, cwd=cwd)
            r, err = json.loads(p.stdout), p.stderr
    except (OSError, subprocess.TimeoutExpired):
        sys.exit("learn: claude did not answer")
    except ValueError:
        sys.exit("learn: claude failed: " + (p.stderr or p.stdout).strip()[:300])
    if isinstance(r, list):  # some versions print every message: the result is the last one
        r = next((x for x in reversed(r) if isinstance(x, dict) and x.get("type") == "result"), None)
    # not logged in, a limit reached: claude says so as its result, which must never pass for an answer
    if not isinstance(r, dict) or r.get("is_error") or r.get("subtype", "success") != "success":
        sys.exit("learn: claude failed: " + str((r or {}).get("result") or (r or {}).get("errors") or err or "no answer").strip()[:300])
    return r.get("result", ""), r.get("session_id", sid)


def talk_live(cmd, cwd, live):
    """Run claude with its answer streamed: (its last line, the result, or None; what it said on stderr)."""
    with tempfile.TemporaryFile("w+") as errf:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errf, stdin=subprocess.DEVNULL, text=True, cwd=cwd)
        stop = threading.Timer(600, p.kill)
        stop.start()
        acc, shown, res = "", 0.0, None
        try:
            for ln in p.stdout:
                try:
                    x = json.loads(ln)
                except ValueError:
                    continue
                ev = x.get("event") or {}
                if x.get("type") == "result":
                    res = x
                elif ev.get("type") == "message_start":  # what it said before reading a file is not the answer
                    acc = ""
                elif (ev.get("delta") or {}).get("type") == "text_delta":
                    acc += ev["delta"]["text"]
                    if time.time() - shown > 0.15:
                        shown = time.time()
                        live(acc)
            p.wait()
        finally:  # also when the window stops it (Ctrl+C)
            stop.cancel()
            if p.poll() is None:
                p.kill()
        errf.seek(0)
        return res, errf.read()


def material(subject, topic):
    """What you have on a topic: its file (notes and cards) and its line in topics.md."""
    parts = []
    path = topic_file(subject, topic)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            parts.append(f.read()[:30000])
    for t in topics(subject):
        if t["slug"] == slug(topic):
            parts.append(f"(Topic list entry: {t['name']}{' — part of the Matura pool' if t['matura'] else ''})")
    return "\n\n".join(parts)


def topic_file(subject, topic):
    return os.path.join(ROOT, subject, slug(topic) + ".md")


def speak(subject):
    return ("Antworte auf Deutsch (österreichisches Schuldeutsch, AHS-Oberstufe, Matura-Niveau)."
            if lang(subject) == "de" else "Answer in English.")


TUTOR = """You are a tutor for a student in the 7th year of an Austrian Gymnasium (AHS), who also studies
programming (Python, C++, Linux, algorithms) and quantitative finance. Be exact and brief. Never invent facts;
if unsure, say so. Use $...$ for maths."""


def append_cards(subject, topic, lines, heading):
    path = topic_file(subject, topic)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write(f"# {topic.replace('-', ' ').title()}\n")
        f.write(f"\n## {heading}\n\n" + "\n".join(lines) + "\n")
    return path


def clean_card(line):
    """A line that is a card, as it goes into a topic file (one line, no list mark), or None."""
    line = BULLET.sub("", line.replace("\n", " ")).strip()
    if any(f" {sep} " in line for sep in ("::", "::?", ":::", "::=")) or gaps(line):
        return line
    return None


def fresh(subject, topic, lines):
    """Which card lines are new to a topic: (new, have). A line whose cards all exist (the same id) is had;
    a line that is in the list twice counts once."""
    ids = {c["id"] for c in all_cards()}
    new, have = [], []
    for ln in lines:
        mine = {c["id"] for c in parse_lines([ln], subject, slug(topic))}
        (have if mine and mine <= ids else new).append(ln)
        ids |= mine
    return new, have


# ------------------------------------------------------------------- init --
STARTER = {
    "mathe": """# Mathematik — Themen
Mit [matura] markiert: Grundkompetenzen der SRP (Teil 1) und typische Teil-2-Bereiche. Passe die Liste an euren Lehrplan an.

- Zahlen und Zahlenmengen [matura]
- Terme, Gleichungen und Ungleichungen [matura]
- Lineare Gleichungssysteme [matura]
- Vektoren und analytische Geometrie [matura]
- Trigonometrie [matura]
- Funktionsbegriff und Darstellungen [matura]
- Lineare Funktionen [matura]
- Potenz- und Polynomfunktionen [matura]
- Exponential- und Logarithmusfunktionen [matura]
- Winkelfunktionen [matura]
- Folgen und Reihen
- Differenzenquotient und Differentialquotient [matura]
- Ableitungsregeln [matura]
- Kurvendiskussion [matura]
- Extremwertaufgaben
- Integralrechnung [matura]
- Beschreibende Statistik [matura]
- Wahrscheinlichkeitsrechnung [matura]
- Binomialverteilung [matura]
- Normalverteilung und Konfidenzintervalle
""",
    "deutsch": """# Deutsch — Themen
- Textsorten der SRP: Erörterung, Kommentar, Leserbrief, Meinungsrede [matura]
- Textsorten der SRP: Textanalyse, Textinterpretation [matura]
- Textsorten der SRP: Zusammenfassung, Empfehlung, offener Brief [matura]
- Literaturepochen: Aufklärung bis Romantik [matura]
- Literaturepochen: Realismus bis Gegenwart [matura]
- Rhetorische Mittel
- Grammatik und Zeichensetzung
""",
    "englisch": """# English — topics
- Writing: essay, article, report, blog post, letter/email [matura]
- Reading strategies [matura]
- Listening strategies [matura]
- Language in use: tenses, conditionals, passive, reported speech [matura]
- Vocabulary: topic areas (environment, media, work, society, technology) [matura]
""",
    "latein": """# Latein — Themen
- Formenlehre: Deklinationen und Konjugationen [matura]
- Syntax: AcI, NcI, Participium coniunctum, Ablativus absolutus [matura]
- Gerundium und Gerundivum [matura]
- Konjunktiv in Haupt- und Gliedsätzen [matura]
- Wortschatz (Grundwortschatz) [matura]
- Module der Lektüre (Autoren, Stilmittel, Interpretation) [matura]
""",
    "französisch": """# Französisch — Themen
- Temps: présent, passé composé, imparfait, futur, conditionnel, subjonctif [matura]
- Pronoms (COD, COI, y, en, relatifs) [matura]
- Vocabulaire: thèmes (famille, école, environnement, médias, voyage) [matura]
- Production écrite: lettre, article, essai [matura]
- Compréhension écrite et orale [matura]
""",
    "physik": """# Physik — Themen
- Mechanik: Kinematik und Newtonsche Axiome
- Energie, Arbeit, Leistung
- Schwingungen und Wellen
- Elektrizität und Magnetismus
- Thermodynamik
- Optik
- Moderne Physik: Relativität, Quanten, Atom- und Kernphysik
""",
    "chemie": """# Chemie — Themen
- Atombau und Periodensystem
- Chemische Bindung
- Stöchiometrie
- Säuren und Basen
- Redoxreaktionen
- Organische Chemie
""",
    "biologie": """# Biologie — Themen
- Zellbiologie
- Genetik
- Evolution
- Ökologie
- Humanbiologie: Nerven, Hormone, Immunsystem
""",
    "geschichte": """# Geschichte — Themen
- Antike
- Mittelalter
- Frühe Neuzeit und Aufklärung
- Französische Revolution und 19. Jahrhundert
- Erster Weltkrieg
- Zwischenkriegszeit und Nationalsozialismus
- Zweiter Weltkrieg und Holocaust
- Kalter Krieg
- Österreich nach 1945
""",
    "geografie": """# Geografie und Wirtschaft — Themen
- Bevölkerung und Migration
- Wirtschaftssysteme und Märkte
- Globalisierung
- Klima und Umwelt
- Österreich und die EU
- Geld, Banken und Finanzmärkte
""",
    "wirtschaft": """# Wirtschaft und Gesellschaft — Themen
- Bedürfnisse, Güter und Knappheit
- Markt und Preisbildung
- Marktformen und Wettbewerb
- Wirtschaftskreislauf
- BIP, Wachstum und Konjunktur
- Inflation und Geldpolitik
- Budget, Steuern und Staatsverschuldung
- Arbeitsmarkt und Sozialpolitik
- Wirtschaftssysteme und wirtschaftspolitische Konzepte
- Unternehmen: Rechtsformen, Gründung, Businessplan
- Kosten, Gewinn und Bilanz
- Marketing und Konsumverhalten
- Globalisierung und Welthandel
""",
    "psychologie": """# Psychologie und Philosophie — Themen
- Einführung: Alltagspsychologie und wissenschaftliche Psychologie
- Biologische Psychologie
- Wahrnehmung
- Gedächtnis und Lernen
- Verhaltenslernen
- Denken und Sprache
- Problemlösen und Kreativität
- Intelligenz
- Entwicklung
- Persönlichkeit
- Sozialpsychologie
- Motivation
- Emotionen
- Seelische Gesundheit und Krankheit
""",
    "religion": """# Religion — Themen
- Gottesbilder und Gottesfrage
- Glaube und Naturwissenschaft
- Atheismus und Religionskritik
- Bibel: Entstehung und Auslegung
- Jesus Christus
- Kirche in Geschichte und Gegenwart
- Weltreligionen
- Ethik: Gewissen, Freiheit und Verantwortung
- Katholische Soziallehre
""",
    "musik": """# Musik — Themen
- Grundlagen: Notation, Intervalle, Akkorde
- Formenlehre: Lied, Sonate, Rondo, Fuge
- Instrumente und Stimmen
- Mittelalter und Renaissance
- Barock
- Wiener Klassik
- Romantik
- Musik des 20. und 21. Jahrhunderts
- Oper, Operette und Musical
- Jazz, Rock und Pop
""",
    "epwa": """# Einführung ins wissenschaftliche Arbeiten — Themen
- Themenwahl und Forschungsfrage
- Recherche und Bibliotheken
- Quellen auswählen und beurteilen
- Zitieren und Literaturverzeichnis
- Aufbau einer abschließenden Arbeit
""",
    "coding": """# Coding — topics
- Python: data model, iterators, generators, decorators
- Python: typing, packaging, testing
- C++: memory, RAII, references and pointers
- C++: templates, STL containers and algorithms
- Linux: shell, processes, files, permissions
- Linux: networking, systemd
- DSA: arrays, strings, hashing, two pointers
- DSA: recursion, backtracking, dynamic programming
- DSA: graphs (BFS, DFS, shortest paths)
- DSA: trees, heaps, sorting, binary search
- Complexity (big O)
- Operating systems
- Computer networks
""",
    "quant": """# Quant & finance — topics
- Accounting: balance sheet, income statement, cash flow
- Time value of money, discounting, NPV, IRR
- Bonds and yield curves
- Equity valuation (DCF, multiples)
- Portfolio theory, CAPM
- Options: payoffs, put-call parity, Black-Scholes
- Probability: conditional, Bayes, expectation, distributions
- Statistics: estimation, hypothesis tests, regression
- Linear algebra for finance
- Stochastic processes: random walks, Brownian motion
- Time series and backtesting
- Market microstructure
- Interview: mental math, brainteasers, expected value puzzles
""",
}


def init():
    os.makedirs(LOG, exist_ok=True)
    made = []
    for s, text in STARTER.items():
        d = os.path.join(ROOT, s)
        if not os.path.exists(os.path.join(d, "topics.md")):
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "topics.md"), "w", encoding="utf-8") as f:
                f.write(text)
            made.append(s)
    cf = os.path.join(ROOT, "learn.conf")
    if not os.path.exists(cf):
        with open(cf, "w") as f:
            f.write("# learn settings (learn conf). Remove the # to change one.\n")
            for k, v in DEFAULTS.items():
                f.write(f"# {k} = {v}\n")
            f.write("# lang.<subject> = de|en   the language of cards and feedback for a subject\n")
            f.write("# later.<subject> = 2027-09-06   a subject you only have from that day on: hidden until then\n")
    inbox = os.path.join(ROOT, "inbox.md")
    if not os.path.exists(inbox):
        with open(inbox, "w") as f:
            f.write("# Inbox\nCards made with `card` land here. Move them to a topic file when you like.\n\n")
    old = os.path.expanduser("~/doc/school/cards.tsv")
    if os.path.exists(old):
        with open(old, encoding="utf-8") as f, open(inbox, "a", encoding="utf-8") as out:
            n = 0
            for line in f:
                if "\t" in line:
                    a, b = line.rstrip("\n").split("\t", 1)
                    out.write(f"{a} :: {b}\n")
                    n += 1
        os.rename(old, old + ".imported")
        made.append(f"{n} cards from cards.tsv")
    return made
