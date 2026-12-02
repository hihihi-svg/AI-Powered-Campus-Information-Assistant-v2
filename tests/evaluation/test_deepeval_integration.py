"""
Unit and integration tests for DeepEval RAG evaluation pipeline.
Tests configuration, test case creation, metric execution, ground-truth skipping, and report export.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from deepeval.test_case import LLMTestCase

from src.evaluation.custom_judge import CampusJudgeModel
from src.evaluation.deepeval_config import DeepEvalConfig, get_evaluation_config
from src.evaluation.rag_evaluator import RAGEvaluator
from src.evaluation.rag_metrics import build_rag_metrics, execute_metric_safely
from src.evaluation.rag_test_case import create_rag_test_case, test_case_from_response


@pytest.fixture
def mock_judge() -> CampusJudgeModel:
    return CampusJudgeModel(provider="mock")


@pytest.fixture
def sample_test_case_with_gt() -> LLMTestCase:
    return create_rag_test_case(
        query="Who is the principal of RVCE?",
        actual_output="Dr. K. N. Subramanya is the Principal of RV College of Engineering [Document ID: rvce_exec | Chunk ID: c_001].",
        retrieval_context=[
            "Dr. K. N. Subramanya is the Principal of RV College of Engineering (RVCE), Bengaluru.",
            "Contact RV College of Engineering | Principal: Dr. K. N. Subramanya.",
        ],
        expected_output="Dr. K. N. Subramanya is the Principal of RVCE.",
        metadata={"source_ids": ["rvce_exec"], "verified_citations": ["c_001"]},
        name="test_principal_gt",
    )


@pytest.fixture
def sample_test_case_without_gt() -> LLMTestCase:
    return create_rag_test_case(
        query="What are the library timings at RVCE?",
        actual_output="The RVCE central library operates from 9:00 AM to 9:00 PM on all working days.",
        retrieval_context=[
            "RVCE Central Library is open from 9:00 AM to 9:00 PM from Monday through Saturday.",
        ],
        expected_output=None,  # No ground truth
        metadata={"source_ids": ["lib_docs"]},
        name="test_library_no_gt",
    )


def test_deepeval_config_defaults():
    cfg = get_evaluation_config()
    assert cfg.faithfulness_threshold == 0.70
    assert cfg.answer_relevancy_threshold == 0.70
    assert cfg.contextual_relevancy_threshold == 0.70
    assert cfg.contextual_precision_threshold == 0.70
    assert cfg.contextual_recall_threshold == 0.70
    assert isinstance(cfg.output_dir, Path)
    cfg_dict = cfg.to_dict()
    assert "thresholds" in cfg_dict
    assert cfg_dict["thresholds"]["faithfulness"] == 0.70


def test_custom_judge_mock(mock_judge: CampusJudgeModel):
    assert mock_judge.get_model_name() == "mock:mock-judge"
    resp = mock_judge.generate("generate_truths from context")
    assert "truth" in resp.lower() or "truths" in resp.lower() or "campus" in resp.lower()


def test_create_rag_test_case(sample_test_case_with_gt: LLMTestCase):
    tc = sample_test_case_with_gt
    assert tc.input == "Who is the principal of RVCE?"
    assert "Subramanya" in tc.actual_output
    assert len(tc.retrieval_context) == 2
    assert tc.expected_output == "Dr. K. N. Subramanya is the Principal of RVCE."
    meta = tc.metadata or getattr(tc, "additional_metadata", {})
    assert meta["source_ids"] == ["rvce_exec"]


def test_test_case_from_response_mapping():
    resp_dict = {
        "query": "Where is RVCE located?",
        "answer": "RV College of Engineering is located on Mysuru Road, Bengaluru.",
        "is_grounded": True,
        "citation_precision": 1.0,
        "citations": ["doc_loc_001"],
        "retrieval_context": ["RVCE is situated on Mysore Road, RV Vidyaniketan Post, Bengaluru."],
    }
    tc = test_case_from_response(
        query="Where is RVCE located?",
        response_data=resp_dict,
        expected_output="RVCE is on Mysuru Road, Bengaluru.",
    )
    assert tc.input == "Where is RVCE located?"
    assert "Mysuru Road" in tc.actual_output
    assert len(tc.retrieval_context) == 1
    meta = tc.metadata or getattr(tc, "additional_metadata", {})
    assert meta["is_grounded"] is True
    assert meta["citation_precision"] == 1.0


def test_build_rag_metrics(mock_judge: CampusJudgeModel):
    metrics = build_rag_metrics(judge_model=mock_judge)
    assert "faithfulness" in metrics
    assert "answer_relevancy" in metrics
    assert "contextual_relevancy" in metrics
    assert "contextual_precision" in metrics
    assert "contextual_recall" in metrics


def test_metric_execution_skips_missing_ground_truth(
    mock_judge: CampusJudgeModel,
    sample_test_case_without_gt: LLMTestCase,
):
    metrics = build_rag_metrics(judge_model=mock_judge)

    # Contextual precision requires ground truth
    prec_result = execute_metric_safely(
        "contextual_precision",
        metrics["contextual_precision"],
        sample_test_case_without_gt,
        requires_ground_truth=True,
    )
    assert prec_result.skipped is True
    assert prec_result.score is None
    assert "requires expected_output" in prec_result.reason

    # Contextual recall requires ground truth
    rec_result = execute_metric_safely(
        "contextual_recall",
        metrics["contextual_recall"],
        sample_test_case_without_gt,
        requires_ground_truth=True,
    )
    assert rec_result.skipped is True
    assert rec_result.score is None
    assert "requires expected_output" in rec_result.reason


def test_metric_execution_with_ground_truth(
    mock_judge: CampusJudgeModel,
    sample_test_case_with_gt: LLMTestCase,
):
    metrics = build_rag_metrics(judge_model=mock_judge)

    faith_result = execute_metric_safely(
        "faithfulness",
        metrics["faithfulness"],
        sample_test_case_with_gt,
        requires_ground_truth=False,
    )
    assert faith_result.skipped is False
    assert faith_result.score is not None

    prec_result = execute_metric_safely(
        "contextual_precision",
        metrics["contextual_precision"],
        sample_test_case_with_gt,
        requires_ground_truth=True,
    )
    assert prec_result.skipped is False


def test_evaluator_batch_and_export(
    mock_judge: CampusJudgeModel,
    sample_test_case_with_gt: LLMTestCase,
    sample_test_case_without_gt: LLMTestCase,
    tmp_path: Path,
):
    cfg = DeepEvalConfig(
        judge_provider="mock",
        output_dir=tmp_path / "deepeval_out",
    )
    evaluator = RAGEvaluator(config=cfg, judge_model=mock_judge)

    report = evaluator.evaluate_batch(
        [sample_test_case_with_gt, sample_test_case_without_gt],
        export_reports=True,
    )

    assert report["total_cases_evaluated"] == 2
    assert "faithfulness" in report["aggregates"]
    assert "contextual_precision" in report["aggregates"]
    # Exactly one case had ground truth, so skipped count should be 1
    assert report["aggregates"]["contextual_precision"]["skipped_count"] == 1

    # Verify JSON and CSV exported
    json_files = list(cfg.output_dir.glob("*.json"))
    csv_files = list(cfg.output_dir.glob("*.csv"))
    assert len(json_files) >= 1
    assert len(csv_files) >= 1

    # Verify JSON content
    with open(json_files[0], "r", encoding="utf-8") as f:
        data = json.load(f)
        assert data["evaluation_framework"] == "DeepEval"
        assert len(data["test_cases"]) == 2
        assert data["is_mock_judge"] is True
        assert data["sample_sufficiency"] == "insufficient_sample"
    assert (cfg.output_dir / "eval_history.jsonl").exists()


def test_real_judge_does_not_silently_fallback_to_mock(tmp_path: Path):
    with pytest.raises(RuntimeError):
        CampusJudgeModel(
            provider="local_qwen",
            local_model_path=str(tmp_path / "nonexistent.gguf"),
            allow_mock_fallback=False,
        )


def test_pii_sanitization_and_langsmith_trace_correlation(
    mock_judge: CampusJudgeModel,
    tmp_path: Path,
):
    cfg = DeepEvalConfig(
        judge_provider="mock",
        output_dir=tmp_path / "deepeval_pii",
        enable_mlflow_logging=False,
    )
    evaluator = RAGEvaluator(config=cfg, judge_model=mock_judge)
    tc = create_rag_test_case(
        query="Contact student 1RV22CS045 at student@rvce.edu.in or 9845012345 about hostel",
        actual_output="Please contact warden@rvce.edu.in for 1RV22CS045.",
        retrieval_context=["Hostel office handles room allocation."],
        expected_output="Contact the RVCE hostel office.",
        metadata={"langsmith_trace_id": "01a23555-dead-beef-cafe-000000000001"},
        name="pii_trace_case",
    )
    res = evaluator.evaluate_test_case(tc)
    assert "[REDACTED_EMAIL]" in res["input"]
    assert "[REDACTED_USN]" in res["input"]
    assert "[REDACTED_PHONE]" in res["input"]
    assert "student@rvce.edu.in" not in res["input"]
    assert res["langsmith_trace_id"] == "01a23555-dead-beef-cafe-000000000001"
    assert "01a23555-dead-beef-cafe-000000000001" in (res["langsmith_trace_url"] or "")


def test_mlflow_historical_persistence_and_telemetry_export(
    mock_judge: CampusJudgeModel,
    sample_test_case_with_gt: LLMTestCase,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "true")
    eval_dir = tmp_path / "data" / "evaluation" / "deepeval"
    cfg = DeepEvalConfig(
        judge_provider="mock",
        output_dir=eval_dir,
        enable_mlflow_logging=True,
        mlflow_experiment_name="RVCE_DeepEval_Evaluations",
        min_sufficient_cases=8,
    )
    evaluator = RAGEvaluator(
        config=cfg,
        judge_model=mock_judge,
        mlflow_tracking_uri=str(tmp_path / "mlruns_deepeval_test"),
    )
    report = evaluator.evaluate_batch(
        [sample_test_case_with_gt],
        export_reports=True,
        evaluation_source="unit_test_mlflow",
        log_to_mlflow=True,
    )
    assert report["mlflow_experiment"] == "RVCE_DeepEval_Evaluations"
    assert report["mlflow_run_id"] is not None

    from src.monitoring.mlops_telemetry import _collect_deepeval_metrics
    from src.monitoring.metrics import (
        RAG_DEEPEVAL_JUDGE_IS_REAL,
        RAG_DEEPEVAL_SAMPLE_SUFFICIENT,
        RAG_DEEPEVAL_CASES_PASSED,
        RAG_DEEPEVAL_CASES_FAILED,
    )

    _collect_deepeval_metrics(tmp_path)
    assert RAG_DEEPEVAL_JUDGE_IS_REAL._value.get() == 0.0
    assert RAG_DEEPEVAL_SAMPLE_SUFFICIENT._value.get() == 0.0
    assert RAG_DEEPEVAL_CASES_PASSED._value.get() == 1.0
    assert RAG_DEEPEVAL_CASES_FAILED._value.get() == 0.0


def test_grafana_section_g_core_panels_present():
    dash_path = Path("monitoring/grafana/dashboards/rvce_mlops_monitoring.json")
    dash = json.loads(dash_path.read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in dash["panels"]}
    for pid in (700, 37, 38, 39, 40, 41, 42):
        assert pid in by_id, f"Missing Section G panel id {pid}"
    for removed_pid in (85, 86, 87, 88, 89, 90, 91, 92, 201, 202, 203, 204, 205, 206):
        assert removed_pid not in by_id, f"Trimmed panel id {removed_pid} should be absent"
    exprs = [t.get("expr", "") for pid in (37, 38, 39, 40, 41, 42) for t in by_id[pid].get("targets", [])]
    joined = "\n".join(exprs)
    for metric_name in (
        "rag_deepeval_overall_score",
        "rag_deepeval_cases_evaluated",
        "rag_deepeval_runs_total",
        "rag_deepeval_last_duration_seconds",
        "rag_deepeval_metric_score",
        "rag_deepeval_metric_pass_rate",
    ):
        assert metric_name in joined, f"Expected Prometheus metric {metric_name} in Section G panels"
