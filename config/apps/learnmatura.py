"""The Matura page of the learn window (a mixin of its Window, its methods start with mt_): which subjects to take, in several plans side by side
with what the rules say about each; your subjects; the days that count; what your marks would make of it. The data is `learn json matura`,
every change `learn practice matura` (config/learn/matura.py), which sends the page's data back."""

import datetime as dt
import json
import random
import time

from gi.repository import GLib, Gtk

from hubgtk import button, clear, hbox, label, vbox
from learnhomework import open_url
from learnkit import ell, json_async, padded, pill, rich, scrolled, step_async, text_view, tv_text

TABS = [("choose", "Choose"), ("subjects", "Subjects"), ("dates", "Dates"), ("marks", "Marks"), ("oral", "Oral exam"), ("how", "How it works")]
WRITTEN = [("must", "compulsory"), ("lang", "living language"), ("more", "as a further one"), ("", "no")]


def away(days):
    return "over" if days < 0 else "today" if not days else "tomorrow" if days == 1 else f"{days} days" if days < 120 else f"{round(days / 30.4)} months"


def tabbar(tabs, now, cb):
    """Linked toggle buttons: (box, {id: button})."""
    box, got = Gtk.Box(css_classes=["linked"]), {}
    for tid, name in tabs:
        t = Gtk.ToggleButton(label=name, active=tid == now)
        if got:
            t.set_group(next(iter(got.values())))
        t.connect("toggled", lambda t, tid=tid: t.get_active() and cb(tid))
        got[tid] = t
        box.append(t)
    return box, got


def verdict(c):
    """A line of a check: ✓ ✗ ?"""
    r = hbox(8)
    mark = label("✓" if c["ok"] else "✗" if c["ok"] is False else "?", "b", "up" if c["ok"] else "down" if c["ok"] is False else "warn")
    mark.set_valign(Gtk.Align.START)
    r.append(mark)
    r.append(label(c["say"], *(["dim"] if c["ok"] else []), wrap=True, hexpand=True))
    if c.get("why"):
        r.set_tooltip_text(c["why"])
    return r


def refill(sc, fill):
    """Draw what is in a scrolled window anew and stay where it was scrolled to."""
    adj = sc.get_vadjustment()
    at = adj.get_value()
    fill()
    if at:
        GLib.timeout_add(50, lambda: (adj.set_value(at), False)[1])


