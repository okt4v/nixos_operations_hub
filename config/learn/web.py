#!/usr/bin/env python3
"""web.py [port] — the phone review page for learn (learn serve here, learn deploy on a server).

Standard library only. It hands the phone a batch of due cards; the phone reviews them on its own and keeps the
ratings (with their times) until it reaches the server again, so it works on the bus without signal. Reviews go
to the same append-only logs as on the laptop (.log/reviews-<LEARN_DEVICE>.jsonl), so `learn sync` merges them.
With LEARN_TOKEN set, every request needs it (?k=<token> once; a cookie keeps it). Plain HTTP: keep it on your
tailnet. Over HTTPS (`tailscale serve`) the page itself also opens without a connection (a service worker).
"""

import hmac
import http.cookies
import http.server
import json
import mimetypes
import os
import sys
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import learn as L  # noqa: E402

TOKEN = os.environ.get("LEARN_TOKEN", "")

SW = r"""const C = "learn-v4";
self.addEventListener("install", e => { self.skipWaiting(); e.waitUntil(caches.open(C).then(c => c.addAll(["./",
  "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css",
  "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js",
  "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"]).catch(() => {}))) });
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== C).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok || r.type === "opaque") { const copy = r.clone(); caches.open(C).then(c => c.put(e.request, copy)); } return r; })
    .catch(() => caches.match(e.request).then(r => r || (u.pathname.endsWith("/img") ? undefined : caches.match(e.request, { ignoreSearch: true })))));
});"""

MANIFEST = json.dumps({"name": "learn", "short_name": "learn", "start_url": "./", "display": "standalone",
                       "background_color": "#111111", "theme_color": "#111111", "icons": []})

