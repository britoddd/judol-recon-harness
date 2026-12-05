"""Stage 12: follow ad URLs (input.ad_urls) in a real browser, max 5 hops. Seed http:// chain always recorded."""
from ..browser import page
from ..net import utcnow

MAX_HOPS = 5


def chain(pg, url: str) -> list[dict]:
    hops = []

    def on_req(req):
        if req.is_navigation_request() and req.frame == pg.main_frame and len(hops) < MAX_HOPS + 1:
            hops.append({"url": req.url, "t": utcnow()})

    pg.on("request", on_req)
    try:
        pg.goto(url, wait_until="load", timeout=45000)
        pg.wait_for_timeout(4000)  # let JS / meta-refresh redirects fire
    except Exception as e:
        hops.append({"error": f"{type(e).__name__}: {str(e)[:200]}"})
    pg.remove_listener("request", on_req)
    return hops[: MAX_HOPS + 1]


def run(ctx):
    urls = [f"http://{ctx.domain}/"] + list(ctx.inp.get("ad_urls") or [])
    if ctx.dry_run:
        for u in urls:
            print(f"[dry-run] browser GET {u} (follow <= {MAX_HOPS} hops)")
        return {}
    out = []
    with page(ctx.net) as pg:
        for u in urls:
            out.append({"start": u, "is_ad": u in (ctx.inp.get("ad_urls") or []), "hops": chain(pg, u)})
    return {"chains": out, "tools": ["playwright"]}
