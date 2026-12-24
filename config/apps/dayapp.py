#!/usr/bin/env python3
"""day-app: what to do now, the week with its study sessions, the morning, the evening and the hours of a day (GTK 4).

It shows `day json <page>` and writes `day save <page>`; everything else is in config/day. `day-app <page>`
switches a window that is open. Escape leaves a field, then the form below the week, and closes the window
last; typed text in Morning and Evening is asked about first.
"""

import json
import sys
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from daynow import NowPage  # noqa: E402
from dayplan import PlanPage  # noqa: E402
from hubgtk import (HUB, Sidebar, button, clear, close_on_escape, ell, fit, grounds, hbox, label, mix, on_width, page_keys,  # noqa: E402
                    pill, run_async, scrolled, section, start_css, tile, tool, vbox)

import appicons  # noqa: E402

DAY = tool("day")
PAGES = (("now", "◉", "Now", "", "what is on, what comes next, today's things"),
         ("plan", "▦", "Plan", "", "the week: lessons, appointments, study sessions, reminders"),
         ("morning", "☀", "Morning", "the day", "pick the things that matter today, as many as you like"),
         ("evening", "☾", "Evening", "", "close the day: what got done, the inbox, one line"),
         ("week", "▤", "Week", "looking back", "minutes per subject, habits, screen"),
         ("time", "◷", "Time", "", "where the hours went: study, code, talk, distraction"))
IDS = [p[0] for p in PAGES]
HINT = {"now": "", "plan": "click to change · + a session · plan fills a day's free time", "morning": "what matters today?",
        "evening": "close the day", "week": "how it went", "time": "only on this machine: names of apps and domains, never titles"}
COLOUR = {"study": "up", "code": "acc", "talk": "warn", "distraction": "down"}


def css(p):
    """What this window has beside hubgtk's rules: the kinds of things in a day, told apart by colour."""
    tile_bg, line, _side = grounds(p)
    kinds = {"lesson": p["mute"], "event": p["acc"], "session": p["ok"], "reminder": p["warn"]}
    cats = {"study": p["ok"], "code": p["acc"], "talk": p["warn"], "distraction": p["crit"], "other": p["mute"]}
    return "".join(f".cat-{k} {{ color: {c}; }} levelbar.cat-{k} block.filled {{ background: {c}; }}\n" for k, c in cats.items()) + "".join(f".cell.{k}, .planrow.{k} {{ border-left: 3px solid {c}; }} .kind-{k} {{ color: {c}; }}\n" for k, c in kinds.items()) + f"""
    .cell {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 8px; padding: 3px 6px; min-height: 0; }}
    button.cell:hover {{ border-color: {p['acc']}; }}
    .cell.done, .planrow.done {{ opacity: 0.55; }}
    .cell.running, .planrow.running {{ border-color: {p['acc']}; }}
    .cell .topic, .planrow .topic {{ color: {p['mute']}; font-size: 11px; }}
    .allday {{ background: {line}; color: {p['mute']}; border-radius: 6px; padding: 1px 8px; font-size: 11px; }}
    .daycol {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 12px; padding: 8px 6px; }}
    .daycol.today {{ border-color: {p['acc']}; }}
    .dayname {{ font-weight: 800; }} .daycol.today .dayname {{ color: {p['acc']}; }}
    .hero {{ font-size: 24px; font-weight: 800; }}
    .legend {{ font-size: 11px; }}
    entry.quick {{ font-size: 15px; min-height: 38px; border-radius: 12px; background: {tile_bg}; }}
    menubutton.small > button {{ padding: 0 8px; min-height: 0; }}
    .when {{ font-family: "{p['mono']}"; color: {p['mute']}; }}
    .avatar {{ background: {line}; color: {p['mute']}; border-radius: 5px; font-weight: 800; font-size: 11px; }}
    image.lit {{ background: {mix(p['bg'], p['fg'], 0.85)}; border-radius: 5px; }}
    """


def human(s):
    m = round(s / 60)
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


def days(n):
    return "overdue" if n < 0 else "today" if n == 0 else "tomorrow" if n == 1 else f"{n} days"


