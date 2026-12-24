"""day-app's first page: what is on now and next, the quick line, today by the hour, today's things, tests and
homework, tomorrow, habits, and small at the bottom the other apps and the modes.

A mixin of the window in dayapp.py; it shows `day json now` (and every minute, while the window is in front,
`day json card`: no learn in it, so it is quick) and changes things with `day save plan`. Parts are built
again only when what they show changed, so the focus and the scroll stay where they are.
"""

import datetime as dt
import json

from gi.repository import Gtk

from hubgtk import button, clear, ell, hbox, label, palette, pill, run_async, tool, vbox

STRIP = {"study": "ok", "code": "acc", "talk": "warn", "distraction": "crit", "other": "mute"}  # palette names


def strip_area(slots):
    """The day so far as a row of blocks, a colour per kind (hours.strip: half hours), the hours under it; pointing says
    what a block was."""
    da = Gtk.DrawingArea(content_height=30, hexpand=True)

    def tip(_a, x, _y, _kb, t):
        s = slots[max(0, min(len(slots) - 1, int(x * len(slots) / max(1, da.get_width()))))]
        t.set_text(f"{s['at']}, half an hour: " + (f"mostly {s['cat']}, {max(1, round(s['s'] / 60))} min counted" if s["cat"] else "away, or hardly anything"))
        return True

    da.set_has_tooltip(True)
    da.connect("query-tooltip", tip)

    def draw(_a, cr, w, h):
        pal = palette()
        n, all_, h = len(slots), h, 14
        cr.select_font_face(pal["mono"])
        cr.set_font_size(10)
        cr.set_source_rgb(*(int(pal["mute"].lstrip("#")[j:j + 2], 16) / 255 for j in (0, 2, 4)))
        end = w - cr.text_extents("now").x_advance
        cr.move_to(end, all_ - 3)
        cr.show_text("now")
        free = 0
        for i, s in enumerate(slots):
            x = i * w / n
            if (i == 0 or s["at"].endswith(":00")) and x >= free and x + 40 < end:
                cr.move_to(x, all_ - 3)
                cr.show_text(s["at"])
                free = x + 48
        gap = 2 if w / n > 6 else 0
        for i, s in enumerate(slots):
            x0, x1 = i * w / n, (i + 1) * w / n - gap
            c = pal[STRIP[s["cat"]]] if s["cat"] else pal["sel"]
            cr.set_source_rgba(*(int(c.lstrip("#")[j:j + 2], 16) / 255 for j in (0, 2, 4)), 1.0 if s["cat"] else 0.6)
            cr.rectangle(x0, 0 if s["cat"] else h / 2 - 1, max(1, x1 - x0), h if s["cat"] else 2)
            cr.fill()

    da.set_draw_func(draw)
    return da


def legend(slots):
    """What the colours of strip_area mean: only the kinds there are."""
    row = hbox(10)
    row.append(label("WHERE TODAY WENT", "section", hexpand=True))
    for cat in STRIP:
        if any(s["cat"] == cat for s in slots):
            row.append(label(f"● {cat}", f"cat-{cat}", "legend"))
    return row


QUICK = "mathe 16:00 45  ·  englisch fri 17:00 weekly  ·  remind 18:00 call mum  ·  habit read  ·  t buy paper fri"
APPS = (("Study", ("learn", "app"), "lessons, cards, tests (Super+Ctrl+L)"),
        ("Links", ("bkmarker", "app"), "bkmarker (Super+Ctrl+B)"),
        ("Notes", ("pad", "note"), "the inbox note (Super+Ctrl+N)"),
        ("Calendar", ("pad", "agenda"), "ikhal (Super+Ctrl+A)"),
        ("Mail", ("pad", "mail"), "Super+Ctrl+E"),
        ("Widgets", ("widgets", "app"), "the dashboard on the wallpaper"),
        ("Settings", ("settings",), "Super+Shift+W"),
        ("Guide", ("docs",), "how everything works"))
CARD = {"running": "running", "lesson": "lesson", "session": "now", "break": "break", "free": "free", "event": "on now", "done": "evening"}


def order(start):
    """Where a time goes in a day that runs from 05:00 to 05:00 ("" first: all day)."""
    if not start:
        return -1
    h, m = map(int, start.split(":"))
    return h * 60 + m + (24 * 60 if h < 5 else 0)


def timeline(t):
    """(start, end, kind, text, topic, item) of one day by the hour; all-day events are left out (allday())."""
    rows = [(p["start"], p["end"], "lesson", p["title"], p["room"], None) for p in t["lessons"]]
    rows += [(e["start"], e["end"], "event", e["title"], "", None) for e in t["events"] if e["start"]]
    rows += [(s["start"], "", "session", s["subject"], s["topic"], s) for s in t["sessions"]]
    rows += [(r["time"], "", "reminder", r["text"], "", r) for r in t["reminders"]]
    return sorted(rows, key=lambda r: order(r[0]))


