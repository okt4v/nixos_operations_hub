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


def statusline():
    """Claude Code's status line: keeps the limits it is told for the widget, and shows them."""
    try:
        x = json.load(sys.stdin)
    except ValueError:
        return
    if x.get("rate_limits"):
        os.makedirs(os.path.dirname(KEPT), exist_ok=True)
        with open(KEPT + ".new", "w") as f:
            json.dump(x["rate_limits"], f)
        os.replace(KEPT + ".new", KEPT)
    said = [(x.get("model") or {}).get("display_name") or ""]
    said += [f"{name} {pct:.0f}%" for name, pct, _ in claude_limits()]
    print("  ·  ".join(s for s in said if s))


def main(args):
    if args[:1] == ["statusline"]:
        return statusline()
    if args[:1] == ["widget"]:
        return print(json.dumps(widget((args[1] if len(args) > 1 else "claude free").split()), ensure_ascii=False))
    for r in widget(["claude", "free", "models"])["rows"]:
        print("  ".join(f"{c['t']:<22}" if i == 0 else f"{c['t']:>9}" for i, c in enumerate(r["c"])).rstrip())


if __name__ == "__main__":
    main(sys.argv[1:])
