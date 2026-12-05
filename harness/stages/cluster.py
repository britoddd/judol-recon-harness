"""Cluster discovery + validation. Candidates come only from public signals (cert SAN, crt.sh, the seed's own
alt-link page, user-supplied list). Fetching a candidate requires --approve (CLAUDE.md §15)."""
import dns.resolver

from .. import vault
from ..parsers import cert_info, cluster_valid, etld1, name_pattern, trackers
from .favicon import fetch_hash
from .archive import urlscan
from .tls import leaf_der

MAX_CANDIDATES = 40


def _flat_ids(t: dict) -> set[str]:
    return {i for v in t.values() for i in v}


def _dns(d, rt):
    try:
        return {r.to_text().lower() for r in dns.resolver.resolve(d, rt, lifetime=8)}
    except Exception:
        return set()


def vault_matches(ctx) -> dict[str, list[str]]:
    """Other seeds already in the vault that share a tracker ID or the favicon hash with this one. No network:
    compares saved trackers.json / favicon.json, so a GTM-XXXX reused across seeds surfaces the shared operator."""
    ids, fav = _flat_ids(ctx.load("trackers").get("ids", {})), ctx.load("favicon").get("mmh3")
    out = {}
    for d in vault.domains():
        if etld1(d) == etld1(ctx.domain):
            continue
        why = [f"vault:{i}" for i in sorted(ids & _flat_ids(vault.load(d, "trackers", {}).get("ids") or {}))]
        if fav is not None and (vault.load(d, "favicon", {}) or {}).get("mmh3") == fav:
            why.append("vault:favicon")
        if why:
            out[d] = why
    return out


def candidates(ctx) -> dict[str, list[str]]:
    seed = etld1(ctx.domain)
    tls, alt = ctx.load("tls"), ctx.load("altlinks")
    src = {}

    def add(name, why):
        d = etld1(name or "")
        if d and d != seed:
            src.setdefault(d, [])
            why not in src[d] and src[d].append(why)

    for d, whys in vault_matches(ctx).items():  # strongest first: they survive the MAX_CANDIDATES cut
        for w in whys:
            add(d, w)
    for n in (tls.get("leaf") or {}).get("san", []):
        add(n, "san")
    for row in tls.get("crtsh", []):
        for n in row["names"]:
            add(n, "crt.sh")
    for d in alt.get("mirrors", []):
        add(d, "altlinks")
    for d in ctx.inp.get("candidates") or []:
        add(d, "user")
    for d in alt.get("hreflang", []):  # declared language versions: same publisher network, validated like any other
        add(d, "hreflang")
    return dict(list(src.items())[:MAX_CANDIDATES])


def probe(ctx, d: str) -> dict:
    base = f"https://{d}"
    home = ctx.net.get(base + "/")
    html = home.text if home else ""
    if home and not ctx.dry_run:
        vault.save_raw(ctx.domain, f"cluster/{d}.html", home.body)
    try:
        san = cert_info(leaf_der(d)) if not ctx.dry_run else {}
    except OSError:
        san = {}
    return {"alive": bool(home and home.status < 400), "status": home.status if home else None,
            "favicon": fetch_hash(ctx.net, base, html).get("mmh3"), "trackers": trackers(html),
            "san": san.get("san", []), "serial": san.get("serial"),
            "A": sorted(_dns(d, "A")), "NS": sorted(_dns(d, "NS"))}


def signals(seed: dict, c: dict, d: str, seed_domain: str) -> dict:
    s = {}
    if seed["favicon"] is not None and c["favicon"] == seed["favicon"]:
        s["favicon"] = str(c["favicon"])
    shared = _flat_ids(seed["trackers"]) & _flat_ids(c["trackers"])
    if shared:
        s["tracker"] = sorted(shared)
    seed_san = {etld1(x) for x in seed["san"]}
    if d in seed_san or etld1(seed_domain) in {etld1(x) for x in c["san"]} or (c["serial"] and c["serial"] == seed["serial"]):
        s["san"] = "shared certificate SAN"
    if set(seed["A"]) & set(c["A"]):
        s["ip"] = sorted(set(seed["A"]) & set(c["A"]))
    if seed["NS"] and set(seed["NS"]) == set(c["NS"]):
        s["ns"] = seed["NS"]
    if name_pattern(d, etld1(seed_domain)):
        s["pattern"] = name_pattern(d, etld1(seed_domain))
    return s


def run(ctx):
    cands = candidates(ctx)
    if not ctx.approve:
        print(f"{len(cands)} candidate(s) from public signals (not fetched):")
        for d, why in cands.items():
            print(f"   {d:40s} via {','.join(why)}")
        print("Review the list, then re-run with APPROVE=1 (make cluster APPROVE=1) to fetch and validate.")
        return {"approved": False, "candidates": cands}
    tls, fav, trk, dns_ = ctx.load("tls"), ctx.load("favicon"), ctx.load("trackers"), ctx.load("dns")
    seed = {"favicon": fav.get("mmh3"), "trackers": trk.get("ids", {}), "san": (tls.get("leaf") or {}).get("san", []),
            "serial": (tls.get("leaf") or {}).get("serial"),
            "A": [a.lower() for a in dns_.get("A", [])], "NS": [n.lower() for n in dns_.get("NS", [])]}
    members = []
    for d, why in cands.items():
        c = probe(ctx, d)
        sig = signals(seed, c, d, ctx.domain)
        members.append({"domain": d, "source": why, **c, "signals": sig, "valid": cluster_valid(set(sig))})
    valid = [m for m in members if m["valid"]]
    classes = sorted({k for m in valid for k in m["signals"]})
    single = [m["domain"] for m in members if not m["valid"] and set(m["signals"]) & {"favicon", "tracker", "san"}]
    return {
        "approved": True, "seed_signals": seed, "members": members,
        "validated": [m["domain"] for m in valid], "signal_types": classes,
        "size_with_seed": 1 + len(valid),
        "single_signal": single,  # KLASTER_SIG1 material: one strong signal, not enough to validate
        "urlscan": {d: urlscan(ctx.net, d) for d in [m["domain"] for m in valid][:10]},
        "tools": ["crt.sh", "urlscan.io"],
    }
