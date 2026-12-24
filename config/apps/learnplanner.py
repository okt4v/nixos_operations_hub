"""The Planner page of the learn window (a mixin of its Window), in tabs: tests (topics, how ready you are, the steps up to the
day), the timetable (from WebUntis: learnuntis.py), goals; and what Today shows of them. The numbers are `learn json planner` (config/learn/planner.py)."""

import datetime as dt
import json
import os
import shutil
import signal
import subprocess

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

from hubgtk import button, clear, hbox, label, vbox  # noqa: E402
from learnkit import SPACE, edit_file, ell, json_async, learn_async, learn_lines, menu_button, padded, picked, pill, rich, scrolled, section, set_rich, set_strings, step_async, text_view, tv_text  # noqa: E402

DAYS = [("mon", "Monday"), ("tue", "Tuesday"), ("wed", "Wednesday"), ("thu", "Thursday"), ("fri", "Friday"), ("sat", "Saturday")]
SAY = {"time": "study time a week (minutes)", "reviews": "cards reviewed a week", "work": "exercises a week", "questions": "interview questions a week",
       "begun": "Matura topics begun, by a day", "mastery": "mastery in %, by a day", "problems": "Blind 75 problems solved, by a day"}


STOFF = os.path.expanduser("~/.cache/learn/stoff")  # pictures and files for Claude about a test (learn reads them only there)


def nice(iso):
    return dt.date.fromisoformat(iso).strftime("%a %d.%m.")


def level(m):
    return "" if m is None else "up" if m >= 75 else "warn" if m >= 45 else "down"


