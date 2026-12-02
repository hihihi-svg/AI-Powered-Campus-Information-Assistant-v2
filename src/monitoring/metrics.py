"""
Prometheus Metrics Instrumentation for RVCE Campus Information Assistant.
Phase 3 MLOps Pipeline Integration.

Exposes:
  - HTTP request counts, status codes, and latency distributions.
  - End-to-end RAG query execution duration, throughput, and error rates.
  - Hybrid retrieval sub-stage latencies (Dense, BM25, Exact Entity, RRF, Context Assembly).
  - LLM inference latency, generation errors, and response tokens.
  - Process concurrency gauges and backend uptime.
"""

from __future__ import annotations

import time
from typing import Optional

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    REGISTRY,
    generate_latest,
)

# Use default registry to inherit standard python process metrics
METRICS_REGISTRY: CollectorRegistry = REGISTRY

# ==============================================================================
# 1. HTTP API Request Metrics
# ==============================================================================

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests received by the FastAPI backend",
    ["method", "endpoint", "status"],
    registry=METRICS_REGISTRY,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency duration in seconds",
    ["method", "endpoint"],
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0],
    registry=METRICS_REGISTRY,
)

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "Current number of HTTP requests being processed concurrently",
    ["method", "endpoint"],
    registry=METRICS_REGISTRY,
)

HTTP_CLIENT_ERRORS_TOTAL = Counter(
    "http_client_errors_total",
    "Total HTTP 4xx client error responses by endpoint and status code",
    ["endpoint", "status"],
    registry=METRICS_REGISTRY,
)

HTTP_SERVER_ERRORS_TOTAL = Counter(
    "http_server_errors_total",
    "Total HTTP 5xx server error responses by endpoint and status code",
    ["endpoint", "status"],
    registry=METRICS_REGISTRY,
)

BACKEND_EXCEPTIONS_TOTAL = Counter(
    "backend_exceptions_total",
    "Total backend exceptions categorized by endpoint and bounded exception class",
    ["endpoint", "exception_type"],
    registry=METRICS_REGISTRY,
)

# ==============================================================================
# 2. End-to-End RAG Query Metrics
# ==============================================================================

RAG_QUERIES_TOTAL = Counter(
    "rag_queries_total",
    "Total end-to-end RAG queries received",
    ["status"],  # "success", "error", "rejected_busy"
    registry=METRICS_REGISTRY,
)

RAG_QUERY_DURATION_SECONDS = Histogram(
    "rag_query_duration_seconds",
    "End-to-end RAG query latency duration in seconds",
    buckets=[0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 30.0, 45.0, 60.0, 90.0, 120.0, 180.0],
    registry=METRICS_REGISTRY,
)

RAG_RETRIEVAL_EMPTY_TOTAL = Counter(
    "rag_retrieval_empty_total",
    "Total RAG queries that resulted in zero retrieved context chunks",
    registry=METRICS_REGISTRY,
)

RAG_GENERATION_ERRORS_TOTAL = Counter(
    "rag_generation_errors_total",
    "Total LLM generation and RAG pipeline errors encountered during query processing",
    ["error_type"],
    registry=METRICS_REGISTRY,
)

RAG_RETRIEVAL_ERRORS_TOTAL = Counter(
    "rag_retrieval_errors_total",
    "Total RAG retrieval pipeline errors by stage (embedding, qdrant_dense, bm25, exact_entity, rrf, context_assembly)",
    ["stage"],
    registry=METRICS_REGISTRY,
)

RAG_PIPELINE_ERRORS_TOTAL = Counter(
    "rag_pipeline_errors_total",
    "Total end-to-end RAG pipeline errors by stage and bounded error_type",
    ["stage", "error_type"],
    registry=METRICS_REGISTRY,
)

LLM_TIMEOUT_ERRORS_TOTAL = Counter(
    "llm_timeout_errors_total",
    "Total local or hosted LLM inference timeout errors",
    ["provider"],
    registry=METRICS_REGISTRY,
)

