"""Markdown as widgets: headings, lists with their boxes, tables, code, quotes, links. pandoc reads it (GitHub's kind), so what it means is what it
means there; without pandoc it is text with bold and italics."""

import json
import os
import re
import subprocess
from urllib.parse import unquote

from gi.repository import GLib, Gtk, Pango

from hubgtk import grounds, hbox, label, rounding, vbox
from learncharts import P, mix
from learnkit import rich

from formulas import markup  # learnkit has put config/learn on the path

BOX = {"☒": ("☑", "up"), "☐": ("☐", "dim"), "[~]": ("◐", "warn")}


def md_css(p, zoom=1.0):
    """The rules of what Doc makes."""
    _tile, line, side = grounds(p)
    r = rounding(p, 9)
    return f"""
    .md .h1 {{ font-size: {round(24 * zoom)}px; font-weight: 800; margin-top: 8px; }} .md .h2 {{ font-size: {round(19 * zoom)}px; font-weight: 800; margin-top: 14px; }}
    .md .h3 {{ font-size: {round(16 * zoom)}px; font-weight: 700; margin-top: 8px; color: {p['acc']}; }} .md .h4 {{ font-weight: 700; margin-top: 4px; }}
    .md label {{ line-height: 1.4; }} .md .code label, .mdtable label {{ line-height: 1.25; }}
    .md link, .md label link {{ color: {p['acc']}; }}
    .md .code {{ background: {p['bg']}; border: 1px solid {line}; border-radius: {r}; }} .md .code label {{ padding: 10px 12px; }}
    .md .quoted {{ border-left: 3px solid {p['acc']}; padding-left: 12px; }} .md separator {{ background: {line}; min-height: 1px; }}
    .mdtable {{ border: 1px solid {line}; }} .mdtable .th, .mdtable .td {{ padding: 6px 10px; border-right: 1px solid {line}; border-bottom: 1px solid {line}; }}
    .mdtable .th {{ background: {line}; }} .mdtable .th label {{ font-weight: 700; }} .mdtable .odd {{ background: {side}; }}
    """


def parse(text, pos=False):
    """pandoc's blocks, or None. pos: each block that has lines in the text says so (b["pos"] = first, the one after the last)."""
    front = re.match(r"\A---\n.*?\n(---|\.\.\.)\n", text, flags=re.S)
    if front:  # its lines stay, empty: the numbers of the rest are the file's
        text = "\n" * front[0].count("\n") + text[front.end():]
    try:
        p = subprocess.run(["pandoc", "-f", "gfm+sourcepos" if pos else "gfm", "-t", "json"], input=text, capture_output=True, text=True, timeout=20)
        if p.returncode:
            return None
        bs = json.loads(p.stdout)["blocks"]
        return unwrap(bs) if pos else bs
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


def lines(attr):
    """(first, the one after the last) of a data-pos such as "14:1-15:1;13:1-16:1", or None."""
    n = [int(x) for x in re.findall(r"(\d+):\d+", dict(attr[2]).get("data-pos", ""))]
    return (min(n), max(n)) if n else None


def unwrap(x):
    """What sourcepos put around everything taken off again, the lines kept in the block."""
    if isinstance(x, dict):
        c = x.get("c")
        got = {**x, "c": unwrap(c)} if "c" in x else x
        attr = c[0] if x.get("t") in ("CodeBlock", "Table") else c[1] if x.get("t") == "Header" else None
        return {**got, "pos": lines(attr)} if attr else got
    if not isinstance(x, list):
        return x
    out = []
    for i in x:
        if isinstance(i, dict) and i.get("t") in ("Div", "Span") and ["wrapper", "1"] in i["c"][0][2]:
            inner = unwrap(i["c"][1])
            if i["t"] == "Div":
                inner = [{**b, "pos": lines(i["c"][0])} for b in inner]
                # a task's box comes as a paragraph of its own
                if inner and out and out[-1].get("t") == "Plain" and inner[0]["t"] in ("Plain", "Para") and [y.get("c") for y in out[-1]["c"]] in (["☐"], ["☒"]):
                    inner[0]["c"] = [*out.pop()["c"], {"t": "Space"}, *inner[0]["c"]]
            out += inner
        else:
            out.append(unwrap(i))
    return out