PAGE = r"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#111"><meta name="apple-mobile-web-app-capable" content="yes">
<link rel="manifest" href="manifest.json"><title>learn</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>
<style>
:root{--bg:#111;--fg:#e8e8e8;--mute:#888;--acc:#f0a020;--ok:#3c3;--bad:#e44;--card:#1c1c1c;--line:#333}
@media (prefers-color-scheme:light){:root{--bg:#f6f6f4;--fg:#1a1a1a;--mute:#777;--card:#fff;--line:#ddd}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.45 system-ui,sans-serif;
min-height:100dvh;display:flex;flex-direction:column;padding:env(safe-area-inset-top) 16px env(safe-area-inset-bottom)}
header{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:12px 0;color:var(--mute);font-size:14px}
select{background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:6px;font-size:14px;max-width:45vw}
main{flex:1;display:flex;flex-direction:column;gap:14px}
.crumb{color:var(--mute);font-size:13px}.front{font-size:21px;font-weight:600;white-space:pre-wrap}
.back{white-space:pre-wrap;border-top:1px solid var(--line);padding-top:14px;display:none}
.card{background:var(--card);border-radius:14px;padding:18px;display:flex;flex-direction:column;gap:12px}
textarea,input{width:100%;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:10px;padding:10px;font:inherit}
textarea{min-height:110px}
.img{position:relative;display:none}.img img{width:100%;display:block;border-radius:8px}
.box{position:absolute;background:#9a9a9a;border-radius:3px}.box.ask{background:var(--acc)}
.bar{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;padding:12px 0 18px}
button{font:inherit;border:0;border-radius:12px;padding:16px 4px;background:var(--card);color:var(--fg)}
button small{display:block;color:var(--mute);font-size:12px}button.pick{outline:2px solid var(--acc)}
.show{grid-column:span 4;background:var(--acc);color:#111;font-weight:600}.conf{padding:10px 4px;font-size:14px}
.g1{color:var(--bad)}.g4{color:var(--ok)}.done{text-align:center;color:var(--mute);margin-top:30vh}
#net{font-size:12px}.mark{font-size:14px}
</style></head><body>
<header><span id="stat">…</span><span id="net"></span><button id="undo" class="conf" style="padding:6px 10px;display:none" title="die letzte Bewertung zurücknehmen">↶</button><select id="where"><option value="">alle Fächer</option></select></header>
<main><div class="card" id="card"><div class="crumb" id="crumb"></div><div class="front" id="front"></div>
<div class="img" id="img"></div>
<textarea id="say" placeholder="in eigenen Worten, dann aufdecken" style="display:none"></textarea>
<input id="typed" placeholder="Antwort tippen, Enter" style="display:none" autocomplete="off" autocapitalize="off">
<div class="mark" id="mark"></div><div class="back" id="back"></div></div></main>
<div class="bar" id="bar"></div>
<script>
const $=s=>document.querySelector(s), K="learn-pending", Q="learn-batch", C="learn-v4";
let queue=[], cur=null, t0=0, conf=0, sugg=0, streak=0, due=0, last=null, busy=false;
const sending=new Set(), key=x=>x.id+"|"+x.t+"|"+(x.undo??"");
const math=el=>window.renderMathInElement&&renderMathInElement(el,{delimiters:[{left:"$$",right:"$$",display:true},{left:"$",right:"$",display:false}],throwOnError:false});
const pending=()=>{try{return JSON.parse(localStorage.getItem(K)||"[]")}catch(e){return[]}};
const setPending=p=>{try{localStorage.setItem(K,JSON.stringify(p))}catch(e){}};
const fold=s=>s.normalize("NFD").replace(/[̀-ͯ]/g,"").toLowerCase().replace(/\s+/g,"");
function typedMark(a,right){const opts=[right.trim(),...right.split(/\s*[;/]\s*/).filter(o=>o&&!(/^\d+$/.test(o)&&right.includes("/")))];a=a.trim().replace(/\s+/g," ");
 if(opts.some(o=>o===a))return 3;if(opts.some(o=>fold(o)===fold(a)))return 2;return 1}
// one request at a time; what was sent is removed by what it is, never by count (grades given meanwhile stay)
async function sync(){if(busy)return true;busy=true;
 try{for(;;){const p=pending().slice(0,200);if(!p.length)return true;p.forEach(x=>sending.add(key(x)));
  try{const r=await fetch("api/rate-batch",{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({items:p})});
   if(!r.ok)return false;const done=new Set(p.map(key));setPending(pending().filter(x=>!done.has(key(x))))}
  catch(e){return false}finally{p.forEach(x=>sending.delete(key(x)))}}}
 finally{busy=false;net()}}
function doneIds(){const s=new Set();pending().forEach(x=>x.undo!=null?s.delete(x.id):s.add(x.id));return s}
function saveQ(){try{localStorage.setItem(Q,JSON.stringify({cards:[cur,...queue].filter(Boolean),streak}))}catch(e){}}
// pictures of image cards once, for the bus: into the page's cache, else the browser's own
function pictures(cs){cs.filter(c=>c.kind==="image").forEach(c=>{const u="img?p="+encodeURIComponent(c.imgrel);
 if(window.caches)caches.open(C).then(k=>k.match(u).then(r=>r||k.add(u))).catch(()=>{});else fetch(u).catch(()=>{})})}
function net(){const n=pending().length;$("#net").textContent=n?`${n} warten auf Sync`:"";$("#net").style.color=n?"var(--acc)":""}
async function load(){
 try{const r=await fetch("api/batch?where="+encodeURIComponent($("#where").value));if(!r.ok)throw 0;const d=await r.json();
  const done=doneIds();queue=d.cards.filter(c=>!done.has(c.id));streak=d.streak;pictures(queue);
  try{localStorage.setItem(Q,JSON.stringify({cards:queue,streak}))}catch(e){}}
 catch(e){try{const d=JSON.parse(localStorage.getItem(Q)||"{}");const done=doneIds();
  queue=(d.cards||[]).filter(c=>!done.has(c.id));streak=d.streak||0}catch(e2){queue=[]}}
 next()}
function bar(state){const b=$("#bar");b.innerHTML="";
 if(state==="ask"){[["unsicher",1],["eher",2],["sicher",3]].forEach(([n,c])=>{const x=document.createElement("button");x.className="conf";
   x.textContent=n;x.onclick=()=>{conf=c;reveal()};b.append(x)});
  const s=document.createElement("button");s.className="conf";s.textContent="zeigen";s.onclick=()=>reveal();b.append(s);return}
 if(state==="typed"){const s=document.createElement("button");s.className="show";s.textContent="prüfen";s.onclick=()=>checkTyped();b.append(s);return}
 [["1","nochmal"],["2","schwer"],["3","gut"],["4","leicht"]].forEach(([g,n])=>{const x=document.createElement("button");
  x.className="g"+g+(sugg==+g?" pick":"");x.innerHTML=n+"<small>"+g+"</small>";x.onclick=()=>rate(+g);b.append(x)})}
function next(){cur=queue.shift();conf=0;sugg=0;$("#mark").textContent="";saveQ();$("#undo").style.display=last?"":"none";
 $("#stat").textContent=`${queue.length+(cur?1:0)} übrig · Serie ${streak}`;
 if(!cur){$("#card").style.display="none";$("#bar").innerHTML='<div class="done" style="grid-column:span 4">Fertig für jetzt ✓</div>';sync();return}
 $("#card").style.display="flex";
 $("#crumb").textContent=cur.subject+" › "+cur.topic+(cur.section?" › "+cur.section:"");
 const im=$("#img");im.innerHTML="";im.style.display="none";
 if(cur.kind==="image"){$("#front").textContent="Was ist unter dem orangen Feld?";im.style.display="block";
  const i=document.createElement("img");i.src="img?p="+encodeURIComponent(cur.imgrel);im.append(i);
  (cur.boxes||[]).forEach(b=>{const d=document.createElement("div");d.className="box"+(b.join()==cur.box.join()?" ask":"");
   Object.assign(d.style,{left:b[0]*100+"%",top:b[1]*100+"%",width:b[2]*100+"%",height:b[3]*100+"%"});im.append(d)})}
 else $("#front").textContent=cur.front;
 $("#back").textContent=cur.back;$("#back").style.display="none";
 $("#say").style.display=cur.kind==="explain"?"block":"none";$("#say").value="";
 $("#typed").style.display=cur.kind==="typed"?"block":"none";$("#typed").value="";
 math($("#card"));t0=Date.now();
 if(cur.kind==="typed"){bar("typed");setTimeout(()=>$("#typed").focus(),50)}else bar("ask")}
function checkTyped(){const a=$("#typed").value;sugg=typedMark(a,cur.back);
 $("#mark").textContent=sugg===3?"✓ richtig":sugg===2?"≈ fast (Akzente)":"✗ "+(a||"–");reveal()}
function reveal(){if(cur.kind==="image"){$(".box.ask")&&($(".box.ask").style.background="transparent")}
 $("#back").style.display="block";bar("rate")}
function rate(g){const it={id:cur.id,g,s:Math.round((Date.now()-t0)/1000),t:Date.now()/1000};if(conf)it.conf=conf;
 setPending(pending().concat([it]));net();last={card:cur,it};if(g===1)queue.splice(Math.min(queue.length,4),0,cur);next();sync()}
// the last grade taken back: still waiting here, it is dropped; on its way or sent, the server is told (as learn unrate)
function undo(){if(!last)return;const it=last.it,p=pending(),i=p.findIndex(x=>key(x)===key(it));
 if(i>=0&&!sending.has(key(it))){p.splice(i,1);setPending(p)}else setPending(p.concat([{id:it.id,undo:it.t,t:Date.now()/1000}]));
 if(it.g===1){const j=queue.indexOf(last.card);if(j>=0)queue.splice(j,1)}
 if(cur)queue.unshift(cur);queue.unshift(last.card);last=null;net();next();sync()}
$("#undo").onclick=undo;
document.addEventListener("keydown",e=>{if(!cur||e.ctrlKey||e.metaKey||e.altKey)return;if(/TEXTAREA|INPUT/.test(e.target.tagName)){if(e.key==="Enter"&&e.target.id==="typed"){e.preventDefault();checkTyped()}return}
 if(e.key===" "){e.preventDefault();reveal()}if(e.key==="u"||e.key==="Backspace"){e.preventDefault();undo()}if("1234".includes(e.key)&&$("#back").style.display==="block")rate(+e.key)});
$("#where").onchange=load;window.addEventListener("online",sync);setInterval(sync,30000);
fetch("api/subjects").then(r=>r.json()).then(s=>s.forEach(x=>{const o=document.createElement("option");o.value=x.name;o.textContent=`${x.name} (${x.due})`;$("#where").append(o)})).catch(()=>{});
if("serviceWorker" in navigator)navigator.serviceWorker.register("sw.js").catch(()=>{});
window.addEventListener("load",()=>{sync().then(load)});
</script></body></html>"""

FIELDS = ("id", "subject", "topic", "section", "kind", "front", "back", "box", "boxes")


class H(http.server.BaseHTTPRequestHandler):
    timeout = 30  # a connection that says nothing more does not hold a thread for ever

    def log_message(self, format, *args):  # quiet
        pass

    def authed(self, q):
        if not TOKEN:
            return True
        try:
            had = http.cookies.SimpleCookie(self.headers.get("Cookie") or "").get("lk")
        except http.cookies.CookieError:
            had = None
        return any(hmac.compare_digest(x.encode(), TOKEN.encode()) for x in (q.get("k", [""])[0], had.value if had else ""))

    def foreign(self):
        """A request some other website makes your browser send: grades come only from the page itself."""
        o = self.headers.get("Origin")
        return bool(o) and urllib.parse.urlparse(o).netloc != (self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "")

    def send(self, code, body, ctype="application/json", cookie=False, keep=False):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text", "application")) else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")  # the address may hold the token
        self.send_header("Cache-Control", "private, max-age=604800" if keep else "no-store")  # pictures may stay for the bus
        if cookie and TOKEN:
            self.send_header("Set-Cookie", f"lk={TOKEN}; Max-Age=31536000; Path=/; SameSite=Strict; HttpOnly")
        self.end_headers()
        self.wfile.write(data)

    def batch(self, where):
        L.NOW = time.time()
        due, new = L.queue(where)
        out = []
        for c in (due + new)[:200]:
            d = {k: c.get(k) for k in FIELDS if k in c}
            if c["kind"] == "image":
                d["imgrel"] = os.path.relpath(c["img"], L.ROOT)
            out.append(d)
        return json.dumps({"cards": out, "streak": L.progress()["streak"]}, ensure_ascii=False)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/manifest.json":
            return self.send(200, MANIFEST, "application/manifest+json")
        if not self.authed(q):
            return self.send(403, "no", "text/plain")
        if u.path == "/":
            return self.send(200, PAGE, "text/html", cookie=True)
        if u.path == "/sw.js":
            return self.send(200, SW, "text/javascript")
        if u.path == "/api/batch":
            L.NOW = time.time()
            return self.send(200, self.batch(q.get("where", [""])[0]))
        if u.path == "/img":  # image cards: only pictures under the learn folder (its settings and logs are no pictures)
            rel = q.get("p", [""])[0]
            path = os.path.realpath(os.path.join(L.ROOT, rel))
            kind = mimetypes.guess_type(path)[0] or ""
            if not path.startswith(os.path.realpath(L.ROOT) + os.sep) or not kind.startswith("image/") or not os.path.isfile(path):
                return self.send(404, "{}")
            with open(path, "rb") as f:
                return self.send(200, f.read(), kind, keep=True)
        if u.path == "/api/subjects":
            L.NOW = time.time()
            cards, st = L.all_cards(), L.states()
            out = []
            for s in L.subjects(every=True) + ["inbox"]:
                due, new = L.queue(s, cards, st)
                if due or new:
                    out.append({"name": s, "due": len(due) + len(new)})
            return self.send(200, json.dumps(out))
        self.send(404, "{}")

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if not self.authed(urllib.parse.parse_qs(u.query)):
            return self.send(403, "no", "text/plain")
        if self.foreign():
            return self.send(403, "no", "text/plain")
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 <= size <= 2_000_000:
                return self.send(413, "{}")
            body = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            return self.send(400, "{}")
        if u.path == "/api/rate-batch":
            items = body.get("items") if isinstance(body, dict) else None
            if not isinstance(items, list):
                return self.send(400, "{}")
            with LOCK:
                return self.send(200, json.dumps({"ok": rate_batch(items[:2000])}))
        self.send(400, "{}")


LOCK = threading.Lock()  # one batch at a time: two at once would both miss the other's grades


def rate_batch(items):
    """The phone's grades into the log. One sent twice (a lost answer, a second request) is kept once; an undo
    ({id, undo: the grade's t}) takes back that grade. Times are the phone's; one in the future counts as now (kept as "at")."""
    now, n = time.time(), 0
    have = {}  # (id, the phone's time) -> the logged time
    for r in L.read_log("reviews"):
        have[(r.get("id"), r.get("at", r.get("t")))] = r.get("t")
    gone = set()  # undone in this batch (read_log leaves out what was undone before, so it is not in have either)
    for it in items:
        try:
            cid, t = str(it["id"])[:20], round(float(it.get("t") or now), 1)
            if it.get("undo") is not None:
                was = have.get((cid, round(float(it["undo"]), 1)))
                if was is not None and (cid, was) not in gone:
                    L.log("reviews", {"id": cid, "undo": was})
                    gone.add((cid, was))
                    n += 1
                continue
            if it.get("g") not in (1, 2, 3, 4) or (cid, t) in have:
                continue
            rec = {"id": cid, "g": it["g"], "s": int(it.get("s") or 0)}
            if it.get("conf") in (1, 2, 3):
                rec["conf"] = it["conf"]
            at = min(t, now) if t > now - 60 * L.DAY else now
            if at != t:
                rec["at"] = t
            have[(cid, t)] = L.log("reviews", rec, t=at)["t"]
            n += 1
        except (KeyError, TypeError, ValueError):
            continue
    return n


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), H)
    print(f"learn: phone page on port {port} ({L.ROOT}){'' if TOKEN else ', no token (LEARN_TOKEN): anyone who reaches it can review'}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
