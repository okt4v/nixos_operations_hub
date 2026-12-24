"""The bkmarker window's other pages: Ask and Discover (Claude), Add (save, import, export), Sort (categories and tags), Upkeep
(what is gone, unreadable, double, thrown away). A mixin of the window."""

import os
import re

from gi.repository import GLib, Gtk

from bkmarkerkit import CategoryButton, SiteIcon, ago, meta, mini, name_of
from bkmarker import ai, fetch, files, work
from bkmarker.store import MINE, TRASH_DAYS, Store
from bkmarker.urls import extract
from hubgtk import button, clear, hbox, in_thread, label, vbox
from learnkit import markup, rich, scrolled, section, text_view, tile, tv_text

HTTP = {0: "no answer", 401: "wants a login", 403: "turns robots away", 404: "not there", 410: "taken down", 429: "wants a pause", 451: "blocked by law"}
SHOWN = 100  # rows on a page at once: the rest comes as you work through them


class TidyPages:
    # ------------------------------------------------------------------ ask --
    def page_ask(self):
        self.talk, self.asking = [], False
        box = vbox(10)
        self.ask_log = vbox(10, valign=Gtk.Align.END)
        self.ask_sc = scrolled(self.ask_log)
        box.append(self.ask_sc)
        row = hbox(8)
        self.ask_q = Gtk.Entry(placeholder_text="what do I have for…   which of these would you use to…", hexpand=True)
        self.ask_q.add_css_class("find")
        self.ask_q.connect("activate", lambda *_: self.send_ask())
        row.append(self.ask_q)
        row.append(button("ask", self.send_ask, "Enter", "go"))
        row.append(button("new", self.new_ask, "begin again: what was said before no longer counts"))
        box.append(row)
        self.new_ask()
        return box

    def new_ask(self):
        self.talk = []
        clear(self.ask_log)
        self.ask_log.set_valign(Gtk.Align.FILL)  # the beginning in the middle, the talk at the bottom
        b = vbox(8, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, vexpand=True)
        b.append(label("◐", "big", xalign=0.5))
        b.append(label("Claude answers from the links you saved. It sees the ones that fit your question best.", "dim", xalign=0.5, wrap=True))
        big = sorted(self.store.categories(), key=lambda c: -c[1])[:3]  # the questions are about what is in this library
        for q in ["What have I saved and never opened that is worth an evening?"] + [f"What is the best of what I saved about {c}?" for c, _n in big[:2]] if big else \
                ["What have I saved and never opened that is worth an evening?", "Where do I begin with something new, with what I have?"]:
            chip = button(q, lambda q=q: (self.ask_q.set_text(q), self.send_ask()), None, "chip")
            chip.set_halign(Gtk.Align.CENTER)
            b.append(chip)
        self.ask_log.append(b)

    def bubble(self, who, child):
        b = hbox(0, halign=Gtk.Align.END if who == "me" else Gtk.Align.START)
        v = vbox(6)
        v.add_css_class("bubble")
        v.add_css_class(who)
        v.append(child)
        b.append(v)
        (b.set_margin_start if who == "me" else b.set_margin_end)(90)
        self.ask_log.append(b)
        GLib.timeout_add(80, lambda: (self.ask_sc.get_vadjustment().set_value(1e9), False)[1])
        return b, v

    def send_ask(self):
        q = self.ask_q.get_text().strip()
        if not q or self.asking:
            return
        if not self.talk:
            clear(self.ask_log)
        self.ask_log.set_valign(Gtk.Align.END)
        self.ask_q.set_text("")
        self.asking = True
        self.bubble("me", label(q, wrap=True))
        wait, _v = self.bubble("ai", label("Claude looks through your links…", "dim"))
        about = " ".join([x for x, _a in self.talk[-1:]] + [q])  # "and for beginners?" means little alone
        talk = list(self.talk)

        def ready(vec):
            rows = self.store.for_question(about, vec)
            cats = [c for c, _n in self.store.categories()]
            in_thread(lambda: ai.ask(q, rows, talk, cats), lambda a, err: done(rows, a, err))

        def done(rows, answer, err):
            self.asking = False
            if wait.get_parent() is self.ask_log:
                self.ask_log.remove(wait)
            if err:
                return self.bubble("ai", label(err, "down", wrap=True))
            self.talk.append((q, answer))
            lb = rich(answer)
            known = {r["id"]: r for r in rows}
            named = list(dict.fromkeys(int(n) for n in re.findall(r"#(\d+)", answer) if int(n) in known))
            m = re.sub(r"\s*\[((?:#\d+[,;\s]*)+)\]", lambda g: "".join(f' <a href="bk:{n}">↗</a>' for n in re.findall(r"\d+", g.group(1)) if int(n) in known), markup(answer))
            lb.set_markup(m)
            lb.connect("activate-link", lambda _l, uri: uri.startswith("bk:") and (self.show_link(int(uri[3:])) or True))
            _b, v = self.bubble("ai", lb)
            for n in named[:8]:
                v.append(mini(known[n], self.show_link))

        self.want_vector(about, ready)

    # ------------------------------------------------------------- discover --
    def page_discover(self):
        box = vbox(10)
        row = hbox(8)
        self.di_q = Gtk.Entry(placeholder_text="what are you looking for?   a good introduction to…   tools for…", hexpand=True)
        self.di_q.add_css_class("find")
        self.di_q.connect("activate", lambda *_: self.discover())
        row.append(self.di_q)
        self.di_go = button("search the web", self.discover, "Claude searches and picks; what you have already is left out (about a minute)", "go")
        row.append(self.di_go)
        box.append(row)
        self.di_say = label("Pages you do not have yet, found by Claude. Or pick a link and use “find more” there.", "dim", wrap=True)
        box.append(self.di_say)
        self.di_list = vbox(6)
        box.append(scrolled(self.di_list))
        return box

    def discover(self, like=None):
        wish = "" if like else self.di_q.get_text().strip()
        if not (wish or like) or not self.di_go.get_sensitive():
            return
        self.di_go.set_sensitive(False)
        clear(self.di_list)
        self.di_say.set_text(f"Claude searches the web for {'more like ' + name_of(like) if like else wish}…")

        def ready(vec):
            near = [r["url"] for r in self.store.for_question(wish or name_of(like), vec, 40)]
            in_thread(lambda: ai.discover(wish, near, like), done)

        def done(got, err):
            self.di_go.set_sensitive(True)
            new = [g for g in got or [] if not self.store.by_url(g["url"])]
            self.di_say.set_text(err or (f"{len(new)} found for {'more like ' + name_of(like) if like else wish}" if new else "nothing that you do not have already"))
            self.show_finds([(g, g["why"], {}) for g in new])

        self.want_vector(wish or name_of(like), ready)

    def discover_like(self, r):
        self.go("discover")
        self.discover(r)

    def discover_repos(self, r):
        self.go("discover")
        clear(self.di_list)
        self.di_say.set_text(f"asking GitHub for repositories like {name_of(r)}…")

        def done(res, err):
            repos, wrong = res or ([], err)
            self.di_say.set_text(wrong or f"on the topics of {name_of(r)}, most stars first")
            self.show_finds([({"url": g["url"], "title": g["name"]}, f"★ {g['stars']:,}   {g['language']}\n{g['description']}", {"gh": g})
                             for g in repos if g["url"].lower() != r["url"].lower()])

        in_thread(lambda: fetch.similar_repos(r), done)

    def show_finds(self, finds):
        clear(self.di_list)
        for g, why, more in finds:
            row = hbox(10)
            row.add_css_class("planrow")
            v = vbox(2, hexpand=True)
            v.append(label(g["title"], "b", wrap=True))
            v.append(label(why.strip(), wrap=True))
            u = label(g["url"], "meta")
            u.set_ellipsize(3)
            v.append(u)
            row.append(v)
            acts = hbox(6, valign=Gtk.Align.CENTER)
            acts.append(button("look", lambda u=g["url"]: self.browse_to(u), "in the browser"))
            save = button("save", lambda: None, None, "go")

            def keep(_b, g=g, more=more):
                self.store.add([g | more], "discover")
                self.start_work()
                self.changed(f"saved {g['title'][:60]}")
                _b.set_sensitive(False)
                _b.set_label("saved")

            save.connect("clicked", keep)
            if self.store.by_url(g["url"]):
                save.set_sensitive(False)
                save.set_label("saved")
            acts.append(save)
            row.append(acts)
            self.di_list.append(row)

    # ------------------------------------------------------------------ add --
    def page_add(self):
        cols = hbox(14, homogeneous=True)
        left, right = vbox(12), vbox(12)
        p = vbox(8, vexpand=True)
        p.add_css_class("panel2")
        p.append(section("links, or any text with links in it"))
        self.ad_text = text_view(height_request=150)
        self.ad_text.get_buffer().connect("changed", lambda *_: self.count_links())
        p.append(scrolled(self.ad_text))
        row = hbox(8)
        self.ad_cat = CategoryButton(lambda: self.store.categories(), lambda _c: None, none="category")
        row.append(self.ad_cat)
        self.ad_tags = Gtk.Entry(placeholder_text="tags", hexpand=True)
        row.append(self.ad_tags)
        self.ad_later = Gtk.CheckButton(label="for later")
        row.append(self.ad_later)
        self.ad_go = button("save", self.save_text, None, "go")
        self.ad_go.set_sensitive(False)
        row.append(self.ad_go)
        p.append(row)
        left.append(p)
        h = vbox(4)
        h.add_css_class("panel2")
        h.append(section("quicker"))
        for k, t in (("Super+Shift+B", "saves the link in the clipboard, from anywhere"), ("Ctrl+V", "in this window does the same"),
                     ("drag", "a link, some text or a file onto this window"), ("bkmarker add", "in a terminal")):
            r = hbox(8)
            r.append(label(k, "mono", "acc"))
            r.append(label(t, "dim", wrap=True))
            h.append(r)
        left.append(h)

        b = vbox(8)
        b.add_css_class("panel2")
        b.append(section("from a browser on this machine"))
        self.ad_browsers = hbox(6)
        b.append(self.ad_browsers)
        b.append(label("Its folders become categories, the ones inside them tags. Again later: only what is new is added.", "dim", wrap=True))
        right.append(b)
        f = vbox(8)
        f.add_css_class("panel2")
        f.append(section("from a file"))
        f.append(button("choose a file…", self.choose_file))
        f.append(label("A browser's exported bookmarks (HTML), a copy made here (JSON), or any text file with links in it.", "dim", wrap=True))
        right.append(f)
        g = vbox(8)
        g.add_css_class("panel2")
        g.append(section("GitHub stars"))
        row = hbox(6)
        self.ad_user = Gtk.Entry(placeholder_text="GitHub name (empty: yours, after gh auth login)", hexpand=True)
        self.ad_user.connect("activate", lambda *_: self.get_stars())
        row.append(self.ad_user)
        row.append(button("import", self.get_stars))
        g.append(row)
        right.append(g)
        o = vbox(8)
        o.add_css_class("panel2")
        o.append(section("take it with you"))
        row = hbox(6)
        row.append(button("for a browser (HTML)", lambda: self.export("html"), "into ~/dl; every browser can import it"))
        row.append(button("a copy (JSON)", lambda: self.export("json"), "into ~/dl: titles, categories, tags, notes, stars"))
        o.append(row)
        right.append(o)
        cols.append(left)
        cols.append(right)
        return scrolled(cols)  # a low window scrolls, and its wrapped lines do not set how small the window can be

    def load_add(self):
        clear(self.ad_browsers)
        here = files.browsers()
        for name, path in here.items():
            self.ad_browsers.append(button(name, lambda path=path: self.bring(lambda st: st.add(files.read_browser(path), "browser"), "reading its bookmarks…")))
        if not here:
            self.ad_browsers.append(label("none found", "dim"))
        self.ad_text.grab_focus()

    def count_links(self):
        n = len(extract(tv_text(self.ad_text)))
        self.ad_go.set_sensitive(n > 0)
        self.ad_go.set_label(f"save {n} links" if n > 1 else "save")

    def save_text(self):
        if self.add_text(tv_text(self.ad_text), {"category": self.ad_cat.cat, "tags": self.ad_tags.get_text(), "later": self.ad_later.get_active()}):
            self.ad_text.get_buffer().set_text("")

    def bring(self, how, msg):
        """An import, off the main loop, with a connection of its own: how(store) -> (new, known[, what went wrong])."""
        self.say(msg)

        def go():
            st = Store()
            try:
                return how(st)
            finally:
                st.db.close()

        def done(res, err):
            if res:
                new, known, *wrong = res
                err = "  ·  ".join(x for x in (f"{len(new)} new, {len(known)} already there", *wrong) if x)
                if new:
                    self.start_work()
            self.changed(err)

        in_thread(go, done)

    def import_path(self, path):
        self.bring(lambda st: files.import_file(st, path), f"reading {os.path.basename(path)}…")

    def choose_file(self):
        def got(dlg, res):
            try:
                self.import_path(dlg.open_finish(res).get_path())
            except GLib.Error:
                pass  # closed without choosing

        Gtk.FileDialog(title="Bookmarks to import").open(self, None, got)

    def get_stars(self):
        user = self.ad_user.get_text().strip()
        self.bring(lambda st: files.import_stars(st, user), "asking GitHub…")

    def export(self, kind):
        try:
            self.say("written: " + files.save_export(self.store, kind))
        except OSError as e:
            self.say(str(e))

    # ----------------------------------------------------------------- sort --
    def page_sort(self):
        self.so_hints, self.so_miss, self.so_busy, self.so_hinting = {}, set(), False, False
        cols = hbox(14)
        left = vbox(8, hexpand=True)
        top = hbox(8)
        self.so_what = Gtk.DropDown.new_from_strings(["without a category", "without tags"])
        self.so_what.connect("notify::selected", lambda *_: self.load_sort())
        top.append(self.so_what)
        self.so_n = label("", "dim", hexpand=True)
        top.append(self.so_n)
        self.so_ai = button("let Claude propose", self.sort_ai, "a category and tags for the links shown; nothing changes until you accept")
        self.so_all = button("accept all", self.accept_all, "every proposal shown", "go")
        top.append(self.so_ai)
        top.append(self.so_all)
        left.append(top)
        self.so_list = vbox(6)
        left.append(scrolled(self.so_list))
        cols.append(left)
        side = vbox(8)
        side.set_size_request(300, -1)
        side.append(section("categories"))
        self.so_cats = vbox(2)
        sc = scrolled(self.so_cats, propagate_natural_height=True, max_content_height=260)  # its own height, the tags get the rest
        sc.set_vexpand(False)
        side.append(sc)
        side.append(section("tags"))
        self.so_find = Gtk.Entry(placeholder_text="find a tag")
        self.so_find.connect("changed", lambda *_: self.fill_tags())
        side.append(self.so_find)
        self.so_tags = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=8, column_spacing=4, row_spacing=4, valign=Gtk.Align.START)
        side.append(scrolled(self.so_tags))
        cols.append(side)
        return cols

    def load_sort(self):
        tags = self.so_what.get_selected() == 1
        rows = self.store.rows("WHERE deleted_at=0 AND " + ("tags='' AND category<>''" if tags else "category=''") + " ORDER BY added_at DESC, id DESC")
        self.so_rows = rows[:SHOWN]
        self.so_n.set_text(f"{len(rows)} links" + (f", {SHOWN} of them here" if len(rows) > SHOWN else "") if rows else "")
        clear(self.so_list)
        todo = [r["id"] for r in self.so_rows if r["id"] not in self.so_hints and r["id"] not in self.so_miss]
        if not tags and todo and not self.so_hinting:  # a proposal costs 6 ms a link: not all at once on the main thread
            self.so_hinting = True
            GLib.idle_add(self.hint_step, todo)
        for r in self.so_rows:
            self.so_list.append(self.sort_row(r))
        if not rows:
            self.so_list.append(label("Everything has a category." if not tags else "Everything has tags.", "dim"))
        self.so_ai.set_sensitive(bool(rows) and not self.so_busy)
        self.so_ai.set_label("Claude thinks…" if self.so_busy else "let Claude propose")
        self.so_all.set_visible(any(r["id"] in self.so_hints for r in self.so_rows))

        clear(self.so_cats)
        for c, n in self.store.categories():
            row = hbox(6)
            b = button("", lambda c=c: self.open_cat(c), "show its links", "flat")
            b.set_child(label(c))
            b.get_child().set_ellipsize(3)
            b.set_hexpand(True)
            row.append(b)
            row.append(label(str(n), "meta"))
            row.append(self.rename_button(c, "a name that exists already joins the two; empty: its links have none", lambda new, c=c: (self.remember(self.ids_of("category=? COLLATE NOCASE", c), "category"), self.store.rename_category(c, new))))
            self.so_cats.append(row)
        self.fill_tags()

    def fill_tags(self):
        """The most used tags that match the box (200 of them: a button each); a rarer one is found by typing."""
        self.so_tags.remove_all()
        word = self.so_find.get_text().strip().lower()
        for t, n in [x for x in self.store.tags() if word in x[0]][:200]:
            self.so_tags.append(self.rename_button(t, f"{n} links. A name that exists already joins the two; empty: the tag goes", lambda new, t=t: (self.remember(self.ids_of("(','||tags||',') LIKE ?", f"%,{t},%"), "tags"), self.store.rename_tag(t, new)), f"{t} {n}", t))

    def hint_step(self, todo):
        """The categories that links like these suggest, ten at a time; the list is drawn again when there are new ones."""
        among = {r[0] for r in self.store.db.execute("SELECT id FROM links WHERE deleted_at=0")}
        found = False
        self.store.vec.refresh()
        for i in todo[:10]:
            if hint := self.store.related(i, among=among)[1]:
                self.so_hints[i] = (hint, "")
                found = True
            elif i in self.store.vec.v:  # asked and nothing: not again (a link with no vector yet may get one)
                self.so_miss.add(i)
        if todo[10:]:
            GLib.idle_add(self.hint_step, todo[10:])
            return False
        self.so_hinting = False
        if found and self.page == "sort":
            self.load_sort()
        return False

    def rename_button(self, old, tip, do, text="✎", find=None):
        mb = Gtk.MenuButton(tooltip_text=tip, halign=Gtk.Align.START)
        mb.set_child(Gtk.Label(label=text))  # a child, not a label: no arrow
        mb.add_css_class("chip")

        def make(mb):
            pop = Gtk.Popover()
            v = hbox(6)
            e = Gtk.Entry(text=old)

            def go(*_):
                new = e.get_text().strip()
                pop.popdown()
                if new != old:
                    do(new)
                    self.start_work()
                    GLib.idle_add(lambda: (self.changed(f"{old} → {new or '(none)'}"), False)[1])

            e.connect("activate", go)
            v.append(e)
            v.append(button("rename", go, None, "go"))
            if find:
                v.append(button("show", lambda: (pop.popdown(), self.open_search(f'tag:"{find}"')), "its links"))
            pop.set_child(v)
            mb.set_popover(pop)

        mb.set_create_popup_func(make)
        return mb

    def ids_of(self, cond, *val):
        return [r[0] for r in self.store.db.execute(f"SELECT id FROM links WHERE {cond}", val)]

    def open_cat(self, c):
        self.flush()
        self.filling = True
        self.q.set_text("")
        self.filling = False
        self.cat = c
        self.go("links")

    def open_search(self, text):
        self.flush()
        self.filling = True
        self.q.set_text(text)
        self.filling = False
        self.cat = None
        self.go("links")

    def sort_row(self, r):
        row = hbox(10)
        row.add_css_class("planrow")
        ic = SiteIcon()
        ic.show_for(r)
        row.append(ic)
        v = vbox(0, hexpand=True)
        b = label(name_of(r))
        b.set_ellipsize(3)
        v.append(b)
        m = label(meta(r), "meta")
        m.set_ellipsize(3)
        m.set_tooltip_text(r["description"][:400] or None)
        v.append(m)
        row.append(v)
        row.append(button("↗", lambda: self.open_link(r), "open it"))
        if r["id"] in self.so_hints:
            cat, tags = self.so_hints[r["id"]]
            text = "  ".join(x for x in (cat if not r["category"] else "", " ".join("#" + t for t in tags.split(",") if t)) if x)
            row.append(button(text + " ✓", lambda: self.accept([r["id"]]), "accept the proposal", "chip hint"))
        if not r["category"]:
            row.append(CategoryButton(lambda: self.store.categories(), lambda c: self.file_under(r, c)))
        else:
            e = Gtk.Entry(placeholder_text="tags", width_chars=14)
            e.connect("activate", lambda e: self.tag_row(r, e.get_text()))
            row.append(e)
        return row

    def tag_row(self, r, text):
        self.remember([r["id"]], "tags")
        self.store.edit(r["id"], tags=text)
        self.changed()

    def file_under(self, r, c):
        self.remember([r["id"]], "category")
        self.store.edit(r["id"], category=c)
        GLib.idle_add(lambda: (self.changed(f"filed under {c}"), False)[1])

    def accept(self, ids):
        self.remember(ids, "category", "tags")
        for i in ids:
            cat, tags = self.so_hints.pop(i)
            r = self.store.get(i)
            self.store.edit(i, category=r["category"] or cat, tags=r["tags"] + "," + tags)
        self.start_work()
        self.changed(f"{len(ids)} filed" if len(ids) > 1 else "filed")

    def accept_all(self):
        self.accept([r["id"] for r in self.so_rows if r["id"] in self.so_hints])

    def sort_ai(self):
        rows = [self.store.get(r["id"]) for r in self.so_rows[:40]]
        cats, tags = [c for c, _n in self.store.categories()], [t for t, _n in self.store.tags()]
        self.so_busy = True
        self.load_sort()

        def done(got, err):
            self.so_busy = False
            self.so_hints |= {i: h for i, h in (got or {}).items() if any(h)}
            self.say(err or f"{len(got)} proposals: accept them one by one or all")
            self.load_sort()

        in_thread(lambda: ai.sort(rows, cats, tags), done)

    # --------------------------------------------------------------- upkeep --
    def page_upkeep(self):
        self.up_what = "gone"
        box = vbox(10)
        self.up_tiles = hbox(10, homogeneous=True)
        box.append(self.up_tiles)
        row = hbox(8)
        self.up_say = label("", "dim", hexpand=True, wrap=True)
        row.append(self.up_say)
        self.up_act = button("", lambda: self.up_do(), None, "go")
        self.up_arc = button("read their archived copies", self.read_archive, "asks archive.org, the Wayback Machine, for each: then the search finds what these pages say")
        row.append(self.up_arc)
        row.append(self.up_act)
        box.append(row)
        self.up_list = vbox(6)
        box.append(scrolled(self.up_list))
        return box

    def load_upkeep(self):
        c = self.store.counts()
        doubles = self.store.duplicates()
        clear(self.up_tiles)
        for k, n, sub in (("gone", c["dead"], f"checked {ago(c['checked'])}" if c["checked"] else "never checked"), ("unreadable", c["failed"], "found by title only"),
                          ("double", len(doubles), "the same page twice"), ("trash", c["trash"], f"kept for {TRASH_DAYS} days")):
            b = Gtk.Button(child=tile(k, str(n), sub, "warn" if n and k in ("gone", "double") else ""))
            b.get_child().remove_css_class("tile")
            b.add_css_class("tile")
            if k == self.up_what:
                b.add_css_class("on")
            b.connect("clicked", lambda _b, k=k: (setattr(self, "up_what", k), self.load_upkeep()))
            self.up_tiles.append(b)
        clear(self.up_list)
        what, checking = self.up_what, work.busy(self.store, "check")
        say, act, do = {"gone": ("Pages that answered “not there”, or whose site no longer exists.", "checking…" if checking else "check every link now", lambda: self.check_links()),
                        "unreadable": ("They may well open in the browser: many sites turn robots away. Add a note or tags, so you find them.", "try them all again", self.retry_all),
                        "double": ("Joining keeps the oldest, with the tags and notes of both; the other goes to the trash.", "join them all", lambda: self.join(doubles)),
                        "trash": (f"Links here are gone for good after {TRASH_DAYS} days.", "empty the trash", self.empty_trash)}[what]
        self.up_say.set_text(self.store.meta("check") + ".  " + say if what == "gone" and self.store.meta("check") else say)
        self.up_act.set_label(act)
        self.up_arc.set_visible(what in ("gone", "unreadable") and bool(self.archive_wanted()))
        self.up_do = do
        rows = {"gone": "dead=1 AND deleted_at=0", "unreadable": "fetch_status='failed' AND deleted_at=0", "trash": "deleted_at>0"}.get(what)
        rows = self.store.rows(f"WHERE {rows} ORDER BY deleted_at DESC, title COLLATE NOCASE LIMIT 300") if rows else []
        self.up_act.set_sensitive(bool(rows or (doubles and what == "double")) if what != "gone" else not checking)
        for r in rows:
            acts = [("restore", lambda r=r: self.back(r), "out of the trash")] if what == "trash" else [
                ("open", lambda r=r: self.open_link(r), "in the browser"),
                ("archive", lambda r=r: self.browse_to("https://web.archive.org/web/" + r["url"]), "the Wayback Machine's copy"),
                ("trash", lambda r=r: self.throw(r), "Ctrl+Z brings it back")]
            sub = {"gone": HTTP.get(r["http_status"], f"HTTP {r['http_status']}") if r["http_status"] else "the site does not exist",
                   "unreadable": HTTP.get(r["http_status"], f"HTTP {r['http_status']}"), "trash": f"thrown away {ago(r['deleted_at'])}"}[what]
            self.up_list.append(self.upkeep_row([r], acts, sub))
        if what == "double":
            for g in doubles[:SHOWN]:
                self.up_list.append(self.upkeep_row(g, [("join", lambda g=g: self.join([g]), "keep the first, with everything you wrote")], ""))
            titles = self.store.same_title()  # only a guess: no button for all of them
            if titles:
                self.up_list.append(label("same title: often different pages of one site, look before you join", "dim"))
            for g in titles[:SHOWN]:
                self.up_list.append(self.upkeep_row(g, [("join", lambda g=g: self.join([g]), "keep the first, with everything you wrote")], "same title"))
        if not self.up_list.get_first_child():
            self.up_list.append(label({"gone": "No link is known to be gone.", "unreadable": "Every page could be read.", "double": "Nothing is saved twice.", "trash": "The trash is empty."}[what], "dim"))

    def upkeep_row(self, links, acts, sub):
        row = hbox(10)
        row.add_css_class("planrow")
        v = vbox(2, hexpand=True)
        for r in links:
            m = mini(r, self.show_link, "  ·  ".join(x for x in (sub, r["url"]) if x))
            v.append(m)
        row.append(v)
        a = hbox(6, valign=Gtk.Align.CENTER)
        for t, cb, tip in acts:
            a.append(button(t, cb, tip))
        row.append(a)
        return row

    def back(self, r):
        self.store.restore([r["id"]])
        self.changed("back again")

    def throw(self, r):
        self.remember([r["id"]], "deleted_at")
        self.store.trash([r["id"]])
        self.changed(f"in the trash: {name_of(r)[:60]}   (Ctrl+Z brings it back)")

    def join(self, groups):
        self.remember([r["id"] for g in groups for r in g], *MINE)
        for g in groups:
            self.store.merge([r["id"] for r in g])
        self.start_work()
        self.changed(f"{len(groups)} joined")

    def archive_wanted(self):
        """The links of the page whose text nobody has yet."""
        return [r[0] for r in self.store.db.execute("SELECT id FROM links WHERE deleted_at=0 AND archived=0 AND body='' AND "
                                                    + ("dead=1" if self.up_what == "gone" else "fetch_status='failed'"))]

    def read_archive(self):
        ids = self.archive_wanted()
        self.store.again(ids, "archive")
        self.start_work()
        self.changed(f"looking for archived copies of {len(ids)} pages; the ones there are none of come back here")

    def retry_all(self):
        self.store.again()
        self.start_work()
        self.changed("reading them again")

    def check_links(self):
        work.start("check")
        self.say("every site is asked whether the page is still there; you can go on meanwhile")
        GLib.timeout_add(700, lambda: (self.changed(), False)[1])

    def empty_trash(self):
        n = self.store.counts()["trash"]
        dlg = Gtk.AlertDialog(message=f"Delete {n} links for good?", detail="With their tags and notes. This cannot be undone.", buttons=["Cancel", "Delete"], cancel_button=0, default_button=0)

        def got(d, res):
            try:
                yes = d.choose_finish(res) == 1
            except GLib.Error:
                yes = False
            if yes:
                self.store.empty_trash()
                self.undo.clear()
                self.changed(f"{n} deleted")

        dlg.choose(self, None, got)
