"""Reading a saved page: its title, text and icon; a repository's facts and README; a video's details and transcript.

Everything goes through curl (http and https only, limited in size and time). fetch() never touches the library: it
returns what it found, so that many can run at once and one place writes."""

import functools
import html
import json
import os
import re
import shutil
import struct
import subprocess
import threading
import time
import urllib.parse
from html.parser import HTMLParser

from bkmarker.urls import github_repo, is_local, quote, youtube_id

BODY = 20_000  # characters of page text kept per link
TRANSCRIPT = 100_000  # about two hours of speech
AGENT = "Mozilla/5.0 (X11; Linux x86_64) bkmarker/1.0"
API = "https://api.github.com"
videos = threading.Semaphore(2)  # YouTube turns away whoever asks for many at once
archive, ARCHIVE_PAUSE = threading.Lock(), 5  # the Wayback Machine, too, and for minutes: one page at a time, seconds between them


class Reply:
    def __init__(self, status=0, curl=0, kind="", reset=0, body=b""):
        self.status, self.curl, self.kind, self.reset, self.body = status, curl, kind, reset, body

    ok = property(lambda s: 200 <= s.status < 300 and s.curl in (0, 63))  # 63: longer than the limit
    no_server = property(lambda s: s.curl in (6, 7))  # no such name, or nobody answers there
    # 403, 429 and timeouts prove nothing: that is what a block against robots and a slow server look like, too
    dead = property(lambda s: s.status in (404, 410) or s.no_server)
    limited = property(lambda s: s.status in (403, 429))

    def text(self):
        m = re.search(r"charset=[\"']?([\w-]+)", self.kind) or re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", self.body[:3000], re.I)
        name = m.group(1) if m else "utf-8"
        try:
            return self.body.decode(name if isinstance(name, str) else name.decode(), "replace")
        except (LookupError, UnicodeError):  # no such charset, or one of Python's that is none (idna, undefined)
            return self.body.decode("utf-8", "replace")

    def json(self):
        try:
            return json.loads(self.body)
        except ValueError:
            return None


