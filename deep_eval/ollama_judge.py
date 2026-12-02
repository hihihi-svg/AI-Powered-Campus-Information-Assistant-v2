"""
Ollama LLM Judge for DeepEval using native JSON-Schema constrained decoding.

Strictly uses local Ollama (default: gemma3:1b) — zero OpenAI calls, zero mock fallbacks.
Returns schema-validated Pydantic objects directly to DeepEval metrics.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Dict, Optional, Type

import requests
from deepeval.models.base_model import DeepEvalBaseLLM
from pydantic import BaseModel

logger = logging.getLogger("deep_eval.ollama_judge")


def _resolve_refs(node: Any, defs: Dict[str, Any], *, drop_optional_reason: bool = True, max_items: int = 8) -> Any:
    """Inline JSON Schema $ref/$defs and apply compact constraints for Ollama's GBNF grammar compiler."""
    if isinstance(node, dict):
        if "$ref" in node:
            ref_name = node["$ref"].split("/")[-1]
            if ref_name in defs:
                return _resolve_refs(defs[ref_name], defs, drop_optional_reason=drop_optional_reason, max_items=max_items)
        if "anyOf" in node and isinstance(node["anyOf"], list):
            non_null = [item for item in node["anyOf"] if not (isinstance(item, dict) and item.get("type") == "null")]
            if len(non_null) == 1:
                return _resolve_refs(non_null[0], defs, drop_optional_reason=drop_optional_reason, max_items=max_items)

        required_fields = set(node.get("required") or [])
        cleaned: Dict[str, Any] = {}
        for k, v in node.items():
            if k in ("$defs", "definitions", "title", "default"):
                continue
            if k == "properties" and isinstance(v, dict):
                props: Dict[str, Any] = {}
                for pk, pv in v.items():
                    # Strip optional 'reason' fields (not in required) so small local models do not loop on unused prose
                    if drop_optional_reason and pk == "reason" and pk not in required_fields:
                        continue
                    props[pk] = _resolve_refs(pv, defs, drop_optional_reason=drop_optional_reason, max_items=max_items)
                cleaned[k] = props
                continue
            cleaned[k] = _resolve_refs(v, defs, drop_optional_reason=drop_optional_reason, max_items=max_items)

        if cleaned.get("type") == "object":
            cleaned["additionalProperties"] = False
        if cleaned.get("type") == "array" and max_items > 0:
            cleaned["maxItems"] = max_items
        return cleaned
    if isinstance(node, list):
        return [_resolve_refs(item, defs, drop_optional_reason=drop_optional_reason, max_items=max_items) for item in node]
    return node


def build_ollama_json_schema(schema: Type[BaseModel], *, drop_optional_reason: bool = True, max_items: int = 8) -> Dict[str, Any]:
    """Convert a DeepEval Pydantic BaseModel into a flat, bounded JSON Schema accepted by Ollama."""
    raw = schema.model_json_schema()
    defs = raw.get("$defs") or raw.get("definitions") or {}
    return _resolve_refs(raw, defs, drop_optional_reason=drop_optional_reason, max_items=max_items)


def verify_ollama_model(base_url: str, model_name: str, timeout: float = 10.0) -> Dict[str, Any]:
    """Verify Ollama server reachability and confirm the requested model is installed."""
    url = f"{base_url.rstrip('/')}/api/tags"
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    models = resp.json().get("models", [])
    for m in models:
        name = m.get("name", "")
        if name == model_name or name.split(":")[0] == model_name:
            return {
                "reachable": True,
                "base_url": base_url,
                "model": name,
                "size_bytes": m.get("size"),
                "details": m.get("details", {}),
            }
    available = [m.get("name") for m in models]
    raise RuntimeError(f"Ollama model '{model_name}' not found at {base_url}. Available: {available}")


