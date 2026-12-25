#!/usr/bin/env python3
"""nspire-app: the TI-Nspire CX II: its state, files, screenshots, scripts, and the riskier tools (GTK 4).

It runs `nspire <command> --json`, one at a time (config/nspire); `nspire-app <page>` switches a window that is open.
Whether a calculator is plugged in comes from the kernel every two seconds, without talking to it.
"""

import json
import os
import shutil
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from hubgtk import (HUB, Sidebar, button, clear, close_on_escape, ell, fit, hbox, label, on_width, page_keys, run_async,  # noqa: E402
                    scrolled, section, start_css, tile, tool, vbox)

sys.path.append(os.path.join(HUB, "config", "nspire"))
from cli import DATA, name_ok, number, os_file, size  # noqa: E402
from link import plugged  # noqa: E402

PAGES = (("calculator", "▣", "Calculator", "", "what is plugged in, and a backup of it"),
         ("files", "▤", "Files", "", "upload, download, rename, delete"),
         ("screenshots", "◉", "Screenshots", "", "a picture of its screen"),
         ("scripts", "λ", "Scripts", "", "Python and Lua as documents"),
         ("tools", "⚙", "Tools", "careful", "leave Press-to-Test, install an OS, the emulator"))
IDS = [p[0] for p in PAGES]
TI = "https://education.ti.com/en-GB/software/details/en/05E690E134B84BAAAA9D2D99CB7EBC84/TI-NspireCXII-T_OS"
THERE = "already on the calculator"  # what the command says when an upload would overwrite


def panel(title, *widgets):
    p = vbox(8)
    p.add_css_class("panel2")
    p.append(section(title))
    for w in widgets:
        p.append(w)
    return p


