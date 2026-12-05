"""Auto-run: work through every domain on the team sheet with the full read-only pipeline (`harness all`), one at a
time, until all are done. Toggled from the Seeds page; the setting survives a restart of `make serve`.

Same rules as a manual run: GET/HEAD only, cluster candidates are NOT fetched (no --approve), abuse reports are drafts.
Team sheet (team decision, the one exception to the approval gate): before a domain, auto-run claims its row by
putting "<TEAM_MEMBER> (auto)" in Checked by (rows a teammate already claimed are skipped, so two agents never do the
same domain); afterwards it writes the evidence-backed fields directly and adds a "⚑ AUTO: perlu dicek ulang" note so
a human re-verifies. A conflicting teammate edit is never overwritten: that change goes to the approval queue. A domain counts as done when it has claims.json and DeepSeek's classify
stage did not fail; a failed domain is retried up to MAX_TRIES times, then left for a human.
"""
import json
import threading
import time

from . import sheet, vault
from .net import utcnow
from .parsers import normalize_domain

TIMEOUT = 30 * 60      # one domain's pipeline; a hung run is killed after this
MAX_TRIES = 3          # per domain, per time the toggle is switched on
RECHECK = 10 * 60      # when everything is done, look for new sheet rows this often
STATE = vault.OUT / "_autorun" / "state.json"
_lock = threading.Lock()
_wake = threading.Event()
_thread = None


def load() -> dict:
    try:
        s = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        s = {}
    return {"enabled": False, "current": None, "tries": {}, "given_up": {}, "skipped": {}, "synced": [], "total": 0, "remaining": 0,
            "message": "", "updated": None, **s}


def _save(s: dict):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    s["updated"] = utcnow()
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=1), encoding="utf-8")
    tmp.replace(STATE)


def update(**kw) -> dict:
    with _lock:
        s = load()
        s.update(kw)
        _save(s)
        return s


def set_enabled(on: bool) -> dict:
    """Switching on starts fresh retry counts, so domains that failed before get another chance."""
    s = update(enabled=bool(on), **({"tries": {}, "given_up": {}, "skipped": {}, "message": "Starting…"} if on else
                                    {"message": "Stopping after the current domain." if load()["current"] else "Off."}))
    _wake.set()
    return s


def is_done(seed: str) -> bool:
    if (vault.OUT / seed / "submitted.json").exists():  # flagged as submitted: never re-run, the sent files stay as they are
        return True
    if not (vault.OUT / seed / "claims.json").exists():
        return False
    return "error" not in (vault.load(seed, "classify", {}) or {})


AUTO_TAG = f"{sheet.ME} (auto)"         # "Checked by" while auto-run owns a row: teammates' runs skip it
FLAG = "⚑ AUTO: perlu dicek ulang"      # Notes marker: written by auto-run, a human still has to re-verify


def ours(row: dict) -> bool:
    """A row auto-run may take: nobody on it yet, or already ours (by hand or by a previous auto-run)."""
    return str(row.get("Checked by", "")).strip() in ("", sheet.ME, AUTO_TAG)


def domains(rows: list[dict]) -> list[str]:
    """Every valid domain on the sheet that no teammate has claimed, normalised and de-duplicated, in sheet order."""
    out, seen = [], set()
    for r in rows:
        try:
            d = normalize_domain(str(r.get("Domain", "")))
        except ValueError:
            continue
        if d not in seen and ours(r):
            seen.add(d)
            out.append(d)
    return out


def flag_note(old: str, text: str) -> str:
    """Notes with the auto-run flag: earlier auto-run segments are replaced, human text is kept."""
    keep = [s for s in str(old or "").split(" | ") if s.strip() and not s.strip().startswith("⚑ AUTO")]
    return " | ".join(keep + [f"{FLAG} ({utcnow()[:10]}): {text}"])


def claim(d: str) -> str | None:
    """Put AUTO_TAG in "Checked by" before working on d, so teammates' agents leave it alone. The sheet refuses the
    write if a teammate claimed the row a moment ago (expected old value ""). Returns None when d is ours."""
    cur = sheet.row(d, fresh=True)
    if cur is None:
        return "no longer in the team sheet"
    cb = str(cur.get("Checked by", "")).strip()
    if cb in (sheet.ME, AUTO_TAG):
        return None
    if cb:
        return f"claimed by {cb}"
    try:
        sheet.write(d, [{"col": "Checked by", "old": "", "new": AUTO_TAG}], False)
    except RuntimeError as e:
        return f"could not claim the row: {str(e)[:150]}"
    return None


