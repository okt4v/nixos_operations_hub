"""school: learn's commands that follow school — what class is doing now, starter cards from the curriculum,
today's lesson into notes and cards, vocabulary from a text, translation practice, and a check of the cards
themselves (lint)."""

import datetime as dt
import getpass
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import learn as L  # noqa: E402
import untis as U  # noqa: E402
from ui import acc, bad, bold, busy, dim, die, editor, known, ok, wrap, where_arg  # noqa: E402

FORMS = """Write ONLY the cards, one per line, each in one of these forms:
front :: back
question ::? model answer
a sentence with a {{gap}} to fill in"""


def cards_in(text):
    return [x for x in (L.clean_card(ln) for ln in (text or "").splitlines()) if x]


def heading(s, de, en):
    return (de if L.lang(s) == "de" else en) + f" ({dt.date.today()})"


def existing_fronts(s, t=None):
    return [c["front"] for c in L.all_cards() if c["subject"] == s and (t is None or c["topic"] == t)]


def source(args):
    """Files, photos, a URL, - (stdin) or clip: (tools, files, text) for claude."""
    tools, files, body = [], [], []
    for src in args:
        if src == "-":
            body.append(sys.stdin.read())
        elif src == "clip":
            body.append(subprocess.run(["wl-paste", "-n"], capture_output=True, text=True).stdout)
        elif re.match(r"https?://", src):
            tools.append("WebFetch")
            body.append(f"(read this page: {src})")
        elif os.path.exists(src):
            if src.lower().endswith((".pdf", ".png", ".jpg", ".jpeg", ".webp", ".heic", ".gif")):
                tools.append("Read")
                files.append(src)
                body.append(f"(read the file {os.path.abspath(src)}: a document, or a photo of a board, a book or notes, "
                            "possibly handwritten)")
            else:
                with open(src, encoding="utf-8", errors="replace") as f:
                    body.append(f.read()[:60000])
        else:
            die(f"no such file: {src}")
    return sorted(set(tools)), files, "\n\n".join(body)


# ------------------------------------------------------------- class --
def class_cmd(args):
    """learn class: what class is doing now. learn class <subject>/<topic> [now|done|off]: set it."""
    if not args or "/" not in args[0]:
        subs = [known(args[0])] if args else L.subjects()
        any_ = False
        for s in subs:
            rows = L.topics(s)
            now = [r for r in rows if r["cls"] == "now"]
            done = sum(1 for r in rows if r["cls"] == "done")
            if now or done:
                any_ = True
                print(f"{bold(s):<24} " + (acc(", ".join(r["slug"] for r in now)) if now else dim("–"))
                      + dim(f"   ({done} of {len(rows)} taught)"))
        if not any_:
            print("nothing marked yet. learn class <subject>/<topic> marks what class is doing now "
                  "(the plan then reviews it the same day, and studies taught topics first)")
        return
    s, t = where_arg(args[0])
    states = {"now": "now", "done": "done", "off": "", "no": ""}
    arg = args[1] if len(args) > 1 else "now"
    if arg not in states:
        die("learn class <subject>/<topic> [now|done|off]")
    state = states[arg]
    name = L.set_class(s, t, state)
    print({"now": f"in class now: {name}" + dim("  (earlier 'now' topics of the subject are taught now)"),
           "done": f"taught: {name}", "": f"not taught yet: {name}"}[state])


# -------------------------------------------------------------- seed --
def seed(args, yes=False, as_json=False, draft=False):
    """Starter cards from the curriculum: for a topic before you have notes of your own."""
    if not args:
        die("learn seed <subject>/<topic> [n]   or   learn seed <subject>  (every taught topic without cards)")
    n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 12
    if "/" not in args[0]:
        s = where_arg(args[0], False)[0]
        mast = L.mastery()
        empty = [r for r in L.topic_table(s, mast) if r.get("cls") in ("now", "done") and not r["cards"]]
        if not empty:
            return print(f"every taught topic of {s} has cards (mark taught ones: learn class {s}/<topic> done)")
        print(f"{len(empty)} taught topics without cards: " + ", ".join(r["slug"] for r in empty))
        if not yes and input(f"starter cards for all of them (about {n} each)? [Y/n] ").strip().lower() not in ("", "y", "j"):
            return
        for r in empty:
            seed_topic(s, r["slug"], n, as_json=False)
        return
    s, t = where_arg(args[0])
    seed_topic(s, t, n, as_json, draft)


