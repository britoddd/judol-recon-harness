"""Team progress sheet (Google Sheets through the scraper's Apps Script web app + tools/Code.gs).
Reading is free. Every write is a proposal with old -> new values that a human approves (web UI or a chat card),
except the Seeds-page auto-run, which claims a row and writes flagged results directly (see autorun.py);
the web app refuses a write if a teammate changed one of those cells in the meantime.
This talks only to the team's own sheet, never to a target."""
import json
import os
import time
import uuid

import httpx

from . import vault
from .net import utcnow

URL = os.environ.get("SHEET_URL", "").strip()
TOKEN = os.environ.get("SHEET_TOKEN", "").strip()
ME = os.environ.get("TEAM_MEMBER", "").strip() or "harness"
EDITABLE = ("Category", "Hacked site", "WhatsApp", "Telegram", "Banks / e-wallets", "Status", "Checked by", "Notes",
            "Confidence", "Same operator as", "Submitted at (WIB)")
STATUS = ("To check", "Confirmed judol", "Not judol", "Reported", "Taken down")
_cache: dict = {}


def enabled() -> bool:
    return bool(URL and TOKEN)


def _pending_path():
    return vault.OUT / "_sheet_pending.json"


def _call(method: str, **kw) -> dict:
    if not enabled():
        raise RuntimeError("team sheet not set up: add SHEET_URL and SHEET_TOKEN to secrets.env")
    r = httpx.request(method, URL, timeout=30, follow_redirects=True, **kw)
    try:
        j = r.json()
    except ValueError:
        raise RuntimeError(f"sheet answered HTTP {r.status_code}, not JSON (check the web app deployment and access)")
    if j.get("error") or j.get("ok") is False:
        raise RuntimeError(str(j.get("error", "sheet refused")) + (": " + json.dumps(j["conflicts"], ensure_ascii=False) if j.get("conflicts") else ""))
    return j


def rows(fresh=False) -> list[dict]:
    """All tracker rows as {column: display value}. Cached 20 s so pages and the agent don't hammer the sheet."""
    if fresh or time.time() - _cache.get("t", 0) > 20:
        j = _call("GET", params={"token": TOKEN, "action": "rows"})
        if "header" not in j:  # the scraper's doGet answered: the one-line hook in Code.gs is missing
            raise RuntimeError("the web app did not return rows: add the harness line to doGet in Code.gs and deploy a new version")
        h = j["header"]
        _cache.update(t=time.time(), rows=[dict(zip(h, r)) for r in j["rows"] if str(r[h.index("Domain")]).strip()])
    return _cache["rows"]


def row(domain: str, fresh=False) -> dict | None:
    d = domain.strip().lower()
    return next((r for r in rows(fresh) if r.get("Domain", "").strip().lower() == d), None)


def clean(fields: dict) -> dict:
    out = {}
    for k, v in (fields or {}).items():
        if k not in EDITABLE:
            raise ValueError(f"column not editable: {k}")
        v = " ".join(str(v).split())[:500]
        if k == "Status" and v not in STATUS:
            raise ValueError(f"Status must be one of: {', '.join(STATUS)}")
        out[k] = v
    return out


def changes(domain: str, fields: dict) -> tuple[list[dict], bool]:
    """[{col, old, new}] for the cells that would actually change, and whether the domain is already a row."""
    cur = row(domain, fresh=True)  # never diff against a cached copy: a teammate may have just edited the row
    return [{"col": k, "old": (cur or {}).get(k, ""), "new": v} for k, v in clean(fields).items()
            if (cur or {}).get(k, "") != v], cur is not None


def write(domain: str, ch: list[dict], create: bool) -> dict:
    """Apply approved changes. `old` values are sent as expectations: a teammate's newer edit wins (conflict)."""
    j = _call("POST", content=json.dumps({"token": TOKEN, "action": "update", "domain": domain.strip().lower(), "create": create,
                                          "set": {c["col"]: c["new"] for c in ch},
                                          "expect": {c["col"]: c["old"] for c in ch}}),
              headers={"Content-Type": "text/plain"})  # Apps Script reads the raw body
    _cache.clear()
    return j


# ---- approval queue ----
def pending(domain: str | None = None) -> list[dict]:
    p = _pending_path()
    items = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    return [x for x in items if domain is None or x["domain"] == domain]


def _save(items):
    p = _pending_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def propose(domain: str, fields: dict, by: str, why: str = "") -> dict | None:
    """Queue a change for human approval. Nothing is written to the sheet here."""
    ch, exists = changes(domain, fields)
    if not ch:
        return None
    item = {"id": uuid.uuid4().hex[:10], "domain": domain, "by": by, "why": why[:300], "at": utcnow(),
            "changes": ch, "new_row": not exists}
    _save([x for x in pending() if not (x["domain"] == domain and x["by"] == by)] + [item])  # newest proposal per source
    return item


def decide(pid: str, approve: bool) -> dict:
    items = pending()
    item = next((x for x in items if x["id"] == pid), None)
    if not item:
        raise ValueError("no such pending change")
    res = write(item["domain"], item["changes"], item["new_row"]) if approve else {"ok": True}
    _save([x for x in items if x["id"] != pid])  # a conflict raises above and keeps the item for another look
    return res


# ---- what the evidence says ----
def suggest(domain: str) -> dict:
    """Fields the harness can back with evidence for this domain. Human-entered cells are only appended to."""
    from . import claims as C
    A = C.gather(domain)
    cur = row(domain, fresh=True) or {}
    f = {}
    con = A["content"]
    if C.auto_category(A) == "judol" and cur.get("Status", "") in ("", "To check"):
        f["Status"] = "Confirmed judol"
    if not cur.get("Category") and C.rule_judol(con) and (con.get("gambling_links") or con.get("judol_pages")):
        f["Category"] = "casino"  # floor from gambling anchors / pages; a human narrows it (slot, togel, sportsbook)
    p = C.payments(A)
    prov = {str(x.get("provider", "")).lower() for x in p["bank"] + p["ewallet"] if x.get("provider")}
    prov |= {"qris"} if p["qris_nmid"] else set()
    prov |= set(A["payment"].get("methods_named", []))  # named on the deposit / guide page (fixed list, quoted)
    have = {s.strip() for s in cur.get("Banks / e-wallets", "").split(",") if s.strip()}
    if prov - have:
        f["Banks / e-wallets"] = ", ".join(sorted(have | prov))
    same = [d for d in A["cluster"].get("validated", []) if d != domain]
    if same:
        f["Same operator as"] = ", ".join(same)
    if not cur.get("Checked by"):
        f["Checked by"] = ME
    claims = C.derive(A, C.resolve({"seed_domain": domain}, A))
    note = f"harness {utcnow()[:10]}: {len(claims)} claims, est {C.estimate(claims)['capped']}/20"
    if note.split(":")[0] not in cur.get("Notes", ""):
        f["Notes"] = (cur.get("Notes", "") + " | " if cur.get("Notes") else "") + note
    return f


if __name__ == "__main__":  # offline self-check of the parts that need no sheet
    assert clean({"Status": "Reported"}) == {"Status": "Reported"}
    for bad in ({"Status": "maybe"}, {"Domain": "x.com"}):
        try:
            clean(bad)
            raise SystemExit(f"accepted {bad}")
        except ValueError:
            pass
    print("sheet self-check ok")
