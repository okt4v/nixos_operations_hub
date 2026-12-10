"""Which model answers an AI task of learn: a free one for easy text work, Claude for the rest.

Free means, in this order: the OmniRoute gateway on this machine (feature freeai: the free tiers you connected
there), then OpenCode's free models. Each answer is checked; none usable, and the caller asks Claude.
Only text goes to them, never files, and they get no tools: what they read, strangers may have written."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

GATEWAY = os.environ.get("LEARN_GATEWAY", "http://127.0.0.1:20128/v1")
HARD = "mathe physik chemie latein"  # a wrong card costs more here than Claude does (learn.conf: hard = ...)
LOG = os.path.expanduser("~/.cache/learn/ai.jsonl")


def wants_free(subject, hard=HARD):
    return subject not in re.split(r"[\s,]+", hard)


def note(who, ok, why=""):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": int(time.time()), "who": who, "ok": ok, "why": why[:200]}) + "\n")


def gateway(prompt, kind):
    """OmniRoute picks the provider and model itself: quality first for structured work, speed for a short answer."""
    import urllib.request  # here: it costs every start of learn 16 ms
    model = "auto/smart" if kind == "json" or len(prompt) > 2000 else "auto/fast"
    body = {"model": model, "stream": False, "messages": [{"role": "user", "content": prompt}]}
    head = {"Content-Type": "application/json"}
    if os.environ.get("LEARN_GATEWAY_KEY"):
        head["Authorization"] = "Bearer " + os.environ["LEARN_GATEWAY_KEY"]
    with urllib.request.urlopen(urllib.request.Request(GATEWAY + "/chat/completions", json.dumps(body).encode(), head), timeout=90) as r:
        res = json.load(r)
    return f"omniroute:{res.get('model') or model}", res["choices"][0]["message"]["content"]


def free_models():
    p = subprocess.run(["opencode", "models"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    found = [m for m in p.stdout.split() if m.startswith("opencode/") and (m.endswith("-free") or m == "opencode/big-pickle")]
    # the stronger families first; the list changes often, so nothing here has to exist
    rank = ("deepseek", "big-pickle", "mimo", "nemotron")
    return sorted(found, key=lambda m: next((i for i, r in enumerate(rank) if r in m), len(rank)))


def opencode(prompt, model):
    with tempfile.TemporaryDirectory() as d:  # an empty folder whose config denies every tool
        with open(os.path.join(d, "opencode.json"), "w") as f:
            json.dump({"permission": {"*": "deny"}}, f)
        p = subprocess.run(["opencode", "run", "--archived", "-m", model, prompt], cwd=d, env={**os.environ, "PWD": d},
                           capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise OSError(re.sub(r"\x1b\[[0-9;]*m", "", p.stderr or p.stdout).strip()[-200:])
    return p.stdout.strip()


def free(prompt, usable):
    """A usable free answer, or None. usable(text) says whether the caller can work with it."""
    kind = "json" if "JSON" in prompt else "text"
    try:
        who, out = gateway(prompt, kind)
        if out and usable(out):
            note(who, True)
            return out.strip()
        note(who, False, "unusable answer")
    except Exception as e:  # not running, no provider connected, a strange reply: the next one
        note("omniroute", False, str(e))
    if not shutil.which("opencode"):
        return None
    try:
        for m in free_models()[:2]:
            try:
                out = opencode(prompt, m)
                if out and usable(out):
                    note(m, True)
                    return out
                note(m, False, "unusable answer")
            except (OSError, subprocess.SubprocessError) as e:
                note(m, False, str(e))
    except (OSError, subprocess.SubprocessError) as e:
        note("opencode", False, str(e))
    return None


def recent(n=12):
    try:
        with open(LOG, encoding="utf-8") as f:
            return [json.loads(x) for x in f.readlines()[-n:]]
    except (OSError, ValueError):
        return []
