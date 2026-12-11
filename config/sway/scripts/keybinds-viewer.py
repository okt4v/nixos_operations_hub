#!/usr/bin/env python3
"""keybinds-viewer.py [--check] — the sway key bindings, read from keybindings.conf.

The description of a binding is the comment line directly above it (sway has no
trailing comments on bindsym lines: `kill # x` would run `kill # x`). A blank
line between comment and binding means "no description"; `--check` lists those
and exits 1 (run by `hub check`). Number rows and the hjkl/arrow pairs are
folded into one row each.
"""
import os
import re
import sys

SWAY_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
DIRS = ["left", "down", "up", "right"]
HJKL = dict(zip("hjkl", DIRS))
ARROWS = dict(zip(["Left", "Down", "Up", "Right"], DIRS))


def load_variables():
    variables = {}
    try:
        with open(os.path.join(SWAY_DIR, "variables.conf")) as f:
            for line in f:
                m = re.match(r'\s*set\s+(\$\w+)\s+(.+)', line)
                if m:
                    variables[m.group(1)] = m.group(2).strip()
    except FileNotFoundError:
        pass
    return variables


def resolve(text, variables):
    for k in sorted(variables, key=len, reverse=True):
        text = text.replace(k, variables[k])
    return text.replace('\\@', '@')


def humanize_key(key, variables):
    key = resolve(key, variables)
    for a, b in (('Mod4', 'Super'), ('Mod1', 'Alt'), ('XF86AudioMute', 'AudioMute'),
                 ('XF86AudioLowerVolume', 'VolumeDown'), ('XF86AudioRaiseVolume', 'VolumeUp'),
                 ('XF86AudioMicMute', 'MicMute'), ('XF86MonBrightnessDown', 'BrightnessDown'),
                 ('XF86MonBrightnessUp', 'BrightnessUp')):
        key = key.replace(a, b)
    return key


def parse(lines):
    """[(section, [{'key', 'desc', 'flags', 'line'}])]; desc is None without a comment above."""
    variables = load_variables()
    sections = []
    cur_name, cur = "General", []
    in_mode = False
    last_comment = None  # the comment line directly above, None after a blank or other line

    def flush():
        if cur:
            sections.append((cur_name, list(cur)))
        cur.clear()

    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if s == '#' and i + 2 < len(lines):
            m = re.match(r'^#\s+(.+):\s*$', lines[i + 1].strip())
            if m and lines[i + 2].strip() == '#':
                flush()
                cur_name, last_comment = m.group(1), None
                i += 3
                continue
        m = re.match(r'mode\s+"([^"]+)"\s*\{', s)
        if m:
            flush()
            cur_name, in_mode, last_comment = f"{m.group(1).capitalize()} mode", True, None
        elif s == '}' and in_mode:
            flush()
            cur_name, in_mode, last_comment = "Modes", False, None
        elif s.startswith('#'):
            last_comment = s.lstrip('#').strip() or None
        else:
            m = re.match(r'(bindsym|bindgesture)\s+(.*)', s)
            if m:
                rest, flags = m.group(2), []
                while rest.startswith('--'):
                    head, _, rest = rest.partition(' ')
                    flags.append(head[2:])
                    rest = rest.lstrip()
                key, _, action = rest.partition(' ')
                cur.append({'key': humanize_key(key, variables), 'flags': flags, 'line': i + 1,
                            'desc': last_comment, 'action': resolve(action.strip(), variables)})
            last_comment = None
        i += 1
    flush()
    return sections


