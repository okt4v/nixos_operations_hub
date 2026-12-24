#!/usr/bin/env python3
"""settings-app: the machine by click, in a normal window (GTK 4). Super+Shift+W.

The pages down the left (PAGES): theme, effects, fonts; bar and panel, widgets; now, day,
updates, features; apps; help. Each is made of groups, two columns of them where the window is
wide enough. It shows what `settings json` says and every click runs `settings do ...`, the same
as the command line (theme, font, look, defaults, apps, feature, ...); then it reads the state
again, and stays where it was (scroll and keyboard focus). The find box looks through every row
of every page and shows the rows themselves, to switch right there. Escape: out of the find
box, then closes; Super+Shift+W again while it has focus too.
"""

import json
import os
import shutil
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from hubgtk import (  # noqa: E402
    Sidebar, button, clear, close_on_escape, ell, fit, hbox, in_thread, label, on_width, page_keys, run_async, section,
    slider, start_css, tool, vbox)

SETTINGS = tool("settings")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "hub")
PAGE = os.path.join(STATE, "settings-page")
WALLS = os.path.expanduser("~/med/img/wall")
# the pages: id, sign, name, the group it starts, what for
PAGES = [
    ("look", "◐", "Theme", "look", "palette, wallpaper, whole themes"),
    ("effects", "✦", "Effects", "", "blur, shadows, corners, the terminal, lock screen"),
    ("fonts", "A", "Fonts", "", "the interface and the terminal"),
    ("desktop", "▭", "Bar and panel", "desktop", "what the bar shows, the popups, muted apps"),
    ("widgets", "▦", "Widgets", "", "the wallpaper of empty workspaces"),
    ("system", "◉", "Now", "system", "quiet, night light, power, mode, health"),
    ("day", "☀", "Day", "", "what offers itself: morning, sessions, breaks, evening"),
    ("updates", "↻", "Updates", "", "this machine and the repo"),
    ("features", "☑", "Features", "", "the optional parts of the system"),
    ("apps", "▣", "Apps", "apps", "what opens what, and apps to install"),
    ("help", "?", "Help", "help", "the docs, steps still open"),
]
TABS = ["look", "effects", "fonts", "desktop", "widgets", "system", "day", "updates", "features", "apps", "help"]
# what `settings json <tab>` a page needs
DATA = {"effects": "look", "fonts": "look", "widgets": "desktop", "day": "system", "updates": "system", "features": "system"}
WIDE = 900  # two columns from this width on

# the `look` switches of the desktop tab: key, label, tooltip
DESKTOP = [
    ("logo", "the ophub logo at the bar's left end", "a click opens the hub menu, a right click this window"),
    ("compact", "tidy bar: one status button, the rest folded", "network, sound, battery in one button; cpu and the tray in drawers"),
    ("onebar", "several screens: the full bar on one", "the leftmost screen gets the whole bar, the others only workspaces, clock and recording; saves the battery"),
    ("quick", "side panel: quick settings", "wifi, bluetooth, volume, brightness, power, night light, dnd, stay awake"),
    ("notifs", "side panel: notifications, by app", "their buttons, dismiss one, an app's or all"),
    ("media", "what plays, in the bar and the panel", "play/pause, next, previous"),
    ("calendar", "a click on the date: month and agenda", "the bar's date opens a month, the weather and your events"),
    ("overview", "Super+X: every window at once", "all windows as cards; a click or its number goes there"),
    ("osd", "level popup on the volume and brightness keys", "a small bar that shows the new level for a moment"),
    ("wsicons", "app icons on the bar's workspaces", "each workspace button shows the icons of its windows"),
    ("vault", "\"vlt\" in the bar while the vault is open", "a click on it closes the vault"),
    ("updates", "\"update\" in the bar when the repo is ahead", "it only looks (every hour); nothing updates until you click"),
    ("exams", "the next test in the bar", "from a week before: the subject and the days left; a click opens the Planner"),
    ("lessons", "school mode offered at the first lesson", "a notification from the timetable; nothing switches unless you click it"),
    ("pickers", "Super+C clipboard history, Super+. emoji", "menus to paste something copied earlier, or an emoji"),
    ("search", "search box in this window", "the find box at the top of this window"),
]


