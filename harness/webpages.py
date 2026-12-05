"""HTML for the web UI home and per-seed run pages. Data arrives as JSON from /api; all values are inserted with
textContent / .value, never as HTML, so evidence text cannot inject markup."""

from . import theme

CSS = theme.CSS + r"""
.seedrow td:first-child{font:500 14px var(--mono)}.acts{display:flex;gap:6px;justify-content:flex-end;flex-wrap:wrap}
.acts a{text-decoration:none;font-size:13px;color:var(--gray-900);border:1px solid var(--alpha-400);border-radius:var(--r-sm);padding:3px 10px;
 transition:background .15s,color .15s}.acts a:hover{color:var(--gray-1000);background:var(--gray-100)}
.cmd{color:var(--gray-700);font:12px var(--mono);margin-left:8px}
.cands{list-style:none;padding:0;margin:10px 0 0;border:1px solid var(--alpha-400);border-radius:var(--r-md)}
.cands:empty{display:none}.cands li{padding:8px 12px;font:13px var(--mono);border-bottom:1px solid var(--alpha-400)}
.cands li:last-child{border-bottom:0}.cands li span{color:var(--gray-700);font:12px var(--sans);margin-left:6px}
.loghead{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}.loghead h2{margin:0}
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
<title>Judol recon</title><style>__CSS__</style><body>__TOP__<main class=wrap>
<div class=head><div><h1>Seeds</h1><p class=sub>One folder per domain. Every run is read-only: GET and HEAD to public pages, nothing submitted.</p></div></div>
<div class="grid g2" style="margin-bottom:16px">
<form class=card id=new><h2>New run</h2><p class=help>Open the site in your own browser first: it must be live judol.</p>
<label for=n_seed>Seed domain</label><input id=n_seed type=text placeholder="slot-example.xyz" autocomplete=off spellcheck=false>
<p class=help>Lower case, no www, no path. A pasted URL is cleaned for you.</p>
<div class=foot><div class=msg id=n_msg></div><button class=primary>Create &amp; open</button></div></form>
<form class=card id=team><h2>Team</h2><p class=help>Used for every seed's claims.json and dossier.</p>
<label for=t_team>Team name</label><input id=t_team type=text autocomplete=off>
<label for=t_contact>Leader email (official channel)</label><input id=t_contact type=email autocomplete=off>
<div class=foot><div class=msg id=t_msg></div><button>Save team</button></div></form></div>
<section class="card flush"><h2>All seeds</h2><p class=help id=empty hidden style="padding-bottom:20px">No seeds yet. Create one above.</p>
<div style="margin-top:14px;border-top:1px solid var(--alpha-400)"><table><thead><tr><th>Seed</th><th>Last run</th><th></th></tr></thead>
<tbody id=rows></tbody></table></div></section></main>
<script>__JS__
api("/team").then(t=>{$("#t_team").value=t.team||"";$("#t_contact").value=t.contact||""});
$("#team").onsubmit=async e=>{e.preventDefault();try{await api("/team",{team:$("#t_team").value,contact:$("#t_contact").value});say($("#t_msg"),"Saved.",1)}
 catch(x){say($("#t_msg"),x.message)}};
$("#new").onsubmit=async e=>{e.preventDefault();try{const j=await api("/new",{seed_domain:$("#n_seed").value});location.href="/seed/"+j.seed}
 catch(x){say($("#n_msg"),x.message)}};
api("/seeds").then(j=>{const tb=$("#rows");$("#empty").hidden=j.seeds.length>0;
 j.seeds.forEach(s=>{const tr=document.createElement("tr");tr.className="seedrow";const a=document.createElement("td");a.className="mono";a.textContent=s.seed;
  const b=document.createElement("td");b.appendChild(pill(s.state));if(s.cmd){const c=document.createElement("span");c.className="cmd";c.textContent=s.cmd;b.appendChild(c)}
  const l=document.createElement("td"),w=document.createElement("div");w.className="acts";l.appendChild(w);
  [["Edit & run","/seed/"],["Dashboard","/"+s.seed+"/dashboard.html"],["Ask DeepSeek","/chat/"]].forEach(([t,u],i)=>{
   const x=document.createElement("a");x.textContent=t;x.href=i==1?u:u+s.seed;if(i==1&&!s.dashboard)return;w.appendChild(x)});
  tr.append(a,b,l);tb.appendChild(tr)})});
</script></body></html>"""

