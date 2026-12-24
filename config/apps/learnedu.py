"""eduvidual in the learn window (a mixin of its Window, its methods start with ed_): signing in, and the courses page: each course's
material, with every file to open, to make cards from, to ask the tutor about. The data is `learn json courses`; `learn edu sync`
fetches it (config/learn/edu.py)."""

import json
import os
import subprocess
import time
import unicodedata

from gi.repository import GLib, Gtk, Pango

from hubgtk import button, clear, hbox, label, padded, vbox
from learnhomework import open_url
from learnkit import ell, json_async, learn_async, pick, picked, pill, scrolled, set_strings, step_async

GLYPH = {"resource": "▤", "folder": "▣", "url": "↗", "page": "¶", "book": "▥", "assign": "✎", "quiz": "?", "forum": "☰", "h5pactivity": "▶", "hvp": "▶"}
CRED = os.path.expanduser("~/.config/learn/edu.age")
ASKABLE = ("pdf", "doc", "ppt", "docx", "pptx", "odt", "odp", "html", "htm", "png", "jpg", "jpeg", "webp", "gif", "txt", "md", "csv", "py", "tex")


def failed(out, err):
    return (err or out).strip().replace("learn: ", "")[:300] or "no answer"


def size(n):
    return "" if not n else f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, round(n / 1e3))} kB"


