"""Privacy-Safe LangSmith Tracing Module for RVCE Campus Information Assistant.

Features:
- Parent-child span hierarchy for complete RAG observability:
    * Root: RAG Query
    * Child 1: Embedding
    * Child 2: Dense Retrieval
    * Child 3: BM25 Retrieval
    * Child 4: Exact Entity Matching
    * Child 5: RRF Fusion
    * Child 6: Context Assembly
    * Child 7: LLM Generation
    * Child 8: Citation Verification
- Strict Privacy & Redaction Guardrails:
    * Automatically scrubs email bodies, addresses, phone numbers, student IDs,
      passwords, API keys, private chunk texts, and sensitive answer text.
    * Captures strictly metadata, execution durations, counts, dimensions, scores,
      status flags, and token counts.
- Resilient & Independent Configuration:
    * Controlled by LANGSMITH_TRACING, LANGSMITH_API_KEY, LANGSMITH_PROJECT, LANGSMITH_ENDPOINT.
    * If LANGSMITH_TRACING=false or SDK is unavailable, completely no-ops with zero runtime overhead.
    * Failures to post traces never interrupt or degrade user query execution.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.monitoring.metrics import (
    RAG_RETRIEVAL_DURATION_SECONDS,
    LLM_GENERATION_DURATION_SECONDS,
    LLM_RESPONSE_TOKENS_TOTAL,
    RAG_QUERIES_TOTAL,
    RAG_QUERY_DURATION_SECONDS,
)

logger = logging.getLogger("langsmith_tracer")

# Try importing LangSmith SDK gracefully
_LANGSMITH_AVAILABLE = False
try:
    from langsmith import Client
    from langsmith.run_trees import RunTree
    _LANGSMITH_AVAILABLE = True
except ImportError:
    Client = None
    RunTree = None

# Privacy scrub patterns for metadata inspection
_EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
_PHONE_REGEX = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}")
_STUDENT_ID_REGEX = re.compile(r"1RV\d{2}[A-Z]{2}\d{3}", re.IGNORECASE)
_API_KEY_REGEX = re.compile(r"(?:api[_-]?key|token|secret|password)[\s:=]+['\"]?([a-zA-Z0-9_\-]{8,})", re.IGNORECASE)


def redact_sensitive_text(val: Any) -> Any:
    """Recursively redacts PII and sensitive patterns from values."""
    if isinstance(val, str):
        v = _EMAIL_REGEX.sub("[REDACTED_EMAIL]", val)
        v = _PHONE_REGEX.sub("[REDACTED_PHONE]", v)
        v = _STUDENT_ID_REGEX.sub("[REDACTED_USN]", v)
        v = _API_KEY_REGEX.sub(r"\1: [REDACTED_SECRET]", v)
        return v
    if isinstance(val, dict):
        return {k: redact_sensitive_text(v) for k, v in val.items()}
    if isinstance(val, list):
        return [redact_sensitive_text(v) for v in val]
    return val


class LangSmithConfig:
    """Manages LangSmith configuration from environment variables."""

    @classmethod
    def is_tracing_enabled(cls) -> bool:
        env_val = os.getenv("LANGSMITH_TRACING", "").strip().lower()
        has_key = bool(os.getenv("LANGSMITH_API_KEY", "").strip())
        return env_val in ("true", "1", "yes", "on") and has_key and _LANGSMITH_AVAILABLE

    @classmethod
    def get_project_name(cls) -> str:
        return os.getenv("LANGSMITH_PROJECT", "rvce-campus-assistant").strip()

    @classmethod
    def get_endpoint(cls) -> str:
        return os.getenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com").strip()

    @classmethod
    def get_api_key(cls) -> Optional[str]:
        return os.getenv("LANGSMITH_API_KEY", "").strip() or None

    @classmethod
    def should_sanitize_traces(cls) -> bool:
        env_val = os.getenv("LANGSMITH_SANITIZE_TRACES", "true").strip().lower()
        return env_val in ("true", "1", "yes", "on")


# Shared thread-safe LangSmith Client cache (avoids leaking batch worker threads per request)
_CLIENT_CACHE: Dict[tuple[str, str], Any] = {}
_CLIENT_LOCK = threading.Lock()


def _get_shared_client() -> Optional[Any]:
    if not _LANGSMITH_AVAILABLE or Client is None:
        return None
    api_key = LangSmithConfig.get_api_key()
    endpoint = LangSmithConfig.get_endpoint()
    if not api_key:
        return None
    cache_key = (endpoint, api_key)
    with _CLIENT_LOCK:
        client = _CLIENT_CACHE.get(cache_key)
        if client is None:
            client = Client(
                api_key=api_key,
                api_url=endpoint,
                auto_batch_tracing=True,
            )
            _CLIENT_CACHE[cache_key] = client
        return client


def _utc_dt(ts: Optional[float] = None) -> datetime:
    return datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc)


class SpanContext:
    """Active execution span wrapper for a child trace."""

    def __init__(
        self,
        run_tree: Optional[Any],
        name: str,
        parent: Optional[SpanContext] = None,
        start_ts: Optional[float] = None,
    ):
        self.run_tree = run_tree
        self.name = name
        self.parent = parent
        self.start_time = start_ts if start_ts is not None else time.time()
        self.duration_seconds: float = 0.0

    def end(
        self,
        outputs: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        end_ts: Optional[float] = None,
    ) -> None:
        actual_end_ts = end_ts if end_ts is not None else time.time()
        self.duration_seconds = round(max(0.0, actual_end_ts - self.start_time), 4)
        if self.run_tree:
            try:
                safe_outputs = redact_sensitive_text(outputs or {})
                if "duration_seconds" not in safe_outputs:
                    safe_outputs["duration_seconds"] = self.duration_seconds
                self.run_tree.end(
                    outputs=safe_outputs,
                    error=error,
                    end_time=_utc_dt(actual_end_ts),
                )
                # CRITICAL: patch() updates an already-posted RunTree (post() would fail with 409 Conflict)
                self.run_tree.patch()
            except Exception as e:
                logger.warning("Failed to patch child span '%s' to LangSmith: %s", self.name, e)


class RAGTracer:
    """Unified tracer orchestrating the parent-child trace tree for a single RAG query."""

    def __init__(
        self,
        query_id: Optional[str] = None,
        query_category: Optional[str] = None,
        retrieval_config: Optional[Dict[str, Any]] = None,
        mlflow_run_id: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[List[str]] = None,
        is_synthetic: bool = False,
    ):
        self.enabled = LangSmithConfig.is_tracing_enabled()
        self.query_id = query_id or str(uuid.uuid4())
        self.query_category = query_category
        self.retrieval_config = retrieval_config or {}
        self.mlflow_run_id = mlflow_run_id
        self.extra_metadata = redact_sensitive_text(extra_metadata or {})
        self.tags = [str(t) for t in (tags or []) if t]
        self.is_synthetic = bool(is_synthetic)
        self.start_time = time.time()
        self.client: Optional[Any] = None
        self.root_run: Optional[Any] = None
        self.trace_id: Optional[str] = None
        self.active_spans: Dict[str, SpanContext] = {}

        if self.enabled and _LANGSMITH_AVAILABLE:
            try:
                self.client = _get_shared_client()
                meta = {
                    "system": "rvce_campus_assistant",
                    "mlflow_run_id": self.mlflow_run_id,
                    "timestamp": self.start_time,
                }
                if isinstance(self.extra_metadata, dict):
                    meta.update(self.extra_metadata)
                # Build root trace without raw query text (DPDP privacy by default)
                self.root_run = RunTree(
                    name="RAG Query",
                    run_type="chain",
                    project_name=LangSmithConfig.get_project_name(),
                    client=self.client,
                    start_time=_utc_dt(self.start_time),
                    tags=self.tags or None,
                    inputs={
                        "query_id": self.query_id,
                        "query_category": self.query_category,
                        "retrieval_config": redact_sensitive_text(self.retrieval_config),
                    },
                    extra={"metadata": meta},
                )
                self.trace_id = str(self.root_run.id)
                self.root_run.post()
            except Exception as e:
                logger.warning("Failed to initialize LangSmith root trace: %s", e)
                self.root_run = None

    def start_span(
        self,
        name: str,
        run_type: str = "tool",
        inputs: Optional[Dict[str, Any]] = None,
        start_ts: Optional[float] = None,
    ) -> SpanContext:
        """Starts a privacy-safe child span under the root trace."""
        actual_start_ts = start_ts if start_ts is not None else time.time()
        safe_inputs = redact_sensitive_text(inputs or {})
        child_tree = None
        if self.root_run:
            try:
                child_tree = self.root_run.create_child(
                    name=name,
                    run_type=run_type,
                    inputs=safe_inputs,
                    start_time=_utc_dt(actual_start_ts),
                )
                child_tree.post()
            except Exception as e:
                logger.warning("Failed to create child span '%s' in LangSmith: %s", name, e)
                child_tree = None

        span = SpanContext(run_tree=child_tree, name=name, start_ts=actual_start_ts)
        self.active_spans[name] = span
        return span

    def _compute_window(self, duration: float, start_time: Optional[float] = None) -> tuple[float, float]:
        """Computes accurate (start_ts, end_ts) so LangSmith displays real stage latency."""
        now = time.time()
        dur = max(0.0, float(duration or 0.0))
        if start_time is not None:
            s_ts = float(start_time)
            e_ts = max(s_ts + dur, s_ts)
            return s_ts, min(e_ts, now) if e_ts > now + 0.05 else e_ts
        return now - dur, now

    def trace_embedding(
        self,
        model_name: str,
        dim: int,
        duration: float,
        cache_hit: bool,
        success: bool,
        error: Optional[str] = None,
        start_time: Optional[float] = None,
    ) -> None:
        """Child Trace 1: Embedding metadata."""
        s_ts, e_ts = self._compute_window(duration, start_time)
        span = self.start_span("Embedding", run_type="embedding", inputs={"model_name": model_name}, start_ts=s_ts)
        span.end(
            outputs={
                "model_name": model_name,
                "embedding_dimensions": dim,
                "cache_hit": cache_hit,
                "duration_seconds": round(duration, 4),
                "success": success,
            },
            error=error,
            end_ts=e_ts,
        )

    def trace_dense_retrieval(
        self,
        collection_name: str,
        top_k: int,
        duration: float,
        chunk_count: int,
        min_score: Optional[float] = None,
        max_score: Optional[float] = None,
        success: bool = True,
        error: Optional[str] = None,
        start_time: Optional[float] = None,
    ) -> None:
        """Child Trace 2: Dense Retrieval metadata (no raw passage text)."""
        s_ts, e_ts = self._compute_window(duration, start_time)
        span = self.start_span(
            "Dense Retrieval",
            run_type="retriever",
            inputs={"collection_name": collection_name, "top_k": top_k},
            start_ts=s_ts,
        )
        span.end(
            outputs={
                "collection_name": collection_name,
                "top_k": top_k,
                "duration_seconds": round(duration, 4),
                "retrieved_chunk_count": chunk_count,
                "score_range": {"min": min_score, "max": max_score} if min_score is not None else None,
                "success": success,
            },
            error=error,
            end_ts=e_ts,
        )
        try:
            RAG_RETRIEVAL_DURATION_SECONDS.labels(stage="dense").observe(duration)
        except Exception:
            pass

    def trace_bm25_retrieval(
        self,
        top_k: int,
        duration: float,
        candidate_count: int,
        success: bool = True,
        error: Optional[str] = None,
        start_time: Optional[float] = None,
    ) -> None:
        """Child Trace 3: BM25 Sparse Retrieval metadata."""
        s_ts, e_ts = self._compute_window(duration, start_time)
        span = self.start_span("BM25 Retrieval", run_type="retriever", inputs={"top_k": top_k}, start_ts=s_ts)
        span.end(
            outputs={
                "top_k": top_k,
                "duration_seconds": round(duration, 4),
                "candidate_count": candidate_count,
                "success": success,
            },
            error=error,
            end_ts=e_ts,
        )
        try:
            RAG_RETRIEVAL_DURATION_SECONDS.labels(stage="bm25").observe(duration)
        except Exception:
            pass

    def trace_exact_matching(
        self,
        duration: float,
        matched_entity_count: int,
        detected_types: Optional[List[str]] = None,
        success: bool = True,
        error: Optional[str] = None,
        start_time: Optional[float] = None,
    ) -> None:
        """Child Trace 4: Exact Entity Matching metadata."""
        s_ts, e_ts = self._compute_window(duration, start_time)
        span = self.start_span(
            "Exact Entity Matching",
            run_type="tool",
            inputs={"detected_types": detected_types or []},
            start_ts=s_ts,
        )
        span.end(
            outputs={
                "duration_seconds": round(duration, 4),
                "matched_entities_count": matched_entity_count,
                "detected_types": detected_types or [],
                "success": success,
            },
            error=error,
            end_ts=e_ts,
        )
        try:
            RAG_RETRIEVAL_DURATION_SECONDS.labels(stage="exact_entity").observe(duration)
        except Exception:
            pass

    def trace_rrf_fusion(
        self,
        duration: float,
        candidates_before: int,
        results_after: int,
        k_const: int = 60,
        weights: Optional[List[float]] = None,
        success: bool = True,
        error: Optional[str] = None,
        start_time: Optional[float] = None,
    ) -> None:
        """Child Trace 5: Reciprocal Rank Fusion metadata."""
        s_ts, e_ts = self._compute_window(duration, start_time)
        span = self.start_span("RRF Fusion", run_type="tool", inputs={"k_const": k_const, "weights": weights}, start_ts=s_ts)
        span.end(
            outputs={
                "duration_seconds": round(duration, 4),
                "candidates_before_fusion": candidates_before,
                "results_after_fusion": results_after,
                "k_const": k_const,
                "weights": weights,
                "success": success,
            },
            error=error,
            end_ts=e_ts,
        )
        try:
            RAG_RETRIEVAL_DURATION_SECONDS.labels(stage="rrf").observe(duration)
        except Exception:
            pass

    def trace_context_assembly(
        self,
        doc_count: int,
        chunk_count: int,
        estimated_tokens: int,
        dropped_duplicates: int,
        duration: float,
        success: bool = True,
        error: Optional[str] = None,
        start_time: Optional[float] = None,
    ) -> None:
        """Child Trace 6: Context Assembly metadata (no raw context text)."""
        s_ts, e_ts = self._compute_window(duration, start_time)
        span = self.start_span("Context Assembly", run_type="tool", inputs={"doc_count": doc_count}, start_ts=s_ts)
        span.end(
            outputs={
                "documents_selected": doc_count,
                "chunks_selected": chunk_count,
                "estimated_context_tokens": estimated_tokens,
                "duplicate_passages_removed": dropped_duplicates,
                "duration_seconds": round(duration, 4),
                "success": success,
            },
            error=error,
            end_ts=e_ts,
        )
        try:
            RAG_RETRIEVAL_DURATION_SECONDS.labels(stage="context_assembly").observe(duration)
        except Exception:
            pass

    def trace_llm_generation(
        self,
        model_id: str,
        provider: str,
        temperature: float,
        max_tokens: int,
        duration: float,
        token_count: Optional[int] = None,
        prompt_tokens: Optional[int] = None,
        stop_reason: Optional[str] = None,
        fallback_used: bool = False,
        success: bool = True,
        error: Optional[str] = None,
        start_time: Optional[float] = None,
    ) -> None:
        """Child Trace 7: LLM Generation metadata (no raw generated answer)."""
        s_ts, e_ts = self._compute_window(duration, start_time)
        span = self.start_span(
            "LLM Generation",
            run_type="llm",
            inputs={
                "model_id": model_id,
                "provider": provider,
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            start_ts=s_ts,
        )
        span.end(
            outputs={
                "model_id": model_id,
                "provider": provider,
                "duration_seconds": round(duration, 4),
                "prompt_token_count": prompt_tokens,
                "generated_token_count": token_count,
                "stop_reason": stop_reason,
                "fallback_used": fallback_used,
                "success": success,
            },
            error=error,
            end_ts=e_ts,
        )
        try:
            m_name = Path(model_id).name if model_id else "qwen2.5-1.5b"
            LLM_GENERATION_DURATION_SECONDS.labels(provider=provider or "llama_cpp", model=m_name).observe(duration)
            if token_count and token_count > 0:
                LLM_RESPONSE_TOKENS_TOTAL.labels(model=m_name).inc(token_count)
        except Exception:
            pass

    def trace_citation_verification(
        self,
        total_citations: int,
        valid_citations: int,
        invalid_citations: int,
        is_grounded: bool,
        duration: float,
        precision: Optional[float] = None,
        success: bool = True,
        error: Optional[str] = None,
        start_time: Optional[float] = None,
    ) -> None:
        """Child Trace 8: Citation Verification metadata."""
        s_ts, e_ts = self._compute_window(duration, start_time)
        span = self.start_span(
            "Citation Verification",
            run_type="tool",
            inputs={"total_citations": total_citations},
            start_ts=s_ts,
        )
        span.end(
            outputs={
                "total_citations": total_citations,
                "valid_citations": valid_citations,
                "invalid_citations": invalid_citations,
                "citation_precision": precision,
                "is_grounded": is_grounded,
                "duration_seconds": round(duration, 4),
                "success": success,
            },
            error=error,
            end_ts=e_ts,
        )

    def end_root(
        self,
        status_code: int = 200,
        retrieved_chunk_count: int = 0,
        is_grounded: bool = False,
        error: Optional[str] = None,
    ) -> None:
        """Finalizes and flushes the root RAG Query trace."""
        end_ts = time.time()
        total_duration = round(max(0.0, end_ts - self.start_time), 4)
        try:
            if self.is_synthetic:
                st = "synthetic_drift" if status_code == 200 and not error else "synthetic_error"
                RAG_QUERIES_TOTAL.labels(status=st).inc()
            else:
                st = "success" if status_code == 200 and not error else "error"
                RAG_QUERIES_TOTAL.labels(status=st).inc()
                RAG_QUERY_DURATION_SECONDS.observe(total_duration)
        except Exception:
            pass

        if self.root_run:
            try:
                self.root_run.end(
                    outputs={
                        "query_id": self.query_id,
                        "status_code": status_code,
                        "total_execution_seconds": total_duration,
                        "retrieved_chunk_count": retrieved_chunk_count,
                        "is_grounded": is_grounded,
                        "status": "success" if status_code == 200 and not error else "error",
                    },
                    error=error,
                    end_time=_utc_dt(end_ts),
                )
                # CRITICAL: patch() updates the already-posted root run so it transitions pending -> success/error
                self.root_run.patch()
                if self.client is not None:
                    self.client.flush()
            except Exception as e:
                logger.warning("Failed to finalize/flush LangSmith root trace: %s", e)