def record(d: str, ok: bool, why: str = "") -> str:
    """Write the evidence-backed fields straight to the sheet, flagged for a human to re-verify. If a teammate changed
    the row meanwhile, the sheet refuses (conflict) and the change goes to the approval queue instead."""
    from . import claims as C
    cur = sheet.row(d, fresh=True) or {}
    if ok:
        f = sheet.suggest(d)
        A = C.gather(d)
        cl = C.derive(A, C.resolve({"seed_domain": d}, A))
        text = f"{len(cl)} klaim, est {C.estimate(cl)['capped']}/20; dossier + chat ringkasan di harness"
    else:
        f, text = {}, f"auto-run gagal ({why or 'tidak lengkap'}); perlu dikerjakan manusia"
    f.pop("Checked by", None)  # the claim already says who; a human's own name is never replaced
    f["Notes"] = flag_note(cur.get("Notes", ""), text)
    ch, exists = sheet.changes(d, f)
    if not ch:
        return "sheet already up to date"
    try:
        sheet.write(d, ch, not exists)
        return "written to sheet (flagged for re-check)"
    except RuntimeError as e:
        sheet.propose(d, f, "auto-run", f"automatic write refused ({str(e)[:120]}); please review")
        return "conflict: queued for approval"


def queue(all_domains: list[str], done, given_up: dict) -> list[str]:
    return [d for d in all_domains if d not in given_up and not done(d)]


SUMMARY_TIMEOUT = 15 * 60
SUMMARY_PROMPT = """[Auto-run] Pipeline lengkap baru saja dijalankan otomatis untuk seed ini. Tulis ringkasan kerja:
1. Apa yang sudah dikerjakan: stage mana yang berhasil, gagal atau dilewati (sebut file bukti dan alasannya).
2. Alat yang dipakai: daftar tools_used dan ai_used dari claims.json, plus alat per stage bila terlihat di bukti.
3. Temuan utama dan item klaim yang didapat, masing-masing dengan file buktinya.
4. Yang belum lengkap, dan alat atau langkah lebih dalam yang dibutuhkan untuk melengkapinya. Bila ada langkah read-only
   yang bisa dijalankan harness (stage ulang, capture halaman, browser read-only, baca file), ajukan sebagai action block
   supaya tim bisa menjalankannya dengan satu klik. Sebut juga langkah yang hanya bisa dilakukan manusia.
Jangan menebak: tulis "tidak terlihat di bukti" bila memang tidak ada."""


def summarize(seed: str) -> str:
    """Open a DeepSeek chat on the seed that summarises the run, the tools used and the deeper steps still needed.
    Not in auto mode: proposed actions wait as cards for a human click, so the queue keeps moving."""
    from . import model, turns  # late import: turns imports web, which imports this module
    if not model.available():
        return "skipped (no NETRA_API_KEY)"
    sid = "autorun-" + utcnow()[:19].replace(":", "").replace("T", "-")
    turns.save(seed, sid, {"id": sid, "title": f"Auto-run summary {utcnow()[:16].replace('T', ' ')} UTC", "messages": []})
    if err := turns.ask(seed, sid, SUMMARY_PROMPT, auto=False):
        return f"not started: {err}"
    t0 = time.time()
    while turns.running(seed, sid):
        if time.time() - t0 > SUMMARY_TIMEOUT:
            turns.stop(seed, sid)
            return f"chat {sid} stopped after {SUMMARY_TIMEOUT // 60} min"
        time.sleep(3)
    return f"chat {sid}"


def _sleep(seconds: float):
    _wake.wait(seconds)
    _wake.clear()


def _run_one(d: str, start_run, state, stop_run) -> str:
    """Start `harness all` for d as an auto run and wait for it. Returns done / failed / timeout / an error."""
    err = start_run(d, {"cmd": "all"}, trigger="auto")
    if err:
        return err
    t0 = time.time()
    while state(d)["state"] == "running":
        if time.time() - t0 > TIMEOUT:
            stop_run(d)
            return "timeout"
        time.sleep(3)
    return state(d)["state"]


