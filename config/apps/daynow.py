"""day-app's first page: what to do now, today by the hour, a line to type into, habits and the other apps.

A mixin of the window in dayapp.py; it shows `day json now` and changes things with `day save plan`.
"""

from gi.repository import Gtk

from hubgtk import button, hbox, label, run_async, tool, vbox
from hubicons import ibutton

QUICK = "mathe 16:00 45   ·   englisch fri 17:00 weekly   ·   remind 18:00 call mum   ·   habit read   ·   t buy paper"
APPS = (("Study", ("learn", "app"), "lessons, cards, tests (Super+Ctrl+L)"),
        ("Links", ("bkmarker", "app"), "bkmarker (Super+Ctrl+B)"),
        ("Notes", ("pad", "note"), "the inbox note (Super+Ctrl+N)"),
        ("Calendar", ("pad", "agenda"), "ikhal (Super+Ctrl+A)"),
        ("Mail", ("pad", "mail"), "Super+Ctrl+E"),
        ("Widgets", ("widgets", "app"), "the dashboard on the wallpaper"),
        ("Settings", ("settings",), "Super+Shift+W"),
        ("Guide", ("docs",), "how everything works"))


def timeline(t):
    """(start, end, kind, text, session) of one day, all-day events first."""
    rows = [(p["start"], p["end"], "school", f"{p['title']}  {p['room']}".strip(), None) for p in t["lessons"]]
    rows += [(e["start"], e["end"], "event", e["title"], None) for e in t["events"]]
    rows += [(s["start"], "", "session", f"{s['subject']}  {s['topic']}".strip(), s) for s in t["sessions"]]
    rows += [(r["time"], "", "reminder", r["text"], r) for r in t["reminders"]]
    return sorted(rows, key=lambda r: r[0])