def fold(binds):
    """One row for Super+1..0, Super+Shift+1..0, and for the hjkl and arrow pairs."""
    rows = []   # [key, desc, flags] in order of first appearance
    groups = {}  # (prefix, template) -> row index
    for b in binds:
        prefix, _, last = b['key'].rpartition('+')
        desc = b['desc'] or b['action']
        if last.isdigit() and b['desc']:
            tpl, member = re.sub(r'\d+$', '#', desc), last
        elif last in HJKL and b['desc'] and desc.endswith(HJKL[last]):
            tpl, member = desc[:-len(HJKL[last])] + '<dir>', last
        elif last in ARROWS and b['desc'] and desc.endswith(ARROWS[last]):
            tpl, member = desc[:-len(ARROWS[last])] + '<dir>', last
        else:
            rows.append([b['key'], desc, b['flags']])
            continue
        kind = 'n' if last.isdigit() else 'h' if last in HJKL else 'a'
        gk = (prefix, tpl, kind)
        if gk not in groups:
            groups[gk] = len(rows)
            rows.append([None, None, b['flags'], gk, []])
        rows[groups[gk]][4].append(member)
    out = []
    pending = {}  # (template) -> index into out, to put hjkl and arrows in one row
    for r in rows:
        if r[0] is not None:
            out.append(r)
            continue
        prefix, tpl, kind = r[3]
        pre = prefix + '+' if prefix else ''
        mem = r[4]
        if kind == 'n':
            key, desc = f"{pre}{mem[0]}..{mem[-1]}", tpl.replace('#', f"{mem[0]}-{'10' if mem[-1] == '0' else mem[-1]}")
        elif kind == 'h':
            key, desc = pre + '/'.join(mem), tpl.replace('<dir>', '/'.join(HJKL[m] for m in mem))
        else:
            key, desc = pre + 'arrows', tpl.replace('<dir>', '/'.join(ARROWS[m] for m in mem))
        if kind != 'n' and (prefix, tpl) in pending:
            j = pending[(prefix, tpl)]
            out[j][0] += ', ' + key
        else:
            pending[(prefix, tpl)] = len(out)
            out.append([key, desc, r[2]])
    return out


def same_desc(rows):
    """Keys that do the same (Return and Escape, h and Left in resize) share a row."""
    out, seen = [], {}
    for key, desc, flags in rows:
        if desc in seen and out[seen[desc]][2] == flags:
            out[seen[desc]][0] += ', ' + key
        else:
            seen[desc] = len(out)
            out.append([key, desc, flags])
    return out


def parse_keybindings(path=None):
    path = path or os.path.join(SWAY_DIR, "keybindings.conf")
    try:
        with open(path) as f:
            lines = f.read().split('\n')
    except FileNotFoundError:
        return []
    merged = {}  # a section name once: the keys that enter a mode sit after its closing brace
    for name, binds in parse(lines):
        merged.setdefault(name, []).extend(binds)
    return [(name, same_desc(fold(binds))) for name, binds in merged.items()]


def missing(path=None):
    path = path or os.path.join(SWAY_DIR, "keybindings.conf")
    with open(path) as f:
        lines = f.read().split('\n')
    return [(b['line'], b['key']) for _, binds in parse(lines) for b in binds if not b['desc']]


if __name__ == "__main__":
    if "--check" in sys.argv:
        bad = missing(sys.argv[sys.argv.index("--check") + 1] if len(sys.argv) > 2 else None)
        for line, key in bad:
            print(f"keybindings.conf:{line}: {key} has no description (a comment line directly above)")
        sys.exit(1 if bad else 0)
    BOLD, CYAN, GREEN, DIM, YELLOW, RESET = '\033[1m', '\033[36m', '\033[32m', '\033[2m', '\033[33m', '\033[0m'
    for sec_name, rows in parse_keybindings():
        print(f"\n{BOLD}{CYAN}── {sec_name.upper()} ──{RESET}")
        for key, desc, flags in rows:
            pad = ' ' * max(2, 32 - len(key))
            fl = '  '.join(f"{YELLOW}[{f}]{RESET}" for f in flags)
            print(f"  {GREEN}{key}{RESET}{pad}{DIM}{desc}{RESET}{'  ' + fl if fl else ''}")
