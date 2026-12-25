"""appicons: the icon of an app, a terminal program or a website, for a list (the day window's Time page).

An app by its launcher entry (the name is its app_id, its window class or the program the entry starts), then the
icon theme; a website by the icon bkmarker keeps for each host (fetch.icon_path; `bkmarker icons <host>…` fetches
the missing ones, off the main loop); otherwise its first letter. Names only: nothing here reads a title."""

import os
import re
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, Gtk  # noqa: E402

from bkmarkerkit import is_dark, texture  # noqa: E402
from hubgtk import label  # noqa: E402

sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from bkmarker import fetch  # noqa: E402
from bkmarker.store import DATA  # noqa: E402

HOST = re.compile(r"^(?=.{4,253}$)([a-z0-9-]+\.)+[a-z]{2,}$")
# what config/day/screen.py calls the hub's own windows and the shell, and their icons
OURS = {"dayapp.py": "hub-day", "learnapp.py": "hub-learn", "bkmarkerapp.py": "hub-bkmarker", "nspireapp.py": "hub-nspire", "settings.py": "hub-settings",
        "widgets.py": "hub-widgets", "shell": "utilities-terminal", "zsh": "utilities-terminal", "bash": "utilities-terminal"}
# programs that many launcher entries start: they name no app
NOT_AN_APP = {"sh", "bash", "env", "flatpak", "python3", "python", "kitty", "xdg-open", "nix", "steam-run"}

_apps = None


def _index():
    """name -> icon, from every launcher entry: its id, its window class, the program it starts. Read once."""
    global _apps
    if _apps is None:
        _apps = {}
        for a in Gio.AppInfo.get_all():
            icon = a.get_icon()
            if icon is None:
                continue
            keys = [a.get_id().removesuffix(".desktop")]
            wm = a.get_startup_wm_class() if hasattr(a, "get_startup_wm_class") else None
            keys += [wm] if wm else []
            exe = os.path.basename(a.get_executable() or "")
            keys += [exe] if exe and exe not in NOT_AN_APP else []
            for k in keys:
                _apps.setdefault(k.lower(), icon)
        if "kitty" not in _apps:
            _apps["kitty"] = Gio.ThemedIcon.new("kitty")
    return _apps


def app_icon(name):
    """A Gio.Icon for an app or program name, or None."""
    n = name.lower()
    if n in OURS:
        return Gio.ThemedIcon.new(OURS[n])
    got = _index().get(n) or _index().get(n.rsplit(".", 1)[-1] if n.count(".") >= 2 else "")
    if got:
        return got
    return Gio.ThemedIcon.new(n) if Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).has_icon(n) else None


def is_site(name):
    """A domain that is no app's name (a window class can look like one: org.pwmt.zathura)."""
    return bool(HOST.match(name)) and name.lower() not in _index()


def missing(name):
    """A website whose icon was never fetched (an empty file: fetched, there is none)."""
    return is_site(name) and not os.path.exists(fetch.icon_path(DATA, name))


class Mark(Gtk.Stack):
    """The icon of an app, a program or a website (see is_site), or its first letter. again() after a fetch."""

    def __init__(self, name, px=18):
        super().__init__(valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.name, self.px = name, px
        self.img = Gtk.Image(pixel_size=px)
        self.letter = label((name or "?")[0].upper(), "avatar", xalign=0.5)
        self.letter.set_size_request(px, px)
        self.add_named(self.img, "img")
        self.add_named(self.letter, "letter")
        self.again()

    def again(self):
        shown = False
        if is_site(self.name):
            path = fetch.icon_path(DATA, self.name)
            t = texture(path)
            if t and is_dark(path) is not None:
                self.img.set_from_paintable(t)
                (self.img.add_css_class if is_dark(path) else self.img.remove_css_class)("lit")
                shown = True
        else:
            icon = app_icon(self.name)
            if icon is not None:
                self.img.set_from_gicon(icon)
                shown = True
        self.set_visible_child_name("img" if shown else "letter")
