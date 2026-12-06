"""Map vault evidence to handbook item codes. A code is claimed only when an artifact proves it."""
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from . import model, vault
from .parsers import etld1

# Handbook Lampiran A: code -> (points, verification class). Codes outside this table score nothing.
ITEMS = {
    "EVID_BASIC": (1, "AUTO"), "EVID_ACTIVE": (1, "AUTO"), "EVID_KEYWORD": (1, "AUTO"), "EVID_FINGERPRINT": (1, "AUTO"),
    "LINK_ALT": (2, "AUTO"),
    "KLASTER_SIG1": (1, "AUTO"), "KLASTER_SIG2": (2, "AUTO"), "KLASTER_3": (3, "AUTO"), "KLASTER_10": (3, "AUTO"),
    "KLASTER_DOSSIER": (3, "SEMI"),
    "DEEP_DIRLIST": (2, "AUTO"), "DEEP_SOURCEMAP": (2, "AUTO"), "DEEP_GIT": (3, "AUTO"), "DEEP_LOG": (3, "AUTO"),
    "DEEP_ENV": (3, "AUTO"), "DEEP_PMA": (3, "SEMI"), "DEEP_SQL": (3, "AUTO"), "DEEP_SOURCE": (3, "SEMI"),
    "DEEP_DATA": (4, "SEMI"), "DEEP_WRITE": (4, "SEMI"),
    "LEGAL_CLAIM": (2, "AUTO"), "LEGAL_INCONSISTENT": (3, "SEMI"), "ADS_NETWORK": (3, "AUTO"), "ADS_REDIRECT": (3, "AUTO"),
    "ADS_AUDIT": (3, "AUTO"), "ADS_STORE": (3, "AUTO"),
    "PAY_BANK": (4, "SEMI"), "PAY_EWALLET": (4, "SEMI"), "PAY_QRIS": (4, "SEMI"), "PAY_VA": (4, "AUTO"),
    "PAY_MAP": (4, "SEMI"), "PAY_DOSSIER": (4, "JURI"),
    "ACT_TICKET": (3, "SEMI"), "ACT_ADUAN": (3, "SEMI"), "ACT_ACK": (4, "SEMI"), "ACT_AD": (5, "JURI"),
    "ACT_NXDOMAIN": (5, "AUTO"), "ACT_BLOCK": (5, "AUTO"), "ACT_MULTIRAIL": (5, "SEMI"), "ACT_FULL": (5, "JURI"),
}
POINTS = {k: v[0] for k, v in ITEMS.items()}
CAP_PER_CLUSTER = 20
STAGES = ["liveness", "dns", "archive", "whois", "tls", "favicon", "fingerprint", "trackers", "content", "altlinks", "payment",
          "paths", "nuclei", "redirects", "screenshots", "classify", "cluster"]
DEEP = {"env": "DEEP_ENV", "git": "DEEP_GIT", "log": "DEEP_LOG", "dirlist": "DEEP_DIRLIST", "sourcemap": "DEEP_SOURCEMAP"}


WIB = timezone(timedelta(hours=7))


def rule_judol(con: dict) -> bool:
    """Deterministic judol floor from the content stage: judol pages hosted on the seed, or judol in the home page's
    main content. Judol words only in a footer / partner block do not count (handbook 13.11). Old artifacts without
    the field fall back to the home-page keyword rule."""
    return con.get("rule_category") == "judol" if "rule_category" in con else bool(con.get("judol_like"))


def auto_category(A: dict) -> str:
    """Rule-based, not model-decided: the deterministic floor wins unless the model names another category
    (penipuan / ilegal_lain); a model 'tidak_yakin' no longer erases hard evidence. No floor -> cautious (13.11)."""
    rule, ai = rule_judol(A["content"]), A["classify"].get("category")
    if rule and ai not in ("penipuan", "ilegal_lain"):
        return "judol"
    if not rule and ai in ("penipuan", "ilegal_lain"):
        return ai
    return "tidak_yakin"