def cut(text, n=58):
    return text if len(text) <= n else text[: n - 1] + "…"


def panel(title=None, *more, spacing=6):
    """A soft ground with a heading (and things beside the heading, at the right)."""
    p = vbox(spacing)
    p.add_css_class("panel2")
    if title is not None:
        h = hbox(6)
        h.append(section(title))
        h.append(Gtk.Box(hexpand=True))
        for w in more:
            h.append(w)
        p.append(h)
    return p


class Window(NowPage, PlanPage, Gtk.ApplicationWindow):
    days, cut, panel = staticmethod(days), staticmethod(cut), staticmethod(panel)

    def __init__(self, app):
        super().__init__(application=app, title="Day")
        fit(self, 1100, 760)
        self.set_size_request(640, 480)
        root = Gtk.Box()
        root.add_css_class("main")
        self.set_child(root)
        self.side = Sidebar("DAY", PAGES, self.go, {p: f"^{n}" for n, p in enumerate(IDS, 1)})
        self.side_info = label("", "brandsub", wrap=True)
        self.side.top.append(self.side_info)
        self.side.set_hexpand(False)  # folded, the logo in it asks for room, and the bar took a share of the window's
        root.append(self.side)
        on_width(self, lambda w: self.side.thin(w < 1000))

        main = vbox(10, hexpand=True)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(main, f"set_margin_{s_}")(16)
        head = hbox(10)
        self.title = label("", "title")
        head.append(self.title)
        self.subtitle = ell(label("", "subtitle"), 80)
        self.subtitle.set_valign(Gtk.Align.END)
        head.append(self.subtitle)
        main.append(head)
        self.stack = Gtk.Stack(vexpand=True, hhomogeneous=False, vhomogeneous=False)
        self.body = {}
        for name in IDS:
            box = vbox(12)
            if name == "now":
                self.now_static(box)
            self.stack.add_named(scrolled(box), name)
            self.body[name] = box
        main.append(self.stack)
        self.foot = hbox(8)
        self.status = ell(label("", "status"), 120)
        main.append(self.foot)
        root.append(main)

        self.slots, self.choice, self.span, self.loaded = [], {}, "today", {}
        self.week_of, self.pending_suggest, self.offer_again, self.editor = "", None, None, None
        self.morning_was, self.draft, self.shown_at = [], None, 0
        self.asked, self.morning_draft, self.choice_was, self.went_of = 0, None, None, ""
        page_keys(self, lambda: (IDS, self.page), self.go, find=lambda: self.quick)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_undo)
        self.add_controller(keys)
        close_on_escape(self, self.back, self.unsaved, self.say)
        GLib.timeout_add_seconds(60, self.refresh_now)
        self.connect("notify::is-active", lambda *_: self.is_active() and self.page == "now" and time.time() - self.shown_at > 60 and self.load(quiet=True))

    # ---- state ----
    @property
    def page(self):
        return self.stack.get_visible_child_name()

    def on_undo(self, _c, kv, _code, state):
        """Ctrl+Z: the last change to the plan, unless a field with text has its own to take back."""
        f = self.get_focus()
        if kv != Gdk.KEY_z or not state & Gdk.ModifierType.CONTROL_MASK or (isinstance(f, Gtk.Text) and f.get_text()):
            return False
        self.plan({"op": "undo"})
        return True

    def stash(self):
        """What is typed or chosen in Morning and Evening waits there while you look at another page."""
        if self.page == "morning" and self.unsaved():
            self.morning_draft = [(e.get_text(), e.uuid) for e in self.slots if e.get_sensitive() and e.get_text().strip()]
        elif self.page == "evening" and getattr(self, "one", None) and (self.unsaved() or json.dumps(self.choice) != self.choice_was):
            self.draft = self.choice | {"line": self.one.get_text()}

    def go(self, page):
        page = page if page in IDS else "now"
        self.stash()
        self.side.select(page)
        if page != self.page:
            self.stack.set_visible_child_name(page)
            self.load()
        else:
            self.load()
        if page == "now":  # also as the window opens: what you type goes into the line
            self.quick.grab_focus()

    def say(self, text):
        self.status.set_text(text)

    def head(self, day, page):
        """The page's name, the day and what the page is for."""
        name = PAGES[IDS.index(page)][2]
        self.title.set_text(name)
        d = GLib.DateTime.new_from_iso8601(f"{day}T12:00:00Z", None) if day else None
        self.subtitle.set_text("   ·   ".join(x for x in (d.format("%A, %-d %B") if d else "", HINT[page]) if x))

    def load(self, quiet=False, keep=False):
        page = self.page
        box = self.body[page]
        if not quiet:
            if page != "now" and not keep:
                clear(box)
                box.append(label("…", "dim"))
            self.say("")
        self.shown_at = time.time()
        self.asked += 1
        mine = self.asked

        def done(_ok, out, err):
            if page != self.page or mine != self.asked:  # a later question was asked: this answer is about another week
                return
            try:
                d = json.loads(out)
            except ValueError:
                if page != "now":
                    clear(box)
                    box.append(label(err.strip() or "day json gave nothing readable", "down", wrap=True))
                else:
                    self.say(err.strip()[:300] or "day json gave nothing readable")
                return
            if page != "now":
                clear(box)
            if not quiet or page != "now":  # the page's buttons come with its answer: two loads must not give two rows
                clear(self.foot)
                self.foot.append(self.status)
            getattr(self, f"fill_{page}")(box, d)
            if page == "now" and (r := self.offer_again):
                self.offer_again = None
                self.foot.append(button(f"{r['subject']} again in two days",
                                        lambda: self.plan({"op": "again", "id": r["id"], "date": r["date"]}), "it was hard", "go"))

        more = [self.span] if page == "time" else [self.week_of] if page == "plan" and self.week_of else [self.went_of] if page == "week" and self.went_of else []
        run_async([DAY, "json", page, *more], done)

    def plan(self, data, then=None):
        """One change to the plan, then the page as it is now (and what a quick line became)."""
        self.save("plan", data, then or (lambda out: (self.load(quiet=True), out and self.say(out))))

    def save(self, page, data, then):
        """`day save <page>`, the data on stdin; then(what it printed). The window stays when it fails."""
        focus = self.get_focus()  # before the window goes grey: that takes the focus away, and the next line typed went nowhere
        self.set_sensitive(False)
        proc = Gio.Subprocess.new([DAY, "save", page], Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE)

        def done(p, res):
            _ok, out, err = p.communicate_utf8_finish(res)
            self.set_sensitive(True)
            if focus is not None and focus.get_root() is self:
                focus.grab_focus()
            if p.get_successful():
                then((out or "").strip())
            else:
                self.say((err or "that did not work").strip().removeprefix("day: ")[:300])

        proc.communicate_utf8_async(json.dumps(data), None, done)

    # ---- Escape ----
    def back(self):
        """Escape closes the form below the week before the window."""
        if self.page == "plan" and self.editor is not None and self.editor.get_first_child() is not None:
            clear(self.editor)
            self.editor.set_visible(False)
            return True
        return False

    def unsaved(self):
        if self.morning_draft and self.page != "morning" or self.page == "morning" and [t for t in (e.get_text().strip() for e in self.slots) if t] != self.morning_was:
            return "today's things"
        if self.page == "evening" and getattr(self, "one", None) and self.one.get_text().strip() and self.one.get_text() != self.loaded.get("line"):
            return "the line about today"
        if self.draft and self.page != "evening" and self.draft.get("line", "").strip():
            return "the line about today (Evening)"
        return None

    # ---- morning ----
    def fill_morning(self, box, d):
        self.head(d["day"], "morning")
        things = self.panel("today's things", label("as many as you like, the first counts most; they go to the top of the tasks widget", "dim"))
        self.things = vbox(6)
        things.append(self.things)
        self.slots = []
        draft, self.morning_draft = self.morning_draft, None  # typed before another page was looked at
        for p in d["picks"] if draft is None else [p for p in d["picks"] if p["done"]] + [{"text": t, "uuid": u} for t, u in draft]:
            self.slot(p)
        self.slot({})  # there is always a free line
        self.morning_was = [p["text"].strip() for p in d["picks"]]
        box.append(things)

        cols = hbox(12, homogeneous=True)
        left, right = vbox(12), vbox(12)
        cols.append(left)
        cols.append(right)
        box.append(cols)
        if d["study"]["tests"]:
            p = self.panel("tests")
            for t in d["study"]["tests"]:
                p.append(self.line(days(t["days"]), t["title"], "down" if t["days"] <= 3 else "warn"))
            left.append(p)
        p = self.panel(d["lessons"]["when"] or "school")
        for r in d["lessons"]["rows"]:
            p.append(self.line(r[0], "  ".join(r[1:]), "dim"))
        if not d["lessons"]["rows"]:
            p.append(label("no lessons", "dim"))
        left.append(p)
        p = self.panel("calendar")
        for a in d["agenda"]:
            p.append(self.line(a["time"] or "all day", a["title"], "acc"))
        if not d["agenda"]:
            p.append(label("nothing today", "dim"))
        left.append(p)

        if d["homework"]:
            p = self.panel("homework")
            for h in d["homework"]:
                p.append(self.offer(h["text"], days(h["days"]), "down" if h["days"] <= 1 else "dim"))
            right.append(p)
        if d["study"]["plan"]:
            p = self.panel("study plan")
            for b in d["study"]["plan"]:
                p.append(self.offer(b["text"], f"{b['min']} min", tip=b["why"]))
            right.append(p)
        taken = {p["uuid"] for p in d["picks"]}
        rest = [t for t in d["tasks"] if t["uuid"] not in taken]
        if rest:
            p = self.panel("open tasks")
            for t in rest:
                p.append(self.offer(t["text"], t["project"], uuid=t["uuid"]))
            right.append(p)
        if not right.get_first_child():
            right.append(label("no homework, no plan, no open tasks", "dim"))
        self.foot.append(button("not today", self.close, "close without choosing"))
        self.foot.append(button("Save" if d["started"] else "Start the day", self.start, "Enter in the empty last line does the same", "go"))
        free = next((e for e in self.slots if e.get_sensitive() and not e.get_text()), None)
        if free:
            free.grab_focus()

    def slot(self, p):
        """One line of today's things; Enter goes to the next one, and in the empty last line starts the day."""
        e = Gtk.Entry(text=p.get("text", ""), hexpand=True,
                      placeholder_text="the one that counts most" if not self.slots else "one more (Enter on an empty line: done)")
        e.uuid = p.get("uuid")
        e.set_sensitive(not p.get("done"))
        e.connect("activate", self.next_slot)
        e.connect("changed", lambda _e: self.keep_free())
        row = hbox(8)
        e.pill = pill("✓" if p.get("done") else "", "up" if p.get("done") else "acc")
        row.append(e.pill)
        row.append(e)
        if not p.get("done"):
            row.append(button("✕", lambda: self.drop(e), "take it off; if it is a task already, it stays one", "flat"))
        self.things.append(row)
        self.slots.append(e)
        self.number()
        return e

    def number(self):
        for i, e in enumerate(self.slots):
            if e.get_sensitive():
                e.pill.set_text(str(i + 1))

    def keep_free(self):
        """A free line at the end, whatever was typed."""
        if not self.slots or self.slots[-1].get_text().strip():
            self.slot({})

    def next_slot(self, e):
        if not e.get_text().strip() and e is self.slots[-1]:
            self.start()
            return
        i = self.slots.index(e)
        nxt = next((x for x in self.slots[i + 1:] if x.get_sensitive()), None)
        (nxt or self.slot({})).grab_focus()

    def drop(self, e):
        if e is self.slots[-1]:
            e.set_text("")
            e.uuid = None
            return
        self.slots.remove(e)
        self.things.remove(e.get_parent())
        self.number()
        self.say("")

    def line(self, when, text, cls, width=9):
        row = hbox(10)
        w = label(when, cls, "mono")
        w.set_width_chars(width)
        row.append(w)
        row.append(label(cut(text), wrap=True, hexpand=True))
        return row

    def offer(self, text, more="", cls="dim", tip=None, uuid=None):
        row = hbox(8)
        row.append(button("+", lambda: self.take(text, uuid), "one more of today's things", "small"))
        t = ell(label(text), 46)
        t.set_tooltip_text(text + (f"\n{tip}" if tip else ""))
        row.append(t)
        row.append(label(more, cls))
        return row

    def take(self, text, uuid):
        if any(e.get_text() == text for e in self.slots):
            return
        free = next((e for e in self.slots if e.get_sensitive() and not e.get_text().strip()), None) or self.slot({})
        free.set_text(text)  # and keep_free adds the next free line
        free.uuid = uuid

    def start(self):
        picks = [{"text": e.get_text(), "uuid": e.uuid} for e in self.slots if e.get_text().strip()]
        if not picks:
            self.say("nothing chosen yet: one is enough")
            return
        self.morning_draft = None
        self.save("morning", {"picks": picks}, lambda _o: (setattr(self, "morning_was", [t for t in (e.get_text().strip() for e in self.slots) if t]), self.close()))

    # ---- evening ----
    def fill_evening(self, box, d):
        self.head(d["day"], "evening")
        if d["closed"]:
            self.subtitle.set_text(self.subtitle.get_text() + f"   ·   closed at {d['closed']}")
        draft, self.draft = self.draft, None  # what was typed before a tick reloaded the page
        self.choice = {"picks": {}, "inbox": {}}
        three = self.panel("today's things")
        for p in d["picks"]:
            if p["done"]:
                three.append(self.line("✓ done", p["text"], "up"))
            else:
                three.append(self.ask(p["text"], "picks", p["uuid"], (("done", "done", "it is finished"), ("tomorrow", "tomorrow", "it is there again in the morning"),
                                                                       ("later", "later", "it stays a task, but leaves today's list")),
                                      (draft or {}).get("picks", {}).get(p["uuid"], "tomorrow")))
        if not d["picks"]:
            three.append(label("nothing was chosen this morning", "dim"))
        mine = {p["uuid"] for p in d["picks"]}
        for t in (t for t in d["finished"] if t["uuid"] not in mine):
            three.append(self.line("✓ also", t["text"], "up"))
        box.append(three)

        cols = hbox(12, homogeneous=True)
        left, right = vbox(12), vbox(12)
        cols.append(left)
        cols.append(right)
        box.append(cols)
        missed = [o for o in d["sessions"] if o["missed"]]
        ses = self.panel("sessions", *([button("missed ones to tomorrow", lambda: self.all_tomorrow(missed), "the same hour tomorrow", "chip")] if missed else []))
        for o in d["sessions"]:
            state = "missed" if o["missed"] else o["rating"] if o["rating"] not in ("", "-") else o["state"]
            ses.append(self.line(o["start"], f"{o['subject']}  {o['topic']}  · {o['min']} min".replace("   ·", " ·"),
                                 {"done": "up", "missed": "down", "skipped": "dim", "hard": "warn"}.get(state, "acc" if state in ("good", "ok") else "dim"), 6))
            ses.get_last_child().append(label(state, "dim"))
        if not d["sessions"]:
            ses.append(label("no study sessions today", "dim"))
        left.append(ses)
        if d["habits"]:
            hb = self.panel("habits")
            for h in d["habits"]:
                chk = Gtk.CheckButton(label=h["name"] + (f"  · {h['streak']} in a row" if h["streak"] > 1 else ""), active=h["done"])
                chk.connect("toggled", lambda w, h=h: self.plan({"op": "tick", "id": h["id"], "date": d["day"], "done": w.get_active()}, lambda _o: None))
                hb.append(chk)
            left.append(hb)
        tm = self.panel("time", label(human(d["time"]["total"]), "dim"))
        self.bars(tm, d["time"])
        if d["commits"]:
            tm.append(label("commits: " + ", ".join(f"{c['name']} {c['n']}" for c in d["commits"]), "dim", wrap=True))
        right.append(tm)
        ls = self.panel(d["lessons"]["when"] or "next")
        for r in d["lessons"]["rows"][:8]:
            ls.append(self.line(r[0], "  ".join(r[1:]), "dim"))
        if not d["lessons"]["rows"]:
            ls.append(label("no lessons", "dim"))
        right.append(ls)

        if d["inbox"]:
            ib = self.panel(f"inbox  ·  {len(d['inbox'])}")
            for ln in d["inbox"]:
                ib.append(self.ask(ln[2:], "inbox", ln, (("task", "task", "make it a task"), ("note", "note", "into today's note"),
                                                         ("delete", "delete", "throw it away"), ("keep", "keep", "leave it in the inbox")),
                                   (draft or {}).get("inbox", {}).get(ln, "keep")))
            box.append(ib)
        one = self.panel("one line about today")
        self.loaded = {"line": "" if d["closed"] else d["line"]}
        self.one = Gtk.Entry(text=(draft or {}).get("line", self.loaded["line"]), placeholder_text="what went well, what to change; it goes into today's note")
        self.one.connect("activate", lambda *_: self.shut())
        one.append(self.one)
        box.append(one)
        self.choice_was = json.dumps({k: dict.fromkeys(v, "tomorrow" if k == "picks" else "keep") for k, v in self.choice.items()})
        if d["wind"]["on"]:
            self.foot.append(button("Not yet", self.later, "ends the wind-down; it asks again in 30 minutes (day wind later)"))
        self.foot.append(button("Close and sleep", lambda: self.shut(sleep=True), "closes the day, then suspends this machine"))
        self.foot.append(button("Close again" if d["closed"] else "Close the day", self.shut, "Enter in the line does the same", "go"))

    def all_tomorrow(self, missed):
        """Each missed one to the same hour tomorrow; the typed line stays."""
        self.draft = self.choice | {"line": self.one.get_text()}
        rest = list(missed)

        def next_one(_out=""):
            if rest:
                o = rest.pop(0)
                self.save("plan", {"op": "tomorrow", "id": o["id"], "date": o["date"]}, next_one)
            else:
                self.load(quiet=True)

        next_one()

    def ask(self, text, kind, key, options, start):
        row = hbox(4)
        row.append(ell(label(text), 80))
        row.get_last_child().set_tooltip_text(text)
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
        def then(_out):
            self.loaded["line"], self.draft, self.choice_was = self.one.get_text(), None, json.dumps(self.choice)
            if sleep:
                run_async(["systemctl", "suspend"])
            self.close()

        self.save("evening", self.choice | {"line": self.one.get_text()}, then)

    def later(self):
        run_async([DAY, "wind", "later"], lambda ok, _o, err: self.close() if ok else self.say(err.strip()))

    # ---- time ----
    def bars(self, box, t):
        most = max(t["cats"].values()) or 1
        shown = [(c, s) for c, s in t["cats"].items() if s >= 60]
        for c, s in shown:
            row = hbox(10)
            name = label(c, COLOUR.get(c))
            name.set_width_chars(11)
            row.append(name)
            level = Gtk.LevelBar(min_value=0, max_value=most, value=s, hexpand=True, valign=Gtk.Align.CENTER)
            level.add_css_class(f"cat-{c}")
            row.append(level)
            n = label(human(s), "mono", xalign=1.0)
            n.set_width_chars(8)
            row.append(n)
            box.append(row)
        if not shown:
            box.append(label("nothing counted yet", "dim"))

    def fill_time(self, box, t):
        self.head("", "time")
        row = hbox(4)
        for s in ("today", "yesterday", "week", "month"):
            row.append(button(s, lambda s=s: self.show_span(s), None, "chip on" if s == self.span else "chip"))
        box.append(row)
        tiles = hbox(10, homogeneous=True)
        tiles.append(tile("counted", human(t["total"]), self.span))
        for c in ("study", "code", "distraction"):
            tiles.append(tile(c, human(t["cats"][c]), f"{round(100 * t['cats'][c] / t['total'])}% of it" if t["total"] else "", COLOUR[c] if t["cats"][c] >= 60 else "dim"))
        tiles.append(tile("screen", human(t["screen"]["total"]), f"{t['screen']['switches']} app changes"))
        box.append(tiles)
        cols = hbox(12, homogeneous=True)
        p = self.panel("by kind")
        self.bars(p, t)
        cols.append(p)
        what = {}
        for w in t["what"]:  # one name once, with what it counted as
            what.setdefault(w["what"], []).append(w)
        p = self.panel("what it was")
        for name, ws in sorted(what.items(), key=lambda x: -sum(w["s"] for w in x[1]))[:12]:
            row = hbox(10)
            n = label(human(sum(w["s"] for w in ws)), "mono", xalign=1.0)
            n.set_width_chars(8)
            row.append(n)
            row.append(appicons.Mark(name))
            row.append(label(cut(name, 30)))
            for w in ws:
                row.append(label(w["cat"] + (f" {human(w['s'])}" if len(ws) > 1 else ""), COLOUR.get(w["cat"]) or "dim"))
            p.append(row)
        if not what:
            p.append(label("nothing yet", "dim"))
        cols.append(p)
        box.append(cols)
        if len(t["days"]) > 1:
            p = self.panel("day by day")
            for x in t["days"]:
                d = GLib.DateTime.new_from_iso8601(f"{x['day']}T12:00:00Z", None)
                parts = "   ".join(f"{c} {human(s)}" for c, s in x["cats"].items() if s >= 60)
                p.append(self.line(d.format("%a %-d.%-m."), parts or "–", "acc"))
            box.append(p)
        self.screen(box, t["screen"])
        self.foot.append(button("rules", lambda: run_async(["kitty", "--app-id", "settings-term", "nvim", f"{HUB}/config/day/rules"]),
                                "what counts as study, code, talk, distraction (config/day/rules)"))

    def screen(self, box, t):
        p = self.panel("screen time", label(f"{human(t['total'])}  ·  longest stay {human(t['longest'][0])} {t['longest'][1]}" if t["total"] else "", "dim"))
        if not any(t["hours"]):
            p.append(label("nothing counted yet", "dim"))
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
            p.append(chart)
        box.append(p)
        cols = hbox(12, homogeneous=True)
        left, right = vbox(12), vbox(12)
        cols.append(left)
        cols.append(right)
        box.append(cols)
        marks = []  # each name's icon: the app's, or the website's (bkmarker's, fetched below if new)
        for side, kind, title, tip in ((left, "program", "programs", "what was in front; a terminal counts as the program in it"),
                                       (right, "site", "websites", "the page in front (Zen, Firefox)"),
                                       (left, "focus", "apps", "the window in front"),
                                       (right, "playing", "played", "music and video, by app or website"),
                                       (left, "open", "running", "had a window, or ran in a terminal, whether you looked or not"),
                                       (right, "background", "played in the background", "played while you were on something else, or away")):
            p = self.panel(title)
            p.set_tooltip_text(tip)
            most = t[kind][0][1] if t[kind] else 1
            for name, s in t[kind]:
                row = hbox(8)
                mark = appicons.Mark(name)
                marks.append(mark)
                row.append(mark)
                n = ell(label(name), 22)
                n.set_hexpand(False)
                n.set_width_chars(18)
                row.append(n)
                row.append(Gtk.LevelBar(min_value=0, max_value=most, value=s, hexpand=True, valign=Gtk.Align.CENTER))
                v = label(human(s), "mono", xalign=1.0)
                v.set_width_chars(7)
                row.append(v)
                p.append(row)
            if not t[kind]:
                p.append(label("nothing yet", "dim"))
            side.append(p)
        new = sorted({m.name for m in marks if appicons.missing(m.name)})
        if new:
            run_async([tool("bkmarker"), "icons", *new], lambda *_: [m.again() for m in marks if m.get_root()])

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
            start_css(css)
            win = Window(self)
        win.go(args[0] if args else "now")
        win.present()
        return 0


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
