"""Local llama.cpp inference provider for RVCE Campus Information Assistant.

Features:
- Local CPU inference using llama-cpp-python
- Reusable singleton model instance to prevent repeated model reloads
- Configurable context length, thread count, temperature, and token budget
- Native Qwen2.5 Instruct chat template support via create_chat_completion
- Robust error handling for missing models, load errors, timeouts, and malformed outputs
- Detailed performance telemetry: prompt/completion tokens, latency, tokens/sec, RAM
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional

logger = logging.getLogger("llama_cpp_provider")

# Global singleton cache for loaded Llama instances: key = (model_path, n_ctx, n_threads)
_MODEL_CACHE: Dict[tuple[str, int, int], Any] = {}
_INFERENCE_LOCK = threading.Lock()


def get_default_thread_count() -> int:
    """Calculates a safe default CPU thread count."""
    env_threads = os.getenv("LLM_THREADS")
    if env_threads:
        try:
            return max(1, int(env_threads))
        except ValueError:
            logger.warning("Invalid LLM_THREADS value '%s', falling back to auto-detection.", env_threads)
    # Conservative CPU allocation: default to 4 threads (max 4 on multi-core CPU)
    cpu_cores = os.cpu_count() or 4
    return min(4, max(1, cpu_cores // 2))


class LlamaCppProvider:
    """Manages local GGUF model execution using llama-cpp-python."""

    def __init__(
        self,
        model_path: Optional[str | Path] = None,
        context_length: Optional[int] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        threads: Optional[int] = None,
        lazy_load: bool = True,
    ):
        raw_path = model_path or os.getenv("LLM_MODEL_PATH", "models/qwen2.5-1.5b-instruct-q4_k_m.gguf")
        self.model_path = Path(raw_path).resolve()

        self.context_length = int(
            context_length
            or os.getenv("LLM_CONTEXT_LENGTH", "4096")
        )
        self.temperature = float(
            temperature
            if temperature is not None
            else os.getenv("LLM_TEMPERATURE", "0.2")
        )
        self.max_tokens = int(
            max_tokens
            or os.getenv("LLM_MAX_TOKENS", "512")
        )
        self.threads = (
            int(threads)
            if threads is not None
            else get_default_thread_count()
        )

        self._llm = None
        self._load_error: Optional[str] = None
        self._load_time: float = 0.0

        if not lazy_load:
            self._ensure_loaded()

    def _ensure_loaded(self) -> Any:
        """Initializes or retrieves the cached Llama instance."""
        if self._llm is not None:
            return self._llm

        if not self.model_path.exists():
            err = f"Model file not found at: {self.model_path}"
            logger.error(err)
            self._load_error = err
            raise FileNotFoundError(err)

        cache_key = (str(self.model_path), self.context_length, self.threads)
        if cache_key in _MODEL_CACHE:
            logger.info("Reusing cached Llama model instance (%s, n_ctx=%d, threads=%d)", self.model_path.name, self.context_length, self.threads)
            self._llm = _MODEL_CACHE[cache_key]
            return self._llm

        try:
            from llama_cpp import Llama
        except ImportError as e:
            err = f"llama-cpp-python is not installed: {e}"
            logger.error(err)
            self._load_error = err
            raise ImportError(err) from e

        t0 = time.time()
        logger.info(
            "Loading local GGUF model: %s (ctx=%d, threads=%d)...",
            self.model_path.name,
            self.context_length,
            self.threads,
        )

        try:
            import inspect
            llama_kwargs = {
                "model_path": str(self.model_path),
                "n_ctx": self.context_length,
                "n_threads": self.threads,
                "n_batch": int(os.getenv("LLM_BATCH_SIZE", "256")),
                "n_gpu_layers": 0,  # Strict CPU inference
                "use_mmap": True,
                "use_mlock": False,
                "verbose": False,
            }
            sig = inspect.signature(Llama.__init__)
            if "n_threads_batch" in sig.parameters:
                llama_kwargs["n_threads_batch"] = self.threads

            instance = Llama(**llama_kwargs)
            self._load_time = time.time() - t0
            logger.info("Model loaded successfully in %.2f seconds (threads=%d, batch=%d).", self._load_time, self.threads, llama_kwargs["n_batch"])
            _MODEL_CACHE[cache_key] = instance
            self._llm = instance
            self._load_error = None
            return self._llm
        except Exception as e:
            err = f"Failed to load GGUF model: {e}"
            logger.error(err)
            self._load_error = err
            raise RuntimeError(err) from e

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Executes a chat completion query through llama.cpp using the model's native chat template."""
        start_time = time.time()
        temp = temperature if temperature is not None else self.temperature
        max_tok = max_tokens if max_tokens is not None else self.max_tokens

        try:
            llm = self._ensure_loaded()
        except Exception as e:
            return {
                "status": "load_failed",
                "text": "",
                "error_message": str(e),
                "latency_seconds": round(time.time() - start_time, 3),
                "model_path": str(self.model_path),
                "provider": "llama_cpp",
            }

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        try:
            with _INFERENCE_LOCK:
                output = llm.create_chat_completion(
                    messages=messages,
                    temperature=temp,
                    max_tokens=max_tok,
                )

            latency = time.time() - start_time
            choices = output.get("choices", [])
            if not choices:
                return {
                    "status": "malformed_output",
                    "text": "",
                    "error_message": "llama.cpp returned empty choices list.",
                    "latency_seconds": round(latency, 3),
                    "model_path": str(self.model_path),
                    "provider": "llama_cpp",
                }

            message_content = choices[0].get("message", {}).get("content", "")
            usage = output.get("usage", {})
            prompt_tokens = usage.get("prompt_tokens", 0)
            completion_tokens = usage.get("completion_tokens", 0)
            total_tokens = usage.get("total_tokens", prompt_tokens + completion_tokens)

            tokens_per_sec = (
                round(completion_tokens / latency, 2)
                if latency > 0 and completion_tokens > 0
                else 0.0
            )

            # Measure RAM if psutil is available
            ram_mb = None
            try:
                import psutil
                process = psutil.Process(os.getpid())
                ram_mb = round(process.memory_info().rss / (1024 * 1024), 2)
            except Exception:
                pass

            return {
                "status": "success",
                "text": message_content,
                "latency_seconds": round(latency, 3),
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "tokens_per_second": tokens_per_sec,
                "ram_usage_mb": ram_mb,
                "model_path": str(self.model_path),
                "model_name": self.model_path.name,
                "threads": self.threads,
                "context_length": self.context_length,
                "temperature": temp,
                "provider": "llama_cpp",
            }
        except Exception as e:
            latency = time.time() - start_time
            logger.error("llama.cpp inference failed: %s", e)
            return {
                "status": "inference_error",
                "text": "",
                "error_message": str(e),
                "latency_seconds": round(latency, 3),
                "model_path": str(self.model_path),
                "provider": "llama_cpp",
            }
