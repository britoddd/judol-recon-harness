"""Static run dashboard: output/<seed>/dashboard.html. One file, no server, no JS, no external fonts. Works offline."""
import json
from datetime import datetime, timezone
from html import escape as e

from . import claims as C
from . import theme, vault
from .stages import RECON

CSS = theme.CSS + """
.meta{display:flex;flex-wrap:wrap;gap:6px}.chip{display:inline-flex;align-items:center;gap:6px;height:28px;padding:0 10px;
 border:1px solid var(--alpha-400);border-radius:999px;font-size:13px;color:var(--gray-900);background:var(--bg-100)}
.chip b{color:var(--gray-1000);font-weight:500}.chip.sub{color:var(--green);border-color:rgba(98,192,115,.35);background:rgba(98,192,115,.08)}.chip.sub b{color:var(--green)}.tag{font:500 10px var(--mono);color:var(--amber);border:1px solid rgba(245,165,36,.3);
 border-radius:4px;padding:0 4px;margin-left:2px}
.kpis{grid-template-columns:repeat(auto-fit,minmax(170px,1fr));margin-bottom:16px}
.two{grid-template-columns:minmax(0,3fr) minmax(0,2fr);margin-bottom:16px;align-items:start}
.three{grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));margin-bottom:16px;align-items:start}
@media(max-width:900px){.two{grid-template-columns:1fr}}
.card{overflow-x:auto}.card>h2{margin-bottom:14px}
.kpi h2{font:500 13px var(--sans);color:var(--gray-900);margin:0}.kpi .v{font:600 32px/1.1 var(--sans);letter-spacing:-.04em;margin:10px 0 4px;
 font-variant-numeric:tabular-nums}.kpi .v .dim{font-size:18px;letter-spacing:0;color:var(--gray-700)}.kpi .s{font-size:13px;color:var(--gray-700)}
.bar{height:4px;background:var(--gray-200);border-radius:2px;overflow:hidden;margin-top:12px}.bar i{display:block;height:100%;background:var(--gray-1000)}
.alerts{list-style:none;margin:0 0 16px;padding:0;border:1px solid var(--alpha-400);border-radius:var(--r-lg);overflow:hidden;background:var(--bg-100)}
.alerts li{display:flex;gap:12px;align-items:flex-start;padding:12px 16px;border-bottom:1px solid var(--alpha-400);font-size:14px}
.alerts li:last-child{border-bottom:0}.alerts .pill{flex:none;min-width:58px;justify-content:center}
.cls{font:500 11px var(--mono);padding:1px 6px;border-radius:4px;border:1px solid}.AUTO{color:var(--blue)}.SEMI{color:var(--teal)}.JURI{color:var(--pink)}
.shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(280px,100%),1fr));gap:12px}
figure{margin:0;border:1px solid var(--alpha-400);border-radius:var(--r-md);overflow:hidden;background:var(--bg-200);transition:border-color .15s}
figure:hover{border-color:var(--gray-500)}figure img{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;object-position:top;transition:transform .3s}
figure:hover img{transform:scale(1.02)}figure a{display:block;overflow:hidden}
figcaption{padding:8px 12px;font-size:12.5px;color:var(--gray-900);border-top:1px solid var(--alpha-400)}figcaption b{color:var(--gray-1000);font-weight:500}
details{background:var(--bg-100);border:1px solid var(--alpha-400);border-radius:var(--r-lg);margin-bottom:16px;overflow:hidden}
summary{cursor:pointer;padding:14px 20px;font-weight:500;list-style:none;display:flex;align-items:center;gap:8px;transition:background .15s}
summary:hover{background:var(--alpha-200)}summary::-webkit-details-marker{display:none}
summary:before{content:"";width:6px;height:6px;border-right:1.5px solid var(--gray-900);border-bottom:1.5px solid var(--gray-900);
 transform:rotate(-45deg);transition:transform .2s;margin-right:4px}details[open] summary:before{transform:rotate(45deg)}
details>div{border-top:1px solid var(--alpha-400);max-height:520px;overflow:auto}details>div>ul{padding:16px 20px 16px 36px}
ul.files{columns:3 240px;overflow-wrap:anywhere;margin:0;font:12.5px/1.8 var(--mono)}
footer{color:var(--gray-700);font:12px var(--mono);margin-top:32px;padding-top:20px;border-top:1px solid var(--alpha-400)}
/* phones: table rows stack; short cells (code, badges, numbers) share a line, long text takes the full width below */
.cls{white-space:nowrap}
@media(max-width:640px){:is(.card,details) table,:is(.card,details) tbody{display:block}:is(.card,details) tr:has(th){display:none}
 :is(.card,details) tr{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;padding:10px 0;border-bottom:1px solid var(--alpha-400)}
 details tr{padding:10px 16px}:is(.card,details) tr:last-child{border-bottom:0}:is(.card,details) td{border:0;padding:0}
 :is(.card,details) td:is(.wrapc,.dim,:not([class]):not(:has(.pill,.cls,.dim))):not(:first-child){flex-basis:100%;order:1}}
"""