@functools.cache
def github_token():
    """From `gh auth login`, if you did that: 5000 requests an hour instead of 60. It only ever goes to api.github.com."""
    if not shutil.which("gh"):
        return ""
    p = subprocess.run(["gh", "auth", "token", "--hostname", "github.com"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    tok = p.stdout.strip() if p.returncode == 0 else ""
    return tok if re.fullmatch(r"\w+", tok) else ""


def http(url, head=False, most=5_000_000, seconds=25):
    if not url.startswith(("http://", "https://")):
        return Reply(curl=-1)
    args = ["curl", "-sgL", "--compressed", "--proto", "=http,https", "--proto-redir", "=http,https", "--max-redirs", "8", "--connect-timeout", "10",
            "--max-time", str(seconds), "--max-filesize", str(most), "-A", AGENT, "-H", "Accept-Language: en,de;q=0.8",
            "-w", "%{stderr}%{http_code} %header{x-ratelimit-reset} %{content_type}"]
    conf = None
    if url.startswith(API + "/"):
        args += ["-H", "Accept: application/vnd.github+json"]
        if github_token():
            args += ["--config", "-"]  # not as an argument: those are there for everyone to see
            conf = f'header = "Authorization: Bearer {github_token()}"\n'.encode()
    try:
        p = subprocess.run([*args, *(["-I"] if head else []), "--", url], capture_output=True, input=conf or b"", timeout=seconds + 10)
    except subprocess.TimeoutExpired:
        return Reply(curl=28)
    m = re.match(r"(\d+) (\d*) ?(.*)", p.stderr.decode("utf-8", "replace"), re.S)
    return Reply(int(m.group(1)), p.returncode, m.group(3).strip().lower(), int(m.group(2) or 0), p.stdout) if m else Reply(curl=p.returncode or -1)


_net = [0.0, True]


def online():
    """Is there a network at all? Without one every site looks dead."""
    if time.time() - _net[0] > 10:
        _net[1] = any(http(u, head=True, seconds=8).status for u in ("https://www.wikipedia.org", "https://github.com"))
        _net[0] = time.time()
    return _net[1]


# ------------------------------------------------------------------- pages --
class _Page(HTMLParser):
    SKIP = ("script", "style", "noscript", "svg", "template", "nav", "footer", "iframe", "select", "button")
    MAIN = ("main", "article")

    def __init__(self):
        super().__init__()
        self.meta, self.title, self.icon = {}, "", ""
        self.all, self.main, self.lost = [], [], []
        self.skip, self.in_main, self.in_title = [], 0, False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            k = (a.get("property") or a.get("name") or "").lower()
            if k and a.get("content"):
                self.meta.setdefault(k, a["content"])
        elif tag == "link" and "icon" in (a.get("rel") or "").lower().split() and a.get("href") and not (a["href"].split("?")[0].endswith(".svg") or self.icon):
            self.icon = a["href"]
        elif tag == "title" and not self.skip:
            self.in_title = not self.title
        elif tag in self.SKIP:
            if len(self.skip) < 50:  # deeper is no page but an attack on whoever looks for the end
                self.skip.append(tag)
        elif tag in self.MAIN:
            self.in_main += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag in self.skip:
            while self.skip.pop() != tag:
                pass
        elif tag in self.MAIN and self.in_main:
            self.in_main -= 1

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip and data.strip():
            self.all.append(data)
            if self.in_main:
                self.main.append(data)
        elif data.strip() and not {"script", "style", "template", "svg"} & set(self.skip):
            self.lost.append(data)


def squeeze(s):
    return " ".join(s.split())


def read_html(text):
    """{title, description, body, icon}: the text of the page's <main> or <article> if it says which part that is."""
    p = _Page()
    p.feed(text[:2_000_000])
    p.close()
    main, all_ = squeeze(" ".join(p.main)), squeeze(" ".join(p.all))
    if p.skip and len(all_) < 200:  # a <nav> or <button> nobody closed swallowed the page: better with its menu than empty
        all_ = squeeze(" ".join([*p.all, *p.lost]))
    return {"title": squeeze(p.title or p.meta.get("og:title", ""))[:300], "body": (main if len(main) > 400 else all_)[:BODY], "icon": p.icon,
            "description": squeeze(p.meta.get("citation_abstract") or p.meta.get("description") or p.meta.get("og:description", ""))[:2000]}


def read_markdown(md):
    """A README's words: no images, badges, link targets or tags, which they like to begin with. Every pattern has an end not
    far away: without one, 200 KB of "<!--" took 40 seconds."""
    out, rest = [], md[:200_000]
    while rest:
        text, comment, rest = rest.partition("<!--")
        out.append(text)
        if comment:
            _gone, end, after = rest.partition("-->")
            rest = after if end else ""  # never closed: nothing of it is shown
    md = " ".join(out)
    md = re.sub(r"!\[[^\]]{0,500}\](\([^)]{0,2000}\)|\[[^\]]{0,500}\])?", " ", md)
    md = re.sub(r"\]\([^)]{0,2000}\)", " ", md)
    md = re.sub(r"</?[a-zA-Z][^>]{0,2000}>", " ", md)
    return squeeze(html.unescape(re.sub(r"[\[\]*`#|]", " ", md)))[:BODY]


def read_pdf(data):
    """(title, text): what the file says its title is, else its first real line."""
    if not shutil.which("pdftotext"):
        return "", ""
    try:
        text = subprocess.run(["pdftotext", "-q", "-l", "15", "-", "-"], input=data, capture_output=True, timeout=30).stdout.decode("utf-8", "replace")
        info = subprocess.run(["pdfinfo", "-"], input=data, capture_output=True, timeout=30).stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return "", ""
    m = re.search(r"^Title:[ ]+(\S.{5,})$", info, re.M)
    return squeeze(m.group(1) if m else next((x for x in text.splitlines() if 8 < len(x.strip()) < 150), "")), squeeze(text)[:BODY]


def page(url):
    r = http(url, most=15_000_000 if url.lower().endswith(".pdf") else 5_000_000)
    if not r.ok:
        return {"status": "failed", "http": r.status, "no_server": r.no_server}
    d = {"status": "ok", "http": r.status}
    if r.body[:5] == b"%PDF-":
        title, body = read_pdf(r.body)
        paper = re.match(r"https?://(?:www\.)?arxiv\.org/pdf/([\w./-]+?)(?:\.pdf)?$", url)
        if paper:  # its page has the title and the abstract, the file begins with whatever it likes
            about = read_html(http(f"https://arxiv.org/abs/{paper.group(1)}").text())
            if about["title"]:
                return d | {"title": re.sub(r"^\[[^\]]*\]\s*", "", about["title"]), "description": about["description"], "body": body}
        return d | {"title": title or urllib.parse.unquote(url.split("?")[0].rsplit("/", 1)[-1]), "body": body}
    if r.kind and "html" not in r.kind and "text/" not in r.kind:
        return d
    if "text/plain" in r.kind or "markdown" in r.kind:
        return d | {"body": read_markdown(r.text())}
    got = read_html(r.text())
    try:
        icon_url = urllib.parse.urljoin(url, got["icon"]) if got["icon"] else ""
    except ValueError:  # http://[… : the page is fine without its icon
        icon_url = ""
    return d | got | {"icon": icon_url}


def archived(link):
    """The newest good copy the Wayback Machine has. Its own "newest" is often the same refusal we got, so ask which one is good
    first; id_: the page as it was, without the machine's frame. An address of your own network is nobody else's business."""
    if is_local(link["url"]):
        return {"status": "failed", "http": link["http_status"]}
    with archive:
        j = http(f"https://archive.org/wayback/available?url={quote(link['url'])}", seconds=40).json()
        when = (((j if isinstance(j, dict) else {}).get("archived_snapshots") or {}).get("closest") or {}).get("timestamp", "")
        r = http(f"https://web.archive.org/web/{when}id_/{link['url']}", seconds=60) if when.isdigit() else Reply()
        time.sleep(ARCHIVE_PAUSE)
    if r.curl == 7 or r.status in (429, 503):  # it does not even let us connect: not this page's fault, later again
        return {"status": "archive", "wait": int(time.time()) + 600}
    if not r.ok or (r.kind and "html" not in r.kind):
        return {"status": "failed", "http": link["http_status"], "no_server": r.no_server}
    got = read_html(r.text())
    if len(got["body"]) < 80 and not got["description"]:  # an archived "please enable JavaScript" says nothing
        return {"status": "failed", "http": link["http_status"]}
    return got | {"status": "ok", "http": link["http_status"], "archived": 1, "icon": ""}


# ------------------------------------------------------------------ github --
def repo_facts(j):
    s = lambda k: j.get(k) if isinstance(j.get(k), str) else ""  # noqa: E731
    return {"name": s("full_name"), "url": s("html_url"), "description": s("description"), "language": s("language"), "pushed": s("pushed_at"),
            "stars": j.get("stargazers_count", -1), "topics": ",".join(t for t in j.get("topics") or [] if isinstance(t, str))}


def readme(owner, repo):
    for name in ("README.md", "readme.md", "README.rst", "README", "README.txt", "Readme.md", "README.org"):
        r = http(f"https://raw.githubusercontent.com/{owner}/{repo}/HEAD/{name}")
        if r.ok and r.body:
            return read_markdown(r.text())
        if r.status != 404:
            break
    return ""


def repo(link, owner, name, limited):
    d = {"title": f"{owner}/{name}", "status": "ok", "http": 200}
    if link["fetch_status"] == "readme":  # the import of your stars brought the facts
        return d | {"body": readme(owner, name)}
    if not limited:
        r = http(f"{API}/repos/{owner}/{name}")
        if r.ok and isinstance(r.json(), dict):
            g = repo_facts(r.json())
            return d | {"description": g["description"], "gh": g, "body": readme(owner, name)}
        if not r.limited:
            return d | {"status": "failed", "http": r.status, "no_server": r.no_server}
        limited = r.reset or int(time.time()) + 600
    # the README needs no API: the repo can be found now and gets its facts when GitHub answers again
    return d | {"status": "limited", "http": 0, "until": limited, "body": "" if link.get("body") else readme(owner, name)}


def stars(user):
    """Every public star of a user ("" = yours, after `gh auth login`): (repos, what went wrong)."""
    if user and not re.fullmatch(r"[\w-]+", user, re.A):
        return [], "that is not a GitHub name"
    if not user and not github_token():
        return [], "whose stars? Give a GitHub name, or log in once with: gh auth login"
    out = []
    for n in range(1, 500):
        r = http(f"{API}/{'users/' + user if user else 'user'}/starred?per_page=100&page={n}")
        if r.limited:
            return out, f"GitHub wants a pause: {len(out)} stars so far, import again in an hour (gh auth login lifts the limit)"
        if r.status == 404:
            return out, f"GitHub knows no {user}"
        got = r.json()
        if not r.ok or not isinstance(got, list):
            return out, f"GitHub did not answer (HTTP {r.status})"
        out += [repo_facts(x) for x in got]
        if len(got) < 100:
            break
    return out, ""


def similar_repos(link):
    """Repositories on the same topics, by stars: (repos, what went wrong)."""
    topics = [t for t in link["gh_topics"].split(",") if t][:2]
    q = " ".join(f"topic:{t}" for t in topics) or " ".join(re.findall(r"[\w-]+", link["description"])[:5])
    if not q:
        return [], "this repository has no topics and no description to go by"
    r = http(f"{API}/search/repositories?sort=stars&per_page=15&q={quote(q)}")
    if r.limited:
        return [], "GitHub wants a pause, try again in a few minutes"
    got = r.json()
    if not r.ok or not isinstance(got, dict):
        return [], f"GitHub did not answer (HTTP {r.status})"
    return [repo_facts(x) for x in got.get("items", [])], ""


# ----------------------------------------------------------------- youtube --
def oembed(vid):
    """Unlike the page itself, this says 404 for a video that is gone."""
    return f"https://www.youtube.com/oembed?format=json&url={quote('https://www.youtube.com/watch?v=' + vid)}"


def read_video(j):
    """yt-dlp's JSON -> ({title, description, video}, the address of its captions)."""
    s = lambda k: j.get(k) if isinstance(j.get(k), str) else ""  # noqa: E731
    who, day, lang = s("channel") or s("uploader"), s("upload_date"), s("language").split("-")[0]
    manual, auto = j.get("subtitles") or {}, j.get("automatic_captions") or {}
    # English first, the search model knows it best; what a person typed before what a machine heard
    order = [(manual, "en"), (manual, "en-US"), (manual, "en-GB"), (auto, "en-orig"), (auto, "en")]
    if lang:
        order += [(manual, lang), (auto, lang + "-orig"), (auto, lang)]
    captions = next((f["url"] for tracks, name in order for f in tracks.get(name) or [] if f.get("ext") == "json3" and f.get("url")), "")
    return {"title": s("title"), "description": (f"By {who}\n" if who else "") + s("description"),
            "video": {"channel": who, "published": f"{day[:4]}-{day[4:6]}-{day[6:]}" if len(day) == 8 else "", "seconds": int(j.get("duration") or 0)}}, captions


def read_captions(j):
    if not isinstance(j, dict):
        return ""
    return squeeze(" ".join("".join(seg.get("utf8", "") for seg in ev.get("segs") or []) for ev in j.get("events") or []))[:TRANSCRIPT]


def video(url, vid):
    with videos:
        if shutil.which("yt-dlp"):
            try:
                p = subprocess.run(["yt-dlp", "--ignore-config", "--quiet", "--no-warnings", "--no-playlist", "--skip-download", "-J", "--", url],
                                   capture_output=True, timeout=90, stdin=subprocess.DEVNULL)
                d, captions = read_video(json.loads(p.stdout)) if p.returncode == 0 else (None, "")
            except (subprocess.TimeoutExpired, ValueError, AttributeError, TypeError):
                d = None
            if d:
                return d | {"status": "ok", "http": 200, "body": read_captions(http(captions).json()) if captions else ""}
    r = http(oembed(vid))  # no yt-dlp, or YouTube turned it away: title and channel are known here too
    j = r.json()
    if not r.ok or not isinstance(j, dict):
        return {"status": "failed", "http": r.status, "no_server": r.no_server, "video": {"channel": "", "published": "", "seconds": 0}}
    who = j.get("author_name", "")
    return {"status": "ok", "http": 200, "title": j.get("title", ""), "description": f"By {who}" if who else "", "video": {"channel": who, "published": "", "seconds": 0}}


# --------------------------------------------------------------- one link --
def fetch(link, limited=0):
    """What is at a link. limited: GitHub's API wants a pause until then."""
    if link["fetch_status"] == "archive":
        return archived(link)
    vid, gh = youtube_id(link["url"]), github_repo(link["url"])
    return video(link["url"], vid) if vid else repo(link, *gh, limited) if gh else page(link["url"])


def alive(link):
    """(gone?, HTTP status, whether no server answered)"""
    vid = youtube_id(link["url"])
    r = http(oembed(vid) if vid else link["url"], head=not vid)
    if not vid and (r.status == 0 or r.status >= 400) and not r.no_server:
        r = http(link["url"])  # many servers refuse HEAD: believe a bad answer only to a real request
    return r.dead, r.status, r.no_server


# ---------------------------------------------------------------- pictures --
MAGIC = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"\x00\x00\x01\x00")


def icon_path(data, host):
    return os.path.join(data, "icons", quote(host) or "none")


def thumb_path(data, vid):
    return os.path.join(data, "thumbs", vid + ".jpg")


def one_size(data):
    """An .ico with only its best size for a list (32 pixels or the next larger): GTK's reader mixes up files that hold a large PNG, too."""
    if data[:4] != MAGIC[3]:
        return data
    try:
        sizes = [struct.unpack_from("<BBBBHHII", data, 6 + 16 * i) for i in range(data[4])]
        good = [e for e in sizes if e[7] + e[6] <= len(data)]
        e = min(good, key=lambda e: ((e[0] or 256) < 32, abs((e[0] or 256) - 32), -e[5]))
    except (struct.error, ValueError):
        return data
    img = data[e[7]:e[7] + e[6]]
    return img if img[:4] == MAGIC[0] else struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", *e[:7], 22) + img


def picture(path, *addresses):
    """The first address that has a picture, as a file; an empty file when none has, so that nobody asks again."""
    got = b""
    for a in addresses:
        r = http(a, most=400_000, seconds=12) if a else Reply()
        if r.ok and r.curl == 0 and r.body.startswith(MAGIC):
            got = one_size(r.body)
            break
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = f"{path}.{threading.get_ident()}"
    with open(part, "wb") as f:
        f.write(got)
    os.replace(part, path)


def icon(data, link, hint=""):
    """The site's icon, if there is none yet (data: the library's folder)."""
    path = icon_path(data, link["host"])
    if not os.path.exists(path) or (hint and not os.path.getsize(path)):
        scheme = "http" if link.get("url", "").startswith("http://") else "https"  # a box at home has no https
        picture(path, hint, f"{scheme}://{link['host']}/favicon.ico")


def thumb(data, vid):
    """mqdefault (320x180) exists for every video, the larger ones do not."""
    if not os.path.exists(thumb_path(data, vid)):
        picture(thumb_path(data, vid), f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg")
