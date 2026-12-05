"""The only HTTP path to a target. GET/HEAD only, every request logged, dry-run aware."""
import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import httpx

# Default: a User-Agent that names the harness (CLAUDE.md §5).
UA_IDENTIFIED = "Mozilla/5.0 (compatible; Hackathon303-JudolRecon/1.0; read-only OSINT research; IMPHNEN Hackathon 303)"
# Opt-in (HARNESS_UA=browser): what a normal Chrome visitor sends. For sites that block identified research clients
# (shown by a 429-vs-200 test). Still GET/HEAD only; the mode is logged on every request and stated in the dossier.
UA_BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
UA_MODE = "browser" if os.environ.get("HARNESS_UA", "").strip().lower() == "browser" else "identified"
UA = UA_BROWSER if UA_MODE == "browser" else UA_IDENTIFIED
DELAY = float(os.environ.get("HARNESS_DELAY", "1.5"))  # seconds between requests to the same host
RETRIES_429 = 3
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
        self._last: dict[str, float] = {}
        self._limited: set[str] = set()  # hosts that kept answering 429
        # verify=False: judol sites often run broken TLS; we only read. TLS facts come from the tls stage.
        self.client = httpx.Client(
            headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                     "Accept-Language": "id-ID,id;q=0.9,en;q=0.8"}, timeout=timeout, follow_redirects=True, verify=False,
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
            f.write(json.dumps({"t": utcnow(), "method": method, "url": url, "status": status, "ua": UA_MODE}) + "\n")

    def request(self, method: str, url: str, max_bytes: int = 3_000_000, **kw) -> Resp | None:
        if method not in ALLOWED:
            raise RuntimeError(f"BLOCKED: {method} {url} (only GET/HEAD allowed)")
        if self.dry_run:
            print(f"[dry-run] {method} {url}")
            return None
        host, retry = httpx.URL(url).host, kw.pop("retry", True)
        tries = 0 if host in self._limited or not retry else RETRIES_429  # host already refused after retries: one try per URL, no retry storm
        for attempt in range(tries + 1):
            self._pace(url)
            r = self._send(method, url, max_bytes, **kw)
            if r is None or r.status != 429:
                return r
            if attempt == tries:
                if retry:
                    self._limited.add(host)
                return r
            ra = r.headers.get("retry-after", "")
            wait = min(int(ra), 60) if ra.isdigit() else (5, 15, 30)[attempt]
            print(f"   429 from {url}; waiting {wait}s (attempt {attempt + 1}/{tries})")
            time.sleep(wait)

    def _pace(self, url):
        """Polite pacing per host: a burst of requests is what gets rate-limited, not the GETs themselves."""
        host = httpx.URL(url).host
        gap = DELAY - (time.time() - self._last.get(host, 0))
        if gap > 0:
            time.sleep(gap)
        self._last[host] = time.time()

    def _send(self, method, url, max_bytes, **kw):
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
