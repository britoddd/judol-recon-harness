"""Stage 1: HEAD then GET the home page. Record status, server, cf-ray, redirect hops."""
from .. import vault
from ..net import utcnow

KEEP = ("server", "cf-ray", "content-type", "date", "location", "x-powered-by", "set-cookie", "cache-control")


def _summ(r):
    if r is None:
        return None
    return {"status": r.status, "final_url": r.url, "history": r.history,
            "headers": {k: v for k, v in r.headers.items() if k.lower() in KEEP}}


def run(ctx):
    head = ctx.net.head(ctx.base + "/")
    get = ctx.net.get(ctx.base + "/")
    if get is None:  # some sites only answer on http
        get = ctx.net.get(f"http://{ctx.domain}/")
    out = {"head": _summ(head), "get": _summ(get), "alive": bool(get and get.status < 400),
           "rate_limited": bool(get and get.status == 429)}
    prev = ctx.load("liveness").get("first_seen")
    out["first_seen"] = prev or (utcnow() if out["alive"] else None)  # first time the harness saw it live
    if get is not None and not ctx.dry_run:
        out["raw_home"] = vault.save_raw(ctx.domain, "home.html", get.body)
        out["final_url"] = get.url
    return out
