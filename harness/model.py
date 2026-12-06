"""DeepSeek via Netra (OpenAI-compatible). Assistive only; every output is verified against raw HTTP data."""
import contextlib
import json
import os
import re
import threading
import time
from pathlib import Path

# Default: DeepSeek via Netra (handbook §4.1). AI_BASE_URL + AI_MODEL switch to any OpenAI-compatible endpoint,
# e.g. local Ollama: AI_BASE_URL=http://host.docker.internal:11434/v1  AI_MODEL=qwen2.5:7b  (no key needed).
CUSTOM = bool(os.environ.get("AI_BASE_URL"))
MODEL = os.environ.get("AI_MODEL") or "deepseek/deepseek-v4.1-flash:uncensored"
BASE_URL = (os.environ.get("AI_BASE_URL") or os.environ.get("NETRA_BASE_URL") or "https://api.netraruntime.com/v1").rstrip("/")
_HOST = BASE_URL.split('://')[-1].split('/')[0]
# committee example (contoh-claims.json): "<model> via Netra (<host>)"; the host is the one actually called
AI_USED = f"{MODEL} via {_HOST}" if CUSTOM else f"{MODEL} via Netra ({_HOST})"
RPM = int(os.environ.get("NETRA_RPM", "10"))  # team limit: 10 requests/minute (Netra's own cap is 30)
_lock = threading.Lock()  # threads in this process; the file lock below covers other processes


def api_key() -> str:  # read per call: tests and the web UI may set it after import
    return os.environ.get("AI_API_KEY") or os.environ.get("NETRA_API_KEY") or ""


def available() -> bool:
    return bool(api_key()) or CUSTOM  # a custom endpoint (Ollama) may need no key


@contextlib.contextmanager
def _file_lock(path: Path):
    """Exclusive lock across processes and containers sharing output/ (flock on Linux, msvcrt on Windows)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            while True:
                try:
                    msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError:
                    time.sleep(0.05)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)


def _ledger() -> Path:
    from . import vault
    return vault.OUT / "_netra_rate.json"


def _take() -> float:
    """Claim a slot in the shared 60 s window. Returns 0 on success, else seconds until the next slot frees."""
    led = _ledger()
    with _lock, _file_lock(led.with_suffix(".lock")):
        now = time.time()
        try:
            sent = [t for t in json.loads(led.read_text(encoding="utf-8")) if now - t < 60]
        except (OSError, ValueError):
            sent = []
        if len(sent) < RPM:
            sent.append(now)
            tmp = led.with_suffix(".tmp")
            tmp.write_text(json.dumps(sent), encoding="utf-8")
            tmp.replace(led)
            return 0.0
        return 60 - (now - min(sent)) + 0.05


def wait_slot(on_wait=None):
    """Sliding 60 s window shared by every caller in every process (pipeline runs, web chat, agent steps,
    other `make` containers on the same output/). Blocks until a slot is free."""
    while (wait := _take()) > 0:
        if on_wait:
            on_wait(wait)
        time.sleep(min(wait, 5))  # re-check often: another process may have freed nothing, but the window moves


def _client():
    from openai import OpenAI
    return OpenAI(base_url=BASE_URL, api_key=api_key() or "none", max_retries=0,
                  timeout=600 if CUSTOM else 120)  # a local model may first load into memory, then think


def _text(r) -> str:
    """Answer text of a completion, or "" when the endpoint sent no usable choice (seen with Netra: HTTP 200 with
    choices=None). An empty answer is retried like a 5xx instead of crashing the caller."""
    try:
        return (r.choices[0].message.content or "").strip()
    except (AttributeError, IndexError, TypeError):
        return ""


def chat(messages: list[dict], retries: int = 6) -> str | None:
    """One completion. Rate-limited to RPM; 429, 5xx, timeouts, dropped connections and empty answers are
    retried, not errors. Returns None when every attempt failed."""
    if not available():
        return None
    from openai import APIConnectionError, APIStatusError, RateLimitError

    client = _client()
    for attempt in range(retries):
        wait_slot()
        try:
            r = client.chat.completions.create(model=MODEL, temperature=0, messages=messages)
            if out := _text(r):
                return out
            time.sleep(5 * (attempt + 1))  # empty answer: transient upstream hiccup
        except RateLimitError:  # 429 is back-pressure, not failure
            time.sleep(10 * (attempt + 1))
        except APIConnectionError:  # includes timeouts
            time.sleep(5 * (attempt + 1))
        except APIStatusError as e:
            if e.status_code < 500:
                raise
            time.sleep(5 * (attempt + 1))
    return None


def stream(messages: list[dict], on_wait=None, retries: int = 4):
    """Yield ("delta", text) while the answer generates, then ("usage", {...}) once.
    usage holds real token counts when the endpoint reports them; otherwise "estimated": True (chunk count)."""
    from openai import APIConnectionError, APIStatusError, BadRequestError, RateLimitError

    client = _client()
    extra = {"stream_options": {"include_usage": True}}
    for attempt in range(retries):
        wait_slot(on_wait)
        t0, first, chunks, usage = time.time(), None, 0, None
        try:
            try:
                it = client.chat.completions.create(model=MODEL, temperature=0, messages=messages, stream=True, **extra)
            except BadRequestError:
                if not extra:
                    raise
                extra = {}  # endpoint does not accept stream_options: estimate instead
                it = client.chat.completions.create(model=MODEL, temperature=0, messages=messages, stream=True)
            for ch in it:
                if getattr(ch, "usage", None):
                    usage = ch.usage
                d = ch.choices[0].delta.content if ch.choices else None
                if d:
                    first = first or time.time()
                    chunks += 1
                    yield "delta", d
            if not chunks:  # the stream ended without a word: nothing was shown, so retrying cannot repeat text
                time.sleep(5 * (attempt + 1))
                continue
            end = time.time()
            out_tok = usage.completion_tokens if usage else chunks
            gen = max(end - (first or end), 1e-6)
            yield "usage", {"prompt_tokens": usage.prompt_tokens if usage else None, "completion_tokens": out_tok,
                            "total_tokens": usage.total_tokens if usage else None, "estimated": usage is None,
                            "ttft": round((first or end) - t0, 2), "elapsed": round(end - t0, 2),
                            "tok_per_s": round(out_tok / gen, 1) if first else 0}
            return
        except RateLimitError:
            if chunks:
                raise RuntimeError("stream interrupted by rate limit") from None
            if on_wait:
                on_wait(10 * (attempt + 1))
            time.sleep(10 * (attempt + 1))
        except APIConnectionError:  # timeout / dropped connection
            if chunks:
                raise RuntimeError("stream interrupted by a dropped connection") from None
            time.sleep(5 * (attempt + 1))
        except APIStatusError as e:
            if e.status_code < 500 or chunks:  # never retry after text was sent: it would repeat
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("no answer from DeepSeek after retries (rate limit, server error or empty replies)")


def parse_json(text: str | None) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        j = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
    return j if isinstance(j, dict) and j else None


def ask_json(system: str, user: str, attempts: int = 3) -> dict | None:
    """A JSON answer, asked again when the reply is missing or not parseable JSON (the model sometimes adds prose
    or truncates). None only when every attempt failed."""
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    for _ in range(attempts):
        if (j := parse_json(chat(msgs))) is not None:
            return j
    return None
