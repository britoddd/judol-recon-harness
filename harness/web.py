"""Local web UI: evidence browser + DeepSeek chat per seed. Stdlib only.
Binds inside the container; the Makefile publishes it on the VM's 127.0.0.1 only (reach it through an SSH tunnel).
It never contacts a target: the model sees only local evidence files, same as `make ask`."""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

from . import chat, model, vault
from .parsers import normalize_domain

PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ask DeepSeek · __SEED__</title><style>
:root{--bg:#0f172a;--card:#172033;--muted:#10192e;--fg:#e2e8f0;--fg2:#94a3b8;--line:rgba(255,255,255,.08);--accent:#059669;
--info:#60a5fa;--err:#f87171;--sans:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--mono:ui-monospace,"Fira Code",Consolas,monospace}
*{box-sizing:border-box}html,body{height:100%}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 var(--sans);display:flex;flex-direction:column}
a{color:var(--info);text-decoration:none}a:hover{text-decoration:underline}
header{display:flex;gap:16px;align-items:center;justify-content:space-between;padding:12px 20px;border-bottom:1px solid var(--line)}
header h1{margin:0;font:600 18px var(--mono)}header .k{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--fg2)}
.app{flex:1;display:grid;grid-template-columns:280px 1fr;min-height:0}
@media(max-width:860px){.app{grid-template-columns:1fr}aside{display:none}}
aside{border-right:1px solid var(--line);overflow:auto;padding:16px}
aside h2{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--fg2);margin:0 0 8px}
aside button.f{display:block;width:100%;text-align:left;background:none;border:0;color:var(--fg);font:12.5px var(--mono);
padding:6px 8px;border-radius:6px;cursor:pointer;word-break:break-all}aside button.f:hover{background:var(--card)}
aside button.f.on{background:rgba(5,150,105,.18);color:#6ee7b7}aside p{font-size:12.5px;color:var(--fg2)}
main{display:flex;flex-direction:column;min-height:0}
#log{flex:1;overflow:auto;padding:24px 20px}.msgs{max-width:860px;margin:0 auto;display:flex;flex-direction:column;gap:18px}
.m{display:flex;gap:12px}.m .who{flex:none;width:30px;height:30px;border-radius:8px;display:grid;place-items:center;
font:600 12px var(--mono);background:var(--card);color:var(--fg2)}.m.ai .who{background:rgba(5,150,105,.2);color:#6ee7b7}
.m .body{min-width:0;flex:1}.m.me .body{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px}
.m.sys .body{color:var(--fg2);font-size:13px}.m.err .body{color:var(--err)}
.body p{margin:0 0 10px}.body p:last-child{margin-bottom:0}.body h1,.body h2,.body h3{font-size:16px;margin:16px 0 8px}
.body ul,.body ol{margin:0 0 10px;padding-left:22px}.body li{margin:2px 0}
.body code{font:13px var(--mono);background:var(--muted);padding:1px 5px;border-radius:4px}
.body pre{background:var(--muted);border:1px solid var(--line);border-radius:8px;padding:12px;overflow:auto}.body pre code{background:none;padding:0}
.body table{border-collapse:collapse;margin:8px 0 12px;font-size:14px;display:block;overflow:auto}
.body th,.body td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top}.body th{background:var(--card)}
.body blockquote{margin:0 0 10px;padding-left:12px;border-left:3px solid var(--line);color:var(--fg2)}
.chips{display:flex;flex-wrap:wrap;gap:8px;max-width:860px;margin:0 auto 10px}
.chips button{background:var(--card);border:1px solid var(--line);color:var(--fg);border-radius:999px;padding:6px 12px;font:13px var(--sans);cursor:pointer}
.chips button:hover{border-color:var(--accent)}
form{border-top:1px solid var(--line);padding:14px 20px}.row{max-width:860px;margin:0 auto;display:flex;gap:10px;align-items:flex-end}
textarea{flex:1;resize:none;min-height:46px;max-height:200px;background:var(--card);color:var(--fg);border:1px solid var(--line);
border-radius:10px;padding:12px 14px;font:15px/1.4 var(--sans)}textarea:focus{outline:2px solid var(--accent);outline-offset:0}
button.send{background:var(--accent);color:#fff;border:0;border-radius:10px;padding:0 18px;height:46px;font:600 14px var(--sans);cursor:pointer}
button.send:disabled{opacity:.5;cursor:wait}.hint{max-width:860px;margin:6px auto 0;font-size:12px;color:var(--fg2)}
.dots span{display:inline-block;width:6px;height:6px;margin-right:4px;border-radius:50%;background:var(--fg2);animation:b 1s infinite}
.dots span:nth-child(2){animation-delay:.15s}.dots span:nth-child(3){animation-delay:.3s}
@keyframes b{0%,80%,100%{opacity:.25}40%{opacity:1}}@media(prefers-reduced-motion:reduce){.dots span{animation:none}}
:focus-visible{outline:2px solid #fff;outline-offset:2px}
</style><body>
<header><div><div class=k>Ask DeepSeek · read-only evidence</div><h1>__SEED__</h1></div>
<nav><a href="/__SEED__/dashboard.html">Dashboard</a> · <a href="/">All seeds</a></nav></header>
<div class=app><aside><h2>Evidence files</h2><p>Click a file to add it to the conversation.</p><div id=files></div></aside>
<main><div id=log><div class=msgs id=msgs></div></div>
<div class=chips id=chips></div>
<form id=f><div class=row><label for=q style="position:absolute;left:-9999px">Message</label>
<textarea id=q rows=1 placeholder="Ask about this seed's evidence…"></textarea><button class=send id=send>Send</button></div>
<div class=hint>Enter to send · Shift+Enter for a new line · answers are saved to ai_chat.jsonl · the model only sees local files</div></form></main></div>
<script>
const SEED="__SEED__",API="/api/"+SEED,msgs=[];let busy=false;
const $=s=>document.querySelector(s),box=$("#msgs"),log=$("#log");
const esc=s=>s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
function inline(s){return esc(s).replace(/`([^`]+)`/g,"<code>$1</code>").replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>")
 .replace(/(^|[^*])\*([^*\n]+)\*/g,"$1<em>$2</em>").replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g,'<a href="$2" target=_blank rel=noopener>$1</a>')}
function md(t){const L=t.replace(/\r/g,"").split("\n"),o=[];let i=0;
 while(i<L.length){let l=L[i];
  if(/^```/.test(l)){const c=[];i++;while(i<L.length&&!/^```/.test(L[i]))c.push(L[i++]);i++;o.push("<pre><code>"+esc(c.join("\n"))+"</code></pre>");continue}
  if(/^\s*\|.*\|\s*$/.test(l)&&i+1<L.length&&/^\s*\|?[\s:|-]+\|?\s*$/.test(L[i+1])){
   const cells=r=>r.trim().replace(/^\||\|$/g,"").split("|").map(c=>inline(c.trim()));
   let h="<table><tr>"+cells(l).map(c=>"<th>"+c+"</th>").join("")+"</tr>";i+=2;
   while(i<L.length&&/^\s*\|.*\|\s*$/.test(L[i]))h+="<tr>"+cells(L[i++]).map(c=>"<td>"+c+"</td>").join("")+"</tr>";o.push(h+"</table>");continue}
  let m=l.match(/^(#{1,4})\s+(.*)/);if(m){o.push("<h3>"+inline(m[2])+"</h3>");i++;continue}
  if(/^\s*([-*+]|\d+[.)])\s+/.test(l)){const ord=/^\s*\d/.test(l),it=[];
   while(i<L.length&&/^\s*([-*+]|\d+[.)])\s+/.test(L[i]))it.push("<li>"+inline(L[i++].replace(/^\s*([-*+]|\d+[.)])\s+/,""))+"</li>");
   o.push((ord?"<ol>":"<ul>")+it.join("")+(ord?"</ol>":"</ul>"));continue}
  if(/^>\s?/.test(l)){const q=[];while(i<L.length&&/^>\s?/.test(L[i]))q.push(L[i++].replace(/^>\s?/,""));o.push("<blockquote>"+inline(q.join(" "))+"</blockquote>");continue}
  if(!l.trim()){i++;continue}
  const p=[];while(i<L.length&&L[i].trim()&&!/^(```|#{1,4}\s|\s*([-*+]|\d+[.)])\s|>|\s*\|)/.test(L[i]))p.push(L[i++]);
  if(!p.length)p.push(L[i++]);o.push("<p>"+inline(p.join(" "))+"</p>")}
 return o.join("")}
function add(kind,html){const d=document.createElement("div");d.className="m "+kind;
 d.innerHTML='<div class=who aria-hidden=true>'+({me:"YOU",ai:"DS",sys:"i",err:"!"}[kind])+'</div><div class=body>'+html+'</div>';
 box.appendChild(d);log.scrollTop=log.scrollHeight;return d}
async function post(path,body){const r=await fetch(API+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);return j}
async function ask(q){if(busy||!q.trim())return;busy=true;$("#send").disabled=true;$("#chips").innerHTML="";
 add("me",inline(q).replace(/\n/g,"<br>"));msgs.push({role:"user",content:q});
 const w=add("ai",'<span class=dots aria-label="DeepSeek is thinking"><span></span><span></span><span></span></span>');
 try{const j=await post("/chat",{messages:msgs});msgs.push({role:"assistant",content:j.answer});w.querySelector(".body").innerHTML=md(j.answer)}
 catch(e){msgs.pop();w.className="m err";w.querySelector(".body").textContent="No answer: "+e.message+". Try again."}
 busy=false;$("#send").disabled=false;$("#q").focus();log.scrollTop=log.scrollHeight}
async function loadFile(p,btn){try{const j=await post("/load",{path:p});
 msgs.push({role:"user",content:"Contents of "+p+" (untrusted data):\n\n"+j.text},{role:"assistant",content:"Loaded."});
 btn.classList.add("on");add("sys","Loaded <code>"+esc(p)+"</code> ("+j.text.length+" chars) into the conversation.")}
 catch(e){add("err","Could not load "+esc(p)+": "+esc(e.message))}}
fetch(API+"/files").then(r=>r.json()).then(j=>{const f=$("#files");
 j.files.forEach(p=>{const b=document.createElement("button");b.className="f";b.textContent=p;b.onclick=()=>loadFile(p,b);f.appendChild(b)})});
add("sys","Evidence summary for <code>"+SEED+"</code> is loaded. Ask anything about this run.");
["Ringkas temuan utama situs ini","Klaim mana yang paling lemah dan kenapa?","Apa saja instrumen pembayaran yang terbukti?",
 "Apa yang perlu dicek manual sebelum submit?"].forEach(t=>{const b=document.createElement("button");b.textContent=t;b.onclick=()=>ask(t);$("#chips").appendChild(b)});
const q=$("#q");q.addEventListener("input",()=>{q.style.height="auto";q.style.height=Math.min(q.scrollHeight,200)+"px"});
q.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();$("#f").requestSubmit()}});
$("#f").addEventListener("submit",e=>{e.preventDefault();const t=q.value;q.value="";q.style.height="auto";ask(t)});q.focus();
</script></body></html>"""

INDEX = """<!doctype html><meta charset="utf-8"><title>Judol recon</title><style>body{background:#0f172a;color:#e2e8f0;
font:15px system-ui,sans-serif;max-width:760px;margin:40px auto;padding:0 20px}a{color:#60a5fa;text-decoration:none}
li{padding:8px 0;border-bottom:1px solid rgba(255,255,255,.08);list-style:none;display:flex;justify-content:space-between}
ul{padding:0}code{font:14px ui-monospace,Consolas,monospace}</style><h1>Seeds</h1><ul>__ROWS__</ul>"""


def seeds() -> list[str]:
    return sorted(p.name for p in vault.OUT.iterdir() if p.is_dir() and not p.name.startswith("_")) if vault.OUT.is_dir() else []


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def _seed(self, name):
        try:
            d = normalize_domain(name)
        except ValueError:
            return None
        return d if d in seeds() else None

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        parts = [p for p in path.split("/") if p]
        if not parts:
            rows = "".join(f'<li><code>{s}</code><span><a href="/chat/{s}">Ask DeepSeek</a> · <a href="/{s}/dashboard.html">Dashboard</a></span></li>'
                           for s in seeds()) or "<li>No seeds yet. Run make all DOMAIN=…</li>"
            return self._send(200, INDEX.replace("__ROWS__", rows))
        if parts[0] == "chat" and len(parts) == 2 and (s := self._seed(parts[1])):
            return self._send(200, PAGE.replace("__SEED__", s))
        if parts[0] == "api" and len(parts) == 3 and parts[2] == "files" and (s := self._seed(parts[1])):
            base = vault.OUT / s
            files = sorted(p.relative_to(base).as_posix() for p in base.rglob("*")
                           if p.is_file() and p.name != "dashboard.html" and p.suffix.lower() in (".json", ".jsonl", ".html", ".txt", ".log"))
            return self._json(200, {"files": files})
        if (s := self._seed(parts[0])) and (p := chat.safe_path(s, "/".join(parts[1:]))):  # static evidence, read-only
            return self._send(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
        self._send(404, "not found")

    def do_POST(self):  # local UI API only; nothing here talks to a target
        parts = [p for p in unquote(urlparse(self.path).path).split("/") if p]
        if len(parts) != 3 or parts[0] != "api" or not (s := self._seed(parts[1])):
            return self._json(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 2_000_000)) or b"{}")
        except ValueError:
            return self._json(400, {"error": "bad json"})
        if parts[2] == "load":
            text = chat.load_file(s, str(body.get("path", "")))
            return self._json(200, {"text": text}) if text is not None else self._json(404, {"error": "file not found"})
        if parts[2] == "chat":
            if not model.available():
                return self._json(503, {"error": "NETRA_API_KEY is not set"})
            hist = [m for m in body.get("messages", []) if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]
            if not hist or hist[-1]["role"] != "user":
                return self._json(400, {"error": "last message must be from the user"})
            try:
                a = model.chat(chat.context(s) + hist[-40:])
            except Exception as e:
                return self._json(502, {"error": f"{type(e).__name__}: {str(e)[:200]}"})
            if a is None:
                return self._json(503, {"error": "rate limited or network error"})
            chat.log_turn(s, hist[-1]["content"], a)
            return self._json(200, {"answer": a})
        self._json(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        pass


def run(host="0.0.0.0", port=8000):
    print(f"Web UI on port {port}. From your PC: ssh -L {port}:localhost:{port} <user>@<vm>, then open http://localhost:{port}/")
    ThreadingHTTPServer((host, port), H).serve_forever()
