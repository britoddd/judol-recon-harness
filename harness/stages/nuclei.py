"""Stage 11: nuclei with safe tags only. Skipped (and recorded) if nuclei is not installed."""
import json
import shutil
import subprocess

INCLUDE = "exposure,misconfiguration,exposed-panel,tech,ssl"
EXCLUDE = "cve,fuzzing,fuzz,dos,sqli,xss,rce,intrusive,bruteforce,default-login,oast,lfi,ssrf,injection"


def cmd(target: str, ua: str) -> list[str]:
    return ["nuclei", "-u", target, "-tags", INCLUDE, "-etags", EXCLUDE, "-exclude-type", "dns,network,headless",
            "-rate-limit", "3", "-c", "2", "-disable-update-check", "-jsonl", "-silent", "-no-color",
            "-H", f"User-Agent: {ua}"]


def run(ctx):
    c = cmd(ctx.base + "/", ctx.net.client.headers["User-Agent"])
    if ctx.dry_run:
        print("[dry-run]", " ".join(c))
        return {}
    if not shutil.which("nuclei"):
        return {"skipped": "nuclei not installed"}
    p = subprocess.run(c, capture_output=True, text=True, timeout=1800)
    hits = []
    for line in p.stdout.splitlines():
        try:
            j = json.loads(line)
        except ValueError:
            continue
        hits.append({"template": j.get("template-id"), "name": (j.get("info") or {}).get("name"),
                     "severity": (j.get("info") or {}).get("severity"), "matched": j.get("matched-at"),
                     "tags": (j.get("info") or {}).get("tags")})
    return {"command": " ".join(c), "findings": hits, "tools": ["nuclei"]}
