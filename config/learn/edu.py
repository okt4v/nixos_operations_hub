"""eduvidual.at (a Moodle): your courses with their material, the assignments and what else has a date.

It talks to the server the way the Moodle app does (webservice/rest/server.php, the service moodle_mobile_app) and only reads: handing in
stays in the browser. Two ways to sign in: user name and password, swapped once for the app's token; or in the browser (Bildungsportal,
or anything else the website takes), which ends in a link moodlemobile://token=… that `learn edu link` takes. Only the token is kept
(~/.config/learn/edu.age, encrypted with your age key). What was fetched is in ~/.cache/learn/edu.json, files you opened in
~/.cache/learn/edu/ (the phone page's server gets neither); `learn edu sync` (a timer, and the window) renews it."""

import base64
import binascii
import contextlib
import datetime as dt
import fcntl
import hashlib
import html
import http.client
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import learn as L
import untis as U

SITE = os.environ.get("LEARN_EDU", "https://www.eduvidual.at")
CRED = os.path.expanduser("~/.config/learn/edu.age")
CACHE = os.path.expanduser("~/.cache/learn/edu.json")
FILES = os.path.expanduser("~/.cache/learn/edu")
PENDING = os.path.expanduser("~/.cache/learn/edu-login.json")  # a sign-in that is open in the browser
SERVICE = "moodle_mobile_app"
SIGN_IN = ("invalidtoken", "invalidlogin", "forcepasswordchangenotice", "usernotfullysetup", "sitepolicynotagreed")
SAY = {"invalidtoken": "eduvidual wants you to sign in again", "invalidlogin": "wrong user name or password",
       "forcepasswordchangenotice": "eduvidual wants a new password: change it on the website first",
       "usernotfullysetup": "your eduvidual profile is not complete: open the website once",
       "sitepolicynotagreed": "eduvidual wants you to accept its terms: open the website once",
       "sitemaintenance": "eduvidual is down for maintenance", "upgraderunning": "eduvidual is being updated"}
DOWN = ("net", "sitemaintenance", "upgraderunning")