def seed_topic(s, t, n, as_json=False, draft=False):
    name = next((r["name"] for r in L.topics(s) if r["slug"] == t), t.replace("-", " "))
    have = existing_fronts(s, t)
    busy(f"Claude is writing starter cards for {name}…")
    out = L.claude(f"""{L.TUTOR}
Write at most {n} starter flashcards for the topic "{name}" ({s}), as the Austrian AHS curriculum (Oberstufe) teaches
it and the Matura asks it: the core definitions, rules, formulas, dates or facts a student must know cold, then a few
"why" questions. {L.speak(s)} Only facts you are sure of; leave out anything that depends on a particular textbook.
One fact per card, precise questions with one clear answer, formulas in $...$, at most a quarter  ::?  cards.
Do not repeat these existing cards:
{chr(10).join(have) or '(none yet)'}

{FORMS}""")
    cards = cards_in(out)
    if not cards:
        die("no cards came back:\n" + out[:400])
    head = heading(s, "Startkarten (Lehrplan)", "Starter cards (curriculum)")
    if draft:
        return print(json.dumps({"subject": s, "topic": t, "cards": cards, "heading": head}, ensure_ascii=False))
    path = L.append_cards(s, t, cards, head)
    L.log("events", {"kind": "seed", "subject": s, "topic": t, "n": len(cards)})
    if as_json:
        return print(json.dumps({"cards": cards, "file": path}, ensure_ascii=False))
    print(bold(f"{s}/{t}: {len(cards)} starter cards") + dim(f"  -> {path}"))
    for x in cards:
        print("  " + wrap(x))
    print(dim("compare them with what your teacher said: learn edit " + f"{s}/{t}"))


# ------------------------------------------------------------ lesson --
def lesson(args, text_file=None, as_json=False):
    """Today's lesson: notes (typed, or photos of the board and the book) into the right topic, with cards."""
    if not args:
        die("learn lesson <subject> [photos, files, a URL, - or clip]   (nothing: type what you did)")
    s = where_arg(args[0], False)[0]
    if text_file:
        with open(text_file, encoding="utf-8") as f:
            tools, files, body = [], [], f.read()
    elif len(args) > 1:
        tools, files, body = source(args[1:])
    else:
        tools, files = [], []
        body, _ = editor(f"%% Today's lesson in {s}: what did you do? Keywords are enough, Claude fills in.\n"
                         "%% Save and quit when done. Lines starting with %% are ignored.\n\n")
    if len(body.strip()) < 4 and not files:
        die("nothing to work with")
    rows = L.topics(s)
    listing = "\n".join(f"- {r['slug']}: {r['name']}" + (" (in class now)" if r["cls"] == "now" else "") for r in rows)
    busy("Claude is sorting the lesson…")
    res = L.json_from(L.claude(f"""{L.TUTOR}
This is what a student did in today's {s} lesson (their notes, or photos of the board, the book or a worksheet).
1. Which topic of their list is it? Pick the slug; only if none fits, name a new topic.
2. Write clean study notes in Markdown: the content of the lesson, complete and correct (fill gaps the notes leave,
   fix mistakes and say where you did), maths in $...$. Short.
3. Flashcards for what has to be known, at most 10: one fact per card. Forms:  front :: back,
   question ::? model answer,  a sentence with a {{{{gap}}}}.
{L.speak(s)}

The topic list:
{listing or '(empty)'}

Reply with JSON only: {{"topic": "slug from the list, or a new topic's name", "new": true|false, "title": "the lesson in
a few words", "notes": "markdown", "fixed": ["mistakes in the notes you corrected"], "cards": ["..."]}}

=== the lesson ===
{body}""", tools, files)) or {}
    if not res.get("topic"):
        die("no answer I could read")
    t = L.slug(res["topic"])
    cards = cards_in("\n".join(res.get("cards") or []))
    name = L.set_class(s, t, "now")
    path = L.topic_file(s, t)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fresh = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if fresh:
            f.write(f"# {name}\n")
        f.write(f"\n## {res.get('title') or 'Stunde'} ({dt.date.today()})\n\n{(res.get('notes') or '').strip()}\n")
    if cards:
        L.append_cards(s, t, cards, heading(s, "Karten aus der Stunde", "Cards from the lesson"))
    L.log("events", {"kind": "lesson", "subject": s, "topic": t, "n": len(cards)})
    if as_json:
        return print(json.dumps({**res, "topic": t, "file": path, "cards": cards}, ensure_ascii=False))
    print(bold(f"{s}/{t}") + (acc("  (new topic)") if res.get("new") else "") + dim(f"  -> {path}"))
    print(wrap((res.get("notes") or "").strip()[:1500]))
    for x in res.get("fixed") or []:
        print(acc("  fixed: ") + x)
    print(dim(f"{len(cards)} cards; the topic is marked 'in class now', so today's plan reviews it"))


