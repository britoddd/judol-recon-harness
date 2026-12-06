"""HTML for the web UI home and per-seed run pages. Data arrives as JSON from /api; all values are inserted with
textContent / .value, never as HTML, so evidence text cannot inject markup."""

from . import theme

CSS = theme.CSS + r"""
#o_msgs{max-height:min(460px,55vh);overflow-y:auto;overscroll-behavior:contain;display:flex;flex-direction:column;gap:8px;margin:8px 0;
 padding-right:6px;scrollbar-gutter:stable;scrollbar-width:thin;scrollbar-color:var(--gray-300) transparent}
#o_msgs::-webkit-scrollbar{width:10px}#o_msgs::-webkit-scrollbar-track{background:transparent}
#o_msgs::-webkit-scrollbar-thumb{background:var(--gray-300);border-radius:999px;border:3px solid transparent;background-clip:padding-box}
#o_msgs::-webkit-scrollbar-thumb:hover{background:var(--gray-500)}
/* formatted orchestrator answers (static/md.js), same look as the seed chat */
.om.a{white-space:normal}.md p{margin:0 0 8px}.md>:last-child{margin-bottom:0}
.md h3{font-size:15px;font-weight:600;margin:14px 0 6px}.md h3:first-child{margin-top:0}
.md ul,.md ol{margin:0 0 8px;padding-left:20px}.md li{margin:3px 0}.md li::marker{color:var(--gray-700)}.md strong{font-weight:600}
.md code{font:12.5px var(--mono);background:var(--gray-100);border:1px solid var(--alpha-200);padding:1px 5px;border-radius:4px}
.md pre{background:var(--bg-200);border:1px solid var(--alpha-400);border-radius:8px;padding:10px 12px;overflow:auto;margin:0 0 8px}
.md pre code{background:none;border:0;padding:0}.md a{color:var(--blue-900,#52a8ff)}
.md blockquote{margin:0 0 8px;padding-left:10px;border-left:2px solid var(--alpha-400);color:var(--gray-900)}
.md table{border-collapse:separate;border-spacing:0;margin:4px 0 10px;font-size:13px;display:block;overflow:auto;max-width:100%;width:max-content;
 border:1px solid var(--alpha-400);border-radius:8px}
.md th,.md td{padding:6px 10px;text-align:left;vertical-align:top;border-bottom:1px solid var(--alpha-400)}
.md tr:last-child td{border-bottom:0}.md th{background:var(--bg-200);font-weight:500;color:var(--gray-900)}
.om{white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px;line-height:1.55;padding:8px 12px;border-radius:10px;max-width:92%}
.om.u{align-self:flex-end;background:var(--gray-100);border:1px solid var(--alpha-400)}.om.a{align-self:flex-start}
.om.n{align-self:center;font-size:12px;color:var(--gray-700);padding:2px 8px}
.om.r{align-self:flex-start;font:12px var(--mono);color:var(--gray-900);padding:4px 10px;border-left:2px solid var(--green-900,#62c073)}.om.r.bad{border-color:var(--red-900,#ff6166)}
.ocard{border:1px solid var(--alpha-400);border-radius:8px;padding:8px 10px;margin:6px 0;white-space:normal;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.ocard b{font:500 13px var(--mono)}.ocard .why{flex:1 1 200px;color:var(--gray-900);font-size:13px}.ocard .done{font-size:12px;color:var(--gray-700)}
.ocard.q{display:block}.ocard.q .opts{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}.ocard .likely{font-size:11px;color:var(--blue-900,#52a8ff);margin-left:4px}
#o_stop[hidden]{display:none}.om.r{border-radius:0}
.ochat{display:flex;gap:8px;align-items:flex-end}.ochat textarea{flex:1;resize:vertical;min-height:44px}
#seedbox{max-height:min(520px,60vh);overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin}
#seedbox thead th{position:sticky;top:0;z-index:1;background:var(--bg-100)}
#pend,#sh_pend{max-height:min(420px,50vh);overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin}/* long approval queue scrolls */
.seedrow td:first-child{font:500 14px var(--mono)}.acts{display:flex;gap:6px;justify-content:flex-end;flex-wrap:wrap}
.acts a{text-decoration:none;font-size:13px;color:var(--gray-900);border:1px solid var(--alpha-400);border-radius:var(--r-sm);padding:3px 10px;
 transition:background .15s,color .15s}.acts a:hover{color:var(--gray-1000);background:var(--gray-100)}
.cmd{color:var(--gray-700);font:12px var(--mono)}.lr{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px}
.kv>p{grid-column:1/-1}
button.subd{color:var(--green);border-color:rgba(98,192,115,.35);background:rgba(98,192,115,.08)}
.acts button{height:auto;padding:3px 10px;font-size:13px;font-weight:400}@media(max-width:640px){.acts button{padding:6px 12px}}
.seedhead{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;justify-content:space-between;padding:20px 20px 0}.seedhead h2{margin:0}
#rb_st{padding:6px 20px 0}
td.est{font:500 14px var(--mono);white-space:nowrap}td.est .dim{color:var(--gray-700)}#team_est{padding-top:4px;color:var(--gray-900)}
@media(max-width:640px){#rows td.est::before{content:"Est. ";font:12px var(--sans);color:var(--gray-700)}}
#sf_n:empty,#sub_msg:empty{display:none}
.v2{display:inline-block;vertical-align:middle;margin-left:6px;font:600 10px/1 var(--mono);letter-spacing:.02em;color:var(--blue,#3b82f6);
 border:1px solid currentColor;border-radius:999px;padding:2px 5px;opacity:.85}.v2[hidden]{display:none}h1 .v2{font-size:11px}
.btns a.dl{display:inline-flex;align-items:center;height:36px;padding:0 14px;border-radius:var(--r-sm);font:500 14px var(--sans);
 text-decoration:none;border:1px solid var(--alpha-400);background:var(--bg-100);transition:background .15s}.btns a.dl:hover{background:var(--gray-100)}
@media(max-width:640px){table:has(#rows) thead{display:none}#rows tr{display:grid;gap:8px;padding:12px 0;border-bottom:1px solid var(--alpha-400)}
 #rows tr:last-child{border-bottom:0}#rows td{border:0;padding:0 16px}.acts{justify-content:flex-start}.acts a{padding:6px 12px}}
.cands{list-style:none;padding:0;margin:10px 0 0;border:1px solid var(--alpha-400);border-radius:var(--r-md)}
.cands:empty{display:none}.cands li{padding:8px 12px;font:13px var(--mono);border-bottom:1px solid var(--alpha-400)}
.cands li:last-child{border-bottom:0}.cands li span{color:var(--gray-700);font:12px var(--sans);margin-left:6px}
.diff{list-style:none;margin:0;padding:0;border:1px solid var(--alpha-400);border-radius:var(--r-md);overflow:hidden}
.diff>li{padding:12px 14px;border-bottom:1px solid var(--alpha-400)}.diff>li:last-child{border-bottom:0}
.diff .dh{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;margin-bottom:8px}.diff .dh b{font:500 14px var(--mono)}
.diff .who{color:var(--gray-700);font-size:12.5px}.diff table{font-size:13px;margin-bottom:10px}
.diff td{padding:4px 8px;border:0}.diff td:first-child{color:var(--gray-900);white-space:nowrap;width:1%}
.old{color:var(--red);text-decoration:line-through;text-decoration-color:rgba(255,97,102,.5);word-break:break-word}
.new{color:var(--green);word-break:break-word}.sheet-tools{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 12px}
.sheet-tools input{flex:1;min-width:180px;height:36px}.sheet-tools select{width:auto;height:36px}
.scroll{max-height:460px;overflow:auto;border:1px solid var(--alpha-400);border-radius:var(--r-md)}
.scroll th{position:sticky;top:0;z-index:1}.counts{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.kv{display:grid;grid-template-columns:max-content 1fr;gap:6px 14px;font-size:13px;margin:12px 0}.kv dt{color:var(--gray-900)}
.kv dd{margin:0;word-break:break-word}
.loghead{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}.loghead h2{margin:0}
.autosw{display:inline-flex;align-items:center;gap:8px;cursor:pointer;font-size:13px;color:var(--gray-1000);position:relative}
.autosw input{position:absolute;opacity:0;width:1px;height:1px}
.sw{width:28px;height:16px;border-radius:999px;background:#4a4a4a;position:relative;transition:background .15s}
.sw::after{content:"";position:absolute;top:2px;left:2px;width:12px;height:12px;border-radius:50%;background:var(--gray-1000);transition:transform .15s var(--ease)}
.autosw input:checked+.sw{background:var(--blue-700)}.autosw input:checked+.sw::after{transform:translateX(12px)}
.autosw input:focus-visible+.sw{outline:2px solid var(--blue-900);outline-offset:2px}.autosw input:disabled+.sw{opacity:.4}
.trig{font:500 11.5px var(--sans);padding:1px 7px;border-radius:999px;border:1px solid var(--alpha-400);color:var(--gray-900)}
.trig.auto{color:var(--blue-900);border-color:var(--blue-700)}.when{color:var(--gray-700);font-size:12px}
"""

