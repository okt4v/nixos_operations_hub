#!/usr/bin/env python3
"""learn-app: the study window (GTK 4), over the `learn` command (config/learn).

A sidebar of pages (Ctrl+1…0) in four groups.
Study
- Today: tiles (cards, today, streak, Matura, memory, level), the plan, tests, focus, weak spots, the week ahead.
- Planner: tests, the timetable, goals (learnplanner.py, learnuntis.py). Homework: WebUntis and eduvidual (learnhomework.py).
- Review: the card, how sure you are (j k l), the grade buttons with the pause each would give, u takes one back.
- Practice: interview questions, mental maths, market making, forms, translations, coding (learnpractice.py).
- Write: blurt, Feynman, essay (marked by Claude).
- Tutor: a chat (Socratic, explain, or quiz).
- Books: the school books (learnbooks.py). eduvidual: the courses (learnedu.py).
Matura
- ABA: the abschließende Arbeit (learnaba.py), with a reader for its papers (learnread.py) and its tables (learndata.py).
- Matura: which subjects to take, dates, marks (learnmatura.py).
Material
- Topics: mastery per subject and topic, the tools a click away.
- Cards: add, search, filter, suspend; image cards (boxes over a diagram) are a page behind it.
- Library: sheets, exams, essays, notes.
Progress
- Grades: school marks, averages, what the next one needs.
- Stats: charts, calibration, drills, the error log, achievements.

It only runs `learn ...` and shows what comes back (`learn json ...`); what needs a terminal (an editor, a
drill) opens in kitty. Only the ABA's reader and tables use their engines (pdfs.py, tables.py) themselves. Colours and fonts come from the palette (hubgtk). Escape closes (not while you write).
"""

import datetime
import json
import os
import random
import subprocess
import sys
import tempfile
import time
import warnings

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from hubgtk import Sidebar, button, clear, escape, fit, grounds, hbox, label, on_width, rounding, run_async, start_css, vbox  # noqa: E402
from learnbooks import BooksPage  # noqa: E402
from learncharts import P, chart, draw_bars, draw_ring, mix, rgb, text_at  # noqa: E402
from learnkit import (Tiles, LEARN, SPACE, complaint, edit_file, edit_term, edited, ell, fold, json_async, learn_async, in_space, menu_button, padded,  # noqa: E402
                      pick, picked, pill, rich, scrolled, section, set_rich, set_strings, space_flag, step_async, term, text_view, tile, topic_dropdown, tv_text, typed)
from learnaba import AbaPage  # noqa: E402
from learndraft import DraftPage  # noqa: E402
from learnedu import EduPage  # noqa: E402
from learnexam import ExamPage  # noqa: E402
from learnhomework import HomeworkPage  # noqa: E402
from learnmatura import MaturaPage  # noqa: E402
from learnplanner import PlannerPage  # noqa: E402
from learnuntis import UntisPage  # noqa: E402
from learnpractice import DRILLS, LANGUAGE, PracticePage  # noqa: E402
from learnstats import StatsPage  # noqa: E402

warnings.filterwarnings("ignore", category=DeprecationWarning)  # Gdk.cairo_set_source_pixbuf: still the way to paint a pixbuf
OCC_NEXT = os.path.expanduser("~/.cache/learn/occlude-next.json")  # learn occlude <image> hands it over
ROOT = os.path.expanduser(os.environ.get("LEARN_DIR", "~/doc/learn"))
ESSAYS = ["deutsch", "englisch", "französisch"]  # subjects whose essays Claude marks
# id, glyph, name, the group it starts, what it is for
PAGES = [("today", "⌂", "Today", "study", ""), ("planner", "◷", "Planner", "", "tests, your timetable, goals"),
         ("homework", "☑", "Homework", "", "from WebUntis and eduvidual: tick it off here, hand it in there"),
         ("review", "◆", "Review", "", "Space shows the answer · j k l first: how sure · u takes a grade back"),
         ("practice", "✦", "Practice", "", "questions, mental maths, market making, languages, code"),
         ("write", "✎", "Write", "", "write from memory, Claude checks"), ("tutor", "◐", "Tutor", "", "ask, be asked"),
         ("books", "▣", "Books", "", "your school books: draw, ask Claude, synced with digi4school"),
         ("courses", "◫", "eduvidual", "", "your courses: open a file, make cards from it, ask about it"),
         ("aba", "¶", "ABA", "matura", "your abschließende Arbeit: steps, topic, protocol, the paper"),
         ("matura", "★", "Matura", "", "which subjects to take, the days that count"),
         ("topics", "☰", "Topics", "material", "how well you know each topic, and what to do about it"),
         ("cards", "⌕", "Cards", "", "every card, searchable"), ("library", "▤", "Library", "", "everything you made"),
         ("grades", "✓", "Grades", "progress", "your marks and what the next one needs"), ("stats", "▲", "Stats", "", "how it is going")]
MORE_KEYS = {"planner": "P", "homework": "H", "courses": "U", "aba": "L", "matura": "M"}  # Ctrl+ these
KEYS = [p[0] for p in PAGES if p[0] != "library" and p[0] not in MORE_KEYS]  # Ctrl+1…0: ten pages have a key
SUB = {"images": ("Image cards", "cards", "boxes over labels become cards"), "draft": ("Drafted cards", "cards", "keep the good ones"),
       "test": ("Test", "planner", "prepare for it with Claude: its material, every way to learn it")}  # pages behind another one: title, its parent, what for
ALIAS = {"vwa": "aba", "exams": "matura", "tests": "planner", "goals": "planner", "edu": "courses", "eduvidual": "courses", "timetable": "planner", "blurt": "write", "chat": "tutor", "home": "today"}
KINDS = {"review": "acc", "test": "down", "recheck": "warn", "weak": "warn", "unclear": "warn", "matura": "acc",
         "new": "", "mixed": "acc", "code": "", "quant": "", "class": "up", "cram": "down", "homework": "warn", "aba": "acc"}
LANGS = ("latein", "französisch", "englisch")  # translate and vocab
CLS_NEXT = {"": ("now", "not yet", "not taught yet: click when class starts it"), "now": ("done", "in class", "in class now: click when class moves on"),
            "done": ("off", "taught ✓", "taught in class: click to unmark")}


SPACES = [("", "All", "school and quant together"), ("school", "School", "only school: subjects, books, marks, languages"),
          ("quant", "Quant", "only quant and coding: interview questions, maths, markets, problems")]
ONLY = {"books": "school", "grades": "school", "homework": "school", "courses": "school", "aba": "school", "matura": "school"}  # pages that one space has and the other does not
SPACE_FILE = os.path.expanduser("~/.cache/learn/space")
TUTOR = os.path.expanduser("~/.cache/learn/tutor.json")  # the tutor's conversations
try:
    with open(SPACE_FILE) as _f:
        _s = _f.read().strip()
        SPACE[0] = _s if _s in [x[0] for x in SPACES] else ""
except OSError:
    pass
MODELS = [("Auto (free + Claude)", ""), ("Fable", "fable"), ("Opus", "opus"), ("Sonnet", "sonnet"), ("Haiku", "haiku")]
MODEL_FILE = os.path.expanduser("~/.cache/learn/model")
try:  # the model picked last time; every `learn` the window runs gets it as LEARN_MODEL
    with open(MODEL_FILE) as _f:
        os.environ["LEARN_MODEL"] = _f.read().strip()
except OSError:
    pass


# ------------------------------------------------------------------ helpers --
def ago(t):
    d = (datetime.date.today() - datetime.date.fromtimestamp(t)).days
    return "today" if d < 1 else "yesterday" if d == 1 else f"{d} days ago" if d < 30 else time.strftime("%d.%m.%y", time.localtime(t))


# ------------------------------------------------------------------- style --


def app_css(p):
    """What this window has beside hubgtk's rules; its charts take the colours too."""
    P.update(p)
    tile_bg, line, side = grounds(p)
    r, big = rounding(p, 9), rounding(p, 14)
    return f"""
    .spaces {{ margin: 4px 4px 4px 4px; }}
    .tabs button {{ padding: 3px 10px; }}
    /* sixteen pages: all of them fit the default window */
    .side row {{ padding-top: 5px; padding-bottom: 5px; }}
    .side .navgroup {{ padding-top: 8px; padding-bottom: 2px; }}
    /* GTK's arrows have the class of what gets worse (hubgtk: .down) */
    menubutton arrow.down, dropdown arrow.down {{ color: {p['mute']}; }}
    .subjects row {{ padding: 6px 10px; border-radius: {r}; }}
    progressbar.thin trough {{ min-width: 30px; }}
    .side.thin .pill {{ font-size: 0; min-width: 8px; min-height: 8px; padding: 0; }}
    listview {{ background: transparent; color: {p['fg']}; }}
    listview > row {{ padding: 3px 6px; border-radius: {r}; }}
    listview > row:selected {{ background: {p['sel']}; }}
    .spaces button {{ padding: 3px 2px; min-height: 0; font-size: 12px; }}
    .spaces button:checked {{ background: {p['acc']}; border-color: {p['acc']}; }}
    .spaces button:checked label {{ color: {p['bg']}; }}
    button.les {{ padding: 4px 8px; min-height: 0; border-radius: {r}; background: {tile_bg}; border: 1px solid {line}; border-left: 3px solid {p['acc']}; }}
    button.les:hover {{ border-color: {p['acc']}; }}
    button.les.over {{ border-left-color: {line}; }}
    button.les.now {{ border-color: {p['acc']}; }}
    button.les.changed {{ border-left-color: {p['warn']}; }}
    button.les.cancelled {{ border-left-color: {p['crit']}; opacity: 0.6; }}
    button.les.under {{ border-left-color: {line}; opacity: 0.5; }}
    button.les.cancelled .b {{ text-decoration: line-through; }}
    button.les.exam {{ border-color: {p['crit']}; }}
    .tcell {{ padding: 5px 8px; }}
    button.tcell {{ background: transparent; border-color: transparent; min-height: 0; }}
    button.tcell:hover {{ border-color: {p['acc']}; }}
    .thead {{ color: {p['mute']}; font-size: 10px; font-weight: 700; letter-spacing: 1px; padding: 3px 8px; }}
    .planrow.done {{ opacity: 0.5; }}
    .planrow.next {{ border-color: {p['acc']}; }}
    .face {{ background: {tile_bg}; border: 1px solid {line}; border-radius: {big}; padding: 28px 32px; }}
    .front {{ font-size: 24px; font-weight: 700; }}
    .answer {{ font-size: 18px; color: {p['ok']}; }}
    .crumb {{ color: {p['mute']}; font-size: 12px; letter-spacing: 1px; }}
    button.grade {{ padding: 10px 4px; border-radius: {r}; }}
    button.g1 {{ border-color: {p['crit']}; }} button.g1 label {{ color: {p['crit']}; }}
    button.g2 {{ border-color: {p['warn']}; }} button.g2 label {{ color: {p['warn']}; }}
    button.g3 {{ border-color: {p['ok']}; }} button.g3 label {{ color: {p['ok']}; }}
    button.g4 {{ border-color: {p['acc']}; }} button.g4 label {{ color: {p['acc']}; }}
    button.grade label.ivl {{ color: {p['mute']}; font-size: 11px; }}
    button.big {{ padding: 12px 18px; font-weight: 800; }}
    .ach {{ background: {tile_bg}; border: 1px solid {line}; border-radius: {r}; padding: 8px 10px; }}
    .ach.got {{ border-color: {p['acc']}; }}
    .ach.locked {{ opacity: 0.4; }}
    .editor, .editor text {{ background: {tile_bg}; color: {p['fg']}; caret-color: {p['acc']}; }}
    .md .h1 {{ font-size: 24px; font-weight: 800; margin-top: 8px; }} .md .h2 {{ font-size: 19px; font-weight: 800; margin-top: 14px; }}
    .md .h3 {{ font-size: 16px; font-weight: 700; margin-top: 8px; color: {p['acc']}; }} .md .h4 {{ font-weight: 700; margin-top: 4px; }}
    .md label {{ line-height: 1.4; }} .md .code label, .mdtable label {{ line-height: 1.25; }}
    .md link, .md label link {{ color: {p['acc']}; }}
    .md .code {{ background: {p['bg']}; border: 1px solid {line}; border-radius: {r}; }} .md .code label {{ padding: 10px 12px; }}
    .md .quoted {{ border-left: 3px solid {p['acc']}; padding-left: 12px; }} .md separator {{ background: {line}; min-height: 1px; }}
    .mdtable {{ border: 1px solid {line}; }} .mdtable .th, .mdtable .td {{ padding: 6px 10px; border-right: 1px solid {line}; border-bottom: 1px solid {line}; }}
    .mdtable .th {{ background: {line}; }} .mdtable .th label {{ font-weight: 700; }} .mdtable .odd {{ background: {side}; }}
    .canvas scrollbar {{ background: transparent; border: none; }} .canvas scrollbar slider {{ background: {p['mute']}; }}
    .panel2 .editor {{ border: 1px solid {line}; }} .panel2 .editor, .panel2 .editor text {{ background: {p['bg']}; }}
    .editor {{ border-radius: {r}; font-family: "{p['font']}"; font-size: 15px; }}
    progressbar trough, progressbar progress {{ border: none; box-shadow: none; margin: 0; }}
    .tile progressbar trough {{ min-width: 40px; }}
    progressbar trough {{ background: {line}; min-height: 6px; border-radius: 3px; }}
    progressbar progress {{ background: {p['acc']}; min-height: 6px; border-radius: 3px; }}
    button.drill {{ background: {tile_bg}; border: 1px solid {line}; border-radius: {r}; padding: 12px 14px; }}
    button.drill:hover {{ border-color: {p['acc']}; }}
    .bigq {{ font-size: 46px; font-weight: 800; font-family: "{p['mono']}"; }}
    entry.biga {{ font-size: 30px; font-family: "{p['mono']}"; min-height: 60px; }}
    .score {{ font-size: 34px; font-weight: 800; font-family: "{p['mono']}"; }}
    .question {{ font-size: 19px; font-weight: 600; }}
    .reply {{ font-size: 15px; }}
    .mmcard {{ background: {tile_bg}; border: 1px solid {line}; border-radius: {r}; min-width: 52px; min-height: 70px;
               font-size: 24px; font-weight: 800; font-family: "{p['mono']}"; }}
    .mmcard.open {{ border-color: {p['acc']}; color: {p['acc']}; }}
    .bkbar {{ padding: 0 0 10px 0; }}
    .bkbar button.toggle {{ background: transparent; border-color: {line}; box-shadow: none; }}
    .bkbar button.toggle:checked {{ background: {tile_bg}; border-color: {p['acc']}; }}
    .bkbar button.toggle:checked label {{ color: {p['acc']}; }}
    .bktitle {{ font-weight: 800; font-size: 15px; }}
    .bkwhere {{ color: {p['mute']}; font-size: 12px; }}
    .bkpanel {{ background: {side}; border: 1px solid {line}; border-radius: {big}; padding: 10px; margin: 0 10px 0 0; }}
    revealer:last-child .bkpanel {{ margin: 0 0 0 10px; }}
    .bkdesk {{ background: {mix(p['bg'], '#000000', 0.35)}; border-radius: {big}; }}
    .bkpalette {{ background: {tile_bg}; border: 1px solid {line}; border-radius: {big}; padding: 5px;
                  box-shadow: 0 4px 16px rgba(0,0,0,0.35); }}
    .bkpalette button {{ min-width: 34px; min-height: 34px; padding: 0; border-radius: {r};
                  background: transparent; border: none; box-shadow: none; }}
    .bkpalette button.toggle:checked {{ background: {p['acc']}; color: {p['bg']}; }}
    .bkpalette button.toggle:checked label, .bkpalette button.toggle:checked {{ color: {p['bg']}; }}
    .noteedit {{ min-width: 320px; }}
    button.swatch {{ min-width: 26px; min-height: 26px; padding: 2px; border-radius: 999px; background: transparent;
                     border: 2px solid transparent; box-shadow: none; }}
    button.swatch:checked {{ border-color: {p['fg']}; }}
    button.destructive {{ color: {p['crit']}; }}
    .bkpalette separator {{ margin: 4px 6px; }}
    .bktoast {{ background: {tile_bg}; border: 1px solid {line}; border-radius: 999px; padding: 6px 16px;
                box-shadow: 0 4px 16px rgba(0,0,0,0.35); }}
    .bkpanel stackswitcher button {{ min-width: 0; padding-left: 14px; padding-right: 14px; }}
    .bkarea {{ border: 1px dashed {p['acc']}; border-radius: {r}; padding: 2px 8px; font-size: 12px; }}
    button.bkref {{ background: transparent; border: none; box-shadow: none; color: inherit; opacity: 0.75; font-size: 11px; padding: 0 2px; min-height: 0; min-width: 0; }}
    .bkbig {{ font-size: 48px; color: {p['mute']}; }}
    button.bkbook {{ background: transparent; border: none; box-shadow: none; padding: 6px; border-radius: {r}; }}
    button.bkbook:hover {{ background: {tile_bg}; }}
    button.bkbook.cur {{ background: {tile_bg}; box-shadow: inset 3px 0 0 {p['acc']}; }}
    .cover {{ border-radius: 4px; }}
    .coverph {{ background: {line}; border-radius: 4px; color: {p['mute']}; }}
    expander.bkyear title label {{ color: {p['mute']}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
    .bktoc {{ background: transparent; }}
    .bktoc row {{ padding: 5px 4px; border-radius: {r}; }}
    .bktoc row:selected {{ background: {tile_bg}; box-shadow: inset 3px 0 0 {p['acc']}; }}
    .bktoc row:selected label {{ color: {p['acc']}; }}
    button.chip.claude {{ border-color: {p['warn']}; }}
    button.bkthumb {{ background: transparent; border: 2px solid transparent; box-shadow: none; padding: 4px; border-radius: {r}; }}
    button.bkthumb.cur {{ border-color: {p['acc']}; }}
    button.bksync label {{ color: {p['mute']}; font-size: 12px; }}
    """


