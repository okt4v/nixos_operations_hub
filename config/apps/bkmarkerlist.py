"""The Links, Videos and Read later pages of the bkmarker window: one page, three views of the library. Categories on the left, the
list (or the grid of videos), and the link you picked on the right, where it is edited in place. A mixin of the window."""

import subprocess

from gi.repository import Gdk, Gio, GLib, Gtk

from bkmarkerkit import CategoryButton, Item, SiteIcon, ago, link_factory, mini, name_of, shot, texture, video_factory
from bkmarker import ai, fetch
from bkmarker.store import DATA, SORTS, parse, tags_of
from bkmarker.urls import duration, github_repo, quote, youtube_id
from hubgtk import button, clear, hbox, in_thread, label, vbox
from learnkit import menu_button, padded, scrolled, section, text_view, tv_text

SECTIONS = ("links", "videos", "later")


class ListPage:
    def page_browse(self):
        self.section, self.cat, self.rows, self.cur = "links", None, [], None
        self.filling = self.moved = False
        self.vec_for, self.vec = "", None
        box = vbox(10)
        top = hbox(8)
        self.q = Gtk.SearchEntry(placeholder_text="search by words or by meaning   ( / )      tag:x  site:x  is:star  is:unread", hexpand=True, search_delay=120)
        self.q.set_tooltip_text("Every word of the saved pages counts, and what they are about.\nFilters: cat:x tag:x site:github.com is:star is:later is:unread is:dead is:failed\n"
                                "↑ ↓ move, Enter opens, Escape clears")
        self.q.add_css_class("find")
        self.q.connect("search-changed", lambda *_: self.search(True))
        top.append(self.q)
        self.sort = Gtk.DropDown.new_from_strings(["best first", *SORTS])
        self.sort.set_tooltip_text("the order: best first means the newest while nothing is searched")
        self.sort.connect("notify::selected", lambda *_: self.search(True))
        self.cat_pick = CategoryButton(lambda: self.store.categories(self.section), self.filter_cat, none="all categories")
        self.cat_pick.set_visible(False)
        top.append(self.cat_pick)
        top.append(self.sort)
        box.append(top)

        body = hbox(12, vexpand=True)
        cats = self.cat_side = vbox(4)
        cats.add_css_class("cats")
        cats.set_size_request(190, -1)
        self.cat_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, tab_behavior=Gtk.ListTabBehavior.ITEM)
        self.cat_list.connect("row-selected", self.on_cat)
        cats.append(scrolled(self.cat_list))
        body.append(cats)

        self.model = Gio.ListStore(item_type=Item)
        self.sel = Gtk.MultiSelection(model=self.model)
        self.sel.connect("selection-changed", self.on_pick)
        self.lv = Gtk.ListView(model=self.sel, factory=link_factory(lambda r: self.chosen() if r["id"] in self.chosen() else [r["id"]]), tab_behavior=Gtk.ListTabBehavior.ITEM)
        self.gv = Gtk.GridView(factory=video_factory(), min_columns=1, max_columns=5, tab_behavior=Gtk.ListTabBehavior.ITEM)
        for v in (self.lv, self.gv):
            v.connect("activate", lambda _v, i: self.open_link(self.rows[i]))
        self.views = Gtk.Stack(hexpand=True)
        self.views.add_named(scrolled(self.lv), "list")
        self.views.add_named(scrolled(self.gv), "grid")
        self.empty = vbox(8, valign=Gtk.Align.CENTER)
        self.empty.append(label("⌕", "big", xalign=0.5))
        self.empty_text = label("", "dim", xalign=0.5, wrap=True)
        self.empty_text.set_justify(Gtk.Justification.CENTER)
        self.empty.append(self.empty_text)
        self.views.add_named(self.empty, "empty")
        mid = vbox(4)
        self.found = button("", self.other_section, None, "flat")
        self.found.set_halign(Gtk.Align.START)
        mid.append(self.views)
        mid.append(self.found)

        pane = Gtk.Paned(hexpand=True, shrink_start_child=False, shrink_end_child=False, resize_end_child=False)
        pane.set_start_child(mid)
        pane.set_end_child(self.build_detail())
        self.pane = pane
        body.append(pane)
        box.append(body)
        return box

    # ----------------------------------------------------------------- list --
    def load_browse(self):
        self.views.set_visible_child_name("list")
        grid = self.section == "videos"
        (self.lv if grid else self.gv).set_model(None)
        (self.gv if grid else self.lv).set_model(self.sel)
        self.fill_cats()
        self.search(True)

    def query(self):
        q = parse(self.q.get_text()) | {"section": self.section}
        if self.cat is not None and "cat" not in q:  # a typed cat: wins
            q["category"] = self.cat
        return q

    def search(self, top=False):
        """The list again. top: something else is searched, so begin at the top (else keep the place and the picked link)."""
        if self.filling:
            return
        if top:
            self.moved = False  # nothing picked by hand yet: the best one is
        q = self.query()
        text = q["text"]
        vec = self.vec if text and text == self.vec_for else None
        if text and text != self.vec_for:
            self.want_vector(text, lambda v, text=text: self.got_vector(text, v), True)
        name = ["", *SORTS][self.sort.get_selected()]
        self.show_rows(self.store.search(q, vec, name), top)
        self.found.set_label(f"{len(self.rows)} {'found' if text else 'links' if self.section != 'videos' else 'videos'}")
        self.found.set_visible(bool(self.rows or text))
        self.found.other = None
        if self.others_at:
            GLib.source_remove(self.others_at)
            self.others_at = 0
        if text and self.section != "later":  # "n in Videos too" is two more searches: when typing has paused
            self.others_at = GLib.timeout_add(150, self.others, q, vec)

    others_at = 0

    def others(self, q, vec):
        self.others_at = 0
        if self.query() != q:
            return False
        found = [(s, len(self.store.search(q | {"section": s}, vec, limit=500))) for s in SECTIONS[:2] if s != self.section]
        more = next(((s, n) for s, n in found if n), None)
        self.found.set_label(f"{len(self.rows)} found" + (f"   ·   {more[1]} in {more[0].capitalize()} too →" if more else ""))
        self.found.other = more and more[0]
        return False

    def got_vector(self, text, vec):
        self.vec_for, self.vec = text, vec
        if self.on_browse() and self.query()["text"] == text and vec:
            self.search(not self.moved)

    def other_section(self):
        if self.found.other:
            self.go(self.found.other)

    def show_rows(self, rows, top):
        keep = self.cur["id"] if self.cur else None
        several = [] if top else self.chosen()
        old, self.rows = self.rows, rows
        self.filling = True
        if [r["id"] for r in old] == [r["id"] for r in rows]:  # the same links: touch only what changed, the list stays where it is
            for i, r in enumerate(rows):
                if r != old[i]:
                    self.model.splice(i, 1, [Item(r)])
        else:
            self.model.splice(0, self.model.get_n_items(), [Item(r) for r in rows])
        self.filling = False
        self.views.set_visible_child_name("empty" if not rows else "grid" if self.section == "videos" else "list")
        if not rows:
            self.empty_text.set_text("Nothing fits." if self.q.get_text() or self.cat is not None else
                                     {"links": "No links yet.\nCopy one and press Ctrl+V, or import your bookmarks (Add).", "videos": "No videos yet.\nCopy a YouTube link and press Ctrl+V.",
                                      "later": "Nothing kept for later.\nOn any link, the button “later” or the key L puts it here."}[self.section])
            return self.pick(None)
        ids = [r["id"] for r in rows]
        if len(several) > 1 and len(left := [i for i, x in enumerate(ids) if x in several]) > 1:
            self.filling = True
            self.sel.unselect_all()
            for i in left:
                self.sel.select_item(i, False)
            self.filling = False
            return self.on_pick()
        searching = top and self.q.get_text() and self.q.get_focus_child()
        i = ids.index(keep) if keep in ids and not searching else 0
        if keep not in ids and not top and self.editing():  # never swap the link under a field you are writing in
            return
        self.select(i, scroll=top or ids != [r["id"] for r in old])

    def select(self, i, scroll=True):
        if not 0 <= i < len(self.rows):
            return
        self.filling = True
        self.sel.select_item(i, True)
        self.filling = False
        self.detail.set_visible_child_name("one")
        if scroll:
            view = self.gv if self.section == "videos" else self.lv
            GLib.idle_add(lambda: (view.get_model() and i < len(self.rows) and view.scroll_to(i, Gtk.ListScrollFlags.FOCUS if view.get_focus_child() else Gtk.ListScrollFlags.NONE, None), False)[1])
        if not self.cur or self.shown != self.rows[i]["id"]:  # cur may be chosen before its fields are on the right
            self.pick(self.rows[i]["id"])
        elif not self.editing() and any(self.cur.get(k) != v for k, v in self.rows[i].items() if k != "hit"):  # nothing new: do not build it again
            self.pick(self.cur["id"])

    def chosen(self):
        """The ids that are selected in the list."""
        b = self.sel.get_selection()
        return [self.rows[b.get_nth(n)]["id"] for n in range(b.get_size()) if b.get_nth(n) < len(self.rows)]

    def index(self):
        """Where the link on the right is in the list, or -1."""
        return next((i for i, r in enumerate(self.rows) if self.cur and r["id"] == self.cur["id"]), -1)

    def on_pick(self, *_):
        ids = [] if self.filling else self.chosen()
        if len(ids) == 1:
            self.detail.set_visible_child_name("one")
            if not self.cur or self.cur["id"] != ids[0]:
                self.moved = True
                self.pick(ids[0])
        elif ids:
            self.flush()
            self.moved = True
            self.show_many(ids)

    def move(self, d):
        self.moved = True
        self.select(max(0, min(len(self.rows) - 1, self.index() + d)))

    def columns(self):
        """How many videos are side by side, so that ↑ ↓ go a row: as many cards as stand at the height of the first (the grid's own count
        is not known, and a card is wider than its minimum)."""
        if self.section != "videos":
            return 1
        ys, c = [], self.gv.get_first_child()
        while c is not None:
            if c.get_height() > 0:
                ys.append(c.get_allocation().y)
            c = c.get_next_sibling()
        n = ys.count(ys[0]) if ys else 1
        return max(1, n)

    def show_link(self, i):
        """From anywhere: the link in its list."""
        r = self.store.get(i)
        if not r or r["deleted_at"]:
            return self.say("that link is in the trash")
        self.flush()
        self.filling = True
        self.q.set_text("")
        self.cat = None
        self.filling = False
        self.cur = r  # show_rows keeps it picked
        self.go("videos" if youtube_id(r["url"]) else "links")

    # ----------------------------------------------------------- categories --
    def fill_cats(self):
        self.cat_pick.show_cat(self.cat or "")
        rows = [("Everything", None, None), *((c, c, n) for c, n in self.store.categories(self.section))]
        n = len(self.store.search({"text": "", "section": self.section, "category": ""}))
        if n:
            rows.append(("no category", "", n))
        if rows == getattr(self, "cat_rows", None) and self.cat_list.get_selected_row() and self.cat_list.get_selected_row().cat == self.cat:
            return
        self.cat_rows = rows
        self.filling = True
        self.cat_list.remove_all()
        for text, cat, n in rows:
            row = Gtk.ListBoxRow()
            row.cat = cat
            b = hbox(6)
            b.append(label(text, *(["dim"] if cat == "" else []), hexpand=True))
            b.get_first_child().set_ellipsize(3)
            b.append(label("" if n is None else str(n), "meta"))
            row.set_child(b)
            if cat is not None:
                drop = Gtk.DropTarget.new(str, Gdk.DragAction.COPY)
                drop.connect("drop", lambda _d, v, _x, _y, cat=cat: self.drop_on_cat(v, cat))
                row.add_controller(drop)
            self.cat_list.append(row)
            if cat == self.cat:
                self.cat_list.select_row(row)
        if not self.cat_list.get_selected_row():
            self.cat = None
            self.cat_list.select_row(self.cat_list.get_row_at_index(0))
        self.filling = False

    def narrow(self, yes):
        """Beside another window there is no room for the column of categories: a button next to the search has them."""
        if self.cat_side.get_visible() == yes:
            self.cat_side.set_visible(not yes)
            self.cat_pick.set_visible(yes)
            self.detail.set_size_request(320 if yes else 370, -1)  # the list needs the room: with the sidebar folded it is 400 px at 900

    def filter_cat(self, c):
        self.flush()
        self.cat = c or None
        self.fill_cats()
        self.search(True)

    def on_cat(self, _lb, row):
        if row and not self.filling and row.cat != self.cat:
            self.flush()
            self.cat = row.cat
            self.cat_pick.show_cat(self.cat or "")
            self.search(True)

    def drop_on_cat(self, v, cat):
        if not v.startswith("bk:"):
            return self.add_text(v, {"category": cat})
        self.edit_many([int(x) for x in v[3:].split(",")], f"filed under {cat}" if cat else "no category any more", category=cat)
        return True

    # ---------------------------------------------------------- the link --
    def build_detail(self):
        d = self.d = padded(vbox(9), 14)
        self.d_shot, self.d_pic = shot()
        self.d_shot.set_size_request(-1, 185)
        d.append(self.d_shot)
        head = hbox(10)
        self.d_icon = SiteIcon(28)
        self.d_icon.set_valign(Gtk.Align.START)
        head.append(self.d_icon)
        hv = vbox(2, hexpand=True)
        self.d_name = label("", "name", wrap=True)
        self.d_name.set_wrap_mode(2)
        self.d_url = label("", "meta")
        self.d_url.set_ellipsize(2)
        hv.append(self.d_name)
        hv.append(self.d_url)
        head.append(hv)
        d.append(head)

        acts = hbox(6)
        acts.append(button("open", lambda: self.open_link(self.cur), "in the browser (Enter)", "go"))
        self.d_star = button("★", self.toggle_star, "a favourite (s)")
        self.d_later = button("later", self.toggle_later, "for the Read later page (l)")
        acts.append(self.d_star)
        acts.append(self.d_later)
        acts.append(button("copy", self.copy_url, "the address (Ctrl+C)"))
        acts.append(menu_button("⋯", "more", [
            ("read the page again", self.again, "its title, text and facts may have changed"),
            ("open the archived copy", lambda: self.browse_to("https://web.archive.org/web/" + self.cur["url"]), "the Wayback Machine's: for pages that are gone"),
            ("read its archived copy", lambda: self.again("archive"), "for a page that is gone or turns robots away: the Wayback Machine's text, so that the search finds it"),
            ("share as QR code", lambda: subprocess.Popen(["qr", self.cur["url"]], start_new_session=True), "onto your phone"),
            ("move to the trash", self.trash_cur, "Delete; Ctrl+Z brings it back")]))
        d.append(acts)

        self.d_gone = vbox(4)
        self.d_gone.append(label("", "down", wrap=True))
        d.append(self.d_gone)

        form = vbox(6)
        form.add_css_class("panel2")
        row = hbox(6)
        self.d_cat = CategoryButton(lambda: self.store.categories(), lambda c: self.set_cat(c))
        self.d_cat.set_tooltip_text("the category (c); or drag the link onto one on the left")
        row.append(self.d_cat)
        self.d_hint = button("", lambda: self.set_cat(self.d_hint.cat), "what the links most like it are filed under", "chip hint")
        self.d_hint.set_valign(Gtk.Align.CENTER)
        row.append(self.d_hint)
        form.append(row)
        self.d_tags = Gtk.Entry(placeholder_text="tags, with commas between")
        self.d_title = Gtk.Entry(placeholder_text="title", tooltip_text="leave it empty and read the page again (⋯) to get the page's own")
        self.d_notes = text_view(height_request=70)
        self.d_notes.set_vexpand(False)
        self.d_notes.set_tooltip_text("your notes: found by the search too. Saved by itself")
        form.append(section("tags"))
        form.append(self.d_tags)
        self.d_chips = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=12, column_spacing=4, row_spacing=4)
        form.append(self.d_chips)  # the tags as buttons: a click lists the links with it
        form.append(section("notes"))
        form.append(self.d_notes)
        form.append(section("title"))
        form.append(self.d_title)
        for w in (self.d_tags, self.d_title, self.d_notes):
            fc = Gtk.EventControllerFocus()
            fc.connect("leave", lambda *_: self.flush())
            w.add_controller(fc)
        for w in (self.d_tags, self.d_title):
            w.connect("activate", lambda *_: (self.flush(), self.set_focus(None)))
        d.append(form)

        ah = hbox(6)
        ah.append(section("what it is"))
        ah.append(Gtk.Box(hexpand=True))
        self.d_sum = button("ask Claude", self.summarize, "reads the saved text and says in two sentences what it is and what it is good for", "chip")
        ah.append(self.d_sum)
        d.append(ah)
        self.d_summary = label("", wrap=True)
        self.d_desc = label("", wrap=True)
        self.d_desc.set_wrap_mode(2)
        self.d_desc.set_lines(9)
        self.d_desc.set_ellipsize(3)
        self.d_facts = label("", "meta", wrap=True)
        for w in (self.d_summary, self.d_desc, self.d_facts):
            w.set_selectable(True)
            w.set_focusable(False)
            d.append(w)
        self.d_text = label("", "meta", wrap=True)
        self.d_text.set_wrap_mode(2)
        self.d_text.set_selectable(True)
        self.d_text.set_focusable(False)
        self.d_exp = Gtk.Expander(label="the saved text", child=self.d_text)
        d.append(self.d_exp)

        mh = hbox(6)
        mh.append(section("more like this"))
        mh.append(Gtk.Box(hexpand=True))
        self.d_more = Gtk.Box()
        mh.append(self.d_more)
        d.append(mh)
        self.d_rel = vbox(2)
        d.append(self.d_rel)
        self.d_state = label("", "meta", wrap=True)
        d.append(self.d_state)

        self.one = scrolled(d)
        self.detail = Gtk.Stack(width_request=370)
        self.detail.add_css_class("detail")
        self.detail.add_named(self.one, "one")
        self.detail.add_named(self.build_many(), "many")
        return self.detail

    # -------------------------------------------------------- several at once --
    def build_many(self):
        """What can be done with all the selected links (Ctrl+click, Shift+click, Ctrl+A)."""
        v = padded(vbox(10), 14)
        self.m_name = label("", "name")
        v.append(self.m_name)
        self.m_list = label("", "meta", wrap=True)
        v.append(self.m_list)
        p = vbox(8)
        p.add_css_class("panel2")
        p.append(section("file them all under"))
        self.m_cat = CategoryButton(lambda: self.store.categories(), lambda c: self.edit_many(self.chosen(), f"filed under {c}" if c else "no category any more", category=c))
        p.append(self.m_cat)
        p.append(section("tags"))
        row = hbox(6)
        self.m_tags = Gtk.Entry(placeholder_text="tags, with commas between", hexpand=True)
        self.m_tags.connect("activate", lambda *_: self.tag_many(True))
        row.append(self.m_tags)
        row.append(button("add", lambda: self.tag_many(True), "to all of them (Enter)"))
        row.append(button("take off", lambda: self.tag_many(False), "from all that have them"))
        p.append(row)
        v.append(p)
        g = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=2, min_children_per_line=2, column_spacing=6, row_spacing=6, homogeneous=True)
        for text, cb, tip in (("★ favourites", lambda: self.flag_many("starred"), "s; again: no longer"), ("for later", lambda: self.flag_many("later"), "l; again: no longer"),
                              ("open", self.open_many, "each in a tab"), ("copy addresses", self.copy_url, "one a line (Ctrl+C)"),
                              ("read again", self.again, "their pages may have changed"), ("to the trash", self.trash_cur, "Delete; Ctrl+Z brings them back")):
            g.append(button(text, cb, tip))
        v.append(g)
        v.append(label("Ctrl+Z takes back a category, tags, a mark or the trash.", "dim"))
        return v

    def show_many(self, ids):
        rows = self.store.many(ids)
        self.detail.set_visible(True)
        self.detail.set_visible_child_name("many")
        self.m_name.set_text(f"{len(rows)} links")
        self.m_list.set_text("\n".join(name_of(r)[:60] for r in rows[:8]) + (f"\n… and {len(rows) - 8} more" if len(rows) > 8 else ""))
        cats = {r["category"] for r in rows}
        self.m_cat.none = "no category" if cats == {""} else "several"
        self.m_cat.show_cat(cats.pop() if len(cats) == 1 else "")

    def many(self):
        return self.detail.get_visible_child_name() == "many"

    def targets(self):
        """What a key or button means: the selected links, or the one on the right."""
        return self.chosen() if self.many() else [self.cur["id"]] if self.cur else []

    def remember(self, ids, *fields):
        """Before a change to these fields: Ctrl+Z brings them back as they are now."""
        self.undo.append(self.store.snapshot(ids, fields))
        del self.undo[:-50]

    def edit_many(self, ids, msg, **f):
        self.flush()
        self.remember(ids, *f)
        for i in ids:
            self.store.edit(i, **f)
        self.changed(msg + (f": {len(ids)} links" if len(ids) > 1 else ""))

    def tag_many(self, add):
        ids, tags = self.chosen(), tags_of(self.m_tags.get_text())
        if not tags:
            return
        self.remember(ids, "tags")
        for r in self.store.many(ids):
            have = tags_of(r["tags"])
            self.store.edit(r["id"], tags=",".join(have + tags if add else [t for t in have if t not in tags]))
        self.m_tags.set_text("")
        self.changed(f"{' '.join('#' + t for t in tags)} {'on' if add else 'off'} {len(ids)} links")

    def flag_many(self, what):
        rows = self.store.many(self.targets())
        on = int(not all(r[what] for r in rows))
        self.edit_many([r["id"] for r in rows], {"starred": ("no longer a favourite", "a favourite"), "later": ("no longer for later", "kept for later")}[what][on], **{what: on})

    def open_many(self):
        rows = self.store.many(self.chosen())
        if len(rows) > 15:
            return self.say(f"{len(rows)} tabs at once are too many: pick up to 15")
        for r in rows:
            self.store.open(r)
        self.changed(f"opened {len(rows)} links")

    def editing(self):
        f = self.get_focus()
        return f is not None and any(f is w or f.is_ancestor(w) for w in (self.d_tags, self.d_title, self.d_notes, self.m_tags))

    def flush(self):
        """Save what was written in the fields of the link."""
        if not self.cur or self.shown != self.cur["id"]:  # the fields are another link's: never write them into this one
            return
        new = {"title": " ".join(self.d_title.get_text().split()), "tags": self.d_tags.get_text(), "notes": tv_text(self.d_notes).strip()}
        if new == self.was:
            return
        now = {k: v for k, v in new.items() if v != self.was[k]}
        self.was = new
        self.remember([self.cur["id"]], *now)  # typed text can be taken back too
        self.store.edit(self.cur["id"], **now)
        self.say("saved")
        GLib.idle_add(lambda: (self.changed(), False)[1])

    was, shown = {}, None  # what the fields on the right held when they were filled, and whose they are

    def pick(self, i):
        """Show a link on the right."""
        other = self.shown != i
        if other:
            self.flush()
        r = self.cur = self.store.get(i) if i else None
        self.shown = i if r else None
        self.detail.set_visible(bool(r))
        if not r:
            return
        vid = youtube_id(r["url"])
        t = texture(fetch.thumb_path(DATA, vid)) if vid else None
        self.d_shot.set_visible(bool(t))
        self.d_pic.set_paintable(t)
        self.d_icon.set_visible(not vid)
        self.d_icon.show_for(r)
        self.d_name.set_text(name_of(r))
        self.d_url.set_text(r["url"].partition("://")[2])
        self.d_url.set_tooltip_text(r["url"])
        for b, on in ((self.d_star, r["starred"]), (self.d_later, r["later"])):
            (b.add_css_class if on else b.remove_css_class)("on")
        self.d_gone.set_visible(bool(r["dead"]))
        self.d_gone.get_first_child().set_text("This page is gone. ⋯ has its archived copy.")
        self.was = {"title": r["title"], "tags": ", ".join(r["tags"].split(",")) if r["tags"] else "", "notes": r["notes"]}
        self.d_title.set_text(self.was["title"])
        self.d_tags.set_text(self.was["tags"])
        self.d_chips.remove_all()
        for t in tags_of(r["tags"]):
            self.d_chips.append(button("#" + t, lambda t=t: self.open_search(f'tag:"{t.replace(chr(34), "")}"'), "the links with this tag", "chip"))
        self.d_notes.get_buffer().set_text(self.was["notes"])
        self.d_cat.show_cat(r["category"])
        rel, hint = self.store.related(i)
        self.d_hint.cat = hint
        self.d_hint.set_visible(bool(hint) and not r["category"])
        self.d_hint.set_label(f"{hint}?")

        self.d_summary.set_text(r["summary"])
        self.d_summary.set_visible(bool(r["summary"]))
        self.d_sum.set_visible(not r["summary"] and bool(r["body"] or r["description"]))
        if other:
            self.d_sum.set_label("ask Claude")
            self.d_sum.set_sensitive(True)
        self.d_desc.set_text(r["description"])
        self.d_desc.set_visible(bool(r["description"]) and not (vid and r["summary"]))
        f = []
        if vid and r["video_seconds"] > 0:
            f.append(f"{duration(r['video_seconds'])} long, published {r['video_published']}")
        if r["gh_stars"] >= 0:
            f.append(f"★ {r['gh_stars']:,}   {r['gh_language']}   last change {r['gh_pushed_at'][:10]}")
        if r["gh_topics"]:
            f.append("  ".join("#" + x for x in r["gh_topics"].split(",")))
        self.d_facts.set_text("\n".join(f))
        self.d_facts.set_visible(bool(f))
        self.d_exp.set_visible(bool(r["body"]))
        self.d_exp.set_label("what is said in it" if vid else "the saved text")
        self.d_text.set_text(r["body"][:6000] + ("…" if len(r["body"]) > 6000 else ""))
        if other:
            self.d_exp.set_expanded(False)
            self.one.get_vadjustment().set_value(0)

        clear(self.d_more)
        what = [("with Claude, on the web", lambda: self.discover_like(self.cur), "good pages like this one that you do not have yet")]
        if github_repo(r["url"]):
            what.insert(0, ("on GitHub", lambda: self.discover_repos(self.cur), "repositories on the same topics, by stars"))
        what.append(("on YouTube", lambda: self.browse_to("https://www.youtube.com/results?search_query=" + quote(name_of(self.cur))), "opens the browser") if vid else
                    ("alternatives, in the browser", lambda: self.browse_to("https://duckduckgo.com/?q=" + quote(name_of(self.cur) + " alternatives")), "searches the web for them"))
        mb = menu_button("find more", "what you have not saved yet", what)
        mb.add_css_class("chip")
        self.d_more.append(mb)
        clear(self.d_rel)
        for x in rel[:6]:
            self.d_rel.append(mini(x, self.show_link))
        if not rel:
            self.d_rel.append(label("not indexed yet", "dim"))
        why = {"failed": f"The page could not be read{' (HTTP %d)' % r['http_status'] if r['http_status'] else ''}, so only its title, tags and notes are found. "
                         "Many sites turn robots away: it may open fine in the browser.", "limited": "GitHub wants a pause (60 requests an hour; `gh auth login` lifts it): the facts come later.",
               "ok": "The text is from the Wayback Machine's copy." if r["archived"] else "", "archive": "its archived copy is wanted: one after the other, archive.org is slow"}.get(r["fetch_status"], "being read…")
        if vid and r["fetch_status"] == "ok" and not r["video_seconds"]:
            why = "Only the title and channel so far: ⋯, read the page again."
        n = r["opened"]
        self.d_state.set_text("\n".join(x for x in (why, f"saved {ago(r['added_at'])}" + (f" · opened {n}×, last {ago(r['opened_at'])}" if n else " · never opened")) if x))

    # -------------------------------------------------------------- actions --
    def open_link(self, r):
        if r:
            self.flush()
            self.store.open(r)
            self.say(f"opened {name_of(r)}")
            self.changed()

    def browse_to(self, url):
        subprocess.Popen(["xdg-open", url], start_new_session=True)

    def copy_url(self):
        if self.cur:
            self.get_clipboard().set("\n".join(r["url"] for r in self.store.many(self.targets())))
            self.say("copied")

    def toggle_star(self):
        if self.cur:
            self.flag_many("starred")

    def toggle_later(self):
        if self.cur:
            self.flag_many("later")

    def set_cat(self, c):
        if self.cur:
            self.edit_many([self.cur["id"]], f"filed under {c}" if c else "no category any more", category=c)

    def again(self, how="pending"):
        if self.cur:
            self.store.again(self.targets(), how)
            self.start_work()
            self.changed("reading again" if how == "pending" else "looking for an archived copy")

    def trash_cur(self):
        ids = self.targets()
        if not ids:
            return
        self.flush()
        at = next((n for n, r in enumerate(self.rows) if r["id"] in ids), 0)
        self.remember(ids, "deleted_at")
        self.store.trash(ids)
        rest = [r["id"] for r in self.rows if r["id"] not in ids]
        self.cur = self.store.get(rest[min(at, len(rest) - 1)]) if rest else None  # the next one, not the top of the list
        what = f"{len(ids)} links" if len(ids) > 1 else name_of(self.store.get(ids[0]))[:60]
        self.changed(f"in the trash: {what}   (Ctrl+Z brings {'them' if len(ids) > 1 else 'it'} back)")

    def undo_last(self):
        if not self.undo:
            return self.say("nothing to take back")
        self.flush()
        rows = self.undo.pop()
        self.store.put_back(rows)
        if self.on_browse() and len(rows) == 1:
            self.cur, self.shown = self.store.get(rows[0]["id"]), None  # picked again, where it was, with the fields as they are now
        self.changed(f"taken back: {len(rows)} links" if len(rows) > 1 else "taken back")

    def summarize(self):
        r = self.cur
        self.d_sum.set_label("Claude reads…")
        self.d_sum.set_sensitive(False)

        def done(text, err):
            if err:
                self.say(err)
            else:
                self.store.edit(r["id"], summary=text)
            if self.cur and self.cur["id"] == r["id"]:
                self.d_sum.set_label("ask Claude")
                self.d_sum.set_sensitive(True)
                if not self.editing():
                    self.pick(r["id"])

        in_thread(lambda: ai.summary(r), done)

    def browse_key(self, kv, ctrl, shift=False):
        """Keys of the list while you are not writing (the search box passes ↑ ↓ and Enter on)."""
        find = self.q.get_focus_child() is not None
        if ctrl and kv == Gdk.KEY_a and not (find and self.q.get_text()):
            self.sel.select_all()
            return True
        if shift and not find and kv in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Left, Gdk.KEY_Right):
            return False  # the list itself adds the next one to the selection
        step = {Gdk.KEY_Down: self.columns(), Gdk.KEY_Up: -self.columns()}
        if not find:
            step |= {Gdk.KEY_j: self.columns(), Gdk.KEY_k: -self.columns()}
            if self.section == "videos":
                step |= {Gdk.KEY_Right: 1, Gdk.KEY_Left: -1}
        if kv in step and not ctrl:
            self.move(step[kv])
            return True
        if kv in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and (find or not isinstance(self.get_focus(), (Gtk.Button, Gtk.ListBoxRow, Gtk.Expander))):
            self.open_many() if self.many() else self.open_link(self.cur)
            return True
        if find:
            return False
        if ctrl and kv == Gdk.KEY_c:
            f = self.get_focus()
            if isinstance(f, Gtk.Label) and f.get_selection_bounds():
                return False
            self.copy_url()
            return True
        act = {Gdk.KEY_slash: self.q.grab_focus, Gdk.KEY_s: self.toggle_star, Gdk.KEY_l: self.toggle_later, Gdk.KEY_c: (self.m_cat if self.many() else self.d_cat).popup,
               Gdk.KEY_Delete: self.trash_cur, Gdk.KEY_n: self.d_notes.grab_focus, Gdk.KEY_t: (self.m_tags if self.many() else self.d_tags).grab_focus}.get(kv)
        if act and not ctrl:
            act()
            return True
        return False