# what each default-app role opens
ROLES = {
    "browser": "opens links (web pages) from every app", "mail": "opens mailto: links (write a mail)",
    "pdf": "opens PDF files", "image": "opens pictures", "video": "plays video files", "audio": "plays music and sound files",
    "text": "opens plain text files", "files": "opens folders (the file manager)",
}


def esc(s):
    return GLib.markup_escape_text(str(s))


def css(p):
    return f"""
    .rowsub, .rowsub label {{ color: {p['mute']}; font-size: 0.86em; }}
    .setrow {{ padding: 3px 0; }}
    .content {{ padding: 14px 18px; }}
    """


def words(w):
    """Everything written in a widget and in the ones inside it, tooltips too, in lower case."""
    out = [w.get_tooltip_text() or ""]
    if isinstance(w, Gtk.Label):
        out.append(w.get_text())
    c = w.get_first_child()
    while c is not None:
        out.append(words(c))
        c = c.get_next_sibling()
    return " ".join(out).lower()


def kids(w):
    c = w.get_first_child()
    while c is not None:
        yield c
        c = c.get_next_sibling()


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Settings")
        fit(self, 1120, 780)
        self.s = {}
        self.busy = False      # while the pages are built, their signals do nothing
        self.working = 0
        self.wide = True
        self.page = "look"
        self.have = set()      # the tabs of `settings json` read so far
        self.health = None     # what `health` said: a line each

        outer = hbox(0)
        outer.add_css_class("main")
        self.set_child(outer)
        self.side = Sidebar("SETTINGS", PAGES, self.go, {t: f"^{n + 1}" for n, t in enumerate(TABS[:9])})
        outer.append(self.side)

        main = vbox(10, css_classes=["content"], hexpand=True)
        outer.append(main)
        top = hbox(10)
        self.title = label("", "title")
        self.sub = ell(label("", "subtitle"), 60)
        self.sub.set_valign(Gtk.Align.CENTER)
        top.append(self.title)
        top.append(self.sub)
        self.search = Gtk.SearchEntry(width_request=300, placeholder_text="find: blur, browser, night…",
                                      tooltip_text="the rows that have these words, from every page (Ctrl+F); Escape empties it")
        self.search.connect("search-changed", self.on_search)
        self.search.connect("activate", lambda *_: self.body.child_focus(Gtk.DirectionType.TAB_FORWARD))
        self.search.connect("stop-search", lambda *_: self.leave_search())
        top.append(self.search)
        main.append(top)

        self.body = vbox(10)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=self.body)
        main.append(self.scroll)

        # a long complaint is shortened (all of it on pointing), it must not widen the window
        self.status = ell(label("", "status"), 70)
        self.status.set_visible(False)
        main.append(self.status)
        # picked apps and features wait for a switch: said on every page until it ran
        self.apply = hbox(10, visible=False, css_classes=["panel2"])
        self.apply.append(label("apps or features picked here wait for a switch", hexpand=True, wrap=True))
        self.apply.append(button("Apply", lambda: run_async([SETTINGS, "apply"]), "runs hub switch in a terminal (it asks for your password)", "go"))
        main.append(self.apply)
        page_keys(self, lambda: (TABS, self.page), self.show_page, lambda: self.search)
        on_width(self, self.on_size)
        self.started = False

        self.goto_saved_page()
        run_async([SETTINGS, "doctor"], lambda *_: self.load())  # the setup steps take a moment

    # ---- state and actions ----
    def load(self):
        """The state the page needs (all of it took a second of CPU after every click)."""
        if self.finding():
            run_async([SETTINGS, "json"], lambda ok, out, err: self.loaded(None, out, err))
            return
        tab = DATA.get(self.page, self.page)
        run_async([SETTINGS, "json", tab], lambda ok, out, err: self.loaded(tab, out, err))

    def loaded(self, tab, out, err):
        try:
            new = json.loads(out)
        except json.JSONDecodeError:
            self.say(f"settings json: {err.strip() or 'nothing readable'}")
            return
        if "sys" in new and not new["sys"].get("fonts"):  # `json system` leaves the fonts out
            new["sys"] = {**self.s.get("sys", {}), **{k: v for k, v in new["sys"].items() if v != []}}
        self.s.update(new)
        self.have |= {"look", "desktop", "system", "apps", "help"} if tab is None else {tab}
        self.build()

    def act(self, *args):
        """`settings do ...` in the background, then the state again."""
        if self.busy:
            return
        self.working += 1
        self.say("working…")

        def done(ok, out, err):
            self.working -= 1
            self.say("" if ok else (err.strip() or out.strip() or "that did not work")[:200])
            if not self.working:  # after several quick clicks: the state once, not one state per click behind them
                self.load()

        run_async([SETTINGS, "do", *args], done)

    def spawn(self, *cmd):
        """Something that opens its own window (docs, widgets app)."""
        run_async(list(cmd))

    def say(self, msg):
        self.status.set_text(msg)
        self.status.set_visible(bool(msg))
        self.status.set_tooltip_text(msg or None)

    # ---- pages and the find box ----
    def goto_saved_page(self):
        try:
            with open(PAGE) as f:
                page = f.read().strip()
        except OSError:
            page = "look"
        self.show_page(page if page in TABS else "look")

    def show_page(self, page):
        self.side.select(page)
        self.go(page)

    def go(self, page):
        self.page = page
        if self.finding():
            self.search.set_text("")
        self.scroll.get_vadjustment().set_value(0)
        os.makedirs(STATE, exist_ok=True)
        with open(PAGE, "w") as f:
            f.write(page + "\n")
        if DATA.get(page, page) in self.have:  # at once, with what is known; the news follows
            self.build()
        self.load()
        if page == "system" and self.health is None:
            self.health = []
            run_async([tool("health")], self.on_health)

    def on_health(self, ok, out, err):
        self.health = [x for x in out.splitlines() if x.strip()]
        if self.page == "system" and "system" in self.have:
            self.build()

    def on_size(self, width):
        self.side.thin(width < 700)
        if (width >= WIDE) != self.wide:
            self.wide = width >= WIDE
            if self.have:
                self.build()

    def finding(self):
        return self.search.get_visible() and len(self.search.get_text().strip()) >= 2

    def on_search(self, *_):
        if self.finding() and len(self.have) < 5:
            self.load()  # every page's state, the first time
        elif self.have:
            self.build()

    def leave_search(self):
        if self.search.get_text():
            self.search.set_text("")
        self.set_focus(None)

    # ---- building blocks ----
    def group(self, title, sub=None, right=False):
        """A part of a page: its heading (as in the other apps), then a soft panel for what follows.
        right: in the second column, where the window is wide enough for one."""
        whole = vbox(6)
        head = hbox(10)
        head.append(section(title))
        if sub:
            head.append(ell(label(sub, "dim"), 60))
        whole.append(head)
        box = vbox(6)
        box.add_css_class("panel2")
        whole.append(box)
        whole.box, whole.name = box, f"{title} {sub or ''}".lower()
        self.cols[1 if right and self.wide and not self.finding() else 0].append(whole)
        return box

    def row(self, text, sub=None, *ws):
        """A line of a group: what it is, what it does below it, its widget at the right."""
        row = hbox(12, css_classes=["setrow"])
        col = vbox(0, hexpand=True, valign=Gtk.Align.CENTER)
        col.append(label(text, wrap=True))
        if sub:
            col.append(label(sub, "rowsub", wrap=True))
        row.append(col)
        for w in ws:
            w.set_valign(Gtk.Align.CENTER)
            row.append(w)
        return row

    def switch_row(self, on, text, cb, tip=None):
        sw = Gtk.Switch(active=bool(on))
        sw.connect("notify::active", lambda w, _p: self.busy or cb(w.get_active()))
        row = self.row(text, tip, sw)
        sw.update_property([Gtk.AccessibleProperty.LABEL], [text])
        click = Gtk.GestureClick()  # the words too: a switch is a small target
        click.connect("released", lambda *_: sw.set_active(not sw.get_active()))
        row.get_first_child().add_controller(click)
        return row

    def look_switch(self, key, text, tip=None):
        on = self.s["look"].get(key, True)
        return self.switch_row(on, text, lambda v: self.act("look", key, "on" if v else "off"), tip)

    def choice(self, items, current, cb, cls="", tips=None):
        """A row of buttons, the current one marked; tips: value -> tooltip."""
        row = hbox(4)
        for value, text in items:
            row.append(button(text, lambda v=value: cb(v), (tips or {}).get(value), ("on " if value == current else "") + cls))
        return row

    def flow(self, widest):
        return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=widest, homogeneous=True,
                           column_spacing=6, row_spacing=6)

    # ---- building ----
    def where(self):
        """The place of the focus in the page, as child numbers: a page is built anew after every click, and the keyboard
        would otherwise start again at its top each time."""
        w, path = self.get_focus(), []
        while w is not None and w != self.body:
            p = w.get_parent()
            if p is None:
                return None
            path.append(list(kids(p)).index(w))
            w = p
        return path[::-1] if w is not None else None

    def back_to(self, path):
        w = self.body
        for n in path:
            ks = list(kids(w))
            if n >= len(ks):
                break
            w = ks[n]
        while w is not None and w != self.body and not w.grab_focus():
            w = w.get_parent()

    def build(self):
        fill = {"look": self.page_look, "effects": self.page_effects, "fonts": self.page_fonts, "apps": self.page_apps,
                "system": self.page_system, "day": self.page_day, "updates": self.page_updates, "features": self.page_features,
                "desktop": self.page_desktop, "widgets": self.page_widgets, "help": self.page_help}
        if not self.finding() and DATA.get(self.page, self.page) not in self.have:
            return
        self.busy = True
        self.search.set_visible(self.s["look"].get("search", True))
        path, at = self.where(), self.scroll.get_vadjustment().get_value()
        clear(self.body)
        self.cols = [vbox(12, hexpand=True, valign=Gtk.Align.START), vbox(12, hexpand=True, valign=Gtk.Align.START)]
        if self.finding():
            self.title.set_text("Found")
            for t in TABS:
                if DATA.get(t, t) in self.have:
                    fill[t]()
            n = self.filter(self.search.get_text().lower().split())
            self.sub.set_text(f"{n} on all pages" if n else "nothing; another word?")
        else:
            _id, _glyph, name, _group, what = next(p for p in PAGES if p[0] == self.page)
            self.title.set_text(name)
            self.sub.set_text(what)
            fill[self.page]()
        both = hbox(16, homogeneous=True)
        for c in self.cols:
            if c.get_first_child():
                both.append(c)
        self.body.append(both)
        n = len(self.s.get("setup", []))
        self.side.count("help", n)
        self.side.count("updates", 1 if self.s.get("upd", {}).get("text") else 0, "acc")
        self.side.count("features", "●" if self.s.get("pending") else 0, "acc")
        self.apply.set_visible(bool(self.s.get("pending")))
        self.busy = False

        def settle():
            self.scroll.get_vadjustment().set_value(at)
            if path:
                self.back_to(path)
            return False

        GLib.idle_add(settle)
        if not self.started:  # focus on the pages, not in the search: a typed letter should not search
            self.started = True
            GLib.idle_add(lambda: (self.side.rows[self.page].grab_focus(), False)[1])

    def filter(self, find):
        """Hide the rows without these words; a group whose heading has them stays whole. How many stay."""
        n = 0
        for g in list(kids(self.cols[0])):
            whole, some = all(w in g.name for w in find), 0
            for r in kids(g.box):
                parts = list(kids(r)) if isinstance(r, Gtk.FlowBox) else [r]
                hit = 0
                for x in parts:
                    ok = whole or all(w in words(x) or w in g.name for w in find) and any(w in words(x) for w in find)
                    x.set_visible(ok)
                    hit += ok
                r.set_visible(hit > 0)
                some += hit
            g.set_visible(some > 0)
            n += some
        return n

    # ---- the pages ----
    def page_look(self):
        s = self.s
        p = self.group("themes", "palette, wallpaper, fonts and effects in one click")
        p.append(self.row("hub Themes", "pick a whole theme, change one, or keep this setup as yours (Super+Shift+T)",
                          button("open", lambda: self.spawn(tool("theme"), "app"), "theme app", "go")))

        p = self.group("style", "the shape of the bar, popups, apps and gaps, in any palette")
        for name, text in (("islands", "a floating bar, layered surfaces, wider gaps"), ("classic", "a flat bar, thin lines, title bars")):
            on = s["look"].get("style") == name
            p.append(self.row(name, text, button("in use" if on else "use", lambda n=name: self.act("look", "style", n), f"look style {name}", "on" if on else None)))

        p = self.group("palette", "the colours of every app at once (Super+T: dark, light)")
        flow = self.flow(2 if self.wide else 3)
        for pal in s["palettes"]:
            sw = "".join(f'<span foreground="#{pal[k]}">■</span>' for k in ("acc", "fg", "ok", "crit"))
            b = Gtk.Button(tooltip_text=f"every app in the {pal['name']} colours: bar, terminal, editor, popups, GTK apps (theme {pal['name']})")
            lb = Gtk.Label(xalign=0)
            lb.set_markup(f'<span background="#{pal["bg"]}"> {sw} </span>  {esc(pal["name"])}')
            b.set_child(lb)
            if pal["current"]:
                b.add_css_class("on")
            b.connect("clicked", lambda *_, n=pal["name"]: self.act("theme", n))
            flow.append(b)
        p.append(flow)

        p = self.group("wallpaper", "~/med/img/wall, one per palette", right=True)
        if s["walls"]:
            flow = self.flow(2 if self.wide else 3)
            for w in s["walls"]:
                b = Gtk.Button(tooltip_text=f"{w['name']}: the wallpaper for this palette (each palette keeps its own)")
                b.add_css_class("thumb")
                if w["current"]:
                    b.add_css_class("on")
                pic = Gtk.Picture.new_for_filename(w["thumb"])
                pic.set_size_request(160, 90)
                pic.set_content_fit(Gtk.ContentFit.COVER)
                b.set_child(pic)
                b.connect("clicked", lambda *_, n=w["name"]: self.act("theme", "wall", n))
                flow.append(b)
            p.append(flow)
        else:
            p.append(label("no pictures yet: until then the logo in the palette's colours", "dim", wrap=True))
        p.append(self.row("a picture of yours", "copied into ~/med/img/wall and shown at once", button("add…", self.add_wall)))
        if s["walls"]:
            p.append(self.row("a palette from this wallpaper", "eight colours picked from it, as the palette \"wallpaper\"",
                              button("make it", lambda: self.act("theme", "wall-palette"), "theme wall-palette (matugen)")))
        p.append(self.look_switch("wallpal", "a palette from each new wallpaper", "changing the picture changes the colours along with it"))
        p.append(self.look_switch("daily", "a new one every day", "at random from ~/med/img/wall, each morning"))

    def add_wall(self):
        """A picture from anywhere into ~/med/img/wall, and onto the wallpaper."""
        only = Gtk.FileFilter(name="pictures")
        for m in ("image/png", "image/jpeg", "image/webp"):
            only.add_mime_type(m)
        d = Gtk.FileDialog(title="A wallpaper", default_filter=only)

        def chosen(dialog, res):
            try:
                src = dialog.open_finish(res).get_path()
            except GLib.Error:  # closed without one
                return
            if not src:
                self.say("that file is not on this machine")
                return
            name = os.path.basename(src)
            to = os.path.join(WALLS, name)

            def copy():
                os.makedirs(WALLS, exist_ok=True)
                if os.path.exists(to) and not os.path.samefile(src, to):
                    raise FileExistsError(f"there is a {name} in ~/med/img/wall already; rename one of them")
                if not os.path.exists(to):
                    shutil.copy(src, to)

            in_thread(copy, lambda _r, err: self.say(err) if err else self.act("theme", "wall", name))

        d.open(self, Gio.Cancellable(), chosen)

    def slide_row(self, text, sub, lo, hi, key, default, fmt, marks):
        row = self.row(text, sub)
        sc = slider(lo, hi, self.s["look"].get(key) if self.s["look"].get(key) is not None else default,
                    lambda v: self.busy or self.act("look", key, str(v)), fmt, marks, f"look {key}")
        sc.set_hexpand(False)
        sc.set_size_request(220, -1)
        row.append(sc)
        return row

    def page_effects(self):
        p = self.group("windows", "swayfx")
        p.append(self.look_switch("blur", "blur", "the bar, popups and terminal let the wallpaper through, softly"))
        p.append(self.look_switch("shadows", "shadows", "a soft dark edge under windows and popups"))
        p.append(self.look_switch("dim", "dim what has no focus", "every window but the one you type in gets a little darker"))
        p.append(self.look_switch("anim", "animations", "windows glide and fade, workspaces slide; how fast: hub Themes (look speed)"))
        p.append(self.slide_row("corners", "windows, popups, widgets", 0, 24, "corners", 8, lambda v: "square" if v == 0 else f"{v}px", (0, 8, 12)))
        p.append(self.slide_row("terminal", "below 100 the wallpaper shows through", 30, 100, "term", 90, lambda v: "solid" if v >= 100 else f"{v}%", (80, 90, 100)))
        p = self.group("lock screen and apps", right=True)
        p.append(self.look_switch("lock", "themed lock screen", "the wallpaper blurred, a clock; off: plain black"))
        p.append(self.row("see it", "locks right away; your password unlocks it", button("lock now", lambda: self.act("lock"))))
        p.append(self.look_switch("toolkit", "GTK and Qt apps in the palette's colours", "each takes them up when it starts"))

    def page_fonts(self):
        sysd = self.s["sys"]
        kinds = [("ui", "interface", "the bar, widgets, launcher, notifications, GTK apps", sysd["fonts"]),
                 ("mono", "terminal", "the terminal, the editor and code", sysd["monos"])]
        for n, (kind, name, what, fonts) in enumerate(kinds):
            p = self.group(name, sysd[kind], right=n == 1)
            p.append(label(f"{what}; a click sets it everywhere", "rowsub", wrap=True))
            for f in fonts:
                b = Gtk.Button(tooltip_text=f"font {kind} {f}")
                if f == sysd[kind]:
                    b.add_css_class("on")
                col = vbox(0)
                col.append(label(f, "rowsub"))
                sample = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
                sample.set_markup(f'<span font_family="{esc(f)}" size="large">{"The quick brown fox äöüß 0123" if kind == "ui" else "if (a[0] != 1) { x => 0O1lI }"}</span>'
                                  .replace("x =>", "x =&gt;"))
                col.append(sample)
                b.set_child(col)
                b.connect("clicked", lambda *_, f=f, k=kind: self.act("font", k, f))
                p.append(b)

    def page_apps(self):
        s = self.s
        p = self.group("default apps", "what opens links and files")
        for r in s["defaults"]:
            apps = r.get("apps", [])
            if apps:
                dd = Gtk.DropDown.new_from_strings([a["name"] for a in apps])
                on = [i for i, a in enumerate(apps) if a.get("on")]
                dd.set_selected(on[0] if on else Gtk.INVALID_LIST_POSITION)
                dd.connect("notify::selected", lambda d, _p, r=r, apps=apps:
                           self.busy or d.get_selected() < len(apps) and self.act("defaults", r["role"], apps[d.get_selected()]["id"]))
            else:
                dd = label("nothing installed for it", "dim")
            p.append(self.row(r["role"], ROLES.get(r["role"], f"what opens {r['role']}"), dd))

        p = self.group("optional apps", "a change waits for Apply (hub switch)", right=True)
        for a in s["apps"]:
            p.append(self.switch_row(a["on"], a["name"], lambda v, n=a["name"]: self.act("apps", "on" if v else "off", n), a["desc"]))

    def page_updates(self):
        u = self.s.get("upd", {})
        p = self.group("this machine", f"checked {u.get('checked') or 'never'}")
        p.append(label("● up to date with the repo" if not u.get("text") else f"○ {u['text']}", None if not u.get("text") else "acc", wrap=True))
        if u.get("log"):
            p.append(label(u["log"], "dim", "mono", wrap=True))
        row = hbox(6)
        row.append(button("check now", lambda: self.act("upd", "fetch"), "asks the repo for new commits; changes nothing on this machine"))
        row.append(button("update now", lambda: self.act("upd", "run"), "shows the new commits, then pulls and switches (hub pull, hub switch)",
                          "go" if u.get("text") else None))
        p.append(row)
        p.append(self.look_switch("updates", "say so in the bar", "\"update\" when the repo is ahead; it only looks (every hour), nothing updates until you click"))
        p = self.group("packages and firmware", "newer versions, when you want them", right=True)
        p.append(self.row("packages", f"{u['pkgs']} newer ones, found by the weekly check" if u.get("pkgs") else "the newest packages, then a switch (hub update)",
                          button("install", lambda: self.act("term", "hub update"), "in a terminal", "go" if u.get("pkgs") else None)))
        p.append(self.row("firmware", f"{u['fw']} waiting: BIOS, devices" if u.get("fw") else "BIOS and devices (hub firmware)",
                          button("look", lambda: self.act("term", "hub firmware"), "in a terminal", "go" if u.get("fw") else None)))

    def page_features(self):
        fs = self.s["features"]
        half = (len(fs) + 1) // 2 if self.wide and not self.finding() else len(fs)
        for n, part in enumerate((fs[:half], fs[half:])):
            if not part:
                continue
            p = self.group("features" if n == 0 else "more", "a change waits for Apply (hub switch)" if n == 0 else None, right=n == 1)
            for f in part:
                p.append(self.switch_row(f["on"], f["name"], lambda v, n=f["name"]: self.act("feature", "on" if v else "off", n), f["desc"]))

    def page_day(self):
        s = self.s
        p = self.group("offered during the day", "a notification asks; nothing happens unless you click it")
        p.append(self.look_switch("day", "the morning page", "at the first use of a day: what today holds (Super+Ctrl+T); Sundays the week"))
        p.append(self.look_switch("lessons", "school mode", "at your first lesson of the timetable, with do not disturb"))
        p.append(self.look_switch("notes", "lesson notes", "half an hour after the last lesson: a button per lesson, with what the teacher entered"))
        p.append(self.look_switch("sessions", "study sessions", "10 minutes before and at the start: start, 10 minutes later, skip"))
        p.append(self.look_switch("nudges", "study reminders", "today's plan at 08:00; at 19:30 your streak, if you have not studied yet; Sundays the weekly coach"))
        p.append(self.look_switch("sounds", "a sound for focus blocks", "brown noise, rain or your music in ~/med/focus; it stops with the block"))
        p.append(self.look_switch("breaks", "a break", "after 50 minutes at the screen without a pause"))
        p = self.group("the evening", right=True)
        p.append(self.look_switch("wind", "ask to wind down", "wind down now (warm screen, the evening page), 30 minutes later, or not tonight; nothing is blocked"))
        wd = s.get("wind") or {}
        if wd.get("enabled"):
            for text, key, word, hours in (("Sunday to Thursday", "school", "at", ("21:30", "22:00", "22:30", "23:00", "23:30")),
                                           ("Friday, Saturday", "free", "free", ("22:30", "23:00", "23:30", "00:00", "01:00"))):
                hours = list(hours if wd[key] in hours else sorted((*hours, wd[key])))  # a time set on the command line shows too
                dd = Gtk.DropDown.new_from_strings(hours)
                dd.set_selected(hours.index(wd[key]))
                dd.connect("notify::selected", lambda d, _p, w=word, h=hours: self.busy or self.act("day", "wind", w, h[d.get_selected()]))
                p.append(self.row(text, "asks from", dd))
        p.append(self.look_switch("quiet", "do not disturb at night", "on at 22:00, off at 07:00, by itself"))
        p = self.group("looking back", right=True)
        p.append(self.look_switch("track", "count where the hours go", "the focused window as study, code, talk, distraction; only on this machine, no window titles"))

    def page_system(self):
        s, sysd = self.s, self.s["sys"]
        p = self.group("quiet and light")
        p.append(self.switch_row(sysd["dnd"], "do not disturb", lambda v: self.act("dnd"), "notifications wait in the side panel"))
        if sysd.get("nightok"):
            p.append(self.switch_row(sysd["night"], "night light", lambda v: self.act("night", "on" if v else "off"), "a warmer screen, until you switch it off or restart"))
        p = self.group("power")
        p.append(self.choice([(x, x) for x in ("power-saver", "balanced", "performance")], sysd.get("profile"),
                             lambda x: self.act("energy", "saver" if x == "power-saver" else x),
                             tips={"power-saver": "slower, quieter, the battery lasts longest; screen dimmer, idle services off",
                                   "balanced": "the everyday setting",
                                   "performance": "fastest; more heat, fan noise and battery use"}))
        p.append(self.look_switch("plug", "offer one when the charger changes", "unplugged the power saver, plugged in balanced; it never changes by itself"))
        p.append(self.row("what costs power", "battery, draw, programs", button("report", lambda: self.act("term", "energy"), "energy, in a terminal")))

        p = self.group("mode", "sets the machine up for one kind of work")
        flow = self.flow(4)
        idle = not sysd.get("mode")
        flow.append(button("none", lambda: self.act("mode", "-"), "no mode: leaves the current one (its down step runs)", "on" if idle else None))
        for m in sysd.get("modes", []):
            on = m == sysd.get("mode")
            flow.append(button(m, lambda m=m, on=on: self.act("mode", "-" if on else m),
                               (sysd.get("modedesc", {}).get(m) or m) + (" — a click ends it" if on else ""), "on" if on else None))
        p.append(flow)

        p = self.group("health", "failed units, disk, crashes, backups, services", right=True)
        if not self.health:
            p.append(label("looking…" if self.health is None else "● nothing needs attention", "dim" if self.health is None else "up"))
        for line in self.health or []:
            p.append(label(f"○ {line}", "warn", wrap=True))
        p.append(self.row("the whole overview", "versions, disk, backups, services", button("open", lambda: self.act("term", "hub health; hub status"), "hub health, hub status, in a terminal")))
        p = self.group("files", right=True)
        p.append(self.row("restore a file", "an older version, or a deleted one, from the hourly snapshots of /home" if s.get("snaps") else "needs the feature snapshots",
                          button("choose…", lambda: self.act("restore"), "restore")))

    def page_desktop(self):
        s = self.s
        # the switches in their groups; DESKTOP has them in one list
        text = {k: (t, tip) for k, t, tip in DESKTOP}
        for title, sub, right, keys in (("the bar", None, False, ("compact", "onebar", "logo", "wsicons", "media")),
                                        ("shown when it matters", "in the bar", False, ("exams", "vault")),
                                        ("side panel", "Super+Shift+Q, or the bar's status button", True, ("quick", "notifs")),
                                        ("popups and keys", None, True, ("calendar", "overview", "osd", "pickers", "search"))):
            p = self.group(title, sub, right)
            for k in keys:
                p.append(self.look_switch(k, *text[k]))
        p = self.group("muted apps", "never shown (mute in the side panel)", right=True)
        if not s.get("muted"):
            p.append(label("none", "dim"))
        for m in s.get("muted", []):
            p.append(self.row(m["name"], None, button("show again", lambda i=m["i"]: self.act("unmute", str(i)), "its notifications come through again")))

    def page_widgets(self):
        s = self.s
        p = self.group("dashboard", "on the wallpaper of empty workspaces")
        p.append(self.switch_row(not s.get("hidden"), "show the widgets", lambda v: self.act("widgets", "show" if v else "hide"),
                                 "only where no window is open"))
        p.append(self.row("arrange them", "where each sits and what it shows, by dragging (Super+Ctrl+W)",
                          button("widgets app", lambda: self.spawn(tool("widgets"), "app"), None, "go")))
        p.append(self.row("as text", "config/eww/widgets.conf, in the editor", button("edit", lambda: self.act("widgets", "edit"))))
        p = self.group("which", "a click switches one on or off", right=True)
        flow = self.flow(3)
        for w in s.get("widgets", []):
            flow.append(button(w["name"], lambda n=w["name"], on=w["on"]: self.act("widgets", "off" if on else "on", n),
                               f"{w['place']}, {'shown' if w['on'] else 'switched off'}", "on" if w["on"] else None))
        p.append(flow)

    def page_help(self):
        steps = self.s.get("setup", [])
        p = self.group("docs", "in the browser")
        for args, text, tip in ((("reference",), "the reference", "every program, feature, app, mode and setting (Super+F1)"),
                                (("guide",), "the guide", "how things fit together, \"How do I…\""),
                                (("tutorial",), "the tutorial", "the first tour"),
                                (("keys",), "every key binding", "all shortcuts"),
                                (("commands",), "every hub command", "what `hub` can do")):
            p.append(self.row(text, tip, button("open", lambda a=args: self.spawn(tool("docs"), *a), "docs " + " ".join(args))))
        p.append(self.row("search the keys", "in a terminal (Alt+Ctrl+K)", button("open", lambda: self.spawn("kitty", "--app-id", "keys", tool("keys")))))
        p = self.group("setup", f"{len(steps)} open (hub doctor)" if steps else "nothing open", right=True)
        for t in steps:
            p.append(self.row(t["step"], t["fix"], *([button("fix", lambda st=t["step"]: self.act("fix", st), f"in a terminal: {t['fix']}", "go")] if t.get("run") else [])))
        if steps:
            p.append(button("go through all of them", lambda: self.act("term", "hub setup"),
                            "one step after the other in a terminal, each explained (hub setup)"))


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.settings")

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            start_css(css)
            win = Window(self)
            close_on_escape(win, lambda: bool(win.search.get_text()) and (win.leave_search(), True)[1])
            win.present()
        elif win.is_active():  # Super+Shift+W while it has focus: close, as before
            win.close()
        else:
            win.goto_saved_page()  # `settings page <tab>` before, from the bar
            win.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv[:1]))
