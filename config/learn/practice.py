"""The window's Practice page: each drill as steps, JSON in (stdin) and out (`learn practice <step> ...`).
The terminal's `learn drill` uses the same steps (interview questions here; the others are in more.py and school.py)."""

import json
import os
import sys

import learn as L
import more as M
import school as S
from ui import die, where_arg

ASK = {"fermi": "a Fermi estimation question (order of magnitude)",
       "prob": "a probability question (dice, cards, coins, conditional probability, expected value)",
       "ev": "an expected-value / betting game question as asked in trading interviews",
       "brain": "a logic brainteaser as asked in quant interviews"}
MARKING = {"fermi": """This is a Fermi estimate: judge the order of magnitude and the reasoning, not the digits. Within a factor of 3
of the model answer is right (90-100), within a factor of 10 partly right (50-80), further off is wrong. If they show
their steps, say which assumption or unit went wrong."""}


def grade_answer(question, answer, model_answer, subject, quiet=False, extra=""):
    prompt = f"""{L.TUTOR}
Mark this answer to a study question. {L.speak(subject)}
Question: {question}
Model answer (what a full answer contains): {model_answer or '(none given: use your own knowledge)'}
Student's answer: {answer}
{extra}
Reply with JSON only: {{"score": 0-100, "rating": 1-4, "correct": true|false, "missing": ["..."], "wrong": ["..."],
"feedback": "two or three sentences: what was right, what is missing or wrong, the one thing to remember"}}
rating: 1 = wrong or mostly missing, 2 = partly right, 3 = right, 4 = complete and precise. Be strict but fair:
wording does not matter, content does. Decimal commas are fine."""
    if not quiet:
        from ui import busy
        busy("marking…")
    res = L.json_from(L.claude(prompt)) or {}
    if res.get("rating") not in (1, 2, 3, 4):
        res["rating"] = 3 if res.get("correct") else 1
    return res


def question(kind):
    """An interview question: {kind, q, answer, steps, hint}."""
    if kind not in ASK:
        die("a question: " + " ".join(ASK))
    seen = [e["q"] for e in L.read_log("events") if e.get("kind") == "drill" and e.get("q")][-15:]
    q = L.json_from(L.claude(f"""{L.TUTOR}
Give {ASK[kind]}, interview level (Jane Street / Optiver / SIG style), solvable in 2–5 minutes without a computer.
Not one of these: {'; '.join(seen)}
Reply with JSON only (escape every backslash in it): {{"q": "the question", "answer": "the exact answer alone (a number or short phrase)",
"steps": ["the solution in 2-6 short steps, one idea each, without numbering"], "hint": "a hint that does not give it away"}}""")) or {}
    if not q.get("q"):
        die("no question came back")
    steps = q.get("steps") or q.get("solution") or []
    return {"kind": kind, "q": str(q["q"]), "answer": str(q.get("answer", "")), "hint": str(q.get("hint") or ""),
            "steps": [str(x) for x in steps] if isinstance(steps, list) else [str(steps)]}


def mark(q, ans, secs, hinted=False):
    """The answer marked (an empty one: given up), logged, a weak one into the error log."""
    res = {"score": 0, "correct": False, "feedback": ""}
    if ans:
        res = grade_answer(q["q"], ans, q["answer"] + " — " + " ".join(q["steps"]), "quant", True, MARKING.get(q["kind"], ""))
        if res.get("score") is None:
            die("no marking I could read")
    res = {**res, "score": int(res["score"]), "correct": bool(res.get("correct")), "feedback": res.get("feedback") or "", "secs": secs}
    L.log("events", {"kind": "drill", "subject": "quant", "topic": "interview", "drill": q["kind"], "score": res["score"],
                     "q": q["q"][:120], "secs": secs, **({"hint": True} if hinted else {})})
    if res["score"] < 60:
        L.add_error(f"{q['q'][:160]} → {q['answer']}", "method", "quant", "interview", "drill")
    return res


def log_problem(name, res, idea):
    """A coding problem solved (ok) or not (fail): it comes back in review, to be outlined again."""
    idea = " ".join(idea.split()) or "?"
    front = f"Solve again: {name} — outline the approach and its complexity"
    path = L.topic_file("coding", "problems")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write("# Problems\nCoding problems to solve again. `learn problem` adds them; review asks for the approach.\n\n")
        f.write(f"{front} ::? {idea}\n")
    cid = L.card_id("coding", "problems", "explain", front)
    L.log("reviews", {"id": cid, "g": 3 if res == "ok" else 1, "s": 0})
    L.log("events", {"kind": "problem", "subject": "coding", "topic": "problems", "score": 100 if res == "ok" else 30, "name": name})
    if res == "fail":
        L.add_error(f"could not solve {name}: {idea}", "method", "coding", "problems", "problem")


