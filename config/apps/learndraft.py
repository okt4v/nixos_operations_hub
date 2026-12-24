"""Cards that Claude drafted, to look at before they are kept (a mixin of the learn window's Window): from pages of a school book, from
a file, from the curriculum. Drafts wait in ~/.cache/learn/drafts.json until you decide, also when the window is closed."""

import json
import os
import re

from gi.repository import Gtk

from hubgtk import button, clear, hbox, label, vbox
from learnkit import json_async, learn_async, pill, rich, scrolled, set_rich, set_strings, pick, picked, step_async, topic_dropdown

DRAFTS = os.path.expanduser("~/.cache/learn/drafts.json")
FORM = re.compile(r"^(.+?) (::[:?=]?) (.+)$", re.S)
KIND = {"::": "", ":::": "both ways", "::?": "explain", "::=": "typed"}


def shown_gaps(line):
    """A cloze line with its gaps in bold brackets, found the way the engine finds them (L.gaps: braces inside a gap,
    LaTeX's {{ in a formula is no gap)."""
    try:
        from learn import gaps  # config/learn is on the path (learnkit); only the text is used
    except ImportError:
        return re.sub(r"\{\{(.+?)\}\}", r"**[\1]**", line)
    for a, b, body in reversed(gaps(line)):
        line = line[:a] + f"**[{body}]**" + line[b:]
    return line


