"""Stage 5: /favicon.ico mmh3 (Shodan method). Falls back to <link rel=icon> on the home page."""
import hashlib
import re
from urllib.parse import urljoin

from ..parsers import favicon_hash


def fetch_hash(net, base: str, home_html: str = "") -> dict:
    urls = [base + "/favicon.ico"]
    m = re.search(r'(?is)<link[^>]+rel=["\'][^"\']*icon[^"\']*["\'][^>]*href=["\']([^"\']+)', home_html)
    if m:
        urls.append(urljoin(base + "/", m.group(1)))
    for u in urls:
        r = net.get(u, max_bytes=500_000)
        if r and r.status == 200 and r.body and not r.body.lstrip().startswith(b"<"):
            return {"url": u, "mmh3": favicon_hash(r.body), "md5": hashlib.md5(r.body).hexdigest(), "bytes": len(r.body)}
    return {"url": None, "mmh3": None}


def run(ctx):
    return fetch_hash(ctx.net, ctx.base, ctx.raw("home.html"))
