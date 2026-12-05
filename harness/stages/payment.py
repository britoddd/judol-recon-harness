"""Stage 9: read the public deposit page and extract bank / e-wallet / QRIS NMID / VA / owner name, then merge what the
content stage found on the seed's gambling guide pages (no new requests). Regex + fixed name list, no model."""
import re
from urllib.parse import urlparse

from .. import vault
from ..parsers import etld1, links, pay_extras, payment, payment_mentions, visible_text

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


def merge_guides(out: dict, pages: list[dict]) -> list[str]:
    """Add guide-page numbers, named methods and extras to the deposit result. Returns the guide URLs used."""
    used = []
    for p in pages:
        if "skipped" in p or not (p.get("mentions") or any((p.get("numbers") or {}).values())):
            continue
        used.append(p["url"])
        for kind, items in (p.get("numbers") or {}).items():
            for x in items:
                key = x if isinstance(x, str) else x["number"]
                if not any((y if isinstance(y, str) else y["number"]) == key for y in out[kind]):
                    out[kind].append(x if isinstance(x, str) else {**x, "url": p["url"]})
        for name, m in (p.get("mentions") or {}).items():
            out["mentions"].setdefault(name, {**m, "url": p["url"], "section": p.get("payment_section")})
        for k, v in (p.get("extras") or {}).items():
            if v and not out["extras"].get(k):
                out["extras"][k], out["extras"][k + "_url"] = v, p["url"]
    return used


def run(ctx):
    path, source = find_path(ctx)
    r = ctx.net.get(ctx.base + path)
    out = {"url": ctx.base + path, "path_source": source, "status": r.status if r else None,
           "bank": [], "ewallet": [], "qris_nmid": [], "va": [], "mentions": {}, "extras": {}}
    if r is not None and r.status < 400:
        if not ctx.dry_run:
            vault.save_raw(ctx.domain, "deposit.html", r.body)
        text = visible_text(r.text)
        out.update(url=r.url, login_wall=any(w in r.url.lower() for w in ("login", "masuk", "signin")),
                   **payment(text), extras=pay_extras(text),
                   mentions={k: {**v, "url": r.url} for k, v in payment_mentions(text).items()})
    out["guide_pages"] = merge_guides(out, ctx.load("content").get("crawl", []))
    out["found"] = any(out[k] for k in ("bank", "ewallet", "qris_nmid", "va"))  # account-level data (numbers)
    out["methods_named"] = sorted(out["mentions"])  # names only: not an account, not a PAY_* claim on its own
    return out
