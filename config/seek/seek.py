"""seek: one list of everything with a name (documents and notes, projects, saved links, cards) in fuzzel.
Standard library only; learn and bkmarker are read through their own engines."""

import glob
import os
import subprocess
import sys

HUB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
HOME = os.path.expanduser("~")
sys.path[:0] = [os.path.join(HUB, "config", "learn"), os.path.join(HUB, "config")]
SKIP = {"node_modules", "__pycache__", "target", "venv"}
TEXT = (".md", ".txt", ".tex", ".typ", ".py", ".csv", ".json", ".toml", ".nix", ".sh")


def spawn(*cmd):
    subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def edit(path, line=0):
    spawn("kitty", "nvim", *([f"+{line}"] if line else []), "--", path)


def files():
    # learn's own folder is found as cards
    learn = os.path.realpath(os.environ.get("LEARN_DIR", f"{HOME}/doc/learn"))
    n = 0
    for here, dirs, names in os.walk(f"{HOME}/doc"):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP and os.path.realpath(os.path.join(here, d)) != learn)
        for name in sorted(names):
            if name.startswith("."):
                continue
            path = os.path.join(here, name)
            open_it = (lambda p=path: edit(p)) if name.lower().endswith(TEXT) else (lambda p=path: spawn("xdg-open", p))
            yield "file", os.path.relpath(path, f"{HOME}/doc"), open_it
            n += 1
            if n >= 20000:  # ponytail: a bigger folder needs an index, not a walk
                return


def projects():
    for path in sorted(glob.glob(f"{HOME}/dev/*/*/")):
        name = os.path.basename(path.rstrip("/"))
        yield "project", name, lambda n=name: spawn("kitty", "pj", "-j", n)


def links():
    from bkmarker import store as B
    s = B.Store()
    for r in s.rows("WHERE deleted_at=0 ORDER BY starred DESC, opened DESC, added_at DESC"):
        yield "link", f"{r['title'] or r['url']}  ·  {r['host']}", lambda r=r: s.open(r)


def cards():
    import learn as L
    for c in L.all_cards():
        yield "card", f"{c['subject']} · {c['front']}", lambda c=c: edit(c["file"], c["line"])


def entries():
    out = []
    for source in (projects, files, links, cards):
        try:
            out += list(source())
        except Exception as e:  # one source that cannot be read must not take the others with it
            print(f"seek: {source.__name__}: {e}", file=sys.stderr)
    return out


def main():
    found = entries()
    lines = "\n".join(f"{kind:<8} {' '.join(text.split())[:130]}" for kind, text, _ in found)
    lines = lines.encode("utf-8", "replace").decode()  # a file name need not be UTF-8
    if "--list" in sys.argv:
        return print(lines)
    p = subprocess.run(["fuzzel", "--dmenu", "--index", "--width", "100", "--prompt", "search> "], input=lines, capture_output=True, text=True)
    i = p.stdout.strip()
    if i.isdigit():
        found[int(i)][2]()


if __name__ == "__main__":
    main()
