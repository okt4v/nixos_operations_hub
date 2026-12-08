#!/usr/bin/env python3
"""day-app: what to do now, the week with its study sessions, the morning, the evening and the hours of a day (GTK 4).

It shows `day json <page>` and writes `day save <page>`; everything else is in config/day. `day-app <page>`
switches a window that is open. Escape closes it without saving.
"""

import json
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from daynow import NowPage  # noqa: E402
from dayplan import PlanPage  # noqa: E402
from hubgtk import HUB, button, clear, close_on_escape, hbox, label, reload_css, run_async, tool, vbox  # noqa: E402

DAY = tool("day")
PAGES = (("now", "Now"), ("plan", "Plan"), ("morning", "Morning"), ("evening", "Evening"), ("week", "Week"), ("time", "Time"))
COLOUR = {"study": "up", "code": "acc", "distraction": "down"}


def human(s):
    m = round(s / 60)
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


def days(n):
    return "late" if n < 0 else "today" if n == 0 else "tomorrow" if n == 1 else f"{n} days"


def cut(text, n=58):
    return text if len(text) <= n else text[: n - 1] + "…"


class Window(NowPage, PlanPage, Gtk.ApplicationWindow):
    days, cut = staticmethod(days), staticmethod(cut)

    def __init__(self, app):
        super().__init__(application=app, title="Day", default_width=1000, default_height=720)
        outer = vbox(8)
        outer.add_css_class("main")
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(14)
        self.set_child(outer)
        self.stack = Gtk.Stack(vexpand=True)
        self.body = {}
        for name, title in PAGES:
            box = vbox(6)
            sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=box)
            self.stack.add_titled(sc, name, title)
            self.body[name] = box
        top = hbox(12)
        self.title = label("", "head", hexpand=True)
        self.title.set_ellipsize(Pango.EllipsizeMode.END)
        top.append(self.title)
        top.append(Gtk.StackSwitcher(stack=self.stack))
        outer.append(top)
        outer.append(self.stack)
        self.foot = hbox(8)
        self.status = label("", "status", hexpand=True, wrap=True)
        outer.append(self.foot)
        self.slots, self.choice, self.span = [], {}, "today"
        self.week_of, self.pending_suggest, self.offer_again, self.quick, self.editor = "", None, None, None, None
        GLib.timeout_add_seconds(60, self.refresh_now)
        self.stack.connect("notify::visible-child-name", lambda *_: self.load())

    # ---- state ----
    @property
    def page(self):
        return self.stack.get_visible_child_name()

    def go(self, page):
        if page in self.body and page != self.page:
            self.stack.set_visible_child_name(page)  # loads it
        else:
            self.load()

    def load(self, quiet=False):
        page = self.page
        box = self.body[page]
        if not quiet:
            clear(box)
            clear(self.foot)
            self.status.set_text("")
            self.foot.append(self.status)
            box.append(label("…", "dim"))

        def done(_ok, out, err):
            if page != self.page:
                return
            clear(box)
            try:
                d = json.loads(out)
            except ValueError:
                box.append(label(err.strip() or "day json gave nothing readable", "down", wrap=True))
                return
            getattr(self, f"fill_{page}")(box, d)
            if page == "now" and (r := self.offer_again):
                self.offer_again = None
                self.foot.append(button(f"{r['subject']} again in two days",
                                        lambda: self.plan({"op": "again", "id": r["id"], "date": r["date"]}), "it was hard", "go"))

        more = [self.span] if page == "time" else [self.week_of] if page == "plan" and self.week_of else []
        run_async([DAY, "json", page, *more], done)

    def plan(self, data, then=None):
        """One change to the plan, then the page as it is now."""
        self.save("plan", data, then or self.load)

    def save(self, page, data, then):
        """`day save <page>`, the data on stdin; the window stays when it fails."""
        self.set_sensitive(False)
        proc = Gio.Subprocess.new([DAY, "save", page], Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDERR_PIPE)

        def done(p, res):
            _ok, _out, err = p.communicate_utf8_finish(res)
            self.set_sensitive(True)
            if p.get_successful():
                then()
            else:
                self.status.set_text((err or "that did not work").strip()[:300])

        proc.communicate_utf8_async(json.dumps(data), None, done)

    def heading(self, day, what):
        d = GLib.DateTime.new_from_iso8601(f"{day}T12:00:00Z", None)
        self.title.set_text(f"{d.format('%A, %-d %B').upper()}   {what}")

    # ---- morning ----
    def fill_morning(self, box, d):
        self.heading(d["day"], "what matters today?")
        cols = hbox(28, homogeneous=True)
        left, right = vbox(4), vbox(4)
        cols.append(left)
        cols.append(right)
        box.append(label("THREE THINGS   type, or click + below; they go to the top of the tasks widget", "head"))
        self.slots = []
        for i in range(3):
            p = d["picks"][i] if i < len(d["picks"]) else {}
            e = Gtk.Entry(text=p.get("text", ""), hexpand=True, placeholder_text=("the one that counts most", "the second", "the third")[i])
            e.uuid = p.get("uuid")
            e.set_sensitive(not p.get("done"))
            e.connect("activate", lambda _e, n=i: self.slots[n + 1].grab_focus() if n < 2 else self.start())
            row = hbox(6)
            row.append(label("✓" if p.get("done") else str(i + 1), "up" if p.get("done") else "acc", "b"))
            row.append(e)
            if not p.get("done"):
                row.append(button("✕", lambda e=e: self.empty(e), "take it off; if it is a task already, it stays one"))
            box.append(row)
            self.slots.append(e)
        box.append(cols)

        if d["study"]["tests"]:
            left.append(label("TESTS", "head"))
            for t in d["study"]["tests"]:
                left.append(self.line(days(t["days"]), t["title"], "down" if t["days"] <= 3 else "warn"))
        left.append(label((d["lessons"]["when"] or "school").upper(), "head"))
        for r in d["lessons"]["rows"]:
            left.append(self.line(r[0], "  ".join(r[1:]), "dim"))
        if not d["lessons"]["rows"]:
            left.append(label("no lessons", "dim"))
        left.append(label("CALENDAR", "head"))
        for a in d["agenda"]:
            left.append(self.line(a["time"] or "all day", a["title"], "acc"))
        if not d["agenda"]:
            left.append(label("nothing today", "dim"))

        if d["homework"]:
            right.append(label("HOMEWORK", "head"))
            for h in d["homework"]:
                right.append(self.offer(h["text"], days(h["days"]), "down" if h["days"] <= 1 else "dim"))
        if d["study"]["plan"]:
            right.append(label("STUDY PLAN", "head"))
            for b in d["study"]["plan"]:
                right.append(self.offer(b["text"], f"{b['min']} min", tip=b["why"]))
        taken = {p["uuid"] for p in d["picks"]}
        rest = [t for t in d["tasks"] if t["uuid"] not in taken]
        if rest:
            right.append(label("OPEN TASKS", "head"))
            for t in rest:
                right.append(self.offer(t["text"], t["project"], uuid=t["uuid"]))
        if not right.get_first_child():
            right.append(label("no homework, no plan, no open tasks", "dim"))
        self.foot.append(button("not today", self.close, "close without choosing (Escape)"))
        self.foot.append(button("Save" if d["started"] else "Start the day", self.start, "Enter in the third line does the same", "go"))
        free = next((e for e in self.slots if e.get_sensitive() and not e.get_text()), None)
        if free:
            free.grab_focus()

    def line(self, when, text, cls):
        row = hbox(10)
        w = label(when, cls, "mono")
        w.set_width_chars(9)
        row.append(w)
        row.append(label(cut(text), wrap=True, hexpand=True))
        return row

    def offer(self, text, more="", cls="dim", tip=None, uuid=None):
        row = hbox(8)
        row.append(button("+", lambda: self.take(text, uuid), "one of today's three", "small"))
        t = label(cut(text, 46), hexpand=True)
        t.set_tooltip_text(text + (f"\n{tip}" if tip else ""))
        row.append(t)
        row.append(label(more, cls))
        return row

    def take(self, text, uuid):
        if any(e.get_text() == text for e in self.slots):
            return
        free = next((e for e in self.slots if not e.get_text().strip()), None)
        if free is None:
            self.status.set_text("three is enough: take one off first (✕)")
            return
        free.set_text(text)
        free.uuid = uuid

    def empty(self, e):
        e.set_text("")
        e.uuid = None
        self.status.set_text("")

    def start(self):
        picks = [{"text": e.get_text(), "uuid": e.uuid} for e in self.slots if e.get_text().strip()]
        if not picks:
            self.status.set_text("nothing chosen yet: one is enough")
            return
        self.save("morning", {"picks": picks}, self.close)

    # ---- evening ----
    def fill_evening(self, box, d):
        self.heading(d["day"], f"closed at {d['closed']}" if d["closed"] else "close the day")
        self.choice = {"picks": {}, "inbox": {}}
        box.append(label("TODAY'S THREE", "head"))
        for p in d["picks"]:
            if p["done"]:
                box.append(self.line("✓ done", p["text"], "up"))
            else:
                box.append(self.ask(p["text"], "picks", p["uuid"], (("done", "done", "it is finished"), ("tomorrow", "tomorrow", "it is there again in the morning"),
                                                                    ("later", "later", "it stays a task, but leaves the list of three")), "tomorrow"))
        if not d["picks"]:
            box.append(label("nothing was chosen this morning", "dim"))
        mine = {p["uuid"] for p in d["picks"]}
        for t in (t for t in d["finished"] if t["uuid"] not in mine):
            box.append(self.line("✓ also", t["text"], "up"))

        cols = hbox(28, homogeneous=True)
        left, right = vbox(4), vbox(4)
        cols.append(left)
        cols.append(right)
        box.append(cols)
        left.append(label(f"TIME   {human(d['time']['total'])}", "head"))
        self.bars(left, d["time"])
        if d["commits"]:
            left.append(label("commits: " + ", ".join(f"{c['name']} {c['n']}" for c in d["commits"]), "dim", wrap=True))
        right.append(label((d["lessons"]["when"] or "next").upper(), "head"))
        for r in d["lessons"]["rows"][:8]:
            right.append(self.line(r[0], "  ".join(r[1:]), "dim"))
        if not d["lessons"]["rows"]:
            right.append(label("no lessons", "dim"))

        if d["inbox"]:
            box.append(label(f"INBOX   {len(d['inbox'])}", "head"))
            for ln in d["inbox"]:
                box.append(self.ask(ln[2:], "inbox", ln, (("task", "task", "make it a task"), ("note", "note", "into today's note"),
                                                          ("delete", "delete", "throw it away"), ("keep", "keep", "leave it in the inbox")), "keep"))
        box.append(label("ONE LINE ABOUT TODAY", "head"))
        self.one = Gtk.Entry(text="" if d["closed"] else d["line"], placeholder_text="what went well, what to change; it goes into today's note")
        self.one.connect("activate", lambda *_: self.shut())
        box.append(self.one)
        if d["wind"]["on"]:
            self.foot.append(button("30 more minutes", self.later, "the screen and the sites are as by day until then (day wind later)"))
        self.foot.append(button("Close and sleep", lambda: self.shut(sleep=True), "closes the day, then suspends this machine"))
        self.foot.append(button("Close again" if d["closed"] else "Close the day", self.shut, "Enter in the line does the same", "go"))

    def ask(self, text, kind, key, options, start):
        row = hbox(4)
        lb = label(cut(text, 80), hexpand=True)
        lb.set_tooltip_text(text)
        row.append(lb)
        self.choice[kind][key] = start
        first = None
        for value, word, tip in options:
            b = Gtk.ToggleButton(label=word, tooltip_text=tip, active=value == start)
            if first:
                b.set_group(first)
            first = first or b
            b.connect("toggled", lambda w, v=value: w.get_active() and self.choice[kind].__setitem__(key, v))
            row.append(b)
        return row

    def shut(self, sleep=False):
        def then():
            if sleep:
                run_async(["systemctl", "suspend"])
            self.close()

        self.save("evening", self.choice | {"line": self.one.get_text()}, then)

    def later(self):
        run_async([DAY, "wind", "later"], lambda ok, _o, err: self.close() if ok else self.status.set_text(err.strip()))

    # ---- time ----
    def bars(self, box, t):
        most = max(t["cats"].values()) or 1
        shown = [(c, s) for c, s in t["cats"].items() if s >= 60]
        for c, s in shown:
            row = hbox(10)
            name = label(c, COLOUR.get(c))
            name.set_width_chars(11)
            row.append(name)
            row.append(Gtk.LevelBar(min_value=0, max_value=most, value=s, hexpand=True, valign=Gtk.Align.CENTER))
            n = label(human(s), "mono", xalign=1.0)
            n.set_width_chars(8)
            row.append(n)
            box.append(row)
        if not shown:
            box.append(label("nothing counted yet", "dim"))

    def fill_time(self, box, t):
        self.title.set_text(f"WHERE THE HOURS GO   {human(t['total'])}")
        row = hbox(4)
        for s in ("today", "yesterday", "week", "month"):
            row.append(button(s, lambda s=s: self.show_span(s), None, "on" if s == self.span else None))
        box.append(row)
        self.bars(box, t)
        if len(t["days"]) > 1:
            box.append(label("DAY BY DAY", "head"))
            for x in t["days"]:
                d = GLib.DateTime.new_from_iso8601(f"{x['day']}T12:00:00Z", None)
                parts = "   ".join(f"{c} {human(s)}" for c, s in x["cats"].items() if s >= 60)
                box.append(self.line(d.format("%a %-d.%-m."), parts or "–", "acc"))
        if t["what"]:
            box.append(label("WHAT IT WAS", "head"))
            for w in t["what"]:
                row = hbox(10)
                n = label(human(w["s"]), "mono", xalign=1.0)
                n.set_width_chars(8)
                row.append(n)
                row.append(label(w["what"], hexpand=True))
                row.append(label(w["cat"], COLOUR.get(w["cat"]) or "dim"))
                box.append(row)
        self.screen(box, t["screen"])
        self.status.set_text("only on this machine; names of apps and domains, never titles or addresses")
        self.foot.append(button("rules", lambda: run_async(["kitty", "--app-id", "settings-term", "nvim", f"{HUB}/config/day/rules"]),
                                "what counts as study, code, talk, distraction (config/day/rules)"))

    def screen(self, box, t):
        box.append(label(f"SCREEN TIME   {human(t['total'])}", "head"))
        box.append(label(f"{t['switches']} app changes   ·   longest stay {human(t['longest'][0])} {t['longest'][1]}", "dim"))
        if any(t["hours"]):
            top = max(t["hours"])
            chart = hbox(3)
            for h in [*range(5, 24), *range(5)]:  # a day starts at 05:00
                col = vbox(2)
                col.append(Gtk.LevelBar(orientation=Gtk.Orientation.VERTICAL, inverted=True, min_value=0, max_value=top,
                                        value=t["hours"][h], height_request=70, halign=Gtk.Align.CENTER))
                col.append(label(f"{h:02d}", "dim"))
                col.set_tooltip_text(f"{h:02d}:00  {human(t['hours'][h])}")
                col.set_hexpand(True)
                chart.append(col)
            box.append(chart)
        cols = hbox(28, homogeneous=True)
        left, right = vbox(4), vbox(4)
        cols.append(left)
        cols.append(right)
        box.append(cols)
        for side, kind, title, tip in ((left, "program", "PROGRAMS", "what was in front; a terminal counts as the program in it"),
                                       (right, "site", "WEBSITES", "the page in front (Zen, Firefox)"),
                                       (left, "focus", "APPS", "the window in front"),
                                       (right, "playing", "PLAYED", "music and video, by app or website"),
                                       (left, "open", "RUNNING", "had a window, or ran in a terminal, whether you looked or not"),
                                       (right, "background", "PLAYED IN THE BACKGROUND", "played while you were on something else, or away")):
            head = label(title, "head")
            head.set_tooltip_text(tip)
            side.append(head)
            most = t[kind][0][1] if t[kind] else 1
            for name, s in t[kind]:
                row = hbox(8)
                n = label(cut(name, 24), hexpand=False)
                n.set_width_chars(22)
                row.append(n)
                row.append(Gtk.LevelBar(min_value=0, max_value=most, value=s, hexpand=True, valign=Gtk.Align.CENTER))
                v = label(human(s), "mono", xalign=1.0)
                v.set_width_chars(7)
                row.append(v)
                side.append(row)
            if not t[kind]:
                side.append(label("nothing yet", "dim"))

    def show_span(self, s):
        self.span = s
        self.load()


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.day", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def do_command_line(self, cl):
        args = cl.get_arguments()[1:]
        win = self.get_active_window()
        if win is None:
            reload_css()
            win = Window(self)
            close_on_escape(win)
        win.go(args[0] if args else "now")
        win.present()
        return 0


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