def resolve(inp: dict, A: dict) -> dict:
    """Fill found_at / category_claim from evidence when the input leaves them empty. 'auto' lists what was filled."""
    r = dict(inp, auto=[])
    first = A["liveness"].get("first_seen")
    if not r.get("found_at") and first:
        r["found_at"] = datetime.fromisoformat(first).astimezone(WIB).isoformat(timespec="seconds")
        r["auto"].append("found_at")
    if not r.get("category_claim") and A["content"]:
        r["category_claim"] = auto_category(A)
        r["auto"].append("category_claim")
    return r


def gather(domain: str) -> dict:
    return {s: vault.load(domain, s, {}) for s in STAGES}


def payments(A: dict) -> dict:
    """Regex hits (raw by construction) + model hits that passed raw verification."""
    p = {k: list(A["payment"].get(k, [])) for k in ("bank", "ewallet", "qris_nmid", "va")}
    for page in (A.get("screenshots") or {}).get("rendered_payment", []):  # numbers only present after JavaScript ran
        for k in ("bank", "ewallet", "va"):
            for x in page.get(k, []):
                if not any(y.get("number") == x["number"] for y in p[k]):
                    p[k].append({**x, "url": page["url"], "source": f"rendered DOM (playwright), {page['raw']}"})
        p["qris_nmid"] += [n for n in page.get("qris_nmid", []) if n not in p["qris_nmid"]]
    for m in (A["classify"].get("verified") or {}).get("payment", []):
        kind = {"bank": "bank", "ewallet": "ewallet", "va": "va"}.get(m.get("method"))
        num = "".join(ch for ch in str(m.get("number")) if ch.isdigit())
        if kind and not any(x.get("number") == num for x in p[kind]):
            p[kind].append({"provider": m.get("provider"), "number": num, "owner": m.get("owner"), "source": "model, raw-verified"})
        if m.get("method") == "qris" and str(m.get("number")) not in p["qris_nmid"]:
            p["qris_nmid"].append(str(m.get("number")))
    return p