class NowPage:
    def fill_now(self, box, d):
        self.heading(d["day"], "")
        card, c = vbox(4), d["card"]
        card.add_css_class("panel")
        top = hbox(10)
        words = vbox(2, hexpand=True)
        words.append(label(c["title"], "head", wrap=True))
        words.append(label(c["sub"], "dim", wrap=True))
        for side in ("start", "end"):
            getattr(top, f"set_margin_{side}")(10)
        top.append(words)
        for text, cb, cls in self.card_buttons(d):
            b = button(text, cb, cls=cls)
            b.set_valign(Gtk.Align.CENTER)
            top.append(b)
        card.append(top)
        box.append(card)
        if r := d["rate"]:
            row = hbox(6)
            row.append(label(f"How did {r['subject']} go?", "warn", hexpand=True))
            for word in ("good", "ok", "hard"):
                row.append(button(word, lambda w=word, r=r: self.plan({"op": "rate", "id": r["id"], "date": r["date"], "rating": w},
                                                                      lambda w=w, r=r: self.rated(r, w))))
            box.append(row)

        quick = Gtk.Entry(placeholder_text=QUICK)
        quick.connect("activate", lambda e: e.get_text().strip() and self.plan({"op": "quick", "text": e.get_text()}))
        box.append(quick)
        self.quick = quick

        cols = hbox(28, homogeneous=True)
        left, right = vbox(4), vbox(4)
        cols.append(left)
        cols.append(right)
        box.append(cols)
        left.append(label("TODAY", "head"))
        rows = timeline(d["timeline"])
        for row in rows:
            left.append(self.today_row(d["day"], *row))
        if not rows:
            left.append(label("nothing with a time yet", "dim"))
        left.append(button("plan my day", lambda: self.plan_day(d["day"]), "learn's plan, placed into the free time; you see it before it is saved"))

        right.append(label("THREE THINGS", "head"))
        for p in d["picks"]:
            right.append(self.line("✓" if p["done"] else "○", p["text"], "up" if p["done"] else "acc"))
        if not d["picks"]:
            right.append(button("choose them", lambda: self.go("morning")))
        if d["tests"]:
            right.append(label("TESTS", "head"))
            for t in d["tests"]:
                right.append(self.line(self.days(t["days"]), t["title"], "down" if t["days"] <= 3 else "warn"))
        if d["homework"]:
            right.append(label("HOMEWORK", "head"))
            for h in d["homework"][:5]:
                right.append(self.line(self.days(h["days"]), h["text"], "down" if h["days"] <= 1 else "dim"))

        box.append(label("HABITS", "head"))
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6)
        for h in d["habits"]:
            row = hbox(4)
            chk = Gtk.CheckButton(label=h["name"] + (f"  · {h['streak']}" if h["streak"] > 1 else ""), active=h["done"])
            chk.connect("toggled", lambda w, h=h: self.plan({"op": "tick", "id": h["id"], "date": d["day"], "done": w.get_active()}))
            row.append(chk)
            row.append(ibutton("close", lambda h=h: self.plan({"op": "unhabit", "id": h["id"]}), "remove this habit", size=10))
            flow.append(row)
        box.append(flow if d["habits"] else label('none yet: type "habit read" in the line above', "dim"))

        box.append(label("OPEN", "head"))
        apps = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=8)
        for name, cmd, tip in APPS:
            apps.append(button(name, lambda c=cmd: run_async([tool(c[0]), *c[1:]]), tip))
        box.append(apps)
        modes = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=11)
        for m in d["modes"]:
            modes.append(button(m, lambda m=m: run_async([tool("mode"), m]), f"mode {m}", "small"))
        box.append(modes)
        quick.grab_focus()

    def card_buttons(self, d):
        c = d["card"]
        if c["kind"] == "running":
            return [("Stop", lambda: self.plan({"op": "stop"}), None), ("Study window", lambda: run_async([tool("learn"), "app"]), "go")]
        if c["kind"] == "session":
            what = {"id": c["id"], "date": c["date"]}
            return [("Skip", lambda: self.plan({"op": "skip", **what}), None), ("Start", lambda: self.start_session(what), "go")]
        if c["kind"] == "lesson":
            return []
        return [(f"Focus {m} min", lambda m=m: self.plan({"op": "start", "subject": "focus", "minutes": m}), None) for m in (25, 50)] + [
            ("Plan my day", lambda: self.plan_day(d["day"]), "go")]

    def today_row(self, day, start, end, kind, text, item):
        row = hbox(8)
        cls = {"school": "dim", "event": "acc", "session": "up", "reminder": "warn"}[kind]
        when = label(start or "all day", cls, "mono")
        when.set_width_chars(7)
        row.append(when)
        t = label(self.cut(text, 34), hexpand=True)
        t.set_tooltip_text(f"{text}\n{start}–{end}" if end else text)
        row.append(t)
        if kind == "session":
            what = {"id": item["id"], "date": day}
            if item["state"] == "todo":
                if item["late"]:
                    row.append(label("late", "down"))
                row.append(ibutton("play", lambda: self.start_session(what), f"start {item['min']} minutes", size=12))
                row.append(ibutton("check", lambda: self.plan({"op": "done", **what}), "done already", size=12))
            else:
                row.append(label(item["rating"] or item["state"], "dim"))
        elif kind == "reminder":
            row.append(ibutton("close", lambda: self.plan({"op": "unremind", "id": item["id"]}), "remove this reminder", size=10))
        return row

    def start_session(self, what):
        run_async([tool("day"), "session", "start", str(what["id"]), what["date"]],
                  lambda ok, _o, err: self.load() if ok else self.status.set_text(err.strip()))

    def rated(self, r, word):
        self.load()
        if word == "hard":
            self.offer_again = r  # shown once the page is there again

    def refresh_now(self):
        """Every minute, unless something is being typed."""
        if self.page == "now" and getattr(self, "quick", None) and not self.quick.get_text():
            self.load(quiet=True)
        return True
