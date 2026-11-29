"""MLOps package for RVCE Campus Information Assistant.
Provides MLflow experiment tracking, DVC linkage, and privacy-preserving metrics.
"""

from src.mlops.mlflow_tracker import MLflowTracker, get_tracker

__all__ = ["MLflowTracker", "get_tracker"]
