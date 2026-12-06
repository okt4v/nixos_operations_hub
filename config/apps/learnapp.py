#!/usr/bin/env python3
"""learn-app: the study window (GTK 4), over the `learn` command (config/learn).

Tabs: Today (the plan; start, skip, reorder blocks; drills, the coach), Review
(cards: Space shows the answer, or j/k/l first say how sure you are; 1-4 rates;
explain cards are marked by Claude, typed cards checked, image cards drawn),
Blurt (blurt, Feynman, or an essay marked by the Matura criteria), Images
(draw boxes over a diagram's labels: image cards), Topics (mastery per topic,
the AI tools a click away), Stats (streak, XP, retention, calibration, drills,
leeches, the error log). It only runs `learn ...` and shows what comes back; what
needs a terminal (an editor, the tutor) opens in kitty. Escape closes it.
"""

import json
import warnings
import os
import subprocess
import sys
import tempfile
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

from hubgtk import button, clear, hbox, label, reload_css, tool, vbox  # noqa: E402

LEARN = tool("learn")
warnings.filterwarnings("ignore", category=DeprecationWarning)  # Gdk.cairo_set_source_pixbuf: still the way to paint a pixbuf
PAGE = sys.argv[1] if len(sys.argv) > 1 else "today"  # learn app <tab>
OCC_NEXT = os.path.expanduser("~/.cache/learn/occlude-next.json")  # learn occlude <image> hands it over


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


