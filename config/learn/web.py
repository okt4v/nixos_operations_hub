#!/usr/bin/env python3
"""web.py [port] — the phone review page for learn (learn serve here, learn deploy on a server).

Standard library only. Reviews go to the same append-only logs as on the laptop
(.log/reviews-<LEARN_DEVICE>.jsonl), so `learn sync` merges them. With LEARN_TOKEN
set, every request needs it (?k=<token> once; a cookie keeps it). Keep it on
your tailnet: it is plain HTTP.
"""

import http.server
import json
import os
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import learn as L  # noqa: E402

TOKEN = os.environ.get("LEARN_TOKEN", "")

PAGE = r"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#111"><meta name="apple-mobile-web-app-capable" content="yes">
<title>learn</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>
<style>
:root{--bg:#111;--fg:#e8e8e8;--mute:#888;--acc:#f0a020;--ok:#3c3;--bad:#e44;--card:#1c1c1c}
@media (prefers-color-scheme:light){:root{--bg:#f6f6f4;--fg:#1a1a1a;--mute:#777;--card:#fff}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.45 system-ui,sans-serif;
min-height:100dvh;display:flex;flex-direction:column;padding:env(safe-area-inset-top) 16px env(safe-area-inset-bottom)}
header{display:flex;justify-content:space-between;align-items:center;padding:12px 0;color:var(--mute);font-size:14px}
select{background:var(--card);color:var(--fg);border:1px solid #333;border-radius:8px;padding:6px;font-size:14px}
main{flex:1;display:flex;flex-direction:column;gap:14px}
.crumb{color:var(--mute);font-size:13px}.front{font-size:21px;font-weight:600;white-space:pre-wrap}
.back{white-space:pre-wrap;border-top:1px solid #333;padding-top:14px;display:none}
.card{background:var(--card);border-radius:14px;padding:18px;display:flex;flex-direction:column;gap:12px}
textarea{width:100%;min-height:110px;background:var(--bg);color:var(--fg);border:1px solid #333;border-radius:10px;padding:10px;font:inherit}
.bar{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;padding:12px 0 18px}
button{font:inherit;border:0;border-radius:12px;padding:16px 4px;background:var(--card);color:var(--fg)}
button small{display:block;color:var(--mute);font-size:12px}
#show{grid-column:1/-1;background:var(--acc);color:#111;font-weight:600}
.g1{color:var(--bad)}.g4{color:var(--ok)}.done{text-align:center;color:var(--mute);margin-top:30vh}
</style></head><body>
<header><span id="stat">…</span><select id="where"><option value="">alle Fächer</option></select></header>
<main><div class="card" id="card"><div class="crumb" id="crumb"></div><div class="front" id="front"></div>
<textarea id="say" placeholder="in eigenen Worten erklären, dann aufdecken" style="display:none"></textarea>
<div class="back" id="back"></div></div></main>
<div class="bar" id="bar"><button id="show">aufdecken</button></div>
<script>
const $=s=>document.querySelector(s);let cur=null,t0=0;
const math=el=>window.renderMathInElement&&renderMathInElement(el,{delimiters:[{left:"$$",right:"$$",display:true},{left:"$",right:"$",display:false}],throwOnError:false});
async function api(p,body){const r=await fetch(p,body?{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify(body)}:{});return r.json()}
function bar(revealed){const b=$("#bar");b.innerHTML="";
 if(!revealed){const s=document.createElement("button");s.id="show";s.textContent="aufdecken";s.onclick=reveal;b.append(s);return}
 [["1","nochmal"],["2","schwer"],["3","gut"],["4","leicht"]].forEach(([g,n])=>{const x=document.createElement("button");
  x.className="g"+g;x.innerHTML=n+"<small>"+g+"</small>";x.onclick=()=>rate(+g);b.append(x)})}
function show(d){$("#stat").textContent=`${d.due} fällig · ${d.new} neu · Serie ${d.streak}`;cur=d.card;
 if(!cur){$("#card").innerHTML='<div class="done">Fertig für jetzt ✓</div>';$("#bar").innerHTML="";return}
 if(!$("#front")){location.reload();return}
 $("#crumb").textContent=cur.subject+" › "+cur.topic+(cur.section?" › "+cur.section:"");
 $("#front").textContent=cur.front;$("#back").textContent=cur.back;$("#back").style.display="none";
 $("#say").style.display=cur.kind==="explain"?"block":"none";$("#say").value="";math($("#card"));bar(false);t0=Date.now()}
function reveal(){$("#back").style.display="block";bar(true)}
async function rate(g){show(await api("api/rate",{id:cur.id,g,s:Math.round((Date.now()-t0)/1000),where:$("#where").value}))}
async function load(){show(await api("api/next?where="+encodeURIComponent($("#where").value)))}
document.addEventListener("keydown",e=>{if(e.target.tagName==="TEXTAREA")return;if(e.key===" "){e.preventDefault();reveal()}
 if("1234".includes(e.key)&&$("#back").style.display==="block")rate(+e.key)});
$("#where").onchange=load;
api("api/subjects").then(s=>{s.forEach(x=>{const o=document.createElement("option");o.value=x.name;o.textContent=`${x.name} (${x.due})`;$("#where").append(o)})});
window.addEventListener("load",load);
</script></body></html>"""


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # quiet
        pass

    def authed(self, q):
        if not TOKEN:
            return True
        if q.get("k", [""])[0] == TOKEN:
            return True
        return f"lk={TOKEN}" in (self.headers.get("Cookie") or "")

    def send(self, code, body, ctype="application/json", cookie=False):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if cookie and TOKEN:
            self.send_header("Set-Cookie", f"lk={TOKEN}; Max-Age=31536000; Path=/; SameSite=Strict; HttpOnly")
        self.end_headers()
        self.wfile.write(data)

    def nxt(self, where):
        L.NOW = time.time()
        due, new = L.queue(where)
        q = due + new
        pr = L.progress()
        card = {k: q[0][k] for k in ("id", "subject", "topic", "section", "kind", "front", "back")} if q else None
        return json.dumps({"card": card, "due": len(due), "new": len(new), "streak": pr["streak"]}, ensure_ascii=False)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if not self.authed(q):
            return self.send(403, "no", "text/plain")
        if u.path == "/":
            return self.send(200, PAGE, "text/html", cookie=True)
        if u.path == "/api/next":
            return self.send(200, self.nxt(q.get("where", [""])[0]))
        if u.path == "/api/subjects":
            L.NOW = time.time()
            cards, st = L.all_cards(), L.states()
            out = []
            for s in L.subjects() + ["inbox"]:
                due, new = L.queue(s, cards, st)
                if due or new:
                    out.append({"name": s, "due": len(due) + len(new)})
            return self.send(200, json.dumps(out))
        self.send(404, "{}")

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if not self.authed(urllib.parse.parse_qs(u.query)):
            return self.send(403, "no", "text/plain")
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if u.path == "/api/rate" and body.get("g") in (1, 2, 3, 4) and body.get("id"):
            L.log("reviews", {"id": str(body["id"])[:20], "g": body["g"], "s": int(body.get("s") or 0)})
            return self.send(200, self.nxt(body.get("where") or ""))
        self.send(400, "{}")


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), H)
    print(f"learn: phone page on port {port} ({L.ROOT}){'' if TOKEN else ', no token (LEARN_TOKEN): anyone who reaches it can review'}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