JS_COMMON = r"""
const $=s=>document.querySelector(s);
const V2_TIP="Analysed with harness v2: follows gambling links one click down, reads payment methods from guide pages, "+
 "tells main judol content from footer/partner inserts. Re-run recon to upgrade a site without this badge.";
async function api(path,body){const o=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
 const r=await fetch("/api"+path,o);let j={};try{j=await r.json()}catch(e){}if(!r.ok)throw new Error(j.error||("HTTP "+r.status));return j}
function say(el,text,ok){el.textContent=text;el.className="msg "+(ok?"ok":"err")}
function el(tag,cls,text){const x=document.createElement(tag);if(cls)x.className=cls;if(text!==undefined)x.textContent=text;return x}
/* "submitted" flag: marks a seed as sent to the committee; Rebuild all and auto-run then leave its files alone */
function subBtn(seed,sub,after){const on=!!(sub&&sub.at),b=el("button",on?"subd":"",on?"✓ Submitted":"Mark as submitted");b.type="button";
 b.title=on?"Marked submitted "+new Date(sub.at).toLocaleString()+(sub.by?" by "+sub.by:"")+". Click to unmark.":
  "Flag this site as submitted to the committee. Rebuild all and auto-run then leave its files alone.";
 b.onclick=async()=>{if(on&&!confirm("Unmark "+seed+" as submitted?"))return;b.disabled=true;
  try{const j=await api("/"+seed+"/submitted",{submitted:!on});after(j.submitted)}catch(x){alert(x.message)}b.disabled=false};return b}
/* approval queue: every change shows old -> new before anything is written to the team sheet */
function renderPending(box,items,after){box.replaceChildren();if(!items.length){box.appendChild(el("p","empty","Nothing waiting for approval."));return}
 const ul=el("ul","diff");items.forEach(it=>{const li=el("li"),h=el("div","dh");h.append(el("b","",it.domain),
  el("span","pill "+(it.new_row?"warn":"idle"),it.new_row?"new row":"update"),el("span","who",it.by+" · "+it.at.slice(0,16).replace("T"," ")));
  li.appendChild(h);if(it.why)li.appendChild(el("p","help",it.why));const t=el("table");
  it.changes.forEach(c=>{const tr=el("tr");const o=el("td","",c.col),v=el("td");if(c.old){v.append(el("span","old",c.old),document.createTextNode(" → "))}
   v.appendChild(el("span","new",c.new||"(empty)"));tr.append(o,v);t.appendChild(tr)});li.appendChild(t);
  const b=el("div","btns"),ok=el("button","primary","Approve & write"),no=el("button","","Reject"),m=el("span","msg");
  const go=async ap=>{ok.disabled=no.disabled=true;try{await api("/sheet",{op:ap?"approve":"reject",id:it.id});after()}
   catch(x){say(m,x.message);ok.disabled=no.disabled=false}};ok.onclick=()=>go(1);no.onclick=()=>go(0);
  b.append(ok,no,m);li.appendChild(b);ul.appendChild(li)});box.appendChild(ul)}
function sheetOff(box,j){if(j.enabled&&!j.error)return false;box.replaceChildren(el("p","empty",j.error?"Sheet error: "+j.error:
 "Not connected. Add SHEET_URL and SHEET_TOKEN to secrets.env (see tools/Code.gs), then restart make serve."));return true}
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
<section class=card id=orch style="margin-bottom:16px"><div class=loghead><h2>Orchestrator · DeepSeek</h2>
<button type=button id=o_new>New chat</button></div>
<p class=help>Sees every seed, the score guide and the team sheet, and suggests what to do next. Runs and triage start only when you click Run.</p>
<div id=o_msgs aria-live=polite></div><div class=msg id=o_st></div>
<form id=o_f class=ochat><label for=o_q style="position:absolute;left:-9999px">Message to the orchestrator</label>
<textarea id=o_q rows=2 placeholder="e.g. Which seeds should we finish first?"></textarea>
<button class=primary id=o_send>Send</button><button type=button id=o_stop hidden>Stop</button></form></section>
<section class=card id=auto style="margin-bottom:16px"><div class=loghead><h2>Auto-run all sheet domains</h2>
<label class=autosw><input type=checkbox id=a_on><span class=sw aria-hidden=true></span><span id=a_lbl>Off</span></label></div>
<p class=help>Runs the full read-only pipeline (recon, DeepSeek, claims.json, dossier, draft reports) on every domain in the team
sheet, one at a time, until all are done. It keeps going with this tab closed. It claims each row first (Checked by: your
name + "(auto)") so teammates' agents skip it, writes the results to the sheet flagged "⚑ AUTO: perlu dicek ulang", and opens a
DeepSeek summary chat per domain. Cluster candidates still wait for your approval. Re-check flagged rows before you submit.</p>
<p id=a_st style="margin:10px 0 0;font-size:13px"></p><div class=counts id=a_counts></div><div class=msg id=a_msg></div></section>
<section class="card flush"><div class=seedhead><h2>All seeds</h2><button type=button id=rb>Rebuild all claims + dossiers</button></div>
<p class=help id=rb_st aria-live=polite></p><p class=help id=team_est></p>
<div class=sheet-tools style="padding:0 20px;margin-bottom:0"><input type=text id=sf_q placeholder="Filter domains" aria-label="Filter seeds by domain">
<select id=sf_st aria-label="Show seeds"><option value="">All seeds</option><option value=built>Built (has claims.json)</option>
<option value=unbuilt>Not built yet</option><option value=running>Running</option><option value=failed>Failed or interrupted</option><option value=sub>Submitted</option><option value=nosub>Not submitted yet</option></select>
<select id=sf_sort aria-label="Sort seeds"><option value=name>Sort: domain</option><option value=est>Sort: estimate, high first</option>
<option value=recent>Sort: last run, newest</option></select></div><p class=help id=sf_n style="padding:6px 20px 0"></p><p class=help id=sub_msg aria-live=polite style="padding:6px 20px 0"></p>
<p class=help id=empty hidden style="padding-bottom:20px">No seeds yet. Create one above.</p>
<div id=seedbox style="margin-top:14px;border-top:1px solid var(--alpha-400)"><table><thead><tr><th>Seed</th><th>Est.</th><th>Last run</th><th></th></tr></thead>
<tbody id=rows></tbody></table></div></section>
<section class=card style="margin-top:16px"><h2>Waiting for approval</h2><p class=help>Changes the agent or the harness wants to make
in the team sheet. Nothing is written until you approve it.</p><div id=pend></div></section>
<section class=card style="margin-top:16px"><h2>Team sheet</h2><p class=help id=sh_help>Who checks what. Read live from the Google Sheet.</p>
<div class=counts id=counts></div><div class=sheet-tools><input id=sh_q type=text placeholder="Filter domains" aria-label="Filter domains">
<select id=sh_f aria-label="Show"><option value=open>To check, nobody on it</option><option value=todo>To check</option><option value=mine>Checked by me</option>
<option value=all>All rows</option></select></div>
<div class=scroll><table><thead><tr><th>Domain</th><th>Status</th><th>Checked by</th><th>Notes</th><th></th></tr></thead><tbody id=sh_rows></tbody></table></div></section></main>
<script src="/static/md.js"></script><script>__JS__
api("/team").then(t=>{$("#t_team").value=t.team||"";$("#t_contact").value=t.contact||""});
/* Orchestrator: one DeepSeek chat over all seeds (server-side turns, like the seed chat). Action blocks become cards:
   Run/Skip for run and triage, option buttons for questions. Block index k matches turns.actions() on the server. */
{const O="/_orchestrator",box=$("#o_msgs"),q=$("#o_q"),ACT=/```action[^\n]*\n([\s\S]*?)```/g;let sid,busy=false;
 const fresh=()=>{sid="orch-"+Date.now().toString(36);try{localStorage.setItem("orch-sid",sid)}catch(e){}};
 try{sid=localStorage.getItem("orch-sid")}catch(e){}if(!sid)fresh();
 const st=(t,ok)=>t?say($("#o_st"),t,ok):($("#o_st").textContent="");
 const setBusy=b=>{busy=b;$("#o_send").disabled=b;$("#o_stop").hidden=!b};
 const lab=a=>a.action==="run"?a.seed+": harness "+a.cmd:a.action==="read"?"read "+a.seed+"/"+a.path:
  "triage "+(a.sheet?"team sheet":(a.seeds||[]).join(", "));
 async function send(text){if(busy||!text.trim())return;try{await api(O+"/turn",{sid,op:"ask",text});q.value="";follow()}catch(x){st(x.message)}}
 const mdEl=t=>{const d=el("div","md");d.innerHTML=md(t);return d};  // md() escapes first (static/md.js)
 function blocks(m,i,last){const out=[];let pos=0,k=0,mm;ACT.lastIndex=0;const s=m.content||"";
  while((mm=ACT.exec(s))){const t=s.slice(pos,mm.index).trim();if(t)out.push(mdEl(t));pos=ACT.lastIndex;const kk=k++;let a=null;
   try{a=JSON.parse(mm[1])}catch(e){}if(!a||typeof a!=="object")continue;
   if(a.action==="ask"){const c=el("div","ocard q");(a.questions||[]).slice(0,4).forEach((x,qi,all)=>{c.appendChild(el("div","",x.q));
     const o=el("div","opts");(x.options||[]).slice(0,4).forEach((v,oi)=>{const b=el("button","",String(v));b.type="button";b.disabled=!last;
      if(x.predict===oi)b.appendChild(el("span","likely","likely"));
      b.onclick=()=>all.length===1?send(String(v)):(q.value+=(q.value?"\n":"")+x.q+" → "+v,q.focus());o.appendChild(b)});c.appendChild(o)});
    out.push(c);continue}
   const c=el("div","ocard");c.append(el("b","",lab(a)),el("span","why",a.why||""));const d=(m.done||{})[kk];
   if(d)c.appendChild(el("span","done",d==="skip"?"skipped":"ran"));
   else if(a.action!=="read")["run","skip"].forEach(op=>{const b=el("button",op==="run"?"primary":"",op==="run"?"Run":"Skip");b.type="button";
    b.onclick=async()=>{if(busy)return;try{await api(O+"/turn",{sid,op,idx:i,k:kk,auto:false});op==="run"?follow():load(false)}catch(x){st(x.message)}};c.appendChild(b)});
   out.push(c)}
  const t=s.slice(pos).trim();if(t)out.push(mdEl(t));return out}
 function render(msgs){box.replaceChildren();const lastA=msgs.map(m=>m.role).lastIndexOf("assistant");
  if(!msgs.length)box.appendChild(el("div","om n","Ask what to work on next. DeepSeek sees every seed's estimate, todo items and the team sheet."));
  msgs.forEach((m,i)=>{if(m.ui==="note")return box.appendChild(el("div","om n",m.content));
   if(m.ui==="run")return box.appendChild(el("div","om r"+(m.ok?"":" bad"),(m.ok?"✓ ":"✗ ")+(m.label||"")+(m.ok?"":" · "+(m.tail||""))));
   if(m.role==="user")return box.appendChild(el("div","om u",m.content));
   const b=el("div","om a");b.append(...blocks(m,i,i===lastA&&i===msgs.length-1));box.appendChild(b)});
  box.scrollTop=box.scrollHeight}
 async function load(go=true){let j={messages:[]};try{j=await api(O+"/sessions",{op:"load",id:sid})}catch(e){}
  render(j.messages||[]);if(go&&j.running)follow()}
 async function follow(){if(busy)return;setBusy(true);st("DeepSeek is working…",1);let live=null,err="",acc="";
  try{const r=await fetch("/api"+O+"/turn?sid="+encodeURIComponent(sid)),rd=r.body.getReader(),dec=new TextDecoder();let buf="";
   for(;;){const {value,done}=await rd.read();if(done)break;buf+=dec.decode(value,{stream:true});let n;
    while((n=buf.indexOf("\n"))>=0){const ev=JSON.parse(buf.slice(0,n));buf=buf.slice(n+1);
     if(ev.t==="delta"){if(!live){live=el("div","om a");box.appendChild(live)}acc+=ev.d;  // action blocks become cards once the message lands; hide them while streaming
      live.innerHTML=md(acc.replace(/```action[^\n]*\n[\s\S]*?```/g,"").replace(/```action[\s\S]*$/,""));box.scrollTop=box.scrollHeight}
     else if(ev.t==="msg"){live=null;acc="";await load(false)}
     else if(ev.t==="wait")st("Rate limit: waiting "+ev.seconds+" s…",1);
     else if(ev.t==="error")st(err=ev.error)}}
   if(!err)st("")}catch(x){st(x.message)}finally{setBusy(false);await load(false)}}
 $("#o_f").onsubmit=e=>{e.preventDefault();send(q.value)};
 q.onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send(q.value)}};
 $("#o_stop").onclick=()=>api(O+"/turn",{sid,op:"stop"}).catch(x=>st(x.message));
 $("#o_new").onclick=()=>{if(busy)return;fresh();st("");load()};
 load()}
$("#team").onsubmit=async e=>{e.preventDefault();try{await api("/team",{team:$("#t_team").value,contact:$("#t_contact").value});say($("#t_msg"),"Saved.",1)}
 catch(x){say($("#t_msg"),x.message)}};
$("#new").onsubmit=async e=>{e.preventDefault();try{const j=await api("/new",{seed_domain:$("#n_seed").value});location.href="/seed/"+j.seed}
 catch(x){say($("#n_msg"),x.message)}};
let SHEET={rows:[]};
function drawSheet(){const b=$("#sh_rows"),q=$("#sh_q").value.trim().toLowerCase(),f=$("#sh_f").value;b.replaceChildren();
 const ok=r=>(!q||r.Domain.toLowerCase().includes(q))&&(f=="all"||(f=="todo"&&r.Status=="To check")||(f=="open"&&r.Status=="To check"&&!r["Checked by"])||
  (f=="mine"&&r["Checked by"]==SHEET.me));
 const rs=(SHEET.rows||[]).filter(ok);if(!rs.length){const tr=el("tr"),td=el("td","empty","No rows match.");td.colSpan=5;tr.appendChild(td);b.appendChild(tr)}
 rs.slice(0,400).forEach(r=>{const tr=el("tr");tr.append(el("td","mono",r.Domain));const st=el("td");
  st.appendChild(el("span","pill "+({"Confirmed judol":"ok","Reported":"run","Taken down":"done","Not judol":"idle"}[r.Status]||"idle"),r.Status||"–"));
  tr.append(st,el("td","",r["Checked by"]||""),el("td","dim",(r.Notes||"").slice(0,90)));const a=el("td"),w=el("div","acts"),go=el("a","","Open run");
  go.href="#";go.onclick=async e=>{e.preventDefault();try{const j=await api("/new",{seed_domain:r.Domain});location.href="/seed/"+j.seed}catch(x){alert(x.message)}};
  w.appendChild(go);a.appendChild(w);tr.appendChild(a);b.appendChild(tr)})}
async function loadSheet(){const j=await api("/sheet");SHEET=j;renderPending($("#pend"),j.pending,loadSheet);
 if(sheetOff($("#counts"),j)){$("#sh_rows").replaceChildren();return}const c=$("#counts");c.replaceChildren();
 j.status.forEach(s=>{const n=j.rows.filter(r=>r.Status==s).length;if(n)c.appendChild(el("span","pill idle",s+" · "+n))});
 c.appendChild(el("span","pill warn","unclaimed to check · "+j.rows.filter(r=>r.Status=="To check"&&!r["Checked by"]).length));
 $("#sh_help").textContent="Who checks what. Read live from the Google Sheet. You are "+j.me+" (TEAM_MEMBER).";drawSheet()}
$("#sh_q").oninput=drawSheet;$("#sh_f").onchange=drawSheet;loadSheet();setInterval(loadSheet,30000);
async function loadAuto(){let j;try{j=await api("/autorun")}catch(x){return}const on=$("#a_on");on.checked=!!j.enabled;on.disabled=!j.sheet&&!j.enabled;
 $("#a_lbl").textContent=j.enabled?"On":"Off";
 $("#a_st").textContent=!j.sheet?"Connect the team sheet first (SHEET_URL and SHEET_TOKEN in secrets.env).":
  (j.message||(j.enabled?"Starting…":"Off. Switch on to run every domain in the team sheet."));
 const c=$("#a_counts");c.replaceChildren();if(j.total)c.appendChild(el("span","pill idle","done · "+(j.total-j.remaining)+" of "+j.total));
 if(j.current)c.appendChild(el("span","pill run",j.current));const g=Object.keys(j.given_up||{});
 if(g.length){const p=el("span","pill fail","gave up · "+g.length);p.title=g.map(d=>d+": "+j.given_up[d]).join("\n");c.appendChild(p)}
 const sk=Object.keys(j.skipped||{});if(sk.length){const p=el("span","pill idle","skipped (teammate) · "+sk.length);p.title=sk.map(d=>d+": "+j.skipped[d]).join("\n");c.appendChild(p)}
 if(j.last)c.appendChild(el("span","pill idle","last: "+j.last.domain+" · "+j.last.result+(j.last.sheet?" · "+j.last.sheet:"")))}
$("#a_on").onchange=async e=>{say($("#a_msg"),"",1);try{await api("/autorun",{enabled:e.target.checked})}catch(x){say($("#a_msg"),x.message);
 e.target.checked=!e.target.checked}loadAuto()};
loadAuto();setInterval(loadAuto,5000);
const TRIG={auto:"auto-run",manual:"manual",chat:"chat"};
function when(s){if(!s)return"";const d=new Date(s);return isNaN(d)?"":d.toLocaleString([], {month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"})}
let SEEDS=[];
async function loadSeeds(){const j=await api("/seeds");SEEDS=j.seeds;$("#empty").hidden=SEEDS.length>0;teamEstimate();renderSeeds()}
/* indicative team total, handbook §6.1: cap 20 per cluster, best 4 clusters in full, 5th onward x0.5 (each seed taken as its own cluster) */
function teamEstimate(){const v=SEEDS.map(s=>s.estimate).filter(x=>x!=null).sort((a,b)=>b-a),el2=$("#team_est");
 if(!v.length){el2.textContent="";return}const t=v.slice(0,4).reduce((a,b)=>a+b,0)+v.slice(4).reduce((a,b)=>a+b,0)*0.5;
 el2.textContent="Team estimate: "+t+" from "+v.length+" built seed(s): best 4 count in full, the rest x0.5, each seed taken as its own cluster. Indicative only; the committee sets the score."+
  ((n=>n?" Submitted: "+n+" of "+SEEDS.length+" seed(s).":"")(SEEDS.filter(s=>s.submitted.at).length))}
["#sf_q","#sf_st","#sf_sort"].forEach(s=>$(s).addEventListener("input",renderSeeds));
function renderSeeds(){const q=$("#sf_q").value.trim().toLowerCase(),f=$("#sf_st").value,o=$("#sf_sort").value,tb=$("#rows");tb.replaceChildren();
 const keep=s=>s.seed.includes(q)&&(!f||(f=="built"?s.estimate!=null:f=="unbuilt"?s.estimate==null:f=="running"?s.state=="running":f=="sub"?!!s.submitted.at:f=="nosub"?!s.submitted.at:["failed","interrupted"].includes(s.state)));
 const list=SEEDS.filter(keep).sort(o=="est"?(a,b)=>(b.estimate??-1)-(a.estimate??-1)||a.seed.localeCompare(b.seed):
  o=="recent"?(a,b)=>String(b.finished||b.started||"").localeCompare(String(a.finished||a.started||"")):(a,b)=>a.seed.localeCompare(b.seed));
 $("#sf_n").textContent=list.length==SEEDS.length?"":"Showing "+list.length+" of "+SEEDS.length+".";
 list.forEach(s=>{const tr=document.createElement("tr");tr.className="seedrow";const a=document.createElement("td");a.className="mono";a.textContent=s.seed;
  if(s.v>=2){const v=el("span","v2","v2");v.title=V2_TIP;a.append(v)}
  const e=el("td","est");if(s.estimate==null){e.append(el("span","dim","—"));e.title="Not built yet"}
  else{e.append(el("b","",String(s.estimate)),el("span","dim","/20"));e.title="Estimate from claims.json: "+(s.codes.join(", ")||"no claims")}
  const b0=document.createElement("td"),b=el("div","lr");b0.appendChild(b);b.appendChild(pill(s.state));
  if(s.trigger){const t=el("span","trig "+(s.trigger=="auto"?"auto":""),TRIG[s.trigger]||s.trigger);
   t.title=s.trigger=="auto"?"Started by Auto-run on the Seeds page":s.trigger=="chat"?"Started from the DeepSeek chat":"Started by a person on the Run page";b.appendChild(t)}
  if(s.cmd){const c=document.createElement("span");c.className="cmd";c.textContent=s.cmd;b.appendChild(c)}
  const w0=when(s.finished||s.started);if(w0)b.appendChild(el("span","when",w0))
  const l=document.createElement("td"),w=document.createElement("div");w.className="acts";l.appendChild(w);
  [["Edit & run","/seed/"],["Dashboard","/"+s.seed+"/dashboard.html"],["Ask DeepSeek","/chat/"]].forEach(([t,u],i)=>{
   const x=document.createElement("a");x.textContent=t;x.href=i==1?u:u+s.seed;if(i==1&&!s.dashboard)return;w.appendChild(x)});
  w.appendChild(subBtn(s.seed,s.submitted,j=>{$("#sub_msg").textContent=s.seed+(j.at?" marked submitted":" unmarked")+" · "+j.sheet+".";loadSeeds();loadSheet()}));
  tr.append(a,e,b0,l);tb.appendChild(tr)})}
loadSeeds();setInterval(loadSeeds,10000);
/* Rebuild all: claims.json + dossier.pdf + dashboard for every built seed, from saved evidence, with the current rules */
async function loadRebuild(){let j;try{j=await api("/rebuild")}catch(x){return}const b=$("#rb"),st=$("#rb_st");
 b.disabled=j.running||!j.built;b.textContent=j.running?"Rebuilding…":"Rebuild all claims + dossiers";
 const n=j.done.length+j.failed.length+j.skipped.length;
 st.textContent=j.running?"Rebuilding "+Math.min(n+1,j.total)+" of "+j.total+": "+(j.current||"")+". Each takes a few seconds; no site is contacted.":
  j.finished?"Last rebuild "+when(j.finished)+": "+j.done.length+" rebuilt"+(j.failed.length?" · failed: "+j.failed.join(", "):"")+
   (j.skipped.length?" · skipped (another run was busy): "+j.skipped.join(", "):"")+".":
  "Rebuilds claims.json, dossier.pdf and the dashboard of the "+j.built+" built seed(s) from saved evidence with the current rules. Submitted seeds are skipped. No site is contacted.";
 if(j.running){loadSeeds();setTimeout(loadRebuild,1500)}}
$("#rb").onclick=async()=>{if(!confirm("Rebuild claims.json, dossier.pdf and the dashboard of every built seed?\n\nManual edits made directly in a claims.json file are replaced. Dossier edits (summary, notes, dropped claims) are kept."))return;
 try{await api("/rebuild",{})}catch(x){$("#rb_st").textContent=x.message;return}loadRebuild()};
loadRebuild();
</script></body></html>"""

