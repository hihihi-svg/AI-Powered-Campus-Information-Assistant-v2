"""
DeepEval RAG Evaluation Framework for RVCE Campus Information Assistant.
Phase 3 MLOps Pipeline Integration.
"""

from src.evaluation.deepeval_config import DeepEvalConfig, get_evaluation_config
from src.evaluation.custom_judge import CampusJudgeModel, get_judge_model
from src.evaluation.rag_test_case import create_rag_test_case, test_case_from_response
from src.evaluation.rag_metrics import build_rag_metrics, MetricExecutionResult
from src.evaluation.rag_evaluator import RAGEvaluator

__all__ = [
    "DeepEvalConfig",
    "get_evaluation_config",
    "CampusJudgeModel",
    "get_judge_model",
    "create_rag_test_case",
    "test_case_from_response",
    "build_rag_metrics",
    "MetricExecutionResult",
    "RAGEvaluator",
]
