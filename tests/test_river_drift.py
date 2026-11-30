"""
Automated Test Suite for River-Based Online Drift Detection.
Phase 3 MLOps Pipeline Integration.
"""

from __future__ import annotations

import tempfile
import threading
import time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from src.monitoring.drift.detector import RiverDriftMonitor
from src.monitoring.drift.features import extract_query_features
from src.monitoring.drift.persistence import DriftPersistenceManager
from src.monitoring.drift.simulation import BASELINE_DISTRIBUTIONS, sample_observation, run_drift_simulation
from src.monitoring.metrics import (
    RAG_DRIFT_OBSERVATIONS_TOTAL,
    RAG_DRIFT_DETECTED_TOTAL,
    RAG_DRIFT_DETECTOR_STATUS,
    RAG_DRIFT_FEATURE_VALUE,
    RAG_DRIFT_LAST_DETECTION_TIMESTAMP,
)


@pytest.fixture
def temp_persistence():
    with tempfile.TemporaryDirectory() as tmpdir:
        yield DriftPersistenceManager(storage_dir=tmpdir)


@pytest.fixture
def monitor(temp_persistence):
    mon = RiverDriftMonitor(persistence_manager=temp_persistence, environment="test")
    yield mon
    mon.reset()


def test_feature_extraction_privacy_and_values():
    """Verify that feature extraction is strictly privacy-preserving and produces numerical floats."""
    query = "What is the placement package for CSE department at RVCE in 2026?"
    contexts = [{"content": "sample chunk 1"}, {"content": "sample chunk 2"}, {"content": "sample chunk 3"}]
    timings = {
        "retrieval_latency_seconds": 0.042,
        "context_assembly_latency_seconds": 0.007,
        "llm_generation_latency_seconds": 11.8,
        "total_query_latency_seconds": 12.3,
    }

    features = extract_query_features(query, contexts, timings)

    # Check that raw query or text fields are NOT present in output
    assert "query" not in features
    assert "text" not in features
    assert "content" not in features

    # Verify expected numerical dimensions
    assert features["query_char_len"] == float(len(query.strip()))
    assert features["query_word_len"] == float(len(query.strip().split()))
    assert features["retrieved_chunks_count"] == 3.0
    assert features["retrieval_latency_seconds"] == 0.042
    assert features["total_query_latency_seconds"] == 12.3
    assert features["category_index"] == 1.0  # Matches placement pattern
    assert features["entity_count"] >= 2.0   # CSE, RVCE


def test_detector_initialization(monitor):
    """Verify that all ADWIN and KSWIN detectors are properly registered and nominal."""
    status = monitor.get_status()
    assert status["total_monitored_features"] == 10
    assert status["total_drift_events"] == 0

    features = status["features"]
    assert features["query_char_len"]["detector"] == "ADWIN"
    assert features["total_query_latency_seconds"]["detector"] == "ADWIN"
    assert features["retrieved_chunks_count"]["detector"] == "KSWIN"
    assert features["entity_count"]["detector"] == "KSWIN"

    for feat_name, feat_data in features.items():
        assert feat_data["status"] == "nominal"
        assert feat_data["observations"] == 0
        assert feat_data["drift_count"] == 0


def test_normal_traffic_no_drift(monitor):
    """Verify that normal observations matching the baseline do not trigger false drift alarms."""
    for _ in range(50):
        obs = sample_observation(BASELINE_DISTRIBUTIONS)
        events = monitor.observe(obs, is_simulated=False)
        assert len(events) == 0

    status = monitor.get_status()
    assert status["total_drift_events"] == 0
    for feat_data in status["features"].values():
        assert feat_data["observations"] == 50
        assert feat_data["drift_count"] == 0
        assert feat_data["status"] == "nominal"


def test_adwin_controlled_drift_detection(monitor):
    """Verify that ADWIN reliably detects a sharp mean shift in query character length."""
    # Warmup with normal baseline
    for _ in range(30):
        monitor.observe(sample_observation(BASELINE_DISTRIBUTIONS), is_simulated=True)

    # Inject sharp distribution shift: short queries -> long queries (mean 48 -> 350)
    drift_detected = False
    events_collected = []
    drifted_params = {k: dict(v) for k, v in BASELINE_DISTRIBUTIONS.items()}
    drifted_params["query_char_len"]["mean"] = 350.0
    drifted_params["query_char_len"]["std"] = 20.0
    drifted_params["query_char_len"]["min"] = 300.0
    drifted_params["query_char_len"]["max"] = 500.0

    for step in range(1, 60):
        obs = sample_observation(drifted_params)
        events = monitor.observe(obs, is_simulated=True, experiment_id="test_adwin_exp")
        for ev in events:
            if ev["feature"] == "query_char_len" and ev["detector"] == "ADWIN":
                drift_detected = True
                events_collected.append((step, ev))
                break
        if drift_detected:
            break

    assert drift_detected is True, "ADWIN failed to detect query_char_len distribution shift!"
    detection_step, ev = events_collected[0]
    assert ev["feature"] == "query_char_len"
    assert ev["detector"] == "ADWIN"
    assert ev["is_simulated"] is True
    assert ev["experiment_id"] == "test_adwin_exp"
    assert detection_step < 50


