"""The Practice page of the learn window (a mixin of its Window): every drill as tiles, then in the page itself.

- interview questions (Fermi, probability, expected value, brainteasers): the question, your answer with its
  working, Claude's marking, the solution in steps;
- mental maths against the clock; market making on hidden cards; forms to type; a pretest (guess before you read);
- translations and today's market move: a text, your version next to it, marked;
- the Blind 75 coding problems.
Each step is `learn practice <step>` (config/learn/practice.py), JSON in and out; the maths runs here, for the speed."""

import fractions
import subprocess
import time

from gi.repository import GLib, Gdk, Gtk

from hubgtk import button, clear, hbox, label, vbox
from learnkit import LEARN, fold, in_space, menu_button, pill, rich, scrolled, section, set_rich, step_async, text_view, tile, tv_text

# id: (group it starts, name, what it is, the view it uses, the key of its record in `learn practice overview`)
DRILLS = {
    "mix": ("interview questions", "What you need most", "your weakest kind, at your level", "ask", "mix"),
    "mock": ("", "Mock interview", "30 minutes with someone who pushes back, then a debrief", "mock", "mock"),
    "fermi": ("", "Fermi estimate", "how many golf balls fit into a pool?", "ask", "fermi"),
    "prob": ("", "Probability", "dice, cards, conditional probability", "ask", "prob"),
    "ev": ("", "Expected value", "what is this game worth to you?", "ask", "ev"),
    "brain": ("", "Brainteaser", "logic puzzles", "ask", "brain"),
    "basic": ("mental maths", "Basic", "+ − × ÷ for two minutes", "maths", "mental-math"),
    "decimals": ("", "Decimals", "two minutes", "maths", "mental-decimals"),
    "fractions": ("", "Fractions", "answer as 7/12", "maths", "mental-fractions"),
    "percent": ("", "Percent", "two minutes", "maths", "mental-percent"),
    "80in8": ("", "80 in 8", "80 mixed questions in 8 minutes, as trading firms ask them", "maths", "mental-80in8"),
    "weak": ("", "Weak spots", "the sums you are slowest at", "maths", "weak"),
    "mm": ("markets", "Market making", "quote on hidden cards, with an informed trader against you", "mm", "market-making"),
    "move": ("", "Today's move", "why did it move? Claude checks the news", "text", "move"),
    "exam": ("Matura", "Mock Matura", "a full exam, timed and marked per task", "exam", "exam"),
    "fr": ("languages", "French forms", "conjugations to type", "forms", "französisch"),
    "la": ("", "Latin forms", "conjugation and declension", "forms", "latein"),
    "en": ("", "English forms", "irregular verbs", "forms", "englisch"),
    "latein": ("", "Translate Latin", "a Matura-style passage into German", "text", "translate-latein"),
    "französisch": ("", "Into French", "six sentences, each a grammar trap", "text", "translate-französisch"),
    "englisch": ("", "Into English", "six sentences, each a grammar trap", "text", "translate-englisch"),
    "dsa": ("code", "Blind 75", "the classic interview problems", "dsa", "dsa"),
}
LANGUAGE = ("exam", "fr", "la", "en", "latein", "französisch", "englisch")  # the school drills; the others are quant
SUBJECT = {"fr": "französisch", "la": "latein", "en": "englisch"}


def clock(secs):
    return f"{int(secs) // 60}:{int(secs) % 60:02d}"


def number(text):
    """What was typed as an exact number (a comma is a point), or None."""
    try:
        return fractions.Fraction(text.strip().replace(",", ".").replace("−", "-"))
    except (ValueError, ZeroDivisionError):
        return None


def flow(lo, hi):
    return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=lo, max_children_per_line=hi,
                       column_spacing=10, row_spacing=10)


