#!/usr/bin/env python3
"""learn — the study system (bin/learn runs this). Standard library only.

Material lives in ~/doc/learn (LEARN_DIR): one folder per subject, one Markdown
file per topic, `topics.md` per subject (the topic list, `[matura]` marks the
Matura pool). Cards are lines in the topic files:

    front :: back            a card
    front ::: back           two cards, both directions
    front ::? model answer   explain it in words; Claude marks your answer
    text with {{a gap}}      a cloze card per {{gap}}
    Q: front                 several lines: Q: then A:, up to a blank line
    A: back

A card is known by its subject, topic and front: change the back freely,
changing the front makes it a new card. What you did is kept as append-only
logs, one per device (.log/<kind>-<device>.jsonl), so the phone page and two
machines merge by copying files. Card state is the replay of the review log
through FSRS-5 (the scheduler Anki uses), worked out each run.
"""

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
import time

HUB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
ROOT = os.path.expanduser(os.environ.get("LEARN_DIR", "~/doc/learn"))
LOG = os.path.join(ROOT, ".log")
DEVICE = os.environ.get("LEARN_DEVICE") or socket.gethostname().split(".")[0]
NOW = time.time()
DAY = 86400

# ---------------------------------------------------------------- settings --
DEFAULTS = {
    "matura": "2028-05-04",  # first day of the written Matura (AHS: early May)
    "goal": "120",  # minutes a day the plan fills
    "block": "25",  # minutes per block
    "new": "20",  # new cards a day
    "retention": "0.9",  # how sure you want to be to remember a card when it comes up
    "server": "",  # user@host:path of the phone page (learn sync)
    "model": "",  # claude model for the AI tools (empty: claude's default)
}
SUBJECTS = {  # folder: (language, names used in calendar entries)
    "mathe": ("de", "mathe mathematik m am"),
    "deutsch": ("de", "deutsch d"),
    "englisch": ("en", "englisch english e"),
    "latein": ("de", "latein l lat"),
    "franzoesisch": ("de", "französisch franzoesisch franz f fr"),
    "physik": ("de", "physik ph"),
    "chemie": ("de", "chemie ch"),
    "biologie": ("de", "biologie bio bu"),
    "geschichte": ("de", "geschichte gsp gs"),
    "geografie": ("de", "geografie geographie gw geo gwk"),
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
    return c


def lang(subject):
    c = conf()
    return c.get("lang." + subject) or SUBJECTS.get(subject, ("en", ""))[0]


def slug(s):
    s = s.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


# ------------------------------------------------------------------- cards --
CLOZE = re.compile(r"\{\{(?:c\d+::)?(.+?)\}\}")


def card_id(subject, topic, kind, front):
    return hashlib.sha1(f"{subject}/{topic}|{kind}|{front}".encode()).hexdigest()[:12]


def parse_file(path, subject, topic):
    cards, section, fence = [], "", False
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        i += 1
        if line.startswith("```"):
            fence = not fence
            continue
        if fence or not line or line.startswith("<!--"):
            continue
        if line.startswith("#"):
            section = line.lstrip("#").strip() if line.startswith("##") else ""
            continue
        line = re.sub(r"^[-*+]\s+|^\d+\.\s+", "", line)

        def add(kind, front, back, n=0):
            cards.append({"id": card_id(subject, topic, kind, front if not n else f"{front}#{n}"), "subject": subject,
                          "topic": topic, "section": section, "kind": kind, "front": front, "back": back,
                          "file": path, "line": i})

        if line.startswith("Q:"):
            front, back, into = [line[2:].strip()], [], "q"
            while i < len(lines) and lines[i].strip():
                l2 = lines[i].strip()
                if l2.startswith("A:"):
                    into = "a"
                    l2 = l2[2:].strip()
                (front if into == "q" else back).append(l2)
                i += 1
            if back:
                add("basic", "\n".join(front), "\n".join(back))
            continue
        if " ::? " in line:
            front, back = line.split(" ::? ", 1)
            add("explain", front.strip(), back.strip())
        elif " ::: " in line:
            front, back = line.split(" ::: ", 1)
            add("basic", front.strip(), back.strip())
            add("basic", back.strip(), front.strip())
        elif " :: " in line:
            front, back = line.split(" :: ", 1)
            add("basic", front.strip(), back.strip())
        elif CLOZE.search(line):
            gaps = CLOZE.findall(line)
            for n, gap in enumerate(gaps, 1):
                k = [0]

                def blank(m, n=n, k=k):
                    k[0] += 1
                    return "[…]" if k[0] == n else m.group(1)

                add("cloze", CLOZE.sub(blank, line), gap, n)
    return cards


def subjects():
    if not os.path.isdir(ROOT):
        return []
    return sorted(d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)) and not d.startswith("."))