class Refused(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


# -------------------------------------------------------------- the server --
def post(path, fields, timeout=40):
    req = urllib.request.Request(SITE + path, urllib.parse.urlencode(fields).encode(), {"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise Refused("net", f"eduvidual answered with an error ({e.code})") from None
    except (OSError, http.client.HTTPException):
        raise Refused("net", "eduvidual cannot be reached") from None
    except ValueError:
        raise Refused("net", "eduvidual answered something unreadable") from None
    if isinstance(d, dict) and d.get("errorcode"):
        raise Refused(d["errorcode"], SAY.get(d["errorcode"]) or "eduvidual: " + plain(d.get("message") or d.get("error") or d["errorcode"]))
    return d


def flat(args):
    """PHP's way to send lists: courseids[0]=5."""
    out = []
    for k, v in args.items():
        out += [(f"{k}[{i}]", x) for i, x in enumerate(v)] if isinstance(v, list) else [(k, v)]
    return out


class Server:
    def __init__(self, token):
        self.token = token

    def call(self, fn, **args):
        return post("/webservice/rest/server.php?moodlewsrestformat=json", [("wstoken", self.token), ("wsfunction", fn), ("moodlewssettingfilter", "true"), *flat(args)])


def plain(s):
    """Moodle's HTML as text; a link keeps its address."""
    s = re.sub(r"(?is)<(script|style).*?</\1>", "", s or "")
    s = re.sub(r'(?is)<a\s[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>', lambda m: m.group(2) if m.group(1) in m.group(2) else f"{m.group(2)} ({m.group(1)})", s)
    s = re.sub(r"(?i)<li[^>]*>", "\n• ", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h\d>|</tr>", "\n", s))).replace("\xa0", " ")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]*\n[ \t]*", "\n", re.sub(r"[ \t]+", " ", s))).strip()


# ----------------------------------------------------------------- sign in --
def keep_token(token):
    import keep
    info = Server(token).call("core_webservice_get_site_info")  # does it work?
    keep.seal(CRED, json.dumps({"token": token, "user": info["userid"]}), "eduvidual")
    with contextlib.suppress(OSError):
        os.unlink(CACHE)  # it may be somebody else's
    return info.get("fullname") or ""


def login(user, password):
    import keep
    keep.need_age("eduvidual")
    if not user.strip() or not password:
        raise Refused("", "your user name and password")
    d = post("/login/token.php", {"username": user.strip(), "password": password, "service": SERVICE})
    return keep_token(d["token"])


def browser():
    """The page to sign in on. It ends in a link that only this computer's passport fits."""
    import keep
    keep.need_age("eduvidual")
    passport = secrets.token_hex(16)
    os.makedirs(os.path.dirname(PENDING), exist_ok=True)
    with open(os.open(PENDING, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump({"passport": passport, "t": time.time()}, f)
    handler()
    return f"{SITE}/admin/tool/mobile/launch.php?" + urllib.parse.urlencode({"service": SERVICE, "passport": passport, "urlscheme": "moodlemobile"})


def handler():
    """moodlemobile:// links go to `learn edu link`, so the browser can hand the sign-in over."""
    if not shutil.which("xdg-mime"):
        return
    d = os.path.expanduser("~/.local/share/applications")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "learn-edu.desktop"), "w") as f:
        f.write("[Desktop Entry]\nType=Application\nName=learn (eduvidual sign-in)\nNoDisplay=true\n"
                f"Exec=\"{os.path.join(L.HUB, 'bin', 'learn')}\" edu link %u\nMimeType=x-scheme-handler/moodlemobile;\n")
    subprocess.run(["xdg-mime", "default", "learn-edu.desktop", "x-scheme-handler/moodlemobile"], capture_output=True)


def link(text):
    """The browser's answer, moodlemobile://token=<base64 of md5(site+passport):::token:::…>. Any website can open such a link, so one
    that does not answer the sign-in begun here is refused."""
    try:
        with open(PENDING) as f:
            p = json.load(f)
    except (OSError, ValueError):
        p = {}
    if time.time() - p.get("t", 0) > 1800:
        raise Refused("", "no sign-in is open: start it in the learn window (eduvidual)")
    raw = urllib.parse.unquote(text.strip()).split("token=")[-1].strip("/ \"'")
    try:
        site, token = base64.b64decode(raw + "=" * (-len(raw) % 4), validate=True).decode().split(":::")[:2]
    except (ValueError, binascii.Error):
        raise Refused("", "that is not the link: it begins with moodlemobile://token=") from None
    if not secrets.compare_digest(site, hashlib.md5((SITE + p["passport"]).encode()).hexdigest()):
        raise Refused("", "this link belongs to another sign-in: start again in the learn window")
    name = keep_token(token)
    os.unlink(PENDING)
    return name


def logout():
    for p in (CRED, CACHE, PENDING):
        with contextlib.suppress(OSError):
            os.unlink(p)
    shutil.rmtree(FILES, ignore_errors=True)


def cached():
    return U.cached(CACHE)


def server():
    import keep
    c = json.loads(keep.unseal(CRED, "eduvidual", "learn edu login, or the window (eduvidual)"))
    return Server(c["token"]), c["user"]


# -------------------------------------------------------------------- sync --
def school_year():
    d = dt.date.today()
    return dt.datetime(d.year if d.month >= 9 else d.year - 1, 9, 1).timestamp()


def a_file(f):
    return {"name": f.get("filename") or "", "url": f.get("fileurl") or "", "size": f.get("filesize") or 0, "t": f.get("timemodified") or 0}


def ours(url):
    """One of the site's own files: only these are fetched with the token."""
    return url.startswith((SITE + "/webservice/pluginfile.php/", SITE + "/pluginfile.php/"))


def contents(srv, cid):
    """A course's material: [{name, text, mods: [{id, name, kind, url, text, files, link}]}]"""
    out = []
    for s in srv.call("core_course_get_contents", courseid=cid):
        mods = []
        for m in s.get("modules") or []:
            if m.get("uservisible") is False:
                continue
            kind, cs = m.get("modname") or "", m.get("contents") or []
            text = plain(m.get("description"))
            if kind == "label" and not text:
                continue
            mods.append({"id": m["id"], "name": "" if kind == "label" else plain(m.get("name")), "kind": kind, "url": m.get("url") or "", "text": text,
                         "files": [a_file(c) for c in cs if c.get("type") == "file" and ours(c.get("fileurl") or "")
                                   and (kind not in ("page", "book") or (c.get("filename") or "").endswith(".html"))],
                         "link": next((c["fileurl"] for c in cs if c.get("type") == "url" and re.match(r"https?://", c.get("fileurl") or "")), "")})
        if mods or plain(s.get("summary")):
            out.append({"name": plain(s.get("name")), "text": plain(s.get("summary")), "mods": mods})
    return out


def deadline(t):
    """Midnight belongs to the evening before."""
    return t - 60 if t and clock(t) == "00:00" else t


def day(t):
    return dt.datetime.fromtimestamp(t).date().isoformat() if t else ""


def clock(t):
    return f"{dt.datetime.fromtimestamp(t):%H:%M}" if t else ""


def submission(srv, aid):
    """Has it been handed in, and what came back: {done, graded, grade, said}"""
    r = srv.call("mod_assign_get_submission_status", assignid=aid)
    last, fb = r.get("lastattempt") or {}, r.get("feedback") or {}
    sent = any((last.get(k) or {}).get("status") == "submitted" for k in ("submission", "teamsubmission"))
    said = [plain(f.get("text")) for p in fb.get("plugins") or [] if p.get("type") == "comments" for f in p.get("editorfields") or []]
    return {"done": sent or bool(last.get("graded")), "graded": bool(last.get("graded")), "grade": plain(fb.get("gradefordisplay")), "said": "\n".join(x for x in said if x)}


def fetch(srv, me, old, full=False):
    now, first = time.time(), school_year()
    info = srv.call("core_webservice_get_site_info")
    out = {"at": now, "error": "", "user": info.get("fullname") or "", "courses": [], "tasks": [], "contents": {}, "first": {}, "missing": []}
    for c in srv.call("core_enrol_get_users_courses", userid=me):
        live = not c.get("hidden") and not (c.get("enddate") and c["enddate"] < now) and max(c.get("startdate") or 0, c.get("lastaccess") or 0) >= first
        out["courses"].append({"id": c["id"], "name": plain(c.get("displayname") or c.get("fullname")), "short": plain(c.get("shortname")), "live": live, "last": c.get("lastaccess") or 0})
    if not any(c["live"] for c in out["courses"]):  # the holidays: the newest ones
        for c in sorted(out["courses"], key=lambda c: -c["last"])[:12]:
            c["live"] = True
    live = [c["id"] for c in out["courses"] if c["live"]]

    def part(what, default, fn):
        """One thing that is not allowed or broken does not take the others with it."""
        try:
            return fn()
        except Refused as e:
            if e.code in SIGN_IN or e.code in DOWN:
                raise
            out["missing"].append(what)
            return default

    was = {t["id"]: t for t in old.get("tasks") or []}
    r = part("assignments", {}, lambda: srv.call("mod_assign_get_assignments", courseids=live)) if live else {}
    asked = 0
    for c in r.get("courses") or []:
        for a in c.get("assignments") or []:
            due, given = deadline(a.get("duedate") or 0), a.get("allowsubmissionsfromdate") or a.get("timemodified") or 0
            if due and due < now - 28 * L.DAY or not due and given < first:
                continue
            i = f"edu-{a['cmid']}"
            st = {k: was[i][k] for k in ("done", "graded", "grade", "said")} if i in was else {"done": False, "graded": False, "grade": "", "said": ""}
            if not st["graded"] and asked < 60:  # a marked one does not change any more
                asked += 1
                st = part("what you handed in", st, lambda a=a: submission(srv, a["id"]))
            out["tasks"].append({"id": i, "course": c["id"], "title": plain(a.get("name")), "text": plain(a.get("intro")), "given": day(given), "due": day(due), "time": clock(due),
                                 "url": f"{SITE}/mod/assign/view.php?id={a['cmid']}", "files": [a_file(f) for f in a.get("introattachments") or [] if ours(f.get("fileurl") or "")], "kind": "assign", **st})
    r = part("other dates", {}, lambda: srv.call("core_calendar_get_action_events_by_timesort", timesortfrom=int(now - 14 * L.DAY), timesortto=int(now + 120 * L.DAY), limitnum=50))
    for e in r.get("events") or []:  # quizzes, feedback, H5P …: what has a date and waits for you
        cid = (e.get("course") or {}).get("id")
        if e.get("modulename") == "assign" or cid not in live:
            continue
        t = deadline(e.get("timesort") or 0)
        out["tasks"].append({"id": f"edu-e{e['id']}", "course": cid, "title": plain(e.get("activityname") or e.get("name")), "text": plain(e.get("description")), "given": "", "due": day(t),
                             "time": clock(t), "url": e.get("url") or "", "files": [], "kind": e.get("modulename") or "", "done": False, "graded": False, "grade": "", "said": ""})
    out["tasks"] += [t for t in was.values() if t["course"] in live and ("assignments" if t["kind"] == "assign" else "other dates") in out["missing"]]  # not answered: as before
    out["missing"] = list(dict.fromkeys(out["missing"]))

    kept = old.get("contents") or {}
    for c in out["courses"]:
        k = str(c["id"])
        if c["live"] and (full or now - (kept.get(k) or {}).get("at", 0) > 3 * 3600):
            got = part(c["name"], None, lambda c=c: contents(srv, c["id"]))
            if got is not None:
                kept = {**kept, k: {"at": now, "sections": got}}
        if k in kept:
            out["contents"][k] = kept[k]
    note_first(out, old)
    return out


def note_first(new, old):
    """When each piece of material was first seen; 0 for what was there when its course was first read."""
    seen = old.get("first") or {}
    new["first"] = {str(m["id"]): seen.get(str(m["id"]), time.time() if k in (old.get("contents") or {}) else 0)
                    for k, c in new["contents"].items() for s in c["sections"] for m in s["mods"]}


def locked():
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    f = open(CACHE + ".lock", "w")
    fcntl.flock(f, fcntl.LOCK_EX)
    return f


def sync(older=0, full=False):
    """Fetch it again, unless it is younger than `older` minutes: what is new [(title, text)]. A failed one keeps what there is."""
    with locked():
        old = cached()
        if older and time.time() - (old.get("tried") or old.get("at") or 0) < (86400 if old.get("again") else older * 60):
            return []
        srv, me = server()
        try:
            new = fetch(srv, me, old, full)
        except Refused as e:
            U.write({**old, "error": str(e), "again": e.code in SIGN_IN, "tried": time.time()}, CACHE)
            raise
        U.write(new, CACHE)
    import planner
    planner.plan_homework()
    return news(old, new)


def course(cid):
    """One course's material now (an older one is read only when you open it)."""
    with locked():
        d = cached()
        if not any(str(c["id"]) == str(cid) for c in d.get("courses") or []):
            raise Refused("", "no such course")
        got = contents(server()[0], int(cid))
        new = {**d, "contents": {**(d.get("contents") or {}), str(cid): {"at": time.time(), "sections": got}}}
        note_first(new, d)
        U.write(new, CACHE)


def news(old, new):
    if not old.get("at"):
        return []
    names, out = {c["id"]: c["name"] for c in new["courses"]}, []
    known = {t["id"]: t for t in old.get("tasks") or []}
    for t in new["tasks"]:
        was = known.get(t["id"])
        if not was and not t["done"] and (not t["due"] or t["due"] >= dt.date.today().isoformat()):
            out.append((f"New on eduvidual: {t['title']}", f"{names[t['course']]}" + (f"  ·  for {U.day_word(t['due'])} {t['time']}" if t["due"] else ""), t["id"]))
        elif was and t["graded"] and not was["graded"]:
            out.append((f"Marked: {t['title']}", "  ·  ".join(x for x in (names[t["course"]], t["grade"]) if x)))
        elif was and t["due"] != was["due"] and not t["done"]:
            out.append((f"New date: {t['title']}", f"{names[t['course']]}  ·  " + (f"for {U.day_word(t['due'])} {t['time']}" if t["due"] else "no date any more")))
    for k, c in new["contents"].items():
        if k in (old.get("contents") or {}):
            have = {m["id"] for s in old["contents"][k]["sections"] for m in s["mods"]}
            fresh = [m["name"] for s in c["sections"] for m in s["mods"] if m["id"] not in have and m["name"] and m["kind"] not in ("assign", "label")]
            if fresh:
                out.append((f"New material: {names.get(int(k), '')}", ", ".join(fresh[:4]) + (f" and {len(fresh) - 4} more" if len(fresh) > 4 else "")))
    return out


# ------------------------------------------------------------------- files --
def known_file(url):
    d = cached()
    return next((f for f in [f for c in (d.get("contents") or {}).values() for s in c["sections"] for m in s["mods"] for f in m["files"]]
                 + [f for t in d.get("tasks") or [] for f in t["files"]] if f["url"] == url), None)


def short_name(name, most=180):
    """A file's name in as many bytes as a file system takes (255, with room for .txt and .part), its ending kept."""
    stem, ext = os.path.splitext(name)
    return stem.encode()[:most - len(ext.encode())].decode("utf-8", "ignore") + ext


def get(url):
    """One of your courses' files, fetched once (again when the teacher changed it): its path here."""
    f = known_file(url)
    if not f or not ours(url):
        raise Refused("", "no such file in your courses")
    d = os.path.join(FILES, hashlib.sha1(f"{url} {f['t']}".encode()).hexdigest()[:12])
    path = os.path.join(d, short_name(re.sub(r"[/\0]", "-", f["name"]).lstrip(".") or "file"))
    if os.path.exists(path):
        return path
    os.makedirs(d, mode=0o700, exist_ok=True)
    token = server()[0].token
    req = urllib.request.Request(url.replace(SITE + "/pluginfile.php/", SITE + "/webservice/pluginfile.php/"), urllib.parse.urlencode({"token": token}).encode(), {"User-Agent": "Mozilla/5.0"})
    tmp = f"{path}.{os.getpid()}.part"
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as out:
            if "json" in (r.headers.get("Content-Type") or "") and not path.endswith(".json"):  # an error comes as JSON, with 200
                e = json.loads(r.read()).get("errorcode") or "error"
                raise Refused(e, SAY.get(e) or f"eduvidual does not give the file ({e})")
            shutil.copyfileobj(r, out)
        os.replace(tmp, path)
    except (OSError, ValueError, http.client.HTTPException):
        raise Refused("net", "the file could not be fetched") from None
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
    return path


READABLE = ("pdf", "doc", "ppt", "docx", "pptx", "odt", "odp", "html", "htm", "png", "jpg", "jpeg", "webp", "gif", "txt", "md", "csv", "py", "tex")


def readable(path, into=""):
    """The file as Claude can read it: Word, PowerPoint (old ones too), OpenDocument and web pages as text next to it (or in `into`), the rest as it is."""
    ext = path.lower().rsplit(".", 1)[-1]
    parts = {"docx": r"word/document\.xml", "pptx": r"ppt/slides/slide\d+\.xml", "odt": r"content\.xml", "odp": r"content\.xml"}
    if ext in ("html", "htm"):
        with open(path, encoding="utf-8", errors="replace") as f:
            text = plain(f.read())
    elif ext in ("doc", "ppt"):
        import oldoffice
        try:
            with open(path, "rb") as f:
                text = getattr(oldoffice, ext)(f.read())
        except (ValueError, KeyError, IndexError, struct.error, RecursionError):
            raise Refused("", "the file cannot be read") from None
    elif ext in parts:
        try:
            with zipfile.ZipFile(path) as z:
                names = sorted((n for n in z.namelist() if re.fullmatch(parts[ext], n)), key=lambda n: (len(n), n))
                text = "\n\n".join(html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</(w:p|a:p|text:p|text:h)>|<(w|a):br/>|<text:line-break/>", "\n", re.sub(r"<w:tab/>|<text:tab/>", "\t", z.read(n).decode("utf-8", "replace"))))) for n in names)
        except (zipfile.BadZipFile, OSError):
            raise Refused("", "the file cannot be read") from None
        text = re.sub(r"\n{3,}", "\n\n", text)
    elif ext in READABLE:
        return path
    else:
        raise Refused("", f"Claude cannot read .{ext} files: open it instead")
    if not text.strip():
        raise Refused("", "there is no text in the file")
    if into:
        os.makedirs(into, exist_ok=True)
        path = os.path.join(into, os.path.basename(path))
    with open(path + ".txt", "w", encoding="utf-8") as f:
        f.write(text)
    return path + ".txt"


# ---------------------------------------------------------------- subjects --
def guess(c):
    """Which of your subjects a course is: by a whole word of its name, then by a short one (7A_M)."""
    text = f"{c['name']} {c['short']}".lower()
    words = re.findall(r"[^\W\d_]+", text)
    for least in (3, 2, 1):
        for s, (_, names) in L.SUBJECTS.items():
            if any(n in words for n in names.split() if (len(n) > 2 if least == 3 else len(n) == least)):
                return s
    return next((s for s in L.SUBJECTS if len(s) > 4 and s in text), "")  # Mathematikkurs


def course_subjects(said, d=None):
    d = d if d is not None else cached()
    return {c["id"]: said.get(f"edu:{c['id']}", guess(c)) for c in d.get("courses") or []}


def find(words, d=None):
    """Material whose name has all the words: [(course, section, module)]"""
    d = d if d is not None else cached()
    names = {str(c["id"]): c["name"] for c in d.get("courses") or []}
    ws = words.lower().split()
    return [(names.get(k, ""), s["name"], m) for k, c in (d.get("contents") or {}).items() for s in c["sections"] for m in s["mods"]
            if ws and all(w in f"{names.get(k, '')} {s['name']} {m['name']} {m['text']} {' '.join(f['name'] for f in m['files'])}".lower() for w in ws)]
