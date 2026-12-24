"""day-app's week: the calendar with the study sessions (Plan) and how it went (Week).

A mixin of the window in dayapp.py; it shows `day json plan|suggest|week` and changes things with `day save plan`.
In the calendar lessons, appointments, sessions and reminders have colours of their own; all-day events are a thin
line over the days they span. A click on a session or a reminder opens the form below the week (Escape closes it).
"""

import datetime as dt
import json

from gi.repository import GLib, Gtk, Pango

from daynow import menu, timeline
from hubgtk import button, clear, hbox, label, pill, run_async, tool, vbox


def day_name(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d:%a} {d.day}.{d.month}."


def narrow(text, *classes):
    """A label that gives way: seven columns share the width, whatever they hold."""
    lb = label(text, *classes, hexpand=True)
    lb.set_ellipsize(Pango.EllipsizeMode.END)
    lb.set_max_width_chars(1)
    return lb


def spans(days):
    """All-day events as (title, first column, how many days), each once however long it lasts."""
    out, open_ = [], {}
    for i, day in enumerate(days):
        names = [e["title"].strip() for e in day["events"] if not e["start"]]
        for name in names:
            if name in open_ and open_[name][1] + open_[name][2] == i:
                open_[name][2] += 1
            else:
                open_[name] = [name, i, 1]
                out.append(open_[name])
    return out


def lanes(bars):
    """Bars that do not overlap share a row."""
    rows = []
    for name, first, n in sorted(bars, key=lambda b: (b[1], -b[2])):
        row = next((r for r in rows if all(first >= f + k or first + n <= f for _x, f, k in r)), None)
        if row is None:
            rows.append(row := [])
        row.append((name, first, n))
    return rows


