"""The Links, Videos and Read later pages of the bkmarker window: one page, three views of the library. Categories on the left, the
list (or the grid of videos), and the link you picked on the right, where it is edited in place. A mixin of the window."""

import subprocess

from gi.repository import Gdk, Gio, GLib, Gtk

from bkmarkerkit import CategoryButton, Item, SiteIcon, ago, in_thread, link_factory, mini, name_of, shot, texture, video_factory
from bkmarker import ai, fetch
from bkmarker.store import DATA, SORTS, parse
from bkmarker.urls import duration, github_repo, quote, youtube_id
from hubgtk import button, clear, hbox, label, vbox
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
        top.append(self.sort)
        box.append(top)

        body = hbox(12, vexpand=True)
        cats = vbox(4)
        cats.add_css_class("cats")
        cats.set_size_request(190, -1)
        self.cat_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, tab_behavior=Gtk.ListTabBehavior.ITEM)
        self.cat_list.connect("row-selected", self.on_cat)
        cats.append(scrolled(self.cat_list))
        body.append(cats)

        self.model = Gio.ListStore(item_type=Item)
        self.sel = Gtk.SingleSelection(model=self.model, autoselect=False, can_unselect=True)
        self.sel.connect("notify::selected", self.on_pick)
        self.lv = Gtk.ListView(model=self.sel, factory=link_factory(), tab_behavior=Gtk.ListTabBehavior.ITEM)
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
        others = [(s, len(self.store.search(q | {"section": s}, vec, limit=500))) for s in SECTIONS[:2] if text and s != self.section and self.section != "later"]
        more = next(((s, n) for s, n in others if n), None)
        n = len(self.rows)
        self.found.set_label(f"{n} {'found' if text else 'links' if self.section != 'videos' else 'videos'}" + (f"   ·   {more[1]} in {more[0].capitalize()} too →" if more else ""))
        self.found.other = more and more[0]

    def got_vector(self, text, vec):
        self.vec_for, self.vec = text, vec
        if self.on_browse() and self.query()["text"] == text and vec:
            self.search(not self.moved)

    def other_section(self):
        if self.found.other:
            self.go(self.found.other)

    def show_rows(self, rows, top):
        keep = self.cur["id"] if self.cur else None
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
                                      "later": "Nothing to read later.\nPress l on a link to put it here."}[self.section])
            return self.pick(None)
        ids = [r["id"] for r in rows]
        searching = top and self.q.get_text() and self.q.get_focus_child()
        i = ids.index(keep) if keep in ids and not searching else 0
        if keep not in ids and not top and self.editing():  # never swap the link under a field you are writing in
            return
        self.select(i, scroll=top or ids != [r["id"] for r in old])

    def select(self, i, scroll=True):
        if not 0 <= i < len(self.rows):
            return
        self.sel.set_selected(i)
        if scroll:
            view = self.gv if self.section == "videos" else self.lv
            GLib.idle_add(lambda: (view.get_model() and i < len(self.rows) and view.scroll_to(i, Gtk.ListScrollFlags.NONE, None), False)[1])
        if not self.cur or self.cur["id"] != self.rows[i]["id"]:
            self.pick(self.rows[i]["id"])
        elif not self.editing():
            self.pick(self.cur["id"])

    def on_pick(self, *_):
        i = self.sel.get_selected()
        if not self.filling and i < len(self.rows) and (not self.cur or self.cur["id"] != self.rows[i]["id"]):
            self.moved = True
            self.pick(self.rows[i]["id"])

    def move(self, d):
        self.moved = True
        i = self.sel.get_selected()
        self.select(max(0, min(len(self.rows) - 1, (i if i < len(self.rows) else -1) + d)))

    def columns(self):
        """How many videos are side by side, so that ↑ ↓ go a row."""
        return max(1, min(5, self.gv.get_width() // 214)) if self.section == "videos" else 1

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

    def on_cat(self, _lb, row):
        if row and not self.filling and row.cat != self.cat:
            self.flush()
            self.cat = row.cat
            self.search(True)

    def drop_on_cat(self, v, cat):
        if not v.startswith("bk:"):
            return self.add_text(v, {"category": cat})
        self.store.edit(int(v[3:]), category=cat)
        self.changed(f"filed under {cat}" if cat else "no category any more")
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
        self.d_title = Gtk.Entry(placeholder_text="title")
        self.d_notes = text_view(height_request=70)
        self.d_notes.set_vexpand(False)
        self.d_notes.set_tooltip_text("your notes: found by the search too. Saved by itself")
        form.append(section("tags"))
        form.append(self.d_tags)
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

        self.detail = scrolled(d, width_request=370)
        self.detail.add_css_class("detail")
        return self.detail

    def editing(self):
        f = self.get_focus()
        return f is not None and any(f is w or f.is_ancestor(w) for w in (self.d_tags, self.d_title, self.d_notes))

    def flush(self):
        """Save what was written in the fields of the link."""
        if not self.cur:
            return
        new = {"title": " ".join(self.d_title.get_text().split()), "tags": self.d_tags.get_text(), "notes": tv_text(self.d_notes).strip()}
        if new == self.was:
            return
        now = {k: v for k, v in new.items() if v != self.was[k]}
        self.was = new
        self.store.edit(self.cur["id"], **now)
        self.say("saved")
        GLib.idle_add(lambda: (self.changed(), False)[1])

    was = {}

    def pick(self, i):
        """Show a link on the right."""
        other = not self.cur or self.cur["id"] != i
        if other:
            self.flush()
        r = self.cur = self.store.get(i) if i else None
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
            self.detail.get_vadjustment().set_value(0)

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
               "ok": ""}.get(r["fetch_status"], "being read…")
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
            self.get_clipboard().set(self.cur["url"])
            self.say("copied")

    def toggle_star(self):
        if self.cur:
            self.store.edit(self.cur["id"], starred=int(not self.cur["starred"]))
            self.changed()

    def toggle_later(self):
        if self.cur:
            self.store.edit(self.cur["id"], later=int(not self.cur["later"]))
            self.changed("no longer for later" if self.cur["later"] else "kept for later")

    def set_cat(self, c):
        if self.cur:
            self.flush()
            self.store.edit(self.cur["id"], category=c)
            self.changed(f"filed under {c}" if c else "no category any more")

    def again(self):
        if self.cur:
            self.store.again([self.cur["id"]])
            self.start_work()
            self.changed("reading it again")

    def trash_cur(self):
        if not self.cur:
            return
        self.flush()
        r, i = self.cur, self.sel.get_selected()
        self.store.trash([r["id"]])
        self.undo.append([r["id"]])
        rest = [x["id"] for x in self.rows if x["id"] != r["id"]]
        self.cur = self.store.get(rest[min(i, len(rest) - 1)]) if rest else None  # the next one, not the top of the list
        self.changed(f"in the trash: {name_of(r)[:60]}   (Ctrl+Z brings it back)")

    def undo_trash(self):
        if self.undo:
            ids = self.undo.pop()
            self.store.restore(ids)
            self.cur = self.store.get(ids[0])  # picked again, where it was
            self.changed("back again")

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

    def browse_key(self, kv, ctrl):
        """Keys of the list while you are not writing (the search box passes ↑ ↓ and Enter on)."""
        find = self.q.get_focus_child() is not None
        step = {Gdk.KEY_Down: self.columns(), Gdk.KEY_Up: -self.columns()}
        if not find:
            step |= {Gdk.KEY_j: self.columns(), Gdk.KEY_k: -self.columns()}
            if self.section == "videos":
                step |= {Gdk.KEY_Right: 1, Gdk.KEY_Left: -1}
        if kv in step and not ctrl:
            self.move(step[kv])
            return True
        if kv in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and (find or not isinstance(self.get_focus(), (Gtk.Button, Gtk.ListBoxRow, Gtk.Expander))):
            self.open_link(self.cur)
            return True
        if find:
            return False
        if ctrl and kv == Gdk.KEY_c:
            f = self.get_focus()
            if isinstance(f, Gtk.Label) and f.get_selection_bounds():
                return False
            self.copy_url()
            return True
        act = {Gdk.KEY_slash: self.q.grab_focus, Gdk.KEY_s: self.toggle_star, Gdk.KEY_l: self.toggle_later, Gdk.KEY_c: self.d_cat.popup,
               Gdk.KEY_Delete: self.trash_cur, Gdk.KEY_n: self.d_notes.grab_focus, Gdk.KEY_t: self.d_tags.grab_focus}.get(kv)
        if act and not ctrl:
            act()
            return True
        return False
