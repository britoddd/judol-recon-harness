"""Static run dashboard: output/<seed>/dashboard.html. One file, no server, no JS. Open it in any browser."""
import json
from html import escape as e

from . import claims as C
from . import vault
from .stages import RECON

CSS = """body{font:14px system-ui,sans-serif;margin:24px auto;max-width:1200px;padding:0 16px;color:#1b1b1b}
h1{margin:0}h2{margin-top:32px;border-bottom:1px solid #ddd;padding-bottom:4px}.muted{color:#666}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:4px 8px;text-align:left;vertical-align:top}
th{background:#f3f3f3}.ok{color:#11772d}.err{color:#b3261e}.skip{color:#8a6d00}code{font-size:12px;word-break:break-all}
.shots{display:flex;flex-wrap:wrap;gap:12px}.shots figure{margin:0;width:380px}.shots img{width:100%;border:1px solid #ccc}
details summary{cursor:pointer}pre{background:#f6f6f6;padding:8px;overflow:auto;max-height:400px;font-size:12px}"""


def _status(d: dict) -> tuple[str, str]:
    if not d:
        return "skip", "not run"
    if d.get("error"):
        return "err", d["error"]
    if d.get("skipped"):
        return "skip", d["skipped"]
    return "ok", "ok"


def _summary(stage: str, d: dict) -> str:
    """One line of what the stage found."""
    g = d.get("get") or {}
    s = {
        "liveness": lambda: f"HTTP {g.get('status')} {d.get('final_url', '')}",
        "dns": lambda: f"A {', '.join(d.get('A', []))} | NS {', '.join(d.get('NS', []))}",
        "archive": lambda: f"{', '.join(a.get('asn', '?') + ' ' + a.get('name', '') for a in d.get('asn', []))} | "
                           f"urlscan {'yes' if d.get('urlscan') else 'no'} | wayback {'yes' if d.get('wayback') else 'no'}",
        "whois": lambda: f"{d.get('registrar')} | created {d.get('creation_date')} | abuse {d.get('abuse_contact')}",
        "tls": lambda: f"{len((d.get('leaf') or {}).get('san', []))} SAN | {len(d.get('crtsh', []))} crt.sh rows",
        "favicon": lambda: f"mmh3 {d.get('mmh3')}",
        "fingerprint": lambda: f"{d.get('server')} | cdn {d.get('cdn')} | {', '.join(d.get('tech', []))}",
        "content": lambda: f"judol_like={d.get('judol_like')} | {', '.join(d.get('keywords', [])[:8])}",
        "altlinks": lambda: f"{len(d.get('mirrors', []))} mirror(s) {', '.join(d.get('mirrors', [])[:5])}",
        "payment": lambda: f"HTTP {d.get('status')} | bank {len(d.get('bank', []))} ewallet {len(d.get('ewallet', []))} "
                           f"qris {len(d.get('qris_nmid', []))} va {len(d.get('va', []))}",
        "trackers": lambda: "; ".join(f"{k}: {', '.join(v)}" for k, v in d.get("ids", {}).items() if v) or "none",
        "paths": lambda: "; ".join(f"{r['path']} {r.get('status')}{' EXPOSED:' + r['exposure'] if r.get('exposure') else ''}"
                                   for r in d.get("results", [])),
        "nuclei": lambda: f"{len(d.get('findings', []))} finding(s)",
        "redirects": lambda: "; ".join(f"{c['start']} -> {len(c['hops'])} hop(s)" for c in d.get("chains", [])),
        "screenshots": lambda: f"{len([x for x in d.get('shots', []) if 'error' not in x])} image(s)",
        "classify": lambda: f"{d.get('category')} | verified pay {len((d.get('verified') or {}).get('payment', []))}, "
                            f"rejected {len((d.get('rejected') or {}).get('payment', []))}",
        "cluster": lambda: (f"{len(d.get('validated', []))} validated of {len(d.get('members', []))} | {', '.join(d.get('signal_types', []))}"
                            if d.get("approved") else f"{len(d.get('candidates', {}))} candidate(s) waiting for APPROVE=1"),
    }.get(stage)
    try:
        return s() if s and d else ""
    except Exception:
        return ""


