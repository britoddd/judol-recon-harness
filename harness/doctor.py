"""`make doctor`: check that this machine is ready. Prints ok / warn / FAIL per item and never prints a secret value,
so the output is safe to paste into a chat (or to let Claude Code read)."""
import os
import shutil

import httpx

from . import inputs, model, sheet, vault

RESULTS: list[tuple[str, str, str]] = []


def say(level: str, what: str, detail: str = ""):
    RESULTS.append((level, what, detail))
    print(f"  {level:<5} {what}" + (f": {detail}" if detail else ""))


def secrets():
    set_ = lambda k: bool(os.environ.get(k, "").strip())
    if model.CUSTOM:
        say("ok", "AI provider", f"custom: {model.MODEL} at {model.BASE_URL}" + ("" if model.api_key() else " (no key)"))
    else:
        say("ok" if set_("NETRA_API_KEY") else "FAIL", "NETRA_API_KEY", "set" if set_("NETRA_API_KEY") else "empty: add it to secrets.env")
    say("ok" if set_("URLSCAN_API_KEY") else "warn", "URLSCAN_API_KEY", "set" if set_("URLSCAN_API_KEY") else "empty: urlscan lookups are skipped")
    say("ok", "NETRA_RPM", os.environ.get("NETRA_RPM") or "10 (default)")
    say("ok", "HARNESS_UA", os.environ.get("HARNESS_UA") or "identified (default)")
    sh = [k for k in ("SHEET_URL", "SHEET_TOKEN") if set_(k)]
    if len(sh) == 1:
        say("FAIL", "team sheet", "set both SHEET_URL and SHEET_TOKEN, or neither")
    elif sh:
        say("ok" if set_("TEAM_MEMBER") else "warn", "TEAM_MEMBER",
            os.environ.get("TEAM_MEMBER") or "empty: your claims show as 'harness'")


def output():
    try:
        vault.OUT.mkdir(parents=True, exist_ok=True)
        t = vault.OUT / ".doctor-write-test"
        t.write_text("ok")
        t.unlink()
        say("ok", "output folder writable", str(vault.OUT))
    except OSError as e:
        say("FAIL", "output folder writable", f"{e.strerror}. On the host run: sudo chown -R 1000:1000 output")
    t = inputs.team()
    say("ok" if t.get("team") and t.get("contact") else "warn", "team name + contact",
        "set" if t.get("team") and t.get("contact") else "not set yet: fill the Team card on the web home page")


def tools():
    for name in ("nuclei", "whatweb", "whois"):
        say("ok" if shutil.which(name) else "FAIL", f"tool {name}", "found" if shutil.which(name) else "missing: run make build")
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            p.chromium.launch().close()
        say("ok", "headless Chromium", "starts")
    except Exception as e:
        say("FAIL", "headless Chromium", f"{type(e).__name__}: run make build")


def services():
    if model.available():
        name = "AI API" if model.CUSTOM else "Netra API"
        try:  # model list only: no completion, no tokens spent
            r = httpx.get(model.BASE_URL + "/models", timeout=20,
                          headers={"Authorization": "Bearer " + model.api_key()} if model.api_key() else {})
            say("ok" if r.status_code == 200 else "FAIL", name, f"HTTP {r.status_code}"
                + ("" if r.status_code == 200 else " (401/403 = wrong key)"))
            if r.status_code == 200 and model.CUSTOM and model.MODEL not in r.text:
                say("warn", "AI_MODEL", f"{model.MODEL} not in the endpoint's model list (Ollama: ollama pull {model.MODEL})")
        except httpx.HTTPError as e:
            say("FAIL", name, f"unreachable: {type(e).__name__}"
                + (" (Ollama: is it running and listening on 0.0.0.0?)" if model.CUSTOM else ""))
    if sheet.enabled():
        try:
            say("ok", "team sheet", f"{len(sheet.rows(fresh=True))} rows readable")
        except Exception as e:
            say("FAIL", "team sheet", str(e)[:200])
    else:
        say("warn", "team sheet", "not configured (optional)")


def run() -> int:
    print("Judol recon harness: setup check (no secret values are printed)")
    for part in (secrets, output, tools, services):
        part()
    bad = sum(1 for lv, _, _ in RESULTS if lv == "FAIL")
    print(f"\n{'Ready.' if not bad else f'{bad} problem(s) to fix (see FAIL lines).'} "
          f"{sum(1 for lv, _, _ in RESULTS if lv == 'warn')} warning(s).")
    return 1 if bad else 0
