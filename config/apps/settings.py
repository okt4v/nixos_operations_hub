#!/usr/bin/env python3
"""settings-app: the machine by click, in a normal window (GTK 4). Super+Shift+W.

Tabs: look (palette, wallpaper, effects, lock screen, fonts), apps (default and
optional apps), system (updates, now, files, mode, machine, features), desktop
(bar and popups, muted apps, widgets), help (docs, setup steps). It shows what
`settings json` says and every click runs `settings do ...`, the same as the
command line (theme, font, look, defaults, apps, feature, ...); then it reads the
state again. Escape closes it; Super+Shift+W again while it has focus too.
"""

import json
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from hubgtk import (  # noqa: E402
    button, clear, close_on_escape, ell, fit, hbox, label, page_keys, run_async, section, slider, start_css, tool, vbox)

SETTINGS = tool("settings")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "hub")
PAGE = os.path.join(STATE, "settings-page")
TABS = ["look", "apps", "system", "desktop", "help"]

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


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Settings")
        fit(self, 660, 860)
        self.s = {}
        self.busy = False      # while the pages are built, their signals do nothing
        self.font_kind = "ui"
        self.working = 0

        outer = vbox(8)
        outer.add_css_class("main")
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(12)
        self.set_child(outer)

        top = hbox(8)
        top.append(label("Settings", "title"))
        self.search = Gtk.SearchEntry(hexpand=True, placeholder_text="find: wallpaper, blur, browser, wifi, keys…",
                                      tooltip_text="a word jumps to the tab that has it")
        self.search.connect("activate", self.on_search)
        self.search.connect("search-changed", self.on_search)
        top.append(self.search)
        outer.append(top)

        self.stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.NONE)
        self.pages, self.tabs = {}, {}
        for t in TABS:
            box = vbox(8)
            sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            sc.set_child(box)
            self.tabs[t] = self.stack.add_titled(sc, t, t)
            self.pages[t] = box
        sw = Gtk.StackSwitcher(stack=self.stack, halign=Gtk.Align.START)
        outer.append(sw)
        outer.append(self.stack)
        self.stack.connect("notify::visible-child-name", self.on_tab)

        # a long complaint is shortened (all of it on pointing), it must not widen the window
        self.status = ell(label("", "status"), 70)
        outer.append(self.status)
        page_keys(self, lambda: (TABS, self.stack.get_visible_child_name()), self.stack.set_visible_child_name, lambda: self.search)
        self.started = False

        self.goto_saved_page()
        self.load()
        run_async([SETTINGS, "doctor"], lambda *_: self.load())  # the setup steps take a moment

    # ---- state and actions ----
    def load(self):
        """The state of the tab shown (all of it took a second of CPU after every click)."""
        tab = self.stack.get_visible_child_name() or "look"
        run_async([SETTINGS, "json", tab], lambda ok, out, err: self.loaded(tab, out, err))

    def loaded(self, tab, out, err):
        try:
            self.s.update(json.loads(out))
        except json.JSONDecodeError:
            self.say(f"settings json: {err.strip() or 'nothing readable'}")
            return
        self.build(tab)

    def act(self, *args):
        """`settings do ...` in the background, then the state again."""
        if self.busy:
            return
        self.working += 1
        self.say("working…")

        def done(ok, out, err):
            self.working -= 1
            self.say("" if ok else (err.strip() or out.strip() or "that did not work")[:200])
            self.load()

        run_async([SETTINGS, "do", *args], done)

    def spawn(self, *cmd):
        """Something that opens its own window (docs, widgets app)."""
        run_async(list(cmd))

    def say(self, msg):
        self.status.set_text(msg)
        self.status.set_tooltip_text(msg or None)

    def goto_saved_page(self):
        try:
            with open(PAGE) as f:
                page = f.read().strip()
        except OSError:
            page = "look"
        if page in TABS:
            self.stack.set_visible_child_name(page)

    def on_tab(self, *_):
        name = self.stack.get_visible_child_name()
        if name and self.s:
            self.load()
        if name:
            os.makedirs(STATE, exist_ok=True)
            with open(PAGE, "w") as f:
                f.write(name + "\n")

    def on_search(self, entry):
        text = entry.get_text().strip()
        if len(text) < 2:
            return
        run_async([SETTINGS, "search", text], lambda ok, out, err: out.strip() in TABS and self.stack.set_visible_child_name(out.strip()))

    # ---- building blocks ----
    def group(self, page, title, sub=None):
        """A part of a page: its heading (as in the other apps), then a soft panel for what follows."""
        head = hbox(10)
        head.append(section(title))
        if sub:
            head.append(ell(label(sub, "dim"), 60))
        page.append(head)
        box = vbox(6)
        box.add_css_class("panel2")
        page.append(box)
        return box

    def switch_row(self, on, text, cb, tip=None):
        row = hbox(10)
        sw = Gtk.Switch(active=bool(on), valign=Gtk.Align.CENTER)
        sw.connect("notify::active", lambda w, _p: cb(w.get_active()))
        row.append(sw)
        lb = label(text, hexpand=True, wrap=True)
        row.append(lb)
        if tip:
            row.set_tooltip_text(tip)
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

    # ---- the pages ----
    def build(self, tab):
        self.busy = True
        self.search.set_visible(self.s["look"].get("search", True))
        fill = {"look": self.page_look, "apps": self.page_apps, "system": self.page_system,
                "desktop": self.page_desktop, "help": self.page_help}[tab]
        clear(self.pages[tab])
        fill(self.pages[tab])
        n = len(self.s.get("setup", []))
        self.tabs["help"].set_title(f"help ({n})" if n else "help")
        self.busy = False
        if not self.started:  # focus in the page, not in the search: a typed letter should not search
            self.started = True
            GLib.idle_add(lambda: (self.stack.get_visible_child().child_focus(Gtk.DirectionType.TAB_FORWARD), False)[1])

    def page_look(self, page):
        p = page
        s = self.s
        p = self.group(page, "themes", "palette, wallpaper, fonts and effects in one click")
        p.append(button("open hub Themes", lambda: self.spawn(tool("theme"), "app"), "pick a whole theme or save yours (theme app, Super+Shift+T)", "go"))

        p = self.group(page, "palette", "every app at once (theme, Super+T)")
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, column_spacing=4, row_spacing=4)
        for pal in s["palettes"]:
            sw = "".join(f'<span foreground="#{pal[k]}">■</span>' for k in ("acc", "fg", "ok", "crit"))
            b = Gtk.Button(tooltip_text=f"every app in the {pal['name']} colours: bar, terminal, editor, popups, GTK apps (theme {pal['name']})")
            lb = Gtk.Label(xalign=0)
            lb.set_markup(f'<span background="#{pal["bg"]}"> {sw} </span>  {"● " if pal["current"] else ""}{esc(pal["name"])}')
            b.set_child(lb)
            if pal["current"]:
                b.add_css_class("on")
            b.connect("clicked", lambda *_, n=pal["name"]: self.act("theme", n))
            flow.append(b)
        p.append(flow)

        p = self.group(page, "wallpaper", "~/med/img/wall, one per palette")
        if not s["walls"]:
            p.append(label("no images in ~/med/img/wall yet", "dim"))
        else:
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, column_spacing=6, row_spacing=6)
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
            p.append(button("make a palette from this wallpaper now", lambda: self.act("theme", "wall-palette"),
                            "picks eight colours from the image (matugen) and switches to them, as the palette \"wallpaper\""))
        p.append(self.look_switch("wallpal", "palette from the wallpaper (on each change)", "matugen picks the colours; the palette is called wallpaper"))
        p.append(self.look_switch("daily", "a new random wallpaper every day", "picked from ~/med/img/wall each morning"))

        p = self.group(page, "effects")
        p.append(self.look_switch("blur", "blur behind the bar, popups and terminal", "makes them see-through"))
        p.append(self.look_switch("shadows", "shadows under windows and popups", "a soft dark edge that lifts them off the wallpaper"))
        p.append(self.look_switch("dim", "dim windows without focus", "every window but the one you type in gets a little darker"))
        p.append(self.look_switch("anim", "animations: windows glide and fade", "moving, resizing, opening, closing, changing workspace"))
        row = hbox(8)
        lb = label("corners")
        lb.set_width_chars(9)
        row.append(lb)
        row.append(slider(0, 24, s["look"].get("corners") or 0, lambda v: self.act("look", "corners", str(v)),
                          lambda v: "square" if v == 0 else f"{v}px", (0, 8, 12),
                          "how round the corners of windows, popups and widgets are (look corners)"))
        p.append(row)
        row = hbox(8)
        lb = label("terminal")
        lb.set_width_chars(9)
        row.append(lb)
        row.append(slider(30, 100, s["look"].get("term") or 90, lambda v: self.act("look", "term", str(v)),
                          lambda v: "solid" if v >= 100 else f"{v}%", (80, 90, 100),
                          "how solid the terminal is; below 100 the wallpaper shows through (look term)"))
        p.append(row)

        p = self.group(page, "lock screen and apps")
        p.append(self.look_switch("lock", "themed lock screen: blurred wallpaper, clock", "off: plain black"))
        p.append(button("lock now, to see it", lambda: self.act("lock"), "locks the screen right away; your password unlocks it"))
        p.append(self.look_switch("toolkit", "GTK and Qt apps in the palette's colours", "apps pick it up when they start"))

        p = self.group(page, "fonts", "each shown in itself; a click sets it everywhere")
        sysd = s["sys"]
        p.append(self.choice([("ui", f"interface: {sysd['ui']}"), ("mono", f"mono: {sysd['mono']}")], self.font_kind, self.set_font_kind,
                             tips={"ui": "list the fonts for the bar, widgets, launcher, notifications and GTK apps",
                                   "mono": "list the fonts for the terminal, the editor and code"}))
        cur = sysd["ui"] if self.font_kind == "ui" else sysd["mono"]
        lst = vbox(4)
        for f in sysd["fonts"] if self.font_kind == "ui" else sysd["monos"]:
            b = Gtk.Button(tooltip_text=f"use {f} for the {'interface' if self.font_kind == 'ui' else 'terminal and code'}, everywhere at once")
            if f == cur:
                b.add_css_class("on")
            col = vbox(2)
            col.append(label(f, "dim"))
            sample = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
            sample.set_markup(f'<span font_family="{esc(f)}" size="large">The quick brown fox jumps 0123456789 {{}}[]=&gt;</span>')
            col.append(sample)
            b.set_child(col)
            b.connect("clicked", lambda *_, f=f: self.act("font", self.font_kind, f))
            lst.append(b)
        p.append(lst)
        p.append(label("same as: theme, theme wall, look, font", "dim"))

    def set_font_kind(self, k):
        self.font_kind = k
        self.build("look")

    def page_apps(self, page):
        p = page
        s = self.s
        p = self.group(page, "default apps", "what opens links and files")
        for r in s["defaults"]:
            row = hbox(8)
            row.append(label(r["role"], hexpand=True))
            row.set_tooltip_text(ROLES.get(r["role"], f"what opens {r['role']}"))
            apps = r.get("apps", [])
            if apps:
                dd = Gtk.DropDown.new_from_strings([a["name"] for a in apps])
                on = [i for i, a in enumerate(apps) if a.get("on")]
                dd.set_selected(on[0] if on else Gtk.INVALID_LIST_POSITION)
                dd.connect("notify::selected", lambda d, _p, r=r, apps=apps:
                           d.get_selected() < len(apps) and self.act("defaults", r["role"], apps[d.get_selected()]["id"]))
                row.append(dd)
            else:
                row.append(label("nothing installed for it", "dim"))
            p.append(row)

        p = self.group(page, "apps", "installed by Apply (hub switch)")
        for a in s["apps"]:
            p.append(self.switch_row(a["on"], f"{a['name']}   {a['desc']}", lambda v, n=a["name"]: self.act("apps", "on" if v else "off", n),
                                     "picked here, installed or removed by Apply below (hub apps)"))
        p.append(self.apply_button("install / remove now"))
        p.append(label("same as: defaults, hub apps", "dim"))

    def apply_button(self, what):
        pending = self.s.get("pending")
        return button(f"● Apply: {what}" if pending else "Apply (nothing changed)",
                      lambda: run_async([SETTINGS, "apply"]), "runs hub switch in a terminal (it asks for your password)",
                      "go" if pending else None)

    def page_system(self, page):
        p = page
        s, u, sysd = self.s, self.s.get("upd", {}), self.s["sys"]
        p = self.group(page, "updates", f"checked {u.get('checked') or 'never'}")
        p.append(self.look_switch("updates", "\"update\" in the bar when the repo is ahead",
                                  "it only looks (every hour); nothing updates until you click"))
        p.append(label("● up to date with the repo" if not u.get("text") else f"○ {u['text']}", None if not u.get("text") else "acc", wrap=True))
        if u.get("log"):
            p.append(label(u["log"], "dim", "mono", wrap=True))
        row = hbox(4)
        row.append(button("check now", lambda: self.act("upd", "fetch"), "asks the repo for new commits; changes nothing on this machine"))
        row.append(button("update now", lambda: self.act("upd", "run"), "shows the new commits, then pulls and switches (hub pull, hub switch)",
                          "go" if u.get("text") else None))
        if u.get("pkgs"):
            row.append(button(f"install {u['pkgs']} package updates", lambda: self.act("term", "hub update"),
                              "the newer packages the weekly check found; installs them in a terminal (hub update)"))
        if u.get("fw"):
            row.append(button(f"firmware ({u['fw']})", lambda: self.act("term", "hub firmware"), "BIOS and device firmware updates (hub firmware)"))
        p.append(row)

        p = self.group(page, "now")
        p.append(self.switch_row(sysd["dnd"], "do not disturb", lambda v: self.act("dnd"), "hold notifications"))
        if sysd.get("nightok"):
            p.append(self.switch_row(sysd["night"], "night light", lambda v: self.act("night", "on" if v else "off"), "warmer screen now, until you switch it off or restart"))
        p.append(self.look_switch("quiet", "do not disturb from 22:00 to 07:00", "switches do not disturb on at 22:00 and off at 07:00 by itself"))
        p.append(self.look_switch("nudges", "study reminders", "learn: today's plan at 08:00; at 19:30 your streak, only if you have not studied yet; Sundays the weekly coach"))
        p = self.group(page, "day")
        p.append(self.look_switch("day", "offer the morning page", "at the first use of a day a notification offers what today holds (day, Super+Ctrl+T); Sundays the week"))
        p.append(self.look_switch("sessions", "reminders for study sessions", "10 minutes before and at the start: start, 10 minutes later, skip (day plan)"))
        p.append(self.look_switch("notes", "after school, offer lesson notes", "half an hour after the last lesson: what were they about? A button per lesson opens learn lesson with what the teacher entered in WebUntis"))
        p.append(self.look_switch("sounds", "offer a sound for focus blocks", "a new focus block asks: brown noise, rain or your music in ~/med/focus; it stops with the block"))
        p.append(self.look_switch("breaks", "break nudge", "after 50 minutes at the screen without a pause"))
        p.append(self.look_switch("track", "count where the hours go", "the focused window, as study, code, talk, distraction (config/day/rules); only on this machine, no window titles"))
        p.append(self.look_switch("wind", "ask to wind down at night", "at this time a notification asks: wind down now (warm screen, the evening page), 30 minutes later, or not tonight; nothing happens by itself, nothing is blocked"))
        wd = s.get("wind") or {}
        if wd.get("enabled"):
            for text, key, word, hours in (("Sun–Thu from", "school", "at", ("21:30", "22:00", "22:30", "23:00", "23:30")),
                                           ("Fri, Sat from", "free", "free", ("22:30", "23:00", "23:30", "00:00", "01:00"))):
                row = hbox(8)
                lb = label(text)
                lb.set_width_chars(13)
                row.append(lb)
                # a time set on the command line shows too
                row.append(self.choice([(h, h) for h in (hours if wd[key] in hours else (*hours, wd[key]))], wd[key],
                                       lambda h, w=word: self.act("day", "wind", w, h)))
                p.append(row)

        p = self.group(page, "power")
        row = hbox(8)
        row.append(self.choice([(x, x) for x in ("power-saver", "balanced", "performance")], sysd.get("profile"),
                               lambda x: self.act("energy", "saver" if x == "power-saver" else x),
                               tips={"power-saver": "slower, quieter, the battery lasts longest; screen dimmer, idle services off",
                                     "balanced": "the everyday setting",
                                     "performance": "fastest; more heat, fan noise and battery use"}))
        p.append(row)
        p.append(self.look_switch("plug", "offer a profile when the charger changes", "unplugged: a notification offers the power saver; plugged in: balanced again. The profile never changes by itself"))

        p = self.group(page, "files")
        p.append(button("restore a file from a snapshot" if s.get("snaps") else "restore a file (needs the feature snapshots)",
                        lambda: self.act("restore"), "an older version of a file, or a deleted one, from the hourly snapshots of /home"))

        p = self.group(page, "mode", sysd.get("mode") or "none")
        p.append(label("a mode sets up the machine for one kind of work; a click starts it, again (or none) ends it", "dim", wrap=True))
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=4, column_spacing=4, row_spacing=4)
        idle = not sysd.get("mode")
        flow.append(button(("● " if idle else "○ ") + "none", lambda: self.act("mode", "-"),
                           "no mode: leaves the current one (its down step runs)", "on" if idle else None))
        for m in sysd.get("modes", []):
            on = m == sysd.get("mode")
            flow.append(button(("● " if on else "○ ") + m, lambda m=m, on=on: self.act("mode", "-" if on else m),
                               sysd.get("modedesc", {}).get(m), "on" if on else None))
        p.append(flow)

        p = self.group(page, "machine")
        row = hbox(4)
        row.append(button("energy", lambda: self.act("term", "energy"), "battery, draw, what costs power"))
        row.append(button("health", lambda: self.act("term", "hub health; hub status"), "problems: failed units, disk, backups"))
        row.append(button("packages", lambda: self.act("term", "hub update"), "newest packages, then switch"))
        p.append(row)

        p = self.group(page, "features", "applied by Apply (hub switch)")
        for f in s["features"]:
            p.append(self.switch_row(f["on"], f"{f['name']}   {f['desc']}", lambda v, n=f["name"]: self.act("feature", "on" if v else "off", n),
                                     "picked here, built in by Apply below (hub feature, then hub switch)"))
        p.append(self.apply_button("switch now"))
        p.append(label("same as: upd, mode, energy, night, look, hub feature, hub update", "dim"))

    def page_desktop(self, page):
        p = page
        s = self.s
        p = self.group(page, "bar and popups")
        for key, text, tip in DESKTOP:
            p.append(self.look_switch(key, text, tip))
        p = self.group(page, "muted apps", "their notifications never show (mute in the side panel)")
        if not s.get("muted"):
            p.append(label("none", "dim"))
        for m in s.get("muted", []):
            p.append(button(f"× {m['name']}", lambda i=m["i"]: self.act("unmute", str(i)), "show its notifications again"))
        p = self.group(page, "widgets", "on the wallpaper of empty workspaces")
        p.append(self.switch_row(not s.get("hidden"), "widgets", lambda v: self.act("widgets", "show" if v else "hide"),
                                 "the widgets on the wallpaper; they show only on workspaces with no windows"))
        row = hbox(4)
        row.append(button("open the widgets app", lambda: self.spawn(tool("widgets"), "app"), "where each widget sits, what it shows (Super+Ctrl+W)", "go"))
        row.append(button("layout file", lambda: self.act("widgets", "edit"), "where each widget sits, as text, in the editor (config/eww/widgets.conf)"))
        p.append(row)
        p.append(label("same as: look, widgets", "dim"))

    def page_help(self, page):
        p = page
        s = self.s
        p = self.group(page, "docs")
        for args, text, tip in ((("reference",), "the full reference: everything on this machine", "every program, feature, app, mode and setting (Super+F1)"),
                                (("keys",), "every key binding", "all shortcuts, in the browser"),
                                (("commands",), "every hub command", "what `hub` can do, in the browser"),
                                (("guide",), "the guide: how things fit together", "docs/GUIDE.md, in the browser")):
            p.append(button(text, lambda a=args: self.spawn(tool("docs"), *a), tip))
        p.append(button("search key bindings", lambda: self.spawn("kitty", "--app-id", "keys", tool("keys")), "in a terminal (Alt+Ctrl+K)"))
        steps = s.get("setup", [])
        p = self.group(page, "setup", f"{len(steps)} open (hub doctor)" if steps else "nothing open")
        for t in steps:
            row = hbox(6)
            lb = label(f"○ {t['step']}", hexpand=True, wrap=True)
            lb.set_tooltip_text(t["fix"])
            row.append(lb)
            if t.get("run"):
                row.append(button("fix", lambda st=t["step"]: self.act("fix", st), f"does it for you, in a terminal: {t['fix']}", "go"))
            p.append(row)
            p.append(label(t["fix"], "dim", wrap=True))
        if steps:
            p.append(button("guided setup: go through all of them", lambda: self.act("term", "hub setup"),
                            "one step after the other in a terminal, each explained (hub setup)"))


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.settings")

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            start_css()
            win = Window(self)
            close_on_escape(win)
            win.present()
        elif win.is_active():  # Super+Shift+W while it has focus: close, as before
            win.close()
        else:
            win.goto_saved_page()  # `settings page <tab>` before, from the bar
            win.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv[:1]))