def build(domain: str, inp: dict) -> str:
    A = C.gather(domain)
    inp = C.resolve(inp, A)
    claims = C.derive(A, inp)
    est = C.estimate(claims)
    out = vault.ddir(domain)
    h = [f"<!doctype html><meta charset=utf-8><title>Recon {e(domain)}</title><style>{CSS}</style>",
         f"<h1>{e(domain)}</h1><p class=muted>Team {e(str(inp.get('team')))} | found_at {e(str(inp.get('found_at')))} | "
         f"category {e(str(inp.get('category_claim')))}" + (f" | auto-filled: {', '.join(inp['auto'])}" if inp.get("auto") else "") +
         f" | deposit path from {e(str(A['payment'].get('path_source')))}</p>"]

    h.append("<h2>Stages</h2><table><tr><th>Stage</th><th>Status</th><th>Captured (UTC)</th><th>Result</th><th>Raw</th></tr>")
    for st in [s.rstrip("_") for s in RECON] + ["cluster"]:
        d = A.get(st) or vault.load(domain, st, {})
        cls, msg = _status(d)
        h.append(f"<tr><td>{st}</td><td class={cls}>{e(msg)}</td><td>{e(str(d.get('captured_at', '')))}</td>"
                 f"<td>{e(_summary(st, d))}</td><td><a href='{st}.json'>json</a></td></tr>")
    h.append("</table>")

    h.append(f"<h2>Claims ({len(claims)})</h2><table><tr><th>item_code</th><th>Basis</th><th>Points</th><th>Class</th></tr>")
    for c in claims:
        pt, cl = C.ITEMS.get(c["item_code"], ("?", "?"))
        h.append(f"<tr><td>{c['item_code']}</td><td>{e(c['basis'])}</td><td>{pt}</td><td>{cl}</td></tr>")
    h.append(f"</table><p><b>{est['raw']} → {est['capped']}</b> <span class=muted>{e(est['label'])}</span></p>")
    if not A["classify"].get("ai_used"):
        h.append("<p class=err>ai_used is empty: handbook §4.2 requires DeepSeek (Netra) usage.</p>")

    shots = [s for s in A["screenshots"].get("shots", []) if s.get("kind") == "viewport" and "error" not in s]
    if shots:
        h.append("<h2>Screenshots</h2><div class=shots>")
        for s in shots:
            h.append(f"<figure><a href='{e(s['file'])}'><img src='{e(s['file'])}'></a><figcaption>{e(s['name'])} | "
                     f"{e(s['final_url'])}<br>{e(s['captured_at_utc'])} UTC</figcaption></figure>")
        h.append("</div>")

    log = out / "requests.log"
    rows = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()] if log.exists() else []
    bad = [r for r in rows if r["method"] not in ("GET", "HEAD") or not str(r["status"]).isdigit()]
    h.append(f"<h2>Requests ({len(rows)})</h2><p>Methods: {e(', '.join(sorted({r['method'] for r in rows})))} | "
             f"blocked/errors: <span class={'err' if bad else 'ok'}>{len(bad)}</span></p>"
             "<details><summary>Show full request log</summary><table><tr><th>Time</th><th>Method</th><th>Status</th><th>URL</th></tr>")
    for r in rows[-2000:]:
        cls = "err" if r in bad else ("skip" if str(r["status"]).startswith(("4", "5")) else "")
        h.append(f"<tr><td>{e(r['t'])}</td><td>{e(r['method'])}</td><td class='{cls}'>{e(str(r['status']))}</td>"
                 f"<td><code>{e(r['url'])}</code></td></tr>")
    h.append("</table></details>")

    files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file() and p.name != "dashboard.html")
    h.append("<h2>Files</h2><ul>" + "".join(f"<li><a href='{e(f)}'>{e(f)}</a></li>" for f in files) + "</ul>")
    path = out / "dashboard.html"
    path.write_text("\n".join(h), encoding="utf-8")
    return str(path)