class PlanPage:
    # ---- the week as a calendar ----
    def fill_plan(self, box, d):
        self.head(d["today"], "plan")
        monday = dt.date.fromisoformat(d["monday"])
        nav = hbox(4)
        nav.append(button("‹", lambda: self.show_week(monday, -7), "the week before", "chip"))
        nav.append(button("this week", lambda: self.show_week(None), None, "chip on" if d["today"][:10] >= d["monday"] and
                          d["today"] < (monday + dt.timedelta(days=7)).isoformat() else "chip"))
        nav.append(button("›", lambda: self.show_week(monday, 7), "the week after", "chip"))
        nav.append(Gtk.Box(hexpand=True))
        for kind, word in (("lesson", "school"), ("event", "calendar"), ("session", "study"), ("reminder", "reminder")):
            nav.append(label(f"▌{word}", f"kind-{kind}"))
        box.append(nav)

        grid = Gtk.Grid(column_homogeneous=True, column_spacing=6, row_spacing=3)
        for i, day in enumerate(d["days"]):
            h = label(day_name(day["date"]), "dayname", xalign=0.5)
            grid.attach(h, i, 0, 1, 1)
        top = lanes(spans(d["days"]))
        for r, row in enumerate(top, 1):
            for name, first, n in row:
                lb = narrow(name, "allday")
                lb.set_tooltip_text(f"{name}  (all day)")
                grid.attach(lb, first, r, n, 1)
        for i, day in enumerate(d["days"]):
            col = vbox(3)
            col.add_css_class("daycol")
            if day["today"]:
                col.add_css_class("today")
            if les := day["lessons"]:
                inside = vbox(0)
                inside.append(narrow(f"{les[0]['start']}–{max(p['end'] for p in les)}", "mono"))
                inside.append(narrow(f"school, {len(les)}", "topic"))
                b = Gtk.Button(child=inside)
                b.add_css_class("cell")
                b.add_css_class("lesson")
                b.set_tooltip_text("\n".join(f"{p['start']} {p['title']} {p['room']}" for p in les))
                col.append(b)
            for start, end, kind, text, topic, item in timeline({**day, "lessons": []}):
                col.append(self.cell(day["date"], start, end, kind, text, topic, item))
            foot = hbox(2, halign=Gtk.Align.CENTER, valign=Gtk.Align.END, vexpand=True, margin_top=8)
            foot.append(button("+", lambda x=day["date"]: self.edit_session(x), "a session on this day", "chip"))
            if day["date"] >= d["today"]:
                foot.append(button("plan", lambda x=day["date"]: self.suggest(x), "what should be studied that day, in the free time", "chip"))
            col.append(foot)
            grid.attach(col, i, len(top) + 1, 1, 1)
        grid.set_size_request(-1, 340)
        box.append(grid)
        self.editor = vbox(8)
        self.editor.add_css_class("panel2")
        self.editor.set_visible(False)
        box.append(self.editor)
        if wanted := self.pending_suggest:
            self.pending_suggest = None
            self.suggest(wanted)

    def cell(self, date, start, end, kind, text, topic, item):
        inside = vbox(0)
        head = hbox(4)
        if kind == "session":
            mark = {"done": "✓ ", "skipped": "– ", "running": "● "}.get(item["state"], "")
            head.append(label(f"{mark}{start}", "mono", "warn" if item["late"] and item["state"] == "todo" else ""))
            if item["repeat"]:
                head.append(label("⟳", "dim"))
        else:
            head.append(label(start, "mono"))
            if kind == "reminder" and item["repeat"]:
                head.append(label("⟳", "dim"))
        inside.append(head)
        inside.append(narrow(text))
        if topic:
            inside.append(narrow(topic, "topic"))
        tip = f"{text}\n{topic}".strip() + (f"\n{start}–{end}" if end else "")
        if kind == "event":
            inside.add_css_class("cell")
            inside.add_css_class("event")
            inside.set_tooltip_text(tip)
            return inside
        b = Gtk.Button(child=inside)
        b.add_css_class("cell")
        b.add_css_class(kind)
        if kind == "session":
            b.add_css_class({"done": "done", "skipped": "done", "running": "running"}.get(item["state"], "todo"))
            tip += f"\n{item['min']} minutes" + ("\nruns into the wind-down" if item["late"] else "") + (f"\n{item['rating']}" if item["rating"] not in ("", "-") else "")
            b.connect("clicked", lambda *_: self.edit_session(date, item))
        else:
            tip += f"\n{item['repeat']}" if item["repeat"] else ""
            b.connect("clicked", lambda *_: self.edit_reminder(date, item))
        b.set_tooltip_text(tip + "\nclick to change it")
        return b

    @staticmethod
    def step(asked, monday, days):
        """The week to ask for: from the one asked for last, so quick clicks add up while the first answer is on its way."""
        if not monday:  # this week
            return (dt.date.today() - dt.timedelta(days=dt.date.today().weekday())).isoformat()
        return ((dt.date.fromisoformat(asked[:10]) if asked else monday) + dt.timedelta(days=days)).isoformat()

    def show_week(self, monday, days=0):
        self.week_of = self.step(self.week_of, monday, days)
        self.load(keep=True)

    def show_past(self, monday, days=0):
        self.went_of = self.step(self.went_of, monday, days)
        self.went_of = min(self.went_of, self.step("", None, 0))  # never past this week
        self.load(keep=True)

    def open_editor(self, title):
        clear(self.editor)
        self.editor.set_visible(True)
        h = hbox(6)
        h.append(label(title.upper(), "section", hexpand=True))
        h.append(button("✕", lambda: self.back(), "close (Escape)", "flat"))
        self.editor.append(h)
        sc = self.editor.get_ancestor(Gtk.ScrolledWindow)
        if sc:  # the form is under the week: bring it into view
            GLib.timeout_add(80, lambda: (sc.get_vadjustment().set_value(sc.get_vadjustment().get_upper()), False)[1])

    def edit_session(self, date, item=None):
        """The form below the calendar: a new session on `date`, or the one clicked."""
        s = item or {}
        self.open_editor(f"{'change' if item else 'new session'}  ·  {day_name(date)}")
        if item and item["state"] == "running":
            row = hbox(8)
            row.append(label(f"{item['subject']} is running. Stop it to change or delete it.", hexpand=True))
            row.append(button("Stop", lambda: self.plan({"op": "stop"}), None, "go"))
            self.editor.append(row)
            return
        row = hbox(6)
        subject = Gtk.Entry(text=s.get("subject", ""), placeholder_text="subject", width_chars=10)
        topic = Gtk.Entry(text=s.get("topic", ""), placeholder_text="what exactly (optional)", hexpand=True, width_chars=8)
        first = dt.date.fromisoformat(date) - dt.timedelta(days=dt.date.fromisoformat(date).weekday())
        days = [(first + dt.timedelta(days=i)).isoformat() for i in range(21)]
        to = Gtk.DropDown.new_from_strings([day_name(x) for x in days])
        to.set_selected(days.index(date))
        start = Gtk.Entry(text=s.get("start", "16:00"), width_chars=5, max_width_chars=5)
        minutes = Gtk.SpinButton.new_with_range(5, 480, 5)
        minutes.set_value(s.get("min", 45))
        weekly = Gtk.CheckButton(label="every week", active=bool(s.get("repeat")))
        for w in (subject, topic, to, start, minutes, label("min", "dim"), weekly):
            row.append(w)
        self.editor.append(row)
        hint = label("", "dim")
        self.editor.append(hint)
        if s.get("repeat"):
            weekly.connect("toggled", lambda w: hint.set_text("" if w.get_active() else "not every week: from here on, the series ends with this one"))

        def fields():
            return {"start": start.get_text(), "subject": subject.get_text(), "topic": topic.get_text(),
                    "min": int(minutes.get_value()), "repeat": "weekly" if weekly.get_active() else ""}

        def save(only=True):
            if item:
                self.plan({"op": "edit", "id": item["id"], "date": date, "to": days[to.get_selected()], "only": only, **fields()})
            else:
                self.plan({"op": "add", "rows": [{"date": days[to.get_selected()], **fields()}]})

        for e in (subject, topic, start):
            e.connect("activate", lambda *_: save())
        acts = hbox(6, halign=Gtk.Align.END)
        if item:
            what = {"id": item["id"], "date": date}
            if item["repeat"]:
                acts.append(menu("delete", [("only this one", lambda: self.plan({"op": "delete", **what})),
                                              ("this one and the later ones", lambda: self.plan({"op": "delete", "later": True, **what}))]))
            else:
                acts.append(menu("delete", [("delete this session", lambda: self.plan({"op": "delete", **what}))]))
            if item["state"] == "todo":
                acts.append(button("skip", lambda: self.plan({"op": "skip", **what})))
                acts.append(button("done", lambda: self.plan({"op": "done", **what})))
                acts.append(button("start now", lambda: self.start_session(what)))
            else:
                acts.append(button("back to todo", lambda: self.plan({"op": "reopen", **what}), f"it is {item['rating'] or item['state']} now"))
            if item["repeat"]:
                acts.append(button("Save from here on", lambda: save(False), "this one and the later weeks; the weeks before stay"))
        acts.append(button(("Save this one" if s.get("repeat") else "Save") if item else "Add", save, "Enter does the same", "go"))
        self.editor.append(acts)
        subject.grab_focus()

    def edit_reminder(self, date, item):
        self.open_editor(f"reminder  ·  {day_name(date)}" + (f"  ·  {item['repeat']}" if item["repeat"] else ""))
        row = hbox(6)
        text = Gtk.Entry(text=item["text"], hexpand=True)
        at = Gtk.Entry(text=item["time"], width_chars=5, max_width_chars=5)
        row.append(text)
        first = dt.date.fromisoformat(date) - dt.timedelta(days=dt.date.fromisoformat(date).weekday())
        days = [(first + dt.timedelta(days=i)).isoformat() for i in range(21)]
        to = Gtk.DropDown.new_from_strings([day_name(x) for x in days])
        to.set_selected(days.index(date))
        if not item["repeat"]:
            row.append(to)
        row.append(at)
        self.editor.append(row)

        def save():
            self.plan({"op": "reminder", "id": item["id"], "to": days[to.get_selected()], "time": at.get_text(), "text": text.get_text()})

        for e in (text, at):
            e.connect("activate", lambda *_: save())
        acts = hbox(6, halign=Gtk.Align.END)
        if item["repeat"]:
            acts.append(menu("delete", [("only this day", lambda: self.plan({"op": "unremind", "id": item["id"], "date": date})),
                                          (f"all of them ({item['repeat']})", lambda: self.plan({"op": "unremind", "id": item["id"]}))]))
        else:
            acts.append(menu("delete", [("delete this reminder", lambda: self.plan({"op": "unremind", "id": item["id"]}))]))
        acts.append(button("Save", save, "Enter does the same", "go"))
        self.editor.append(acts)
        text.grab_focus()

    # ---- plan my day ----
    def plan_day(self, date):
        self.pending_suggest, self.week_of = date, date
        self.go("plan")

    def suggest(self, date):
        self.open_editor(f"a plan for {day_name(date)}")
        self.editor.append(label("looking for free time …", "dim"))
        editor = self.editor

        def done(_ok, out, err):
            if editor is not self.editor or not editor.get_visible():
                return
            self.open_editor(f"a plan for {day_name(date)}  ·  untick what you do not want")
            try:
                d = json.loads(out)
            except ValueError:
                editor.append(label(err.strip() or "no answer", "down", wrap=True))
                return
            checks = []
            for r in d["rows"]:
                chk = Gtk.CheckButton(label=f"{r['start']}  {r['min']:>3} min   {r['subject']}: {self.cut(r['topic'], 40)}", active=True)
                chk.set_tooltip_text(r.get("why", ""))
                editor.append(chk)
                checks.append((chk, r))
            if not d["rows"]:
                editor.append(label("nothing to add: it is planned already, learn asks for nothing, or the day is full", "dim", wrap=True))
            if d["left"]:
                editor.append(label(f"{d['left']} more did not fit", "warn"))
            if checks:
                editor.append(button("Add them", lambda: self.plan({"op": "add", "rows": [{**r, "date": date} for c, r in checks if c.get_active()]}),
                                     None, "go"))

        run_async([tool("day"), "json", "suggest", date], done)

    # ---- how the week went ----
    def fill_week(self, box, d):
        self.head(d["monday"], "week")
        monday = dt.date.fromisoformat(d["monday"])
        this = dt.date.today() < monday + dt.timedelta(days=7)
        self.subtitle.set_text(f"{day_name(d['monday'])} to {day_name(d['days'][-1])}, week {monday.isocalendar().week}   ·   how it went")
        nav = hbox(4)
        nav.append(button("‹", lambda: self.show_past(monday, -7), "the week before", "chip"))
        nav.append(button("this week", lambda: self.show_past(None), None, "chip on" if this else "chip"))
        after = button("›", lambda: self.show_past(monday, 7), "the week after", "chip")
        after.set_sensitive(not this)
        nav.append(after)
        box.append(nav)
        p = self.panel("study sessions")
        most = max((s["planned"] for s in d["subjects"]), default=0)
        for s in d["subjects"]:
            row = hbox(10)
            name = label(self.cut(s["subject"], 16))
            name.set_width_chars(14)
            row.append(name)
            row.append(Gtk.LevelBar(min_value=0, max_value=most or 1, value=s["done"], hexpand=True, valign=Gtk.Align.CENTER))
            row.append(label(f"{s['done']} of {s['planned']} min", "mono"))
            for w in ("good", "ok", "hard"):
                if s[w]:
                    row.append(pill(f"{s[w]} {w}", "warn" if w == "hard" else ""))
            p.append(row)
        if not d["subjects"]:
            p.append(label("no sessions this week", "dim"))
        box.append(p)
        cols = hbox(12, homogeneous=True)
        if d["habits"]:
            p = self.panel("habits")
            grid = Gtk.Grid(column_spacing=12, row_spacing=4)
            for i, day in enumerate(d["days"]):
                grid.attach(label(day_name(day)[:2], "dim"), i + 1, 0, 1, 1)
            for n, h in enumerate(d["habits"], 1):
                grid.attach(label(self.cut(h["name"], 18)), 0, n, 1, 1)
                for i, done in enumerate(h["week"]):
                    grid.attach(label("✓" if done else "·", "up" if done else "dim"), i + 1, n, 1, 1)
                grid.attach(label(f"{h['streak']} in a row", "dim"), 8, n, 1, 1)
            p.append(grid)
            cols.append(p)
        if d["time"]:
            p = self.panel("screen")
            self.bars(p, d["time"])
            cols.append(p)
        if cols.get_first_child():
            box.append(cols)
        if d["tests"]:
            p = self.panel("ahead")
            for t in d["tests"]:
                p.append(self.line(self.days(t["days"]), t["title"], "down" if t["days"] <= 3 else "warn"))
            box.append(p)
        next_monday = dt.date.today() + dt.timedelta(days=7 - dt.date.today().weekday())
        self.foot.append(button("Plan next week", lambda: (setattr(self, "week_of", next_monday.isoformat()), self.go("plan")),
                                "sessions marked every week are there already", "go"))
