"""HTML for the web UI home and per-seed run pages. Data arrives as JSON from /api; all values are inserted with
textContent / .value, never as HTML, so evidence text cannot inject markup."""

CSS = r"""
:root{--bg:#0f172a;--card:#172033;--muted:#10192e;--fg:#e2e8f0;--fg2:#94a3b8;--line:rgba(255,255,255,.08);--accent:#059669;
--ok:#34d399;--warn:#fbbf24;--err:#f87171;--info:#60a5fa;--sans:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
--mono:ui-monospace,"Fira Code",Consolas,monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 var(--sans)}
a{color:var(--info);text-decoration:none}a:hover{text-decoration:underline}:focus-visible{outline:2px solid #fff;outline-offset:2px}
.wrap{max-width:1200px;margin:0 auto;padding:24px 20px 48px}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end;justify-content:space-between;margin-bottom:20px}
h1{margin:0;font:600 24px var(--mono);word-break:break-all}.k{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--fg2)}
h2{margin:0 0 12px;font-size:13px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--fg2)}
.grid{display:grid;gap:16px}.g2{grid-template-columns:repeat(auto-fit,minmax(340px,1fr))}.g-run{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
@media(max-width:900px){.g-run{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px;min-width:0}
label{display:block;font-size:13px;font-weight:600;margin:14px 0 4px}label:first-of-type{margin-top:0}
.help{font-size:12.5px;color:var(--fg2);margin:3px 0 0}
input[type=text],input[type=email],select,textarea{width:100%;background:var(--muted);color:var(--fg);border:1px solid var(--line);
border-radius:8px;padding:9px 11px;font:14px var(--sans)}textarea{font:13px/1.45 var(--mono);min-height:64px;resize:vertical}
input:focus,select:focus,textarea:focus{outline:2px solid var(--accent);outline-offset:0}
.check{display:flex;gap:8px;align-items:flex-start;font-weight:400;font-size:14px}.check input{margin-top:4px}
.btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
button{font:600 14px var(--sans);border-radius:8px;padding:9px 14px;cursor:pointer;border:1px solid var(--line);background:var(--muted);color:var(--fg)}
button:hover{border-color:var(--fg2)}button.primary{background:var(--accent);border-color:var(--accent);color:#fff}
button:disabled{opacity:.45;cursor:not-allowed}
.msg{font-size:13px;margin-top:10px;min-height:1.2em}.msg.ok{color:var(--ok)}.msg.err{color:var(--err)}
table{width:100%;border-collapse:collapse;font-size:14px}th{text-align:left;font-size:12px;color:var(--fg2);text-transform:uppercase;
letter-spacing:.05em;padding:6px 8px;border-bottom:1px solid var(--line)}td{padding:8px;border-bottom:1px solid var(--line)}
tr:last-child td{border-bottom:0}.mono{font-family:var(--mono);font-size:13px}
.pill{display:inline-block;font-size:12px;font-weight:600;padding:2px 9px;border-radius:999px}
.pill.run{color:var(--warn);background:rgba(251,191,36,.12)}.pill.idle{color:var(--fg2);background:var(--muted)}
.pill.done{color:var(--ok);background:rgba(52,211,153,.1)}.pill.fail{color:var(--err);background:rgba(248,113,113,.1)}
pre#log{background:#0a1020;border:1px solid var(--line);border-radius:8px;padding:12px;font:12.5px/1.5 var(--mono);
height:380px;overflow:auto;white-space:pre-wrap;word-break:break-all;margin:0}
.cands{list-style:none;padding:0;margin:8px 0 0;font:13px var(--mono)}.cands li{padding:3px 0;color:var(--fg)}
.cands li span{color:var(--fg2);font-family:var(--sans);font-size:12px}
.links{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:14px;margin-top:12px}
hr{border:0;border-top:1px solid var(--line);margin:18px 0}
"""

JS_COMMON = r"""
const $=s=>document.querySelector(s);
async function api(path,body){const o=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
 const r=await fetch("/api"+path,o);let j={};try{j=await r.json()}catch(e){}if(!r.ok)throw new Error(j.error||("HTTP "+r.status));return j}
function say(el,text,ok){el.textContent=text;el.className="msg "+(ok?"ok":"err")}
function pill(st){const s=document.createElement("span");s.className="pill "+({running:"run",done:"done",failed:"fail"}[st]||"idle");
 s.textContent=st;return s}
"""

