"""The only HTTP path to a target. GET/HEAD only, every request logged, dry-run aware."""
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import httpx

UA = "Hackathon303-JudolRecon/1.0 (read-only OSINT research; IMPHNEN Hackathon 303)"
ALLOWED = ("GET", "HEAD")


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Resp:
    status: int
    url: str
    headers: dict
    body: bytes
    history: list = field(default_factory=list)  # [(url, status), ...] redirect hops

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


class Net:
    def __init__(self, log_path: Path, dry_run: bool = False, timeout: float = 20):
        self.log_path, self.dry_run = log_path, dry_run
        # verify=False: judol sites often run broken TLS; we only read. TLS facts come from the tls stage.
        self.client = httpx.Client(
            headers={"User-Agent": UA}, timeout=timeout, follow_redirects=True, verify=False,
            event_hooks={"request": [self._guard], "response": [self._log_resp]},
        )

    @staticmethod
    def _guard(req: httpx.Request):
        if req.method not in ALLOWED:  # hard fail, never caught
            raise RuntimeError(f"BLOCKED: {req.method} {req.url} (only GET/HEAD allowed)")

    def _log_resp(self, r: httpx.Response):
        self.log(r.request.method, str(r.request.url), r.status_code)

    def log(self, method, url, status):
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": utcnow(), "method": method, "url": url, "status": status}) + "\n")

    def request(self, method: str, url: str, max_bytes: int = 3_000_000, **kw) -> Resp | None:
        if method not in ALLOWED:
            raise RuntimeError(f"BLOCKED: {method} {url} (only GET/HEAD allowed)")
        if self.dry_run:
            print(f"[dry-run] {method} {url}")
            return None
        try:
            with self.client.stream(method, url, **kw) as r:
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) >= max_bytes:  # never pull a whole dump/backup
                        break
                hist = [(str(h.url), h.status_code) for h in r.history]
                return Resp(r.status_code, str(r.url), dict(r.headers), body[:max_bytes], hist)
        except httpx.HTTPError as e:
            self.log(method, url, f"error:{type(e).__name__}")
            return None

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def head(self, url, **kw):
        return self.request("HEAD", url, **kw)
