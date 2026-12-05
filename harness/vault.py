"""Evidence vault: /work/output/<domain>/<stage>.json plus raw/ bodies."""
import json
import os
from pathlib import Path

OUT = Path(os.environ.get("OUTPUT_DIR") or ("/work/output" if Path("/work/output").is_dir() else "output"))


def ddir(domain: str) -> Path:
    p = OUT / domain
    (p / "raw").mkdir(parents=True, exist_ok=True)
    return p


def save(domain: str, stage: str, data) -> Path:
    p = ddir(domain) / f"{stage}.json"
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return p


def load(domain: str, stage: str, default=None):
    p = OUT / domain / f"{stage}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def save_raw(domain: str, name: str, body: bytes) -> str:
    p = ddir(domain) / "raw" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(body)
    return str(p.relative_to(OUT / domain))


def load_raw(domain: str, name: str) -> str:
    p = OUT / domain / "raw" / name
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
