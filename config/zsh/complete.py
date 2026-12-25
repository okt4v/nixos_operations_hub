"""Tab completion for the hub's own commands (bin/), for config/zsh/complete.zsh.

    complete.py <command> [word...]   the words typed so far after the command

Prints what may come next, one `value:description` per line, read from what the
command itself says it takes: the usage lines of its header comment
(`#   look <name> on|off   set one`), and of `<command> help` when the header
points there (learn, bkmarker; cached until the program changes). Names come from
where they live: features, apps, look switches, palettes, widgets, modes,
templates, hosts, learn subjects, fonts, projects, the justfile's recipes (`hub`,
which then completes like the script a recipe runs). Other lines:
    @files[:<dir>]   complete file names (in <dir>)
    @msg:<text>      nothing to offer: what is expected here
Usage syntax: `a|b` choices, `[...]` optional, `<x>` a value, `"..."` text; a
spaced ` | ` starts another form that replaces the line from its last word on
(`lab up <name> | down <name>`). Standard library only; it runs on every Tab.
"""

import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BIN = REPO / "bin"
HOME = Path.home()
CACHE = Path(os.environ.get("XDG_CACHE_HOME", HOME / ".cache")) / "hub" / "complete"

FILES = {
    "file",
    "files",
    "image",
    "img",
    "photo",
    "photos",
    "folder",
    "pdf",
    "file.pdf",
    "path",
    "dir",
}
# bare words that name a value, not a subcommand, inside [a|b] (theme [name|apply|...])
BARE = {"name", "command", "words", "query"}
# a bracket holding just one of these is a value too: docs [page], focus [minutes]
ALONE = (
    BARE
    | FILES
    | {
        "page",
        "text",
        "minutes",
        "template",
        "host",
        "status",
        "section",
        "subject",
        "front",
        "n",
        "s",
        "days",
        "symbol",
        "book",
        "focus",
        "title",
        "url",
        "question",
        "answer",
        "kind",
        "min",
        "when",
        "file",
        "cmd",
        "args",
    }
)
PLACES = (
    "top-left top top-right left center right bottom-left bottom bottom-right".split()
)


# --- usage lines --------------------------------------------------------------


