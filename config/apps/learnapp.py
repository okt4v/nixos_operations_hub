#!/usr/bin/env python3
"""learn-app: the study window (GTK 4), over the `learn` command (config/learn).

Tabs: Today (the plan; start, skip, reorder blocks), Review (cards: Space shows
the answer, 1-4 rates; explain cards are marked by Claude), Blurt (write what
you remember, or explain it simply, and Claude checks it), Topics (mastery per
topic, with the AI tools a click away), Stats (streak, XP, retention, the week,
the error log). It only runs `learn ...` and shows what comes back; what
needs a terminal (an editor, the tutor) opens in kitty. Escape closes it.
"""

import json
import os
import subprocess
import sys
import tempfile
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from hubgtk import button, clear, hbox, label, reload_css, tool, vbox  # noqa: E402

LEARN = tool("learn")
PAGE = sys.argv[1] if len(sys.argv) > 1 else "today"  # learn app <tab>


def learn_json(*args):
    p = subprocess.run([LEARN, "json", *args], capture_output=True, text=True)
    try:
        return json.loads(p.stdout)
    except ValueError:
        return None


def learn_async(args, done, stdin=None):
    """`learn ...` off the main loop; done(ok, stdout, stderr)."""
    flags = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
    if stdin is not None:
        flags |= Gio.SubprocessFlags.STDIN_PIPE
    proc = Gio.Subprocess.new([LEARN, *args], flags)

    def fin(p, res):
        _ok, out, err = p.communicate_utf8_finish(res)
        done(p.get_successful(), out or "", err or "")

    proc.communicate_utf8_async(stdin, None, fin)


def term(*args):
    """A learn command that needs a terminal (editor, tutor, drills)."""
    subprocess.Popen(["kitty", "--class", "hub.learn.term", LEARN, *args], start_new_session=True)


def scrolled(child, **kw):
    sc = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, **kw)
    sc.set_child(child)
    return sc


def text_view(**kw):
    tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, vexpand=True, **kw)
    for side in ("top", "bottom", "left", "right"):
        getattr(tv, f"set_{side}_margin")(8)
    return tv