def row(*widgets):
    b = hbox(8)
    for w in widgets:
        b.append(w)
    return b


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Nspire")
        fit(self, 900, 640)
        self.set_size_request(560, 420)
        root = Gtk.Box()
        root.add_css_class("main")
        self.set_child(root)
        self.side = Sidebar("NSPIRE", PAGES, self.go, {p: f"^{n}" for n, p in enumerate(IDS, 1)})
        root.append(self.side)
        on_width(self, lambda w: self.side.thin(w < 760))
        main = vbox(10, hexpand=True)
        for s in ("top", "bottom", "start", "end"):
            getattr(main, f"set_margin_{s}")(16)
        self.title = label("", "title")
        main.append(self.title)
        self.stack = Gtk.Stack(vexpand=True)
        self.body = {}
        for p in IDS:
            self.body[p] = vbox(12)
            self.stack.add_named(scrolled(self.body[p]), p)
        main.append(self.stack)
        self.spin = Gtk.Spinner()
        self.status = ell(label("", "status"), 160)
        main.append(row(self.spin, self.status))
        root.append(main)

        self.busy, self.on, self.folder, self.scripts, self.last = False, plugged(), "/", [], None
        page_keys(self, lambda: (IDS, self.stack.get_visible_child_name()), self.go)
        close_on_escape(self, self.up, lambda: "the calculator is still working" if self.busy else None, self.say)
        drop = Gtk.DropTarget(actions=Gdk.DragAction.COPY)
        drop.set_gtypes([Gdk.FileList])
        drop.connect("drop", self.on_drop)
        self.add_controller(drop)
        GLib.timeout_add_seconds(2, self.watch)

    # ---- state ----
    def say(self, text):
        self.status.set_text(text)
        self.status.set_tooltip_text(text)

    def watch(self):
        """Plugged in or out: the page as it is now. Connecting resets the port, so not while a command runs."""
        if not self.busy and plugged() != self.on:
            self.on = not self.on
            self.go(self.stack.get_visible_child_name())
        return self.get_visible()

    def go(self, page):
        page = page if page in IDS else IDS[0]
        self.side.select(page)
        self.stack.set_visible_child_name(page)
        self.title.set_text(PAGES[IDS.index(page)][2])
        if self.busy:  # the page is filled when the command is done
            return
        box = self.body[page]
        clear(box)
        if not self.on and page in ("calculator", "files", "screenshots"):
            box.append(panel("no calculator", label("Plug the calculator in with a USB data cable and switch it on. This page follows by itself.", wrap=True)))
            return
        getattr(self, f"fill_{page}")(box)

    def nspire(self, args, done, doing, failed=None):
        """One command; the window waits for it (the calculator does one thing at a time), done(result)."""
        if self.busy:
            self.say("still working on the last one")
            return
        self.busy, page = True, self.stack.get_visible_child_name()
        self.stack.set_sensitive(False)
        self.spin.start()
        self.say(doing + " …")

        def end(ok, out, err):
            self.busy = False
            self.stack.set_sensitive(True)
            self.spin.stop()
            self.say("")
            try:
                r = json.loads(out) if ok else None
            except ValueError:
                r = None
            if r is not None:
                done(r)
            else:
                why = err.strip().removeprefix("nspire: ") or "it did not work"
                if not (failed and failed(why)):
                    self.say(why)
            if self.stack.get_visible_child_name() != page:  # another page was chosen meanwhile
                self.go(self.stack.get_visible_child_name())

        run_async([tool("nspire"), args[0], "--json", *args[1:]], end)

    def ask(self, message, detail, yes, do):
        dlg = Gtk.AlertDialog(message=message, detail=detail, buttons=["Cancel", yes], cancel_button=0, default_button=0)

        def got(d, res):
            try:
                if d.choose_finish(res) == 1:
                    do()
            except GLib.Error:
                pass

        dlg.choose(self, None, got)

    def pick(self, title, patterns, do, start=None):
        """Files of this machine: do([paths])."""
        only = Gtk.FileFilter(name=" ".join(patterns))
        for p in patterns:
            only.add_pattern(p)
        dlg = Gtk.FileDialog(title=title, default_filter=only)
        if start and os.path.isdir(start):
            dlg.set_initial_folder(Gio.File.new_for_path(start))

        def got(d, res):
            try:
                do([f.get_path() for f in d.open_multiple_finish(res) if f.get_path()])
            except GLib.Error:
                pass

        dlg.open_multiple(self, None, got)

    def show_file(self, path):
        Gio.AppInfo.launch_default_for_uri(GLib.filename_to_uri(path), None)

    # ---- calculator ----
    def fill_calculator(self, box):
        def show(i):
            clear(box)
            tiles = Gtk.Box(spacing=12, homogeneous=True)
            tiles.append(tile("system", i["os"], i["name"]))
            tiles.append(tile("free", size(i["free"]), f"of {size(i['total'])}"))
            tiles.append(tile("battery", i["battery"], "this model does not tell; its own screen does" if i["battery"] == "unknown" else ""))
            box.append(tiles)
            box.append(panel("backup", label("Saves every file of the calculator in a new folder. Nothing on it changes.", wrap=True),
                             row(button("Back up everything", self.backup, cls="go"), button("open folder", lambda: self.show_file(DATA)))))

        self.nspire(["info"], show, "asking the calculator")

    def backup(self):
        def done(r):
            missing = f", {len(r['failed'])} not: " + "; ".join(r["failed"]) if r["failed"] else ""
            self.say(f"{r['saved']} files saved in {r['to']}{missing}")

        self.nspire(["backup"], done, "saving every file")

    # ---- files ----
    def up(self):
        """Escape in a folder goes to the one above."""
        if self.stack.get_visible_child_name() == "files" and self.folder != "/" and not self.busy:
            self.open(os.path.dirname(self.folder))
            return True
        return False

    def open(self, folder):
        self.folder = folder
        self.go("files")

    def fill_files(self, box, said=""):
        def gone(_why):
            if self.folder == "/":
                return False
            self.folder = "/"  # another calculator, or the folder was deleted on it
            self.go("files")
            return True

        def show(r):
            clear(box)
            bar = row(button("↑", lambda: self.open(os.path.dirname(self.folder)), "the folder above (Escape)"), ell(label(self.folder, "mono"), 60),
                      button("new folder", self.new_folder), button("Upload", self.upload, ".tns documents, .py and .lua scripts; or drop them on the window", "go"))
            bar.get_first_child().set_sensitive(self.folder != "/")
            box.append(bar)
            if not r["items"]:
                box.append(label("nothing here", "dim"))
            for i in r["items"]:
                box.append(self.file_row(i))
            if said:
                self.say(said)

        self.nspire(["ls", self.folder], show, "reading the folder", gone)

    def file_row(self, i):
        name, path = i["name"], self.folder.rstrip("/") + "/" + i["name"]
        r = hbox(8)
        if i["dir"]:
            b = button(name + "/", lambda: self.open(path), "open")
            b.set_hexpand(True)
            b.get_child().set_xalign(0)
            r.append(b)
        else:
            r.append(ell(label(name), 60))
            r.append(label(size(i["size"]), "dim"))
            r.append(button("download", lambda: self.download(path), "into a folder you choose"))
        r.append(button("rename", lambda: self.rename(i, path)))
        r.append(button("delete", lambda: self.ask(f"Delete {name}?", f"{path} is deleted from the calculator. This cannot be undone.", "Delete",
                                                   lambda: self.change(["rm", "--yes", "--", path], f"deleted {name}"))))
        if not name_ok(name):
            r.set_sensitive(False)
        return r

    def change(self, args, said):
        """A command that changes the folder, then the folder as it is now."""
        self.nspire(args, lambda _r: self.refill(said), "working")

    def refill(self, said):
        if self.stack.get_visible_child_name() == "files":
            self.fill_files(self.body["files"], said)
        else:
            self.say(said)

    def name_line(self, text, do_label, do):
        """A field at the top of the list, for a name."""
        box = self.body["files"]
        if getattr(self, "line", None) and self.line.get_parent() is box:
            box.remove(self.line)
        e = Gtk.Entry(text=text, hexpand=True)

        def go():
            if name_ok(e.get_text().strip()):
                do(e.get_text().strip())
            else:
                self.say("that is not a name the calculator can have")

        e.connect("activate", lambda *_: go())
        self.line = row(e, button(do_label, go, cls="go"), button("cancel", lambda: box.remove(self.line)))
        box.insert_child_after(self.line, box.get_first_child())
        e.grab_focus()
        e.select_region(0, len(os.path.splitext(text)[0]))

    def new_folder(self):
        self.name_line("", "create", lambda n: self.change(["mkdir", "--", f"{self.folder}/{n}"], f"created {n}"))

    def rename(self, i, path):
        def do(n):
            if not i["dir"] and os.path.splitext(i["name"])[1] and not os.path.splitext(n)[1]:
                n += os.path.splitext(i["name"])[1]  # without .tns the calculator does not show it
            self.change(["mv", "--", path, f"{self.folder}/{n}"], f"renamed to {n}")

        self.name_line(i["name"], "rename", do)

    def download(self, path):
        dlg = Gtk.FileDialog(title="Download into")
        dl = os.path.expanduser("~/dl")
        if os.path.isdir(dl):
            dlg.set_initial_folder(Gio.File.new_for_path(dl))

        def got(d, res):
            try:
                to = d.select_folder_finish(res).get_path()
            except GLib.Error:
                return
            self.nspire(["get", f"--to={to}", "--", path], lambda r: self.say("saved " + r["saved"][0]), "downloading")

        dlg.select_folder(self, None, got)

    def upload(self):
        self.pick("Send to the calculator", ("*.tns", "*.py", "*.lua"), self.send)

    def send(self, paths):
        """Documents go as they are; scripts are for the Scripts page, which converts them."""
        docs, scripts = [p for p in paths if p.endswith(".tns")], [p for p in paths if p.endswith((".py", ".lua"))]
        if scripts and not docs:
            self.add_scripts(scripts)
            self.go("scripts")
        elif docs and len(docs) == len(paths):
            self.sending(["put", f"--to={self.folder}"], docs, lambda _r: self.refill(f"sent {len(docs)}"))
        elif paths:
            self.say("only .tns documents can be sent; scripts (.py, .lua) by themselves, they are converted first")

    def sending(self, opts, files, done):
        """An upload; when it would overwrite something, it asks, and sends again with --replace."""
        def failed(why):
            if THERE not in why:
                return False
            self.ask("Replace what is on the calculator?", why.split(" is " + THERE)[0], "Replace",
                     lambda: self.nspire([*opts, "--replace", "--", *files], done, "sending"))
            return True

        self.nspire([*opts, "--", *files], done, "sending", failed)

    def on_drop(self, _t, files, _x, _y):
        self.send([f.get_path() for f in files.get_files() if f.get_path()])
        return True

    # ---- screenshots ----
    def fill_screenshots(self, box):
        box.append(row(button("Take a screenshot", self.shoot, cls="go"), button("open folder", lambda: self.show_file(DATA))))
        if self.last and os.path.isfile(self.last):
            pic = Gtk.Picture.new_for_filename(self.last)
            pic.set_alternative_text("the calculator's screen")
            pic.set_size_request(480, 360)
            pic.set_halign(Gtk.Align.START)
            box.append(pic)
            box.append(row(button("copy", self.copy, "the picture into the clipboard"), ell(label(self.last, "dim"), 80)))
        else:
            box.append(label("Each one is saved as a PNG in the folder.", "dim"))

    def shoot(self):
        def done(r):
            self.last = r["file"]
            if self.stack.get_visible_child_name() == "screenshots":
                self.go("screenshots")

        self.nspire(["shot"], done, "taking the picture")

    def copy(self):
        try:
            tex = Gdk.Texture.new_from_filename(self.last)
        except GLib.Error as e:
            self.say(e.message)
            return
        self.get_clipboard().set(tex)
        self.say("copied (it stays in the clipboard while this window is open)")

    # ---- scripts ----
    def add_scripts(self, paths):
        self.scripts += [p for p in paths if p not in self.scripts]

    def fill_scripts(self, box):
        box.append(label("One document from one or more .py files (the first one opens), or from one .lua file.", "dim", wrap=True))

        def add(paths):
            self.add_scripts(paths)
            self.go("scripts")

        def drop(p):
            self.scripts.remove(p)
            self.go("scripts")

        for p in self.scripts:
            box.append(row(ell(label(p), 80), button("remove", lambda p=p: drop(p), "from this list; the file stays")))
        box.append(row(button("add scripts", lambda: self.pick("Scripts", ("*.py", "*.lua"), add))))
        if not self.scripts:
            return
        to = Gtk.Entry(text=self.folder, hexpand=True, tooltip_text="the folder on the calculator")
        self.scripts_row = row(button("Convert", lambda: self.nspire(["make", "--", *self.scripts], lambda r: self.say("saved " + r["file"]), "converting"),
                                      "only a .tns file here"),
                               button("Convert and send", lambda: self.sending(["make", "--send", f"--to={to.get_text().strip() or '/'}"], self.scripts,
                                                                               lambda r: self.say("sent " + r["sent"][0])), cls="go"),
                               label("to"), to)
        box.append(self.scripts_row)

    # ---- tools ----
    def fill_tools(self, box):
        box.append(panel("leave Press-to-Test",
                         label("Sends TI's document “Exit Test Mode”. The calculator restarts, and everything made in Press-to-Test is deleted. "
                               "Not tried on a real calculator yet, so do not count on it before an exam. The sure ways: a second calculator and a cable, or TI's CX II Connect on Windows, a Mac or a Chromebook.", wrap=True),
                         row(button("Leave Press-to-Test", lambda: self.ask("Leave Press-to-Test?", "Everything made in it is deleted, and the calculator restarts.",
                                                                            "Leave", lambda: self.nspire(["exit-test", "--yes"], lambda _r: self.say("sent: the calculator should restart now"), "sending"))))))
        self.os_box = panel("operating system", label("A failure can leave the calculator needing recovery, and an older version is usually refused, so an update cannot be undone. "
                                                      f"Put OS files into {DATA}/os, or choose one.", wrap=True),
                            row(button("choose a version …", self.list_os), button("TI's download page", lambda: Gio.AppInfo.launch_default_for_uri(TI, None))))
        self.os_list = vbox(6)
        self.os_box.append(self.os_list)
        box.append(self.os_box)
        emu = button("Start Firebird", lambda: Gio.Subprocess.new(["firebird-emu"], Gio.SubprocessFlags.NONE))
        emu.set_sensitive(shutil.which("firebird-emu") is not None)
        box.append(panel("the calculator on the screen",
                         label("The emulator Firebird needs the boot files of your own calculator. Reading them out takes Ndless, which runs on "
                               "OS 6.2.0.333 and 6.4.0.74 of the CX II, but not on 6.3.", wrap=True), row(emu)))

    def list_os(self):
        def show(r):
            clear(self.os_list)
            self.os_list.append(label(f"installed: {r['installed']}", "mono"))
            for f in r["files"]:
                self.os_row(f["file"], f["version"], f["name"], r["installed"])
            if not r["files"]:
                self.os_list.append(label(f"no files in {r['folder']}", "dim"))
            self.os_list.append(row(button("another file …", lambda: self.pick("An OS file", ("*" + r["ext"],), other))))

            def other(paths):
                for p in paths:
                    try:
                        f = os_file(p)
                    except OSError as e:
                        self.say(str(e))
                        continue
                    self.os_row(p, f["version"], f["name"], r["installed"])

        self.nspire(["os"], show, "asking for the version")

    def os_row(self, path, version, name, installed):
        mark = "" if not version else "installed" if version == installed else "older: probably refused" if number(version) < number(installed) else "newer"
        self.os_list.append(row(label(version or "version unknown", "mono"), ell(label(name), 40), label(mark, "warn" if mark.startswith("older") else "dim"),
                                button("install …", lambda: self.confirm_os(path, version or name, mark))))

    def confirm_os(self, path, want, mark):
        """The charge confirmed and the version typed: only then the button works."""
        clear(self.os_list)
        full = Gtk.CheckButton(label="the calculator's own screen shows a well charged battery")
        typed = Gtk.Entry(placeholder_text=want, hexpand=True)
        go = button("Install", lambda: self.nspire(["os", "--charged", f"--confirm={typed.get_text().strip()}", "--", path],
                                                   lambda r: self.say(f"{r['installed']} was sent: leave the cable in until the calculator has restarted"),
                                                   "installing: do not unplug the calculator"), cls="go")

        def ready(*_):
            go.set_sensitive(full.get_active() and typed.get_text().strip() == want)

        full.connect("toggled", ready)
        typed.connect("changed", ready)
        ready()
        for w in (label(f"Install {want}{' (' + mark + ')' if mark else ''}. Back up first.", wrap=True), full, label(f"Type {want} to confirm:"),
                  row(typed, go, button("cancel", lambda: clear(self.os_list)))):
            self.os_list.append(w)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="hub.nspire", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def do_command_line(self, cl):
        args = cl.get_arguments()[1:]
        win = self.get_active_window()
        if win is None:
            start_css()
            win = Window(self)
        win.go(args[0] if args else "calculator")
        win.present()
        return 0


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
