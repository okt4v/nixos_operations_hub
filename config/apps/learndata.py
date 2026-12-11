"""The data of the ABA to look at (a mixin of the learn window's Window, its methods start with tb_): every table in its folder (CSV, Excel, the CSVs in a
zip), searched and sorted, a row or a column in full, two columns against each other. Only to look: the files are never changed here. The
tables come from config/learn/tables.py, which the window uses itself, in threads."""

import os

from gi.repository import Gdk, GLib, Gtk

from hubgtk import button, clear, hbox, label, vbox
from learnbooks import fixed
from learncharts import bars, chart, columns, curve, points
from learnkit import edit_file, ell, pill, rich, scrolled, section, set_strings
from learnmatura import tabbar
from learnmd import Doc
from learnview import TableView, keep_side, side_open, work

import tables  # learnkit has put config/learn on the path


def big(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(n // 1000, 1)} KB"


def num(v):
    """A number for an axis or a tile."""
    a = abs(v)
    return f"{v / 1e9:.3g}bn" if a >= 1e9 else f"{v / 1e6:.3g}m" if a >= 1e6 else f"{v:,.0f}" if a >= 1e4 else tables.show(round(v, 4) if a >= 0.001 or not v else v)


class DataPage:
    tb = None  # the file that is open: a row of `files`
    tb_t = None  # its tables.Table
    tb_tab = "row"
    tb_row = tb_col = None
    tb_wait = None
    tb_seq = 0

    def tb_box(self):
        box = vbox(8, visible=False, vexpand=True)
        bar = hbox(6)
        self.tb_side = Gtk.ToggleButton(label="☰", active=True, tooltip_text="the files")
        self.tb_side.connect("toggled", lambda b: self.tb and not self.tb_folding and keep_side("data", b.get_active()))
        self.tb_folding = False
        bar.append(self.tb_side)
        self.tb_title = ell(label("", "b"), 46)
        bar.append(self.tb_title)
        self.tb_sheet = Gtk.DropDown.new_from_strings(["…"])
        self.tb_sheet.set_visible(False)
        self.tb_sheet.connect("notify::selected", lambda *_: self.tb_filling or self.tb_load())
        self.tb_filling = False
        bar.append(self.tb_sheet)
        self.tb_find = Gtk.SearchEntry(placeholder_text="search the rows", width_chars=24)
        self.tb_find.connect("search-changed", lambda *_: self.tb_filling or self.tb_ask())
        bar.append(self.tb_find)
        self.tb_verify = button("to verify", lambda: self.tb_find.set_text("" if self.tb_find.get_text() == "VERIFY" else "VERIFY"), "only rows that say VERIFY")
        self.tb_verify.set_visible(False)  # shown for a table that has rows to verify
        bar.append(self.tb_verify)
        self.tb_info = label("", "dim")
        bar.append(self.tb_info)
        more = Gtk.MenuButton(label="⋯", tooltip_text="header row, open, ask", visible=False)
        self.tb_only = [self.tb_find, more]  # what does something only with a table open
        self.tb_find.set_visible(False)
        pop, v = Gtk.Popover(), vbox(6)
        hr = hbox(6)
        hr.append(label("names of the columns are in row", "dim"))
        self.tb_head = Gtk.SpinButton.new_with_range(0, 400, 1)
        self.tb_head.connect("value-changed", lambda s: self.tb_filling or self.tb_load(int(s.get_value())))
        hr.append(self.tb_head)
        v.append(hr)
        v.append(button("open it in another program", lambda: (pop.popdown(), self.tb and self.ab_show(self.tb["path"]))))
        self.tb_askb = button("ask Claude about this file", lambda: (pop.popdown(), self.tb_claude()))
        v.append(self.tb_askb)
        pop.set_child(v)
        more.set_popover(pop)
        bar.append(more)
        self.tb_more = Gtk.ToggleButton(label="▤", active=True, tooltip_text="the row, the column, a chart")
        bar.append(self.tb_more)
        box.append(bar)

        row = Gtk.Box(spacing=10, vexpand=True)
        self.tb_list = vbox(4)
        left = fixed(scrolled(self.tb_list), 230)
        self.tb_side.bind_property("active", left, "visible", 0)
        row.append(left)
        self.tb_view = TableView()
        self.tb_view.on_cell = self.tb_cell
        self.tb_view.on_column = lambda c: (setattr(self, "tb_col", c), self.tb_tabs["col"].set_active(True) if self.tb_tab == "row" else self.tb_panel())
        self.tb_stack = Gtk.Stack(hexpand=True, vexpand=True)
        self.tb_stack.add_named(self.tb_view, "table")
        self.tb_say = label("Choose a file on the left. Click a column's name to sort, a cell for the whole row.", "dim", xalign=0.5, wrap=True)
        self.tb_stack.add_named(self.tb_say, "say")
        self.tb_stack.set_visible_child_name("say")
        row.append(self.tb_stack)
        right = vbox(8)
        tabs, self.tb_tabs = tabbar([("row", "Row"), ("col", "Column"), ("chart", "Chart"), ("about", "About")], self.tb_tab, lambda t: (setattr(self, "tb_tab", t), self.tb_panel()))
        tabs.set_visible(False)
        self.tb_only.append(tabs)
        right.append(tabs)
        self.tb_right = vbox(8)
        right.append(scrolled(self.tb_right))
        rw = fixed(right, 330)
        self.tb_more.bind_property("active", rw, "visible", 0)
        row.append(rw)
        box.append(row)
        return box

    def tb_fill(self):
        clear(self.tb_list)
        last = None
        for f in sorted((f for f in self.ab["files"] if f["kind"] == "table"), key=lambda f: (f["group"] != "data/hand_coded", f["group"], f["name"])):
            if f["group"] != last:
                last = f["group"]
                self.tb_list.append(section(os.path.basename(last) if last != "." else "folder"))
            b = Gtk.Button(css_classes=["bkbook"] + (["cur"] if self.tb and self.tb["id"] == f["id"] else []), tooltip_text=f["id"])
            v = vbox(1)
            v.append(ell(label(f["name"]), 27))
            h = hbox(6)
            h.append(label(big(f["size"]) + ("  ·  private" if f["private"] else ""), "dim"))
            if f["verify"]:
                h.append(pill(f"{f['verify']} to verify", "warn"))
            v.append(h)
            b.set_child(v)
            b.connect("clicked", lambda _b, f=f: self.tb_open(f))
            self.tb_list.append(b)
        if not last:
            self.tb_list.append(label("No tables (.csv, .tsv, .xlsx, .zip) in the folder yet.", "dim", wrap=True))

    # -------------------------------------------------------------- a table --
    def tb_open(self, f, sheet=None, find=""):
        if not self.tb:  # the first table: the page gets the room, unless you keep the list open
            self.tb_folding = True
            self.tb_side.set_active(side_open("data"))
            self.tb_folding = False
        self.tb = f
        self.tb_title.set_text(f["name"])
        self.tb_title.set_tooltip_text(f["id"])
        self.tb_askb.set_sensitive(not f["private"])
        self.tb_fill()
        self.tb_wait_for("opening…")

        def done(names, err):
            if self.tb is not f:
                return
            if err or not names:
                return self.tb_wait_for(err or "there is no table in it", True)
            self.tb_filling = True
            set_strings(self.tb_sheet, names)
            self.tb_sheet.set_selected(names.index(sheet) if sheet in names else max(range(len(names)), key=lambda k: self.tb_worth(names[k], k)))
            self.tb_sheet.set_visible(len(names) > 1)
            self.tb_find.set_text(find)
            self.tb_filling = False
            self.tb_load()

        work(lambda: tables.sheets(f["path"]), done)

    def tb_worth(self, name, k):
        """The sheet to show first: not the one that explains."""
        return (not any(w in name.lower() for w in ("readme", "read me", "definition", "comment", "metadata")), -k)

    def tb_wait_for(self, msg, bad=False):
        self.tb_t = None
        self.tb_say.set_text(msg)
        (self.tb_say.add_css_class if bad else self.tb_say.remove_css_class)("warn")
        self.tb_stack.set_visible_child_name("say")
        self.tb_info.set_text("")
        self.tb_verify.set_visible(False)

    def tb_load(self, head=None):
        f, sheet = self.tb, self.tb_sheet._items[self.tb_sheet.get_selected()]
        find = self.tb_find.get_text().strip()
        self.tb_seq += 1
        seq = self.tb_seq
        self.tb_wait_for("reading it…" + (" (a big one: the first time takes a few seconds)" if f["size"] > 2e6 else ""))

        def read():
            t = tables.Table(f["path"], sheet, head)
            t.find = find
            return t, t.count(), t.rows(0, 80), t.numeric()

        def done(got, err):
            if seq != self.tb_seq:
                return
            if err:
                return self.tb_wait_for(f"it cannot be read: {err}", True)
            self.tb_t, n, sample, numeric = got
            self.tb_numeric = numeric
            self.tb_row = self.tb_col = None
            self.tb_x = self.tb_y = None
            self.tb_filling = True
            self.tb_head.set_value(self.tb_t.head)
            self.tb_filling = False
            self.tb_stack.set_visible_child_name("table")
            for w in self.tb_only:
                w.set_visible(True)
            self.tb_view.open(self.tb_t, n, sample, numeric)
            self.tb_verify.set_visible(bool(f["verify"]))
            self.tb_count(n)
            self.tb_panel()

        work(read, done)

    def tb_count(self, n):
        t = self.tb_t
        self.tb_info.set_text((f"{n:,} of {t.total:,} rows" if n != t.total else f"{n:,} rows, {t.wide} columns") + ("  ·  1,5 read as 1.5" if t.decimal == "," else ""))
        self.tb_info.set_tooltip_text("The numbers in this file are written the German way (decimal comma), and read that way." if t.decimal == "," else None)

    def tb_ask(self):
        """Another search or filter, a moment after the last key."""
        if self.tb_wait:
            GLib.source_remove(self.tb_wait)

        def go():
            self.tb_wait = None
            t = self.tb_t
            if not t:
                return False
            t.find = self.tb_find.get_text().strip()
            self.tb_seq += 1
            seq = self.tb_seq
            work(t.count, lambda n, err: seq == self.tb_seq and (self.say(err) if err else (self.tb_view.fresh(n), self.tb_count(n), self.tb_panel())))
            return False

        self.tb_wait = GLib.timeout_add(250, go)

    def tb_cell(self, row, c):
        self.tb_row, self.tb_col = row, c
        if self.tb_tab not in ("row", "col"):
            self.tb_tabs["row"].set_active(True)
        else:
            self.tb_panel()

    # ------------------------------------------------------------- the panel --
    def tb_panel(self):
        clear(self.tb_right)
        t = self.tb_t
        if not t:
            return
        if t.only:
            row = vbox(4)
            for c, v in list(t.only.items()):
                row.append(button(f"× {t.names[c]}: {tables.show(v) or 'empty'}"[:46], lambda c=c: (t.only.pop(c, None), self.tb_ask()), "show the others again", "chip"))
            self.tb_right.append(row)
        {"row": self.tb_rowpanel, "col": self.tb_colpanel, "chart": self.tb_chart, "about": self.tb_about}[self.tb_tab](t)

    def tb_rowpanel(self, t):
        r = self.tb_row
        if not r:
            return self.tb_right.append(label("Click a cell: here is its whole row.", "dim"))
        years = t.years(r)
        if years:
            self.tb_right.append(self.panel("over the years", chart(290, 170, lambda cr, w, h, hits: curve(cr, w, h, hits, years, num))))
        top = hbox(6)
        top.append(label(f"line {r[0]}", "dim"))
        top.append(Gtk.Box(hexpand=True))
        if self.tb["id"].lower().endswith((".csv", ".tsv")):
            top.append(button("edit", lambda: edit_file(self.tb["path"], r[0]), "this line in the editor"))
        top.append(button("copy", lambda: self.rd_copy("\n".join(f"{n}: {tables.show(v)}" for n, v in zip(t.names, r[1:]) if v is not None)), "the whole row"))
        self.tb_right.append(top)
        skip = {str(y) for y, _v in years}
        for c, (name, v) in enumerate(zip(t.names, r[1:])):
            if v is None or name[:4] in skip:
                continue
            b = vbox(0)
            h = hbox(6)
            h.append(ell(label(name, "dim"), 30))
            h.append(button("only", lambda c=c, v=v: (t.only.__setitem__(c, v), self.tb_ask()), "only rows with this value", "chip"))
            b.append(h)
            s = v if isinstance(v, str) else repr(v) if isinstance(v, float) else str(v)
            lb = label(s[:3000], *(["b"] if c == self.tb_col else []), *(["warn"] if "VERIFY" in s else []), wrap=True)
            lb.set_wrap_mode(2)
            lb.set_selectable(True)
            lb.set_focusable(False)
            b.append(lb)
            self.tb_right.append(b)

    def tb_colpanel(self, t):
        c = self.tb_col
        if c is None:
            return self.tb_right.append(label("Click a column's name: what it holds.", "dim"))
        self.tb_right.append(label(t.names[c], "title", wrap=True))
        wait = label("counting…", "dim")
        self.tb_right.append(wait)

        def done(d, err):
            if self.tb_t is not t or self.tb_tab != "col" or self.tb_col != c or wait.get_parent() is None:
                return
            self.tb_right.remove(wait)
            if err:
                return self.tb_right.append(label(err, "warn", wrap=True))
            facts = [("filled", f"{d['n']:,}"), ("empty", f"{d['empty']:,}"), ("different values", f"{d['kinds']:,}")]
            if d["numbers"]:
                facts += [("smallest", num(d["min"])), ("biggest", num(d["max"])), ("mean", num(d["mean"])), ("median", num(d["median"]))]
                facts += [("not numbers", f"{d['n'] - d['numbers']:,}")] if d["n"] != d["numbers"] else []
            g = Gtk.Grid(column_spacing=14, row_spacing=2)
            for i, (a, b) in enumerate(facts):
                g.attach(label(a, "dim"), 0, i, 1, 1)
                g.attach(label(b, "b"), 1, i, 1, 1)
            self.tb_right.append(g)
            if len(d["bins"]) > 1:
                rows = [(num(a), [n], f"{num(a)} to {num(b)}: {n:,} rows") for a, b, n in d["bins"]]
                self.tb_right.append(self.panel("how they are spread", chart(290, 170, lambda cr, w, h, hits: columns(cr, w, h, hits, rows, ["acc"], lambda v: f"{v:g}"))))
            if d.get("days"):
                g.attach(label("first", "dim"), 0, len(facts), 1, 1)
                g.attach(label(str(d["days"][0]), "b"), 1, len(facts), 1, 1)
                g.attach(label("last", "dim"), 0, len(facts) + 1, 1, 1)
                g.attach(label(str(d["days"][1]), "b"), 1, len(facts) + 1, 1, 1)
            if d["top"] and d["top"][0][1] > 1 and d["kinds"] < 0.5 * d["n"]:  # only where values come again
                top = [(" ".join(tables.show(v).split()), n, f"{n:,}", f"{tables.show(v)}: {n:,} rows") for v, n in d["top"]]
                self.tb_right.append(self.panel("most often", chart(290, 24 * len(top), lambda cr, w, h, hits: bars(cr, w, h, hits, top))))

        work(lambda: t.column(c), done)

    def tb_chart(self, t):
        nums = self.tb_numeric
        if not nums:
            return self.tb_right.append(label("No column of this table is made of numbers.", "dim", wrap=True))
        if self.tb_y not in nums:
            self.tb_y = self.tb_col if self.tb_col in nums else nums[0]
        if self.tb_x is None:
            self.tb_x = next((c for c in nums if c != self.tb_y), next((c for c in range(t.wide) if c != self.tb_y), self.tb_y))
        for what, cols, now in (("up", nums, self.tb_y), ("along", list(range(t.wide)), self.tb_x)):
            h = hbox(6)
            lb = label(what, "dim")
            lb.set_width_chars(6)
            h.append(lb)
            dd = Gtk.DropDown.new_from_strings([t.names[c][:40] for c in cols])
            dd.set_enable_search(True)
            dd.set_expression(Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
            dd.set_hexpand(True)
            dd.set_selected(cols.index(now))
            dd.connect("notify::selected", lambda dd, _p, what=what, cols=cols: (setattr(self, "tb_y" if what == "up" else "tb_x", cols[dd.get_selected()]), GLib.idle_add(lambda: (self.tb_panel(), False)[1])))
            h.append(dd)
            self.tb_right.append(h)
        x, y = self.tb_x, self.tb_y
        box = vbox(6)
        self.tb_right.append(box)

        def done(got, err):
            if self.tb_t is not t or (x, y) != (self.tb_x, self.tb_y) or box.get_parent() is None:
                return
            if err or not got[1]:
                return box.append(label(err or "no row has both", "dim", wrap=True))
            kind, rows = got
            if kind == "groups":
                bar = [(" ".join(tables.show(v).split()), m, num(m), f"{tables.show(v)}: {num(m)}, the mean of {n:,} row{'s' if n != 1 else ''}") for v, m, n in rows]
                if min(m for _v, m, _n in rows) < 0:
                    box.append(label("Some means are below 0: their bars are empty, the numbers count.", "dim", wrap=True))
                return box.append(self.panel(f"mean of {t.names[y]}"[:44], chart(290, 24 * len(bar), lambda cr, w, h, hits: bars(cr, w, h, hits, bar))))
            f = tables.fit([(a, b) for a, b, _n in rows])
            name = self.tb_names(t, [n for _a, _b, n in rows[:1500]])
            pts = [(a, b, f"{name.get(n, f'line {n}')}\n{t.names[x]}: {num(a)}\n{t.names[y]}: {num(b)}") for a, b, n in rows]
            box.append(self.panel("", chart(290, 300, lambda cr, w, h, hits: points(cr, w, h, hits, pts, (t.names[x], t.names[y]), num, f))))
            if f:
                box.append(label(f"{len(rows):,} rows  ·  r = {f[2]:.2f}  ·  slope {num(f[0])}", "b", wrap=True))
                box.append(label("r says how closely the points lie along the line, not that one causes the other." + (" With so few rows one case can make it." if len(rows) < 30 else ""), "dim", wrap=True))
            return None

        work(lambda: ("points", t.pairs(x, y)) if x in nums else ("groups", t.groups(x, y)), done)

    def tb_names(self, t, lines):
        """What a row is called, for the tooltips: its first columns of words."""
        words = [c for c in range(min(t.wide, 8)) if c not in self.tb_numeric][:2]
        if not words or not lines:
            return {}
        got = t.ask(f"SELECT n, {', '.join(f'c{c}' for c in words)} FROM t WHERE n IN ({','.join(map(str, lines))})")
        return {r[0]: "  ·  ".join(tables.show(v)[:40] for v in r[1:] if v is not None) for r in got}

    def tb_about(self, t):
        text = self.ab["about"].get(os.path.basename(self.tb["id"]))
        self.tb_right.append(label(self.tb["id"], "dim", wrap=True))
        if text:
            self.tb_right.append(self.panel("from data/README.md", Doc(lambda to: self.rd_link(to, "data"), lambda n: bool(self.rd_file(n, "data")), small=True).render(text)))
        above = [x for x in t.above if x.strip()]
        if above:
            self.tb_right.append(self.panel("above the table", rich("\n".join(above)[:3000])))
        if not text and not above:
            self.tb_right.append(label("Nothing is written about it. A section in data/README.md whose heading has the file's name shows here.", "dim", wrap=True))

    def tb_claude(self):
        self.ab_tabs["claude"].set_active(True)
        self.ab_mode.set_selected(0)
        self.ab_entry.get_buffer().set_text(f"About {self.tb['id']}: ")
        self.ab_entry.grab_focus()

    def tb_key(self, kv, ctrl):
        if ctrl and kv == Gdk.KEY_f:
            self.tb_find.grab_focus()
            return True
        if self.get_focus() not in (None, self.tb_view.area):
            return False
        if ctrl and kv == Gdk.KEY_c and self.tb_row and self.tb_col is not None:
            self.rd_copy(tables.show(self.tb_row[self.tb_col + 1]))
            return True
        go = {Gdk.KEY_Down: (1, 0), Gdk.KEY_Up: (-1, 0), Gdk.KEY_Right: (0, 1), Gdk.KEY_Left: (0, -1), Gdk.KEY_Page_Down: (20, 0), Gdk.KEY_Page_Up: (-20, 0)}.get(kv)
        if go and self.tb_view.cell:
            self.tb_view.step(*go)
            return True
        return False
