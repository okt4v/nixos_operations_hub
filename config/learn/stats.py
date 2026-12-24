"""What the window's Today and Stats pages show: the numbers of a space ("" everything, school, quant) and a period.
Everything is counted again from the logs each time; only the mastery per subject is noted once a day (`snap`)."""

import datetime as dt
import json
import subprocess

import learn as L
import more as M
import matura
import planner
import practice as P

ASK = {"fermi": "Fermi", "prob": "Probability", "ev": "Expected value", "brain": "Brainteasers"}
MATHS = {"mental-math": "Basic", "mental-decimals": "Decimals", "mental-fractions": "Fractions", "mental-percent": "Percent", "mental-80in8": "80 in 8", "mental-weak": "Weak spots"}
WORK = ("blurt", "feynman", "essay", "sheet", "exam-result", "translate", "tutor", "drill", "problem", "move", "pretest", "lesson", "book", "grade", "mock")


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs)) if xs else None


def day_of(t, base):
    return int((L.day_start(t) + 3 * 3600 - base) // L.DAY)  # 3 h: the clock change must not move a day


# ------------------------------------------------------------- time at work --
def focus_blocks(base):
    """Focus blocks (timewarrior) since base: [(start, seconds, subject)]."""
    try:
        out = subprocess.run(["timew", "export", "from", dt.datetime.fromtimestamp(base).strftime("%Y-%m-%dT%H:%M:%S")],
                             capture_output=True, text=True, timeout=10).stdout
        data = json.loads(out or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    res, known = [], set(L.subjects(every=True))
    for iv in data:
        sub = next((t for t in iv.get("tags", []) if t in known), None)
        if sub:
            a, b = (dt.datetime.strptime(iv[k], "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc).timestamp() if k in iv else L.NOW for k in ("start", "end"))
            res.append((a, min(b - a, 4 * 3600), sub))
    return res


def study_time(days):
    """[{subject: seconds}] per day, oldest first. Three sources see the same work: the window's own clock, the seconds
    logged with cards and exercises, and focus blocks. Per day and subject the largest counts, they are never added."""
    base = L.day_start() - (days - 1) * L.DAY
    sources = [[{} for _ in range(days)] for _ in range(3)]

    def add(src, t, sub, secs):
        i = day_of(t, base)
        if 0 <= i < days and secs:
            sources[src][i][sub or ""] = sources[src][i].get(sub or "", 0) + secs

    for r in L.read_log("time"):
        add(0, r["t"], r.get("subject"), r.get("s") or 0)
    for r in L.reviews():
        add(1, r["t"], r["sub"], min(r.get("s") or 0, 300))
    for e in L.read_log("events"):
        add(1, e["t"], e.get("subject"), min(e.get("secs") or 0, 3 * 3600))
    for t, secs, sub in focus_blocks(base):
        add(2, t, sub, secs)
    return [{k: max(src[i].get(k, 0) for src in sources) for k in set().union(*(src[i] for src in sources))} for i in range(days)]


def minutes(day, space=""):
    return round(sum(v for k, v in day.items() if L.in_space(k, space)) / 60)


# ----------------------------------------------------------------- mastery --
def subject_mastery():
    """{subject: {m: mean of the topics begun, begun, topics, matura, matura_begun, due, cards}}"""
    mast, out = L.mastery(), {}
    for s in L.subjects():
        rows = L.topic_table(s, mast)
        mat = [r for r in rows if r["matura"]]
        out[s] = {"m": mean([r["m"] for r in rows]), "begun": sum(r["m"] is not None for r in rows), "topics": len(rows),
                  "matura": len(mat), "matura_begun": sum(r["m"] is not None for r in mat),
                  "due": sum(r["due"] or 0 for r in rows), "cards": sum(r["cards"] or 0 for r in rows)}
    return out


def snap():
    """Once a day: the mastery per subject, so that Stats can show how it moves (it cannot be counted back later)."""
    old = L.read_log("snap")
    if not old or old[-1]["t"] < L.day_start():
        L.log("snap", {"m": {s: e["m"] for s, e in subject_mastery().items() if e["m"] is not None}})


# --------------------------------------------------------------- the window --
def dashboard(space=""):
    """Today, of a space."""
    snap()
    pr, every = L.progress(space), L.all_cards()
    cards = [c for c in every if L.in_space(c["subject"], space)]
    st = L.states()
    ids = {c["id"] for c in cards}
    mine = {k: v for k, v in st.items() if k in ids} if space else st
    due, new = L.queue(f"@{space}" if space else "", every, st)
    rs = L.retention_stats(mine, space)
    mast = L.mastery(cards, st)
    weak = sorted(((f"{s}/{t}", e["m"]) for (s, t), e in mast.items() if e["m"] is not None and s != "inbox" and t and L.in_space(s, space)),
                  key=lambda x: x[1])[:5]
    today, day = L.history(1, space)[0], study_time(1)[0]
    plan = []
    for b in L.plan():
        if b["kind"] == "review" and not b["subject"] and not space and b["state"] == "todo":  # as it is now, not as it was in the morning
            plan.append({**b, "why": f"{len(due)} due, {len(new)} new" if due or new else "all cards are done for now"})
        elif b["subject"] or not space:
            if L.in_space(b["subject"], space):
                plan.append(b)
        elif due or new or b["state"] != "todo":  # the block with every subject's cards: this space's part of it
            n = len(due) + len(new)
            plan.append({**b, "min": max(1, min(b["min"], round(n * 8 / 60))), "why": f"{len(due)} due, {len(new)} new"} if b["state"] == "todo" else b)
    marks = [m["avg"] for m in L.marks().values() if m["avg"]]
    asked = [e["score"] for e in L.events("quant") if e.get("kind") == "drill" and e.get("topic") == "interview" and e.get("score") is not None]
    pl = planner.overview(space)
    return {"lessons": pl["lessons"], "day": pl["day"], "homework": pl["homework"],
            "school": {k: pl["school"].get(k) for k in ("on", "at", "tried", "error", "again")}, "edu": pl["edu"], "goals": pl["goals"], "report": bool(M.report_due()), "space": space, "due": len(due), "new": len(new), "streak": pr["streak"], "best": pr["best"], "done": pr["today"],
            "level": pr["level"], "xp": pr["xp"], "this": pr["this"], "next": pr["next"], "matura": L.matura_days(),
            "tests": [t for t in pl["tests"] if t["days"] <= 21], "dates": matura.soon(40) if space != "quant" else [], "plan": plan,
            "retention": rs["retention"], "forecast": rs["forecast"], "learned": rs["learned"], "mature": rs["mature"],
            "weak": weak, "names": {f"{s}/{t['slug']}": t["name"] for s in L.subjects(every=True) for t in L.topics(s)}, "cards": len(cards),
            "focus": round(L.focus_left(), 1), "block": int(L.conf()["block"]), "today_reviews": today["n"],
            "minutes": minutes(day, space), "goal": int(L.conf()["goal"]),
            "mark": round(sum(marks) / len(marks), 2) if marks else None, "asked": mean(asked[-10:]), "asked_n": len(asked),
            "maths": L.drill_best().get("mental-math", {}).get("best"),
            "pnl": sum(e["n"] for e in L.events("quant") if e.get("topic") == "market-making" and e.get("n") is not None)}


def totals(times, hist, evs, space):
    """A period in numbers."""
    work = [e for e in evs if e.get("kind") in WORK]
    checked = sum(h["checked"] for h in hist)
    return {"min": sum(minutes(d, space) for d in times), "reviews": sum(h["n"] for h in hist), "work": len(work),
            "ret": round(100 * sum(h["ok"] for h in hist) / checked) if checked else None,
            "score": mean([e.get("score") for e in work])}


def overview(days=30, space=""):
    days = max(7, min(days, 366))
    base = L.day_start() - (days - 1) * L.DAY
    both = study_time(2 * days)  # the period before, to compare
    hist = L.history(2 * days, space)
    evs = L.events(space)
    old = [e for e in evs if -days <= day_of(e["t"], base) < 0]
    now_ = [e for e in evs if day_of(e["t"], base) >= 0]
    out = {"days": days, "space": space, "goal": int(L.conf()["goal"]), "now": totals(both[days:], hist[days:], now_, space),
           "prev": totals(both[:days], hist[:days], old, space),
           "streak": L.progress(space)["streak"], "best": L.progress(space)["best"]}
    seen = {}
    for e in now_:
        if e.get("kind") in WORK:
            seen[day_of(e["t"], base)] = seen.get(day_of(e["t"], base), 0) + 1
    out["now"]["active"] = sum(bool(minutes(d, space) or h["n"] or seen.get(i)) for i, (d, h) in enumerate(zip(both[days:], hist[days:])))
    per = [{"day": h["day"], "school": minutes(d, "school"), "quant": minutes(d, "quant"), "n": h["n"], "ok": h["ok"], "checked": h["checked"],
            "work": seen.get(i, 0)} for i, (d, h) in enumerate(zip(both[days:], hist[days:]))]
    step = 1 if days <= 31 else 7  # longer periods by week
    while len(per) % step:
        per.insert(0, {**per[0], **{k: 0 for k in ("school", "quant", "n", "ok", "checked", "work")}})
    out["step"] = step
    out["per"] = [{"day": chunk[-step]["day"], "end": chunk[-1]["day"], **{k: sum(x[k] for x in chunk) for k in ("school", "quant", "n", "ok", "checked", "work")}}
                  for chunk in (per[i:i + step] for i in range(0, len(per), step))]
    for p in out["per"]:
        p["ret"] = round(100 * p["ok"] / p["checked"]) if p["checked"] >= 5 else None
    act = L.progress(space)["days"]
    out["heat"] = [act.get((dt.date.today() - dt.timedelta(days=i)).isoformat(), 0) for i in range(181, -1, -1)]
    out["subjects"] = subjects(both, days, base, space)
    out["trend"] = trend(base, space)
    out["school"] = school(base) if space != "quant" else None
    out["quant"] = quant(base) if space != "school" else None
    out["memory"] = memory(space)
    out["errors"] = errors(base, space)
    out["activity"] = activity(base, space)
    out["achievements"] = L.achievements()
    return out


def subjects(both, days, base, space):
    """A row per subject: time (and the period before), reviews, mastery, topics begun, marks, the next test."""
    revs, marks, tests, evs, clock = L.reviews(space), L.marks(), L.tests(60), L.events(space), L.read_log("time")
    secs = lambda s, part: round(sum(d.get(s, 0) for d in part) / 60)  # noqa: E731
    rows = []
    for s, e in subject_mastery().items():
        if not L.in_space(s, space):
            continue
        last = max([r["t"] for r in revs if r["sub"] == s] + [x["t"] for x in clock if x.get("subject") == s] + [x["t"] for x in evs if x.get("subject") == s and x.get("kind") in WORK], default=None)
        rows.append({"subject": s, **e, "min": secs(s, both[days:]), "prev": secs(s, both[:days]),
                     "reviews": sum(r["sub"] == s and r["t"] >= base for r in revs), "last": last, "mark": (marks.get(s) or {}).get("avg"),
                     "test": next((t["days"] for t in tests if t["subject"] == s), None)})
    return sorted(rows, key=lambda r: (-r["min"], -(r["last"] or 0), r["subject"]))


def trend(base, space):
    """The mean mastery of the space per noted day: [{day, m}]."""
    out = {}
    for x in L.read_log("snap"):
        if x["t"] >= base:
            m = mean([v for s, v in x["m"].items() if L.in_space(s, space)])
            if m is not None:
                out[dt.date.fromtimestamp(L.day_start(x["t"]) + 3600).isoformat()] = m
    return [{"day": d, "m": m} for d, m in sorted(out.items())]


def school(base):
    """Marked school work, per kind (the newest last), and the Matura pool."""
    kinds = {}
    for e in L.events("school"):
        if e.get("kind") in ("blurt", "feynman", "sheet", "essay", "translate", "exam-result", "drill") and e.get("score") is not None and e["t"] >= base:
            kinds.setdefault("forms" if e["kind"] == "drill" else "mock Matura" if e["kind"] == "exam-result" else e["kind"], []).append(
                {"t": e["t"], "v": e["score"], "what": "/".join(x for x in (e["subject"], e.get("topic")) if x)})
    return {"scores": kinds, "marks": {s: [{"t": e["t"], "v": e["grade"], "what": e.get("what", "")} for e in m["entries"]] for s, m in L.marks().items()}}


def quant(base):
    evs = [e for e in L.events("quant") if e["t"] >= base]
    asked = [e for e in evs if e.get("kind") == "drill" and e.get("topic") == "interview" and e.get("score") is not None]
    rows = []
    for k in list(ASK) + [None]:
        es = [e for e in asked if e.get("drill") == k]
        if es:
            rows.append({"name": ASK.get(k, "Earlier ones"), "id": k, "n": len(es), "score": mean([e["score"] for e in es]), "right": sum(e["score"] >= 80 for e in es),
                         "secs": mean([e.get("secs") for e in es]), "hints": sum(bool(e.get("hint")) for e in es)})
    maths = {}
    for e in evs:
        if e.get("topic") in MATHS and e.get("n") is not None:
            maths.setdefault(MATHS[e["topic"]], []).append({"t": e["t"], "v": e["n"], "secs": e.get("secs")})
    games = [{"t": e["t"], "v": e["n"]} for e in evs if e.get("topic") == "market-making" and e.get("n") is not None]
    solved = M.solved_problems()
    sums = sorted(([k, v["secs"], v["n"], v["slow"]] for k, v in M.sum_times().items() if v["n"] >= 2), key=lambda x: -x[1])
    mocks = [{"t": e["t"], "v": e["score"]} for e in evs if e.get("kind") == "mock"]
    return {"sums": sums, "mocks": mocks, "levels": P.levels(), "asked": [{"t": e["t"], "v": e["score"], "what": e.get("q", "")} for e in asked], "kinds": rows, "maths": maths, "games": games,
            "best": {MATHS[k]: v["best"] for k, v in L.drill_best().items() if k in MATHS},
            "dsa": [[cat, sum(solved.get(p, 0) >= 100 for p in ps.split()), len(ps.split())] for cat, ps in M.BLIND75.items()]}


def memory(space):
    """The cards: where they stand, how sure against how right, when in the day."""
    st, off = L.states(), L.suspended()
    stage = {"new": 0, "learning": 0, "young": 0, "long-term": 0, "set aside": 0}
    for c in L.all_cards():
        if L.in_space(c["subject"], space):
            s = st.get(c["id"])
            stage["set aside" if c["id"] in off else "new" if not s else "learning" if s["s"] < 3 else "young" if s["s"] < 21 else "long-term"] += 1
    ids = {c["id"] for c in L.all_cards() if L.in_space(c["subject"], space)}
    return {"stage": stage, "confidence": L.calibration(space), "hours": L.by_hour(space),
            "forecast": L.retention_stats({k: v for k, v in st.items() if k in ids}, space)["forecast"]}


def errors(base, space):
    es = [e for e in L.read_log("errors") if e["t"] >= base and L.in_space(e.get("subject"), space)]
    why, sub = {}, {}
    for e in es:
        why[e.get("why") or "other"] = why.get(e.get("why") or "other", 0) + 1
        sub[e.get("subject") or "none"] = sub.get(e.get("subject") or "none", 0) + 1
    by = lambda d: sorted(d.items(), key=lambda kv: -kv[1])  # noqa: E731
    return {"n": len(es), "why": by(why), "subject": by(sub), "list": es[::-1][:60]}


def activity(base, space):
    """What you did, the newest first: exercises one by one, the cards of a day and subject together."""
    out = [{k: e.get(k) for k in ("t", "kind", "subject", "topic", "score", "n", "secs", "drill", "q", "name")} for e in L.events(space)
           if e["t"] >= base and e.get("kind") in WORK]
    cards = {}
    for r in L.reviews(space):
        if r["t"] >= base:
            e = cards.setdefault((day_of(r["t"], base), r["sub"]), {"t": 0, "kind": "cards", "subject": r["sub"], "n": 0, "secs": 0, "good": 0})
            e["t"] = r["t"]
            e["n"] += 1
            e["good"] += r["g"] > 1
            e["secs"] += min(r.get("s") or 0, 300)
    for e in cards.values():
        e["score"] = round(100 * e.pop("good") / e["n"])
    return sorted(out + list(cards.values()), key=lambda e: -e["t"])[:80]
