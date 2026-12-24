"""The ABA page of the learn window (a mixin of its Window, its methods start with ab_): the abschließende Arbeit, the paper of the Matura. Its steps
and days, the topic as the portal wants it, the Begleitprotokoll with every use of AI, the state of the paper, its sources (learnread.py) and data (learndata.py), and
Claude, who asks and does not write. The data is `learn json aba`, every change `learn practice aba` (config/learn/aba.py)."""

import datetime as dt
import json
import os
import subprocess

from gi.repository import Gdk, GLib, Gtk

from hubgtk import button, clear, hbox, label, vbox
from learnhomework import open_url
from learncharts import chart, line
from learndata import DataPage
from learnkit import LEARN, edit_file, ell, json_async, pill, rich, scrolled, section, set_rich, step_async, text_view, tile, tv_text
from learnmatura import away, refill, tabbar, verdict
from learnread import ReadPage

TABS = [("over", "Overview"), ("topic", "Topic"), ("log", "Protocol"), ("paper", "Paper"), ("read", "Read"), ("data", "Data"), ("claude", "Claude")]
MODES = [("ask", "ask about it", "the method, the rules, what to do next"), ("challenge", "a critical supervisor", "one hard question at a time about the weakest point of your plan or paper"),
         ("chapter", "feedback on a chapter", "name a chapter or file: what is unclear, unproved, too much"),
         ("defend", "practise the discussion", "the commission's questions after your presentation, then what to prepare better")]
START = {"challenge": "Read my plan and what I have so far, then start.", "defend": "I have just finished my presentation. Start with the discussion.", "chapter": "Read my introduction and give me feedback."}
READ = [("", "to read"), ("reading", "reading"), ("read", "read ✓")]


def day_of(iso):
    return dt.date.fromisoformat(iso).strftime("%d.%m.%Y")


def show_file(path):
    subprocess.Popen(["xdg-open", path], start_new_session=True)