def all_cards():
    out = []
    for s in subjects():
        for dirpath, dirs, files in os.walk(os.path.join(ROOT, s)):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("sheets", "blurts")]
            for f in sorted(files):
                if f.endswith(".md") and f not in ("topics.md", "resources.md"):
                    out += parse_file(os.path.join(dirpath, f), s, f[:-3])
    inbox = os.path.join(ROOT, "inbox.md")
    if os.path.exists(inbox):
        out += parse_file(inbox, "inbox", "inbox")
    seen, uniq = set(), []
    for c in out:
        if c["id"] not in seen:
            seen.add(c["id"])
            uniq.append(c)
    return uniq


def topics(subject):
    """The subject's topic list: [{name, slug, matura}] from topics.md (lines `- name`)."""
    out = []
    try:
        with open(os.path.join(ROOT, subject, "topics.md"), encoding="utf-8") as f:
            for line in f:
                m = re.match(r"\s*[-*]\s+(?:\[.\]\s+)?(.+)", line)
                if m:
                    name = m.group(1).strip()
                    matura = "[matura]" in name
                    name = name.replace("[matura]", "").strip()
                    out.append({"name": name, "slug": slug(name), "matura": matura})
    except OSError:
        pass
    return out


# ------------------------------------------------------------------- logs --
def log(kind, rec):
    os.makedirs(LOG, exist_ok=True)
    rec = {"t": round(time.time(), 1), **rec}
    with open(os.path.join(LOG, f"{kind}-{DEVICE}.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read_log(kind):
    out = []
    if not os.path.isdir(LOG):
        return out
    for f in os.listdir(LOG):
        if f.startswith(kind + "-") and f.endswith(".jsonl"):
            with open(os.path.join(LOG, f), encoding="utf-8") as fh:
                for line in fh:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
    return sorted(out, key=lambda r: r.get("t", 0))


# ------------------------------------------------------------------ FSRS-5 --
W = [0.40255, 1.18385, 3.173, 15.69105, 7.1949, 0.5345, 1.4604, 0.0046, 1.54575, 0.1192, 1.01925,
     1.9395, 0.11, 0.29605, 2.2698, 0.2315, 2.9898, 0.51655, 0.6621]
DECAY, FACTOR = -0.5, 19 / 81


def retrievability(elapsed_days, s):
    return (1 + FACTOR * elapsed_days / s) ** DECAY


def interval(s, r):
    return s / FACTOR * (r ** (1 / DECAY) - 1)


def d0(g):
    return min(10, max(1, W[4] - math.exp(W[5] * (g - 1)) + 1))


def step(st, g, t, r_want):
    """One review (grade 1 again, 2 hard, 3 good, 4 easy) at time t; returns the new state."""
    if st is None or st.get("s") is None:
        s, d = W[g - 1], d0(g)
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
        d = d - W[6] * (g - 3)
        d = W[7] * d0(4) + (1 - W[7]) * d
        d = min(10, max(1, d))
    s = max(s, 0.01)
    if g == 1:
        due = t + 5 * 60  # again: back in this session
    else:
        due = t + max(1, min(36500, round(interval(s, r_want)))) * DAY
    return {"s": s, "d": d, "last": t, "due": due, "lapses": lapses,
            "reps": (st or {}).get("reps", 0) + 1, "first": (st or {}).get("first", t), "g": g}


def states():
    """Card id -> state, from every device's review log."""
    r_want = float(conf()["retention"])
    st = {}
    for rv in read_log("reviews"):
        if rv.get("id") and rv.get("g") in (1, 2, 3, 4):
            st[rv["id"]] = step(st.get(rv["id"]), rv["g"], rv["t"], r_want)
    return st


def day_start(t=None):
    d = dt.datetime.fromtimestamp(t or NOW)
    return dt.datetime(d.year, d.month, d.day, 4).timestamp() - (DAY if d.hour < 4 else 0)  # a day ends at 4 am


def queue(where="", cards=None, st=None, limit_new=True):
    """Cards to review now: due ones (most overdue first), then new ones up to today's allowance."""
    cards = cards if cards is not None else all_cards()
    st = st if st is not None else states()
    pick = [c for c in cards if match(c, where)]
    due = sorted((c for c in pick if c["id"] in st and st[c["id"]]["due"] <= NOW), key=lambda c: st[c["id"]]["due"])
    new = [c for c in pick if c["id"] not in st]
    if limit_new:
        today = day_start()
        started = sum(1 for v in st.values() if v["first"] >= today)
        new = new[:max(0, int(conf()["new"]) - started)]
    return due, new


def match(c, where):
    if not where:
        return True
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
            if s["due"] <= NOW:
                e["due"] += 1
    for ev in read_log("events"):
        if ev.get("score") is None or not ev.get("subject"):
            continue
        k = (ev["subject"], ev.get("topic") or "")
        e = out.setdefault(k, {"cards": 0, "seen": 0, "due": 0, "rs": [], "scores": []})
        age = (NOW - ev["t"]) / DAY
        e["scores"].append((ev["score"], math.exp(-age / 30)))
    for e in out.values():
        parts, weights = [], []
        if e["rs"]:
            parts.append(100 * sum(e["rs"]) / len(e["rs"]) * e["seen"] / max(e["cards"], 1))
            weights.append(1.0)
        for sc, w in e["scores"][-3:]:
            parts.append(sc * w)
            weights.append(w)
        e["m"] = round(sum(parts) / sum(weights)) if weights and sum(weights) > 0.05 else None
        e["score"] = e["scores"][-1][0] if e["scores"] else None
        del e["rs"], e["scores"]
    return out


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
            rows.append({"subject": s, "name": top, "slug": top, "matura": False,
                         **{k: e.get(k) for k in ("m", "cards", "due", "seen", "score")}})
    return rows


# ------------------------------------------------------------- xp, streak --
XP = {"review": 1, "blurt": 15, "feynman": 15, "sheet": 25, "grade": 3, "drill": 10, "tutor": 15, "block": 5, "problem": 10}


def progress():
    days, xp = {}, 0
    for rv in read_log("reviews"):
        d = dt.date.fromtimestamp(day_start(rv["t"]) + 3600).isoformat()
        days[d] = days.get(d, 0) + 1
        xp += 1 + (rv.get("g", 1) >= 3)
    for ev in read_log("events"):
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


def retention_stats(st=None):
    """How often you remembered a card that was due after a day or more (last 30 days), and reviews a day ahead."""
    r_want = float(conf()["retention"])
    st2, ok, n = {}, 0, 0
    for rv in read_log("reviews"):
        prev = st2.get(rv["id"])
        if prev and rv["t"] - prev["last"] > 0.5 * DAY and rv["t"] > NOW - 30 * DAY:
            n += 1
            ok += rv["g"] > 1
        if rv.get("g") in (1, 2, 3, 4):
            st2[rv["id"]] = step(prev, rv["g"], rv["t"], r_want)
    st = st if st is not None else st2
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
TESTWORDS = re.compile(r"schularbeit|\bsa\b|test|prüfung|pruefung|klausur|quiz|wiederholung|matura|exam|ssa|\bpü\b", re.I)


def tests(days=21):
    """Upcoming tests from khal: [{date, days, title, subject, topics}]."""
    try:
        out = subprocess.run(["khal", "list", "today", f"{days}d", "--day-format", "",
                              "--format", "{start-date}\t{title}\t{description}"],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    res = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2 or not TESTWORDS.search(parts[1]):
            continue
        when = parse_date(parts[0])
        if not when:
            continue
        text = " ".join(parts[1:]).lower()
        subj = ""
        for s, (_, names) in SUBJECTS.items():
            if any(re.search(rf"(?<![a-zäöü]){re.escape(n)}(?![a-zäöü])", text) for n in names.split()):
                subj = s
                break
        tps = [t["slug"] for t in topics(subj) if t["name"].lower() in text] if subj else []
        res.append({"date": when.isoformat(), "days": (when - dt.date.today()).days, "title": parts[1].strip(),
                    "subject": subj, "topics": tps})
    seen, uniq = set(), []
    for t in res:
        if (t["date"], t["title"]) not in seen:
            seen.add((t["date"], t["title"]))
            uniq.append(t)
    return uniq


def parse_date(s):
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%m/%d/%Y", "%d/%m/%Y", "%d.%m.%y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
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
    "quant": "quant: a drill or a problem",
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
    for t in tests():
        if not t["subject"]:
            continue
        tps = t["topics"] or [r["slug"] for r in sorted(topic_table(t["subject"], mast), key=lambda r: (r["m"] is not None, r["m"] or 0))[:2]]
        reps = 3 if t["days"] <= 3 else 2 if t["days"] <= 7 else 1
        for i in range(reps):
            tp = tps[i % len(tps)] if tps else ""
            blocks.append({"kind": "test", "subject": t["subject"], "topic": tp, "min": block,
                           "why": f"{t['title']} in {t['days']} day{'s' if t['days'] != 1 else ''}"})
    # 3. the weakest topics you have started
    weak = sorted(((k, e) for k, e in mast.items() if e["m"] is not None and e["m"] < 70 and k[0] not in ("inbox",)),
                  key=lambda ke: ke[1]["m"])
    for (s, tp), e in weak[:2]:
        blocks.append({"kind": "weak", "subject": s, "topic": tp, "min": block, "why": f"mastery {e['m']}%"})
    # 4. Matura topics nobody has touched yet (more as the date comes closer)
    md = matura_days()
    untouched = [r for s in subjects() for r in topic_table(s, mast) if r["matura"] and r["m"] is None]
    if untouched and md is not None:
        k = 2 if md < 200 else 1
        random.Random(dt.date.today().toordinal()).shuffle(untouched)
        for r in untouched[:k]:
            blocks.append({"kind": "matura", "subject": r["subject"], "topic": r["slug"], "min": block,
                           "why": f"Matura in {md} days, not started"})
    # 5. coding and quant, alternating by day
    alt = dt.date.today().toordinal() % 2
    blocks.append({"kind": "code" if alt else "quant", "subject": "coding" if alt else "quant", "topic": "", "min": block,
                   "why": "every day, a bit"})
    # 6. fill to the goal with new material from the subjects with the least done lately
    if sum(b["min"] for b in blocks) < goal:
        cand = [r for s in subjects() if s not in ("coding", "quant") for r in topic_table(s, mast) if r["m"] is None or r["m"] < 50]
        random.Random(dt.date.today().toordinal() + 1).shuffle(cand)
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
    keep, total = [], 0
    for b in blocks:
        if total + b["min"] <= goal + block // 2 or b["kind"] == "review":
            keep.append(b)
            total += b["min"]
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


def plan(fresh=False):
    p = plan_path()
    if not fresh and os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    blocks = make_plan()
    save_plan(blocks)
    return blocks


def save_plan(blocks):
    os.makedirs(LOG, exist_ok=True)
    for i, b in enumerate(blocks):
        b["n"] = i + 1
    with open(plan_path(), "w") as f:
        json.dump(blocks, f, ensure_ascii=False, indent=1)


# --------------------------------------------------------------------- AI --
def claude(prompt, tools=(), files=(), timeout=600):
    """One answer from `claude -p`. tools: claude's tools it may use (Read, WebSearch, WebFetch)."""
    if not shutil.which("claude"):
        sys.exit("learn: claude is not installed (it comes with the dev feature)")
    args = ["claude", "-p", prompt, "--output-format", "text"]
    model = conf()["model"]
    if model:
        args += ["--model", model]
    if tools:
        args += ["--allowedTools", ",".join(tools)]
    for f in files:
        args += ["--add-dir", os.path.dirname(os.path.abspath(f))]
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=ROOT if os.path.isdir(ROOT) else None)
    except subprocess.TimeoutExpired:
        sys.exit("learn: claude took too long")
    if p.returncode != 0:
        sys.exit("learn: claude failed: " + (p.stderr or p.stdout).strip()[:400])
    return p.stdout.strip()


def json_from(text):
    m = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"):text.rfind("}") + 1] if "{" in text else text
    try:
        return json.loads(raw)
    except ValueError:
        return None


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
    line = line.strip().lstrip("-*• ").strip()
    if " :: " in line or " ::? " in line or " ::: " in line or CLOZE.search(line):
        return line.replace("\n", " ")
    return None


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
    "franzoesisch": """# Französisch — Themen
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


# ------------------------------------------------- formulas for the terminal --
SUPS, SUBS = "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿˣⁱᵃᵏ", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₙₓᵢₐₖ"
SUP = str.maketrans("0123456789+-=()nxiak", SUPS)
SUB = str.maketrans("0123456789+-=()nxiak", SUBS)
SYMS = {"cdot": "·", "times": "×", "div": "÷", "pm": "±", "mp": "∓", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥",
        "neq": "≠", "ne": "≠", "approx": "≈", "equiv": "≡", "infty": "∞", "to": "→", "rightarrow": "→", "Rightarrow": "⇒",
        "Leftrightarrow": "⇔", "iff": "⇔", "implies": "⇒", "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆",
        "cup": "∪", "cap": "∩", "emptyset": "∅", "forall": "∀", "exists": "∃", "int": "∫", "sum": "Σ", "prod": "Π",
        "partial": "∂", "nabla": "∇", "Delta": "Δ", "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ",
        "epsilon": "ε", "varepsilon": "ε", "theta": "θ", "lambda": "λ", "mu": "μ", "pi": "π", "rho": "ρ", "sigma": "σ",
        "Sigma": "Σ", "tau": "τ", "phi": "φ", "varphi": "φ", "omega": "ω", "Omega": "Ω", "Phi": "Φ", "chi": "χ",
        "circ": "∘", "degree": "°", "ldots": "…", "dots": "…", "cdots": "⋯", "quad": "  ", "qquad": "    ",
        "neg": "¬", "land": "∧", "lor": "∨", "perp": "⊥", "angle": "∠", "parallel": "∥", "sim": "∼", "propto": "∝"}
BB = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ"}
SKIP = ("left", "right", "displaystyle", "limits", "big", "Big", "bigl", "bigr", "Bigl", "Bigr")


def _group(t, i):
    """The {…} group or the single token at t[i:]; returns (its text, where it ends)."""
    if i < len(t) and t[i] == "{":
        depth = 0
        for j in range(i, len(t)):
            depth += (t[j] == "{") - (t[j] == "}")
            if depth == 0:
                return t[i + 1:j], j + 1
        return t[i + 1:], len(t)
    if i < len(t) and t[i] == "\\":
        m = re.match(r"\\[A-Za-z]+", t[i:])
        if m:
            return m.group(0), i + len(m.group(0))
    return t[i:i + 1], i + 1


def _paren(x):
    return x if re.fullmatch(r"[\w.·√" + SUPS + "]+", x) else f"({x})"


def _conv(t):
    out, i = [], 0
    while i < len(t):
        ch = t[i]
        m = re.match(r"\\(d|t)?frac", t[i:])
        if m:
            a, i = _group(t, i + len(m.group(0)))
            b, i = _group(t, i)
            out.append(f"{_paren(_conv(a))}/{_paren(_conv(b))}")
        elif t.startswith("\\sqrt", i):
            a, i = _group(t, i + 5)
            a = _conv(a)
            out.append(f"√{_paren(a)}")
        elif t.startswith("\\mathbb", i):
            a, i = _group(t, i + 7)
            out.append(BB.get(a, a))
        elif re.match(r"\\(text|mathrm|mathbf|operatorname|mathit)(?![A-Za-z])", t[i:]):
            m = re.match(r"\\[a-z]+", t[i:])
            a, i = _group(t, i + len(m.group(0)))
            out.append(_conv(a))
        elif ch in "^_":
            a, i = _group(t, i + 1)
            a = _conv(a)
            small = a.translate(SUP if ch == "^" else SUB)
            if all(c in SUPS + SUBS for c in small):
                out.append(small)
            else:
                out.append(ch + (a if len(a) == 1 else f"({a})"))
        elif ch == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", t[i:])
            name = m.group(1)
            i += len(m.group(0))
            if name in SKIP:
                continue
            if name in (",", ";", ":", " "):
                out.append(" ")
            elif name == "!":
                pass
            elif name in ("{", "}", "%", "$", "&", "#"):
                out.append(name)
            elif name == "\\":
                out.append("; ")
            else:
                out.append(SYMS.get(name, name))
        elif ch in "{}":
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def pretty(s):
    """$…$ LaTeX as plain Unicode, for the terminal and the window (the phone page renders it with KaTeX)."""
    if not s or "$" not in s:
        return s
    return re.sub(r"\$\$(.+?)\$\$|\$(.+?)\$", lambda m: _conv(m.group(1) or m.group(2)), s, flags=re.S)