class EduPage:
    ed = None
    ed_busy = False
    ed_last = 0  # when the window last asked
    ed_cid = None  # the course shown
    ed_wait = 0  # until when a sign-in in the browser is waited for
    ed_subs = ()  # your subjects (learn json topics): read with the courses, not each time a course is shown

    # ------------------------------------------------------------- sync --
    def ed_renew(self, s_, then, now=False):
        """Fetch again when it is older than half an hour (or at once), then show it."""
        if self.ed_busy or not s_.get("on") or (not now and (s_.get("again") or time.time() - max(s_["at"] or 0, s_["tried"] or 0, self.ed_last) < 1800)):
            return
        self.ed_busy, self.ed_last = True, time.time()

        def done(ok, out, err):
            self.ed_busy = False
            if now:
                self.say(" · ".join(out.strip().splitlines()[:2]) or "up to date" if ok else failed(out, err))
            then()

        learn_async(["edu", "sync"] + ([] if now else ["--older=30"]), done)

    # ---------------------------------------------------------- sign in --
    def ed_connect(self, why=""):
        """The form: in the browser (Bildungsportal and everything else), or with user name and password."""
        msg = label(why, "warn", wrap=True)
        msg.set_visible(bool(why))
        paste = Gtk.Entry(placeholder_text="moodlemobile://token=…", hexpand=True)
        user = Gtk.Entry(placeholder_text="user name or email", hexpand=True)
        pw = Gtk.PasswordEntry(placeholder_text="password", show_peek_icon=True, hexpand=True)
        hand = vbox(6, visible=False)

        def say(text):
            msg.set_text(text)
            msg.set_visible(bool(text))

        def signed_in():
            self.ed_wait = 0
            self.say("signed in to eduvidual")
            self.ed_reload()

        def done(ok, out, err):
            go.set_sensitive(True)
            if not ok:
                return say(failed(out, err))
            pw.set_text("")
            paste.set_text("")
            signed_in()

        def browser():
            def opened(ok, out, err):
                if not ok:
                    return say(failed(out, err))
                open_url(out.strip())
                say("Sign in in the browser. When it asks, let it open the link with learn.")
                hand.set_visible(True)
                before = os.path.getmtime(CRED) if os.path.exists(CRED) else 0
                running, self.ed_wait = self.ed_wait > time.time(), time.time() + 1800

                def look():
                    if os.path.exists(CRED) and os.path.getmtime(CRED) != before:
                        signed_in()
                    return self.ed_wait > time.time()

                if not running:
                    GLib.timeout_add_seconds(2, look)

            learn_async(["edu", "browser"], opened)

        def by_link(*_):
            if paste.get_text().strip():
                say("signing in…")
                learn_async(["edu", "link"], done, stdin=paste.get_text())

        def by_password(*_):
            if not user.get_text().strip() or not pw.get_text():
                return say("your user name and password")
            say("signing in, and reading your courses…")
            go.set_sensitive(False)
            learn_async(["edu", "login", "--json"], done, stdin=json.dumps({"user": user.get_text(), "password": pw.get_text()}))

        paste.connect("activate", by_link)
        user.connect("activate", lambda *_: pw.grab_focus())
        pw.connect("activate", by_password)
        go = button("sign in", by_password)
        row, prow = hbox(6), hbox(6)
        for w in (user, pw, go):
            row.append(w)
        prow.append(paste)
        prow.append(button("use it", by_link))
        hand.append(label("Nothing happened after signing in? Copy the address that begins with moodlemobile:// (on the page: right click on the link that opens the app) and paste it here:", "dim", wrap=True))
        hand.append(prow)
        first = button("sign in in the browser", browser, "Bildungsportal, or however you sign in on the website", "go")
        first.set_halign(Gtk.Align.START)
        return self.panel("", label("Your courses and assignments from eduvidual", "title"), label(
            "Assignments go into Homework and each day's plan; every file of your courses can be opened here, turned into cards, or asked about. "
            "learn only reads: you hand things in on the website. Only a token is kept, encrypted, never your password.", "dim", wrap=True),
            first, hand, label("or, if you have a password on eduvidual itself:", "dim"), row, msg)

    def ed_reload(self):
        """The page that is open, again: after signing in or out."""
        self.show_page(self.stack.get_visible_child_name())

    # ------------------------------------------------------ the courses --
    def page_courses(self):
        self.ed_stack = Gtk.Stack()
        self.ed_form = vbox(10)
        self.ed_stack.add_named(scrolled(self.ed_form), "form")
        box = hbox(14)
        left = vbox(8)
        left.set_size_request(290, -1)
        self.ed_search = Gtk.SearchEntry(placeholder_text="search in every course")
        self.ed_search.connect("search-changed", lambda *_: self.ed and self.ed_fill_right())
        left.append(self.ed_search)
        self.ed_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.ed_list.connect("row-selected", lambda _lb, row: row and self.ed_pick(row.cid))
        left.append(scrolled(self.ed_list))
        self.ed_old = Gtk.ToggleButton(label="older courses")
        self.ed_old.connect("toggled", lambda *_: self.ed and self.ed_fill_left())
        left.append(self.ed_old)
        self.ed_info = label("", "dim", wrap=True)
        left.append(self.ed_info)
        foot = hbox(6)
        foot.append(button("↻", lambda: (self.say("reading every course…"), self.ed_renew(self.ed["edu"], self.load_courses, True)), "fetch everything now"))
        foot.append(button("sign out", lambda: learn_async(["edu", "logout"], lambda *_: self.ed_reload()), "forget the token and everything fetched"))
        left.append(foot)
        box.append(left)
        right = vbox(8, hexpand=True)
        self.ed_head = hbox(8)
        right.append(self.ed_head)
        self.ed_body = vbox(10)
        self.ed_scroll = scrolled(self.ed_body)
        right.append(self.ed_scroll)
        box.append(right)
        self.ed_banner = vbox(0, visible=False)  # signing in again, above what was fetched before
        page = vbox(10)
        page.append(self.ed_banner)
        box.set_vexpand(True)
        page.append(box)
        self.ed_stack.add_named(page, "courses")
        return self.ed_stack

    def load_courses(self):
        def done(d):
            if not d:
                return self.say("learn did not answer (learn json courses)")
            same, self.ed = d == self.ed, d
            e = d["edu"]
            signin = not e["on"] or e["again"]
            if signin and not d["courses"]:  # nothing fetched before: only the form
                if not same or not self.ed_form.get_first_child():
                    clear(self.ed_form)
                    self.ed_form.append(self.ed_connect(e.get("error") or ""))
                return self.ed_stack.set_visible_child_name("form")
            if signin != self.ed_banner.get_visible() or (signin and not same):
                clear(self.ed_banner)
                if signin:  # what was fetched stays readable; files fetched before open without signing in
                    self.ed_banner.append(self.ed_connect(e.get("error") or "Signed out: this is what was fetched before. Sign in again for what is new."))
                self.ed_banner.set_visible(signin)
            self.ed_stack.set_visible_child_name("courses")
            if not same:
                self.ed_fill_left()
            self.ed_renew(e, self.load_courses)

        json_async(["courses"], done)
        json_async(["topics"], self.ed_topics)

    def ed_topics(self, d):
        if d is not None and tuple(d) != self.ed_subs:
            self.ed_subs = tuple(d)
            if self.ed and self.ed_cid is not None and self.ed_stack.get_visible_child_name() == "courses":
                self.ed_fill_right()  # the course's subject dropdown, now with all of them

    def ed_fill_left(self):
        e, cs = self.ed["edu"], self.ed["courses"]
        shown = [c for c in cs if c["live"] or self.ed_old.get_active()]
        self.ed_old.set_visible(any(not c["live"] for c in cs))
        clear(self.ed_list)
        chosen = None
        for c in shown:
            row = Gtk.ListBoxRow()
            row.cid = c["id"]
            r, v = hbox(8), vbox(0, hexpand=True)
            name = ell(label(c["name"], *([] if c["live"] else ["dim"])), 26)
            name.set_tooltip_text(c["name"])
            v.append(name)
            v.append(label(c["subject"] or "no subject", "dim"))
            r.append(v)
            if c["new"]:
                r.append(pill(f"{c['new']} new", "acc"))
            row.set_child(padded(r, 6))
            self.ed_list.append(row)
            if c["id"] == self.ed_cid:
                chosen = row
        t = e.get("at") or 0  # signed out: only "on"
        at = time.strftime("%H:%M" if time.time() - t < 43200 else "%d.%m. %H:%M", time.localtime(t)) if t else ""
        self.ed_info.set_text(e.get("error") or (f"{e.get('user', '')} · from {at}" if at else "reading your courses…" if e.get("on") else "signed out") + (f"\nnot shown: {', '.join(e['missing'])}" if e.get("missing") else ""))
        if chosen or shown:
            self.ed_list.select_row(chosen or self.ed_list.get_row_at_index(0))
        else:
            clear(self.ed_head)
            clear(self.ed_body)
            self.ed_body.append(label("No courses" if at else "One moment…", "dim"))

    def ed_pick(self, cid):
        if cid != self.ed_cid:
            self.ed_scroll.get_vadjustment().set_value(0)
            self.ed_search.set_text("")
        self.ed_cid = cid
        c = self.ed_course()
        self.ed_fill_right()
        if c and not c["read"]:  # an older one: read when it is opened
            learn_async(["edu", "course", str(cid)], lambda ok, out, err: self.load_courses() if ok else self.say(failed(out, err)))

    def ed_course(self):
        return next((c for c in self.ed["courses"] if c["id"] == self.ed_cid), None)

    def ed_fill_right(self):
        clear(self.ed_head)
        clear(self.ed_body)
        one = lambda s_: unicodedata.normalize("NFC", s_).lower()  # noqa: E731  # teachers' files often have ü as u and two dots
        words = one(self.ed_search.get_text()).split()
        if words:
            hits = [(c, s, m) for c in self.ed["courses"] for s in c["sections"] for m in s["mods"]
                    if (text := one(f"{c['name']} {s['name']} {m['name']} {m['text']} {' '.join(f['name'] for f in m['files'])}")) and all(w in text for w in words)]
            self.ed_head.append(label(f"{len(hits)} found", "title"))
            for c, s, m in hits[:60]:
                self.ed_body.append(self.panel(f"{c['name']} › {s['name']}", self.ed_mod(m, c["subject"])))
            if not hits or len(hits) > 60:
                self.ed_body.append(label("Names, texts and file names are searched, in the courses that were read (an older one is read when you open it)." if not hits else "The first 60: another word finds fewer.", "dim", wrap=True))
            return
        c = self.ed_course()
        if not c:
            return
        self.ed_head.append(ell(label(c["name"], "title"), 60))
        sub = Gtk.DropDown.new_from_strings(["…"])
        mine = [s_ for s_ in self.ed_subs if s_ not in ("quant",)]
        items = ["", *dict.fromkeys([*mine, *([c["subject"]] if c["subject"] else [])])]
        set_strings(sub, items, ["no subject", *items[1:]])
        pick(sub, c["subject"])
        sub.set_tooltip_text("which of your subjects this course is: for homework, cards and the tutor")
        sub.connect("notify::selected", lambda *_: step_async(["untisname"], {"name": f"edu:{c['id']}", "subject": picked(sub)}, lambda _r: self.load_courses(), self.say))
        self.ed_head.append(sub)
        self.ed_head.append(button("website", lambda: open_url(c["url"]), "this course in the browser"))
        if not c["read"]:
            return self.ed_body.append(label("reading the course…", "dim"))
        for s in c["sections"]:
            kids = [self.ed_text(s["text"])] if s["text"] else []
            kids += [self.ed_mod(m, c["subject"]) for m in s["mods"]]
            self.ed_body.append(self.panel(s["name"], *kids))
        if not c["sections"]:
            self.ed_body.append(label("There is nothing in this course yet.", "dim"))

    def ed_text(self, text):
        """A teacher's text: a long one begins, and opens in place."""
        rows = text.split("\n")
        start = "\n".join(rows[:7])
        start = start if len(start) < 500 else start[:440].rsplit(" ", 1)[0]
        lb = label(text if len(start) > len(text) - 80 else start.rstrip() + " …", "dim", wrap=True)
        lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        if len(start) > len(text) - 80:
            return lb
        v = vbox(4, hexpand=True)
        v.append(lb)

        def flip():
            whole = b.get_label() == "less"
            lb.set_text(start.rstrip() + " …" if whole else text)
            lb.set_selectable(not whole)
            b.set_label("all of it" if whole else "less")

        b = button("all of it", flip, None, "chip")
        b.set_halign(Gtk.Align.START)
        v.append(b)
        return v

    def ed_mod(self, m, subject):
        """One thing of a course: its name and text, its files."""
        if m["kind"] == "label":
            return self.ed_text(m["text"])
        one = m["files"][0] if len(m["files"]) == 1 else None
        v = vbox(2)
        top = hbox(8)
        top.append(label(GLYPH.get(m["kind"], "•"), "glyph"))
        if one:
            top.append(self.ed_file(one, subject, m["name"]))
        else:
            name = ell(label(m["name"]), 70)
            name.set_tooltip_text(m["name"])
            top.append(name)
            url = m["link"] or m["url"]
            if url:
                top.append(button("open", lambda: open_url(url), m["link"] or "on eduvidual, in the browser"))
        if m["new"]:
            top.prepend(pill("new", "acc"))
        v.append(top)
        for part in [self.ed_text(m["text"])] * bool(m["text"]) + [self.ed_file(f, subject) for f in (m["files"] if not one else [])]:
            part.set_margin_start(24)
            v.append(part)
        return v

    # ------------------------------------------------------------ files --
    def ed_file(self, f, subject, name=""):
        r = hbox(6, hexpand=True)
        ext = f["name"].lower().rsplit(".", 1)[-1] if "." in f["name"] else ""
        lb = ell(label(name or f["name"]), 60)
        lb.set_tooltip_text(f["name"])
        r.append(lb)
        r.append(label("  ".join(x for x in (ext if ext not in ("html", "htm") else "page", size(f["size"])) if x), "dim"))
        r.append(button("open", lambda: self.ed_get(f, "get", lambda p: subprocess.Popen(["xdg-open", p], start_new_session=True)), "open it here"))
        if ext in ASKABLE:
            r.append(button("cards", lambda: self.ed_cards(f, subject), "Claude drafts cards from it, you keep the good ones"))
            r.append(button("ask", lambda: self.ed_ask(f, subject, name or f["name"]), "talk about it with the tutor, who has read it"))
        return r

    def ed_get(self, f, how, then):
        self.say(f"fetching {f['name']}…")

        def done(ok, out, err):
            if not ok:
                return self.say(failed(out, err))
            self.say("")
            then(out.strip())

        learn_async(["edu", how, f["url"]], done)

    def ed_cards(self, f, subject):
        if not subject:
            return self.say("first say which subject the course is (eduvidual, at the top of the course)")
        self.ed_get(f, "text", lambda p: self.draft(["cards", p, subject], f"Claude is making cards from {f['name']}…"))

    def ed_mine(self, subject):
        if subject in self.ed_subs:
            return True
        self.say(f"{subject} is not one of your subjects this year")

    def ed_ask(self, f, subject, name):
        if not subject:
            return self.say("first say which subject the course is (eduvidual, at the top of the course)")

        def go(path):
            if not self.ed_mine(subject):
                return
            self.goto_tutor(subject)
            self.new_chat()
            self.chat_with(path, name)

        self.ed_get(f, "text", go)
