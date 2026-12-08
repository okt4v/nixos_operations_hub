"""day-app's week: the calendar with the study sessions (Plan) and how it went (Week).

A mixin of the window in dayapp.py; it shows `day json plan|suggest|week` and changes things with `day save plan`.
"""

import datetime as dt
import json

from gi.repository import Gtk, Pango

from daynow import timeline
from hubgtk import button, clear, hbox, label, run_async, tool, vbox


def day_name(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d:%a} {d.day}.{d.month}."


def narrow(text, *classes):
    """A label that gives way: seven columns share the width, whatever they hold."""
    lb = label(text, *classes, hexpand=True)
    lb.set_ellipsize(Pango.EllipsizeMode.END)
    lb.set_max_width_chars(1)
    return lb


class PlanPage:
    # ---- the week as a calendar ----
    def fill_plan(self, box, d):
        self.heading(d["today"], "")
        monday = dt.date.fromisoformat(d["monday"])
        nav = hbox(4)
        nav.append(button("‹", lambda: self.show_week(monday - dt.timedelta(days=7)), "the week before"))
        nav.append(button("this week", lambda: self.show_week(None)))
        nav.append(button("›", lambda: self.show_week(monday + dt.timedelta(days=7)), "the week after"))
        hint = narrow("click a session to change it · + adds one · plan fills a day's free time", "dim")
        hint.set_xalign(1.0)
        nav.append(hint)
        box.append(nav)

        grid = hbox(6, homogeneous=True)
        for day in d["days"]:
            col = vbox(3)
            col.add_css_class("panel")
            col.append(label(day_name(day["date"]), "title" if day["today"] else "head", xalign=0.5))
            if les := day["lessons"]:
                lb = narrow(f"{les[0]['start']}–{max(p['end'] for p in les)}", "dim")
                lb.set_tooltip_text("\n".join(f"{p['start']} {p['title']} {p['room']}" for p in les))
                col.append(lb)
            for start, end, kind, text, item in timeline({**day, "lessons": []}):
                col.append(self.cell(day["date"], start, end, kind, text, item))
            foot = hbox(2, halign=Gtk.Align.CENTER, valign=Gtk.Align.END, vexpand=True, margin_top=8)
            foot.append(button("+", lambda x=day["date"]: self.edit_session(x), "a session on this day", "small"))
            if day["date"] >= d["today"]:
                foot.append(button("plan", lambda x=day["date"]: self.suggest(x), "what should be studied that day, in the free time", "small"))
            col.append(foot)
            grid.append(col)
        grid.set_size_request(-1, 360)
        box.append(grid)
        self.editor = vbox(6)
        box.append(self.editor)
        if wanted := self.pending_suggest:
            self.pending_suggest = None
            self.suggest(wanted)

    def cell(self, date, start, end, kind, text, item):
        if kind == "session":
            mark = {"done": "✓ ", "skipped": "– ", "running": "● "}.get(item["state"], "")
            b = Gtk.Button()
            inside = vbox(0)
            inside.append(label(f"{mark}{start}" + (" ⟳" if item["repeat"] else ""), "down" if item["late"] and item["state"] == "todo" else "up", "mono"))
            inside.append(narrow(text))
            b.set_child(inside)
            b.set_tooltip_text(f"{text}\n{item['min']} minutes" + ("\nruns into the wind-down" if item["late"] else ""))
            b.connect("clicked", lambda *_: self.edit_session(date, item))
            return b
        lb = narrow(f"{start} {text}".strip(), "warn" if kind == "reminder" else "acc")
        lb.set_tooltip_text(f"{text}  {start}–{end}" if end else f"{start} {text}".strip())
        if kind != "reminder":
            return lb
        b = Gtk.Button(child=lb, tooltip_text=f"{text}\nclick to remove this reminder")
        b.connect("clicked", lambda *_: self.plan({"op": "unremind", "id": item["id"]}))
        return b

    def show_week(self, monday):
        self.week_of = monday.isoformat() if monday else ""
        self.load()

    def edit_session(self, date, item=None):
        """The form below the calendar: a new session on `date`, or the one clicked."""
        clear(self.editor)
        s = item or {}
        self.editor.append(label(f"{'CHANGE' if item else 'NEW SESSION'}   {day_name(date)}", "head"))
        row = hbox(6)
        subject = Gtk.Entry(text=s.get("subject", ""), placeholder_text="subject", width_chars=12)
        topic = Gtk.Entry(text=s.get("topic", ""), placeholder_text="what exactly (optional)", hexpand=True)
        first = dt.date.fromisoformat(date) - dt.timedelta(days=dt.date.fromisoformat(date).weekday())
        days = [(first + dt.timedelta(days=i)).isoformat() for i in range(21)]
        to = Gtk.DropDown.new_from_strings([day_name(x) for x in days])
        to.set_selected(days.index(date))
        start = Gtk.Entry(text=s.get("start", "16:00"), width_chars=6, max_width_chars=6)
        minutes = Gtk.SpinButton.new_with_range(5, 480, 5)
        minutes.set_value(s.get("min", 45))
        weekly = Gtk.CheckButton(label="every week", active=bool(s.get("repeat")))
        for w in (subject, topic, to, start, minutes, label("min", "dim"), weekly):
            row.append(w)
        self.editor.append(row)

        def fields():
            return {"start": start.get_text(), "subject": subject.get_text(), "topic": topic.get_text(),
                    "min": int(minutes.get_value()), "repeat": "weekly" if weekly.get_active() else ""}

        def save():
            if item:
                self.plan({"op": "edit", "id": item["id"], "date": date, "to": days[to.get_selected()], **fields()})
            else:
                self.plan({"op": "add", "rows": [{"date": days[to.get_selected()], **fields()}]})

        for e in (subject, topic, start):
            e.connect("activate", lambda *_: save())
        acts = hbox(6, halign=Gtk.Align.END)
        if item:
            what = {"id": item["id"], "date": date}
            if item["repeat"]:
                acts.append(button("delete this one", lambda: self.plan({"op": "delete", **what})))
                acts.append(button("delete from here on", lambda: self.plan({"op": "delete", "later": True, **what})))
            else:
                acts.append(button("delete", lambda: self.plan({"op": "delete", **what})))
            if item["state"] == "todo":
                acts.append(button("skip", lambda: self.plan({"op": "skip", **what})))
                acts.append(button("done", lambda: self.plan({"op": "done", **what})))
                acts.append(button("start now", lambda: self.start_session(what)))
        acts.append(button("Save" if item else "Add", save, None, "go"))
        self.editor.append(acts)
        subject.grab_focus()

    # ---- plan my day ----
    def plan_day(self, date):
        self.pending_suggest, self.week_of = date, date
        self.go("plan")

    def suggest(self, date):
        clear(self.editor)
        self.editor.append(label("looking for free time …", "dim"))
        editor = self.editor

        def done(_ok, out, err):
            if editor is not self.editor:
                return
            clear(editor)
            try:
                d = json.loads(out)
            except ValueError:
                editor.append(label(err.strip() or "no answer", "down", wrap=True))
                return
            editor.append(label(f"A PLAN FOR {day_name(date).upper()}   untick what you do not want", "head"))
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
        self.title.set_text(f"WEEK OF {day_name(d['monday']).upper()}")
        most = max((s["planned"] for s in d["subjects"]), default=0)
        for s in d["subjects"]:
            row = hbox(10)
            name = label(self.cut(s["subject"], 16))
            name.set_width_chars(16)
            row.append(name)
            row.append(Gtk.LevelBar(min_value=0, max_value=most or 1, value=s["done"], hexpand=True, valign=Gtk.Align.CENTER))
            n = label(f"{s['done']} of {s['planned']} min", "mono", xalign=1.0)
            n.set_width_chars(16)
            row.append(n)
            feel = label("  ".join(f"{s[w]} {w}" for w in ("good", "ok", "hard") if s[w]), "warn" if s["hard"] else "dim")
            feel.set_width_chars(18)
            row.append(feel)
            box.append(row)
        if not d["subjects"]:
            box.append(label("no sessions this week", "dim"))
        if d["habits"]:
            box.append(label("HABITS", "head"))
            grid = Gtk.Grid(column_spacing=18, row_spacing=4)
            for i, day in enumerate(d["days"]):
                grid.attach(label(day_name(day)[:3], "dim"), i + 1, 0, 1, 1)
            for n, h in enumerate(d["habits"], 1):
                grid.attach(label(h["name"]), 0, n, 1, 1)
                for i, done in enumerate(h["week"]):
                    grid.attach(label("✓" if done else "·", "up" if done else "dim"), i + 1, n, 1, 1)
                grid.attach(label(f"{h['streak']} in a row", "dim"), 8, n, 1, 1)
            box.append(grid)
        if d["time"]:
            box.append(label("SCREEN", "head"))
            self.bars(box, d["time"])
        if d["tests"]:
            box.append(label("AHEAD", "head"))
            for t in d["tests"]:
                box.append(self.line(self.days(t["days"]), t["title"], "down" if t["days"] <= 3 else "warn"))
        next_monday = dt.date.fromisoformat(d["monday"]) + dt.timedelta(days=7)
        self.foot.append(button("Plan next week", lambda: (setattr(self, "week_of", next_monday.isoformat()), self.go("plan")),
                                "sessions marked every week are there already", "go"))