class PlannerPage:
    pl_tab = "tests"
    pl = None
    pl_busy = {}  # a test's key: what Claude is doing for it
    pl_own = {}  # a test's key: files you added
    pl_goal_focus = False

    def page_planner(self):
        outer = vbox(10)
        bar = hbox(10)
        tabs = Gtk.Box(css_classes=["linked", "tabs"])
        self.pl_tabs = {}
        for tid, name in (("tests", "Tests"), ("timetable", "Timetable"), ("goals", "Goals")):
            t = Gtk.ToggleButton(label=name, active=tid == self.pl_tab)
            if self.pl_tabs:
                t.set_group(self.pl_tabs["tests"])
            t.connect("toggled", lambda t, tid=tid: t.get_active() and (setattr(self, "pl_tab", tid), self.fill_planner()))
            self.pl_tabs[tid] = t
            tabs.append(t)
        bar.append(tabs)
        bar.append(Gtk.Box(hexpand=True))
        self.pl_add = self.add_test_button(self.load_planner)
        bar.append(self.pl_add)
        outer.append(bar)
        self.pl_body = vbox(12)
        outer.append(scrolled(self.pl_body))
        return outer

    def open_planner(self, tab):
        self.go("planner")
        self.pl_tabs[tab].set_active(True)

    def load_planner(self):
        for tid in ("tests", "timetable"):
            self.pl_tabs[tid].set_visible(SPACE[0] != "quant")
        if SPACE[0] == "quant":
            self.pl_tabs["goals"].set_active(True)

        def done(d):
            if not d:
                return self.say("learn did not answer (learn json planner)")
            same, self.pl = d == self.pl, d
            if not same or not self.pl_body.get_first_child():
                self.fill_planner()
            self.un_renew(d["school"], self.load_planner)

        json_async(["planner"], done)

    def fill_planner(self):
        if not self.pl:
            return
        clear(self.pl_body)
        self.pl_add.set_visible(self.pl_tab == "tests" and SPACE[0] != "quant")
        {"tests": self.pl_tests, "timetable": self.pl_timetable, "goals": self.pl_goals}[self.pl_tab]()

    # --------------------------------------------------------------- tests --
    def pl_tests(self):
        if not self.pl["tests"]:
            first = button("+ put in a test", lambda: self.pl_add.popup(), None, "go")
            first.set_halign(Gtk.Align.START)
            self.pl_body.append(self.panel("", label("No tests in the next two months", "b"), label(
                "Put in a Schularbeit or a test (+ test). You get its topics, how ready you are for each, and a schedule up to the day; every day's plan "
                "then has that day's step. Tests in your calendar and in WebUntis show up by themselves.", "dim", wrap=True), first))
        for t in self.pl["tests"]:
            self.pl_body.append(self.pl_test(t))
        hid = self.pl.get("hidden") or []
        if hid:
            r = hbox(8)
            r.append(label(f"hidden: {', '.join(t['title'] + ' ' + nice(t['date']) for t in hid)}", "dim", wrap=True, hexpand=True))
            r.append(button("show again", lambda: self.run_then(["test", "show", "all"], self.load_planner), "the tests you removed from WebUntis' list"))
            self.pl_body.append(r)

    def pl_test(self, t):
        head = hbox(10)
        d = t["days"]
        head.append(pill("today" if d <= 0 else "tomorrow" if d == 1 else f"{d} days", "down" if d <= 3 else "warn" if d <= 7 else ""))
        name = Gtk.Button(child=ell(label(t["title"], "title"), 40), css_classes=["flat"], tooltip_text="its page: material and preparing")
        name.connect("clicked", lambda *_: self.open_test(t["key"]))
        head.append(name)
        head.append(label(nice(t["date"]), "dim"))
        if t.get("note"):
            n = ell(label(t["note"].replace("\n", " "), "dim"), 40)
            n.set_tooltip_text(f"{t.get('src') or 'your calendar'}: {t['note']}")
            head.append(n)
        if t.get("key"):
            head.append(Gtk.Box(hexpand=True))
            head.append(self.pl_test_menu(t))
        if not t["subject"]:
            return self.panel("", head, label("no subject of yours is in its name, so there is nothing to prepare here", "dim"))
        kids = [head]
        r = hbox(10)
        r.append(label("ready", "dim"))
        r.append(Gtk.ProgressBar(fraction=(t["ready"] or 0) / 100, hexpand=True, valign=Gtk.Align.CENTER))
        r.append(label("–" if t["ready"] is None else f"{t['ready']}%", "b", level(t["ready"])))
        kids.append(r)
        cols = Gtk.Box(spacing=20, homogeneous=True)
        left = vbox(5)
        th = hbox(8)
        th.append(section("topics"))
        th.append(Gtk.Box(hexpand=True))
        th.append(self.pl_topics_button(t))
        left.append(th)
        if t["guess"]:
            left.append(label("No topics chosen, this is a guess: what class is doing, or your weakest. Choose them.", "warn", wrap=True))
        for x in t["rows"]:
            row = hbox(8)
            row.append(pill("new" if x["m"] is None else f"{x['m']}%", level(x["m"])))
            nm = ell(label(x["name"]), 34)
            nm.set_tooltip_text(x["name"])
            row.append(nm)
            w = f"{t['subject']}/{x['slug']}"
            row.append(button("blurt", lambda w=w: self.goto_write(w), "write what you remember"))
            left.append(row)
        cols.append(left)
        right = vbox(5)
        right.append(section("up to the day"))
        names = {x["slug"]: x["name"] for x in t["rows"]}
        last = None
        for st in t["steps"]:
            row = hbox(8)
            when = "today" if not st["in"] else "tomorrow" if st["in"] == 1 else nice(st["day"])
            lb = label(when if when != last else "", "acc" if not st["in"] else "dim", xalign=0)
            lb.set_width_chars(11)
            last = when
            row.append(lb)
            row.append(ell(label(st["say"] + (f": {names.get(st['topic'], st['topic'])}" if st["topic"] else "")), 44))
            if not st["in"]:
                row.append(button("▶", lambda s_=st, t=t: self.test_step(t, s_), "do it now"))
            right.append(row)
        if not t["steps"]:
            right.append(label("nothing to do: choose its topics", "dim"))
        cols.append(right)
        kids.append(cols)
        if t.get("talk"):
            tr = hbox(8)
            tr.append(pill(f"chat · {t['talk']['n']}", "acc"))
            last = ell(label(t["talk"]["last"], "dim", hexpand=True), 90)
            last.set_tooltip_text(t["talk"]["last"])
            tr.append(last)
            tr.append(button("go on ›", lambda: self.open_test(t["key"]), "where you left the conversation"))
            kids.append(tr)
        go = hbox(8)
        k = t.get("kit") or {}
        go.append(label(k.get("say") or "Prepare with Claude: it finds what comes and what to study from (eduvidual, the books, your photos), then explains and quizzes you.",
                        "dim", wrap=True, hexpand=True))
        go.append(button("prepare ›", lambda: self.open_test(t["key"]), "the test's own page: a chat with Claude beside its material and every way to prepare", "go"))
        kids.append(go)
        return self.panel("", *kids)

    def pl_test_menu(self, t, after=None):
        """⋯ of every test: change its name, day, subject or note, or remove it. One of your calendar is changed there;
        one of WebUntis only here (removing hides it: show again is below the tests)."""
        own = t.get("own")
        mb = Gtk.MenuButton(label="⋯", tooltip_text="change or remove this test")
        pop = Gtk.Popover()
        box = padded(vbox(6))
        box.append(label("this test", "b"))
        if not own:
            box.append(label(f"from {t.get('src') or 'WebUntis'}: changed only here", "dim"))
        title = Gtk.Entry(text=t["title"], placeholder_text="name, e.g. Mathe SA", width_chars=28)
        day = Gtk.Entry(text=t["date"], placeholder_text="2027-01-14, 14.1. or fri", width_chars=16)
        subj = Gtk.DropDown.new_from_strings(["…"])
        note = Gtk.Entry(text=t.get("note") or "", placeholder_text="a note: room, time, what comes")
        msg = label("", "warn", wrap=True)
        msg.set_max_width_chars(30)
        subs = []

        def fill_subjects():
            subs[:] = sorted(set(self.topics) | ({t["subject"]} if t["subject"] else set()))
            set_strings(subj, ["(none)"] + subs)
            subj.set_selected(subs.index(t["subject"]) + 1 if t["subject"] in subs else 0)

        def save(*_):
            if not title.get_text().strip() or not day.get_text().strip():
                return msg.set_text("a name and a day")
            i = subj.get_selected()
            args = ["test", "edit", t["key"], f"--title={title.get_text().strip()}", f"--date={day.get_text().strip()}", f"--note={note.get_text().strip()}"]
            if 0 < i <= len(subs):
                args.append(f"--subject={subs[i - 1]}")
            self.run_then(args, lambda: (pop.popdown(), (after or self.load_planner)()), msg.set_text)

        def rm():
            if gone.get_label() != "really?":
                return gone.set_label("really?")
            pop.popdown()
            self.run_then(["test", "rm", t["key"]], after or self.load_planner)

        for e in (title, day, note):
            e.connect("activate", save)
        gone = button("remove this test" if own else "hide this test", rm, "out of the calendar and the plan" if own else "out of the plan; WebUntis keeps it", "destructive")
        for lb, w in (("name", title), ("day", day), ("subject", subj), ("note", note)):
            r = hbox(8)
            x = label(lb, "dim")
            x.set_width_chars(7)
            r.append(x)
            w.set_hexpand(True)
            r.append(w)
            box.append(r)
        for w in (button("save", save, None, "go"), msg, Gtk.Separator(), gone):
            box.append(w)
        pop.set_child(box)
        pop.connect("show", lambda *_: (gone.set_label("remove this test" if own else "hide this test"), msg.set_text(""), self.with_topics(fill_subjects, False), title.grab_focus()))
        mb.set_popover(pop)
        return mb

    # ------------------------------------------------------ a test's page --
    # A conversation with Claude about the test, beside what is chosen for it: Claude finds the material (it opens eduvidual's files and
    # the books' pages itself), and what it settles on is the material column; then it explains and quizzes. `learn prepare chat <key> --live`.
    ts_key = ""
    ts = None
    ts_talks = {}  # a test's key: {log, asking (the answer on its way), pics (for the next message), loaded}
    ts_off = {}  # a test's key: the material you unticked (file urls, "book|from" of pages)
    ts_narrow = None

    def page_test(self):
        outer = vbox(10)
        bar = hbox(10)
        bar.append(button("‹ Planner", lambda: self.go("planner"), "all tests (Escape)"))
        self.ts_head = hbox(10, hexpand=True)
        bar.append(self.ts_head)
        self.ts_side_btn = Gtk.ToggleButton(label="material ›", active=True, tooltip_text="what is chosen for the test, its topics and steps, beside the chat")
        self.ts_side_btn.connect("toggled", lambda b: (self.ts_reveal.set_visible(b.get_active()), self.ts_paned.set_position(100000)))
        bar.append(self.ts_side_btn)
        self.ts_menu = Gtk.Box()
        bar.append(self.ts_menu)
        outer.append(bar)
        chat = vbox(8, hexpand=True)
        self.ts_list = vbox(10)
        for s_ in ("start", "end"):
            getattr(self.ts_list, f"set_margin_{s_}")(4)
        self.ts_sc = scrolled(self.ts_list)
        chat.append(self.ts_sc)
        self.ts_chips = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, column_spacing=6, row_spacing=6)
        chat.append(self.ts_chips)
        self.ts_pics = hbox(6)
        chat.append(self.ts_pics)
        row = hbox(8)
        self.ts_entry = text_view()
        self.ts_entry.set_size_request(-1, 64)
        self.ts_entry.set_vexpand(False)
        self.ts_entry.set_hexpand(True)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.ts_key_pressed)
        self.ts_entry.add_controller(keys)
        row.append(self.ts_entry)
        side = vbox(6, valign=Gtk.Align.END)
        self.ts_send_btn = button("send", lambda: self.ts_send(), "Enter sends, Shift+Enter is a new line", "go")
        side.append(self.ts_send_btn)
        side.append(button("🖼", self.ts_attach, "add a photo, a screenshot or a file for Claude to read (Ctrl+V pastes a picture)"))
        row.append(side)
        chat.append(row)
        self.ts_side = vbox(12)
        sc = scrolled(self.ts_side)
        sc.set_size_request(340, -1)
        self.ts_reveal = sc
        # the chat takes the room; the material column keeps its least width (drag the line between them for more), whatever is in it
        self.ts_paned = Gtk.Paned(start_child=chat, end_child=sc, resize_start_child=True, resize_end_child=False,
                                  shrink_start_child=False, shrink_end_child=False, vexpand=True, position=100000)
        outer.append(self.ts_paned)
        return outer

    def ts_width(self, w):
        """A narrow window: the chat alone, the material behind its button."""
        narrow = w < 1050
        if narrow != self.ts_narrow:
            self.ts_narrow = narrow
            self.ts_side_btn.set_active(not narrow)

    def open_test(self, key):
        """A test's page; what you had typed to another test's chat waits there for you."""
        if self.ts_key and self.ts_key != key:
            self.ts_talk(self.ts_key)["draft"] = tv_text(self.ts_entry)
            self.ts_entry.get_buffer().set_text(self.ts_talk(key).get("draft", ""))
        self.ts_key, self.ts = key, None
        self.go("test")

    def load_test(self):
        if not self.ts_key:  # learn app test, Ctrl+K: the next test
            return json_async(["planner"], lambda d: (setattr(self, "ts_key", next((t["key"] for t in (d or {}).get("tests") or [] if t["subject"]), "")),
                                                      self.load_test() if self.ts_key else self.go("planner")))
        if not self.ts:
            clear(self.ts_side)
            clear(self.ts_list)
            clear(self.ts_head)
            self.ts_list.append(label("…", "dim"))

        def done(d):
            if self.stack.get_visible_child_name() == "test" and d and d.get("key") == self.ts_key:
                self.ts = d
                self.fill_test()

        json_async(["test", self.ts_key], done, lambda m: (clear(self.ts_list), self.ts_list.append(label(m, "warn", wrap=True))))

    def fill_test(self):
        t = self.ts
        if not t:
            return
        self.title.set_text(t["title"])
        self.subtitle.set_text(f"{nice(t['date'])}  ·  " + ("today" if t["days"] <= 0 else "tomorrow" if t["days"] == 1 else f"in {t['days']} days"))
        clear(self.ts_menu)
        self.ts_menu.append(self.pl_test_menu(t, lambda: self.go("planner")))
        clear(self.ts_head)
        self.ts_head.append(pill("today" if t["days"] <= 0 else "tomorrow" if t["days"] == 1 else f"{t['days']} days", "down" if t["days"] <= 3 else "warn" if t["days"] <= 7 else ""))
        if t["subject"]:
            self.ts_head.append(label("ready", "dim"))
            self.ts_head.append(Gtk.ProgressBar(fraction=(t["ready"] or 0) / 100, hexpand=True, valign=Gtk.Align.CENTER))
            self.ts_head.append(label("–" if t["ready"] is None else f"{t['ready']}%", "b", level(t["ready"])))
        self.ts_fill_side(t)
        tk = self.ts_talk(t["key"])
        if tk["loaded"]:
            return self.ts_fill_chat()
        self.ts_fill_chat()

        def got(ok, out, _err):
            try:
                log = json.loads(out)["log"] if ok else []
            except (ValueError, KeyError):
                log = []
            tk["log"], tk["loaded"] = [m for m in log if isinstance(m, dict)] + tk["log"], True
            if self.ts_key == t["key"]:
                self.ts_fill_chat()

        learn_async(["prepare", "log", t["key"], "--json"], got)

    # ---- the side: today, the material, the topics, what was made, the steps
    def ts_fill_side(self, t):
        clear(self.ts_side)
        if t.get("note"):
            self.ts_side.append(self.panel("", label(t["note"], "dim", wrap=True)))
        if not t["subject"]:
            self.ts_side.append(self.panel("", label("No subject of yours is in its name: give it one (⋯ › subject), then everything for it is here.", "warn", wrap=True)))
            return
        self.ts_side.append(self.ts_now(t))
        self.ts_side.append(self.ts_material(t))
        self.ts_side.append(self.ts_topics(t))
        self.ts_side.append(self.ts_have(t))
        self.ts_side.append(self.ts_steps(t))

    def ts_now(self, t):
        """Today's step and the ways to prepare for the whole test."""
        s_, v = t["subject"], vbox(8)
        v.append(section("prepare"))
        r = t.get("ready")
        if r:  # what you would remember on the day without more study (L.readiness)
            v.append(label(f"{r['pct']}% of its {r['cards']} cards you would remember on the day"
                           + (f"; review the {r['need']} weakest to reach {r['target']}%" if r["need"] else ", enough"),
                           "up" if not r["need"] else "warn" if r["pct"] >= 50 else "down", wrap=True))
        today = [st for st in t["steps"] if not st["in"]]
        if today:
            st = today[0]
            names = {x["slug"]: x["name"] for x in t["rows"]}
            bt = button("▶ today: " + st["say"] + (f": {names.get(st['topic'], st['topic'])}" if st["topic"] else ""), lambda: self.test_step(t, st),
                        "today's step for this test", "go")
            bt.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            v.append(bt)
        tools = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=2, min_children_per_line=2, column_spacing=6, row_spacing=6, homogeneous=True)
        for text, cb, tip in (("its cards", lambda: self.start_review(s_, True), "every card of the subject, due or not, the weakest first"),
                              ("practice test", lambda: self.bg(["sheet", s_], "Claude is writing a practice test (it opens as a PDF)…"), "a sheet like the test, with solutions"),
                              ("blurt", lambda: self.goto_write(s_), "write everything you remember, then Claude marks the gaps"),
                              ("quiz me", lambda: self.ts_send(self.ts_say(t, "quiz")), "Claude asks, here in the chat, one question at a time")):
            tools.append(button(text, cb, tip))
        v.append(tools)
        return self.panel("", v)

    def ts_material(self, t):
        """What Claude (or you) chose to study from: ticked goes into the cards and the practice test."""
        k, kit, v = t["key"], t.get("kit") or {}, vbox(6)
        v.append(section("material"))
        if k in self.pl_busy:
            r = hbox(8)
            r.append(Gtk.Spinner(spinning=True))
            r.append(label(self.pl_busy[k], "acc", wrap=True, hexpand=True))
            v.append(r)
            return self.panel("", v)
        off = self.ts_off.setdefault(k, set())
        if kit.get("say"):
            say = rich(kit["say"], "dim")
            say.set_lines(5)
            say.set_ellipsize(Pango.EllipsizeMode.END)
            say.set_tooltip_text(kit["say"])
            v.append(say)
        if not kit.get("files") and not kit.get("pages"):
            v.append(label("Nothing chosen yet. Tell Claude in the chat what comes, or let it look: it goes through eduvidual, your homework "
                           "and the school books and opens what it needs.", "dim", wrap=True))
            v.append(button("find the material", lambda: self.ts_send(self.ts_say(t, "find")), "Claude looks through everything you have for this subject", "go"))

        def tick(what, name, why, opener):
            r = hbox(6)
            c = Gtk.CheckButton(active=what not in off, tooltip_text="into the cards and the practice test")
            c.connect("toggled", lambda c: off.discard(what) if c.get_active() else off.add(what))
            r.append(c)
            col = vbox(0, hexpand=True)
            col.append(ell(label(name), 30))
            if why:
                col.append(ell(label(why, "dim"), 34))
            col.set_tooltip_text(f"{name}\n{why}" if why else name)
            r.append(col)
            r.append(button("open", opener))
            v.append(r)

        for f in kit.get("files") or []:
            tick(f["url"], f["name"], f.get("why", ""), lambda f=f: self.ed_get(f, "get", lambda p: subprocess.Popen(["xdg-open", p], start_new_session=True)))
        for p in kit.get("pages") or []:
            tick(f"{p['book']}|{p['from']}", f"{p['title'][:40]}, S. {p['label']}", p.get("why", ""), lambda p=p: (self.go("books"), self.open_book(p["book"], p["from"])))
        own = self.pl_own.setdefault(k, [])
        for path in own:
            r = hbox(6)
            r.append(ell(label("+ " + os.path.basename(path), hexpand=True), 34))
            r.append(button("✕", lambda path=path: (own.remove(path), self.pl_redraw()), "not into the cards"))
            v.append(r)
        bar = hbox(6)
        if kit.get("files") or kit.get("pages") or own:
            mk = button("make cards + practice test", lambda: self.ts_make(t), "from what is ticked; a few minutes, and you choose which cards to keep", "go")
            mk.set_hexpand(True)
            bar.append(mk)
        bar.append(button("add files…", lambda: self.kit_own(own), "photos of handouts, your notes, a PDF: into the cards"))
        v.append(bar)
        return self.panel("", v)

    def ts_topics(self, t):
        s_, v = t["subject"], vbox(6)
        th = hbox(8)
        th.append(section("topics"))
        th.append(Gtk.Box(hexpand=True))
        th.append(self.pl_topics_button(t))
        v.append(th)
        if t["guess"]:
            v.append(label("A guess (what class does, or your weakest): choose them, or tell Claude what comes.", "warn", wrap=True))
        for x in t["rows"]:
            w = f"{s_}/{x['slug']}"
            row = hbox(6)
            row.append(pill("new" if x["m"] is None else f"{x['m']}%", level(x["m"])))
            nm = ell(label(x["name"], hexpand=True), 26)
            nm.set_tooltip_text(x["name"] + (f"  ·  {x['cards']} cards" if x.get("cards") else "  ·  no cards yet"))
            row.append(nm)
            acts = [("ask in the chat", lambda x=x: self.ts_send(self.ts_say(t, "topic", x["name"])), "Claude explains it and asks you, here"),
                    ("learn it", lambda w=w: self.practice("pretest", w), "guess first, then read: it sticks better"),
                    ("blurt", lambda w=w: self.goto_write(w), "write what you remember"),
                    ("a sheet", lambda w=w: self.bg(["sheet", w], "Claude is writing the sheet (it opens as a PDF)…"), "exercises with solutions")]
            if x.get("cards"):
                acts.insert(1, ("its cards", lambda w=w: self.start_review(w, True), "its cards, due or not"))
            row.append(menu_button("learn", "ways to learn it", acts))
            v.append(row)
        return self.panel("", v)

    def ts_steps(self, t):
        """The schedule up to the day, each step to do now."""
        v = vbox(6)
        v.append(section("up to the day"))
        if not t["steps"]:
            v.append(label("nothing to do: choose its topics", "dim"))
        names = {x["slug"]: x["name"] for x in t["rows"]}
        for st in t["steps"]:
            row = hbox(8)
            lb = label("today" if not st["in"] else "tomorrow" if st["in"] == 1 else nice(st["day"]), "acc" if not st["in"] else "dim")
            lb.set_width_chars(10)
            row.append(lb)
            what = st["say"] + (f": {names.get(st['topic'], st['topic'])}" if st["topic"] else "")
            row.append(ell(label(what, hexpand=True), 26))
            row.set_tooltip_text(what)
            row.append(button("▶", lambda st=st: self.test_step(t, st), "do it now"))
            v.append(row)
        return self.panel("", v)

    def ts_have(self, t):
        """What there is for it already: what you made for it, cards waiting to be kept, the subject's homework."""
        v = vbox(6)
        v.append(section("made for it"))
        heads = (f"Für {t['title']}", f"For {t['title']}")
        waiting = sum(len(d["cards"]) for d in self.drafts() if d.get("subject") == t["subject"] and str(d.get("heading", "")).startswith(heads))
        if waiting:
            r = hbox(8)
            r.append(label(f"{waiting} drafted cards wait", "acc", hexpand=True))
            r.append(button("keep the good ones", lambda: self.go("draft"), None, "go"))
            v.append(r)
        for e in t["made"]:
            r = hbox(8)
            r.append(pill(e["kind"], {"exams": "down", "sheets": "acc", "essays": "warn"}.get(e["kind"], "")))
            r.append(ell(label(os.path.splitext(e["name"])[0], hexpand=True), 26))
            p = e["path"]
            r.append(button("open", lambda p=p: subprocess.Popen(["xdg-open", p], start_new_session=True) if p.endswith(".pdf") else edit_file(p)))
            v.append(r)
        if not waiting and not t["made"]:
            v.append(label("nothing yet: practice tests, sheets and blurts for it show up here", "dim", wrap=True))
        if t["homework"]:
            v.append(section("homework in " + t["subject"]))
            for h in t["homework"]:
                r = hbox(8)
                r.append(pill("late" if h["days"] < 0 else "today" if h["days"] == 0 else f"{h['days']} d", "down" if h["days"] <= 0 else ""))
                r.append(ell(label(" ".join((h.get("title") or h.get("text") or h.get("show") or "").split()), hexpand=True), 26))
                r.append(button("open", lambda: self.go("homework")))
                v.append(r)
        return self.panel("", v)

    def ts_make(self, t):
        kit, off, own = t.get("kit") or {}, self.ts_off.get(t["key"], set()), self.pl_own.get(t["key"], [])
        self.kit_make(t, [f["url"] for f in kit.get("files") or [] if f["url"] not in off],
                      [i for i, p in enumerate(kit.get("pages") or []) if f"{p['book']}|{p['from']}" not in off], own)

    def ts_do(self, t, x):
        """A thing to do that Claude offered in the chat: {do, topic}."""
        w = f"{t['subject']}/{x['topic']}" if x.get("topic") else t["subject"]
        if x["do"] == "make":
            if not (t.get("kit") or {}).get("files") and not (t.get("kit") or {}).get("pages") and not self.pl_own.get(t["key"]):
                return self.say("nothing is chosen to make them from yet")
            self.ts_make(t)
        elif x["do"] == "cards":
            self.start_review(w, True)
        elif x["do"] == "blurt":
            self.goto_write(w)
        elif x["do"] == "sheet":
            self.bg(["sheet", w], "Claude is writing the sheet (it opens as a PDF)…")
        elif x["do"] == "learn":
            self.practice("pretest", w)

    def ts_cards(self, t):
        """Cards from what was said in the conversation: they wait on the drafts page."""
        log = [m for m in self.ts_talk(t["key"])["log"] if not m.get("err")]
        if len(log) < 2:
            return self.say("talk first: the cards come from the conversation")
        text = "\n\n".join(f"{'Student' if m['who'] == 'me' else 'Tutor'}: {m['text']}" for m in log[-40:])
        self.draft(["cards", "-", t["subject"], "12"], "Claude is making cards from the conversation…", text)

    # ---- the conversation
    def ts_talk(self, k):
        return self.ts_talks.setdefault(k, {"log": [], "asking": None, "pics": [], "loaded": False})

    def ts_say(self, t, what, topic=""):
        """What a button says in the chat, in the subject's language."""
        de = t.get("lang") == "de"
        return {"find": "Such du das Material für den Test: Was kommt, und woraus lerne ich?" if de else "Find the material for the test: what comes, and what do I study from?",
                "quiz": "Frag mich zum Stoff des Tests ab, eine Frage nach der anderen." if de else "Quiz me on what the test covers, one question at a time.",
                "plan": "Wie soll ich mich bis zum Test vorbereiten? Mach mir einen kurzen Plan." if de else "How should I prepare until the test? A short plan.",
                "gaps": "Was kann ich noch nicht gut genug für den Test?" if de else "What am I not good enough at yet for this test?",
                "topic": f"Erklär mir kurz {topic} und frag mich dann dazu ab." if de else f"Explain {topic} briefly, then quiz me on it."}[what]

    def ts_fill_chat(self):
        t = self.ts
        if not t:
            return
        tk = self.ts_talk(t["key"])
        clear(self.ts_list)
        if not tk["log"] and not tk["asking"]:
            self.ts_list.append(self.ts_bubble({"who": "ai", "text": self.ts_hello(t)}))
        for m in tk["log"]:
            self.ts_list.append(self.ts_bubble(m))
        a = tk["asking"]
        if a:
            self.ts_list.append(self.ts_bubble({"who": "me", "text": a["q"], "images": a["images"]}))
            bub = self.ts_bubble({"who": "ai", "text": a["text"]})
            a["lb"] = bub.get_first_child()
            a["lb"].set_visible(bool(a["text"]))
            row = hbox(8)
            row.append(Gtk.Spinner(spinning=True))
            a["st"] = label(a["status"], "dim")
            row.append(a["st"])
            bub.append(row)
            self.ts_list.append(bub)
        self.ts_fill_chips()
        self.ts_fill_pics()
        self.ts_busy_look()
        self.ts_end()

    def ts_hello(self, t):
        """The first bubble, before anything was said: what Claude can do here."""
        has = bool((t.get("kit") or {}).get("files") or (t.get("kit") or {}).get("pages"))
        if t.get("lang") == "de":
            when = "heute" if t["days"] <= 0 else "morgen" if t["days"] == 1 else f"in {t['days']} Tagen"
            return (f"**{t['title']}** ist {when}. " + ("Was du lernen sollst, habe ich schon herausgesucht (rechts). Frag mich dazu, oder ich frag dich ab." if has else
                    "Was kommt? Sag mir, was die Lehrerin oder der Lehrer gesagt hat, oder füg ein Foto vom Stoff ein (Strg+V). Ich kann auch selbst "
                    "suchen: eduvidual, deine Hausübungen und die Schulbücher durchgehen, öffnen, was passt, und auswählen, woraus du lernst."))
        when = "today" if t["days"] <= 0 else "tomorrow" if t["days"] == 1 else f"in {t['days']} days"
        return (f"**{t['title']}** is {when}. " + ("I have found what to study from already (on the right): ask me about it, or let me quiz you." if has else
                "What comes? Tell me what the teacher said, or paste a photo of the Stoff (Ctrl+V). Or I look myself: I go through eduvidual, "
                "your homework and the school books, open what fits and choose what to study from."))

    def ts_bubble(self, m):
        me = m["who"] == "me"
        b = vbox(4)
        b.add_css_class("bubble")
        b.add_css_class("me" if me else "ai")
        b.set_halign(Gtk.Align.END if me else Gtk.Align.START)
        if me:
            lb = label(m["text"], wrap=True)
            lb.set_selectable(True)
            lb.set_focusable(False)
        else:
            lb = rich(m["text"], "warn" if m.get("err") else "")
        lb.set_max_width_chars(70)
        b.append(lb)
        if m.get("images"):
            b.append(self.ts_thumbs(m["images"]))
        if m.get("read"):
            r = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, column_spacing=4, row_spacing=4)
            for x in m["read"]:
                r.append(self.ts_ref(x))
            b.append(r)
        for x in m.get("scores") or []:
            r = hbox(6)
            r.set_tooltip_text("counts for how well you know the topic, and so for how ready you are")
            r.append(pill(f"{x['score']}%", level(x["score"])))
            r.append(label(f"{x.get('name') or x['topic']}" + (f"  ·  {x['of']}" if x.get("of") else ""), "dim", wrap=True, hexpand=True))
            b.append(r)
        if m.get("kit"):
            r = hbox(6)
            r.append(pill("material chosen", "up"))
            r.append(label("beside the chat", "dim", wrap=True))
            b.append(r)
        return b

    def ts_thumbs(self, paths):
        """Pictures as small pictures (click: open), other files by name."""
        r = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, column_spacing=6, row_spacing=6)
        for p in paths:
            try:  # scaled once: a picture's natural size would be the photo's own
                child = Gtk.Picture.new_for_paintable(Gdk.Texture.new_for_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(p, 160, 120, True)))
            except GLib.Error:
                child = label("📄 " + os.path.basename(p))
            bt = Gtk.Button(child=child, css_classes=["flat"], tooltip_text=os.path.basename(p))
            bt.connect("clicked", lambda *_, p=p: subprocess.Popen(["xdg-open", p], start_new_session=True))
            r.append(bt)
        return r

    def ts_ref(self, x):
        """What Claude opened, as a link: a book's page opens in Books, a file of eduvidual as itself."""
        if isinstance(x, str):
            return label(x, "dim")
        if x.get("book"):
            bt = button("📖 " + x["name"], lambda: (self.go("books"), self.open_book(x["book"], x["n"])), "Claude read this page: open it in Books")
        else:
            bt = button("📄 " + x["name"], lambda: self.ed_get(x, "get", lambda p: subprocess.Popen(["xdg-open", p], start_new_session=True)), "Claude read this file: open it")
        bt.add_css_class("chip")
        bt.add_css_class("flat")
        bt.get_child().set_ellipsize(Pango.EllipsizeMode.END)
        bt.get_child().set_max_width_chars(30)
        return bt

    def ts_fill_chips(self):
        clear(self.ts_chips)
        t, tk = self.ts, self.ts_talk(self.ts["key"])
        if tk["asking"] or not t["subject"]:
            return
        last = next((m for m in reversed(tk["log"]) if m["who"] == "ai"), None)
        de = t.get("lang") == "de"
        short = {"find": "Such das Material" if de else "Find the material", "plan": "Mach mir einen Plan" if de else "Make me a plan",
                 "quiz": "Frag mich ab" if de else "Quiz me", "gaps": "Was fehlt mir noch?" if de else "What am I missing?"}
        starts = ("find", "plan", "quiz") if not (t.get("kit") or {}).get("files") and not (t.get("kit") or {}).get("pages") else ("quiz", "gaps", "plan")
        ideas = (last or {}).get("next") or ([self.ts_say(t, w) for w in starts] if not last else [])
        names = {x["slug"]: x["name"] for x in t["rows"]}
        for x in ideas:
            if isinstance(x, dict):  # a thing to do, offered by Claude
                c = button("▶ " + x.get("label", x["do"]), lambda x=x: self.ts_do(t, x), f"{x['do']}" + (f": {names.get(x['topic'], x['topic'])}" if x.get("topic") else ""))
                c.add_css_class("claude")
            else:
                c = button(next((v for k, v in short.items() if self.ts_say(t, k) == x), x), lambda x=x: self.ts_send(x), x)
            c.add_css_class("chip")
            c.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            c.get_child().set_max_width_chars(48)
            self.ts_chips.append(c)
        if sum(m["who"] == "ai" and not m.get("err") for m in tk["log"]) >= 2:
            c = button("cards from this chat", lambda: self.ts_cards(t), "Claude turns what was said into cards; you choose which to keep")
            c.add_css_class("chip")
            c.add_css_class("flat")
            self.ts_chips.append(c)
        if tk["log"]:
            c = button("new conversation", self.ts_forget, "Claude forgets this conversation; what is chosen for the test stays")
            c.add_css_class("chip")
            c.add_css_class("flat")
            self.ts_chips.append(c)

    def ts_fill_pics(self):
        clear(self.ts_pics)
        pics = self.ts_talk(self.ts["key"])["pics"] if self.ts else []
        for p in pics:
            self.ts_pics.append(label("🖼 " + os.path.basename(p), "dim"))
            self.ts_pics.append(button("✕", lambda p=p: (pics.remove(p), self.ts_fill_pics()), "not with the message"))
        self.ts_pics.set_visible(bool(pics))

    def ts_busy_look(self):
        busy = bool(self.ts and self.ts_talk(self.ts["key"])["asking"])
        self.ts_send_btn.set_label("stop" if busy else "send")
        self.ts_send_btn.set_tooltip_text("stop Claude's answer: your message goes back into the field" if busy else "Enter sends, Shift+Enter is a new line")

    def ts_end(self):
        adj = self.ts_sc.get_vadjustment()
        GLib.timeout_add(60, lambda: (adj.set_value(adj.get_upper()), False)[1])  # once the new text has its height

    def ts_key_pressed(self, _c, kv, _code, st):
        if kv in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not st & Gdk.ModifierType.SHIFT_MASK:
            self.ts_send()
            return True
        if kv in (Gdk.KEY_v, Gdk.KEY_V) and st & Gdk.ModifierType.CONTROL_MASK:
            return self.ts_paste()
        return False

    def ts_send(self, text=None):
        t = self.ts
        if not t or not t["subject"]:
            return
        tk = self.ts_talk(t["key"])
        if tk["asking"]:
            if text is None:
                self.ts_stop()
            return
        msg = (text or tv_text(self.ts_entry)).strip()
        pics = list(tk["pics"])
        if not msg and not pics:
            return self.ts_entry.grab_focus()
        if text is None:
            self.ts_entry.get_buffer().set_text("")
        tk["pics"] = []
        a = {"key": t["key"], "q": msg or "(a picture)", "images": pics, "text": "", "status": "going through your material…", "res": None, "typed": text is None}
        tk["asking"] = a
        a["proc"] = learn_lines(["prepare", "chat", t["key"], "--live"], json.dumps({"msg": msg, "images": pics}),
                                lambda d: self.ts_line(a, d), lambda err: self.ts_done(a, err))
        self.ts_fill_chat()

    def ts_line(self, a, d):
        if "reply" in d:
            a["res"] = d
            return
        a["text"], a["status"] = d.get("text", a["text"]), d.get("status", "writing…")
        if self.ts_talk(a["key"])["asking"] is a and self.ts and self.ts["key"] == a["key"] and a.get("lb"):
            adj = self.ts_sc.get_vadjustment()
            low = adj.get_value() + adj.get_page_size() > adj.get_upper() - 60  # follow it, unless you scrolled up to read
            a["st"].set_text(a["status"])
            set_rich(a["lb"], a["text"])
            a["lb"].set_visible(bool(a["text"]))
            if low:
                self.ts_end()

    def ts_done(self, a, err):
        tk = self.ts_talk(a["key"])
        if tk["asking"] is not a:
            return  # stopped
        tk["asking"] = None
        d = a["res"]
        me = {"who": "me", "text": a["q"], **({"images": a["images"]} if a["images"] else {})}
        if d:
            tk["log"] += [me, {"who": "ai", "text": d["reply"], "next": d.get("next") or [], "read": d.get("read") or [], "kit": bool(d.get("kit")), "scores": d.get("scores") or []}]
        else:
            why = (err.splitlines() or ["learn stopped"])[-1].replace("learn: ", "")[:300]
            tk["log"] += [me, {"who": "ai", "text": f"(no answer: {why})", "err": True}]
            if a["typed"] and not tv_text(self.ts_entry).strip() and self.ts and self.ts["key"] == a["key"]:
                self.ts_entry.get_buffer().set_text(a["q"])
        if self.ts and self.ts["key"] == a["key"] and self.stack.get_visible_child_name() == "test":
            if d and d.get("kit"):
                self.say("Claude chose the material: it is beside the chat")
                self.ts_off.pop(a["key"], None)
            if d and (d.get("kit") or d.get("scores")):
                self.load_test()  # the material, the topics, how ready you are
            self.ts_fill_chat()

    def ts_stop(self):
        tk = self.ts_talk(self.ts["key"])
        a = tk["asking"]
        if not a:
            return
        tk["asking"] = None
        a["proc"].send_signal(signal.SIGINT)  # learn then stops claude too
        tk["pics"] = a["images"] + tk["pics"]
        if a["typed"] and not tv_text(self.ts_entry).strip():
            self.ts_entry.get_buffer().set_text(a["q"])
        self.ts_fill_chat()

    def ts_forget(self):
        t = self.ts
        tk = self.ts_talk(t["key"])
        if tk["asking"]:
            return
        tk["log"] = []
        self.ts_fill_chat()
        learn_async(["prepare", "forget", t["key"], "--json"], lambda *_: None)

    def ts_paste(self):
        """Ctrl+V in the chat's field: a picture in the clipboard (a photo of the Stoff, a screenshot of the teacher's message) goes with
        the next message; text is pasted as always."""
        clip = self.get_clipboard()
        if not clip.get_formats().contain_gtype(Gdk.Texture) or not self.ts:
            return False
        k = self.ts["key"]

        def got(c, res):
            try:
                tex = c.read_texture_finish(res)
            except GLib.Error as e:
                return self.say(f"no picture: {e.message}")
            if tex is None:
                return self.say("no picture in the clipboard")
            os.makedirs(STOFF, exist_ok=True)
            path = os.path.join(STOFF, f"{k.replace('/', '-').replace('|', '-')}-{dt.datetime.now():%Y%m%d-%H%M%S}.png")
            tex.save_to_png(path)
            self.ts_talk(k)["pics"].append(path)
            self.ts_fill_pics()

        clip.read_texture_async(None, got)
        return True

    def ts_attach(self):
        """Files for Claude to read with the next message: copied where it may read them."""
        if not self.ts:
            return
        k = self.ts["key"]
        dlg = Gtk.FileDialog(title="for Claude: a photo of the Stoff, a screenshot, a PDF")

        def done(d, res):
            try:
                fl = d.open_multiple_finish(res)
            except GLib.Error:
                return
            os.makedirs(STOFF, exist_ok=True)
            for i in range(fl.get_n_items()):
                p = fl.get_item(i).get_path()
                if p and os.path.isfile(p):
                    to = os.path.join(STOFF, f"{dt.datetime.now():%Y%m%d-%H%M%S}-{os.path.basename(p)}")
                    shutil.copyfile(p, to)
                    self.ts_talk(k)["pics"].append(to)
            self.ts_fill_pics()

        dlg.open_multiple(self, None, done)

    # -------------------------------------------------- what a test needs --
    def kit_own(self, own):
        dlg = Gtk.FileDialog(title="for this test: photos, notes, PDFs")

        def done(d, res):
            try:
                fl = d.open_multiple_finish(res)
            except GLib.Error:
                return
            own.extend(p for i in range(fl.get_n_items()) if (p := fl.get_item(i).get_path()) and p not in own)
            self.pl_redraw()

        dlg.open_multiple(self, None, done)

    def pl_redraw(self):
        """The test's page or the Planner, whichever shows (the material is on the test's page)."""
        if self.stack.get_visible_child_name() == "test":
            if self.ts:
                self.ts_fill_side(self.ts)
        else:
            self.fill_planner()

    def kit_run(self, t, msg, args, given, then):
        self.pl_busy[t["key"]] = msg
        self.pl_redraw()

        def done(ok, out, err):
            self.pl_busy.pop(t["key"], None)
            try:
                d = json.loads(out) if ok else None
            except ValueError:
                d = None
            if d is None:
                self.say((err or out).strip().replace("learn: ", "").splitlines()[-1][:250] if (err or out).strip() else "no answer")
            else:
                then(d)
            self.pl = None  # shown anew also when nothing in it changed
            if self.stack.get_visible_child_name() == "planner":
                self.load_planner()
            elif self.stack.get_visible_child_name() == "test":
                self.load_test()

        learn_async(["prepare", *args, "--json"], done, stdin=given)

    def kit_make(self, t, files, pages, own):
        if not files and not pages and not own:
            return self.say("tick something first, or add files")

        def made(d):
            self.save_drafts(self.drafts() + d["drafts"])
            self.draft_button()
            n = sum(len(x["cards"]) for x in d["drafts"])
            subprocess.Popen(["xdg-open", d["pdf"]], start_new_session=True)
            if self.stack.get_visible_child_name() in ("planner", "test"):
                self.go("draft")
            self.say(f"{n} cards drafted: keep the good ones (Cards › drafts). The practice test is in the Library")

        self.kit_run(t, "Claude is making cards and a practice test, a few minutes…", ["make"], json.dumps({"key": t["key"], "files": files, "pages": pages, "own": own}), made)

    def test_step(self, t, st):
        w = f"{t['subject']}/{st['topic']}" if st["topic"] else t["subject"]
        if st["do"] == "cram":
            self.start_review(w, True)
        elif st["do"] == "learn":
            self.practice("pretest", w)
        elif st["do"] == "sheet":
            self.bg(["sheet", w], "Claude is writing the sheet (it opens as a PDF)…")
        else:
            self.goto_write(w)

    def pl_topics_button(self, t):
        mb = Gtk.MenuButton(label="choose", tooltip_text="which topics does the test cover?")
        pop = Gtk.Popover()
        box = padded(vbox(6))
        checks = {}

        def fill(*_):
            self.with_topics(fill_now, False)

        def fill_now():
            clear(box)
            checks.clear()
            lst = vbox(2)
            for r in self.topics.get(t["subject"], []):
                c = Gtk.CheckButton(label=r["name"], active=r["slug"] in ([] if t["guess"] else [x["slug"] for x in t["rows"]]))
                checks[r["slug"]] = c
                lst.append(c)
            sc = scrolled(lst)
            sc.set_size_request(380, 320)
            box.append(sc)
            box.append(button("save", save, None, "go"))

        def save():
            pop.popdown()
            step_async(["topics"], {"key": t["key"], "topics": [k for k, c in checks.items() if c.get_active()]},
                       lambda _r: (self.say("the schedule follows; today's plan takes it in with ⋯ › plan again"),
                                   self.load_test() if self.stack.get_visible_child_name() == "test" else self.load_planner()), self.say)

        pop.set_child(box)
        pop.connect("show", fill)
        mb.set_popover(pop)
        return mb

    # ----------------------------------------------------------- timetable --
    def pl_timetable(self):
        if self.pl["school"]["on"]:
            return self.un_week()
        self.pl_body.append(self.un_connect())
        self.pl_body.append(label("Or by hand: your subjects per day, in any order. After school Today asks what you did in each, and the plan prepares what comes next.",
                                  "dim", wrap=True))
        tt = self.pl["timetable"]
        if not self.topics:  # the subjects first: it comes again then
            return self.with_topics(lambda: self.pl_tab == "timetable" and self.fill_planner(), False)
        subjects = [s for s in self.topics if s not in ("quant", "coding")]
        cols = Gtk.Box(spacing=10, homogeneous=True)
        for did, name in DAYS:
            day = vbox(4)
            mine = tt.get(did) or []
            for s_ in subjects:
                b = Gtk.ToggleButton(label=s_, active=s_ in mine)
                b.connect("toggled", lambda b, did=did, s_=s_: self.set_lesson(did, s_, b.get_active()))
                day.append(b)
            cols.append(self.panel(name, day))
        self.pl_body.append(cols)

    def set_lesson(self, did, s_, on):
        day = self.pl["timetable"].setdefault(did, [])
        if on and s_ not in day:
            day.append(s_)
        elif not on and s_ in day:
            day.remove(s_)
        days, self.pl_saving = self.pl["timetable"], (token := object())  # once, after the last click

        def save():
            if self.pl_saving is token:
                step_async(["timetable"], {"days": days}, lambda _r: self.say("timetable saved"), self.say)
            return False

        GLib.timeout_add(500, save)

    # --------------------------------------------------------------- goals --
    def pl_goals(self):
        form = hbox(6)
        kinds = [k for k in SAY if not (SPACE[0] == "school" and k in ("questions", "problems")) and not (SPACE[0] == "quant" and k == "begun")]
        kind = Gtk.DropDown.new_from_strings([SAY[k] for k in kinds])
        of = Gtk.DropDown.new_from_strings(["…"])
        if not self.topics:
            return self.with_topics(lambda: self.pl_tab == "goals" and self.fill_planner(), False)
        names = list(self.topics)
        set_strings(of, ([""] if not SPACE[0] else []) + [x for x in ("school", "quant") if SPACE[0] in ("", x)] + [n for n in names if n != "quant"],
                    (["everything"] if not SPACE[0] else []) + [{"school": "all school", "quant": "quant and coding"}[x] for x in ("school", "quant") if SPACE[0] in ("", x)]
                    + [n for n in names if n != "quant"])
        num = Gtk.Entry(placeholder_text="how many", width_chars=9)
        by = Gtk.Entry(placeholder_text="by: 1.6.", width_chars=15)

        def fit(*_):
            k = kinds[kind.get_selected()]
            by.set_visible(self.pl["kinds"][k]["per"] == "date")
            of.set_visible(k not in ("questions", "problems"))

        def add(*_):
            k = kinds[kind.get_selected()]
            if not num.get_text().strip().isdigit():
                return self.say("how many? a whole number")
            self.pl_goal_focus = True  # the page is made anew: the next goal is typed into the new field

            step_async(["goal"], {"kind": k, "of": "quant" if k in ("questions", "problems") else picked(of), "target": int(num.get_text()), "by": by.get_text().strip()},
                       lambda _r: (setattr(self, "pl", None), self.load_planner()), self.say)

        kind.connect("notify::selected", fit)
        num.connect("activate", add)
        by.connect("activate", add)
        for w in (kind, of, num, by, button("add", add, None, "go")):
            form.append(w)
        fit()
        self.pl_body.append(self.panel("a new goal", form))
        if self.pl_goal_focus:
            self.pl_goal_focus = False
            num.grab_focus()
        for g in self.pl["goals"]:
            self.pl_body.append(self.panel("", self.goal_row(g, True)))
        if not self.pl["goals"]:
            self.pl_body.append(label("No goals yet. One or two are enough: they show on Today. For example 300 minutes a week, or 20 Matura topics begun by the summer.", "dim", wrap=True))

    def goal_row(self, g, full=False):
        v = vbox(4)
        h = hbox(8)
        of = {"": "", "school": "school: ", "quant": "quant: "}.get(g["of"], g["of"] + ": ")
        h.append(ell(label(of + g["unit"], "b" if full else ""), 40 if full else 18))
        h.append(label(f"{g['now']} / {g['target']}", "b"))
        h.append(pill(g["state"], {"done": "up", "behind": "warn"}.get(g["state"], "")))
        if full:
            h.append(button("remove", lambda: step_async(["dropgoal"], {"id": g["id"]}, lambda _r: self.load_planner(), self.say), "drop this goal"))
        v.append(h)
        v.append(Gtk.ProgressBar(fraction=min(g["now"] / max(g["target"], 1), 1)))
        if full:
            v.append(label(("this week" if g["per"] == "week" else f"by {nice(g['by'])}{g['by'][:4]}") + f"  ·  {g['left']}  ·  to be on track now: {g['should']}", "dim"))
        else:
            v.set_tooltip_text(f"{g['left']}; to be on track now: {g['should']}")
        return v

    # --------------------------------------------------------------- Today --
    def today_school(self, d):
        """After school: the lessons not put in yet; then what is next."""
        clear(self.t_school)
        les = d["lessons"]
        hour = dt.datetime.now().hour
        rows = les["todo"] if d["space"] != "quant" and (les["live"] or hour >= 12 or hour < 4) else []
        self.t_school.set_visible(bool(rows))
        if not rows:
            return
        self.t_school.append(label("Today in school: what did you do?", "b"))
        self.t_school.append(label("Keywords or a photo of the board become notes and cards, and the plan goes over it while it is fresh."
                                   + (" What your teacher wrote down is filled in already." if any(s_ in les["topics"] for s_ in rows) else ""), "dim", wrap=True))
        fb = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, min_children_per_line=2, column_spacing=8, row_spacing=6)
        for s_ in rows:
            one = Gtk.Box(css_classes=["linked"])
            one.append(button(s_, lambda s_=s_: self.open_lesson(s_, les["topics"].get(s_, "")), les["topics"].get(s_) or "put the lesson in"))
            one.append(button("–", lambda s_=s_: step_async(["nolesson"], {"subject": s_}, lambda _r: self.load_today(), self.say), "nothing new, or no lesson"))
            fb.append(one)
        self.t_school.append(fb)

    def today_goals(self, d):
        clear(self.t_goals)
        self.t_goals_box.set_visible(bool(d["goals"]))
        for g in d["goals"][:4]:
            self.t_goals.append(self.goal_row(g))
