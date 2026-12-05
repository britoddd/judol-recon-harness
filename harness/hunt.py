"""Seed hunting from certificate transparency only. No request is sent to any listed domain:
the list is for the team to review and pick from (CLAUDE.md §2: the team supplies the seed)."""
import json
from datetime import datetime, timedelta, timezone

from . import vault
from .parsers import etld1


def hunt(net, keyword: str, days: int = 3, limit: int = 60) -> list[dict]:
    # crt.sh no longer serves %wildcard% search; identity matches whole name labels
    r = net.get("https://crt.sh/", params={"identity": keyword, "output": "json", "exclude": "expired"},
                timeout=180, max_bytes=60_000_000)
    if r is None or r.status != 200:
        print(f"crt.sh returned {r.status if r else 'no response'} (it is often slow; retry or try another keyword)")
        return []
    try:
        rows = json.loads(r.text)
    except ValueError:
        print("crt.sh response was cut off or not JSON; try a narrower keyword")
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    seen: dict[str, dict] = {}
    for x in rows:
        try:
            nb = datetime.fromisoformat(x["not_before"]).replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        if nb < cutoff:
            continue
        for name in x.get("name_value", "").split("\n"):
            name = name.lstrip("*.").lower()
            d = etld1(name)
            d = d if d and keyword.lower() in d else (name if keyword.lower() in name else "")  # e.g. x-maxwin.pages.dev
            if d:
                s = seen.setdefault(d, {"domain": d, "newest_cert": nb.isoformat(), "certs": 0})
                s["certs"] += 1
                s["newest_cert"] = max(s["newest_cert"], nb.isoformat())
    out = sorted(seen.values(), key=lambda s: s["newest_cert"], reverse=True)[:limit]
    p = vault.OUT / "_hunt"
    p.mkdir(parents=True, exist_ok=True)
    (p / f"{keyword}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out
