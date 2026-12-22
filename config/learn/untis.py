"""WebUntis: your timetable with its changes, homework, exams, what was done in each lesson, absences and the school's messages.

It talks to the server the way the Untis Mobile app does (jsonrpc_intern.do). Signing in swaps the password for the app's key,
and only the key is kept (~/.config/learn/untis.age, encrypted with your age key). Where the school signs in through Microsoft
or the like there is no password: the key itself is on the WebUntis website (your profile › Freigaben › Untis Mobile).
Nothing is ever written to WebUntis. What was fetched is in ~/.cache/learn/untis.json (the phone page's server never gets it);
`learn` reads only that file, `learn untis sync` (a timer, and the window) renews it."""

import base64
import contextlib
import datetime as dt
import fcntl
import hashlib
import hmac
import json
import os
import re
import struct
import time
import urllib.error
import urllib.parse
import urllib.request

import learn as L

CRED = os.path.expanduser("~/.config/learn/untis.age")
CACHE = os.path.expanduser("~/.cache/learn/untis.json")
SEARCH = "https://schoolsearch.webuntis.com/schoolquery2"
SAY = {
    -6003: "too many schools: add the town, or more of the name", -8500: "WebUntis does not know this school", -8502: "no such user at this school",
    -8504: "wrong user name or password", -8509: "your school does not show this", -8511: "the account is locked: sign in on the website first",
    -8519: "a code from your authenticator app is needed too", -8520: "WebUntis wants you to sign in again", -8521: "WebUntis refused the login: sign in again",
    -8523: "your school does not show this", -8524: "this computer's clock is wrong, WebUntis refuses the login", -8525: "this account is not active",
    -42003: "WebUntis is down for maintenance",
}
SIGN_IN = (-8502, -8504, -8520, -8521, -8525)  # the key is no good any more


