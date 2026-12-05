"""Local web UI: evidence browser + DeepSeek chat per seed. Stdlib only.
Binds inside the container; the Makefile publishes it on the VM's 127.0.0.1 only (reach it through an SSH tunnel).
It never contacts a target: the model sees only local evidence files, same as `make ask`."""
import json
import mimetypes
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import chat, inputs, model, vault, webpages
from .parsers import normalize_domain, redact

STATIC = Path(__file__).resolve().parent / "static"
mimetypes.add_type("font/woff2", ".woff2")
TEXT_EXT = (".json", ".jsonl", ".html", ".txt", ".log", ".xml", ".md")
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
PREVIEW_MAX = 200_000


def file_list(seed: str) -> list[dict]:
    base = vault.OUT / seed
    out = []
    for p in sorted(base.rglob("*")):
        ext = p.suffix.lower()
        if not p.is_file() or p.name == "dashboard.html" or ext not in TEXT_EXT + IMG_EXT:
            continue
        kind = "image" if ext in IMG_EXT else "json" if ext in (".json", ".jsonl") else "html" if ext == ".html" else "text"
        out.append({"path": p.relative_to(base).as_posix(), "size": p.stat().st_size, "kind": kind, "chat": kind != "image"})
    return out


def preview(seed: str, rel: str) -> dict | None:
    """Text for the preview pane: redacted like chat context, never rendered as HTML by the page."""
    p = chat.safe_path(seed, rel)
    if not p or p.suffix.lower() not in TEXT_EXT:
        return None
    text = redact(p.read_text(encoding="utf-8", errors="replace"))
    return {"text": text[:PREVIEW_MAX], "truncated": len(text) > PREVIEW_MAX}

RUNS: dict[str, dict] = {}  # seed -> {"proc", "cmd"}
CMDS = {"dry": ["all", "--dry-run"], "all": ["all"], "recon": ["recon"], "cluster": ["cluster", "--approve"],
        "dossier": ["dossier"], "report": ["report-draft"]}
APP_DIR = Path(__file__).resolve().parent.parent


def seeds() -> list[str]:
    return sorted(p.name for p in vault.OUT.iterdir() if p.is_dir() and not p.name.startswith("_")) if vault.OUT.is_dir() else []


def state(seed: str) -> dict:
    r = RUNS.get(seed)
    if not r:
        return {"state": "idle", "cmd": None}
    code = r["proc"].poll()
    return {"state": "running" if code is None else ("done" if code == 0 else "failed"), "cmd": r["cmd"]}


def start_run(seed: str, key: str) -> str | None:
    if key not in CMDS:
        return "unknown command"
    if state(seed)["state"] == "running":
        return "a run is already in progress for this seed"
    log = open(vault.ddir(seed) / "run.log", "w", encoding="utf-8")
    log.write(f"$ harness {' '.join(CMDS[key])} --domain {seed}\n")
    log.flush()
    proc = subprocess.Popen([sys.executable, "-u", "-m", "harness", *CMDS[key], "--domain", seed],
                            stdout=log, stderr=subprocess.STDOUT, cwd=APP_DIR)
    RUNS[seed] = {"proc": proc, "cmd": " ".join(CMDS[key])}
    return None