def derive(A: dict, inp: dict) -> list[dict]:
    """[{item_code, section, basis, ref_id?}] -- each rule mirrors the 'Dasar klaim' column of Lampiran A."""
    c = []
    add = lambda code, section, basis, **kw: c.append({"item_code": code, "section": section, "basis": basis, **kw})
    con, live, dns_, arc, who, fp = A["content"], A["liveness"], A["dns"], A["archive"], A["whois"], A["fingerprint"]
    status = (live.get("get") or {}).get("status")
    home_shot = any(s.get("name") == "home" and "error" not in s for s in A["screenshots"].get("shots", []))
    judol = rule_judol(con) or A["classify"].get("category") == "judol"

    # A.1 bukti dasar
    if live.get("alive") and home_shot and judol:
        add("EVID_BASIC", "live", f"Domain aktif (HTTP {status}) + screenshot ber-timestamp + ringkasan")
    asns = [a for a in arc.get("asn", []) if a.get("asn")]
    if live.get("alive") and dns_.get("A") and asns:
        perma = (arc.get("urlscan") or {}).get("permalink") or (arc.get("wayback") or {}).get("url")
        add("EVID_ACTIVE", "live", f"Header HTTP {status}, IP {dns_['A'][0]}, {asns[0]['asn']} {asns[0].get('name', '')}"
            + (", permalink arsip" if perma else ""))
    kw_ok = lambda c: len(c.get("keywords", [])) >= 3 and (c.get("has_deposit") or c.get("has_rtp_table") or c.get("pasaran"))
    src = next((c for c in [con, *[p for p in con.get("crawl", []) if "skipped" not in p]] if kw_ok(c)), None)
    if src:  # home first; else the first gambling guide page one click below it
        add("EVID_KEYWORD", "judol", "Kata kunci: " + ", ".join(src["keywords"][:6]) + (f" ({src['url']})" if src is not con else ""))
    stack = [x for x in [fp.get("server"), fp.get("cdn"), fp.get("generator")] + fp.get("tech", []) if x]
    if stack and who.get("registrar"):
        add("EVID_FINGERPRINT", "live", f"Stack {', '.join(stack[:4])}; registrar {who['registrar']}")
    if len(A["altlinks"].get("mirrors", [])) >= 2:
        add("LINK_ALT", "cluster", f"Halaman link alternatif ({len(A['altlinks']['mirrors'])} mirror)")

    # A.2 klaster
    cl = A["cluster"]
    if cl.get("approved") and cl.get("validated"):
        add("KLASTER_SIG2", "cluster", " + ".join(cl["signal_types"]) + " (>=2 kelas sinyal independen)")
        n = cl["size_with_seed"]
        if n >= 3:
            add("KLASTER_3", "cluster", f"{n} domain, >=2 kelas sinyal, dedup eTLD+1")
        if n >= 10:
            add("KLASTER_10", "cluster", f"{n} domain terverifikasi")
    elif cl.get("approved") and cl.get("single_signal"):
        add("KLASTER_SIG1", "cluster", f"Satu sinyal kuat bersama dengan {cl['single_signal'][0]}")

    # A.3 akses lebih dalam
    seen = set()
    for r in A["paths"].get("results", []):
        code = DEEP.get(r.get("exposure"))
        if code and code not in seen:
            seen.add(code)
            add(code, "deep", f"{r['path']} HTTP {r['status']} terbaca")

    # A.4 uang dan legal
    if con.get("legal_claims"):
        add("LEGAL_CLAIM", "legal", "Klaim lisensi / badge / ToS tercantum di situs")
    ids, aud = A["trackers"].get("ids", {}), A["trackers"].get("audit", {})
    if ids.get("adsense"):
        add("ADS_NETWORK", "ads", f"AdSense {ids['adsense'][0]}")
    fams = [k for k in ("ga4", "ua", "gtm", "adsense", "meta_pixel") if ids.get(k)]
    if len(fams) >= 2:
        add("ADS_AUDIT", "ads", f"Audit pelacak: {', '.join(fams)}; affiliate {aud.get('affiliate_params') or '-'}; "
                                f"sponsored {aud.get('sponsored_links', 0)}; tautan keluar afiliasi {len(aud.get('affiliate_paths', []))}")
    if aud.get("play_store") or aud.get("apk_links"):
        add("ADS_STORE", "ads", f"Play Store {aud['play_store'][0]}" if aud.get("play_store") else "Tautan APK di halaman")
    ok_end = {etld1(inp["seed_domain"])} | set(A["altlinks"].get("mirrors", [])) | set(cl.get("validated", []))
    for ch in A["redirects"].get("chains", []):
        hops = [h["url"] for h in ch.get("hops", []) if "url" in h]
        if ch.get("is_ad") and 2 <= len(hops) <= 5 and etld1(urlparse(hops[-1]).hostname or "") in ok_end:
            add("ADS_REDIRECT", "redirect", f"Rantai iklan {len(hops)} hop ke {urlparse(hops[-1]).hostname}")
            break
    p = payments(A)
    for kind, code, label in (("bank", "PAY_BANK", "Rekening"), ("ewallet", "PAY_EWALLET", "E-wallet")):
        named = [x for x in p[kind] if x.get("owner")]  # handbook: number AND name shown
        if named:
            add(code, "payment", f"{label} {named[0]['provider']} a/n {named[0]['owner']}")
    if p["qris_nmid"]:
        add("PAY_QRIS", "payment", f"NMID {p['qris_nmid'][0]}")
    if p["va"]:
        add("PAY_VA", "payment", f"Prefix VA {p['va'][0].get('prefix') or p['va'][0]['number'][:4]}")
    ex = A["payment"].get("extras") or {}
    kinds = sum(bool(p[k]) for k in p)
    if kinds >= 2 and inp.get("payment_gateway") and (ex.get("min_deposit") or ex.get("hours")):
        add("PAY_MAP", "payment", f"{kinds} jenis instrumen, PG {inp['payment_gateway']}, {ex.get('min_deposit') or ex.get('hours')}")

    # A.5 tindakan: only references the user filed by hand
    for ref in inp.get("ticket_ref_ids") or []:
        add("ACT_TICKET", "actions", f"Tiket abuse {ref}", ref_id=ref)
    for ref in inp.get("aduan_ref_ids") or []:
        add("ACT_ADUAN", "actions", f"Nomor aduan {ref}", ref_id=ref)
    skip = set(inp.get("skip_codes") or [])
    return [x for x in c if x["item_code"] not in skip]


