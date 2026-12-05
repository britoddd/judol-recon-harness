"""Abuse-report drafts. Written to <domain>/reports/. NEVER sent by the harness (CLAUDE.md §3, §15)."""
from . import claims as C
from . import vault

TPL = """DRAFT - NOT SENT. Review, then send manually. Record the ticket number in input.json "ticket_ref_ids".
To: {to}
Subject: Abuse report: illegal online gambling (judi online) - {domain}

Hello {org} abuse team,

We report the domain {domain}, which operates illegal online gambling targeting Indonesian users.
Online gambling is prohibited in Indonesia (KUHP Pasal 303; UU ITE Pasal 27 ayat 2).

Evidence (collected read-only on {when} UTC):
- Site live: HTTP {status} at https://{domain}/
- Gambling content: {keywords}
- Payment instruments published on {pay_url}: {pay}
- Registrar: {registrar}; created {created}
- IP addresses: {ips}; name servers: {ns}
{cluster}
A full evidence dossier (PDF) is attached.

Please review and take action under your acceptable use policy.

Regards,
{team} ({contact})
"""


def build(domain, inp):
    A = C.gather(domain)
    inp = C.resolve(inp, A)
    p = C.payments(A)
    pay = "; ".join([f"{x['provider']} {x['number']}" for x in p["bank"] + p["ewallet"]][:6] +
                    [f"QRIS NMID {n}" for n in p["qris_nmid"]]) or "none extracted"
    cl = A["cluster"].get("validated") or []
    fields = dict(domain=domain, when=A["liveness"].get("captured_at"), status=(A["liveness"].get("get") or {}).get("status"),
                  keywords=", ".join(A["content"].get("keywords", [])[:8]) or "-", pay_url=A["payment"].get("url"), pay=pay,
                  registrar=A["whois"].get("registrar"), created=A["whois"].get("creation_date"),
                  ips=", ".join(A["dns"].get("A", [])), ns=", ".join(A["dns"].get("NS", [])),
                  cluster=f"- Related domains (same operator signals): {', '.join(cl)}" if cl else "",
                  team=inp.get("team"), contact=inp.get("contact"))
    targets = [("registrar", A["whois"].get("abuse_contact") or "<registrar abuse email>", A["whois"].get("registrar") or "Registrar")]
    if A["fingerprint"].get("cdn") == "Cloudflare":
        targets.append(("cloudflare", "https://abuse.cloudflare.com/ (web form)", "Cloudflare"))
    else:
        targets.append(("hosting", "<hosting abuse email (check IP WHOIS)>", "Hosting"))
    targets.append(("aduankonten", "https://aduankonten.id/ (web form, Komdigi)", "Komdigi"))
    d = vault.ddir(domain) / "reports"
    d.mkdir(exist_ok=True)
    files = []
    for name, to, org in targets:
        f = d / f"{name}.txt"
        f.write_text(TPL.format(to=to, org=org, **fields), encoding="utf-8")
        files.append(str(f))
    return files
