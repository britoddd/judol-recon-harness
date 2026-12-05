"""Stage 3: registrar, dates, abuse contact."""
import re

import whois


def _first(v):
    return v[0] if isinstance(v, list) and v else v


def run(ctx):
    if ctx.dry_run:
        print(f"[dry-run] WHOIS {ctx.domain}")
        return {}
    w = whois.whois(ctx.domain)
    emails = w.get("emails") or []
    emails = [emails] if isinstance(emails, str) else list(emails)
    abuse = [e for e in emails if "abuse" in e.lower()] or emails[:1]
    return {
        "registrar": w.get("registrar"),
        "creation_date": _first(w.get("creation_date")),
        "updated_date": _first(w.get("updated_date")),
        "expiration_date": _first(w.get("expiration_date")),
        "name_servers": sorted({n.lower() for n in (w.get("name_servers") or [])}),
        "emails": emails,
        "abuse_contact": abuse[0] if abuse else None,
        "raw_excerpt": "\n".join(l for l in (w.text or "").splitlines()
                                 if re.search(r"(?i)registrar|creat|updated|expir|abuse", l))[:2000],
    }