def overview():
    """What each drill's tile says: {drill: "best 31 · 4 runs"}."""
    out = {k: f"best {v['best']} · last {v['last']}" for k, v in L.drill_best().items()}
    avg = {}
    for e in L.read_log("events"):
        if e.get("kind") == "drill" and e.get("score") is not None:
            avg.setdefault(e.get("drill") or (e["subject"] if e.get("topic") == "konjugation" else ""), []).append(e["score"])
        elif e.get("kind") in ("translate", "move") and e.get("score") is not None:
            avg.setdefault("translate-" + e["subject"] if e["kind"] == "translate" else "move", []).append(e["score"])
    for k, v in avg.items():
        if k:
            out[k] = f"{len(v)} done · Ø {round(sum(v[-10:]) / len(v[-10:]))}%"
    solved = M.solved_problems()
    names = [p for ps in M.BLIND75.values() for p in ps.split()]
    out["dsa"] = f"{sum(solved.get(p, 0) >= 100 for p in names)} of {len(names)} solved"
    return out


def maths(mode):
    """A run of mental maths: the questions with their exact answers, the clock and the record."""
    inner, secs, limit = ("mixed80", 480, 80) if mode == "80in8" else (mode, 120, 0)
    if inner not in ("basic", "decimals", "fractions", "percent", "mixed80"):
        die("maths basic|decimals|fractions|percent|80in8")
    topic = M.math_topic(inner)
    qs = [M._q(inner) for _ in range(limit or 300)]
    return {"topic": topic, "secs": secs, "limit": limit, "best": L.drill_best().get(topic, {}).get("best", 0),
            "qs": [[q, f"{a.numerator}/{a.denominator}"] for q, a in qs]}


def main(args):
    step, rest = (args[0], args[1:]) if args else ("", [])
    given = {}
    if step in ("mark", "score", "mm", "debrief", "formsdone", "pretestdone", "translated", "moved", "keep", "problem", "reflect", "track"):
        raw = sys.stdin.read()
        given = json.loads(raw) if raw.strip() else {}
    g = given.get
    if step == "overview":
        out = overview()
    elif step == "question":
        out = question(rest[0] if rest else "")
    elif step == "mark":
        out = mark(g("q"), (g("ans") or "").strip(), int(g("secs") or 0), g("hinted"))
    elif step == "maths":
        out = maths(rest[0] if rest else "basic")
    elif step == "score":
        L.log("events", {"kind": "drill", "subject": "quant", "topic": g("topic"), "n": g("n"), "secs": g("secs")})
        out = {}
    elif step == "mm":  # no game: a new one; {game, bid, ask}: the next round
        out = M.mm_quote(g("game"), float(g("bid")), float(g("ask"))) if g("game") else M.mm_new()
    elif step == "debrief":
        out = {"text": M.mm_debrief(g("game"))}
    elif step == "forms":
        out = {"lang": rest[0], "items": M.forms(rest[0], " ".join(rest[1:]))}
    elif step == "formsdone":
        marks, score = M.forms_done(g("lang"), g("items"))
        out = {"marks": marks, "score": score}
    elif step == "pretest":
        s, t = where_arg(rest[0] if rest else "")
        out = {"where": f"{s}/{t}", "items": M.pretest_questions(s, t)}
    elif step == "pretestdone":
        right, path = M.pretest_done(*g("where").split("/", 1), g("items"))
        out = {"marks": [3 if r else 1 for r in right], "file": path}
    elif step == "text":
        out = S.translate_task(rest[0] if rest else "", " ".join(rest[1:]))
    elif step == "translated":
        out = S.translate_mark(g("subject"), g("task"), g("text").strip(), int(g("secs") or 0))
    elif step == "move":
        out = M.move_pick()
    elif step == "moved":
        out = M.move_check(g("quote"), g("text").strip())
    elif step == "keep":
        good = [c for c in (L.clean_card(" ".join(x.split())) for x in g("cards") or []) if c]
        if not good:
            die("no card in that")
        out = {"n": len(good), "file": L.append_cards(g("subject"), g("topic"), good, g("heading") or "Practice")}
    elif step == "dsa":
        solved = M.solved_problems()
        out = {cat: [{"name": p, "state": "new" if p not in solved else "ok" if solved[p] >= 100 else "tried"} for p in ps.split()]
               for cat, ps in M.BLIND75.items()}
    elif step == "problem":
        log_problem(g("name"), "ok" if g("ok") else "fail", g("idea") or "")
        out = {}
    elif step == "track":  # the window: time at work per subject and page
        for r in g("times") or []:
            if r.get("s", 0) >= 5:
                L.log("time", {"subject": r.get("subject") or "", "page": r.get("page") or "", "s": round(r["s"])})
        out = {}
    elif step == "reflect":
        if g("learned") or g("unclear"):
            L.log("events", {"kind": "reflect", **{k: g(k) or "" for k in ("subject", "topic", "learned", "unclear")}})
        out = {}
    else:
        die("learn practice overview|question|mark|maths|score|mm|debrief|forms|formsdone|pretest|pretestdone|text|translated|"
            "move|moved|keep|dsa|problem|reflect|track")
    print(json.dumps(out, ensure_ascii=False))
