"""Addresses: one form per page (so nothing is saved twice), URLs found in text, YouTube and GitHub links."""

import ipaddress
import re
import urllib.parse

TRACK = re.compile(r"^(utm_.*|fbclid|gclid|dclid|mc_cid|mc_eid|igshid|si_source)(=|$)", re.I)
YT_HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "www.youtube-nocookie.com")
GH_NOT = ("topics", "orgs", "settings", "marketplace", "sponsors", "features", "collections", "trending", "search", "apps", "login")


def youtube_id(url):
    """The 11 characters of a single video in any form (watch, youtu.be, shorts, live, embed), else ""."""
    m = re.match(r"https?://([^/?#]+)/(.*)$", url, re.I | re.S)
    if not m:
        return ""
    host, rest = m.group(1).lower(), m.group(2)
    if host == "youtu.be":
        got = rest
    elif host in YT_HOSTS:
        w = re.match(r"watch\?(?:.*&)?v=(.*)", rest, re.S)
        p = re.match(r"(?:shorts|live|embed|v)/(.*)", rest, re.S)
        got = (w or p).group(1) if w or p else ""
    else:
        return ""
    got = re.split(r"[?#&/]", got)[0]
    return got if re.fullmatch(r"[\w-]{11}", got, re.A) else ""


def normalize(url):
    """The form a URL is saved in, or None unless it is a proper http(s) one. Every URL from outside goes through here
    before it reaches curl or the browser."""
    url = url.strip()
    m = re.fullmatch(r"(https?)://([^/?#]+)([^?#]*)(?:\?([^#]*))?(#.*)?", url, re.I | re.S)
    if not m or re.search(r"[\x00-\x20\x7f]", url):
        return None
    scheme, auth, path, query, frag = m.group(1).lower(), m.group(2), m.group(3), m.group(4) or "", m.group(5) or ""
    user, at, host = auth.rpartition("@")
    host = re.sub(r":80$" if scheme == "http" else r":443$", "", host.lower())
    if not host or host[0] in ":.":
        return None
    query = "&".join(kv for kv in query.split("&") if kv and not TRACK.match(kv))
    frag = frag if frag[:2] in ("#/", "#!") else ""  # a page's own route stays, a place on the page goes
    out = f"{scheme}://{user}{at}{host}{path.rstrip('/')}" + (f"?{query}" if query else "") + frag
    vid = youtube_id(out)
    return f"https://www.youtube.com/watch?v={vid}" if vid else out


def host_of(url):
    h = re.sub(r"^\w+://", "", url)
    h = re.split(r"[/?#]", h)[0].rpartition("@")[2]
    return h.removeprefix("www.")


def is_local(url):
    """An address of this machine or the network at home (also Tailscale's), or one with a password in it: not to be told to others,
    and no answer from it says only that the machine is off."""
    auth = re.split(r"[/?#]", re.sub(r"^\w+://", "", url))[0]
    host = auth.rpartition("@")[2]
    host = host[1:].partition("]")[0] if host.startswith("[") else host.partition(":")[0]
    try:
        ip = ipaddress.ip_address(host)
        return "@" in auth or not ip.is_global
    except ValueError:
        return "@" in auth or "." not in host or host.endswith((".local", ".lan", ".home", ".internal", ".home.arpa", ".localhost", ".ts.net"))


def same_key(url):
    """Equal for addresses that are almost surely the same page: http or https, www or not, /index.html, capitals (not those after
    the ?: there they are part of an id)."""
    page, mark, query = re.sub(r"^https?://(www\.)?", "", url, flags=re.I).partition("?")
    return re.sub(r"/(index\.(html?|php))?$", "", page.lower()) + mark + query


def extract(text):
    """Every URL in a text, normalized, once each, in order."""
    out = {}
    for m in re.finditer(r"(?<![a-z0-9])(https?://|www\.)[^\s\"'<>`|\\^{}]+", text, re.I):
        raw = m.group(0)
        while raw:  # punctuation and brackets of the sentence around it: "(see http://a.com/x)."
            c = raw[-1]
            if c in ".,;:!?*_~" or (c == ")" and raw.count(")") > raw.count("(")) or (c == "]" and raw.count("]") > raw.count("[")):
                raw = raw[:-1]
            else:
                break
        n = normalize(raw if raw.lower().startswith("http") else "https://" + raw)
        # http://word is an example in a text; with a port, or localhost, it is a page at home
        if n and ("." in n or re.match(r"https?://(localhost|\[[0-9a-f:]+\]|[\w-]+:\d+)([:/?#]|$)", n)):
            out[n] = True
    return list(out)


def github_repo(url):
    """(owner, repo) of a repository's front page, else None."""
    m = re.fullmatch(r"https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[?#].*)?", url, re.A)
    if not m or m.group(1).lower() in GH_NOT or m.group(1) in (".", "..") or m.group(2) in (".", ".."):
        return None
    return m.group(1), m.group(2)


def quote(s):
    return urllib.parse.quote(s, safe="")


def duration(s):
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"