# ------------------------------------------------------------- vocab --
VOCAB = {
    "en": "English words and phrases at B2 level and above (collocations, phrasal verbs, Matura topic vocabulary); "
          "each as  English ::: Deutsch  (both directions), nouns with a typical collocation where it helps",
    "fr": "French words at B1 level and above; each as  français ::: Deutsch  (both directions), nouns with their "
          "article (le/la, l' with (m)/(f)), irregular verbs with a note of the tricky form",
    "la": "Latin words a 7th-year student must know; each as  Latin :: Deutsch  (one direction): nouns with genitive "
          "and gender (servus, -i m.), verbs with their Stammformen (capio, cepi, captum 3), adjectives with all "
          "endings",
}
VOCAB_SUBJ = {"englisch": "en", "französisch": "fr", "latein": "la"}


def vocab(args, as_json=False):
    """Vocabulary cards from a text: only words worth learning, none you have already."""
    if len(args) < 2:
        die("learn vocab <englisch|französisch|latein>[/topic] <file|photo|url|-|clip> [n]")
    s, t = where_arg(args[0], False)
    if s not in VOCAB_SUBJ:
        die("vocabulary for englisch, französisch, latein")
    t = t or "vokabeln"
    n, srcs = (int(args[-1]), args[1:-1]) if len(args) > 2 and args[-1].isdigit() else (25, args[1:])
    tools, files, body = source(srcs)
    have = existing_fronts(s)
    busy("Claude is picking the words…")
    out = L.claude(f"""{L.TUTOR}
From the text below, pick at most {n} {VOCAB[VOCAB_SUBJ[s]]}. Skip words an Austrian 7th-year student surely knows,
skip names, and skip words already in their cards (listed below, by their front). The meaning in German as it is
used in this text. Write ONLY the cards, one per line.

=== their cards (fronts) ===
{chr(10).join(have[-600:]) or '(none yet)'}

=== text ===
{body}""", tools, files)
    cards = cards_in(out)
    if not cards:
        die("no words came back:\n" + out[:400])
    have_f = {L.slug(h) for h in have}
    cards = [c for c in cards if L.slug(re.split(r" :::? ", c)[0]) not in have_f]
    src = os.path.basename(srcs[0].rstrip("/")) if srcs and srcs[0] not in ("-", "clip") else "Text"
    path = L.append_cards(s, t, cards, f"Vokabeln aus {src} ({dt.date.today()})")
    L.log("events", {"kind": "vocab", "subject": s, "topic": t, "n": len(cards)})
    if as_json:
        return print(json.dumps({"cards": cards, "file": path}, ensure_ascii=False))
    for x in cards:
        print("  " + x)
    print(dim(f"{len(cards)} words -> {path}"))