class AbaPage(ReadPage, DataPage):
    ab = None
    ab_tab = "over"
    ab_busy = ""  # what Claude or LaTeX is doing
    ab_old = False  # the steps that are done are shown
    ab_saving = None
    ab_again = False  # draw it anew also when nothing changed
    ab_chat = None
    ab_open = False  # of the uses of AI only those that do not say yet what you did

    def page_aba(self):
        self.ab_fields, self.ab_typed = {}, {}  # not saved yet; written since the window opened
        self.ab_kept = {}  # what is half typed in the other fields: the page is drawn anew after each change
        outer = vbox(10)
        bar = hbox(10)
        tabs, self.ab_tabs = tabbar(TABS, self.ab_tab, lambda tid: (self.ab_flush(), self.rd_flush(), setattr(self, "ab_tab", tid), self.fill_aba()))
        bar.append(tabs)
        bar.append(Gtk.Box(hexpand=True))
        bar.append(button("ABA portal", lambda: open_url("https://aba.bildung.gv.at"), "submit the topic and the paper there"))
        bar.append(button("help", lambda: open_url("https://www.ahs-aba.at/schueler/die-abschliessende-arbeit"), "ahs-aba.at: the ministry's pages for students"))
        bar.append(button("folder", lambda: self.ab and show_file(self.ab["folder"]), "the folder of your paper"))
        outer.append(bar)
        self.ab_body = vbox(12)
        self.ab_scroll = scrolled(self.ab_body)
        outer.append(self.ab_scroll)
        self.ab_own = {"read": self.rd_box(), "data": self.tb_box(), "claude": self.ab_chat_page()}  # tabs that fill the page themselves
        for b in self.ab_own.values():
            outer.append(b)
        self.connect("close-request", lambda *_: (self.ab_flush(True), self.rd_flush(True), False)[2])
        return outer

    def load_aba(self):
        def done(d):
            if not d:
                return self.say("learn did not answer (learn json aba)")
            if d["on"]:
                d["form"].update(self.ab_typed)  # what is being saved just now is newer
            same, self.ab, self.ab_again = d == self.ab and not self.ab_again, d, False
            if not same or not (self.ab_body.get_first_child() or self.ab_tab in self.ab_own):
                if self.ab_tab == "topic" and self.ab_body.get_first_child() and self.typing():
                    return  # never take the field away somebody writes in
                refill(self.ab_scroll, self.fill_aba)

        json_async(["aba"], done)

    def ab_keep(self, w, key):
        """An entry whose text outlives a redraw, until ab_did(key)."""
        start = w.get_text()
        if key in self.ab_kept:
            w.set_text(self.ab_kept[key])

        def changed(e):
            if e.get_text() == start:
                self.ab_kept.pop(key, None)
            else:
                self.ab_kept[key] = e.get_text()

        w.connect("changed", changed)
        return w

    def ab_did(self, *keys):
        """It is saved: what was typed there is not kept any more. As the `then` of ab_do."""
        def then(_r=None):
            for k in keys:
                if self.ab_kept.pop(k, None) is not None:
                    self.ab_again = True
        return then

    ab_slim = False

    def ab_width(self, w):
        """A narrow window: two columns become one."""
        slim = w < 1080
        if slim != self.ab_slim:
            self.ab_slim = slim
            if self.ab and self.ab_tab in ("over", "paper"):
                refill(self.ab_scroll, self.fill_aba)

    def ab_unsaved(self):
        """For Escape: what closing the window would lose here."""
        return "something you were writing on ABA" if any(t.strip() for k, t in self.ab_kept.items() if k != "day") else ""

    def ab_show(self, path):
        show_file(path)

    def ab_read_it(self, path):
        """A PDF of the folder, in the reader."""
        i = os.path.relpath(path, self.ab["folder"])
        if not any(f["id"] == i for f in self.ab["files"]):
            return show_file(path)
        self.ab_tabs["read"].set_active(True)
        self.rd_open(i)
        return None

    def ab_key(self, kv, ctrl):
        return {"read": self.rd_key, "data": self.tb_key}.get(self.ab_tab, lambda *_: False)(kv, ctrl) if self.ab and self.ab["on"] else False

    def ab_do(self, what, then=None, **given):
        step_async(["aba"], {"do": what, **given}, lambda r: (then and then(r), self.load_aba()), lambda e: (self.say(e), self.load_aba()))

    def fill_aba(self):
        if not self.ab:
            return
        clear(self.ab_body)
        own = self.ab_tab if self.ab["on"] and self.ab_tab in self.ab_own else ""
        for i, b in self.ab_own.items():
            b.set_visible(i == own)
        self.ab_scroll.set_visible(not own)
        if own:
            {"read": self.rd_fill, "data": self.tb_fill, "claude": lambda: None}[own]()
        if not self.ab["on"]:
            self.ab_body.append(self.panel("", label("Where is your paper?", "b"), label(
                f"There is no folder {self.ab['folder']}. Choose the one your abschließende Arbeit is in (an empty one will do): notes, LaTeX, sources. What this page keeps goes into it too.", "dim", wrap=True),
                button("choose the folder…", self.ab_folder, None, "go")))
        elif not own:
            getattr(self, f"ab_{self.ab_tab}")()

    def ab_folder(self):
        dlg = Gtk.FileDialog(title="the folder of your paper")

        def done(d, res):
            try:
                path = d.select_folder_finish(res).get_path()
            except GLib.Error:
                return
            self.ab_do("folder", path=path)

        dlg.select_folder(self, None, done)

    def ab_work(self, doing, what, then, **given):
        """Something that takes a while."""
        if self.ab_busy:
            return self.say(self.ab_busy)
        self.ab_flush()
        self.ab_busy = doing
        self.fill_aba()

        def end(r, err=""):
            self.ab_busy, self.ab_again = "", True
            if err:
                self.say(err)
            else:
                then(r)
            self.load_aba()

        step_async(["aba"], {"do": what, **given}, end, lambda e: end(None, e))

    # ------------------------------------------------------------ overview --
    def ab_over(self):
        o, f = self.ab, self.ab["form"]
        if not o["aba"]:
            self.ab_body.append(label("Your Matura plan is one without an ABA (Matura › Choose).", "warn"))
        head = vbox(2)
        head.append(label(f.get("other") or f.get("title") or "No title yet", "title", wrap=True))
        facts = "  ·  ".join(x for x in (f.get("supervisor"), f.get("subject"), f.get("language")) if x)
        head.append(label(facts or "Title, supervisor and language go into Topic.", "dim"))
        self.ab_body.append(head)
        tiles = Gtk.Box(spacing=10, homogeneous=True)
        nxt = [r for r in o["days"] if r["days"] >= 0 and not (r["id"] == "aba-out" and o["aba"])]
        for r in nxt[:2]:
            tiles.append(tile({"aba-topic": "topic due", "aba-in": "hand in", "aba-talk": "presentation", "aba-out": "opt out by"}[r["id"]], away(r["days"]),
                              day_of(r["date"]) + ("" if r["sure"] else ", not certain"), "down" if r["days"] < 14 else "warn" if r["days"] < 60 else ""))
        p = o["paper"]
        tiles.append(tile("written", f"{p['chars']:,}" if p["path"] else "–", "characters in the chapters"))
        met = (dt.date.today() - dt.date.fromisoformat(o["met"])).days if o["met"] else None
        tiles.append(tile("last meeting", "–" if met is None else "today" if not met else f"{met} d ago", "with your supervisor (Protocol)", "warn" if met is not None and met > 21 else ""))
        tiles.append(tile("AI log", str(o["ai_open"]), "uses do not say what you did yourself", "warn" if o["ai_open"] else "up"))
        self.ab_body.append(tiles)
        v = o["version"]
        if v["on"] and v["changes"]:
            row = hbox(8)
            old = v["days"] is None or v["days"] > 7
            row.append(label(f"{v['changes']} file{'s' if v['changes'] != 1 else ''} changed since the last saved version" + (f" ({'today' if not v['days'] else str(v['days']) + ' days ago'})" if v["days"] is not None else ""), "warn" if old else "dim"))
            msg = self.ab_keep(Gtk.Entry(placeholder_text="what is new in it (optional)", hexpand=True), "msg")
            save = lambda *_: self.ab_work("saving a version…", "version", lambda _r: (self.ab_did("msg")(), self.say("saved in git, on this computer")), msg=msg.get_text())  # noqa: E731
            msg.connect("activate", save)
            row.append(msg)
            b = button("save a version", save, "git commit of the whole folder (not what .gitignore names); nothing is uploaded")
            b.set_sensitive(not self.ab_busy)
            row.append(b)
            self.ab_body.append(row)
        cols = Gtk.Box(spacing=12, homogeneous=not self.ab_slim, orientation=Gtk.Orientation.VERTICAL if self.ab_slim else Gtk.Orientation.HORIZONTAL)
        left, right = vbox(12), vbox(12)
        todo, done = [s for s in o["steps"] if not s["done"]], [s for s in o["steps"] if s["done"]]
        kids, last = [], None
        for s_ in todo:
            if s_["by"] != last:
                last = s_["by"]
                h = hbox(8)
                h.append(label(f"by {day_of(last)}" if last else "without a date", "acc"))
                h.append(label("" if not last else away(s_["days"]) + ("" if s_["sure"] else "  ·  not certain"), "dim"))
                kids.append(h)
            kids.append(self.ab_step(s_))
        new = hbox(6)
        say, by = self.ab_keep(Gtk.Entry(placeholder_text="a step of your own", hexpand=True), "say"), self.ab_keep(Gtk.Entry(placeholder_text="14.02.2027", width_chars=10), "by")
        add = lambda *_: self.ab_do("step", self.ab_did("say", "by"), say=say.get_text(), by=by.get_text().strip())  # noqa: E731
        say.connect("activate", add)
        by.connect("activate", add)
        for w in (say, by, button("add", add)):
            new.append(w)
        kids.append(new)
        if done:
            ex = Gtk.Expander(label=f"done · {len(done)}", expanded=self.ab_old)
            ex.connect("notify::expanded", lambda ex, _p: setattr(self, "ab_old", ex.get_expanded()))
            v = vbox(4)
            for s_ in done:
                v.append(self.ab_step(s_))
            ex.set_child(v)
            kids.append(ex)
        left.append(self.panel(f"steps · {len(done)} of {len(o['steps'])}", *kids))
        for n in o["notes"]:
            right.append(self.ab_note(n))
        if o["problems"]:
            rows = []
            for x in o["problems"][:40]:
                r = hbox(8)
                r.append(label("◐" if x["state"] == "half" else "○", "warn" if x["state"] == "half" else "dim"))
                r.append(self.ab_line(x["text"]))
                r.append(button("open", lambda x=x: edit_file(x["file"], x["line"]), os.path.basename(x["file"])))
                rows.append(r)
            ex = Gtk.Expander(label=f"open boxes in your notes · {len(o['problems'])}")
            ex.set_child(self.panel("", *rows))
            right.append(ex)
        if not o["notes"]:
            right.append(self.panel("your notes", label("Sections called “Next steps”, “Open questions” or “Timeline” in the folder's README.md show up here.", "dim", wrap=True)))
        cols.append(left)
        cols.append(right)
        self.ab_body.append(cols)

    def ab_line(self, text):
        lb = rich(text.split("\n")[0])
        lb.set_hexpand(True)
        lb.set_tooltip_text(text[:900])
        return lb

    def ab_step(self, s_):
        r = hbox(8)
        c = Gtk.CheckButton(active=bool(s_["done"]), tooltip_text=f"done on {day_of(s_['done'])}" if s_["done"] else "done")
        c.connect("toggled", lambda c: self.ab_do("tick", id=s_["id"], done=c.get_active()))
        r.append(c)
        r.append(label(s_["say"], *(["dim"] if s_["done"] else []), wrap=True, hexpand=True))
        if s_.get("own"):
            r.append(button("×", lambda: self.ab_do("dropstep", id=s_["id"]), "remove this step"))
        return r

    def ab_note(self, n):
        """A section of the README, as it is; it is changed there."""
        top = hbox(8)
        top.append(section(n["title"]))
        top.append(Gtk.Box(hexpand=True))
        top.append(button("edit", lambda: edit_file(n["file"], n["line"]), "README.md in the editor"))
        rows = []
        for i, x in enumerate(n["items"], 1):
            r = hbox(8)
            num = label("•" if n["kind"] == "time" else str(i), "dim")
            num.set_valign(Gtk.Align.START)
            r.append(num)
            r.append(self.ab_line(x))
            rows.append(r)
        return self.panel("", top, *rows)

    # --------------------------------------------------------------- topic --
    def ab_topic(self):
        o, f, fb = self.ab, self.ab["form"], self.ab.get("feedback") or {}
        self.ab_body.append(label("The fields of the ABA portal (the Erwartungshorizont), with their limits. Write them here in your own words, then copy each into the portal. It is saved as you write.", "dim", wrap=True))
        row = Gtk.Box(spacing=10, homogeneous=True)
        for i, name in o["facts"]:
            e = Gtk.Entry(text=f.get(i, ""), placeholder_text=name, hexpand=True, tooltip_text=name)
            e.connect("changed", lambda e, i=i: self.ab_later(i, e.get_text()))
            v = vbox(4, hexpand=True)  # its name stays when something is in it
            v.append(label(name, "dim"))
            v.append(e)
            row.append(v)
        self.ab_body.append(row)
        bar = hbox(8)
        ask = button("what is missing?", lambda: self.ab_work("Claude is reading your topic…", "formcheck", lambda _r: self.say("look at the fields")),
                     "Claude asks and points at gaps, it writes nothing for you; the AI log gets a line", "go")
        ask.set_sensitive(not self.ab_busy)
        bar.append(ask)
        missing = [name for i, name, most, must, _h in o["fields"] if (must and not f.get(i, "").strip()) or (most and len(f.get(i, "")) > most)]
        bar.append(label(self.ab_busy or (f"empty or too long: {', '.join(missing)}" if missing else "every compulsory field is filled in, and none is too long"), "acc" if self.ab_busy else "dim", wrap=True))
        bar.append(Gtk.Box(hexpand=True))
        bar.append(button("copy all", lambda: (self.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(self.ab_expose())), self.say("copied: every field that has something in it, with its name")), "the whole topic as text, for your supervisor"))
        self.ab_body.append(bar)
        if fb.get("say") and not self.ab_busy:
            self.ab_body.append(self.panel(f"Claude on {day_of(fb['at'])}", rich(fb["say"])))
        for i, name, most, must, hint in o["fields"]:
            top = hbox(8)
            top.append(label(name, "b"))
            if not must:
                top.append(label("optional", "dim"))
            top.append(Gtk.Box(hexpand=True))
            count = label("", "mono")
            top.append(count)
            big = most >= 500
            if big:
                w = text_view()
                w.set_vexpand(False)
                w.set_size_request(-1, 190 if most > 500 else 100)
                w.get_buffer().set_text(f.get(i, ""))
                get, sig = (lambda w=w: tv_text(w)), w.get_buffer()
            else:
                w = Gtk.Entry(text=f.get(i, ""))
                get, sig = w.get_text, w

            def changed(_w=None, i=i, get=get, count=count, most=most, first=False):
                t = get()
                count.set_text(f"{len(t)} / {most}" if most else str(len(t)))
                (count.add_css_class if most and len(t) > most else count.remove_css_class)("down")
                if not first:
                    self.ab_later(i, t)

            changed(first=True)
            sig.connect("changed", changed)
            top.append(button("copy", lambda get=get, name=name: (self.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(get())), self.say(f"{name}: copied")), "for the portal"))
            kids = [top, label(hint, "dim", wrap=True), w]
            if (fb.get("fields") or {}).get(i) and not self.ab_busy:
                kids.append(rich(fb["fields"][i], "warn"))
            self.ab_body.append(self.panel("", *kids))

    def ab_later(self, i, text):
        """Saved a moment after the last key."""
        self.ab["form"][i] = self.ab_typed[i] = self.ab_fields[i] = text
        if self.ab_saving:
            GLib.source_remove(self.ab_saving)
        self.ab_saving = GLib.timeout_add(900, lambda: (setattr(self, "ab_saving", None), self.ab_flush(), False)[2])

    def ab_flush(self, wait=False):
        """What was written and is not saved yet."""
        if self.ab_saving:
            GLib.source_remove(self.ab_saving)
            self.ab_saving = None
        new, self.ab_fields = self.ab_fields, {}
        if not new:
            return
        given = {"do": "form", "form": new}
        if wait:  # the window closes
            subprocess.run([LEARN, "practice", "aba"], input=json.dumps(given), text=True, capture_output=True, timeout=10)
        else:
            step_async(["aba"], given, lambda _r: None, lambda e: (self.ab_fields.update({k: v for k, v in new.items() if k not in self.ab_fields}), self.say(f"not saved: {e}")))

    # ------------------------------------------------------------ protocol --
    def ab_log(self):
        o = self.ab
        self.ab_body.append(label("The Begleitprotokoll is handed in with the paper: how you worked, what you discussed with your supervisor, what helped you. A line each time is easier than a year from memory.", "dim", wrap=True))
        form = hbox(6)
        kinds = list(o["kinds"])
        kind = Gtk.DropDown.new_from_strings([o["kinds"][k] for k in kinds])
        kind.set_selected(kinds.index(self.ab_kind) if self.ab_kind in kinds else 0)
        kind.connect("notify::selected", lambda dd, _p: setattr(self, "ab_kind", kinds[dd.get_selected()]))
        day = self.ab_keep(Gtk.Entry(text=f"{dt.date.today():%d.%m.%Y}", max_width_chars=11, width_chars=11), "day")
        text = self.ab_keep(Gtk.Entry(hexpand=True, placeholder_text="what you did or agreed, with what, what comes next"), "log")
        add = lambda *_: self.ab_do("log", lambda _r: (self.ab_did("log", "day")(), self.say("in the protocol")), kind=kinds[kind.get_selected()], day=day.get_text().strip(), text=text.get_text())  # noqa: E731
        text.connect("activate", add)
        for w in (day, kind, text, button("add", add, None, "go")):
            form.append(w)
        rows = []
        for e in o["log"]:
            r = hbox(10)
            r.append(label(day_of(e["day"]), "mono", "dim"))
            r.append(pill(o["kinds"].get(e["kind"], ""), "acc" if e["kind"] == "meeting" else ""))
            r.append(label(e["text"], wrap=True, hexpand=True))
            r.append(button("×", lambda e=e: self.ab_do("droplog", id=e["id"]), "remove this line"))
            rows.append(r)
        pdf = button("make the PDF", lambda: self.ab_work("making the PDF…", "protocol", lambda r: show_file(r["file"])), "begleitprotokoll.pdf in the folder of your paper: these lines and the AI log")
        bar = hbox(8)
        bar.append(pdf)
        bar.append(button("prepare the next meeting", lambda: (setattr(self, "ab_agenda", not self.ab_agenda), self.fill_aba()), "what you did since the last one, your open questions, what is next: to send or to take along"))
        self.ab_body.append(self.panel("how you worked", form, *(rows or [label("Nothing yet.", "dim")]), bar))
        if self.ab_agenda:
            text = self.ab_meeting()
            lb = label(text, wrap=True)
            lb.set_selectable(True)
            self.ab_body.append(self.panel("the next meeting", lb, button("copy", lambda: self.rd_copy(text), None, "go")))
        what = self.ab_keep(Gtk.Entry(hexpand=True, placeholder_text="what for: finding sources, checking grammar…"), "what")
        tool = self.ab_keep(Gtk.Entry(placeholder_text="tool: ChatGPT, DeepL…", width_chars=18), "tool")
        put = lambda *_: self.ab_do("ai", lambda _r: (self.ab_did("what", "tool")(), self.say("in AI_LOG.md")), what=what.get_text(), tool=tool.get_text().strip() or "not said")  # noqa: E731
        what.connect("activate", put)
        tool.connect("activate", put)
        af = hbox(6)
        for w in (tool, what, button("add", put, None, "go")):
            af.append(w)
        rows = []
        n_open = o["ai_open"]
        only = Gtk.CheckButton(label=f"only those that do not say yet what you did yourself ({n_open})", active=self.ab_open and n_open > 0)
        only.connect("toggled", lambda c: (setattr(self, "ab_open", c.get_active()), refill(self.ab_scroll, self.fill_aba)))
        for x in o["ai"]:
            if x["mine"] and only.get_active():
                continue
            v = vbox(3)
            v.add_css_class("planrow")
            h = hbox(8)
            h.append(label(x["day"], "mono", "dim"))
            h.append(label(x["tool"], "dim"))
            v.append(h)
            v.append(rich(x["what"]))
            if x["mine"]:
                v.append(rich("You: " + x["mine"], "up"))
            else:
                e = self.ab_keep(Gtk.Entry(placeholder_text="what did you do yourself, how did you check it? (Enter)"), "ai:" + x["raw"])
                e.connect("activate", lambda e, x=x: e.get_text().strip() and self.ab_do("aifill", self.ab_did("ai:" + x["raw"]), raw=x["raw"], mine=e.get_text().strip()))
                v.append(e)
            rows.append(v)
        self.ab_body.append(self.panel(f"use of AI · {len(o['ai'])}", label("Compulsory: every tool, and what is your own work. It is the table in AI_LOG.md; what Claude does on this page writes itself down, the conversations are kept in ai-logs/ for the appendix.",
                                                                       "dim", wrap=True), af, *([only] if n_open else []), *rows))

    ab_agenda = False
    ab_kind = ""  # what kind of line you add to the protocol

    def ab_expose(self):
        """The topic as one text: the facts, then the fields that have something in them (what is typed but not saved yet, too)."""
        o = self.ab
        f = {**o["form"], **self.ab_fields}
        facts = [f"{name}: {f[i]}" for i, name in o["facts"] if (f.get(i) or "").strip()]
        return "\n\n".join((["\n".join(facts)] if facts else []) + [f"{name}\n{f[i].strip()}" for i, name, *_ in o["fields"] if (f.get(i) or "").strip()]) + "\n"

    def ab_meeting(self):
        """What to talk about, from what is written down already: no AI."""
        o, plain = self.ab, lambda s_: s_.split("\n")[0].replace("**", "").replace("`", "")
        since = [e for e in o["log"] if e["kind"] != "meeting" and e["day"] >= o["met"]][::-1]
        part = lambda k: [plain(x) for n in o["notes"] if n["kind"] == k for x in n["items"]]  # noqa: E731
        due = [f"{s_['say']} (by {day_of(s_['by'])})" for s_ in o["steps"] if not s_["done"] and s_["by"] and s_["days"] < 90]
        unclear = [f"{m['text'][:120]} ({i.rsplit('/', 1)[-1]}, p. {self.rd_printed(m['page'], i)})" + (f": {m['note']}" if m["note"] else "") for i, ms in o["marks"].items() for m in ms if m["kind"] == "ask"]
        out = [f"Meeting {dt.date.today():%d.%m.%Y}" + (f" with {o['form']['supervisor']}" if o["form"].get("supervisor") else "") + (f", the last was on {day_of(o['met'])}" if o["met"] else "")]
        for head, items in (("Done since then", [f"{day_of(e['day'])}: {e['text']}" for e in since]), ("Questions", part("ask")), ("Unclear in what I read", unclear), ("Next", part("next") or due), ("Deadlines", due if part("next") else [])):
            if items:
                out += ["", head] + [f"- {x}" for x in items[:12]]
        return "\n".join(out)

    # --------------------------------------------------------------- paper --
    def ab_paper(self):
        o, p = self.ab, self.ab["paper"]
        if not p["path"]:
            self.ab_body.append(self.panel("", label("No LaTeX yet", "b"), label("A .tex with a \\documentclass in the folder (or in paper/) shows up here: its chapters, its length, what it still lacks.", "dim", wrap=True)))
        else:
            bar = hbox(8)
            bar.append(button("write", lambda: edit_file(p["path"]), os.path.relpath(p["path"], o["folder"]), "go"))
            b = button("build the PDF", lambda: self.ab_work("LaTeX is running…", "build", lambda r: (self.say("built"), self.ab_read_it(r["file"]))), "latexmk")
            b.set_sensitive(not self.ab_busy)
            bar.append(b)
            if p["pdf"]:
                bar.append(button("read the PDF", lambda: self.ab_read_it(p["pdf"])))
            bar.append(label(self.ab_busy or f"{os.path.relpath(p['path'], o['folder'])}, changed {dt.datetime.fromtimestamp(p['edited']):%d.%m.%Y %H:%M}", "acc" if self.ab_busy else "dim"))
            self.ab_body.append(bar)
            cols = Gtk.Box(spacing=12, homogeneous=not self.ab_slim, orientation=Gtk.Orientation.VERTICAL if self.ab_slim else Gtk.Orientation.HORIZONTAL)
            rows, most = [], max([c["chars"] for c in p["chapters"]] or [1]) or 1
            for n, c in enumerate(p["chapters"], 1):
                v = vbox(3)
                h = hbox(8)
                h.append(ell(label(f"{n}  {c['name']}"), 40))
                h.append(label(f"{c['chars']:,}", "mono", "dim"))
                v.append(h)
                v.append(Gtk.ProgressBar(fraction=c["chars"] / most))
                rows.append(v)
            rows.append(label(f"{p['chars']:,} characters, {p['words']:,} words, {p['cited']} of {p['sources']} sources cited. There is no limit by law: agree on a length with your supervisor.", "dim", wrap=True))
            cols.append(self.panel("chapters", *rows))
            cols.append(self.panel("ready to hand in?", *[verdict(c) for c in p["checks"]]))
            self.ab_body.append(cols)
            self.ab_body.append(self.ab_growth())
        if o["literature"]:
            n = sum(x["state"] == "read" for x in o["literature"])
            self.ab_body.append(self.panel(f"reading · {n} of {len(o['literature'])}", *[self.ab_read(x) for x in o["literature"]]))
        if o["guides"]:
            row = hbox(8)
            for g in o["guides"]:
                row.append(button(ell_name(g), lambda g=g: self.ab_read_it(g), os.path.basename(g)))
            self.ab_body.append(self.panel("your school's rules", row))

    def ab_growth(self):
        """How the paper grows, and what a length by the day you want to have it written would ask of a week."""
        o = self.ab
        days = sorted(o["written"].items())[-60:]
        kids = []
        if len(days) > 1:
            rows = [(f"{dt.date.fromisoformat(d):%d.%m.}", n, f"{day_of(d)}: {n:,} characters") for d, n in days]
            kids.append(chart(600, 150, lambda cr, w, h, hits: line(cr, w, h, hits, rows, fmt=lambda v: f"{v / 1000:g}k" if v >= 1000 else f"{v:g}")))
        else:
            kids.append(label("From today on the length is kept once a day: here you will see it grow.", "dim"))
        row = hbox(8)
        row.append(label("length you agreed on"))
        e = Gtk.Entry(text=str(o["target"] or ""), placeholder_text="characters, e.g. 50000", width_chars=20)
        e.connect("activate", lambda e: self.ab_do("target", chars="".join(c for c in e.get_text() if c.isdigit()) or 0))
        row.append(e)
        due = next((r for r in o["days"] if r["id"] == "aba-in"), None)
        if o["target"] and due and due["days"] > 28:
            left, weeks = max(o["target"] - o["paper"]["chars"], 0), (due["days"] - 21) / 7
            row.append(label(f"{left:,} to go: {round(left / weeks):,} a week from now, with the last three weeks free for corrections" if left else "you are there", "dim", wrap=True))
        kids.append(row)
        return self.panel("how it grows", *kids)

    def ab_read(self, x):
        r = hbox(8)
        dd = Gtk.DropDown.new_from_strings([n for _s, n in READ])
        dd.set_selected([s_ for s_, _n in READ].index(x["state"]))
        note = self.ab_keep(Gtk.Entry(text=x["note"], placeholder_text="what you take from it (Enter)", width_chars=20 if self.ab_slim else 34), "lit:" + x["id"])
        save = lambda *_: GLib.idle_add(lambda: (self.ab_do("reading", self.ab_did("lit:" + x["id"]), id=x["id"], state=READ[dd.get_selected()][0], note=note.get_text().strip()), False)[1])  # noqa: E731
        dd.connect("notify::selected", save)
        note.connect("activate", save)
        r.append(dd)
        nm = ell(label(x["name"], *(["dim"] if x["state"] == "read" else [])), 60)
        nm.set_tooltip_text(x["name"])
        r.append(nm)
        r.append(note)
        r.append(button("read", lambda: self.ab_read_it(x["path"])))
        return r

    # -------------------------------------------------------------- Claude --
    def ab_chat_page(self):
        box = vbox(8, visible=False, vexpand=True)
        top = hbox(8)
        self.ab_mode = Gtk.DropDown.new_from_strings([n for _i, n, _t in MODES])
        self.ab_mode.connect("notify::selected", lambda *_: self.ab_fresh())
        top.append(self.ab_mode)
        self.ab_what = label("", "dim", hexpand=True, wrap=True)
        top.append(self.ab_what)
        top.append(button("new conversation", self.ab_fresh, "the old one stays in ai-logs/"))
        box.append(top)
        self.ab_list = vbox(8)
        self.ab_talks = scrolled(self.ab_list)
        box.append(self.ab_talks)
        self.ab_start = button("start", lambda: self.ab_send(START[MODES[self.ab_mode.get_selected()][0]]), None, "go")
        self.ab_start.set_halign(Gtk.Align.START)
        box.append(self.ab_start)
        row = hbox(8)
        self.ab_entry = text_view()
        self.ab_entry.set_size_request(-1, 80)
        self.ab_entry.set_vexpand(False)
        self.ab_entry.set_hexpand(True)
        row.append(self.ab_entry)
        self.ab_go = button("send\nCtrl+⏎", self.ab_send, None, "go big")
        row.append(self.ab_go)
        box.append(row)
        self.ab_fresh()
        return box

    def ab_fresh(self):
        mode, _name, what = MODES[self.ab_mode.get_selected()]
        self.ab_chat = {"session": "", "file": "", "busy": False}  # a new one: an answer still on its way belongs to the old
        self.ab_what.set_text(what)
        self.ab_start.set_visible(mode in START)
        self.ab_go.set_sensitive(True)
        clear(self.ab_list)
        self.ab_bubble("ai", "I read your folder (not the interviews or what git ignores) and ask, explain and criticise. I do not write the paper: it has to be your work. "
                       "The conversation is kept in ai-logs/ and gets a line in your AI log.")

    def ab_bubble(self, who, text):
        b = vbox(0, css_classes=["bubble", who], halign=Gtk.Align.END if who == "me" else Gtk.Align.START)
        lb = label("", wrap=True)
        lb.set_selectable(True)
        lb.set_max_width_chars(90)
        (set_rich if who == "ai" else Gtk.Label.set_text)(lb, text)
        b.append(lb)
        self.ab_list.append(b)
        self.ab_down()
        return lb

    def ab_down(self):
        adj = self.ab_talks.get_vadjustment()
        GLib.timeout_add(60, lambda: (adj.set_value(adj.get_upper()), False)[1])

    def ab_send(self, text=None):
        c, msg = self.ab_chat, text or tv_text(self.ab_entry).strip()
        if not msg or c["busy"] or self.ab_tab != "claude":
            return
        if not text:
            self.ab_entry.get_buffer().set_text("")
        self.ab_start.set_visible(False)
        self.ab_bubble("me", msg)
        wait = self.ab_bubble("ai", "…")
        c["busy"] = True
        self.ab_go.set_sensitive(False)

        def end(r, err=""):
            c["busy"] = False
            if r:
                c.update(session=r["session"], file=r["file"])
            if c is not self.ab_chat:
                return
            self.ab_go.set_sensitive(True)
            set_rich(wait, r["reply"] if r else f"(no answer: {err})")
            self.ab_down()

        step_async(["aba"], {"do": "talk", "mode": MODES[self.ab_mode.get_selected()][0], "msg": msg, "session": c["session"], "file": c["file"]}, end, lambda e: end(None, e))


def ell_name(path):
    n = os.path.basename(path)[:-4].replace("_", " ")
    return n if len(n) < 34 else n[:32] + "…"
