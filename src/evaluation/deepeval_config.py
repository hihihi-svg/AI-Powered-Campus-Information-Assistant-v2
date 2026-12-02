"""
Configuration manager for DeepEval RAG evaluations.
Supports environment-based configuration, threshold management, judge model selection,
MLflow persistence settings, and anti-mock-contamination guards.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class DeepEvalConfig:
    """Configuration settings for DeepEval RAG evaluation pipeline."""

    judge_provider: str = "openai"  # "openai", "local_qwen", "mock"
    judge_model_name: str = "gpt-4o-mini"
    local_model_path: str = "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"

    # Metric Acceptance Thresholds
    faithfulness_threshold: float = 0.70
    answer_relevancy_threshold: float = 0.70
    contextual_relevancy_threshold: float = 0.70
    contextual_precision_threshold: float = 0.70
    contextual_recall_threshold: float = 0.70

    # Paths
    output_dir: Path = field(default_factory=lambda: Path("data/evaluation/deepeval"))
    benchmark_file: Optional[Path] = field(
        default_factory=lambda: Path("data/benchmark/benchmark_40.csv")
    )

    # Runtime & Governance behavior
    include_ground_truth_metrics: bool = True
    enable_langsmith_logging: bool = True
    enable_mlflow_logging: bool = True
    mlflow_experiment_name: str = "RVCE_DeepEval_Evaluations"
    allow_mock_fallback: bool = False
    min_sufficient_cases: int = 8
    timeout_seconds: float = 120.0
    strict_mode: bool = False

    @classmethod
    def from_env(cls) -> DeepEvalConfig:
        """Construct DeepEvalConfig inspecting active environment variables."""
        env_provider = os.getenv("DEEPEVAL_JUDGE_PROVIDER", "").strip().lower()
        has_openai = bool(os.getenv("OPENAI_API_KEY", "").strip())

        if not env_provider:
            if has_openai:
                env_provider = "openai"
            elif Path("models/qwen2.5-1.5b-instruct-q4_k_m.gguf").exists():
                env_provider = "local_qwen"
            else:
                env_provider = "mock"

        model_name = os.getenv(
            "DEEPEVAL_JUDGE_MODEL",
            "gpt-4o-mini" if env_provider == "openai" else ("qwen2.5-1.5b-instruct" if env_provider == "local_qwen" else "mock-judge"),
        )
        local_path = os.getenv("LLM_MODEL_PATH", "models/qwen2.5-1.5b-instruct-q4_k_m.gguf")

        def _float_env(key: str, default: float) -> float:
            try:
                return float(os.getenv(key, str(default)))
            except ValueError:
                return default

        def _int_env(key: str, default: int) -> int:
            try:
                return int(os.getenv(key, str(default)))
            except ValueError:
                return default

        out_path = Path(os.getenv("DEEPEVAL_OUTPUT_DIR", "data/evaluation/deepeval"))

        return cls(
            judge_provider=env_provider,
            judge_model_name=model_name,
            local_model_path=local_path,
            faithfulness_threshold=_float_env("DEEPEVAL_FAITHFULNESS_THRESHOLD", 0.70),
            answer_relevancy_threshold=_float_env("DEEPEVAL_ANSWER_RELEVANCY_THRESHOLD", 0.70),
            contextual_relevancy_threshold=_float_env("DEEPEVAL_CONTEXTUAL_RELEVANCY_THRESHOLD", 0.70),
            contextual_precision_threshold=_float_env("DEEPEVAL_CONTEXTUAL_PRECISION_THRESHOLD", 0.70),
            contextual_recall_threshold=_float_env("DEEPEVAL_CONTEXTUAL_RECALL_THRESHOLD", 0.70),
            output_dir=out_path,
            enable_langsmith_logging=os.getenv("LANGSMITH_TRACING", "false").lower() == "true",
            enable_mlflow_logging=os.getenv("DEEPEVAL_MLFLOW_LOGGING", "true").lower() == "true",
            mlflow_experiment_name=os.getenv("DEEPEVAL_MLFLOW_EXPERIMENT", "RVCE_DeepEval_Evaluations"),
            allow_mock_fallback=os.getenv("DEEPEVAL_ALLOW_MOCK_FALLBACK", "false").lower() == "true",
            min_sufficient_cases=_int_env("DEEPEVAL_MIN_SUFFICIENT_CASES", 8),
            timeout_seconds=_float_env("DEEPEVAL_TIMEOUT_SECONDS", 120.0),
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert configuration to dictionary for serialization."""
        return {
            "judge_provider": self.judge_provider,
            "judge_model_name": self.judge_model_name,
            "local_model_path": self.local_model_path,
            "thresholds": {
                "faithfulness": self.faithfulness_threshold,
                "answer_relevancy": self.answer_relevancy_threshold,
                "contextual_relevancy": self.contextual_relevancy_threshold,
                "contextual_precision": self.contextual_precision_threshold,
                "contextual_recall": self.contextual_recall_threshold,
            },
            "output_dir": str(self.output_dir),
            "include_ground_truth_metrics": self.include_ground_truth_metrics,
            "enable_langsmith_logging": self.enable_langsmith_logging,
            "enable_mlflow_logging": self.enable_mlflow_logging,
            "mlflow_experiment_name": self.mlflow_experiment_name,
            "allow_mock_fallback": self.allow_mock_fallback,
            "min_sufficient_cases": self.min_sufficient_cases,
            "timeout_seconds": self.timeout_seconds,
        }


def get_evaluation_config(**overrides: Any) -> DeepEvalConfig:
    """Factory helper to obtain a validated configuration instance with optional overrides."""
    cfg = DeepEvalConfig.from_env()
    for k, v in overrides.items():
        if hasattr(cfg, k) and v is not None:
            setattr(cfg, k, v)
    return cfg
