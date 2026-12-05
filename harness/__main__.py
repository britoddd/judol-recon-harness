"""CLI: python -m harness {recon|cluster|claims|dossier|report-draft|all} --input input.json [--domain D] [--dry-run] [--approve]"""
import argparse
import json
import sys
from datetime import datetime, timezone

from . import chat, dashboard, dossier, hunt, inputs, report, vault, web
from .net import Net
from .stages import RECON, Ctx, run_stage

def load_input(path, domain):
    try:
        inp = inputs.load(path, domain)
    except ValueError as e:
        sys.exit(f"input error: {e}")
    if inp.get("found_at"):
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(inp["found_at"])).total_seconds() / 3600
        if age > 24:
            print(f"WARNING: found_at is {age:.1f}h old; handbook wants <= 24h before submit.")
    return inp


def main():
    ap = argparse.ArgumentParser(prog="harness")
    ap.add_argument("cmd", choices=["web", "doctor", "hunt", "triage", "chat", "recon", "cluster", "claims", "dossier", "report-draft", "dashboard", "all"])
    ap.add_argument("--input", default="input.json", help="optional; team/contact and per-seed fields can live in output/")
    ap.add_argument("--domain")
    ap.add_argument("--dry-run", action="store_true", help="print planned requests, send nothing")
    ap.add_argument("--approve", action="store_true", help="allow fetching public-signal cluster candidates")
    ap.add_argument("--stage", help="run a single recon stage (e.g. payment)")
    ap.add_argument("--capture", help="screenshot one path on the seed only, e.g. /promo (GET, read-only)")
    ap.add_argument("--keyword", default="gacor", help="hunt: keyword to look for in certificate names")
    ap.add_argument("--days", type=int, default=3, help="hunt: only certificates issued in the last N days")
    ap.add_argument("--domains", default="", help="triage: sites to score quickly, comma or space separated")
    ap.add_argument("--list", help="triage: file with one site per line (# comments allowed)")
    ap.add_argument("--workers", type=int, default=4, help="triage: sites scanned in parallel")
    ap.add_argument("--sheet", action="store_true",
                    help="triage: every team-sheet row still to check; a lock in Notes stops teammates' scanners repeating a row")
    a = ap.parse_args()
    if a.cmd == "triage" and a.sheet:
        from . import triage
        if a.dry_run:
            sys.exit("triage has no dry-run; use: recon --domain <site> --dry-run")
        try:
            rows = triage.run_sheet(a.workers)
        except RuntimeError as e:  # sheet not set up or unreachable
            sys.exit(f"triage: {e}")
        print("\n" + (triage.table(rows) if rows else "Nothing to scan: every row is checked, claimed or already triaged.")
              + (f"\n\nfull results -> {triage.dump(rows)}" if rows else ""))
        return
    if a.cmd == "triage":
        from . import parsers, triage
        raw = a.domains.replace(",", " ").split()
        if a.list:
            with open(a.list, encoding="utf-8") as f:
                raw += [ln.split("#")[0].strip() for ln in f]
        try:
            ds = list(dict.fromkeys(parsers.normalize_domain(x) for x in raw if x))
        except ValueError as e:
            sys.exit(f"triage: {e}")
        if not ds:
            sys.exit("triage: give sites with --domains a.com,b.com or --list sites.txt")
        if a.dry_run:
            sys.exit("triage has no dry-run; use: recon --domain <site> --dry-run")
        rows = triage.run(ds, a.workers)
        print("\n" + triage.table(rows) + f"\n\nfull results -> {triage.dump(rows)}")
        return
    if a.cmd == "doctor":
        from . import doctor
        sys.exit(doctor.run())
    if a.cmd == "web":
        web.run()
        return
    if a.cmd == "hunt":
        vault.OUT.mkdir(parents=True, exist_ok=True)
        rows = hunt.hunt(Net(vault.OUT / "hunt-requests.log", a.dry_run), a.keyword, a.days)
        for r in rows:
            print(f"{r['newest_cert'][:16]}  {r['certs']:3d} cert(s)  {r['domain']}")
        print(f"\n{len(rows)} domain(s). None were contacted. Open a few in your own browser, pick a live judol site "
              "with a public deposit page, then open it in the web UI (make serve) or: make all DOMAIN=<it>")
        return
    inp = load_input(a.input, a.domain)
    d = inp["seed_domain"]
    if a.cmd == "chat":
        chat.run(d)
        return
    if a.capture:
        try:
            inp["capture_paths"] = [inputs.seed_path(a.capture)]
        except ValueError as e:
            sys.exit(str(e))
        a.stage = "screenshots"
    ctx = Ctx(d, inp, Net(vault.ddir(d) / "requests.log", a.dry_run), a.dry_run, a.approve)

    if a.cmd in ("recon", "all"):
        for s in ([a.stage] if a.stage else RECON):
            run_stage(ctx, s)
    if a.cmd in ("cluster", "all"):
        run_stage(ctx, "cluster")
    if a.dry_run:
        return
    if a.cmd in ("claims", "dossier", "all"):
        cj, est, pdf = dossier.build(d, inp, write_pdf=a.cmd != "claims")
        print(json.dumps(cj, indent=2, ensure_ascii=False))
        print(f"\n{est['label']}: {est['raw']} -> {est['capped']} after cap" +
              (f" (+ unknown: {', '.join(est['unknown_codes'])})" if est["unknown_codes"] else ""))
        print(f"claims.json -> {vault.OUT / d / 'claims.json'}")
        if cj.get("found_at"):
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(cj["found_at"])).total_seconds() / 3600
            if age > 24:
                print(f"WARNING: found_at is {age:.1f}h old; handbook §5.1 allows at most 24h before submit.")
        if not cj["ai_used"]:
            print("WARNING: ai_used is empty. Handbook §4.2: a submission without DeepSeek (Netra) usage is incomplete. "
                  "Set NETRA_API_KEY and re-run: python -m harness recon --stage classify")
        if a.cmd != "claims":
            print(f"dossier     -> {pdf} ({pdf.stat().st_size / 1e6:.2f} MB)")
    if a.cmd in ("report-draft", "all"):
        for f in report.build(d, inp):
            print(f"draft (NOT sent) -> {f}")
    print(f"dashboard   -> {dashboard.build(d, inp)}")


if __name__ == "__main__":
    main()
