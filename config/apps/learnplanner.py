"""The Planner page of the learn window (a mixin of its Window), in tabs: tests (topics, how ready you are, the steps up to the
day), the timetable (from WebUntis: learnuntis.py), goals; and what Today shows of them. The numbers are `learn json planner` (config/learn/planner.py)."""

import datetime as dt
import json
import os
import subprocess

from gi.repository import Gdk, GLib, Gtk

from hubgtk import button, clear, hbox, label, vbox
from learnkit import SPACE, edit_file, ell, json_async, learn_async, padded, picked, pill, scrolled, section, set_strings, step_async

DAYS = [("mon", "Monday"), ("tue", "Tuesday"), ("wed", "Wednesday"), ("thu", "Thursday"), ("fri", "Friday"), ("sat", "Saturday")]
SAY = {"time": "study time a week (minutes)", "reviews": "cards reviewed a week", "work": "exercises a week", "questions": "interview questions a week",
       "begun": "Matura topics begun, by a day", "mastery": "mastery in %, by a day", "problems": "Blind 75 problems solved, by a day"}


def nice(iso):
    return dt.date.fromisoformat(iso).strftime("%a %d.%m.")


def level(m):
    return "" if m is None else "up" if m >= 75 else "warn" if m >= 45 else "down"


class PlannerPage:
    pl_tab = "tests"
    pl = None
    pl_busy = {}  # a test's key: what Claude is doing for it
    pl_own = {}  # a test's key: files you added
    pl_said = {}  # a test's key: [what you typed of what comes, the pictures of it you pasted]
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
            self.pl_body.append(self.panel("", label("No tests in the next two months", "b"), label(
                "Put in a Schularbeit or a test (+ test). You get its topics, how ready you are for each, and a schedule up to the day; every day's plan "
                "then has that day's step. Tests in your calendar and in WebUntis show up by themselves.", "dim", wrap=True)))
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
        go = hbox(8)
        k = t.get("kit") or {}
        go.append(label(k.get("say") or "Its page has what to study from (eduvidual, the books, your photos) and every way to prepare.", "dim", wrap=True, hexpand=True))
        go.append(button("prepare ›", lambda: self.open_test(t["key"]), "the test's own page: its material and every way to prepare", "go"))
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
        day = Gtk.Entry(text=t["date"], placeholder_text="2027-01-14 or 14.01.2027", width_chars=16)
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
    ts_key = ""
    ts = None

    def page_test(self):
        outer = vbox(10)
        bar = hbox(8)
        bar.append(button("‹ Planner", lambda: self.go("planner"), "all tests (Escape)"))
        bar.append(Gtk.Box(hexpand=True))
        self.ts_menu = Gtk.Box()
        bar.append(self.ts_menu)
        outer.append(bar)
        self.ts_body = vbox(12)
        outer.append(scrolled(self.ts_body))
        return outer

    def open_test(self, key):
        self.ts_key, self.ts = key, None
        self.go("test")

    def load_test(self):
        if not self.ts_key:  # learn app test, Ctrl+K: the next test
            return json_async(["planner"], lambda d: (setattr(self, "ts_key", next((t["key"] for t in (d or {}).get("tests") or [] if t["subject"]), "")),
                                                      self.load_test() if self.ts_key else self.go("planner")))
        if not self.ts:
            clear(self.ts_body)
            self.ts_body.append(label("…", "dim"))

        def done(d):
            if self.stack.get_visible_child_name() == "test" and d and d.get("key") == self.ts_key:
                self.ts = d
                self.fill_test()

        json_async(["test", self.ts_key], done, lambda m: (clear(self.ts_body), self.ts_body.append(label(m, "warn", wrap=True))))

    def fill_test(self):
        t = self.ts
        if not t:
            return
        self.title.set_text(t["title"])
        self.subtitle.set_text(f"{nice(t['date'])}  ·  " + ("today" if t["days"] <= 0 else "tomorrow" if t["days"] == 1 else f"in {t['days']} days"))
        clear(self.ts_menu)
        self.ts_menu.append(self.pl_test_menu(t, lambda: self.go("planner")))
        clear(self.ts_body)
        b = self.ts_body
        head = hbox(10)
        head.append(pill("today" if t["days"] <= 0 else "tomorrow" if t["days"] == 1 else f"{t['days']} days", "down" if t["days"] <= 3 else "warn" if t["days"] <= 7 else ""))
        head.append(label("ready", "dim"))
        head.append(Gtk.ProgressBar(fraction=(t["ready"] or 0) / 100, hexpand=True, valign=Gtk.Align.CENTER))
        head.append(label("–" if t["ready"] is None else f"{t['ready']}%", "b", level(t["ready"])))
        kids = [head]
        if t.get("note"):
            kids.append(label(t["note"], "dim", wrap=True))
        b.append(self.panel("", *kids))
        if not t["subject"]:
            b.append(self.panel("", label("No subject of yours is in its name: give it one (⋯ › subject), then everything for it is here.", "warn", wrap=True)))
            return
        b.append(self.ts_prepare(t))
        b.append(self.panel("", self.pl_kit(t)))
        b.append(self.ts_have(t))
        b.append(self.ts_steps(t))

    def ts_prepare(self, t):
        """Every way to prepare: for the whole test, then per topic; the steps up to the day."""
        s_ = t["subject"]
        v = vbox(8)
        v.append(section("prepare"))
        today = [st for st in t["steps"] if not st["in"]]
        tools = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, column_spacing=6, row_spacing=6)
        if today:
            st = today[0]
            names = {x["slug"]: x["name"] for x in t["rows"]}
            bt = button("▶ today: " + st["say"], lambda: self.test_step(t, st), "today's step for this test" + (f": {names.get(st['topic'], st['topic'])}" if st["topic"] else ""), "go")
            tools.append(bt)
        for text, cb, tip in (("review its cards", lambda: self.start_review(s_, True), "every card of the subject, due or not, the weakest first"),
                              ("practice test", lambda: self.bg(["sheet", s_], "Claude is writing a practice test (it opens as a PDF)…"),
                               "a sheet like the test, with solutions"),
                              ("ask the tutor", lambda: self.goto_tutor(s_), "explain, quiz you, go through what you do not get"),
                              ("write what you know", lambda: self.goto_write(s_), "a blurt: everything you remember, then Claude marks the gaps")):
            tools.append(button(text, cb, tip))
        v.append(tools)
        th = hbox(8)
        th.append(section("its topics"))
        th.append(Gtk.Box(hexpand=True))
        th.append(self.pl_topics_button(t))
        v.append(th)
        if t["guess"]:
            v.append(label("No topics chosen, this is a guess: choose them, or let Claude find them below.", "warn", wrap=True))
        for x in t["rows"]:
            w = f"{s_}/{x['slug']}"
            row = hbox(6)
            row.append(pill("new" if x["m"] is None else f"{x['m']}%", level(x["m"])))
            nm = ell(label(x["name"], hexpand=True), 34)
            nm.set_tooltip_text(x["name"] + (f"  ·  {x['cards']} cards" if x.get("cards") else "  ·  no cards yet"))
            row.append(nm)
            for text, cb, tip in (("learn", lambda w=w: self.practice("pretest", w), "guess first, then read: it sticks better"),
                                  ("cards", lambda w=w: self.start_review(w, True), "its cards, due or not"),
                                  ("blurt", lambda w=w: self.goto_write(w), "write what you remember"),
                                  ("tutor", lambda w=w: self.goto_tutor(w), "talk it through"),
                                  ("sheet", lambda w=w: self.bg(["sheet", w], "Claude is writing the sheet (it opens as a PDF)…"), "exercises with solutions")):
                bt = button(text, cb, tip)
                if text == "cards" and not x.get("cards"):
                    bt.set_sensitive(False)
                row.append(bt)
            v.append(row)
        return self.panel("", v)

    def ts_steps(self, t):
        """The schedule up to the day, each step to do now."""
        v = vbox(6)
        v.append(section("up to the day"))
        if not t["steps"]:
            v.append(label("nothing to do: choose its topics", "dim"))
        names = {x["slug"]: x["name"] for x in t["rows"]}
        if t["steps"]:
            for st in t["steps"]:
                row = hbox(8)
                lb = label("today" if not st["in"] else "tomorrow" if st["in"] == 1 else nice(st["day"]), "acc" if not st["in"] else "dim")
                lb.set_width_chars(11)
                row.append(lb)
                row.append(ell(label(st["say"] + (f": {names.get(st['topic'], st['topic'])}" if st["topic"] else ""), hexpand=True), 50))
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
            r.append(label(f"{waiting} drafted cards wait for you", "acc", hexpand=True))
            r.append(button("keep the good ones", lambda: self.go("draft"), None, "go"))
            v.append(r)
        for e in t["made"]:
            r = hbox(8)
            r.append(pill(e["kind"], {"exams": "down", "sheets": "acc", "essays": "warn"}.get(e["kind"], "")))
            r.append(ell(label(os.path.splitext(e["name"])[0], hexpand=True), 60))
            p = e["path"]
            r.append(button("open", lambda p=p: subprocess.Popen(["xdg-open", p], start_new_session=True) if p.endswith(".pdf") else edit_file(p)))
            v.append(r)
        if not waiting and not t["made"]:
            v.append(label("nothing yet: the practice tests, sheets and blurts you make for it show up here", "dim"))
        if t["homework"]:
            v.append(section("homework in " + t["subject"]))
            for h in t["homework"]:
                r = hbox(8)
                r.append(pill("late" if h["days"] < 0 else "today" if h["days"] == 0 else f"{h['days']} d", "down" if h["days"] <= 0 else ""))
                r.append(ell(label(" ".join((h.get("title") or h.get("text") or h.get("show") or "").split()), hexpand=True), 60))
                r.append(button("open", lambda: self.go("homework")))
                v.append(r)
        return self.panel("", v)

    # -------------------------------------------------- what a test needs --
    def pl_kit(self, t):
        """What the test covers, the files and book pages for it, and one button that makes cards and a practice test from them."""
        k, kit, v = t["key"], t["kit"], vbox(6)
        top = hbox(8)
        top.append(section("material"))
        v.append(top)
        if k in self.pl_busy:
            v.append(label(self.pl_busy[k], "acc"))
            return v
        typed, pics = self.pl_said.setdefault(k, [(kit or {}).get("said", ""), [p for p in (kit or {}).get("images", []) if os.path.isfile(p)]])
        said = Gtk.Entry(placeholder_text="what comes? e.g. Units 2 and 3, language in use, a blog post; Ctrl+V pastes a picture of it (empty: Claude works it out)",
                         hexpand=True, text=typed)
        said.connect("changed", lambda e: self.pl_said[k].__setitem__(0, e.get_text()))
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", lambda _c, kv, _code, st: bool(kv in (Gdk.KEY_v, Gdk.KEY_V) and st & Gdk.ModifierType.CONTROL_MASK and self.kit_paste(k)))
        said.add_controller(keys)
        ask = button("find again" if kit else "find what it covers", lambda: self.kit_find(t), "Claude goes through eduvidual, your homework and the school books", "" if kit else "go")
        said.connect("activate", lambda *_: self.kit_find(t))
        row = hbox(6)
        row.append(said)
        row.append(ask)
        v.append(row)
        for p in pics:
            r = hbox(6)
            r.append(label("🖼 " + os.path.basename(p), "dim"))
            r.append(button("open", lambda p=p: subprocess.Popen(["xdg-open", p], start_new_session=True)))
            r.append(button("✕", lambda p=p: (pics.remove(p), self.pl_redraw()), "Claude does not get this picture"))
            v.append(r)
        if not kit:
            return v
        v.append(label(kit["say"], "dim", wrap=True))
        files, pages = {}, {}
        for f in kit["files"]:
            files[f["url"]] = c = Gtk.CheckButton(active=True, label=f["name"])
            v.append(self.kit_row(c, f["why"], lambda f=f: self.ed_get(f, "get", lambda p: subprocess.Popen(["xdg-open", p], start_new_session=True))))
        for i, p in enumerate(kit["pages"]):
            pages[i] = c = Gtk.CheckButton(active=True, label=f"{p['title'][:44]}, S. {p['label']}")
            v.append(self.kit_row(c, p["why"], lambda p=p: (self.go("books"), self.open_book(p["book"], p["from"]))))
        own = self.pl_own.setdefault(k, [])
        for path in own:
            v.append(label("+ " + os.path.basename(path)))
        bar = hbox(8)
        bar.append(button("make cards and a practice test", lambda: self.kit_make(t, [u for u, c in files.items() if c.get_active()], [i for i, c in pages.items() if c.get_active()], own),
                          "from what is ticked; it takes a few minutes, and you choose which cards to keep", "go"))
        bar.append(button("add files…", lambda: self.kit_own(own), "photos of handouts, your notes, a PDF"))
        v.append(bar)
        return v

    def kit_row(self, check, why, cb):
        r = hbox(8)
        r.append(check)
        r.append(ell(label(why, "dim"), 50))
        r.append(button("open", cb))
        return r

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
        """The test's page or the Planner, whichever shows (the kit is on the test's page)."""
        if self.stack.get_visible_child_name() == "test":
            self.fill_test()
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

    def kit_paste(self, k):
        """Ctrl+V in the field of what comes: a picture in the clipboard (a photo of the Stoff, a screenshot of the teacher's message)
        goes with it to Claude; text is pasted as always."""
        clip = self.get_clipboard()
        if not clip.get_formats().contain_gtype(Gdk.Texture):
            return False

        def got(c, res):
            try:
                tex = c.read_texture_finish(res)
            except GLib.Error as e:
                return self.say(f"no picture: {e.message}")
            if tex is None:
                return self.say("no picture in the clipboard")
            d = os.path.expanduser("~/.cache/learn/stoff")
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, f"{k.replace('/', '-')}-{dt.datetime.now():%Y%m%d-%H%M%S}.png")
            tex.save_to_png(path)
            self.pl_said[k][1].append(path)
            self.pl_redraw()
            self.say("picture added: Claude reads it when it finds what the test covers")

        clip.read_texture_async(None, got)
        return True

    def kit_find(self, t):
        typed, pics = self.pl_said.get(t["key"]) or ["", []]
        self.kit_run(t, "Claude is going through your material…", ["find", t["key"]], json.dumps({"said": typed, "images": pics}),
                     lambda _d: (self.pl_said.pop(t["key"], None), self.say(f"{t['title']}: look through it, then make the cards")))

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
        by = Gtk.Entry(placeholder_text="by: 01.06.2027", width_chars=15)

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
            self.pl_body.append(label("No goals yet. One or two are enough: they show on Today.", "dim"))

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
