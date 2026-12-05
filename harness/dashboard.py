"""Static run dashboard: output/<seed>/dashboard.html. One file, no server, no JS, no external fonts. Works offline."""
import json
from datetime import datetime, timezone
from html import escape as e

from . import claims as C
from . import vault
from .stages import RECON

CSS = """
:root{--bg:#0f172a;--card:#172033;--muted:#10192e;--fg:#e2e8f0;--fg2:#94a3b8;--line:rgba(255,255,255,.08);
--ok:#34d399;--warn:#fbbf24;--err:#f87171;--info:#60a5fa;--accent:#059669;--auto:#38bdf8;--semi:#a78bfa;--juri:#f472b6;
--sans:system-ui,-apple-system,"Segoe UI",Roboto,"Fira Sans",sans-serif;--mono:ui-monospace,"Fira Code",Consolas,monospace}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 var(--sans)}
a{color:var(--info);text-decoration:none}a:hover{text-decoration:underline}a:focus-visible,summary:focus-visible{outline:2px solid #fff;outline-offset:2px}
.wrap{max-width:1360px;margin:0 auto;padding:24px 20px 48px}
header{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:flex-end;justify-content:space-between;margin-bottom:20px}
h1{margin:0;font:600 26px/1.2 var(--mono);letter-spacing:-.01em;word-break:break-all}
h2{margin:0 0 12px;font-size:13px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--fg2)}
.meta{display:flex;flex-wrap:wrap;gap:8px}.chip{background:var(--muted);border:1px solid var(--line);border-radius:999px;
padding:3px 10px;font-size:13px;color:var(--fg2)}.chip b{color:var(--fg);font-weight:600}.tag{font-size:11px;color:var(--warn);margin-left:4px}
.grid{display:grid;gap:16px}.kpis{grid-template-columns:repeat(auto-fit,minmax(170px,1fr));margin-bottom:16px}
.two{grid-template-columns:minmax(0,3fr) minmax(0,2fr);margin-bottom:16px}.three{grid-template-columns:repeat(auto-fit,minmax(320px,1fr));margin-bottom:16px}
@media(max-width:900px){.two{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;min-width:0;overflow-x:auto}
.kpi .v{font:600 28px/1.1 var(--mono);margin:4px 0}.kpi .s{font-size:13px;color:var(--fg2)}
.bar{height:6px;background:var(--muted);border-radius:3px;overflow:hidden;margin-top:8px}.bar i{display:block;height:100%;background:var(--accent)}
.alerts{list-style:none;margin:0 0 16px;padding:0;display:grid;gap:8px}
.alerts li{display:flex;gap:10px;align-items:flex-start;background:var(--card);border:1px solid var(--line);border-left:3px solid var(--warn);
border-radius:8px;padding:10px 14px;font-size:14px}.alerts li.err{border-left-color:var(--err)}.alerts li.info{border-left-color:var(--info)}
table{width:100%;border-collapse:collapse;font-size:14px}th{text-align:left;font-weight:600;color:var(--fg2);font-size:12px;
text-transform:uppercase;letter-spacing:.05em;padding:6px 8px;border-bottom:1px solid var(--line)}
td{padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}tr:last-child td{border-bottom:0}
.code{font-family:var(--mono);font-size:13px;white-space:nowrap}.num{font-family:var(--mono);text-align:right;white-space:nowrap}
.dim{color:var(--fg2)}.wrapc{word-break:break-all;font-family:var(--mono);font-size:12.5px}
.pill{display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px;white-space:nowrap}
.pill svg{width:13px;height:13px}.ok{color:var(--ok);background:rgba(52,211,153,.1)}.warn{color:var(--warn);background:rgba(251,191,36,.1)}
.err{color:var(--err);background:rgba(248,113,113,.1)}.idle{color:var(--fg2);background:var(--muted)}
.cls{font:600 11px var(--mono);padding:2px 6px;border-radius:4px;border:1px solid}.AUTO{color:var(--auto)}.SEMI{color:var(--semi)}.JURI{color:var(--juri)}
.shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}
figure{margin:0;background:var(--muted);border:1px solid var(--line);border-radius:8px;overflow:hidden}
figure img{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;object-position:top}
figcaption{padding:8px 10px;font-size:12.5px;color:var(--fg2)}figcaption b{color:var(--fg)}
details{background:var(--card);border:1px solid var(--line);border-radius:10px;margin-bottom:16px}
summary{cursor:pointer;padding:14px 16px;font-weight:600;list-style:none}summary::-webkit-details-marker{display:none}
summary:before{content:"\\25B8";display:inline-block;margin-right:8px;transition:transform .2s}details[open] summary:before{transform:rotate(90deg)}
details>div{padding:0 16px 16px;max-height:520px;overflow:auto}
ul.files{columns:3 260px;margin:0;padding-left:18px;font-family:var(--mono);font-size:12.5px}
.alerts li.err,.alerts li.warn,.alerts li.info{color:var(--fg);background:var(--card)}
.empty{color:var(--fg2);font-size:14px;margin:0}footer{color:var(--fg2);font-size:12px;margin-top:24px}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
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
        "content": lambda: f"{'judol signals' if d.get('judol_like') else 'weak signals'} · {len(d.get('keywords', []))} keywords",
        "altlinks": lambda: f"{len(d.get('mirrors', []))} mirror(s)",
        "payment": lambda: f"HTTP {d.get('status')} · path from {d.get('path_source')}",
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
         f"<title>Recon · {e(domain)}</title><style>{CSS}</style><body><div class=wrap>"]
    h.append(f'<header><div><h2>Judol recon · run overview</h2><h1>{e(domain)}</h1></div><div class=meta>'
             f'<span class=chip>Category <b>{tagged("category_claim")}</b></span>'
             f'<span class=chip>Found <b>{tagged("found_at")}</b></span>'
             f'<span class=chip>Team <b>{e(str(inp.get("team")))}</b></span>'
             f'<span class=chip>Submission <b>{e(str(inp.get("submission_id", "SUB-PENDING")))}</b></span>'
             f'<a class=chip href="/seed/{e(domain)}" title="Needs make serve">Edit & run →</a>'
             f'<a class=chip href="/chat/{e(domain)}" title="Needs make serve">Ask DeepSeek →</a></div></header>')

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
        h.append(f'<tr><td class=code>{e(r["path"])}</td><td class=num>{e(str(r.get("status")))}</td>'
                 f'<td>{pill(k, "exposed: " + r["exposure"]) if r.get("exposure") else pill("idle", "not exposed")}</td></tr>')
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
             "GET/HEAD only · estimate is indicative, not the final score</footer></div></body></html>")
    path = out / "dashboard.html"
    path.write_text("\n".join(h), encoding="utf-8")
    return str(path)
