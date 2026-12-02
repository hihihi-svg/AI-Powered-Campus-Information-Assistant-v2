"""
DeepEval Evaluation Runner backed by local Ollama (gemma3:1b).

Features:
  - Evaluates saved 40-question benchmark outputs across all 5 DeepEval RAG metrics:
      1. FaithfulnessMetric
      2. AnswerRelevancyMetric
      3. ContextualRelevancyMetric
      4. ContextualPrecisionMetric
      5. ContextualRecallMetric
  - Supports 5-question stratified pilot (--pilot) and full 40-question run (--full)
  - Incremental JSONL checkpointing & automatic resume (--resume) so zero progress is lost
  - Stores all outputs/logs inside deep_eval/results/ and deep_eval/logs/
  - Persists genuine results to MLflow (RVCE_DeepEval_Evaluations) without touching old runs
  - Syncs verified report to data/evaluation/deepeval/ for Prometheus & Grafana Section G
  - Strictly zero OpenAI calls, zero mock fallbacks, zero fabricated scores
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from deep_eval.ollama_judge import OllamaDeepEvalJudge, verify_ollama_model
from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    ContextualRelevancyMetric,
    FaithfulnessMetric,
)
from src.evaluation.deepeval_config import DeepEvalConfig
from src.evaluation.rag_evaluator import METRIC_NAMES, RAGEvaluator, load_benchmark_40_test_cases
from src.mlops.mlflow_tracker import MLflowTracker

DEEP_EVAL_DIR = ROOT / "deep_eval"
RESULTS_DIR = DEEP_EVAL_DIR / "results"
LOGS_DIR = DEEP_EVAL_DIR / "logs"
PROD_TELEMETRY_DIR = ROOT / "data" / "evaluation" / "deepeval"


def setup_logging(log_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"{log_name}_{ts}.log"
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    root_log = logging.getLogger()
    root_log.setLevel(logging.INFO)
    if not root_log.handlers:
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        root_log.addHandler(sh)
    fh = logging.FileHandler(log_file, mode="w", encoding="utf-8")
    fh.setFormatter(fmt)
    root_log.addHandler(fh)
    return logging.getLogger("deep_eval.runner")


def aggregate_results(
    results_list: List[Dict[str, Any]],
    cfg: DeepEvalConfig,
    judge: OllamaDeepEvalJudge,
    evaluation_source: str,
    total_elapsed: float,
) -> Dict[str, Any]:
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
        threshold = getattr(cfg, f"{m}_threshold", 0.70)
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

    scored_case_avgs = [
        r["average_score"]
        for r in results_list
        if any(m["score"] is not None and not m["skipped"] for m in r["metrics"].values())
    ]
    overall_mean = round(sum(scored_case_avgs) / len(scored_case_avgs), 4) if scored_case_avgs else 0.0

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

    return {
        "evaluation_framework": "DeepEval",
        "framework_version": "4.3.6",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "evaluation_source": evaluation_source,
        "is_mock_judge": False,
        "judge_provider": "ollama",
        "judge_model": judge.get_model_name(),
        "ollama_calls": judge.call_count,
        "ollama_retries": judge.retry_count,
        "total_cases_evaluated": cases_evaluated,
        "cases_passed": cases_passed,
        "cases_failed": cases_failed,
        "cases_with_errors": cases_with_errors,
        "min_sufficient_cases": cfg.min_sufficient_cases,
        "sample_sufficiency": "sufficient" if cases_evaluated >= cfg.min_sufficient_cases else "insufficient_sample",
        "total_duration_seconds": round(total_elapsed, 2),
        "config": cfg.to_dict(),
        "aggregates": aggregates,
        "overall_mean_score": overall_mean,
        "failed_case_traces": failed_case_traces,
        "mlflow_experiment": None,
        "mlflow_run_id": None,
        "test_cases": results_list,
    }


def write_outputs(report: Dict[str, Any], out_dir: Path, prefix: str) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = out_dir / f"{prefix}_{ts}.json"
    latest_json = out_dir / f"{prefix}_latest.json"
    csv_path = out_dir / f"{prefix}_{ts}.csv"
    latest_csv = out_dir / f"{prefix}_latest.csv"

    json_text = json.dumps(report, indent=2)
    json_path.write_text(json_text, encoding="utf-8")
    latest_json.write_text(json_text, encoding="utf-8")

    fieldnames = [
        "case_id", "category", "query", "average_score", "all_passed", "duration_seconds",
        "faithfulness_score", "faithfulness_passed", "faithfulness_error",
        "answer_relevancy_score", "answer_relevancy_passed", "answer_relevancy_error",
        "contextual_relevancy_score", "contextual_relevancy_passed", "contextual_relevancy_error",
        "contextual_precision_score", "contextual_precision_passed", "contextual_precision_error",
        "contextual_recall_score", "contextual_recall_passed", "contextual_recall_error",
    ]
    for target in (csv_path, latest_csv):
        with target.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            for tc in report["test_cases"]:
                m = tc["metrics"]
                row = {
                    "case_id": tc["case_id"],
                    "category": (tc.get("metadata") or {}).get("category", ""),
                    "query": tc["input"][:120],
                    "average_score": tc["average_score"],
                    "all_passed": tc["all_passed"],
                    "duration_seconds": tc["duration_seconds"],
                }
                for mn in METRIC_NAMES:
                    row[f"{mn}_score"] = m[mn].get("score")
                    row[f"{mn}_passed"] = m[mn].get("success")
                    row[f"{mn}_error"] = m[mn].get("error") or ""
                w.writerow(row)

    return {"json": json_path, "latest_json": latest_json, "csv": csv_path, "latest_csv": latest_csv}


def sync_to_prometheus_telemetry(report: Dict[str, Any], source_csv: Path) -> Path:
    """Write verified report to data/evaluation/deepeval/ so Prometheus & Grafana Section G display genuine scores."""
    PROD_TELEMETRY_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    archived = PROD_TELEMETRY_DIR / f"eval_run_{ts}.json"
    latest = PROD_TELEMETRY_DIR / "latest_eval_run.json"
    history = PROD_TELEMETRY_DIR / "eval_history.jsonl"

    text = json.dumps(report, indent=2)
    archived.write_text(text, encoding="utf-8")
    latest.write_text(text, encoding="utf-8")
    if source_csv.exists():
        (PROD_TELEMETRY_DIR / f"summary_{ts}.csv").write_text(source_csv.read_text(encoding="utf-8"), encoding="utf-8")
        (PROD_TELEMETRY_DIR / "latest_summary.csv").write_text(source_csv.read_text(encoding="utf-8"), encoding="utf-8")

    entry = {
        "timestamp": report["timestamp"],
        "evaluation_source": report["evaluation_source"],
        "judge_model": report["judge_model"],
        "is_mock_judge": False,
        "total_cases_evaluated": report["total_cases_evaluated"],
        "cases_passed": report["cases_passed"],
        "cases_failed": report["cases_failed"],
        "sample_sufficiency": report["sample_sufficiency"],
        "overall_mean_score": report["overall_mean_score"],
        "total_duration_seconds": report["total_duration_seconds"],
        "metric_means": {k: v.get("mean_score") for k, v in report["aggregates"].items()},
        "report_file": archived.name,
    }
    with history.open("a", encoding="utf-8") as hf:
        hf.write(json.dumps(entry) + "\n")
    return archived


def log_report_to_mlflow(
    report: Dict[str, Any],
    artifacts: Dict[str, Path],
    experiment_name: str,
    run_name: str,
    tracking_uri: Optional[str] = None,
) -> Optional[str]:
    os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
    tracker = MLflowTracker(tracking_uri=tracking_uri, enabled=True)
    if not tracker._init_mlflow():
        return None
    tags = {
        "component": "evaluation",
        "evaluation_framework": "DeepEval",
        "evaluation_source": report["evaluation_source"],
        "judge_provider": "ollama",
        "judge_model": report["judge_model"],
        "is_mock_judge": "false",
        "sample_sufficiency": report["sample_sufficiency"],
        "provenance": "genuine",
    }
    with tracker.track_run(experiment_name, run_name=run_name, tags=tags) as active_run:
        if active_run is None:
            return None
        mlf = tracker._mlflow
        mlf.log_params({
            "judge_provider": "ollama",
            "judge_model": report["judge_model"],
            "evaluation_source": report["evaluation_source"],
            "total_cases_evaluated": report["total_cases_evaluated"],
            "threshold_all_metrics": 0.70,
        })
        m_dict: Dict[str, float] = {
            "overall_mean_score": float(report["overall_mean_score"]),
            "total_cases_evaluated": float(report["total_cases_evaluated"]),
            "cases_passed": float(report["cases_passed"]),
            "cases_failed": float(report["cases_failed"]),
            "cases_with_errors": float(report["cases_with_errors"]),
            "case_pass_rate": float(report["cases_passed"]) / max(1, report["total_cases_evaluated"]),
            "total_duration_seconds": float(report["total_duration_seconds"]),
        }
        for mn, agg in report["aggregates"].items():
            if agg["mean_score"] is not None:
                m_dict[f"{mn}_mean"] = float(agg["mean_score"])
            if agg["pass_rate"] is not None:
                m_dict[f"{mn}_pass_rate"] = float(agg["pass_rate"])
            m_dict[f"{mn}_evaluated_count"] = float(agg["evaluated_count"])
            m_dict[f"{mn}_error_count"] = float(agg["error_count"])
        mlf.log_metrics(m_dict)
        for key in ("json", "csv"):
            p = artifacts.get(key)
            if p and p.exists():
                mlf.log_artifact(str(p), artifact_path="deepeval_ollama_reports")
        return active_run.info.run_id


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Ollama gemma3:1b DeepEval Runner")
    p.add_argument("--mode", choices=["pilot", "full"], default="pilot", help="pilot=5 questions, full=40 questions")
    p.add_argument("--model", default="gemma3:1b", help="Ollama model tag")
    p.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    p.add_argument("--mlflow-uri", default=None)
    p.add_argument("--resume", action="store_true", help="Resume from existing JSONL checkpoint")
    p.add_argument("--sync-telemetry", action="store_true", help="Copy verified report to data/evaluation/deepeval/")
    p.add_argument("--sync-every", type=int, default=0, help="If >0, update latest_eval_run.json after every N cases")
    p.add_argument("--num-thread", type=int, default=None, help="Optional Ollama CPU thread count")
    p.add_argument("--no-mlflow", action="store_true")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    prefix = "pilot_5q" if args.mode == "pilot" else "full_40q"
    log = setup_logging(f"deepeval_{prefix}")

    # 1. Verify Ollama + model
    info = verify_ollama_model(args.ollama_url, args.model)
    log.info("Ollama verified: model=%s url=%s size=%.1fMB", info["model"], args.ollama_url, (info["size_bytes"] or 0) / 1e6)

    # 2. Load real 40Q saved benchmark cases (preserving results/benchmark/)
    limit = 5 if args.mode == "pilot" else 40
    cases = load_benchmark_40_test_cases(limit=limit, stratified=True)
    log.info("Loaded %d real benchmark cases (mode=%s)", len(cases), args.mode)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ckpt_path = RESULTS_DIR / f"{prefix}_checkpoint.jsonl"
    completed_by_id: Dict[str, Dict[str, Any]] = {}
    if args.resume and ckpt_path.exists():
        for line in ckpt_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                completed_by_id[rec["case_id"]] = rec
        log.info("Resuming from checkpoint: %d/%d cases already completed", len(completed_by_id), len(cases))
    elif ckpt_path.exists():
        ckpt_path.unlink()

    cfg = DeepEvalConfig(
        judge_provider="ollama",
        judge_model_name=args.model,
        output_dir=RESULTS_DIR,
        enable_mlflow_logging=not args.no_mlflow,
        mlflow_experiment_name="RVCE_DeepEval_Evaluations",
        allow_mock_fallback=False,
        min_sufficient_cases=8,
    )
    judge = OllamaDeepEvalJudge(model_name=args.model, base_url=args.ollama_url, num_thread=args.num_thread)
    evaluator = RAGEvaluator(config=cfg, judge_model=judge)
    # Use sequential execution (async_mode=False) and concise scoring (include_reason=False)
    # so local 1B Ollama model executes reliably without concurrent CPU thrashing or JSON truncation.
    evaluator.metrics = {
        "faithfulness": FaithfulnessMetric(
            threshold=cfg.faithfulness_threshold,
            model=judge,
            include_reason=False,
            async_mode=False,
            truths_extraction_limit=6,
        ),
        "answer_relevancy": AnswerRelevancyMetric(threshold=cfg.answer_relevancy_threshold, model=judge, include_reason=False, async_mode=False),
        "contextual_relevancy": ContextualRelevancyMetric(threshold=cfg.contextual_relevancy_threshold, model=judge, include_reason=False, async_mode=False),
        "contextual_precision": ContextualPrecisionMetric(threshold=cfg.contextual_precision_threshold, model=judge, include_reason=False, async_mode=False),
        "contextual_recall": ContextualRecallMetric(threshold=cfg.contextual_recall_threshold, model=judge, include_reason=False, async_mode=False),
    }

    t0 = time.time()
    ordered_results: List[Dict[str, Any]] = []
    for idx, tc in enumerate(cases, start=1):
        qid = (tc.metadata or {}).get("question_id") or f"Q{idx:03d}"
        if qid in completed_by_id:
            ordered_results.append(completed_by_id[qid])
            continue
        # Bound per-chunk length to 700 chars for fast CPU prefill while keeping all key evidence
        if tc.retrieval_context:
            tc.retrieval_context = [c[:700] for c in tc.retrieval_context]
        if tc.actual_output and len(tc.actual_output) > 1000:
            tc.actual_output = tc.actual_output[:1000]
        res = evaluator.evaluate_test_case(tc, case_id=qid)
        ordered_results.append(res)
        with ckpt_path.open("a", encoding="utf-8") as cf:
            cf.write(json.dumps(res) + "\n")
            cf.flush()
        m_str = " | ".join(
            f"{mn[:5]}={res['metrics'][mn]['score'] if res['metrics'][mn]['score'] is not None else 'ERR'}"
            for mn in METRIC_NAMES
        )
        log.info("[%d/%d] %s | avg=%.3f | pass=%s | %.1fs | %s", idx, len(cases), qid, res["average_score"], res["all_passed"], res["duration_seconds"], m_str)
        if args.sync_every > 0 and (len(ordered_results) % args.sync_every == 0):
            partial_elapsed = sum(r.get("duration_seconds", 0.0) for r in ordered_results)
            partial_report = aggregate_results(
                ordered_results, cfg, judge, f"benchmark_40_ollama_{args.mode}_in_progress", partial_elapsed
            )
            PROD_TELEMETRY_DIR.mkdir(parents=True, exist_ok=True)
            (PROD_TELEMETRY_DIR / "latest_eval_run.json").write_text(
                json.dumps(partial_report, indent=2), encoding="utf-8"
            )
            log.info("Updated latest_eval_run.json progressively (%d/%d cases)", len(ordered_results), len(cases))
        for h in logging.getLogger().handlers:
            h.flush()

    total_elapsed = sum(r.get("duration_seconds", 0.0) for r in ordered_results) if args.resume else (time.time() - t0)
    source_label = f"benchmark_40_ollama_{args.mode}"
    report = aggregate_results(ordered_results, cfg, judge, source_label, total_elapsed)
    artifacts = write_outputs(report, RESULTS_DIR, prefix)

    if not args.no_mlflow:
        run_id = log_report_to_mlflow(
            report=report,
            artifacts=artifacts,
            experiment_name=cfg.mlflow_experiment_name,
            run_name=f"deepeval_ollama_{args.model.replace(':', '_')}_{prefix}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}",
            tracking_uri=args.mlflow_uri,
        )
        report["mlflow_experiment"] = cfg.mlflow_experiment_name
        report["mlflow_run_id"] = run_id
        for key in ("json", "latest_json"):
            artifacts[key].write_text(json.dumps(report, indent=2), encoding="utf-8")

    if args.sync_telemetry:
        archived = sync_to_prometheus_telemetry(report, artifacts["csv"])
        log.info("Synced genuine report to Prometheus telemetry: %s", archived)

    print("\n" + "=" * 78)
    print(f"DEEPEVAL OLLAMA ({args.model}) SUMMARY — {args.mode.upper()} ({len(ordered_results)} CASES)")
    print("=" * 78)
    print(
        f"Overall Mean: {report['overall_mean_score']:.4f} | Passed: {report['cases_passed']} | "
        f"Failed: {report['cases_failed']} | Cases w/ Errors: {report['cases_with_errors']} | "
        f"Duration: {report['total_duration_seconds']:.1f}s | MLflow Run: {report.get('mlflow_run_id')}"
    )
    print("-" * 78)
    for mn, agg in report["aggregates"].items():
        ms = f"{agg['mean_score']:.4f}" if agg["mean_score"] is not None else "N/A"
        pr = f"{agg['pass_rate']*100:.1f}%" if agg["pass_rate"] is not None else "N/A"
        print(f"{mn:<22} | eval={agg['evaluated_count']:<2} err={agg['error_count']:<2} | mean={ms:<6} | pass={pr}")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
