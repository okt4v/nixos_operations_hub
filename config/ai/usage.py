"""aiuse: how much of each AI was used, and the limits where something says what they are.

Claude: tokens from Claude Code's own session files, the 5-hour and weekly limits from what its status
line was last told (`aiuse statusline`). Free providers: OmniRoute's usage table, read inside its container
(only usage columns, never a key). Read only."""
import datetime as dt
import glob
import json
import os
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
LIMITS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "limits")
KEPT = os.path.join(os.environ.get("XDG_CACHE_HOME", HOME + "/.cache"), "hub", "claude-limits.json")

QUERY = """
const D=require("/app/node_modules/better-sqlite3");const d=new D("/app/data/storage.sqlite",{readonly:true});
const sum="count(*) n, sum(tokens_input+tokens_output) tok, sum(case when success then 0 else 1 end) failed";
console.log(JSON.stringify({
 providers: d.prepare("select provider, max(rate_limited_until) until from provider_connections where is_active=1 group by provider").all(),
 today: d.prepare(`select provider, model, ${sum} from usage_history where datetime(timestamp)>=datetime(?) group by 1,2`).all(SINCE),
 week: d.prepare(`select provider, model, ${sum} from usage_history where datetime(timestamp)>=datetime('now','-7 days') group by 1,2`).all(),
 quota: d.prepare("select provider, window_key, remaining_percentage remaining, max(created_at) at from quota_snapshots group by 1,2").all()}));
"""


def midnight():
    return dt.datetime.combine(dt.date.today(), dt.time()).astimezone()


