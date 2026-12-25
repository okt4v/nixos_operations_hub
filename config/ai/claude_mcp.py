"""MCP server (stdio) that lets the local model in `hub ai` hand work to Claude Code.

ask  Claude reads the project and answers.    do  Claude may also edit its files.
`--restricted` keeps Claude inside the current folder, without a shell. OpenCode asks
you before every call (bin/ai sets the rule). Standard library only.
"""

import json
import subprocess
import sys
import threading

READ = "Read,Glob,Grep"
TOOLS = {
    "ask": (
        "Ask Claude, a much stronger model, about this project: a hard bug, a plan, a review. It reads the files "
        "itself and changes nothing. It does not see this conversation: say everything it needs, with file names.",
        [READ],
    ),
    "do": (
        "Let Claude, a much stronger model, do a hard coding task: it edits the files of this project itself, but cannot "
        "run commands, so run the tests afterwards. It does not see this conversation: say everything it needs, with "
        "file names. Do easy tasks yourself.",
        [f"{READ},Edit,Write", "--permission-mode", "acceptEdits"],
    ),
}
TIMEOUT = 900  # seconds
running = {}  # request id: the claude process
lock = threading.Lock()


def send(rid, **body):
    with lock:
        print(json.dumps({"jsonrpc": "2.0", "id": rid, **body}), flush=True)


def call(rid, params):
    text, failed = "", True
    task = (params.get("arguments") or {}).get("task")
    if params.get("name") not in TOOLS or not isinstance(task, str) or not task.strip():
        text = "needs the tool ask or do, with a task"
    else:
        cmd = ["claude", "-p", "--restricted", "--strict-mcp-config", "--model", "sonnet"]
        cmd += ["--tools", *TOOLS[params["name"]][1]]
        try:
            pipe = subprocess.PIPE
            p = subprocess.Popen(cmd, stdin=pipe, stdout=pipe, stderr=pipe, text=True)
            running[rid] = p
            out, err = p.communicate(task, timeout=TIMEOUT)
            failed = p.returncode != 0
            text = out.strip() or err.strip() or "Claude gave no answer"
        except subprocess.TimeoutExpired:
            p.kill()
            text = f"Claude took longer than {TIMEOUT // 60} minutes and was stopped; files may be half changed"
        except OSError as e:
            text = f"claude does not start: {e}"
        finally:
            running.pop(rid, None)
    send(rid, result={"content": [{"type": "text", "text": text}], "isError": failed})


def main():
    for line in sys.stdin:
        msg = json.loads(line)
        rid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if method == "notifications/cancelled":
            p = running.get(params.get("requestId"))
            if p:
                p.terminate()
        elif rid is None:
            continue
        elif method == "initialize":
            info = {"name": "claude", "version": "1"}
            version = params.get("protocolVersion", "2025-06-18")
            send(rid, result={"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": info})
        elif method == "ping":
            send(rid, result={})
        elif method == "tools/list":
            schema = {"type": "object", "properties": {"task": {"type": "string"}}, "required": ["task"]}
            tools = [{"name": n, "description": d, "inputSchema": schema} for n, (d, _) in TOOLS.items()]
            send(rid, result={"tools": tools})
        elif method == "tools/call":
            threading.Thread(target=call, args=(rid, params)).start()
        else:
            send(rid, error={"code": -32601, "message": f"no method {method}"})
    for p in list(running.values()):  # OpenCode closed
        p.terminate()


if __name__ == "__main__":
    main()
