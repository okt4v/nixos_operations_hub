"""more: learn's newer commands — leeches, pretests, reflections, mixed sheets, essays, mock exams,
vocabulary (typed answers, conjugation, speech), image cards, DSA, code cards, drills (mental maths,
market making), today's market move, the weekly coach, fitting the scheduler, nudges."""

import datetime as dt
import filecmp
import fractions
import hashlib
import json
import os
import random
import re
import select
import shutil
import subprocess
import sys
import termios
import time
import tty
import unicodedata
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import learn as L  # noqa: E402
from ui import TTY, acc, bad, bold, busy, dim, die, editor, known, ok, sent, wrap, where_arg, written  # noqa: E402

CACHE = os.path.expanduser("~/.cache/learn")


def yes(q):
    return input(q + " [Y/n] ").strip().lower() in ("", "y", "j")


def lines_in(prompt="› "):
    out = []
    while True:
        ln = input(prompt)
        if not ln:
            return "\n".join(out)
        out.append(ln)


# ------------------------------------------------------------------ PDFs --
def pdf(md_path, lang="de"):
    """Markdown (with $maths$) -> PDF next to it, with xelatex; the Markdown itself if that fails."""
    out = md_path[:-3] + ".pdf"
    if shutil.which("pandoc") and shutil.which("xelatex"):
        p = subprocess.run(["pandoc", md_path, "-o", out, "--pdf-engine=xelatex", "-V", "geometry:margin=2cm",
                            "-V", "mainfont=DejaVu Sans", "-V", f"lang={'de-AT' if lang == 'de' else 'en'}"],
                           capture_output=True, text=True)
        if p.returncode == 0:
            return out
        print(dim("PDF failed, the Markdown is there: " + p.stderr.strip()[-300:]))
    return md_path


def clean_md(md):
    return re.sub(r"^```(?:markdown|md)?\s*\n|\n```\s*$", "", md.strip())


# --------------------------------------------------------- image cards --
def masked(cd):
    """The card's image with every box covered (grey) and the asked one orange; cached PNG."""
    os.makedirs(CACHE, exist_ok=True)
    key = hashlib.sha1(json.dumps([cd["img"], cd["boxes"], cd["box"], os.path.getmtime(cd["img"])]).encode()).hexdigest()[:16]
    out = os.path.join(CACHE, f"occ-{key}.png")
    if os.path.exists(out):
        return out
    size = subprocess.run(["magick", "identify", "-format", "%w %h", cd["img"] + "[0]"], capture_output=True, text=True).stdout.split()
    w, h = (int(size[0]), int(size[1])) if len(size) == 2 else (1000, 1000)

    def rect(b):
        return f"rectangle {round(b[0] * w)},{round(b[1] * h)} {round((b[0] + b[2]) * w)},{round((b[1] + b[3]) * h)}"

    args = ["magick", cd["img"] + "[0]", "-fill", "#9a9a9a"]
    for b in cd["boxes"]:
        if b != cd["box"]:
            args += ["-draw", rect(b)]
    args += ["-fill", "#f0a020", "-draw", rect(cd["box"]), out]
    subprocess.run(args, capture_output=True)
    return out


def show_image(cd):
    if not os.path.exists(cd.get("img", "")):
        return print(bad(f"image missing: {cd.get('img')}"))
    path = masked(cd)
    subprocess.run(["kitty", "+kitten", "icat", "--align", "left", path])


def free_name(d, img):
    """Where an image goes in d: its own name, or name-2 … when another picture has it (older cards point there)."""
    base, ext = os.path.splitext(os.path.basename(img))
    base = re.sub(r"\s+", "-", base.strip())  # a card line names it: no spaces in it
    dest, n = os.path.join(d, base + ext), 2
    while os.path.exists(dest) and not filecmp.cmp(img, dest, shallow=False):
        dest, n = os.path.join(d, f"{base}-{n}{ext}"), n + 1
    return dest


def occlude(args):
    """learn occlude <image> <subject>/<topic>: the app's image tab draws the boxes."""
    if len(args) < 2:
        die("learn occlude <image> <subject>/<topic>   (draw boxes over its labels in the window: learn app images)")
    img, (s, t) = os.path.abspath(args[0]), where_arg(args[1])
    if not os.path.exists(img):
        die(f"no such file: {img}")
    d = os.path.join(L.ROOT, s, "images")
    os.makedirs(d, exist_ok=True)
    dest = free_name(d, img)
    if os.path.abspath(dest) != img and not os.path.exists(dest):
        shutil.copy2(img, dest)
    os.makedirs(CACHE, exist_ok=True)
    with open(os.path.join(CACHE, "occlude-next.json"), "w") as f:
        json.dump({"img": dest, "where": f"{s}/{t}"}, f)
    if shutil.which("learn-app"):
        os.execvp("learn-app", ["learn-app", "images"])
    print(f"copied to {dest}. Draw the boxes in the window (learn app images) after the next hub switch, or write lines:\n"
          f"  [[occlude images/{os.path.basename(dest)} x y w h]] :: label    (x y w h: 0-1, parts of the width and height)")


def add_occlusions(img, where, boxes):
    """boxes: [{x, y, w, h, label}] in parts of the image (0-1) -> lines in the topic file."""
    s, t = where.split("/", 1)
    home = os.path.join(L.ROOT, s)
    if not os.path.realpath(img).startswith(os.path.realpath(home) + os.sep):  # cards need the picture next to them
        os.makedirs(os.path.join(home, "images"), exist_ok=True)
        dest = free_name(os.path.join(home, "images"), img)
        if not os.path.exists(dest):
            shutil.copy2(img, dest)
        img = dest
    rel = os.path.relpath(img, os.path.join(L.ROOT, s))
    lines = [f"[[occlude {rel} {b['x']:.4f} {b['y']:.4f} {b['w']:.4f} {b['h']:.4f}]] :: {b['label'].strip()}"
             for b in boxes if b.get("label", "").strip()]
    if lines:
        L.append_cards(s, t, lines, f"Bild: {os.path.basename(img)}" if L.lang(s) == "de" else f"Image: {os.path.basename(img)}")
    return len(lines)


# ------------------------------------------------------------ vocabulary --
def fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").casefold()


def typed_mark(ans, correct):
    """3 right, 2 only accents/case/spaces differ, 1 wrong. Several right answers: a / b, or a; b."""
    options = [x.strip() for x in re.split(r"\s*[;/]\s*", correct) if x.strip()] or [correct]
    a = " ".join(ans.split())
    if any(a == o for o in options):
        return 3
    if any(fold(a).replace(" ", "") == fold(o).replace(" ", "") for o in options):
        return 2
    return 1


VOICES = {  # piper voices (rhasspy/piper-voices), else espeak-ng
    "fr": "fr/fr_FR/siwis/medium/fr_FR-siwis-medium",
    "en": "en/en_GB/alba/medium/en_GB-alba-medium",
    "de": "de/de_DE/thorsten/medium/de_DE-thorsten-medium",
}
SPEAK = {"französisch": "fr", "englisch": "en", "deutsch": "de", "latein": "la"}
VDIR = os.path.expanduser("~/.local/share/piper")