HOME = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Judol recon</title><style>__CSS__</style><body><div class=wrap>
<header><div><div class=k>Judol recon harness · read-only</div><h1>Seeds</h1></div></header>
<div class="grid g2" style="margin-bottom:16px">
<form class=card id=team><h2>Team (used for every seed)</h2>
<label for=t_team>Team name</label><input id=t_team type=text autocomplete=off>
<label for=t_contact>Leader email (official channel)</label><input id=t_contact type=email autocomplete=off>
<div class=btns><button class=primary>Save team</button></div><div class=msg id=t_msg></div></form>
<form class=card id=new><h2>New run</h2>
<label for=n_seed>Seed domain</label><input id=n_seed type=text placeholder="slot-example.xyz" autocomplete=off>
<p class=help>Lower case, no www, no path. Open it in your own browser first: it must be live judol.</p>
<div class=btns><button class=primary>Create & open</button></div><div class=msg id=n_msg></div></form></div>
<section class=card><h2>All seeds</h2><table><thead><tr><th>Seed</th><th>Last run</th><th></th></tr></thead><tbody id=rows></tbody></table>
<p class=help id=empty hidden>No seeds yet. Create one above.</p></section></div>
<script>__JS__
api("/team").then(t=>{$("#t_team").value=t.team||"";$("#t_contact").value=t.contact||""});
$("#team").onsubmit=async e=>{e.preventDefault();try{await api("/team",{team:$("#t_team").value,contact:$("#t_contact").value});say($("#t_msg"),"Saved.",1)}
 catch(x){say($("#t_msg"),x.message)}};
$("#new").onsubmit=async e=>{e.preventDefault();try{const j=await api("/new",{seed_domain:$("#n_seed").value});location.href="/seed/"+j.seed}
 catch(x){say($("#n_msg"),x.message)}};
api("/seeds").then(j=>{const tb=$("#rows");$("#empty").hidden=j.seeds.length>0;
 j.seeds.forEach(s=>{const tr=document.createElement("tr");const a=document.createElement("td");a.className="mono";a.textContent=s.seed;
  const b=document.createElement("td");b.appendChild(pill(s.state));if(s.cmd){const c=document.createElement("span");c.className="help";c.textContent=" "+s.cmd;b.appendChild(c)}
  const l=document.createElement("td");l.style.textAlign="right";
  [["Edit & run","/seed/"],["Dashboard","/"+s.seed+"/dashboard.html"],["Ask DeepSeek","/chat/"]].forEach(([t,u],i)=>{
   const x=document.createElement("a");x.textContent=t;x.href=i==1?u:u+s.seed;if(i==1&&!s.dashboard)return;if(l.childNodes.length)l.append(" · ");l.appendChild(x)});
  tr.append(a,b,l);tb.appendChild(tr)})});
