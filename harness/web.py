"""Local web UI: evidence browser + DeepSeek chat per seed. Stdlib only.
Binds inside the container; the Makefile publishes it on the VM's 127.0.0.1 only (reach it through an SSH tunnel).
It never contacts a target: the model sees only local evidence files, same as `make ask`."""
import hashlib
from datetime import datetime, timedelta, timezone
import json
import mimetypes
import re
import subprocess
import threading
import time
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import autorun, chat, dossier, inputs, live, model, orchestrator, sheet, turns, vault, webpages
from . import claims as C
from .net import utcnow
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
        if not p.is_file() or p.name in ("dashboard.html", ".layout.pdf") or p.relative_to(base).parts[0] == "chats" \
                or ext not in TEXT_EXT + IMG_EXT + (".pdf",):
            continue
        rel = p.relative_to(base).as_posix()
        kind = "image" if ext in IMG_EXT else "pdf" if ext == ".pdf" else "json" if ext in (".json", ".jsonl") \
            else "html" if ext == ".html" else "text"
        out.append({"path": rel, "size": p.stat().st_size, "kind": kind, "chat": kind not in ("image", "pdf"),
                    "mtime": p.stat().st_mtime, "editable": editable(rel)})
    return out


def editable(rel: str) -> bool:
    """Only outputs the team writes are editable. Evidence (stage JSON, raw, screenshots, logs) never is."""
    return rel == "claims.json" or (rel.startswith("reports/") and rel.endswith(".txt") and rel.count("/") == 1)


def preview(seed: str, rel: str, raw: bool = False) -> dict | None:
    """Text for the preview pane: redacted like chat context, never rendered as HTML by the page.
    raw=True (editable outputs only) returns the exact text so saving an edit never writes masked values back."""
    p = chat.safe_path(seed, rel)
    if not p or p.suffix.lower() not in TEXT_EXT or (raw and not editable(rel)):
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    text = text if raw else redact(text)
    return {"text": text if raw else text[:PREVIEW_MAX], "truncated": not raw and len(text) > PREVIEW_MAX}


def save_output(seed: str, rel: str, text: str) -> str | None:
    """Manual edit of claims.json or a report draft. Returns an error or None. Every edit is logged."""
    if not editable(rel):
        return "only claims.json and report drafts can be edited; evidence stays as captured"
    p = vault.ddir(seed) / rel
    if rel == "claims.json":
        try:
            j = json.loads(text)
        except ValueError as e:
            return f"not valid JSON: {e}"
        need = {"submission_id", "team", "seed_domain", "category_claim", "found_at", "claims", "cluster_claim",
                "tools_used", "ai_used", "contact"}
        if missing := need - set(j):
            return "missing fields: " + ", ".join(sorted(missing))
        bad = [c.get("item_code") for c in j["claims"] if not isinstance(c, dict) or c.get("item_code") not in C.ITEMS]
        if bad:
            return "unknown item_code: " + ", ".join(map(str, bad))
        text = json.dumps(j, indent=2, ensure_ascii=False)
    before = p.read_bytes() if p.exists() else b""
    p.write_text(text, encoding="utf-8")
    with open(vault.ddir(seed) / "edits.log", "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": utcnow(), "file": rel, "sha256_before": hashlib.sha256(before).hexdigest(),
                            "sha256_after": hashlib.sha256(p.read_bytes()).hexdigest()}) + "\n")
    return None


def dossier_info(seed: str) -> dict:
    """Everything the dossier editor needs: every derivable claim (dropped ones too), default texts, edits."""
    inp = inputs.load(None, seed)
    A = C.gather(seed)
    inp = C.resolve(inp, A)
    allc = C.derive(A, {**inp, "skip_codes": []})
    edits = vault.load(seed, "edits", {}) or {}
    base = vault.OUT / seed
    when = lambda f: (base / f).stat().st_mtime if (base / f).exists() else None
    return {"claims": [{"item_code": c["item_code"], "basis": c["basis"], "points": C.ITEMS[c["item_code"]][0],
                        "cls": C.ITEMS[c["item_code"]][1]} for c in allc],
            "skip_codes": inp.get("skip_codes") or [], "edits": edits,
            "summary_default": A["classify"].get("summary_id") or dossier.auto_summary(seed, A),
            "built": {"pdf": when("dossier.pdf"), "claims": when("claims.json")}}


