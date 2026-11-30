"""
Controlled Baseline Initialization and Drift Simulation Harness.
Generates empirical baseline distributions, normal traffic streams, and controlled
distribution shift scenarios to validate River online drift detection.
"""

from __future__ import annotations

import logging
import random
import time
from typing import Any, Dict, List, Optional

from src.monitoring.drift.detector import RiverDriftMonitor

logger = logging.getLogger("drift_simulation")

# Representative empirical statistics from the RVCE Campus Information Assistant RAG pipeline
BASELINE_DISTRIBUTIONS = {
    "query_char_len": {"mean": 48.0, "std": 12.0, "min": 15.0, "max": 120.0},
    "query_word_len": {"mean": 7.5, "std": 2.5, "min": 2.0, "max": 20.0},
    "entity_count": {"mean": 1.2, "std": 0.8, "min": 0.0, "max": 4.0},
    "keyword_count": {"mean": 5.0, "std": 1.8, "min": 1.0, "max": 12.0},
    "category_index": {"mean": 1.0, "std": 1.2, "min": 0.0, "max": 4.0},
    "retrieved_chunks_count": {"mean": 3.0, "std": 0.5, "min": 1.0, "max": 5.0},
    "retrieval_latency_seconds": {"mean": 0.045, "std": 0.015, "min": 0.01, "max": 0.15},
    "context_assembly_latency_seconds": {"mean": 0.008, "std": 0.003, "min": 0.002, "max": 0.03},
    "llm_generation_latency_seconds": {"mean": 12.5, "std": 3.0, "min": 4.0, "max": 22.0},
    "total_query_latency_seconds": {"mean": 13.0, "std": 3.2, "min": 4.5, "max": 23.0},
}


def sample_observation(distribution_params: Optional[Dict[str, Dict[str, float]]] = None) -> Dict[str, float]:
    """Generates a single synthetic observation sampled from specified Gaussian distributions."""
    params = distribution_params or BASELINE_DISTRIBUTIONS
    obs = {}
    for feature, dist in params.items():
        val = random.gauss(dist["mean"], dist["std"])
        val = max(dist["min"], min(dist["max"], val))
        obs[feature] = round(val, 4)
    return obs


def run_drift_simulation(
    monitor: RiverDriftMonitor,
    scenario: str = "query_length_drift",
    warmup_steps: int = 40,
    drift_steps: int = 50,
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Executes a controlled online stream simulation:
      1. Warmup Phase: Feeds normal baseline observations to stabilize sliding windows.
      2. Drift Phase: Injects a specific distribution shift and records detection latency.
    """
    exp_id = experiment_id or f"sim_{scenario}_{int(time.time())}"
    logger.info("Starting drift simulation: %s (exp_id=%s)", scenario, exp_id)

    # Clone baseline parameters for shift injection
    drifted_params = {k: dict(v) for k, v in BASELINE_DISTRIBUTIONS.items()}

    if scenario == "query_length_drift":
        # Simulates sudden user behavior shift toward verbose prompts / long document queries
        drifted_params["query_char_len"]["mean"] = 240.0
        drifted_params["query_char_len"]["std"] = 35.0
        drifted_params["query_char_len"]["max"] = 500.0
        drifted_params["query_word_len"]["mean"] = 35.0
        drifted_params["query_word_len"]["std"] = 8.0
        drifted_params["query_word_len"]["max"] = 80.0
        target_detector = "ADWIN"
        target_feature = "query_char_len"

    elif scenario == "latency_spike_drift":
        # Simulates CPU degradation or queue contention causing a multi-fold latency increase
        drifted_params["retrieval_latency_seconds"]["mean"] = 0.380
        drifted_params["retrieval_latency_seconds"]["std"] = 0.080
        drifted_params["llm_generation_latency_seconds"]["mean"] = 38.0
        drifted_params["llm_generation_latency_seconds"]["std"] = 6.0
        drifted_params["total_query_latency_seconds"]["mean"] = 39.5
        drifted_params["total_query_latency_seconds"]["std"] = 6.5
        target_detector = "ADWIN"
        target_feature = "total_query_latency_seconds"

    elif scenario == "retrieval_chunks_drift":
        # Simulates change in retrieval density (retrieving 12-15 chunks instead of 3)
        drifted_params["retrieved_chunks_count"]["mean"] = 14.0
        drifted_params["retrieved_chunks_count"]["std"] = 2.0
        drifted_params["retrieved_chunks_count"]["max"] = 20.0
        target_detector = "KSWIN"
        target_feature = "retrieved_chunks_count"

    elif scenario == "entity_count_drift":
        # Simulates shift from generic queries to highly specific multi-entity queries
        drifted_params["entity_count"]["mean"] = 5.0
        drifted_params["entity_count"]["std"] = 1.0
        drifted_params["entity_count"]["max"] = 10.0
        target_detector = "KSWIN"
        target_feature = "entity_count"

    elif scenario == "no_drift_normal":
        # Control experiment: normal baseline distribution continues
        target_detector = "None"
        target_feature = "None"

    else:
        raise ValueError(f"Unknown simulation scenario: {scenario}")

    # Phase 1: Baseline Warmup
    warmup_events = []
    for _ in range(warmup_steps):
        obs = sample_observation(BASELINE_DISTRIBUTIONS)
        events = monitor.observe(obs, is_simulated=True, experiment_id=f"{exp_id}_warmup")
        warmup_events.extend(events)

    # Phase 2: Injected Drift Stream
    drift_events = []
    detection_step = None

    for step in range(1, drift_steps + 1):
        obs = sample_observation(drifted_params)
        events = monitor.observe(obs, is_simulated=True, experiment_id=exp_id)
        if events:
            drift_events.extend(events)
            if detection_step is None:
                for ev in events:
                    if ev["feature"] == target_feature:
                        detection_step = step
                        break

    return {
        "experiment_id": exp_id,
        "scenario": scenario,
        "target_detector": target_detector,
        "target_feature": target_feature,
        "warmup_observations": warmup_steps,
        "drift_observations": drift_steps,
        "false_positives_in_warmup": len(warmup_events),
        "total_drift_events_detected": len(drift_events),
        "target_drift_detected": detection_step is not None,
        "detection_delay_observations": detection_step,
        "events": drift_events,
    }
