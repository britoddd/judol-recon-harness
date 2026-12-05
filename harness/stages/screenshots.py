"""Stage 13: unedited captures (viewport + full page) with a sidecar JSON for URL and UTC time.
Headless has no URL bar: we never paint one. The dossier prints URL/time in a caption band outside the image."""
import hashlib
import json

from .. import vault
from ..browser import VIEWPORT, page
from ..net import UA, utcnow


def targets(ctx) -> list[tuple[str, str]]:
    t = [("home", ctx.base + "/")]
    pay = ctx.load("payment")
    if pay.get("status") == 200:
        t.append(("deposit", pay["url"]))
    alt = ctx.load("altlinks")
    if alt.get("page"):
        t.append(("altlinks", alt["page"]))
    return t


def run(ctx):
    if ctx.dry_run:
        for n, u in targets(ctx):
            print(f"[dry-run] screenshot {n} {u}")
        return {}
    d = vault.ddir(ctx.domain) / "screenshots"
    d.mkdir(exist_ok=True)
    shots = []
    with page(ctx.net) as pg:
        for name, url in targets(ctx):
            try:
                pg.goto(url, wait_until="load", timeout=45000)
                pg.wait_for_timeout(2500)
                t = utcnow()
                for kind, full in (("viewport", False), ("full", True)):
                    f = d / f"{name}_{kind}.png"
                    pg.screenshot(path=str(f), full_page=full)
                    meta = {"requested_url": url, "final_url": pg.url, "captured_at_utc": t, "kind": kind,
                            "viewport": VIEWPORT, "user_agent": UA, "browser": "chromium headless (playwright)",
                            "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "edited": False,
                            "note": "Headless capture: no URL bar in pixels. URL/time recorded here, not painted on image."}
                    f.with_suffix(".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
                    shots.append({"name": name, "kind": kind, "file": f"screenshots/{f.name}", **meta})
            except Exception as e:
                shots.append({"name": name, "url": url, "error": f"{type(e).__name__}: {str(e)[:200]}"})
    return {"shots": shots, "tools": ["playwright"]}
