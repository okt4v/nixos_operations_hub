"""The window's Practice page: each drill as steps, JSON in (stdin) and out (`learn practice <step> ...`).
The terminal's `learn drill` uses the same steps (interview questions here; the others are in more.py and school.py)."""

import datetime as dt
import json
import os
import random
import sys

import learn as L
import more as M
import planner
import school as S
from ui import die, where_arg

ASK = {"fermi": "a Fermi estimation question (order of magnitude)",
       "prob": "a probability question (dice, cards, coins, conditional probability, expected value)",
       "ev": "an expected-value / betting game question as asked in trading interviews",
       "brain": "a logic brainteaser as asked in quant interviews"}
ASK_NAME = {"fermi": "Fermi estimate", "prob": "Probability", "ev": "Expected value", "brain": "Brainteaser"}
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
    res = L.ask({"score": "score", "rating": int, "correct": bool, "missing": [str], "wrong": [str], "feedback": str}, prompt, free=subject or True)
    if res.get("rating") not in (1, 2, 3, 4):
        res["rating"] = 3 if res.get("correct") else 1
    return res


LEVELS = {1: "a warm-up: one idea, whole numbers, solvable in a minute or two", 2: "easy interview level: one or two steps",
          3: "a typical first-round interview question: two or three steps, one trap",
          4: "a hard interview question (Jane Street / Optiver / SIG later rounds): several steps or a clever idea",
          5: "among the hardest asked in quant interviews: it needs real insight, still solvable without a computer"}


def levels():
    """{kind: the level (1-5, with halves as you go) its last answers put you at}: a right answer without a hint moves it up half a
    level, a wrong one down."""
    lv = dict.fromkeys(ASK, 2.0)
    for e in L.read_log("events"):
        if e.get("kind") == "drill" and e.get("drill") in lv and e.get("score") is not None:
            up = 0.5 if e["score"] >= 80 and not e.get("hint") else 0.25 if e["score"] >= 80 else -0.5 if e["score"] < 50 else 0
            if up > 0 and (e.get("level") or 2) < int(lv[e["drill"]]):
                up = 0  # an easier one than your level proves nothing
            lv[e["drill"]] = min(5.0, max(1.0, lv[e["drill"]] + up))
    return lv


def weakest():
    """The kind you need most: the lowest level, the least asked of those; sometimes another one."""
    lv, n = levels(), dict.fromkeys(ASK, 0)
    for e in L.read_log("events"):
        if e.get("drill") in n:
            n[e["drill"]] += 1
    if random.random() < 0.25:
        return random.choice(list(ASK))
    return min(ASK, key=lambda k: (lv[k], n[k], random.random()))


def question(kind):
    """An interview question at your level: {kind, level, q, answer, steps, hint}. kind mix: what you need most."""
    if kind == "mix":
        kind = weakest()
    if kind not in ASK:
        die("a question: mix " + " ".join(ASK))
    level = int(levels()[kind])
    wrong = [e["q"] for e in L.read_log("events") if e.get("drill") == kind and (e.get("score") or 0) < 50 and e.get("q")][-4:]
    seen = [e["q"] for e in L.read_log("events") if e.get("kind") == "drill" and e.get("q")][-15:]
    q = L.ask({"q": str, "answer": str, "steps": [str], "hint": str}, f"""{L.TUTOR}
Give {ASK[kind]}, as asked in quant trading interviews, without a computer. Difficulty {level} of 5: {LEVELS[level]}.
{'They got these wrong lately; half of the time test the same idea in a new setting: ' + ' | '.join(wrong) if wrong else ''}
Not one of these: {'; '.join(seen)}
Reply with JSON only (escape every backslash in it): {{"q": "the question", "answer": "the exact answer alone (a number or short phrase)",
"steps": ["the solution in 2-6 short steps, one idea each, without numbering"], "hint": "a hint that does not give it away"}}""")
    if not q.get("q"):
        die("no question came back")
    steps = q.get("steps") or q.get("solution") or []
    return {"kind": kind, "level": level, "name": ASK_NAME[kind], "q": str(q["q"]), "answer": str(q.get("answer", "")), "hint": str(q.get("hint") or ""),
            "steps": [str(x) for x in steps] if isinstance(steps, list) else [str(steps)]}


def mark(q, ans, secs, hinted=False):
    """The answer marked (an empty one: given up), logged, a weak one into the error log."""
    res = {"score": 0, "correct": False, "feedback": ""}
    if ans:
        res = grade_answer(q["q"], ans, q["answer"] + " — " + " ".join(q["steps"]), "quant", True, MARKING.get(q["kind"], ""))
        if res.get("score") is None:
            die("no marking I could read")
    res = {**res, "score": int(res["score"]), "correct": bool(res.get("correct")), "feedback": res.get("feedback") or "", "secs": secs}
    L.log("events", {"kind": "drill", "subject": "quant", "topic": "interview", "drill": q["kind"], "level": q.get("level"), "score": res["score"],
                     "q": q["q"][:120], "secs": secs, **({"hint": True} if hinted else {})})
    if res["score"] < 60:
        L.add_error(f"{q['q'][:160]} → {q['answer']}", "method", "quant", "interview", "drill")
    return {**res, "level": levels()[q["kind"]]}