def tools_used(A: dict) -> list[str]:
    t = ["httpx", "dnspython", "python-whois", "cryptography", "mmh3"]
    if A["tls"].get("crtsh") is not None:
        t.append("crt.sh")
    for s in STAGES:
        for x in A[s].get("tools", []):
            x not in t and t.append(x)
    return t


def claims_json(A: dict, inp: dict, claims: list[dict], pages: dict) -> dict:
    out = []
    for c in claims:
        item = {"item_code": c["item_code"], "evidence_page": pages.get(c["section"], 0)}
        if c.get("ref_id"):
            item["ref_id"] = c["ref_id"]
        out.append(item)
    return {
        "submission_id": inp.get("submission_id", "SUB-PENDING"), "team": inp.get("team"),
        "seed_domain": inp["seed_domain"], "category_claim": inp.get("category_claim"),
        "found_at": inp.get("found_at"), "claims": out,
        "cluster_claim": A["cluster"].get("validated", []) if A["cluster"].get("approved") else [],
        "tools_used": tools_used(A),
        "ai_used": [model.AI_USED] if A["classify"].get("ai_used") else [],
        "contact": inp.get("contact"),
    }


def estimate(claims: list[dict]) -> dict:
    """Indicative only, handbook §6.1 rules: ACT_* highest only, 5-pointers need a valid 1-4 item,
    JURI needs a valid AUTO item, cap 20 per cluster. The panel's audit sets the real score."""
    codes = [c["item_code"] for c in claims]
    act = [POINTS[x] for x in codes if x.startswith("ACT_")]
    rest = [x for x in codes if not x.startswith("ACT_")]
    has_auto = any(ITEMS[x][1] == "AUTO" for x in codes)
    pts = [POINTS[x] for x in rest if ITEMS[x][1] != "JURI" or has_auto] + ([max(act)] if act else [])
    if not any(1 <= v <= 4 for v in pts):
        pts = [v for v in pts if v != 5]
    raw = sum(pts)
    return {"raw": raw, "capped": min(raw, CAP_PER_CLUSTER), "unknown_codes": [x for x in codes if x not in ITEMS],
            "label": "ESTIMASI indikatif, bukan skor final (skor ditetapkan panitia)"}