# --------------------------------------------------------- translate --
TRANSLATE = {
    "latein": ("la→de", "a Latin passage of about 40–60 words in the style of the Austrian Latin Matura (adapted from "
               "an author the Oberstufe reads: Caesar, Cicero, Ovid, Seneca, Plinius, the Vulgata, medieval texts), "
               "with Angaben for rare words; the student translates it into German"),
    "französisch": ("de→fr", "six German sentences for the student to translate into French (B1), each built "
                     "around a grammar point that Austrian students get wrong (subjonctif, passé composé vs imparfait, "
                     "pronouns y/en, accord du participe, si-clauses)"),
    "englisch": ("de→en", "six German sentences for the student to translate into English (B2), each built around "
                 "a point Austrian students get wrong (tenses, false friends, word order, gerund vs infinitive, "
                 "prepositions, conditionals)"),
}


def translate_task(s, focus=""):
    """A text to translate: {title, text, notes, points, way}."""
    s = known(s)
    if s not in TRANSLATE:
        die("learn translate <latein|französisch|englisch> [focus, e.g. 'Ovid' or 'subjonctif']")
    way, what = TRANSLATE[s]
    task = L.json_from(L.claude(f"""{L.TUTOR}
Write {what}.{f' Focus: {focus}.' if focus else ''} Not a famous passage they can look up word for word.
Reply with JSON only: {{"title": "...", "text": "the text to translate", "notes": ["Angaben: word = meaning"],
"points": "what the text tests, in a few words"}}""")) or {}
    if not task.get("text"):
        die("no text came back")
    return {**task, "way": way}


def translate_mark(s, task, text, secs):
    """Marked per sense unit; saved, the errors logged. {score, feedback, errors, model, cards, file}"""
    if len(text) < 10:
        die("nothing translated")
    way = task["way"]
    res = L.json_from(L.claude(f"""{L.TUTOR}
Mark this translation ({way}) like an Austrian teacher: go through it sense unit by sense unit, find every error
(grammar, vocabulary, missing or added meaning, style), and say why it is wrong. {L.speak("deutsch")}
Reply with JSON only: {{"score": 0-100, "feedback": "two or three sentences", "errors": [{{"said": "their words",
"correct": "the right version", "why": "the rule, short", "kind": "grammar|vocabulary|meaning|style"}}],
"model": "a good translation", "cards": ["cards for the rules and words they got wrong:  front :: back  (forms they
must produce as  front ::= answer ); at most 8"]}}

=== the text ===
{task['text']}
{chr(10).join(task.get('notes') or [])}

=== their translation ({round(secs / 60)} minutes) ===
{text}""")) or {}
    if res.get("score") is None:
        die("no marking I could read")
    out_dir = os.path.join(L.ROOT, s, "blurts")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"translate-{dt.datetime.now():%Y-%m-%d-%H%M}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# {task.get('title', '')} ({way}, {dt.date.today()})\n\n{task['text']}\n\n## Yours\n\n{text}\n\n"
                f"## {res['score']}/100\n\n{res.get('feedback', '')}\n\n"
                + "".join(f"- {e.get('said')} → {e.get('correct')} ({e.get('why')})\n" for e in res.get("errors") or [])
                + f"\n## Model\n\n{res.get('model', '')}\n")
    L.log("events", {"kind": "translate", "subject": s, "topic": "übersetzung", "score": res["score"], "file": path})
    for e in res.get("errors") or []:
        L.add_error(f"{e.get('said')} → {e.get('correct')} ({e.get('why')})",
                    "memory" if e.get("kind") == "vocabulary" else "concept", s, "übersetzung", "translate")
    return {**res, "file": path, "cards": cards_in("\n".join(res.get("cards") or []))}


