"""
Orchestrator for DeepEval RAG evaluations on RVCE Campus Information Assistant.
Coordinates genuine metric execution, 40Q benchmark integration, per-case and macro
aggregation, PII-sanitized JSON/CSV/JSONL history exports, MLflow persistence, and
LangSmith trace correlation for failed test cases.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import time
from datetime import datetime, timezone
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
from src.mlops.mlflow_tracker import MLflowTracker, PrivacySanitizer

logger = logging.getLogger("rag_evaluator")

METRIC_NAMES = [
    "faithfulness",
    "answer_relevancy",
    "contextual_relevancy",
    "contextual_precision",
    "contextual_recall",
]


def load_benchmark_40_test_cases(
    results_csv: Path = Path("results/benchmark/benchmark_results.csv"),
    benchmark_csv: Path = Path("data/benchmark/benchmark_40.csv"),
    chunks_jsonl: Path = Path("data/chunks/campus_chunks.jsonl"),
    limit: Optional[int] = None,
    stratified: bool = True,
) -> List[LLMTestCase]:
    """
    Build DeepEval LLMTestCase objects from real saved 40-question benchmark outputs.
    Resolves exact retrieved chunk texts from campus_chunks.jsonl (falling back to
    benchmark source_excerpt if chunks_jsonl is unavailable) without overwriting
    existing benchmark artifacts.
    """
    if not results_csv.exists():
        raise FileNotFoundError(f"Saved 40Q benchmark results not found: {results_csv}")
    if not benchmark_csv.exists():
        raise FileNotFoundError(f"40Q benchmark dataset not found: {benchmark_csv}")

    bench_by_id: Dict[str, Dict[str, str]] = {}
    with benchmark_csv.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            bench_by_id[row["question_id"].strip()] = row

    rows: List[Dict[str, str]] = []
    with results_csv.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if row.get("status") == "completed" and (row.get("generated_answer") or "").strip():
                rows.append(row)

    # Collect only the chunk_ids needed so memory stays minimal
    needed_cids: set[str] = set()
    for row in rows:
        for cid in (row.get("retrieved_chunk_ids") or "").split(";"):
            cid = cid.strip()
            if cid:
                needed_cids.add(cid)

    chunk_text_map: Dict[str, str] = {}
    if chunks_jsonl.exists() and needed_cids:
        with chunks_jsonl.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                cid = rec.get("chunk_id")
                if cid in needed_cids:
                    body = (rec.get("content") or rec.get("text") or "").strip()
                    title = (rec.get("title") or "").strip()
                    chunk_text_map[cid] = f"{title}: {body}" if title else body

    selected_rows = rows
    if limit is not None and limit > 0 and limit < len(rows):
        if stratified:
            # Round-robin across all 8 benchmark categories for balanced coverage
            by_cat: Dict[str, List[Dict[str, str]]] = {}
            for r in rows:
                by_cat.setdefault(r.get("category", "other"), []).append(r)
            picked: List[Dict[str, str]] = []
            idx = 0
            cats = sorted(by_cat.keys())
            while len(picked) < limit:
                added = False
                for cat in cats:
                    if idx < len(by_cat[cat]) and len(picked) < limit:
                        picked.append(by_cat[cat][idx])
                        added = True
                if not added:
                    break
                idx += 1
            selected_rows = picked
        else:
            selected_rows = rows[:limit]

    test_cases: List[LLMTestCase] = []
    for row in selected_rows:
        qid = row["question_id"].strip()
        b_row = bench_by_id.get(qid, {})
        query = (b_row.get("question") or "").strip()
        if not query:
            continue

        cids = [c.strip() for c in (row.get("retrieved_chunk_ids") or "").split(";") if c.strip()]
        contexts = [chunk_text_map[c] for c in cids if c in chunk_text_map]
        if not contexts and b_row.get("source_excerpt"):
            contexts = [b_row["source_excerpt"].strip()]

        tc = create_rag_test_case(
            query=query,
            actual_output=row["generated_answer"],
            retrieval_context=contexts,
            expected_output=row.get("reference_answer") or b_row.get("reference_answer"),
            metadata={
                "benchmark_run_id": row.get("benchmark_run_id"),
                "dataset_version": row.get("dataset_version", "1.0.0"),
                "question_id": qid,
                "category": row.get("category"),
                "difficulty": row.get("difficulty"),
                "retrieved_chunk_ids": cids,
                "benchmark_retrieval_hit": row.get("retrieval_success"),
            },
            name=qid,
        )
        test_cases.append(tc)

    return test_cases


class RAGEvaluator:
    """
    Evaluator orchestrating DeepEval metric calculations, test execution,
    PII-safe JSON/CSV/JSONL history export, MLflow persistence, and LangSmith correlation.
    """

    def __init__(
        self,
        config: Optional[DeepEvalConfig] = None,
        judge_model: Optional[CampusJudgeModel] = None,
        api_base_url: str = "http://127.0.0.1:8000",
        mlflow_tracking_uri: Optional[str] = None,
    ):
        self.config = config or get_evaluation_config()
        self.judge_model = judge_model or get_judge_model(
            provider=self.config.judge_provider,
            model_name=self.config.judge_model_name,
            local_model_path=self.config.local_model_path,
            allow_mock_fallback=self.config.allow_mock_fallback,
        )
        self.api_base_url = api_base_url.rstrip("/")
        self.mlflow_tracking_uri = mlflow_tracking_uri
        self.metrics = build_rag_metrics(config=self.config, judge_model=self.judge_model)

        self.config.output_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _build_langsmith_trace_url(trace_id: Optional[str]) -> Optional[str]:
        if not trace_id:
            return None
        project = os.getenv("LANGSMITH_PROJECT", "rvce-campus-assistant")
        return f"https://smith.langchain.com/o/default/projects/p/{project}/r/{trace_id}"

    def evaluate_test_case(
        self,
        test_case: LLMTestCase,
        case_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Evaluate a single LLMTestCase against all 5 configured DeepEval RAG metrics."""
        t_case_start = time.time()
        meta = dict(getattr(test_case, "metadata", None) or getattr(test_case, "additional_metadata", {}) or {})
        case_id = case_id or meta.get("question_id") or meta.get("test_name") or f"case_{int(time.time() * 1000)}"
        logger.info("Evaluating test case: %s (Query: '%s')", case_id, test_case.input[:60])

        results: Dict[str, MetricExecutionResult] = {
            "faithfulness": execute_metric_safely(
                "faithfulness", self.metrics["faithfulness"], test_case, requires_ground_truth=False
            ),
            "answer_relevancy": execute_metric_safely(
                "answer_relevancy", self.metrics["answer_relevancy"], test_case, requires_ground_truth=False
            ),
            "contextual_relevancy": execute_metric_safely(
                "contextual_relevancy", self.metrics["contextual_relevancy"], test_case, requires_ground_truth=False
            ),
            "contextual_precision": execute_metric_safely(
                "contextual_precision", self.metrics["contextual_precision"], test_case, requires_ground_truth=True
            ),
            "contextual_recall": execute_metric_safely(
                "contextual_recall", self.metrics["contextual_recall"], test_case, requires_ground_truth=True
            ),
        }

        case_elapsed = time.time() - t_case_start
        active_scores = [r.score for r in results.values() if r.score is not None and not r.skipped]
        error_metrics = [k for k, r in results.items() if r.error]
        failed_metrics = [
            k for k, r in results.items() if (not r.skipped) and (not r.success)
        ]

        avg_score = sum(active_scores) / len(active_scores) if active_scores else 0.0
        # A case passes only if at least one metric scored and zero non-skipped metrics failed/errored
        all_passed = bool(active_scores) and len(failed_metrics) == 0 and len(error_metrics) == 0

        trace_id = meta.get("langsmith_trace_id") or meta.get("trace_id")
        trace_url = meta.get("langsmith_trace_url") or self._build_langsmith_trace_url(trace_id)

        sanitized_metrics = {}
        for k, v in results.items():
            d = v.to_dict()
            if d.get("reason"):
                d["reason"] = PrivacySanitizer.sanitize_text(str(d["reason"]))
            sanitized_metrics[k] = d

        summary = {
            "case_id": case_id,
            "input": PrivacySanitizer.sanitize_text(test_case.input),
            "actual_output": PrivacySanitizer.sanitize_text(test_case.actual_output),
            "expected_output": (
                PrivacySanitizer.sanitize_text(test_case.expected_output)
                if test_case.expected_output
                else None
            ),
            "retrieval_chunk_count": len(test_case.retrieval_context or []),
            "average_score": round(avg_score, 4),
            "all_passed": all_passed,
            "failed_metrics": failed_metrics,
            "error_metrics": error_metrics,
            "duration_seconds": round(case_elapsed, 3),
            "langsmith_trace_id": trace_id,
            "langsmith_trace_url": trace_url,
            "metrics": sanitized_metrics,
            "metadata": PrivacySanitizer.sanitize_dict(meta),
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

        return summary

    def query_and_evaluate(
        self,
        query: str,
        expected_output: Optional[str] = None,
        top_k: int = 3,
        case_id: Optional[str] = None,
        timeout: float = 240.0,
    ) -> Dict[str, Any]:
        """Execute query against live FastAPI backend (/query), capture LangSmith trace_id, and evaluate."""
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
        header_trace = resp.headers.get("X-Trace-ID") or resp.headers.get("x-trace-id")
        if header_trace and not resp_data.get("trace_id"):
            resp_data["trace_id"] = header_trace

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
        evaluation_source: str = "custom_batch",
        log_to_mlflow: Optional[bool] = None,
        run_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Evaluate a sequence of test cases, compute per-case & macro aggregates,
        record failed LangSmith trace correlations, export PII-safe artifacts,
        and persist historical runs to MLflow.
        """
        start_time = time.time()
        results_list: List[Dict[str, Any]] = []

        for i, item in enumerate(test_cases):
            default_cid = f"test_{i+1:03d}"
            if isinstance(item, LLMTestCase):
                meta = getattr(item, "metadata", None) or getattr(item, "additional_metadata", {}) or {}
                cid = meta.get("question_id") or meta.get("test_name") or default_cid
                res = self.evaluate_test_case(item, case_id=cid)
            elif isinstance(item, dict):
                q = item.get("query") or item.get("input")
                expected = item.get("expected_output") or item.get("ground_truth")
                cid = item.get("case_id") or item.get("id") or default_cid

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

        aggregates: Dict[str, Any] = {}
        for m in METRIC_NAMES:
            scores = [
                r["metrics"][m]["score"]
                for r in results_list
                if r["metrics"][m]["score"] is not None and not r["metrics"][m]["skipped"]
            ]
            skipped_count = sum(1 for r in results_list if r["metrics"][m]["skipped"])
            error_count = sum(1 for r in results_list if r["metrics"][m].get("error"))
            passed_count = sum(
                1 for r in results_list if r["metrics"][m]["success"] and not r["metrics"][m]["skipped"]
            )
            failed_count = sum(
                1 for r in results_list if (not r["metrics"][m]["success"]) and (not r["metrics"][m]["skipped"])
            )
            threshold = getattr(self.config, f"{m}_threshold", 0.70)

            aggregates[m] = {
                "mean_score": round(sum(scores) / len(scores), 4) if scores else None,
                "min_score": round(min(scores), 4) if scores else None,
                "max_score": round(max(scores), 4) if scores else None,
                "threshold": threshold,
                "evaluated_count": len(scores),
                "skipped_count": skipped_count,
                "error_count": error_count,
                "passed_count": passed_count,
                "failed_count": failed_count,
                "pass_rate": round(passed_count / len(scores), 4) if scores else None,
            }

        cases_evaluated = len(results_list)
        cases_passed = sum(1 for r in results_list if r.get("all_passed"))
        cases_failed = cases_evaluated - cases_passed
        cases_with_errors = sum(1 for r in results_list if r.get("error_metrics"))

        # Include all cases that had at least one scored metric (including genuine 0.0 scores!)
        scored_case_avgs = [
            r["average_score"]
            for r in results_list
            if any(
                m["score"] is not None and not m["skipped"]
                for m in r["metrics"].values()
            )
        ]
        overall_mean = round(sum(scored_case_avgs) / len(scored_case_avgs), 4) if scored_case_avgs else 0.0

        is_mock = bool(getattr(self.judge_model, "is_mock", self.judge_model.provider == "mock"))
        sample_sufficient = cases_evaluated >= self.config.min_sufficient_cases

        failed_case_traces = [
            {
                "case_id": r["case_id"],
                "average_score": r["average_score"],
                "failed_metrics": r["failed_metrics"],
                "error_metrics": r["error_metrics"],
                "langsmith_trace_id": r.get("langsmith_trace_id"),
                "langsmith_trace_url": r.get("langsmith_trace_url"),
            }
            for r in results_list
            if not r.get("all_passed")
        ]

        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        run_report: Dict[str, Any] = {
            "evaluation_framework": "DeepEval",
            "framework_version": "4.3.6",
            "timestamp": now_iso,
            "evaluation_source": evaluation_source,
            "is_mock_judge": is_mock,
            "judge_provider": self.judge_model.provider,
            "judge_model": self.judge_model.get_model_name(),
            "total_cases_evaluated": cases_evaluated,
            "cases_passed": cases_passed,
            "cases_failed": cases_failed,
            "cases_with_errors": cases_with_errors,
            "min_sufficient_cases": self.config.min_sufficient_cases,
            "sample_sufficiency": "sufficient" if sample_sufficient else "insufficient_sample",
            "total_duration_seconds": round(total_elapsed, 2),
            "config": self.config.to_dict(),
            "aggregates": aggregates,
            "overall_mean_score": overall_mean,
            "failed_case_traces": failed_case_traces,
            "mlflow_experiment": None,
            "mlflow_run_id": None,
            "test_cases": results_list,
        }

        artifact_paths: Dict[str, Path] = {}
        if export_reports:
            artifact_paths = self._export_reports(run_report)

        should_log_mlflow = (
            self.config.enable_mlflow_logging if log_to_mlflow is None else log_to_mlflow
        )
        if should_log_mlflow and (not is_mock or log_to_mlflow is True):
            mlflow_run_id = self._log_to_mlflow(
                run_report=run_report,
                artifact_paths=artifact_paths,
                run_name=run_name,
            )
            run_report["mlflow_experiment"] = self.config.mlflow_experiment_name
            run_report["mlflow_run_id"] = mlflow_run_id
            if export_reports and artifact_paths.get("latest_json"):
                # Update latest + timestamped JSON with recorded MLflow run ID
                for key in ("json", "latest_json"):
                    if key in artifact_paths:
                        artifact_paths[key].write_text(json.dumps(run_report, indent=2), encoding="utf-8")

        return run_report

    def _log_to_mlflow(
        self,
        run_report: Dict[str, Any],
        artifact_paths: Dict[str, Path],
        run_name: Optional[str] = None,
    ) -> Optional[str]:
        """Persist DeepEval run metrics, params, tags, and sanitized artifacts to MLflow."""
        try:
            os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
            tracker = MLflowTracker(tracking_uri=self.mlflow_tracking_uri, enabled=True)
            if not tracker._init_mlflow():
                logger.warning("MLflow tracker unavailable; skipping MLflow persistence.")
                return None

            exp_name = self.config.mlflow_experiment_name
            ts_tag = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            eff_run_name = run_name or f"deepeval_{run_report['evaluation_source']}_{ts_tag}"

            tags = {
                "component": "evaluation",
                "evaluation_framework": "DeepEval",
                "evaluation_source": str(run_report["evaluation_source"]),
                "judge_provider": str(run_report["judge_provider"]),
                "is_mock_judge": str(run_report["is_mock_judge"]).lower(),
                "sample_sufficiency": str(run_report["sample_sufficiency"]),
                "provenance": "mock_ci" if run_report["is_mock_judge"] else "genuine",
            }

            with tracker.track_run(exp_name, run_name=eff_run_name, tags=tags) as active_run:
                if active_run is None:
                    return None
                mlf = tracker._mlflow
                mlf.log_params({
                    "judge_provider": run_report["judge_provider"],
                    "judge_model": run_report["judge_model"],
                    "evaluation_source": run_report["evaluation_source"],
                    "total_cases_evaluated": run_report["total_cases_evaluated"],
                    "min_sufficient_cases": run_report["min_sufficient_cases"],
                    "faithfulness_threshold": self.config.faithfulness_threshold,
                    "answer_relevancy_threshold": self.config.answer_relevancy_threshold,
                    "contextual_relevancy_threshold": self.config.contextual_relevancy_threshold,
                    "contextual_precision_threshold": self.config.contextual_precision_threshold,
                    "contextual_recall_threshold": self.config.contextual_recall_threshold,
                })

                metrics_to_log: Dict[str, float] = {
                    "overall_mean_score": float(run_report["overall_mean_score"]),
                    "total_cases_evaluated": float(run_report["total_cases_evaluated"]),
                    "cases_passed": float(run_report["cases_passed"]),
                    "cases_failed": float(run_report["cases_failed"]),
                    "cases_with_errors": float(run_report["cases_with_errors"]),
                    "case_pass_rate": (
                        float(run_report["cases_passed"]) / float(run_report["total_cases_evaluated"])
                        if run_report["total_cases_evaluated"] > 0
                        else 0.0
                    ),
                    "total_duration_seconds": float(run_report["total_duration_seconds"]),
                }
                for m_name, agg in run_report.get("aggregates", {}).items():
                    if agg.get("mean_score") is not None:
                        metrics_to_log[f"{m_name}_mean"] = float(agg["mean_score"])
                    if agg.get("pass_rate") is not None:
                        metrics_to_log[f"{m_name}_pass_rate"] = float(agg["pass_rate"])
                    metrics_to_log[f"{m_name}_evaluated_count"] = float(agg.get("evaluated_count", 0))
                    metrics_to_log[f"{m_name}_error_count"] = float(agg.get("error_count", 0))

                mlf.log_metrics(metrics_to_log)

                for key in ("json", "csv"):
                    p = artifact_paths.get(key)
                    if p and p.exists():
                        mlf.log_artifact(str(p), artifact_path="deepeval_reports")

                run_id = active_run.info.run_id
                logger.info("Persisted DeepEval run to MLflow (%s / %s)", exp_name, run_id)
                return run_id
        except Exception as exc:
            logger.warning("Failed to persist DeepEval run to MLflow: %s", exc)
            return None

    def _export_reports(self, run_report: Dict[str, Any]) -> Dict[str, Path]:
        """Serialize PII-sanitized run report to JSON, CSV, and append-only JSONL history."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        json_path = self.config.output_dir / f"eval_run_{ts}.json"
        latest_json = self.config.output_dir / "latest_eval_run.json"
        csv_path = self.config.output_dir / f"summary_{ts}.csv"
        latest_csv = self.config.output_dir / "latest_summary.csv"
        history_jsonl = self.config.output_dir / "eval_history.jsonl"

        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(run_report, f, indent=2)
        with open(latest_json, "w", encoding="utf-8") as f:
            json.dump(run_report, f, indent=2)
        logger.info("Saved DeepEval JSON report: %s", json_path)

        fieldnames = [
            "case_id",
            "query",
            "average_score",
            "all_passed",
            "duration_seconds",
            "langsmith_trace_id",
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
                        "query": tc.get("input", "")[:100],
                        "average_score": tc.get("average_score"),
                        "all_passed": tc.get("all_passed"),
                        "duration_seconds": tc.get("duration_seconds"),
                        "langsmith_trace_id": tc.get("langsmith_trace_id") or "",
                        "faithfulness_score": m.get("faithfulness", {}).get("score"),
                        "faithfulness_passed": m.get("faithfulness", {}).get("success"),
                        "answer_relevancy_score": m.get("answer_relevancy", {}).get("score"),
                        "answer_relevancy_passed": m.get("answer_relevancy", {}).get("success"),
                        "contextual_relevancy_score": m.get("contextual_relevancy", {}).get("score"),
                        "contextual_relevancy_passed": m.get("contextual_relevancy", {}).get("success"),
                        "contextual_precision_score": m.get("contextual_precision", {}).get("score"),
                        "contextual_precision_status": (
                            "SKIPPED"
                            if m.get("contextual_precision", {}).get("skipped")
                            else m.get("contextual_precision", {}).get("success")
                        ),
                        "contextual_recall_score": m.get("contextual_recall", {}).get("score"),
                        "contextual_recall_status": (
                            "SKIPPED"
                            if m.get("contextual_recall", {}).get("skipped")
                            else m.get("contextual_recall", {}).get("success")
                        ),
                    })

        _write_csv(csv_path)
        _write_csv(latest_csv)
        logger.info("Saved DeepEval CSV summary: %s", csv_path)

        # Append lightweight run summary to historical JSONL log
        history_entry = {
            "timestamp": run_report["timestamp"],
            "evaluation_source": run_report["evaluation_source"],
            "judge_model": run_report["judge_model"],
            "is_mock_judge": run_report["is_mock_judge"],
            "total_cases_evaluated": run_report["total_cases_evaluated"],
            "cases_passed": run_report["cases_passed"],
            "cases_failed": run_report["cases_failed"],
            "sample_sufficiency": run_report["sample_sufficiency"],
            "overall_mean_score": run_report["overall_mean_score"],
            "total_duration_seconds": run_report["total_duration_seconds"],
            "metric_means": {
                k: v.get("mean_score") for k, v in run_report.get("aggregates", {}).items()
            },
            "report_file": json_path.name,
        }
        with open(history_jsonl, "a", encoding="utf-8") as hf:
            hf.write(json.dumps(history_entry) + "\n")

        return {
            "json": json_path,
            "latest_json": latest_json,
            "csv": csv_path,
            "latest_csv": latest_csv,
            "history_jsonl": history_jsonl,
        }
