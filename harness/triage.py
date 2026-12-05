"""Quick triage: which sites are worth a full run? Runs only the cheap read-only stages (about 15-20 GET/HEAD per
site, no crt.sh, no nuclei, no browser, no DeepSeek, no cluster fetch), then:
  now    = the real claim rules (claims.derive) applied to what the quick stages proved,
  upside = items a full run would most likely add, each with the reason,
and ranks the sites. Indicative only: the model never sets a score and the panel's audit decides."""
import json
from concurrent.futures import ThreadPoolExecutor

from . import claims as C
from . import vault
from .net import Net, utcnow
from .stages import Ctx, run_stage
from .stages.cluster import candidates

QUICK = ["liveness", "dns_", "archive", "whois_", "favicon", "fingerprint", "content", "altlinks", "payment",
         "trackers", "paths"]


def upside(A: dict, have: set[str], cands: dict) -> list[dict]:
    """Points a full run is likely to add on top of 'now'. Conservative: only items with a concrete lead."""
    out = []
    add = lambda code, why: code not in have and out.append({"item_code": code, "points": C.POINTS[code], "why": why})
    con, pay = A["content"], A["payment"]
    if A["liveness"].get("alive") and C.rule_judol(con):
        add("EVID_BASIC", "live judol site: needs only the screenshot stage")
    strong = [d for d, w in cands.items() if any(x.startswith("vault:") or x in ("san", "altlinks") for x in w)]
    if strong:
        add("KLASTER_SIG2", f"{len(strong)} candidate(s) with a strong lead: {', '.join(strong[:3])}")
        if len(strong) >= 2:
            add("KLASTER_3", "two or more strong-lead candidates")
    elif cands:
        add("KLASTER_SIG1", f"{len(cands)} candidate(s) from hreflang / crt.sh only; needs a shared favicon or tracker")
    for kind, code in (("bank", "PAY_BANK"), ("ewallet", "PAY_EWALLET")):
        if any(not x.get("owner") for x in pay.get(kind, [])):
            add(code, f"{kind} number shown without an owner name: check the deposit page by hand")
    if pay.get("login_wall"):
        out.append({"item_code": "PAY_*", "points": 0, "why": "deposit page is behind a login: out of scope (no account)"})
    return out


def scan(domain: str) -> dict:
    ctx = Ctx(domain, {"seed_domain": domain}, Net(vault.ddir(domain) / "requests.log"), extra={"quick": True, "max_pages": 3})
    for s in QUICK:
        run_stage(ctx, s)
        if s == "liveness" and not ctx.load("liveness").get("alive"):
            break  # dead or blocked: nothing else is worth a request
    A = C.gather(domain)
    now = C.derive(A, C.resolve({"seed_domain": domain}, A))
    have = {c["item_code"] for c in now}
    up = upside(A, have, candidates(ctx) if A["liveness"].get("alive") else {})
    est, best = C.estimate(now), C.estimate(now + [{"item_code": u["item_code"]} for u in up if u["item_code"] in C.ITEMS])
    live, con = A["liveness"], A["content"]
    out = {"domain": domain, "at": utcnow(), "status": (live.get("get") or {}).get("status"),
           "alive": bool(live.get("alive")), "category": C.auto_category(A) if con else None,
           "placement": con.get("placement"), "now": est["capped"], "potential": best["capped"],
           "claims_now": [c["item_code"] for c in now], "upside": up,
           "verdict": "dig" if best["capped"] >= 8 else "maybe" if best["capped"] >= 4 else "skip",
           "label": "ESTIMASI indikatif dari scan cepat, bukan skor final"}
    vault.save(domain, "triage", out)
    return out


def run(domains: list[str], workers: int = 4) -> list[dict]:
    """Sites in parallel (pacing is per host, so they do not slow each other); best potential first."""
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        rows = list(ex.map(_safe, domains))
    return sorted(rows, key=lambda r: (-r.get("potential", -1), -r.get("now", -1)))


def _safe(d: str) -> dict:
    try:
        return scan(d)
    except Exception as e:  # one broken site must not hide the others
        return {"domain": d, "error": f"{type(e).__name__}: {e}"}


def table(rows: list[dict]) -> str:
    lines = [f"{'domain':34s} {'HTTP':>4s} {'now':>4s} {'pot.':>4s}  verdict  category     why (top upside)"]
    for r in rows:
        if "error" in r:
            lines.append(f"{r['domain']:34s}  error: {r['error'][:80]}")
            continue
        why = "; ".join(f"+{u['points']} {u['item_code']}" for u in r["upside"][:3]) or "-"
        lines.append(f"{r['domain']:34s} {str(r['status']):>4s} {r['now']:>4d} {r['potential']:>4d}  {r['verdict']:7s}  "
                     f"{str(r['category']):12s} {why}")
    lines.append("now = claims the quick scan already proves; pot. = now + likely full-run items. "
                 "Estimates only (cap 20 per site), not the final score.")
    return "\n".join(lines)


def dump(rows: list[dict]) -> str:
    p = vault.OUT / "_triage" / f"triage-{utcnow()[:19].replace(':', '')}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return str(p)