def allday(t):
    return [e["title"].strip() for e in t["events"] if not e["start"]]


def menu(text, items, tip=None, cls="small"):
    """A small button with a few actions under it: [(text, callback)]. What deletes goes here, never on one click."""
    mb = Gtk.MenuButton(child=label(text), tooltip_text=tip)  # a child, not a label: no arrow beside it
    mb.add_css_class(cls)
    if cls == "chip":  # among other chips: in the middle, like them
        mb.get_child().set_xalign(0.5)
    pop = Gtk.Popover()
    box = vbox(2)
    for t, cb in items:
        b = button(t, lambda cb=cb: (pop.popdown(), cb()), None, "flat")
        b.get_child().set_xalign(0)
        box.append(b)
    pop.set_child(box)
    mb.set_popover(pop)
    return mb


class NowPage:
    def now_static(self, box):
        """What stays while the page is built again: the quick line keeps what is typed in it."""
        self.n_hero, self.n_rate, self.n_rest = vbox(6), vbox(6), vbox(12)
        self.quick = Gtk.Entry(placeholder_text=QUICK, tooltip_text="a session, a reminder, a habit or a task (Ctrl+F)")
        self.quick.add_css_class("quick")
        self.quick.connect("activate", self.quick_line)
        self.n_seen = {}
        for w in (self.n_hero, self.n_rate, self.quick, self.n_rest):
            box.append(w)

    def quick_line(self, e):
        text = e.get_text().strip()
        if text:
            self.plan({"op": "quick", "text": text}, lambda out: (e.set_text(""), self.load(quiet=True), self.say(f"added: {out}")))

    def changed(self, part, data):
        """True (and remembered) if this part shows something else now."""
        s = json.dumps(data, sort_keys=True)
        if self.n_seen.get(part) == s:
            return False
        self.n_seen[part] = s
        return True

    def fill_now(self, _box, d):
        self.head(d["day"], "now")
        self.fill_card(d)
        self.changed("today", [d["timeline"], d["habits"]])
        if self.changed("rest", {k: d[k] for k in ("picks", "tests", "homework", "tomorrow", "tasks", "modes", "habits", "timeline", "card")}):
            self.build_rest(d)
        open_ = sum(not p["done"] for p in d["picks"])
        self.side.count("now", open_, "acc")
        self.side_info.set_text(f"{len(d['picks']) - open_} of {len(d['picks'])} done today" if d["picks"] else "")

    def fill_card(self, d):
        """The parts that change by the minute (also from `day json card`)."""
        if self.changed("hero", [d["card"], self.next_up(d), d.get("strip")]):
            self.build_hero(d)
        if self.changed("rate", d["rate"]):
            clear(self.n_rate)
            self.n_rate.set_visible(bool(d["rate"]))
            if r := d["rate"]:
                p = self.panel(None)
                row = hbox(6)
                row.append(label(f"How did {r['subject']} go?", "b", hexpand=True))
                for word in ("good", "ok", "hard"):
                    row.append(button(word, lambda w=word, r=r: self.plan({"op": "rate", "id": r["id"], "date": r["date"], "rating": w},
                                                                          lambda _o, w=w, r=r: self.rated(r, w)), None, "chip"))
                row.append(button("–", lambda r=r: self.plan({"op": "rate", "id": r["id"], "date": r["date"], "rating": "-"}),
                                  "do not ask about this one", "chip"))
                p.append(row)
                self.n_rate.append(p)

    def next_up(self, d):
        """The first thing after now, beside the card: what the card shows already does not count."""
        now = order(f"{dt.datetime.now():%H:%M}")
        c = d["card"]
        for start, _end, kind, text, _topic, item in timeline(d["timeline"]):
            if order(start) > now and not (c.get("id") and item and item.get("id") == c["id"]) and text not in c["title"] and c["title"] != f"Free until {start}":
                return {"start": start, "text": text, "kind": kind}
        return None

    def build_hero(self, d):
        clear(self.n_hero)
        c = d["card"]
        p = self.panel(None)
        top = hbox(14)
        words = vbox(2, hexpand=True)
        kind = pill(CARD.get(c["kind"], c["kind"]), "acc" if c["kind"] in ("running", "session") else "")
        kind.set_halign(Gtk.Align.START)
        words.append(kind)
        title = ell(label(c["title"], "hero", wrap=True), 60)
        title.set_lines(2)
        words.append(title)
        words.append(label(c["sub"], "dim", wrap=True))
        top.append(words)
        for text, cb, cls in self.card_buttons(d):
            b = button(text, cb, cls=cls)
            b.set_valign(Gtk.Align.CENTER)
            top.append(b)
        p.append(top)
        if n := self.next_up(d):
            row = hbox(8)
            row.append(label("next", "section"))
            row.append(label(n["start"], "mono", f"kind-{n['kind']}"))
            row.append(ell(label(n["text"]), 60))
            p.append(row)
        if d.get("strip"):
            p.append(legend(d["strip"]))
            p.append(strip_area(d["strip"]))
        self.n_hero.append(p)

    def card_buttons(self, d):
        c = d["card"]
        if c["kind"] == "running":
            return [("Stop", lambda: self.plan({"op": "stop"}), None), ("Study window", lambda: run_async([tool("learn"), "app"]), "go")]
        if c["kind"] == "session":
            what = {"id": c["id"], "date": c["date"]}
            return [("Skip", lambda: self.plan({"op": "skip", **what}), None), ("Start", lambda: self.start_session(what), "go")]
        if c["kind"] in ("lesson", "event"):
            return []
        return [(f"Focus {m}", lambda m=m: self.plan({"op": "start", "subject": "focus", "minutes": m}), None) for m in (25, 50)] + [
            ("Plan my day", lambda: self.plan_day(d["day"]), "go")]

    def build_rest(self, d):
        box = self.n_rest
        clear(box)
        cols = hbox(12, homogeneous=True)
        left, right = vbox(12), vbox(12)
        cols.append(left)
        cols.append(right)
        box.append(cols)

        rows = timeline(d["timeline"])
        more = [] if d["card"]["kind"] in ("free", "done") else [button("plan my day", lambda: self.plan_day(d["day"]),
                                                                        "learn's plan, placed into the free time; you see it before it is saved", "chip")]
        today = self.panel("today", *more)
        if names := allday(d["timeline"]):
            today.append(ell(label("all day: " + "  ·  ".join(names), "allday"), 80))
        les = d["timeline"]["lessons"]
        for row in [r for r in rows if r[2] != "lesson" or r[0] == les[0]["start"]]:
            if row[2] == "lesson":  # the lessons are one row: the hours of the day are the point here
                row = (les[0]["start"], max(x["end"] for x in les), "lesson", f"school until {max(x['end'] for x in les)}",
                       f"{len(les)} lessons", None)
            today.append(self.today_row(d["day"], d["timeline"]["bedtime"], *row))
            if row[2] == "lesson":
                today.get_last_child().set_tooltip_text("\n".join(f"{x['start']} {x['title']} {x['room']}" for x in les))
        if not rows:
            today.append(label("nothing with a time yet: type a session into the line above", "dim", wrap=True))
        left.append(today)

        done = sum(p["done"] for p in d["picks"])
        three = self.panel("today's things", *([label(f"{done} of {len(d['picks'])} done", "up" if done == len(d["picks"]) else "dim")] if d["picks"] else []))
        for p in d["picks"]:
            chk = Gtk.CheckButton(active=p["done"], tooltip_text="done" if p["done"] else "tick it off: the task is done")
            chk.set_child(ell(label(p["text"], "dim" if p["done"] else ""), 50))
            chk.connect("toggled", lambda w, p=p: self.plan({"op": "pick", "uuid": p["uuid"], "done": w.get_active()}))
            three.append(chk)
        if not d["picks"]:
            three.append(button("choose them", lambda: self.go("morning"), "the morning page", "chip"))
        right.append(three)
        if d["tests"]:
            p = self.panel("tests")
            for t in d["tests"]:
                p.append(self.small_row(self.days(t["days"]), t["title"], "down" if t["days"] <= 3 else "warn"))
            right.append(p)
        if d["homework"]:
            p = self.panel("homework")
            for h in d["homework"][:5]:
                p.append(self.small_row(self.days(h["days"]), h["text"], "down" if h["days"] <= 1 else "dim"))
            right.append(p)

        tm = d["tomorrow"]
        p = self.panel("tomorrow", button("plan", lambda: self.plan_day(tm["date"]), "what to study tomorrow, in its free time", "chip"))
        if names := allday(tm):
            p.append(ell(label("all day: " + "  ·  ".join(names), "allday"), 50))
        if tm["lessons"]:
            p.append(self.small_row(tm["lessons"][0]["start"], f"school until {max(x['end'] for x in tm['lessons'])}", "kind-lesson"))
        for start, _end, kind, text, topic, _item in timeline({**tm, "lessons": []}):
            p.append(self.small_row(start, f"{text}  {topic}".strip(), f"kind-{kind}"))
        if p.get_first_child() is p.get_last_child():  # the heading only
            p.append(label("nothing yet", "dim"))
        left.append(p)
        if d["tasks"]:
            p = self.panel("open tasks")
            for t in d["tasks"][:5]:
                p.append(ell(label(t["text"]), 40))
            left.append(p)
        hb = self.panel("habits")
        for h in d["habits"]:
            row = hbox(4)
            chk = Gtk.CheckButton(active=h["done"], hexpand=True)
            chk.set_child(ell(label(h["name"] + (f"  · {h['streak']}" if h["streak"] > 1 else "")), 30))
            chk.connect("toggled", lambda w, h=h: self.plan({"op": "tick", "id": h["id"], "date": d["day"], "done": w.get_active()}))
            row.append(chk)
            row.append(menu("⋯", [(f"remove the habit {h['name']} and its streak", lambda h=h: self.plan({"op": "unhabit", "id": h["id"]}))], "remove"))
            hb.append(row)
        if not d["habits"]:
            hb.append(label('none yet: type "habit read" in the line above', "dim", wrap=True))
        right.append(hb)

        apps = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=12, column_spacing=4, row_spacing=4)
        for name, cmd, tip in APPS:
            apps.append(button(name, lambda c=cmd: run_async([tool(c[0]), *c[1:]]), tip, "chip"))
        apps.append(menu("mode", [(m, lambda m=m: run_async([tool("mode"), m])) for m in d["modes"]], "switch to a mode", "chip"))
        box.append(apps)

    def small_row(self, when, text, cls):
        row = hbox(10)
        w = label(when, cls, "mono")
        w.set_width_chars(8)
        row.append(w)
        row.append(ell(label(text), 40))
        row.set_tooltip_text(text)
        return row

    def today_row(self, day, bedtime, start, end, kind, text, topic, item):
        row = hbox(8)
        row.add_css_class("planrow")
        row.add_css_class(kind)
        when = label(start, "when")
        when.set_width_chars(5)
        row.append(when)
        words = hbox(8, hexpand=True) if kind == "lesson" else vbox(0, hexpand=True)  # a lesson is one line: there are many
        words.append(ell(label(text), 40))
        if topic and kind == "lesson":
            words.get_last_child().set_hexpand(False)
            words.append(label(topic, "topic"))
        elif topic:
            words.append(ell(label(topic, "topic"), 40))
        row.append(words)
        row.set_tooltip_text(f"{text}  {topic}\n{start}–{end}".strip() if end else f"{text}  {topic}".strip())
        if kind == "session":
            what = {"id": item["id"], "date": day}
            if item["state"] == "running":
                row.add_css_class("running")
                row.append(pill("running", "acc"))
            elif item["state"] != "todo":
                row.add_css_class("done")
                said = item["rating"] if item["rating"] not in ("", "-") else item["state"]
                row.append(button(said, lambda: self.plan({"op": "reopen", **what}), "back to todo", "flat"))
            elif item["missed"]:
                row.append(pill("missed", "down"))
                row.append(button("tomorrow", lambda: self.plan({"op": "tomorrow", **what}), "the same hour tomorrow", "chip"))
                row.append(button("✓", lambda: self.plan({"op": "done", **what}), "done after all"))
            else:
                if item["late"]:
                    row.append(pill(f"past {bedtime}", "warn"))
                    row.get_last_child().set_tooltip_text(f"it runs into the wind-down, which starts at {bedtime}")
                row.append(button("▶", lambda: self.start_session(what), f"start {item['min']} minutes"))
                row.append(button("✓", lambda: self.plan({"op": "done", **what}), "done already"))
        elif kind == "reminder":
            if item["repeat"]:
                row.append(label("⟳", "dim"))
                items = [("not today", lambda: self.plan({"op": "unremind", "id": item["id"], "date": day})),
                         (f"delete it ({item['repeat']})", lambda: self.plan({"op": "unremind", "id": item["id"]}))]
            else:
                items = [("delete it", lambda: self.plan({"op": "unremind", "id": item["id"]}))]
            row.append(menu("⋯", items, "remove"))
        for b in list(_children(row))[2:]:
            b.set_valign(Gtk.Align.CENTER)
        return row

    def start_session(self, what):
        run_async([tool("day"), "session", "start", str(what["id"]), what["date"]],
                  lambda ok, _o, err: self.load(quiet=True) if ok else self.say(err.strip().removeprefix("day: ")))

    def rated(self, r, word):
        self.load(quiet=True)
        if word == "hard":
            self.offer_again = r  # shown once the page is there again

    def refresh_now(self):
        """Every minute while the window is in front: only the card's part, and only what changed is built again."""
        if self.page == "now" and self.is_active():
            def done(_ok, out, _err):
                try:
                    d = json.loads(out)
                except ValueError:
                    return
                if self.page == "now":
                    self.fill_card(d)
                    if self.changed("today", [d["timeline"], d["habits"]]):  # a session missed now, a change from the bar
                        self.load(quiet=True)

            run_async([tool("day"), "json", "card"], done)
        return True


def _children(w):
    c = w.get_first_child()
    while c is not None:
        yield c
        c = c.get_next_sibling()