def test_kswin_controlled_drift_detection(monitor):
    """Verify that KSWIN reliably detects a distribution shift in retrieved chunk counts."""
    # Warmup with baseline to fill window (window_size=50)
    for _ in range(50):
        monitor.observe(sample_observation(BASELINE_DISTRIBUTIONS), is_simulated=True)

    # Inject discrete chunk count shift: 3 chunks -> 15 chunks
    drift_detected = False
    events_collected = []
    drifted_params = {k: dict(v) for k, v in BASELINE_DISTRIBUTIONS.items()}
    drifted_params["retrieved_chunks_count"]["mean"] = 15.0
    drifted_params["retrieved_chunks_count"]["std"] = 1.0
    drifted_params["retrieved_chunks_count"]["min"] = 12.0
    drifted_params["retrieved_chunks_count"]["max"] = 20.0

    for step in range(1, 60):
        obs = sample_observation(drifted_params)
        events = monitor.observe(obs, is_simulated=True, experiment_id="test_kswin_exp")
        for ev in events:
            if ev["feature"] == "retrieved_chunks_count" and ev["detector"] == "KSWIN":
                drift_detected = True
                events_collected.append((step, ev))
                break
        if drift_detected:
            break

    assert drift_detected is True, "KSWIN failed to detect retrieved_chunks_count shift!"
    detection_step, ev = events_collected[0]
    assert ev["feature"] == "retrieved_chunks_count"
    assert ev["detector"] == "KSWIN"


def test_state_persistence_and_restart_recovery(temp_persistence):
    """Verify that detector observation statistics survive backend restarts."""
    # Session 1: Create monitor and record observations
    mon1 = RiverDriftMonitor(persistence_manager=temp_persistence, environment="test")
    for _ in range(15):
        mon1.observe(sample_observation(BASELINE_DISTRIBUTIONS))
    mon1._save_state()

    # Session 2: Instantiate new monitor on same storage (simulating restart)
    mon2 = RiverDriftMonitor(persistence_manager=temp_persistence, environment="test")
    status2 = mon2.get_status()

    assert status2["features"]["query_char_len"]["observations"] == 15
    assert status2["features"]["total_query_latency_seconds"]["observations"] == 15
    assert status2["features"]["retrieved_chunks_count"]["observations"] == 15


def test_concurrent_observation_safety(monitor):
    """Verify that concurrent worker threads can submit observations without race conditions."""
    def worker_job():
        for _ in range(25):
            obs = sample_observation(BASELINE_DISTRIBUTIONS)
            monitor.observe(obs)

    threads = [threading.Thread(target=worker_job) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    status = monitor.get_status()
    # 4 threads * 25 observations = 100 observations per feature
    assert status["features"]["query_char_len"]["observations"] == 100
    assert status["features"]["retrieved_chunks_count"]["observations"] == 100


def test_failure_isolation():
    """Verify that a corrupted feature payload never raises an exception out of observe()."""
    mon = RiverDriftMonitor(environment="test")
    # Feed invalid NaN/types
    bad_features = {
        "query_char_len": "invalid_string_val",
        "retrieval_latency_seconds": None,
    }
    # Must not raise
    events = mon.observe(bad_features)
    assert isinstance(events, list)


def test_fastapi_drift_endpoints():
    """Verify the /drift API endpoints via FastAPI TestClient."""
    from src.api.app import app
    client = TestClient(app)

    # 1. GET /drift/status
    res_status = client.get("/drift/status")
    assert res_status.status_code == 200
    data = res_status.json()
    assert "total_monitored_features" in data
    assert "features" in data

    # 2. GET /drift/metrics
    res_metrics = client.get("/drift/metrics")
    assert res_metrics.status_code == 200
    metrics_data = res_metrics.json()
    assert metrics_data["total_monitored_features"] == 10

    # 3. GET /drift/events
    res_events = client.get("/drift/events")
    assert res_events.status_code == 200
    assert "events" in res_events.json()

    # 4. POST /drift/simulation (controlled query_length_drift)
    sim_payload = {
        "scenario": "query_length_drift",
        "warmup_steps": 20,
        "drift_steps": 30,
        "experiment_id": "test_api_sim",
    }
    res_sim = client.post("/drift/simulation", json=sim_payload)
    assert res_sim.status_code == 200
    sim_result = res_sim.json()
    assert sim_result["scenario"] == "query_length_drift"
    assert sim_result["warmup_observations"] == 20
    assert sim_result["drift_observations"] == 30
    assert sim_result["target_drift_detected"] is True

    # 5. POST /drift/reset without confirmation -> 400
    res_reset_bad = client.post("/drift/reset", json={"confirm": False})
    assert res_reset_bad.status_code == 400

    # 6. POST /drift/reset with confirmation -> 200
    res_reset_ok = client.post("/drift/reset", json={"confirm": True})
    assert res_reset_ok.status_code == 200