def plain(xs):
    """Inlines without their looks."""
    out = []
    for x in xs:
        t, c = x["t"], x.get("c")
        out.append(c if t == "Str" else " " if t in ("Space", "SoftBreak", "LineBreak") else c[-1] if t in ("Code", "Math") else plain(c[1]) if t in ("Link", "Image", "Span", "Quoted", "Cite")
                   else plain(c) if isinstance(c, list) and t not in ("RawInline", "Note") else "")
    return "".join(out)


class Doc:
    """render(text): a widget. on_link(target) is called for a link; known(name): whether `name` in backticks is a file to open. heads: [(level, title, widget, id)];
    places: [(first line, the one after the last, widget)], when the text was parsed with pos."""

    def __init__(self, on_link, known=lambda _n: False, folder="", small=False):
        self.on_link, self.known, self.folder, self.small = on_link, known, folder, small
        self.heads, self.places, self.notes = [], [], []

    def render(self, text, got=None):
        box = vbox(8 if self.small else 12, css_classes=["md"])
        got = got or parse(text)
        if got is None:
            box.append(rich(text))
        else:
            self.blocks(box, got)
            if self.notes:
                box.append(Gtk.Separator())
            for n, bs in enumerate(self.notes, 1):  # grows if a note has a note
                self.blocks(box, [{**bs[0], "c": [{"t": "Str", "c": f"{n}."}, {"t": "Space"}, *bs[0]["c"]]}, *bs[1:]] if bs and bs[0]["t"] in ("Para", "Plain") else bs)
        return box

    # ------------------------------------------------------------- inlines --
    def inline(self, xs):
        esc, out = GLib.markup_escape_text, []
        for x in xs:
            t, c = x["t"], x.get("c")
            if t == "Str":
                out.append(esc(c))
            elif t in ("Space", "SoftBreak"):
                out.append(" ")
            elif t == "LineBreak":
                out.append("\n")
            elif t in ("Emph", "Strong", "Strikeout", "Superscript", "Subscript", "Underline"):
                tag = {"Emph": "i", "Strong": "b", "Strikeout": "s", "Superscript": "sup", "Subscript": "sub", "Underline": "u"}[t]
                out.append(f"<{tag}>{self.inline(c)}</{tag}>")
            elif t == "Code":
                s = f'<span font_family="{esc(P.get("mono", "monospace"))}" background="{mix(P["bg"], P["fg"], 0.16)}">{esc(c[1])}</span>'
                out.append(f'<a href="{esc(c[1])}">{s}</a>' if self.known(c[1]) else s)
            elif t == "Math":
                out.append(markup(f"${c[1]}$"))
            elif t == "Quoted":
                a, b = ("‘", "’") if c[0]["t"] == "SingleQuote" else ("“", "”")
                out.append(a + self.inline(c[1]) + b)
            elif t == "Link":
                out.append(f'<a href="{esc(c[2][0])}">{self.inline(c[1])}</a>')
            elif t == "Image":
                out.append(f'<a href="{esc(c[2][0])}">[picture: {self.inline(c[1]) or esc(c[2][0])}]</a>')
            elif t in ("Span", "Cite"):
                out.append(self.inline(c[1]))
            elif t == "Note":
                self.notes.append(c)
                out.append(f"<sup>{len(self.notes)}</sup>")
            elif t == "RawInline":
                out.append("\n" if re.fullmatch(r"<br\s*/?>", c[1].strip()) else "")
        return "".join(out)

    def words(self, xs, *classes, wrap=True, xalign=0.0):
        lb = label("", *classes, wrap=wrap, xalign=xalign)
        lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lb.set_natural_wrap_mode(Gtk.NaturalWrapMode.NONE)
        m = self.inline(xs)
        try:
            Pango.parse_markup(re.sub(r"</?a\b[^>]*>", "", m), -1, "\0")
            lb.set_markup(m)
        except GLib.Error:
            lb.set_text(plain(xs))
        lb.set_selectable(True)
        lb.set_focusable(False)
        lb.connect("activate-link", lambda _l, uri: (self.on_link(uri), True)[1])
        return lb

    # -------------------------------------------------------------- blocks --
    def blocks(self, box, bs):
        for b in bs:
            t, c = b["t"], b.get("c")
            before = box.get_last_child()
            if t in ("Para", "Plain"):
                pic = self.picture(c[0]) if len(c) == 1 and c[0]["t"] == "Image" else None
                box.append(pic or self.words(c))
            elif t == "Header":
                lb = self.words(c[2], f"h{min(c[0], 4)}")
                self.heads.append((c[0], plain(c[2]), lb, c[1][0]))
                box.append(lb)
                if c[0] < 3 and not self.small:
                    box.append(Gtk.Separator())
            elif t in ("BulletList", "OrderedList"):
                box.append(self.items(c if t == "BulletList" else c[1], None if t == "BulletList" else c[0][0]))
            elif t == "CodeBlock":
                lb = label(c[1], "mono")
                lb.set_selectable(True)
                lb.set_focusable(False)
                sc = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER, css_classes=["code"])
                sc.set_child(lb)
                box.append(sc)
            elif t == "BlockQuote":
                q = vbox(6, css_classes=["quoted"])
                self.blocks(q, c)
                box.append(q)
            elif t == "HorizontalRule":
                box.append(Gtk.Separator())
            elif t == "Table":
                box.append(self.table(c))
            elif t == "Div":
                self.blocks(box, c[1])
            elif t == "LineBlock":
                for ln in c:
                    box.append(self.words(ln))
            elif t == "DefinitionList":
                for term, defs in c:
                    box.append(self.words(term, "b"))
                    for d in defs:
                        self.blocks(box, d)
            made = before.get_next_sibling() if before else box.get_first_child()
            if made and b.get("pos"):
                self.places.append((*b["pos"], made))

    def items(self, rows, start):
        v = vbox(4)
        for n, bs in enumerate(rows):
            r, sign, cls = hbox(8), "•" if start is None else f"{start + n}.", "dim"
            first = bs[0] if bs and bs[0]["t"] in ("Para", "Plain") else None
            if first and first["c"] and first["c"][0]["t"] == "Str" and first["c"][0]["c"] in BOX:
                sign, cls = BOX[first["c"][0]["c"]]
                bs = [{**first, "c": first["c"][2:]}] + bs[1:]
            s = label(sign, cls, xalign=1.0 if start is not None else 0.0)
            s.set_valign(Gtk.Align.START)
            if start is not None:
                s.set_width_chars(len(str(start + len(rows) - 1)) + 1)
            r.append(s)
            inner = vbox(4, hexpand=True)
            self.blocks(inner, bs)
            r.append(inner)
            v.append(r)
        return v

    def table(self, c):
        """Columns as wide as they need up to a point; the long ones share what is left."""
        aligns = [a[0]["t"] for a in c[2]]
        head = [r[1] for r in c[3][1]]
        body = [r[1] for part in c[4] for r in (*part[2], *part[3])] + [r[1] for r in c[5][1]]
        every = [[plain(x for b in cell[4] if b["t"] in ("Para", "Plain") for x in b["c"]) for cell in r] for r in head + body]
        longest = [max([len(r[i]) for r in every if i < len(r)] or [1]) for i in range(len(aligns))]
        head = [r for r in head if any(cell[4] for cell in r)]
        g = Gtk.Grid(css_classes=["mdtable"], halign=Gtk.Align.FILL if max(longest or [0]) > 30 else Gtk.Align.START)
        for y, r in enumerate(head + body):
            for x, cell in enumerate(r):
                v = vbox(2, css_classes=["th" if y < len(head) else "td"] + (["odd"] if (y - len(head)) % 2 else []))
                self.blocks(v, cell[4])
                k = longest[x] if x < len(longest) else 10
                for lb in [w for w in self.under(v) if isinstance(w, Gtk.Label)]:
                    lb.set_width_chars(min(k, 14))
                    lb.set_max_width_chars(min(max(k, 4), 60))
                    if x < len(aligns) and aligns[x] in ("AlignRight", "AlignCenter"):
                        lb.set_xalign(1.0 if aligns[x] == "AlignRight" else 0.5)
                v.set_hexpand(k > 30)
                g.attach(v, x, y, 1, 1)
        sc = Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        sc.set_child(g)
        return sc

    def under(self, w):
        c = w.get_first_child()
        while c:
            yield c
            yield from self.under(c)
            c = c.get_next_sibling()

    def picture(self, x):
        path = os.path.join(self.folder, unquote(x["c"][2][0]))
        if "://" in x["c"][2][0] or not os.path.isfile(path):
            return None
        p = Gtk.Picture.new_for_filename(path)
        p.set_can_shrink(True)
        p.set_size_request(-1, 320)
        p.set_tooltip_text(plain(x["c"][1]) or None)
        return p
