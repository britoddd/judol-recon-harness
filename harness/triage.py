"""Quick triage: which sites are worth a full run? Runs only the cheap read-only stages (about 15-20 GET/HEAD per
site, no crt.sh, no nuclei, no browser, no DeepSeek, no cluster fetch), then:
  now    = the real claim rules (claims.derive) applied to what the quick stages proved,
  upside = items a full run would most likely add, each with the reason,
and ranks the sites. Indicative only: the model never sets a score and the panel's audit decides."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import autorun, sheet, vault
from . import claims as C
from .net import Net, utcnow
from .parsers import normalize_domain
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


def run(domains: list[str], workers: int = 4, one=None) -> list[dict]:
    """Sites in parallel (pacing is per host, so they do not slow each other); best potential first."""
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        rows = list(ex.map(one or _safe, domains))
    return sorted(rows, key=lambda r: (-r.get("potential", -1), -r.get("now", -1)))


def _safe(d: str) -> dict:
    try:
        return scan(d)
    except Exception as e:  # one broken site must not hide the others
        return {"domain": d, "error": f"{type(e).__name__}: {e}"}


def table(rows: list[dict]) -> str:
    lines = [f"{'domain':34s} {'HTTP':>4s} {'now':>4s} {'pot.':>4s}  verdict  category     why (top upside)"]
    for r in rows:
        if "error" in r or "skipped" in r:
            lines.append(f"{r['domain']:34s}  " + (f"error: {r['error']}" if "error" in r else f"skipped: {r['skipped']}")[:90])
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


# ---- team sheet: triage every row still to check. The "⚑ TRIAGE" segment in Notes is the lock between teammates'
# scanners: "scanning by X since T" while a scan runs, then the result. Taking it is a compare-and-set (the sheet
# refuses the write if Notes changed meanwhile), so two scanners never take the same row. Human Notes text is kept.
MARK = "⚑ TRIAGE"
STALE = 20 * 60  # a "scanning" lock older than this was left by a scanner that died: anyone may take it over


def _segs(notes) -> list[str]:
    return [x.strip() for x in str(notes or "").split(" | ") if x.strip()]


def _mark(notes) -> str:
    return next((x for x in _segs(notes) if x.startswith(MARK)), "")


def _with(notes, seg: str) -> str:
    return " | ".join([x for x in _segs(notes) if not x.startswith(MARK)] + ([seg] if seg else []))


def free(row: dict) -> bool:
    """Still to check, nobody on it (Checked by empty or ours), not triaged yet, not locked by a live scanner."""
    if str(row.get("Status", "")).strip() not in ("", "To check") or not autorun.ours(row):
        return False
    m = _mark(row.get("Notes"))
    if not m:
        return True
    if not m.startswith(MARK + " scanning"):
        return False  # already triaged, by anyone
    try:
        since = datetime.fromisoformat(m.rsplit(" since ", 1)[1])
    except (IndexError, ValueError):
        return True
    return (datetime.now(timezone.utc) - since).total_seconds() > STALE


def sheet_domains(rows: list[dict]) -> list[str]:
    out = []
    for r in rows:
        try:
            d = normalize_domain(str(r.get("Domain", "")))
        except ValueError:
            continue
        if d not in out and free(r):
            out.append(d)
    return out


def lock(d: str) -> str | None:
    """Take the row's triage lock. None when taken; otherwise why not (another scanner won, row changed)."""
    cur = sheet.row(d, fresh=True)
    if cur is None:
        return "no longer in the team sheet"
    if not free(cur):
        return "taken by another scanner or already checked"
    old = cur.get("Notes", "")
    seg = f"{MARK} scanning by {sheet.ME} since {utcnow()}"
    try:
        sheet.write(d, [{"col": "Notes", "old": old, "new": _with(old, seg)}], False)
    except RuntimeError as e:  # someone wrote Notes first: their lock wins
        return f"lost the lock: {str(e)[:100]}"
    return None


def release(d: str, r: dict) -> None:
    """Replace our lock with the result, so no scanner repeats the row. A failed scan drops the lock so others may
    retry. If our lock is gone (taken over as stale), the row is left alone."""
    old = (sheet.row(d, fresh=True) or {}).get("Notes", "")
    if not _mark(old).startswith(f"{MARK} scanning by {sheet.ME} since"):
        return
    seg = "" if "error" in r else (f"{MARK} {utcnow()[:10]} by {sheet.ME}: now {r['now']}, potensi {r['potential']}/20"
                                   f" -> {r['verdict']} (estimasi)")
    try:
        sheet.write(d, [{"col": "Notes", "old": old, "new": _with(old, seg)}], False)
    except RuntimeError:
        pass  # a teammate edited Notes meanwhile: the lock goes stale and the row is retried later


def _locked(d: str) -> dict:
    if why := lock(d):
        return {"domain": d, "skipped": why}
    r = _safe(d)
    try:
        release(d, r)
    except Exception as e:  # sheet down: the scan result is still saved locally
        r["sheet"] = f"result not written: {type(e).__name__}"
    return r


def run_sheet(workers: int = 4) -> list[dict]:
    """Every team-sheet row still to check that no other scanner has, each scanned under the sheet lock."""
    return run(sheet_domains(sheet.rows(fresh=True)), workers, one=_locked)
