"""
Production-grade Online Drift Detection engine for RVCE Campus Assistant using River.
Implements ADWIN and KSWIN algorithms across privacy-preserving numerical features.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Dict, List, Optional

from river.drift import ADWIN, KSWIN

from src.monitoring.drift.persistence import DriftPersistenceManager

logger = logging.getLogger("river_drift")


class RiverDriftMonitor:
    """
    Online streaming drift detection engine managing ADWIN and KSWIN statistical tests.
    
    Architectural Mapping:
      - ADWIN: Used for continuous metrics with normal/unbounded distributions where
        detecting subtle changes in mean/variance across adaptive window partitions is critical
        (e.g., query lengths, component latencies).
      - KSWIN: Used for discrete, bounded, or multi-modal count distributions where the
        non-parametric Kolmogorov-Smirnov two-sample test detects shape/frequency distribution
        shifts without parametric assumptions (e.g., chunk counts, entity counts, topic indices).
    """

    def __init__(
        self,
        persistence_manager: Optional[DriftPersistenceManager] = None,
        environment: str = "production",
    ):
        self.persistence = persistence_manager or DriftPersistenceManager()
        self.environment = environment
        self._lock = threading.Lock()

        # Detector metadata and instances
        self.detectors: Dict[str, Any] = {}
        self.detector_types: Dict[str, str] = {}
        self.detector_configs: Dict[str, Dict[str, Any]] = {}
        self.feature_stats: Dict[str, Dict[str, Any]] = {}
        self.drift_events_in_memory: List[Dict[str, Any]] = []

        self._init_detectors()
        self._load_persisted_state()
        self._prime_prometheus_series()

    def _prime_prometheus_series(self) -> None:
        """Initializes bounded zero-valued Prometheus series so Grafana never shows 'No data'."""
        if self.environment == "test":
            return
        try:
            from src.monitoring.metrics import (
                RAG_DRIFT_DETECTED_TOTAL,
                RAG_DRIFT_DETECTOR_ERRORS_TOTAL,
                RAG_DRIFT_DETECTOR_STATUS,
                RAG_DRIFT_FEATURE_VALUE,
                RAG_DRIFT_LAST_DETECTION_OBSERVATION,
                RAG_DRIFT_LAST_DETECTION_TIMESTAMP,
                RAG_DRIFT_OBSERVATIONS_TOTAL,
                RAG_DRIFT_QUERIES_OBSERVED_TOTAL,
            )
            RAG_DRIFT_QUERIES_OBSERVED_TOTAL.labels(environment=self.environment).inc(0)
            for det_name in ("ADWIN", "KSWIN"):
                RAG_DRIFT_DETECTOR_ERRORS_TOTAL.labels(detector=det_name).inc(0)
            for feature_name, det_type in self.detector_types.items():
                stats = self.feature_stats[feature_name]
                status_val = 0.0 if stats.get("status") == "drift_detected" else 1.0
                RAG_DRIFT_DETECTOR_STATUS.labels(detector=det_type, feature=feature_name).set(status_val)
                if stats.get("observations", 0) > 0:
                    RAG_DRIFT_FEATURE_VALUE.labels(feature=feature_name).set(float(stats.get("last_value", 0.0)))
                RAG_DRIFT_OBSERVATIONS_TOTAL.labels(
                    detector=det_type, feature=feature_name, environment=self.environment
                ).inc(0)
                RAG_DRIFT_DETECTED_TOTAL.labels(
                    detector=det_type, feature=feature_name, environment=self.environment
                ).inc(0)
                last_ts = stats.get("last_drift_timestamp")
                if last_ts is not None and float(last_ts) > 0:
                    RAG_DRIFT_LAST_DETECTION_TIMESTAMP.labels(
                        detector=det_type, feature=feature_name
                    ).set(float(last_ts))
                last_obs = stats.get("last_drift_observation")
                if last_obs is not None and int(last_obs) > 0:
                    RAG_DRIFT_LAST_DETECTION_OBSERVATION.labels(
                        detector=det_type, feature=feature_name
                    ).set(float(last_obs))
        except Exception as exc:
            logger.debug("Prometheus series priming skipped: %s", exc)

    def _init_detectors(self) -> None:
        """Initializes calibrated ADWIN and KSWIN detectors for each monitored feature."""
        # --- A. ADWIN Detectors (Continuous / Latency / Text Size) ---
        adwin_features = [
            ("query_char_len", {"delta": 0.002}),
            ("query_word_len", {"delta": 0.002}),
            ("retrieval_latency_seconds", {"delta": 0.005}),
            ("context_assembly_latency_seconds", {"delta": 0.005}),
            ("llm_generation_latency_seconds", {"delta": 0.005}),
            ("total_query_latency_seconds", {"delta": 0.005}),
        ]
        for feature, cfg in adwin_features:
            self.detectors[feature] = ADWIN(delta=cfg["delta"])
            self.detector_types[feature] = "ADWIN"
            self.detector_configs[feature] = cfg
            self.feature_stats[feature] = {
                "observations": 0,
                "drift_count": 0,
                "last_value": 0.0,
                "last_drift_timestamp": None,
                "last_drift_observation": None,
                "status": "nominal",
            }

        # --- B. KSWIN Detectors (Discrete / Multi-modal / Non-parametric) ---
        kswin_features = [
            ("retrieved_chunks_count", {"window_size": 50, "stat_size": 20, "alpha": 0.005}),
            ("entity_count", {"window_size": 50, "stat_size": 20, "alpha": 0.005}),
            ("keyword_count", {"window_size": 50, "stat_size": 20, "alpha": 0.005}),
            ("category_index", {"window_size": 50, "stat_size": 20, "alpha": 0.005}),
        ]
        for feature, cfg in kswin_features:
            self.detectors[feature] = KSWIN(
                window_size=cfg["window_size"],
                stat_size=cfg["stat_size"],
                alpha=cfg["alpha"],
            )
            self.detector_types[feature] = "KSWIN"
            self.detector_configs[feature] = cfg
            self.feature_stats[feature] = {
                "observations": 0,
                "drift_count": 0,
                "last_value": 0.0,
                "last_drift_timestamp": None,
                "last_drift_observation": None,
                "status": "nominal",
            }

    def _load_persisted_state(self) -> None:
        """Restores observation counters and historical stats from local storage."""
        state = self.persistence.load_state()
        if state and "feature_stats" in state:
            for feature, stats in state["feature_stats"].items():
                if feature in self.feature_stats:
                    self.feature_stats[feature]["observations"] = stats.get("observations", 0)
                    self.feature_stats[feature]["drift_count"] = stats.get("drift_count", 0)
                    self.feature_stats[feature]["last_value"] = stats.get("last_value", 0.0)
                    self.feature_stats[feature]["last_drift_timestamp"] = stats.get("last_drift_timestamp")
                    self.feature_stats[feature]["last_drift_observation"] = stats.get("last_drift_observation")
            logger.info("Restored drift detector stats for %d features", len(state["feature_stats"]))

    def observe(
        self,
        features: Dict[str, float],
        is_simulated: bool = False,
        experiment_id: Optional[str] = None,
        phase: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Ingests an observation vector, updates River detectors, and flags statistical drift.
        Thread-safe and fail-safe: failures never propagate to RAG queries.
        """
        detected_events = []
        now = time.time()
        env_label = "simulated" if is_simulated else self.environment

        with self._lock:
            self._record_prometheus_query_observation(env_label)
            for feature_name, value in features.items():
                if feature_name not in self.detectors:
                    continue

                detector = self.detectors[feature_name]
                detector_type = self.detector_types[feature_name]
                stats = self.feature_stats[feature_name]

                try:
                    num_val = float(value)
                    stats["observations"] += 1
                    stats["last_value"] = num_val

                    # Update River online detector (River 0.27+ updates in-place and sets drift_detected)
                    detector.update(num_val)

                    # Update Prometheus metrics
                    self._record_prometheus_observation(feature_name, detector_type, num_val, env_label)

                    # Check for statistical drift
                    if detector.drift_detected:
                        stats["drift_count"] += 1
                        stats["last_drift_timestamp"] = now
                        stats["last_drift_observation"] = stats["observations"]
                        stats["status"] = "drift_detected"

                        event = {
                            "timestamp": now,
                            "detector": detector_type,
                            "feature": feature_name,
                            "value": num_val,
                            "observation_number": stats["observations"],
                            "is_simulated": is_simulated,
                            "experiment_id": experiment_id or ("sim" if is_simulated else "live"),
                            "phase": phase or ("simulated" if is_simulated else "live"),
                            "config": self.detector_configs[feature_name],
                        }
                        detected_events.append(event)
                        self.drift_events_in_memory.append(event)
                        if len(self.drift_events_in_memory) > 200:
                            self.drift_events_in_memory.pop(0)

                        # Persist event
                        self.persistence.record_event(event)

                        # Update Prometheus drift counter & gauges
                        self._record_prometheus_drift(
                            feature_name, detector_type, now, env_label, obs_number=stats["observations"]
                        )

                        logger.warning(
                            "Drift declared by %s on '%s' (val=%.3f, obs=%d, simulated=%s, exp=%s)",
                            detector_type,
                            feature_name,
                            num_val,
                            stats["observations"],
                            is_simulated,
                            event["experiment_id"],
                        )
                    else:
                        stats["status"] = "nominal"
                        self._set_prometheus_status(feature_name, detector_type, 1.0)

                except Exception as e:
                    logger.error("Error updating %s on '%s': %s", detector_type, feature_name, e)
                    self._record_prometheus_error(detector_type)

            # Periodically persist rolling state (every 10 feature updates or on drift)
            total_obs = sum(s["observations"] for s in self.feature_stats.values())
            if detected_events or (total_obs % 10 == 0):
                self._save_state()

        return detected_events

    def _save_state(self) -> None:
        """Persists rolling counts and feature statuses."""
        state = {
            "saved_at": time.time(),
            "environment": self.environment,
            "feature_stats": self.feature_stats,
            "detector_configs": self.detector_configs,
        }
        self.persistence.save_state(state)

    def get_status(self) -> Dict[str, Any]:
        """Returns comprehensive real-time status of all drift detectors."""
        with self._lock:
            features_summary = {}
            for feat, stats in self.feature_stats.items():
                det = self.detectors[feat]
                features_summary[feat] = {
                    "detector": self.detector_types[feat],
                    "status": stats["status"],
                    "observations": stats["observations"],
                    "drift_count": stats["drift_count"],
                    "last_value": stats["last_value"],
                    "last_drift_timestamp": stats["last_drift_timestamp"],
                    "last_drift_observation": stats.get("last_drift_observation"),
                    "config": self.detector_configs[feat],
                    "window_size": getattr(det, "width", getattr(det, "window_size", None)),
                }

            return {
                "timestamp": time.time(),
                "environment": self.environment,
                "total_monitored_features": len(self.detectors),
                "total_drift_events": sum(s["drift_count"] for s in self.feature_stats.values()),
                "features": features_summary,
            }

    def get_recent_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Returns the most recent drift events from memory and persistent log."""
        with self._lock:
            # First check persistent store
            stored = self.persistence.load_events(limit=limit)
            if stored:
                return stored
            # Fall back to in-memory events
            return list(reversed(self.drift_events_in_memory[-limit:]))

    def reset(self) -> None:
        """Resets all detectors and clears persisted state."""
        with self._lock:
            self.detectors.clear()
            self.detector_types.clear()
            self.detector_configs.clear()
            self.feature_stats.clear()
            self.drift_events_in_memory.clear()
            self._init_detectors()
            self.persistence.clear()
            self._prime_prometheus_series()
            logger.info("River drift detectors have been reset to factory state.")

    # --------------------------------------------------------------------------
    # Prometheus Telemetry Integration (Lazy Binding)
    # --------------------------------------------------------------------------

    def _record_prometheus_query_observation(self, env_label: str) -> None:
        if self.environment == "test":
            return
        try:
            from src.monitoring.metrics import RAG_DRIFT_QUERIES_OBSERVED_TOTAL
            RAG_DRIFT_QUERIES_OBSERVED_TOTAL.labels(environment=env_label).inc()
        except Exception:
            pass

    def _record_prometheus_observation(
        self,
        feature: str,
        detector: str,
        value: float,
        env_label: Optional[str] = None,
    ) -> None:
        if self.environment == "test":
            return
        try:
            from src.monitoring.metrics import (
                RAG_DRIFT_FEATURE_VALUE,
                RAG_DRIFT_OBSERVATIONS_TOTAL,
            )
            RAG_DRIFT_OBSERVATIONS_TOTAL.labels(
                detector=detector,
                feature=feature,
                environment=env_label or self.environment,
            ).inc()
            RAG_DRIFT_FEATURE_VALUE.labels(feature=feature).set(value)
        except Exception:
            pass

    def _record_prometheus_drift(
        self,
        feature: str,
        detector: str,
        timestamp: float,
        env_label: Optional[str] = None,
        obs_number: Optional[int] = None,
    ) -> None:
        if self.environment == "test":
            return
        try:
            from src.monitoring.metrics import (
                RAG_DRIFT_DETECTED_TOTAL,
                RAG_DRIFT_DETECTOR_STATUS,
                RAG_DRIFT_LAST_DETECTION_OBSERVATION,
                RAG_DRIFT_LAST_DETECTION_TIMESTAMP,
            )
            RAG_DRIFT_DETECTED_TOTAL.labels(
                detector=detector,
                feature=feature,
                environment=env_label or self.environment,
            ).inc()
            RAG_DRIFT_LAST_DETECTION_TIMESTAMP.labels(
                detector=detector,
                feature=feature,
            ).set(timestamp)
            if obs_number is not None:
                RAG_DRIFT_LAST_DETECTION_OBSERVATION.labels(
                    detector=detector,
                    feature=feature,
                ).set(float(obs_number))
            RAG_DRIFT_DETECTOR_STATUS.labels(
                detector=detector,
                feature=feature,
            ).set(0.0)  # Drift state indicator
        except Exception:
            pass

    def _set_prometheus_status(self, feature: str, detector: str, status_val: float) -> None:
        if self.environment == "test":
            return
        try:
            from src.monitoring.metrics import RAG_DRIFT_DETECTOR_STATUS
            RAG_DRIFT_DETECTOR_STATUS.labels(
                detector=detector,
                feature=feature,
            ).set(status_val)
        except Exception:
            pass

    def _record_prometheus_error(self, detector: str) -> None:
        if self.environment == "test":
            return
        try:
            from src.monitoring.metrics import RAG_DRIFT_DETECTOR_ERRORS_TOTAL
            RAG_DRIFT_DETECTOR_ERRORS_TOTAL.labels(detector=detector).inc()
        except Exception:
            pass


# Global singleton instance
_GLOBAL_DRIFT_MONITOR: Optional[RiverDriftMonitor] = None
_INIT_LOCK = threading.Lock()


def get_drift_monitor() -> RiverDriftMonitor:
    """Returns the process-wide RiverDriftMonitor singleton."""
    global _GLOBAL_DRIFT_MONITOR
    if _GLOBAL_DRIFT_MONITOR is None:
        with _INIT_LOCK:
            if _GLOBAL_DRIFT_MONITOR is None:
                _GLOBAL_DRIFT_MONITOR = RiverDriftMonitor()
    return _GLOBAL_DRIFT_MONITOR