def header(script):
    """The comment block at the top of a script, without the `#`."""
    out = []
    try:
        with open(script, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i == 0 and line.startswith("#!"):
                    continue
                if not line.startswith("#"):
                    break
                out.append(line[1:].rstrip("\n"))
    except OSError:
        pass
    return out


def help_text(cmd, script):
    """`<cmd> help`, cached until the script or its program (config/<cmd>/) changes."""
    stamp = max(
        [
            os.path.getmtime(p)
            for p in [script, *glob.glob(str(REPO / "config" / cmd / "*.py"))]
        ]
    )
    cache = CACHE / f"{cmd}.help"
    try:
        if cache.stat().st_mtime >= stamp:
            return cache.read_text().splitlines()
    except OSError:
        pass
    try:
        text = subprocess.run(
            [str(script), "help"], capture_output=True, text=True, timeout=5
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        cache.write_text(text)
    except OSError:
        pass
    return text.splitlines()


def segments(cmd, lines):
    """(usage, description) for every `cmd ...` on the lines; a line may hold two."""
    split = re.compile(r"(?:\s{2,}|;\s+)(?=" + re.escape(cmd) + r"(?:\s|$))")
    for line in lines:
        for seg in split.split(line.strip()):
            if not (seg == cmd or seg.startswith(cmd + " ")):
                continue
            rest = seg[len(cmd) :]
            gap = re.search(r"\s{2,}", rest)
            cut = gap.start() if gap else len(rest)  # a remark in brackets is not usage
            rest = re.sub(r"\s\([^)]*\)", "", rest[:cut]) + rest[cut:]
            m = re.search(r"\s{2,}|\s—\s|\s—$|\s\(", rest)
            usage, desc = (rest[: m.start()], rest[m.end() :]) if m else (rest, "")
            yield usage.strip(), desc.strip(" —")


class Parser:
    """A usage string into elements: ('lit', word) ('ph', name) ('alt', [seq...]) ('opt', [seq...])."""

    def __init__(self, s):
        self.s, self.i = s, 0

    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else ""

    def top(self):
        forms, seq = [], []
        while True:
            while self.peek() == " ":
                self.i += 1
            c = self.peek()
            if c == "":
                return forms + [seq]
            if c == "|":  # spaced: another form
                self.i += 1
                forms.append(seq)
                seq = []
                continue
            if c in "])>":
                self.i += 1
                continue
            seq.append(self.tight())

    def tight(self):
        """a|b|<c> without spaces is one element."""
        alts = [[self.elem()]]
        while (
            self.peek() == "|"
            and self.i + 1 < len(self.s)
            and self.s[self.i + 1] != " "
        ):
            self.i += 1
            alts.append([self.elem()])
        return alts[0][0] if len(alts) == 1 else ("alt", alts)

    def loose(self, close):
        """inside brackets: alternatives are sequences."""
        seqs = [[]]
        while True:
            while self.peek() == " ":
                self.i += 1
            c = self.peek()
            if c in ("", close):
                self.i += 1
                return seqs
            if c == "|":
                self.i += 1
                seqs.append([])
                continue
            seqs[-1].append(self.elem())

    def elem(self):
        start, c = self.i, self.peek()
        if c == "[":
            self.i += 1
            seqs = self.loose("]")
            words = [s[0][1] for s in seqs if len(s) == 1 and s[0][0] == "lit"]
            if (
                len(seqs) == 1
                and len(seqs[0]) == 1
                and seqs[0][0][0] == "lit"
                and words[0] in ALONE
            ):
                e = ("opt", [[("ph", words[0])]])
            else:
                e = (
                    "opt",
                    [
                        [("ph", s[0][1])]
                        if len(s) == 1 and s[0][0] == "lit" and s[0][1] in BARE
                        else s
                        for s in seqs
                    ],
                )
        elif c == "<":
            end = self.s.find(">", self.i)
            end = len(self.s) if end < 0 else end
            name = self.s[self.i + 1 : end]
            self.i = end + 1
            alts = name.split("|")
            if len(alts) > 1 and not FILES & set(alts):
                e = ("alt", [[("lit", a)] for a in alts])
            else:
                e = ("ph", "file" if len(alts) > 1 else name)
        elif c == '"':
            end = self.s.find('"', self.i + 1)
            self.i = len(self.s) if end < 0 else end + 1
            e = ("ph", "text")
        else:
            m = re.match(r"[^\s|\[\]<>\"]+", self.s[self.i :])
            word = m.group(0) if m else self.s[self.i]
            self.i += len(word)
            e = ("lit", word)
        # glued to more (<subject>/<topic>, subject[/topic]): one value
        if self.peek() not in ("", " ", "|", "]", ">"):
            depth = 0
            while self.peek() and (depth or self.peek() not in " |]"):
                depth += {"[": 1, "]": -1}.get(self.peek(), 0)
                self.i += 1
            raw = self.s[start : self.i]
            e = (
                "ph",
                "subject/topic"
                if "subject" in raw and "/" in raw and "[/" not in raw
                else "subject"
                if "subject" in raw
                else re.sub(r"[<>\[\]]", "", raw),
            )
        if e[0] == "ph" and e[1].endswith("..."):
            e = ("ph", e[1][:-3] + "...")
        return e


def forms(usage):
    """Every way the usage can be read, as element lists."""
    parts = Parser(usage).top()
    out = [parts[0]]
    for alt in parts[1:]:  # replaces the first form from its last literal word on
        base = parts[0]
        last = max([i for i, e in enumerate(base) if e[0] == "lit"], default=0)
        out.append(base[:last] + alt)
    return out


def advance(seq, words):
    """What can still come after the words, as remaining element lists."""
    if not words:
        yield seq
        return
    if not seq:
        return
    e, rest = seq[0], seq[1:]
    if e[0] == "lit":
        if words[0] == e[1]:
            yield from advance(rest, words[1:])
    elif e[0] == "ph":
        if e[1].endswith("..."):
            yield from advance(seq, words[1:])
        else:
            yield from advance(rest, words[1:])
    elif e[0] == "opt":
        yield from advance(rest, words)
        for alt in e[1]:
            yield from advance(alt + rest, words)
    elif e[0] == "alt":
        for alt in e[1]:
            yield from advance(alt + rest, words)


def first(seq):
    """The elements (lit or ph) that can come first."""
    if not seq:
        return []
    e, rest = seq[0], seq[1:]
    if e[0] in ("lit", "ph"):
        return [e]
    out = first(rest) if e[0] == "opt" else []
    for alt in e[1]:
        out += first(alt + rest)
    return out


# --- values -------------------------------------------------------------------


def host():
    try:
        return Path("/etc/hostname").read_text().strip() or os.uname().nodename
    except OSError:
        return os.uname().nodename


def flags(file):
    """name = true; # what  (features.nix, apps.nix)"""
    out = []
    try:
        for line in (REPO / "hosts" / host() / file).read_text().splitlines():
            m = re.match(r"\s*([\w-]+)\s*=\s*(true|false);\s*#?\s*(.*)", line)
            if m:
                out.append(
                    (
                        m.group(1),
                        ("on  " if m.group(2) == "true" else "off ") + m.group(3),
                    )
                )
    except OSError:
        pass
    return out


def look_switches(lines):
    out, inside = [], False
    for line in lines:
        if line.strip() == "Switches:":
            inside = True
            continue
        m = re.match(r"\s{2,}(\w+)\s+(.*)", line) if inside else None
        if inside and m and not line.startswith("            "):
            out.append((m.group(1), m.group(2)))
        elif inside and not line.startswith("   "):
            inside = False
    return out


def widget_names():
    out = []
    try:
        for line in (REPO / "config/eww/widgets.conf").read_text().splitlines():
            line = line.strip()
            off = line.startswith("#!")
            name = line[2:].strip() if off else line
            if name and not name.startswith(("#", "@", "--")):
                out.append((name.split()[0], "off" if off else "on"))
    except OSError:
        pass
    return out


def first_comment(path):
    try:
        with open(path, encoding="utf-8") as f:
            line = f.readline()
        return re.sub(r"^#\s*\S+\s*—\s*", "", line.strip())
    except OSError:
        return ""


def listed(lines, name):
    """A header line `Roles: browser mail pdf.` or `Statuses: plan, wip.` for <role>, [status]."""
    for line in lines:
        m = re.match(r"\s*(\w+):\s*(.+)", line)
        if m and m.group(1).lower() in (name, name + "s", name + "es"):
            vals = re.split(r"[,\s]+", m.group(2).split(".")[0])
            return [(v, "") for v in vals if re.fullmatch(r"[\w-]+", v)]
    return []


def value(cmd, name, lines, words):
    """Values for a placeholder: a list of (value, description), or a directive string."""
    n = name.strip("<>[].").lower()
    if n in FILES or n.startswith("file"):
        return "@files"
    if n.startswith("subject"):
        subs = sorted(p.parent.name for p in (HOME / "doc/learn").glob("*/topics.md"))
        return [(s + ("/" if n == "subject/topic" else ""), "") for s in subs]
    if cmd in ("feature", "apps") and n == "name":
        return flags("features.nix" if cmd == "feature" else "apps.nix")
    if cmd == "ai" and n == "model":
        models = json.loads((REPO / "config/ai/models.json").read_text())
        return [(m, v["name"]) for m, v in models.items()]
    if cmd == "look" and n in ("name", "switch"):
        return look_switches(lines)
    if cmd == "theme" and n == "name":
        pals = [p.name for p in (REPO / "config/palette").iterdir()]
        pals += [p.name for p in (HOME / ".config/pal/palettes").glob("*")]
        return [(p, "") for p in sorted(set(pals))]
    if cmd == "theme" and n == "theme":
        own = [p.parent.name for p in (HOME / ".config/pal/themes").glob("*/theme")]
        return [(t, "") for t in sorted(set(own + [p.parent.name for p in (REPO / "config/themes").glob("*/theme")]))]
    if cmd == "theme" and n == "key":
        keys = ["palette", "wall", "ui", "mono", "desc", "widgets", "blur", "shadows", "dim", "anim", "speed", "corners", "term", "lock", "compact", "wsicons", "logo", "media"]
        return [(k, "") for k in keys]
    if cmd == "theme" and n == "image":
        return "@files:" + str(HOME / "med/img/wall")
    if cmd == "widgets" and n in ("name", "other"):
        return widget_names()
    if cmd == "widgets" and n == "place":
        return [(p, "") for p in PLACES]
    if cmd == "widgets" and n == "field" and len(words) >= 2:
        return widget_fields(words[1])
    if cmd == "mode" and n == "name":
        modes = [
            (p.stem, first_comment(p))
            for p in sorted((REPO / "config/mode").glob("*.sh"))
        ]
        return modes + [("-", "leave the current mode")]
    if cmd == "new" and n == "template":
        return [
            (p.name, "") for p in sorted((REPO / "templates").iterdir()) if p.is_dir()
        ]
    if n in ("host", "name") and cmd in ("vm", "test-tools"):
        return [(p.name, "") for p in sorted((REPO / "hosts").iterdir()) if p.is_dir()]
    if cmd == "pad" and n == "name":
        text = (BIN / "pad").read_text()
        return [(m, "") for m in re.findall(r"^\s+([a-z][\w-]*)\)", text, re.M)]
    if cmd == "docs" and n == "page":
        for line in lines:
            m = re.search(r"at a part: (.*)", line)
            if m:
                return [(p, "") for p in re.split(r",\s*", m.group(1).strip(". "))]
    if cmd == "font" and n == "family":
        try:
            out = subprocess.run(
                ["fc-list", ":", "family"], capture_output=True, text=True, timeout=3
            ).stdout
        except (OSError, subprocess.SubprocessError):
            return []
        return [
            (f.split(",")[0].replace(":", r"\:").replace(" ", r"\ "), "")
            for f in sorted(set(out.splitlines()))
            if f
        ]
    if cmd == "pj" and n == "query":
        return [
            (Path(p).name, Path(p).parent.name)
            for p in sorted(glob.glob(str(HOME / "dev/*/*/")))
        ]
    found = listed(lines, n)
    if found:
        return found
    return "@msg:" + name.strip("[]")


def widget_fields(widget):
    try:
        out = subprocess.run(
            [str(BIN / "widgets"), "fields", widget],
            capture_output=True,
            text=True,
            timeout=3,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [(w, "") for w in re.findall(r"^\s*[*+-]?\s*([a-z][\w-]*)", out, re.M)]


# --- commands -----------------------------------------------------------------


def complete(cmd, words):
    script = BIN / cmd
    if script.is_symlink():
        cmd, script = script.resolve().name, script.resolve()
    if cmd == "hub":
        return hub(words)
    if not script.is_file():
        return []
    lines = header(script)
    if any(re.search(rf"\b{re.escape(cmd)} help\b", line) for line in lines):
        lines = lines + help_text(cmd, script)
    out, seen = [], set()
    # the one-line summary (`cmd [a|b] — what it is`) last: the usage lines describe each word
    segs = list(segments(cmd, lines))
    segs.sort(
        key=lambda sd: (
            bool(lines and sd[0])
            and " — " in lines[0]
            and lines[0].strip().startswith(f"{cmd} {sd[0]}")
        )
    )
    for usage, desc in segs:
        for seq in forms(usage):
            for rest in advance(seq, words):
                for e in first(rest):
                    vals = (
                        [(e[1], desc)]
                        if e[0] == "lit"
                        else value(cmd, e[1], lines, words)
                    )
                    if isinstance(vals, str):
                        vals = [(vals, "")]
                    for v, d in vals:
                        if v not in seen:
                            seen.add(v)
                            out.append((v, d))
    return out


def recipes():
    """name, description and the script it runs, from the justfile."""
    out, comment = [], []
    lines = (REPO / "justfile").read_text().splitlines()
    for i, line in enumerate(lines):
        if line.startswith("# "):
            comment.append(line[2:])
            continue
        if line.startswith("["):
            if "private" in line:
                comment = ["\0"]
            continue
        m = re.match(r"([a-z][\w-]*)(\s[^:]*)?:(?!=)", line)
        if m and "\0" not in comment:
            runs = None
            for body in lines[i + 1 :]:
                if body and not body[0].isspace():
                    break
                s = re.search(r"bin/([\w-]+)\s+\{\{", body)
                if s:
                    runs = s.group(1)
                    break
            takes = bool(
                (m.group(2) or "").strip()
            )  # a recipe without parameters takes nothing after it
            out.append(
                (
                    m.group(1),
                    " ".join(comment),
                    (runs or (m.group(1) if (BIN / m.group(1)).is_file() else ""))
                    if takes
                    else "",
                )
            )
        comment = []
    return out


def hub(words):
    if not words:
        return [(n, d) for n, d, _ in recipes()]
    for name, _, runs in recipes():
        if name == words[0]:
            return complete(runs, words[1:]) if runs else []
    return []


def main():
    if len(sys.argv) < 2:
        print((__doc__ or "").strip(), file=sys.stderr)
        sys.exit(1)
    found = complete(sys.argv[1], sys.argv[2:])
    # the word being typed (HUB_CUR): when it is already a whole value, only that one, so Tab
    # finishes it and the next Tab shows what comes after it; else the values it begins
    cur = os.environ.get("HUB_CUR", "")
    if cur:
        exact = [(v, d) for v, d in found if v in (cur, cur + "/")]
        found = exact or [
            (v, d)
            for v, d in found
            if v.startswith("@") or v.lower().startswith(cur.lower())
        ]
    if any(
        not v.startswith("@") for v, _ in found
    ):  # a hint only where nothing can be offered
        found = [(v, d) for v, d in found if not v.startswith("@msg:")]
    for v, d in found:
        if v.startswith("@"):
            print(v)
        else:
            v = v.replace(":", r"\:") if "\\:" not in v else v
            print(f"{v}:{d}" if d else v)


if __name__ == "__main__":
    main()