class OllamaDeepEvalJudge(DeepEvalBaseLLM):
    """DeepEvalBaseLLM backed by local Ollama with schema-constrained structured JSON output."""

    def __init__(
        self,
        model_name: str = "gemma3:1b",
        base_url: Optional[str] = None,
        temperature: float = 0.0,
        num_ctx: int = 2048,
        num_predict: int = 384,
        repeat_penalty: float = 1.15,
        num_thread: Optional[int] = None,
        timeout: float = 180.0,
        keep_alive: str = "30m",
    ):
        self.provider = "ollama"
        self.is_mock = False
        self._model_name = model_name
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")).rstrip("/")
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.num_predict = num_predict
        self.repeat_penalty = repeat_penalty
        self.num_thread = num_thread
        self.timeout = timeout
        self.keep_alive = keep_alive
        self.call_count = 0
        self.retry_count = 0
        super().__init__(model=self._model_name)

    def load_model(self) -> OllamaDeepEvalJudge:
        info = verify_ollama_model(self.base_url, self._model_name)
        logger.info("Verified Ollama judge: %s at %s", info["model"], self.base_url)
        return self

    def get_model_name(self) -> str:
        return f"ollama:{self._model_name}"

    @staticmethod
    def _normalize_verdicts(obj: Any) -> Any:
        """Normalize case-only verdict strings emitted by small models."""
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                if k == "verdict" and isinstance(v, str):
                    lv = v.strip().lower()
                    if lv in ("yes", "no", "borderline"):
                        out[k] = lv
                    elif lv.startswith("yes"):
                        out[k] = "yes"
                    elif lv.startswith("no"):
                        out[k] = "no"
                    else:
                        out[k] = "borderline"
                else:
                    out[k] = OllamaDeepEvalJudge._normalize_verdicts(v)
            return out
        if isinstance(obj, list):
            return [OllamaDeepEvalJudge._normalize_verdicts(x) for x in obj]
        return obj

    @staticmethod
    def _extract_json_str(text: str) -> Optional[str]:
        s = (text or "").strip()
        if not s:
            return None
        try:
            json.loads(s)
            return s
        except Exception:
            pass
        m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", s)
        if m:
            cand = m.group(1).strip()
            try:
                json.loads(cand)
                return cand
            except Exception:
                pass
        first, last = s.find("{"), s.rfind("}")
        if first != -1 and last > first:
            cand = s[first : last + 1]
            try:
                json.loads(cand)
                return cand
            except Exception:
                pass
        return None

    def _request_ollama(self, prompt: str, fmt: Any) -> str:
        self.call_count += 1
        # Keep prompt safely inside 2048-token context window (~6,200 chars)
        bounded = prompt if len(prompt) <= 6200 else (prompt[:3000] + "\n...[trimmed]...\n" + prompt[-3000:])
        opts: Dict[str, Any] = {
            "temperature": self.temperature,
            "num_ctx": self.num_ctx,
            "num_predict": self.num_predict,
            "repeat_penalty": self.repeat_penalty,
            "top_p": 0.9,
        }
        if self.num_thread and self.num_thread > 0:
            opts["num_thread"] = int(self.num_thread)
        payload = {
            "model": self._model_name,
            "stream": False,
            "keep_alive": self.keep_alive,
            "format": fmt,
            "options": opts,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an impartial RAG evaluation judge. "
                        "Evaluate factual grounding, relevance, precision, and recall honestly. "
                        "Follow the exact JSON schema and allowed enum values. "
                        "Keep every string very short (under 8 words) and lists concise (at most 6 items). "
                        "Output ONLY valid JSON."
                    ),
                },
                {"role": "user", "content": bounded},
            ],
        }
        resp = requests.post(
            f"{self.base_url}/api/chat",
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        logger.info(
            "Ollama call #%d: prompt_tok=%s eval_tok=%s dur=%.2fs",
            self.call_count,
            data.get("prompt_eval_count"),
            data.get("eval_count"),
            (data.get("total_duration") or 0) / 1e9,
        )
        return (data.get("message") or {}).get("content", "").strip()

    def generate(self, prompt: str, schema: Optional[Type[BaseModel]] = None, *args: Any, **kwargs: Any) -> Any:
        if schema is None and "schema" in kwargs:
            schema = kwargs["schema"]

        fmt: Any = build_ollama_json_schema(schema) if schema is not None else "json"
        raw = self._request_ollama(prompt, fmt=fmt)

        if schema is not None:
            for attempt in range(2):
                json_str = self._extract_json_str(raw)
                if json_str:
                    try:
                        parsed = self._normalize_verdicts(json.loads(json_str))
                        return schema.model_validate(parsed)
                    except Exception as exc:
                        logger.debug("Schema validation attempt %d failed for %s: %s", attempt + 1, schema.__name__, exc)
                if attempt == 0:
                    self.retry_count += 1
                    raw = self._request_ollama(
                        prompt + "\nIMPORTANT: Keep every list concise (max 5 items) and output strict JSON.",
                        fmt=fmt,
                    )
            # Never fabricate or fall back to mock — raise honest parse error
            raise ValueError(f"Ollama {self._model_name} failed to satisfy schema {schema.__name__}: {raw[:240]}")

        return self._extract_json_str(raw) or raw

    async def a_generate(self, prompt: str, schema: Optional[Type[BaseModel]] = None, *args: Any, **kwargs: Any) -> Any:
        return self.generate(prompt, schema=schema, *args, **kwargs)
