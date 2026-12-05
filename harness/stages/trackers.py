"""Stage 7: GA4, UA, GTM, AdSense, Meta Pixel IDs + affiliate/sponsored/store audit (home + deposit page)."""
from ..parsers import ad_audit, trackers


def run(ctx):
    html = ctx.raw("home.html") + ctx.raw("deposit.html")
    return {"ids": trackers(html), "audit": ad_audit(html)}