def save_edits(seed: str, body: dict) -> str | None:
    basis = {k: str(v).strip()[:600] for k, v in (body.get("basis") or {}).items() if k in C.ITEMS and str(v).strip()}
    skip = [c for c in body.get("skip_codes") or [] if c in C.ITEMS]
    edits = {"summary": str(body.get("summary") or "").strip()[:4000], "notes": str(body.get("notes") or "").strip()[:8000],
             "basis": basis, "updated": utcnow()}
    vault.save(seed, "edits", edits)
    cur = inputs.seed_input(seed)
    _, err = inputs.save_seed({**cur, "seed_domain": seed, "skip_codes": skip})
    return "; ".join(err) or None

RUNS: dict[str, dict] = {}  # seed -> {"proc", "cmd"}
CMDS = {"dry": ["all", "--dry-run"], "all": ["all"], "recon": ["recon"], "cluster": ["cluster", "--approve"],
        "dossier": ["dossier"], "claims": ["claims"], "report": ["report-draft"]}
APP_DIR = Path(__file__).resolve().parent.parent


def seeds() -> list[str]:
    return vault.domains()


def last_run(seed: str) -> dict:
    """Who started the seed's latest run (manual click/chat, or auto-run), when, and how it ended. Kept on disk so
    the Seeds page still shows it after a restart."""
    return vault.load(seed, "last_run", {}) or {}


def state(seed: str) -> dict:
    r = RUNS.get(seed)
    lr = last_run(seed)
    meta = {"trigger": lr.get("trigger"), "started": lr.get("started"), "finished": lr.get("finished")}
    if not r:  # not started by this server process: report the last recorded run, if any
        st = lr.get("result") or ("interrupted" if lr.get("started") else "idle")  # interrupted: server stopped mid-run
        return {"state": st, "cmd": lr.get("cmd"), **meta}
    code = r["proc"].poll()
    st = "running" if code is None else ("done" if code == 0 else "failed")
    if st != "running" and not lr.get("finished") and lr.get("started") == r["started"]:
        lr.update(finished=utcnow(), result=st)
        vault.save(seed, "last_run", lr)
        meta["finished"] = lr["finished"]
    return {"state": st, "cmd": r["cmd"], **meta}


def stop_run(seed: str):
    r = RUNS.get(seed)
    if r and r["proc"].poll() is None:
        r["proc"].kill()
        r["proc"].wait()


def command(body: dict) -> tuple[list[str] | None, str | None]:
    """Map a UI/chat request to harness argv. Only fixed commands, one seed stage, or a path on the seed."""
    key = str(body.get("cmd", ""))
    if key in CMDS:
        return CMDS[key], None
    if key == "stage":
        st = str(body.get("stage", "")).rstrip("_")
        if st not in chat.RUNNABLE:
            return None, f"unknown stage {st!r}"
        return ["recon", "--stage", st + ("_" if st in ("dns", "whois") else "")], None
    if key == "capture":
        try:
            return ["recon", "--capture", inputs.seed_path(str(body.get("path", "")))], None
        except ValueError as e:
            return None, str(e)
    return None, "unknown command"


def start_run(seed: str, body: dict, trigger: str = "manual") -> str | None:
    """trigger: "manual" (a click on the Run page or a chat action) or "auto" (the Seeds page auto-run)."""
    argv, err = command(body)
    if err:
        return err
    if state(seed)["state"] == "running":
        return "a run is already in progress for this seed"
    log = open(vault.ddir(seed) / "run.log", "w", encoding="utf-8")
    log.write(f"$ harness {' '.join(argv)} --domain {seed}   ({trigger} run)\n")
    log.flush()
    proc = subprocess.Popen([sys.executable, "-u", "-m", "harness", *argv, "--domain", seed],
                            stdout=log, stderr=subprocess.STDOUT, cwd=APP_DIR)
    started = utcnow()
    RUNS[seed] = {"proc": proc, "cmd": " ".join(argv), "started": started}
    vault.save(seed, "last_run", {"trigger": trigger, "cmd": " ".join(argv), "started": started,
                                  "finished": None, "result": None})
    return None


def submitted(seed: str) -> dict:
    """{"at", "by"} once the team marked this seed as submitted to the committee, else {}."""
    return vault.load(seed, "submitted", {}) or {}


def set_submitted(seed: str, on: bool) -> dict:
    """Flag/unflag a seed as submitted (local only). A submitted seed is skipped by Rebuild all and by auto-run, so the
    files that were sent stay as they were. The dashboard is rebuilt (artifacts only, no request) to show the flag."""
    if on:
        vault.save(seed, "submitted", {"at": utcnow(), "by": sheet.ME})
    else:
        (vault.OUT / seed / "submitted.json").unlink(missing_ok=True)
    note = sheet_submitted(seed, submitted(seed).get("at"))
    if (vault.OUT / seed / "dashboard.html").exists():
        try:
            from . import dashboard
            dashboard.build(seed, inputs.load(None, seed))
        except Exception:  # the flag is saved either way; the dashboard catches up on its next build
            pass
    return {**submitted(seed), "sheet": note}


