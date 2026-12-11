"""The Stats page of the learn window (a mixin of its Window): a period, the numbers against the period before it, and
tabs: overview, subjects, school work, quant, memory, errors, activity. The space (all, school, quant) decides what counts
and which tabs there are. The numbers are `learn json overview <days>` (config/learn/stats.py)."""

import time

from gi.repository import Gtk

from hubgtk import button, clear, hbox, label, vbox
from learncharts import bars, chart, columns, draw_heat, legend, line, quant_colour
from learnkit import (Tiles, SPACE, edit_file, ell, json_async, picked, pill, rich, scrolled, section, set_strings, step_async, term, tile)

PERIODS = [(7, "7 days"), (30, "30 days"), (90, "90 days"), (365, "a year")]
TABS = [("overview", "Overview", ""), ("subjects", "Subjects", ""), ("school", "School work", "school"), ("quant", "Quant", "quant"),
        ("memory", "Memory", ""), ("errors", "Errors", ""), ("activity", "Activity", ""), ("report", "Report", "")]
WHY = ["concept", "memory", "careless", "method", "time"]
KIND = {"cards": "cards", "blurt": "blurt", "feynman": "Feynman", "essay": "essay", "sheet": "practice sheet", "exam-result": "mock Matura",
        "translate": "translation", "tutor": "tutor", "problem": "coding problem", "move": "market move", "pretest": "pretest",
        "mock": "mock interview", "lesson": "lesson put in", "book": "asked about a book page", "grade": "answer marked"}
DRILL = {"fermi": "Fermi", "prob": "probability", "ev": "expected value", "brain": "brainteaser"}


def hm(m):
    """Minutes as 45 min or 3 h 20."""
    return f"{m} min" if m < 60 else f"{m // 60} h" + (f" {m % 60:02d}" if m % 60 else "")


def day(iso):
    return f"{iso[8:10]}.{iso[5:7]}."


def when(t):
    return time.strftime("%d.%m.", time.localtime(t))