# ------------------------------------------------------------ mock interview --
INTERVIEWER = """You are interviewing a student for an internship at a quantitative trading firm. You are friendly, sharp and brief.
Ask ONE question at a time, mixing probability, expected value and betting games, estimation, mental arithmetic and a brainteaser; about
their level: {levels} (1 easy, 5 hardest). After an answer do what a real interviewer does: say shortly whether it holds, push back once when
the reasoning is thin ("are you sure?", "what if the die were loaded?"), give a small nudge when they are stuck, then move on to the next one.
Never give a full solution and never break the role. Two to five sentences a turn; maths in $...$. Speak English."""


def interview(msg, sid, left):
    """One turn: {reply, session}."""
    lv = ", ".join(f"{ASK_NAME[k]} {v:g}" for k, v in levels().items())
    clock = f"\n\n[{left} minutes are left" + ("; this is the last question, then say goodbye]" if left <= 4 else "]")
    reply, new = L.talk((msg or "(The candidate joins the call. Greet them in one sentence and ask the first question.)") + clock, INTERVIEWER.format(levels=lv), sid)
    return {"reply": reply, "session": new}


def interview_done(log, secs):
    """The debrief, written; every question counts for its kind's level."""
    said = "\n\n".join(f"{'Candidate' if who == 'me' else 'Interviewer'}: {t}" for who, t in log)
    res = L.ask({"score": "score", "verdict": str, "questions": [{"q": str, "kind": str, "level": int, "score": "score", "comment": str, "answer": str}], "thinking": str, "talking": str, "do": [str]}, f"""You ran this interview for a quantitative trading internship ({secs // 60} minutes). Write the debrief for the candidate, a
student in their 7th year of Gymnasium. Judge only what is in the transcript; be honest and concrete.
{said[:40000]}

Reply with JSON only: {{"score": 0-100, "verdict": "one sentence: would you take them to the next round, and why",
"questions": [{{"q": "the question, short", "kind": "fermi|prob|ev|brain", "level": 1-5, "score": 0-100, "comment": "what was good or missing", "answer": "the right answer, short"}}],
"thinking": "how they reason and check themselves", "talking": "how they communicate", "do": ["the two or three things to practise"]}}""")
    if res.get("score") is None:
        die("no debrief came back")
    for q in res.get("questions") or []:
        if q.get("kind") in ASK and isinstance(q.get("score"), (int, float)):
            L.log("events", {"kind": "drill", "subject": "quant", "topic": "interview", "drill": q["kind"], "level": q.get("level") or 3, "score": round(q["score"]),
                             "q": str(q.get("q", ""))[:120], "mock": True})
            if q["score"] < 50:
                L.add_error(f"{q.get('q')} → {q.get('answer')}", "method", "quant", "interview", "mock interview")
    L.log("events", {"kind": "mock", "subject": "quant", "topic": "mock-interview", "score": round(res["score"]), "secs": secs})
    d = os.path.join(L.ROOT, "quant", "blurts")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"interview-{dt.datetime.now():%Y-%m-%d-%H%M}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# Mock interview, {dt.date.today()}: {res['score']}/100\n\n{res.get('verdict', '')}\n\n"
                + "".join(f"- {q.get('q')} ({q.get('score')}/100): {q.get('comment')} Answer: {q.get('answer')}\n" for q in res.get("questions") or [])
                + "\n## Practise\n\n" + "".join(f"- {x}\n" for x in res.get("do") or []) + f"\n## Transcript\n\n{said}\n")
    return {**res, "file": path}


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
    lv = levels()
    for k in ASK:
        if k in out:
            out[k] = f"level {lv[k]:g} of 5 · " + out[k].split(" · ")[-1]
    low = min(ASK, key=lambda k: lv[k])
    out["mix"] = f"weakest: {ASK_NAME[low]} (level {lv[low]:g})" if avg else ""
    weak = M.weak_sums(1)[0]
    out["weak"] = "now: " + "  ".join(weak[:4]) if weak else ""
    mocks = [e["score"] for e in L.read_log("events") if e.get("kind") == "mock"]
    out["mock"] = f"{len(mocks)} done · last {mocks[-1]}%" if mocks else ""
    exams = [e for e in L.read_log("events") if e.get("kind") == "exam-result"]
    out["exam"] = f"{len(exams)} done · last Note {exams[-1].get('grade')}" if exams else ""
    solved = M.solved_problems()
    names = [p for ps in M.BLIND75.values() for p in ps.split()]
    out["dsa"] = f"{sum(solved.get(p, 0) >= 100 for p in names)} of {len(names)} solved"
    return out


