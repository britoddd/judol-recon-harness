"""EVID_ACTIVE support: ASN (Team Cymru DNS), urlscan.io permalink, Wayback snapshot. No request goes to the target."""
import json
import os

import dns.resolver


def asn(ip: str) -> dict:
    try:
        rev = ".".join(reversed(ip.split(".")))
        o = dns.resolver.resolve(f"{rev}.origin.asn.cymru.com", "TXT", lifetime=8)[0].to_text().strip('"').split(" | ")
        n = dns.resolver.resolve(f"AS{o[0].split()[0]}.asn.cymru.com", "TXT", lifetime=8)[0].to_text().strip('"').split(" | ")
        return {"ip": ip, "asn": f"AS{o[0].split()[0]}", "prefix": o[1], "cc": o[2], "name": n[-1]}
    except Exception as e:
        return {"ip": ip, "error": type(e).__name__}


def urlscan(net, d):
    hdr = {"API-Key": os.environ["URLSCAN_API_KEY"]} if os.environ.get("URLSCAN_API_KEY") else {}
    r = net.get(f"https://urlscan.io/api/v1/search/?q=page.domain:{d}&size=1", headers=hdr)
    try:
        res = json.loads(r.text)["results"] if r and r.status == 200 else []
    except (ValueError, KeyError):
        res = []
    return {"permalink": f"https://urlscan.io/result/{res[0]['_id']}/", "time": res[0].get("task", {}).get("time")} if res else None


def wayback(net, d):
    r = net.get(f"https://archive.org/wayback/available?url={d}")
    try:
        s = json.loads(r.text)["archived_snapshots"].get("closest") if r and r.status == 200 else None
    except (ValueError, KeyError):
        s = None
    return {"url": s["url"], "timestamp": s["timestamp"]} if s else None


def run(ctx):
    if ctx.dry_run:
        print(f"[dry-run] ASN lookups via origin.asn.cymru.com (DNS)")
    ips = [] if ctx.dry_run else ctx.load("dns").get("A", [])[:4]
    return {"asn": [asn(i) for i in ips], "urlscan": urlscan(ctx.net, ctx.domain), "wayback": wayback(ctx.net, ctx.domain),
            "tools": ["urlscan.io", "Wayback Machine", "Team Cymru ASN"]}
