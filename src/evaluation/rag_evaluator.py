"""
Orchestrator for DeepEval RAG evaluations on RVCE Campus Information Assistant.
Coordinates metric execution, result aggregation, file exports (JSON & CSV), and LangSmith tagging.
"""

from __future__ import annotations

import csv
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import requests
from deepeval.test_case import LLMTestCase

from src.evaluation.custom_judge import CampusJudgeModel, get_judge_model
from src.evaluation.deepeval_config import DeepEvalConfig, get_evaluation_config
from src.evaluation.rag_metrics import (
    MetricExecutionResult,
    build_rag_metrics,
    execute_metric_safely,
)
from src.evaluation.rag_test_case import create_rag_test_case, test_case_from_response

logger = logging.getLogger("rag_evaluator")


class RAGEvaluator:
    """
    Evaluator orchestrating DeepEval metric calculations, test execution,
    and report generation for Phase 3 MLOps.
    """

    def __init__(
        self,
        config: Optional[DeepEvalConfig] = None,
        judge_model: Optional[CampusJudgeModel] = None,
        api_base_url: str = "http://127.0.0.1:8000",
    ):
        self.config = config or get_evaluation_config()
        self.judge_model = judge_model or get_judge_model(
            provider=self.config.judge_provider,
            model_name=self.config.judge_model_name,
            local_model_path=self.config.local_model_path,
        )
        self.api_base_url = api_base_url.rstrip("/")
        self.metrics = build_rag_metrics(config=self.config, judge_model=self.judge_model)

        # Ensure output directory exists
        self.config.output_dir.mkdir(parents=True, exist_ok=True)

    def evaluate_test_case(
        self,
        test_case: LLMTestCase,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Evaluate a single LLMTestCase against all configured RAG metrics.

        Args:
            test_case: DeepEval LLMTestCase.
            case_id: Unique label or question ID.

        Returns:
            Dictionary containing metric results, scores, pass/fail status, and diagnostic metadata.
        """
        case_id = case_id or getattr(test_case, "name", None) or f"case_{int(time.time() * 1000)}"
        logger.info("Evaluating test case: %s (Query: '%s')", case_id, test_case.input[:60])

        results: Dict[str, MetricExecutionResult] = {}

        # 1. Faithfulness (Independent)
        results["faithfulness"] = execute_metric_safely(
            "faithfulness",
            self.metrics["faithfulness"],
            test_case,
            requires_ground_truth=False,
        )

        # 2. Answer Relevancy (Independent)
        results["answer_relevancy"] = execute_metric_safely(
            "answer_relevancy",
            self.metrics["answer_relevancy"],
            test_case,
            requires_ground_truth=False,
        )

        # 3. Contextual Relevancy (Independent)
        results["contextual_relevancy"] = execute_metric_safely(
            "contextual_relevancy",
            self.metrics["contextual_relevancy"],
            test_case,
            requires_ground_truth=False,
        )

        # 4. Contextual Precision (Dependent on ground truth)
        results["contextual_precision"] = execute_metric_safely(
            "contextual_precision",
            self.metrics["contextual_precision"],
            test_case,
            requires_ground_truth=True,
        )

        # 5. Contextual Recall (Dependent on ground truth)
        results["contextual_recall"] = execute_metric_safely(
            "contextual_recall",
            self.metrics["contextual_recall"],
            test_case,
            requires_ground_truth=True,
        )

        # Compute summary scores
        active_scores = [r.score for r in results.values() if r.score is not None and not r.skipped]
        avg_score = sum(active_scores) / len(active_scores) if active_scores else 0.0
        all_passed = all(r.success for r in results.values() if not r.skipped and r.score is not None)

        metadata = getattr(test_case, "metadata", None) or getattr(test_case, "additional_metadata", {}) or {}

        summary = {
            "case_id": case_id,
            "input": test_case.input,
            "actual_output": test_case.actual_output,
            "expected_output": test_case.expected_output,
            "retrieval_chunk_count": len(test_case.retrieval_context or []),
            "average_score": round(avg_score, 4),
            "all_passed": all_passed,
            "metrics": {k: v.to_dict() for k, v in results.items()},
            "metadata": metadata,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }

        return summary

    def query_and_evaluate(
        self,
        query: str,
        expected_output: Optional[str] = None,
        top_k: int = 5,
        case_id: Optional[str] = None,
        timeout: float = 150.0,
    ) -> Dict[str, Any]:
        """
        Execute query against live FastAPI backend (/query) and immediately evaluate response.

        Args:
            query: User question string.
            expected_output: Optional ground-truth answer.
            top_k: Context chunks to retrieve.
            case_id: Test case identifier.
            timeout: HTTP request timeout in seconds.

        Returns:
            Evaluation summary dictionary.
        """
        payload = {
            "query": query,
            "top_k": top_k,
            "include_context": True,
        }

        endpoint = f"{self.api_base_url}/query"
        logger.info("Querying backend at %s: %s", endpoint, query)
        resp = requests.post(endpoint, json=payload, timeout=timeout)
        if resp.status_code != 200:
            raise RuntimeError(f"Backend query failed with HTTP {resp.status_code}: {resp.text}")

        resp_data = resp.json()
        test_case = test_case_from_response(
            query=query,
            response_data=resp_data,
            expected_output=expected_output,
            name=case_id or f"query_{int(time.time())}",
        )

        return self.evaluate_test_case(test_case=test_case, case_id=case_id)

    def evaluate_batch(
        self,
        test_cases: List[Union[LLMTestCase, Dict[str, Any]]],
        export_reports: bool = True,
    ) -> Dict[str, Any]:
        """
        Evaluate a sequence of test cases and generate structured reports.

        Args:
            test_cases: List of LLMTestCase objects or dicts with keys (query, expected_output, etc.).
            export_reports: Whether to serialize JSON and CSV reports.

        Returns:
            Comprehensive batch evaluation run report.
        """
        start_time = time.time()
        results_list = []

        for i, item in enumerate(test_cases):
            case_id = f"test_{i+1:03d}"
            if isinstance(item, LLMTestCase):
                res = self.evaluate_test_case(item, case_id=case_id)
            elif isinstance(item, dict):
                q = item.get("query") or item.get("input")
                expected = item.get("expected_output") or item.get("ground_truth")
                cid = item.get("case_id") or item.get("id") or case_id

                if "actual_output" in item and "retrieval_context" in item:
                    tc = create_rag_test_case(
                        query=q,
                        actual_output=item["actual_output"],
                        retrieval_context=item["retrieval_context"],
                        expected_output=expected,
                        metadata=item.get("metadata"),
                        name=cid,
                    )
                    res = self.evaluate_test_case(tc, case_id=cid)
                else:
                    res = self.query_and_evaluate(
                        query=q,
                        expected_output=expected,
                        case_id=cid,
                    )
            else:
                logger.warning("Unrecognized test case format at index %s: %r", i, item)
                continue

            results_list.append(res)

        total_elapsed = time.time() - start_time

        # Calculate macro aggregates
        aggregates: Dict[str, Any] = {}
        metric_names = [
            "faithfulness",
            "answer_relevancy",
            "contextual_relevancy",
            "contextual_precision",
            "contextual_recall",
        ]

        for m in metric_names:
            scores = [
                r["metrics"][m]["score"]
                for r in results_list
                if r["metrics"][m]["score"] is not None and not r["metrics"][m]["skipped"]
            ]
            skipped_count = sum(1 for r in results_list if r["metrics"][m]["skipped"])
            passed_count = sum(
                1
                for r in results_list
                if r["metrics"][m]["success"] and not r["metrics"][m]["skipped"]
            )

            aggregates[m] = {
                "mean_score": round(sum(scores) / len(scores), 4) if scores else None,
                "evaluated_count": len(scores),
                "skipped_count": skipped_count,
                "passed_count": passed_count,
                "pass_rate": round(passed_count / len(scores), 3) if scores else None,
            }

        overall_scores = [r["average_score"] for r in results_list if r["average_score"] > 0]
        run_report = {
            "evaluation_framework": "DeepEval",
            "framework_version": "4.3.6",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "total_cases_evaluated": len(results_list),
            "total_duration_seconds": round(total_elapsed, 2),
            "judge_model": self.judge_model.get_model_name(),
            "config": self.config.to_dict(),
            "aggregates": aggregates,
            "overall_mean_score": round(sum(overall_scores) / len(overall_scores), 4) if overall_scores else 0.0,
            "test_cases": results_list,
        }

        if export_reports:
            self._export_reports(run_report)

        return run_report

    def _export_reports(self, run_report: Dict[str, Any]) -> None:
        """Serialize run report to JSON and CSV artifacts."""
        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        json_path = self.config.output_dir / f"eval_run_{ts}.json"
        latest_json = self.config.output_dir / "latest_eval_run.json"
        csv_path = self.config.output_dir / f"summary_{ts}.csv"
        latest_csv = self.config.output_dir / "latest_summary.csv"

        # Save JSON
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(run_report, f, indent=2)
        with open(latest_json, "w", encoding="utf-8") as f:
            json.dump(run_report, f, indent=2)
        logger.info("Saved DeepEval JSON report: %s", json_path)

        # Save CSV
        fieldnames = [
            "case_id",
            "query",
            "average_score",
            "all_passed",
            "faithfulness_score",
            "faithfulness_passed",
            "answer_relevancy_score",
            "answer_relevancy_passed",
            "contextual_relevancy_score",
            "contextual_relevancy_passed",
            "contextual_precision_score",
            "contextual_precision_status",
            "contextual_recall_score",
            "contextual_recall_status",
        ]

        def _write_csv(path: Path) -> None:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for tc in run_report.get("test_cases", []):
                    m = tc.get("metrics", {})
                    writer.writerow({
                        "case_id": tc.get("case_id"),
                        "query": tc.get("input", "")[:80],
                        "average_score": tc.get("average_score"),
                        "all_passed": tc.get("all_passed"),
                        "faithfulness_score": m.get("faithfulness", {}).get("score"),
                        "faithfulness_passed": m.get("faithfulness", {}).get("success"),
                        "answer_relevancy_score": m.get("answer_relevancy", {}).get("score"),
                        "answer_relevancy_passed": m.get("answer_relevancy", {}).get("success"),
                        "contextual_relevancy_score": m.get("contextual_relevancy", {}).get("score"),
                        "contextual_relevancy_passed": m.get("contextual_relevancy", {}).get("success"),
                        "contextual_precision_score": m.get("contextual_precision", {}).get("score"),
                        "contextual_precision_status": "SKIPPED" if m.get("contextual_precision", {}).get("skipped") else m.get("contextual_precision", {}).get("success"),
                        "contextual_recall_score": m.get("contextual_recall", {}).get("score"),
                        "contextual_recall_status": "SKIPPED" if m.get("contextual_recall", {}).get("skipped") else m.get("contextual_recall", {}).get("success"),
                    })

        _write_csv(csv_path)
        _write_csv(latest_csv)
        logger.info("Saved DeepEval CSV summary: %s", csv_path)
