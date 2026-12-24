"""The library: one SQLite file, its search (words and meaning together), and everything that changes a link.

The file is the one the old C++ bkmarker wrote, with columns added (ADDED). Deleting only moves a link to the trash;
TRASH_DAYS later it is gone. Searching by meaning needs a vector per link (work.py makes them)."""

import array
import math
import os
import re
import sqlite3
import subprocess
import time

from bkmarker.urls import host_of, normalize, same_key, youtube_id

DATA = os.path.expanduser(os.environ.get("BKMARKER_DIR") or os.path.join(os.environ.get("XDG_DATA_HOME") or "~/.local/share", "bkmarker"))
MODEL = "nomic-embed-text-v1.5.Q4_K_M"
TRASH_DAYS = 30
# Scores of good and bad matches overlap, so no fixed limit separates them: keep what is close to the best one.
FLOOR, MARGIN = 0.50, 0.07
# With no word in common the best score has to be this high, or nothing fits. Measured on 542 links: 12 nonsense words gave a best score
# of 0.53 to 0.615; 15 real queries with word hits 0.63 to 0.75; 7 real ones without a word hit 0.53 to
# 0.66, so the last cannot be told from nonsense below 0.62 and a few honest queries lose their answer
NO_WORDS = 0.62
# a neighbour this close has a say in which category fits, and that many of eight must agree: right 83 times in 100 on 539 sorted
# links, with a guess for 73 (two: 74 and 100; five: 92 and 49; a bit flattering, the vectors know the category)
VOTE_FLOOR, VOTES = 0.65, 4

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
CREATE TABLE IF NOT EXISTS links(
  id INTEGER PRIMARY KEY, url TEXT UNIQUE NOT NULL, host TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', added_at INTEGER NOT NULL DEFAULT 0,
  fetch_status TEXT NOT NULL DEFAULT 'pending', http_status INTEGER NOT NULL DEFAULT 0, checked_at INTEGER NOT NULL DEFAULT 0,
  dead INTEGER NOT NULL DEFAULT 0, gh_stars INTEGER NOT NULL DEFAULT -1, gh_language TEXT NOT NULL DEFAULT '',
  gh_pushed_at TEXT NOT NULL DEFAULT '', gh_topics TEXT NOT NULL DEFAULT '', video_channel TEXT NOT NULL DEFAULT '',
  video_published TEXT NOT NULL DEFAULT '', video_seconds INTEGER NOT NULL DEFAULT -1, embedding BLOB, embed_model TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS links_fts USING fts5(
  title, description, tags, notes, url, body, category, content='links', content_rowid='id', tokenize='porter unicode61');
CREATE TRIGGER IF NOT EXISTS links_ai AFTER INSERT ON links BEGIN
  INSERT INTO links_fts(rowid,title,description,tags,notes,url,body,category) VALUES(new.id,new.title,new.description,new.tags,new.notes,new.url,new.body,new.category);
END;
CREATE TRIGGER IF NOT EXISTS links_ad AFTER DELETE ON links BEGIN
  INSERT INTO links_fts(links_fts,rowid,title,description,tags,notes,url,body,category) VALUES('delete',old.id,old.title,old.description,old.tags,old.notes,old.url,old.body,old.category);
END;
CREATE TRIGGER IF NOT EXISTS links_au AFTER UPDATE OF title,description,tags,notes,url,body,category ON links BEGIN
  INSERT INTO links_fts(links_fts,rowid,title,description,tags,notes,url,body,category) VALUES('delete',old.id,old.title,old.description,old.tags,old.notes,old.url,old.body,old.category);
  INSERT INTO links_fts(rowid,title,description,tags,notes,url,body,category) VALUES(new.id,new.title,new.description,new.tags,new.notes,new.url,new.body,new.category);
END;
"""
# columns newer than the first version of the file
ADDED = {"video_channel": "TEXT NOT NULL DEFAULT ''", "video_published": "TEXT NOT NULL DEFAULT ''", "video_seconds": "INTEGER NOT NULL DEFAULT -1",
         "starred": "INTEGER NOT NULL DEFAULT 0", "later": "INTEGER NOT NULL DEFAULT 0", "opened": "INTEGER NOT NULL DEFAULT 0",
         "opened_at": "INTEGER NOT NULL DEFAULT 0", "deleted_at": "INTEGER NOT NULL DEFAULT 0", "summary": "TEXT NOT NULL DEFAULT ''",
         "embedded_at": "REAL NOT NULL DEFAULT 0", "archived": "INTEGER NOT NULL DEFAULT 0"}  # archived: the text is the Wayback Machine's
# fetch_status: pending | readme (GitHub facts known, README still to get) | archive (its archived copy is wanted) | ok | failed |
# limited (GitHub says wait)
QUEUED = "fetch_status IN ('pending','readme','archive','fetching') AND deleted_at=0"  # 'fetching': the old app, interrupted
QUEUED_NOW = "fetch_status IN ('pending','readme','fetching') AND deleted_at=0"  # while archive.org wants a pause
UNINDEXED = "embed_model<>? AND fetch_status IN ('ok','failed','limited') AND deleted_at=0"
ROW = ("id,url,host,title,description,notes,tags,category,source,added_at,fetch_status,http_status,checked_at,dead,gh_stars,gh_language,"
       "gh_pushed_at,gh_topics,video_channel,video_published,video_seconds,starred,later,opened,opened_at,deleted_at,summary,archived")
MINE = ("title", "tags", "notes", "category", "starred", "later", "deleted_at")
VIDEO = "links.url LIKE 'https://www.youtube.com/watch?v=%'"
SORTS = {"newest": "added_at DESC, id DESC", "oldest": "added_at, id", "title": "title COLLATE NOCASE", "most opened": "opened DESC, added_at DESC",
         "GitHub stars": "gh_stars DESC, title COLLATE NOCASE", "never opened": "opened, added_at DESC"}


def tags_of(text):
    """'Nix,  nix, Old' -> ['nix', 'old']"""
    return list(dict.fromkeys(t for t in (" ".join(x.split()).lower() for x in text.split(",")) if t))


def like(v):
    return re.sub(r"([%_\\])", r"\\\1", v)


FLAGS = ("star", "later", "unread", "dead", "failed", "video")


def parse(text):
    """A search box's text: words, and filters like tag:x site:y cat:"two words" is:star|later|unread|dead|failed."""
    q = {"text": ""}
    words = []
    text = text.replace("\0", " ")  # SQLite takes it for the end
    for key, quoted, val, word in re.findall(r'\b(tag|site|cat|is|dead):(?:"([^"]*)"?|(\S+))|(\S+)', text):
        v = (quoted or val).strip()
        if word or not v:
            words += [word] if word else []
        elif key == "dead":
            q["dead"] = v != "no"
        elif key == "is":
            v = {"starred": "star", "favourite": "star", "broken": "dead", "gone": "dead", "unopened": "unread"}.get(v.lower(), v.lower())
            if v in FLAGS:  # half typed or no such thing: not a filter
                q[v] = True
        else:
            q[key] = v
    q["text"] = " ".join(words)
    return q


def symbols(text):
    """Words like c++ or c#: a letter or two and + or #. The index drops the signs, so they would find every page with a c."""
    return [w for w in text.split() if re.search(r"[+#]", w) and len(re.findall(r"\w", w)) < 3]


def fts_words(text):
    return ['"' + w.replace('"', '""') + '"' for w in text.split() if re.search(r"\w", w) and w not in symbols(w)]


def fts(text):
    """A safe MATCH: every word quoted, the last one also as the start of a word (you may still be typing it). Only in
    the short fields: in page text cow* finds "Cowork". A last word of one letter is only the start of a word in title and tags: as
    a whole word it is in the text of most pages."""
    w = fts_words(text)
    if not w:
        return ""
    last = f"({w[-1]} OR {{title tags category url}} : {w[-1]}*)" if len(re.findall(r"\w", w[-1])) > 1 else f"{{title tags}} : {w[-1]}*"
    return " AND ".join(w[:-1] + [last])


def where(q):
    """SQL conditions and their values for a query's filters (section: links | videos | later)."""
    sql, val = ["links.deleted_at=0"], []
    if q.get("tag"):
        sql.append("(','||links.tags||',') LIKE ? ESCAPE '\\'")
        val.append(f"%,{like(q['tag'].lower())},%")
    if q.get("site"):
        s = q["site"].lower().removeprefix("www.")
        sql.append("(links.host=? OR links.host LIKE ? ESCAPE '\\')")
        val += [s, "%." + like(s)]
    if q.get("category") is not None:  # picked: exactly this one, "" = none
        sql.append("links.category=? COLLATE NOCASE")
        val.append(q["category"])
    if q.get("cat") == "none":
        sql.append("links.category=''")
    elif q.get("cat"):  # typed: a part of the name will do
        sql.append("links.category LIKE ? ESCAPE '\\'")
        val.append(f"%{like(q['cat'])}%")
    if "dead" in q:
        sql.append(f"links.dead={int(q['dead'])}")
    for k, cond in (("star", "links.starred=1"), ("later", "links.later=1"), ("unread", "links.opened=0"), ("failed", "links.fetch_status='failed'"),
                    ("video", VIDEO)):
        if q.get(k):
            sql.append(cond)
    sec = q.get("section")
    if sec:
        sql.append({"links": "NOT " + VIDEO, "videos": VIDEO, "later": "links.later=1"}[sec])
    return " AND ".join(sql), val


def fuse(*lists, k=60):
    """Reciprocal rank fusion; on a tie the order of the earlier list."""
    score = {}
    for ids in lists:
        for r, i in enumerate(ids):
            score[i] = score.get(i, 0) + 1 / (k + r + 1)
    return sorted(score, key=lambda i: -score[i])


def vote(near):
    """The category most of a link's neighbours have: [(category, closeness)]; "" unless VOTES close ones agree."""
    votes = {}
    for cat, s in near:
        if cat and s >= VOTE_FLOOR:
            votes.setdefault(cat, []).append(s)
    good = [(sum(v), c) for c, v in votes.items() if len(v) >= VOTES]
    return max(good)[1] if good else ""


class Vectors:
    """ponytail: a plain scan (7 ms for 500 links); an index, or numpy, when there are tens of thousands."""

    def __init__(self, store):
        self.store, self.v, self.seen = store, {}, -1

    def refresh(self):
        for i, blob, t in self.store.db.execute("SELECT id, embedding, embedded_at FROM links WHERE embedding IS NOT NULL AND embedded_at>=?", (self.seen,)):
            a = array.array("f")
            a.frombytes(blob)
            self.v[i] = a.tolist()
            self.seen = max(self.seen, t)

    def near(self, vec, n=400, without=None, among=None):
        """[(closeness, id)], best first."""
        all_ = [(math.sumprod(vec, v), i) for i, v in self.v.items() if i != without and len(v) == len(vec) and (among is None or i in among)]
        return sorted(all_, reverse=True)[:n]


class Store:
    def __init__(self, data=DATA):
        os.makedirs(data, mode=0o700, exist_ok=True)
        self.data = data
        self.db = sqlite3.connect(os.path.join(data, "bkmarker.db"), timeout=15, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        have = {r["name"] for r in self.db.execute("PRAGMA table_info(links)")}
        for name, kind in ADDED.items():
            if name not in have:
                try:
                    self.db.execute(f"ALTER TABLE links ADD COLUMN {name} {kind}")
                except sqlite3.OperationalError as e:  # another bkmarker added it just now
                    if "duplicate column" not in str(e):
                        raise
        if self.one("SELECT 1 FROM links WHERE deleted_at>0 AND deleted_at<?", time.time() - TRASH_DAYS * 86400):
            self.db.execute("DELETE FROM links WHERE deleted_at>0 AND deleted_at<?", (time.time() - TRASH_DAYS * 86400,))
        self.vec = Vectors(self)

    # ------------------------------------------------------------- reading --
    def one(self, sql, *val):
        r = self.db.execute(sql, val).fetchone()
        return r[0] if r else None

    def rows(self, sql, *val):
        return [dict(r) for r in self.db.execute(f"SELECT {ROW} FROM links {sql}", val)]

    def get(self, i):
        """A link with its page text, or None."""
        r = self.db.execute(f"SELECT {ROW}, body FROM links WHERE id=?", (i,)).fetchone()
        return dict(r) if r else None

    def many(self, ids):
        ids = list(ids)
        got = {r["id"]: r for r in self.rows(f"WHERE id IN ({','.join(str(int(i)) for i in ids)})")}
        return [got[i] for i in ids if i in got]

    def by_url(self, url):
        return self.one("SELECT id FROM links WHERE url=? AND deleted_at=0", url)

    def meta(self, key, default=""):
        v = self.one("SELECT value FROM meta WHERE key=?", key)
        return default if v is None else v

    def set_meta(self, key, value):
        self.db.execute("INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

    def version(self):
        """Changes when another process wrote."""
        return self.one("PRAGMA data_version")

    def queued(self):
        """The SQL for what can be read now."""
        return QUEUED_NOW if int(self.meta("archive_until", "0")) > time.time() else QUEUED

    def counts(self):
        r = self.db.execute(f"""SELECT COUNT(*) total, COALESCE(SUM({VIDEO}),0) videos, COALESCE(SUM(later),0) later, COALESCE(SUM(starred),0) starred,
            COALESCE(SUM(category=''),0) unsorted, COALESCE(SUM(dead),0) dead, COALESCE(SUM(fetch_status='failed'),0) failed,
            COALESCE(SUM(fetch_status='limited'),0) limited, COALESCE(SUM({self.queued()}),0) fetching,
            COALESCE(SUM({QUEUED}),0)-COALESCE(SUM({self.queued()}),0) archive_waits, COALESCE(SUM({UNINDEXED}),0) indexing,
            COALESCE(SUM(opened=0),0) unread, COALESCE(MAX(checked_at),0) checked FROM links WHERE deleted_at=0""", (MODEL,)).fetchone()
        return dict(r) | {"trash": self.one("SELECT COUNT(*) FROM links WHERE deleted_at>0")}

    def categories(self, section=None):
        """[(name, how many)], by name."""
        w, val = where({"section": section})
        return [tuple(r) for r in self.db.execute(f"SELECT MIN(category), COUNT(*) FROM links WHERE {w} AND category<>'' "
                                                  "GROUP BY category COLLATE NOCASE ORDER BY category COLLATE NOCASE", val)]

    def tags(self):
        """[(tag, how many)], most used first."""
        n = {}
        for (t,) in self.db.execute("SELECT tags FROM links WHERE tags<>'' AND deleted_at=0"):
            for x in t.split(","):
                n[x] = n.get(x, 0) + 1
        return sorted(n.items(), key=lambda kv: (-kv[1], kv[0]))

    def search(self, q, vec=None, sort="", limit=5000):
        """Links for a parsed query: words and, with the query's vector, meaning; without words everything the filters allow."""
        w, val = where(q)
        if not q["text"]:
            return self.rows(f"WHERE {w} ORDER BY {SORTS.get(sort, SORTS['newest'])} LIMIT ?", *val, limit)
        match = fts(q["text"])
        sym = symbols(q["text"])
        like_sym = "".join(" AND (links.title LIKE ? ESCAPE '\\' OR links.tags LIKE ? ESCAPE '\\' OR links.notes LIKE ? ESCAPE '\\')" for _ in sym)
        val_sym = [f"%{like(x)}%" for x in sym for _ in range(3)]
        if match:
            words = [r[0] for r in self.db.execute(
                f"SELECT links.id FROM links_fts JOIN links ON links.id=links_fts.rowid WHERE links_fts MATCH ? AND {w}{like_sym} "
                "ORDER BY bm25(links_fts,10.0,4.0,8.0,4.0,2.0,1.0,8.0) LIMIT 200", (match, *val, *val_sym))]  # title, description, tags, notes, url, body, category
        else:
            words = [r[0] for r in self.db.execute(f"SELECT links.id FROM links WHERE {w}{like_sym} ORDER BY added_at DESC LIMIT 200", (*val, *val_sym))] if sym else []
        meaning = []
        if vec:
            self.vec.refresh()
            # filter first, then cut: a better match in another category must not push out the ones in this one. But the best match
            # may well be a video while you look at links: then what is far from it is no match
            fits = lambda q: (lambda w, val: {r[0] for r in self.db.execute(f"SELECT id FROM links WHERE {w}", val)})(*where(q))  # noqa: E731
            near = self.vec.near(vec, 200, among=fits(q | {"section": None}))
            here = fits(q)
            if words or (near and near[0][0] >= NO_WORDS):
                meaning = [i for s, i in near if i in here and s >= FLOOR and s >= near[0][0] - MARGIN]
        ids = fuse(words or [], meaning)
        if sort in SORTS:
            rows = self.rows(f"WHERE id IN ({','.join(map(str, ids))}) ORDER BY {SORTS[sort]}")
        else:
            rows = self.many(ids)
        hits = self.hits(match, [r["id"] for r in rows if r["id"] in set(words)][:40]) if words and match else {}
        for r in rows:
            r["hit"] = hits.get(r["id"], "")
        return rows

    def hits(self, match, ids):
        """{id: the place in a note or the page's text that has the words, they themselves between char 1 and char 2}. Only for the first ones:
        it reads the whole text."""
        out = {}
        for i, note, body in self.db.execute("SELECT rowid, snippet(links_fts,3,char(1),char(2),'…',16), snippet(links_fts,5,char(1),char(2),'…',16) FROM links_fts "
                                             f"WHERE links_fts MATCH ? AND rowid IN ({','.join(map(str, ids))})", (match,)):
            hit = next((x for x in (note, body) if "\1" in (x or "")), "")
            if hit:
                out[i] = " ".join(hit.split())
        return out

    def for_question(self, text, vec=None, n=18):
        """The links worth showing Claude for a question: closest in meaning, and any that share its words."""
        w = [x for x in fts_words(re.sub(r"[^\w\s-]", " ", text)) if len(x) > 5]
        words = [r[0] for r in self.db.execute("SELECT links.id FROM links_fts JOIN links ON links.id=links_fts.rowid WHERE links_fts MATCH ? AND "
                                               "links.deleted_at=0 ORDER BY bm25(links_fts,10.0,4.0,8.0,4.0,2.0,1.0,8.0) LIMIT ?", (" OR ".join(w), n))] if w else []
        meaning = []
        if vec:
            self.vec.refresh()
            meaning = [i for _s, i in self.vec.near(vec, n, among={r[0] for r in self.db.execute("SELECT id FROM links WHERE deleted_at=0")})]
        return [self.get(i) for i in fuse(meaning, words)[:n]]

    def related(self, i, n=8, among=None):
        """(the links most like this one, the category they suggest). among: the ids of the live links, when asking for many."""
        self.vec.refresh()
        v = self.vec.v.get(i)
        if not v:
            return [], ""
        near = self.vec.near(v, n, i, among=among or {r[0] for r in self.db.execute("SELECT id FROM links WHERE deleted_at=0")})
        score = {j: s for s, j in near}
        rows = self.many(score)
        return rows, vote([(r["category"], score[r["id"]]) for r in rows])

    def duplicates(self):
        """Groups of links that are the same page: the same address but for http/www/index.html. Safe to join in one go."""
        at = {}
        for r in self.rows("WHERE deleted_at=0 ORDER BY added_at, id"):
            at.setdefault(same_key(r["url"]), []).append(r)
        return [g for g in at.values() if len(g) > 1]

    def same_title(self):
        """Groups of links with the same title on one site, which are not already a group of duplicates. Only a guess: docs sites give many
        pages one title, so these are never joined in bulk."""
        at = {}
        for r in self.rows("WHERE deleted_at=0 ORDER BY added_at, id"):
            if len(r["title"]) > 11 and r["fetch_status"] == "ok":
                at.setdefault((r["host"], r["title"].lower()), []).append(r)
        return [g for g in at.values() if len(g) > 1 and len({same_key(r["url"]) for r in g}) > 1]

    # ------------------------------------------------------------ changing --
    def add(self, items, source="paste"):
        """Save links: dicts with url, and any of title, tags, category, notes, later, starred, added_at, summary, opened, opened_at, gh (facts from GitHub). A known link
        gets the new tags, and a category if it had none; one in the trash comes back. -> (new ids, known ids)"""
        new, known = [], []
        self.db.execute("BEGIN IMMEDIATE")
        try:
            for it in items:
                url = normalize(it.get("url") or "")
                if not url:
                    continue
                tags = tags_of((it.get("tags") or "") + (",video" if youtube_id(url) else ""))
                cat = self.spelled(it.get("category") or "")
                old = self.db.execute("SELECT id, tags FROM links WHERE url=?", (url,)).fetchone()
                if old:
                    merged = ",".join(dict.fromkeys(tags_of(old["tags"]) + tags))
                    self.db.execute("UPDATE links SET tags=?, category=CASE WHEN category='' THEN ? ELSE category END, deleted_at=0, later=MAX(later,?) WHERE id=?",
                                    (merged, cat, int(bool(it.get("later"))), old["id"]))
                    known.append(old["id"])
                    continue
                g = it.get("gh") or {}
                cur = self.db.execute(
                    "INSERT INTO links(url,host,title,description,tags,category,notes,source,added_at,later,starred,fetch_status,gh_stars,gh_language,gh_pushed_at,gh_topics,"
                    "summary,opened,opened_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (url, host_of(url), " ".join((it.get("title") or "").split()), g.get("description", ""), ",".join(tags), cat, it.get("notes") or "",
                     it.get("source") or source, int(it.get("added_at") or time.time()), int(bool(it.get("later"))), int(bool(it.get("starred"))),
                     "readme" if g else "pending", g.get("stars", -1), g.get("language", ""), g.get("pushed", ""), g.get("topics", ""),
                     it.get("summary") or "", int(it.get("opened") or 0), int(it.get("opened_at") or 0)))
                new.append(cur.lastrowid)
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return new, known

    def spelled(self, cat):
        """The spelling a category already has, so that "dev" joins "Dev"."""
        cat = " ".join(cat.split())
        return cat and (self.one("SELECT category FROM links WHERE category=? COLLATE NOCASE LIMIT 1", cat) or cat)

    def edit(self, i, **f):
        """Change a link's title, tags, notes, category, summary, starred, later."""
        if "tags" in f:
            f["tags"] = ",".join(tags_of(f["tags"]))
        if "category" in f:
            f["category"] = self.spelled(f["category"])
        assert set(f) <= {"title", "tags", "notes", "category", "summary", "starred", "later"}
        again = ", embed_model=''" if set(f) & {"title", "tags", "notes", "category"} else ""  # its vector is made of these
        self.db.execute(f"UPDATE links SET {', '.join(k + '=?' for k in f)}{again} WHERE id=?", (*f.values(), i))

    def rename_category(self, old, new):
        """"" as the new name: the links have none then. An existing name: the two become one."""
        self.db.execute("UPDATE links SET category=?, embed_model='' WHERE category=? COLLATE NOCASE", (
            " ".join(new.split()) if new.lower() == old.lower() else self.spelled(new), old))

    def rename_tag(self, old, new):
        for i, t in self.db.execute("SELECT id, tags FROM links WHERE (','||tags||',') LIKE ? ESCAPE '\\'", (f"%,{like(old)},%",)).fetchall():
            self.edit(i, tags=",".join(new if x == old else x for x in t.split(",")))

    def snapshot(self, ids, fields=MINE):
        """These fields of these links as they are now, for put_back: only what is about to change, or taking it back would also
        take what you wrote into the others since."""
        return [{k: r[k] for k in ("id", *fields)} for r in self.many(ids)]

    def put_back(self, rows):
        for r in rows:
            f = [k for k in r if k in MINE]
            self.db.execute(f"UPDATE links SET {', '.join(k + '=:' + k for k in f)}, embed_model='' WHERE id=:id", r)

    def trash(self, ids):
        self.db.executemany("UPDATE links SET deleted_at=? WHERE id=?", [(int(time.time()), i) for i in ids])

    def restore(self, ids):
        self.db.executemany("UPDATE links SET deleted_at=0 WHERE id=?", [(i,) for i in ids])

    def empty_trash(self):
        self.db.execute("DELETE FROM links WHERE deleted_at>0")

    def merge(self, ids):
        """Keep the first link, with the tags and notes of the others, which go to the trash."""
        rows = self.many(ids)
        keep = rows[0]
        self.edit(keep["id"], tags=",".join(r["tags"] for r in rows), notes="\n".join(dict.fromkeys(r["notes"] for r in rows if r["notes"])),
                  category=next((r["category"] for r in rows if r["category"]), ""),
                  starred=max(r["starred"] for r in rows), later=max(r["later"] for r in rows))
        self.trash([r["id"] for r in rows[1:]])

    def again(self, ids=None, how="pending"):
        """Read these pages again (None: every one that failed). how: archive = their archived copies."""
        if ids is None:
            self.db.execute("UPDATE links SET fetch_status=? WHERE fetch_status='failed' AND deleted_at=0", (how,))
        else:
            self.db.executemany("UPDATE links SET fetch_status=? WHERE id=?", [(how, i) for i in ids])

    def open(self, link):
        """In the browser, counted; what you read is no longer for later only when you say so."""
        if link["url"].startswith(("http://", "https://")):
            subprocess.Popen(["xdg-open", link["url"]], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.db.execute("UPDATE links SET opened=opened+1, opened_at=? WHERE id=?", (int(time.time()), link["id"]))

    # ------------------------------------------------------- for work.py --
    def fetched(self, i, d):
        """What reading a page gave. A title you or an import gave stays; what was found before stays if this found nothing."""
        self.db.execute("""UPDATE links SET title=CASE WHEN title='' THEN ? ELSE title END, description=CASE WHEN ?='' THEN description ELSE ? END,
            body=CASE WHEN ?='' THEN body ELSE ? END, fetch_status=?, http_status=?, dead=CASE WHEN ? THEN 0 ELSE dead END,
            archived=CASE WHEN ?='ok' THEN ? ELSE archived END, embed_model='' WHERE id=?""",
                        (d.get("title", ""), d.get("description", ""), d.get("description", ""), d.get("body", ""), d.get("body", ""),
                         d["status"], d.get("http", 0), d["status"] == "ok" and not d.get("archived"), d["status"], int(d.get("archived", 0)), i))
        g, v = d.get("gh"), d.get("video")
        if g:
            self.db.execute("UPDATE links SET gh_stars=?, gh_language=?, gh_pushed_at=?, gh_topics=? WHERE id=?", (g["stars"], g["language"], g["pushed"], g["topics"], i))
        if v:
            self.db.execute("UPDATE links SET video_channel=?, video_published=?, video_seconds=? WHERE id=?", (v["channel"], v["published"], v["seconds"], i))

    def embedded(self, i, vec):
        """vec None: tried, nothing came: do not try for ever."""
        self.db.execute("UPDATE links SET embedding=?, embed_model=?, embedded_at=? WHERE id=?", (array.array("f", vec).tobytes() if vec else None, MODEL, time.time(), i))
