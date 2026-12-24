"""What happens behind a saved link, in one process at a time (`bkmarker work`): reading pages, making their vectors, icons
and thumbnails; and `bkmarker check`, which looks for dead links. Whoever adds links starts it; it ends when nothing is left.

The vectors come from a small model (nomic-embed, 84 MB, downloaded once) run here by llama.cpp's server on a socket of
its own, so no text leaves the machine for that."""

import concurrent.futures as cf
import contextlib
import fcntl
import hashlib
import http.client
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import time

from bkmarker import fetch as F
from bkmarker.store import MODEL, UNINDEXED, VIDEO
from bkmarker.urls import is_local, youtube_id

MODEL_URL = f"https://huggingface.co/nomic-ai/nomic-embed-text-v1.5-GGUF/resolve/main/{MODEL}.gguf"
MODEL_SHA = "d4e388894e09cf3816e8b0896d81d265b55e7a9fff9ab03fe8bf4ef5e11295ac"
TOKENS = 256  # of a link's text that count: 512 finds no better and takes twice as long
CLI = os.path.join(os.path.dirname(os.path.realpath(__file__)), "cli.py")


def start(what="work"):
    """`bkmarker work` (or check) on its own; nothing happens if one runs."""
    subprocess.Popen([sys.executable, CLI, what], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


@contextlib.contextmanager
def lock(store, name):
    """Yields whether we are the only one."""
    with open(os.path.join(store.data, f".{name}.lock"), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True


def busy(store, name):
    with lock(store, name) as free:
        return not free


# ----------------------------------------------------------------- vectors --
class NoModel(Exception):
    pass


def model_path(store):
    return os.path.join(store.data, "models", MODEL + ".gguf")


def get_model(store):
    path = model_path(store)
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    store.set_meta("state", "downloading the search model (84 MB, once)")
    p = subprocess.run(["curl", "-sLf", "-C", "-", "--speed-limit", "1024", "--speed-time", "60", "-o", path + ".part", MODEL_URL], stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise NoModel("the search model could not be downloaded; words still find everything")
    with open(path + ".part", "rb") as f:
        good = hashlib.file_digest(f, "sha256").hexdigest() == MODEL_SHA
    if not good:
        os.remove(path + ".part")
        raise NoModel("the search model arrived damaged; it is fetched again next time")
    os.replace(path + ".part", path)


class _Socket(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=60)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class Embedder:
    """Text to vector, with a llama-server of its own that starts on the first use (0.3 s) and ends with the thread that
    started it: keep the thread."""

    def __init__(self, store_data):
        self.model = os.path.join(store_data, "models", MODEL + ".gguf")
        self.sock = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or store_data, f"bkmarker-{os.getpid()}.sock")
        self.proc = None

    def ask(self, path, data=None):
        c = _Socket(self.sock)
        try:
            c.request("POST" if data else "GET", path, json.dumps(data) if data else None, {"Content-Type": "application/json"})
            r = c.getresponse()
            body = r.read()
            return json.loads(body) if r.status == 200 else None
        finally:
            c.close()

    def up(self):
        if self.proc and self.proc.poll() is None:
            return
        if not os.path.exists(self.model):
            raise NoModel("no search model yet")
        if not shutil.which("llama-server"):
            raise NoModel("llama-server is missing (hub switch installs it); words still find everything")
        with contextlib.suppress(FileNotFoundError):
            os.remove(self.sock)
        self.proc = subprocess.Popen(
            ["setpriv", "--pdeathsig", "TERM", "llama-server", "-m", self.model, "--embedding", "--pooling", "mean", "--host", self.sock, "-c", "512", "-b", "512",
             "-ub", "512", "-np", "1", "-t", str(max(1, (os.cpu_count() or 2) // 2)), "-dev", "none"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(300):
            if self.proc.poll() is not None:
                break
            with contextlib.suppress(OSError, ValueError):
                if self.ask("/health"):
                    return
            time.sleep(0.05)
        self.down()
        raise NoModel("the search model does not start; words still find everything")

    def down(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait()
            self.proc = None
        with contextlib.suppress(FileNotFoundError):
            os.remove(self.sock)

    def vector(self, text, kind):
        """kind: search_document or search_query, the model wants to know. Length 1, so a product is the closeness. None: no luck."""
        self.up()
        try:
            toks = self.ask("/tokenize", {"content": f"{kind}: {text}", "add_special": True})
            r = toks and self.ask("/embedding", {"content": toks["tokens"][:TOKENS]})
        except (OSError, ValueError, http.client.HTTPException):
            return None
        v = r[0]["embedding"] if r else None
        v = v[0] if v and isinstance(v[0], list) else v
        n = math.sqrt(math.sumprod(v, v)) if v else 0
        return [x / n for x in v] if n else None

    def query(self, text):
        return self.vector(text, "search_query")

    def document(self, link):
        return self.vector(about(link), "search_document")


def about(link):
    """The text a link's vector is made of."""
    d = " ".join(w for w in link["description"].split() if not w.startswith("http"))[:800]  # a video's runs on into advertising
    body = link["body"]
    parts = [link["title"], d, link["gh_topics"], link["gh_language"], link["category"], link["tags"], link["notes"],
             link["url"].partition("://")[2] if len(body) < 200 else "",  # the address often names a page that says nothing
             body[:3000]]  # ponytail: one vector per link, from its beginning; the words of the rest are found by the word search
    return ". ".join(p for p in parts if p)


# -------------------------------------------------------------------- work --
def next_unindexed(store):
    i = store.one(f"SELECT id FROM links WHERE {UNINDEXED} ORDER BY id DESC LIMIT 1", MODEL)
    if i is None:
        return None
    store.db.execute("UPDATE links SET embed_model='now' WHERE id=?", (i,))  # an edit while we work sets it to '' again
    return store.get(i)


def pictures_wanted(store):
    """Functions that fetch the icons and thumbnails that are missing."""
    out = []
    for r in store.db.execute("SELECT MAX(url) url, host FROM links WHERE deleted_at=0 AND fetch_status<>'failed' GROUP BY host").fetchall():
        if r["host"] and not os.path.exists(F.icon_path(store.data, r["host"])):
            out.append(lambda r=dict(r): F.icon(store.data, r))
    for (u,) in store.db.execute(f"SELECT url FROM links WHERE deleted_at=0 AND {VIDEO}").fetchall():
        if not os.path.exists(F.thumb_path(store.data, youtube_id(u))):
            out.append(lambda u=u: F.thumb(store.data, youtube_id(u)))
    return out


def one_link(data, link, limited):
    """In a thread: read it, with its pictures."""
    d = F.fetch(link, limited)
    if youtube_id(link["url"]):
        F.thumb(data, youtube_id(link["url"]))
    if d["status"] != "failed" and link["host"]:
        F.icon(data, link, d.get("icon", ""))
    return d


def cycle(store):
    em, model_says, offline = Embedder(store.data), "", False
    store.set_meta("state", "")
    with cf.ThreadPoolExecutor(6) as pool:
        running = {}
        while True:
            until = int(store.meta("github_until", "0"))
            if until < time.time():
                until = 0
                store.db.execute("UPDATE links SET fetch_status='pending' WHERE fetch_status='limited' AND deleted_at=0 AND id NOT IN (%s)" % ",".join(map(str, running.values())))
            if not offline:
                busy_ids = ",".join(map(str, running.values()))
                for (i,) in store.db.execute(f"SELECT id FROM links WHERE {store.queued()} AND id NOT IN ({busy_ids}) ORDER BY id DESC LIMIT ?", (10 - len(running),)).fetchall():
                    running[pool.submit(one_link, store.data, store.get(i), until)] = i
            todo = None if model_says else next_unindexed(store)
            for f in cf.wait(running, 0 if todo else 2, cf.FIRST_COMPLETED).done if running else ():
                i = running.pop(f)
                try:
                    d = f.result()
                except Exception as e:  # one strange page must not stop the rest
                    print(f"{i}: {e!r}", file=sys.stderr)
                    d = {"status": "failed"}
                if d.get("no_server") and not F.online():
                    offline = True  # it stays queued
                    continue
                if d.get("wait"):
                    store.set_meta("archive_until", d["wait"])
                    continue
                if d.get("until"):
                    store.set_meta("github_until", d["until"])
                store.fetched(i, d)
            if todo:
                try:
                    if not em.proc:
                        get_model(store)
                        store.set_meta("state", "")
                    v = em.document(todo)
                    store.db.execute("UPDATE links SET embed_model='' WHERE id=? AND embed_model='now'", (todo["id"],)) if v is None and em.proc.poll() is not None else None
                    if store.one("SELECT embed_model FROM links WHERE id=?", todo["id"]) == "now":
                        store.embedded(todo["id"], v)
                except NoModel as e:
                    model_says = str(e)
            elif not running:
                break
        if not offline and (want := pictures_wanted(store)) and F.online():
            for n, f in enumerate(cf.as_completed([pool.submit(w) for w in want])):
                f.exception()  # a missing icon is no news
                if n % 20 == 0:
                    store.set_meta("state", f"fetching icons: {len(want) - n} left")
    em.down()
    store.set_meta("state", "no network: the rest waits" if offline else model_says)
    return offline


def work(store):
    while True:
        with lock(store, "work") as alone:
            if not alone or cycle(store):
                return
        if not store.counts()["fetching"]:  # added after the last look, by someone who saw us still running?
            return


# ------------------------------------------------------------------- check --
def check(store):
    """Ask every link whether it is still there."""
    with lock(store, "check") as alone:
        if not alone:
            return "a check is running"
        if not F.online():
            store.set_meta("check", "no network: nothing checked")
            return "no network: nothing checked"
        links = store.rows("WHERE deleted_at=0 ORDER BY checked_at")
        dead, missed = 0, []
        with cf.ThreadPoolExecutor(12) as pool:
            jobs = {pool.submit(F.alive, link): link for link in links}
            for n, f in enumerate(cf.as_completed(jobs), 1):
                if f.exception():
                    continue
                gone, status, no_server = f.result()
                if no_server and is_local(jobs[f]["url"]):  # the machine at home is off, the page is not gone
                    continue
                if no_server and not F.online():
                    pool.shutdown(cancel_futures=True)
                    store.set_meta("check", f"the network went away after {n} links")
                    return store.meta("check")
                if no_server:
                    missed.append(jobs[f])  # a name server hiccups, a site restarts: asked once more below
                    continue
                dead += gone
                store.db.execute("UPDATE links SET dead=?, http_status=?, checked_at=? WHERE id=?", (int(gone), status, int(time.time()), jobs[f]["id"]))
                if n % 5 == 0:
                    store.set_meta("check", f"checked {n} of {len(links)}")
        if missed:
            store.set_meta("check", f"asking {len(missed)} silent sites once more")
            time.sleep(20)
            with cf.ThreadPoolExecutor(6) as pool:
                for link, (gone, status, _none) in zip(missed, pool.map(F.alive, missed)):
                    dead += gone
                    store.db.execute("UPDATE links SET dead=?, http_status=?, checked_at=? WHERE id=?", (int(gone), status, int(time.time()), link["id"]))
        store.set_meta("check", f"checked {len(links)} links, {dead} gone")
        return store.meta("check")
