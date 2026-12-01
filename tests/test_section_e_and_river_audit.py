"""
Automated tests for Section E (Pipeline Reliability & Error Handling) and
ALL River ADWIN/KSWIN Drift Monitoring Components across backend, Prometheus,
and Grafana dashboard definitions.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.generation.generator import LLMAnswerGenerator
from src.monitoring.drift.detector import RiverDriftMonitor
from src.monitoring.drift.features import extract_query_features
from src.monitoring.drift.persistence import DriftPersistenceManager
from src.monitoring.metrics import (
    BACKEND_EXCEPTIONS_TOTAL,
    HTTP_CLIENT_ERRORS_TOTAL,
    HTTP_SERVER_ERRORS_TOTAL,
    LLM_TIMEOUT_ERRORS_TOTAL,
    RAG_DRIFT_DETECTED_TOTAL,
    RAG_DRIFT_QUERIES_OBSERVED_TOTAL,
    RAG_GENERATION_ERRORS_TOTAL,
    RAG_PIPELINE_ERRORS_TOTAL,
    RAG_QUERIES_TOTAL,
    RAG_RETRIEVAL_ERRORS_TOTAL,
    prime_error_metrics,
)
from src.monitoring.mlops_telemetry import _collect_governance_and_ci_metrics
from src.retrieval.hybrid import HybridRetriever

ROOT = Path(__file__).resolve().parents[1]
PRIMARY_DASHBOARD = ROOT / "monitoring" / "grafana" / "dashboards" / "rvce_mlops_monitoring.json"
HANDOFF_DASHBOARD = ROOT / "deployment_handoff" / "config" / "application_config" / "rvce_mlops_monitoring.json"


def _counter_val(counter, **labels) -> float:
    return float(counter.labels(**labels)._value.get())


# ==============================================================================
# PART 1: Section E — HTTP 4xx, HTTP 5xx, Retrieval, Generation & Timeout Errors
# ==============================================================================


def test_http_4xx_error_metrics_increment():
    """Verify HTTP 400, 401, 404, 422 increment http_client_errors_total with bounded labels."""
    client = TestClient(app)

    before_422 = _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="/query", status="422")
    resp_422 = client.post("/query", json={"query": ""})
    assert resp_422.status_code == 422
    assert _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="/query", status="422") == before_422 + 1

    before_404 = _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="other", status="404")
    resp_404 = client.get("/non-existent-endpoint-test-e")
    assert resp_404.status_code == 404
    assert _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="other", status="404") == before_404 + 1

    before_401 = _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="/governance", status="401")
    resp_401 = client.get("/governance/auth/me")
    assert resp_401.status_code == 401
    assert _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="/governance", status="401") == before_401 + 1

    before_400 = _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="/drift", status="400")
    resp_400 = client.post("/drift/reset", json={"confirm": False})
    assert resp_400.status_code == 400
    assert _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="/drift", status="400") == before_400 + 1


def test_http_5xx_and_simulated_retrieval_failure():
    """Verify mocked retrieval failure increments HTTP 500 + retrieval & pipeline error counters."""
    client = TestClient(app)

    before_500 = _counter_val(HTTP_SERVER_ERRORS_TOTAL, endpoint="/retrieve", status="500")
    before_ret = _counter_val(RAG_RETRIEVAL_ERRORS_TOTAL, stage="hybrid")
    before_pipe = _counter_val(RAG_PIPELINE_ERRORS_TOTAL, stage="retrieval", error_type="retrieval_error")

    failing_retriever = MagicMock()
    failing_retriever.retrieve.side_effect = RuntimeError("Simulated Qdrant disconnect")

    with patch("src.api.app.get_retriever", return_value=failing_retriever):
        resp = client.post("/retrieve", json={"query": "RVCE placement stats", "top_k": 3})

    assert resp.status_code == 500
    assert _counter_val(HTTP_SERVER_ERRORS_TOTAL, endpoint="/retrieve", status="500") == before_500 + 1
    assert _counter_val(RAG_RETRIEVAL_ERRORS_TOTAL, stage="hybrid") == before_ret + 1
    assert _counter_val(RAG_PIPELINE_ERRORS_TOTAL, stage="retrieval", error_type="retrieval_error") == before_pipe + 1


def test_hybrid_retriever_dense_qdrant_and_embedding_errors():
    """Verify HybridRetriever captures embedding and Qdrant dense retrieval errors in Prometheus."""
    embedder = MagicMock()
    embedder.cache = {}
    embedder.expected_dim = 384
    embedder.model_name = "mock-embed"
    embedder.embed_text.side_effect = RuntimeError("Embedding failure")

    vector_store = MagicMock()
    vector_store.collection_name = "campus_chunks"

    hr = HybridRetriever.__new__(HybridRetriever)
    hr.embedder = embedder
    hr.vector_store = vector_store
    hr.chunks = []
    hr.chunk_by_id = {}
    hr.chunks_by_doc_id = {}
    hr.relationships = {}
    hr.bm25 = MagicMock()
    hr.bm25.query.return_value = []
    hr.exact_matcher = MagicMock()
    hr.exact_matcher.match.return_value = []

    before_emb = _counter_val(RAG_RETRIEVAL_ERRORS_TOTAL, stage="embedding")
    hr.retrieve("test campus query", top_k=3)
    assert _counter_val(RAG_RETRIEVAL_ERRORS_TOTAL, stage="embedding") == before_emb + 1

    # Now embedding succeeds, Qdrant search fails
    embedder.embed_text.side_effect = None
    embedder.embed_text.return_value = [0.1] * 384
    vector_store.search.side_effect = ConnectionError("Qdrant unreachable")

    before_qdrant = _counter_val(RAG_RETRIEVAL_ERRORS_TOTAL, stage="qdrant_dense")
    hr.retrieve("test campus query", top_k=3)
    assert _counter_val(RAG_RETRIEVAL_ERRORS_TOTAL, stage="qdrant_dense") == before_qdrant + 1


def test_simulated_generation_failure_and_llm_timeout():
    """Verify mocked generation failure & LLM timeout increment 5xx, generation, and timeout counters."""
    client = TestClient(app)

    fake_retriever = MagicMock()
    fake_retriever.retrieve.return_value = [
        {"chunk_id": "c1", "score": 0.9, "chunk": {"document_id": "d1", "chunk_id": "c1", "text": "RVCE info"}}
    ]

    # Case 1: TimeoutError during generation
    timeout_gen = MagicMock()
    timeout_gen.generate_answer.side_effect = TimeoutError("LLM timed out after 30s")

    before_500 = _counter_val(HTTP_SERVER_ERRORS_TOTAL, endpoint="/query", status="500")
    before_timeout = _counter_val(LLM_TIMEOUT_ERRORS_TOTAL, provider="llama_cpp")
    before_gen_timeout = _counter_val(RAG_GENERATION_ERRORS_TOTAL, error_type="llm_timeout")
    before_pipe_timeout = _counter_val(RAG_PIPELINE_ERRORS_TOTAL, stage="generation", error_type="llm_timeout")

    with patch("src.api.app.get_retriever", return_value=fake_retriever), patch(
        "src.api.app.get_generator", return_value=timeout_gen
    ):
        resp = client.post("/query", json={"query": "RVCE hostel fees?", "skip_drift_monitoring": True})

    assert resp.status_code == 500
    assert _counter_val(HTTP_SERVER_ERRORS_TOTAL, endpoint="/query", status="500") == before_500 + 1
    assert _counter_val(LLM_TIMEOUT_ERRORS_TOTAL, provider="llama_cpp") == before_timeout + 1
    assert _counter_val(RAG_GENERATION_ERRORS_TOTAL, error_type="llm_timeout") == before_gen_timeout + 1
    assert _counter_val(RAG_PIPELINE_ERRORS_TOTAL, stage="generation", error_type="llm_timeout") == before_pipe_timeout + 1

    # Case 2: Non-timeout RuntimeError during generation
    failing_gen = MagicMock()
    failing_gen.generate_answer.side_effect = RuntimeError("GGUF inference crashed")

    before_gen_err = _counter_val(RAG_GENERATION_ERRORS_TOTAL, error_type="generation_failed")
    with patch("src.api.app.get_retriever", return_value=fake_retriever), patch(
        "src.api.app.get_generator", return_value=failing_gen
    ):
        resp2 = client.post("/query", json={"query": "RVCE hostel fees?", "skip_drift_monitoring": True})

    assert resp2.status_code == 500
    assert _counter_val(RAG_GENERATION_ERRORS_TOTAL, error_type="generation_failed") == before_gen_err + 1


def test_rejected_busy_429_never_counted_as_success():
    """Verify HTTP 429 rejected_busy increments 4xx + rejected_busy errors and NEVER success."""
    client = TestClient(app)

    before_success = _counter_val(RAG_QUERIES_TOTAL, status="success")
    before_429 = _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="/query", status="429")
    before_busy_gen = _counter_val(RAG_GENERATION_ERRORS_TOTAL, error_type="rejected_busy")
    before_busy_pipe = _counter_val(RAG_PIPELINE_ERRORS_TOTAL, stage="concurrency", error_type="rejected_busy")

    busy_sem = MagicMock()
    busy_sem.acquire.return_value = False

    with patch("src.api.app.get_retriever", return_value=MagicMock()), patch(
        "src.api.app.get_generator", return_value=MagicMock()
    ), patch("src.api.app._INFERENCE_SEMAPHORE", busy_sem):
        resp = client.post("/query", json={"query": "RVCE library timings", "skip_drift_monitoring": True})

    assert resp.status_code == 429
    assert _counter_val(RAG_QUERIES_TOTAL, status="success") == before_success
    assert _counter_val(HTTP_CLIENT_ERRORS_TOTAL, endpoint="/query", status="429") == before_429 + 1
    assert _counter_val(RAG_GENERATION_ERRORS_TOTAL, error_type="rejected_busy") == before_busy_gen + 1
    assert _counter_val(RAG_PIPELINE_ERRORS_TOTAL, stage="concurrency", error_type="rejected_busy") == before_busy_pipe + 1


def test_generator_provider_failure_records_timeout_metric():
    """Verify LLMAnswerGenerator._call_llm records timeout telemetry when llama_cpp reports timeout."""
    gen = LLMAnswerGenerator(provider="mock", allow_fallback=True)
    gen.effective_provider = "llama_cpp"
    gen.llama_cpp_provider = MagicMock()
    gen.llama_cpp_provider.generate.return_value = {
        "status": "timeout",
        "error_message": "Inference timed out",
    }

    before_to = _counter_val(LLM_TIMEOUT_ERRORS_TOTAL, provider="llama_cpp")
    text, meta = gen._call_llm("sys", "user")
    assert meta.get("fallback_used") is True
    assert _counter_val(LLM_TIMEOUT_ERRORS_TOTAL, provider="llama_cpp") == before_to + 1


# ==============================================================================
# PART 2: River ADWIN / KSWIN Drift Monitoring & Process-Boundary Telemetry
# ==============================================================================


def test_river_adwin_kswin_genuine_drift_attribution_and_no_duplicates(tmp_path):
    """
    Verify genuine ADWIN and KSWIN detection, exact feature attribution,
    last_drift_observation recording, and zero duplicate observations or events.
    """
    monitor = RiverDriftMonitor(
        persistence_manager=DriftPersistenceManager(storage_dir=tmp_path),
        environment="test",
    )

    # Phase 1: 45 short, low-keyword campus queries (baseline)
    for i in range(45):
        feats = extract_query_features(
            query=f"RVCE CSE syllabus {i}",
            retrieved_contexts=[{"text": "c1"}, {"text": "c2"}],
            timings={
                "retrieval_latency_seconds": 0.05,
                "context_assembly_latency_seconds": 0.005,
                "llm_generation_latency_seconds": 1.0,
                "total_query_latency_seconds": 1.055,
            },
        )
        monitor.observe(feats, is_simulated=False, experiment_id="pytest_genuine", phase="baseline")

    status_mid = monitor.get_status()
    assert status_mid["features"]["query_char_len"]["observations"] == 45
    assert status_mid["features"]["keyword_count"]["observations"] == 45

    # Phase 2: 55 shifted long, multi-keyword, different-category queries
    all_events = []
    for i in range(55):
        shifted_q = (
            f"Provide a comprehensive regulatory audit of RVCE placement internship salary package "
            f"hostel fee structure scholarship admission cutoff exam timetable circular policy {i} "
            f"including compliance clauses, departmental accreditation benchmarks, and historical trend comparisons."
        )
        feats = extract_query_features(
            query=shifted_q,
            retrieved_contexts=[{"text": f"c{k}"} for k in range(10)],
            timings={
                "retrieval_latency_seconds": 0.45,
                "context_assembly_latency_seconds": 0.05,
                "llm_generation_latency_seconds": 6.5,
                "total_query_latency_seconds": 7.0,
            },
        )
        evts = monitor.observe(feats, is_simulated=True, experiment_id="pytest_genuine", phase="drift_simulation")
        all_events.extend(evts)

    status_end = monitor.get_status()
    # Exactly 100 observations per feature — no double counting
    for fname, fstats in status_end["features"].items():
        assert fstats["observations"] == 100, f"Duplicate or missing observation on {fname}"

    # Genuine ADWIN and KSWIN drift events triggered
    detectors_triggered = {e["detector"] for e in all_events}
    features_triggered = {e["feature"] for e in all_events}
    assert "ADWIN" in detectors_triggered, f"Expected ADWIN drift event, got {all_events}"
    assert "KSWIN" in detectors_triggered, f"Expected KSWIN drift event, got {all_events}"
    assert "query_char_len" in features_triggered or "query_word_len" in features_triggered
    assert status_end["total_drift_events"] == len(all_events)

    # Check last_drift_observation populated for drifted features
    for feat in features_triggered:
        obs_num = status_end["features"][feat]["last_drift_observation"]
        assert isinstance(obs_num, int) and 45 <= obs_num <= 100


def test_process_boundary_drift_observe_updates_live_prometheus(tmp_path):
    """Verify POST /drift/observe updates in-process River monitor AND Prometheus metrics without double counting."""
    client = TestClient(app)

    fake_retriever = MagicMock()
    fake_retriever.retrieve.return_value = [
        {"chunk_id": "c1", "score": 0.88, "chunk": {"document_id": "d1", "chunk_id": "c1", "text": "RVCE CSE"}}
    ]

    local_monitor = RiverDriftMonitor(
        persistence_manager=DriftPersistenceManager(storage_dir=tmp_path),
        environment="production",
    )
    before_q = _counter_val(RAG_DRIFT_QUERIES_OBSERVED_TOTAL, environment="production")

    with patch("src.api.app.get_retriever", return_value=fake_retriever), patch(
        "src.api.app.get_drift_monitor", return_value=local_monitor
    ):
        resp = client.post(
            "/drift/observe",
            json={
                "query": "What is the RVCE CSE department placement record?",
                "top_k": 5,
                "is_simulated": False,
                "experiment_id": "pytest_boundary",
                "phase": "baseline",
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["experiment_id"] == "pytest_boundary"
    assert local_monitor.get_status()["features"]["query_char_len"]["observations"] == 1
    assert _counter_val(RAG_DRIFT_QUERIES_OBSERVED_TOTAL, environment="production") == before_q + 1


def test_section_k_retrain_signal_reflects_recent_drift(tmp_path):
    """Verify Section K rag_improvement_retrain_signal reads 1.0 after drift even after nominal recovery."""
    import time as _time
    from src.monitoring.metrics import RAG_IMPROVEMENT_RETRAIN_SIGNAL

    fake_monitor = MagicMock()
    fake_monitor.get_status.return_value = {
        "total_drift_events": 1,
        "features": {
            "query_char_len": {
                "observations": 120,
                "drift_count": 1,
                "last_value": 180.0,
                "last_drift_timestamp": _time.time() - 60,
                "status": "nominal",
            }
        },
    }

    with patch("src.monitoring.drift.get_drift_monitor", return_value=fake_monitor):
        _collect_governance_and_ci_metrics(root=tmp_path)
    assert float(RAG_IMPROVEMENT_RETRAIN_SIGNAL._value.get()) == 1.0


# ==============================================================================
# PART 3: Prometheus Exposition & Grafana Dashboard Query Compatibility
# ==============================================================================


def test_prometheus_metrics_exposition_and_zero_pii():
    """Verify /metrics exposes all Section E & River metrics with zero PII labels."""
    prime_error_metrics()
    client = TestClient(app)
    resp = client.get("/metrics")
    assert resp.status_code == 200
    body = resp.text

    required_metrics = [
        "http_client_errors_total",
        "http_server_errors_total",
        "backend_exceptions_total",
        "rag_pipeline_errors_total",
        "rag_generation_errors_total",
        "rag_retrieval_errors_total",
        "llm_timeout_errors_total",
        "rag_drift_queries_observed_total",
        "rag_drift_observations_total",
        "rag_drift_detected_total",
        "rag_drift_detector_status",
        "rag_drift_feature_value",
        "rag_drift_last_detection_timestamp",
        "rag_drift_last_detection_observation",
        "rag_drift_detector_errors_total",
    ]
    for metric_name in required_metrics:
        assert metric_name in body, f"Missing Prometheus metric: {metric_name}"

    # Zero PII or high-cardinality raw query strings in metric labels
    assert 'query="' not in body
    assert re.search(r"1RV\d{2}[A-Z]{2}\d{3}", body) is None
    assert "@rvce.edu.in" not in body


def test_grafana_dashboard_section_e_and_river_compatibility():
    """Verify Grafana dashboard UID, Section E panels (24-26), and all River panels are valid & synced."""
    if not PRIMARY_DASHBOARD.exists():
        pytest.skip("Grafana dashboard directory is not mounted inside container")

    primary = json.loads(PRIMARY_DASHBOARD.read_text(encoding="utf-8"))
    assert primary["uid"] == "rvce-mlops-rag-monitor"

    panels = {p["id"]: p for p in primary["panels"] if "id" in p}

    # Section E Panels 24, 25, 26
    p24_exprs = " ".join(t["expr"] for t in panels[24]["targets"])
    assert "http_client_errors_total" in p24_exprs

    p25_exprs = " ".join(t["expr"] for t in panels[25]["targets"])
    assert "http_server_errors_total" in p25_exprs
    assert "backend_exceptions_total" in p25_exprs

    p26_exprs = " ".join(t["expr"] for t in panels[26]["targets"])
    assert "rag_pipeline_errors_total" in p26_exprs
    assert "rag_generation_errors_total" in p26_exprs
    assert "rag_retrieval_errors_total" in p26_exprs
    assert "llm_timeout_errors_total" in p26_exprs

    # Section F River Panels 27-36 + 79-84 + Section K 66 & 68
    assert "rag_drift_queries_observed_total" in panels[27]["targets"][0]["expr"]
    assert "rag_drift_detected_total" in panels[28]["targets"][0]["expr"]
    assert "rag_drift_detector_status == 1" in panels[29]["targets"][0]["expr"]
    assert "rag_drift_detector_status == 0" in panels[30]["targets"][0]["expr"]
    assert "rag_drift_last_detection_timestamp" in panels[31]["targets"][0]["expr"]
    assert "rag_drift_detector_errors_total" in panels[32]["targets"][0]["expr"]
    assert "by (detector)" in panels[33]["targets"][0]["expr"]
    assert "by (feature)" in panels[34]["targets"][0]["expr"]
    assert "query_word_len" in panels[35]["targets"][0]["expr"]
    assert "query_char_len" in panels[35]["targets"][0]["expr"]
    assert "keyword_count" in panels[36]["targets"][0]["expr"]
    assert "category_index" in panels[36]["targets"][0]["expr"]
    assert "rag_improvement_retrain_signal" in panels[66]["targets"][0]["expr"]
    assert "rag_drift_detected_total" in panels[68]["targets"][1]["expr"]

    if HANDOFF_DASHBOARD.exists():
        handoff = json.loads(HANDOFF_DASHBOARD.read_text(encoding="utf-8"))
        assert handoff == primary, "Deployment handoff dashboard is out of sync with primary dashboard"