</script></body></html>"""

SEED = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Run · __SEED__</title><style>__CSS__</style><body><div class=wrap>
<header><div><div class=k>Edit & run · read-only recon</div><h1>__SEED__</h1></div>
<nav class=links style="margin:0"><a href="/__SEED__/dashboard.html">Dashboard</a><a href="/chat/__SEED__">Ask DeepSeek</a><a href="/">All seeds</a></nav></header>
<div class="grid g-run">
<form class=card id=f><h2>Input for this seed</h2>
<label for=category_claim>Category</label><select id=category_claim><option value="">Auto (keyword signals + AI must agree)</option>
<option>judol</option><option>penipuan</option><option>ilegal_lain</option><option>tidak_yakin</option></select>
<label for=found_at>Found at</label><input id=found_at type=text placeholder="auto: first time the harness saw it live">
<p class=help>ISO 8601 with zone, e.g. 2026-12-05T14:20:00+07:00. Must be within 24h of submit.</p>
<label for=submission_id>Submission ID</label><input id=submission_id type=text placeholder="SUB-PENDING">
<label for=deposit_path>Deposit page path</label><input id=deposit_path type=text placeholder="auto: found from the home page links">
<label for=ad_urls>Ad URLs (one per line)</label><textarea id=ad_urls placeholder="https://l.facebook.com/l.php?u=..."></textarea>
<p class=help>Ad links that lead to this site. Needed for ADS_REDIRECT.</p>
<label for=candidates>Extra cluster candidates (one domain per line)</label><textarea id=candidates></textarea>
<label for=payment_gateway>Payment gateway (only if you identified it)</label><input id=payment_gateway type=text>
<label for=ticket_ref_ids>Abuse ticket numbers (one per line)</label><textarea id=ticket_ref_ids></textarea>
<label for=aduan_ref_ids>Komdigi aduan numbers (one per line)</label><textarea id=aduan_ref_ids></textarea>
<p class=help>Copy them exactly from the confirmation page. A made-up number disqualifies the team (§9.1 #5).</p>
<label for=skip_codes>Claims to drop (item codes, one per line)</label><textarea id=skip_codes placeholder="LEGAL_CLAIM"></textarea>
<label class=check><input type=checkbox id=env_show_secrets> Show secret .env values in the PDF (handbook §12.5 vs checklist C: team decides)</label>
<div class=btns><button class=primary>Save</button></div><div class=msg id=msg></div></form>
<div class=grid style="align-content:start">
<section class=card><h2>Run</h2><p class=help>Each button saves the form first. Only one run per seed at a time.</p>
<div class=btns>
<button type=button data-cmd=dry>Dry run (send nothing)</button>
<button type=button class=primary data-cmd=all>Run full pipeline</button>
<button type=button data-cmd=recon>Re-run recon</button>
<button type=button data-cmd=dossier>Rebuild claims + dossier</button>
<button type=button data-cmd=report>Draft abuse reports</button></div>
<hr><h2>Cluster candidates</h2><p class=help id=c_help>None waiting.</p><ul class=cands id=cands></ul>
<div class=btns><button type=button id=approve data-cmd=cluster disabled>Approve & validate these</button></div>
<hr><h2>Outputs</h2><div class=links id=outs></div></section>
<section class=card><h2>Live log <span id=state></span></h2><pre id=log aria-live=polite>No run yet.</pre></section></div></div></div>
<script>__JS__
const SEED="__SEED__",F=["category_claim","found_at","submission_id","deposit_path","ad_urls","candidates","payment_gateway",
 "ticket_ref_ids","aduan_ref_ids","skip_codes"];
function form(){const o={seed_domain:SEED};F.forEach(k=>o[k]=$("#"+k).value);o.env_show_secrets=$("#env_show_secrets").checked;return o}
api("/"+SEED+"/input").then(j=>{F.forEach(k=>{const v=j[k];$("#"+k).value=Array.isArray(v)?v.join("\n"):(v||"")});
 $("#env_show_secrets").checked=!!j.env_show_secrets});
async function save(){await api("/"+SEED+"/input",form())}
$("#f").onsubmit=async e=>{e.preventDefault();try{await save();say($("#msg"),"Saved.",1)}catch(x){say($("#msg"),x.message)}};
document.querySelectorAll("button[data-cmd]").forEach(b=>b.onclick=async()=>{
 try{await save();await api("/"+SEED+"/run",{cmd:b.dataset.cmd});say($("#msg"),"Started: "+b.textContent,1);poll()}catch(x){say($("#msg"),x.message)}});
let timer;async function poll(){clearTimeout(timer);let s;try{s=await api("/"+SEED+"/status")}catch(e){timer=setTimeout(poll,5000);return}
 const L=$("#log"),atEnd=L.scrollTop+L.clientHeight>=L.scrollHeight-20;L.textContent=s.log||"No run yet.";if(atEnd)L.scrollTop=L.scrollHeight;
 $("#state").replaceChildren(pill(s.state));document.querySelectorAll("button[data-cmd]").forEach(b=>b.disabled=s.state=="running"||(b.id=="approve"&&!s.candidates.length));
 const c=$("#cands");c.replaceChildren();s.candidates.forEach(x=>{const li=document.createElement("li");li.textContent=x.domain+" ";
  const sp=document.createElement("span");sp.textContent="via "+x.via.join(", ");li.appendChild(sp);c.appendChild(li)});
 $("#c_help").textContent=s.candidates.length?"Found from public signals and NOT fetched yet. Approving fetches each one read-only to compare signals.":"None waiting.";
 const o=$("#outs");o.replaceChildren();s.outputs.forEach(p=>{const a=document.createElement("a");a.href="/"+SEED+"/"+p;a.textContent=p;o.appendChild(a)});
 timer=setTimeout(poll,s.state=="running"?1500:8000)}
poll();
</script></body></html>"""


def render(tpl: str, seed: str = "") -> str:
    return tpl.replace("__CSS__", CSS).replace("__JS__", JS_COMMON).replace("__SEED__", seed)