def loop(start_run, state, stop_run):
    while True:
        s = load()
        if not s["enabled"]:
            if s["current"]:
                update(current=None)
            _sleep(30)
            continue
        try:
            all_d = domains(sheet.rows(fresh=True))
        except Exception as e:  # sheet down or not configured: say so and try again later
            update(message=f"Team sheet unreadable: {str(e)[:200]}. Retrying in a minute.")
            _sleep(60)
            continue
        if backfill(all_d, s):
            continue
        todo = queue(all_d, is_done, {**s["given_up"], **s["skipped"]})
        if not todo:
            update(total=len(all_d), remaining=0, current=None,
                   message=f"All {len(all_d)} sheet domains are done"
                           + (f" ({len(s['given_up'])} gave up after {MAX_TRIES} tries)" if s["given_up"] else "")
                           + ". Checking the sheet for new rows every 10 minutes.")
            _sleep(RECHECK)
            continue
        d = todo[0]
        if state(d)["state"] == "running":  # someone started it by hand: let that finish
            update(message=f"{d} is running manually; waiting for it.")
            _sleep(15)
            continue
        if why := claim(d):  # a teammate got there first (or the sheet refused): leave the row to them
            with _lock:
                s = load()
                s["skipped"][d] = why
                _save(s)
            continue
        update(total=len(all_d), remaining=len(todo), current=d, current_started=utcnow(),
               message=f"Running {d} ({len(all_d) - len(todo) + 1} of {len(all_d)}).")
        result = _run_one(d, start_run, state, stop_run)
        with _lock:
            s = load()
            finished = is_done(d)
            if not finished:
                n = s["tries"].get(d, 0) + 1
                s["tries"][d] = n
                if n >= MAX_TRIES:
                    s["given_up"][d] = result if result != "done" else "DeepSeek classify kept failing"
                    finished = True
            s["last"] = {"domain": d, "result": result if result != "done" or is_done(d) else "incomplete",
                         "at": utcnow()}
            _save(s)
        if finished:  # once per domain, after its last attempt: sheet row, then a DeepSeek summary chat
            try:
                sheet_note = record(d, is_done(d), result)
            except Exception as e:  # a sheet problem must not stop the queue
                sheet_note = f"sheet write failed: {type(e).__name__}: {str(e)[:150]}"
            update(message=f"DeepSeek is writing the summary chat for {d}.")
            try:
                note = summarize(d)
            except Exception as e:  # a summary problem must not stop the queue
                note = f"failed: {type(e).__name__}: {str(e)[:150]}"
            with _lock:
                s = load()
                s.setdefault("last", {}).update(summary=note, sheet=sheet_note)
                s["synced"] = sorted(set(s["synced"]) | {d})
                _save(s)
        update(current=None)


def auto_made(d: str) -> bool:
    """Evidence produced by an automated run (this auto-run, or the earlier overnight batch), not by a person."""
    return (vault.load(d, "last_run", {}) or {}).get("trigger") == "auto" or (vault.OUT / d / "overnight-run.log").exists()


def backfill(all_d: list[str], s: dict) -> bool:
    """Domains finished by an automated run before sheet writing existed: claim + write their row once.
    Returns True when it handled one (the loop then starts over)."""
    d = next((x for x in all_d if x not in s["synced"] and is_done(x) and auto_made(x)), None)
    if d is None:
        return False
    update(message=f"Writing earlier result of {d} to the team sheet.")
    try:
        note = f"skipped: {why}" if (why := claim(d)) else record(d, True)
    except Exception as e:
        note = f"sheet write failed: {type(e).__name__}: {str(e)[:150]}"
    with _lock:
        s = load()
        s["synced"] = sorted(set(s["synced"]) | {d})
        s["last"] = {"domain": d, "result": "done (earlier run)", "at": utcnow(), "sheet": note}
        _save(s)
    return True


def start(start_run, state, stop_run):
    """Start the worker thread once per server process. It idles while the toggle is off."""
    global _thread
    if _thread is None:
        update(current=None)  # a run that was going when the server stopped is not running any more
        _thread = threading.Thread(target=loop, args=(start_run, state, stop_run), daemon=True)
        _thread.start()
