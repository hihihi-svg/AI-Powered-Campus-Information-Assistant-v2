"""
Phase 3 Synthetic-User RAG Drift Simulation Prometheus Metrics & Recorder.

Registered on `METRICS_REGISTRY` inside `src.monitoring.metrics` so `rvce-backend:8000/metrics`
exposes all `rag_drift_simulation_*` time series natively to Azure Prometheus.
"""

from __future__ import annotations

from typing import Any, Dict

from prometheus_client import Counter, Gauge, Histogram

from src.monitoring.metrics import METRICS_REGISTRY

DRIFT_TYPES = (
    "baseline",
    "topic",
    "language",
    "semantic",
    "complexity",
    "vocabulary",
    "out_of_domain",
    "ambiguity",
    "input_quality",
    "retrieval",
    "temporal",
    "combined",
)

DRIFT_STAGES = (
    "stage_1_normal",
    "stage_2_mild",
    "stage_3_moderate",
    "stage_4_severe",
    "stage_5_combined",
)

LANGUAGE_GROUPS = (
    "en",
    "hi",
    "kn",
    "hinglish",
    "kn_en",
    "hi_en",
    "translit",
    "multilingual",
)

DETECTOR_NAMES = (
    "statistical_data_psi",
    "embedding_cosine_drift",
    "semantic_centroid_shift",
    "retrieval_ks_drift",
    "language_js_divergence",
    "topic_js_divergence",
    "input_quality_drift",
    "query_complexity_drift",
    "out_of_domain_rate",
    "temporal_drift_rate",
    "combined_drift_index",
    "overall_degradation_index",
)

SEVERITY_LEVELS = ("nominal", "mild", "moderate", "severe")