def sheet_submitted(seed: str, at: str | None) -> str:
    """Queue "Submitted at (WIB)" (set, or cleared on unmark) for human approval. The sheet is never written here."""
    if not sheet.enabled():
        return "team sheet not connected"
    wib = datetime.fromisoformat(at).astimezone(timezone(timedelta(hours=7))).strftime("%Y-%m-%d %H:%M") if at else ""
    try:
        item = sheet.propose(seed, {"Submitted at (WIB)": wib}, f"{sheet.ME} (submitted flag)",
                             "Marked as submitted in the harness" if at else "Unmarked as submitted in the harness")
    except Exception as e:  # sheet down: the local flag still counts
        return f"team sheet not updated: {str(e)[:160]}"
    return "sheet change queued for approval on the Seeds page" if item else "sheet already up to date"


def seed_score(seed: str) -> dict:
    """Indicative estimate from the built claims.json (same rules as the dashboard: C.estimate). Never the final score."""
    try:
        cl = json.loads((vault.OUT / seed / "claims.json").read_text(encoding="utf-8")).get("claims") or []
    except (OSError, ValueError):
        return {"estimate": None, "codes": []}
    known = [c for c in cl if c.get("item_code") in C.ITEMS]  # a hand-edited unknown code scores nothing (and would crash estimate)
    return {"estimate": C.estimate(known)["capped"], "codes": [c.get("item_code") for c in cl]}


# Seeds page "Rebuild all": `harness dossier` (claims.json + dossier.pdf + dashboard from saved artifacts, no request to
# any site) for every seed that was built before, one at a time, so new claim rules reach every submission file.
REBUILD: dict = {"running": False, "total": 0, "done": [], "failed": [], "skipped": [], "current": None, "finished": None}


def rebuild_targets() -> list[str]:
    return [s for s in seeds() if (vault.OUT / s / "claims.json").exists() and not submitted(s)]


def rebuild_all() -> str | None:
    if REBUILD["running"]:
        return "a rebuild is already running"
    todo = rebuild_targets()
    if not todo:
        return "nothing built yet: no seed has a claims.json"
    REBUILD.update(running=True, total=len(todo), done=[], failed=[], skipped=[], current=None, finished=None)

    def loop():
        for s in todo:
            REBUILD["current"] = s
            if start_run(s, {"cmd": "dossier"}):  # busy with another run (e.g. auto-run): leave it alone
                REBUILD["skipped"].append(s)
                continue
            while state(s)["state"] == "running":
                time.sleep(1)
            REBUILD["done" if state(s)["state"] == "done" else "failed"].append(s)
        REBUILD.update(running=False, current=None, finished=utcnow())

    threading.Thread(target=loop, daemon=True).start()
    return None


SID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def sessions(seed: str) -> list[dict]:
    out = []
    for f in (vault.OUT / seed / "chats").glob("*.json"):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        out.append({"id": f.stem, "title": j.get("title") or "Untitled", "updated": j.get("updated", ""),
                    "turns": sum(1 for m in j.get("messages", []) if m.get("role") == "user" and not m.get("ui"))})
    return sorted(out, key=lambda x: x["updated"], reverse=True)