class StatsPage:
    st_tab = "overview"
    st_days = 30
    st = None

    def page_stats(self):
        outer = vbox(10)
        bar = hbox(10)
        tabs = Gtk.Box(css_classes=["linked", "tabs"])
        self.st_tabs = {}
        for tid, name, _sp in TABS:
            t = Gtk.ToggleButton(label=name, active=tid == self.st_tab)
            if self.st_tabs:
                t.set_group(self.st_tabs["overview"])
            t.connect("toggled", lambda t, tid=tid: t.get_active() and self.stats_tab(tid))
            self.st_tabs[tid] = t
            tabs.append(t)
        bar.append(tabs)
        bar.append(Gtk.Box(hexpand=True))
        self.st_period = Gtk.DropDown.new_from_strings([n for _d, n in PERIODS])
        self.st_period.set_tooltip_text("the period everything on this page is about")
        self.st_period.set_selected(1)
        self.st_period.connect("notify::selected", lambda dd, _p: (setattr(self, "st_days", PERIODS[dd.get_selected()][0]), self.load_stats()))
        bar.append(self.st_period)
        outer.append(bar)
        self.st_body = vbox(12)
        self.st_scroll = scrolled(self.st_body)
        outer.append(self.st_scroll)
        return outer

    def stats_tab(self, tid):
        self.st_tab = tid
        self.st_scroll.get_vadjustment().set_value(0)
        self.fill_stats()

    def load_stats(self):
        self.track_save(then=self.load_stats_now)  # the last minutes count too

    def load_stats_now(self):
        for tid, _n, sp in TABS:
            self.st_tabs[tid].set_visible(not sp or SPACE[0] in ("", sp))
        if not self.st_tabs[self.st_tab].get_visible():
            self.st_tabs["overview"].set_active(True)
        asked = (self.st_days, SPACE[0])

        def done(d):
            if asked == (self.st_days, SPACE[0]):
                if not d:
                    return self.say("learn did not answer (learn json overview)")
                self.st = d
                self.fill_stats()

        json_async(["overview", str(self.st_days)], done)

    def fill_stats(self):
        if not self.st:
            return
        clear(self.st_body)
        self.st_col = quant_colour() if self.st["space"] == "quant" else "acc"  # quant keeps its colour on every tab
        getattr(self, "st_" + self.st_tab + "_tab")(self.st)

    # -------------------------------------------------------- weekly report --
    def open_report(self, write=False):
        self.st_tab = "report"
        self.go("stats")
        self.st_tabs["report"].set_active(True)
        if write:
            self.write_report()

    def st_report_tab(self, _d):
        box = vbox(12)
        self.st_body.append(box)

        def done(r):
            if self.st_tab != "report":
                return
            clear(box)
            bar = hbox(8)
            self.st_write = button("Claude is writing it…" if self.st_writing else "write this week's report", self.write_report, "Claude reads two weeks of your logs",
                                   "go" if r["due"] or not r["reports"] else "")
            self.st_write.set_sensitive(not self.st_writing)
            bar.append(self.st_write)
            box.append(bar)
            if not r["reports"]:
                box.append(label("None yet. Once a week Claude looks at everything you did and tells you what went well, what slipped, and three things "
                                 "for the next week; the one after checks whether you did them.", "dim", wrap=True))
            for i, x in enumerate(r["reports"]):
                body = self.report_body(x, i == 0)
                if i == 0:
                    box.append(self.panel(f"week to {day(x['day'])}", body))
                else:
                    ex = Gtk.Expander(label=f"week to {day(x['day'])}{x['day'][:4]}")
                    ex.set_child(self.panel("", body))
                    box.append(ex)

        step_async(["reports"], None, done, self.say)

    st_writing = False

    def write_report(self):
        if self.st_writing:
            return
        self.st_writing = True

        def end(msg):
            self.st_writing = False
            self.say(msg)
            self.load_today()
            if self.stack.get_visible_child_name() == "stats" and self.st_tab == "report":
                self.fill_stats()

        self.say("Claude is reading two weeks of logs…")
        step_async(["report"], None, lambda _r: end("the weekly report is there: Stats › Report"), lambda m: end("no report: " + m))
        self.fill_stats()

    def report_body(self, r, newest):
        b = vbox(10)
        b.append(rich(r["summary"], "reply"))
        if r.get("now"):
            b.append(label(f"{hm(r['now']['min'])} studied ({hm(r['prev']['min'])} the week before) · {r['now']['reviews']} reviews · {r['now']['work']} exercises", "dim"))
        if r.get("last"):
            b.append(rich("Last week's three things: " + r["last"], "dim"))
        do = vbox(5)
        for i, x in enumerate(r.get("do") or [], 1):
            row = hbox(8)
            row.append(pill(str(i), "acc"))
            row.append(rich(x, "b", hexpand=True))
            do.append(row)
        b.append(section("for the next week"))
        b.append(do)
        two = Gtk.Box(spacing=20, homogeneous=True)
        for head, k, sign, cls in (("went well", "good", "✓ ", "up"), ("slipped", "slipped", "✗ ", "warn"), ("patterns", "patterns", "· ", "")):
            v = vbox(4)
            v.append(section(head))
            for x in r.get(k) or ["–"]:
                v.append(rich(sign + x if x != "–" else x, cls if x != "–" else "dim"))
            two.append(v)
        b.append(two)
        if newest and r.get("settings"):
            names = {"goal": "minutes a day", "block": "minutes a block", "new": "new cards a day"}
            row = hbox(8)
            row.append(rich("Suggested: " + ", ".join(f"{names[k]} {r['current'].get(k)} → {v}" for k, v in r["settings"].items()) + f". {r.get('why_settings', '')}", hexpand=True))
            use = button("use them", lambda: step_async(["settings"], r["settings"], lambda _x: (use.set_label("used ✓"), use.set_sensitive(False)), self.say),
                         "into learn.conf; tomorrow's plan follows")
            row.append(use)
            b.append(row)
        return b

    # --------------------------------------------------------------- parts --
    def st_panels(self, *rows):
        """Rows of panels: [(title, child)], as wide as each other."""
        for row in rows:
            b = Gtk.Box(spacing=14, homogeneous=True)
            for title, *kids in row:
                b.append(self.panel(title, *kids))
            self.st_body.append(b)

    def st_plot(self, height, rows, draw, none="nothing in this period yet"):
        """A chart, or a sentence while there is nothing to draw."""
        if not rows:
            return label(none, "dim", wrap=True)
        return chart(260, height, draw)

    def st_bars(self, rows, top=None, colour=None, none="nothing in this period yet"):
        return self.st_plot(26 * len(rows), rows, lambda cr, w, h, hits: bars(cr, w, h, hits, rows, top, colour or self.st_col), none)

    def st_delta(self, name, now, prev, fmt=str):
        """A tile with the change against the period before (green: more)."""
        t = tile(name, "–" if now is None else fmt(now))
        if now is None or prev is None or (not prev and not now):
            t.append(label("nothing to compare yet", "s"))
        else:
            diff = now - prev
            t.append(label("as before" if not diff else f"{'▲' if diff > 0 else '▼'} {fmt(abs(diff))} {'more' if diff > 0 else 'less'}",
                           "s", "" if not diff else "up" if diff > 0 else "warn", wrap=True))
            t.set_tooltip_text(f"the period before: {fmt(prev)}")
        return t

    def table(self, heads, rows):
        """heads: [(text, tooltip)]; rows: lists of widgets or texts; the first column takes the room."""
        g = Gtk.Grid()
        for c, (h, tip) in enumerate(heads):
            lb = label(h.upper(), "thead", xalign=0 if not c else 1, hexpand=not c)
            lb.set_tooltip_text(tip)
            g.attach(lb, c, 0, 1, 1)
        for r, row in enumerate(rows, 1):
            for c, x in enumerate(row):
                if not isinstance(x, Gtk.Widget):
                    x = label(str(x), "" if x not in ("–", "") else "dim", xalign=0 if not c else 1)
                x.add_css_class("tcell")
                g.attach(x, c, r, 1, 1)
        # a wide table scrolls sideways in a narrow window instead of widening it
        return Gtk.ScrolledWindow(child=g, vscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, propagate_natural_width=True)

    # ------------------------------------------------------------ overview --
    def st_overview_tab(self, d):
        now, prev, per = d["now"], d["prev"], d["per"]
        t = Tiles()
        t.append(self.st_delta("studied", now["min"], prev["min"], hm))
        t.append(tile("days", f"{now['active']}/{d['days']}", f"with study · streak {d['streak']}, best {d['best']}"))
        t.append(self.st_delta("reviews", now["reviews"], prev["reviews"]))
        t.append(self.st_delta("remembered", now["ret"], prev["ret"], lambda v: f"{v}%"))
        t.append(self.st_delta("exercises", now["work"], prev["work"]))
        t.append(self.st_delta("score", now["score"], prev["score"], lambda v: f"{v}%"))
        self.st_body.append(t)

        two = not d["space"]
        col = {"school": "acc", "quant": quant_colour()}
        rows = []
        for p in per:
            span = day(p["day"]) + (f" – {day(p['end'])}" if d["step"] > 1 else "")
            rows.append((day(p["day"]), [p["school"], p["quant"]] if two else [p[d["space"]]],
                         f"{span}\n" + (f"school {hm(p['school'])}\nquant {hm(p['quant'])}" if two else hm(p[d["space"]]))))
        goal = d["goal"] if two and d["step"] == 1 else None
        kids = [chart(600, 170, lambda cr, w, h, hits: columns(cr, w, h, hits, rows, [col["school"], col["quant"]] if two else [col[d["space"]]], hm, goal, True))
                if any(sum(r[1]) for r in rows) else
                label("No time counted yet. It counts by itself while you work in Review, Practice, Write, Tutor and Books.", "dim", wrap=True)]
        if two:
            kids.insert(0, legend(("school", "acc"), ("quant and coding", quant_colour)))
        self.st_panels([("time studied per " + ("day" if d["step"] == 1 else "week"), *kids)])

        if two:  # the two halves side by side, each a click away
            self.st_panels([("school", *self.st_half(d, "school")), ("quant and coding", *self.st_half(d, "quant"))])
        rv = [(day(p["day"]), [p["n"]], f"{day(p['day'])}\n{p['n']} reviews\n{p['work']} exercises") for p in per]
        self.st_panels([("reviews per " + ("day" if d["step"] == 1 else "week"),
                         self.st_plot(130, [r for r in rv if r[1][0]], lambda cr, w, h, hits: columns(cr, w, h, hits, rv, [self.st_col]))),
                        ("half a year", chart(260, 110, lambda cr, w, h: draw_heat(cr, w, h, d["heat"])))])

    def st_half(self, d, space):
        mine = [s for s in d["subjects"] if (s["subject"] in ("quant", "coding")) == (space == "quant")]
        mins, before = sum(s["min"] for s in mine), sum(s["prev"] for s in mine)
        ms = [s["m"] for s in mine if s["m"] is not None]
        facts = [("studied", hm(mins) + (f"  ({'+' if mins >= before else '−'}{hm(abs(mins - before))})" if before else "")), ("reviews", sum(s["reviews"] for s in mine)),
                 ("cards due", sum(s["due"] for s in mine)), ("mastery of what you began", f"{round(sum(ms) / len(ms))}%" if ms else "–")]
        if space == "school":
            marks = [s["mark"] for s in mine if s["mark"]]
            begun, pool = sum(s["matura_begun"] for s in mine), sum(s["matura"] for s in mine)
            facts += [("Matura topics begun", f"{begun} of {pool}"), ("average mark", f"{sum(marks) / len(marks):.2f}" if marks else "–")]
        else:
            q = d["quant"]
            facts += [("interview questions", f"{len(q['asked'])}" + (f", Ø {round(sum(x['v'] for x in q['asked']) / len(q['asked']))}%" if q["asked"] else "")),
                      ("problems solved", f"{sum(x[1] for x in q['dsa'])} of {sum(x[2] for x in q['dsa'])}")]
        box = vbox(5)
        for k, v in facts:
            r = hbox(8)
            r.append(label(k, "dim", hexpand=True))
            r.append(label(str(v), "b"))
            box.append(r)
        return [box, button(f"only {space}", lambda: self.set_space(space), "the whole window shows just this")]

    # ------------------------------------------------------------ subjects --
    def st_subjects_tab(self, d):
        rows = []
        for s in d["subjects"]:
            name = button(s["subject"], lambda s_=s["subject"]: (self.go("topics"), self.show_subject(s_)), "its topics")
            name.set_halign(Gtk.Align.START)
            m = hbox(8, halign=Gtk.Align.END)
            m.append(Gtk.LevelBar(min_value=0, max_value=100, value=s["m"] or 0, valign=Gtk.Align.CENTER, width_request=60))
            pc = label("–" if s["m"] is None else f"{s['m']}%", xalign=1)
            pc.set_width_chars(4)
            m.append(pc)
            diff = s["min"] - s["prev"]
            ago = None if s["last"] is None else int((time.time() - s["last"]) // 86400)
            rows.append([name, hm(s["min"]) if s["min"] else "–", "–" if not diff else f"{'+' if diff > 0 else '−'}{hm(abs(diff))}", s["reviews"] or "–", s["due"] or "–",
                         m, f"{s['begun']}/{s['topics']}", f"{s['matura_begun']}/{s['matura']}" if s["matura"] else "–"]
                        + ([] if d["space"] == "quant" else [f"{s['mark']:.2f}" if s["mark"] else "–", "–" if s["test"] is None else f"in {s['test']} d"])
                        + ["never" if ago is None else "today" if not ago else f"{ago} d ago"])
        heads = [("subject", "click one for its topics"), ("time", "studied in this period"), ("change", "against the period before"), ("reviews", "cards answered"),
                 ("due", "cards waiting now"), ("mastery", "the mean of the topics you began"), ("topics", "begun, of all"), ("Matura", "Matura topics begun, of the pool")]
        heads += ([] if d["space"] == "quant" else [("mark", "your average"), ("test", "the next one in the calendar")]) + [("last", "when you last worked on it")]
        self.st_panels([("every subject", self.table(heads, rows))])
        tr = [(day(x["day"]), x["m"], f"{day(x['day'])}\n{x['m']}% mastery") for x in d["trend"]]
        time_rows = [(s["subject"], s["min"], hm(s["min"]), f"{s['subject']}: {hm(s['min'])}\nbefore: {hm(s['prev'])}") for s in d["subjects"] if s["min"]]
        self.st_panels([("time per subject", self.st_bars(time_rows)),
                        ("mastery over time", self.st_plot(150, tr if len(tr) > 1 else [], lambda cr, w, h, hits: line(cr, w, h, hits, tr, self.st_col, lambda v: f"{v}%", 0, 100),
                                                           "noted once a day from now on: the line starts with the second day"))])

    def show_subject(self, s_):
        row, i = True, 0
        while row:
            row = self.tp_subjects.get_row_at_index(i)
            if row and row.sid == s_:
                return self.tp_subjects.select_row(row)
            i += 1

    # --------------------------------------------------------- school work --
    def st_school_tab(self, d):
        s, plots = d["school"], []
        for kind, xs in s["scores"].items():
            rows = [(when(x["t"]), x["v"], f"{when(x['t'])} {x['what']}\n{x['v']}%") for x in xs]
            plots.append((f"{kind} · {len(xs)} · Ø {round(sum(x['v'] for x in xs) / len(xs))}%",
                          chart(260, 130, lambda cr, w, h, hits, rows=rows: line(cr, w, h, hits, rows, "acc", lambda v: f"{v}%", 0, 100))))
        if not plots:
            self.st_panels([("marked work", label("Nothing marked in this period. Blurts, Feynman explanations, essays, practice sheets, translations and mock "
                                                  "exams each get their own line here.", "dim", wrap=True), button("write something", lambda: self.go("write")))])
        for i in range(0, len(plots), 2):
            self.st_panels(plots[i:i + 2] if len(plots[i:i + 2]) == 2 else [plots[i]])
        pool = [(x["subject"], x["matura_begun"], f"{x['matura_begun']}/{x['matura']}", f"{x['subject']}: {x['matura_begun']} of {x['matura']} Matura topics begun", x["matura"])
                for x in d["subjects"] if x["matura"]]
        marks = sorted((x["subject"], x["mark"]) for x in d["subjects"] if x["mark"])
        left = self.st_bars([(n, v / t * 100, said, tip) for n, v, said, tip, t in pool], 100)
        mrows = [[n, f"{m:.2f}", "  ".join(str(e["v"]) for e in s["marks"].get(n, []))] for n, m in sorted(marks, key=lambda x: x[1])]
        self.st_panels([("Matura topics begun", left),
                        ("school marks", self.table([("subject", "best first"), ("average", "weighted"), ("marks", "in the order you got them")], mrows) if mrows
                         else label("none entered yet: Grades", "dim"), button("grades", lambda: self.go("grades")))])

    # --------------------------------------------------------------- quant --
    def st_quant_tab(self, d):
        q, col = d["quant"], quant_colour()
        t = Tiles()
        n, games = len(q["asked"]), q["games"]
        t.append(tile("questions", str(n), "interview questions"))
        t.append(tile("right", "–" if not n else f"{round(100 * sum(x['v'] >= 80 for x in q['asked']) / n)}%", "scored 80 or more"))
        runs = sum(len(v) for v in q["maths"].values())
        t.append(tile("maths runs", str(runs), "best " + (", ".join(f"{k} {v}" for k, v in list(q["best"].items())[:2]) or "–")))
        pnl = sum(g["v"] for g in games)
        t.append(tile("P&L", f"{pnl:+g}", f"{len(games)} games, {sum(g['v'] > 0 for g in games)} won", "up" if pnl > 0 else "down" if pnl < 0 else ""))
        t.append(tile("problems", f"{sum(x[1] for x in q['dsa'])}/{sum(x[2] for x in q['dsa'])}", "Blind 75 solved"))
        self.st_body.append(t)
        asked = [(when(x["t"]), x["v"], f"{when(x['t'])}  {x['v']}%\n{x['what']}") for x in q["asked"][-40:]]
        rows = []
        for k in q["kinds"]:
            name = button(k["name"], lambda i=k["id"]: self.practice(i), "another one") if k["id"] else label(k["name"])
            name.set_halign(Gtk.Align.START)
            rows.append([name, f"{q['levels'][k['id']]:g}" if k["id"] else "–", k["n"], f"{k['score']}%", f"{k['right']}/{k['n']}", "–" if k["secs"] is None else f"{k['secs'] // 60}:{k['secs'] % 60:02d}", k["hints"] or "–"])
        self.st_panels([("interview questions: score, one after the other",
                         self.st_plot(150, asked, lambda cr, w, h, hits: line(cr, w, h, hits, asked, col, lambda v: f"{v}%", 0, 100), "none in this period: Practice")),
                        ("by kind", self.table([("kind", "click for another one"), ("level", "1 to 5: questions follow it"), ("asked", ""), ("score", "mean"), ("right", "80 or more"), ("time", "mean per question"),
                                                ("hints", "how often you took one")], rows) if rows else label("none in this period", "dim"))])
        plots = []
        for name, xs in q["maths"].items():
            rows = [(when(x["t"]), x["v"], f"{when(x['t'])}\n{x['v']} right" + (f", {x['secs'] / x['v']:.1f} s each" if x["v"] and x["secs"] else "")) for x in xs[-40:]]
            plots.append((f"mental maths · {name.lower()} · best {q['best'].get(name, 0)}", chart(260, 130, lambda cr, w, h, hits, rows=rows: line(cr, w, h, hits, rows, col))))
        total, run = 0, []
        for g in games:
            total += g["v"]
            run.append((when(g["t"]), total, f"{when(g['t'])}\nthis game {g['v']:+g}\ntogether {total:+g}"))
        plots.append(("market making · P&L added up", self.st_plot(130, run, lambda cr, w, h, hits: line(cr, w, h, hits, run, col, lambda v: f"{v:+g}", zero=True),
                                                                   "no game in this period: Practice › Market making")))
        for i in range(0, len(plots), 2):
            self.st_panels(plots[i:i + 2])
        sums = [(k, s, f"{s:g} s", f"{k}: {s:g} s each, {n} done\n{'slower' if slow > 1 else 'quicker'} than your other sums of that sort" if slow != 1 else f"{k}: {s:g} s each, {n} done")
                for k, s, n, slow in q["sums"][:12]]
        mocks = [(when(x["t"]), x["v"], f"{when(x['t'])}  {x['v']}%") for x in q["mocks"]]
        self.st_panels([("the sums that take you longest (60 days)", self.st_bars(sums, None, col, "after the next mental maths runs"),
                         button("drill them", lambda: self.practice("weak"), "Practice › Weak spots")),
                        ("mock interviews", self.st_plot(130, mocks, lambda cr, w, h, hits: line(cr, w, h, hits, mocks, col, lambda v: f"{v}%", 0, 100), "none in this period"),
                         button("do one", lambda: self.practice("mock")))])
        self.st_panels([("Blind 75 by category", self.st_bars([(c, a / b * 100, f"{a}/{b}", f"{c}: {a} of {b} solved") for c, a, b in q["dsa"]], 100, col),
                         button("open the problems", lambda: self.practice("dsa")))])

    # -------------------------------------------------------------- memory --
    def st_memory_tab(self, d):
        m = d["memory"]
        ret = [(day(p["day"]), p["ret"], f"{day(p['day'])}\n{p['ret']}% of {p['checked']} remembered") for p in d["per"]]
        total = max(sum(m["stage"].values()), 1)
        tips = {"new": "not seen yet", "learning": "remembered for less than 3 days", "young": "for less than 3 weeks", "long-term": "for 3 weeks or more", "set aside": "suspended"}
        fc = [(n, [v], f"{n}: {v} cards") for n, v in zip(["now"] + [time.strftime("%a", time.localtime(time.time() + i * 86400)) for i in range(1, 7)], m["forecast"])]
        cal = [(n, (m["confidence"].get(k) or {}).get("ok") or 0, f"{(m['confidence'].get(k) or {}).get('ok') or 0}%", f"{n}: right {(m['confidence'].get(k) or {}).get('ok')}% of "
                f"{(m['confidence'].get(k) or {}).get('n')} times") for n, k in (("unsure", "1"), ("fairly sure", "2"), ("sure", "3")) if (m["confidence"].get(k) or {}).get("n")]
        hours = [(f"{x['h']}–{x['h'] + 3} h", x["ok"] or 0, f"{x['ok']}%", f"{x['h']} to {x['h'] + 3} h: {x['ok']}% of {x['n']} remembered") for x in m["hours"] if x["n"] >= 10]
        self.st_panels(
            [("remembered %, of cards seen before", self.st_plot(150, [r for r in ret if r[1] is not None],
                                                                 lambda cr, w, h, hits: line(cr, w, h, hits, ret, self.st_col, lambda v: f"{v}%", 0, 100), "after the first reviews of older cards")),
             ("where your cards stand", self.st_bars([(k, v, str(v), f"{k} ({tips[k]}): {v}, {round(100 * v / total)}%") for k, v in m["stage"].items()]))],
            [("how sure you were → how often right", self.st_bars(cal, 100, none="say how sure you are before the answer (j k l): it shows here")),
             ("when in the day you remember best (60 days)", self.st_bars(hours, 100, none="after about 10 reviews in a part of the day"))],
            [("reviews ahead", self.st_plot(120, [f for f in fc if f[1][0]], lambda cr, w, h, hits: columns(cr, w, h, hits, fc, [self.st_col]), "nothing due this week")),
             ("cards that are hard to learn as they are written", *self.st_lint())])

    def st_lint(self):
        box = vbox(4)
        bar = hbox(6)
        fix = button("fix with Claude", lambda: term("lint", "fix"), "Claude rewrites each (you confirm)")
        fix.set_visible(False)
        bar.append(fix)
        bar.append(button("fit scheduler", lambda: term("optimize"), "fit the spacing to how you forget (after about 1000 reviews)"))
        bar.append(button("Anki export", lambda: self.bg(["export"], "exporting…"), "a file Anki can import"))

        def done(items):
            fix.set_visible(bool(items))
            for it in (items or [])[:6]:
                r = hbox(8)
                info = vbox(0, hexpand=True)
                info.append(ell(label(it["front"], "b"), 40))
                info.append(label(it["why"], "warn", wrap=True))
                r.append(info)
                r.append(button("edit", lambda it=it: edit_file(it["file"], it["line"]), f"{it['subject']}/{it['topic']}"))
                box.append(r)
            box.append(label(f"and {len(items) - 6} more (learn lint)" if items and len(items) > 6 else "" if items else "the cards look fine", "dim"))

        json_async(["lint"], done)
        return box, bar

    # -------------------------------------------------------------- errors --
    def st_errors_tab(self, d):
        e = d["errors"]
        add = hbox(6)
        self.err_entry = Gtk.Entry(placeholder_text="what went wrong (e.g. forgot the minus in the quotient rule)", hexpand=True)
        self.err_entry.connect("activate", lambda *_: self.add_error())
        add.append(self.err_entry)
        self.err_subject = Gtk.DropDown.new_from_strings(["no subject"])
        self.with_topics(lambda: set_strings(self.err_subject, ([] if d["space"] else ["no subject"]) + list(self.topics)), False)
        add.append(self.err_subject)
        self.err_why = Gtk.DropDown.new_from_strings(WHY)
        add.append(self.err_why)
        add.append(button("log it", self.add_error, "into the error log; the weekly review and the sheets use it", "go"))
        self.st_panels([("log a mistake", add)])
        share = lambda rows: [(k, v, str(v), f"{k}: {v} of {e['n']}") for k, v in rows]  # noqa: E731
        self.st_panels([("why", self.st_bars(share(e["why"]))), ("where", self.st_bars(share(e["subject"])))])
        rows = vbox(6)
        for x in e["list"]:
            r = hbox(8)
            r.append(label(when(x["t"]), "dim"))
            r.append(pill(x.get("why") or "?"))
            r.append(rich(x["what"], hexpand=True))
            r.append(label("/".join(y for y in (x.get("subject"), x.get("topic")) if y), "dim"))
            rows.append(r)
        if not e["list"]:
            rows.append(label("none logged: blurts, sheets and drills add theirs by themselves", "dim"))
        self.st_panels([(f"the log · {e['n']}", rows)])

    def add_error(self):
        what = self.err_entry.get_text().strip()
        if what:
            subj = picked(self.err_subject)
            self.err_entry.set_text("")
            self.run_then(["err", what, WHY[self.err_why.get_selected()]] + ([subj] if subj and subj != "no subject" else []), self.load_stats,
                          lambda _m: self.err_entry.set_text(what))

    # ------------------------------------------------------------ activity --
    def st_activity_tab(self, d):
        rows, last = vbox(5), None
        for a in d["activity"]:
            dd = time.strftime("%A, %d %B", time.localtime(a["t"]))
            if dd != last:
                rows.append(section(dd))
                last = dd
            r = hbox(8)
            r.append(label(time.strftime("%H:%M", time.localtime(a["t"])), "dim"))
            what = KIND.get(a["kind"], a["kind"])
            if a["kind"] == "drill":
                what = DRILL.get(a.get("drill")) or {"interview": "interview question", "konjugation": "forms"}.get(a["topic"], (a["topic"] or "drill").replace("-", " "))
            r.append(label(what, "b"))
            where = f"{a['subject']}/{a['topic']}" if a.get("topic") and a["kind"] not in ("drill", "problem", "move", "cards") else a["subject"] or ""
            r.append(ell(label(a.get("name") or a.get("q") or self.name_of(where), "dim"), 60))
            if a.get("secs"):
                r.append(label(f"{a['secs'] // 60}:{a['secs'] % 60:02d}", "dim"))
            said = f"{a['n']} card{'s' if a['n'] != 1 else ''}, {a['score']}%" if a["kind"] == "cards" else f"{a['score']}%" if a.get("score") is not None else f"{a['n']:+g}" if a.get("topic") == "market-making" \
                else f"{a['n']} right" if a.get("n") is not None and a["kind"] == "drill" else ""
            if said:
                r.append(pill(said))
            rows.append(r)
        if not d["activity"]:
            rows.append(label("nothing in this period yet", "dim"))
        self.st_panels([("what you did", rows)])
        got = sum(a["got"] for a in d["achievements"])
        self.st_body.append(section(f"achievements · {got} of {len(d['achievements'])}"))
        fb = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, min_children_per_line=3, homogeneous=True, column_spacing=8, row_spacing=8)
        for a in d["achievements"]:
            b = vbox(2)
            b.add_css_class("ach")
            b.add_css_class("got" if a["got"] else "locked")
            b.append(label(("★ " if a["got"] else "☆ ") + a["name"], "b"))
            b.append(label(a["how"], "dim", wrap=True))
            fb.append(b)
        self.st_body.append(fb)