DRIFT_SIM_QUERIES_TOTAL = Counter(
    "rag_drift_simulation_queries_total",
    "Total synthetic drift simulation queries executed by drift_type, stage, severity, and status",
    ["drift_type", "stage", "severity", "status"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_QUERY_DURATION_SECONDS = Histogram(
    "rag_drift_simulation_query_duration_seconds",
    "End-to-end latency of synthetic drift simulation queries in seconds",
    ["drift_type", "stage"],
    buckets=(0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 40.0, 80.0, 120.0, 200.0, 360.0),
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_RETRIEVAL_DURATION_SECONDS = Histogram(
    "rag_drift_simulation_retrieval_duration_seconds",
    "Hybrid retrieval latency of synthetic drift simulation queries in seconds",
    ["drift_type", "stage"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_GENERATION_DURATION_SECONDS = Histogram(
    "rag_drift_simulation_generation_duration_seconds",
    "Local LLM generation latency of synthetic drift simulation queries in seconds",
    ["drift_type", "stage"],
    buckets=(1.0, 5.0, 15.0, 30.0, 60.0, 120.0, 180.0, 300.0, 360.0),
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_RETRIEVAL_SIMILARITY = Histogram(
    "rag_drift_simulation_retrieval_similarity",
    "Distribution of top-1 hybrid retrieval similarity scores for synthetic drift queries",
    ["drift_type", "stage"],
    buckets=(0.0, 0.01, 0.015, 0.02, 0.025, 0.03, 0.035, 0.04, 0.05, 0.1, 0.5, 1.0),
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_RETRIEVAL_SIMILARITY_AVG = Gauge(
    "rag_drift_simulation_retrieval_similarity_avg",
    "Rolling mean top-1 retrieval similarity score per drift category",
    ["drift_type"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_GROUNDEDNESS = Gauge(
    "rag_drift_simulation_groundedness",
    "Rolling mean groundedness score (0.0 to 1.0) per drift category",
    ["drift_type"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_OUT_OF_DOMAIN_TOTAL = Counter(
    "rag_drift_simulation_out_of_domain_total",
    "Total synthetic queries flagged as out-of-domain or unsupported by the campus KB",
    ["drift_type", "stage"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_OUT_OF_DOMAIN_RATE = Gauge(
    "rag_drift_simulation_out_of_domain_rate",
    "Rolling fraction (0.0 to 1.0) of synthetic queries classified as out-of-domain",
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_EMPTY_RETRIEVAL_TOTAL = Counter(
    "rag_drift_simulation_empty_retrieval_total",
    "Total synthetic queries returning zero retrieved chunks",
    ["drift_type", "stage"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_EMPTY_RETRIEVAL_RATE = Gauge(
    "rag_drift_simulation_empty_retrieval_rate",
    "Rolling fraction (0.0 to 1.0) of synthetic queries returning empty retrievals",
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_EMBEDDING_DISTANCE = Histogram(
    "rag_drift_simulation_embedding_distance",
    "Cosine distance between synthetic query embedding and Stage-1 baseline centroid",
    ["drift_type", "stage"],
    buckets=(0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.85, 1.0),
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_EMBEDDING_DISTANCE_AVG = Gauge(
    "rag_drift_simulation_embedding_distance_avg",
    "Rolling mean embedding cosine distance from Stage-1 baseline centroid per drift category",
    ["drift_type"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_LANGUAGE_DISTRIBUTION = Gauge(
    "rag_drift_simulation_language_distribution",
    "Cumulative observed query count per detected language group",
    ["language_group"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_TOPIC_DISTRIBUTION = Gauge(
    "rag_drift_simulation_topic_distribution",
    "Cumulative observed query count per drift topic category",
    ["drift_type"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_QUERY_COMPLEXITY = Gauge(
    "rag_drift_simulation_query_complexity",
    "Rolling mean normalized query complexity score (0.0 to 1.0) per drift category",
    ["drift_type"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_INPUT_QUALITY_SCORE = Gauge(
    "rag_drift_simulation_input_quality_score",
    "Rolling mean input quality score (0.0=corrupted, 1.0=clean) per drift category",
    ["drift_type"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_INPUT_QUALITY_FAILURES_TOTAL = Counter(
    "rag_drift_simulation_input_quality_failures_total",
    "Total synthetic queries failing input quality threshold (< 0.70)",
    ["drift_type"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_DRIFT_SCORE = Gauge(
    "rag_drift_simulation_drift_score",
    "Latest drift score per detector with severity label",
    ["detector", "severity"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_DRIFT_SCORE_CURRENT = Gauge(
    "rag_drift_simulation_drift_score_current",
    "Latest numeric drift score per detector (single series per detector for clean trend plotting)",
    ["detector"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_BASELINE_VS_CURRENT = Gauge(
    "rag_drift_simulation_baseline_vs_current",
    "Comparison of Stage-1 baseline vs current cumulative drift indicators",
    ["metric", "split"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_STAGE_INFO = Gauge(
    "rag_drift_simulation_stage_info",
    "Active synthetic drift simulation stage indicator (1.0=active, 0.0=inactive)",
    ["stage"],
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_WORKER_STATUS = Gauge(
    "rag_drift_simulation_worker_status",
    "Synthetic drift simulation worker state (0=stopped, 1=running, 2=paused, 3=backoff_unhealthy)",
    registry=METRICS_REGISTRY,
)

DRIFT_SIM_CYCLE_NUMBER = Gauge(
    "rag_drift_simulation_cycle_number",
    "Current cycle number executed by the continuous drift simulation worker",
    registry=METRICS_REGISTRY,
)


def prime_drift_simulation_metrics() -> None:
    """Initializes bounded zero-valued series on startup so Grafana never displays 'No data'."""
    for st in DRIFT_STAGES:
        DRIFT_SIM_STAGE_INFO.labels(stage=st).set(0.0)
    for dt in DRIFT_TYPES:
        DRIFT_SIM_TOPIC_DISTRIBUTION.labels(drift_type=dt).set(0.0)
        DRIFT_SIM_INPUT_QUALITY_FAILURES_TOTAL.labels(drift_type=dt).inc(0)
        DRIFT_SIM_RETRIEVAL_SIMILARITY_AVG.labels(drift_type=dt).set(0.0)
        DRIFT_SIM_GROUNDEDNESS.labels(drift_type=dt).set(0.0)
        DRIFT_SIM_EMBEDDING_DISTANCE_AVG.labels(drift_type=dt).set(0.0)
        DRIFT_SIM_QUERY_COMPLEXITY.labels(drift_type=dt).set(0.0)
        DRIFT_SIM_INPUT_QUALITY_SCORE.labels(drift_type=dt).set(1.0)
    for lg in LANGUAGE_GROUPS:
        DRIFT_SIM_LANGUAGE_DISTRIBUTION.labels(language_group=lg).set(0.0)
    for det in DETECTOR_NAMES:
        DRIFT_SIM_DRIFT_SCORE_CURRENT.labels(detector=det).set(0.0)
        DRIFT_SIM_DRIFT_SCORE.labels(detector=det, severity="nominal").set(0.0)
    DRIFT_SIM_OUT_OF_DOMAIN_RATE.set(0.0)
    DRIFT_SIM_EMPTY_RETRIEVAL_RATE.set(0.0)
    DRIFT_SIM_WORKER_STATUS.set(0.0)
    DRIFT_SIM_CYCLE_NUMBER.set(0.0)
    for m_name in (
        "retrieval_similarity",
        "groundedness",
        "embedding_distance",
        "query_complexity",
        "input_quality",
        "query_length_words",
    ):
        for sp in ("baseline", "current"):
            DRIFT_SIM_BASELINE_VS_CURRENT.labels(metric=m_name, split=sp).set(0.0)


def _bound(val: str | None, allowed: tuple[str, ...], fallback: str) -> str:
    return val if val in allowed else fallback


def record_drift_simulation_payload(payload: Dict[str, Any]) -> None:
    """Updates bounded in-process Prometheus metrics from a drift worker report payload."""
    if "worker_status" in payload and payload["worker_status"] is not None:
        DRIFT_SIM_WORKER_STATUS.set(float(payload["worker_status"]))
    if "cycle_number" in payload and payload["cycle_number"] is not None:
        DRIFT_SIM_CYCLE_NUMBER.set(float(payload["cycle_number"]))
    active_stage = payload.get("active_stage")
    if active_stage in DRIFT_STAGES:
        for st in DRIFT_STAGES:
            DRIFT_SIM_STAGE_INFO.labels(stage=st).set(1.0 if st == active_stage else 0.0)

    if payload.get("heartbeat_only"):
        return

    dt = _bound(payload.get("drift_type"), DRIFT_TYPES, "baseline")
    st = _bound(payload.get("stage"), DRIFT_STAGES, "stage_1_normal")
    sev = _bound(payload.get("severity"), ("baseline", "mild", "moderate", "severe"), "mild")
    status_val = "success" if payload.get("status") == "success" else "failed"

    DRIFT_SIM_QUERIES_TOTAL.labels(drift_type=dt, stage=st, severity=sev, status=status_val).inc()
    DRIFT_SIM_QUERY_DURATION_SECONDS.labels(drift_type=dt, stage=st).observe(
        max(0.0, float(payload.get("total_latency_seconds", 0.0)))
    )
    DRIFT_SIM_RETRIEVAL_DURATION_SECONDS.labels(drift_type=dt, stage=st).observe(
        max(0.0, float(payload.get("retrieval_latency_seconds", 0.0)))
    )
    DRIFT_SIM_GENERATION_DURATION_SECONDS.labels(drift_type=dt, stage=st).observe(
        max(0.0, float(payload.get("generation_latency_seconds", 0.0)))
    )
    DRIFT_SIM_RETRIEVAL_SIMILARITY.labels(drift_type=dt, stage=st).observe(
        max(0.0, float(payload.get("top_retrieval_score", 0.0)))
    )
    DRIFT_SIM_EMBEDDING_DISTANCE.labels(drift_type=dt, stage=st).observe(
        max(0.0, float(payload.get("embedding_distance", 0.0)))
    )

    if payload.get("flagged_out_of_domain"):
        DRIFT_SIM_OUT_OF_DOMAIN_TOTAL.labels(drift_type=dt, stage=st).inc()
    if int(payload.get("retrieved_chunk_count", 0)) == 0:
        DRIFT_SIM_EMPTY_RETRIEVAL_TOTAL.labels(drift_type=dt, stage=st).inc()
    if payload.get("input_quality_failed"):
        DRIFT_SIM_INPUT_QUALITY_FAILURES_TOTAL.labels(drift_type=dt).inc()

    DRIFT_SIM_OUT_OF_DOMAIN_RATE.set(float(payload.get("out_of_domain_rate", 0.0)))
    DRIFT_SIM_EMPTY_RETRIEVAL_RATE.set(float(payload.get("empty_retrieval_rate", 0.0)))

    cat_means = payload.get("category_means") or {}
    if "retrieval_similarity" in cat_means:
        DRIFT_SIM_RETRIEVAL_SIMILARITY_AVG.labels(drift_type=dt).set(float(cat_means["retrieval_similarity"]))
    if "groundedness" in cat_means:
        DRIFT_SIM_GROUNDEDNESS.labels(drift_type=dt).set(float(cat_means["groundedness"]))
    if "embedding_distance" in cat_means:
        DRIFT_SIM_EMBEDDING_DISTANCE_AVG.labels(drift_type=dt).set(float(cat_means["embedding_distance"]))
    if "query_complexity" in cat_means:
        DRIFT_SIM_QUERY_COMPLEXITY.labels(drift_type=dt).set(float(cat_means["query_complexity"]))
    if "input_quality" in cat_means:
        DRIFT_SIM_INPUT_QUALITY_SCORE.labels(drift_type=dt).set(float(cat_means["input_quality"]))

    for lg, cnt in (payload.get("language_counts") or {}).items():
        if lg in LANGUAGE_GROUPS:
            DRIFT_SIM_LANGUAGE_DISTRIBUTION.labels(language_group=lg).set(float(cnt))

    for topic, cnt in (payload.get("topic_counts") or {}).items():
        if topic in DRIFT_TYPES:
            DRIFT_SIM_TOPIC_DISTRIBUTION.labels(drift_type=topic).set(float(cnt))

    det_scores = payload.get("detector_scores") or {}
    det_sevs = payload.get("detector_severities") or {}
    for det_name, score_val in det_scores.items():
        if det_name in DETECTOR_NAMES:
            sv = float(score_val)
            sev_lbl = _bound(det_sevs.get(det_name), SEVERITY_LEVELS, "nominal")
            DRIFT_SIM_DRIFT_SCORE_CURRENT.labels(detector=det_name).set(sv)
            for lvl in SEVERITY_LEVELS:
                DRIFT_SIM_DRIFT_SCORE.labels(detector=det_name, severity=lvl).set(sv if lvl == sev_lbl else 0.0)

    for m_name, splits in (payload.get("baseline_vs_current") or {}).items():
        if isinstance(splits, dict):
            for sp in ("baseline", "current"):
                if sp in splits and splits[sp] is not None:
                    DRIFT_SIM_BASELINE_VS_CURRENT.labels(metric=m_name, split=sp).set(float(splits[sp]))
