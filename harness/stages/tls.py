"""Stage 4: leaf certificate (issuer, dates, SAN) + crt.sh history."""
import socket
import ssl

from ..parsers import cert_info


def leaf_der(host: str) -> bytes:
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    with socket.create_connection((host, 443), timeout=10) as s, ctx.wrap_socket(s, server_hostname=host) as t:
        return t.getpeercert(binary_form=True)


def crtsh(net, domain: str) -> list[dict]:
    r = net.get(f"https://crt.sh/?q={domain}&output=json", timeout=60)
    if r is None or r.status != 200:
        return []
    try:
        rows = __import__("json").loads(r.text)
    except ValueError:
        return []
    return [{"id": x.get("id"), "issuer": x.get("issuer_name"), "not_before": x.get("not_before"),
             "names": sorted(set(x.get("name_value", "").split("\n")))} for x in rows[:200]]


def run(ctx):
    out = {}
    if ctx.dry_run:
        print(f"[dry-run] TLS handshake {ctx.domain}:443")
    else:
        try:
            out["leaf"] = cert_info(leaf_der(ctx.domain))
        except OSError as e:
            out["leaf_error"] = f"{type(e).__name__}: {e}"
    out["crtsh"] = crtsh(ctx.net, ctx.domain)
    return out