RAG_INFERENCES_IN_PROGRESS = Gauge(
    "rag_inferences_in_progress",
    "Current number of RAG inference tasks executing",
    registry=METRICS_REGISTRY,
)

# ==============================================================================
# 3. Hybrid Retrieval Metrics
# ==============================================================================

RAG_RETRIEVAL_DURATION_SECONDS = Histogram(
    "rag_retrieval_duration_seconds",
    "Duration of individual retrieval pipeline stages in seconds",
    ["stage"],  # "dense", "bm25", "exact_entity", "rrf", "context_assembly"
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
    registry=METRICS_REGISTRY,
)

RAG_RETRIEVED_CHUNKS_TOTAL = Counter(
    "rag_retrieved_chunks_total",
    "Cumulative number of context chunks retrieved across all queries",
    registry=METRICS_REGISTRY,
)

RAG_CHUNKS_PER_QUERY = Histogram(
    "rag_chunks_per_query",
    "Number of context chunks retrieved per query",
    buckets=[0, 1, 2, 3, 4, 5, 8, 10, 15, 20],
    registry=METRICS_REGISTRY,
)

# ==============================================================================
# 4. LLM Generation Metrics
# ==============================================================================

LLM_GENERATION_DURATION_SECONDS = Histogram(
    "llm_generation_duration_seconds",
    "Duration of local GGUF LLM generation in seconds",
    ["provider", "model"],
    buckets=[1.0, 5.0, 10.0, 20.0, 30.0, 45.0, 60.0, 90.0, 120.0, 180.0],
    registry=METRICS_REGISTRY,
)

LLM_RESPONSE_TOKENS_TOTAL = Counter(
    "llm_response_tokens_total",
    "Estimated cumulative tokens generated by the LLM",
    ["model"],
    registry=METRICS_REGISTRY,
)

LLM_RESPONSE_CHARS = Histogram(
    "llm_response_characters",
    "Length in characters of generated RAG answers",
    buckets=[50, 100, 250, 500, 1000, 1500, 2000, 3000, 5000],
    registry=METRICS_REGISTRY,
)

# ==============================================================================
# 5. System & Uptime Metrics
# ==============================================================================

BACKEND_START_TIME_SECONDS = Gauge(
    "backend_start_time_seconds",
    "Unix timestamp at which the FastAPI backend was initialized",
    registry=METRICS_REGISTRY,
)
BACKEND_START_TIME_SECONDS.set(time.time())

# ==============================================================================
# 6. River Online Drift Detection Metrics (Phase 3 MLOps)
# ==============================================================================

RAG_DRIFT_QUERIES_OBSERVED_TOTAL = Counter(
    "rag_drift_queries_observed_total",
    "Total queries/observations evaluated by River online drift monitoring",
    ["environment"],
    registry=METRICS_REGISTRY,
)

RAG_DRIFT_OBSERVATIONS_TOTAL = Counter(
    "rag_drift_observations_total",
    "Total feature observations ingested by River drift detectors",
    ["detector", "feature", "environment"],
    registry=METRICS_REGISTRY,
)

RAG_DRIFT_DETECTED_TOTAL = Counter(
    "rag_drift_detected_total",
    "Total statistical drift events flagged by River drift detectors",
    ["detector", "feature", "environment"],
    registry=METRICS_REGISTRY,
)

RAG_DRIFT_DETECTOR_STATUS = Gauge(
    "rag_drift_detector_status",
    "River detector operational status (1.0 = nominal, 0.0 = drift declared)",
    ["detector", "feature"],
    registry=METRICS_REGISTRY,
)

RAG_DRIFT_FEATURE_VALUE = Gauge(
    "rag_drift_feature_value",
    "Latest numerical value observed for monitored drift feature",
    ["feature"],
    registry=METRICS_REGISTRY,
)

RAG_DRIFT_LAST_DETECTION_TIMESTAMP = Gauge(
    "rag_drift_last_detection_timestamp",
    "Unix timestamp of the most recent drift event flagged by detector",
    ["detector", "feature"],
    registry=METRICS_REGISTRY,
)