class Refused(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


# ------------------------------------------------------------- the server --
def rpc(url, method, params):
    body = json.dumps({"id": "learn", "jsonrpc": "2.0", "method": method, "params": [params]}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise Refused(0, f"WebUntis answered with an error ({e.code})") from None
    except (OSError, ValueError) as e:
        raise Refused(1, "WebUntis cannot be reached" if isinstance(e, OSError) else "WebUntis answered something unreadable") from None
    err = d.get("error")
    if err:
        raise Refused(err.get("code") or 0, SAY.get(err.get("code")) or f"WebUntis: {err.get('message') or 'error'} ({err.get('code')})")
    return d.get("result")


def otp(key, now):
    """The app's six digits for this half minute (TOTP)."""
    key = re.sub(r"[^A-Z2-7]", "", key.upper())
    h = hmac.new(base64.b32decode(key + "=" * (-len(key) % 8)), struct.pack(">Q", int(now // 30)), hashlib.sha1).digest()
    return (struct.unpack(">I", h[h[-1] & 15:][:4])[0] & 0x7FFFFFFF) % 1000000


class Server:
    def __init__(self, c):
        self.c = c
        self.url = f"https://{c['server']}/WebUntis/jsonrpc_intern.do?" + urllib.parse.urlencode({"school": c["school"]})

    def call(self, method, **params):
        now = time.time()
        return rpc(self.url, method, {**params, "auth": {"user": self.c["user"], "otp": otp(self.c["key"], now), "clientTime": int(now * 1000)}}) or {}

    def user_data(self):
        return self.call("getUserData2017", elementId=0, deviceOs="AND", deviceOsVersion="")


def schools(words):
    found = (rpc(SEARCH, "searchSchool", {"search": words}) or {}).get("schools") or []
    return [{"name": s["displayName"], "address": s.get("address") or "", "school": s["loginName"], "server": s["server"]} for s in found]


# ---------------------------------------------------------------- sign in --
def from_link(text):
    """The QR code on the website is a link: untis://setschool?url=…&school=…&user=…&key=…"""
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(text.strip()).query).items()}
    return {"server": q.get("url", ""), "school": q.get("school", ""), "user": q.get("user", ""), "key": q.get("key", "")}


def login(d):
    """d: server, school, user and password (code: the second factor) or key; or link."""
    import keep
    if d.get("link"):
        d = from_link(d["link"])
    c = {k: (d.get(k) or "").strip() for k in ("server", "school", "user", "key")}
    c["server"] = re.sub(r"^https://|/.*$", "", c["server"])
    if not re.fullmatch(r"[A-Za-z0-9.-]+", c["server"]) or not c["school"] or not c["user"]:
        raise Refused(2, "a school and your user name")
    keep.need_age("WebUntis")
    srv = Server(c)
    if not c["key"]:
        if not d.get("password"):
            raise Refused(2, "your password, or the key")
        c["key"] = rpc(srv.url, "getAppSharedSecret", {"userName": c["user"], "password": d["password"], "token": (d.get("code") or "").strip() or None})
        if not c["key"]:
            raise Refused(3, "WebUntis gave no key: take it from the website (your profile › Freigaben › Untis Mobile)")
    try:
        otp(c["key"], 0)
    except ValueError:
        raise Refused(2, "that is not a key (letters and the digits 2 to 7)") from None
    srv.user_data()  # does it work?
    keep.seal(CRED, json.dumps(c), "WebUntis")
    with contextlib.suppress(OSError):
        os.unlink(CACHE)  # it may be somebody else's


def logout():
    for p in (CRED, CACHE):
        with contextlib.suppress(OSError):
            os.unlink(p)


# ------------------------------------------------------------------- sync --
def cached(path=CACHE):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write(d, path=CACHE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(path + ".new", path)


def names_of(old, md):
    """The names behind the ids, with what a newer answer adds."""
    out = {k: dict(old.get(k) or {}) for k in ("subjects", "teachers", "rooms")}
    for x in md.get("subjects") or []:
        out["subjects"][str(x["id"])] = [x.get("name") or "", x.get("longName") or ""]
    for x in md.get("teachers") or []:
        out["teachers"][str(x["id"])] = [x.get("name") or "", " ".join(filter(None, (x.get("firstName"), x.get("lastName"))))]
    for x in md.get("rooms") or []:
        out["rooms"][str(x["id"])] = [x.get("name") or "", x.get("longName") or ""]
    return out


def period(p, names):
    def of(typ, kind, key="id"):
        ids = [e.get(key) for e in p.get("elements") or [] if e.get("type") == typ]
        return [names[kind].get(str(i), ["", ""]) for i in ids if i]

    subj, teach, room = of("SUBJECT", "subjects"), of("TEACHER", "teachers"), of("ROOM", "rooms")
    was = {w: ", ".join(n[0] for n in of(t, k, "orgId") if n[0]) for w, t, k in (("subject", "SUBJECT", "subjects"), ("teacher", "TEACHER", "teachers"), ("room", "ROOM", "rooms"))}
    now = {"subject": ", ".join(n[0] for n in subj), "teacher": ", ".join(n[0] for n in teach), "room": ", ".join(n[0] for n in room)}
    is_, txt = p.get("is") or [], p.get("text") or {}
    notes = [txt.get("substitution"), txt.get("info"), txt.get("lesson"), (p.get("exam") or {}).get("name")]
    return {"id": p["id"], "date": p["startDateTime"][:10], "start": p["startDateTime"][11:16], "end": p["endDateTime"][11:16],
            "name": now["subject"], "long": subj[0][1] if subj else "", "teacher": now["teacher"], "who": ", ".join(n[1] for n in teach if n[1]), "room": now["room"],
            "state": "cancelled" if "CANCELLED" in is_ else "exam" if "EXAM" in is_ or p.get("exam") else "changed" if "IRREGULAR" in is_ else "",
            "was": {k: v for k, v in was.items() if v and v != now[k]}, "note": " · ".join(dict.fromkeys(n.strip() for n in notes if n and n.strip()))}


def exams_of(ps, raw, have):
    """Tests that are only in the timetable: lessons marked as one, or an entry named "L4-Schularbeit". Many schools use WebUntis' list of
    exams for nothing else than to write "test" on a lesson, and the list itself stays empty."""
    subjects = {p["name"]: p["long"] for p in ps if p["name"]}
    known, out = {e["id"] for e in have} | {(e["date"], e["name"]) for e in have}, {}
    for p in ps:
        ex = raw[p["id"]].get("exam") or {}
        word = p["note"].split("-")[0].split()[0] if p["note"].strip("- ") else ""
        if p["state"] == "cancelled" or not (p["state"] == "exam" or not p["name"] and L.TESTWORDS.search(p["note"])):
            continue
        i = str(ex["id"]) if ex.get("id") else f"{p['date']}-{p['name'] or p['note']}"
        name = p["name"] or (word if word in subjects else "")
        if i in known or (p["date"], name) in known:
            continue
        title = re.sub(r"^\w{1,4}-(?=\w)", "", ((ex.get("text") or ex.get("name") or "") if ex else p["note"]).strip())  # E-Schularbeit: the subject is said already
        if i in out:
            out[i]["end"] = max(out[i]["end"], p["end"])
        else:
            out[i] = {"id": i, "date": p["date"], "start": p["start"], "end": p["end"], "name": name, "long": subjects.get(name, ""),
                      "kind": "", "title": title or "Test", "text": "", "room": p["room"]}
    return list(out.values())


def task(h, name, long_):
    return {"id": str(h["id"]), "name": name, "long": long_, "given": h["startDate"][:10], "due": h["endDate"][:10], "text": (h.get("text") or "").strip(),
            "remark": (h.get("remark") or "").strip(), "done": bool(h.get("completed")), "files": [a.get("name") for a in h.get("attachments") or [] if a.get("name")]}


def fetch(srv, old):
    """Everything, as the cache keeps it. A part the school does not show is empty, and `hidden` says so."""
    today = dt.date.today()
    u = srv.user_data()
    me, md = u["userData"], u.get("masterData") or {}
    names = names_of({}, md)
    stamp = md.get("timeStamp") or 0
    child = next((x for x in me.get("children") or [] if x), None)  # a parent's account: the first child
    typ, eid = ("STUDENT", child["id"]) if child and me.get("elemType") != "STUDENT" else (me.get("elemType"), me.get("elemId"))
    klasse = next(iter(me.get("klassenIds") or []), None)
    out = {"at": time.time(), "error": "", "user": me.get("displayName") or "", "school": me.get("schoolName") or "", "hidden": []}
    year = next((y for y in md.get("schoolyears") or [] if y["startDate"][:10] <= today.isoformat() <= y["endDate"][:10]), None)
    first = year["startDate"][:10] if year else (today - dt.timedelta(days=120)).isoformat()
    last = year["endDate"][:10] if year else (today + dt.timedelta(days=200)).isoformat()
    out["holidays"] = [{"name": h.get("longName") or h.get("name") or "", "from": h["startDate"][:10], "to": h["endDate"][:10]}
                       for h in md.get("holidays") or [] if h.get("startDate") and h.get("endDate") and h["endDate"][:10] >= (today - dt.timedelta(days=14)).isoformat()]

    def part(what, method, **kw):
        try:
            return srv.call(method, **kw)
        except Refused as e:
            if e.code in SIGN_IN or e.code in (0, 1, -42003):  # not about this part: everything stays as it was
                raise
            out["hidden"].append(what)
            return {}

    # the timetable, week by week as the app asks for it: last week to five weeks ahead, as far as the school shows it
    monday = today - dt.timedelta(days=today.weekday())
    raw, out["from"], out["to"] = {}, (monday - dt.timedelta(days=7)).isoformat(), ""
    for w in range(-1, 6):
        a = monday + dt.timedelta(days=7 * w)
        b = a + dt.timedelta(days=6)
        for t, i in ((typ, eid), ("CLASS", klasse)):  # your own; a school may show only the class's
            if not t or not i:
                continue
            try:
                r = srv.call("getTimetable2017", id=i, type=t, startDate=a.isoformat(), endDate=b.isoformat(),
                             masterDataTimestamp=stamp, timetableTimestamp=0, timetableTimestamps=[])
            except Refused as e:
                if e.code in SIGN_IN or e.code in (0, 1, -42003):
                    raise
                continue
            typ, eid = t, i
            names = names_of(names, r.get("masterData") or {})
            tt = r.get("timetable") or {}
            raw.update({p["id"]: p for p in tt.get("periods") or []})
            out["to"] = max(out["to"], min(b.isoformat(), (tt.get("displayableEndDate") or b.isoformat())[:10]))
            break
    if not out["to"]:
        out["hidden"].append("timetable")
    ps = [period(p, names) for p in raw.values()]
    out["periods"] = sorted(ps, key=lambda p: (p["date"], p["start"], p["name"]))

    r = part("homework", "getHomeWork2017", id=eid, type=typ, startDate=max(first, (today - dt.timedelta(days=28)).isoformat()),
             endDate=min(last, (today + dt.timedelta(days=60)).isoformat()))
    by, hw = r.get("lessonsById") or {}, {}
    for h in r.get("homeWorks") or []:
        hw[h["id"]] = task(h, *names["subjects"].get(str((by.get(str(h.get("lessonId"))) or {}).get("subjectId")), ["", ""]))
    for p in raw.values():
        for h in p.get("homeWorks") or []:
            if not (hw.get(h["id"]) or {}).get("name"):
                q = period(p, names)
                hw[h["id"]] = task(h, q["name"], q["long"])
    out["homework"] = sorted(hw.values(), key=lambda h: (h["due"], h["name"]))

    r = part("exams", "getExams2017", id=eid, type=typ, startDate=max(first, (today - dt.timedelta(days=28)).isoformat()), endDate=last)
    out["exams"] = []
    for e in r.get("exams") or []:
        n = names["subjects"].get(str(e.get("subjectId")), ["", ""])
        out["exams"].append({"id": str(e["id"]), "date": e["startDateTime"][:10], "start": e["startDateTime"][11:16], "end": e["endDateTime"][11:16], "name": n[0], "long": n[1],
                             "kind": (e.get("examType") or "").strip(), "title": (e.get("name") or "").strip(), "text": (e.get("text") or "").strip(),
                             "room": ", ".join(names["rooms"].get(str(i), [""])[0] for i in e.get("roomIds") or [])})
    out["exams"] += exams_of(ps, raw, out["exams"])

    r = part("absences", "getStudentAbsences2017", startDate=first, endDate=min(last, today.isoformat()), includeExcused=True, includeUnExcused=True)
    out["absences"] = sorted(({"from": a["startDateTime"][:16], "to": a["endDateTime"][:16], "excused": bool(a.get("excused")),
                               "why": a.get("absenceReason") or a.get("text") or ""} for a in r.get("absences") or []), key=lambda a: a["from"], reverse=True)
    r = part("messages", "getMessagesOfDay2017", date=today.isoformat())
    out["messages"] = [{"title": plain(m.get("subject")), "text": plain(m.get("body"))} for m in r.get("messages") or []]

    # what the teacher wrote down for each lesson (the class register), of the last days
    topics = {k: v for k, v in (old.get("topics") or {}).items() if any(str(p["id"]) == k for p in ps)}
    now = dt.datetime.now().isoformat()[:16]
    ask = [p["id"] for p in ps if p["state"] != "cancelled" and (today - dt.timedelta(days=6)).isoformat() <= p["date"] and f"{p['date']}T{p['start']}" <= now]
    r = part("lesson topics", "getPeriodData2017", ttIds=ask) if ask else {}
    for k, v in (r.get("dataByTTId") or {}).items():
        t = ((v.get("topic") or {}).get("text") or "").strip()
        if t:
            topics[str(k)] = t
    out["topics"] = topics
    return out


def plain(s):
    import html
    return re.sub(r"\n{3,}", "\n\n", html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", s or "")))).strip()


def news(old, new):
    """What changed since the last time and matters now: [(title, text)]."""
    if not old.get("periods"):
        return []
    today, out = dt.date.today(), []
    now, soon = dt.datetime.now().isoformat()[:16], (today + dt.timedelta(days=3)).isoformat()
    sign = lambda p: (p["date"], p["start"], p["name"], p["state"], p["room"], p["teacher"])  # noqa: E731
    before = {sign(p) for p in old["periods"]}
    for p in join([p for p in new["periods"] if p["state"] in ("cancelled", "changed") and p["date"] <= soon and f"{p['date']}T{p['start']}" > now and sign(p) not in before]):
        out.append((f"{day_word(p['date'])} {p['start']} {p['long'] or p['name'] or p['note'] or 'lesson'}", f"until {p['end']}" if not p["name"] and p["note"] and p["state"] != "cancelled" else change_word(p)))
    known = {h["id"] for h in old.get("homework") or []}
    for h in new["homework"]:
        if h["id"] not in known and not h["done"] and h["due"] >= today.isoformat():
            out.append((f"Homework: {h['long'] or h['name']}", f"{h['text'] or h['remark']}  ·  for {day_word(h['due'])}", h["id"]))
    known = {(e["id"], e["date"]) for e in old.get("exams") or []}
    for e in new["exams"]:
        if (e["id"], e["date"]) not in known and e["date"] >= today.isoformat():
            moved = any(x["id"] == e["id"] for x in old.get("exams") or [])
            out.append((("Moved: " if moved else "New test: ") + (e["long"] or e["name"] or e["title"]), f"{day_word(e['date'])}  {e['title'] or e['kind']}"))
    return out


def day_word(iso):
    d = dt.date.fromisoformat(iso)
    n = (d - dt.date.today()).days
    return {0: "today", 1: "tomorrow"}.get(n) or d.strftime("%a %d.%m.")


def change_word(p):
    if p["state"] == "cancelled":
        return "cancelled" + (f"  ·  {p['note']}" if p["note"] else "")
    w = [f"{k} {p[k] or 'none'} instead of {v}" for k, v in p["was"].items()]
    return "  ·  ".join(w + ([p["note"]] if p["note"] else [])) or "changed"


def during(ps):
    """Each lesson with `under`: the trip or event it falls into. Schools put one (an entry without a subject) over the
    normal lessons and often do not cancel those. A lesson that was itself changed, or is a test, stays."""
    events = [p for p in ps if not p["name"] and p["note"] and p["state"] != "cancelled"]
    return [{**p, "under": next((e["note"] for e in events if p["name"] and not p["state"] and e["date"] == p["date"]
                                 and e["start"] <= p["start"] and p["end"] <= e["end"]), "")} for p in ps]


def join(ps):
    """Double lessons as one."""
    out = []
    for p in sorted(ps, key=lambda p: (p["date"], p["name"], p["start"])):
        q = out[-1] if out else None
        if q and all(q[k] == p[k] for k in ("date", "name", "teacher", "room", "state", "note")) and q.get("under") == p.get("under") and 0 <= mins(p["start"]) - mins(q["end"]) <= 25:
            q["end"] = p["end"]
            q["ids"].append(p["id"])
        else:
            out.append({**p, "ids": [p["id"]]})
    return sorted(out, key=lambda p: (p["date"], p["start"], p["name"]))


def mins(t):
    return int(t[:2]) * 60 + int(t[3:5])


def sync(older=0):
    """Fetch it all again, unless it is younger than `older` minutes: what is new (news). A failed one keeps what there is."""
    import keep
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = cached()
        if older and time.time() - (old.get("tried") or old.get("at") or 0) < (86400 if old.get("again") else older * 60):
            return []  # (a key that was refused is tried once a day: many wrong logins could lock the account)
        c = json.loads(keep.unseal(CRED, "WebUntis", "learn untis login"))
        try:
            new = fetch(Server(c), old)
        except Refused as e:
            write({**old, "error": str(e), "again": e.code in SIGN_IN, "tried": time.time()})
            raise
        write(new)
    import planner
    planner.follow(old, new)
    return news(old, new)


# --------------------------------------------------------------- subjects --
def guess(name, long_):
    """Which of learn's subjects a WebUntis one is: by its long name, then by its short one (M, E1, BU)."""
    words = re.findall(r"[a-zäöüß]+", long_.lower())
    for s, (_, names) in L.SUBJECTS.items():
        if any(n in words for n in names.split() if len(n) > 2):
            return s
    short = re.match(r"[a-zäöü]*", name.lower()).group()
    return next((s for s, (_, names) in L.SUBJECTS.items() if short and short in names.split()), "")