def translate(args):
    """A passage to translate; Claude marks it like a teacher: per sense unit, with the errors logged."""
    s = args[0] if args else "latein"
    busy("Claude is choosing a text…")
    task = translate_task(s, " ".join(args[1:]))
    way = task["way"]
    head = f"%% {task.get('title', '')} ({way})\n%% Translate it below the line. Save and quit when done.\n%%\n"
    head += "".join(f"%% {ln}\n" for ln in task["text"].splitlines())
    if task.get("notes"):
        head += "%%\n" + "".join(f"%%   {x}\n" for x in task["notes"])
    print(bold(task.get("title", "")) + dim(f"  ({way})"))
    print(wrap(task["text"]))
    for x in task.get("notes") or []:
        print(dim("  " + x))
    text, secs = editor(head + "%% ---\n\n")
    busy("Claude is marking it…")
    res = translate_mark(s, task, text, secs)
    path, cards = res["file"], res["cards"]
    print(f"\n{bold('translation')} {acc(str(res['score']) + '/100')}  " + dim(path))
    print(wrap(res.get("feedback", "")))
    for e in res.get("errors") or []:
        print(bad("  ✗ ") + f"{e.get('said')}  →  {ok(str(e.get('correct')))}" + dim(f"   {e.get('why', '')}"))
    print(dim("\nmodel: ") + wrap(res.get("model", "")))
    if cards:
        print(bold(f"\n{len(cards)} cards for what went wrong:"))
        for x in cards:
            print("  " + x)
        try:
            add = input("add them? [Y/n] ").strip().lower() in ("", "y", "j")
        except EOFError:
            add = False
        if add:
            print(dim("-> " + L.append_cards(s, "übersetzung", cards, heading(s, "Aus der Übersetzung", "From a translation"))))


# -------------------------------------------------------------- lint --
def lint_cards(where=""):
    """Cards that will be hard to remember for how they are written, not for what they ask: [(card, problem)]."""
    cards = [c for c in L.all_cards() if L.match(c, where) and c["kind"] in ("basic", "cloze", "typed", "explain")]
    fronts = {}
    for c in cards:
        if c["kind"] == "basic":
            fronts.setdefault(L.slug(c["front"]), []).append(c)
    out = []
    seen_rev = set()
    for c in cards:
        back, front = c["back"], c["front"]
        words = len(back.split())
        if c["kind"] in ("basic", "typed") and not back.strip():
            out.append((c, "no answer"))
        elif c["kind"] == "basic" and words > 25:
            out.append((c, f"long answer ({words} words): split it, or make it a ::? card"))
        elif c["kind"] == "basic" and (back.count(",") >= 3 or back.count(";") >= 2) and "$" not in back:
            out.append((c, "a list as the answer: one card per item, or a cloze per item"))
        elif c["kind"] == "cloze" and len(L.CLOZE.findall(open_line(c))) > 4:
            if c["file"] + str(c["line"]) not in seen_rev:
                seen_rev.add(c["file"] + str(c["line"]))
                out.append((c, "more than four gaps in one sentence: they give each other away"))
        elif len(front.strip()) < 3:
            out.append((c, "the question is too short to know what is asked"))
    raw = {}
    for f in {c["file"] for c in cards}:
        for c in L.parse_file(f, cards[0]["subject"], "x"):
            raw.setdefault((f, c["kind"], c["front"]), []).append(c)
    for (f, _k, front), cs in raw.items():
        if len(cs) > 1:
            out.append((next(c for c in cards if c["file"] == f and c["front"] == front),
                        f"the same question {len(cs)} times in one file (lines {', '.join(str(c['line']) for c in cs)}): "
                        "only the first counts"))
    for cs in fronts.values():
        topics_ = {(x["subject"], x["topic"]) for x in cs}
        if len(cs) > 1 and len({x["back"] for x in cs}) > 1:
            out.append((cs[0], f"the same question {len(cs)} times with different answers ("
                        + ", ".join(f"{a}/{b}" for a, b in sorted(topics_)) + ")"))
    return out


def open_line(c):
    try:
        with open(c["file"], encoding="utf-8") as f:
            return f.read().split("\n")[c["line"] - 1]
    except (OSError, IndexError):
        return ""