def tv_text(tv):
    b = tv.get_buffer()
    return b.get_text(b.get_start_iter(), b.get_end_iter(), False)


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Learn", default_width=1000, default_height=740)
        self.card = None
        self.where = ""
        self.t0 = 0
        self.topics = {}

        outer = vbox(8)
        outer.add_css_class("main")
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(12)
        self.set_child(outer)

        top = hbox(10)
        top.append(label("LEARN", "head"))
        self.head = label("", "dim", hexpand=True)
        top.append(self.head)
        self.stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        top.append(Gtk.StackSwitcher(stack=self.stack))
        outer.append(top)
        outer.append(self.stack)
        self.status = label("", "status")
        outer.append(self.status)

        self.stack.add_titled(self.page_today(), "today", "Today")
        self.stack.add_titled(self.page_review(), "review", "Review")
        self.stack.add_titled(self.page_blurt(), "blurt", "Blurt")
        self.stack.add_titled(self.page_topics(), "topics", "Topics")
        self.stack.add_titled(self.page_stats(), "stats", "Stats")
        self.stack.connect("notify::visible-child-name", lambda *_: self.on_page())

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        self.load_today()
        if PAGE in ("review", "blurt", "topics", "stats"):
            self.stack.set_visible_child_name(PAGE)
        GLib.timeout_add_seconds(120, lambda: (self.on_page(), True)[1])

    def say(self, msg):
        self.status.set_text(msg)

    def on_page(self):
        name = self.stack.get_visible_child_name()
        {"today": self.load_today, "review": self.next_card, "topics": self.load_topics, "stats": self.load_stats,
         "blurt": self.load_pickers}.get(name, lambda: None)()

    # ------------------------------------------------------------ today --
    def page_today(self):
        box = vbox(8)
        self.tests = vbox(2)
        box.append(self.tests)
        self.plan = vbox(4)
        box.append(scrolled(self.plan))
        bar = hbox(6)
        bar.append(button("start next block", lambda: self.start(None), "a focus block with its activity: reviews here, the rest in a terminal", "go"))
        bar.append(button("plan again", lambda: self.run_then(["plan", "redo"], self.load_today), "make today's plan anew (done blocks stay)"))
        bar.append(button("settings", lambda: term("conf"), "learn.conf: daily goal, block length, new cards a day, Matura date, server"))
        bar.append(button("mental maths", lambda: term("drill", "math"), "120 seconds of arithmetic, like zetamac"))
        bar.append(button("interview question", lambda: term("drill", "prob"), "a probability question as in quant interviews, marked by Claude"))
        box.append(bar)
        return box

    def load_today(self):
        d = learn_json("today")
        if not d:
            return self.say("learn did not answer (learn json today)")
        md = f" · Matura in {d['matura']} days" if d.get("matura") is not None else ""
        self.head.set_text(f"{d['due']} due, {d['new']} new · streak {d['streak']}{' ✓' if d['done'] else ''} · level {d['level']} ({d['xp']} xp){md}")
        clear(self.tests)
        for t in d.get("tests", []):
            self.tests.append(label(f"● {t['title']}  {t['date']} (in {t['days']} days)", "down" if t["days"] <= 3 else "warn"))
        clear(self.plan)
        for b in d["plan"]:
            row = hbox(8)
            st = b["state"]
            cls = "dim" if st != "todo" else ""
            row.append(label("✓" if st == "done" else "–" if st == "skipped" else str(b["n"]), "up" if st == "done" else "acc b"))
            row.append(label(f"{b['min']}m", "dim"))
            row.append(label(b["kind"], "acc" if st == "todo" else "dim"))
            where = f"{b['subject']}/{b['topic']}" if b["topic"] else (b["subject"] or "all subjects")
            row.append(label(where, cls))
            row.append(label(b["why"], "dim", hexpand=True))
            if st == "todo":
                n = str(b["n"])
                row.append(button("start", lambda n=n: self.start(n), "start this block (focus + its activity)"))
                row.append(button("skip", lambda n=n: self.run_then(["plan", "skip", n], self.load_today), "not today"))
                row.append(button("done", lambda n=n: self.run_then(["plan", "done", n], self.load_today), "mark it done"))
            row.append(button("↑", lambda n=str(b["n"]): self.run_then(["plan", "up", n], self.load_today), "earlier"))
            self.plan.append(row)

    def start(self, n):
        d = learn_json("today") or {"plan": []}
        b = next((x for x in d["plan"] if (str(x["n"]) == n if n else x["state"] == "todo")), None)
        if not b:
            return self.say("all done for today")
        if b["kind"] == "review":
            subprocess.Popen(["focus", str(b["min"]), "cards"], start_new_session=True)
            subprocess.run([LEARN, "plan", "done", str(b["n"])], capture_output=True)
            self.where = ""
            self.stack.set_visible_child_name("review")
        else:
            term("go", str(b["n"]))
            GLib.timeout_add_seconds(3, lambda: self.load_today() and False)

    def run_then(self, args, then):
        p = subprocess.run([LEARN, *args], capture_output=True, text=True)
        if p.returncode != 0:
            self.say((p.stderr or p.stdout).strip()[:200])
        then()

    # ----------------------------------------------------------- review --
    def page_review(self):
        box = vbox(10)
        top = hbox(8)
        self.rv_where = Gtk.DropDown.new_from_strings(["all subjects"])
        self.rv_where.connect("notify::selected", self.on_where)
        top.append(self.rv_where)
        self.rv_left = label("", "dim", hexpand=True)
        top.append(self.rv_left)
        top.append(button("edit card", self.edit_card, "open the card's file at its line (e)"))
        box.append(top)
        self.rv_crumb = label("", "dim")
        box.append(self.rv_crumb)
        self.rv_front = label("", "b", wrap=True)
        self.rv_front.set_selectable(True)
        box.append(self.rv_front)
        self.rv_say = text_view()
        self.rv_say.set_size_request(-1, 120)
        self.rv_say_box = vbox(4)
        self.rv_say_box.append(label("explain it in your words, then let Claude mark it (Ctrl+Enter)", "dim"))
        self.rv_say_box.append(self.rv_say)
        self.rv_say_box.append(button("mark it", self.mark_answer, "Claude compares your answer with the model answer and suggests a rating"))
        box.append(self.rv_say_box)
        self.rv_feedback = label("", "acc", wrap=True)
        box.append(self.rv_feedback)
        self.rv_back = label("", wrap=True)
        self.rv_back.set_selectable(True)
        box.append(self.rv_back)
        box.append(Gtk.Box(vexpand=True))
        self.rv_buttons = hbox(8, homogeneous=True)
        box.append(self.rv_buttons)
        return box

    def load_pickers(self):
        t = learn_json("topics") or {}
        self.topics = t
        if hasattr(self, "bl_subject"):
            subs = list(t)
            if self.bl_subject.get_model().get_n_items() != len(subs):
                self.bl_subject.set_model(Gtk.StringList.new(subs))
                self.fill_topic_picker()

    def on_where(self, dd, _p):
        i = dd.get_selected()
        items = dd.get_model()
        self.where = "" if i == 0 else items.get_string(i).split(" ")[0]
        self.next_card()

    def next_card(self):
        t = learn_json("topics") or {}
        self.topics = t
        subs = ["all subjects"] + list(t)
        if self.rv_where.get_model().get_n_items() != len(subs):
            self.rv_where.set_model(Gtk.StringList.new(subs))
        d = learn_json("next", self.where) or {}
        self.card = d.get("card")
        self.rv_feedback.set_text("")
        self.rv_back.set_text("")
        self.rv_say.get_buffer().set_text("")
        clear(self.rv_buttons)
        if not self.card:
            self.rv_left.set_text("")
            self.rv_crumb.set_text("")
            self.rv_front.set_text("Nothing due right now ✓")
            self.rv_say_box.set_visible(False)
            return
        c = self.card
        self.rv_left.set_text(f"{d['due']} due, {d['new']} new")
        self.rv_crumb.set_text(f"{c['subject']} › {c['topic']}" + (f" › {c['section']}" if c["section"] else ""))
        self.rv_front.set_markup(f"<span size='x-large'>{GLib.markup_escape_text(c.get('pfront') or c['front'])}</span>")
        self.rv_say_box.set_visible(c["kind"] == "explain")
        self.rv_buttons.append(button("show answer  (Space)", self.reveal, None, "go"))
        self.t0 = time.time()
        self.suggested = None

    def reveal(self):
        if not self.card:
            return
        self.rv_back.set_text(self.card.get("pback") or self.card["back"])
        clear(self.rv_buttons)
        for g, name, tip in ((1, "again", "forgot it: it comes back in a few minutes"), (2, "hard", "got it, with effort"),
                             (3, "good", "got it"), (4, "easy", "too easy: a longer pause")):
            cls = "go" if self.suggested == g else None
            self.rv_buttons.append(button(f"{name}  ({g})", lambda g=g: self.rate(g), tip, cls))

    def rate(self, g):
        if not self.card:
            return
        subprocess.run([LEARN, "rate", self.card["id"], str(g), str(round(time.time() - self.t0))])
        self.next_card()

    def mark_answer(self):
        ans = tv_text(self.rv_say).strip()
        if not ans or not self.card:
            return self.reveal()
        self.say("Claude is marking…")
        cid = self.card["id"]

        def done(ok, out, err):
            if not self.card or self.card["id"] != cid:
                return
            try:
                r = json.loads(out)
            except ValueError:
                return self.say("marking failed: " + err.strip()[:200])
            self.suggested = r.get("rating")
            self.rv_feedback.set_text(f"{r.get('score', '?')}/100 — {r.get('feedback', '')}")
            self.say("Enter takes Claude's rating, or pick another")
            self.reveal()

        learn_async(["json", "grade", cid], done, stdin=ans)

    def edit_card(self):
        if self.card:
            path = self.card.get("file")
            if path:
                subprocess.Popen(["kitty", "--class", "hub.learn.term", os.environ.get("EDITOR", "nvim"),
                                  f"+{self.card.get('line', 1)}", path], start_new_session=True)

    def on_key(self, _c, kv, _code, state):
        if kv == Gdk.KEY_Escape:  # closes, except while writing (a blurt is not thrown away by a stray key)
            for tv in (self.bl_text, self.rv_say):
                if tv.has_focus() and tv_text(tv).strip():
                    self.say("Escape again outside the text closes the window")
                    self.set_focus(None)
                    return True
            self.close()
            return True
        if self.stack.get_visible_child_name() != "review" or not self.card:
            return False
        if self.rv_say.has_focus():
            if kv == Gdk.KEY_Return and state & Gdk.ModifierType.CONTROL_MASK:
                self.mark_answer()
                return True
            return False
        revealed = bool(self.rv_back.get_text())
        if kv == Gdk.KEY_space and not revealed:
            self.reveal()
            return True
        if revealed and kv in (Gdk.KEY_1, Gdk.KEY_2, Gdk.KEY_3, Gdk.KEY_4):
            self.rate(kv - Gdk.KEY_0)
            return True
        if revealed and kv == Gdk.KEY_Return and self.suggested:
            self.rate(self.suggested)
            return True
        if kv == Gdk.KEY_e:
            self.edit_card()
            return True
        return False

    # ------------------------------------------------------------ blurt --
    def page_blurt(self):
        box = vbox(8)
        top = hbox(8)
        self.bl_mode = Gtk.DropDown.new_from_strings(["blurt: everything I remember", "Feynman: explain it simply"])
        top.append(self.bl_mode)
        self.bl_subject = Gtk.DropDown.new_from_strings(["…"])
        self.bl_subject.connect("notify::selected", lambda *_: self.fill_topic_picker())
        top.append(self.bl_subject)
        self.bl_topic = Gtk.DropDown.new_from_strings(["…"])
        self.bl_topic.set_hexpand(True)
        top.append(self.bl_topic)
        self.bl_time = label("", "dim")
        top.append(self.bl_time)
        box.append(top)
        box.append(label("Write without looking anything up. Claude compares it with your notes, finds what is missing or wrong, "
                         "logs the mistakes and adds cards for the gaps.", "dim", wrap=True))
        self.bl_text = text_view()
        self.bl_text.get_buffer().connect("changed", self.blurt_tick)
        box.append(scrolled(self.bl_text))
        bar = hbox(8)
        bar.append(button("check it", self.check_blurt, "send it to Claude (gaps become cards)", "go"))
        bar.append(button("clear", lambda: self.bl_text.get_buffer().set_text(""), None))
        box.append(bar)
        self.bl_result = vbox(3)
        box.append(scrolled(self.bl_result, min_content_height=180))
        self.bl_started = None
        return box

    def blurt_tick(self, *_):
        if self.bl_started is None and tv_text(self.bl_text):
            self.bl_started = time.time()

            def tick():
                if self.bl_started is None:
                    return False
                m, s = divmod(int(time.time() - self.bl_started), 60)
                self.bl_time.set_text(f"{m}:{s:02d}")
                return True

            GLib.timeout_add_seconds(1, tick)

    def fill_topic_picker(self):
        subs = list(self.topics)
        i = self.bl_subject.get_selected()
        if not subs or i >= len(subs):
            return
        names = [r["slug"] for r in self.topics[subs[i]]] or ["(no topics: learn edit " + subs[i] + ")"]
        self.bl_topic.set_model(Gtk.StringList.new(names))

    def picked(self):
        subs = list(self.topics)
        si, ti = self.bl_subject.get_selected(), self.bl_topic.get_selected()
        if si >= len(subs):
            return None
        rows = self.topics[subs[si]]
        return f"{subs[si]}/{rows[ti]['slug']}" if ti < len(rows) else None

    def check_blurt(self):
        where = self.picked()
        text = tv_text(self.bl_text).strip()
        if not where:
            return self.say("pick a topic")
        if len(text) < 20:
            return self.say("write a bit more first")
        kind = "feynman" if self.bl_mode.get_selected() == 1 else "blurt"
        f = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        f.write(text)
        f.close()
        self.say("Claude is reading it…")
        self.bl_started = None

        def done(ok, out, err):
            os.unlink(f.name)
            clear(self.bl_result)
            try:
                r = json.loads(out)
            except ValueError:
                return self.say("the check failed: " + (err or out).strip()[:300])
            self.say(f"saved: {r.get('file', '')}")
            self.bl_result.append(label(f"{r.get('score')}/100", "acc b"))
            self.bl_result.append(label(r.get("feedback", ""), wrap=True))
            for x in r.get("right") or []:
                self.bl_result.append(label("✓ " + x, "up", wrap=True))
            for x in r.get("missing") or []:
                self.bl_result.append(label("+ " + x, "warn", wrap=True))
            for w in r.get("wrong") or []:
                self.bl_result.append(label(f"✗ {w.get('said')}  →  {w.get('correct')}", "down", wrap=True))
            if r.get("cards"):
                self.bl_result.append(label(f"{len(r['cards'])} cards added for the gaps", "dim"))

        learn_async([kind, where, f"--text-file={f.name}", "--json", "--yes"], done)

    # ----------------------------------------------------------- topics --
    def page_topics(self):
        box = vbox(6)
        bar = hbox(6)
        bar.append(label("mastery per topic: cards you would remember today, and your last blurt, sheet and Feynman scores; "
                         "M = Matura pool", "dim", hexpand=True, wrap=True))
        bar.append(button("make cards from a file", self.cards_from_file, "a PDF, notes or a photo of handwriting become cards (Claude)"))
        box.append(bar)
        self.tp_list = vbox(2)
        box.append(scrolled(self.tp_list))
        return box

    def load_topics(self):
        self.topics = learn_json("topics") or {}
        clear(self.tp_list)
        for s, rows in self.topics.items():
            self.tp_list.append(label(s.upper(), "head"))
            for r in rows:
                row = hbox(6)
                row.append(label("M" if r["matura"] else " ", "acc"))
                lb = Gtk.LevelBar(min_value=0, max_value=100, value=r["m"] or 0, valign=Gtk.Align.CENTER)
                lb.set_size_request(90, 8)
                row.append(lb)
                row.append(label("–" if r["m"] is None else f"{r['m']}%", "dim" if r["m"] is None else "down" if r["m"] < 50 else "warn" if r["m"] < 80 else "up"))
                row.append(label(r["slug"], hexpand=True))
                row.append(label(f"{r['cards'] or 0} cards" + (f", {r['due']} due" if r["due"] else ""), "dim"))
                w = f"{s}/{r['slug']}"
                row.append(button("cards", lambda w=w: (setattr(self, "where", w), self.stack.set_visible_child_name("review")), "review this topic's cards"))
                row.append(button("blurt", lambda w=w: self.goto_blurt(w), "write what you remember"))
                row.append(button("sheet", lambda w=w: self.bg(["sheet", w], "Claude is writing the sheet (it opens as a PDF)…"), "a practice sheet, solutions at the end"))
                row.append(button("tutor", lambda w=w: term("tutor", w), "a Socratic session in a terminal"))
                row.append(button("find", lambda w=w: self.bg(["find", w], "Claude is searching…"), "good resources from the web -> resources.md"))
                row.append(button("edit", lambda w=w: term("edit", w), "the topic file: notes and cards"))
                self.tp_list.append(row)

    def goto_blurt(self, where):
        s, t = where.split("/", 1)
        subs = list(self.topics)
        self.stack.set_visible_child_name("blurt")
        if s in subs:
            self.bl_subject.set_selected(subs.index(s))
            self.fill_topic_picker()
            slugs = [r["slug"] for r in self.topics[s]]
            if t in slugs:
                self.bl_topic.set_selected(slugs.index(t))

    def bg(self, args, msg):
        self.say(msg)
        learn_async(args, lambda ok, out, err: self.say((out if ok else err).strip().splitlines()[-1] if (out or err).strip() else "done"))

    def cards_from_file(self):
        dlg = Gtk.FileDialog(title="cards from…")

        def picked(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            where = self.picked() or ""
            if not where:
                return self.say("pick a subject and topic on the Blurt tab first (the cards go there)")
            self.bg(["cards", f.get_path(), where], f"Claude is making cards for {where}…")

        dlg.open(self, None, picked)

    # ------------------------------------------------------------ stats --
    def page_stats(self):
        box = vbox(8)
        self.st_box = vbox(6)
        box.append(self.st_box)
        box.append(label("ERROR LOG", "head"))
        add = hbox(6)
        self.err_entry = Gtk.Entry(placeholder_text="what went wrong (e.g. forgot the minus in the quotient rule)", hexpand=True)
        add.append(self.err_entry)
        self.err_why = Gtk.DropDown.new_from_strings(["concept", "memory", "careless", "method", "time"])
        add.append(self.err_why)
        add.append(button("log it", self.add_error, "into the error log; the weekly review shows it"))
        box.append(add)
        self.err_list = vbox(2)
        box.append(scrolled(self.err_list))
        return box

    def add_error(self):
        what = self.err_entry.get_text().strip()
        if what:
            why = ["concept", "memory", "careless", "method", "time"][self.err_why.get_selected()]
            subprocess.run([LEARN, "err", what, why], capture_output=True)
            self.err_entry.set_text("")
            self.load_stats()

    def load_stats(self):
        d = learn_json("stats") or {}
        clear(self.st_box)
        if not d:
            return
        lv = hbox(8)
        lv.append(label(f"level {d['level']}", "acc b"))
        bar = Gtk.LevelBar(min_value=d["this"], max_value=max(d["next"], d["this"] + 1), value=d["xp"], hexpand=True, valign=Gtk.Align.CENTER)
        lv.append(bar)
        lv.append(label(f"{d['xp']} / {d['next']} xp", "dim"))
        self.st_box.append(lv)
        self.st_box.append(label(f"streak {d['streak']} days (best {d['best']})" + (" · today done ✓" if d["today"] else " · not yet today"),
                                 "up" if d["today"] else "warn"))
        ret = f"{d['retention']}% remembered (of {d['checked']} checks, 30 days)" if d["retention"] is not None else "retention: not enough reviews yet"
        self.st_box.append(label(f"{d['learned']} cards learned, {d['mature']} mature · {ret}"))
        days = ["today"] + [(GLib.DateTime.new_now_local().add_days(i)).format("%a") for i in range(1, 7)]
        self.st_box.append(label("ahead  " + "   ".join(f"{a} {n}" for a, n in zip(days, d["forecast"])), "mono"))
        if d.get("week"):
            self.st_box.append(label("this week  " + "   ".join(f"{k} {v // 60}h{v % 60:02d}" for k, v in sorted(d["week"].items(), key=lambda kv: -kv[1])), "mono"))
        heat = " ▁▂▃▄▅▆▇█"
        self.st_box.append(label("12 weeks  " + "".join(heat[min(8, (n + 9) // 10)] if n else "·" for n in d["heat"]), "mono acc"))
        if d.get("matura") is not None:
            self.st_box.append(label(f"Matura in {d['matura']} days", "dim"))
        clear(self.err_list)
        for e in learn_json("errors", "30") or []:
            when = GLib.DateTime.new_from_unix_local(int(e["t"])).format("%a %d.%m")
            where = f"{e.get('subject', '')}/{e.get('topic', '')}".strip("/")
            row = hbox(8)
            row.append(label(when, "dim"))
            row.append(label(e.get("why") or "?", "acc"))
            row.append(label(e["what"], wrap=True, hexpand=True))
            row.append(label(where, "dim"))
            self.err_list.append(row)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.learn", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            reload_css()
            win = Window(self)
        win.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv[:1]))
