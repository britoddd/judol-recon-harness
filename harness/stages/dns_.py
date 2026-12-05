"""Stage 2: A, AAAA, NS, MX, TXT."""
import dns.resolver


def run(ctx):
    if ctx.dry_run:
        print(f"[dry-run] DNS A/AAAA/NS/MX/TXT {ctx.domain}")
        return {}
    out = {}
    for rt in ("A", "AAAA", "NS", "MX", "TXT"):
        try:
            out[rt] = sorted(r.to_text() for r in dns.resolver.resolve(ctx.domain, rt, lifetime=10))
        except Exception as e:
            out[rt] = []
            out.setdefault("errors", {})[rt] = type(e).__name__
    return out