def session_op(seed: str, body: dict) -> tuple[int, dict]:
    sid = str(body.get("id", ""))
    if not SID.match(sid):
        return 400, {"error": "bad session id"}
    f = vault.ddir(seed) / "chats" / f"{sid}.json"
    if body.get("op") == "load":
        return (200, {**json.loads(f.read_text(encoding="utf-8")), "running": turns.running(seed, sid)})             if f.is_file() else (404, {"error": "no such session"})
    if turns.running(seed, sid):  # the server is writing this chat; the page must not overwrite it
        return 409, {"error": "this chat is still working; wait for it to finish"}
    if body.get("op") == "delete":
        f.unlink(missing_ok=True)
        return 200, {"ok": True}
    msgs = [m for m in body.get("messages", []) if isinstance(m, dict) and m.get("role") in ("user", "assistant")
            and isinstance(m.get("content"), str)]
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps({"id": sid, "title": str(body.get("title", ""))[:120], "updated": utcnow(), "model": model.AI_USED,
                             "messages": msgs}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 200, {"ok": True}


def harness_v(seed: str) -> int | None:
    """Harness version that analysed this seed's content: the stamp, or 2 for content.json written by the
    follow-the-gambling-links stage before the stamp existed (it alone has rule_category). None = not analysed."""
    c = vault.load(seed, "content", {}) or {}
    return (c.get("harness_version") or (2 if "rule_category" in c else 1)) if c else None


def status(seed: str) -> dict:
    base = vault.OUT / seed
    log = (base / "run.log").read_text(encoding="utf-8", errors="replace") if (base / "run.log").exists() else ""
    cl = vault.load(seed, "cluster", {})
    cands = [] if cl.get("approved") else [{"domain": d, "via": v} for d, v in (cl.get("candidates") or {}).items()]
    outs = [f for f in ("dashboard.html", "claims.json", "dossier.pdf", "requests.log") if (base / f).exists()]
    outs += [f"reports/{p.name}" for p in sorted((base / "reports").glob("*.txt"))] if (base / "reports").is_dir() else []
    return {**state(seed), "log": "\n".join(log.splitlines()[-400:]), "candidates": cands, "outputs": outs, **seed_score(seed),
            "submitted": submitted(seed), "v": harness_v(seed)}


def sheet_state(seed=None) -> dict:
    """Team sheet rows (all, or this seed's) plus the approval queue. A sheet error is reported, not raised."""
    out = {"enabled": sheet.enabled(), "me": sheet.ME, "status": sheet.STATUS, "pending": sheet.pending(seed)}
    if out["enabled"]:
        try:
            out["rows"] = sheet.rows() if seed is None else [r for r in [sheet.row(seed, fresh=True)] if r]
        except Exception as e:
            out["error"] = str(e)[:300]
    return out


def sheet_op(seed, body) -> tuple[int, dict]:
    op = body.get("op")
    try:
        if op in ("approve", "reject") and seed is None:
            return 200, sheet.decide(str(body.get("id", "")), op == "approve")
        if op == "suggest" and seed:
            item = sheet.propose(seed, sheet.suggest(seed), "harness (evidence)", "derived from this seed's artifacts")
            return 200, {"item": item, "note": None if item else "the sheet already matches the evidence"}
        if op == "claim" and seed:  # a human click: written at once (still conflict-checked)
            ch, exists = sheet.changes(seed, {"Checked by": sheet.ME})
            return 200, sheet.write(seed, ch, not exists) if ch else {"ok": True}
    except (ValueError, RuntimeError) as e:
        return 409, {"error": str(e)[:400]}
    return 400, {"error": "bad sheet request"}


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "SAMEORIGIN")  # the PDF preview is a same-origin iframe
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

    def _api_seed(self, parts):
        """/api/<seed>/<op>; the Seeds-page orchestrator chat may use only the chat endpoints (sessions, turn)."""
        if len(parts) == 3 and parts[1] == orchestrator.ORCH:
            return orchestrator.ORCH if parts[2] in ("sessions", "turn") else None
        return self._seed(parts[1]) if len(parts) > 1 else None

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
            if parts[1:] == ["sheet"]:
                return self._json(200, sheet_state())
            if parts[1:] == ["autorun"]:
                return self._json(200, {**autorun.load(), "sheet": sheet.enabled()})
            if parts[1:] == ["rebuild"]:
                return self._json(200, {**REBUILD, "built": len(rebuild_targets())})
            if parts[1:] == ["seeds"]:
                return self._json(200, {"seeds": [{"seed": x, **state(x), "dashboard": (vault.OUT / x / "dashboard.html").exists(),
                                                   **seed_score(x), "submitted": submitted(x), "v": harness_v(x)}
                                                  for x in seeds()]})
            if len(parts) == 3 and (s := self._api_seed(parts)):
                if parts[2] == "sessions":
                    return self._json(200, {"sessions": sessions(s)})
                if parts[2] == "files":
                    return self._json(200, {"files": file_list(s)})
                if parts[2] == "file":
                    qs = parse_qs(urlparse(self.path).query)
                    pv = preview(s, qs.get("path", [""])[0], raw=qs.get("raw") == ["1"])
                    return self._json(200, pv) if pv else self._json(404, {"error": "file not found"})
                if parts[2] == "turn":
                    qs = parse_qs(urlparse(self.path).query)
                    return self._follow_turn(s, qs.get("sid", [""])[0], int((qs.get("from") or ["0"])[0] or 0))
                if parts[2] == "dossier":
                    try:
                        return self._json(200, dossier_info(s))
                    except ValueError as e:
                        return self._json(400, {"error": str(e)})
                if parts[2] == "input":
                    return self._json(200, inputs.seed_input(s))
                if parts[2] == "status":
                    return self._json(200, status(s))
                if parts[2] == "score":  # what to fill / run to raise the estimate (indicative, never the final score)
                    try:
                        return self._json(200, C.guide(s, inputs.load(None, s)))
                    except ValueError as e:  # invalid saved input: say which field
                        return self._json(400, {"error": str(e)})
                if parts[2] == "sheet":
                    return self._json(200, sheet_state(s))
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
        if parts == ["api", "sheet"]:
            return self._json(*sheet_op(None, body))
        if parts == ["api", "autorun"]:
            if body.get("enabled") and not sheet.enabled():
                return self._json(409, {"error": "connect the team sheet first (SHEET_URL, SHEET_TOKEN in secrets.env)"})
            return self._json(200, autorun.set_enabled(bool(body.get("enabled"))))
        if parts == ["api", "rebuild"]:
            err = rebuild_all()
            return self._json(409, {"error": err}) if err else self._json(200, REBUILD)
        if parts == ["api", "new"]:
            try:
                seed = normalize_domain(str(body.get("seed_domain", "")))
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            if seed not in seeds():
                inputs.save_seed({"seed_domain": seed})
            return self._json(200, {"seed": seed})
        if len(parts) != 3 or parts[0] != "api" or not (s := self._api_seed(parts)):
            return self._json(404, {"error": "not found"})
        if parts[2] == "input":
            clean, err = inputs.save_seed({**body, "seed_domain": s})
            return self._json(400, {"error": "; ".join(err)}) if err else self._json(200, {"ok": True})
        if parts[2] == "sheet":
            return self._json(*sheet_op(s, body))
        if parts[2] == "submitted":
            return self._json(200, {"submitted": set_submitted(s, bool(body.get("submitted")))})
        if parts[2] == "run":
            err = start_run(s, body)
            return self._json(409, {"error": err}) if err else self._json(200, {"ok": True})
        if parts[2] == "sessions":
            return self._json(*session_op(s, body))
        if parts[2] == "turn":
            sid, auto = str(body.get("sid", "")), bool(body.get("auto"))
            if not turns.SID.match(sid):
                return self._json(400, {"error": "bad session id"})
            op = body.get("op")
            if op != "stop" and not model.available():
                return self._json(503, {"error": "NETRA_API_KEY is not set"})
            if op == "ask" and isinstance(body.get("text"), str) and body["text"].strip():
                err = turns.ask(s, sid, body["text"].strip()[:20000], auto)
            elif op == "stop":
                err = turns.stop(s, sid)
            elif op in ("run", "skip") and isinstance(body.get("idx"), int) and isinstance(body.get("k"), int):
                err = turns.decide(s, sid, body["idx"], body["k"], op, auto)
            else:
                return self._json(400, {"error": "bad turn request"})
            return self._json(409, {"error": err}) if err else self._json(200, {"ok": True})
        if parts[2] == "save-file":
            err = save_output(s, str(body.get("path", "")), str(body.get("text", "")))
            return self._json(400, {"error": err}) if err else self._json(200, {"ok": True})
        if parts[2] == "edits":
            err = save_edits(s, body)
            return self._json(400, {"error": err}) if err else self._json(200, {"ok": True})
        if parts[2] == "browse":
            r = live.step(s, str(body.get("op", "")), body.get("arg"))
            return self._json(400 if r.get("error") else 200, {**r, "model_text": live.for_model(r)})
        if parts[2] == "load":
            text = chat.load_file(s, str(body.get("path", "")))
            return self._json(200, {"text": text}) if text is not None else self._json(404, {"error": "file not found"})
        self._json(404, {"error": "not found"})

    def _follow_turn(self, seed, sid, start):
        """NDJSON: replay the chat's current turn from event `start`, then follow it live until it ends."""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        t = turns.TURNS.get((seed, sid))
        try:
            for ev in (t.follow(max(0, start)) if t else [{"t": "end"}]):
                self.wfile.write((json.dumps(ev, ensure_ascii=False, default=str) + chr(10)).encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # the watcher left; the turn keeps running

    def log_message(self, fmt, *args):
        pass


def run(host="0.0.0.0", port=8000):
    print(f"Web UI on port {port}. From your PC: ssh -L {port}:localhost:{port} <user>@<vm>, then open http://localhost:{port}/")
    autorun.start(start_run, state, stop_run)  # idles until switched on from the Seeds page
    ThreadingHTTPServer((host, port), H).serve_forever()