ICON = {  # inline SVG (Lucide-style), aria-hidden: the text label carries the meaning
    "ok": '<path d="M20 6 9 17l-5-5"/>',
    "err": '<path d="M18 6 6 18M6 6l12 12"/>',
    "warn": '<path d="M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
    "idle": '<path d="M5 12h14"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4m0-4h.01"/>',
}


def icon(k):
    return (f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{ICON[k]}</svg>')


def pill(kind, label):
    return f'<span class="pill {kind}">{icon(kind)}{e(label)}</span>'


def _status(d: dict) -> tuple[str, str]:
    if not d:
        return "idle", "not run"
    if d.get("error"):
        return "err", "failed"
    if d.get("skipped"):
        return "warn", "skipped"
    return "ok", "ok"


def _summary(stage: str, d: dict) -> str:
    g = d.get("get") or {}
    if d.get("error"):
        return d["error"]
    if d.get("skipped"):
        return d["skipped"]
    s = {
        "liveness": lambda: f"HTTP {g.get('status')} → {d.get('final_url', '')}",
        "dns": lambda: f"A {', '.join(d.get('A', [])) or '-'} · NS {', '.join(d.get('NS', [])) or '-'}",
        "archive": lambda: f"{', '.join(a.get('asn', '?') + ' ' + a.get('name', '') for a in d.get('asn', [])) or 'no ASN'} · "
                           f"urlscan {'yes' if d.get('urlscan') else 'no'} · wayback {'yes' if d.get('wayback') else 'no'}",
        "whois": lambda: f"{d.get('registrar') or '-'} · created {str(d.get('creation_date') or '-')[:10]}",
        "tls": lambda: f"{len((d.get('leaf') or {}).get('san', []))} SAN · {len(d.get('crtsh', []))} crt.sh certs",
        "favicon": lambda: f"mmh3 {d.get('mmh3')}",
        "fingerprint": lambda: " · ".join(x for x in [d.get("server"), d.get("cdn")] + d.get("tech", []) if x) or "-",
        "content": lambda: f"{'judol signals' if d.get('judol_like') else 'weak signals'} · {len(d.get('keywords', []))} keywords"
                           f" · {d.get('placement', '-')} · {len(d.get('judol_pages', []))}/{len(d.get('crawl', []))} crawled judol",
        "altlinks": lambda: f"{len(d.get('mirrors', []))} mirror(s) · {len(d.get('hreflang', []))} hreflang domain(s)",
        "payment": lambda: f"HTTP {d.get('status')} · path from {d.get('path_source')}"
                           f" · named: {', '.join(d.get('methods_named', [])) or '-'}",
        "trackers": lambda: f"{sum(len(v) for v in d.get('ids', {}).values())} tracker ID(s)",
        "paths": lambda: f"{sum(1 for r in d.get('results', []) if r.get('exposure'))} exposure(s) / {len(d.get('results', []))} paths",
        "nuclei": lambda: f"{len(d.get('findings', []))} finding(s)",
        "redirects": lambda: f"{len(d.get('chains', []))} chain(s)",
        "screenshots": lambda: f"{len([x for x in d.get('shots', []) if 'error' not in x])} image(s)",
        "classify": lambda: f"model says {d.get('category')} · {len((d.get('rejected') or {}).get('payment', []))} field(s) rejected",
        "cluster": lambda: (f"{len(d.get('validated', []))}/{len(d.get('members', []))} validated"
                            if d.get("approved") else f"{len(d.get('candidates', {}))} candidate(s) await APPROVE=1"),
    }.get(stage)
    try:
        return s() if s and d else ""
    except Exception:
        return ""


def _alerts(A, inp, rows, out) -> list[tuple[str, str]]:
    a = []
    if not A["classify"].get("ai_used"):
        a.append(("err", "ai_used is empty. Handbook §4.2: a submission without DeepSeek (Netra) usage is incomplete."))
    if inp.get("found_at"):
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(inp["found_at"])).total_seconds() / 3600
        if age > 24:
            a.append(("err", f"found_at is {age:.0f}h old. Handbook §5.1 allows at most 24h before submit."))
    for st in [s.rstrip("_") for s in RECON] + ["cluster"]:
        if (A.get(st) or {}).get("error"):
            a.append(("err", f"Stage {st} failed: {A[st]['error'][:160]}"))
    cl = A["cluster"]
    if cl and not cl.get("approved") and cl.get("candidates"):
        a.append(("warn", f"{len(cl['candidates'])} cluster candidate(s) are waiting. Review them, then run make cluster APPROVE=1."))
    if not (out / "manual").is_dir():
        a.append(("warn", "No real-browser screenshots in manual/. Headless captures have no URL bar or clock (handbook Do #1)."))
    if A["liveness"].get("rate_limited"):
        a.append(("err", "The site answered HTTP 429 (rate limited). Wait a few minutes, raise HARNESS_DELAY (e.g. 5), "
                         "and re-run make recon. Evidence from this run reflects the error page, not the site."))
    if A["payment"].get("login_wall") or (A["payment"] and not A["payment"].get("found")):
        a.append(("info", "No payment instruments on the public deposit page. PAY_* items cannot be claimed for this seed."))
    blocked = sum(1 for r in rows if r["status"] == "blocked-by-harness")
    if blocked:
        a.append(("info", f"{blocked} non-GET request(s) from the site's own scripts were blocked by the harness."))
    return a


