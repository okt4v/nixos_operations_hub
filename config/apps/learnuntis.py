"""WebUntis in the learn window (a mixin of its Window, its methods start with un_): signing in, the week with its changes,
homework, the school's messages and absences; and what Today shows of them. The data comes with `learn json planner` and
`learn json dashboard`; `learn untis sync` fetches it (config/learn/untis.py)."""

import datetime as dt
import json
import time

from gi.repository import Gtk, Pango

from hubgtk import button, clear, hbox, label, vbox
from learnkit import ell, learn_async, learn_json, padded, picked, pill, scrolled, section, set_strings, step_async

KEY_HELP = ("The key is on the WebUntis website: your name (bottom left) › Freigaben › Zugriff über Untis Mobile › Anzeigen. "
            "It is the long word at “Schlüssel”.")


def when(days, iso):
    return "late" if days < 0 else "today" if not days else "tomorrow" if days == 1 else dt.date.fromisoformat(iso).strftime("%a %d.%m.")


def failed(out, err):
    return (err or out).strip().replace("learn: ", "")[:300] or "no answer"


def side_by_side(ps, slots):
    """A day's lessons as groups that overlap: [(first row, rows, lanes)], a lane being [(lesson, its row, the row after it)]."""
    out = []
    for p in sorted(ps, key=lambda p: (p["start"], -int(p["end"].replace(":", "")), p["name"])):  # the longest first: a trip is on the left
        a = slots.index(p["start"])
        b = max(a + 1, sum(x < p["end"] for x in slots))
        if not out or a >= out[-1][0] + out[-1][1]:
            out.append([a, b - a, []])
        g = out[-1]
        g[1] = max(g[1], b - g[0])
        lane = next((ln for ln in g[2] if ln[-1][2] <= a), None)
        if lane is None:
            g[2].append(lane := [])
        lane.append((p, a, b))
    return out