RAG_DRIFT_LAST_DETECTION_OBSERVATION = Gauge(
    "rag_drift_last_detection_observation",
    "Observation number at which the most recent drift event was declared per detector and feature",
    ["detector", "feature"],
    registry=METRICS_REGISTRY,
)

RAG_DRIFT_DETECTOR_ERRORS_TOTAL = Counter(
    "rag_drift_detector_errors_total",
    "Total internal update errors encountered during drift evaluation",
    ["detector"],
    registry=METRICS_REGISTRY,
)

# ==============================================================================
# 7. DeepEval Evaluation Metrics (Section G)
# ==============================================================================

RAG_DEEPEVAL_OVERALL_SCORE = Gauge(
    "rag_deepeval_overall_score",
    "Overall mean evaluation score from the latest DeepEval run (0.0 to 1.0)",
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_METRIC_SCORE = Gauge(
    "rag_deepeval_metric_score",
    "Mean evaluation score per DeepEval metric (0.0 to 1.0)",
    ["metric"],
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_METRIC_PASS_RATE = Gauge(
    "rag_deepeval_metric_pass_rate",
    "Pass rate per DeepEval metric in the latest run (0.0 to 1.0)",
    ["metric"],
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_CASES_EVALUATED = Gauge(
    "rag_deepeval_cases_evaluated",
    "Number of test cases evaluated in the latest DeepEval run",
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_RUNS_TOTAL = Gauge(
    "rag_deepeval_runs_total",
    "Total archived DeepEval evaluation runs available",
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_LAST_DURATION_SECONDS = Gauge(
    "rag_deepeval_last_duration_seconds",
    "Execution duration of the latest DeepEval run in seconds",
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_CASES_PASSED = Gauge(
    "rag_deepeval_cases_passed",
    "Number of test cases passing all non-skipped metrics in the latest DeepEval run",
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_CASES_FAILED = Gauge(
    "rag_deepeval_cases_failed",
    "Number of test cases failing at least one metric in the latest DeepEval run",
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_JUDGE_IS_REAL = Gauge(
    "rag_deepeval_judge_is_real",
    "1.0 if latest DeepEval run used a genuine LLM judge (openai/local_qwen), 0.0 if mock",
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_SAMPLE_SUFFICIENT = Gauge(
    "rag_deepeval_sample_sufficient",
    "1.0 if latest DeepEval run met min_sufficient_cases sample threshold, else 0.0",
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_METRIC_THRESHOLD = Gauge(
    "rag_deepeval_metric_threshold",
    "Configured acceptance threshold per DeepEval metric",
    ["metric"],
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_METRIC_PASSED_CASES = Gauge(
    "rag_deepeval_metric_passed_cases",
    "Passed test case count per DeepEval metric in the latest run",
    ["metric"],
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_METRIC_FAILED_CASES = Gauge(
    "rag_deepeval_metric_failed_cases",
    "Failed test case count per DeepEval metric in the latest run",
    ["metric"],
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_LAST_RUN_TIMESTAMP_SECONDS = Gauge(
    "rag_deepeval_last_run_timestamp_seconds",
    "Unix timestamp of the latest DeepEval evaluation run",
    registry=METRICS_REGISTRY,
)

RAG_DEEPEVAL_FAILED_WITH_TRACE_COUNT = Gauge(
    "rag_deepeval_failed_with_trace_count",
    "Failed DeepEval test cases correlated with a LangSmith trace ID in the latest run",
    registry=METRICS_REGISTRY,
)

# ==============================================================================
# 8. Data Ingestion, Processing & Model Versioning Metrics (Section H)
# ==============================================================================

RAG_DATA_QDRANT_POINTS = Gauge(
    "rag_data_qdrant_points",
    "Total indexed vector points in the Qdrant collection",
    registry=METRICS_REGISTRY,
)

RAG_DATA_CANONICAL_DOCUMENTS = Gauge(
    "rag_data_canonical_documents",
    "Total canonical normalized documents in the knowledge base",
    registry=METRICS_REGISTRY,
)

RAG_DATA_CHUNKS_TOTAL = Gauge(
    "rag_data_chunks_total",
    "Total structure-aware knowledge chunks produced",
    registry=METRICS_REGISTRY,
)

RAG_DATA_EMBEDDING_CACHE_VECTORS = Gauge(
    "rag_data_embedding_cache_vectors",
    "Total precomputed dense vectors persisted in SQLite embedding cache",
    registry=METRICS_REGISTRY,
)

RAG_DATA_SCHEMA_VALIDATION_RATE = Gauge(
    "rag_data_schema_validation_rate",
    "Fraction of canonical records passing schema validation (0.0 to 1.0)",
    registry=METRICS_REGISTRY,
)

RAG_DATA_CHUNKS_BY_SOURCE = Gauge(
    "rag_data_chunks_by_source",
    "Distribution of knowledge chunks across ingestion sources",
    ["source"],
    registry=METRICS_REGISTRY,
)

RAG_MODEL_ARTIFACT_SIZE_BYTES = Gauge(
    "rag_model_artifact_size_bytes",
    "On-disk artifact size in bytes of the local GGUF LLM model",
    ["model"],
    registry=METRICS_REGISTRY,
)

# ==============================================================================
# 9. Unified 40-Question Benchmark & Controlled Drift Pipeline Metrics (Zero PII)
# ==============================================================================

BENCHMARK_QUESTIONS_TOTAL = Gauge(
    "benchmark_questions_total",
    "Total questions configured in the latest 40-question RAG benchmark run",
    registry=METRICS_REGISTRY,
)

BENCHMARK_QUESTIONS_COMPLETED_TOTAL = Gauge(
    "benchmark_questions_completed_total",
    "Total questions successfully completed in the latest RAG benchmark run",
    registry=METRICS_REGISTRY,
)

BENCHMARK_EVALUATION_FAILURES_TOTAL = Gauge(
    "benchmark_evaluation_failures_total",
    "Total question evaluation or inference failures in the latest RAG benchmark run",
    registry=METRICS_REGISTRY,
)

BENCHMARK_AVERAGE_CORRECTNESS = Gauge(
    "benchmark_average_correctness",
    "Average keyword/answer correctness score across completed benchmark questions (0.0 to 1.0)",
    registry=METRICS_REGISTRY,
)

BENCHMARK_AVERAGE_FAITHFULNESS = Gauge(
    "benchmark_average_faithfulness",
    "Average faithfulness / grounding score across completed benchmark questions (0.0 to 1.0)",
    registry=METRICS_REGISTRY,
)

BENCHMARK_AVERAGE_RETRIEVAL_LATENCY_SECONDS = Gauge(
    "benchmark_average_retrieval_latency_seconds",
    "Average hybrid retrieval latency in seconds across completed benchmark questions",
    registry=METRICS_REGISTRY,
)

BENCHMARK_AVERAGE_GENERATION_LATENCY_SECONDS = Gauge(
    "benchmark_average_generation_latency_seconds",
    "Average local LLM generation latency in seconds across completed benchmark questions",
    registry=METRICS_REGISTRY,
)

BENCHMARK_RETRIEVAL_HIT_RATE = Gauge(
    "benchmark_retrieval_hit_rate",
    "Fraction of benchmark questions where at least one verified source document/chunk was retrieved (0.0 to 1.0)",
    registry=METRICS_REGISTRY,
)

BENCHMARK_LAST_RUN_TIMESTAMP_SECONDS = Gauge(
    "benchmark_last_run_timestamp_seconds",
    "Unix timestamp of the latest completed 40-question RAG benchmark run",
    registry=METRICS_REGISTRY,
)

BENCHMARK_HISTORICAL_RUNS_TOTAL = Gauge(
    "benchmark_historical_runs_total",
    "Total preserved historical benchmark run directories under results/benchmark",
    registry=METRICS_REGISTRY,
)

DRIFT_QUERIES_PROCESSED_TOTAL = Gauge(
    "drift_queries_processed_total",
    "Total queries processed in the controlled 3-phase River drift pipeline by phase",
    ["phase"],
    registry=METRICS_REGISTRY,
)

DRIFT_EVENTS_TOTAL = Gauge(
    "drift_events_total",
    "Total statistical drift events detected in the controlled 3-phase River drift pipeline by phase",
    ["phase"],
    registry=METRICS_REGISTRY,
)

DRIFT_DETECTOR_OBSERVATIONS_TOTAL = Gauge(
    "drift_detector_observations_total",
    "Total detector feature observations recorded in the controlled River drift pipeline by detector type",
    ["detector"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIMULATION_BATCHES_TOTAL = Gauge(
    "drift_simulation_batches_total",
    "Total completed controlled 3-phase drift evaluation batches",
    registry=METRICS_REGISTRY,
)

DRIFT_PHASE_MEAN_QUERY_WORDS = Gauge(
    "drift_phase_mean_query_words",
    "Mean query word length observed per controlled drift phase (baseline, normal_replay, drift_simulation)",
    ["phase"],
    registry=METRICS_REGISTRY,
)

DRIFT_PHASE_MEAN_RETRIEVAL_LATENCY_SECONDS = Gauge(
    "drift_phase_mean_retrieval_latency_seconds",
    "Mean hybrid retrieval latency in seconds observed per controlled drift phase",
    ["phase"],
    registry=METRICS_REGISTRY,
)


def prime_error_metrics() -> None:
    """Initializes bounded error counter series at 0 on startup so Prometheus & Grafana never show 'No data'."""
    for code in ("400", "401", "403", "404", "422", "429"):
        HTTP_CLIENT_ERRORS_TOTAL.labels(endpoint="/query", status=code).inc(0)
        HTTP_REQUESTS_TOTAL.labels(method="POST", endpoint="/query", status=code).inc(0)
    for code in ("500", "502", "503", "504"):
        HTTP_SERVER_ERRORS_TOTAL.labels(endpoint="/query", status=code).inc(0)
        HTTP_REQUESTS_TOTAL.labels(method="POST", endpoint="/query", status=code).inc(0)
    for stage in ("embedding", "qdrant_dense", "bm25", "exact_entity", "rrf", "context_assembly", "retrieval"):
        RAG_RETRIEVAL_ERRORS_TOTAL.labels(stage=stage).inc(0)
    for err_type in ("retrieval_failed", "generation_failed", "llm_timeout", "llm_inference_error", "rejected_busy"):
        RAG_GENERATION_ERRORS_TOTAL.labels(error_type=err_type).inc(0)
    for stage, err_type in (
        ("retrieval", "qdrant_error"),
        ("retrieval", "embedding_error"),
        ("retrieval", "bm25_error"),
        ("retrieval", "rrf_error"),
        ("retrieval", "retrieval_failed"),
        ("context", "context_assembly_error"),
        ("generation", "generation_failed"),
        ("generation", "llm_timeout"),
        ("concurrency", "rejected_busy"),
    ):
        RAG_PIPELINE_ERRORS_TOTAL.labels(stage=stage, error_type=err_type).inc(0)
    LLM_TIMEOUT_ERRORS_TOTAL.labels(provider="llama_cpp").inc(0)
    for exc_type in ("http_exception", "validation_error", "timeout_error", "runtime_error", "unhandled_exception"):
        BACKEND_EXCEPTIONS_TOTAL.labels(endpoint="/query", exception_type=exc_type).inc(0)


def get_metrics_payload() -> tuple[bytes, str]:
    """Generates the latest Prometheus metrics payload and content type."""
    try:
        from src.monitoring.mlops_telemetry import refresh_mlops_telemetry

        refresh_mlops_telemetry()
    except Exception:
        pass
    return generate_latest(METRICS_REGISTRY), CONTENT_TYPE_LATEST
