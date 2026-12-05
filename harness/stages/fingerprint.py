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
            p = subprocess.run(["whatweb", "-a", "1", "--color=never", "--log-json=-", "-U", ctx.net.client.headers["User-Agent"],
                                ctx.base + "/"], capture_output=True, text=True, timeout=120)
            try:
                out["whatweb"] = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
            except ValueError:
                out["whatweb_raw"] = p.stdout[:4000]
            out["tools"] = ["whatweb"]
    return out