def maths(mode):
    """A run of mental maths: the questions with their exact answers, the clock and the record."""
    if mode == "weak":
        weak, qs = M.weak_sums()
        if not weak:
            die("not enough to tell yet: do two or three runs of the other mental maths first")
        return {"topic": "mental-weak", "secs": 120, "limit": 0, "best": L.drill_best().get("mental-weak", {}).get("best", 0), "about": "  ".join(weak),
                "qs": [[q, f"{a.numerator}/{a.denominator}", M.sum_kind(q)] for q, a in qs]}
    inner, secs, limit = ("mixed80", 480, 80) if mode == "80in8" else (mode, 120, 0)
    if inner not in ("basic", "decimals", "fractions", "percent", "mixed80"):
        die("maths basic|decimals|fractions|percent|80in8")
    topic = M.math_topic(inner)
    qs = [M._q(inner) for _ in range(limit or 300)]
    return {"topic": topic, "secs": secs, "limit": limit, "best": L.drill_best().get(topic, {}).get("best", 0),
            "qs": [[q, f"{a.numerator}/{a.denominator}", M.sum_kind(q)] for q, a in qs]}


def main(args):
    step, rest = (args[0], args[1:]) if args else ("", [])
    given = {}
    if step in ("mark", "score", "mm", "debrief", "formsdone", "pretestdone", "translated", "moved", "keep", "problem", "reflect", "track", "interview", "interviewdone", "exammake", "exammark", "settings", "topics", "timetable", "goal", "dropgoal", "nolesson", "homework", "addhomework", "drophomework", "untisname", "aba", "matura"):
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
        L.log("events", {"kind": "drill", "subject": "quant", "topic": g("topic"), "n": g("n"), "secs": g("secs"), **({"sums": g("sums")} if g("sums") else {})})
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
        good, have = L.fresh(g("subject"), g("topic"), good)  # the same card twice would only be dropped later, without a word
        out = {"n": len(good), "skipped": len(have), "file": L.append_cards(g("subject"), g("topic"), good, g("heading") or "Practice") if good else ""}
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
    elif step == "interview":
        out = interview(g("msg") or "", g("session") or "", int(g("left") or 0))
    elif step == "interviewdone":
        out = interview_done(g("log"), int(g("secs") or 0))
    elif step == "examsubjects":
        out = {s: M.EXAM.get(s, (180,))[0] for s in L.subjects() if L.in_space(s, "school")}
        out = dict(sorted(out.items(), key=lambda kv: kv[0] not in M.EXAM))
    elif step == "exammake":
        out = M.exam_make(g("subject"), int(g("minutes") or 0))
    elif step == "exammark":
        work, typed = list(g("files") or []), (g("text") or "").strip()
        if typed:
            p = g("exam")[:-3] + "-antwort.txt"
            with open(p, "w", encoding="utf-8") as f:
                f.write(typed + "\n")
            work.append(p)
        if not work:
            die("photos of your work, or typed answers")
        out = M.exam_mark(g("subject"), work, g("exam"))
    elif step == "report":
        out = M.report()
    elif step == "reports":
        out = {"reports": M.reports(), "due": bool(M.report_due())}
    elif step == "settings":
        for k in ("goal", "block", "new"):
            if str(g(k) or "").isdigit():
                L.set_conf(k, str(g(k)))
        out = {}
    elif step == "topics":  # the topics of a test
        planner.set_topics(g("key"), g("topics") or [])
        out = {}
    elif step == "timetable":
        with planner.change() as d:
            d["timetable"] = {k: [s for s in v if s in L.subjects()] for k, v in (g("days") or {}).items() if k in planner.DAYS}
        out = {}
    elif step == "goal":
        msg = planner.add_goal(given)
        if msg:
            die(msg)
        out = {}
    elif step == "dropgoal":
        planner.drop_goal(g("id"))
        out = {}
    elif step == "homework":
        planner.tick([str(i) for i in g("ids") or [g("id")]], bool(g("done")))
        out = {}
    elif step == "addhomework":  # said in class, in no WebUntis
        if msg := planner.add_homework(g("subject"), g("text"), g("due")):
            die(msg)
        out = {}
    elif step == "drophomework":
        planner.drop_homework(str(g("id")))
        out = {}
    elif step == "untisname":  # which of your subjects a WebUntis one is
        with planner.change() as d:
            d["names"][g("name")] = g("subject") if g("subject") in L.subjects() else ""
        out = {}
    elif step == "aba":
        import aba
        out = aba.do(given)
    elif step == "matura":
        import matura
        out = matura.do(given)
    elif step == "nolesson":
        L.log("events", {"kind": "nolesson", "subject": g("subject")})
        out = {}
    elif step == "reflect":
        if g("learned") or g("unclear"):
            L.log("events", {"kind": "reflect", **{k: g(k) or "" for k in ("subject", "topic", "learned", "unclear")}})
        out = {}
    else:
        die("learn practice overview|question|mark|maths|score|mm|debrief|forms|formsdone|pretest|pretestdone|text|translated|"
            "move|moved|keep|dsa|problem|reflect|track|interview|interviewdone|examsubjects|exammake|exammark|report|reports|settings|"
            "topics|timetable|goal|dropgoal|nolesson|homework|untisname|aba|matura")
    print(json.dumps(out, ensure_ascii=False))