SEED = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Run · __SEED__</title><style>__CSS__</style><body>__TOP__<main class=wrap>
<div class=head><div><div class=k>Edit &amp; run</div><h1 class=mono>__SEED__<span class=v2 id=v2 hidden>v2</span></h1>
<p class=sub>Fields left empty are filled automatically from the evidence. Every Run button saves the form first.</p></div><div><div class=btns id=subbox></div><div class=msg id=sub_msg style="margin-top:6px;max-width:320px"></div></div></div>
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
<hr><h2>Outputs</h2><div class=btns id=submit-files style="margin-top:12px"></div><div class="links mt" id=outs style="margin-top:12px"></div></section>
<section class=card><h2>Team sheet</h2><p class=help>This domain's row in the team tracker.</p>
<dl class=kv id=sh_row></dl><div class="btns"><button type=button id=sh_suggest>Suggest update from evidence</button>
<button type=button id=sh_claim>Claim (Checked by me)</button></div><div class=msg id=sh_msg style="margin-top:8px"></div>
<div id=sh_pend style="margin-top:12px"></div></section>
<section class=card><div class=loghead><h2>Live log</h2><span id=state></span></div><pre id=log aria-live=polite>No run yet.</pre></section></div></div></main>
<script>__JS__
const SEED="__SEED__",F=["category_claim","found_at","submission_id","deposit_path","ad_urls","candidates","payment_gateway",
 "ticket_ref_ids","aduan_ref_ids","skip_codes"];
