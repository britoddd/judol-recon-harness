"""DeepSeek via Netra (OpenAI-compatible). Assistive only; every output is verified against raw HTTP data."""
import json
import os
import re
import time

MODEL = "deepseek/deepseek-v4.1-flash:uncensored"  # handbook §4.1 — confirm on the Netra dashboard
BASE_URL = "https://api.netra.sh/v1"
AI_USED = f"{MODEL} via api.netra.sh"
_MIN_GAP = 60 / 30  # 30 RPM per key
_last = 0.0


def available() -> bool:
    return bool(os.environ.get("NETRA_API_KEY"))


def chat(messages: list[dict], retries: int = 6) -> str | None:
    """One completion. Paced to 30 RPM; 429 and 5xx are retried, not errors."""
    global _last
    if not available():
        return None
    from openai import APIStatusError, OpenAI, RateLimitError

    client = OpenAI(base_url=BASE_URL, api_key=os.environ["NETRA_API_KEY"], max_retries=0, timeout=120)
    for attempt in range(retries):
        time.sleep(max(0.0, _MIN_GAP - (time.time() - _last)))
        _last = time.time()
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


def ask_json(system: str, user: str) -> dict | None:
    out = chat([{"role": "system", "content": system}, {"role": "user", "content": user}])
    m = re.search(r"\{.*\}", out or "", re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