class DraftPage:
    dr_busy = 0  # drafts on their way
    def page_draft(self):
        outer = vbox(10)
        bar = hbox(8)
        bar.append(button("‹ cards", lambda: self.go("cards"), "back to the cards (Esc); the drafts wait"))
        self.dr_info = label("", "dim", hexpand=True)
        bar.append(self.dr_info)
        outer.append(bar)
        self.dr_body = vbox(12)
        outer.append(scrolled(self.dr_body))
        self.dr_rows = {}
        return outer

    def drafts(self):
        try:
            with open(DRAFTS, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    def save_drafts(self, ds):
        os.makedirs(os.path.dirname(DRAFTS), exist_ok=True)
        with open(DRAFTS + ".new", "w", encoding="utf-8") as f:
            json.dump(ds, f, ensure_ascii=False)
        os.replace(DRAFTS + ".new", DRAFTS)

    def draft(self, args, msg, stdin=None):
        """Run a `learn … --draft` in the background; its cards wait on the draft page, which opens if you stayed on the page."""
        self.say(msg)
        page = self.stack.get_visible_child_name()
        self.dr_busy += 1

        def done(ok, out, err):
            self.dr_busy -= 1
            try:
                d = json.loads(out) if ok else None
            except ValueError:
                d = None
            if not d or not d.get("cards"):
                return self.say("no cards: " + (err or out).strip().replace("learn: ", "")[:250])
            self.save_drafts(self.drafts() + [d])
            if self.stack.get_visible_child_name() == page:
                self.say(f"{len(d['cards'])} cards drafted: keep the good ones")
                self.go("draft")
            else:
                self.say(f"{len(d['cards'])} drafted cards are waiting: Cards › drafts")
                self.draft_button()

        learn_async([*args, "--draft"], done, stdin)

    def draft_button(self):
        n = sum(len(d["cards"]) for d in self.drafts())
        self.cb_drafts.set_label(f"drafts · {n}")
        self.cb_drafts.set_visible(n > 0)

    def load_draft(self):
        """The drafts with what you have already (`learn json drafts` says it per card); an older learn: as they are."""
        def got(marked):
            ds = self.drafts()
            if isinstance(marked, list) and len(marked) == len(ds):
                for d, m in zip(ds, marked):
                    d["have"] = [bool(isinstance(c, dict) and c.get("have")) for c in m.get("cards", [])]
            self.with_topics(lambda: self.fill_draft(ds), False)

        json_async(["drafts"], got)

    def fill_draft(self, ds):
        if self.stack.get_visible_child_name() != "draft":
            return
        clear(self.dr_body)
        self.dr_info.set_text(f"{sum(len(d['cards']) for d in ds)} cards to look at: untick what you don't want, ✎ changes one" if ds else "nothing is waiting")
        for i, d in enumerate(ds):
            self.dr_body.append(self.draft_panel(i, d))
        if not ds:
            self.dr_body.append(label("Get some from Books (Claude's panel › ⋯ › cards), a topic's ⋯ menu, or starter cards.", "dim"))

    def draft_panel(self, i, d):
        head = hbox(8)
        head.append(label(d["heading"], "b", hexpand=True, wrap=True))
        sub = Gtk.DropDown.new_from_strings(["…"])
        top = topic_dropdown()
        top.set_hexpand(False)
        top.set_size_request(280, -1)

        def topics(*_):
            """The subject's topics, and the one Claude named if it is new."""
            rows = self.topics.get(picked(sub) or "", [])
            new = [d["topic"]] if picked(sub) == d["subject"] and d["topic"] and d["topic"] not in [r["slug"] for r in rows] else []
            set_strings(top, new + [r["slug"] for r in rows], [f"new: {x.replace('-', ' ')}" for x in new] + [r["name"] for r in rows])
            if picked(sub) == d["subject"]:
                pick(top, d["topic"])

        set_strings(sub, list(dict.fromkeys([d["subject"], *self.topics])))
        pick(sub, d["subject"])
        topics()
        sub.connect("notify::selected", topics)
        head.append(sub)
        head.append(top)
        rows, box = [], vbox(6)
        have = d.get("have") or []
        for j, line in enumerate(d["cards"]):
            rows.append(self.draft_row(box, line, j < len(have) and have[j], lambda r, i=i: self.draft_edited(i, d, rows)))
        bar = hbox(8)
        keep = button("", lambda: go(), "write them into the topic", "go big")

        def count(*_):
            n = sum(r["on"].get_active() for r in rows)
            keep.set_label(f"keep {n} card{'s' if n != 1 else ''}")
            keep.set_sensitive(n > 0)

        def drop():
            ds = self.drafts()
            if i < len(ds) and ds[i]["heading"] == d["heading"]:
                del ds[i]
                self.save_drafts(ds)
            self.load_draft()
            self.draft_button()

        def go():
            s_, t_ = picked(sub), picked(top)
            if not s_ or not t_:
                return self.say("which topic?")
            for r in rows:  # one still open for a change: as it is written now, not as it was
                r["commit"]()
            keep.set_sensitive(False)
            step_async(["keep"], {"cards": [r["line"] for r in rows if r["on"].get_active()], "subject": s_, "topic": t_, "heading": d["heading"]},
                       lambda r: (self.say(f"{r['n']} cards kept: they come up in Review" + (f"; {r['skipped']} you had already" if r.get("skipped") else "")),
                                  drop(), self.load_today()), lambda m: (self.say(m), count()))

        for r in rows:
            r["on"].connect("toggled", count)
        bar.append(keep)
        bar.append(button("all", lambda: [r["on"].set_active(True) for r in rows], "tick every card"))
        bar.append(button("none", lambda: [r["on"].set_active(False) for r in rows], "untick every card"))
        bar.append(Gtk.Box(hexpand=True))
        bar.append(button("throw them away", drop, "keep none of these"))
        count()
        self.dr_rows[i] = {"rows": rows, "keep": keep, "subject": sub, "topic": top}
        return self.panel("", head, box, bar)

    def draft_edited(self, i, d, rows):
        """A changed card is kept in the drafts file at once: leaving the page does not lose it."""
        ds = self.drafts()
        if i < len(ds) and ds[i]["heading"] == d["heading"] and len(ds[i]["cards"]) == len(rows):
            ds[i]["cards"] = d["cards"] = [r["line"] for r in rows]
            self.save_drafts(ds)

    def draft_row(self, box, line, have=False, changed=None):
        r = {"line": line}
        row = hbox(10)
        row.add_css_class("planrow")
        r["on"] = Gtk.CheckButton(active=True, valign=Gtk.Align.CENTER)
        row.append(r["on"])
        v = vbox(2, hexpand=True)
        front, back = rich("", "b"), rich("", "up")
        entry = Gtk.Entry(visible=False, tooltip_text="front :: back (::: both ways, ::= typed, ::? explain), or a sentence with a {{gap}}; Enter")
        for w in (front, back, entry):
            v.append(w)
        row.append(v)
        kind = pill("")
        row.append(kind)

        def show():
            m = FORM.match(r["line"])
            set_rich(front, m.group(1) if m else shown_gaps(r["line"]))
            set_rich(back, m.group(3) if m else "")
            back.set_visible(bool(m))
            k = KIND.get(m.group(2), "") if m else "gap"
            if r.get("have"):
                k = "you have it"
            kind.set_text(k)
            kind.set_visible(bool(k))

        def commit(*_):
            text = " ".join(entry.get_text().split())
            if entry.get_visible() and text and text != r["line"]:
                r["line"] = text
                r["have"] = False  # another card now: keeping it says whether you have it
                if changed:
                    changed(r)

        def edit(*_):
            on = not entry.get_visible()
            if on:
                entry.set_text(r["line"])
            else:
                commit()
            entry.set_visible(on)
            front.set_visible(not on)
            show()
            back.set_visible(back.get_visible() and not on)
            if on:
                entry.grab_focus()

        entry.connect("activate", edit)
        row.append(button("✎", edit, "change it (Enter saves)"))
        left = Gtk.EventControllerFocus()  # leaving the field keeps what is in it, as Enter does
        left.connect("leave", commit)
        entry.add_controller(left)
        r["entry"], r["edit"], r["commit"], r["have"] = entry, edit, commit, have
        show()
        if have:
            r["on"].set_active(False)
        box.append(row)
        return r