def build(domain: str, inp: dict) -> str:
    A = C.gather(domain)
    inp = C.resolve(inp, A)
    claims = C.derive(A, inp)
    est = C.estimate(claims)
    out = vault.ddir(domain)
    log = out / "requests.log"
    rows = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()] if log.exists() else []
    stages = [s.rstrip("_") for s in RECON] + ["cluster"]
    st_ok = sum(1 for s in stages if _status(A.get(s) or {})[0] == "ok")
    cl = A["cluster"]
    auto = set(inp.get("auto", []))
    tagged = lambda k: e(str(inp.get(k))) + ('<span class="tag">auto</span>' if k in auto else "")
    classes = {c: sum(1 for x in claims if C.ITEMS.get(x["item_code"], (0, ""))[1] == c) for c in ("AUTO", "SEMI", "JURI")}
    methods = sorted({r["method"] for r in rows})
    bad = [r for r in rows if r["method"] not in ("GET", "HEAD") or not str(r["status"]).isdigit()]

    h = [f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f"<title>Recon · {e(domain)}</title><style>{CSS}</style><body>{theme.top(domain, 'dash')}<main class=wrap>"]
    h.append(f'<div class=head><div><div class=k>Run overview</div><h1 class=mono>{e(domain)}</h1></div><div class=meta>'
             f'<span class=chip>Category <b>{tagged("category_claim")}</b></span>'
             f'<span class=chip>Found <b>{tagged("found_at")}</b></span>'
             f'<span class=chip>Team <b>{e(str(inp.get("team")))}</b></span>'
             f'<span class=chip>Submission <b>{e(str(inp.get("submission_id", "SUB-PENDING")))}</b></span>'
             + (f'<span class="chip sub">Submitted <b>{datetime.fromisoformat(sub["at"]).astimezone(C.WIB):%Y-%m-%d %H:%M} WIB</b></span>'
                if (sub := vault.load(domain, "submitted", {})) else "") + '</div></div>')

    # KPI row
    pct = min(100, est["capped"] * 5)
    h.append('<section class="grid kpis" aria-label="Summary">')
    h.append(f'<div class="card kpi"><h2>Score estimate</h2><div class=v>{est["capped"]}<span class=dim>/20</span></div>'
             f'<div class=s>{est["raw"]} raw before cap · not final</div><div class=bar role=img aria-label="{est["capped"]} of 20">'
             f'<i style="width:{pct}%"></i></div></div>')
    h.append(f'<div class="card kpi"><h2>Claims</h2><div class=v>{len(claims)}</div><div class=s>'
             f'{classes["AUTO"]} AUTO · {classes["SEMI"]} SEMI · {classes["JURI"]} JURI</div></div>')
    h.append(f'<div class="card kpi"><h2>Stages</h2><div class=v>{st_ok}<span class=dim>/{len(stages)}</span></div>'
             f'<div class=s>completed without error</div></div>')
    h.append(f'<div class="card kpi"><h2>Cluster</h2><div class=v>{cl.get("size_with_seed", 1) if cl.get("approved") else "–"}</div>'
             f'<div class=s>{"domains incl. seed · " + ", ".join(cl.get("signal_types", [])) if cl.get("approved") else "not validated yet"}</div></div>')
    h.append(f'<div class="card kpi"><h2>Requests</h2><div class=v>{len(rows)}</div><div class=s>{" / ".join(methods) or "-"} · '
             f'{len(bad)} blocked or failed</div></div>')
    ai = A["classify"].get("ai_used")
    h.append(f'<div class="card kpi"><h2>AI (Netra)</h2><div class=v style="font-size:20px;margin-top:8px">'
             f'{pill("ok", "used") if ai else pill("err", "not used")}</div><div class=s>{e(ai or "set NETRA_API_KEY")}</div></div>')
    h.append("</section>")

    al = _alerts(A, inp, rows, out)
    if al:
        h.append('<ul class=alerts aria-label="Things to check">' + "".join(
            f'<li class="{k}">{pill(k if k != "info" else "idle", {"err": "fix", "warn": "check", "info": "note"}[k])}<span>{e(m)}</span></li>'
            for k, m in al) + "</ul>")

    # claims + stages
    h.append('<div class="grid two"><section class=card><h2>Claims → claims.json</h2>')
    if claims:
        h.append("<table><tr><th>item_code</th><th>Basis</th><th class=num>Pts</th><th>Class</th></tr>")
        for c in claims:
            pt, cls = C.ITEMS.get(c["item_code"], ("?", "?"))
            ref = f' <span class=dim>ref {e(c["ref_id"])}</span>' if c.get("ref_id") else ""
            h.append(f'<tr><td class=code>{c["item_code"]}</td><td>{e(c["basis"])}{ref}</td><td class=num>{pt}</td>'
                     f'<td><span class="cls {cls}">{cls}</span></td></tr>')
        h.append("</table>")
    else:
        h.append('<p class=empty>No claim is supported by the evidence yet.</p>')
    h.append('<p class=empty style="margin-top:12px">ACT_* counts once (highest). Estimate only; the panel audit sets the score.</p></section>')
    h.append("<section class=card><h2>Pipeline</h2><table><tr><th>Stage</th><th>Status</th><th>Result</th></tr>")
    for st in stages:
        d = A.get(st) or {}
        k, lab = _status(d)
        h.append(f'<tr><td class=code><a href="{st}.json">{st}</a></td><td>{pill(k, lab)}</td>'
                 f'<td class=dim>{e(_summary(st, d))}</td></tr>')
    h.append("</table></section></div>")

    # findings
    p = C.payments(A)
    h.append('<div class="grid three"><section class=card><h2>Payment instruments</h2>')
    prow = [(f"{x.get('provider')}", x["number"], x.get("owner") or "-") for x in p["bank"] + p["ewallet"]]
    prow += [("QRIS", n, "NMID") for n in p["qris_nmid"]] + [("VA", x["number"], f"prefix {x.get('prefix')}") for x in p["va"]]
    h.append("<table><tr><th>Method</th><th>Number</th><th>Name / note</th></tr>" + "".join(
        f"<tr><td>{e(a)}</td><td class=wrapc>{e(b)}</td><td>{e(c)}</td></tr>" for a, b, c in prow) + "</table>"
             if prow else "<p class=empty>None found on the public deposit page.</p>")
    h.append("</section><section class=card><h2>Trackers & ads</h2>")
    ids, aud = A["trackers"].get("ids", {}), A["trackers"].get("audit", {})
    trow = [(k, v) for k, vs in ids.items() for v in vs] + [("play store", v) for v in aud.get("play_store", [])]
    h.append("<table><tr><th>Type</th><th>ID</th></tr>" + "".join(
        f"<tr><td>{e(k)}</td><td class=wrapc>{e(v)}</td></tr>" for k, v in trow) + "</table>"
             if trow else "<p class=empty>No tracker IDs found.</p>")
    h.append("</section><section class=card><h2>Exposed paths</h2><table><tr><th>Path</th><th>HTTP</th><th>Result</th></tr>")
    for r in A["paths"].get("results", []):
        k = "err" if r.get("exposure") else "idle"
        h.append(f'<tr><td class=wrapc>{e(r["path"])}</td><td class=num>{e(str(r.get("status")))}</td>'
                 f'<td>{pill(k, "exposed · " + r["exposure"]) if r.get("exposure") else "<span class=dim>not exposed</span>"}</td></tr>')
    h.append("</table></section></div>")

    if cl.get("approved") and cl.get("members"):
        h.append("<section class=card style='margin-bottom:16px'><h2>Cluster members</h2><table><tr><th>Domain</th><th>Source</th>"
                 "<th>Shared signals</th><th>Verdict</th></tr>")
        for m in cl["members"]:
            h.append(f'<tr><td class=code>{e(m["domain"])}</td><td class=dim>{e(", ".join(m["source"]))}</td>'
                     f'<td>{e(", ".join(m["signals"]) or "-")}</td>'
                     f'<td>{pill("ok", "member") if m["valid"] else pill("idle", "rejected")}</td></tr>')
        h.append("</table></section>")

    # screenshots (manual real-browser captures first)
    shots = [(f"manual/{f.name}", f.stem, "manual capture (real browser)") for f in sorted((out / "manual").glob("*.png"))] \
        if (out / "manual").is_dir() else []
    shots += [(s["file"], s["name"], f"{s['captured_at_utc']} UTC · headless") for s in A["screenshots"].get("shots", [])
              if s.get("kind") == "viewport" and "error" not in s]
    h.append("<section class=card style='margin-bottom:16px'><h2>Screenshots</h2>")
    h.append('<div class=shots>' + "".join(
        f'<figure><a href="{e(f)}"><img src="{e(f)}" alt="Screenshot of {e(n)} page" loading="lazy"></a>'
        f"<figcaption><b>{e(n)}</b> · {e(c)}</figcaption></figure>" for f, n, c in shots) + "</div>"
             if shots else "<p class=empty>No screenshots yet.</p>")
    h.append("</section>")

    # request log + files
    h.append(f"<details><summary>Request log · {len(rows)} request(s)</summary><div><table>"
             "<tr><th>Time (UTC)</th><th>Method</th><th>Status</th><th>URL</th></tr>")
    for r in rows[-2000:]:
        s = str(r["status"])
        k = "err" if r in bad else ("warn" if s.startswith(("4", "5")) else "ok")
        h.append(f'<tr><td class="code dim">{e(r["t"][11:19])}</td><td class=code>{e(r["method"])}</td>'
                 f'<td>{pill(k, s)}</td><td class=wrapc>{e(r["url"])}</td></tr>')
    h.append("</table></div></details>")
    files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file() and p.name != "dashboard.html")
    h.append(f"<details><summary>Evidence files · {len(files)}</summary><div><ul class=files>"
             + "".join(f'<li><a href="{e(f)}">{e(f)}</a></li>' for f in files) + "</ul></div></details>")
    h.append(f"<footer>Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} UTC · read-only harness · "
             "GET/HEAD only · estimate is indicative, not the final score</footer></main></body></html>")
    path = out / "dashboard.html"
    path.write_text("\n".join(h), encoding="utf-8")
    return str(path)
