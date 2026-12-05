"""Stage 9: read the public deposit page and extract bank / e-wallet / QRIS NMID / VA / owner name."""
from .. import vault
from ..parsers import pay_extras, payment, visible_text


def run(ctx):
    path = ctx.inp.get("deposit_path", "/deposit")
    r = ctx.net.get(ctx.base + path)
    if r is None or r.status >= 400:
        return {"url": ctx.base + path, "status": r.status if r else None, "found": False}
    if not ctx.dry_run:
        vault.save_raw(ctx.domain, "deposit.html", r.body)
    text = visible_text(r.text)
    found = payment(text)
    login_wall = any(w in r.url.lower() for w in ("login", "masuk", "signin"))
    return {"url": r.url, "status": r.status, "login_wall": login_wall, **found,
            "found": any(found.values()), "extras": pay_extras(text)}