class PracticePage:
    pr_id = None      # the drill that is open (or "pretest")
    pr_run = 0        # counts up with every start: an answer for an older run is dropped
    pr_where = None   # a pretest's topic
    pr_ticking = False
    pr_enter = None   # what Enter does now
    pr_exam = None    # the mock exam that is open

    def page_practice(self):
        self.pr_stack = Gtk.Stack(vexpand=True)
        self.pr_home = vbox(10)
        self.pr_stack.add_named(scrolled(self.pr_home), "home")
        room = vbox(12)
        head = hbox(8)
        head.append(button("‹ all practice", self.practice_home, "back (Esc)"))
        self.pr_title = label("", "bktitle", hexpand=True)
        head.append(self.pr_title)
        self.pr_count = label("", "dim")
        head.append(self.pr_count)
        self.pr_clock = pill("0:00")
        head.append(self.pr_clock)
        room.append(head)
        self.pr_room = vbox(12, vexpand=True)
        room.append(self.pr_room)
        self.pr_stack.add_named(room, "room")
        return self.pr_stack

    def load_practice(self):
        if self.pr_id is None:
            self.practice_home()

    def practice_home(self):
        self.pr_run += 1
        self.pr_id, self.pr_ticking, self.pr_enter = None, False, None
        self.pr_stack.set_visible_child_name("home")
        step_async(["overview"], None, self.fill_practice, self.say)

    def fill_practice(self, rec):
        clear(self.pr_home)
        fb = None
        for did, (group, name, what, _view, key) in DRILLS.items():
            if not in_space("deutsch" if did in LANGUAGE else "quant"):
                continue
            if group:
                self.pr_home.append(section(group))
                fb = flow(4, 4)
                self.pr_home.append(fb)
            b = Gtk.Button()
            b.add_css_class("drill")
            v = vbox(3)
            v.append(label(name, "b"))
            v.append(label(what, "dim", wrap=True))
            v.append(Gtk.Box(vexpand=True))
            v.append(label(rec.get(key) or "not tried yet", "acc" if rec.get(key) else "dim", wrap=True))
            b.set_child(v)
            b.connect("clicked", lambda _b, d=did: self.practice(d))
            fb.append(b)

    def practice_subject(self):
        """Whose time it is (track), or None on the overview."""
        if self.pr_id == "pretest":
            return self.pr_where.split("/")[0]
        if self.pr_id == "exam":
            return (self.pr_exam or {}).get("subject", "deutsch")
        return self.pr_id and (SUBJECT.get(self.pr_id) or (self.pr_id if self.pr_id in LANGUAGE else "coding" if self.pr_id == "dsa" else "quant"))

    def practice_fits(self):
        return in_space(self.practice_subject())

    def practice(self, did, where=None):
        """Open a drill and begin."""
        self.need_space(where or ("deutsch" if did in LANGUAGE else "quant"))
        self.pr_id, self.pr_where = did, where
        if self.stack.get_visible_child_name() != "practice":
            self.go("practice")
        self.pr_run += 1
        self.pr_done = 0
        self.pr_title.set_text("Guess before you read  ·  " + self.name_of(where) if did == "pretest" else DRILLS[did][1])
        self.pr_stack.set_visible_child_name("room")
        {"ask": self.ask_new, "maths": self.maths_ready, "mm": self.mm_new, "forms": self.forms_new, "text": self.text_new,
         "dsa": self.dsa_load, "exam": self.exam_open, "mock": self.iv_open}["forms" if did == "pretest" else DRILLS[did][3]]()

    def practice_escape(self):
        """Escape in a drill: back to all practice; when something would be lost, only after a second Escape."""
        if self.pr_id is None:
            return False
        lost = self.practice_unsaved()
        if lost and time.monotonic() - self.pr_warned > 4:
            self.pr_warned = time.monotonic()
            self.say(f"{lost} would be lost: Escape again goes back to all practice")
            return True
        if self.pr_id == "mock" and self.iv_log:
            self.say("the interview is kept: Mock interview goes on from there")
        self.practice_home()
        return True

    pr_warned = -9

    def practice_unsaved(self):
        """What leaving the drill now would lose, in a few words (or None)."""
        if self.pr_id is None:
            return None
        for name in ("pr_ans", "pr_text", "iv_entry"):  # the mock exam keeps its own text
            w = getattr(self, name, None)
            if w is not None and w.get_root() is not None and w.is_ancestor(self.pr_room) and tv_text(w).strip():
                return "what you wrote"
        if self.pr_ticking and self.pr_id in DRILLS and DRILLS[self.pr_id][3] in ("maths", "forms"):
            return "this run"
        return None

    def practice_key(self, kv, state):
        if self.pr_id is None or kv not in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) or not self.pr_enter:
            return False
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if isinstance(self.get_focus(), Gtk.TextView) and not ctrl:
            return False  # a new line
        if isinstance(self.get_focus(), Gtk.Button) and not ctrl:
            return False  # the button itself
        self.pr_enter()
        return True

    # -------------------------------------------------------- shared parts --
    def pr_clear(self, count=""):
        clear(self.pr_room)
        self.pr_enter = None
        self.pr_count.set_text(count)

    def pr_wait(self, msg):
        """A spinner while Claude works; returns a function that says whether its answer still counts."""
        self.pr_ticking = False
        self.pr_clock.set_visible(False)
        self.pr_clear()
        b = vbox(12, vexpand=True, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        sp = Gtk.Spinner(spinning=True)
        sp.set_size_request(32, 32)
        b.append(sp)
        b.append(label(msg, "dim"))
        self.pr_room.append(b)
        return self.pr_live()

    def pr_live(self):
        run = self.pr_run
        return lambda: run == self.pr_run

    def pr_step(self, args, given, done, again, live):
        """A practice step whose failure offers to try it again (what was written is kept in `given`)."""
        def fail(msg):
            if not live():
                return
            self.pr_clear()
            b = vbox(10, vexpand=True, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
            b.append(label("That did not work", "b", xalign=0.5))
            b.append(label(msg, "dim", xalign=0.5, wrap=True))
            btn = button("try again  ⏎", again, None, "go big")
            b.append(btn)
            self.pr_room.append(b)
            self.pr_enter = again
            btn.grab_focus()

        step_async(args, given, lambda r: live() and done(r), fail)

    def pr_start_clock(self, left=None, over=None):
        """Counts up, or down from `left` seconds and then calls over()."""
        self.pr_t0 = time.time()
        self.pr_clock.set_visible(True)
        self.pr_ticking = token = object()
        self.pr_clock.set_text(clock(left or 0))

        def tick():
            if self.pr_ticking is not token:
                return False
            gone = time.time() - self.pr_t0
            if left is not None and gone >= left:
                self.pr_ticking = False
                over()
                return False
            self.pr_clock.set_text(clock(gone if left is None else left - gone + 0.99))
            return True

        GLib.timeout_add(200, tick)

    def pr_stop_clock(self):
        self.pr_ticking = False
        return round(time.time() - self.pr_t0)

    def keep_button(self, cards, subject, topic, heading, text="keep as cards"):
        def keep():
            b.set_sensitive(False)
            step_async(["keep"], {"cards": cards, "subject": subject, "topic": topic, "heading": heading},
                       lambda r: b.set_label(f"{r['n']} card{'s' if r['n'] != 1 else ''} kept ✓"), lambda m: (b.set_sensitive(True), self.say(m)))

        b = button(text, keep, "\n".join(cards)[:600])
        return b

    def score_box(self, score, verdict, cls):
        """The score, a word for it, and a bar."""
        b = hbox(14)
        b.append(label(f"{score}", "score", cls))
        v = vbox(4, hexpand=True, valign=Gtk.Align.CENTER)
        v.append(label(verdict, "b"))
        v.append(Gtk.ProgressBar(fraction=min(max(score, 0), 100) / 100))
        b.append(v)
        return b

    def panel(self, title, *children):
        b = vbox(8)
        b.add_css_class("panel2")
        if title:
            b.append(section(title))
        for c in children:
            b.append(c)
        return b

    # ------------------------------------------------- interview questions --
    def ask_new(self):
        live = self.pr_wait("Claude is thinking of a question…")
        self.pr_step(["question", self.pr_id], None, self.ask_show, self.ask_new, live)

    def ask_show(self, q, ans=""):
        self.pr_q = q
        self.pr_hinted = False
        self.pr_clear(f"{q['name'] + ' · ' if self.pr_id == 'mix' else ''}level {q['level']} of 5 · question {self.pr_done + 1}")
        face = vbox(12)
        face.add_css_class("face")
        face.append(rich(q["q"], "question"))
        self.pr_hint = rich("", "warn")
        self.pr_hint.set_visible(False)
        face.append(self.pr_hint)
        self.pr_room.append(face)
        self.pr_room.append(label("your estimate, and how you got there: the steps are marked too" if q["kind"] == "fermi"
                                  else "your answer, with the reasoning if you like", "dim"))
        self.pr_ans = text_view()
        self.pr_ans.get_buffer().set_text(ans)
        self.pr_room.append(scrolled(self.pr_ans))
        bar = hbox(8)
        bar.append(button("check it  Ctrl+⏎", self.ask_check, "Claude marks it", "go big"))
        if q.get("hint"):
            self.pr_hint_btn = button("hint", self.ask_hint, "a push in the right direction")
            bar.append(self.pr_hint_btn)
        bar.append(button("show the solution", lambda: self.ask_check(True), "give up on this one: it goes into the error log"))
        bar.append(Gtk.Box(hexpand=True))
        bar.append(button("another question", self.ask_new, "not this one (nothing is logged)"))
        self.pr_room.append(bar)
        self.pr_enter = self.ask_check
        self.pr_ans.grab_focus()
        self.pr_start_clock()

    def ask_hint(self):
        self.pr_hinted = True
        set_rich(self.pr_hint, "Hint: " + self.pr_q["hint"])
        self.pr_hint.set_visible(True)
        self.pr_hint_btn.set_sensitive(False)
        self.pr_ans.grab_focus()

    def ask_check(self, give_up=False):
        ans = "" if give_up else tv_text(self.pr_ans).strip()
        if not ans and not give_up:
            return self.say("write an answer first, or show the solution")
        given = {"q": self.pr_q, "ans": ans, "secs": self.pr_stop_clock(), "hinted": self.pr_hinted}
        self.ask_send(given)

    def ask_send(self, given):
        live = self.pr_wait("Claude is marking…" if given["ans"] else "…")
        self.pr_step(["mark"], given, lambda r: self.ask_result(given, r), lambda: self.ask_send(given), live)

    def ask_result(self, given, r):
        q, sc = given["q"], r["score"]
        self.pr_done += 1
        self.pr_clear(f"{q['name']}: you are at level {r['level']:g} of 5 · {self.pr_done} done")
        self.pr_clock.set_visible(True)
        self.pr_clock.set_text(clock(given["secs"]))
        out = vbox(12)
        out.append(self.panel("question", rich(q["q"])))
        if given["ans"]:
            out.append(self.panel("", self.score_box(sc, "right" if sc >= 80 else "partly right" if sc >= 50 else "not quite",
                                                     "up" if sc >= 80 else "warn" if sc >= 50 else "down"),
                                  rich(r["feedback"], "reply"), rich("You: " + given["ans"], "dim")))
        steps = vbox(8)
        for i, st in enumerate(q["steps"], 1):
            row = hbox(10)
            n = pill(str(i))
            n.set_valign(Gtk.Align.START)
            row.append(n)
            row.append(rich(st, "reply", hexpand=True))
            steps.append(row)
        out.append(self.panel("answer", rich(q["answer"], "answer"), steps))
        self.pr_room.append(scrolled(out))
        bar = hbox(8)
        bar.append(button("next question  ⏎", self.ask_new, None, "go big"))
        front, back = " ".join(q["q"].split()), " ".join((q["answer"] + " — " + " ".join(q["steps"])).split())
        bar.append(self.keep_button([f"{front} ::? {back}"], "quant", "interview", "Interview questions", "keep as a card"))
        bar.append(button("ask the tutor", lambda: self.ask_tutor(given), "go through it together"))
        self.pr_room.append(bar)
        self.pr_enter = self.ask_new
        self.set_focus(None)
        self.worked("practice")

    def ask_tutor(self, given):
        self.goto_tutor("quant")
        self.c_entry.get_buffer().set_text(f"Let's go through this question: {given['q']['q']}\n\nThe answer is {given['q']['answer']}. "
                                           + (f"I said: {given['ans']}\n" if given["ans"] else "") + "Where did my thinking go wrong?")

    # -------------------------------------------------------- mental maths --
    def maths_ready(self):
        """The rules and the record; the clock starts with Enter, not while you are still reading."""
        live = self.pr_wait("…")
        self.pr_step(["maths", self.pr_id], None, self.maths_intro, self.maths_ready, live)

    def maths_intro(self, d):
        self.pr_m = d
        self.pr_clear()
        b = vbox(12, vexpand=True, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        b.append(label(clock(d["secs"]), "bigq", xalign=0.5))
        b.append(label(("80 questions; Enter skips one" if d["limit"] else "as many as you can") + " · it moves on by itself when the answer is right",
                       "dim", xalign=0.5))
        if d.get("about"):
            b.append(label(f"your slowest now:  {d['about']}", "warn", xalign=0.5))
        b.append(label(f"best so far: {d['best']}", "acc", xalign=0.5))
        b.append(button("start  ⏎", self.maths_start, None, "go big"))
        self.pr_room.append(b)
        self.pr_enter = self.maths_start
        self.set_focus(None)

    def maths_start(self):
        self.pr_clear()
        self.pr_n, self.pr_i, self.pr_sums = 0, 0, {}
        b = vbox(18, vexpand=True, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.pr_mq = label("", "bigq", xalign=0.5)
        b.append(self.pr_mq)
        self.pr_me = Gtk.Entry(xalign=0.5, width_chars=12)
        self.pr_me.add_css_class("biga")
        self.pr_me.connect("changed", self.maths_typed)
        b.append(self.pr_me)
        self.pr_room.append(b)
        stop = button("stop", self.maths_end, "end now; the score counts")
        stop.set_halign(Gtk.Align.START)
        self.pr_room.append(stop)
        self.pr_enter = self.maths_skip
        self.pr_start_clock(self.pr_m["secs"], self.maths_end)
        self.maths_show()

    def maths_show(self):
        if self.pr_i >= len(self.pr_m["qs"]):
            return self.maths_end()
        self.pr_mq.set_text(self.pr_m["qs"][self.pr_i][0])
        self.pr_asked = time.time()
        self.pr_count.set_text(f"{self.pr_n} right" + (f" · {self.pr_i + 1} of {self.pr_m['limit']}" if self.pr_m["limit"] else ""))
        self.pr_me.set_text("")
        self.pr_me.grab_focus()

    def maths_typed(self, e):
        if e.get_text() and number(e.get_text()) == fractions.Fraction(self.pr_m["qs"][self.pr_i][1]):
            x = self.pr_sums.setdefault(self.pr_m["qs"][self.pr_i][2], [0, 0])  # how long this kind of sum takes you
            x[0] += 1
            x[1] = round(x[1] + time.time() - self.pr_asked, 1)
            self.pr_n += 1
            self.pr_i += 1
            GLib.idle_add(lambda live=self.pr_live(): (live() and self.pr_ticking and self.maths_show(), False)[1])  # not inside the entry's own signal

    def maths_skip(self):
        if self.pr_m["limit"]:
            self.pr_i += 1
            self.maths_show()

    def maths_end(self):
        secs = max(min(self.pr_stop_clock(), self.pr_m["secs"]), 1)
        n, d = self.pr_n, self.pr_m
        self.pr_clock.set_visible(False)
        step_async(["score"], {"topic": d["topic"], "n": n, "secs": secs, "sums": self.pr_sums}, lambda _r: None, self.say)
        self.pr_clear()
        b = vbox(12, vexpand=True, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        b.append(label(str(n), "bigq", xalign=0.5))
        b.append(label("right" + (f" of {min(self.pr_i, d['limit'])}" if d["limit"] else "") + (f" · {secs / n:.1f} s each" if n else ""), "dim", xalign=0.5))
        b.append(label("a new best!" if n > d["best"] else f"best {d['best']}", "up" if n > d["best"] else "dim", xalign=0.5))
        slow = sorted(((v[1] / v[0], k) for k, v in self.pr_sums.items()), reverse=True)[:4]
        if slow:
            b.append(label("slowest:  " + "   ".join(f"{k} {t:.1f} s" for t, k in slow), "dim", xalign=0.5))
        b.append(button("again  ⏎", self.maths_ready, None, "go big"))
        self.pr_room.append(b)
        self.set_focus(None)
        self.pr_enter = self.maths_ready
        self.worked("practice")

    # ------------------------------------------------------- market making --
    def mm_new(self):
        live = self.pr_wait("…")
        self.pr_step(["mm"], {}, self.mm_show, self.mm_new, live)

    def mm_show(self, g):
        self.pr_g = g
        over = "pnl" in g
        self.pr_clock.set_visible(False)
        self.pr_clear("settled" if over else f"round {g['round'] + 1} of 6")
        out = vbox(12)
        if not g["log"]:
            out.append(label(f"Eight hidden cards, each 1 to 13. Quote a bid and an ask on their sum, at most {g['width']} apart. A trader who has seen two "
                             "more cards than you trades when your quote is wrong; others trade at random. One card turns every round; after "
                             "six rounds your position settles at the true sum.", "dim", wrap=True))
        cards = hbox(8)
        for i, c in enumerate(g["cards"]):
            seen = over or i < g["round"]
            lb = label(str(c) if seen else "?", "mmcard", *(["open"] if i < g["round"] else []), xalign=0.5)
            cards.append(lb)
        out.append(cards)
        tiles = Gtk.Box(spacing=10, homogeneous=True)
        if over:
            tiles.append(tile("P&L", f"{g['pnl']:+g}", "what you made", "up" if g["pnl"] >= 0 else "down"))
        tiles.append(tile("position", f"{g['pos']:+d}", "long" if g["pos"] > 0 else "short" if g["pos"] < 0 else "flat"))
        tiles.append(tile("cash", f"{g['cash']:+g}"))
        tiles.append(tile("sum", str(g["total"]) if over else f"{sum(g['cards'][:g['round']])} + ?",
                          "settled" if over else f"{8 - g['round']} cards hidden"))
        out.append(tiles)
        if not over:
            row = hbox(8)
            last = g["log"][-1] if g["log"] else {"bid": "", "ask": ""}
            self.pr_bid, self.pr_ask = (Gtk.Entry(placeholder_text=p, width_chars=8, text=f"{v:g}" if v != "" else "") for p, v in (("bid", last["bid"]), ("ask", last["ask"])))
            self.pr_bid.connect("activate", lambda *_: self.pr_ask.grab_focus())
            self.pr_ask.connect("activate", lambda *_: self.mm_quote())
            for t, e in (("you buy at", self.pr_bid), ("you sell at", self.pr_ask)):
                row.append(label(t, "dim"))
                row.append(e)
            row.append(button("quote  ⏎", self.mm_quote, None, "go"))
            out.append(row)
        if g["log"]:
            rows = vbox(5)
            for e in reversed(g["log"]):
                r = hbox(10)
                r.append(pill(str(e["round"])))
                r.append(label(f"{e['bid']:g} – {e['ask']:g}", "mono"))
                said = [(f"{who} sold to you at {px:g}" if side == "sell" else f"{who} bought from you at {px:g}") for side, px, who in e["trades"]]
                r.append(label(" · ".join(said) or "no trades", "warn" if any("informed" in x for x in said) else "dim", hexpand=True, wrap=True))
                if over:
                    off = (e["bid"] + e["ask"]) / 2 - e["fair"]
                    r.append(label(f"fair {e['fair']}, you were {off:+g} off", "down" if abs(off) > g["width"] else "dim"))
                rows.append(r)
            out.append(self.panel("your quotes", rows))
        if over:
            self.pr_deb = vbox(6)
            out.append(self.pr_deb)
        self.pr_room.append(scrolled(out))
        if over:
            bar = hbox(8)
            bar.append(button("play again  ⏎", self.mm_new, None, "go big"))
            self.pr_deb_btn = button("Claude's debrief", self.mm_debrief, "how good the quotes were, and the one habit to build")
            bar.append(self.pr_deb_btn)
            self.pr_room.append(bar)
            self.pr_enter = self.mm_new
            self.set_focus(None)
            self.worked("practice")
        else:
            self.pr_bid.grab_focus()

    def mm_quote(self):
        bid, ask = number(self.pr_bid.get_text()), number(self.pr_ask.get_text())
        if bid is None or ask is None or not 0 < ask - bid <= self.pr_g["width"]:
            return self.say(f"two numbers, the ask above the bid, at most {self.pr_g['width']} apart")
        self.say("")
        self.pr_bid.set_sensitive(False)  # one quote a round
        self.pr_ask.set_sensitive(False)
        given = {"game": self.pr_g, "bid": float(bid), "ask": float(ask)}
        self.pr_step(["mm"], given, self.mm_show, lambda: self.mm_show(self.pr_g), self.pr_live())

    def mm_debrief(self):
        self.pr_deb_btn.set_sensitive(False)
        self.say("Claude is looking at your quotes…")
        live, box = self.pr_live(), self.pr_deb
        step_async(["debrief"], {"game": self.pr_g}, lambda r: live() and (self.say(""), box.append(self.panel("debrief", rich(r["text"], "reply")))),
                   lambda m: (self.say(m), self.pr_deb_btn.set_sensitive(True)))

    # -------------------------------------------------- forms and pretests --
    def forms_new(self):
        pre = self.pr_id == "pretest"
        live = self.pr_wait("Claude is asking…" if pre else "Claude is picking forms…")
        self.pr_step(["pretest", self.pr_where] if pre else ["forms", self.pr_id], None, self.forms_start, self.forms_new, live)

    def forms_start(self, d):
        self.pr_f, self.pr_i = d, 0
        self.pr_start_clock()
        self.forms_show()

    def forms_show(self):
        items, pre = self.pr_f["items"], self.pr_id == "pretest"
        it = items[self.pr_i]
        self.pr_clear(f"{self.pr_i + 1} of {len(items)}")
        self.pr_room.append(Gtk.ProgressBar(fraction=self.pr_i / len(items)))
        b = vbox(14, vexpand=True, valign=Gtk.Align.CENTER)
        b.append(rich(it["q"], "front", xalign=0.5))
        self.pr_fe = Gtk.Entry(placeholder_text="a guess: wrong ones help too" if pre else "type the form", xalign=0.5, width_chars=30, halign=Gtk.Align.CENTER)
        self.pr_fe.add_css_class("biga")
        b.append(self.pr_fe)
        self.pr_fr = rich("", "answer", xalign=0.5)
        b.append(self.pr_fr)
        self.pr_room.append(b)
        bar = hbox(8)
        self.pr_fb = button("next  ⏎" if pre else "check  ⏎", lambda: self.pr_enter(), None, "go big")
        bar.append(self.pr_fb)
        self.pr_room.append(bar)
        self.pr_enter = self.forms_check
        self.pr_fe.grab_focus()

    def forms_check(self):
        it = self.pr_f["items"][self.pr_i]
        it["ans"] = " ".join(self.pr_fe.get_text().split())
        if self.pr_id == "pretest":
            return self.forms_next()  # the answers come at the end
        good = it["ans"].casefold() in [x.strip().casefold() for x in it["a"].replace(";", "/").split("/")]
        self.pr_fr.remove_css_class("answer")
        near = not good and fold(it["ans"]) in [fold(x) for x in it["a"].replace(";", "/").split("/")]
        self.pr_fr.add_css_class("up" if good else "warn" if near else "down")
        set_rich(self.pr_fr, "✓ " + it["a"] if good else ("almost: " if near else "→ ") + "**" + it["a"] + "**")
        subprocess.Popen([LEARN, "say", SUBJECT[self.pr_id], it["a"]], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.pr_fe.set_editable(False)
        self.pr_fb.set_label("next  ⏎")
        self.pr_enter = self.forms_next
        self.set_focus(None)

    def forms_next(self):
        self.pr_i += 1
        if self.pr_i < len(self.pr_f["items"]):
            return self.forms_show()
        self.pr_stop_clock()
        self.forms_send()

    def forms_send(self):
        live = self.pr_wait("…")
        self.pr_step(["pretestdone" if self.pr_id == "pretest" else "formsdone"], self.pr_f, self.forms_result, self.forms_send, live)

    def forms_result(self, r):
        items, pre = self.pr_f["items"], self.pr_id == "pretest"
        right = sum(m >= 2 for m in r["marks"])
        self.pr_clear()
        out = vbox(10)
        out.append(self.score_box(round(100 * right / len(items)), f"{right} of {len(items)} right"
                                  + (": the questions are cards now, look out for the answers while you read" if pre else ""),
                                  "acc" if pre else "up" if right >= 0.8 * len(items) else "warn"))
        rows = vbox(8)
        for it, m in sorted(zip(items, r["marks"]), key=lambda x: x[1] >= 2) if not pre else zip(items, r["marks"]):  # what went wrong first
            row = hbox(10)
            row.append(pill("✓" if m == 3 else "≈" if m == 2 else "✗", "up" if m == 3 else "warn" if m == 2 or pre else "down"))
            v = vbox(0, hexpand=True)
            v.append(rich(it["q"]))
            v.append(rich(it["a"], "up"))
            if m < 3 and it.get("ans"):
                v.append(label("you: " + it["ans"], "dim", wrap=True))
            row.append(v)
            rows.append(row)
        out.append(self.panel("", rows))
        self.pr_room.append(scrolled(out))
        bar = hbox(8)
        if pre:
            w = self.pr_where
            bar.append(button("explain it to me", lambda: (self.goto_tutor(w), self.c_mode.set_selected(1)), "the tutor, explaining", "go big"))
            bar.append(button("find resources", lambda: self.bg(["find", w], "Claude is searching…"), "videos, explanations, exercises: Library"))
            bar.append(button("starter cards", lambda: self.draft(["seed", w], f"Claude is writing starter cards for {w}…"), "from the curriculum"))
        else:
            bar.append(button("12 more  ⏎", self.forms_new, None, "go big"))
            self.pr_enter = self.forms_new
            wrong = [f"{it['q']} ::= {it['a']}" for it, m in zip(items, r["marks"]) if m == 1]
            if wrong:
                bar.append(self.keep_button(wrong, SUBJECT[self.pr_id], "konjugation", "Formen", f"cards for the {len(wrong)} wrong"))
        self.pr_room.append(bar)
        self.set_focus(None)
        self.worked("practice")

    # ------------------------------------------ translations, today's move --
    def text_new(self):
        move = self.pr_id == "move"
        live = self.pr_wait("looking for the biggest move on your watchlist…" if move else "Claude is choosing a text…")
        self.pr_step(["move"] if move else ["text", self.pr_id], None, self.text_show, self.text_new, live)

    def text_show(self, task, text=""):
        self.pr_task = task
        self.pr_clear()
        move = self.pr_id == "move"
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=430, vexpand=True, shrink_start_child=False, shrink_end_child=False)
        left = vbox(10)
        if move:
            day = task.get("1d") or 0
            left.append(label(f"{task['sym']}  ·  {task['name']}", "title", wrap=True))
            left.append(label(f"{day:+.2f}%", "bigq", "up" if day >= 0 else "down"))
            left.append(label(f"today  ·  week {task.get('1w') or 0:+.1f}%  ·  year {task.get('ytd') or 0:+.1f}%", "dim"))
            left.append(label("Why did it move? Write the cause, and why the market cared. Claude then looks up what really happened.", wrap=True))
        else:
            left.append(label(f"{task.get('title', '')}", "title", wrap=True))
            left.append(label("into " + {"de": "German", "fr": "French", "en": "English"}.get(task["way"][-2:], task["way"]), "dim"))
            left.append(rich(task["text"], "question"))
            if task.get("notes"):
                left.append(section("notes"))
                left.append(rich("\n".join(str(x) for x in task["notes"]), "dim"))
        box = self.panel("", left)
        paned.set_start_child(scrolled(box))
        right = vbox(8)
        self.pr_text = text_view()
        self.pr_text.get_buffer().set_text(text)
        right.append(scrolled(self.pr_text))
        bar = hbox(8)
        bar.append(button("check it  Ctrl+⏎", self.text_check, None, "go big"))
        bar.append(Gtk.Box(hexpand=True))
        if not move:
            bar.append(button("another text", self.text_new, "not this one"))
        right.append(bar)
        paned.set_end_child(right)
        self.pr_room.append(paned)
        self.pr_enter = self.text_check
        self.pr_text.grab_focus()
        self.pr_start_clock()

    def text_check(self):
        text = tv_text(self.pr_text).strip()
        if len(text) < 15:
            return self.say("write a bit more first")
        self.text_send(text, self.pr_stop_clock())

    def text_send(self, text, secs):
        move = self.pr_id == "move"
        live = self.pr_wait("Claude is checking the news…" if move else "Claude is marking it…")
        given = {"quote": self.pr_task, "text": text} if move else {"subject": self.pr_id, "task": self.pr_task, "text": text, "secs": secs}
        self.pr_step(["moved" if move else "translated"], given, lambda r: self.text_result(text, r), lambda: self.text_show(self.pr_task, text), live)

    def text_result(self, text, r):
        move, sc = self.pr_id == "move", r["score"]
        self.pr_clear()
        out = vbox(12)
        out.append(self.panel("", self.score_box(sc, "well done" if sc >= 80 else "partly right" if sc >= 50 else "not yet",
                                                 "up" if sc >= 80 else "warn" if sc >= 50 else "down"), rich(r.get("feedback", ""), "reply")))
        if move:
            out.append(self.panel("what happened", rich(r.get("reason", ""), "reply")))
            out.append(self.panel("the concept behind it", rich(r.get("concept", ""), "reply")))
        else:
            if r.get("errors"):
                rows = vbox(8)
                for e in r["errors"]:
                    v = vbox(0)
                    v.append(rich(f"✗ {e.get('said')}", "down"))
                    v.append(rich(f"→ {e.get('correct')}", "up"))
                    v.append(rich(e.get("why", ""), "dim"))
                    rows.append(v)
                out.append(self.panel("mistakes", rows))
            out.append(self.panel("the text", rich(self.pr_task["text"])))
            out.append(self.panel("a good translation", rich(r.get("model", ""), "reply")))
        out.append(self.panel("yours", rich(text, "dim")))
        self.pr_room.append(scrolled(out))
        bar = hbox(8)
        if move:
            bar.append(button("all practice", self.practice_home, None, "go big"))
        else:
            bar.append(button("another text  ⏎", self.text_new, None, "go big"))
            self.pr_enter = self.text_new
        if r.get("cards"):
            n = len(r["cards"])
            bar.append(self.keep_button(r["cards"], "quant" if move else self.pr_id, "markets" if move else "übersetzung",
                                        "Markets" if move else "Aus der Übersetzung" if self.pr_id != "englisch" else "From a translation",
                                        "keep the concept as a card" if move else f"keep {n} card{'s' if n != 1 else ''} for the mistakes"))
        self.pr_room.append(bar)
        self.set_focus(None)
        self.worked("practice")

    # ------------------------------------------------------------ Blind 75 --
    def dsa_load(self):
        live = self.pr_wait("…")
        self.pr_step(["dsa"], None, self.dsa_show, self.dsa_load, live)

    def dsa_show(self, cats):
        self.pr_clock.set_visible(False)
        done = sum(p["state"] == "ok" for ps in cats.values() for p in ps)
        total = sum(len(ps) for ps in cats.values())
        self.pr_clear(f"{done} of {total} solved")
        out = vbox(8)
        out.append(Gtk.ProgressBar(fraction=done / total))
        out.append(label("Open one on LeetCode, then log how it went: it comes back in review, to outline the approach again. "
                         "To solve them here with tests: hub new dsa <name>, then solve new <problem>.", "dim", wrap=True))
        for cat, ps in cats.items():
            ok = sum(p["state"] == "ok" for p in ps)
            ex = Gtk.Expander(label=f"{cat}   {ok}/{len(ps)}", expanded=ok < len(ps) and (cat == self.pr_cat or (not self.pr_cat and cat == next(
                (c for c, xs in cats.items() if any(x["state"] != "ok" for x in xs)), ""))))
            rows = vbox(4)
            for p in ps:
                r = hbox(8)
                r.add_css_class("planrow")
                r.append(pill({"ok": "✓", "tried": "✗", "new": "·"}[p["state"]], {"ok": "up", "tried": "warn", "new": ""}[p["state"]]))
                r.append(label(p["name"].replace("-", " "), hexpand=True))
                r.append(button("open", lambda n=p["name"]: subprocess.Popen(["xdg-open", f"https://leetcode.com/problems/{n}/"], start_new_session=True),
                                "on LeetCode"))
                r.append(self.dsa_log_button(p["name"], cat))
                rows.append(r)
            ex.set_child(rows)
            out.append(ex)
        self.pr_room.append(scrolled(out))

    pr_cat = None

    def dsa_log_button(self, name, cat):
        mb = menu_button("log", "how did it go?", [])
        pop = mb.get_popover()
        b = vbox(6)
        idea = Gtk.Entry(placeholder_text="the key idea, in one line (what makes it work)", width_chars=42)
        b.append(idea)
        row = hbox(6)

        def log(ok):
            pop.popdown()
            self.pr_cat = cat
            step_async(["problem"], {"name": name, "ok": ok, "idea": idea.get_text().strip()},
                       lambda _r: (self.say("logged: it comes back " + ("in a few days" if ok else "soon")), self.worked("practice"),
                                   self.pr_id == "dsa" and self.dsa_load()), self.say)

        row.append(button("solved", lambda: log(True), None, "go"))
        row.append(button("not solved", lambda: log(False)))
        b.append(row)
        pop.set_child(b)
        return mb
