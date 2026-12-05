"""Stage 8: judol content signals + legal-claim quotes from the home page."""
from ..parsers import content_signals, legal_claims, visible_text


def run(ctx):
    status = ((ctx.load("liveness").get("get")) or {}).get("status")
    if status is None or status >= 400:  # a block/error page (429, 403, 5xx) says nothing about the site
        return {"skipped": f"home page returned HTTP {status}; its text is the block page, not the site. "
                           "Re-run liveness, then content, once the site serves the real page."}
    text = visible_text(ctx.raw("home.html"))
    title = __import__("re").search(r"(?is)<title[^>]*>(.*?)</title>", ctx.raw("home.html"))
    return {"title": title.group(1).strip()[:200] if title else None, **content_signals(text),
            "legal_claims": legal_claims(text), "text_excerpt": text[:1500]}