def status(seed: str) -> dict:
    base = vault.OUT / seed
    log = (base / "run.log").read_text(encoding="utf-8", errors="replace") if (base / "run.log").exists() else ""
    cl = vault.load(seed, "cluster", {})
    cands = [] if cl.get("approved") else [{"domain": d, "via": v} for d, v in (cl.get("candidates") or {}).items()]
    outs = [f for f in ("dashboard.html", "claims.json", "dossier.pdf", "requests.log") if (base / f).exists()]
    outs += [f"reports/{p.name}" for p in sorted((base / "reports").glob("*.txt"))] if (base / "reports").is_dir() else []
    return {**state(seed), "log": "\n".join(log.splitlines()[-400:]), "candidates": cands, "outputs": outs}


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(b)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str), "application/json; charset=utf-8")

    def _seed(self, name):
        try:
            d = normalize_domain(name)
        except ValueError:
            return None
        return d if d in seeds() else None

    def do_GET(self):
        parts = [p for p in unquote(urlparse(self.path).path).split("/") if p]
        if not parts:
            return self._send(200, webpages.render(webpages.HOME))
        if parts[0] == "seed" and len(parts) == 2 and (s := self._seed(parts[1])):
            return self._send(200, webpages.render(webpages.SEED, s))
        if parts[0] == "chat" and len(parts) == 2 and (s := self._seed(parts[1])):
            return self._send(200, (STATIC / "chat.html").read_text(encoding="utf-8").replace("__SEED__", s))
        if parts[0] == "api":
            if parts[1:] == ["team"]:
                return self._json(200, inputs.team())
            if parts[1:] == ["seeds"]:
                return self._json(200, {"seeds": [{"seed": x, **state(x), "dashboard": (vault.OUT / x / "dashboard.html").exists()}
                                                  for x in seeds()]})
            if len(parts) == 3 and (s := self._seed(parts[1])):
                if parts[2] == "files":
                    return self._json(200, {"files": file_list(s)})
                if parts[2] == "file":
                    pv = preview(s, parse_qs(urlparse(self.path).query).get("path", [""])[0])
                    return self._json(200, pv) if pv else self._json(404, {"error": "file not found"})
                if parts[2] == "input":
                    return self._json(200, inputs.seed_input(s))
                if parts[2] == "status":
                    return self._json(200, status(s))
            return self._json(404, {"error": "not found"})
        if parts[0] == "static" and len(parts) >= 2:
            f = (STATIC / "/".join(parts[1:])).resolve()
            if f.is_relative_to(STATIC) and f.is_file():
                return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
            return self._send(404, "not found")
        if (s := self._seed(parts[0])) and (p := chat.safe_path(s, "/".join(parts[1:]))):  # static evidence, read-only
            return self._send(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
        self._send(404, "not found")

    def _trusted(self) -> bool:
        """Only this UI may POST: same Origin, JSON body. Stops other sites in the browser from starting runs."""
        origin = self.headers.get("Origin")
        same = origin is None or urlparse(origin).netloc == self.headers.get("Host")
        return same and (self.headers.get("Content-Type") or "").startswith("application/json")

    def do_POST(self):  # local UI API only; runs go through the same GET/HEAD-only harness as the CLI
        if not self._trusted():
            return self._json(403, {"error": "forbidden"})
        parts = [p for p in unquote(urlparse(self.path).path).split("/") if p]
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 2_000_000)) or b"{}")
        except ValueError:
            return self._json(400, {"error": "bad json"})
        if parts == ["api", "team"]:
            t, err = inputs.save_team(body)
            return self._json(400, {"error": "; ".join(err)}) if err else self._json(200, t)
        if parts == ["api", "new"]:
            try:
                seed = normalize_domain(str(body.get("seed_domain", "")))
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            if seed not in seeds():
                inputs.save_seed({"seed_domain": seed})
            return self._json(200, {"seed": seed})
        if len(parts) != 3 or parts[0] != "api" or not (s := self._seed(parts[1])):
            return self._json(404, {"error": "not found"})
        if parts[2] == "input":
            clean, err = inputs.save_seed({**body, "seed_domain": s})
            return self._json(400, {"error": "; ".join(err)}) if err else self._json(200, {"ok": True})
        if parts[2] == "run":
            err = start_run(s, str(body.get("cmd", "")))
            return self._json(409, {"error": err}) if err else self._json(200, {"ok": True})
        if parts[2] == "load":
            text = chat.load_file(s, str(body.get("path", "")))
            return self._json(200, {"text": text}) if text is not None else self._json(404, {"error": "file not found"})
        if parts[2] == "chat":
            if not model.available():
                return self._json(503, {"error": "NETRA_API_KEY is not set"})
            hist = [m for m in body.get("messages", []) if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]
            if not hist or hist[-1]["role"] != "user":
                return self._json(400, {"error": "last message must be from the user"})
            try:
                a = model.chat(chat.context(s) + hist[-40:])
            except Exception as e:
                return self._json(502, {"error": f"{type(e).__name__}: {str(e)[:200]}"})
            if a is None:
                return self._json(503, {"error": "rate limited or network error"})
            chat.log_turn(s, hist[-1]["content"], a)
            return self._json(200, {"answer": a})
        self._json(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        pass


def run(host="0.0.0.0", port=8000):
    print(f"Web UI on port {port}. From your PC: ssh -L {port}:localhost:{port} <user>@<vm>, then open http://localhost:{port}/")
    ThreadingHTTPServer((host, port), H).serve_forever()
