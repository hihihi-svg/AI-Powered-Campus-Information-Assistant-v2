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

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.retrieval.hybrid import HybridRetriever
from src.generation.generator import LLMAnswerGenerator
from src.generation.providers.llama_cpp_provider import LlamaCppProvider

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
    query: str = Field(..., min_length=2, max_length=1000, description="The user query about RVCE campus.")
    top_k: int = Field(default=5, ge=1, le=20, description="Number of context chunks to retrieve.")
    alpha: float = Field(default=0.5, ge=0.0, le=1.0, description="Dense vs sparse weighting (0.5 for RRF).")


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
    model: str = ""
    provider: str = ""
    latency_seconds: float = 0.0


class HealthResponse(BaseModel):
    status: str
    model_loaded: bool
    model_path: str
    qdrant_points: int
    collection_name: str


@app.on_event("startup")
def startup_event():
    """Pre-warm retriever and model on startup."""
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
def query_campus(req: QueryRequest):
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

    # Acquire inference semaphore with bounded queue timeout to prevent CPU thrashing
    acquired = _INFERENCE_SEMAPHORE.acquire(timeout=_SEMAPHORE_TIMEOUT_SECONDS)
    if not acquired:
        logger.warning("Inference capacity busy; rejecting concurrent query: %r", req.query)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="The campus assistant is currently processing another query. Please wait a few seconds and try again.",
        )

    try:
        # 1. Retrieve hybrid chunks
        try:
            retrieved_chunks = retriever.retrieve(query=req.query, top_k=req.top_k)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Retrieval failed: {e}",
            )

        # 2. Generate grounded answer
        try:
            gen_result = generator.generate_answer(
                query=req.query,
                retrieved_chunks=retrieved_chunks,
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"LLM Generation failed: {e}",
            )

        total_latency = time.time() - start_time
        doc_ids = []
        for c in retrieved_chunks:
            chunk_data = c.get("chunk", {})
            did = chunk_data.get("document_id") or c.get("document_id") or c.get("doc_id")
            if did and did not in doc_ids:
                doc_ids.append(did)

        val_meta = gen_result.get("citation_validation", {})
        gen_meta = gen_result.get("generation_metadata", {})
        precision_val = val_meta.get("precision")
        citation_precision = round(precision_val, 3) if precision_val is not None else None

        return QueryResponse(
            query=req.query,
            answer=gen_result.get("answer", ""),
            is_grounded=gen_result.get("is_grounded", False),
            citation_precision=citation_precision,
            citations=gen_result.get("citations", []),
            verified_citations=val_meta.get("verified_citations", []),
            unverified_citations=val_meta.get("unverified_citations", []),
            retrieved_chunk_count=len(retrieved_chunks),
            retrieved_doc_ids=doc_ids,
            model=str(gen_meta.get("model", "")),
            provider=str(gen_meta.get("provider", "")),
            latency_seconds=round(total_latency, 3),
        )
    finally:
        _INFERENCE_SEMAPHORE.release()