def claude_tokens():
    """{model: [today, 7 days]}: input, output and cache writes (cache reads cost next to nothing)."""
    seen, out = set(), {}
    start, week = midnight().timestamp(), time.time() - 7 * 86400
    for f in glob.glob(HOME + "/.claude/projects/**/*.jsonl", recursive=True):
        try:
            if os.path.getmtime(f) < week:
                continue
            with open(f, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"usage"' not in line:
                        continue
                    try:
                        x = json.loads(line)
                        m, u = x["message"], x["message"]["usage"]
                        t = dt.datetime.fromisoformat(x["timestamp"].replace("Z", "+00:00")).timestamp()
                    except (ValueError, KeyError, TypeError):
                        continue
                    if t < week or m.get("id") in seen or not str(m.get("model")).startswith("claude"):
                        continue
                    seen.add(m.get("id"))
                    n = sum(u.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens"))
                    row = out.setdefault(m["model"], [0, 0])
                    row[0] += n if t >= start else 0
                    row[1] += n
        except OSError:
            continue
    return out


def claude_limits():
    """[(window, used %, resets at)] as last seen; a window that has reset since counts as 0."""
    try:
        with open(KEPT) as f:
            kept = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for key, name in (("five_hour", "5 h"), ("seven_day", "week")):
        w = kept.get(key) or {}
        if w.get("used_percentage") is not None:
            reset = w.get("resets_at") or 0
            out.append((name, 0 if reset and reset < time.time() else w["used_percentage"], reset))
    return out


def omniroute():
    """The container's numbers, or None when it does not run."""
    since = midnight().astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    try:
        # the unit first: asking a stopped docker anything would start it
        if subprocess.run(["systemctl", "is-active", "-q", "docker-omniroute"], timeout=5).returncode != 0:
            return None
        p = subprocess.run(["docker", "exec", "-i", "omniroute", "node"], input=QUERY.replace("SINCE", json.dumps(since)),
                           capture_output=True, text=True, timeout=30)
        return json.loads(p.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def learn_free_today():
    """(answered, failed) by free models for learn today, from its log (config/learn/router.py)."""
    start, ok, bad = midnight().timestamp(), 0, 0
    try:
        with open(os.path.join(os.environ.get("XDG_CACHE_HOME", HOME + "/.cache"), "learn", "ai.jsonl")) as f:
            for ln in f:
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                if e.get("t", 0) >= start:
                    ok, bad = (ok + 1, bad) if e.get("ok") else (ok, bad + 1)
    except OSError:
        pass
    return ok, bad


def limits():
    try:
        with open(LIMITS) as f:
            return {a: int(b) for a, b in (ln.split()[:2] for ln in f if ln.strip() and not ln.startswith("#"))}
    except (OSError, ValueError):
        return {}


def short(n):
    n = n or 0
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}k" if n >= 1000 else str(n)


def level(pct):
    return "down" if pct >= 90 else "warn" if pct >= 70 else "acc"


def until(ts):
    left = max(0, int(ts - time.time()))
    return f"{left // 86400} d" if left >= 86400 else f"{left // 3600} h {left % 3600 // 60:02d}" if left else ""


def providers(data):
    """[(name, requests today, failed today, tokens today, daily limit or None, note)] of every connected one."""
    lim, out = limits(), []
    for p in data["providers"]:
        name = p["provider"]
        rows = [r for r in data["today"] if r["provider"] == name]
        note = ""
        left = [q["remaining"] for q in data["quota"] if q["provider"] == name and q["remaining"] is not None]
        if left:
            note = f"{min(left):.0f}% left"
        try:
            if p["until"] and dt.datetime.fromisoformat(str(p["until"]).replace("Z", "+00:00")).timestamp() > time.time():
                note = "limited"
        except ValueError:
            pass
        out.append((name, sum(r["n"] for r in rows), sum(r["failed"] for r in rows), sum(r["tok"] or 0 for r in rows), lim.get(name), note))
    return sorted(out, key=lambda r: (-r[1], r[0]))


def widget(fields):
    rows = []
    if "claude" in fields:
        got = claude_limits()
        rows.append({"f": True, "c": [{"t": "Claude", "c": "b"}] + ([x for name, pct, reset in got for x in
                    ({"t": f"{name} {pct:.0f}%", "c": level(pct)}, {"t": until(reset), "c": "dim"})] or [{"t": "limits: open claude once", "c": "dim"}])})
        for m, (day, week) in sorted(claude_tokens().items(), key=lambda kv: -kv[1][1]):
            rows.append({"c": [{"t": m.removeprefix("claude-")[:20]}, {"t": short(day), "r": True}, {"t": short(week) + " /7d", "c": "dim", "r": True}]})
    if "free" in fields or "models" in fields:
        data = omniroute()
        if data is None:
            # it starts on demand (modules/free-ai.nix): idle is normal, and asking it would start it
            ok, bad = learn_free_today()
            text = f"free: {ok} answers today" + (f", {bad} failed" if bad else "") if ok or bad else "free: none today"
            rows.append({"f": True, "c": [{"t": text, "c": "dim"}, {"t": "OmniRoute idle", "c": "dim"}]})
        else:
            if "free" in fields:
                rows.append({"f": True, "c": [{"t": "Free, today", "c": "b"}]})
                for name, n, failed, tok, lim, note in providers(data):
                    rows.append({"c": [{"t": name[:20], "c": "" if n else "dim"},
                                       {"t": f"{n}/{lim}" if lim else str(n), "c": level(100 * n / lim) if lim else "", "r": True},
                                       {"t": short(tok), "c": "dim", "r": True},
                                       {"t": note or (f"{failed} failed" if failed else ""), "c": "warn"}]})
            if "models" in fields:
                rows.append({"f": True, "c": [{"t": "Free models, 7 days", "c": "b"}]})
                for r in sorted(data["week"], key=lambda r: -r["n"])[:8]:
                    rows.append({"c": [{"t": str(r["model"]).split("/")[-1][:26]}, {"t": str(r["n"]), "r": True}, {"t": short(r["tok"]), "c": "dim", "r": True}]})
    return {"rows": rows, "empty": "nothing used yet"}


def keep_limits(new):
    """Keeps the newest limits: every open session reports its own last answer, an idle one an old number."""
    try:
        with open(KEPT) as f:
            kept = json.load(f)
    except (OSError, ValueError):
        kept = {}
    for key, w in new.items():
        old = kept.get(key) or {}
        if not isinstance(w, dict) or w.get("used_percentage") is None:
            continue
        later = (w.get("resets_at") or 0) - (old.get("resets_at") or 0)
        # the same window (its end wobbles by seconds) only fills up; another one counts if it ends later
        if later > 600 or (later > -600 and w["used_percentage"] >= (old.get("used_percentage") or 0)):
            kept[key] = w
    os.makedirs(os.path.dirname(KEPT), exist_ok=True)
    tmp = f"{KEPT}.{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(kept, f)
    os.replace(tmp, KEPT)


def palette():
    """The desktop's colours by name (written by `theme`); empty: the line stays uncoloured."""
    try:
        with open(os.path.join(os.environ.get("XDG_CONFIG_HOME", HOME + "/.config"), "pal", "current", "bar.css")) as f:
            return {p[1]: p[2].strip("#;") for p in (ln.split() for ln in f) if len(p) == 3 and p[2].startswith("#")}
    except OSError:
        return {}


def git_state(where):
    """(branch, changed files) of a folder, or None outside a repository."""
    try:
        p = subprocess.run(["git", "-C", where, "--no-optional-locks", "status", "--porcelain", "-b", "-uno"],
                           capture_output=True, text=True, timeout=1)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0 or not p.stdout.startswith("## "):
        return None
    head, *files = p.stdout.splitlines()
    return head[3:].removeprefix("No commits yet on ").split("...")[0].replace("HEAD (no branch)", "detached"), len(files)


def left(until):
    """Time until then, short: 45m, 2h 10m, 3d 4h."""
    m = max(0, int(until - time.time()) // 60)
    return f"{m}m" if m < 60 else f"{m // 60}h {m % 60:02d}m" if m < 1440 else f"{m // 1440}d {m % 1440 // 60}h"


def statusline():
    """Claude Code's status line: folder and branch, model, how full the context is, the limits. Keeps the limits for
    the widget. Parts that do not fit the width are left out, the least important first."""
    try:
        x = json.load(sys.stdin)
    except ValueError:
        return
    if x.get("rate_limits"):
        try:
            keep_limits(x["rate_limits"])
        except OSError:
            pass
    pal = palette()

    def c(name, text):
        h = pal.get(name)
        return f"\033[38;2;{int(h[:2], 16)};{int(h[2:4], 16)};{int(h[4:6], 16)}m{text}\033[0m" if h else text

    def level(pct, warn, crit):
        return "crit" if pct >= crit else "warn" if pct >= warn else "ok"

    parts = []  # (keep: the lowest goes first, text without colours, text)

    def add(keep, *bits):
        parts.append((keep, "".join(t for _, t in bits), "".join(c(n, t) for n, t in bits)))

    where = (x.get("workspace") or {}).get("current_dir") or x.get("cwd") or ""
    if where:
        add(5, ("acc", "~" if where == HOME else os.path.basename(where) or where))
        git = git_state(where)
        if git:
            add(3, ("sub", git[0]), *([("warn", f" ±{git[1]}")] if git[1] else []))
    model = (x.get("model") or {}).get("display_name") or ""
    effort = (x.get("effort") or {}).get("level")
    if model:
        add(6, ("fg", model), *([("sub", f" {effort}")] if effort else []))
    ctx = x.get("context_window") or {}
    if ctx.get("used_percentage") is not None:
        pct, tok = ctx["used_percentage"], ctx.get("total_input_tokens") or 0
        on = min(8, max(0, round(pct * 8 / 100)))
        add(9, ("sub", "ctx "), (level(pct, 60, 80), "━" * on), ("surf3", "━" * (8 - on)), ("fg", f" {pct:.0f}%"),
            *([("sub", f" {tok / 1000:.0f}k")] if tok >= 1000 else []))
    # the cache ran out: the next message pays for the whole conversation again (/clear or /compact is cheaper)
    cache = x.get("prompt_cache") or {}
    cold = cache.get("recache_tokens_if_cold") or 0
    if cache.get("expires_at") and cache["expires_at"] < time.time() and cold >= 20000:
        add(4, ("warn", f"cache cold, {cold / 1000:.0f}k to reload"))
    for name, pct, reset in claude_limits():
        add(8 if name == "5 h" else 7, ("sub", f"{name} "), (level(pct, 70, 90), f"{pct:.0f}%"),
            *([("sub", f" {left(reset)}")] if reset > time.time() and (name == "5 h" or pct >= 70) else []))
    sep = "  ·  "
    try:
        width = int(os.environ.get("COLUMNS") or 0) - 4
    except ValueError:
        width = 0
    while width > 0 and len(parts) > 1 and sum(len(p[1]) for p in parts) + len(sep) * (len(parts) - 1) > width:
        parts.remove(min(parts, key=lambda p: p[0]))
    print(c("surf3", sep).join(p[2] for p in parts))


def main(args):
    if args[:1] == ["statusline"]:
        return statusline()
    if args[:1] == ["widget"]:
        return print(json.dumps(widget((args[1] if len(args) > 1 else "claude free").split()), ensure_ascii=False))
    for r in widget(["claude", "free", "models"])["rows"]:
        print("  ".join(f"{c['t']:<22}" if i == 0 else f"{c['t']:>9}" for i, c in enumerate(r["c"])).rstrip())


if __name__ == "__main__":
    main(sys.argv[1:])
