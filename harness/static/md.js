/* Shared markdown renderer: the seed chat (chat.html) and the Seeds-page orchestrator. Escape first, then format.
   Quotes are escaped too, so a link URL in model output (which can echo page text) cannot leave its href attribute. */
const esc=s=>String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;");
function inline(s){return esc(s).replace(/`([^`]+)`/g,"<code>$1</code>").replace(/\*\*([^*]+)\*\*/g,"<strong>$1</strong>")
 .replace(/(^|[^*])\*([^*\n]+)\*/g,"$1<em>$2</em>").replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g,'<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')}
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
