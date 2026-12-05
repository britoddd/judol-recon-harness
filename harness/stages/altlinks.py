"""LINK_ALT: find the seed's own 'link alternatif' page and list the mirror domains it advertises."""
import re
from urllib.parse import urlparse

from .. import vault
from ..parsers import etld1, external_domains, links

ALT_RX = r"(?i)alternatif|link[\s-]?alt|mirror|link resmi|daftar link"


def run(ctx):
    home = ctx.raw("home.html")
    seed = etld1(ctx.domain)
    cands = [h for h, t in links(home, ctx.base + "/")
             if re.search(ALT_RX, h + " " + t) and etld1(urlparse(h).hostname or "") == seed]
    for path in ("/link-alternatif", "/link-alternatif/"):
        cands.append(ctx.base + path)
    for url in dict.fromkeys(cands):
        r = ctx.net.get(url)
        if r and r.status == 200 and etld1(urlparse(r.url).hostname or "") == seed:
            mirrors = external_domains(r.text, r.url, ctx.domain)
            if mirrors:
                raw = vault.save_raw(ctx.domain, "altlinks.html", r.body) if not ctx.dry_run else None
                return {"page": r.url, "mirrors": mirrors, "raw": raw}
    return {"page": None, "mirrors": []}
