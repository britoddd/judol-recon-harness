"""Stage 8: judol content signals + legal-claim quotes from the home page, then 'follow the gambling links':
GET same-site pages whose anchor names a gambling product (two levels, capped) and extract the same signals plus the
payment methods they name. Read-only GET on the seed's own domain; affiliate exits (/visit/<id>) are never followed."""
import re
from urllib.parse import urlparse

from .. import vault
from ..parsers import (content_signals, etld1, gambling_links, legal_claims, pay_extras, payment, payment_mentions,
                       payment_section, placement, visible_text)

MAX_PAGES = 8  # ponytail: fixed budget, raise if hubs link deeper than 8 useful guides


def page_facts(html: str) -> dict:
    text = visible_text(html)
    sec = payment_section(html)
    return {**content_signals(text), "payment_section": sec[0] if sec else None,
            "mentions": payment_mentions(sec[1] if sec else text),  # the payment heading's section when there is one
            "numbers": payment(text), "extras": pay_extras(text), "legal_claims": legal_claims(text)}


def crawl(ctx, home_html: str) -> list[dict]:
    queue = [{**a, "level": 1} for a in gambling_links(home_html, ctx.base + "/", ctx.domain)]
    seen, pages = set(), []
    while queue and len(pages) < ctx.extra.get("max_pages", MAX_PAGES):
        a = queue.pop(0)
        if a["url"] in seen:
            continue
        seen.add(a["url"])
        r = ctx.net.get(a["url"])
        if r is None:  # dry-run or network error
            continue
        rec = {"url": a["url"], "final_url": r.url, "status": r.status, "level": a["level"], "anchor": a["text"],
               "anchor_in_chrome": a["chrome"]}
        if etld1(urlparse(r.url).hostname or "") != etld1(ctx.domain) or r.status >= 400:
            pages.append({**rec, "skipped": "left the seed domain" if r.status < 400 else f"HTTP {r.status}"})
            continue
        raw = vault.save_raw(ctx.domain, f"crawl/{len(pages) + 1:02d}.html", r.body) if not ctx.dry_run else None
        pages.append({**rec, "raw": raw, **page_facts(r.text)})
        if a["level"] < 2:
            queue += [{**b, "level": 2} for b in gambling_links(r.text, r.url, ctx.domain)]
    return pages


def rule_category(home: dict, place: dict, pages: list[dict]) -> str | None:
    """Deterministic floor, not model-decided: judol content hosted on the seed itself -> 'judol'. Judol words only in
    a footer / partner block (handbook 13.11: news portal with slot ads) -> None, so the category stays cautious."""
    if any(p.get("judol_like") for p in pages):
        return "judol"
    if home.get("judol_like") and place["placement"] == "main":
        return "judol"
    return None


def run(ctx):
    status = ((ctx.load("liveness").get("get")) or {}).get("status")
    if status is None or status >= 400:  # a block/error page (429, 403, 5xx) says nothing about the site
        return {"skipped": f"home page returned HTTP {status}; its text is the block page, not the site. "
                           "Re-run liveness, then content, once the site serves the real page."}
    html = ctx.raw("home.html")
    text = visible_text(html)
    title = re.search(r"(?is)<title[^>]*>(.*?)</title>", html)
    home = content_signals(text)
    place = placement(html)
    pages = crawl(ctx, html)
    ok = [p for p in pages if "skipped" not in p]
    return {"title": title.group(1).strip()[:200] if title else None, **home,
            "legal_claims": legal_claims(text), "text_excerpt": text[:1500],
            "keywords_source": "visible body text (not <meta name=keywords>)",
            **place, "gambling_links": len(gambling_links(html, ctx.base + "/", ctx.domain)),
            "crawl": pages, "judol_pages": [p["url"] for p in ok if p.get("judol_like")],
            "site_keywords": sorted({k for p in [home, *ok] for k in p.get("keywords", [])}),
            "site_pasaran": sorted({k for p in [home, *ok] for k in p.get("pasaran", [])}),
            "site_rtp_table": home.get("has_rtp_table") or any(p.get("has_rtp_table") for p in ok),
            "rule_category": rule_category(home, place, ok)}