function form(){const o={seed_domain:SEED};F.forEach(k=>o[k]=$("#"+k).value);o.env_show_secrets=$("#env_show_secrets").checked;return o}
api("/"+SEED+"/input").then(j=>{F.forEach(k=>{const v=j[k];$("#"+k).value=Array.isArray(v)?v.join("\n"):(v||"")});
 $("#env_show_secrets").checked=!!j.env_show_secrets;
 const f=location.hash&&document.getElementById(location.hash.slice(1));  // from the chat Score panel's "Fill" link
 if(f&&f.matches("input,textarea,select")){f.scrollIntoView({block:"center"});f.focus()}});
async function save(){await api("/"+SEED+"/input",form())}
$("#f").onsubmit=async e=>{e.preventDefault();try{await save();say($("#msg"),"Saved.",1)}catch(x){say($("#msg"),x.message)}};
document.querySelectorAll("button[data-cmd]").forEach(b=>b.onclick=async()=>{
 try{await save();await api("/"+SEED+"/run",{cmd:b.dataset.cmd});say($("#msg"),"Started: "+b.textContent,1);poll()}catch(x){say($("#msg"),x.message)}});
let timer,subKey=null;async function poll(){clearTimeout(timer);let s;try{s=await api("/"+SEED+"/status")}catch(e){timer=setTimeout(poll,5000);return}
 const sk=JSON.stringify(s.submitted);if(sk!==subKey){subKey=sk;$("#subbox").replaceChildren(subBtn(SEED,s.submitted,j=>{
  $("#sub_msg").textContent=(j.at?"Marked submitted":"Unmarked")+" · "+j.sheet+".";poll();loadSheet()}))}
 $("#v2").hidden=!(s.v>=2);$("#v2").title=V2_TIP;
 const L=$("#log"),atEnd=L.scrollTop+L.clientHeight>=L.scrollHeight-20;L.textContent=s.log||"No run yet.";if(atEnd)L.scrollTop=L.scrollHeight;
 $("#state").replaceChildren(pill(s.state));document.querySelectorAll("button[data-cmd]").forEach(b=>b.disabled=s.state=="running"||(b.id=="approve"&&!s.candidates.length));
 const c=$("#cands");c.replaceChildren();s.candidates.forEach(x=>{const li=document.createElement("li");li.textContent=x.domain+" ";
  const sp=document.createElement("span");sp.textContent="via "+x.via.join(", ");li.appendChild(sp);c.appendChild(li)});
 $("#c_help").textContent=s.candidates.length?"Found from public signals and NOT fetched yet. Approving fetches each one read-only to compare signals.":"None waiting.";
 const k=s.outputs.join();if(k!==outKey){outKey=k;const sf=$("#submit-files");sf.replaceChildren();
  if(s.outputs.includes("claims.json")){const c=el("button","","Copy claims.json");c.type="button";c.onclick=()=>copyClaims(c);sf.append(c,dlLink("claims.json","dl"))}
  if(s.outputs.includes("dossier.pdf"))sf.appendChild(dlLink("dossier.pdf","dl"))}
 const o=$("#outs");o.replaceChildren();if(!s.outputs.length)o.innerHTML='<p class=empty>Nothing built yet.</p>';s.outputs.forEach(p=>{const a=document.createElement("a");a.href="/"+SEED+"/"+p;a.textContent=p;o.appendChild(a)});
 timer=setTimeout(poll,s.state=="running"?1500:8000)}
