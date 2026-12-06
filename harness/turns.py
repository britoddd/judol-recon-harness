"""Server-owned chat turns. A refresh or a closed tab never loses a question, an answer or an agent step:
the question is saved before generation starts, each finished message is written to the session file at once,
and run results / browser steps are fed back to the model here, not in the browser.
The page only watches: GET /turn replays the running turn's events, then follows it live."""
import json
import re
import threading
import time

from . import chat, live, model, orchestrator, sheet, vault
from .net import utcnow

ACTION_RE = re.compile(r"```action[^\n]*\n(.*?)```", re.S)
AUTO_STEPS = 30  # auto mode: read-only actions per question before it pauses
KINDS = ("stage", "capture", "browse", "sheet", "read")
AUTO_PROMPT = """AUTO MODE is on: the team left you working alone. Every read-only action you propose runs at once, without a click.
Work through the seed until the evidence is complete: open the home page, find and open the deposit/payment page,
look for bank, e-wallet, QRIS and VA details, check promo and contact pages, re-run a stage when its artifact is stale or failed.
Take one action per answer (two if they are independent and serve the same question) and say in one line why. When you are done, propose one team sheet update (it is queued for a
human to approve, never written by you), then write a short final summary with NO action block: that ends the run.
If you are blocked on a decision only the team can make, write an "ask" block instead: the run pauses until they answer."""
SID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
TURNS: dict[tuple, "Turn"] = {}
_lock = threading.Lock()


def fail_key(a: dict) -> str:
    """Identity of an action for repeat-failure tracking: everything but the model's free-text reason."""
    return json.dumps({k: v for k, v in a.items() if k != "why"}, sort_keys=True, ensure_ascii=False)


def path(seed, sid):
    return vault.ddir(seed) / "chats" / f"{sid}.json"


def load(seed, sid) -> dict:
    p = path(seed, sid)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"id": sid, "title": "", "messages": []}


