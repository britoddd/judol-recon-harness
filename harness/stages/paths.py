"""Stage 10: curated sensitive-path probe. GET only, size-capped, content-classified. Never reuses a secret."""
import hashlib

from .. import vault
from ..parsers import classify_path, redact

PATHS = ["/.env", "/.git/config", "/.git/HEAD", "/storage/logs/laravel.log", "/sitemap.xml", "/robots.txt", "/.well-known/"]


def run(ctx):
    home = ctx.raw("home.html")
    out = []
    for p in PATHS:
        hdrs = {"Range": "bytes=-65536"} if p.endswith(".log") else {}  # tail only, never the whole log
        r = ctx.net.get(ctx.base + p, headers=hdrs, max_bytes=262_144)
        if r is None:
            out.append({"path": p, "status": None})
            continue
        kind = classify_path(p, r.text, home) if r.status in (200, 206) else None
        item = {"path": p, "status": r.status, "final_url": r.url, "bytes": len(r.body),
                "content_type": r.headers.get("content-type"), "exposure": kind,
                "sha256": hashlib.sha256(r.body).hexdigest()}
        if kind == "log":
            lines = [redact(l) for l in r.text.splitlines() if l.strip()][-40:]  # minimum evidence, player ids redacted
            item["excerpt"] = lines
            vault.save_raw(ctx.domain, "paths/laravel.log.tail.redacted.txt", "\n".join(lines).encode())
        elif kind and not ctx.dry_run:
            item["raw"] = vault.save_raw(ctx.domain, "paths/" + p.strip("/").replace("/", "_"), r.body)  # local vault only
            item["quote"] = r.text.strip().splitlines()[0][:200] if r.text.strip() else ""
        elif p in ("/robots.txt", "/sitemap.xml") and r.status == 200 and r.text != home \
                and not r.text.lstrip().lower().startswith(("<!doctype", "<html")):  # skip soft-404 home page
            item["quote"] = r.text.strip()[:300]
            if not ctx.dry_run:  # public files: keep them whole so the site structure can be read later
                item["raw"] = vault.save_raw(ctx.domain, "paths/" + p.strip("/"), r.body)
        out.append(item)
    return {"results": out}
