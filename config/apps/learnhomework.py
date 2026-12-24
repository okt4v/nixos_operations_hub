"""The Homework page of the learn window (a mixin of its Window, its methods start with hw_): what is to do from WebUntis and from
eduvidual, and what you put in yourself, in one list, by when it is due; and the same rows on Today. The data is `learn json homework` (config/learn/planner.py)."""

import datetime as dt
import subprocess

from gi.repository import GLib, Gtk, Pango

from hubgtk import button, clear, hbox, label, vbox
from learnkit import ell, json_async, padded, picked, pill, scrolled, section, set_strings, step_async

SOURCES = [("", "All"), ("WebUntis", "WebUntis"), ("eduvidual", "eduvidual"), ("yours", "Mine")]


def when(h):
    """When it is due, in a word or two."""
    n = h["days"]
    if not h["due"]:
        return "no date"
    word = "late" if n < 0 else "today" if not n else "tomorrow" if n == 1 else dt.date.fromisoformat(h["due"]).strftime("%a %d.%m.")
    return f"{word} {h['time']}" if h["time"] and n >= 0 else word


def open_url(url):
    subprocess.Popen(["xdg-open", url], start_new_session=True)


class HomeworkPage:
    hw = None
    hw_src = ""
    hw_open = set()  # the folded groups that are open

    def page_homework(self):
        outer = vbox(10)
        bar = hbox(8)
        tabs = Gtk.Box(css_classes=["linked", "tabs"])
        self.hw_tabs = {}
        for sid, name in SOURCES:
            t = Gtk.ToggleButton(label=name, active=not sid)
            if sid:
                t.set_group(self.hw_tabs[""])
            t.connect("toggled", lambda t, sid=sid: t.get_active() and (setattr(self, "hw_src", sid), self.fill_homework()))
            self.hw_tabs[sid] = t
            tabs.append(t)
        bar.append(tabs)
        self.hw_info = ell(label("", "dim"), 70)
        bar.append(self.hw_info)
        self.hw_add = self.hw_add_button()
        bar.append(self.hw_add)
        bar.append(button("↻", self.hw_fetch, "fetch it now (it does that itself every half hour)"))
        outer.append(bar)
        self.hw_body = vbox(12)
        self.hw_scroll = scrolled(self.hw_body)
        outer.append(self.hw_scroll)
        return outer

    def hw_add_button(self):
        """+ homework: what was only said in class."""
        mb = Gtk.MenuButton(label="+ homework", tooltip_text="something that was only said in class: into the list and the day's plan")
        pop = Gtk.Popover()
        b = padded(vbox(6))
        b.append(label("homework from class", "b"))
        subj = Gtk.DropDown.new_from_strings(["…"])
        text = Gtk.Entry(placeholder_text="what, e.g. S. 45, 3a–d", width_chars=32)
        due = Gtk.Entry(placeholder_text="for when: fri, morgen, 14.1.")
        msg = label("", "warn", wrap=True)
        msg.set_max_width_chars(32)

        def added():
            for e in (text, due):
                e.set_text("")
            pop.popdown()
            self.load_homework()
            self.say("in the list, and in the plan when it is due soon")

        def add(*_):
            if not text.get_text().strip() or not due.get_text().strip():
                return msg.set_text("what, and for when")
            step_async(["addhomework"], {"subject": picked(subj) or "", "text": text.get_text(), "due": due.get_text()}, lambda _r: added(), msg.set_text)

        text.connect("activate", lambda *_: due.grab_focus())
        due.connect("activate", add)
        for w in (subj, text, due, msg, button("add", add, None, "go")):
            b.append(w)
        pop.set_child(b)
        pop.connect("show", lambda *_: (msg.set_text(""), self.with_topics(lambda: set_strings(subj, [s for s in self.topics if s not in ("coding", "quant")]), False), text.grab_focus()))
        mb.set_popover(pop)
        return mb

    def load_homework(self):
        def done(d):
            if not d:
                return self.say("learn did not answer (learn json homework)")
            same, self.hw = d == self.hw, d
            if not same or not self.hw_body.get_first_child():
                self.fill_homework()
            self.un_renew(d["school"], self.load_homework)
            self.ed_renew(d["edu"], self.load_homework)

        json_async(["homework"], done)

    def hw_fetch(self):
        if not self.hw or not (self.hw["school"]["on"] or self.hw["edu"]["on"]):
            return self.say("sign in first")
        self.say("looking for homework…")
        self.un_renew(self.hw["school"], self.load_homework, True)
        self.ed_renew(self.hw["edu"], self.load_homework, True)

    def fill_homework(self):
        if not self.hw:
            return
        adj = self.hw_scroll.get_vadjustment()
        at = adj.get_value()
        GLib.timeout_add(50, lambda: (adj.set_value(at), False)[1])  # a tick does not send you back to the top
        clear(self.hw_body)
        info, forms = [], []
        self.side_box.count("homework", len([h for h in self.hw["rows"] if not h["done"] and -3 <= h["days"] < 9000]), "warn")
        for name, s_, form in (("WebUntis", self.hw["school"], self.un_connect), ("eduvidual", self.hw["edu"], self.ed_connect)):
            if self.hw_src not in ("", name):
                continue
            if not s_["on"] or s_["again"]:
                forms.append(form(s_.get("error") or ""))
                if s_.get("again"):  # it was signed in: that comes first
                    self.hw_body.append(forms.pop())
            else:
                at = dt.datetime.fromtimestamp(s_["at"]) if s_["at"] else None
                info.append(f"{name} " + ("not fetched yet" if not at else f"{at:%H:%M}" if at.date() == dt.date.today() else f"{at:%d.%m. %H:%M}"))
                gone = s_.get("hidden") or s_.get("missing") or []
                if s_["error"] or "homework" in gone or "assignments" in gone:
                    self.hw_body.append(label(f"{name}: " + (s_["error"] or "your school does not show homework there"), "warn", wrap=True))
        self.hw_info.set_text("  ·  ".join(info))
        rows = [h for h in self.hw["rows"] if self.hw_src in ("", h["src"])]
        week = 6 - dt.date.today().weekday()
        groups = [("late", lambda h: h["days"] < 0), ("today and tomorrow", lambda h: h["days"] <= 1), ("this week", lambda h: h["days"] <= week),
                  ("later", lambda h: h["due"]), ("without a date", lambda h: True)]
        todo, shown = [h for h in rows if not h["done"] and h["days"] >= -3], False
        for name, fits in groups:
            here, todo = [h for h in todo if fits(h)], [h for h in todo if not fits(h)]
            if here:
                shown = True
                self.hw_body.append(self.panel(f"{name} · {len(here)}", *[self.hw_row(h, True) for h in here]))
        if not shown:
            self.hw_body.append(self.panel("", label("Nothing to do ✓", "b"), label(
                ("What your teachers put into WebUntis and eduvidual shows here by itself. " if info else "") + "What was only said in class goes in with + homework.", "dim", wrap=True)))
        old = [h for h in rows if not h["done"] and h["days"] < -3]  # nobody ticks every old one: they must not bury what is next
        done = [h for h in rows if h["done"]][:40]
        for name, here in ((f"earlier, not ticked · {len(old)}", old), (f"done · {len(done)}", done)):
            if here:
                kids = [self.hw_row(h, True) for h in here]
                if here is old:
                    b = button("tick them all", lambda: step_async(["homework"], {"ids": [h["id"] for h in old], "done": True}, lambda _r: self.load_homework(), self.say), "all of these are done")
                    b.set_halign(Gtk.Align.START)
                    kids.insert(0, b)
                ex = Gtk.Expander(label=name, expanded=name.split(" ·")[0] in self.hw_open)
                ex.connect("notify::expanded", lambda ex, _p, n=name.split(" ·")[0]: (self.hw_open.add if ex.get_expanded() else self.hw_open.discard)(n))
                ex.set_child(self.panel("", *kids))
                self.hw_body.append(ex)
        for f in forms:  # not signed in: what there is to do comes first
            self.hw_body.append(f)

    def hw_tick(self, h, on, full, check):
        def failed(msg):
            self.say(msg)
            check.handler_block(check.hw_toggled)  # it is not ticked after all
            check.set_active(not on)
            check.handler_unblock(check.hw_toggled)

        step_async(["homework"], {"id": h["id"], "done": on}, lambda _r: self.load_homework() if full else self.load_today(), failed)

    def hw_row(self, h, full=False):
        r = hbox(8)
        c = Gtk.CheckButton(active=h["done"], valign=Gtk.Align.START, tooltip_text="done" if h["src"] == "yours" else f"done (only here: {h['src']} is not changed)")
        c.hw_toggled = c.connect("toggled", lambda c: self.hw_tick(h, c.get_active(), full, c))
        r.append(c)
        v = vbox(2, hexpand=True)
        top = hbox(8)
        top.append(ell(label(h["show"], "b"), 40 if full else 16))
        if full:
            top.append(label("said in class" if h["src"] == "yours" else h["src"], "dim"))
        if not h["done"]:
            top.append(pill(when(h), "down" if h["days"] <= 1 else "warn" if h["days"] <= 3 else ""))
        elif h["due"]:
            top.append(label(f"for {dt.date.fromisoformat(h['due']):%a %d.%m.}", "dim"))
        v.append(top)
        if full and h["title"]:
            v.append(label(h["title"], wrap=True))
        text = "\n".join(x for x in (h["text"], h["remark"] if full else "") if x) or ("" if h["title"] else "(no text)")
        if not full:
            text = ": ".join(x for x in (h["title"], text) if x)
        if text:
            lb = label(text, *(["dim"] if h["done"] or h["title"] or not full else []), wrap=True)
            lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            if full:
                lb.set_selectable(True)
                lb.set_focusable(False)
            else:
                lb.set_text(" ".join(text.split()))
                lb.set_wrap(False)
                ell(lb, 30)
                lb.set_tooltip_text(text[:800])
            v.append(lb)
        if full and h["files"]:
            v.append(label("attached on WebUntis: " + ", ".join(h["files"]), "dim", wrap=True))
        for f in h["attached"] if full else []:
            v.append(self.ed_file(f, h["subject"]))
        r.append(v)
        if full:
            acts = hbox(6)
            acts.set_valign(Gtk.Align.START)
            if h["url"]:
                acts.append(button("open", lambda: open_url(h["url"]), "on eduvidual, in the browser: hand it in there"))
            if not h["done"] and h["subject"]:
                acts.append(button("ask the tutor", lambda: self.hw_tutor(h), "a hint when you are stuck: it asks, it does not do it for you"))
            if h["src"] == "yours":
                acts.append(button("remove", lambda: step_async(["drophomework"], {"id": h["id"]}, lambda _r: self.load_homework(), self.say), "out of the list and the plan"))
            r.append(acts)
        return r

    def hw_tutor(self, h):
        text = ": ".join(x for x in (h["title"], h["text"]) if x)
        if not self.ed_mine(h["subject"]):
            return
        self.goto_tutor(h["subject"])
        self.c_entry.get_buffer().set_text(("My homework: " if h["subject"] in ("englisch", "coding") else "Meine Hausübung: ") + text)

    def hw_today(self, d):
        """The homework box on Today."""
        clear(self.t_hw)
        hw = d["homework"]
        self.t_hw.set_visible(bool(hw))
        n = len([h for h in hw if h["days"] < 9000])
        self.side_box.count("homework", n, "warn")
        if hw:
            top = hbox(6)
            top.append(section("homework"))
            top.append(Gtk.Box(hexpand=True))
            top.append(button("all", lambda: self.go("homework"), "the Homework page (Ctrl+H)"))
            self.t_hw.append(top)
            planned = {b.get("hw") for b in d.get("plan") or [] if b.get("hw")}
            if planned:  # the plan shows those already: here only what is not in it, and how many
                rest = [h for h in hw if h["id"] not in planned]
                self.t_hw.append(label(f"{len(hw)} open · {len(hw) - len(rest)} in today's plan", "dim"))
                hw = rest[:2]
            for h in hw[:4]:
                self.t_hw.append(self.hw_row(h))
            if len(hw) > 4:
                self.t_hw.append(label(f"and {len(hw) - 4} more", "dim"))
