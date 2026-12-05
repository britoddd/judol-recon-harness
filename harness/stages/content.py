"""Stage 8: judol content signals + legal-claim quotes from the home page."""
from ..parsers import content_signals, legal_claims, visible_text


def run(ctx):
    text = visible_text(ctx.raw("home.html"))
    title = __import__("re").search(r"(?is)<title[^>]*>(.*?)</title>", ctx.raw("home.html"))
    return {"title": title.group(1).strip()[:200] if title else None, **content_signals(text),
            "legal_claims": legal_claims(text), "text_excerpt": text[:1500]}