def set_strings(dd, items):
    """A dropdown's choices, replaced only when they changed (keeps the selection otherwise)."""
    if getattr(dd, "_items", None) != items:
        dd._items = list(items)
        dd.set_model(Gtk.StringList.new(items))
        return True
    return False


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
        top.append(label("LEARN", "head", hexpand=True))
        self.stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        top.append(Gtk.StackSwitcher(stack=self.stack))
        outer.append(top)
        self.head = label("", "dim", wrap=True)
        outer.append(self.head)
        outer.append(self.stack)
        self.status = label("", "status")
        outer.append(self.status)

        self.stack.add_titled(self.page_today(), "today", "Today")
        self.stack.add_titled(self.page_review(), "review", "Review")
        self.stack.add_titled(self.page_blurt(), "blurt", "Blurt")
        self.stack.add_titled(self.page_images(), "images", "Images")
        self.stack.add_titled(self.page_topics(), "topics", "Topics")
        self.stack.add_titled(self.page_stats(), "stats", "Stats")
        self.stack.connect("notify::visible-child-name", lambda *_: self.on_page())

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        self.load_today()
        if PAGE in ("review", "blurt", "images", "topics", "stats"):
            self.stack.set_visible_child_name(PAGE)
        GLib.timeout_add_seconds(120, lambda: (self.on_page(), True)[1])

    def say(self, msg):
        self.status.set_text(msg)

    def on_page(self):
        name = self.stack.get_visible_child_name()
        {"today": self.load_today, "review": self.next_card, "topics": self.load_topics, "stats": self.load_stats,
         "blurt": self.load_pickers, "images": self.load_images}.get(name, lambda: None)()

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
        menu = Gtk.MenuButton(label="practice", tooltip_text="drills: mental maths, market making, interview questions, conjugation, today's market move")
        pop = Gtk.Popover()
        pv = vbox(4)
        for text, args, tip in (("mental maths (120 s)", ("drill", "math"), "like zetamac"),
                                ("decimals", ("drill", "math", "decimals"), None), ("fractions", ("drill", "math", "fractions"), "answer as 7/12"),
                                ("percent", ("drill", "math", "percent"), None),
                                ("80 in 8", ("drill", "math", "80in8"), "80 mixed questions in 8 minutes, like trading firms' tests"),
                                ("market making", ("drill", "mm"), "quote on the sum of hidden cards; an informed trader hits bad quotes"),
                                ("probability question", ("drill", "prob"), "quant interview style, marked by Claude"),
                                ("expected value", ("drill", "ev"), None), ("brainteaser", ("drill", "brain"), None),
                                ("Fermi estimate", ("drill", "fermi"), None),
                                ("French conjugation", ("drill", "conj", "fr"), "forms to type"),
                                ("Latin forms", ("drill", "conj", "la"), None),
                                ("today's market move", ("move",), "explain the watchlist's biggest move; Claude checks the news"),
                                ("Blind 75 (coding)", ("dsa",), "what is solved, what is next")):
            b = button(text, lambda a=args: (pop.popdown(), term(*a)), tip)
            b.set_halign(Gtk.Align.FILL)
            pv.append(b)
        pop.set_child(pv)
        menu.set_popover(pop)
        bar.append(menu)
        bar.append(button("coach", lambda: term("coach"), "two weeks of your logs: patterns, next week's changes, new settings (Claude)"))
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
        top.append(button("say", self.say_card, "read the card aloud (languages; learn voices for natural voices)"))
        top.append(button("edit card", self.edit_card, "open the card's file at its line (e)"))
        box.append(top)
        self.rv_crumb = label("", "dim")
        box.append(self.rv_crumb)
        self.rv_front = label("", "b", wrap=True)
        self.rv_front.set_selectable(True)
        box.append(self.rv_front)
        self.rv_img = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN, vexpand=True, visible=False)
        box.append(self.rv_img)
        self.rv_typed = Gtk.Entry(placeholder_text="type the answer, Enter", visible=False)
        self.rv_typed.connect("activate", lambda *_: self.check_typed())
        box.append(self.rv_typed)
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
            if set_strings(self.bl_subject, list(t)):
                self.fill_topic_picker()

    def on_where(self, dd, _p):
        i = dd.get_selected()
        items = dd.get_model()
        self.where = "" if i == 0 else items.get_string(i).split(" ")[0]
        self.next_card()

    def next_card(self):
        t = learn_json("topics") or {}
        self.topics = t
        set_strings(self.rv_where, ["all subjects"] + list(t))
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
        front = "What is under the orange box?" if c["kind"] == "image" else (c.get("pfront") or c["front"])
        self.rv_front.set_markup(f"<span size='x-large'>{GLib.markup_escape_text(front)}</span>")
        self.rv_say_box.set_visible(c["kind"] == "explain")
        self.rv_img.set_visible(c["kind"] == "image")
        if c["kind"] == "image":
            m = learn_json("masked", c["id"]) or {}
            if m.get("png"):
                self.rv_img.set_filename(m["png"])
        self.rv_typed.set_visible(c["kind"] == "typed")
        self.rv_typed.set_text("")
        self.conf = None
        self.suggested = None
        if c["kind"] == "typed":
            self.rv_buttons.append(button("check  (Enter)", self.check_typed, None, "go"))
            self.rv_typed.grab_focus()
        else:
            for n, (name, tip) in enumerate((("unsure (j)", "say how sure you are first: the stats show if you are over- or underconfident"),
                                             ("fairly (k)", None), ("sure (l)", None)), 1):
                self.rv_buttons.append(button(name, lambda n=n: self.reveal(n), tip))
            self.rv_buttons.append(button("show answer  (Space)", self.reveal, None, "go"))
        self.t0 = time.time()

    def check_typed(self):
        if not self.card or self.card["kind"] != "typed":
            return
        ans = " ".join(self.rv_typed.get_text().split())
        right = self.card["back"]
        opts = [o.strip() for o in right.replace(";", "/").split("/") if o.strip()] or [right]

        def fold(x):
            import unicodedata
            return "".join(ch for ch in unicodedata.normalize("NFD", x) if unicodedata.category(ch) != "Mn").casefold().replace(" ", "")

        self.suggested = 3 if ans in opts else 2 if any(fold(ans) == fold(o) for o in opts) else 1
        self.rv_feedback.set_text({3: "right", 2: "almost: accents or case", 1: f"not quite (you: {ans or '–'})"}[self.suggested])
        self.reveal()

    def say_card(self):
        if self.card and self.card["kind"] != "image":
            text = self.card["back"] if self.rv_back.get_text() else self.card["front"]
            subprocess.Popen([LEARN, "say", self.card["subject"], text], start_new_session=True)

    def reveal(self, conf=None):
        if not self.card:
            return
        if conf:
            self.conf = conf
        if self.card["kind"] == "image":
            self.rv_img.set_filename(self.card["img"])
        self.rv_back.set_text(self.card.get("pback") or self.card["back"])
        clear(self.rv_buttons)
        if self.conf:
            self.rv_buttons.append(label(["", "unsure", "fairly sure", "sure"][self.conf], "dim"))
        for g, name, tip in ((1, "again", "forgot it: it comes back in a few minutes"), (2, "hard", "got it, with effort"),
                             (3, "good", "got it"), (4, "easy", "too easy: a longer pause")):
            cls = "go" if self.suggested == g else None
            self.rv_buttons.append(button(f"{name}  ({g})", lambda g=g: self.rate(g), tip, cls))

    def rate(self, g):
        if not self.card:
            return
        subprocess.run([LEARN, "rate", self.card["id"], str(g), str(round(time.time() - self.t0)), str(self.conf or "")])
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
        if self.rv_typed.has_focus():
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
        if not revealed and kv in (Gdk.KEY_j, Gdk.KEY_k, Gdk.KEY_l):
            self.reveal({Gdk.KEY_j: 1, Gdk.KEY_k: 2, Gdk.KEY_l: 3}[kv])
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
        self.bl_mode = Gtk.DropDown.new_from_strings(["blurt: everything I remember", "Feynman: explain it simply",
                                                      "essay: mark it like the Matura (deutsch, englisch, franzoesisch)"])
        self.bl_task = Gtk.Entry(placeholder_text="essay: the task (text type, topic, word count)", hexpand=True)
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
                         "logs the mistakes and adds cards for the gaps. An essay is marked by the Matura criteria, with a revised version.", "dim", wrap=True))
        box.append(self.bl_task)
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
        kind = ["blurt", "feynman", "essay"][self.bl_mode.get_selected()]
        if kind == "essay":
            where = where.split("/")[0]
            if where not in ("deutsch", "englisch", "franzoesisch"):
                return self.say("essays: pick deutsch, englisch or franzoesisch")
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
            if kind == "essay":
                self.bl_result.append(label(f"Note {r.get('grade')} ({r.get('score')}/100)", "acc b"))
                for c in r.get("criteria") or []:
                    self.bl_result.append(label(f"{c.get('name')}: {c.get('level')} — {c.get('comment')}", wrap=True))
                for e in (r.get("errors") or [])[:20]:
                    self.bl_result.append(label(f"✗ {e.get('wrong')}  →  {e.get('right')}   ({e.get('why')})", "down", wrap=True))
                for t in r.get("tips") or []:
                    self.bl_result.append(label("▸ " + t, "warn", wrap=True))
                self.bl_result.append(label("the revised text is in the file above", "dim"))
                return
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

        args = [kind, where, f"--text-file={f.name}", "--json", "--yes"]
        if kind == "essay" and self.bl_task.get_text().strip():
            args.append(f"--task={self.bl_task.get_text().strip()}")
        learn_async(args, done)

    # ----------------------------------------------------------- images --
    def page_images(self):
        box = vbox(8)
        top = hbox(8)
        top.append(button("open an image…", self.pick_image, "a diagram, a map, a labelled figure (copied into the subject's images/)"))
        self.im_subject = Gtk.DropDown.new_from_strings(["…"])
        self.im_subject.connect("notify::selected", lambda *_: self.fill_im_topics())
        top.append(self.im_subject)
        self.im_topic = Gtk.DropDown.new_from_strings(["…"])
        self.im_topic.set_hexpand(True)
        top.append(self.im_topic)
        box.append(top)
        box.append(label("Drag a box over each label, type what it is, Enter. Each box becomes a card: in review the boxes are covered "
                         "and you name the orange one.", "dim", wrap=True))
        self.im_area = Gtk.DrawingArea(vexpand=True, hexpand=True)
        self.im_area.set_draw_func(self.draw_image)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.drag_begin)
        drag.connect("drag-update", self.drag_update)
        drag.connect("drag-end", self.drag_end)
        self.im_area.add_controller(drag)
        box.append(self.im_area)
        row = hbox(8)
        self.im_label = Gtk.Entry(placeholder_text="what is in the box you just drew (Enter)", hexpand=True)
        self.im_label.connect("activate", lambda *_: self.label_box())
        row.append(self.im_label)
        row.append(button("undo box", self.undo_box))
        row.append(button("save as cards", self.save_boxes, "write the boxes into the topic file", "go"))
        box.append(row)
        self.im_path, self.im_pix, self.im_boxes, self.im_drag, self.im_pending = None, None, [], None, None
        return box

    def load_images(self):
        self.topics = self.topics or learn_json("topics") or {}
        subs = list(self.topics)
        if set_strings(self.im_subject, subs):
            self.fill_im_topics()
        try:
            with open(OCC_NEXT) as f:
                nxt = json.load(f)
            os.unlink(OCC_NEXT)
            self.open_image(nxt["img"])
            s, t = nxt["where"].split("/", 1)
            if s in subs:
                self.im_subject.set_selected(subs.index(s))
                self.fill_im_topics()
                slugs = [r["slug"] for r in self.topics[s]]
                if t in slugs:
                    self.im_topic.set_selected(slugs.index(t))
        except (OSError, ValueError, KeyError):
            pass

    def fill_im_topics(self):
        subs = list(self.topics)
        i = self.im_subject.get_selected()
        if subs and i < len(subs):
            self.im_topic.set_model(Gtk.StringList.new([r["slug"] for r in self.topics[subs[i]]] or ["(no topics)"]))

    def pick_image(self):
        dlg = Gtk.FileDialog(title="an image for image cards")

        def picked(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            self.open_image(f.get_path())

        dlg.open(self, None, picked)

    def open_image(self, path):
        try:
            self.im_pix = GdkPixbuf.Pixbuf.new_from_file(path)
        except GLib.Error as e:
            return self.say(f"cannot open it: {e.message}")
        self.im_path, self.im_boxes, self.im_pending = path, [], None
        self.im_area.queue_draw()
        self.say(os.path.basename(path) + ": drag boxes over the labels")

    def im_geom(self):
        """Where the image sits in the area: (x0, y0, scale)."""
        w, h = self.im_area.get_width(), self.im_area.get_height()
        pw, ph = self.im_pix.get_width(), self.im_pix.get_height()
        sc = min(w / pw, h / ph)
        return (w - pw * sc) / 2, (h - ph * sc) / 2, sc

    def draw_image(self, _area, cr, _w, _h):
        if not self.im_pix:
            return
        x0, y0, sc = self.im_geom()
        cr.save()
        cr.translate(x0, y0)
        cr.scale(sc, sc)
        Gdk.cairo_set_source_pixbuf(cr, self.im_pix, 0, 0)
        cr.paint()
        cr.restore()
        pw, ph = self.im_pix.get_width() * sc, self.im_pix.get_height() * sc
        for b in self.im_boxes + ([self.im_pending] if self.im_pending else []):
            cr.set_source_rgba(0.94, 0.63, 0.13, 0.55 if b.get("label") else 0.3)
            cr.rectangle(x0 + b["x"] * pw, y0 + b["y"] * ph, b["w"] * pw, b["h"] * ph)
            cr.fill_preserve()
            cr.set_source_rgb(0.94, 0.63, 0.13)
            cr.set_line_width(2)
            cr.stroke()
            if b.get("label"):
                cr.set_source_rgb(0, 0, 0)
                cr.move_to(x0 + b["x"] * pw + 3, y0 + b["y"] * ph + 14)
                cr.show_text(b["label"])

    def to_rel(self, x, y):
        x0, y0, sc = self.im_geom()
        return (min(max((x - x0) / (self.im_pix.get_width() * sc), 0), 1), min(max((y - y0) / (self.im_pix.get_height() * sc), 0), 1))

    def drag_begin(self, _g, x, y):
        if self.im_pix:
            self.im_drag = self.to_rel(x, y)

    def drag_update(self, g, dx, dy):
        if not self.im_drag:
            return
        ok_, sx, sy = g.get_start_point()
        a, b = self.im_drag, self.to_rel(sx + dx, sy + dy)
        self.im_pending = {"x": min(a[0], b[0]), "y": min(a[1], b[1]), "w": abs(b[0] - a[0]), "h": abs(b[1] - a[1])}
        self.im_area.queue_draw()

    def drag_end(self, _g, _dx, _dy):
        self.im_drag = None
        if self.im_pending and self.im_pending["w"] > 0.01 and self.im_pending["h"] > 0.01:
            self.im_label.grab_focus()
        else:
            self.im_pending = None

    def label_box(self):
        text = self.im_label.get_text().strip()
        if self.im_pending and text:
            self.im_boxes.append(dict(self.im_pending, label=text))
            self.im_pending = None
            self.im_label.set_text("")
            self.im_area.queue_draw()
            self.say(f"{len(self.im_boxes)} box(es); drag the next, or save")

    def undo_box(self):
        if self.im_pending:
            self.im_pending = None
        elif self.im_boxes:
            self.im_boxes.pop()
        self.im_area.queue_draw()

    def save_boxes(self):
        subs = list(self.topics)
        si, ti = self.im_subject.get_selected(), self.im_topic.get_selected()
        if not self.im_path or not self.im_boxes or si >= len(subs) or ti >= len(self.topics[subs[si]]):
            return self.say("open an image, draw boxes and pick a subject and topic first")
        s, t = subs[si], self.topics[subs[si]][ti]["slug"]
        img = self.im_path
        root = os.path.expanduser(os.environ.get("LEARN_DIR", "~/doc/learn"))
        if not os.path.realpath(img).startswith(os.path.realpath(os.path.join(root, s)) + os.sep):
            dest_dir = os.path.join(root, s, "images")
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, os.path.basename(img))
            import shutil
            shutil.copy2(img, dest)
            img = dest
        p = subprocess.run([LEARN, "occlusions", img, f"{s}/{t}"], input=json.dumps(self.im_boxes), capture_output=True, text=True)
        if p.returncode == 0:
            self.say(f"{p.stdout.strip()} image cards -> {s}/{t}")
            self.im_boxes = []
            self.im_area.queue_draw()
        else:
            self.say(p.stderr.strip()[:200])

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
            head = hbox(6)
            head.append(label(s.upper(), "head", hexpand=True))
            head.append(button("mixed sheet", lambda s=s: self.bg(["sheet", "mixed", s], "Claude is writing a mixed sheet…"), "tasks over your recent topics, without headings"))
            head.append(button("mock Matura", lambda s=s: term("exam", s), "a full mock exam as PDF; then learn exam check with photos"))
            self.tp_list.append(head)
            for r in rows:
                row = hbox(6)
                row.append(label("M" if r["matura"] else " ", "acc"))
                lb = Gtk.LevelBar(min_value=0, max_value=100, value=r["m"] or 0, valign=Gtk.Align.CENTER)
                lb.set_size_request(90, 8)
                row.append(lb)
                row.append(label("–" if r["m"] is None else f"{r['m']}%", "dim" if r["m"] is None else "down" if r["m"] < 50 else "warn" if r["m"] < 80 else "up"))
                row.append(label(r["slug"], hexpand=True))
                row.append(label(f"{r['cards'] or 0} cards" + (f", {r['due']} due" if r["due"] else ""), "dim"))
                if r.get("again"):
                    soon = r["again"] <= time.time()
                    row.append(label("blurt again" if soon else "again " + time.strftime("%d.%m", time.localtime(r["again"])),
                                     "warn" if soon else "dim"))
                w = f"{s}/{r['slug']}"
                row.append(button("cards", lambda w=w: (setattr(self, "where", w), self.stack.set_visible_child_name("review")), "review this topic's cards"))
                row.append(button("pretest", lambda w=w: term("pretest", w), "guess 5 questions before reading up: the reading sticks better"))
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
        cal = d.get("confidence") or {}
        if any((v or {}).get("n") for v in cal.values()):
            self.st_box.append(label("how sure → how often right:  " + "   ".join(f"{n} {v['ok']}% ({v['n']})" for n, v in
                                     zip(("unsure", "fairly", "sure"), cal.values()) if v.get("n")), "mono"))
        if d.get("drills"):
            self.st_box.append(label("drills  " + "   ".join(f"{k.replace('mental-', '')} best {v['best']}" for k, v in d["drills"].items()), "mono"))
        tools = hbox(6)
        if d.get("leeches"):
            tools.append(label(f"{d['leeches']} cards keep failing", "warn"))
            tools.append(button("fix leeches", lambda: term("leeches", "fix"), "Claude rewrites them; you confirm each"))
        tools.append(button("fit the scheduler", lambda: term("optimize"), "fit the spacing to how you forget (after about 1000 reviews)"))
        tools.append(button("export for Anki", lambda: self.bg(["export"], "exporting…"), "~/doc/learn/anki-export.txt"))
        self.st_box.append(tools)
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
