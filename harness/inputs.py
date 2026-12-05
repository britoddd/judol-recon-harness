"""Run input, layered: input.json (optional) < output/_team.json < output/<seed>/input.json < DOMAIN.
Team identity is stored once; everything else is per seed, inside that seed's evidence folder."""
import json
from datetime import datetime

from . import vault
from .claims import ITEMS
from .parsers import normalize_domain

CATEGORIES = ("judol", "penipuan", "ilegal_lain", "tidak_yakin")
TEAM = ("team", "contact")
LISTS = ("ad_urls", "candidates", "ticket_ref_ids", "aduan_ref_ids", "skip_codes")
TEXT = ("category_claim", "found_at", "deposit_path", "payment_gateway", "submission_id")


def _read(p):
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def team() -> dict:
    return _read(vault.OUT / "_team.json")


def seed_input(seed: str) -> dict:
    return _read(vault.OUT / seed / "input.json")


def load(path: str | None, domain: str | None) -> dict:
    from pathlib import Path
    base = _read(Path(path)) if path else {}
    seed = normalize_domain(domain or base.get("seed_domain") or "")
    same = bool(base.get("seed_domain")) and normalize_domain(base["seed_domain"]) == seed
    inp = dict(base) if same else {k: base[k] for k in TEAM if k in base}  # another seed's fields never leak in
    inp.update({k: v for k, v in team().items() if v})
    inp.update(seed_input(seed))
    inp["seed_domain"] = seed
    clean, errors = validate(inp)
    if errors:
        raise ValueError("; ".join(errors))
    return clean


def validate(raw: dict) -> tuple[dict, list[str]]:
    """Normalize and check every field. Returns (clean, errors)."""
    out, err = {}, []
    for k, v in raw.items():
        if k in LISTS:
            v = [x.strip() for x in (v.splitlines() if isinstance(v, str) else v or []) if str(x).strip()]
        elif isinstance(v, str):
            v = v.strip() or None
        out[k] = v
    try:
        out["seed_domain"] = normalize_domain(out.get("seed_domain") or "")
    except ValueError as e:
        err.append(str(e))
    if out.get("category_claim") not in (None, *CATEGORIES):
        err.append(f"category_claim must be one of {', '.join(CATEGORIES)} or empty (auto)")
    if out.get("found_at"):
        try:
            if datetime.fromisoformat(out["found_at"]).tzinfo is None:
                err.append("found_at needs a time zone, e.g. 2026-12-05T14:20:00+07:00")
        except ValueError:
            err.append("found_at is not ISO 8601")
    if out.get("deposit_path") and not out["deposit_path"].startswith("/"):
        err.append("deposit_path must start with /")
    for u in out.get("ad_urls") or []:
        if not u.startswith(("http://", "https://")):
            err.append(f"ad URL must start with http(s)://: {u}")
    cands = []
    for d in out.get("candidates") or []:
        try:
            cands.append(normalize_domain(d))
        except ValueError:
            err.append(f"candidate is not a domain: {d}")
    out["candidates"] = cands
    bad = [c for c in out.get("skip_codes") or [] if c not in ITEMS]
    if bad:
        err.append(f"unknown item_code in skip_codes: {', '.join(bad)}")
    if out.get("contact") and "@" not in out["contact"]:
        err.append("contact must be an email")
    out["env_show_secrets"] = bool(raw.get("env_show_secrets"))
    return out, err


def save_seed(raw: dict) -> tuple[dict, list[str]]:
    clean, err = validate(raw)
    if not err:
        keep = {k: clean.get(k) for k in (*TEXT, *LISTS, "env_show_secrets")}
        p = vault.ddir(clean["seed_domain"]) / "input.json"
        p.write_text(json.dumps({"seed_domain": clean["seed_domain"], **keep}, indent=2, ensure_ascii=False), encoding="utf-8")
    return clean, err


def save_team(raw: dict) -> tuple[dict, list[str]]:
    t = {k: (raw.get(k) or "").strip() for k in TEAM}
    err = [] if not t["contact"] or "@" in t["contact"] else ["contact must be an email"]
    if not err:
        vault.OUT.mkdir(parents=True, exist_ok=True)
        (vault.OUT / "_team.json").write_text(json.dumps(t, indent=2, ensure_ascii=False), encoding="utf-8")
    return t, err


def seed_path(p: str) -> str:
    """A path on the seed itself: no scheme, no host, so a capture can never leave the seed."""
    p = (p or "").strip()
    if not p.startswith("/") or p.startswith("//") or "\\" in p or any(c.isspace() for c in p) or len(p) > 300:
        raise ValueError(f"capture path must be a path on the seed, like /promo (got {p!r})")
    return p
