"""
River-based Online Drift Detection Package for RVCE Campus Assistant.
"""

from src.monitoring.drift.detector import RiverDriftMonitor, get_drift_monitor
from src.monitoring.drift.features import extract_query_features
from src.monitoring.drift.persistence import DriftPersistenceManager
from src.monitoring.drift.simulation import run_drift_simulation

__all__ = [
    "RiverDriftMonitor",
    "get_drift_monitor",
    "extract_query_features",
    "DriftPersistenceManager",
    "run_drift_simulation",
]
