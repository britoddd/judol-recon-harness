"""Stage 7: GA4, UA, GTM, AdSense, Meta Pixel IDs + affiliate/sponsored/store audit (home + deposit + crawled
gambling guide pages). Affiliate exits like /visit/<id> and commission disclosures are recorded, never followed."""
from ..parsers import ad_audit, trackers


def run(ctx):
    crawl = [p["raw"].removeprefix("raw/") for p in ctx.load("content").get("crawl", []) if p.get("raw")]
    html = "".join([ctx.raw("home.html"), ctx.raw("deposit.html"), *(ctx.raw(n) for n in crawl)])
    return {"ids": trackers(html), "audit": ad_audit(html), "pages": 2 + len(crawl)}
