"""CLI: python -m harness {recon|cluster|claims|dossier|report-draft|all} --input input.json [--domain D] [--dry-run] [--approve]"""
import argparse
import json
import sys
from datetime import datetime, timezone

from . import chat, dashboard, dossier, hunt, report, vault, web
from .net import Net
from .parsers import normalize_domain
from .stages import RECON, Ctx, run_stage

CATEGORIES = ("judol", "penipuan", "ilegal_lain", "tidak_yakin")


def load_input(path, domain):
    inp = json.load(open(path, encoding="utf-8")) if path else {}
    seed = normalize_domain(domain or inp.get("seed_domain") or "")
    if inp.get("seed_domain") and normalize_domain(inp["seed_domain"]) != seed:
        sys.exit(f"DOMAIN={seed} does not match input seed_domain={inp['seed_domain']}")
    inp["seed_domain"] = seed
    if inp.get("category_claim") and inp["category_claim"] not in CATEGORIES:
        sys.exit(f"category_claim must be one of {CATEGORIES}")
    if inp.get("found_at"):
        t = datetime.fromisoformat(inp["found_at"])
        if t.tzinfo is None:
            sys.exit("found_at needs a time zone (ISO 8601, e.g. 2026-12-05T14:20:00+07:00)")
        age = (datetime.now(timezone.utc) - t).total_seconds() / 3600
        if age > 24:
            print(f"WARNING: found_at is {age:.1f}h old; handbook wants <= 24h before submit.")
    for d in inp.get("candidates") or []:
        normalize_domain(d)
    return inp


def main():
    ap = argparse.ArgumentParser(prog="harness")
    ap.add_argument("cmd", choices=["web", "hunt", "chat", "recon", "cluster", "claims", "dossier", "report-draft", "dashboard", "all"])
    ap.add_argument("--input", default="input.json")
    ap.add_argument("--domain")
    ap.add_argument("--dry-run", action="store_true", help="print planned requests, send nothing")
    ap.add_argument("--approve", action="store_true", help="allow fetching public-signal cluster candidates")
    ap.add_argument("--stage", help="run a single recon stage (e.g. payment)")
    ap.add_argument("--keyword", default="gacor", help="hunt: keyword to look for in certificate names")
    ap.add_argument("--days", type=int, default=3, help="hunt: only certificates issued in the last N days")
    a = ap.parse_args()
    if a.cmd == "web":
        web.run()
        return
    if a.cmd == "hunt":
        vault.OUT.mkdir(parents=True, exist_ok=True)
        rows = hunt.hunt(Net(vault.OUT / "hunt-requests.log", a.dry_run), a.keyword, a.days)
        for r in rows:
            print(f"{r['newest_cert'][:16]}  {r['certs']:3d} cert(s)  {r['domain']}")
        print(f"\n{len(rows)} domain(s). None were contacted. Open a few in your own browser, pick a live judol site "
              "with a public deposit page, then: make init DOMAIN=<it>")
        return
    inp = load_input(a.input, a.domain)
    d = inp["seed_domain"]
    if a.cmd == "chat":
        chat.run(d)
        return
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
