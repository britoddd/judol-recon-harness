"""LINK_ALT: find the seed's own 'link alternatif' page and list the mirror domains it advertises.
Also lists the domains the home page declares as language versions (hreflang): a network signal for cluster
candidates, not a mirror list, so it never counts toward LINK_ALT."""
import re
from urllib.parse import urlparse

from .. import vault
from ..parsers import etld1, hreflang_domains, links, mirror_domains, visible_text

ALT_RX = r"(?i)alternatif|link[\s-]?alt|mirror|link resmi|daftar link"


def is_alt_page(url: str, html: str) -> bool:
    """A real 'link alternatif' page: not the home page (a catch-all route or a redirect to '/' answers 200 with the
    home page) and its text talks about alternative / mirror links."""
    return urlparse(url).path.strip("/") != "" and bool(re.search(ALT_RX, visible_text(html)))


def run(ctx):
    home = ctx.raw("home.html")
    seed = etld1(ctx.domain)
    net = {"hreflang": hreflang_domains(home, ctx.base + "/", ctx.domain)}
    cands = [h for h, t in links(home, ctx.base + "/")
             if re.search(ALT_RX, h + " " + t) and etld1(urlparse(h).hostname or "") == seed]
    for path in ("/link-alternatif", "/link-alternatif/"):
        cands.append(ctx.base + path)
    for url in dict.fromkeys(cands):
        r = ctx.net.get(url)
        if r and r.status == 200 and etld1(urlparse(r.url).hostname or "") == seed and is_alt_page(r.url, r.text):
            mirrors, dropped = mirror_domains(r.text, r.url, ctx.domain)
            if mirrors:
                raw = vault.save_raw(ctx.domain, "altlinks.html", r.body) if not ctx.dry_run else None
                return {"page": r.url, "mirrors": mirrors, "dropped": dropped, "raw": raw, **net}
    return {"page": None, "mirrors": [], "note": "no link-alternatif page on the seed (not an error)", **net}