class MaturaPage:
    mt = None
    mt_queue = None  # changes on their way, one after the other: a click must not overtake the one before
    mt_tab = "choose"
    mt_id = None  # the plan that is shown
    mt_busy = False
    mt_draw = (18, 12)
    mt_oral = None  # the oral exam you practise: {s, two, topic, at (preparing since), spoke (speaking since), long, notes}
    mt_oral_s = ""  # its subject
    mt_clock = None

    def page_matura(self):
        outer = vbox(10)
        bar, self.mt_tabs = tabbar(TABS, self.mt_tab, lambda tid: (setattr(self, "mt_tab", tid), self.fill_matura()))
        bar.set_halign(Gtk.Align.START)
        outer.append(bar)
        self.mt_body = vbox(12)
        self.mt_scroll = scrolled(self.mt_body)
        outer.append(self.mt_scroll)
        return outer

    def load_matura(self):
        json_async(["matura"], lambda d: self.mt_show(d) if d else self.say("learn did not answer (learn json matura)"))

    def mt_show(self, d):
        same, self.mt = d == self.mt, d
        if self.mt_id not in [p["id"] for p in d["plans"]]:
            self.mt_id = d["pick"]
        if not same or not self.mt_body.get_first_child():
            refill(self.mt_scroll, self.fill_matura)

    def mt_do(self, what, then=None, **given):
        if self.mt_queue is None:
            self.mt_queue = []
        self.mt_queue.append(({"do": what, **json.loads(json.dumps(given))}, then))  # as it is now: the plan may change until its turn
        if len(self.mt_queue) == 1:
            self.mt_next()

    def mt_next(self):
        given, then = self.mt_queue[0]

        def end(d, err=""):
            self.mt_queue.pop(0)
            if d and then:
                then(d)
            if err:
                self.say(err)
            if self.mt_queue:
                self.mt_next()
            elif d:
                self.mt_show(d)
            else:
                self.load_matura()

        step_async(["matura"], given, end, lambda e: end(None, e))

    def fill_matura(self):
        if not self.mt:
            return
        clear(self.mt_body)
        if self.mt_tab == "oral":
            return self.mt_oral_page() if self.topics else self.with_topics(lambda: self.mt_tab == "oral" and refill(self.mt_scroll, lambda: (clear(self.mt_body), self.mt_oral_page())), again=False)
        return getattr(self, f"mt_{self.mt_tab}")()

    def mt_plan(self):
        return next(p for p in self.mt["plans"] if p["id"] == self.mt_id)

    # -------------------------------------------------------------- choose --
    def mt_chips(self):
        """The plans, and what can be done with the one that is shown."""
        row = hbox(8)
        for p in self.mt["plans"]:
            b = button(("★ " if p["id"] == self.mt["pick"] else "") + p["name"] + ("  ✓" if p["valid"] else ""), lambda p=p: (setattr(self, "mt_id", p["id"]), self.fill_matura()),
                       "allowed by the rules" if p["valid"] else "not complete, or not allowed", "on" if p["id"] == self.mt_id else "")
            row.append(b)
        return row

    def mt_choose(self):
        p = self.mt_plan()
        top = self.mt_chips()
        top.append(button("+ plan", lambda: self.mt_new(p), "a copy of this one, to compare"))
        self.mt_body.append(top)
        cols = Gtk.Box(spacing=12)
        left = vbox(12, hexpand=True)
        head = hbox(8)
        name = Gtk.Entry(text=p["name"], width_chars=18, tooltip_text="its name (Enter)")
        name.connect("activate", lambda e: self.mt_save(p, name=e.get_text().strip()[:40] or p["name"]))
        head.append(name)
        head.append(Gtk.Box(hexpand=True))
        if p["id"] != self.mt["pick"]:
            head.append(button("★ this is my choice", lambda: self.mt_do("pick", id=p["id"]), "the dates and reminders follow it; you can change it until 15 January of the 8th year", "go"))
        else:
            head.append(pill("★ your choice", "acc"))
        if len(self.mt["plans"]) > 1:
            head.append(button("remove", lambda: self.mt_do("drop", id=p["id"]), "drop this plan"))
        left.append(head)
        aba = Gtk.CheckButton(label="I write an ABA (abschließende Arbeit)", active=p["aba"])
        aba.connect("toggled", lambda c: self.mt_save(p, aba=c.get_active()))
        left.append(aba)
        subs = {s: e for s, e in self.mt["subjects"].items() if not e["off"] or s in p["written"] + p["oral"]}
        left.append(self.panel("written", self.mt_toggles(p, "written", {s: e for s, e in subs.items() if e["written"] or s in p["written"]})))
        left.append(self.panel("oral", self.mt_toggles(p, "oral", subs)))
        cols.append(left)
        right = vbox(12)
        right.set_size_request(360, -1)
        right.append(self.panel("allowed?", *[verdict(c) for c in p["checks"]]))
        facts = []
        if p["oral"]:
            a, b = p["topics"]
            facts.append(label(f"{a if a == b else f'{a} to {b}'} oral topics to learn", wrap=True))
        both = [self.mt["subjects"][s]["name"] for s in p["written"] if s in p["oral"]]
        if both:
            facts.append(label("written and oral, so learned once: " + ", ".join(both), wrap=True))
        days = [r for r in self.mt["dates"] if r["id"].startswith("exam-") and r["id"][5:] in p["written"]]
        if days:
            facts.append(label("  ·  ".join(f"{self.mt['subjects'][r['id'][5:]]['name']} {dt.date.fromisoformat(r['date']):%d.%m.}" for r in days) + ("" if days[0]["sure"] else "  (draft)"), "dim", wrap=True))
        if facts:
            right.append(self.panel("what it means", *facts))
        cols.append(right)
        self.mt_body.append(cols)
        if len(self.mt["plans"]) > 1:
            self.mt_body.append(self.mt_compare())
        self.mt_body.append(self.mt_advice())

    def mt_compare(self):
        """The plans side by side."""
        g = Gtk.Grid(column_spacing=24, row_spacing=6)
        subs = self.mt["subjects"]
        rng = lambda a, b: str(a) if a == b else f"{a}–{b}"  # noqa: E731
        loved = lambda p: [subs[s]["like"] for s in p["written"] + p["oral"] if subs[s]["like"]]  # noqa: E731
        rows = [("", lambda p: ("★ " if p["id"] == self.mt["pick"] else "") + p["name"]), ("allowed", lambda p: "yes" if p["valid"] else "not yet"),
                ("ABA", lambda p: "yes" if p["aba"] else "no"), ("written", lambda p: "\n".join(subs[s]["name"] for s in p["written"])), ("oral", lambda p: "\n".join(subs[s]["name"] for s in p["oral"]) or "–"),
                ("oral topics to learn", lambda p: rng(*p["topics"]) if p["oral"] else "–"), ("weekly hours of the orals", lambda p: str(p["hours"])),
                ("how much you like them", lambda p: f"{sum(loved(p)) / len(loved(p)):.1f} of 5" if loved(p) else "–"), ("result you expect", lambda p: p["result"] or "–")]
        for i, (name, get) in enumerate(rows):
            lb = label(name, "dim")
            lb.set_valign(Gtk.Align.START)
            g.attach(lb, 0, i, 1, 1)
            for k, p in enumerate(self.mt["plans"][:5], 1):
                c = label(get(p), *(["b"] if not i else ["up" if p["valid"] else "warn"] if i == 1 else []))
                c.set_valign(Gtk.Align.START)
                g.attach(c, k, i, 1, 1)
        return self.panel("side by side", g)

    def mt_toggles(self, p, part, subs):
        fb = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, min_children_per_line=2, column_spacing=8, row_spacing=8, homogeneous=True)
        for s_, e in subs.items():
            b = Gtk.ToggleButton(active=s_ in p[part])
            v = vbox(1)
            v.append(ell(label(e["name"], "b"), 22))
            a, z = e["topics"]
            bits = [f"{e['hours']} h"] + ([f"{a if a == z else f'{a}–{z}'} topics"] if part == "oral" else []) + ([f"Ø {e['mark']:.1f}"] if e["mark"] else []) + (["♥" * e["like"]] if e["like"] else [])
            v.append(ell(label("  ·  ".join(bits), "dim"), 30))
            b.set_child(v)
            b.set_tooltip_text(e["name"] + (f"\n{e['note']}" if e["note"] else ""))
            b.connect("toggled", lambda b, s_=s_: self.mt_flip(p, part, s_, b.get_active()))
            fb.append(b)
        return fb

    def mt_flip(self, p, part, s_, on):
        p[part] = [x for x in p[part] if x != s_] + ([s_] if on else [])  # at once: the next click may come before the answer
        self.mt_save(p)

    def mt_save(self, p, **new):
        p.update(new)
        self.mt_do("plan", plan={k: p[k] for k in ("id", "name", "aba", "written", "oral", "marks")})

    def mt_new(self, p, then=None):
        names = {x["name"] for x in self.mt["plans"]}
        name = p.get("name") if p.get("name") not in names else next(n for n in (f"Plan {c}" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ") if n not in names)
        self.mt_do("plan", lambda d: setattr(self, "mt_id", d["plans"][-1]["id"]), plan={"name": name, **{k: p[k] for k in ("aba", "written", "oral")}, "marks": p.get("marks") or {}})

    def mt_advice(self):
        row = hbox(6)
        after = Gtk.Entry(text=self.mt["after"], hexpand=True, placeholder_text="after school I want to… (e.g. study economics or computer science, maybe abroad)")
        ask = button("compare them for me", lambda: self.mt_ask(after.get_text().strip()), "Claude weighs your marks, what you like (Subjects) and how much there is to learn, and proposes plans the rules allow", "go")
        ask.set_sensitive(not self.mt_busy)
        after.connect("activate", lambda *_: self.mt_ask(after.get_text().strip()))
        row.append(after)
        row.append(ask)
        kids, a = [row], self.mt["advice"]
        if self.mt_busy:
            kids.append(label("Claude is comparing…", "acc"))
        elif a:
            kids.append(rich(a["say"]))
            for p in a["plans"]:
                v = vbox(3)
                v.add_css_class("planrow")
                h = hbox(8)
                h.append(label(p["name"], "b", hexpand=True))
                h.append(button("take it as a plan", lambda p=p: self.mt_new(p), "it is added above, where you can change it"))
                v.append(h)
                name = lambda ss: ", ".join(self.mt["subjects"][s]["name"] for s in ss)  # noqa: E731
                v.append(label(f"{'ABA  ·  ' if p['aba'] else 'no ABA  ·  '}written: {name(p['written'])}  ·  oral: {name(p['oral'])}", wrap=True))
                v.append(rich(p["why"], "dim"))
                if p["risk"]:
                    v.append(rich("But: " + p["risk"], "dim"))
                kids.append(v)
        return self.panel("not sure?", *kids)

    def mt_ask(self, after):
        if self.mt_busy:
            return
        self.mt_busy = True
        self.mt["after"] = after
        self.fill_matura()

        def done(d):
            self.mt_busy, self.mt = False, None
            self.mt_show(d)

        step_async(["matura"], {"do": "advice", "after": after}, done, lambda e: (setattr(self, "mt_busy", False), self.say(e), self.fill_matura()))

    # ------------------------------------------------------------ subjects --
    def mt_subjects(self):
        self.mt_body.append(label("Weekly hours are those of the 5th to 8th year added up, as in your school's Stundentafel: check them, the rules count with them. "
                                  "Your hearts and notes are for you, and for Claude when it compares.", "dim", wrap=True))
        g = Gtk.Grid(column_spacing=16, row_spacing=6)
        for i, t in enumerate(("subject", "hours", "written exam", "oral topics", "mark", "mastery", "how much you like it", "")):
            g.attach(label(t.upper(), "section"), i, 0, 1, 1)
        for n, (s_, e) in enumerate(self.mt["subjects"].items(), 1):
            dim = ["dim"] if e["off"] else []
            v = vbox(0)
            v.append(label(e["name"], "b", *dim))
            if e["note"]:
                nl = ell(label(e["note"], "dim"), 40)
                nl.set_tooltip_text(e["note"])
                v.append(nl)
            a, z = e["topics"]
            like = Gtk.Box(spacing=0, valign=Gtk.Align.CENTER)
            for k in range(1, 6):
                like.append(button("♥" if k <= e["like"] else "♡", lambda k=k, s_=s_, e=e: self.mt_do("subject", id=s_, like=0 if e["like"] == k else k), f"{k} of 5", "chip"))
            cells = [v, label(str(e["hours"]), *dim), label("not taken" if e["off"] else dict(WRITTEN)[e["written"]] if e["written"] else "–", *dim), label(str(a) if a == z else f"{a}–{z}", *dim),
                     label(f"{e['mark']:.2f}" if e["mark"] else "–", *dim), label("–" if e["m"] is None else f"{e['m']}%", *dim), like, self.mt_edit(s_, e)]
            for i, c in enumerate(cells):
                c.set_valign(Gtk.Align.CENTER)
                g.attach(c, i, n, 1, 1)
        self.mt_body.append(self.panel("", g))
        row = hbox(6)
        new = Gtk.Entry(placeholder_text="another subject: Informatik, Spanisch…", width_chars=34)
        add = lambda *_: new.get_text().strip() and self.mt_do("subject", id=new.get_text().strip(), name=new.get_text().strip())  # noqa: E731
        new.connect("activate", add)
        row.append(new)
        row.append(button("add", add, "a Wahlpflichtfach or a subject that is not in the list"))
        self.mt_body.append(row)

    def mt_edit(self, s_, e):
        mb = Gtk.MenuButton(label="change", tooltip_text="hours, topics, written or not, a note")
        pop, g = Gtk.Popover(), padded(Gtk.Grid(column_spacing=10, row_spacing=8))
        hours, pool = Gtk.SpinButton.new_with_range(1, 24, 1), Gtk.SpinButton.new_with_range(0, 18, 1)
        hours.set_value(e["hours"])
        pool.set_value(e["pool"])
        wr = Gtk.DropDown.new_from_strings([n for _w, n in WRITTEN])
        wr.set_selected([w for w, _n in WRITTEN].index(e["written"]))
        note = Gtk.Entry(text=e["note"], width_chars=34, placeholder_text="the teacher, what you would have to catch up on…")
        off = Gtk.CheckButton(label="I do not have it, or never take it", active=e["off"])
        for i, (t, w) in enumerate((("weekly hours, 5th to 8th year", hours), ("oral topics (0: from the hours)", pool), ("written exam", wr), ("note", note), ("", off))):
            g.attach(label(t, "dim"), 0, i, 1, 1)
            g.attach(w, 1, i, 1, 1)

        def save(*_):
            pop.popdown()
            self.mt_do("subject", id=s_, hours=int(hours.get_value()), pool=int(pool.get_value()), written=WRITTEN[wr.get_selected()][0], note=note.get_text().strip(), off=off.get_active())

        note.connect("activate", save)
        g.attach(button("save", save, None, "go"), 1, 5, 1, 1)
        pop.set_child(g)
        mb.set_popover(pop)
        return mb

    # --------------------------------------------------------------- dates --
    def mt_dates(self):
        if any(not r["sure"] for r in self.mt["dates"]):
            self.mt_body.append(label("“Not certain” is the ministry's draft or what your school did last time. When you hear the real day, put it in: countdowns and reminders follow it.", "dim", wrap=True))
        last, box = None, None
        for r in self.mt["dates"]:
            day = dt.date.fromisoformat(r["date"])
            if (day.year, day.month) != last:
                last, box = (day.year, day.month), self.panel(f"{day:%B %Y}")
                self.mt_body.append(box)
            row = hbox(10)
            when = label(f"{day:%a %d.%m.}", "mono", *(["dim"] if r["days"] < 0 or not r["of"] else []))
            row.append(when)
            row.append(pill({"aba": "ABA", "matura": "Matura"}.get(r["of"], "–"), "acc" if r["of"] == "matura" else "warn" if r["of"] else ""))
            v = vbox(0, hexpand=True)
            v.append(label(r["title"], *(["b"] if r["of"] and r["days"] >= 0 else ["dim"]), wrap=True))
            if r["what"]:
                v.append(label(r["what"], "dim", wrap=True))
            row.append(v)
            if not r["sure"]:
                row.append(pill("not certain"))
            row.append(label(away(r["days"]), "dim"))
            row.append(self.mt_day(r))
            box.append(row)

    def mt_day(self, r):
        mb = Gtk.MenuButton(label="change", tooltip_text="your school's day", valign=Gtk.Align.CENTER)
        pop, v = Gtk.Popover(), padded(vbox(6))
        e = Gtk.Entry(text=f"{dt.date.fromisoformat(r['date']):%d.%m.%Y}", width_chars=12)
        save = lambda *_: (pop.popdown(), self.mt_do("date", id=r["id"], date=e.get_text().strip()))  # noqa: E731
        e.connect("activate", save)
        v.append(e)
        v.append(button("save", save, None, "go"))
        if r["mine"]:
            v.append(button("back to the usual day", lambda: (pop.popdown(), self.mt_do("date", id=r["id"], date=""))))
        pop.set_child(v)
        mb.set_popover(pop)
        return mb

    # --------------------------------------------------------------- marks --
    def mt_marks(self):
        p = self.mt_plan()
        self.mt_body.append(self.mt_chips())
        g = Gtk.Grid(column_spacing=18, row_spacing=8)
        for i, t in enumerate(("area", "your mark in the 8th year", "the exam", "on the certificate")):
            g.attach(label(t.upper(), "section"), i, 0, 1, 1)
        for n, a in enumerate(p["areas"], 1):
            g.attach(label(a["name"], "b"), 0, n, 1, 1)
            for col, k in ((1, "year"), (2, "exam")):
                if a["id"] == "aba" and k == "year":
                    g.attach(label("–", "dim"), col, n, 1, 1)
                    continue
                dd = Gtk.DropDown.new_from_strings(["?", "1", "2", "3", "4", "5"])
                dd.set_selected(a[k])
                dd.connect("notify::selected", lambda dd, _p, a=a, k=k: self.mt_mark(p, a, k, dd.get_selected()))
                g.attach(dd, col, n, 1, 1)
            g.attach(label(str(a["final"]) if a["final"] else "–", "b", "down" if a["final"] == 5 else "up" if a["final"] in (1, 2) else ""), 3, n, 1, 1)
        kids = [label("What would come out? The year and the exam count half each; in between, the exam decides. A failed written exam counts with the year's mark only from 30 % of its points.", "dim", wrap=True), g]
        kids.append(label(p["result"].capitalize() if p["result"] else "Put in all marks to see the result.", *(["title"] if p["result"] else ["dim"])))
        self.mt_body.append(self.panel("your certificate", *kids))

    def mt_mark(self, p, a, k, mark):
        a[k] = mark
        p["marks"] = {**(p.get("marks") or {}), a["id"]: [a["year"], a["exam"]]}
        GLib.idle_add(lambda: (self.mt_save(p), False)[1])  # the answer rebuilds the dropdowns: never inside their own signal

    def mt_luck(self):
        """The draw of an oral exam: two topics of n, you need one of them."""
        n, k = Gtk.SpinButton.new_with_range(4, 18, 1), Gtk.SpinButton.new_with_range(0, 18, 1)
        n.set_value(self.mt_draw[0])
        k.set_range(0, self.mt_draw[0])  # you cannot know more topics than there are
        k.set_value(self.mt_draw[1])
        say = label("", "title")

        def count(*_):
            a = int(n.get_value())
            k.set_range(0, a)
            b = int(k.get_value())
            self.mt_draw = (a, b)
            miss = max(a - b, 0)
            say.set_text(f"{100 - round(100 * miss * (miss - 1) / (a * (a - 1)))} %")

        subs = self.mt["subjects"]
        oral = [s_ for s_ in self.mt_plan()["oral"] if s_ in subs]
        names = ["your own numbers"] + [subs[s_]["name"] for s_ in oral]
        which = Gtk.DropDown.new_from_strings(names)
        which.set_tooltip_text("an oral subject of this plan: its topics, and as many known as its mastery says")

        def take(dd, _p):
            if not dd.get_selected():
                return
            e = subs[oral[dd.get_selected() - 1]]
            many = max(4, min(18, e["topics"][1]))
            known = round(many * e["m"] / 100) if e["m"] is not None else int(k.get_value())
            GLib.idle_add(lambda: (n.set_value(many), k.set_value(min(known, many)), False)[2])

        which.connect("notify::selected", take)
        row = hbox(8)
        for w in (label("of"), n, label("topics I know"), k, label("well: one of the two I draw is among them with"), say):
            row.append(w)
        n.connect("value-changed", count)
        k.connect("value-changed", count)
        count()
        top = hbox(8)
        top.append(label("for", "dim"))
        top.append(which)
        top.set_visible(bool(oral))  # no oral subject in this plan yet: only your own numbers
        return self.panel("the draw", top, row, label("You draw two topics and choose one, so you may leave out one topic and are still safe.", "dim", wrap=True))

    # ---------------------------------------------------------- oral exam --
    def mt_oral_page(self):
        """Practise the draw: two topics blindly, one of them, the time to prepare, then speaking. No AI, nothing is graded."""
        o, subs = self.mt_oral, self.mt["subjects"]
        have = [s_ for s_ in self.topics if self.topics[s_] and s_ in subs and not subs[s_]["off"]]
        mine = [s_ for s_ in self.mt_plan()["oral"] if s_ in have]
        have = mine + sorted((s_ for s_ in have if s_ not in mine), key=lambda s_: self.mt_pool(s_)[1])  # those with a Matura pool first
        if not have:
            return self.mt_body.append(label("No subject has topics yet: put them in with Topics, or learn edit <subject>.", "dim", wrap=True))
        if not o:
            s_ = self.mt_oral_s if self.mt_oral_s in have else have[0]
            pool, all_ = self.mt_pool(s_)
            dd = Gtk.DropDown.new_from_strings([subs[x]["name"] + (" ★" if x in mine else "") for x in have])
            dd.set_selected(have.index(s_))
            dd.set_tooltip_text("★ an oral subject of the plan that is shown under Choose")
            dd.connect("notify::selected", lambda dd, _p: (setattr(self, "mt_oral_s", have[dd.get_selected()]), GLib.idle_add(lambda: (self.fill_matura(), False)[1])))
            row = hbox(8)
            row.append(dd)
            go = button("draw two topics", lambda: self.mt_drawn(s_), "blindly, as on the day", "go")
            go.set_sensitive(len(pool) > 1)
            row.append(go)
            what = f"{len(pool)} topics" + (", all of the subject: none is marked [matura] in its topics.md yet" if all_ else " of the Matura pool")
            row.append(label(what if len(pool) > 1 else "too few topics to draw two", "dim", wrap=True, hexpand=True))
            self.mt_body.append(self.panel("practise it", row, label(
                f"You draw two topics, choose one, and have {self.mt_minutes(s_)} minutes to prepare with notes; then you speak for 10 to 20 minutes, best aloud and standing. "
                "In the exam you get a task on the topic: here the topic is all there is, so set yourself one (explain, compare, take a side).", "dim", wrap=True)))
            self.mt_body.append(self.mt_luck())
            return None
        name = subs[o["s"]]["name"]
        if not o["topic"]:
            row = Gtk.Box(spacing=12, homogeneous=True)
            for t in o["two"]:
                b = button("take this one", lambda t=t: self.mt_take(t), None, "go")
                b.set_halign(Gtk.Align.START)
                known = "not begun" if t["m"] is None else f"mastery {t['m']} %"
                row.append(self.panel("topic", label(t["name"], "title", wrap=True), label(known, "dim"), b))
            self.mt_body.append(label(f"{name}: which one?", "title"))
            self.mt_body.append(row)
            self.mt_body.append(self.mt_oral_end("draw again"))
            return None
        top = hbox(12)
        v = vbox(2, hexpand=True)
        v.append(label(f"{name}  ·  " + ("speaking" if o["spoke"] else "preparing"), "dim"))
        v.append(label(o["topic"]["name"], "title", wrap=True))
        top.append(v)
        self.mt_time = label("", "score")
        top.append(self.mt_time)
        self.mt_body.append(top)
        self.mt_hint = label("", "dim", wrap=True)
        self.mt_body.append(self.mt_hint)
        tv = text_view()
        tv.set_size_request(-1, 260)
        tv.get_buffer().set_text(o["notes"])
        tv.get_buffer().connect("changed", lambda *_: o.update(notes=tv_text(tv)))
        self.mt_body.append(self.panel("your notes: key words, not sentences", tv))
        row = hbox(8)
        w = f"{o['s']}/{o['topic']['slug']}"
        if not o["spoke"]:
            row.append(button("I am ready: speak", self.mt_speak, "the clock counts up from here", "go"))
        else:
            row.append(button("write down what was missing", lambda: self.goto_write(w), "Write: everything you remember on the topic, then the gaps", "go"))
            row.append(button("ask the tutor", lambda: self.goto_tutor(w), "the topic in the Tutor"))
        row.append(self.mt_oral_end("end"))
        self.mt_body.append(row)
        if not o["spoke"]:
            GLib.idle_add(lambda: (tv.grab_focus(), False)[1])
        self.mt_tick()
        if not self.mt_clock:
            self.mt_clock = GLib.timeout_add(500, self.mt_tick)
        return None

    def mt_pool(self, s_):
        """The topics an oral exam draws from, and whether that is every topic because none is marked."""
        marked = [t for t in self.topics.get(s_) or [] if t["matura"]]
        return (marked, False) if len(marked) > 1 else (self.topics.get(s_) or [], True)

    def mt_minutes(self, s_):
        return 15 if self.mt["subjects"][s_]["written"] == "lang" else 20

    def mt_drawn(self, s_):
        self.mt_oral = {"s": s_, "two": random.sample(self.mt_pool(s_)[0], 2), "topic": None, "at": 0, "spoke": 0, "notes": ""}
        self.fill_matura()

    def mt_take(self, t):
        self.mt_oral.update(topic=t, at=time.time(), rang=False)
        self.fill_matura()

    def mt_speak(self):
        self.mt_oral["spoke"] = time.time()
        self.fill_matura()

    def mt_oral_end(self, name):
        def end():
            self.mt_oral = None
            self.fill_matura()

        b = button(name, end, "back to the draw; notes are not kept")
        b.set_halign(Gtk.Align.START)
        return b

    def mt_tick(self):
        o = self.mt_oral
        if not o or not o["topic"]:
            self.mt_clock = None
            return False
        if o["spoke"]:
            gone = int(time.time() - o["spoke"])
            say, cls = f"{gone // 60}:{gone % 60:02}", "up" if 600 <= gone <= 1200 else "warn" if gone > 1200 else ""
            hint = "Up to 10 minutes: go on, with an example or the other side." if gone < 600 else "10 to 20 minutes: come to your conclusion." if gone <= 1200 else "Over 20 minutes: in the exam it would be over."
        else:
            left = int(o["at"] + 60 * self.mt_minutes(o["s"]) - time.time())
            say, cls = f"{max(left, 0) // 60}:{max(left, 0) % 60:02}", "warn" if left < 180 else ""
            hint = "Order first: what the topic is about, three points, an example for each, a conclusion." if left > 0 else "The time is up: speak now. (In the exam you have at least this long.)"
            if left <= 0 and not o["rang"]:
                o["rang"] = True
                self.say("the time to prepare is up")
        self.mt_time.set_text(say)
        for c in ("up", "warn"):
            (self.mt_time.add_css_class if c == cls else self.mt_time.remove_css_class)(c)
        self.mt_hint.set_text(hint)
        return True

    # ----------------------------------------------------------------- how --
    def mt_how(self):
        for title, text in self.mt["how"]:
            self.mt_body.append(self.panel(title, rich(text)))
        row = hbox(8)
        for name, url in self.mt["links"]:
            row.append(button(name, lambda url=url: open_url(url), url))
        self.mt_body.append(row)
        self.mt_body.append(label("As the law stood in December 2026. Your school's information counts.", "dim"))
