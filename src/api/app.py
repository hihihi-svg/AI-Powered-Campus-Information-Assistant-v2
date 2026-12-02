"""FastAPI application for RVCE Campus Information Assistant.

Provides production REST API endpoints for:
- Health and model readiness checks
- Grounded RAG query answering over hybrid Qdrant + BM25 retrieval
- Direct local LLM inference via GGUF / llama.cpp
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any, Optional
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.retrieval.hybrid import HybridRetriever
from src.generation.generator import LLMAnswerGenerator
from src.generation.providers.llama_cpp_provider import LlamaCppProvider
from src.monitoring.langsmith_tracer import RAGTracer
from src.monitoring.drift import (
    get_drift_monitor,
    extract_query_features,
    run_drift_simulation,
)
from src.monitoring.metrics import (
    HTTP_REQUESTS_TOTAL,
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_IN_PROGRESS,
    HTTP_CLIENT_ERRORS_TOTAL,
    HTTP_SERVER_ERRORS_TOTAL,
    BACKEND_EXCEPTIONS_TOTAL,
    RAG_QUERIES_TOTAL,
    RAG_RETRIEVAL_EMPTY_TOTAL,
    RAG_GENERATION_ERRORS_TOTAL,
    RAG_RETRIEVAL_ERRORS_TOTAL,
    RAG_PIPELINE_ERRORS_TOTAL,
    LLM_TIMEOUT_ERRORS_TOTAL,
    RAG_INFERENCES_IN_PROGRESS,
    RAG_RETRIEVED_CHUNKS_TOTAL,
    RAG_CHUNKS_PER_QUERY,
    LLM_RESPONSE_CHARS,
    RAG_QUALITY_GROUNDED_RESPONSES_TOTAL,
    RAG_QUALITY_CITATION_PRECISION_LAST,
    DPDP_GOVERNANCE_API_FAILURES_TOTAL,
    prime_error_metrics,
    get_metrics_payload,
)
from src.monitoring.drift_sim_metrics import (
    prime_drift_simulation_metrics,
    record_drift_simulation_payload,
)
from src.governance import governance_router, init_governance_db

logger = logging.getLogger("rvce_api")
logging.basicConfig(level=logging.INFO)

# Inference concurrency semaphore and health cache
_INFERENCE_SEMAPHORE = threading.Semaphore(1)
_SEMAPHORE_TIMEOUT_SECONDS = float(os.getenv("INFERENCE_QUEUE_TIMEOUT", "5.0"))
_cached_points_info: tuple[float, int] = (0.0, 0)

app = FastAPI(
    title="RVCE Campus Information Assistant API",
    description="Production RAG API combining Qdrant dense vectors, BM25 sparse search, and local Qwen 2.5 GGUF generation.",
    version="1.0.0",
)

# Enable CORS for all local web clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def prometheus_http_middleware(request: Request, call_next):
    """Measures HTTP request latency, status codes, and active in-flight counts."""
    path = request.url.path
    if path == "/":
        endpoint = "/"
    elif path.startswith("/query"):
        endpoint = "/query"
    elif path.startswith("/retrieve"):
        endpoint = "/retrieve"
    elif path.startswith("/health"):
        endpoint = "/health"
    elif path.startswith("/metrics"):
        endpoint = "/metrics"
    elif path.startswith("/drift"):
        endpoint = "/drift"
    elif path.startswith("/governance"):
        endpoint = "/governance"
    elif path.startswith("/docs") or path.startswith("/redoc") or path.startswith("/openapi"):
        endpoint = "/docs"
    elif path.startswith("/static"):
        endpoint = "/static"
    else:
        endpoint = "other"

    method = request.method
    HTTP_REQUESTS_IN_PROGRESS.labels(method=method, endpoint=endpoint).inc()
    t0 = time.time()
    try:
        response = await call_next(request)
        elapsed = time.time() - t0
        status_code = str(response.status_code)
        HTTP_REQUESTS_TOTAL.labels(method=method, endpoint=endpoint, status=status_code).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(method=method, endpoint=endpoint).observe(elapsed)
        if 400 <= response.status_code < 500:
            HTTP_CLIENT_ERRORS_TOTAL.labels(endpoint=endpoint, status=status_code).inc()
            if response.status_code == 422:
                BACKEND_EXCEPTIONS_TOTAL.labels(endpoint=endpoint, exception_type="validation_error").inc()
            else:
                BACKEND_EXCEPTIONS_TOTAL.labels(endpoint=endpoint, exception_type="http_exception").inc()
        elif response.status_code >= 500:
            HTTP_SERVER_ERRORS_TOTAL.labels(endpoint=endpoint, status=status_code).inc()
            BACKEND_EXCEPTIONS_TOTAL.labels(endpoint=endpoint, exception_type="runtime_error").inc()
        if endpoint == "/governance" and response.status_code >= 400:
            DPDP_GOVERNANCE_API_FAILURES_TOTAL.labels(status_code=status_code).inc()
        return response
    except Exception as exc:
        elapsed = time.time() - t0
        HTTP_REQUESTS_TOTAL.labels(method=method, endpoint=endpoint, status="500").inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(method=method, endpoint=endpoint).observe(elapsed)
        HTTP_SERVER_ERRORS_TOTAL.labels(endpoint=endpoint, status="500").inc()
        BACKEND_EXCEPTIONS_TOTAL.labels(endpoint=endpoint, exception_type="unhandled_exception").inc()
        if endpoint == "/governance":
            DPDP_GOVERNANCE_API_FAILURES_TOTAL.labels(status_code="500").inc()
        raise exc
    finally:
        HTTP_REQUESTS_IN_PROGRESS.labels(method=method, endpoint=endpoint).dec()


# Register DPDP Privacy & Governance Router
app.include_router(governance_router)


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    """Exposes official Prometheus metrics for infrastructure and application scraping."""
    payload, content_type = get_metrics_payload()
    return Response(content=payload, media_type=content_type)

# Serve static frontend if directory exists
static_dir = Path("static")
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

@app.get("/", include_in_schema=False)
def serve_index():
    index_file = Path("static/index.html")
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "RVCE Campus Information Assistant API is running. Visit /docs for OpenAPI specifications."}

# Global singleton references
_retriever: Optional[HybridRetriever] = None
_generator: Optional[LLMAnswerGenerator] = None


def get_retriever() -> HybridRetriever:
    global _retriever
    if _retriever is None:
        logger.info("Initializing HybridRetriever for FastAPI...")
        _retriever = HybridRetriever()
    return _retriever


def get_generator() -> LLMAnswerGenerator:
    global _generator
    if _generator is None:
        logger.info("Initializing LLMAnswerGenerator with llama_cpp provider...")
        _generator = LLMAnswerGenerator(
            provider="llama_cpp",
            model_path="models/qwen2.5-1.5b-instruct-q4_k_m.gguf",
            context_length=4096,
            temperature=0.1,
            max_tokens=512,
            allow_fallback=False,
        )
    return _generator


# Request / Response Schemas
class QueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000, description="The user query about RVCE campus.")
    top_k: int = Field(default=5, ge=1, le=20, description="Number of context chunks to retrieve.")
    alpha: float = Field(default=0.5, ge=0.0, le=1.0, description="Dense vs sparse weighting (0.5 for RRF).")
    include_context: bool = Field(default=False, description="Whether to include raw retrieved chunk texts in the response for evaluation/auditing.")
    skip_drift_monitoring: bool = Field(default=False, description="When true, skips production River drift observation to avoid contaminating baseline during benchmark runs.")
    traffic_type: str = Field(default="production", description="Traffic classification tag: production, benchmark, baseline, normal_replay, drift_simulation.")
    benchmark_run_id: Optional[str] = Field(default=None, description="Optional benchmark run identifier for traceability.")
    drift_batch_id: Optional[str] = Field(default=None, description="Optional drift pipeline batch identifier for traceability.")
    is_synthetic: bool = Field(default=False, description="Whether the query is a synthetic simulation query.")
    dataset_version: Optional[str] = Field(default=None, description="Dataset version tag for traceability.")
    drift_simulation: bool = Field(default=False, description="True when submitted by the Phase 3 synthetic drift worker.")
    drift_type: Optional[str] = Field(default=None, description="Bounded Phase 3 drift category (e.g., language, semantic, topic).")
    drift_stage: Optional[str] = Field(default=None, description="Bounded Phase 3 stage (stage_1_normal .. stage_5_combined).")
    drift_severity: Optional[str] = Field(default=None, description="Bounded severity level (baseline, mild, moderate, severe).")
    simulation_cycle: Optional[int] = Field(default=None, description="Synthetic drift simulation cycle number.")
    question_id: Optional[str] = Field(default=None, description="Reproducible drift bank question ID (no PII).")


class CitationDetail(BaseModel):
    citation: str
    verified: bool


class QueryResponse(BaseModel):
    query: str
    answer: str
    is_grounded: bool
    citation_precision: Optional[float] = None
    citations: list[str] = []
    verified_citations: list[str] = []
    unverified_citations: list[str] = []
    retrieved_chunk_count: int = 0
    retrieved_doc_ids: list[str] = []
    retrieved_chunk_ids: list[str] = []
    retrieval_context: list[str] = []
    retrieval_scores: list[float] = []
    model: str = ""
    provider: str = ""
    latency_seconds: float = 0.0
    retrieval_latency_seconds: float = 0.0
    generation_latency_seconds: float = 0.0
    traffic_type: str = "production"


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000, description="Query for hybrid RAG retrieval.")
    top_k: int = Field(default=5, ge=1, le=20, description="Number of context chunks to retrieve.")
    include_context: bool = Field(default=True, description="Include chunk text excerpts.")
    traffic_type: str = Field(default="retrieval_audit", description="Traffic tag for traceability.")
    is_synthetic: bool = Field(default=False, description="Whether query is synthetic.")


class RetrieveResponse(BaseModel):
    query: str
    retrieved_chunk_count: int = 0
    retrieved_chunk_ids: list[str] = []
    retrieved_doc_ids: list[str] = []
    retrieval_context: list[str] = []
    chunks: list[dict[str, Any]] = []
    retrieval_latency_seconds: float = 0.0
    traffic_type: str = "retrieval_audit"
    is_synthetic: bool = False


class HealthResponse(BaseModel):
    status: str
    model_loaded: bool
    model_path: str
    qdrant_points: int
    collection_name: str


# Prime bounded error metrics at import so Prometheus / TestClient never miss zero-series
prime_error_metrics()


@app.on_event("startup")
def startup_event():
    """Pre-warm retriever, model, drift monitor, and DPDP governance database on startup."""
    prime_error_metrics()
    try:
        init_governance_db()
        logger.info("DPDP Governance SQLite database initialized.")
    except Exception as e:
        logger.warning("DPDP Governance DB init warning: %s", e)
    try:
        monitor = get_drift_monitor()
        logger.info(
            "River drift monitor initialized (%d features monitored).",
            monitor.get_status().get("total_monitored_features", 0),
        )
    except Exception as e:
        logger.warning("River drift monitor init warning: %s", e)
    try:
        retriever = get_retriever()
        generator = get_generator()
        logger.info("Startup complete. Retriever points: %s", retriever.vector_store.count())
    except Exception as e:
        logger.warning("Startup pre-warming warning: %s", e)


@app.get("/health", response_model=HealthResponse)
def health():
    """Health check endpoint reporting model and vector index readiness."""
    global _cached_points_info
    now = time.time()
    points = 0
    if now - _cached_points_info[0] < 60.0 and _cached_points_info[1] > 0:
        points = _cached_points_info[1]
    else:
        try:
            retriever = get_retriever()
            points = retriever.vector_store.count()
            _cached_points_info = (now, points)
        except Exception:
            points = _cached_points_info[1] if _cached_points_info[1] > 0 else 0

    model_path = Path("models/qwen2.5-1.5b-instruct-q4_k_m.gguf")
    model_exists = model_path.exists() and model_path.stat().st_size > 10_000_000

    return HealthResponse(
        status="healthy" if model_exists and points > 0 else "degraded",
        model_loaded=model_exists,
        model_path=str(model_path),
        qdrant_points=points,
        collection_name="rvce_campus_knowledge",
    )


@app.post("/query", response_model=QueryResponse)
def query_campus(req: QueryRequest, request: Request, response: Response):
    """End-to-end RAG execution: hybrid retrieval -> context assembly -> local GGUF generation -> citation validation."""
    start_time = time.time()
    try:
        retriever = get_retriever()
        generator = get_generator()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Pipeline initialization failed: {e}",
        )

    # Acquire inference semaphore BEFORE starting LangSmith root trace so rejected_busy (429)
    # requests do not create orphan pending traces or double-count rag_queries_total{status="error"}.
    acquired = _INFERENCE_SEMAPHORE.acquire(timeout=_SEMAPHORE_TIMEOUT_SECONDS)
    if not acquired:
        logger.warning("Inference capacity busy; rejecting concurrent query")
        RAG_QUERIES_TOTAL.labels(status="rejected_busy").inc()
        RAG_GENERATION_ERRORS_TOTAL.labels(error_type="rejected_busy").inc()
        RAG_PIPELINE_ERRORS_TOTAL.labels(stage="concurrency", error_type="rejected_busy").inc()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="The campus assistant is currently processing another query. Please wait a few seconds and try again.",
        )

    # Initialize LangSmith RAG Tracer for accepted query (DPDP privacy-safe, no raw query text)
    incoming_req_id = (request.headers.get("X-Request-ID") or "").strip() or None
    trace_extra_meta: dict[str, Any] = {}
    trace_tags: list[str] = []
    if req.drift_simulation:
        trace_extra_meta = {
            "drift_simulation": True,
            "drift_type": req.drift_type or "unknown",
            "drift_stage": req.drift_stage or "unknown",
            "drift_severity": req.drift_severity or "unknown",
            "simulation_cycle": req.simulation_cycle or 1,
            "question_id": req.question_id or "unknown",
        }
        trace_tags = [
            "drift_simulation",
            f"drift_type:{req.drift_type or 'unknown'}",
            f"drift_stage:{req.drift_stage or 'unknown'}",
        ]
    tracer = RAGTracer(
        query_id=incoming_req_id,
        query_category=req.traffic_type,
        retrieval_config={
            "top_k": req.top_k,
            "alpha": req.alpha,
        },
        extra_metadata=trace_extra_meta,
        tags=trace_tags,
        is_synthetic=bool(req.drift_simulation),
    )
    response.headers["X-Request-ID"] = tracer.query_id
    if tracer.trace_id:
        response.headers["X-Trace-ID"] = tracer.trace_id

    RAG_INFERENCES_IN_PROGRESS.inc()
    try:
        # 1. Retrieve hybrid chunks
        t_ret_start = time.time()
        try:
            retrieved_chunks = retriever.retrieve(query=req.query, top_k=req.top_k, tracer=tracer)
            retrieval_latency = time.time() - t_ret_start
            RAG_RETRIEVED_CHUNKS_TOTAL.inc(len(retrieved_chunks))
            RAG_CHUNKS_PER_QUERY.observe(len(retrieved_chunks))
            if len(retrieved_chunks) == 0:
                RAG_RETRIEVAL_EMPTY_TOTAL.inc()
        except Exception as e:
            RAG_GENERATION_ERRORS_TOTAL.labels(error_type="retrieval_failed").inc()
            RAG_RETRIEVAL_ERRORS_TOTAL.labels(stage="retrieval").inc()
            RAG_PIPELINE_ERRORS_TOTAL.labels(stage="retrieval", error_type="retrieval_failed").inc()
            tracer.end_root(status_code=500, error=f"Retrieval failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Retrieval failed: {e}",
            )

        # 2. Generate grounded answer
        t_gen_start = time.time()
        try:
            gen_result = generator.generate_answer(
                query=req.query,
                retrieved_chunks=retrieved_chunks,
                tracer=tracer,
            )
            generation_latency = time.time() - t_gen_start
            answer_text = gen_result.get("answer", "")
            LLM_RESPONSE_CHARS.observe(len(answer_text))
        except Exception as e:
            is_timeout = isinstance(e, TimeoutError) or "timeout" in str(e).lower()
            err_kind = "llm_timeout" if is_timeout else "generation_failed"
            if is_timeout:
                LLM_TIMEOUT_ERRORS_TOTAL.labels(provider="llama_cpp").inc()
            RAG_GENERATION_ERRORS_TOTAL.labels(error_type=err_kind).inc()
            RAG_PIPELINE_ERRORS_TOTAL.labels(stage="generation", error_type=err_kind).inc()
            tracer.end_root(status_code=500, error=f"LLM Generation failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"LLM Generation failed: {e}",
            )

        total_latency = time.time() - start_time
        doc_ids = []
        chunk_ids = []
        retrieval_contexts = []
        retrieval_scores = []
        for c in retrieved_chunks:
            chunk_data = c.get("chunk", {})
            did = chunk_data.get("document_id") or c.get("document_id") or c.get("doc_id")
            if did and did not in doc_ids:
                doc_ids.append(did)
            cid = chunk_data.get("chunk_id") or c.get("chunk_id")
            if cid and cid not in chunk_ids:
                chunk_ids.append(cid)
            sc = c.get("rrf_score", c.get("score"))
            if sc is not None:
                retrieval_scores.append(round(float(sc), 6))
            if req.include_context:
                ctx_body = (chunk_data.get("content") or chunk_data.get("text") or c.get("content") or c.get("text") or "").strip()
                if ctx_body:
                    retrieval_contexts.append(ctx_body)

        val_meta = gen_result.get("citation_validation", {})
        gen_meta = gen_result.get("generation_metadata", {})
        precision_val = val_meta.get("precision")
        citation_precision = round(precision_val, 3) if precision_val is not None else None
        is_grounded = gen_result.get("is_grounded", False)

        # Update live quality feedback metrics (Section K)
        try:
            RAG_QUALITY_GROUNDED_RESPONSES_TOTAL.labels(
                grounded="true" if is_grounded else "false"
            ).inc()
            if citation_precision is not None:
                RAG_QUALITY_CITATION_PRECISION_LAST.set(float(citation_precision))
        except Exception:
            pass

        tracer.end_root(
            status_code=200,
            retrieved_chunk_count=len(retrieved_chunks),
            is_grounded=is_grounded,
        )

        # 3. Privacy-Preserving River Online Drift Monitoring (Phase 3 MLOps)
        # Guard against contaminating production drift baseline during benchmark evaluations.
        if not req.skip_drift_monitoring and req.traffic_type != "benchmark":
            try:
                drift_monitor = get_drift_monitor()
                obs_features = extract_query_features(
                    query=req.query,
                    retrieved_contexts=retrieved_chunks,
                    timings={
                        "retrieval_latency_seconds": float(retrieval_latency),
                        "context_assembly_latency_seconds": float(gen_meta.get("context_latency_seconds", 0.0)),
                        "llm_generation_latency_seconds": float(generation_latency),
                        "total_query_latency_seconds": float(total_latency),
                    },
                )
                drift_monitor.observe(obs_features, is_simulated=bool(req.is_synthetic))
            except Exception as drift_err:
                logger.warning("River drift observation warning: %s", drift_err)

        return QueryResponse(
            query=req.query,
            answer=gen_result.get("answer", ""),
            is_grounded=is_grounded,
            citation_precision=citation_precision,
            citations=gen_result.get("citations", []),
            verified_citations=val_meta.get("verified_citations", []),
            unverified_citations=val_meta.get("unverified_citations", []),
            retrieved_chunk_count=len(retrieved_chunks),
            retrieved_doc_ids=doc_ids,
            retrieved_chunk_ids=chunk_ids,
            retrieval_context=retrieval_contexts,
            retrieval_scores=retrieval_scores,
            model=str(gen_meta.get("model_name") or gen_meta.get("model") or ""),
            provider=str(gen_meta.get("provider", "")),
            latency_seconds=round(total_latency, 3),
            retrieval_latency_seconds=round(retrieval_latency, 4),
            generation_latency_seconds=round(generation_latency, 4),
            traffic_type=req.traffic_type,
        )
    finally:
        RAG_INFERENCES_IN_PROGRESS.dec()
        _INFERENCE_SEMAPHORE.release()


@app.post("/retrieve", response_model=RetrieveResponse)
def retrieve_campus_chunks(req: RetrieveRequest):
    """Runs live hybrid retrieval (Qdrant dense + BM25 + exact entity + RRF) without LLM generation."""
    t0 = time.time()
    try:
        retriever = get_retriever()
    except Exception as e:
        RAG_GENERATION_ERRORS_TOTAL.labels(error_type="retrieval_error").inc()
        RAG_RETRIEVAL_ERRORS_TOTAL.labels(stage="hybrid_init").inc()
        RAG_PIPELINE_ERRORS_TOTAL.labels(stage="retrieval", error_type="retriever_init_error").inc()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Retriever initialization failed: {e}",
        )

    try:
        retrieved_chunks = retriever.retrieve(query=req.query, top_k=req.top_k)
        elapsed = time.time() - t0
    except Exception as e:
        RAG_GENERATION_ERRORS_TOTAL.labels(error_type="retrieval_error").inc()
        RAG_RETRIEVAL_ERRORS_TOTAL.labels(stage="hybrid").inc()
        RAG_PIPELINE_ERRORS_TOTAL.labels(stage="retrieval", error_type="retrieval_error").inc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Retrieval failed: {e}",
        )

    doc_ids: list[str] = []
    chunk_ids: list[str] = []
    contexts: list[str] = []
    compact_chunks: list[dict[str, Any]] = []

    for c in retrieved_chunks:
        chunk_data = c.get("chunk", {})
        did = chunk_data.get("document_id") or c.get("document_id") or c.get("doc_id")
        cid = chunk_data.get("chunk_id") or c.get("chunk_id")
        body = (chunk_data.get("content") or chunk_data.get("text") or c.get("content") or c.get("text") or "").strip()
        if did and did not in doc_ids:
            doc_ids.append(did)
        if cid and cid not in chunk_ids:
            chunk_ids.append(cid)
        if req.include_context and body:
            contexts.append(body)
        compact_chunks.append(
            {
                "chunk_id": cid or "",
                "document_id": did or "",
                "score": float(c.get("rrf_score", c.get("score", 0.0)) or 0.0),
                "text": body[:500] if req.include_context else "",
            }
        )

    return RetrieveResponse(
        query=req.query,
        retrieved_chunk_count=len(retrieved_chunks),
        retrieved_chunk_ids=chunk_ids,
        retrieved_doc_ids=doc_ids,
        retrieval_context=contexts,
        chunks=compact_chunks,
        retrieval_latency_seconds=round(elapsed, 4),
        traffic_type=req.traffic_type,
        is_synthetic=req.is_synthetic,
    )


# ==============================================================================
# River Online Drift Detection API Endpoints (Phase 3 MLOps)
# ==============================================================================

class DriftSimulationRequest(BaseModel):
    scenario: str = Field(
        default="query_length_drift",
        description="Drift scenario: query_length_drift, latency_spike_drift, retrieval_chunks_drift, entity_count_drift, no_drift_normal"
    )
    warmup_steps: int = Field(default=30, ge=5, le=200, description="Baseline warmup observation count")
    drift_steps: int = Field(default=40, ge=5, le=200, description="Shift observation count")
    experiment_id: Optional[str] = Field(default=None, description="Custom identifier for evaluation tracking")


class DriftResetRequest(BaseModel):
    confirm: bool = Field(..., description="Confirmation flag to prevent accidental reset")


class DriftObserveRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000, description="Campus query evaluated through live hybrid retrieval and River detectors.")
    top_k: int = Field(default=5, ge=1, le=20, description="Number of hybrid retrieval chunks.")
    is_simulated: bool = Field(default=False, description="True for synthetic shifted queries; False for verified baseline/replay queries.")
    experiment_id: Optional[str] = Field(default=None, description="Unique experiment run ID for traceability.")
    phase: Optional[str] = Field(default=None, description="Experiment phase: baseline, normal_replay, drift_simulation.")


@app.get("/drift/status")
def drift_status():
    """Returns current operational status of all River online drift detectors (ADWIN & KSWIN)."""
    monitor = get_drift_monitor()
    return monitor.get_status()


@app.get("/drift/events")
def drift_events(limit: int = 50):
    """Returns recent statistical drift events flagged across monitored RAG features."""
    monitor = get_drift_monitor()
    return {"events": monitor.get_recent_events(limit=limit)}


@app.get("/drift/metrics")
def drift_metrics_summary():
    """Returns aggregated drift telemetry and feature statistics."""
    monitor = get_drift_monitor()
    status_data = monitor.get_status()
    return {
        "timestamp": status_data["timestamp"],
        "total_monitored_features": status_data["total_monitored_features"],
        "total_drift_events": status_data["total_drift_events"],
        "features": {
            feat: {
                "detector": data["detector"],
                "status": data["status"],
                "observations": data["observations"],
                "drift_count": data["drift_count"],
                "last_value": data["last_value"],
                "last_drift_timestamp": data["last_drift_timestamp"],
                "last_drift_observation": data.get("last_drift_observation"),
            }
            for feat, data in status_data["features"].items()
        },
    }


@app.post("/drift/reset")
def drift_reset(req: DriftResetRequest):
    """Resets River drift detectors and clears state files (requires confirm=true)."""
    if not req.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Must provide confirm=true to reset drift detectors"
        )
    monitor = get_drift_monitor()
    monitor.reset()
    return {"message": "River drift detectors reset successfully"}


@app.post("/drift/observe")
def drift_observe(req: DriftObserveRequest):
    """Runs live hybrid retrieval and updates the in-process River ADWIN/KSWIN detectors and Prometheus metrics."""
    t0 = time.time()
    try:
        retriever = get_retriever()
        retrieved_chunks = retriever.retrieve(query=req.query, top_k=req.top_k)
        ret_latency = time.time() - t0
    except Exception as e:
        RAG_GENERATION_ERRORS_TOTAL.labels(error_type="retrieval_error").inc()
        RAG_RETRIEVAL_ERRORS_TOTAL.labels(stage="hybrid").inc()
        RAG_PIPELINE_ERRORS_TOTAL.labels(stage="retrieval", error_type="retrieval_error").inc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Hybrid retrieval failed during drift observation: {e}",
        )

    features = extract_query_features(
        query=req.query,
        retrieved_contexts=retrieved_chunks,
        timings={
            "retrieval_latency_seconds": ret_latency,
            "context_assembly_latency_seconds": 0.0,
            "llm_generation_latency_seconds": 0.0,
            "total_query_latency_seconds": ret_latency,
        },
    )
    monitor = get_drift_monitor()
    triggered_events = monitor.observe(
        features=features,
        is_simulated=req.is_simulated,
        experiment_id=req.experiment_id,
        phase=req.phase,
    )
    return {
        "experiment_id": req.experiment_id,
        "phase": req.phase,
        "is_simulated": req.is_simulated,
        "retrieved_chunk_count": len(retrieved_chunks),
        "retrieval_latency_seconds": round(ret_latency, 4),
        "features": features,
        "drift_events": triggered_events,
    }


@app.post("/drift/simulation")
def drift_simulation(req: DriftSimulationRequest):
    """Executes a controlled online stream simulation to validate ADWIN/KSWIN detection."""
    monitor = get_drift_monitor()
    try:
        result = run_drift_simulation(
            monitor=monitor,
            scenario=req.scenario,
            warmup_steps=req.warmup_steps,
            drift_steps=req.drift_steps,
            experiment_id=req.experiment_id,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


class DriftEmbedRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)


@app.post("/drift/simulation/embed")
def drift_simulation_embed(req: DriftEmbedRequest):
    """Computes query embedding using the existing loaded BAAI/bge-small-en-v1.5 engine (zero duplicate RAM)."""
    try:
        retriever = get_retriever()
        vec = retriever.embedder.embed_text(req.query)
        return {"dim": len(vec), "model": retriever.embedder.model_name, "embedding": [float(x) for x in vec]}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Embedding failed: {e}")


@app.post("/drift/simulation/record")
def drift_simulation_record(payload: dict[str, Any]):
    """Records bounded, zero-PII Phase 3 synthetic drift simulation metrics into the backend Prometheus registry."""
    try:
        record_drift_simulation_payload(payload)
        return {"status": "recorded"}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Metric record failed: {e}")


# Prime Phase 3 drift simulation metrics at import so Prometheus series exist immediately
try:
    prime_drift_simulation_metrics()
except Exception:
    pass