# ------------------------------------------------------------------ window --
class Window(BooksPage, PracticePage, ExamPage, PlannerPage, UntisPage, HomeworkPage, EduPage, AbaPage, MaturaPage, DraftPage, StatsPage, Gtk.ApplicationWindow):
    def __init__(self, app, page="today"):
        super().__init__(application=app, title="Learn")
        fit(self, 1240, 820)
        self.topics = {}
        self.card = None
        self.conf = None
        self.suggested = None
        self.t0 = time.time()
        self.where = ""
        self.cram = False
        self.block = None  # the plan block being reviewed: done when its cards are
        self.rated = []
        self.session = {"done": 0, "good": 0, "t0": time.time()}
        self.chat_sid = None
        self.chat_about = None  # (where, mode) of the conversation
        self.chat_file = None  # a file of a course it is about
        self.chat_busy = False
        self.chat_log = []
        self.dash = {}
        self.marks = {}

        root = Gtk.Box()
        root.add_css_class("main")
        self.set_child(root)

        keys = {p: f"^{MORE_KEYS[p]}" if p in MORE_KEYS else f"^{(KEYS.index(p) + 1) % 10}" if p in KEYS else "" for p, *_ in PAGES}
        self.side_box = Sidebar("LEARN", PAGES, self.on_nav, keys)  # the Books page's focus mode hides it
        self.side_box.top.append(self.space_switch())
        self.side_info = label("", "brandsub", wrap=True)
        for w in (self.side_info, label("CLAUDE MODEL", "section"), self.model_picker()):
            self.side_box.foot.append(w)
        root.append(self.side_box)
        on_width(self, self.on_width)

        main = vbox(10, hexpand=True)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(main, f"set_margin_{s_}")(12 if s_ == "bottom" else 16)
        head = hbox(10)
        self.head_box = head
        self.title = label("", "title")
        head.append(self.title)
        self.subtitle = label("", "subtitle", hexpand=True)
        self.subtitle.set_valign(Gtk.Align.END)
        head.append(self.subtitle)
        main.append(head)
        self.stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120,
                               hhomogeneous=False, vhomogeneous=False)  # else the widest page is every page's least width
        main.append(self.stack)
        self.status = ell(label("", "status"), 200)
        self.status.set_visible(False)
        main.append(self.status)
        root.append(main)

        builders = {"today": self.page_today, "review": self.page_review, "practice": self.page_practice, "write": self.page_write, "tutor": self.page_tutor,
                    "images": self.page_images, "topics": self.page_topics, "cards": self.page_cards,
                    "planner": self.page_planner, "test": self.page_test, "draft": self.page_draft, "grades": self.page_grades, "library": self.page_library, "stats": self.page_stats,
                    "books": self.page_books, "homework": self.page_homework, "courses": self.page_courses, "aba": self.page_aba, "matura": self.page_matura}
        for pid, build in builders.items():
            self.stack.add_named(build(), pid)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)
        self.track_setup()
        self.show_space()
        self.connect("notify::is-active", self.on_active)
        self.go(page)
        if self.stack.get_visible_child_name() != "today":
            self.load_today()  # the sidebar's numbers
        self.with_topics(lambda: None)  # the forms (+ lesson, + test, + homework) have their subjects when they open
        GLib.timeout_add_seconds(60, self.tick)
        GLib.timeout_add_seconds(1, self.tick_focus)

    def on_width(self, w):
        """Narrower windows: the sidebar as glyphs, then Today's two columns one under the other."""
        self.side_box.thin(w < 1180)
        narrow = w < 960
        Tiles.wide(w >= 1100)
        self.t_cols.set_orientation(Gtk.Orientation.VERTICAL if narrow else Gtk.Orientation.HORIZONTAL)
        self.t_right.set_size_request(-1 if narrow else 270, -1)
        self.t_right.set_hexpand(narrow)
        self.ts_width(w)
        self.bk_width(w)
        self.ab_width(w)
        if narrow or self.narrow:  # the page's second half keeps a third, never a strip
            for p in (self.w_paned, self.cb_paned):
                p.set_position(min(600, round((w - 90) * 0.6)))
        self.tp_paned.set_position(170 if narrow else 230)
        if narrow != self.narrow:
            self.narrow = narrow
            if self.tp_sel:
                self.fill_topic_list(self.tp_sel)

    narrow = False

    # --------------------------------------------------- school or quant --
    def space_switch(self):
        """All | School | Quant: what the whole window shows (Ctrl+Tab goes round)."""
        b = Gtk.Box(css_classes=["linked", "spaces"], homogeneous=True)
        self.space_buttons = {}
        for sid, name, tip in SPACES:
            t = Gtk.ToggleButton(label=name, tooltip_text=tip + " (Ctrl+Tab goes round)", active=SPACE[0] == sid)
            if self.space_buttons:
                t.set_group(self.space_buttons[""])
            self.space_buttons[sid] = t
            t.connect("toggled", lambda t, sid=sid: t.get_active() and self.set_space(sid))
            b.append(t)
        return b

    def set_space(self, sid):
        if SPACE[0] == sid:
            return
        SPACE[0] = sid
        os.makedirs(os.path.dirname(SPACE_FILE), exist_ok=True)
        with open(SPACE_FILE, "w") as f:
            f.write(sid)
        self.space_buttons[sid].set_active(True)
        self.show_space()
        if self.where and not in_space(self.where.split("/")[0]):
            self.where, self.cram, self.block = "", False, None
        self.rated = []
        self.session = {"done": 0, "good": 0, "t0": time.time()}
        self.tp_keep = self.tp_sel = None
        if self.pr_id and not self.practice_fits():
            self.practice_home()
        page = self.stack.get_visible_child_name()
        self.go("today" if sid and ONLY.get(page, sid) != sid else page)
        if self.stack.get_visible_child_name() != "today":
            self.load_today()

    def show_space(self):
        """The pages and writing modes of the space."""
        for i, p in enumerate(PAGES):
            self.side_box.rows[p[0]].set_visible(not SPACE[0] or ONLY.get(p[0], SPACE[0]) == SPACE[0])
        if self.w_mode.get_selected() == 2 and SPACE[0] == "quant":
            self.w_mode.set_selected(0)
        set_strings(self.w_mode, ["blurt", "Feynman"] + ([] if SPACE[0] == "quant" else ["essay"]))

    def need_space(self, where):
        """Something of the other space is wanted (a link, a plan block): show everything."""
        if where and not in_space(where.split("/")[0]):
            self.set_space("")

    # -------------------------------------------------------- time at work --
    def track_setup(self):
        """Counts the time you work, per subject and page: while the window has the focus and something moved in the last
        minutes (reading needs no keys: books and the tutor wait longer). `learn practice track` writes it down."""
        self.tr = {}
        self.tr_moved = self.tr_last = self.tr_saved = time.time()
        move = Gtk.EventControllerMotion(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        move.connect("motion", lambda *_: setattr(self, "tr_moved", time.time()))
        self.add_controller(move)
        wheel = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL, propagation_phase=Gtk.PropagationPhase.CAPTURE)
        wheel.connect("scroll", lambda *_: (setattr(self, "tr_moved", time.time()), False)[1])
        self.add_controller(wheel)
        self.connect("close-request", lambda *_: (self.track_save(True), False)[1])
        GLib.timeout_add_seconds(5, self.track)

    def working_on(self):
        """The subject you are working on, or None where the page is not study."""
        page = self.stack.get_visible_child_name()
        if page == "review":
            return self.card and self.card["subject"]
        if page == "practice":
            return self.practice_subject()
        if page == "write":
            return picked(self.w_subject)
        if page == "tutor":
            return picked(self.c_subject)
        if page == "aba":
            return "aba"
        if page == "books":
            return self.bk["data"] and ((self.bk["data"] or {}).get("subject") or "other")
        return None

    def track(self):
        now = time.time()
        gone, self.tr_last = min(now - self.tr_last, 10), now
        page = self.stack.get_visible_child_name()
        sub = self.working_on()
        if sub and self.is_active() and now - self.tr_moved < (300 if page in ("books", "tutor", "aba") else 120):
            self.tr[(sub, page)] = self.tr.get((sub, page), 0) + gone
        if now - self.tr_saved > 300:
            self.track_save()
        return True

    def track_save(self, wait=False, then=None):
        """Write down the time counted; then() when it is written (Stats wants the last minutes too)."""
        rows = [{"subject": s_, "page": p, "s": round(v)} for (s_, p), v in self.tr.items() if v >= 5]
        self.tr_saved = time.time()
        if not rows:
            return then and then()
        self.tr = {k: v for k, v in self.tr.items() if v < 5}
        if wait:  # the window is closing: there is no later
            subprocess.run([LEARN, "practice", "track"], input=json.dumps({"times": rows}), text=True, capture_output=True, timeout=10)
        else:
            step_async(["track"], {"times": rows}, lambda _r: then and then(), lambda m: (self.say(m), then and then()))

    # --------------------------------------------------------------- model --
    def model_picker(self):
        """A dropdown of Claude models. Every picker in the window shows the same choice: it is one setting
        (LEARN_MODEL for every `learn` run from here, kept in ~/.cache/learn/model)."""
        if not hasattr(self, "model_pickers"):
            self.model_pickers = []
        dd = Gtk.DropDown.new_from_strings([n for n, _m in MODELS])
        dd.set_tooltip_text("Which Claude answers here (every AI tool in the window). "
                            "Auto: free models for easy tasks, else Claude's default. A named model: always that Claude")
        cur = os.environ.get("LEARN_MODEL", "")
        ids = [m for _n, m in MODELS]
        dd.set_selected(ids.index(cur) if cur in ids else 0)
        dd.connect("notify::selected", self.on_model)
        self.model_pickers.append(dd)
        return dd

    def on_model(self, dd, _p):
        m = MODELS[dd.get_selected()][1]
        if os.environ.get("LEARN_MODEL", "") == m:
            return
        os.environ["LEARN_MODEL"] = m
        os.makedirs(os.path.dirname(MODEL_FILE), exist_ok=True)
        with open(MODEL_FILE, "w") as f:
            f.write(m)
        for other in self.model_pickers:
            if other is not dd and other.get_selected() != dd.get_selected():
                other.set_selected(dd.get_selected())
        self.say(f"Claude: {MODELS[dd.get_selected()][0]} from now on")

    # ---------------------------------------------------------- navigation --
    def go(self, pid):
        """Show a page; one that is showing already reads its data again."""
        pid = ALIAS.get(pid, pid)
        ids = [p[0] for p in PAGES]
        if pid not in ids and pid not in SUB:
            pid = "today"
        if SPACE[0] and ONLY.get(SUB[pid][1] if pid in SUB else pid, SPACE[0]) != SPACE[0]:
            self.set_space("")
        self.side_box.select(SUB[pid][1] if pid in SUB else pid)
        self.show_page(pid)

    def back(self):
        """Escape on a page: out of what runs there, or to the page it is behind."""
        page = self.stack.get_visible_child_name()
        if page == "practice" and self.practice_escape():
            return True
        if page in SUB:
            self.go(SUB[page][1])
            return True
        if page == "review" and self.card and self.session["done"]:  # in the middle of a review: out of it, not out of the window
            self.go("today")
            return True
        return False

    def unsaved(self):
        """What closing the window now would lose (Escape asks first)."""
        fields = [(self.w_text, "your text on Write"), (self.c_entry, "your message to the tutor"), (self.lesson_text, "the lesson you were putting in"),
                  (self.nc_front, "the card you were writing"),
                  (self.ts_entry, "your message about the test")]
        lost = [what for w, what in fields if (tv_text(w) if isinstance(w, Gtk.TextView) else w.get_text()).strip()]
        if self.im_boxes:
            lost.append("the image boxes")
        if self.ab_unsaved():
            lost.append(self.ab_unsaved())
        if (self.mt_oral or {}).get("notes", "").strip():
            lost.append("your notes for the oral exam")
        if self.practice_unsaved():
            lost.append(self.practice_unsaved())
        if self.chat_busy or self.dr_busy or self.jobs or self.lessons_busy or any(x["asking"] for x in self.ts_talks.values()):
            lost.append("what is still on its way")
        return ", ".join(lost)

    def on_nav(self, pid):
        self.show_page(pid, time.time() - self.arrows_at > 0.4)  # going down the sidebar with the arrow keys keeps the focus there

    arrows_at = 0

    def page_field(self, pid):
        """Where typing goes on a page; Ctrl+F or / too, for the pages with a search."""
        return {"cards": self.cb_q, "library": self.lb_q, "write": self.w_text, "tutor": self.c_entry}.get(pid)

    def find_field(self, pid):
        return {"cards": self.cb_q, "library": self.lb_q, "topics": self.tp_filter}.get(pid)

    def show_page(self, pid, focus=True):
        if time.time() - self.said > 6 and not self.status.get_text().startswith("Claude is"):
            self.say("")  # an old message has nothing to do with the next page
        self.stack.set_visible_child_name(pid)
        self.head_box.set_visible(pid != "books")  # the Books page has its own bar: the page gets the room
        name, what = next(((n, w) for p, _g, n, _gr, w in PAGES if p == pid), None) or (SUB[pid][0], SUB[pid][2])
        self.title.set_text(name)
        self.subtitle.set_text(time.strftime("%A, %d %B") if pid == "today" else what)
        {"today": self.load_today, "review": self.open_review, "write": self.load_pickers, "tutor": self.load_tutor,
         "images": self.load_images, "topics": self.load_topics, "cards": self.load_cards, "grades": self.load_grades,
         "library": self.load_library, "stats": self.load_stats, "books": self.load_books, "practice": self.load_practice,
         "planner": self.load_planner, "test": self.load_test, "draft": self.load_draft, "homework": self.load_homework, "courses": self.load_courses, "aba": self.load_aba, "matura": self.load_matura}[pid]()
        field = self.page_field(pid)
        if focus and field is not None:
            field.grab_focus()

    def on_active(self, *_):
        """Back from the editor: read the page's data again; Today too when it is old."""
        if self.is_active() and not edited[0] and self.stack.get_visible_child_name() == "today" and time.time() - self.dash_at > 50:
            self.load_today()
        if self.is_active() and edited[0]:
            edited[0] = False
            page = self.stack.get_visible_child_name()
            if page in ("today", "aba", "topics", "cards", "library", "stats") or (page == "review" and not self.rv_back.get_text()):
                self.show_page(page)

    def tick(self):
        """Today anew now and then, only while you look at it: the dashboard costs a second of work."""
        if self.stack.get_visible_child_name() == "today" and self.is_active() and time.time() - self.dash_at > 50:
            self.load_today()
        return True

    dash_at = 0

    def tick_focus(self):
        if self.focus_end and self.stack.get_visible_child_name() == "today":
            self.t_ring.queue_draw()
            if self.focus_end < time.time():
                self.load_today()
                self.focus_end = 0
        return True

    focus_end = 0

    said = 0

    def say(self, msg):
        self.said = time.time()
        self.status.set_text(msg)
        self.status.set_visible(bool(msg))  # no empty strip under every page

    def typing(self):
        return isinstance(self.get_focus(), (Gtk.Text, Gtk.TextView, Gtk.Entry))

    jump_pop = None

    def jump_open(self):
        """Ctrl+K: type part of a page's name or of something to do, Enter (or Up/Down first) goes there."""
        if not self.jump_pop:
            self.jump_pop = Gtk.Popover(has_arrow=False, position=Gtk.PositionType.BOTTOM)
            self.jump_pop.set_parent(self.head_box)
            box = vbox(6)
            self.jump_entry = Gtk.SearchEntry(placeholder_text="go to a page, or do something…", width_chars=36)
            self.jump_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
            box.append(self.jump_entry)
            box.append(self.jump_list)
            self.jump_pop.set_child(box)
            self.jump_entry.connect("search-changed", lambda *_: self.jump_fill())
            self.jump_entry.connect("activate", lambda *_: self.jump_go())
            self.jump_entry.connect("stop-search", lambda *_: self.jump_pop.popdown())
            self.jump_entry.connect("next-match", lambda *_: self.jump_move(1))
            self.jump_entry.connect("previous-match", lambda *_: self.jump_move(-1))
            keys = Gtk.EventControllerKey()
            keys.connect("key-pressed", lambda _c, kv, _code, _st: kv in (Gdk.KEY_Down, Gdk.KEY_Up) and (self.jump_move(1 if kv == Gdk.KEY_Down else -1), True)[1])
            self.jump_entry.add_controller(keys)
            self.jump_list.connect("row-activated", lambda _l, row: self.jump_to(row))
        self.head_box.set_visible(True)  # the Books page hides it, and the box hangs from it
        self.jump_entry.set_text("")
        self.jump_fill()
        r = Gdk.Rectangle()  # under the title, inside the window: centred on the title it would stick out on the left
        r.x, r.y, r.width, r.height = 180, 0, 1, max(self.head_box.get_height(), 20)
        self.jump_pop.set_pointing_to(r)
        self.jump_pop.popup()
        self.jump_entry.grab_focus()

    def jump_items(self):
        """What Ctrl+K knows: (glyph, name, more words it is found by, what it does)."""
        pages = [(g, n, f"{w} {' '.join(k for k, v in ALIAS.items() if v == p)}", lambda p=p: self.go(p))
                 for p, g, n, _gr, w in PAGES if not SPACE[0] or ONLY.get(p, SPACE[0]) == SPACE[0]]
        pages += [("·", t, f"{w} {parent}", lambda p=p: self.go(p)) for p, (t, parent, w) in SUB.items()]
        school = SPACE[0] != "quant"
        acts = [("▶", "start the next block", "plan go begin", lambda: (self.go("today"), self.start(None))),
                ("◷", "focus for 25 minutes", "timer pomodoro block", lambda: self.focus(25)),
                ("◷", "focus for 50 minutes", "timer pomodoro block long", lambda: self.focus(50)),
                ("+", "write a card", "new card add", lambda: (self.go("cards"), self.new_card())),
                ("✎", "check the drafted cards", "drafts keep claude", lambda: self.go("draft")),
                ("▲", "weekly report", "coach review week", lambda: self.open_report()),
                ("↻", "make today's plan again", "plan redo", lambda: self.run_then(["plan", "redo"], self.load_today)),
                ("◐", "a new conversation with the tutor", "chat tutor new", lambda: (self.go("tutor"), self.new_chat())),
                ("★", "add a goal", "goals planner target", lambda: self.open_planner("goals"))]
        if school:
            acts += [("+", "add homework", "hausübung task said in class", lambda: self.jump_later(lambda: (self.go("homework"), self.hw_add.popup()))),
                     ("+", "add a test", "schularbeit test exam calendar new", lambda: self.jump_later(lambda: (self.open_planner("tests"), self.pl_add.popup()))),
                     ("+", "put today's lesson in", "lesson school notes photo", lambda: self.jump_later(lambda: (self.go("today"), self.t_lesson.popup())))]
        drills = [("✦", f"practise: {name}", f"practice drill {what}", lambda d=did: self.practice(d)) for did, (_g, name, what, _v, _k) in DRILLS.items()
                  if in_space("deutsch" if did in LANGUAGE else "quant")]
        self.jump_pages = len(pages)  # with nothing typed: only the pages
        return pages + acts + drills

    def jump_later(self, do):
        """After the popover is gone: a form of its own pops up."""
        GLib.timeout_add(300, lambda: (do(), False)[1])

    def jump_fill(self):
        clear(self.jump_list)
        self.jump_filled = self.jump_entry.get_text()
        want = " ".join(self.jump_entry.get_text().lower().split())

        def rank(it):
            name = it[1].lower()
            if not want:
                return 0
            if name.startswith(want):
                return 1
            if any(w.startswith(want) for w in name.split()):
                return 2
            if want in name:
                return 3
            if all(any(w.startswith(x) for w in f"{name} {it[2].lower()}".split()) for x in want.split()):
                return 4
            return None

        items = self.jump_items()
        hits = sorted((r, i, it) for i, it in enumerate(items) if (r := rank(it)) is not None and (want or i < self.jump_pages))
        for _r, _i, (glyph, name, _w, do) in hits[:12]:
            row = Gtk.ListBoxRow()
            row.do = do
            row.set_child(label(f"{glyph}  {name}"))
            self.jump_list.append(row)
        self.jump_list.select_row(self.jump_list.get_row_at_index(0))

    def jump_go(self):
        if self.jump_entry.get_text() != self.jump_filled:  # typed and Enter before the search caught up
            self.jump_fill()
        self.jump_to(self.jump_list.get_selected_row() or self.jump_list.get_row_at_index(0))

    jump_filled = ""

    def jump_move(self, d):
        row = self.jump_list.get_selected_row()
        nxt = self.jump_list.get_row_at_index((row.get_index() if row else -1) + d)
        if nxt:
            self.jump_list.select_row(nxt)

    def jump_to(self, row):
        self.jump_pop.popdown()
        self.head_box.set_visible(self.stack.get_visible_child_name() != "books")
        if row:  # once the box has given the focus back: then nothing has it, so Enter and the page's keys work at once
            GLib.timeout_add(60, lambda: (self.set_focus(None), row.do(), False)[2])

    def on_key(self, _c, kv, _code, state):
        self.tr_moved = time.time()
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if kv in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab, Gdk.KEY_Home, Gdk.KEY_End):
            self.arrows_at = time.time()
        if self.jump_pop and self.jump_pop.get_visible():
            return False
        if ctrl and kv == Gdk.KEY_k:
            self.jump_open()
            return True
        if ctrl and kv in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            ids = [x[0] for x in SPACES]
            self.set_space(ids[(ids.index(SPACE[0]) + (1 if kv == Gdk.KEY_Tab else -1)) % len(ids)])
            return True
        page = next((p for p, k in MORE_KEYS.items() if ctrl and kv == ord(k.lower())), None)
        if page:
            self.go(page)
            return True
        if ctrl and Gdk.KEY_0 <= kv <= Gdk.KEY_9:
            self.go(KEYS[(kv - Gdk.KEY_0 - 1) % 10])
            return True
        if self.stack.get_visible_child_name() == "aba" and self.ab_key(kv, ctrl):
            return True
        if kv == Gdk.KEY_Escape and self.stack.get_visible_child_name() == "books" and not self.typing() and self.book_escape():
            return True
        if self.stack.get_visible_child_name() == "books" and kv != Gdk.KEY_Escape and not (ctrl and Gdk.KEY_0 <= kv <= Gdk.KEY_9):
            if self.book_key(kv, state):
                return True
        if kv == Gdk.KEY_Escape:
            return escape(self, self.back, self.unsaved, self.say)
        page = self.stack.get_visible_child_name()
        find = self.find_field(page)
        if find is not None and ((ctrl and kv == Gdk.KEY_f) or (kv == Gdk.KEY_slash and not ctrl and not self.typing())):
            find.grab_focus()
            return True
        if page == "practice":
            return self.practice_key(kv, state)
        if page == "review":
            return self.review_key(kv, state)
        if kv == Gdk.KEY_Return and ctrl and page in ("tutor", "write", "aba"):
            {"tutor": self.send_chat, "write": self.check_write, "aba": self.ab_send}[page]()
            return True
        return False

    jobs = []  # `learn` commands that change something: one after the other (the plan is one file), off the main loop

    def run_then(self, args, then=None, failed=None, stdin=None):
        """Run a learn command that changes something, then then(); failed(what learn said) instead when it fails
        (without failed, then() runs anyway and the status line says it)."""
        self.jobs.append((args, then, failed, stdin))
        if len(self.jobs) == 1:
            self.next_job()

    def next_job(self):
        args, then, failed, stdin = self.jobs[0]

        def done(ok, out, err):
            self.jobs.pop(0)
            if self.jobs:
                self.next_job()
            if not ok:
                self.say(complaint(out, err))
                if failed:
                    return failed(complaint(out, err))
            elif args[0] == "plan":
                self.say("")  # it prints the plan for a terminal; the page shows it
            elif out.strip():
                self.say(out.strip().splitlines()[-1][:200])
            if then:
                then()

        learn_async(args, done, stdin)

    def bg(self, args, msg, then=None, failed=None):
        """A long `learn` in the background; then() only when it worked, else failed()."""
        self.say(msg)

        def done(ok, out, err):
            self.say((out.strip().splitlines() or ["done"])[-1][:220] if ok else "that did not work: " + complaint(out, err))
            if then if ok else failed:
                (then if ok else failed)()

        learn_async(args, done)

    tp_asked = tp_got = 0

    def with_topics(self, then, again=True):
        """then() once the subjects and their topics are there (`learn json topics`, kept for the whole window); and
        once more when reading them anew finds a change. again=False: what the window has is enough."""
        if self.topics:
            then()
            if not again:
                return
        first = not self.topics
        self.tp_asked += 1
        n = self.tp_asked

        def got(d):
            if d is None or n < self.tp_got:  # an older answer than one already used
                return
            self.tp_got = n
            changed, self.topics = d != self.topics, d
            if first or changed:
                then()

        json_async(["topics"], got, self.say)

    def load_pickers(self):
        self.with_topics(self.fill_pickers)

    def fill_pickers(self):
        """Every subject and topic list of the window (Write, Tutor, + card, image cards): they follow the same topics."""
        self.fill_write()
        set_strings(self.c_subject, list(self.topics))
        self.fill_topics(self.c_subject, self.c_topic, True)
        set_strings(self.nc_subject, list(self.topics))
        self.fill_topics(self.nc_subject, self.nc_topic)
        set_strings(self.im_subject, list(self.topics))
        self.fill_topics(self.im_subject, self.im_topic)

    def fill_topics(self, sub, top, allow_none=False):
        rows = self.topics.get(picked(sub) or "")
        if rows is not None:
            none = ["(whole subject)"] if allow_none else [] if rows else ["(no topics)"]
            set_strings(top, none + [r["slug"] for r in rows], none + [r["name"] for r in rows])

    def set_where(self, where, sub, top, allow_none=False, then=None):
        """Pick a subject/topic in a pair of lists (when the topics are there: it may be a moment)."""
        def go():
            self.fill_pickers()
            s_, _, t_ = where.partition("/")
            pick(sub, s_)
            self.fill_topics(sub, top, allow_none)
            pick(top, t_ or "(whole subject)")
            if then:
                then()

        self.with_topics(go, False)

    def where_of(self, sub, top):
        s_, t_ = picked(sub), picked(top)
        if not s_:
            return None
        return s_ if not t_ or t_.startswith("(") else f"{s_}/{t_}"

    def name_of(self, where):
        """'mathe › Terme, Gleichungen und Ungleichungen' for mathe/terme-gleichungen-…"""
        s_, _, t_ = where.partition("/")
        return f"{s_} › {(self.dash.get('names') or {}).get(where, t_)}" if t_ else s_

    # --------------------------------------------------------------- today --
    def page_today(self):
        outer = vbox(12)
        self.t_tiles = Tiles()
        outer.append(self.t_tiles)
        cols = Gtk.Box(spacing=14, vexpand=True)
        self.t_cols = cols
        left = vbox(8, hexpand=True)
        bar = hbox(6)
        self.t_start = button("▶  start", lambda: self.start(None),
                              "the plan's next block, with a focus timer: cards here, the rest in a terminal", "go big")
        bar.append(self.t_start)
        self.t_lesson = self.lesson_button()
        bar.append(self.t_lesson)
        bar.append(button("practice", lambda: self.go("practice"), "interview questions, mental maths, market making, languages, code"))
        bar.append(menu_button("⋯", "plan again, weekly report, settings",
                               [("plan again", lambda: self.run_then(["plan", "redo"], self.load_today), "make today's plan anew (done blocks stay)"),
                                ("weekly report", lambda: self.open_report(), "what you did, what slipped, three things for next week"),
                                ("settings", lambda: term("conf"), "learn.conf: daily goal, block length, new cards a day, Matura date, server")]))
        left.append(bar)
        self.t_error = vbox(6, visible=False)  # learn failed: say so on the page, never an empty day
        self.t_error.add_css_class("panel2")
        self.t_error.append(label("Today could not be read", "b"))
        self.t_error_why = label("", "warn", wrap=True)
        self.t_error.append(self.t_error_why)
        self.t_error.append(button("try again", self.load_today, None, "go"))
        left.append(self.t_error)
        self.t_report = vbox(6, visible=False)
        self.t_report.add_css_class("panel2")
        self.t_report.append(label("Your weekly report is due", "b"))
        self.t_report.append(label("What you did, what slipped, three things for next week.", "dim"))
        write = button("write it", lambda: self.open_report(True), "Claude reads two weeks of your logs (Stats › Report)")
        write.set_halign(Gtk.Align.START)
        self.t_report.append(write)
        left.append(self.t_report)
        self.t_school = vbox(6, visible=False)
        self.t_school.add_css_class("panel2")
        left.append(self.t_school)
        self.t_hint = vbox(6, visible=False)
        self.t_hint.add_css_class("panel2")
        self.t_hint.append(label("No cards yet", "b"))
        self.t_hint.append(label("Cards are what brings things back before you forget them. Three ways to get the first ones: "
                                 "+ lesson after school (keywords or photos of the board), starter cards for a topic, "
                                 "or write one yourself.", "dim", wrap=True))
        hr = hbox(6)
        hr.append(button("starter cards: pick a topic", lambda: self.go("topics"), "Topics › seed"))
        hr.append(button("write a card", lambda: (self.go("cards"), self.new_card()), None))
        self.t_hint.append(hr)
        left.append(self.t_hint)
        self.t_reflect = vbox(6, visible=False)
        self.t_reflect.add_css_class("panel2")
        self.t_reflect_head = label("", "b")
        self.t_reflect.append(self.t_reflect_head)
        self.t_learned = Gtk.Entry(placeholder_text="one line: what did you learn?")
        self.t_unclear = Gtk.Entry(placeholder_text="still unclear? (it becomes a block in tomorrow's plan)")
        self.t_learned.connect("activate", lambda *_: self.t_unclear.grab_focus())
        self.t_unclear.connect("activate", lambda *_: self.reflect())
        self.t_reflect.append(self.t_learned)
        self.t_reflect.append(self.t_unclear)
        rr = hbox(6)
        rr.append(button("save", self.reflect, None, "go"))
        rr.append(button("not now", lambda: self.t_reflect.set_visible(False)))
        self.t_reflect.append(rr)
        left.append(self.t_reflect)
        self.t_head = section("today's plan")
        left.append(self.t_head)
        self.t_plan = vbox(6)
        left.append(self.t_plan)
        self.t_problems = label("", "dim", wrap=True)  # card files that could not be read
        self.t_problems.set_visible(False)
        left.append(self.t_problems)
        # under the plan: what is weakest and how many cards are coming, side by side
        self.t_weak_box = vbox(4)
        self.t_weak_box.add_css_class("panel2")
        self.t_weak_box.append(section("weakest"))
        self.t_weak = vbox(4)
        self.t_weak_box.append(self.t_weak)
        self.t_fc_box = vbox(4)
        self.t_fc_box.add_css_class("panel2")
        self.t_fc_box.append(section("reviews ahead"))
        self.t_fc = chart(200, 100, lambda cr, w, h: draw_bars(
            cr, w, h, self.dash.get("forecast") or [0] * 7,
            ["now"] + [time.strftime("%a", time.localtime(time.time() + i * 86400)) for i in range(1, 7)]))
        self.t_fc_box.append(self.t_fc)
        below = Gtk.Box(spacing=10)
        self.t_weak_box.set_hexpand(True)
        self.t_fc_box.set_hexpand(True)
        below.append(self.t_weak_box)
        below.append(self.t_fc_box)
        left.append(below)
        cols.append(left)

        right = vbox(10)
        self.t_right = right
        right.set_size_request(270, -1)
        right.set_hexpand(False)
        qb = vbox(6)
        qb.add_css_class("panel2")
        qb.append(section("a quick one"))
        for did, text in (("fermi", "Fermi estimate"), ("prob", "Probability"), ("basic", "Mental maths"), ("mm", "Market making")):
            qb.append(button(text, lambda d_=did: self.practice(d_), None))
        self.t_quant_box = qb
        right.append(qb)
        tb = vbox(4)
        self.t_tests_box = tb
        tb.add_css_class("panel2")
        th = hbox(6)
        th.append(section("coming up"))
        th.append(Gtk.Box(hexpand=True))
        th.append(self.add_test_button())
        tb.append(th)
        self.t_tests = vbox(4)
        tb.append(self.t_tests)
        right.append(tb)
        self.t_hw = vbox(6, visible=False)
        self.t_hw.add_css_class("panel2")
        right.append(self.t_hw)
        self.t_day = vbox(4, visible=False)
        self.t_day.add_css_class("panel2")
        right.append(self.t_day)
        self.t_goals_box = vbox(6)
        self.t_goals_box.add_css_class("panel2")
        gh = hbox(6)
        gh.append(section("goals"))
        gh.append(Gtk.Box(hexpand=True))
        gh.append(button("all", lambda: self.open_planner("goals"), "Planner › Goals"))
        self.t_goals_box.append(gh)
        self.t_goals = vbox(8)
        self.t_goals_box.append(self.t_goals)
        right.append(self.t_goals_box)
        ring_box = vbox(6)
        ring_box.add_css_class("panel2")
        ring_box.append(section("focus"))
        self.t_ring = chart(180, 150, self.draw_focus)
        self.t_ring.set_visible(False)
        ring_box.append(self.t_ring)
        self.t_focus_go = Gtk.Box(spacing=6, homogeneous=True)
        self.t_focus_go.append(button("25 min", lambda: self.focus(25), "a focus block: notifications held, sites blocked, time logged"))
        self.t_focus_go.append(button("50 min", lambda: self.focus(50), "a long one"))
        ring_box.append(self.t_focus_go)
        self.t_focus_stop = button("stop", lambda: run_async(["focus", "stop"], lambda *_: self.load_today()), "end the block now")
        ring_box.append(self.t_focus_stop)
        right.append(ring_box)
        self.t_drafts = button("", lambda: self.go("draft"), "cards Claude drafted: keep the good ones")
        right.append(self.t_drafts)
        cols.append(right)
        outer.append(cols)
        return scrolled(outer)

    def draw_focus(self, cr, w, h):
        left = max(0, round(self.focus_end - time.time()))
        block = (self.dash.get("block") or 25) * 60
        draw_ring(cr, w, h, left / max(block, left, 1), f"{left // 60}:{left % 60:02d}", "focus left")

    def focus(self, mins):
        subprocess.Popen(["focus", str(mins), "study"], start_new_session=True)
        GLib.timeout_add(800, lambda: (self.load_today(), False)[1])

    def load_today(self):
        n = sum(len(d["cards"]) for d in self.drafts())
        self.t_drafts.set_label(f"{n} drafted cards to check")
        self.t_drafts.set_visible(n > 0)
        self.dash_at = time.time()
        json_async(["dashboard"], self.fill_today, self.today_failed)

    def today_failed(self, msg):
        self.say(msg)
        if self.stack.get_visible_child_name() == "today":
            self.t_error_why.set_text(msg)
            self.t_error.set_visible(True)

    def fill_today(self, d):
        self.t_error.set_visible(False)
        probs = d.pop("problems", None) or []
        self.t_problems.set_text("Not read, so their cards are missing: " + "; ".join(probs[:3]) + (f" and {len(probs) - 3} more" if len(probs) > 3 else ""))
        self.t_problems.set_visible(bool(probs))
        left = d.pop("focus") or 0
        self.focus_end = time.time() + left * 60 if left > 0 else 0
        for w, on in ((self.t_ring, left > 0), (self.t_focus_stop, left > 0), (self.t_focus_go, left <= 0)):
            w.set_visible(on)
        self.un_renew(d["school"], self.load_today)
        self.ed_renew(d["edu"], self.load_today)
        if d == self.dash:
            return  # nothing new: the rows stay (and what has the focus)
        self.dash = d
        clear(self.t_tiles)
        n = d["due"] + d["new"]
        cards = Gtk.Button(tooltip_text="review them")
        cards.add_css_class("tile")
        inner = tile("cards", f"{n}", f"{d['due']} due · {d['new']} new", "acc" if n else "up")
        inner.remove_css_class("tile")
        cards.set_child(inner)
        cards.connect("clicked", lambda *_: self.start_review(""))
        self.t_tiles.append(cards)
        td = tile("today", f"{d['minutes']} min", f"{d['today_reviews']} reviews" + ("" if d["space"] else f" · goal {d['goal']}"))
        if not d["space"]:
            td.append(Gtk.ProgressBar(fraction=min(d["minutes"] / max(d["goal"], 1), 1)))
        self.t_tiles.append(td)
        self.t_tiles.append(tile("streak", f"{d['streak']}", f"best {d['best']}" + (" · today ✓" if d["done"] else " · not yet today"),
                                 "up" if d["done"] else "warn"))
        self.t_tests_box.set_visible(d["space"] != "quant")
        self.t_lesson.set_visible(d["space"] != "quant")
        self.t_quant_box.set_visible(d["space"] == "quant")
        if d["space"] == "quant":
            self.t_tiles.append(tile("interview", "–" if d["asked"] is None else f"{d['asked']}%", f"last 10 · {d['asked_n']} asked"))
            self.t_tiles.append(tile("maths", "–" if d["maths"] is None else f"{d['maths']}", "best in 2 min"))
            self.t_tiles.append(tile("P&L", f"{d['pnl']:+g}", "market making", "up" if d["pnl"] > 0 else "down" if d["pnl"] < 0 else ""))
        md = d.get("matura")
        if d["space"] != "quant":
            self.t_tiles.append(tile("matura", "–" if md is None else f"{md}", "days left", "warn" if md is not None and md < 150 else ""))
            self.t_tiles.append(tile("memory", "–" if d["retention"] is None else f"{d['retention']}%",
                                     f"{d['mature']} of {d['learned']} long-term"))
        if d["space"] == "school":
            self.t_tiles.append(tile("marks", "–" if d["mark"] is None else f"{d['mark']:.2f}", "average"))
        lv = tile("level", f"{d['level']}", f"{d['next'] - d['xp']} xp to {d['level'] + 1}")
        lv.append(Gtk.ProgressBar(fraction=(d["xp"] - d["this"]) / max(d["next"] - d["this"], 1)))
        if not d["space"]:
            self.t_tiles.append(lv)
        self.side_box.count("review", n, "acc")
        self.side_info.set_text(f"streak {d['streak']}" + (" ✓" if d["done"] else " · not yet today") + f"\n{d['minutes']} min today")

        self.t_hint.set_visible(not d["cards"])
        self.t_report.set_visible(d["report"])
        self.today_school(d)
        self.today_goals(d)
        self.un_today(d)
        todo = [b for b in d["plan"] if b["state"] == "todo"]
        done = [b for b in d["plan"] if b["state"] == "done"]
        self.t_head.set_text("TODAY'S PLAN" + (f": {d['space'].upper()}" if d["space"] else "") + (f"  ·  {len(done)} OF {len(d['plan'])} DONE" if d["plan"] else "")
                             + (f"  ·  {sum(b['min'] for b in todo)} MIN LEFT" if todo else ""))
        self.t_start.set_sensitive(bool(todo))
        self.t_start.set_label(f"▶  start  ·  {todo[0]['kind']}, {todo[0]['min']} min" if todo else "✓  done for today" if d["plan"] else "▶  start")
        self.t_start.get_child().set_ellipsize(Pango.EllipsizeMode.END)  # a long block name must not widen the window
        clear(self.t_plan)
        self.t_kinds = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)  # every row's text starts in the same place
        for b in todo + [b for b in d["plan"] if b["state"] != "todo"]:  # what is left first
            row = hbox(8)
            row.add_css_class("planrow")
            st = b["state"]
            if st != "todo":
                row.add_css_class("done")
            elif b is todo[0]:
                row.add_css_class("next")
            row.append(pill("✓" if st == "done" else "–" if st == "skipped" else str(todo.index(b) + 1), "up" if st == "done" else ""))
            kind = pill(b["kind"], KINDS.get(b["kind"], ""))
            kind.set_xalign(0.5)
            kind.set_valign(Gtk.Align.CENTER)
            self.t_kinds.add_widget(kind)
            row.append(kind)
            info = vbox(0, hexpand=True)
            where = f"{b['subject']}/{b['topic']}" if b["topic"] else b["subject"]
            info.append(label(self.name_of(where) if where else "all subjects", "b", wrap=True))
            info.append(label(f"{b['min']} min · {b['why']}", "dim", wrap=True))
            row.append(info)
            n = b["id"]  # not its place: the plan may have changed since it was drawn
            acts = []
            if st == "todo":
                acts = [("▶", lambda n=n: self.start(n), "start this block")]
                if b is not todo[0]:
                    before = todo[todo.index(b) - 1]
                    up = ["plan", "up", n] + ([before["id"]] if before["n"] < b["n"] else [])
                    acts.append(("↑", lambda up=up: self.run_then(up, self.load_today), "earlier"))
                acts += [("✓", lambda n=n: self.run_then(["plan", "done", n], self.load_today), "mark it done"),
                         ("skip", lambda n=n: self.run_then(["plan", "skip", n], self.load_today), "not today")]
            elif st == "skipped":
                acts = [("bring back", lambda n=n: self.run_then(["plan", "todo", n], self.load_today), "do it today after all")]
            else:
                acts = [("undo", lambda n=n: self.run_then(["plan", "todo", n], self.load_today), "not done after all")]
            for text, cb, tip in acts:
                bt = button(text, cb, tip)
                bt.set_valign(Gtk.Align.CENTER)
                row.append(bt)
            self.t_plan.append(row)
        if not d["plan"]:
            self.t_plan.append(label(f"nothing from {d['space']} in today's plan" if d["space"] else "no plan: learn init, then topics and cards", "dim"))
        if d["space"] == "quant":
            more = hbox(6)
            for text, kind, sub_ in (("+ a quant block", "quant", "quant"), ("+ a coding block", "code", "coding")):
                more.append(button(text, lambda k=kind, s_=sub_: self.run_then(["plan", "add", k, s_], self.load_today), "into today's plan"))
            self.t_plan.append(more)

        clear(self.t_tests)
        for t in d.get("tests") or []:
            r = hbox(8)
            r.append(pill(f"{t['days']}d", "down" if t["days"] <= 3 else "warn" if t["days"] <= 7 else ""))
            b_ = button(t["title"], lambda: self.open_planner("tests"), f"{t['date'][8:10]}.{t['date'][5:7]}.: topics and the days up to it", "tcell")
            b_.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            b_.get_child().set_max_width_chars(18)
            b_.get_child().set_halign(Gtk.Align.START)
            b_.set_hexpand(True)
            r.append(b_)
            if t["ready"] is not None:
                r.append(label(f"{t['ready']}% ready", "up" if t["ready"] >= 75 else "warn" if t["ready"] >= 45 else "down"))
            self.t_tests.append(r)
        for x in d.get("dates") or []:  # deadlines of the ABA and the Matura
            r = hbox(8)
            r.append(pill(f"{x['days']}d", "down" if x["days"] <= 3 else "warn" if x["days"] <= 14 else ""))
            b_ = button(x["title"], lambda x=x: self.go(x["of"]), f"{x['date'][8:10]}.{x['date'][5:7]}.: {x['what']}", "tcell")
            b_.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            b_.get_child().set_max_width_chars(24)
            b_.get_child().set_halign(Gtk.Align.START)
            r.append(b_)
            self.t_tests.append(r)
        if not d.get("tests"):
            self.t_tests.append(label("no tests in the next 3 weeks", "dim"))
        clear(self.t_weak)
        for w, m in d.get("weak") or []:
            r = hbox(8)
            r.append(pill(f"{m}%", "down" if m < 50 else "warn" if m < 80 else "up"))
            lb = ell(label(self.name_of(w)), 20)
            lb.set_tooltip_text(self.name_of(w))
            r.append(lb)
            if w in ("quant/interview", "quant/markets"):
                r.append(button("practice", lambda: self.go("practice"), "more questions"))
            else:
                r.append(button("blurt", lambda w=w: self.goto_write(w), "write what you remember"))
            self.t_weak.append(r)
        self.t_weak_box.set_visible(bool(d.get("weak")))
        self.t_fc_box.set_visible(any(d.get("forecast") or []))
        self.t_fc.queue_draw()

    def add_test_button(self, then=None):
        mb = Gtk.MenuButton(label="+ test", tooltip_text="put a Schularbeit or test into the calendar: the plan prepares for it")
        pop = Gtk.Popover()
        b = vbox(6)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(b, f"set_margin_{s_}")(8)
        b.append(label("a test in the calendar", "b"))
        date = Gtk.Entry(placeholder_text="day: 14.1. or fri", tooltip_text="14.1., 14.1.2027, fri, morgen or 2027-01-14")
        subj = Gtk.DropDown.new_from_strings(["…"])
        kind = Gtk.DropDown.new_from_strings(["SA", "Test", "PÜ", "Matura"])
        tops = Gtk.Entry(placeholder_text="topics, comma-separated (the plan revises these)")
        for w in (date, subj, kind, tops):
            b.append(w)

        def refresh(*_):
            self.with_topics(lambda: set_strings(subj, list(self.topics)))

        msg = label("", "warn", wrap=True)
        msg.set_max_width_chars(36)

        def added():
            pop.popdown()
            date.set_text("")  # the next one starts empty
            tops.set_text("")
            (then or self.load_today)()

        def add(*_):
            s_ = picked(subj)
            if not s_ or not date.get_text().strip():
                return msg.set_text("a date and a subject")
            msg.set_text("")
            self.run_then(["test", "add", date.get_text().strip(), s_, tops.get_text().strip(),
                           ["SA", "Test", "PÜ", "Matura"][kind.get_selected()]], added, msg.set_text)  # a double is refused: it says so here

        date.connect("activate", add)
        tops.connect("activate", add)
        b.append(msg)
        b.append(button("add", add, None, "go"))
        pop.set_child(b)
        pop.connect("show", lambda *_: (refresh(), msg.set_text(""), date.grab_focus()))
        mb.set_popover(pop)
        return mb

    def start(self, n):
        """A block of the plan, on the page it belongs to; it is done when the work there is (worked)."""
        if not n:  # the next one of what is shown
            n = next((x["id"] for x in self.dash.get("plan") or [] if x["state"] == "todo"), "")
        if self.starting:
            return
        self.starting = True
        self.t_start.set_sensitive(False)

        def got(d):
            self.starting = False
            self.t_start.set_sensitive(True)
            b = next((x for x in d["plan"] if x["id"] == n and x["state"] == "todo"), None)
            if not b:
                return self.say("all done for today: Practice, or ⋯ › plan again")
            self.start_block(b)

        json_async(["today"], got, lambda m: (setattr(self, "starting", False), self.t_start.set_sensitive(True), self.say(m)))

    starting = False

    def start_block(self, b):
        k, s_, t_ = b["kind"], b["subject"], b["topic"]
        where = f"{s_}/{t_}" if t_ else s_
        if k == "homework":
            subprocess.Popen(["focus", str(b["min"]), s_], start_new_session=True)
            self.go("homework")
            return self.say("tick it off when it is done: that finishes the block too")
        subprocess.Popen(["focus", str(b["min"]), s_ or "cards"], start_new_session=True)
        if k == "aba":
            self.go("aba")
            return self.say("when you stop: a line in the Protocol, and ✓ on Today")
        block = (k, s_, t_)
        if k in ("review", "cram"):
            return self.start_review(where, k == "cram", block)
        page = "write"
        if k == "quant":
            page = "practice"
            self.practice(random.choice(["fermi", "prob", "ev", "mm", "basic"]))
        elif k == "code":
            page = "practice"
            self.practice("dsa")
        elif k == "unclear":
            page = "tutor"
            self.goto_tutor(where)
            self.c_entry.get_buffer().set_text(("Das ist mir noch unklar: " if s_ not in ("englisch", "coding", "quant") else "Still unclear to me: ") + b["why"])
        elif k in ("mixed", "sheet") or not t_:
            page = "sheet"
            self.bg(["sheet", "mixed", s_] if k == "mixed" or not t_ else ["sheet", where], "Claude is writing the sheet (it opens as a PDF)…",
                    lambda: self.worked("sheet"))
        elif b.get("do") == "sheet":
            page = "sheet"
            self.bg(["sheet", where], "Claude is writing the sheet (it opens as a PDF)…", lambda: self.worked("sheet"))
        else:
            def go():
                row = next((r for r in self.topics.get(s_, []) if r["slug"] == t_), {})
                if k == "new" or b.get("do") == "learn" or (k == "matura" and not row.get("cards") and not row.get("cls")):
                    self.practice("pretest", where)  # nothing to remember yet: guess first, then read
                    self.block, self.block_page = block, "practice"
                else:
                    self.goto_write(where, 1 if k == "feynman" else 0)
                    self.block, self.block_page = block, "write"

            return self.with_topics(go, False)
        self.block, self.block_page = block, page

    block_page = None

    def worked(self, page, where=None):
        """Something was finished on a page: the plan's block that was started there is done."""
        if self.block and self.block_page == page and (where is None or where == "/".join(x for x in self.block[1:] if x)):
            self.finish_block()

    def finish_block(self):
        want, self.block = self.block, None
        if SPACE[0] and want == ("review", "", ""):  # the block is all cards: are the other space's done too?
            def left(ok, out, _err):
                try:
                    n = json.loads(out)["left"] if ok else 1
                except (ValueError, KeyError, TypeError):
                    n = 1
                if n:
                    return self.say(f"the {SPACE[0]} cards are done ✓ (the other cards of that block are still waiting)")
                self.block_done(want)

            return learn_async(["json", "next", ""], left)
        self.block_done(want)

    def block_done(self, want):
        json_async(["today"], lambda d: self.block_done_in(want, d), self.say)

    def block_done_in(self, want, d):
        b = next((x for x in d["plan"] if x["state"] == "todo" and (x["kind"], x["subject"], x["topic"]) == want), None)
        if b:
            self.run_then(["plan", "done", b["id"]], lambda: self.say("that block of the plan is done ✓ (Today has the next)"))
            if want[0] not in ("review", "cram"):
                self.reflect_on = want
                self.t_reflect_head.set_text(" · ".join(dict.fromkeys([want[0], self.name_of("/".join(x for x in want[1:] if x))])) + ": done ✓")
                self.t_reflect.set_visible(True)

    def reflect(self):
        _k, s_, t_ = self.reflect_on
        self.t_reflect.set_visible(False)
        step_async(["reflect"], {"subject": s_, "topic": t_, "learned": self.t_learned.get_text().strip(), "unclear": self.t_unclear.get_text().strip()},
                   lambda _r: self.say("noted"), self.say)
        self.t_learned.set_text("")
        self.t_unclear.set_text("")

    def start_review(self, where, cram=False, block=None):
        self.need_space(where)
        self.where, self.cram, self.block, self.block_page = where, cram, block, "review"
        self.rated = []
        self.session = {"done": 0, "good": 0, "t0": time.time()}
        self.go("review")

    def lesson_button(self):
        """After school: today's lesson (typed keywords, or photos of the board) into the right topic, with cards."""
        mb = Gtk.MenuButton(label="+ lesson", tooltip_text="today's lesson: notes into the right topic, cards, and the plan reviews it today")
        pop = Gtk.Popover()
        b = vbox(6)
        for s_ in ("top", "bottom", "start", "end"):
            getattr(b, f"set_margin_{s_}")(8)
        b.append(label("today's lesson", "b"))
        subj = Gtk.DropDown.new_from_strings(["…"])
        b.append(subj)
        tv = text_view()
        tv.set_size_request(320, 120)
        b.append(label("what you did (keywords are enough), or photos:", "dim"))
        b.append(tv)
        self.lesson_files = []
        files_lb = label("", "dim", wrap=True)
        self.lesson_subject, self.lesson_text = subj, tv

        def refresh(*_):
            self.with_topics(lambda: set_strings(subj, [s_ for s_ in self.topics if s_ not in ("coding", "quant")]))

        def pick_files():
            dlg = Gtk.FileDialog(title="photos of the board, the book, a worksheet (or a PDF)")

            def done(d, res):
                try:
                    fl = d.open_multiple_finish(res)
                except GLib.Error:
                    return
                self.lesson_files = [fl.get_item(i).get_path() for i in range(fl.get_n_items())]
                files_lb.set_text(", ".join(os.path.basename(p) for p in self.lesson_files))

            dlg.open_multiple(self, None, done)

        def add():
            s_ = picked(subj)
            text = tv_text(tv).strip()
            if not s_ or not (text or self.lesson_files):
                return self.say("a subject, and what you did or a photo")
            pop.popdown()
            files, tmp = self.lesson_files, None
            if not files:
                with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
                    f.write(text)
                tmp = f.name
            tv.get_buffer().set_text("")
            self.lesson_files = []
            files_lb.set_text("")
            self.lessons_busy += 1

            def over():
                self.lessons_busy -= 1
                if tmp and os.path.exists(tmp):
                    os.unlink(tmp)

            def back():  # Claude did not answer: nothing you typed is lost
                over()
                if text and not tv_text(tv).strip():
                    tv.get_buffer().set_text(text)
                    pick(subj, s_)
                if files and not self.lesson_files:
                    self.lesson_files = files
                    files_lb.set_text(", ".join(os.path.basename(p) for p in files))
                self.say(self.status.get_text() + "  ·  the lesson is back in + lesson")

            self.bg(["lesson", s_, *(files or [f"--text-file={tmp}"])], f"Claude is sorting the {s_} lesson into its topic…", lambda: (over(), self.load_today()), back)

        row = hbox(6)
        row.append(button("photos…", pick_files, "photos of the board or the book; they replace the text"))
        row.append(Gtk.Box(hexpand=True))
        row.append(button("add", add, None, "go"))
        b.append(files_lb)
        b.append(row)
        pop.set_child(b)
        pop.connect("show", lambda *_: (refresh(), tv.grab_focus()))
        mb.set_popover(pop)
        return mb

    lessons_busy = 0  # lessons Claude is sorting in now

    def open_lesson(self, s_, text=""):
        """The + lesson form, for a subject; text: what the teacher wrote down (WebUntis)."""
        self.go("today")
        self.t_lesson.popup()
        pick(self.lesson_subject, s_)
        if text and tv_text(self.lesson_text).strip() in ("", getattr(self, "lesson_given", "")):
            self.lesson_text.get_buffer().set_text(text)
            self.lesson_given = text
        self.lesson_text.grab_focus()

    # -------------------------------------------------------------- review --
    def page_review(self):
        box = vbox(12)
        top = hbox(8)
        self.rv_where = Gtk.DropDown.new_from_strings(["all subjects"])
        self.rv_where._items = ["all subjects"]
        self.rv_where.connect("notify::selected", self.on_where)
        top.append(self.rv_where)
        self.rv_prog = Gtk.ProgressBar(hexpand=True, valign=Gtk.Align.CENTER, css_classes=["thin"])
        top.append(self.rv_prog)
        self.rv_count = label("", "dim")
        top.append(self.rv_count)
        self.rv_undo = button("undo", self.undo_rate, "take the last grade back (u, again for the one before)")
        top.append(self.rv_undo)
        self.rv_tools = [button("say", self.say_card, "read it aloud (a): languages"),
                         button("edit", self.edit_card, "the card's line in its file (e)"),
                         button("suspend", self.suspend_card, "set this card aside (the Cards page brings it back)")]
        for b in self.rv_tools:
            top.append(b)
        box.append(top)

        face = vbox(14, vexpand=True)
        face.add_css_class("face")
        self.rv_crumb = label("", "crumb")
        face.append(self.rv_crumb)
        # the question stays where it is when the answer opens under it; a picture gets the room
        self.rv_space = Gtk.Box(height_request=36)
        face.append(self.rv_space)
        self.rv_front = label("", "front", wrap=True)
        self.rv_front.set_selectable(True)
        face.append(self.rv_front)
        self.rv_img = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN, vexpand=True, visible=False)
        face.append(self.rv_img)
        self.rv_typed = Gtk.Entry(placeholder_text="type the answer, Enter", visible=False)
        self.rv_typed.connect("activate", lambda *_: self.check_typed())
        face.append(self.rv_typed)
        self.rv_say = text_view()
        self.rv_say.set_size_request(-1, 110)
        self.rv_say_box = vbox(4)
        self.rv_say_box.append(label("explain it in your words, then let Claude mark it (Ctrl+Enter)", "dim"))
        self.rv_say_box.append(self.rv_say)
        self.rv_say_box.append(button("mark it", self.mark_answer, "Claude compares it with the model answer and suggests a grade"))
        face.append(self.rv_say_box)
        self.rv_feedback = label("", "acc", wrap=True)
        face.append(self.rv_feedback)
        self.rv_sep = Gtk.Separator(visible=False)
        face.append(self.rv_sep)
        self.rv_back = label("", "answer", wrap=True)
        self.rv_back.set_selectable(True)
        face.append(self.rv_back)
        self.rv_missed = vbox(6, visible=False)
        face.append(self.rv_missed)
        face.append(Gtk.Box(vexpand=True))
        box.append(scrolled(face))  # a long card scrolls in a low window
        self.rv_buttons = Gtk.Box(spacing=8, homogeneous=True)
        box.append(self.rv_buttons)
        return box

    def on_where(self, dd, _p):
        if self.rv_filling:
            return
        it = picked(dd)
        where = "" if not it or it == "all subjects" else it
        GLib.idle_add(lambda: (self.start_review(where), False)[1])  # later: a new list inside the list's own signal crashes GTK

    rv_filling = False
    rv_busy = False

    def open_review(self):
        """The subject list (with the topic being reviewed, if it is one), then the first card."""
        self.with_topics(self.fill_review_where)
        self.next_card()

    def fill_review_where(self):
        self.rv_filling = True
        items = ["all subjects"] + list(self.topics) + ([self.where] if "/" in self.where else [])
        set_strings(self.rv_where, items, [self.name_of(x) if "/" in x else x for x in items])
        pick(self.rv_where, self.where or "all subjects")
        self.rv_filling = False

    def next_args(self):
        """What follows `learn json next` for the cards being reviewed."""
        return [self.where or (f"@{SPACE[0]}" if SPACE[0] else ""), *(["cram"] if self.cram and self.where else [])]

    def next_card(self):
        self.card, self.rv_busy = None, True
        asked = (self.where, self.cram, SPACE[0])

        def got(d):
            if asked == (self.where, self.cram, SPACE[0]):  # not if another subject was picked meanwhile
                self.rv_busy = False
                self.show_next(d)

        def failed(msg):
            if asked == (self.where, self.cram, SPACE[0]):
                self.rv_busy = False
                self.rv_failed(msg)

        json_async(["next", *self.next_args()], got, failed)

    def rv_failed(self, msg):
        """learn could not say what is next: say so, never "nothing due" (that would also finish the plan's block)."""
        self.card, self.rv_key = None, None
        self.rv_crumb.set_text("")
        self.rv_front.set_text("The cards could not be read")
        self.rv_back.set_text("")
        self.rv_feedback.set_text(msg)
        for w in (self.rv_img, self.rv_typed, self.rv_say_box, self.rv_sep):
            w.set_visible(False)
        for b in self.rv_tools:
            b.set_sensitive(False)
        clear(self.rv_buttons)
        again = button("try again", self.next_card, None, "go big")
        self.rv_buttons.append(again)
        again.grab_focus()
        self.say(msg)

    def show_next(self, d):
        if self.rv_key == Gdk.KEY_u:
            self.rv_key = None
            GLib.idle_add(lambda: (self.undo_rate(), False)[1])
        self.card = d.get("card")
        self.rv_feedback.remove_css_class("warn")
        self.conf = None
        self.suggested = None
        self.rv_feedback.set_text("")
        self.rv_back.set_text("")
        self.rv_sep.set_visible(False)
        self.rv_say.get_buffer().set_text("")
        self.rv_missed.set_visible(False)
        clear(self.rv_buttons)
        left = d.get("left", 0)
        done = self.session["done"]
        self.rv_prog.set_fraction(done / (done + left) if done + left else 1)
        self.rv_count.set_text(("cram · " if self.cram else "") + f"{done} done · {left} left")
        if not self.where and not self.cram:
            self.side_box.count("review", left, "acc")
        self.rv_undo.set_sensitive(bool(self.rated))
        for b in self.rv_tools:
            b.set_sensitive(bool(self.card))
        self.rv_space.set_visible(not self.card or self.card["kind"] != "image")
        if not self.card:
            took = (time.time() - self.session["t0"]) / 60
            self.rv_crumb.set_text("")
            msg = "No cards yet" if self.dash and not self.dash.get("cards") else "Nothing due right now ✓"
            self.rv_key = None
            if done:
                msg += f"\n\n{done} reviews, {round(100 * self.session['good'] / done)}% good, {took:.0f} min"
            self.rv_front.set_text(msg)
            self.show_missed()
            for w in (self.rv_img, self.rv_typed, self.rv_say_box):
                w.set_visible(False)
            if self.where:
                self.rv_buttons.append(button("all subjects", lambda: self.start_review(""), "what is due elsewhere"))
                if not self.cram:
                    self.rv_buttons.append(button("cram it anyway", lambda: self.start_review(self.where, True), "every card of it, due or not"))
            self.rv_buttons.append(button("add cards", lambda: self.go("topics"), "Topics: seed, or ⋯ › cards from a file"))
            self.rv_buttons.append(button("today's plan", lambda: self.go("today"), None, "go big"))
            if done and not self.block and not self.where and not self.cram:  # all cards, reviewed without starting the plan's block
                self.block, self.block_page = ("review", "", ""), "review"
            self.worked("review")
            return
        c = self.card
        self.rv_crumb.set_text(f"{c['subject'].upper()} › {c['topic']}" + (f" › {c['section']}" if c["section"] else ""))
        set_rich(self.rv_front, "What is under the orange box?" if c["kind"] == "image" else c["front"])
        self.rv_say_box.set_visible(c["kind"] == "explain")
        self.rv_img.set_visible(c["kind"] == "image")
        if c["kind"] == "image":
            self.rv_img.set_paintable(None)
            json_async(["masked", c["id"]], lambda m: m and m.get("png") and self.card is c and not self.rv_back.get_text() and self.rv_img.set_filename(m["png"]), self.say)
        self.rv_typed.set_visible(c["kind"] == "typed")
        self.rv_typed.set_text("")
        if c["kind"] == "typed":
            self.rv_buttons.append(button("check  ⏎", self.check_typed, None, "go big"))
            self.rv_typed.grab_focus()
        else:
            for n, name in ((1, "unsure  j"), (2, "fairly  k"), (3, "sure  l")):
                self.rv_buttons.append(button(name, lambda n=n: self.reveal(n), "say how sure you are first: Stats shows your calibration"))
            self.rv_buttons.append(button("show answer  ␣", self.reveal, None, "go big"))
        self.t0 = time.time()
        if d.get("problems"):  # card files that could not be read: their cards are missing
            self.rv_feedback.add_css_class("warn")
            self.rv_feedback.set_text("Not read: " + "; ".join(d["problems"][:2]))
        key, self.rv_key = self.rv_key, None
        if key and c["kind"] != "typed":  # pressed while this card was on its way
            self.review_key(key, 0)

    def show_missed(self):
        """After a session: the cards you did not know, with their answers, to read once more."""
        clear(self.rv_missed)
        missed = list(self.session.get("missed", {}).values())
        self.rv_missed.set_visible(bool(missed))
        if not missed:
            return
        self.rv_missed.append(section(f"not known this time · {len(missed)}"))
        for c in missed[:12]:
            row = vbox(2)
            row.add_css_class("planrow")
            row.append(rich(c["front"] if c["kind"] != "image" else "image card", "b"))
            row.append(rich(c["back"], "dim"))
            self.rv_missed.append(row)
        if len(missed) > 12:
            self.rv_missed.append(label(f"and {len(missed) - 12} more", "dim"))

    def check_typed(self):
        if not self.card or self.card["kind"] != "typed" or self.rv_back.get_text():
            return
        ans = " ".join(self.rv_typed.get_text().split())
        right = self.card["back"]
        self.suggested = typed(ans, right)
        self.rv_feedback.set_text({3: "✓ right", 2: "≈ almost: accents or case", 1: f"✗ not quite (you: {ans or '–'})"}[self.suggested])
        self.reveal()

    def reveal(self, conf=None):
        if not self.card or self.rv_back.get_text():
            return
        if conf:
            self.conf = conf
        if self.card["kind"] == "image":
            self.rv_img.set_filename(self.card["img"])
        self.set_focus(None)  # out of the answer field: 1-4 and Enter grade
        self.rv_sep.set_visible(True)
        set_rich(self.rv_back, self.card["back"])
        clear(self.rv_buttons)
        ivl = self.card.get("ivl") or {}
        for g, name in ((1, "again"), (2, "hard"), (3, "good"), (4, "easy")):
            b = Gtk.Button()
            b.add_css_class("grade")
            b.add_css_class(f"g{g}")
            if self.suggested == g:
                b.add_css_class("on")
            inner = vbox(0)
            inner.append(label(f"{name}  {g}", "b", xalign=0.5))
            inner.append(label(ivl.get(str(g), ""), "ivl", xalign=0.5))
            b.set_child(inner)
            b.connect("clicked", lambda _b, g=g: self.rate(g))
            self.rv_buttons.append(b)

    rv_key = None  # one key pressed while the next card was on its way: it is used on that card
    rated = []  # this session's grades, newest last: u takes them back one by one

    def rate(self, g):
        if not self.card or self.rv_busy:
            return
        c, self.card, self.rv_busy = self.card, None, True  # a second key press must not grade it twice
        asked = (self.where, self.cram, SPACE[0])

        def done(ok, out, err):
            if not ok:
                self.card, self.rv_busy = c, False
                return self.say("the grade was not saved: " + complaint(out, err))
            self.rated.append((c["id"], g))
            self.session["done"] += 1
            self.session["good"] += g >= 3
            if g == 1:
                self.session.setdefault("missed", {})[c["id"]] = c
            try:  # learn rate --next answers with the next card (an older learn prints nothing)
                d = json.loads(out)
            except ValueError:
                d = None
            if isinstance(d, dict) and "left" in d and asked == (self.where, self.cram, SPACE[0]):
                self.rv_busy = False
                self.show_next(d)
            else:
                self.next_card()

        learn_async(["rate", c["id"], str(g), str(round(time.time() - self.t0)), str(self.conf or ""), c["subject"], "--next", *self.next_args(), *space_flag()], done)

    def undo_rate(self):
        if self.rv_busy and self.stack.get_visible_child_name() == "review":
            self.rv_key = Gdk.KEY_u  # u u: two grades back
            return
        if not self.rated or self.rv_busy:
            return
        cid, g = self.rated[-1]
        self.card, self.rv_busy = None, True

        def done(ok, out, err):
            self.rv_busy = False
            if not ok:
                self.say("not taken back: " + complaint(out, err))
            elif self.rated and self.rated[-1] == (cid, g):
                self.rated.pop()
                self.session["done"] -= 1
                self.session["good"] -= g >= 3
                self.session.get("missed", {}).pop(cid, None)
            self.next_card()

        learn_async(["unrate", cid], done)

    def mark_answer(self):
        ans = tv_text(self.rv_say).strip()
        if not ans or not self.card:
            return self.reveal()
        self.say("Claude is marking…")
        cid = self.card["id"]

        def done(ok, out, err):
            if not self.card or self.card["id"] != cid:
                return
            try:
                r = json.loads(out)
            except ValueError:
                return self.say("marking failed: " + err.strip()[:200])
            self.suggested = r.get("rating")
            set_rich(self.rv_feedback, f"{r.get('score', '?')}/100 — {r.get('feedback', '')}")
            self.say("Enter takes Claude's grade, or pick another")
            self.reveal()

        learn_async(["json", "grade", cid], done, stdin=ans)

    def say_card(self):
        if self.card and self.card["kind"] != "image":
            text = self.card["back"] if self.rv_back.get_text() else self.card["front"]
            subprocess.Popen([LEARN, "say", self.card["subject"], text], start_new_session=True)

    def edit_card(self):
        if self.card and self.card.get("file"):
            edit_file(self.card["file"], self.card.get("line", 1))

    def suspend_card(self):
        if self.card:
            self.run_then(["suspend", self.card["id"]], self.next_card)
            self.say("set aside: Cards › suspended brings it back")

    def review_key(self, kv, state):
        if kv == Gdk.KEY_u and not self.typing() and not state & Gdk.ModifierType.CONTROL_MASK:
            self.undo_rate()
            return True
        if self.rv_busy and not self.card and not self.typing() and kv in (Gdk.KEY_space, Gdk.KEY_j, Gdk.KEY_k, Gdk.KEY_l):
            self.rv_key = self.rv_key or kv  # the first one counts: grades are never given blind
            return True
        if not self.card or self.typing():
            if self.rv_say.has_focus() and kv == Gdk.KEY_Return and state & Gdk.ModifierType.CONTROL_MASK:
                self.mark_answer()
                return True
            return False
        revealed = bool(self.rv_back.get_text())
        if kv == Gdk.KEY_space and not revealed:
            self.reveal()
            return True
        if not revealed and kv in (Gdk.KEY_j, Gdk.KEY_k, Gdk.KEY_l):
            self.reveal({Gdk.KEY_j: 1, Gdk.KEY_k: 2, Gdk.KEY_l: 3}[kv])
            return True
        if revealed and Gdk.KEY_1 <= kv <= Gdk.KEY_4:
            self.rate(kv - Gdk.KEY_0)
            return True
        if revealed and kv == Gdk.KEY_Return and self.suggested:
            self.rate(self.suggested)
            return True
        if kv == Gdk.KEY_a:
            self.say_card()
            return True
        if kv == Gdk.KEY_e:
            self.edit_card()
            return True
        return False

    # --------------------------------------------------------------- write --
    def page_write(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=600, vexpand=True, shrink_start_child=False, shrink_end_child=False)
        left = vbox(8)
        top = hbox(8)
        self.w_mode = Gtk.DropDown.new_from_strings(["blurt", "Feynman", "essay"])
        self.w_mode.set_tooltip_text("blurt: everything you remember · Feynman: explain it simply · essay: marked like the Matura")
        self.w_mode.connect("notify::selected", lambda *_: self.fill_write())
        top.append(self.w_mode)
        self.w_subject = Gtk.DropDown.new_from_strings(["…"])
        self.w_subject.connect("notify::selected", lambda *_: self.fill_topics(self.w_subject, self.w_topic))
        top.append(self.w_subject)
        self.w_topic = topic_dropdown()
        top.append(self.w_topic)
        self.w_gap = Gtk.Box(hexpand=True, visible=False)
        top.append(self.w_gap)
        self.w_time = pill("0:00")
        top.append(self.w_time)
        left.append(top)
        self.w_task = Gtk.Entry(placeholder_text="the task: text type, topic, word count", visible=False)
        left.append(self.w_task)
        self.w_text = text_view()
        self.w_text.get_buffer().connect("changed", self.write_tick)
        left.append(scrolled(self.w_text))
        bar = hbox(8)
        self.w_check = button("check it  Ctrl+⏎", self.check_write, "send it to Claude: gaps become cards, mistakes go into the error log", "go big")
        bar.append(self.w_check)
        bar.append(button("clear", self.clear_write, "empty page, clock at 0"))
        self.w_words = label("", "dim", hexpand=True, xalign=1)
        bar.append(self.w_words)
        left.append(bar)
        paned.set_start_child(left)
        right = vbox(6)
        right.add_css_class("panel2")
        right.append(section("feedback"))
        self.w_paned = paned
        self.w_result = vbox(6)
        self.w_result.append(label("Write without looking anything up. Claude compares it with your notes, lists what is missing "
                                   "or wrong, and adds cards for the gaps. Essays get the Matura criteria, every mistake with "
                                   "its rule, and a revised version.", "dim", wrap=True))
        right.append(scrolled(self.w_result))
        paned.set_end_child(right)
        self.w_started = None
        return paned

    def fill_write(self):
        """The choices of the mode: an essay has a task and a language, the others a topic."""
        essay = self.w_mode.get_selected() == 2
        self.w_task.set_visible(essay)
        self.w_topic.set_visible(not essay)
        self.w_gap.set_visible(essay)
        set_strings(self.w_subject, [s_ for s_ in self.topics if not essay or s_ in ESSAYS])
        self.fill_topics(self.w_subject, self.w_topic)

    def clear_write(self):
        self.w_text.get_buffer().set_text("")
        self.w_started = None
        self.w_time.set_text("0:00")

    def write_tick(self, *_):
        text = tv_text(self.w_text)
        self.w_words.set_text(f"{len(text.split())} words")
        if self.w_started is None and text:
            self.w_started = time.time()

            def tick():
                if self.w_started is None:
                    return False
                m, s_ = divmod(int(time.time() - self.w_started), 60)
                self.w_time.set_text(f"{m}:{s_:02d}")
                return True

            GLib.timeout_add_seconds(1, tick)

    def goto_write(self, where, mode=0):
        self.need_space(where)
        self.go("write")
        self.w_mode.set_selected(mode)
        self.set_where(where, self.w_subject, self.w_topic)
        self.w_text.grab_focus()

    def check_write(self):
        where = self.where_of(self.w_subject, self.w_topic)
        text = tv_text(self.w_text).strip()
        kind = ["blurt", "feynman", "essay"][self.w_mode.get_selected()]
        if not where:
            return self.say("pick a subject and topic")
        if not self.w_check.get_sensitive():
            return self.say("Claude is still reading the last one")
        if kind == "essay":
            where = where.split("/")[0]
            if where not in ESSAYS:
                return self.say("essays: deutsch, englisch or französisch")
        elif "/" not in where:
            return self.say("pick a topic")
        if len(text) < 20:
            return self.say("write a bit more first")
        f = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        f.write(text)
        f.close()
        self.say("Claude is reading it…")
        self.w_check.set_sensitive(False)
        self.w_started = None
        clear(self.w_result)
        self.w_result.append(label("Claude is reading it…", "dim"))

        def done(ok, out, err):
            os.unlink(f.name)
            self.w_check.set_sensitive(True)
            clear(self.w_result)
            try:
                r = json.loads(out)
            except ValueError:
                self.w_result.append(label("The check failed (your text is still here): " + (err or out).strip()[:300], "down", wrap=True))
                return self.say("the check failed")
            self.say(f"saved: {r.get('file', '')}")
            self.worked("write", where)
            if kind == "essay":
                self.w_result.append(label(f"Note {r.get('grade')}  ·  {r.get('score')}/100", "title"))
                for c in r.get("criteria") or []:
                    self.w_result.append(label(c.get("name", ""), "b", wrap=True))
                    self.w_result.append(rich(f"{c.get('level')} — {c.get('comment')}"))
                if r.get("errors"):
                    self.w_result.append(section("mistakes"))
                for e in (r.get("errors") or [])[:25]:
                    self.w_result.append(rich(f"✗ {e.get('wrong')}  →  {e.get('right')}   ({e.get('why')})", "down"))
                for t in r.get("tips") or []:
                    self.w_result.append(rich("▸ " + t, "warn"))
                self.w_result.append(button("open the revised text", lambda: edit_file(r.get("file", "")), None))
                return
            self.w_result.append(label(f"{r.get('score')}/100", "title"))
            self.w_result.append(rich(r.get("feedback", "")))
            for x in r.get("right") or []:
                self.w_result.append(rich("✓ " + x, "up"))
            for x in r.get("missing") or []:
                self.w_result.append(rich("+ " + x, "warn"))
            for w in r.get("wrong") or []:
                self.w_result.append(rich(f"✗ {w.get('said')}  →  {w.get('correct')}", "down"))
            if r.get("cards"):
                self.w_result.append(label(f"{len(r['cards'])} cards added for the gaps", "dim"))

        args = [kind, where, f"--text-file={f.name}", "--json", "--yes"]
        if kind == "essay" and self.w_task.get_text().strip():
            args.append(f"--task={self.w_task.get_text().strip()}")
        learn_async(args, done)

    # --------------------------------------------------------------- tutor --
    def page_tutor(self):
        box = vbox(8)
        top = hbox(8)
        self.c_subject = Gtk.DropDown.new_from_strings(["…"])
        self.c_subject.connect("notify::selected", lambda *_: (self.fill_topics(self.c_subject, self.c_topic, True), self.chat_later()))
        top.append(self.c_subject)
        self.c_topic = topic_dropdown()
        top.append(self.c_topic)
        self.c_mode = Gtk.DropDown.new_from_strings(["Socratic: leads me there", "explain, then check", "quiz me"])
        self.c_topic.connect("notify::selected", lambda *_: self.chat_later())
        self.c_mode.connect("notify::selected", lambda *_: self.chat_later())
        top.append(self.c_mode)
        top.append(button("new chat", self.new_chat, "forget this conversation"))
        top.append(button("cards from it", self.chat_cards, "Claude turns the conversation into cards for the topic"))
        box.append(top)
        self.c_about = ell(label("", "acc"), 90)
        self.c_about.set_visible(False)
        box.append(self.c_about)
        self.c_list = vbox(8)
        self.c_scroll = scrolled(self.c_list)
        box.append(self.c_scroll)
        self.c_ideas = hbox(6)
        for text, msg in (("where do I start?", "Where do I start with this topic? Ask me what I know already."),
                          ("give me an exercise", "Give me one exercise at Matura level and check my answer."),
                          ("quiz me", "Quiz me on this, one question at a time.")):
            self.c_ideas.append(button(text, lambda m=msg: self.send_chat(m), msg))
        box.append(self.c_ideas)
        row = hbox(8)
        self.c_entry = text_view()
        self.c_entry.set_size_request(-1, 70)
        self.c_entry.set_vexpand(False)
        self.c_entry.set_hexpand(True)
        row.append(self.c_entry)
        self.c_send = button("send\nCtrl+⏎", self.send_chat, None, "go big")
        row.append(self.c_send)
        box.append(row)
        self.bubble("ai", "Pick a topic and ask anything, or say \"quiz me\". In Socratic mode I answer with questions that lead "
                    "you there; school subjects in German.")
        return box

    def scroll_chat(self):
        adj = self.c_scroll.get_vadjustment()
        GLib.timeout_add(60, lambda: (adj.set_value(adj.get_upper()), False)[1])

    def bubble(self, who, text):
        b = vbox(0)
        b.add_css_class("bubble")
        b.add_css_class(who)
        lb = label(text, wrap=True)
        lb.set_selectable(True)
        lb.set_max_width_chars(80)
        b.append(lb)
        b.set_halign(Gtk.Align.END if who == "me" else Gtk.Align.START)
        self.c_list.append(b)
        self.scroll_chat()
        return lb

    # every topic and manner has its own conversation, kept in a file: it goes on after the window was closed
    def chats(self):
        try:
            with open(TUTOR, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in d.items() if isinstance(v, dict) and time.time() - v.get("t", 0) < 14 * 86400}  # Claude forgets older sessions

    def chat_keep(self, about, sid, log):
        d = self.chats()
        key = "|".join(about)
        if log:
            d[key] = {"where": about[0], "mode": about[1], "sid": sid, "log": log, "t": time.time(),
                      "file": self.chat_file if self.chat_about == about else d.get(key, {}).get("file"),
                      "name": self.c_about.get_text().removeprefix("about: ") if self.chat_about == about else d.get(key, {}).get("name", "")}
        else:
            d.pop(key, None)
        d = dict(sorted(d.items(), key=lambda kv: -kv[1]["t"])[:30])
        os.makedirs(os.path.dirname(TUTOR), exist_ok=True)
        with open(TUTOR + ".new", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(TUTOR + ".new", TUTOR)

    chat_shown = None  # (where, mode) of what is on the page
    chat_pending = False

    def chat_later(self):
        """After the lists changed (several signals at once): the conversation of what they show now."""
        if not self.chat_pending:
            self.chat_pending = True
            GLib.idle_add(self.chat_follow)

    def chat_follow(self):
        self.chat_pending = False
        where = self.where_of(self.c_subject, self.c_topic)
        if not where:
            return False
        about = (where, ["socratic", "explain", "quiz"][self.c_mode.get_selected()])
        if about == self.chat_shown:
            return False
        if self.chat_file and not self.chat_log:  # a new conversation about a file was just begun
            self.chat_shown = about
            return False
        old = self.chats().get("|".join(about))
        self.chat_shown = about
        self.forget_chat()
        clear(self.c_list)
        self.chat_with((old or {}).get("file"), (old or {}).get("name", ""))
        if not old:
            self.c_ideas.set_visible(True)
            self.bubble("ai", f"{self.name_of(where)}: ask anything, or say \"quiz me\". In Socratic mode I answer with questions that lead "
                        "you there; school subjects in German.")
            return False
        self.chat_sid, self.chat_log, self.chat_about = old["sid"], [tuple(x) for x in old["log"]], about
        self.c_ideas.set_visible(False)
        for who, text in self.chat_log:
            lb = self.bubble(who, text)
            if who == "ai":
                set_rich(lb, text)
        self.c_list.prepend(label(f"— where you left it, {ago(old['t'])} —", "dim", xalign=0.5))
        return False

    def new_chat(self):
        if self.chat_about:
            self.chat_keep(self.chat_about, None, [])
        self.forget_chat()
        where = self.where_of(self.c_subject, self.c_topic)
        self.chat_shown = (where, ["socratic", "explain", "quiz"][self.c_mode.get_selected()]) if where else None
        self.chat_with(None)
        clear(self.c_list)
        self.c_ideas.set_visible(True)
        self.bubble("ai", "New conversation. What shall we look at?")

    def load_tutor(self):
        """The pickers; the first time, the conversation you had last."""
        self.load_pickers()
        if self.chat_shown is None and not self.chat_log and not self.tutor_aimed:
            last = max(self.chats().values(), key=lambda v: v["t"], default=None)
            if last and in_space(last["where"].split("/")[0]):
                self.c_mode.set_selected(["socratic", "explain", "quiz"].index(last["mode"]) if last["mode"] in ("socratic", "explain", "quiz") else 0)
                self.set_where(last["where"], self.c_subject, self.c_topic, True)
        self.tutor_aimed = False

    tutor_aimed = False

    def forget_chat(self):
        self.chat_sid = None
        self.chat_log = []  # a new list: an answer still on its way belongs to the old one
        self.chat_about = None
        self.chat_busy = False
        self.c_send.set_sensitive(True)

    def chat_with(self, path, name=""):
        """The conversation is about a file (the tutor reads it), or about none."""
        self.chat_file = path
        self.c_about.set_text(f"about: {name}" if path else "")
        self.c_about.set_visible(bool(path))

    def send_chat(self, text=None):
        msg = text or tv_text(self.c_entry).strip()
        where = self.where_of(self.c_subject, self.c_topic)
        if not msg or self.chat_busy:
            return
        if not where:
            return self.say("pick a subject first")
        mode = ["socratic", "explain", "quiz"][self.c_mode.get_selected()]
        if self.chat_about and self.chat_about != (where, mode):  # Claude got the topic and the manner with the first message
            self.forget_chat()
            self.c_list.append(label(f"— {self.name_of(where)}, {mode}: a new conversation —", "dim", xalign=0.5))
        self.chat_about = (where, mode)
        if not text:
            self.c_entry.get_buffer().set_text("")
        self.c_ideas.set_visible(False)
        mine = self.bubble("me", msg).get_parent()
        log = self.chat_log
        log.append(("me", msg))
        waiting = self.bubble("ai", "…")
        self.chat_busy = True
        self.c_send.set_sensitive(False)
        args = ["chat", where, f"--mode={mode}"] + ([f"--session={self.chat_sid}"] if self.chat_sid else []) + ([f"--file={self.chat_file}"] if self.chat_file else [])

        about = self.chat_about

        def done(ok, out, err):
            if log is not self.chat_log:  # another conversation is on the page: this one is kept with its answer
                try:
                    r = json.loads(out) if ok else None
                except ValueError:
                    r = None
                if r and r.get("reply"):
                    self.chat_keep(about, r.get("session"), [*log, ("ai", r["reply"])])
                return
            self.chat_busy = False
            self.c_send.set_sensitive(True)
            try:
                r = json.loads(out) if ok else None
            except ValueError:
                r = None
            if not r or not r.get("reply"):
                # nothing of it counts: the question goes back into the field, to send again
                why = complaint(out, err)
                if self.chat_sid and ("no conversation" in why.lower() or "session" in why.lower()):
                    self.chat_sid = None  # Claude has forgotten the old one: the next message begins anew
                waiting.set_text(f"(no answer: {why}) Your message is back in the field: Ctrl+Enter sends it again.")
                if log and log[-1] == ("me", msg):
                    log.pop()
                now = tv_text(self.c_entry).strip()
                self.c_entry.get_buffer().set_text(msg + (f"\n\n{now}" if now and now != msg else ""))
                self.c_list.remove(mine)
                return
            self.chat_sid = r.get("session") or self.chat_sid
            set_rich(waiting, r.get("reply", ""))
            log.append(("ai", r.get("reply", "")))
            self.chat_keep(about, self.chat_sid, log)
            self.worked("tutor", where)
            self.scroll_chat()

        learn_async(args, done, stdin=msg)

    def chat_cards(self):
        where = self.where_of(self.c_subject, self.c_topic)
        if not where or "/" not in where or not self.chat_log:
            return self.say("a topic and a conversation first")
        text = "\n\n".join(f"{'Student' if w == 'me' else 'Tutor'}: {t}" for w, t in self.chat_log)

        self.draft(["cards", "-", where, "8"], "Claude is making cards from the chat…", text)

    # -------------------------------------------------------------- images --
    def page_images(self):
        box = vbox(8)
        top = hbox(8)
        top.append(button("‹ cards", lambda: self.go("cards"), "back to the cards (Esc)"))
        top.append(button("open an image…", self.pick_image, "a diagram, a map, a labelled figure (copied into the subject's images/)", "go"))
        self.im_subject = Gtk.DropDown.new_from_strings(["…"])
        self.im_subject.connect("notify::selected", lambda *_: self.fill_topics(self.im_subject, self.im_topic))
        top.append(self.im_subject)
        self.im_topic = topic_dropdown()
        top.append(self.im_topic)
        box.append(top)
        box.append(label("Drag a box over each label, type what it is, Enter. In review the boxes are covered and you name the orange one.",
                         "dim", wrap=True))
        self.im_area = Gtk.DrawingArea(vexpand=True, hexpand=True)
        self.im_area.add_css_class("panel2")
        self.im_area.set_draw_func(self.draw_image)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.drag_begin)
        drag.connect("drag-update", self.drag_update)
        drag.connect("drag-end", self.drag_end)
        self.im_area.add_controller(drag)
        box.append(self.im_area)
        row = hbox(8)
        self.im_label = Gtk.Entry(placeholder_text="what is in the box you just drew (Enter)", hexpand=True)
        self.im_label.connect("activate", lambda *_: self.label_box())
        row.append(self.im_label)
        row.append(button("undo box", self.undo_box))
        row.append(button("save as cards", self.save_boxes, "write the boxes into the topic file", "go"))
        box.append(row)
        self.im_path, self.im_pix, self.im_boxes, self.im_drag, self.im_pending = None, None, [], None, None
        return box

    def load_images(self):
        self.load_pickers()
        try:
            with open(OCC_NEXT) as f:
                nxt = json.load(f)
            os.unlink(OCC_NEXT)
            self.open_image(nxt["img"])
            self.set_where(nxt["where"], self.im_subject, self.im_topic)
        except (OSError, ValueError, KeyError):
            pass

    def pick_image(self):
        dlg = Gtk.FileDialog(title="an image for image cards")

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            self.open_image(f.get_path())

        dlg.open(self, None, done)

    def open_image(self, path):
        try:
            self.im_pix = GdkPixbuf.Pixbuf.new_from_file(path)
        except GLib.Error as e:
            return self.say(f"cannot open it: {e.message}")
        self.im_path, self.im_boxes, self.im_pending = path, [], None
        self.im_area.queue_draw()
        self.say(os.path.basename(path) + ": drag boxes over the labels")

    def im_geom(self):
        w, h = self.im_area.get_width(), self.im_area.get_height()
        pw, ph = self.im_pix.get_width(), self.im_pix.get_height()
        sc = min(w / pw, h / ph)
        return (w - pw * sc) / 2, (h - ph * sc) / 2, sc

    def draw_image(self, _area, cr, _w, _h):
        if not self.im_pix:
            text_at(cr, 20, 30, "open an image (a diagram, a map) to draw boxes on it", 12)
            return
        x0, y0, sc = self.im_geom()
        cr.save()
        cr.translate(x0, y0)
        cr.scale(sc, sc)
        Gdk.cairo_set_source_pixbuf(cr, self.im_pix, 0, 0)
        cr.paint()
        cr.restore()
        pw, ph = self.im_pix.get_width() * sc, self.im_pix.get_height() * sc
        for b in self.im_boxes + ([self.im_pending] if self.im_pending else []):
            rgb(cr, "acc", 0.55 if b.get("label") else 0.3)
            cr.rectangle(x0 + b["x"] * pw, y0 + b["y"] * ph, b["w"] * pw, b["h"] * ph)
            cr.fill_preserve()
            rgb(cr, "acc")
            cr.set_line_width(2)
            cr.stroke()
            if b.get("label"):
                text_at(cr, x0 + b["x"] * pw + 4, y0 + b["y"] * ph + 15, b["label"], 12, "#000000", True)

    def to_rel(self, x, y):
        x0, y0, sc = self.im_geom()
        return (min(max((x - x0) / (self.im_pix.get_width() * sc), 0), 1), min(max((y - y0) / (self.im_pix.get_height() * sc), 0), 1))

    def drag_begin(self, _g, x, y):
        if self.im_pix:
            self.im_drag = self.to_rel(x, y)

    def drag_update(self, g, dx, dy):
        if not self.im_drag:
            return
        _ok, sx, sy = g.get_start_point()
        a, b = self.im_drag, self.to_rel(sx + dx, sy + dy)
        self.im_pending = {"x": min(a[0], b[0]), "y": min(a[1], b[1]), "w": abs(b[0] - a[0]), "h": abs(b[1] - a[1])}
        self.im_area.queue_draw()

    def drag_end(self, _g, _dx, _dy):
        self.im_drag = None
        if self.im_pending and self.im_pending["w"] > 0.01 and self.im_pending["h"] > 0.01:
            self.im_label.grab_focus()
        else:
            self.im_pending = None
            self.im_area.queue_draw()

    def label_box(self):
        text = self.im_label.get_text().strip()
        if self.im_pending and text:
            self.im_boxes.append(dict(self.im_pending, label=text))
            self.im_pending = None
            self.im_label.set_text("")
            self.im_area.queue_draw()
            self.say(f"{len(self.im_boxes)} box(es); drag the next, or save")

    def undo_box(self):
        if self.im_pending:
            self.im_pending = None
        elif self.im_boxes:
            self.im_boxes.pop()
        self.im_area.queue_draw()

    def save_boxes(self):
        s_, t_ = picked(self.im_subject), picked(self.im_topic)
        if not self.im_path or not self.im_boxes or not s_ or not t_ or t_.startswith("("):
            return self.say("open an image, draw boxes and pick a subject and topic first")
        boxes = self.im_boxes

        def saved():
            self.say(f"{len(boxes)} image cards -> {s_}/{t_}")
            if self.im_boxes is boxes:
                self.im_boxes = []
                self.im_area.queue_draw()

        self.run_then(["occlusions", self.im_path, f"{s_}/{t_}"], saved, lambda _m: None, json.dumps(boxes))

    # -------------------------------------------------------------- topics --
    def page_topics(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=230, vexpand=True, shrink_start_child=False, shrink_end_child=False)
        left = vbox(6)
        self.tp_subjects = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["subjects"])
        self.tp_subjects.connect("row-selected", lambda _lb, row: row and self.fill_topic_list(row.sid))
        left.append(scrolled(self.tp_subjects))
        paned.set_start_child(left)
        right = vbox(8)
        self.tp_title = ell(label("", "title"), 60)
        right.append(self.tp_title)
        head = hbox(6)
        self.tp_filter = Gtk.SearchEntry(placeholder_text="filter topics", hexpand=True)
        self.tp_filter.connect("search-changed", lambda *_: self.tp_sel and self.fill_topic_list(self.tp_sel))
        head.append(self.tp_filter)
        self.tp_vocab = button("vocab from…", lambda: self.tp_sel and self.vocab_from_file(self.tp_sel), "vocabulary cards from a text, a photo or a PDF (none you have already)")
        head.append(self.tp_vocab)
        head.append(button("mixed sheet", lambda: self.tp_sel and self.bg(["sheet", "mixed", self.tp_sel], "Claude is writing a mixed sheet (it opens as a PDF)…"),
                           "tasks over your recent topics, without headings"))
        head.append(button("mock Matura", lambda: self.practice("exam"), "a full exam, timed and marked (Practice)"))
        head.append(menu_button("⋯", "starter cards for what is taught, the topic list", [
            ("starter cards for every taught topic", lambda: self.tp_sel and self.bg(
                ["seed", self.tp_sel, "--yes"], "Claude is writing starter cards for every taught topic without cards…", self.load_topics, self.load_topics),
             "from the curriculum, for each topic class has reached that has no cards yet"),
            ("follow my lessons", lambda: self.tp_sel and self.follow_class(self.tp_sel), "Claude makes the list from what class really does: eduvidual, homework, the school book"),
            ("undo: the list before that", lambda: self.tp_sel and self.run_then(["follow", "undo", self.tp_sel], self.load_topics), None),
            ("edit the topic list", lambda: self.tp_sel and edit_term("edit", self.tp_sel), "topics.md ([matura] marks the pool, - [>] in class now, - [x] taught)")]))
        right.append(head)
        self.tp_list = vbox(4)
        self.tp_scroll = scrolled(self.tp_list)
        right.append(self.tp_scroll)
        paned.set_end_child(right)
        self.tp_sel = None
        self.tp_paned = paned
        return paned

    def load_topics(self):
        self.with_topics(self.fill_subjects)

    def fill_subjects(self):
        if self.stack.get_visible_child_name() != "topics" and self.tp_subjects.get_first_child():
            return
        at = self.tp_scroll.get_vadjustment().get_value()
        clear(self.tp_subjects)
        sel = None
        for s_, rows in self.topics.items():
            ms = [r["m"] for r in rows if r["m"] is not None]
            avg = round(sum(ms) / len(ms)) if ms else None
            row = Gtk.ListBoxRow()
            row.sid = s_
            b = hbox(8)
            b.append(ell(label(s_, hexpand=True), 18))
            due = sum(r["due"] or 0 for r in rows)
            if due:
                b.append(pill(str(due), "acc"))
            b.append(pill("–" if avg is None else f"{avg}%", "" if avg is None else "down" if avg < 50 else "warn" if avg < 80 else "up"))
            row.set_child(b)
            self.tp_subjects.append(row)
            if sel is None or s_ == self.tp_keep:
                sel = row
        if sel:
            self.tp_subjects.select_row(sel)
            GLib.timeout_add(50, lambda: (self.tp_scroll.get_vadjustment().set_value(at), False)[1])  # where you were

    tp_keep = None

    def fill_topic_list(self, s_):
        self.tp_sel = self.tp_keep = s_
        rows = self.topics.get(s_, [])
        ms = [r["m"] for r in rows if r["m"] is not None]
        taught = sum(1 for r in rows if r.get("cls"))
        self.tp_title.set_text(f"{s_}  " + (f"· {round(sum(ms) / len(ms))}% · {len(ms)}/{len(rows)} started" if ms else f"· {len(rows)} topics")
                               + (f" · {taught} taught" if taught else ""))
        self.tp_vocab.set_visible(s_ in LANGS)
        q = fold(self.tp_filter.get_text())
        clear(self.tp_list)
        for r in rows:
            if q and q not in fold(r["name"] + " " + r["slug"]):
                continue
            row = hbox(8)
            row.add_css_class("planrow")
            info = vbox(0, hexpand=True)
            name = ell(label(r["name"], "b"), 60)
            name.set_tooltip_text(r["name"])
            info.append(name)
            sub = ("Matura · " if r["matura"] else "") + f"{r['cards'] or 0} cards" + (f" · {r['due']} due" if r["due"] else "")
            if r.get("again"):
                sub += " · blurt again now" if r["again"] <= time.time() else " · again " + time.strftime("%d.%m", time.localtime(r["again"]))
            info.append(ell(label(sub, "dim"), 60))
            row.append(info)
            lb = Gtk.LevelBar(min_value=0, max_value=100, value=r["m"] or 0, valign=Gtk.Align.CENTER)
            lb.set_size_request(60, 8)
            if not self.narrow:  # the number says it too
                row.append(lb)
            pc = label("–" if r["m"] is None else f"{r['m']}%", "dim" if r["m"] is None else "down" if r["m"] < 50 else "warn" if r["m"] < 80 else "up", xalign=1)
            pc.set_width_chars(4)
            row.append(pc)
            nxt, text, tip = CLS_NEXT[r.get("cls") or ""]
            cb = button(text, lambda w=f"{s_}/{r['slug']}", nxt=nxt: self.run_then(["class", w, nxt], self.load_topics), tip,
                        "on" if r.get("cls") == "now" else "dim" if not r.get("cls") else "")
            cb.set_size_request(86, -1)
            row.append(cb)
            w = f"{s_}/{r['slug']}"
            first = (("cards", lambda w=w: self.start_review(w), "review its cards") if r["cards"] else
                     ("seed", lambda w=w: self.draft(["seed", w], f"Claude is writing starter cards for {w}…"),
                      "no cards yet: starter cards from the curriculum (check them against class)"))
            for text, cb, tip in (first,
                                  ("blurt", lambda w=w: self.goto_write(w), "write what you remember"),
                                  *([] if self.narrow else [("tutor", lambda w=w: self.goto_tutor(w), "chat about it")])):
                row.append(button(text, cb, tip))
            row.append(menu_button("⋯", "more cards, cram, pretest, practice sheet, resources, the topic file", [
                *([("ask the tutor", lambda w=w: self.goto_tutor(w), None)] if self.narrow else []),
                ("write a card…", lambda w=w: (self.go("cards"), self.new_card(w)), None),
                ("cards from a file…", lambda w=w: self.cards_from_file(w), "a PDF, notes, a photo"),
                ("image cards…", lambda w=w: (self.go("images"), self.set_where(w, self.im_subject, self.im_topic)), "boxes over a diagram"),
                ("starter cards (curriculum)", lambda w=w: self.draft(["seed", w], f"Claude is writing starter cards for {w}…"), None),
                ("pretest: guess before reading", lambda w=w: self.practice("pretest", w), None),
                ("cram: every card, due or not", lambda w=w: self.start_review(w, True), None),
                ("practice sheet (PDF)", lambda w=w: self.bg(["sheet", w], "Claude is writing the sheet (it opens as a PDF)…"), None),
                ("find resources", lambda w=w: self.bg(["find", w], "Claude is searching…"), None),
                ("edit the topic file", lambda w=w: edit_term("edit", w), None)]))
            self.tp_list.append(row)

    def follow_class(self, s_):
        self.say(f"Claude is going through what {s_} is doing…")

        def done(ok, out, err):
            if not ok:
                return self.say((err or out).strip().replace("learn: ", "").splitlines()[-1][:250])
            r = json.loads(out.strip().splitlines()[-1])
            self.say(f"{s_}: {len(r['new'])} new topics, {len(r['gone'])} gone. {r['say']}")
            self.status.set_tooltip_text(r["say"])
            if self.stack.get_visible_child_name() == "topics":
                self.load_topics()

        learn_async(["follow", s_, "--json"], done)

    def vocab_from_file(self, subject):
        dlg = Gtk.FileDialog(title=f"vocabulary for {subject} from… (a text, a photo, a PDF)")

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            self.bg(["vocab", subject, f.get_path()], "Claude is picking the words…", self.load_topics)

        dlg.open(self, None, done)

    def goto_tutor(self, where):
        self.need_space(where)
        self.tutor_aimed = True  # this topic, not the last conversation
        self.go("tutor")
        self.set_where(where, self.c_subject, self.c_topic, True)
        self.c_entry.grab_focus()

    def cards_from_file(self, where):
        dlg = Gtk.FileDialog(title=f"cards for {where} from… (PDF, notes, a photo)")

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            self.draft(["cards", f.get_path(), where], f"Claude is making cards for {where}…")

        dlg.open(self, None, done)

    # --------------------------------------------------------------- cards --
    def page_cards(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, position=600, vexpand=True, shrink_start_child=False, shrink_end_child=False)
        left = vbox(6)
        top = hbox(6)
        self.cb_q = Gtk.SearchEntry(placeholder_text="search front, back, topic", hexpand=True)
        self.cb_q.connect("search-changed", lambda *_: self.fill_cards())
        top.append(self.cb_q)
        self.cb_filter = Gtk.DropDown.new_from_strings(["all", "due", "new", "leeches", "suspended", "explain", "typed", "image"])
        self.cb_filter.connect("notify::selected", lambda *_: self.fill_cards())
        top.append(self.cb_filter)
        self.cb_subject = Gtk.DropDown.new_from_strings(["all subjects"])
        self.cb_subject._items = ["all subjects"]
        self.cb_subject.connect("notify::selected", lambda *_: self.fill_cards())
        top.append(self.cb_subject)
        left.append(top)
        bar = hbox(6)
        self.cb_count = label("", "dim", hexpand=True)
        bar.append(self.cb_count)
        self.cb_drafts = button("drafts", lambda: self.go("draft"), "cards Claude drafted: look at them, keep the good ones", "go")
        self.cb_drafts.set_visible(False)
        bar.append(self.cb_drafts)
        bar.append(self.new_card_button())
        bar.append(button("image cards…", lambda: self.go("images"), "boxes over a diagram's labels become cards"))
        left.append(bar)
        # a list view: rows are made only for what is on screen, so every card can be in it
        self.cb_store = Gio.ListStore(item_type=CardItem)
        self.cb_sel = Gtk.SingleSelection(model=self.cb_store, autoselect=False, can_unselect=True)
        self.cb_sel.connect("notify::selected-item", lambda sel, _p: not self.cb_filling and sel.get_selected_item() and self.show_card(sel.get_selected_item().card))
        fac = Gtk.SignalListItemFactory()
        fac.connect("setup", self.card_row_setup)
        fac.connect("bind", self.card_row_bind)
        self.cb_list = Gtk.ListView(model=self.cb_sel, factory=fac)
        self.cb_none = label("", "dim", wrap=True)
        left.append(self.cb_none)
        left.append(scrolled(self.cb_list))
        paned.set_start_child(left)
        self.cb_detail = vbox(10)
        self.cb_detail.add_css_class("panel2")
        self.cb_detail.append(label("Pick a card: its answer, how often you knew it, its file. The arrow keys go down the list.", "dim", wrap=True))
        paned.set_end_child(scrolled(self.cb_detail))
        self.cb_all = []
        self.cb_paned = paned
        return paned

    def new_card_button(self):
        mb = Gtk.MenuButton(label="+ card", tooltip_text="write a card into a topic file")
        self.nc_button = mb
        pop = Gtk.Popover()
        b = padded(vbox(6))
        self.nc_subject = Gtk.DropDown.new_from_strings(["…"])
        self.nc_subject.connect("notify::selected", lambda *_: self.fill_topics(self.nc_subject, self.nc_topic))
        self.nc_topic = topic_dropdown()
        kinds = [("basic", "::", "question"), ("both ways", ":::", "word"), ("typed answer", "::=", "word"), ("explain", "::?", "question")]
        kind = Gtk.DropDown.new_from_strings([k[0] for k in kinds])
        kind.set_tooltip_text("both ways: also asked from the back · typed: you write it, spelling counts · explain: Claude marks your words")
        self.nc_front = Gtk.Entry(placeholder_text="front: the question", width_chars=44)
        back = Gtk.Entry(placeholder_text="back: the answer ($x^2$ for maths), Enter adds")

        def add(*_):
            where = self.where_of(self.nc_subject, self.nc_topic)
            f, k = self.nc_front.get_text().strip(), back.get_text().strip()
            if not where or "/" not in where or not f or not k:
                return self.say("a topic, a front and a back")
            def added():
                self.say(f"added to {self.name_of(where)}: the next one, or Esc")
                if self.nc_front.get_text().strip() == f and back.get_text().strip() == k:
                    self.nc_front.set_text("")
                    back.set_text("")
                self.nc_front.grab_focus()
                if self.stack.get_visible_child_name() == "cards":
                    self.load_cards()

            self.run_then(["add", where, f"{f} {kinds[kind.get_selected()][1]} {k}"], added, lambda _m: None)

        self.nc_front.connect("activate", lambda *_: back.grab_focus())
        back.connect("activate", add)
        for w in (self.nc_subject, self.nc_topic, kind, self.nc_front, back, button("add", add, None, "go")):
            b.append(w)
        pop.set_child(b)
        pop.connect("show", lambda *_: self.nc_front.grab_focus())
        mb.set_popover(pop)
        return mb

    def new_card(self, where=None):
        """Open the + card form, for a topic."""
        if where:
            self.set_where(where, self.nc_subject, self.nc_topic)
        GLib.timeout_add(250, lambda: (self.nc_button.popup(), False)[1])  # once the page shows

    def load_cards(self):
        self.draft_button()
        self.load_pickers()

        def done(d):
            self.cb_all = d or []
            set_strings(self.cb_subject, ["all subjects"] + sorted({c["subject"] for c in self.cb_all}))
            self.fill_cards()

        json_async(["cards"], done)

    def fill_cards(self):
        q = fold(self.cb_q.get_text())
        f = ["all", "due", "new", "leeches", "suspended", "explain", "typed", "image"][self.cb_filter.get_selected()]
        subj = picked(self.cb_subject)
        now = time.time()
        sel = []
        for c in self.cb_all:
            if subj and subj != "all subjects" and c["subject"] != subj:
                continue
            if f == "due" and not (c["due"] and c["due"] <= now and not c["susp"]):
                continue
            if f == "new" and c["reps"]:
                continue
            if f == "leeches" and c["lapses"] < 4:
                continue
            if f == "suspended" and not c["susp"]:
                continue
            if f in ("explain", "typed", "image") and c["kind"] != f:
                continue
            if q and q not in c.setdefault("_q", fold(c["front"] + c["back"] + c["topic"])):
                continue
            sel.append(c)
        self.cb_count.set_text(f"{len(sel)} of {len(self.cb_all)} cards")
        self.cb_none.set_visible(not sel)
        self.cb_none.set_text("No card matches: another word, or all kinds and subjects." if self.cb_all else
                              "No cards yet. + card writes one; Topics › seed makes starter cards for a topic; + lesson on Today turns your notes into some.")
        self.cb_filling = True
        self.cb_store.splice(0, self.cb_store.get_n_items(), [CardItem(c) for c in sel])
        at = next((i for i, c in enumerate(sel) if c["id"] == self.cb_shown), Gtk.INVALID_LIST_POSITION)
        self.cb_sel.set_selected(at)
        self.cb_filling = False
        if at != Gtk.INVALID_LIST_POSITION:
            self.show_card(sel[at])  # its details again, as they are now

    cb_filling = False

    def card_row_setup(self, _f, item):
        b = hbox(8)
        state, leech = pill(""), pill("leech", "down")
        state.set_size_request(54, -1)  # every row's text starts in the same place
        state.set_xalign(0.5)
        info = vbox(0, hexpand=True)
        front, where = ell(label("")), ell(label("", "dim"))
        front.set_margin_top(2)
        info.append(front)
        info.append(where)
        for w in (state, leech, info):
            b.append(w)
        item.set_child(b)

    def card_row_bind(self, _f, item):
        c, state = item.get_item().card, item.get_child().get_first_child()
        leech = state.get_next_sibling()
        front = leech.get_next_sibling().get_first_child()
        where = front.get_next_sibling()
        for cls in ("acc", "warn"):
            state.remove_css_class(cls)
        if c["susp"]:
            text, cls = "off", ""
        elif not c["reps"]:
            text, cls = "new", "acc"
        elif c["due"] <= time.time():
            text, cls = "due", "warn"
        else:
            text, cls = time.strftime("%d.%m", time.localtime(c["due"])), ""
        state.set_text(text)
        if cls:
            state.add_css_class(cls)
        leech.set_visible(c["lapses"] >= 4)
        front.set_text(c["pfront"] if c["kind"] != "image" else "[image] " + c["back"])
        where.set_text(f"{c['subject']} › {c['topic']}  ·  {c['kind']}")

    cb_shown = None

    def show_card(self, c):
        self.cb_shown = c["id"]
        clear(self.cb_detail)
        self.cb_detail.append(label(f"{c['subject'].upper()} › {c['topic']}" + (f" › {c['section']}" if c["section"] else ""), "crumb"))
        self.cb_detail.append(rich(c["front"] if c["kind"] != "image" else "image card", "front"))
        self.cb_detail.append(Gtk.Separator())
        self.cb_detail.append(rich(c["back"], "answer"))
        facts = [f"kind {c['kind']}", f"reviews {c['reps']}", f"forgotten {c['lapses']}×"]
        if c["stab"]:
            facts.append(f"stability {c['stab']} d")
        if c["due"]:
            facts.append("due " + time.strftime("%d.%m.%Y %H:%M", time.localtime(c["due"])))
        self.cb_detail.append(label("  ·  ".join(facts), "dim", wrap=True))
        bar = hbox(6)
        bar.append(button("edit", lambda: edit_file(c["file"], c["line"]), "its line in the topic file"))
        bar.append(button("unsuspend" if c["susp"] else "suspend", lambda: self.run_then(["unsuspend" if c["susp"] else "suspend", c["id"]], self.load_cards),
                          "set aside: it stays out of reviews"))
        bar.append(button("review its topic", lambda: self.start_review(f"{c['subject']}/{c['topic']}"), None))
        if c["lapses"] >= 4:
            bar.append(button("fix leeches", lambda: term("leeches", "fix"), "Claude rewrites the cards that keep failing"))
        self.cb_detail.append(bar)

    # -------------------------------------------------------------- grades --
    def page_grades(self):
        box = vbox(10)
        self.gr_tiles = Tiles()
        box.append(self.gr_tiles)
        cols = Gtk.Box(spacing=14, vexpand=True)
        self.gr_list = vbox(6)
        cols.append(scrolled(self.gr_list, hexpand=True))
        side = vbox(8)
        side.set_size_request(340, -1)
        add = vbox(6)
        add.add_css_class("panel2")
        add.append(section("add a mark"))
        self.gr_subject = Gtk.DropDown.new_from_strings(["…"])
        self.gr_grade = Gtk.DropDown.new_from_strings(["1 Sehr gut", "2 Gut", "3 Befriedigend", "4 Genügend", "5 Nicht genügend"])
        self.gr_what = Gtk.Entry(placeholder_text="what: SA 1, Test, Mitarbeit, Referat…")
        wrow = hbox(6)
        wrow.append(label("counts", "dim"))
        self.gr_weight = Gtk.SpinButton.new_with_range(0.5, 5, 0.5)
        self.gr_weight.set_value(1)
        wrow.append(self.gr_weight)
        wrow.append(label("× (a Schularbeit: 2)", "dim"))
        for w in (self.gr_subject, self.gr_grade, self.gr_what, wrow):
            add.append(w)
        add.append(button("add", self.add_mark, None, "go"))
        side.append(add)
        need = vbox(6)
        need.add_css_class("panel2")
        need.append(section("what does the next one need?"))
        self.gr_nsubject = Gtk.DropDown.new_from_strings(["…"])
        self.gr_target = Gtk.DropDown.new_from_strings(["for a 1 (Ø ≤ 1.5)", "for a 2 (Ø ≤ 2.5)", "for a 3 (Ø ≤ 3.5)", "for a 4 (Ø ≤ 4.5)"])
        self.gr_target.set_selected(1)
        nrow = hbox(6)
        nrow.append(label("it counts", "dim"))
        self.gr_nweight = Gtk.SpinButton.new_with_range(0.5, 5, 0.5)
        self.gr_nweight.set_value(2)
        nrow.append(self.gr_nweight)
        nrow.append(label("×", "dim"))
        self.gr_need = label("", "title", wrap=True)
        self.gr_nsubject.connect("notify::selected", lambda *_: self.calc_need())
        self.gr_target.connect("notify::selected", lambda *_: self.calc_need())
        self.gr_nweight.connect("value-changed", lambda *_: self.calc_need())
        for w in (self.gr_nsubject, self.gr_target, nrow, self.gr_need):
            need.append(w)
        side.append(need)
        cols.append(scrolled(side, propagate_natural_width=True))  # a low window scrolls the forms, the page stays as it is
        box.append(cols)
        return box

    def load_grades(self):
        json_async(["marks"], self.fill_grades, self.say)

    def fill_grades(self, d):
        self.marks, earlier = d["marks"], d.get("earlier") or {}
        set_strings(self.gr_subject, d["subjects"])
        set_strings(self.gr_nsubject, list(self.marks) or ["(no marks yet)"])
        clear(self.gr_tiles)
        avgs = [m["avg"] for m in self.marks.values() if m["avg"]]
        self.gr_tiles.append(tile("average", f"{sum(avgs) / len(avgs):.2f}" if avgs else "–", f"over {len(avgs)} subjects"))
        ranked = sorted((kv for kv in self.marks.items() if kv[1]["avg"]), key=lambda kv: kv[1]["avg"])
        self.gr_tiles.append(tile("best", ranked[0][0] if ranked else "–", f"Ø {ranked[0][1]['avg']:.2f}" if ranked else "", "up"))
        self.gr_tiles.append(tile("needs work", ranked[-1][0] if ranked else "–", f"Ø {ranked[-1][1]['avg']:.2f}" if ranked else "",
                                  "down" if ranked and ranked[-1][1]["avg"] >= 3.5 else "warn"))
        self.gr_tiles.append(tile("marks", str(sum(len(m["entries"]) for m in self.marks.values())), f"in {d['year']}" if d.get("year") else "entered"))
        clear(self.gr_list)
        if not self.marks:
            self.gr_list.append(self.panel("", label(f"No marks yet in {d.get('year', 'this school year')}", "b"), label(
                "Add your Schularbeiten and tests on the right: the average per subject, and what the next one needs.", "dim", wrap=True)))
        for s_, m in sorted(self.marks.items(), key=lambda kv: -(kv[1]["avg"] or 0)):
            row = vbox(6)
            row.add_css_class("planrow")
            h = hbox(8)
            avg = m["avg"] or 0
            h.append(label(s_, "b", hexpand=True))
            h.append(pill(f"Ø {avg:.2f}", "up" if avg < 2.5 else "warn" if avg < 3.5 else "down"))
            row.append(h)
            es = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=12, column_spacing=6, row_spacing=6)
            for i, e in enumerate(m["entries"], 1):
                t = f"{e['grade']}" + (f" ×{e['weight']:g}" if e.get("weight", 1) != 1 else "") + (f"  {e.get('what')}" if e.get("what") else "")
                es.append(menu_button(t, time.strftime("entered %d.%m.%Y", time.localtime(e["t"])), [
                    ("remove this mark", lambda s_=s_, i=i: self.run_then(["marks", "rm", s_, str(i)], self.load_grades), None)]))
            row.append(es)
            self.gr_list.append(row)
        if earlier:
            self.gr_list.append(section("the years before"))
            self.gr_list.append(label("  ·  ".join(f"{s_} Ø {avg:.2f}" for s_, avg in sorted(earlier.items())), "dim", wrap=True))
        self.calc_need()

    def add_mark(self):
        s_ = picked(self.gr_subject)
        if not s_:
            return
        self.run_then(["marks", "add", s_, str(self.gr_grade.get_selected() + 1), self.gr_what.get_text().strip(),
                       f"{self.gr_weight.get_value():g}"], self.load_grades)
        self.gr_what.set_text("")

    def calc_need(self):
        s_ = picked(self.gr_nsubject)
        if not s_ or s_ not in self.marks:
            return self.gr_need.set_text("")
        m = self.marks[s_]
        target = [1.5, 2.5, 3.5, 4.5][self.gr_target.get_selected()]
        w = self.gr_nweight.get_value()
        total = sum(e["grade"] * e.get("weight", 1) for e in m["entries"])
        n = (target * (m["weight"] + w) - total) / w
        self.gr_need.set_text(f"a {int(n + 1e-9)} or better" if 1 - 1e-9 <= n < 5 else "safe, even with a 5" if n >= 5 else "not with one mark")

    # ------------------------------------------------------------- library --
    def page_library(self):
        box = vbox(8)
        top = hbox(6)
        self.lb_q = Gtk.SearchEntry(placeholder_text="search", hexpand=True)
        self.lb_q.connect("search-changed", lambda *_: self.fill_library())
        top.append(self.lb_q)
        self.lb_kind = Gtk.DropDown.new_from_strings(["everything", "sheets", "exams", "essays", "blurts", "notes", "resources", "coach"])
        self.lb_kind.connect("notify::selected", lambda *_: self.fill_library())
        top.append(self.lb_kind)
        self.lb_subject = Gtk.DropDown.new_from_strings(["all subjects"])
        self.lb_subject._items = ["all subjects"]
        self.lb_subject.connect("notify::selected", lambda *_: self.fill_library())
        top.append(self.lb_subject)
        top.append(button("open the folder", lambda: subprocess.Popen(["xdg-open", ROOT], start_new_session=True), ROOT))
        box.append(top)
        self.lb_list = vbox(4)
        box.append(scrolled(self.lb_list))
        self.lb_all = []
        return box

    def load_library(self):
        def done(d):
            self.lb_all = d or []
            set_strings(self.lb_subject, ["all subjects"] + sorted({e["subject"] for e in self.lb_all if e["subject"]}))
            self.fill_library()

        json_async(["library"], done)

    def fill_library(self):
        q = fold(self.lb_q.get_text())
        k = ["everything", "sheets", "exams", "essays", "blurts", "notes", "resources", "coach"][self.lb_kind.get_selected()]
        subj = picked(self.lb_subject)
        clear(self.lb_list)
        n = 0
        for e in self.lb_all:
            if k != "everything" and e["kind"] != k:
                continue
            if subj and subj != "all subjects" and e["subject"] != subj:
                continue
            if q and q not in fold(e["name"] + e["subject"]):
                continue
            n += 1
            if n > 300:
                break
            row = hbox(8)
            row.add_css_class("planrow")
            row.append(pill(e["kind"], {"exams": "down", "sheets": "acc", "essays": "warn"}.get(e["kind"], "")))
            info = vbox(0, hexpand=True)
            info.append(ell(label(os.path.splitext(e["name"])[0]), 80))
            info.append(label("  ·  ".join(x for x in (e["subject"], ago(e["t"])) if x), "dim"))
            row.append(info)
            path = e["path"]
            if path.endswith(".pdf"):
                row.append(button("open", lambda p=path: subprocess.Popen(["xdg-open", p], start_new_session=True), "the PDF"))
            else:
                row.append(button("open", lambda p=path: edit_file(p), "in the editor"))
            self.lb_list.append(row)
        if not n:
            self.lb_list.append(label("nothing matches" if self.lb_all else "nothing yet: sheets, mock exams, essays and blurts land here", "dim"))


class CardItem(GObject.Object):
    """A card in the Cards page's list."""

    def __init__(self, card):
        super().__init__()
        self.card = card


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.learn", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def do_command_line(self, cl):
        """learn app [page]: also in a window that is open already (a second start hands its page over)."""
        page = (cl.get_arguments()[1:] or [None])[0]
        win = self.get_active_window()
        if win is None:
            start_css(app_css)
            win = Window(self, page or "today")
        elif page:
            win.go(page)
        win.present()
        return 0


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
