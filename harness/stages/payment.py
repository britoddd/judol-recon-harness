"""Stage 9: read the public deposit page and extract bank / e-wallet / QRIS NMID / VA / owner name."""
import re
from urllib.parse import urlparse

from .. import vault
from ..parsers import etld1, links, pay_extras, payment, visible_text

DEP_RX = r"(?i)deposit|\bdepo\b|top[\s-]?up|isi[\s-]?saldo"


def find_path(ctx) -> tuple[str, str]:
    """Input wins; else the home page's own deposit link on the seed domain; else /deposit."""
    if ctx.inp.get("deposit_path"):
        return ctx.inp["deposit_path"], "input"
    for href, text in links(ctx.raw("home.html"), ctx.base + "/"):
        u = urlparse(href)
        if etld1(u.hostname or "") == etld1(ctx.domain) and re.search(DEP_RX, u.path + " " + text) and u.path not in ("", "/"):
            return u.path + (f"?{u.query}" if u.query else ""), "home link"
    return "/deposit", "default"


def run(ctx):
    path, source = find_path(ctx)
    r = ctx.net.get(ctx.base + path)
    if r is None or r.status >= 400:
        return {"url": ctx.base + path, "path_source": source, "status": r.status if r else None, "found": False}
    if not ctx.dry_run:
        vault.save_raw(ctx.domain, "deposit.html", r.body)
    text = visible_text(r.text)
    found = payment(text)
    login_wall = any(w in r.url.lower() for w in ("login", "masuk", "signin"))
    return {"url": r.url, "path_source": source, "status": r.status, "login_wall": login_wall, **found,
            "found": any(found.values()), "extras": pay_extras(text)}