def lint(args):
    """learn lint [subject[/topic]] [fix]: cards written in a way that makes them hard to learn; fix: Claude rewrites."""
    fix = "fix" in args
    where = next((a for a in args if a != "fix"), "")
    found = lint_cards(where)
    if not found:
        return print("the cards look fine")
    if not fix:
        for c, why in found:
            print(f"  {acc(why)}\n    {dim(c['subject'] + '/' + c['topic'] + ':' + str(c['line']))}  {wrap(L.pretty(c['front']))[:120]}")
        return print(dim(f"\n{len(found)} cards. learn lint {where + ' ' if where else ''}fix: Claude rewrites them (you confirm each)"))
    for c, why in sorted(found, key=lambda cw: (cw[0]["file"], -cw[0]["line"])):  # bottom up: line numbers stay right
        if why.startswith("the same question"):
            print(dim(f"{c['subject']}/{c['topic']}:{c['line']}: {why} (keep one: learn edit {c['subject']}/{c['topic']})"))
            continue
        with open(c["file"], encoding="utf-8") as f:
            lines = f.read().split("\n")
        i = c["line"] - 1
        if i >= len(lines) or c["back"].split("\n")[0][:20] not in lines[i]:
            print(dim(f"skipped (several lines or moved): {c['front'][:60]}"))
            continue
        busy("Claude is rewriting it…")
        new = cards_in(L.claude(f"""{L.TUTOR}
This flashcard has a problem: {why}. Rewrite it into good cards (atomic: one fact each, an unambiguous question,
a short answer). {L.speak(c['subject'])} Keep what it asks; split it into several cards if needed.
{FORMS}

Card: {lines[i]}
Topic: {c['subject']}/{c['topic']}"""))
        if not new:
            continue
        print(acc(why))
        print(bad("- ") + lines[i])
        for x in new:
            print(ok("+ ") + x)
        if input("replace it? [Y/n] ").strip().lower() in ("", "y", "j"):
            lines[i:i + 1] = new
            with open(c["file"], "w", encoding="utf-8") as f:
                f.write("\n".join(lines))


# --------------------------------------------------------------- WebUntis --
def untis_login():
    """Sign in from the terminal: the school, the user, the password (or the key from the website)."""
    if not sys.stdin.isatty():
        die("learn untis login asks for your password: run it in a terminal, or use the window (Planner › Timetable)")
    words = input("your school (name, town): ").strip()
    if words.startswith("untis://"):  # the QR code's text
        U.login({"link": words})
        return
    found = U.schools(words)
    if not found:
        die("no such school on WebUntis")
    for i, s in enumerate(found[:20], 1):
        print(f"  {acc(str(i))}  {s['name']}  {dim(s['address'])}")
    n = input("which? [1] ").strip() or "1"
    if not n.isdigit() or not 1 <= int(n) <= len(found[:20]):
        die("a number from the list")
    d = {"server": found[int(n) - 1]["server"], "school": found[int(n) - 1]["school"], "user": input("user name: ").strip()}
    print(dim("School signs you in through Microsoft or similar? Press Enter at the password and use the key instead."))
    d["password"] = getpass.getpass("password (used once, not kept): ")
    if not d["password"]:
        print(dim("The key: the WebUntis website › your profile › Freigaben › Untis Mobile › Anzeigen"))
        d["key"] = getpass.getpass("key: ")
    try:
        U.login(d)
    except U.Refused as e:
        if e.code != -8519:
            raise
        U.login({**d, "code": input("code from your authenticator app: ").strip()})