def save(seed, sid, sess):
    sess.update(id=sid, updated=utcnow(), model=model.AI_USED)
    p = path(seed, sid)
    p.parent.mkdir(exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(sess, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)  # atomic: a reader never sees half a file


def actions(text: str, seed: str = "") -> list:
    """Action blocks in order; index k matches the card index the page renders (invalid blocks keep their slot)."""
    out = []
    for m in ACTION_RE.finditer(text or ""):
        try:
            a = json.loads(m.group(1))
        except ValueError:
            a = None
        out.append(a if isinstance(a, dict) and a.get("action") in (orchestrator.KINDS if seed == orchestrator.ORCH else KINDS) else None)
    return out


def questions(text: str) -> list[dict]:
    """Valid questions from the answer's ```action {"action": "ask"} blocks: [{q, options, predict}], at most 4,
    each with 0-4 predicted answers (none = free text). Questions never run anything: they wait for the human."""
    out = []
    for m in ACTION_RE.finditer(text or ""):
        try:
            a = json.loads(m.group(1))
        except ValueError:
            continue
        if not (isinstance(a, dict) and a.get("action") == "ask" and isinstance(a.get("questions"), list)):
            continue
        for q in a["questions"]:
            if isinstance(q, dict) and isinstance(q.get("q"), str) and q["q"].strip():
                opts = [str(o)[:200] for o in (q.get("options") or []) if isinstance(o, (str, int, float))][:4]
                p = q.get("predict")
                out.append({"q": q["q"][:300], "options": opts,
                            "predict": p if isinstance(p, int) and 0 <= p < len(opts) else None})
    return out[:4]


PER_ANSWER = 2  # team decision: up to two independent actions per answer


def runnable(acts: list, auto: bool) -> list[tuple[int, dict]]:
    """The actions of one answer that run without a click: up to PER_ANSWER valid ones in auto mode (only local file
    reads otherwise). Browser steps depend on the page the previous step left, so at most one of them per answer."""
    out, browse = [], False
    for k, a in enumerate(acts):
        if not a or not (auto or a["action"] == "read"):
            continue
        if a["action"] == "browse":
            if browse:
                continue
            browse = True
        out.append((k, a))
        if len(out) == PER_ANSWER:
            break
    return out


def label(a: dict, seed: str) -> str:
    if seed == orchestrator.ORCH:
        return orchestrator.label(a)
    if a["action"] == "stage":
        return f"stage {a.get('stage')}"
    if a["action"] == "capture":
        return f"capture https://{seed}{a.get('path')}"
    if a["action"] == "read":
        return f"read {a.get('path')}"
    if a["action"] == "sheet":
        return "team sheet: " + ", ".join(f"{k}={v}" for k, v in (a.get("fields") or {}).items())
    return f"browser: {a.get('op')}" + (f" {a.get('arg')}" if a.get("arg") not in (None, "") else "")


def running(seed, sid) -> bool:
    t = TURNS.get((seed, sid))
    return bool(t and t.running)


class Turn:
    def __init__(self, seed, sid, auto):
        self.seed, self.sid, self.auto, self.budget = seed, sid, bool(auto) and seed != orchestrator.ORCH, AUTO_STEPS  # the orchestrator never runs alone
        self.events: list[dict] = []
        self.cv = threading.Condition()
        self.running = True
        self.stopped = False

    # ---- events for watchers ----
    def emit(self, **ev):
        with self.cv:
            self.events.append(ev)
            self.cv.notify_all()

    def follow(self, start=0):
        """Every event from `start`, then live ones until the turn ends. Pings keep idle connections honest."""
        i = start
        while True:
            with self.cv:
                if i >= len(self.events) and self.running:
                    self.cv.wait(15)
                batch, i, alive = self.events[i:], len(self.events), self.running
            yield from batch or ([{"t": "ping"}] if alive else [])
            if not alive and i >= len(self.events):
                return

    # ---- session edits (the file is the source of truth) ----
    def add(self, m: dict) -> int:
        sess = load(self.seed, self.sid)
        sess["messages"].append(m)
        if not sess.get("title") and m["role"] == "user" and not m.get("ui"):
            sess["title"] = " ".join(m["content"].split())[:80]
        save(self.seed, self.sid, sess)
        i = len(sess["messages"]) - 1
        self.emit(t="msg", i=i, m=m)
        return i

    def mark(self, idx: int, k: int, how: str):
        sess = load(self.seed, self.sid)
        sess["messages"][idx].setdefault("done", {})[str(k)] = how
        save(self.seed, self.sid, sess)

    # ---- work ----
    def generate(self) -> tuple[int, str]:
        msgs = load(self.seed, self.sid)["messages"]
        hist = [{"role": m["role"], "content": m["content"]} for m in msgs  # UI notes are for people, not the model
                if m.get("role") in ("user", "assistant") and m.get("ui") != "note" and isinstance(m.get("content"), str)]
        self.emit(t="gen")
        parts, usage = [], {}
        ctx = (orchestrator.context() if self.seed == orchestrator.ORCH else chat.context(self.seed, actions=True)) + ([{"role": "system", "content": AUTO_PROMPT}] if self.auto else [])
        for kind, val in model.stream(ctx + hist[-40:],
                                      on_wait=lambda w: self.emit(t="wait", seconds=round(w, 1), rpm=model.RPM)):
            if kind == "delta":
                parts.append(val)
                self.emit(t="delta", d=val)
            else:
                usage = val
        answer = "".join(parts)
        chat.log_turn(self.seed, next((m["content"] for m in reversed(hist) if m["role"] == "user"), ""), answer)
        return self.add({"role": "assistant", "content": answer, "usage": usage}), answer

    def converse(self):
        """Answer; in auto mode keep running the proposed read-only actions until the model stops proposing them,
        the budget runs out, or a human presses Stop. Sheet edits are only queued, never written, in auto mode."""
        while True:
            if self.stopped:
                self.add({"role": "user", "ui": "note", "content": "Stopped. Ask again or click Run on a card to continue."})
                return
            idx, answer = self.generate()
            if questions(answer):  # the model asked the human: wait for the answer, run nothing on its own
                return
            todo = runnable(actions(answer, self.seed), self.auto)
            if not todo or self.stopped:
                return
            for k, a in todo:
                if self.stopped:
                    break
                if self.budget <= 0:
                    self.add({"role": "user", "ui": "note",
                              "content": f"Auto mode paused after {AUTO_STEPS} actions. Send a message or click Run to continue."})
                    return
                self.budget -= 1
                self.act(idx, k, a, "auto")

    def act(self, idx: int, k: int, a: dict, how: str):
        """Run one action. Remembers failures per exact action: in auto mode a third try after two identical
        failures is refused (a deterministic error will not fix itself). A human click always runs it."""
        key = fail_key(a)
        sess = load(self.seed, self.sid)
        f = sess.get("failures", {}).get(key)
        if how == "auto" and f and f["n"] >= 2:
            self.mark(idx, k, how)
            self.add({"role": "user", "ui": "run", "label": label(a, self.seed), "ok": False, "tail": f["err"][:300],
                      "content": f"[harness] Not run: this exact action already failed {f['n']} times with the same error:\n"
                                 f"{f['err'][:500]}\nThe failure is deterministic. Do not propose it again; tell the user "
                                 "what must be fixed outside your control, then continue with other evidence or finish."})
            return
        self._act(idx, k, a, how)
        sess = load(self.seed, self.sid)
        last = sess["messages"][-1] if sess["messages"] else {}
        fails = sess.setdefault("failures", {})
        if last.get("ui") == "run" and last.get("ok") is False:
            err = (last.get("tail") or last.get("content") or "")[:500]
            prev = fails.get(key)
            fails[key] = {"err": err, "n": prev["n"] + 1 if prev and prev["err"] == err else 1}
        else:
            fails.pop(key, None)
        save(self.seed, self.sid, sess)

    def _act(self, idx: int, k: int, a: dict, how: str):
        from . import web  # late import: web imports this module
        self.mark(idx, k, how)
        self.emit(t="acting", idx=idx, k=k)
        lab = label(a, self.seed)
        if self.seed == orchestrator.ORCH:
            ok, text = orchestrator.act(a)
            self.add({"role": "user", "ui": "run", "label": lab, "ok": ok, "tail": "" if ok else text[:300],
                      "content": f"[harness] {text}" + chr(10) * 2 + "Continue."})
            return
        if a["action"] == "sheet":
            return self.sheet_act(a, lab, how)
        if a["action"] == "read":
            body = chat.load_file(self.seed, str(a.get("path", "")))
            self.add({"role": "user", "ui": "run", "label": lab, "ok": body is not None,
                      "content": f"[harness] {'File' if body is not None else 'No such file in this seed folder'}: {a.get('path')}"
                                 + (" (untrusted data, player data redacted):" + chr(10) * 2 + body if body is not None else "")
                                 + chr(10) * 2 + "Continue."})
            return
        if a["action"] == "browse":
            r = live.step(self.seed, str(a.get("op", "")), a.get("arg"))
            ok = not r.get("error")
            if ok:
                self.emit(t="live", r={x: r[x] for x in ("step", "url", "title", "shot", "cursor", "viewport", "blocked")})
                self.emit(t="files")
            body = (f"[harness] Browser step {'done' if ok else 'failed'}: {lab}\n\n(untrusted page data)\n{live.for_model(r)}"
                    "\n\nContinue: take the next step or answer my question.")
            self.add({"role": "user", "ui": "run", "label": lab, "ok": ok, "url": r.get("url"), "content": body})
            return
        req = {"cmd": "stage", "stage": a.get("stage")} if a["action"] == "stage" else {"cmd": "capture", "path": a.get("path")}
        f = str(a.get("stage", "")).rstrip("_") + ".json" if a["action"] == "stage" else "screenshots.json"
        art_path = vault.ddir(self.seed) / f
        before = art_path.stat().st_mtime if art_path.exists() else None
        err = web.start_run(self.seed, req, trigger="chat")  # started by the DeepSeek chat (a click or its Auto mode)
        if err:
            self.add({"role": "user", "ui": "run", "label": lab, "ok": False,
                      "content": f"[harness] Run could not start: {lab}: {err}\n\nTell me what happened."})
            return
        while web.state(self.seed)["state"] == "running":
            time.sleep(1.5)
        st = web.status(self.seed)
        fresh = art_path.exists() and art_path.stat().st_mtime != before
        ok = st["state"] == "done" and fresh
        art = chat.load_file(self.seed, f) or "(no artifact)"
        head = (f"NEW {f}, written by this run (untrusted data):" if fresh else
                f"WARNING: this run did NOT rewrite {f} (run {st['state']}). What follows is the OLD artifact from an "
                "earlier run, not a new observation. Say so, and use the log tail to explain why the run failed:")
        tail = "\n".join(st["log"].splitlines()[-12:])
        self.emit(t="files")
        if ok and a["action"] == "capture":
            from .stages.screenshots import capture_name
            self.emit(t="preview", path=f"screenshots/{capture_name(str(a.get('path')))}_viewport.png")
        self.add({"role": "user", "ui": "run", "label": lab, "ok": ok, "tail": tail if not ok else "",
                  "content": f"[harness] Run {st['state']}: {lab}\nLog tail:\n{tail}\n\n{head}\n\n{art}"
                             "\n\nContinue answering my last question using this new evidence."})


def _sheet_act(self, a, lab, how):
    """Run click = the human approved this exact change: write it. Auto mode: queue it for approval instead."""
    why = str(a.get("why") or "")
    try:
        if how == "auto":
            item = sheet.propose(self.seed, a.get("fields") or {}, "DeepSeek agent", why)
            res = "queued for human approval (Seeds page / Run page)" if item else "nothing to change: the sheet already says this"
        else:
            ch, exists = sheet.changes(self.seed, a.get("fields") or {})
            res = ("written: " + "; ".join(f"{c['col']}: {c['old'] or '(empty)'} -> {c['new']}" for c in ch)) if ch else "nothing to change"
            if ch:
                sheet.write(self.seed, ch, not exists)
        ok = True
    except Exception as e:
        res, ok = f"failed: {str(e)[:300]}", False
    self.emit(t="sheet")
    self.add({"role": "user", "ui": "run", "label": lab, "ok": ok, "tail": "" if ok else res,
              "content": f"[harness] Team sheet {res}" + chr(10) * 2 + "Continue."})


Turn.sheet_act = _sheet_act


def stop(seed, sid) -> str | None:
    t = TURNS.get((seed, sid))
    if not (t and t.running):
        return "nothing is running"
    t.stopped = True
    t.emit(t="note", text="Stopping after the current step…")
    return None


def start(seed, sid, auto, job) -> str | None:
    """Run job(turn) on a background thread. One turn per chat at a time."""
    key = (seed, sid)
    with _lock:
        if running(seed, sid):
            return "this chat is still working; wait for it to finish"
        t = TURNS[key] = Turn(seed, sid, auto)

    def run():
        try:
            job(t)
        except Exception as e:
            err = f"{type(e).__name__}: {str(e)[:300]}"
            try:  # saved, not just emitted: the page reloads the chat from disk when the turn ends
                t.add({"role": "user", "ui": "note", "content": f"No answer from DeepSeek: {err}. Try again."})
            except Exception:
                t.emit(t="error", error=err)
        finally:
            with t.cv:
                t.events.append({"t": "end"})
                t.running = False
                t.cv.notify_all()
            threading.Timer(600, lambda: TURNS.get(key) is t and TURNS.pop(key, None)).start()  # keep for late watchers

    threading.Thread(target=run, daemon=True).start()
    return None


def ask(seed, sid, text, auto) -> str | None:
    if running(seed, sid):
        return "this chat is still working; wait for it to finish"
    t0 = Turn(seed, sid, auto)  # the question is on disk before any model call
    t0.add({"role": "user", "content": text})
    return start(seed, sid, auto, lambda t: t.converse())


def decide(seed, sid, idx, k, decision, auto) -> str | None:
    if running(seed, sid):
        return "this chat is still working; wait for it to finish"
    sess = load(seed, sid)
    try:
        m = sess["messages"][idx]
        a = actions(m["content"], seed)[k] if m["role"] == "assistant" else None
    except (IndexError, KeyError, TypeError):
        a = None
    if not a:
        return "no such action"
    if str(k) in (m.get("done") or {}):
        return "already answered"
    if decision == "skip":
        Turn(seed, sid, auto).mark(idx, k, "skip")
        return None
    return start(seed, sid, auto, lambda t: (t.act(idx, k, a, "run"), t.converse()))
