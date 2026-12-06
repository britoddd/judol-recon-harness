"""Stage 13: unedited captures (viewport + full page) with a sidecar JSON for URL and UTC time.
Headless has no URL bar: we never paint one. The dossier prints URL/time in a caption band outside the image."""
import hashlib
import json
import re

from .. import vault
from ..browser import VIEWPORT, page
from ..net import UA, utcnow
from ..parsers import payment, visible_text

PAY_KINDS = ("bank", "ewallet", "qris_nmid", "va")


def rendered_payment(domain: str, name: str, url: str, html: str) -> dict | None:
    """Payment numbers that only exist after JavaScript ran (same parser as stage 9, on the DOM the browser already
    loaded for this capture: no extra request). The rendered text is saved as evidence next to the screenshots."""
    text = visible_text(html)
    hits = payment(text)
    if not any(hits[k] for k in PAY_KINDS):
        return None
    f = f"rendered_{name}.txt"
    vault.save_raw(domain, f, text.encode("utf-8"))
    return {"name": name, "url": url, "raw": f"raw/{f}", "captured_at_utc": utcnow(), **{k: hits[k] for k in PAY_KINDS}}


def capture_name(path: str) -> str:
    return "page_" + (re.sub(r"[^a-z0-9]+", "_", path.lower()).strip("_") or "root")[:60]


def targets(ctx) -> list[tuple[str, str]]:
    if ctx.inp.get("capture_paths"):  # on-demand capture of chosen seed paths only (from the chat or --capture)
        return [(capture_name(p), ctx.base + p) for p in ctx.inp["capture_paths"]]
    t = [("home", ctx.base + "/")]
    pay = ctx.load("payment")
    if pay.get("status") == 200:
        t.append(("deposit", pay["url"]))
    guide = (pay.get("guide_pages") or ctx.load("content").get("judol_pages") or [])[:1]
    if guide:  # the gambling guide one click below home: often the real evidence page
        t.append(("guide", guide[0]))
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
    shots, rendered = [], []
    with page(ctx.net) as pg:
        for name, url in targets(ctx):
            try:
                pg.goto(url, wait_until="load", timeout=45000)
                pg.wait_for_timeout(2500)
                t = utcnow()
                try:
                    rp = rendered_payment(ctx.domain, name, pg.url, pg.content())
                    if rp:
                        rendered.append(rp)
                except Exception as e:  # a parse problem must not cost the screenshot
                    rendered.append({"name": name, "url": url, "error": f"{type(e).__name__}: {str(e)[:200]}"})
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
    if ctx.inp.get("capture_paths"):  # keep the earlier captures; replace only the ones re-taken now
        new = {x["name"] for x in shots}
        old = ctx.load("screenshots")
        shots = [x for x in old.get("shots", []) if x.get("name") not in new] + shots
        rendered = [x for x in old.get("rendered_payment", []) if x.get("name") not in new] + rendered
    return {"shots": shots, "rendered_payment": rendered, "tools": ["playwright"]}
