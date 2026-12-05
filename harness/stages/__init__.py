"""Stage runner. Each stage module exposes run(ctx) -> dict; the result is saved as <stage>.json."""
import importlib
import traceback
from dataclasses import dataclass, field

from .. import vault
from ..net import Net, utcnow

HARNESS_VERSION = 2  # 2 = follow-the-gambling-links content stage; stamped on every artifact, shown as a badge in the UI
RECON = ["liveness", "dns_", "archive", "whois_", "tls", "favicon", "fingerprint", "content", "altlinks",
         "payment", "trackers", "paths", "nuclei", "redirects", "screenshots", "classify"]


@dataclass
class Ctx:
    domain: str
    inp: dict
    net: Net
    dry_run: bool = False
    approve: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def base(self) -> str:
        return f"https://{self.domain}"

    def load(self, stage, default=None):
        return vault.load(self.domain, stage, default if default is not None else {})

    def raw(self, name) -> str:
        return vault.load_raw(self.domain, name)


def run_stage(ctx: Ctx, name: str):
    mod = importlib.import_module(f"{__name__}.{name}")
    stage = name.rstrip("_")
    print(f"--> {stage}")
    try:
        data = mod.run(ctx)
    except Exception as e:  # one stage failing must not kill the pipeline; record it
        if "BLOCKED" in str(e):
            raise
        traceback.print_exc()
        data = {"error": f"{type(e).__name__}: {e}"}
    if ctx.dry_run:
        return data
    data = {"stage": stage, "domain": ctx.domain, "captured_at": utcnow(), "harness_version": HARNESS_VERSION, **(data or {})}
    vault.save(ctx.domain, stage, data)
    return data