def say(text, subject_or_lang):
    lang = SPEAK.get(subject_or_lang, subject_or_lang if len(subject_or_lang) == 2 else "")
    if not lang:
        return
    text = re.sub(r"\$[^$]*\$|\{\{|\}\}|\[…\]", " ", text)
    model = os.path.join(VDIR, os.path.basename(VOICES.get(lang, "x")) + ".onnx")
    wav = os.path.join(CACHE, "say.wav")
    os.makedirs(CACHE, exist_ok=True)
    try:
        if os.path.exists(model) and shutil.which("piper"):
            subprocess.run(["piper", "-m", model, "-f", wav], input=text, text=True, capture_output=True, timeout=30)
            subprocess.Popen(["pw-play", wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif shutil.which("espeak-ng"):
            subprocess.Popen(["espeak-ng", "-v", lang, "-s", "150", text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def voices():
    """Download the natural voices (about 60 MB each) for French, English, German."""
    os.makedirs(VDIR, exist_ok=True)
    for lang, path in VOICES.items():
        base = os.path.basename(path)
        for ext in (".onnx", ".onnx.json"):
            dest = os.path.join(VDIR, base + ext)
            if os.path.exists(dest):
                continue
            url = f"https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/{path}{ext}"
            print(dim(f"{lang}: {url}"))
            urllib.request.urlretrieve(url, dest + ".part")
            os.rename(dest + ".part", dest)
    print(f"voices in {VDIR}; `a` in a review reads a card aloud (Latin falls back to espeak-ng)")


FORM_SUBJECT = {"fr": "französisch", "la": "latein", "en": "englisch", "de": "deutsch"}


def forms(lang, focus=""):
    """12 forms to type: [{q, a}]."""
    name = {"fr": "French", "la": "Latin", "en": "English irregular", "de": "German"}[lang]
    items = (L.ask({"items": [{"q": str, "a": str}]}, f"""Make 12 conjugation/declension prompts for {name} at AHS (Austrian Gymnasium,
year 7) level{', focus: ' + focus if focus else ' (mixed tenses, irregular verbs first)'}. Each asks for exactly one form.
Reply with JSON only: {{"items": [{{"q": "aller — subjonctif présent — nous", "a": "allions"}}]}}""", free=FORM_SUBJECT[lang]))["items"]
    items = [x for x in items if x["q"] and x["a"]]
    if not items:
        die("nothing came back")
    return items


def forms_done(lang, res):
    """res: [{q, a, ans}]: the wrong ones into the error log, the score into the events. -> [(mark 1-3)], score"""
    subj = FORM_SUBJECT[lang]
    marks = [typed_mark(r.get("ans", ""), r["a"]) for r in res]
    for r, g in zip(res, marks):
        if g == 1:
            L.add_error(f"{r['q']}: {r.get('ans') or '–'} → {r['a']}", "memory", subj, "konjugation", "drill")
    score = round(100 * sum(g >= 2 for g in marks) / max(len(marks), 1))
    L.log("events", {"kind": "drill", "subject": subj, "topic": "konjugation", "score": score})
    return marks, score


def conj(args):
    """learn drill conj [fr|la|en] [tense or verbs]: forms to type, made by Claude, checked here."""
    lang = args[0] if args and args[0] in FORM_SUBJECT else "fr"
    busy("Claude is picking forms…")
    items = forms(lang, " ".join(a for a in args if a not in FORM_SUBJECT))
    for it in items:
        print(bold(it["q"]))
        it["ans"] = input("› ").strip()
        g = typed_mark(it["ans"], it["a"])
        print((ok("✓") if g == 3 else acc("≈ " + it["a"]) if g == 2 else bad("✗ " + it["a"])))
        say(it["a"], lang)
    marks, _score = forms_done(lang, items)
    print(f"{sum(g >= 2 for g in marks)}/{len(items)}")


# --------------------------------------------------------------- leeches --
def leeches(args):
    cards = L.all_cards()
    lc = L.leeches(cards)
    if not lc:
        return print(f"no leeches (cards forgotten {L.LEECH}+ times)")
    if not args or args[0] != "fix":
        for c in lc:
            print(f"  {bad(str(c['lapses']) + '×')} {c['subject']}/{c['topic']}  {wrap(L.pretty(c['front']))}")
        return print(dim(f"{len(lc)} leeches. learn leeches fix: Claude rewrites them (you confirm each)"))
    seen = set()
    for c in sorted(lc, key=lambda c: (c["file"], -c["line"])):  # bottom up: the line numbers above stay right
        if (c["file"], c["line"]) in seen:  # the other card of the same line (both ways, another gap)
            continue
        seen.add((c["file"], c["line"]))
        with open(c["file"], encoding="utf-8") as f:
            lines = f.read().split("\n")
        i = c["line"] - 1
        if i >= len(lines) or c["back"].strip("$").split("\n")[0][:20] not in lines[i] or lines[i].lstrip().startswith("Q:"):
            print(dim(f"skipped (several lines or moved): {c['front'][:60]}"))
            continue
        busy("Claude is rewriting it…")
        out = L.claude(f"""{L.TUTOR}
This flashcard keeps being forgotten ({c['lapses']} times). Rewrite it so it sticks: make it atomic (split it into
2–3 cards if it asks for several things), add a cue, a mnemonic or a concrete example, make the question
unambiguous. {L.speak(c['subject'])} Same line syntax:  front :: back  (or  question ::? model answer, or
a {{{{cloze}}}}). Write only the new card lines.

Card: {lines[i]}
Topic: {c['subject']}/{c['topic']}""", free=c["subject"])
        new = [x for x in (L.clean_card(ln) for ln in out.splitlines()) if x]
        if not new:
            continue
        print(bad("- ") + lines[i])
        for n in new:
            print(ok("+ ") + n)
        if yes("replace it?"):
            lines[i:i + 1] = new
            with open(c["file"], "w", encoding="utf-8") as f:
                f.write("\n".join(lines))


# --------------------------------------------------------------- pretest --
def pretest_questions(s, t):
    qs = (L.ask({"questions": [{"q": str, "a": str}]}, f"""{L.TUTOR}
The student is about to learn "{t}" ({s}) and has NOT studied it yet. Ask 5 short questions that the topic answers,
the central ideas, from easy to hard, answerable in a few words. {L.speak(s)}
Reply with JSON only: {{"questions": [{{"q": "...", "a": "the short right answer"}}]}}""", free=s))["questions"]
    qs = [x for x in qs if x["q"] and x["a"]]
    if not qs:
        die("no questions came back")
    return qs[:5]


def pretest_done(s, t, res):
    """res: [{q, a, ans}]: which guesses were right; the questions become cards. -> [bool], the topic file"""
    right = [bool(typed_mark(r.get("ans", ""), r["a"]) >= 2 or (r.get("ans") and fold(r["a"]) in fold(r["ans"]))) for r in res]
    path = L.append_cards(s, t, [" ".join(f"{r['q']} :: {r['a']}".split()) for r in res],
                          f"{'Vorab-Fragen' if L.lang(s) == 'de' else 'Pretest'} ({dt.date.today()})")
    L.log("events", {"kind": "pretest", "subject": s, "topic": t})  # no score: guessing is not knowing
    return right, path


def pretest(where, quiet=False):
    """Questions before reading: guessing first makes what you read afterwards stick."""
    s, t = where_arg(where) if isinstance(where, str) else where
    busy("Claude is asking…")
    qs = pretest_questions(s, t)
    print(bold("Guess before you read") + dim(" — a wrong guess helps too: you will notice the answer when you meet it"))
    for i, q in enumerate(qs, 1):
        print(f"\n{acc(str(i))} {wrap(L.pretty(q['q']))}")
        try:
            q["ans"] = input("› ").strip()
        except EOFError:
            q["ans"] = ""
    right, path = pretest_done(s, t, qs)
    print(bold("\nThe answers:"))
    for q, good in zip(qs, right):
        print(f"  {ok('✓') if good else dim('·')} {wrap(L.pretty(q['q']))}  →  {ok(L.pretty(q['a']))}"
              + (dim(f"   (you: {q['ans']})") if q["ans"] and not good else ""))
    print(dim(f"the questions are cards now ({path}). Read up, then they come back in review."))


# ----------------------------------------------------------- reflection --
def reflect(block):
    """After a block: one line learned, one line unclear (the plan picks the unclear one up)."""
    if not TTY:
        return
    try:
        learned = input(dim("one line: what did you learn? ") + "\n› ").strip()
        unclear = input(dim("anything still unclear? (Enter: no) ") + "\n› ").strip()
    except EOFError:
        return
    if learned or unclear:
        L.log("events", {"kind": "reflect", "subject": block.get("subject", ""), "topic": block.get("topic", ""),
                         "learned": learned, "unclear": unclear})
        if unclear:
            print(dim("noted: tomorrow's plan has a block for it"))


# ---------------------------------------------------- mixed sheets, exams --
def sheet_mixed(args):
    subj = known(args[0]) if args else ""
    since = L.NOW - 28 * L.DAY
    touched = {}
    for ev in L.read_log("events"):
        if ev["t"] > since and ev.get("topic") and ev.get("subject") and (not subj or ev["subject"] == subj):
            touched.setdefault(ev["subject"], set()).add(ev["topic"])
    if not touched:
        die("nothing studied in the last 4 weeks" + (f" in {subj}" if subj else ""))
    s = subj or max(touched, key=lambda k: len(touched[k]))
    tps = sorted(touched[s])
    mat = "\n\n".join(L.material(s, t)[:4000] for t in tps[:8])
    busy("Claude is writing the mixed sheet…")
    md = clean_md(L.claude(f"""{L.TUTOR}
Make a MIXED practice sheet for {s} over these topics from the last weeks: {', '.join(tps)}. {L.speak(s)}
8 tasks in random order, WITHOUT headings or hints that say which topic or method a task belongs to (the point is to
recognise what fits). Points per task in brackets. Markdown for pandoc, maths in $...$:
# <title>
<one line: time, total points>
## 1 ... ## 8
\\newpage
## Lösungen / Solutions (worked, with the topic each task was from, and its marking points)

=== their material ===
{mat}"""))
    d = os.path.join(L.ROOT, s, "sheets")
    os.makedirs(d, exist_ok=True)
    base = os.path.join(d, f"mixed-{dt.datetime.now():%Y-%m-%d-%H%M}.md")
    with open(base, "w", encoding="utf-8") as f:
        f.write(md + "\n")
    out = pdf(base, L.lang(s))
    L.log("events", {"kind": "sheet-made", "subject": s, "topic": "mixed", "file": base})
    print(f"mixed sheet -> {out}\n" + dim(f"then: learn sheet check {s}/mixed <photo>"))
    subprocess.Popen(["xdg-open", out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


EXAM = {
    "mathe": (270, "the Austrian AHS SRP Mathematik: Teil 1 with 16 short tasks on the Grundkompetenzen (formats: "
                   "multiple choice 2 aus 5, Lückentext, Zuordnung, offenes Format; 1 point each) and Teil 2 with 3 "
                   "context tasks of several parts, some marked as Reflexion"),
    "deutsch": (300, "the Austrian SRP Deutsch: two Themenpakete, each with two tasks (text types such as Erörterung, "
                     "Kommentar, Leserbrief, Textinterpretation, Meinungsrede), with the source texts, operators and word counts"),
    "englisch": (270, "the writing part of the Austrian English Matura (B2): two tasks (e.g. article, essay, report, email) "
                      "with prompts, bullet points and word counts, plus a language-in-use section"),
    "französisch": (240, "the writing part of the Austrian French Matura (B1): two writing tasks and a language section"),
    "latein": (240, "the Austrian Latin Matura: a Übersetzungstext (about 120 words) and an Interpretationstext with "
                    "Arbeitsaufgaben"),
}


def exam_make(s, mins=0):
    """A full mock exam: {subject, minutes, file, pdf (with the solutions), tasks (the PDF without them)}."""
    usual, style = EXAM.get(s, (180, "a final exam at Austrian AHS year 8 level"))
    mins = mins or usual
    tps = [t for t in L.topics(s) if t["matura"]] or L.topics(s)
    md = clean_md(L.claude(f"""{L.TUTOR}
Write a full mock Matura exam for {s}, modelled closely on {style}. Working time: {mins} minutes.
Spread the tasks over these topics: {', '.join(t['slug'] for t in tps)}. {L.speak(s)}
Use realistic contexts, the official operators, and the official format. Markdown for pandoc, maths in $...$:
# Probematura <subject> (<date>)
<the instructions: time, aids allowed (e.g. GeoGebra / a CAS for Teil 2 in maths), how it is marked>
(the tasks)
\\newpage
## Lösungen und Bewertung
For every task: the solution, the marking points, and on its own line `Thema: <topic slug from the list>`.
End with the grading key (Notenschlüssel) as used for the SRP.""", timeout=1200))
    d = os.path.join(L.ROOT, s, "exams")
    os.makedirs(d, exist_ok=True)
    base = os.path.join(d, f"probematura-{dt.datetime.now():%Y-%m-%d-%H%M}.md")
    with open(base, "w", encoding="utf-8") as f:
        f.write(md + "\n")
    out = pdf(base, L.lang(s))
    m = re.search(r"\n\\\\newpage\s*\n+(?=#+ *L(ö|oe)sung)|\n(?=#+ *L(ö|oe)sung)", md)
    tasks = out
    if m:
        with open(base[:-3] + "-aufgaben.md", "w", encoding="utf-8") as f:
            f.write(md[:m.start()].rstrip().removesuffix("\\newpage").rstrip() + "\n")
        tasks = pdf(base[:-3] + "-aufgaben.md", L.lang(s))
    L.log("events", {"kind": "exam-made", "subject": s, "file": base})
    return {"subject": s, "minutes": mins, "file": base, "pdf": out, "tasks": tasks, "split": bool(m)}


def exam_mark(s, work, ex=None):
    """Their work (photos, files) marked like an examiner; logged per topic."""
    work = [os.path.abspath(a) for a in work]
    for w in work:
        if not os.path.exists(w):
            die(f"no such file: {w}")
    if not ex:
        d = os.path.join(L.ROOT, s, "exams")
        exams = sorted(f for f in os.listdir(d) if f.endswith(".md") and not f.endswith("-aufgaben.md")) if os.path.isdir(d) else []
        if not exams:
            die(f"no mock exam for {s} yet: learn exam {s}")
        ex = os.path.join(d, exams[-1])
    res = L.ask({"score": "score", "grade": str, "tasks": [{"task": str, "points": str, "topic": str, "comment": str}], "topics": {}, "mistakes": [{"what": str, "why": str}], "feedback": str, "cards": [str]}, f"""{L.TUTOR}
Mark the student's mock Matura. The exam with solutions, marking points and topics: {ex}. Their work (read every
file; photos of handwriting): {', '.join(work)}. {L.speak(s)} Mark strictly by the marking points, like a Matura
examiner. Reply with JSON only:
{{"score": 0-100, "grade": "1-5 (Austrian Note, by the exam's key)", "tasks": [{{"task": "...", "points": "x/y",
"topic": "slug", "comment": "..."}}], "topics": {{"slug": 0-100}}, "mistakes": [{{"what": "...", "why":
"concept|method|careless|memory|time"}}], "feedback": "what to work on before the real Matura",
"cards": ["front :: back for the mistakes, at most 8"]}}""", ["Read"], [ex] + work, timeout=1200)
    if res.get("score") is None:
        die("no marking I could read")
    for slug_, sc in (res.get("topics") or {}).items():
        if isinstance(sc, (int, float)):
            L.log("events", {"kind": "exam", "subject": s, "topic": L.slug(slug_), "score": round(sc)})
    L.log("events", {"kind": "exam-result", "subject": s, "score": res.get("score"), "grade": res.get("grade"), "file": ex})
    for m in res.get("mistakes") or []:
        L.add_error(m.get("what", ""), m.get("why", ""), s, "", "exam")
    res["cards"] = [x for x in (L.clean_card(x) for x in res.get("cards") or []) if x]
    return res


def exam(args):
    if args and args[0] == "check":
        return exam_check(args[1:])
    if not args:
        die("learn exam <subject> [minutes]   ·   learn exam check <subject> <photos...>")
    s = where_arg(args[0], need_topic=False)[0]
    busy("Claude is writing the mock exam (a few minutes)…")
    e = exam_make(s, int(args[1]) if len(args) > 1 and args[1].isdigit() else 0)
    print(f"mock exam -> {e['tasks']}  ({e['minutes']} minutes)")
    print(dim(("with solutions: " + e["pdf"] if e["split"] else "cover the solutions at the end") + f". Then: learn exam check {s} <photos of your work>"))
    subprocess.Popen(["xdg-open", e["tasks"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if TTY and yes(f"start a {e['minutes']}-minute focus block now?"):
        subprocess.run(["focus", str(e["minutes"]), s], stderr=subprocess.DEVNULL)


def exam_check(args):
    if len(args) < 2:
        die("learn exam check <subject> <photos or files of your work...>")
    s = where_arg(args[0], need_topic=False)[0]
    busy("Claude is marking the exam…")
    res = exam_mark(s, args[1:])
    print(bold("mock Matura ") + acc(f"{res.get('score')}/100, Note {res.get('grade')}"))
    for tk in res.get("tasks") or []:
        print(f"  {str(tk.get('task')):>6}  {acc(str(tk.get('points', ''))):<8} {dim(str(tk.get('topic', ''))):<30} {wrap(L.pretty(str(tk.get('comment', ''))))}")
    print(wrap(L.pretty(res.get("feedback", ""))))
    if res["cards"] and TTY and yes(f"add {len(res['cards'])} cards for the mistakes?"):
        print(dim("-> " + L.append_cards(s, "probematura", res["cards"], f"Probematura {dt.date.today()}")))


# ---------------------------------------------------------------- essays --
RUBRIC = {
    "deutsch": ("de", "the SRP Deutsch Beurteilungsraster: Inhalt (Aufgabenerfüllung aus inhaltlicher Sicht), "
                      "Textstruktur (Aufgabenerfüllung im Hinblick auf die Textstruktur), Stil und Ausdruck, "
                      "Normative Sprachrichtigkeit"),
    "englisch": ("en", "the Austrian English Matura (B2) writing scale: Task Achievement, Organisation and Layout, "
                       "Lexical Range and Accuracy, Grammatical Range and Accuracy"),
    "französisch": ("fr", "the Austrian Matura writing scale for French (B1): Erfüllung der Aufgabenstellung, "
                           "Aufbau und Layout, Spektrum und Richtigkeit des Wortschatzes, Spektrum und Richtigkeit der Strukturen"),
}


def essay(args, text_file=None, as_json=False, yes_=False):
    """learn essay <deutsch|englisch|französisch> [file] [--task="the task"]: marked like the Matura."""
    if not args:
        die('learn essay <deutsch|englisch|französisch> [file]   (the task: --task="…")')
    s = known(args[0])
    if s not in RUBRIC:
        die("essays: deutsch, englisch or französisch")
    task = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--task=")), "")
    src = text_file or (args[1] if len(args) > 1 else None)
    if src:
        with open(src, encoding="utf-8") as f:
            raw = f.read()
    else:
        _t, _s, raw = editor(f"%% Essay ({s}). First line(s) starting with %% task: … are the task; then your text.\n%% task: {task}\n\n",
                             again=f"learn essay {s} {{path}}", raw=True)
    # the task is in the %% lines, which written() leaves out: read it from the file as it was
    task = task or " ".join(m.strip() for m in re.findall(r"^%% task:(.*)$", raw, re.M)).strip()
    text = written(raw)
    if len(text.split()) < 40:
        die("that is too short to mark (40 words at least)")
    lang_, rubric = RUBRIC[s]
    feedback_lang = "Deutsch" if s in ("deutsch", "französisch") else "English"
    busy("Claude is marking the essay…")
    res = L.ask({"criteria": [{"name": str, "level": str, "comment": str}], "grade": str, "score": "score", "errors": [{"wrong": str, "right": str, "type": str, "why": str}], "better": str, "tips": [str], "cards": [str]}, f"""{L.TUTOR}
Mark this {'Matura writing task' if task else 'text'} as an Austrian Matura examiner would, with {rubric}.
Write the feedback in {feedback_lang}. Task: {task or '(not given: judge it as the text type it is)'}
Words: {len(text.split())}.

=== the text ===
{text}

Reply with JSON only:
{{"criteria": [{{"name": "...", "level": "a short verdict (e.g. 'erfüllt', 'überwiegend erfüllt', 'nicht erfüllt' /
B2 band)", "comment": "two sentences"}}], "grade": "1-5", "score": 0-100,
"errors": [{{"wrong": "exact words from the text", "right": "the correction", "type": "grammar|spelling|punctuation|
vocabulary|style|structure|content", "why": "the rule, short"}}],
"better": "the whole text, revised: the same ideas, corrected and improved", "tips": ["the three things to work on"],
"cards": ["front :: back for the recurring language mistakes, at most 6"]}}""")
    d = os.path.join(L.ROOT, s, "essays")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{dt.datetime.now():%Y-%m-%d-%H%M}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# Essay {dt.date.today()} — Note {res.get('grade')}\n\n**Task:** {task}\n\n{text}\n\n## Bewertung\n\n")
        for c in res.get("criteria") or []:
            f.write(f"- **{c.get('name')}**: {c.get('level')} — {c.get('comment')}\n")
        f.write("\n## Fehler\n\n" + "".join(f"- {e.get('wrong')} → {e.get('right')} ({e.get('type')}: {e.get('why')})\n"
                                           for e in res.get("errors") or []))
        f.write("\n## Überarbeitet\n\n" + (res.get("better") or "") + "\n\n## Tipps\n\n" + "".join(f"- {t}\n" for t in res.get("tips") or []))
    sent(src)
    L.log("events", {"kind": "essay", "subject": s, "topic": "schreiben", "score": res.get("score"), "file": path})
    for e in res.get("errors") or []:
        L.add_error(f"{e.get('wrong')} → {e.get('right')} ({e.get('why')})",
                    "careless" if e.get("type") in ("spelling", "punctuation") else "concept", s, "schreiben", "essay")
    cards = [x for x in (L.clean_card(x) for x in res.get("cards") or []) if x]
    if as_json:
        if yes_ and cards:
            L.append_cards(s, "schreiben", cards, f"Aus dem Aufsatz ({dt.date.today()})")
        return print(json.dumps({**res, "file": path, "cards": cards}, ensure_ascii=False))
    print(bold("essay ") + acc(f"Note {res.get('grade')} ({res.get('score')}/100)") + dim("  " + path))
    for c in res.get("criteria") or []:
        print(f"  {bold(c.get('name', ''))}: {acc(c.get('level', ''))} — {wrap(c.get('comment', ''))}")
    for e in (res.get("errors") or [])[:15]:
        print(f"  {bad(e.get('wrong', ''))} → {ok(e.get('right', ''))}  {dim(e.get('why', ''))}")
    for t in res.get("tips") or []:
        print(acc("  ▸ ") + t)
    print(dim("the revised text is in the file"))
    if cards and TTY and yes(f"add {len(cards)} cards for the recurring mistakes?"):
        L.append_cards(s, "schreiben", cards, f"Aus dem Aufsatz ({dt.date.today()})")


# ------------------------------------------------------------------- DSA --
BLIND75 = {
    "Arrays & Hashing": "two-sum contains-duplicate valid-anagram group-anagrams top-k-frequent-elements "
                        "product-of-array-except-self encode-and-decode-strings longest-consecutive-sequence",
    "Two Pointers": "valid-palindrome 3sum container-with-most-water",
    "Sliding Window": "best-time-to-buy-and-sell-stock longest-substring-without-repeating-characters "
                      "longest-repeating-character-replacement minimum-window-substring",
    "Stack": "valid-parentheses",
    "Binary Search": "find-minimum-in-rotated-sorted-array search-in-rotated-sorted-array",
    "Linked List": "reverse-linked-list merge-two-sorted-lists reorder-list remove-nth-node-from-end-of-list "
                   "linked-list-cycle merge-k-sorted-lists",
    "Trees": "invert-binary-tree maximum-depth-of-binary-tree same-tree subtree-of-another-tree "
             "lowest-common-ancestor-of-a-binary-search-tree binary-tree-level-order-traversal validate-binary-search-tree "
             "kth-smallest-element-in-a-bst construct-binary-tree-from-preorder-and-inorder-traversal "
             "binary-tree-maximum-path-sum serialize-and-deserialize-binary-tree",
    "Tries": "implement-trie-prefix-tree design-add-and-search-words-data-structure word-search-ii",
    "Heap": "find-median-from-data-stream",
    "Backtracking": "combination-sum word-search",
    "Graphs": "number-of-islands clone-graph pacific-atlantic-water-flow course-schedule "
              "number-of-connected-components-in-an-undirected-graph graph-valid-tree",
    "Advanced Graphs": "alien-dictionary",
    "1-D Dynamic Programming": "climbing-stairs house-robber house-robber-ii longest-palindromic-substring "
                               "palindromic-substrings decode-ways coin-change maximum-product-subarray word-break "
                               "longest-increasing-subsequence",
    "2-D Dynamic Programming": "unique-paths longest-common-subsequence",
    "Greedy": "maximum-subarray jump-game",
    "Intervals": "insert-interval merge-intervals non-overlapping-intervals meeting-rooms meeting-rooms-ii",
    "Math & Geometry": "rotate-image spiral-matrix set-matrix-zeroes",
    "Bit Manipulation": "number-of-1-bits counting-bits reverse-bits missing-number sum-of-two-integers",
}


def solved_problems():
    out = {}
    for ev in L.read_log("events"):
        if ev.get("kind") == "problem" and ev.get("name"):
            k = L.slug(re.sub(r"https?://\S+", "", ev["name"]))
            m = re.search(r"leetcode\.com/problems/([\w-]+)", ev["name"])
            for key in filter(None, (k, m.group(1) if m else None)):
                out[key] = max(out.get(key, 0), ev.get("score") or 0)
    return out


def dsa(args):
    """learn dsa: the Blind 75, by category: solved (ok), tried (failed), next ones."""
    solved = solved_problems()
    nxt, total, done = [], 0, 0
    for cat, names in BLIND75.items():
        ps = names.split()
        ok_ = [p for p in ps if solved.get(p, 0) >= 100]
        tried = [p for p in ps if p in solved and solved[p] < 100]
        total += len(ps)
        done += len(ok_)
        bar = ok("█" * len(ok_)) + acc("▒" * len(tried)) + dim("·" * (len(ps) - len(ok_) - len(tried)))
        print(f"  {cat:<26} {bar}  {len(ok_)}/{len(ps)}")
        nxt += [(cat, p) for p in ps if p not in ok_][:1]
    print(bold(f"\n{done}/{total} solved") + dim("  (█ solved, ▒ tried)"))
    print(dim("next, one per category:"))
    for cat, p in nxt[:6]:
        print(f"  {p:<48} https://leetcode.com/problems/{p}/")
    print(dim("solve locally with tests: hub new dsa <name>, then solve new <problem>; or log one: learn problem <name> ok|fail"))


def codecards(args):
    if not args:
        die("learn codecards <file or folder> [how many]   cards from your own code -> coding/<name>.md")
    src = os.path.abspath(args[0])
    n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 12
    files = [src] if os.path.isfile(src) else [os.path.join(dp, f) for dp, ds, fs in os.walk(src)
                                                  if not any(x in dp for x in ("/.git", "node_modules", "/target", "/.venv", "__pycache__", "/result"))
                                                  for f in fs if f.endswith((".py", ".cpp", ".cc", ".h", ".hpp", ".c", ".rs", ".go", ".js", ".ts", ".sh"))]
    body, used = "", []
    for f in sorted(files, key=os.path.getsize):
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                code = fh.read()
        except OSError:
            continue
        if len(body) + len(code) > 50000:
            continue
        body += f"\n=== {os.path.relpath(f, os.path.dirname(src))} ===\n{code}"
        used.append(f)
    if not body:
        die("no code found")
    name = L.slug(os.path.basename(src.rstrip("/")).rsplit(".", 1)[0])
    busy(f"Claude is reading {len(used)} file(s)…")
    out = L.claude(f"""Make at most {n} flashcards that train reading this code (the student's own project).
Kinds: "What does this print / return?" with a short snippet from it; "What is the time complexity of <function>?";
"What would break if <line> were removed?"; "What does <function> do, in one sentence?" (as ::? with a model answer).
Quote short snippets inline with backticks. Lines only, in the forms  front :: back  or  question ::? model answer.
{body}""")
    cards = [x for x in (L.clean_card(ln) for ln in out.splitlines()) if x]
    if not cards:
        die("no cards came back")
    p = L.append_cards("coding", name, cards, f"From the code ({dt.date.today()})")
    for c in cards:
        print("  " + c)
    print(f"{len(cards)} cards -> {p}")


# ---------------------------------------------------------------- drills --
def _q(mode):
    """One question for a mental-maths mode: (text, exact answer as a Fraction)."""
    F = fractions.Fraction
    r = random.randint
    if mode == "mixed80":
        mode = random.choice(["basic", "basic", "decimals", "fractions", "percent"])
    if mode == "basic":
        op = random.choice("+-×÷")
        a, b = r(2, 100), r(2, 100)
        if op == "+":
            return f"{a} + {b}", F(a + b)
        if op == "-":
            return f"{a + b} − {a}", F(b)
        a = r(2, 12)
        return (f"{a} × {b}", F(a * b)) if op == "×" else (f"{a * b} ÷ {a}", F(b))
    if mode == "decimals":
        op = random.choice("+-×")
        a, b = F(r(11, 999), 10), F(r(11, 99), 10)
        if op == "×":
            a, b = F(r(2, 99), 10), r(2, 12)
            return f"{float(a):g} × {b}", a * b
        return (f"{float(a):g} + {float(b):g}", a + b) if op == "+" else (f"{float(a + b):g} − {float(a):g}", b)
    if mode == "fractions":
        a, b, c, d = r(1, 9), r(2, 9), r(1, 9), r(2, 9)
        op = random.choice("+×")
        return (f"{a}/{b} + {c}/{d}", F(a, b) + F(c, d)) if op == "+" else (f"{a}/{b} × {c}/{d}", F(a, b) * F(c, d))
    if mode == "percent":
        p = random.choice([5, 10, 12.5, 15, 20, 25, 30, 40, 50, 60, 75, 80, 120, 150])
        base = random.choice([40, 60, 80, 120, 160, 200, 240, 320, 400, 480, 640, 800])
        return f"{p:g}% of {base}", F(p).limit_denominator() * base / 100
    raise ValueError(mode)


def _parse(s):
    try:
        return fractions.Fraction(s.replace(",", "."))
    except (ValueError, ZeroDivisionError):
        return None


def sum_kind(q):
    """What a mental sum trains: 7×, ÷7, +, −, 15%, 0.1 ×, a/b + …: for the statistics and the weak-spot runs."""
    if "% of" in q:
        return q.split("%")[0] + "%"
    op = next(o for o in ("×", "÷", "+", "−") if f" {o} " in q)
    a, b = q.split(f" {op} ")
    if "/" in q:
        return f"a/b {op}"
    if "." in q:
        return f"0.1 {op}"
    return f"{a}×" if op == "×" else f"÷{b}" if op == "÷" else op


def sum_group(k):
    return "percent" if k.endswith("%") else "fractions" if k.startswith("a/b") else "decimals" if k.startswith("0.1") else k if k in ("+", "−") else "×" if "×" in k else "÷"


def sum_times(days=60):
    """{kind: {n, secs (mean), slow (against the mean of its group)}} of the last runs."""
    tot = {}
    for e in L.read_log("events"):
        if e.get("sums") and e["t"] > L.NOW - days * L.DAY:
            for k, (n, secs) in e["sums"].items():
                x = tot.setdefault(k, [0, 0])
                x[0] += n
                x[1] += secs
    g = {}
    for k, (n, secs) in tot.items():
        x = g.setdefault(sum_group(k), [0, 0])
        x[0] += n
        x[1] += secs
    return {k: {"n": n, "secs": round(secs / n, 1), "slow": round(secs / n / max(g[sum_group(k)][1] / g[sum_group(k)][0], 0.1), 2)} for k, (n, secs) in tot.items() if n}


def weak_sums(n=300):
    """Sums of the kinds you are slowest at (against the others like them); a fifth are any. None before there is enough to tell."""
    t = {k: v for k, v in sum_times().items() if v["n"] >= 2}
    if len(t) < 6:
        return None, []
    weak = sorted(t, key=lambda k: -(v := t[k])["slow"] * min(v["secs"], 12))[:6]
    out = []
    modes = {"percent": "percent", "fractions": "fractions", "decimals": "decimals"}
    while len(out) < n:
        k = random.choice(weak)
        for _ in range(400):
            q = _q(modes.get(sum_group(k), "basic"))
            if sum_kind(q[0]) == k:
                break
        out.append(q if random.random() < 0.8 else _q("basic"))
    return weak, out


def math_topic(mode):
    return "mental-math" if mode == "basic" else "mental-80in8" if mode == "mixed80" else f"mental-{mode}"


def drill_math(mode="basic", secs=120):
    """Mental maths. Modes: basic (like zetamac), decimals, fractions (answer as 7/12), percent, 80in8
    (80 mixed questions in 8 minutes, like trading firms' tests; Enter skips)."""
    if mode == "80in8":
        mode, secs, limit = "mixed80", 480, 80
    else:
        limit = 10 ** 6
    if mode not in ("basic", "decimals", "fractions", "percent", "mixed80"):
        die("learn drill math [basic|decimals|fractions|percent|80in8] [seconds]")
    topic = math_topic(mode)
    best = L.drill_best().get(topic, {}).get("best", 0)
    print(bold(f"mental maths: {topic.replace('mental-', '') if mode != 'basic' else 'basic'}, {secs} s")
          + dim(f"  (best {best})  type it, it moves on when right" + ("; Enter skips" if limit < 10 ** 6 else "") + "; Esc stops"))
    end, n, asked, t0 = time.time() + secs, 0, 0, time.time()
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        while time.time() < end and asked < limit:
            q, r = _q(mode)
            asked += 1
            typed = ""
            while time.time() < end:
                left = int(end - time.time())
                sys.stdout.write(f"\r\033[K{dim(str(left).rjust(3))}  {dim(f'{asked}.') if limit < 10 ** 6 else ''} {bold(q)} = {typed}")
                sys.stdout.flush()
                if not select.select([fd], [], [], 0.25)[0]:
                    continue
                skip = False
                for ch in os.read(fd, 64).decode(errors="ignore"):
                    if ch == "\x1b":
                        end = 0
                    elif ch in ("\x7f", "\b"):
                        typed = typed[:-1]
                    elif ch in ("\r", "\n") and limit < 10 ** 6:
                        skip = True
                    elif ch.isdigit() or ch in "-./,":
                        typed += ch
                if _parse(typed) == r:
                    n += 1
                    break
                if skip or end == 0:
                    break
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    took = time.time() - t0
    print(f"\r\033[K{bold(str(n))} right" + (f" of {asked}" if limit < 10 ** 6 else "") + dim(f"  ({took / max(n, 1):.1f} s each)")
          + (acc("  new best!") if n > best else dim(f"  (best {best})")))
    L.log("events", {"kind": "drill", "subject": "quant", "topic": topic, "n": n, "secs": round(took)})


MM_ROUNDS = 6


def mm_new(width=6):
    """A market-making game: 8 hidden cards (1-13); each round you quote on their sum, then one is shown."""
    return {"cards": [random.randint(1, 13) for _ in range(8)], "width": width, "round": 0, "pos": 0, "cash": 0, "log": []}


def mm_quote(g, bid, ask):
    """One round. A trader who has seen two more cards than you trades against bad quotes, noise traders at random."""
    if not 0 < ask - bid <= g["width"]:
        die(f"two numbers, ask above bid, at most {g['width']} apart")
    rnd, cards = g["round"], g["cards"]
    insider = sum(cards[:rnd + 2]) + 7 * (8 - rnd - 2)
    trades = []
    if bid > insider + 1:
        trades.append(("sell", bid, "the informed trader"))
    elif ask < insider - 1:
        trades.append(("buy", ask, "the informed trader"))
    if random.random() < 0.5:
        side = random.choice(["sell", "buy"])
        trades.append((side, bid if side == "sell" else ask, "a noise trader"))
    for side, px, _who in trades:  # sell: they sell to you, at your bid
        g["pos"] += 1 if side == "sell" else -1
        g["cash"] += -px if side == "sell" else px
    g["log"].append({"round": rnd + 1, "shown": cards[:rnd], "fair": sum(cards[:rnd]) + 7 * (8 - rnd), "bid": bid, "ask": ask, "trades": trades})
    g["round"] += 1
    if g["round"] == MM_ROUNDS:
        g["total"] = sum(cards)
        g["pnl"] = g["cash"] + g["pos"] * g["total"]
        L.log("events", {"kind": "drill", "subject": "quant", "topic": "market-making", "n": round(g["pnl"])})
    return g


def mm_debrief(g):
    return L.claude(f"""A student played a market-making game: 8 hidden cards 1-13, quote a bid/ask on the sum
(max width {g['width']}), one card revealed per round; an informed trader sees 2 more cards. Rounds: {json.dumps(g['log'])}.
Final sum {g['total']}, P&L {g['pnl']}. In 5 short bullet points: how good the quotes were (centering on expected value,
updating after each card, skewing after getting filled by the informed trader, width), and the one habit to build.""", free=True)


def drill_mm(args):
    """Market making in the terminal (the window has it on its Practice page)."""
    g = mm_new(int(args[0]) if args and args[0].isdigit() else 6)
    width = g["width"]
    print(bold("market making") + dim(f": 8 hidden cards, each 1–13 (13 = K); quote  bid ask  on their SUM, at most {width} wide."))
    print(dim("A trader who has seen 2 more cards than you hits bad quotes; noise traders trade at random. One card turns per round."))
    while g["round"] < MM_ROUNDS:
        print(f"\n{acc('round ' + str(g['round'] + 1))}  shown: {' '.join(map(str, g['cards'][:g['round']])) or '–'}   position {g['pos']:+d}, cash {g['cash']:+g}")
        while True:
            raw = input("bid ask › ").replace(",", " ").split()
            try:
                bid, ask = float(raw[0]), float(raw[1])
                if 0 < ask - bid <= width:
                    break
            except (ValueError, IndexError):
                pass
            print(dim(f"two numbers, ask above bid, at most {width} apart"))
        mm_quote(g, bid, ask)
        for side, px, who in g["log"][-1]["trades"]:
            print(f"  {who} sells you one at {px:g}" if side == "sell" else f"  {who} buys one from you at {px:g}")
        if not g["log"][-1]["trades"]:
            print(dim("  no trades"))
    print(f"\ncards: {' '.join(map(str, g['cards']))} = {bold(str(g['total']))}.  position {g['pos']:+d} settles at {g['total']}: "
          + (ok if g["pnl"] >= 0 else bad)(f"P&L {g['pnl']:+g}"))
    for e in g["log"]:
        mid = (e["bid"] + e["ask"]) / 2
        print(dim(f"  round {e['round']}: fair (shown + 7 per hidden) {e['fair']}, your mid {mid:g}"
                  + ("  ← far off" if abs(mid - e["fair"]) > width else "")))
    if TTY and shutil.which("claude") and yes("Claude's debrief?"):
        busy("Claude is looking at your quotes…")
        print(wrap(L.pretty(mm_debrief(g))))


def move_pick(sym=None):
    """The biggest mover on the watchlist today (or sym): {sym, name, 1d, 1w, ytd}."""
    def quotes():
        try:
            with open(os.path.expanduser("~/dat/mkt/quotes.json")) as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    qs = quotes()
    if not qs:
        subprocess.run(["mkt"], capture_output=True)
        qs = quotes() or die("no quotes (mkt): offline?")
    q = next((x for x in qs if x["sym"] == sym), None) if sym else max(qs, key=lambda x: abs(x.get("1d") or 0))
    return q or die(f"{sym} is not on the watchlist")


def move_check(q, text):
    if len(text) < 15:
        die("write a few sentences")
    res = L.ask({"score": "score", "reason": str, "feedback": str, "concept": str, "card": str}, f"""{L.TUTOR}
{q['sym']} ({q['name']}) moved {q.get('1d') or 0:+.2f}% today ({dt.date.today()}). Search the news for the actual reason.
The student's explanation: {text}
Reply with JSON only: {{"score": 0-100, "reason": "what actually happened, 2-3 sentences, with the source",
"feedback": "what they got right or missed", "concept": "the finance concept behind it (e.g. guidance vs. earnings,
rate expectations, sector rotation), explained in 3 sentences", "card": "front :: back for that concept"}}""",
                               ["WebSearch", "WebFetch"])
    if res.get("score") is None:
        die("no marking I could read")
    L.log("events", {"kind": "move", "subject": "quant", "topic": "markets", "score": res.get("score"), "sym": q["sym"]})
    c = L.clean_card(res.get("card") or "")
    res["cards"] = [c] if c else []
    return res


def move(args):
    """Explain today's move: the biggest mover on your watchlist; you explain why, Claude checks the news."""
    q = move_pick(args[0].upper() if args else None)
    print(bold(f"{q['sym']} ({q['name']}) {q.get('1d') or 0:+.2f}% today") + dim(f"  1w {q.get('1w') or 0:+.1f}%  ytd {q.get('ytd') or 0:+.1f}%"))
    print(dim("Why did it move? A few sentences: the cause, and why the market cared (an empty line ends)"))
    text = lines_in()
    busy("Claude is checking the news…")
    res = move_check(q, text)
    print(acc(f"{res.get('score')}/100  ") + wrap(L.pretty(res.get("reason", ""))))
    print(wrap(L.pretty(res.get("feedback", ""))))
    print(bold("concept: ") + wrap(L.pretty(res.get("concept", ""))))
    if res["cards"] and TTY and yes("keep the concept as a card?"):
        L.append_cards("quant", "markets", res["cards"], f"Markets ({dt.date.today()})")


# ----------------------------------------------------------------- coach --
def report():
    """The weekly report: the week in numbers, what slipped, three things for the next one. Kept in coach/<day>.json|.md."""
    import planner
    import stats as T
    since = L.NOW - 14 * L.DAY
    revs = [r for r in L.read_log("reviews") if r["t"] > since]
    hours = {}
    for r in revs:
        h = dt.datetime.fromtimestamp(r["t"]).hour
        b = "morning" if h < 12 else "afternoon" if h < 17 else "evening" if h < 21 else "late"
        e = hours.setdefault(b, [0, 0])
        e[0] += 1
        e[1] += r["g"] > 1
    evs = [e for e in L.read_log("events") if e["t"] > since]
    errs = [e for e in L.read_log("errors") if e["t"] > since]
    plans = []
    for f in sorted(os.listdir(L.LOG)) if os.path.isdir(L.LOG) else []:
        if f.startswith("plan-") and f[5:15] >= dt.date.fromtimestamp(since).isoformat():
            try:
                with open(os.path.join(L.LOG, f)) as fh:
                    day = json.load(fh)
            except (OSError, ValueError):  # a plan file cut off: that day is not counted
                continue
            for b in day if isinstance(day, list) else []:
                plans.append({"kind": b.get("kind"), "subject": b.get("subject"), "state": b.get("state"), "day": f[5:15]})
    mast = L.mastery()
    weak = sorted(((f"{s}/{t}", e["m"]) for (s, t), e in mast.items() if e["m"] is not None), key=lambda x: x[1])[:8]
    facts = {"reviews": len(revs), "remembered_by_time_of_day": {k: f"{round(100 * v[1] / v[0])}% of {v[0]}" for k, v in hours.items() if v[0]},
             "events": [{k: e.get(k) for k in ("kind", "subject", "topic", "score")} for e in evs][-80:],
             "errors": [{k: e.get(k) for k in ("what", "why", "subject")} for e in errs][-40:],
             "plan_blocks": plans[-120:], "weakest": weak, "confidence": L.calibration(),
             "settings": {k: L.conf()[k] for k in ("goal", "block", "new", "cap", "retention")},  # not all of learn.conf: it holds the phone page's token
             "time_per_subject_this_week_min": L.tracked(7), "streak": L.progress()["streak"], "matura_days": L.matura_days(),
             "tests": L.tests(21)}
    week = T.overview(7)
    facts["this_week"], facts["the_week_before"] = week["now"], week["prev"]
    facts["subjects_this_week"] = [{k: r[k] for k in ("subject", "min", "prev", "reviews", "due", "m", "mark", "test")} for r in week["subjects"]]
    facts["goals"] = [{k: g.get(k) for k in ("unit", "of", "now", "target", "should", "by", "state")} for g in planner.goals()]
    facts["tests"] = [{k: t[k] for k in ("title", "days", "ready")} for t in planner.tests(21)]
    last = next(iter(reports(1)), None)
    res = L.ask({"summary": str, "good": [str], "slipped": [str], "patterns": [str], "last": str, "do": [str], "settings": {}, "why_settings": str}, f"""{L.TUTOR}
You are the student's learning coach and write the weekly report. The facts of the last two weeks of their study system
(spaced repetition, plan blocks done or skipped, scores, the error log, confidence before answers, goals, tests):
{json.dumps(facts, ensure_ascii=False)[:32000]}
What you told them to do last time: {json.dumps(last['do'], ensure_ascii=False) if last else '(this is the first report)'}
Find what matters (when they learn best, what they skip, which kind of mistake repeats, over- or underconfidence, subjects
neglected compared with tests and the Matura). With few facts say so and do not guess. Be honest, brief and concrete.
Reply with JSON only: {{"summary": "3 sentences on the week", "good": ["what went well"], "slipped": ["what slipped"],
"patterns": ["..."], "last": "one sentence: did they do what you asked last time (empty the first time)",
"do": ["exactly 3 things for next week, each doable and checkable"],
"settings": {{"goal": minutes per day, "block": minutes, "new": new cards per day}}, "why_settings": "one sentence"}}""")
    if not res.get("summary"):
        die("no report came back")
    cur = L.conf()
    res["settings"] = {k: int(v) for k, v in (res.get("settings") or {}).items() if k in ("goal", "block", "new") and str(v).isdigit() and str(v) != cur.get(k)}
    res.update(day=dt.date.today().isoformat(), now=week["now"], prev=week["prev"], current={k: cur.get(k) for k in ("goal", "block", "new")})
    d = os.path.join(L.ROOT, "coach")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{dt.date.today()}.md")
    part = lambda head, xs: f"\n## {head}\n\n" + "".join(f"- {p}\n" for p in xs or []) if xs else ""  # noqa: E731
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# Weekly report, {dt.date.today()}\n\n{res['summary']}\n" + part("Went well", res.get("good")) + part("Slipped", res.get("slipped"))
                + part("Patterns", res.get("patterns")) + part("Next week", res.get("do")))
    with open(path[:-3] + ".json", "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
    L.log("events", {"kind": "coach", "file": path})
    return {**res, "file": path}


def reports(n=12):
    """The weekly reports, the newest first."""
    d, out = os.path.join(L.ROOT, "coach"), []
    for f in sorted((x for x in os.listdir(d) if x.endswith(".json")) if os.path.isdir(d) else [], reverse=True)[:n]:
        try:
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                out.append(json.load(fh))
        except (OSError, ValueError):
            pass
    return out


def report_due():
    """A report is worth writing: something was studied, and the last one is six days old or it is Sunday."""
    last = max([e["t"] for e in L.read_log("events") if e.get("kind") == "coach"], default=0)
    busy_ = sum(e["t"] > L.NOW - 7 * L.DAY for e in L.read_log("events")) >= 5
    return busy_ and last < L.NOW - (3 if dt.date.today().weekday() == 6 else 7) * L.DAY


def coach(args, as_json=False):
    """The weekly report in the terminal (the window: Stats > Report)."""
    busy("Claude is reading two weeks of logs…")
    res = report()
    if as_json:
        return print(json.dumps(res, ensure_ascii=False))
    print(bold("weekly report ") + dim(res["file"]) + "\n" + wrap(res["summary"]))
    for mark, k in ((ok("  ✓ "), "good"), (bad("  ✗ "), "slipped"), (dim("  · "), "patterns"), (acc("  ▸ "), "do")):
        for p in res.get(k) or []:
            print(mark + wrap(p))
    if res["settings"] and TTY:
        print(dim(res.get("why_settings", "")))
        if yes("apply " + ", ".join(f"{k} {res['current'][k]} → {v}" for k, v in res["settings"].items()) + "?"):
            for k, v in res["settings"].items():
                L.set_conf(k, str(v))
            print(dim("learn.conf changed; tomorrow's plan follows it"))


def optimize(args):
    print(bold("fitting the scheduler to your reviews") + dim(" (a minute or two)"))
    res = L.optimize()
    if not res.get("before"):
        return print(res.get("why"))
    if res["ok"]:
        print(ok(f"better: log-loss {res['before']} → {res['after']}") + dim(f"  ({res['n']} reviews; saved {L.ROOT}/fsrs.json)"))
    else:
        print(dim(f"no better fit than the current weights ({res['before']}); nothing changed"))


# ----------------------------------------------------------------- nudges --
def nudge(args):
    """learn nudge morning|evening (user timers): a notification, only when it helps; `look nudges off` stops them."""
    if subprocess.run(["look", "on", "nudges"], capture_output=True).returncode != 0:
        return
    when = args[0] if args else "evening"
    pr = L.progress()
    due, new = L.queue()
    if when == "morning":
        blocks = L.plan()
        tests = L.tests(7)
        body = f"{len(blocks)} blocks, {len(due)} cards due" + (f"; {tests[0]['title']} in {tests[0]['days']} days" if tests else "")
        import matura
        for r in matura.soon(14):
            if r["days"] in (14, 7, 3, 1, 0):
                notify(r["title"], ("today" if not r["days"] else "tomorrow" if r["days"] == 1 else f"in {r['days']} days") + f": {r['what']}")
        notify("Today's plan", body + "  ·  learn go / Super+Ctrl+L")
    elif when == "evening":
        if dt.date.today().weekday() == 6 and not any(e.get("kind") == "coach" and e["t"] > L.NOW - 6 * L.DAY for e in L.read_log("events")):
            notify("Weekly report", "what you did, what slipped, three things for next week: Super+Ctrl+L, Stats › Report")
        import planner
        todo = planner.lessons()["todo"]
        if todo:
            notify("Today's lessons", ", ".join(todo) + ": what did you do? Super+Ctrl+L")
        if pr["today"]:
            return
        if pr["streak"]:
            notify(f"Streak {pr['streak']} — not yet today", f"{len(due)} cards due; 10 reviews keep it (about 3 minutes): learn review")
        elif due:
            notify("Cards waiting", f"{len(due)} due: learn review")


def notify(title, body):
    subprocess.run(["notify-send", "-a", "learn", "-t", "15000", title, body], stderr=subprocess.DEVNULL)


def offer(title, body, word, cmd):
    """A notification with one button, which runs cmd (a list: the texts stay arguments, never shell). Never waits."""
    script = 'a=$(notify-send -a learn -t 600000 -A go="$3" -- "$1" "$2"); shift 3; [ "$a" != go ] || exec "$@"'
    try:
        subprocess.Popen(["sh", "-c", script, "sh", title, body, word, *cmd], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
