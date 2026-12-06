"""Stage 6: tech fingerprint from headers + HTML, plus whatweb (aggression 1 = one passive GET) if installed."""
import json
import re
import shutil
import subprocess

HTML_SIGS = {
    "WordPress": r"wp-content|wp-includes", "Laravel": r"laravel_session|XSRF-TOKEN", "Livewire": r"livewire",
    "Next.js": r"/_next/", "Nuxt": r"/_nuxt/", "React": r"data-reactroot|react-dom", "Vue": r"data-v-[0-9a-f]{6}",
    "jQuery": r"jquery", "Bootstrap": r"bootstrap(\.min)?\.(css|js)", "LiveChat": r"livechatinc|cdn\.livechat",
    "Tawk.to": r"tawk\.to", "Cloudflare": r"cdn-cgi/", "CodeIgniter": r"ci_session",
}


def run(ctx):
    live = ctx.load("liveness")
    hdrs = {k.lower(): v for k, v in (((live.get("get") or {}).get("headers")) or {}).items()}
    html = ctx.raw("home.html")
    blob = html + " " + hdrs.get("set-cookie", "")
    tech = sorted(k for k, rx in HTML_SIGS.items() if re.search(rx, blob, re.I))
    gen = re.search(r'(?i)<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)', html)
    cdn = "Cloudflare" if "cf-ray" in hdrs or "cloudflare" in hdrs.get("server", "").lower() else None
    out = {"server": hdrs.get("server"), "x_powered_by": hdrs.get("x-powered-by"), "cdn": cdn,
           "generator": gen.group(1) if gen else None, "tech": tech}
    if shutil.which("whatweb") and not ctx.extra.get("quick"):  # triage skips it: headers + HTML already name the stack
        if ctx.dry_run:
            print(f"[dry-run] whatweb -a 1 {ctx.base}/")
        else:
            out.update(whatweb(ctx.base + "/", ctx.net.client.headers["User-Agent"]))
    return out


def whatweb(url: str, ua: str, timeout: int = 120) -> dict:
    """One passive whatweb GET. A slow or hanging site costs only the whatweb part: the header / HTML fingerprint
    above is kept, and the failure is recorded instead of raised."""
    cmd = ["whatweb", "-a", "1", "--color=never", "--log-json=-", "--open-timeout", "15", "--read-timeout", "30",
           "-U", ua, url]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"whatweb_error": f"timed out after {timeout}s (header/HTML fingerprint kept)"}
    except OSError as e:
        return {"whatweb_error": f"{type(e).__name__}: {str(e)[:200]}"}
    try:
        return {"whatweb": [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")], "tools": ["whatweb"]}
    except ValueError:
        return {"whatweb_raw": p.stdout[:4000], "tools": ["whatweb"]}