SEED = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Run · __SEED__</title><style>__CSS__</style><body>__TOP__<main class=wrap>
<div class=head><div><div class=k>Edit &amp; run</div><h1 class=mono>__SEED__</h1>
<p class=sub>Fields left empty are filled automatically from the evidence. Every Run button saves the form first.</p></div></div>
<div class="grid g-run">
<form class=card id=f><h2>Input for this seed</h2>
<fieldset><legend>Claim</legend>
<label for=category_claim>Category</label><select id=category_claim><option value="">Auto (keyword signals + AI must agree)</option>
<option>judol</option><option>penipuan</option><option>ilegal_lain</option><option>tidak_yakin</option></select>
<label for=found_at>Found at</label><input id=found_at type=text placeholder="auto: first time the harness saw it live">
<p class=help>ISO 8601 with zone, e.g. 2026-12-05T14:20:00+07:00. Must be within 24h of submit.</p>
<label for=submission_id>Submission ID</label><input id=submission_id type=text placeholder="SUB-PENDING"></fieldset>
<fieldset><legend>Recon hints</legend>
<label for=deposit_path>Deposit page path</label><input id=deposit_path type=text placeholder="auto: found from the home page links">
<label for=ad_urls>Ad URLs (one per line)</label><textarea id=ad_urls placeholder="https://l.facebook.com/l.php?u=..."></textarea>
<p class=help>Ad links that lead to this site. Needed for ADS_REDIRECT.</p>
<label for=candidates>Extra cluster candidates (one domain per line)</label><textarea id=candidates></textarea>
<label for=payment_gateway>Payment gateway (only if you identified it)</label><input id=payment_gateway type=text></fieldset>
<fieldset><legend>Reports filed</legend>
<label for=ticket_ref_ids>Abuse ticket numbers (one per line)</label><textarea id=ticket_ref_ids></textarea>
<label for=aduan_ref_ids>Komdigi aduan numbers (one per line)</label><textarea id=aduan_ref_ids></textarea>
<p class=help>Copy them exactly from the confirmation page. A made-up number disqualifies the team (§9.1 #5).</p></fieldset>
<fieldset><legend>Dossier</legend>
<label for=skip_codes>Claims to drop (item codes, one per line)</label><textarea id=skip_codes placeholder="LEGAL_CLAIM"></textarea>
<label class=check style="margin-top:14px"><input type=checkbox id=env_show_secrets> Show secret .env values in the PDF (handbook §12.5 vs checklist C: team decides)</label></fieldset>
<div class=foot><div class=msg id=msg></div><button class=primary>Save</button></div></form>
<div class="grid side">
<section class=card><h2>Run</h2><p class=help>One run per seed at a time.</p>
<div class="btns mt"><button type=button class=primary data-cmd=all>Run full pipeline</button>
<button type=button data-cmd=recon>Re-run recon</button><button type=button data-cmd=dossier>Rebuild claims + dossier</button>
<button type=button data-cmd=report>Draft abuse reports</button><button type=button data-cmd=dry>Dry run</button></div>
<hr><h2>Cluster candidates</h2><p class=help id=c_help>None waiting.</p><ul class=cands id=cands></ul>
<div class="btns mt"><button type=button id=approve data-cmd=cluster disabled>Approve &amp; validate these</button></div>
<hr><h2>Outputs</h2><div class="links mt" id=outs style="margin-top:12px"></div></section>
<section class=card><div class=loghead><h2>Live log</h2><span id=state></span></div><pre id=log aria-live=polite>No run yet.</pre></section></div></div></main>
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
 const o=$("#outs");o.replaceChildren();if(!s.outputs.length)o.innerHTML='<p class=empty>Nothing built yet.</p>';s.outputs.forEach(p=>{const a=document.createElement("a");a.href="/"+SEED+"/"+p;a.textContent=p;o.appendChild(a)});
 timer=setTimeout(poll,s.state=="running"?1500:8000)}
poll();
</script></body></html>"""


def render(tpl: str, seed: str = "") -> str:
    here = "run" if seed else "home"
    return (tpl.replace("__CSS__", CSS).replace("__JS__", JS_COMMON).replace("__TOP__", theme.top(seed, here))
            .replace("__SEED__", seed))
