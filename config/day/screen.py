"""Screen time: what `day watch` sees every few seconds, added up per day.

  focus     the app in front of you (nobody there or locked: nothing)
  program   the same, but a terminal counts as the program in it (nvim, claude), through tmux
  site      the website in front of you (Zen, Firefox)
  open      how long a program ran at all: it had a window, or a terminal had it in the foreground
  playing   media that played, by app or website; background: of that, while you were not on it

~/.local/share/hub/screen/<day>.json holds seconds by name, the hours of the day, how often you changed
app and the longest stay. Names of apps, programs and domains only: never a title or an address. A website
comes from matching the window's title against the open tabs the browser saves (every 15 s); the titles are
compared in memory and dropped. Private windows are not saved by the browser, so they are "other pages".
"""

import datetime as dt
import glob
import json
import os
import re
import struct
import subprocess
from urllib.parse import urlsplit

import hours as H

KINDS = ("focus", "program", "site", "open", "playing", "background")
BROWSERS = tuple(os.path.expanduser(p) for p in ("~/.config/zen", "~/.zen", "~/.mozilla/firefox"))
VIDEO = r"mpv|vlc|totem|celluloid"
SHELLS = r"zsh|bash|sh|fish|tmux.*|kitty.*|sudo"
UNKNOWN = "other pages"


# ------------------------------------------------------------- the browser --
def lz4(src):
    """An LZ4 block (Mozilla's .jsonlz4 after its 12 bytes of header); the standard library has none."""
    out, i, n = bytearray(), 0, len(src)

    def more(x):
        nonlocal i
        if x == 15:
            while True:
                b = src[i]
                i += 1
                x += b
                if b != 255:
                    break
        return x

    while i < n:
        token = src[i]
        i += 1
        size = more(token >> 4)
        out += src[i:i + size]
        i += size
        if i >= n:
            break
        back = src[i] | src[i + 1] << 8
        i += 2
        size = more(token & 15) + 4
        start = len(out) - back
        if back == 0 or start < 0:
            raise ValueError("not LZ4")
        if back >= size:
            out += out[start:start + size]
        else:
            for k in range(size):
                out.append(out[start + k])
    return bytes(out)


def domain(url):
    try:
        p = urlsplit(url)
        host = p.hostname or ""
    except ValueError:  # http://[… : one odd tab must not hide all the others
        return UNKNOWN
    if p.scheme in ("http", "https"):
        return host.removeprefix("www.") or UNKNOWN
    return "local files" if p.scheme == "file" else "browser pages"


def tabs_of(session):
    """{title: domain} of every open tab."""
    out = {}
    for w in session.get("windows") or []:
        for t in w.get("tabs") or []:
            es = t.get("entries") or []
            if es:
                e = es[min(max(t.get("index", len(es)), 1), len(es)) - 1]
                if e.get("title"):
                    out[e["title"]] = domain(e.get("url", ""))
    return out


class Tabs:
    """The open tabs, read again when the browser has saved them anew."""

    def __init__(self):
        self.read = {}

    def all(self):
        out = {}
        for root in BROWSERS:
            for f in glob.glob(os.path.join(root, "*", "sessionstore-backups", "recovery.jsonlz4")):
                try:
                    m = os.path.getmtime(f)
                    if self.read.get(f, (0,))[0] != m:
                        with open(f, "rb") as fh:
                            raw = fh.read()
                        if raw[:8] != b"mozLz40\0" or len(raw) < 12 or struct.unpack("<I", raw[8:12])[0] > 200_000_000:
                            continue
                        self.read[f] = (m, tabs_of(json.loads(lz4(raw[12:]))))
                    out.update(self.read[f][1])
                except (OSError, ValueError, IndexError):
                    continue  # half written
        return out


def page(title, tabs):
    """The domain of a window or a player by its title, or UNKNOWN."""
    t = re.sub(r"\s+[—–-]\s+(Zen Browser|Zen|Mozilla Firefox|Firefox)( Private Browsing)?$", "", title).strip()
    if t in tabs:
        return tabs[t]
    # a player names the video, the tab adds the site ("<video> - YouTube")
    near = {d for k, d in tabs.items() if len(t) > 8 and k.startswith(t)}
    return near.pop() if len(near) == 1 else UNKNOWN


# ------------------------------------------------------------- terminals --
def stat(pid):
    """(ppid, process group, foreground group of its terminal) or None."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            p = f.read().rsplit(")", 1)[1].split()
        return int(p[1]), int(p[2]), int(p[5])
    except (OSError, IndexError, ValueError):
        return None


def name_of(pid):
    try:
        with open(f"/proc/{pid}/comm") as f:
            name = f.read().strip()
        if re.fullmatch(r"python[\d.]*|node|bash|sh", name):  # a script: its own name says more
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = f.read().decode(errors="replace").split("\0")[1:]
            script = next((a for a in args if a and not a.startswith("-")), "")
            if "/" in script:
                name = os.path.basename(script)
    except OSError:
        return ""
    return re.sub(r"^\.|-w(r(a(p(p(e(d)?)?)?)?)?)?$", "", name)


def in_front(shell):
    """The program a terminal's shell has in the foreground ("" at the prompt)."""
    s = stat(shell)
    if not s or s[2] <= 0 or s[2] == s[1]:
        name = name_of(shell)
        return "" if re.fullmatch(SHELLS, name) else name
    name = name_of(s[2])
    return "" if re.fullmatch(SHELLS, name) else name