let outKey=null;
async function copyClaims(b){const t=await (await fetch("/"+SEED+"/claims.json",{cache:"no-store"})).text();
 try{await navigator.clipboard.writeText(t)}catch(e){const a=document.createElement("textarea");a.value=t;document.body.appendChild(a);a.select();document.execCommand("copy");a.remove()}
 const l=b.textContent;b.textContent="Copied";setTimeout(()=>b.textContent=l,1500)}
/* submission files download named after the site, e.g. apinaga.io-claims.json */
function dlLink(file,cls){const a=document.createElement("a");a.className=cls;a.href="/"+SEED+"/"+file+"?v="+Date.now();
 a.download=SEED+"-"+file;a.textContent="Download "+file.split(".").pop().toUpperCase();a.title="Saves as "+a.download;return a}
poll();
async function loadSheet(){const j=await api("/"+SEED+"/sheet"),kv=$("#sh_row");renderPending($("#sh_pend"),j.pending,loadSheet);
 $("#sh_suggest").disabled=$("#sh_claim").disabled=!j.enabled||!!j.error;if(sheetOff(kv,j))return;kv.replaceChildren();const r=j.rows[0];
 if(!r){kv.appendChild(el("p","empty","Not in the sheet yet. An approved change adds it as a new row."));return}
 ["Status","Checked by","Banks / e-wallets","Same operator as","Notes"].forEach(k=>{kv.append(el("dt","",k),el("dd","",r[k]||"–"))});
 $("#sh_claim").hidden=r["Checked by"]==j.me}
$("#sh_suggest").onclick=async()=>{try{const j=await api("/"+SEED+"/sheet",{op:"suggest"});say($("#sh_msg"),j.note||"Proposed. Review it below.",1);loadSheet()}
 catch(x){say($("#sh_msg"),x.message)}};
$("#sh_claim").onclick=async()=>{try{await api("/"+SEED+"/sheet",{op:"claim"});say($("#sh_msg"),"Claimed.",1);loadSheet()}catch(x){say($("#sh_msg"),x.message)}};
loadSheet();
</script></body></html>"""


def render(tpl: str, seed: str = "") -> str:
    here = "run" if seed else "home"
    return (tpl.replace("__CSS__", CSS).replace("__JS__", JS_COMMON).replace("__TOP__", theme.top(seed, here))
            .replace("__SEED__", seed))
