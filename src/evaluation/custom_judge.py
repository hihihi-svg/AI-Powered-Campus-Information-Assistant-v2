"""
Custom Judge Model integration for DeepEval.
Subclasses DeepEvalBaseLLM to support:
  1. OpenAI (gpt-4o-mini / gpt-3.5-turbo) via OpenAI API.
  2. Local Qwen2.5-1.5B-Instruct GGUF via llama.cpp (reusing existing model weights).
  3. Deterministic Mock LLM Judge strictly for unit tests and offline CI.

Anti-fabrication safeguard:
  By default (`allow_mock_fallback=False`), failures in real judge providers
  ('openai' or 'local_qwen') raise an explicit RuntimeError instead of silently
  falling back to the mock judge and emitting fabricated 100% scores.
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Optional, Type

from deepeval.models.base_model import DeepEvalBaseLLM
from pydantic import BaseModel

logger = logging.getLogger("deepeval_judge")


class CampusJudgeModel(DeepEvalBaseLLM):
    """
    Unified DeepEval Judge Model supporting OpenAI, local Qwen GGUF, and Mock providers.
    Does not duplicate model weights into host/container memory.
    """

    def __init__(
        self,
        provider: str = "openai",
        model_name: Optional[str] = None,
        api_key: Optional[str] = None,
        local_model_path: Optional[str] = None,
        temperature: float = 0.0,
        allow_mock_fallback: bool = False,
        *args: Any,
        **kwargs: Any,
    ):
        self.provider = (provider or "openai").lower()
        self.requested_provider = self.provider
        self.temperature = temperature
        self.allow_mock_fallback = bool(allow_mock_fallback)
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.local_model_path = local_model_path or os.getenv(
            "LLM_MODEL_PATH", "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
        )

        if not model_name:
            if self.provider == "openai":
                model_name = os.getenv("DEEPEVAL_JUDGE_MODEL", "gpt-4o-mini")
            elif self.provider in ("local_qwen", "llama_cpp", "local"):
                model_name = "qwen2.5-1.5b-instruct"
            else:
                model_name = "mock-judge"

        self._model_name = model_name
        self.client: Any = None
        self._llama_provider: Any = None
        self._load_error: Optional[str] = None

        super().__init__(model=self._model_name, *args, **kwargs)

    @property
    def is_mock(self) -> bool:
        return self.provider == "mock"

    def load_model(self) -> DeepEvalBaseLLM:
        """Initialize the underlying client or provider based on configuration."""
        if self.provider == "openai":
            if not self.api_key:
                msg = "OPENAI_API_KEY not found for OpenAI DeepEval judge."
                self._load_error = msg
                if self.allow_mock_fallback:
                    logger.warning("%s Falling back to mock judge (allow_mock_fallback=True).", msg)
                    self.provider = "mock"
                    return self
                raise RuntimeError(f"{msg} Set OPENAI_API_KEY or use --judge-provider local_qwen.")

            try:
                from openai import OpenAI

                self.client = OpenAI(api_key=self.api_key)
                logger.info("Initialized OpenAI judge client with model: %s", self._model_name)
            except Exception as e:
                self._load_error = str(e)
                if self.allow_mock_fallback:
                    logger.warning("Failed to initialize OpenAI client (%s). Falling back to mock judge.", e)
                    self.provider = "mock"
                    return self
                raise RuntimeError(f"Failed to initialize OpenAI DeepEval judge: {e}") from e

        elif self.provider in ("local_qwen", "llama_cpp", "local"):
            try:
                from src.generation.providers.llama_cpp_provider import LlamaCppProvider

                candidate = Path(self.local_model_path)
                if candidate.exists() and candidate.stat().st_size > 10_000_000:
                    self._llama_provider = LlamaCppProvider(
                        model_path=str(candidate),
                        context_length=4096,
                        temperature=self.temperature,
                        max_tokens=768,
                        threads=int(os.getenv("LLM_THREADS", "4")),
                        lazy_load=True,
                    )
                    logger.info("Initialized local Qwen judge via LlamaCppProvider (%s)", candidate)
                else:
                    msg = f"Local GGUF model not found at {candidate}."
                    self._load_error = msg
                    if self.allow_mock_fallback:
                        logger.warning("%s Falling back to mock judge (allow_mock_fallback=True).", msg)
                        self.provider = "mock"
                        return self
                    raise RuntimeError(msg)
            except Exception as e:
                self._load_error = str(e)
                if self.allow_mock_fallback:
                    logger.warning("Failed to load LlamaCppProvider (%s). Falling back to mock judge.", e)
                    self.provider = "mock"
                    return self
                raise RuntimeError(f"Failed to initialize local Qwen DeepEval judge: {e}") from e

        elif self.provider == "mock":
            logger.info("Initialized deterministic mock judge for offline unit testing.")

        return self

    def get_model_name(self) -> str:
        """Returns the identifier name of the active judge model."""
        return f"{self.provider}:{self._model_name}"

    def _call_openai(self, prompt: str, schema: Optional[Type[BaseModel]] = None) -> Any:
        """Invoke OpenAI API with optional structured outputs or JSON parsing."""
        messages = [
            {
                "role": "system",
                "content": (
                    "You are an expert AI evaluator assessing RAG system quality (faithfulness, relevancy, precision). "
                    "Follow evaluation instructions strictly and return valid JSON where requested."
                ),
            },
            {"role": "user", "content": prompt},
        ]

        if schema is not None:
            try:
                completion = self.client.beta.chat.completions.parse(
                    model=self._model_name,
                    messages=messages,
                    response_format=schema,
                    temperature=self.temperature,
                )
                msg = completion.choices[0].message
                if hasattr(msg, "parsed") and msg.parsed is not None:
                    return msg.parsed
                if hasattr(msg, "content") and msg.content:
                    return msg.content
            except Exception:
                pass

        completion = self.client.chat.completions.create(
            model=self._model_name,
            messages=messages,
            temperature=self.temperature,
        )
        return completion.choices[0].message.content or ""

    def _call_local_qwen(self, prompt: str, schema: Optional[Type[BaseModel]] = None) -> Any:
        """Invoke local Qwen model using existing LlamaCppProvider with strict JSON parsing."""
        if not self._llama_provider:
            if self.allow_mock_fallback:
                return self._call_mock(prompt, schema)
            raise RuntimeError("Local Qwen judge provider is not initialized.")

        schema_hint = ""
        if schema is not None:
            try:
                schema_fields = list(getattr(schema, "model_fields", {}).keys())
                schema_hint = (
                    f"\nReturn ONLY a single valid JSON object containing these exact keys: {schema_fields}. "
                    "Do not include markdown fences or extra text."
                )
            except Exception:
                schema_hint = "\nReturn ONLY a single valid JSON object with no markdown fences."

        sys_prompt = (
            "You are an impartial, strict RAG evaluation judge. "
            "Evaluate factual support, relevance, and completeness honestly. "
            "If a claim is unsupported or irrelevant, mark verdict as 'no'. "
            "Output ONLY valid JSON."
        )

        # Keep prompt within context budget of 4096 tokens (~10,000 chars safely)
        bounded_prompt = prompt if len(prompt) <= 9500 else (prompt[:9200] + "\n...[truncated]...")
        full_prompt = bounded_prompt + schema_hint

        res = self._llama_provider.generate(system_prompt=sys_prompt, user_prompt=full_prompt)
        text = (res.get("text") or "").strip()

        if schema is not None:
            parsed = self._extract_json_or_fallback(text, schema)
            if parsed is not None:
                return parsed

            # One focused repair attempt asking the SAME real Qwen judge to emit valid JSON
            repair_prompt = (
                f"Convert your evaluation below into valid JSON matching keys {list(getattr(schema, 'model_fields', {}).keys())}. "
                f"Output ONLY raw JSON.\n\nEvaluation text:\n{text[:2500]}"
            )
            res_retry = self._llama_provider.generate(system_prompt=sys_prompt, user_prompt=repair_prompt)
            text_retry = (res_retry.get("text") or "").strip()
            parsed_retry = self._extract_json_or_fallback(text_retry, schema)
            if parsed_retry is not None:
                return parsed_retry

            # Return extracted JSON string if valid JSON so DeepEval can attempt its own parser,
            # otherwise return raw text (DeepEval will raise a genuine parse error — NEVER fake 1.0!)
            raw_json = self._extract_raw_json_str(text_retry) or self._extract_raw_json_str(text)
            if raw_json:
                return raw_json

        return text

    def _call_mock(self, prompt: str, schema: Optional[Type[BaseModel]] = None) -> Any:
        """
        Deterministic mock response generator strictly for offline unit tests.
        Returns valid schema structures matching common DeepEval schemas.
        """
        if schema is not None:
            schema_name = getattr(schema, "__name__", "")
            fields = getattr(schema, "model_fields", {})

            if "claims" in fields or "Claims" in schema_name:
                mock_data = {
                    "claims": [
                        "Dr. K. N. Subramanya is the Principal of RV College of Engineering.",
                        "The institution maintains verified campus records.",
                    ]
                }
                try:
                    return schema(**mock_data)
                except Exception:
                    return json.dumps(mock_data)

            if "truths" in fields or "Truths" in schema_name:
                mock_data = {
                    "truths": [
                        "Dr. K. N. Subramanya is the Principal of RV College of Engineering (RVCE), Bengaluru.",
                        "The administration provides verified executive details.",
                    ]
                }
                try:
                    return schema(**mock_data)
                except Exception:
                    return json.dumps(mock_data)

            if "statements" in fields or "Statements" in schema_name:
                mock_data = {
                    "statements": [
                        "The response accurately addresses the inquiry regarding RVCE.",
                    ]
                }
                try:
                    return schema(**mock_data)
                except Exception:
                    return json.dumps(mock_data)

            if "verdicts" in fields:
                mock_data = {
                    "verdicts": [
                        {
                            "statement": "The campus records document verified details regarding RV College of Engineering.",
                            "verdict": "yes",
                            "reason": "Consistent with campus records and directly addresses query.",
                        },
                        {
                            "statement": "Official administration details are maintained in verified records.",
                            "verdict": "yes",
                            "reason": "Directly grounded in evidence.",
                        },
                    ]
                }
                try:
                    return schema(**mock_data)
                except Exception:
                    return json.dumps(mock_data)

            if "verdict" in fields:
                mock_data = {
                    "statement": "The campus records document verified details.",
                    "verdict": "yes",
                    "reason": "Directly grounded in evidence.",
                }
                try:
                    return schema(**mock_data)
                except Exception:
                    return json.dumps(mock_data)

            if "score" in fields and "reason" in fields:
                mock_data = {
                    "score": 1.0,
                    "reason": "Evaluation criteria completely satisfied.",
                }
                try:
                    return schema(**mock_data)
                except Exception:
                    return json.dumps(mock_data)

            generic_fill = {}
            for fname, finfo in fields.items():
                if finfo.annotation in (int, float):
                    generic_fill[fname] = 1.0
                elif finfo.annotation == bool:
                    generic_fill[fname] = True
                elif finfo.annotation == str:
                    generic_fill[fname] = "yes"
                else:
                    generic_fill[fname] = []
            try:
                return schema(**generic_fill)
            except Exception:
                pass

        prompt_lower = prompt.lower()
        if "truth" in prompt_lower or "generate_truths" in prompt_lower:
            return json.dumps({"truths": ["Retrieved campus context documents verified RVCE facts."]})
        if "claim" in prompt_lower or "generate_claims" in prompt_lower:
            return json.dumps({"claims": ["Official details are maintained in verified RVCE records."]})
        if "verdict" in prompt_lower:
            return json.dumps({"verdicts": [{"verdict": "yes", "reason": "Supported by retrieved evidence."}]})
        if "key point" in prompt_lower or "statements" in prompt_lower:
            return json.dumps({"statements": ["The response addresses the input campus query."]})
        return json.dumps({"score": 1.0, "verdict": "yes", "reason": "Offline mock evaluation.", "relevant": True})

    @staticmethod
    def _extract_raw_json_str(text: str) -> Optional[str]:
        """Extract raw JSON object string from text (direct, fenced, or balanced braces)."""
        stripped = (text or "").strip()
        if not stripped:
            return None
        try:
            json.loads(stripped)
            return stripped
        except Exception:
            pass

        match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", stripped)
        if match:
            candidate = match.group(1).strip()
            try:
                json.loads(candidate)
                return candidate
            except Exception:
                pass

        first_brace = stripped.find("{")
        last_brace = stripped.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            candidate = stripped[first_brace : last_brace + 1]
            try:
                json.loads(candidate)
                return candidate
            except Exception:
                pass
        return None

    def _extract_json_or_fallback(self, text: str, schema: Type[BaseModel]) -> Optional[Any]:
        """Attempt to extract and validate a JSON object matching the Pydantic schema."""
        raw = self._extract_raw_json_str(text)
        if not raw:
            return None
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return schema(**data)
        except Exception:
            return None
        return None

    def generate(self, prompt: str, schema: Optional[Type[BaseModel]] = None, *args: Any, **kwargs: Any) -> Any:
        """Synchronous generation entry point used by DeepEval metrics."""
        if schema is None and "schema" in kwargs:
            schema = kwargs["schema"]

        if self.provider == "openai" and self.client:
            try:
                return self._call_openai(prompt, schema=schema)
            except Exception as e:
                if self.allow_mock_fallback:
                    logger.warning("OpenAI generation failed (%s). Falling back to mock.", e)
                    return self._call_mock(prompt, schema=schema)
                raise RuntimeError(f"OpenAI judge call failed: {e}") from e

        if self.provider in ("local_qwen", "llama_cpp", "local"):
            return self._call_local_qwen(prompt, schema=schema)

        if self.provider == "mock":
            return self._call_mock(prompt, schema=schema)

        raise RuntimeError(f"Unsupported or uninitialized DeepEval judge provider: {self.provider}")

    async def a_generate(self, prompt: str, schema: Optional[Type[BaseModel]] = None, *args: Any, **kwargs: Any) -> Any:
        """Asynchronous generation entry point; forwards to generate."""
        return self.generate(prompt, schema=schema, *args, **kwargs)


def get_judge_model(
    provider: Optional[str] = None,
    model_name: Optional[str] = None,
    api_key: Optional[str] = None,
    local_model_path: Optional[str] = None,
    allow_mock_fallback: Optional[bool] = None,
) -> CampusJudgeModel:
    """Factory creating an initialized CampusJudgeModel based on environment and arguments."""
    from src.evaluation.deepeval_config import get_evaluation_config

    cfg = get_evaluation_config()
    eff_provider = provider or cfg.judge_provider
    eff_model = model_name or (
        cfg.judge_model_name if (provider is None or provider == cfg.judge_provider) else None
    )
    eff_local = local_model_path or cfg.local_model_path
    eff_fallback = cfg.allow_mock_fallback if allow_mock_fallback is None else allow_mock_fallback

    return CampusJudgeModel(
        provider=eff_provider,
        model_name=eff_model,
        api_key=api_key or os.getenv("OPENAI_API_KEY", ""),
        local_model_path=eff_local,
        allow_mock_fallback=eff_fallback,
    )