def tmux_panes():
    """{client pid: shell pid of the pane it shows}."""
    try:
        r = subprocess.run(["tmux", "list-clients", "-F", "#{client_pid}\t#{pane_pid}"], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    return {int(a): int(b) for a, _, b in (ln.partition("\t") for ln in r.stdout.splitlines()) if a.isdigit() and b.isdigit()}


def program_in(window_pid):
    """What the focused terminal is running."""
    panes = tmux_panes()
    for p in H.children(window_pid):
        if p in panes:
            return in_front(panes[p]) or "shell"
    for p in H.children(window_pid):
        s = stat(p)
        if s and s[2] > 0:
            return in_front(p) or "shell"
    return "shell"


def terminal_programs():
    """Every program in the foreground of any terminal, also in tmux windows nobody looks at."""
    out = set()
    for d in glob.glob("/proc/[0-9]*"):
        pid = int(d[6:])
        s = stat(pid)
        if s and s[2] == pid and os.stat(d).st_uid == os.getuid():  # leads its terminal's foreground group
            name = name_of(pid)
            if name and not re.fullmatch(SHELLS, name):
                out.add(name)
    return out


# --------------------------------------------------------------- players --
def players():
    """[(player, title, url)] of what plays now."""
    try:
        r = subprocess.run(["playerctl", "-a", "metadata", "--format", "{{playerName}}\t{{status}}\t{{xesam:url}}\t{{title}}"],
                           capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return []
    rows = (ln.split("\t", 3) for ln in r.stdout.splitlines())
    return [(p[0].lower(), p[3], p[2]) for p in rows if len(p) == 4 and p[1] == "Playing"]


def source(player, title, url, tabs):
    """What a player counts as: the website for a browser, else its name."""
    if not re.search(H.WEB, player, re.I):
        return player
    if url.startswith("http"):
        return domain(url)
    d = page(title, tabs)
    return "browser" if d == UNKNOWN else d


# ---------------------------------------------------------------- counting --
def sample(focus, apps, here, playing, tabs):
    """One look: {focus, program, site, open: set, playing: set, background: set}. focus: {app, title, pid} or {}."""
    app = focus.get("app", "")
    web, term = bool(re.search(H.WEB, app, re.I)), bool(re.search(H.TERM, app, re.I))
    site = page(focus.get("title", ""), tabs) if web else ""
    mine = {source(p, t, u, tabs): p for p, t, u in playing}  # source: player

    def on(src, player):  # is what plays also what is in front?
        if re.search(H.WEB, player, re.I):
            return web and src in (site, "browser")
        return player in app.lower()

    # a video is watched without touching anything; music in an empty room is not
    watching = bool(app) and any(on(s, p) and (web or re.search(VIDEO, p)) for s, p in mine.items())
    there = bool(app) and (here or watching)
    return {
        "focus": app if there else "",
        "program": (program_in(focus["pid"]) if term else app) if there else "",
        "site": site if there else "",
        "open": set(apps) | terminal_programs(),
        "playing": set(mine),
        "background": {s for s, p in mine.items() if not (there and on(s, p))},
    }


def path(day):
    return os.path.join(H.DATA, "screen", f"{day}.json")


def load(day):
    try:
        with open(path(day)) as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    return {**{k: {} for k in KINDS}, "hours": {}, "switches": 0, "longest": [0, ""], **d}


class Day:
    """Today's counts, written once a minute."""

    def __init__(self):
        self.day, self.d, self.unsaved = None, None, 0.0
        self.last, self.stay = "", 0.0

    def add(self, seen, secs, now=None):
        now = now or dt.datetime.now()
        if H.day_of(now) != self.day:
            self.save()
            self.day = H.day_of(now)
            self.d, self.last, self.stay = load(self.day), "", 0.0
        d = self.d
        for kind in KINDS:
            names = seen[kind] if isinstance(seen[kind], set) else [seen[kind]] if seen[kind] else []
            for n in names:
                d[kind][n] = d[kind].get(n, 0) + secs
        app = seen["focus"]
        if app:
            h = str(now.hour)
            d["hours"][h] = d["hours"].get(h, 0) + secs
            if app != self.last:
                d["switches"] += bool(self.last)
                self.last, self.stay = app, 0.0
            self.stay += secs
            if self.stay > d["longest"][0]:
                d["longest"] = [self.stay, app]
        else:
            self.last, self.stay = "", 0.0
        self.unsaved += secs
        if self.unsaved >= 60:
            self.save()

    def save(self):
        if self.d is None:
            return
        p = path(self.day)
        os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
        with open(p + ".new", "w") as f:
            json.dump(self.d, f, ensure_ascii=False)
        os.replace(p + ".new", p)
        self.unsaved = 0.0


def summary(days, top=20):
    """{total, switches, longest: [s, app], hours: [24 numbers], <kind>: [[name, s], ...]} over these days."""
    sums = {k: {} for k in KINDS}
    hours, switches, longest = [0] * 24, 0, [0, ""]
    for day in days:
        d = load(day)
        for k in KINDS:
            for n, s in d[k].items():
                sums[k][n] = sums[k].get(n, 0) + s
        for h, s in d["hours"].items():
            hours[int(h) % 24] += round(s)
        switches += d["switches"]
        longest = max(longest, d["longest"], key=lambda x: x[0])
    return {"total": round(sum(sums["focus"].values())), "switches": switches, "longest": [round(longest[0]), longest[1]], "hours": hours,
            **{k: [[n, round(s)] for n, s in sorted(v.items(), key=lambda x: -x[1]) if s >= 30][:top] for k, v in sums.items()}}
