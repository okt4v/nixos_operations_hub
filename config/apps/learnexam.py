"""Two long drills of the Practice page (a mixin of the learn window's Window): the mock Matura (written by Claude, timed, your work as
photos or typed, marked per task) and the mock interview (30 minutes with an interviewer who pushes back, then a debrief).
A running exam is kept in ~/.cache/learn/exam.json: its clock goes on while the window is closed."""

import json
import os
import subprocess
import time

from gi.repository import GLib, Gtk

from hubgtk import button, hbox, label, vbox
from learnkit import pill, rich, scrolled, set_rich, set_strings, picked, step_async, text_view, tile, tv_text

RUNNING = os.path.expanduser("~/.cache/learn/exam.json")
TALK = os.path.expanduser("~/.cache/learn/interview.json")  # a mock interview that was left: it goes on from there
INTERVIEW = 30  # minutes


class ExamPage:
    # --------------------------------------------------------- mock Matura --
    def exam_open(self):
        try:
            with open(RUNNING, encoding="utf-8") as f:
                e = json.load(f)
            if os.path.exists(e["file"]):
                return self.exam_show(e)
        except (OSError, ValueError, KeyError):
            pass
        live = self.pr_wait("…")
        self.pr_step(["examsubjects"], None, self.exam_choose, self.exam_open, live)

    def exam_keep(self, e):
        self.pr_exam = e
        if e is None:
            if os.path.exists(RUNNING):
                os.unlink(RUNNING)
            return
        os.makedirs(os.path.dirname(RUNNING), exist_ok=True)
        with open(RUNNING, "w", encoding="utf-8") as f:
            json.dump(e, f)

    def exam_choose(self, subjects):
        self.pr_clear()
        self.pr_clock.set_visible(False)
        b = vbox(12, vexpand=True, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        b.append(label("A full mock exam", "title", xalign=0.5))
        b.append(label("Claude writes it like the real one (a few minutes), you do it on paper or here, then it is marked per task. "
                       "A shorter one has fewer tasks.", "dim", xalign=0.5, wrap=True))
        row = hbox(8, halign=Gtk.Align.CENTER)
        sub = Gtk.DropDown.new_from_strings(["…"])
        set_strings(sub, list(subjects))
        mins = Gtk.DropDown.new_from_strings(["…"])

        def times(*_):
            full = subjects.get(picked(sub) or "", 180)
            set_strings(mins, [str(full), "120", "60"], [f"the full {full} min", "120 min", "60 min"])
            mins.set_selected(0)

        sub.connect("notify::selected", times)
        times()
        row.append(sub)
        row.append(mins)
        b.append(row)
        b.append(button("write the exam", lambda: self.exam_make(picked(sub), int(picked(mins))), None, "go big"))
        self.pr_room.append(b)
        self.pr_exam_pick = (sub, mins)

    def exam_make(self, subject, minutes):
        live = self.pr_wait(f"Claude is writing a {minutes}-minute exam in {subject} (a few minutes; you can do something else meanwhile)…")

        def done(e):
            self.exam_keep({**e, "start": None, "photos": []})  # also when you went elsewhere: it took minutes to write
            if live():
                self.exam_show(self.pr_exam)
            else:
                self.say(f"the mock exam in {subject} is ready: Practice › Mock Matura")

        step_async(["exammake"], {"subject": subject, "minutes": minutes}, done,
                   lambda m: self.exam_failed(m) if live() else self.say("the mock exam failed: " + m))

    def exam_failed(self, msg):
        self.say(msg)
        self.exam_open()

    def exam_show(self, e):
        self.pr_exam = e
        self.pr_clear(f"{e['subject']} · {e['minutes']} min")
        out = vbox(12)
        out.append(label(f"Mock exam: {e['subject']}", "title"))
        bar = hbox(8)
        bar.append(button("open the tasks (PDF)", lambda: subprocess.Popen(["xdg-open", e["tasks"]], start_new_session=True),
                          "without the solutions" if e.get("split") else "careful: the solutions are at the end", "go"))
        if not e["start"]:
            bar.append(button("start the clock", self.exam_start, f"{e['minutes']} minutes, notifications held", "go"))
            self.pr_clock.set_visible(False)
        bar.append(Gtk.Box(hexpand=True))
        bar.append(button("give it up", lambda: (self.exam_keep(None), self.exam_open()), "the PDF stays in the Library"))
        out.append(bar)
        if e["start"]:
            left = e["start"] + e["minutes"] * 60 - time.time()
            if left > 0:
                self.pr_start_clock(left, lambda: (self.say("time is up: hand in what you have"), self.pr_clock.set_text("0:00")))
            else:
                self.pr_clock.set_visible(True)
                self.pr_clock.set_text("0:00")
                out.append(label("The time is up: hand in what you have.", "warn"))
        photos = vbox(4)
        for p in e["photos"]:
            r = hbox(8)
            r.append(label(os.path.basename(p), hexpand=True))
            r.append(button("×", lambda p=p: (e["photos"].remove(p), self.exam_redraw()), "not this one"))
            photos.append(r)
        out.append(self.panel("your work, as photos or files", photos, button("add photos…", self.exam_photos, "every page you wrote on")))
        self.pr_exam_text = text_view()
        self.pr_exam_text.get_buffer().set_text(e.get("text", ""))
        self.pr_exam_text.set_size_request(-1, 220)
        out.append(self.panel("or typed here (essays, translations)", self.pr_exam_text))
        self.pr_room.append(scrolled(out))
        foot = hbox(8)
        foot.append(button("hand it in", self.exam_mark, "Claude marks it by the exam's own points", "go big"))
        self.pr_room.append(foot)
        self.pr_exam_text.get_buffer().connect("changed", lambda *_: self.exam_typed())

    def exam_typed(self):
        """What is typed is kept, a moment after the last key."""
        self.pr_exam["text"] = tv_text(self.pr_exam_text)
        self.pr_typed = token = object()
        GLib.timeout_add(1500, lambda: (self.pr_typed is token and self.pr_exam and self.exam_keep(self.pr_exam), False)[1])

    def exam_redraw(self):
        self.exam_keep(self.pr_exam)
        self.exam_show(self.pr_exam)

    def exam_start(self):
        self.pr_exam["start"] = time.time()
        subprocess.Popen(["focus", str(self.pr_exam["minutes"]), self.pr_exam["subject"]], start_new_session=True)
        self.exam_redraw()

    def exam_photos(self):
        dlg = Gtk.FileDialog(title="photos of your work")

        def done(d, res):
            try:
                fl = d.open_multiple_finish(res)
            except GLib.Error:
                return
            self.pr_exam["photos"] += [p for p in (fl.get_item(i).get_path() for i in range(fl.get_n_items())) if p not in self.pr_exam["photos"]]
            self.exam_redraw()

        dlg.open_multiple(self, None, done)

    def exam_mark(self):
        e = self.pr_exam
        e["text"] = tv_text(self.pr_exam_text)
        if not e["photos"] and len(e["text"].strip()) < 10:
            return self.say("photos of your work, or typed answers")
        self.exam_keep(e)
        live = self.pr_wait("Claude is marking the exam, task by task (a few minutes)…")
        self.pr_step(["exammark"], {"subject": e["subject"], "exam": e["file"], "files": e["photos"], "text": e["text"]},
                     lambda r: self.exam_result(e, r), lambda: self.exam_show(e), live)

    def exam_result(self, e, r):
        self.exam_keep(None)
        self.pr_clear()
        out = vbox(12)
        t = Gtk.Box(spacing=10, homogeneous=True)
        g = str(r.get("grade", "–"))
        t.append(tile("Note", g, e["subject"], "up" if g[:1] in "12" else "warn" if g[:1] in "34" else "down"))
        t.append(tile("points", f"{r['score']}%", "of everything"))
        out.append(t)
        out.append(self.panel("what to work on", rich(r.get("feedback", ""), "reply")))
        rows = vbox(8)
        for tk in r.get("tasks") or []:
            row = hbox(10)
            row.append(pill(str(tk.get("task", "?"))))
            row.append(label(str(tk.get("points", "")), "b"))
            row.append(rich(tk.get("comment", ""), hexpand=True))
            rows.append(row)
        out.append(self.panel("task by task", rows))
        self.pr_room.append(scrolled(out))
        bar = hbox(8)
        bar.append(button("the solutions (PDF)", lambda: subprocess.Popen(["xdg-open", e["pdf"]], start_new_session=True), None, "go big"))
        if r.get("cards"):
            bar.append(self.keep_button(r["cards"], e["subject"], "probematura", "Probematura", f"keep {len(r['cards'])} card{'s' if len(r['cards']) != 1 else ''} for the mistakes"))
        self.pr_room.append(bar)
        self.worked("practice")

    # ------------------------------------------------------ mock interview --
    def iv_open(self):
        self.pr_clear()
        self.pr_clock.set_visible(False)
        b = vbox(12, vexpand=True, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        b.append(label(f"{INTERVIEW} minutes with an interviewer", "title", xalign=0.5))
        b.append(label("Probability, games, estimates and quick sums at your level, one after the other. Think aloud in writing: say your assumptions, "
                       "check your answer. They push back like in a real one. Afterwards you get a written debrief.", "dim", xalign=0.5, wrap=True))
        old = self.iv_kept()
        if old:
            mins = max(1, round(INTERVIEW - old["used"] / 60))
            b.append(button(f"go on where you left it  ⏎  ({mins} min left)", lambda: self.iv_start(old), None, "go big"))
            b.append(button("a new interview", self.iv_start))
            self.pr_enter = lambda: self.iv_start(old)
        else:
            b.append(button("join the call  ⏎", self.iv_start, None, "go big"))
            self.pr_enter = self.iv_start
        self.pr_room.append(b)
        self.set_focus(None)

    def iv_kept(self):
        try:
            with open(TALK, encoding="utf-8") as f:
                d = json.load(f)
            if d["log"] and time.time() - d["t"] < 14 * 86400 and d["used"] < INTERVIEW * 60:
                return d
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def iv_used(self):
        return round(self.iv_before + time.time() - self.pr_t0)

    def iv_keep(self, gone=False):
        """After every turn: the talk so far, its session and the minutes used."""
        if gone or not self.iv_log:
            if os.path.exists(TALK):
                os.unlink(TALK)
            return
        os.makedirs(os.path.dirname(TALK), exist_ok=True)
        with open(TALK + ".new", "w", encoding="utf-8") as f:
            json.dump({"log": self.iv_log, "sid": self.iv_sid, "used": self.iv_used(), "t": time.time()}, f, ensure_ascii=False)
        os.replace(TALK + ".new", TALK)

    iv_log, iv_before = [], 0

    def iv_start(self, old=None):
        self.pr_clear()
        self.iv_log, self.iv_sid, self.iv_busy, self.iv_over = [], "", False, False
        self.iv_before = old["used"] if old else 0
        self.iv_list = vbox(8)
        self.iv_scroll = scrolled(self.iv_list)
        self.pr_room.append(self.iv_scroll)
        row = hbox(8)
        self.iv_entry = text_view()
        self.iv_entry.set_size_request(-1, 90)
        self.iv_entry.set_vexpand(False)
        self.iv_entry.set_hexpand(True)
        row.append(self.iv_entry)
        side = vbox(6)
        self.iv_send_btn = button("answer\nCtrl+⏎", self.iv_send, None, "go big")
        side.append(self.iv_send_btn)
        side.append(button("end it", self.iv_end, "stop here and get the debrief"))
        row.append(side)
        self.pr_room.append(row)
        self.pr_enter = self.iv_send
        self.pr_start_clock(INTERVIEW * 60 - self.iv_before, self.iv_time)
        if not old:
            self.iv_keep(True)
            return self.iv_turn("")
        self.iv_log, self.iv_sid = [list(x) for x in old["log"]], old["sid"]
        if self.iv_log[-1][0] == "me":  # sent, but the answer never came: it goes again
            self.iv_entry.get_buffer().set_text(self.iv_log.pop()[1])
        for who, text in self.iv_log:
            self.iv_bubble(who, text)
        self.iv_entry.grab_focus()

    def iv_bubble(self, who, text):
        b = vbox(0)
        b.add_css_class("bubble")
        b.add_css_class(who)
        lb = rich(text)
        lb.set_max_width_chars(80)
        b.append(lb)
        b.set_halign(Gtk.Align.END if who == "me" else Gtk.Align.START)
        self.iv_list.append(b)
        adj = self.iv_scroll.get_vadjustment()
        GLib.timeout_add(80, lambda: (adj.set_value(adj.get_upper()), False)[1])
        return lb

    def iv_send(self):
        msg = tv_text(self.iv_entry).strip()
        if msg and not self.iv_busy:
            self.iv_entry.get_buffer().set_text("")
            self.iv_bubble("me", msg)
            self.iv_log.append(["me", msg])
            self.iv_turn(msg)

    def iv_turn(self, msg):
        self.iv_busy = True
        self.iv_send_btn.set_sensitive(False)
        wait, live = self.iv_bubble("ai", "…"), self.pr_live()
        left = max(0, round(INTERVIEW - self.iv_used() / 60))
        self.iv_keep()

        def free():
            self.iv_busy = False
            self.iv_send_btn.set_sensitive(True)
            self.iv_entry.grab_focus()

        def done(r):
            if live():
                self.iv_sid = r["session"]
                self.iv_log.append(["ai", r["reply"]])
                set_rich(wait, r["reply"])
                self.iv_keep()
                free()
                adj = self.iv_scroll.get_vadjustment()
                GLib.timeout_add(80, lambda: (adj.set_value(adj.get_upper()), False)[1])

        def fail(m):
            if live():
                wait.set_text(f"(the line dropped: {m}) Send your answer again.")
                if self.iv_log and self.iv_log[-1][0] == "me":
                    self.iv_entry.get_buffer().set_text(self.iv_log.pop()[1])
                free()
                if not self.iv_log:
                    self.pr_enter = self.iv_start

        step_async(["interview"], {"msg": msg, "session": self.iv_sid, "left": left}, done, fail)

    def iv_time(self):
        self.pr_clock.set_text("0:00")
        self.say("the time is up: finish your sentence, then end it for the debrief")

    def iv_end(self):
        if sum(who == "me" for who, _t in self.iv_log) < 1:
            return self.practice_home()
        secs = min(self.iv_used(), 2 * INTERVIEW * 60)
        self.iv_debrief(secs)

    def iv_debrief(self, secs):
        live = self.pr_wait("The interviewer is writing the debrief…")
        self.pr_step(["interviewdone"], {"log": self.iv_log, "secs": secs}, self.iv_result, lambda: self.iv_debrief(secs), live)

    def iv_result(self, r):
        self.iv_keep(True)
        self.pr_clear()
        sc = r["score"]
        out = vbox(12)
        out.append(self.panel("", self.score_box(sc, r.get("verdict", ""), "up" if sc >= 75 else "warn" if sc >= 50 else "down")))
        rows = vbox(10)
        for q in r.get("questions") or []:
            row = hbox(10)
            p = pill(f"{q.get('score')}%", "up" if (q.get("score") or 0) >= 80 else "warn" if (q.get("score") or 0) >= 50 else "down")
            row.append(p)
            v = vbox(1, hexpand=True)
            v.append(rich(q.get("q", ""), "b"))
            v.append(rich(q.get("comment", "")))
            v.append(rich(f"Answer: {q.get('answer', '')}", "up"))
            row.append(v)
            rows.append(row)
        out.append(self.panel("your answers", rows))
        two = Gtk.Box(spacing=14, homogeneous=True)
        two.append(self.panel("how you think", rich(r.get("thinking", ""), "reply")))
        two.append(self.panel("how you talk", rich(r.get("talking", ""), "reply")))
        out.append(two)
        out.append(self.panel("practise", rich("\n".join("- " + x for x in r.get("do") or []), "reply")))
        self.pr_room.append(scrolled(out))
        bar = hbox(8)
        bar.append(button("what you need most", lambda: self.practice("mix"), "a question of your weakest kind", "go big"))
        bar.append(button("another interview", self.iv_open))
        self.pr_room.append(bar)
        self.set_focus(None)
        self.worked("practice")
