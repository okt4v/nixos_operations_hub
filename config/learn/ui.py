"""ui: what learn's terminal commands share: colours, the "Claude is …" line, keys, the editor, topic names."""

import os
import shutil
import subprocess
import sys
import tempfile
import termios
import time
import tty

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import learn as L  # noqa: E402

TTY = sys.stdout.isatty()
_claude = L.claude


def _claude_clear(*a, **k):  # the "Claude is …" line goes once the answer is there
    out = _claude(*a, **k)
    if TTY:
        print("\r\033[K", end="", flush=True)
    return out


L.claude = _claude_clear


def c(code, s):
    return f"\033[{code}m{s}\033[0m" if TTY else s


def dim(s):
    return c("2", s)


def bold(s):
    return c("1", s)


def acc(s):
    return c("1;33", s)


def ok(s):
    return c("32", s)


def bad(s):
    return c("31", s)


def busy(msg):
    if TTY:
        print(dim(msg), end="\r", flush=True)


def die(msg):
    print("learn: " + msg, file=sys.stderr)
    sys.exit(1)


def need_root():
    if not os.path.isdir(L.ROOT) or not L.subjects():
        made = L.init()
        if made:
            print(dim(f"made {L.ROOT}: " + ", ".join(made)), file=sys.stderr)  # stdout may be JSON


def known(s):
    """A subject as its folder is called, however it was typed (franzoesisch, Französisch)."""
    return s if s.startswith("@") else next((x for x in L.subjects(every=True) if L.plain(x) == L.plain(s)), s)  # @quant is a space


def where_arg(a, need_topic=True):
    if not a:
        die("which topic? <subject>/<topic>, e.g. mathe/integralrechnung (learn topics lists them)")
    s, _, t = a.partition("/")
    s = known(s)
    if s not in L.subjects(every=True):
        close = [x for x in L.subjects() if x.startswith(s[:3])]
        die(f"no subject '{s}'" + (f" (did you mean {close[0]}?)" if close else f" ({' '.join(L.subjects())})"))
    if need_topic and not t:
        die(f"which topic of {s}? learn topics {s}")
    if t:
        names = {r["slug"]: r for r in L.topic_table(s)}
        t = next((k for k in names if L.plain(k) == L.plain(t)), t)  # saeuren-und-basen is säuren-und-basen
        if L.slug(t) not in names:
            hits = [k for k in names if L.plain(t) in L.plain(k)]
            if len(hits) == 1:
                t = hits[0]
            elif hits:
                die(f"'{t}' fits several: {' '.join(hits)}")
            else:
                t = L.slug(t)  # a new topic: its file is made when something is written to it
        else:
            t = L.slug(t)
    return s, t


def key():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    if ch == "\x03":
        raise KeyboardInterrupt
    return ch


def editor(text="", suffix=".md"):
    with tempfile.NamedTemporaryFile("w+", suffix=suffix, delete=False, encoding="utf-8") as f:
        f.write(text)
        path = f.name
    t0 = time.time()
    subprocess.run([os.environ.get("EDITOR", "nvim"), path])
    with open(path, encoding="utf-8") as f:
        out = f.read()
    os.unlink(path)
    lines = [ln for ln in out.splitlines() if not ln.startswith("%%")]
    return "\n".join(lines).strip(), time.time() - t0


def wrap(s, width=None):
    width = width or min(100, shutil.get_terminal_size((100, 20)).columns - 2)
    out = []
    for para in s.split("\n"):
        while len(para) > width:
            cut = para.rfind(" ", 0, width)
            cut = cut if cut > 20 else width
            out.append(para[:cut])
            para = para[cut:].lstrip()
        out.append(para)
    return "\n".join(out)
