"""DeepSeek via Netra (OpenAI-compatible). Assistive only; every output is verified against raw HTTP data."""
import collections
import json
import os
import re
import threading
import time

MODEL = "deepseek/deepseek-v4.1-flash:uncensored"  # handbook §4.1 — confirm on the Netra dashboard
BASE_URL = "https://api.netra.sh/v1"
AI_USED = f"{MODEL} via api.netra.sh"
RPM = int(os.environ.get("NETRA_RPM", "10"))  # team limit: 10 requests/minute (Netra's own cap is 30)
_sent: collections.deque = collections.deque()
_lock = threading.Lock()


def available() -> bool:
    return bool(os.environ.get("NETRA_API_KEY"))


def wait_slot(on_wait=None):
    """Sliding 60 s window shared by every caller (pipeline, chat, agent steps). Blocks until a slot is free."""
    while True:
        with _lock:
            now = time.time()
            while _sent and now - _sent[0] >= 60:
                _sent.popleft()
            if len(_sent) < RPM:
                _sent.append(now)
                return
            wait = 60 - (now - _sent[0]) + 0.05
        if on_wait:
            on_wait(wait)
        time.sleep(wait)


def _client():
    from openai import OpenAI
    return OpenAI(base_url=BASE_URL, api_key=os.environ["NETRA_API_KEY"], max_retries=0, timeout=120)


def chat(messages: list[dict], retries: int = 6) -> str | None:
    """One completion. Rate-limited to RPM; 429 and 5xx are retried, not errors."""
    if not available():
        return None
    from openai import APIStatusError, RateLimitError

    client = _client()
    for attempt in range(retries):
        wait_slot()
        try:
            r = client.chat.completions.create(model=MODEL, temperature=0, messages=messages)
            return r.choices[0].message.content or ""
        except RateLimitError:  # 429 is back-pressure, not failure
            time.sleep(10 * (attempt + 1))
        except APIStatusError as e:
            if e.status_code < 500:
                raise
            time.sleep(5 * (attempt + 1))
    return None


def stream(messages: list[dict], on_wait=None, retries: int = 4):
    """Yield ("delta", text) while the answer generates, then ("usage", {...}) once.
    usage holds real token counts when the endpoint reports them; otherwise "estimated": True (chunk count)."""
    from openai import APIStatusError, BadRequestError, RateLimitError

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
        except APIStatusError as e:
            if e.status_code < 500 or chunks:  # never retry after text was sent: it would repeat
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("rate limited or server error after retries")


def ask_json(system: str, user: str) -> dict | None:
    out = chat([{"role": "system", "content": system}, {"role": "user", "content": user}])
    m = re.search(r"\{.*\}", out or "", re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