def untis(args, flags=(), as_json=False):
    """learn untis [week [n]|sync|login|logout]"""
    import planner
    what = args[0] if args else ""
    try:
        if what == "schools":  # the window's form
            return print(json.dumps(U.schools(" ".join(args[1:])), ensure_ascii=False))
        if what == "login":
            U.login(json.load(sys.stdin)) if as_json else untis_login()
            U.sync()
            return print("{}" if as_json else "signed in. learn untis: your lessons and homework")
        if what == "logout":
            U.logout()
            return print("signed out; the key and what was fetched are gone")
        if what == "sync":
            if "--quiet" in flags and not os.path.exists(U.CRED):
                return  # the timer, and nobody signed in
            older = next((int(f.split("=")[1]) for f in flags if re.fullmatch(r"--older=\d+", f)), 0)
            new = U.sync(older)
            if "--notify" in flags and new and subprocess.run(["look", "on", "nudges"], capture_output=True).returncode == 0:
                from more import notify
                for title, body in new[:5] if len(new) <= 5 else new[:4] + [("WebUntis", f"and {len(new) - 4} more changes: Super+Ctrl+L, Planner")]:
                    notify(title, body)
            if "--quiet" not in flags:
                print("\n".join(f"{bold(t)}  {b}" for t, b in new) or "nothing new")
            return
    except U.Refused as e:
        die(str(e))
    if not os.path.exists(U.CRED):
        die("not signed in to WebUntis: learn untis login, or the window (Planner › Timetable)")
    un = U.cached()
    if un.get("error"):
        print(bad(un["error"]) + dim(f"  (this is from {dt.datetime.fromtimestamp(un['at']):%d.%m. %H:%M})" if un.get("at") else ""))
    if what == "week":
        mine = planner.subject_names(un)
        n = int(args[1]) if len(args) > 1 and args[1].lstrip("-").isdigit() else 0
        mon = dt.date.today() + dt.timedelta(days=7 * n - dt.date.today().weekday())
        days = [(mon + dt.timedelta(days=i)).isoformat() for i in range(7)]
        ps = U.join([p for p in un.get("periods") or [] if p["date"] in days])
        for d in dict.fromkeys(p["date"] for p in ps):
            print(bold(f"{dt.date.fromisoformat(d):%A %d.%m.}"))
            for p in (p for p in ps if p["date"] == d):
                untis_line({**p, "show": planner.nice_name(p, mine), "say": U.change_word(p) if p["state"] in ("cancelled", "changed") else p["note"]})
        if not ps:
            print("no lessons that week" if un.get("from", "") <= days[0] <= un.get("to", "") else "WebUntis does not show that week")
        return
    if what:
        die("learn untis [week [n]|sync|login|logout]")
    day = planner.school_day()
    print(bold(f"school {day['when']}") if day else "no school in the next weeks")
    for p in day["lessons"] if day else []:
        untis_line(p)
    homework_cmd([], True)
    for t in planner.school_tests(60):
        print(f"  {(bad if t['days'] <= 3 else acc)(t['date'])}  {t['title']}  {dim(t['note'])}")
    for m in un.get("messages") or []:
        print(f"\n{acc(m['title'] or 'message')}\n{wrap(m['text'])}")


def untis_line(p):
    off = p["state"] == "cancelled"
    print(f"  {dim(p['start'] + '–' + p['end'])}  {(dim if off else bold if p.get('now') else str)(p['show'])}  {dim(p['room'])}  "
          + (bad(p["say"]) if off else acc(p["say"]) if p["state"] else dim(p["say"])))


def homework_cmd(args, short=False):
    """learn homework [done|todo <n>]"""
    import planner
    if not os.path.exists(U.CRED):
        die("homework comes from WebUntis: learn untis login")
    hs = [h for h in planner.homework() if h["days"] >= -3]
    if args:
        if len(args) < 2 or args[0] not in ("done", "todo") or not args[1].isdigit() or not 1 <= int(args[1]) <= len(hs):
            die(f"learn homework done|todo <1-{len(hs)}>")
        h = hs[int(args[1]) - 1]
        planner.tick(h["id"], args[0] == "done")
        return print(f"{h['show']}: {args[0]}")
    print(bold("homework") if any(not h["done"] for h in hs) else dim("no homework"))
    for i, h in enumerate(hs, 1):
        if h["done"] and short:
            continue
        due = U.day_word(h["due"])
        print(f"  {ok('✓') if h['done'] else acc(str(i))}  {(bad if not h['done'] and h['days'] <= 1 else dim)(due)}  {h['show']}: {h['text']}  {dim(h['remark'])}")