class UntisPage:
    un_busy = False
    un_last = 0  # when the window last asked
    un_off = 0  # the week shown, from this one

    # ---------------------------------------------------------------- sync --
    def un_renew(self, s_, then, now=False):
        """Fetch again when it is older than half an hour (or at once), then show it."""
        if self.un_busy or not s_.get("on") or (not now and (s_.get("again") or time.time() - max(s_["at"] or 0, s_["tried"] or 0, self.un_last) < 1800)):
            return
        self.un_busy, self.un_last = True, time.time()

        def done(ok, out, err):
            self.un_busy = False
            if now:
                self.say(" · ".join(out.strip().splitlines()[:2]) or "up to date" if ok else failed(out, err))
            then()

        learn_async(["untis", "sync"] + ([] if now else ["--older=30"]), done)

    # ------------------------------------------------------------- sign in --
    def un_connect(self, why=""):
        """The form: the school, your name there, the password (or the key)."""
        found = []
        words = Gtk.Entry(placeholder_text="your school: name or town", hexpand=True)
        which = Gtk.DropDown.new_from_strings(["…"])
        which.set_visible(False)
        user = Gtk.Entry(placeholder_text="user name", hexpand=True)
        pw = Gtk.PasswordEntry(placeholder_text="password", show_peek_icon=True, hexpand=True)
        code = Gtk.Entry(placeholder_text="code from your authenticator app", hexpand=True, visible=False)
        bykey = Gtk.CheckButton(label="my school signs in through Microsoft, Google or the like: use a key")
        msg = label(why, "warn", wrap=True)
        msg.set_visible(bool(why))
        help_ = label(KEY_HELP, "dim", wrap=True)
        help_.set_visible(False)

        def say(text):
            msg.set_text(text)
            msg.set_visible(bool(text))

        def search(*_):
            q = words.get_text().strip()
            if len(q) < 3:
                return say("at least three letters")
            say("searching…")

            def done(ok, out, err):
                found[:] = json.loads(out) if ok else []
                say("" if found else "no such school on WebUntis" if ok else failed(out, err))
                which.set_visible(bool(found))
                set_strings(which, [x["server"] + "/" + x["school"] for x in found], [f"{x['name']}, {x['address']}" for x in found])
                if found:
                    user.grab_focus()

            learn_async(["untis", "schools", q], done)

        def kind(*_):
            on = bykey.get_active()
            pw.set_property("placeholder-text", "key" if on else "password")
            help_.set_visible(on)

        def go(*_):
            x = next((x for x in found if x["server"] + "/" + x["school"] == picked(which)), None)
            if not x:
                return say("find your school first")
            if not user.get_text().strip() or not pw.get_text():
                return say("your user name and the " + ("key" if bykey.get_active() else "password"))
            say("signing in…")
            b.set_sensitive(False)

            def done(ok, out, err):
                b.set_sensitive(True)
                if not ok:
                    text = failed(out, err)
                    if "authenticator" in text:
                        code.set_visible(True)
                        code.grab_focus()
                    return say(text)
                pw.set_text("")
                self.say("signed in to WebUntis")
                self.load_planner()

            learn_async(["untis", "login", "--json"], done, stdin=json.dumps(
                {"server": x["server"], "school": x["school"], "user": user.get_text().strip(), "code": code.get_text().strip(),
                 "key" if bykey.get_active() else "password": pw.get_text()}))

        words.connect("activate", search)
        user.connect("activate", lambda *_: pw.grab_focus())
        bykey.connect("toggled", kind)
        for e in (pw, code):
            e.connect("activate", go)
        b = button("sign in", go, None, "go")
        row1, row2 = hbox(6), hbox(6)
        row1.append(words)
        row1.append(button("find", search))
        for w in (user, pw, code, b):
            row2.append(w)
        return self.panel("", label("Your timetable and homework from WebUntis", "title"), label(
            "Lessons with their changes, homework, Schularbeiten and what your teachers write down for each lesson come by themselves, and go into "
            "each day's plan. The password is used once to get a key and is not kept; the key is stored encrypted. Nothing is written to WebUntis.",
            "dim", wrap=True), row1, which, row2, bykey, help_, msg)

    def un_head(self):
        """Whose it is and how old; or what is wrong."""
        s_ = self.pl["school"]
        bar = hbox(8)
        at = dt.datetime.fromtimestamp(s_["at"]) if s_["at"] else None
        old = "never fetched" if not at else f"from {at:%H:%M}" if at.date() == dt.date.today() else f"from {at:%d.%m. %H:%M}"
        bar.append(ell(label(f"WebUntis · {s_['user']} · {old}" if s_["user"] else f"WebUntis · {old}", "dim"), 50))
        bar.append(button("↻", lambda: (self.say("asking WebUntis…"), self.un_renew(s_, self.load_planner, True)), "fetch it now (it does that itself every half hour)"))
        if s_["names"]:
            bar.append(self.un_names())
        bar.append(button("sign out", lambda: learn_async(["untis", "logout"], lambda *_: self.load_planner()), "forget the key and everything fetched"))
        self.pl_body.append(bar)
        if s_["again"]:
            self.pl_body.append(self.un_connect(s_["error"]))
        elif s_["error"]:
            self.pl_body.append(label(s_["error"] + ("; this is what there was before" if at else ""), "warn", wrap=True))

    def un_names(self):
        """Which of your subjects is which: a guess, unless you say."""
        mb = Gtk.MenuButton(label="subjects", tooltip_text="which of your subjects each WebUntis one is")
        pop = Gtk.Popover()
        box = padded(vbox(6))

        def fill(*_):
            clear(box)
            box.append(label("Lessons of a subject you study here are asked for after school and prepared in the plan.", "dim", wrap=True))
            mine = [""] + [x for x in learn_json("topics") or {} if x != "quant"]
            lst = vbox(4)
            for n in self.pl["school"]["names"]:
                r = hbox(8)
                r.append(ell(label(f"{n['name']}  {n['long']}".strip()), 34))
                dd = Gtk.DropDown.new_from_strings(["…"])
                set_strings(dd, mine, ["none of mine"] + mine[1:])
                dd.set_selected(mine.index(n["subject"]) if n["subject"] in mine else 0)
                dd.connect("notify::selected", lambda dd, _p, n=n: step_async(["untisname"], {"name": n["name"], "subject": picked(dd)}, lambda _r: None, self.say))
                r.append(dd)
                lst.append(r)
            sc = scrolled(lst)
            sc.set_size_request(470, 380)
            box.append(sc)

        pop.set_child(box)
        pop.connect("show", fill)
        pop.connect("closed", lambda *_: self.load_planner())
        mb.set_popover(pop)
        return mb

    # ---------------------------------------------------------------- week --
    def un_week(self):
        self.un_head()
        s_ = self.pl["school"]
        today = dt.date.today()
        first = today + dt.timedelta(days=(2 if today.weekday() > 4 else 0))  # at the weekend: the week to come
        mon = first - dt.timedelta(days=first.weekday()) + dt.timedelta(days=7 * self.un_off)
        fri = mon + dt.timedelta(days=4)

        def turn(n):
            self.un_off = self.un_off + n if n else 0
            self.fill_planner()

        bar = hbox(6)
        back, on = button("‹", lambda: turn(-1), "the week before"), button("›", lambda: turn(1), "the week after")
        back.set_sensitive(bool(s_["from"]) and (mon - dt.timedelta(days=1)).isoformat() >= s_["from"])
        on.set_sensitive(bool(s_["to"]) and (mon + dt.timedelta(days=7)).isoformat() <= s_["to"])
        bar.append(back)
        bar.append(on)
        bar.append(label(f"{mon:%d.%m.} – {fri:%d.%m.%Y}", "title"))
        if self.un_off:
            bar.append(button("this week" if today.weekday() < 5 else "next week", lambda: turn(0)))
        self.pl_body.append(bar)

        days = [(mon + dt.timedelta(days=i)).isoformat() for i in range(7)]
        ps = [p for p in s_["periods"] if p["date"] in days]
        n = max([5] + [days.index(p["date"]) + 1 for p in ps])
        slots = sorted({p["start"] for p in ps})
        free = {d: next((h["name"] for h in s_["holidays"] if h["from"] <= d <= h["to"]), "") for d in days}
        if not ps:
            name = next((v for v in free.values() if v), "")
            self.pl_body.append(self.panel("", label(name or ("No lessons this week" if s_["from"] <= days[0] <= s_["to"] else "WebUntis does not show this week"), "b")))
        else:
            grid = Gtk.Grid(column_spacing=6, row_spacing=4, row_homogeneous=True)  # equal rows: the inner grids line up with them
            for c, d in enumerate(days[:n]):
                h = label(dt.date.fromisoformat(d).strftime("%a %d.%m."), "b", *(["acc"] if d == today.isoformat() else []))
                h.set_hexpand(True)
                v = vbox(0)
                v.append(h)
                if free[d]:
                    v.append(ell(label(free[d], "dim"), 14))
                grid.attach(v, c + 1, 0, 1, 1)
            for r, t in enumerate(slots):
                lb = label(t, "dim")
                lb.set_valign(Gtk.Align.START)
                lb.set_margin_top(5)
                grid.attach(lb, 0, r + 1, 1, 1)
            for c, d in enumerate(days[:n]):
                for top, rows, lanes in side_by_side([p for p in ps if p["date"] == d], slots):
                    box = Gtk.Grid(column_spacing=4, row_spacing=4, row_homogeneous=True, column_homogeneous=True)
                    for i, lane in enumerate(lanes):
                        for p, a, b in lane:
                            box.attach(self.un_lesson(p, len(lanes), b - a), i, a - top, 1, b - a)
                    grid.attach(box, c + 1, top + 1, 1, rows)
            grid.set_column_homogeneous(False)
            self.pl_body.append(grid)
        if s_["messages"]:
            kids = []
            for m in s_["messages"]:
                if m["title"]:
                    kids.append(label(m["title"], "b", wrap=True))
                kids.append(label(m["text"], wrap=True))
            self.pl_body.append(self.panel("messages of today", *kids))
        if s_["absences"]:
            self.pl_body.append(self.un_absences(s_["absences"]))
        if s_["hidden"]:
            self.pl_body.append(label("Your school does not show here: " + ", ".join(s_["hidden"]), "dim", wrap=True))

    def un_lesson(self, p, beside=1, rows=1):
        """One lesson: click for who, where, what was done."""
        clock = dt.datetime.now().isoformat()[:16]
        over, now = f"{p['date']}T{p['end']}" <= clock, f"{p['date']}T{p['start']}" <= clock < f"{p['date']}T{p['end']}"
        v = vbox(0)
        title = ell(label(p["show"] if beside == 1 else p["name"] or p["show"], "b"), 12 if beside == 1 else 5)
        if rows > 1:  # a trip over several lessons has room for its whole name
            title.set_wrap(True)
            title.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            title.set_lines(2 * rows)
        v.append(title)
        if rows > 1:
            v.append(ell(label(f"–{p['end']}" if beside > 1 else f"{p['start']}–{p['end']}", "dim"), 12 if beside == 1 else 6))
        sub = "cancelled" if p["state"] == "cancelled" else " · ".join(x for x in (p["room"], p["teacher"]) if x)
        v.append(ell(label(sub, {"cancelled": "down", "changed": "warn"}.get(p["state"], "dim")), 12 if beside == 1 else 5))
        for lb in (v.get_first_child(), v.get_last_child()):
            lb.set_width_chars(12 if beside == 1 else 3)  # every day as wide as the others
        b = Gtk.MenuButton(child=v, hexpand=True, always_show_arrow=False, tooltip_text=p["say"] or p["topic"] or None)
        inner = b.get_first_child()  # the MenuButton's own button has the looks
        for c in ["les", *([p["state"]] if p["state"] else []), *(["under"] if p["under"] else []), *(["now"] if now else ["over"] if over else [])]:
            inner.add_css_class(c)
        pop = Gtk.Popover()

        def fill(*_):
            box = padded(vbox(6))
            box.append(label(p["long"] or p["name"] or p["show"], "title"))
            box.append(label("  ·  ".join(x for x in (f"{p['start']}–{p['end']}", p["room"], p["who"] or p["teacher"]) if x), "dim"))

            def para(*a):
                lb = label(*a, wrap=True)
                lb.set_max_width_chars(46)
                lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
                box.append(lb)

            if p["say"]:
                para(p["say"], *({"cancelled": ["down"], "changed": ["warn"], "exam": ["b"]}.get(p["state"], [])))
            if p["topic"]:
                box.append(section("what was done"))
                para(p["topic"])
            hw = [h for h in self.pl["school"]["homework"] if h["name"] == p["name"] and p["name"] and p["date"] in (h["due"], h["given"])]
            if hw:
                box.append(section("homework"))
                for h in hw:
                    para(("for this lesson: " if h["due"] == p["date"] else f"for {when(h['days'], h['due'])}: ") + h["text"])
            if (over or now) and p["subject"] and p["subject"] not in ("coding", "quant") and p["state"] != "cancelled":
                box.append(button("put the lesson in", lambda: (pop.popdown(), self.open_lesson(p["subject"], p["topic"])), "notes and cards from it", "go"))
            pop.set_child(box)

        pop.connect("show", fill)
        pop.set_child(vbox())
        b.set_popover(pop)
        return b

    def un_absences(self, rows):
        open_ = [a for a in rows if not a["excused"]]
        kids = [label(f"{len(rows)} this school year" + (f", {len(open_)} not excused" if open_ else ", all excused"), "warn" if open_ else "dim")]
        for a in (open_ + [a for a in rows if a["excused"]])[:6]:
            r = hbox(8)
            r.append(pill("excused" if a["excused"] else "open", "" if a["excused"] else "warn"))
            d1, d2 = dt.datetime.fromisoformat(a["from"]), dt.datetime.fromisoformat(a["to"])
            r.append(label(f"{d1:%a %d.%m. %H:%M} – " + (f"{d2:%H:%M}" if d1.date() == d2.date() else f"{d2:%a %d.%m. %H:%M}")))
            r.append(ell(label(a["why"], "dim"), 40))
            kids.append(r)
        return self.panel("absences", *kids)

    # ------------------------------------------------------------ homework --
    def un_homework(self):
        s_ = self.pl["school"]
        if not s_["on"]:
            return self.pl_body.append(self.un_connect())
        self.un_head()
        todo = [h for h in s_["homework"] if not h["done"]]
        done = [h for h in s_["homework"] if h["done"]]
        if not todo:
            self.pl_body.append(self.panel("", label("No homework to do" if "homework" not in s_["hidden"] else "Your school does not show homework here", "b"),
                                           label("What your teachers put into WebUntis shows here by itself.", "dim", wrap=True)))
        for name, rows in (("to do", todo), ("done", done)):
            if rows:
                self.pl_body.append(self.panel(name, *[self.un_task(h, True) for h in rows[:40]]))

    def un_task(self, h, full=False):
        r = hbox(8)
        c = Gtk.CheckButton(active=h["done"], valign=Gtk.Align.START, tooltip_text="done (only here: WebUntis is not changed)")
        c.connect("toggled", lambda c: step_async(["homework"], {"id": h["id"], "done": c.get_active()}, lambda _r: self.load_planner() if full else self.load_today(), self.say))
        r.append(c)
        v = vbox(2, hexpand=True)
        top = hbox(8)
        top.append(ell(label(h["show"], "b"), 40 if full else 16))
        if not h["done"]:
            top.append(pill(when(h["days"], h["due"]), "down" if h["days"] <= 1 else "warn" if h["days"] <= 3 else ""))
        else:
            top.append(label("for " + when(max(h["days"], 2), h["due"]), "dim"))
        v.append(top)
        text = "\n".join(x for x in (h["text"], h["remark"] if full else "") if x) or "(no text)"
        lb = label(text, *(["dim"] if h["done"] or not full else []), wrap=True)
        lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        if full:
            lb.set_selectable(True)
            lb.set_focusable(False)
        else:
            lb.set_text(" ".join(text.split()))
            lb.set_wrap(False)
            ell(lb, 30)
            lb.set_tooltip_text(text)
        v.append(lb)
        if full and h["files"]:
            v.append(label("attached on WebUntis: " + ", ".join(h["files"]), "dim", wrap=True))
        r.append(v)
        if full and not h["done"] and h["subject"] in (self.topics or learn_json("topics") or {}):
            b = button("ask the tutor", lambda: self.un_tutor(h), "a hint when you are stuck: it asks, it does not do it for you")
            b.set_valign(Gtk.Align.START)
            r.append(b)
        return r

    def un_tutor(self, h):
        self.goto_tutor(h["subject"])
        self.c_entry.get_buffer().set_text(("My homework: " if h["subject"] in ("englisch", "coding") else "Meine Hausübung: ") + h["text"])

    # --------------------------------------------------------------- Today --
    def un_today(self, d):
        clear(self.t_hw)
        hw = d["homework"]
        self.t_hw.set_visible(bool(hw))
        if hw:
            top = hbox(6)
            top.append(section("homework"))
            top.append(Gtk.Box(hexpand=True))
            top.append(button("all", lambda: self.open_planner("homework"), "Planner › Homework"))
            self.t_hw.append(top)
            for h in hw[:4]:
                self.t_hw.append(self.un_task(h))
            if len(hw) > 4:
                self.t_hw.append(label(f"and {len(hw) - 4} more", "dim"))
        clear(self.t_day)
        day = d["day"]
        show = bool(day) and day["in"] <= 3
        self.t_day.set_visible(show or bool(d["school"]["again"]))
        top = hbox(6)
        top.append(section(f"school {day['when']}" if show else "WebUntis"))
        top.append(Gtk.Box(hexpand=True))
        top.append(button("week", lambda: self.open_planner("timetable"), "Planner › Timetable"))
        self.t_day.append(top)
        if d["school"]["again"]:
            self.t_day.append(label(d["school"]["error"], "warn", wrap=True))
        for p in day["lessons"] if show else []:
            r = hbox(8)
            r.append(label(p["start"], "acc" if p["now"] else "dim"))
            r.append(ell(label(p["show"], *(["b"] if p["now"] else ["dim"] if p["over"] or p["under"] or p["state"] == "cancelled" else [])), 18))
            r.append(label({"cancelled": "cancelled", "exam": "test"}.get(p["state"]) or p["room"], {"cancelled": "down", "changed": "warn", "exam": "down"}.get(p["state"], "dim")))
            r.set_tooltip_text("  ·  ".join(x for x in (f"{p['start']}–{p['end']}", p["say"]) if x))
            self.t_day.append(r)
