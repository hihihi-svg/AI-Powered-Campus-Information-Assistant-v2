"""Shared helpers: paths, config, hashing, JSONL IO, polite HTTP."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

import yaml

ROOT = Path(__file__).resolve().parents[1]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_yaml(rel: str) -> dict:
    with open(ROOT / rel, encoding="utf-8") as f:
        return yaml.safe_load(f)


def settings() -> dict:
    return load_yaml("config/settings.yaml")


def sources() -> dict:
    return load_yaml("config/sources.yaml")["sources"]


def path(rel: str) -> Path:
    p = ROOT / rel
    p.mkdir(parents=True, exist_ok=True) if not p.suffix else p.parent.mkdir(parents=True, exist_ok=True)
    return p


def sha256_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path, chunk: int = 1 << 22) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def write_jsonl(p: Path, rows: Iterable[dict]) -> int:
    p.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
            n += 1
    return n


def read_jsonl(p: Path) -> Iterator[dict]:
    with open(p, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def write_json(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=str)


def read_json(p: Path) -> Any:
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def get_logger(name: str) -> logging.Logger:
    (ROOT / "logs").mkdir(exist_ok=True)
    lg = logging.getLogger(name)
    if not lg.handlers:
        lg.setLevel(logging.INFO)
        fh = logging.FileHandler(ROOT / "logs" / "ingestion.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        lg.addHandler(fh)
    return lg


class Http:
    """Small polite HTTP client: honest UA, retries with backoff, per-host delay. Never evades blocks."""

    def __init__(self, cfg: dict | None = None, delay: float = 1.0):
        import requests

        cfg = cfg or settings()["http"]
        self.s = requests.Session()
        self.s.headers["User-Agent"] = cfg["user_agent"]
        self.timeout = cfg["timeout_seconds"]
        self.retries = cfg["retries"]
        self.backoff = cfg["backoff_seconds"]
        self.delay = delay
        self._last = 0.0

    def get(self, url: str, **kw):
        """Returns (response|None, error|None). 4xx are returned as responses (not retried); 5xx/network retried."""
        import requests

        last_err = None
        for attempt in range(1, self.retries + 1):
            wait = self.delay - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            try:
                r = self.s.get(url, timeout=self.timeout, **kw)
                self._last = time.time()
                if r.status_code >= 500 or r.status_code == 429:
                    last_err = f"HTTP {r.status_code}"
                    time.sleep(self.backoff * attempt)
                    continue
                return r, None
            except requests.RequestException as e:
                self._last = time.time()
                last_err = repr(e)
                time.sleep(self.backoff * attempt)
        return None, last_err
