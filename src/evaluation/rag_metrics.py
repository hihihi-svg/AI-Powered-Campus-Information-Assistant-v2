"""
DeepEval RAG Metric builders and executors for RVCE Campus Assistant.
Implements:
  1. FaithfulnessMetric (Hallucination detection against retrieved context)
  2. AnswerRelevancyMetric (Query-Answer alignment)
  3. ContextualRelevancyMetric (Query-Retrieval chunk relevance)
  4. ContextualPrecisionMetric (Retrieval ranking quality; requires ground-truth)
  5. ContextualRecallMetric (Retrieval completeness; requires ground-truth)
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union

from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    ContextualRelevancyMetric,
    FaithfulnessMetric,
)
from deepeval.test_case import LLMTestCase

from src.evaluation.custom_judge import CampusJudgeModel, get_judge_model
from src.evaluation.deepeval_config import DeepEvalConfig, get_evaluation_config

logger = logging.getLogger("rag_metrics")


@dataclass
class MetricExecutionResult:
    """Standardized result envelope for an individual metric execution."""

    name: str
    score: Optional[float]
    threshold: float
    success: bool
    skipped: bool = False
    reason: Optional[str] = None
    execution_time_seconds: float = 0.0
    error: Optional[str] = None
    requires_ground_truth: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Convert metric result to serializable dictionary."""
        return {
            "name": self.name,
            "score": round(self.score, 4) if self.score is not None else None,
            "threshold": self.threshold,
            "success": self.success,
            "skipped": self.skipped,
            "reason": self.reason,
            "execution_time_seconds": round(self.execution_time_seconds, 3),
            "error": self.error,
            "requires_ground_truth": self.requires_ground_truth,
        }


def build_rag_metrics(
    config: Optional[DeepEvalConfig] = None,
    judge_model: Optional[CampusJudgeModel] = None,
) -> Dict[str, Any]:
    """
    Instantiate and configure all 5 DeepEval RAG metrics with the configured judge model.

    Args:
        config: Evaluation configuration settings (thresholds, timeouts, etc.).
        judge_model: Initialized CampusJudgeModel instance.

    Returns:
        Dictionary mapping metric names to instantiated DeepEval metric objects.
    """
    cfg = config or get_evaluation_config()
    judge = judge_model or get_judge_model(
        provider=cfg.judge_provider,
        model_name=cfg.judge_model_name,
        local_model_path=cfg.local_model_path,
    )

    metrics = {
        "faithfulness": FaithfulnessMetric(
            threshold=cfg.faithfulness_threshold,
            model=judge,
            include_reason=True,
        ),
        "answer_relevancy": AnswerRelevancyMetric(
            threshold=cfg.answer_relevancy_threshold,
            model=judge,
            include_reason=True,
        ),
        "contextual_relevancy": ContextualRelevancyMetric(
            threshold=cfg.contextual_relevancy_threshold,
            model=judge,
            include_reason=True,
        ),
        "contextual_precision": ContextualPrecisionMetric(
            threshold=cfg.contextual_precision_threshold,
            model=judge,
            include_reason=True,
        ),
        "contextual_recall": ContextualRecallMetric(
            threshold=cfg.contextual_recall_threshold,
            model=judge,
            include_reason=True,
        ),
    }

    return metrics


def execute_metric_safely(
    metric_name: str,
    metric_obj: Any,
    test_case: LLMTestCase,
    requires_ground_truth: bool = False,
) -> MetricExecutionResult:
    """
    Execute a single metric against an LLMTestCase with defensive error handling and skipped logic.

    Args:
        metric_name: Friendly identifier for the metric.
        metric_obj: DeepEval metric instance.
        test_case: The LLMTestCase containing query, context, and outputs.
        requires_ground_truth: Whether the metric strictly requires expected_output.

    Returns:
        MetricExecutionResult detailing score, pass/fail status, and explanation.
    """
    threshold = getattr(metric_obj, "threshold", 0.70)

    # Check ground-truth prerequisite
    if requires_ground_truth and not test_case.expected_output:
        logger.info("Skipping '%s': test case has no ground-truth expected_output.", metric_name)
        return MetricExecutionResult(
            name=metric_name,
            score=None,
            threshold=threshold,
            success=False,
            skipped=True,
            reason="Skipped: metric requires expected_output (ground truth) which was not provided.",
            execution_time_seconds=0.0,
            requires_ground_truth=True,
        )

    t0 = time.time()
    try:
        metric_obj.measure(test_case)
        elapsed = time.time() - t0

        raw_score = getattr(metric_obj, "score", None)
        success = getattr(metric_obj, "is_successful", lambda: raw_score >= threshold)()
        reason = getattr(metric_obj, "reason", None) or "Evaluation completed successfully."

        return MetricExecutionResult(
            name=metric_name,
            score=float(raw_score) if raw_score is not None else None,
            threshold=threshold,
            success=bool(success),
            skipped=False,
            reason=str(reason),
            execution_time_seconds=elapsed,
            requires_ground_truth=requires_ground_truth,
        )
    except Exception as e:
        elapsed = time.time() - t0
        logger.error("Error executing metric '%s': %s", metric_name, e, exc_info=True)
        return MetricExecutionResult(
            name=metric_name,
            score=None,
            threshold=threshold,
            success=False,
            skipped=False,
            reason=f"Execution failed: {str(e)}",
            execution_time_seconds=elapsed,
            error=str(e),
            requires_ground_truth=requires_ground_truth,
        )