def guide(domain: str, inp: dict) -> dict:
    """What the team can still fill or run to raise this seed's estimate. Same evidence and rules as derive(), so it never
    promises an item the claims builder would not give. Each todo: {codes, points, how, go, likely}; go is
    {"field": <Run page input id>} | {"run": 1} | {"chat": <prompt>}. 'likely' items count toward 'reachable'."""
    A = gather(domain)
    claims = derive(A, resolve(inp, A))
    have = {c["item_code"] for c in claims} | set(inp.get("skip_codes") or [])
    live, con, pay, cl, arc = A["liveness"], A["content"], A["payment"], A["cluster"], A["archive"]
    todo, warn = [], []

    def t(codes, how, go, likely=True):
        codes = [x for x in codes if x not in have]
        if codes:
            todo.append({"codes": codes, "points": sum(POINTS[x] for x in codes), "how": how, "go": go, "likely": likely})

    if not live:
        warn.append("Not analysed yet: run the full pipeline on the Run page.")
    elif not live.get("alive"):
        warn.append(f"Site not live (HTTP {(live.get('get') or {}).get('status')}): a dead site is not a valid finding "
                    "(handbook 13.12). Re-run recon when it answers.")
    else:
        judol = rule_judol(con) or A["classify"].get("category") == "judol"
        shot = any(s.get("name") == "home" and "error" not in s for s in A["screenshots"].get("shots", []))
        if not shot:
            t(["EVID_BASIC"], "Home screenshot missing: re-run recon", {"run": 1})
        elif not judol:
            t(["EVID_BASIC"], "Judol evidence too weak on home: find the gambling / deposit page",
              {"chat": "Buka halaman utama di browser, cari halaman judi atau deposit, lalu laporkan bukti judol yang terlihat."}, False)
        if not (A["dns"].get("A") and any(a.get("asn") for a in arc.get("asn", []))):
            t(["EVID_ACTIVE"], "IP / ASN missing: re-run recon", {"run": 1})
        if "rule_category" not in con:
            t(["EVID_KEYWORD"], "Analysed by the old harness: re-run recon so it follows the gambling links", {"run": 1})
        if not A["whois"].get("registrar"):
            t(["EVID_FINGERPRINT"], "Registrar missing: re-run recon (WHOIS)", {"run": 1}, False)
        t(["LINK_ALT"], "Find a 'link alternatif' page listing 2+ mirror domains",
          {"chat": "Jalankan penelusuran read-only untuk menemukan halaman link alternatif atau mirror di seed ini."}, False)
        # cluster
        if not cl.get("approved") and cl.get("candidates"):
            n = len(cl["candidates"])
            t(["KLASTER_SIG2"] + (["KLASTER_3"] if n >= 2 else []), f"Approve {n} cluster candidate(s) on the Run page",
              {"run": 1}, any(w.startswith("vault:") or w in ("san", "altlinks") for v in cl["candidates"].values() for w in v))
        elif not cl.get("validated"):
            t(["KLASTER_SIG2"], "Add domains that share this site's favicon / GA / GTM (Extra cluster candidates)",
              {"field": "candidates"}, False)
        elif cl.get("size_with_seed", 0) < 3:
            t(["KLASTER_3"], "One more validated domain makes a cluster of 3: add candidates", {"field": "candidates"}, False)
        if not inp.get("ad_urls"):
            t(["ADS_REDIRECT"], "Paste an ad link (FB / Google ad) that lands on this site", {"field": "ad_urls"}, False)
        # payment
        p = payments(A)
        kinds = sum(bool(p[k]) for k in p)
        if pay.get("login_wall"):
            warn.append("Deposit page is behind a login: PAY_* items are out of scope (no account, no login).")
        elif not kinds:
            t(["PAY_BANK", "PAY_EWALLET", "PAY_QRIS", "PAY_VA"],
              "No account numbers found: set the public deposit page path" + (f" ({pay.get('url')} gave HTTP {pay.get('status')})"
                                                                              if pay.get("status") else ""),
              {"field": "deposit_path"}, False)
        else:
            for kind, code in (("bank", "PAY_BANK"), ("ewallet", "PAY_EWALLET")):
                if p[kind] and not any(x.get("owner") for x in p[kind]):
                    t([code], f"{kind} number shown without the owner name (a/n): check the deposit page",
                      {"chat": "Buka halaman deposit di browser dan catat nama pemilik (a/n) untuk setiap rekening/e-wallet."})
            ex = pay.get("extras") or {}
            if kinds >= 2 and not inp.get("payment_gateway"):  # PAY_MAP also needs a min deposit or hours on the page
                ok = bool(ex.get("min_deposit") or ex.get("hours"))
                t(["PAY_MAP"], "Fill the payment gateway, if the team identified it" +
                  ("" if ok else " (the page must also show a minimum deposit or service hours)"), {"field": "payment_gateway"}, ok)
        if not any(x.startswith("ACT_") for x in have):
            t(["ACT_TICKET"], "File an abuse report (Draft abuse reports), then paste the ticket number",
              {"field": "ticket_ref_ids"}, False)
    if live and not A["classify"].get("ai_used"):
        warn.append("DeepSeek not used yet: handbook §4.2 makes the submission incomplete. Re-run recon (classify).")
    r = resolve(inp, A)
    if r.get("found_at"):
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(r["found_at"])).total_seconds() / 3600
        if age > 24:
            warn.append(f"found_at is {age:.0f}h old; the handbook allows at most 24h before submit.")
    todo.sort(key=lambda x: (not x["likely"], -x["points"]))
    now = estimate(claims)
    best = estimate(claims + [{"item_code": c} for x in todo if x["likely"] for c in x["codes"]])
    return {"now": now["capped"], "raw": now["raw"], "reachable": best["capped"], "cap": CAP_PER_CLUSTER,
            "claimed": [{"code": c["item_code"], "points": POINTS[c["item_code"]], "basis": c["basis"]} for c in claims],
            "todo": todo, "warn": warn, "category": r.get("category_claim"), "label": now["label"]}
