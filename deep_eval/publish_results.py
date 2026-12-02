"""
Publish genuine Ollama DeepEval results from a checkpoint or report JSON to:
  1. deep_eval/results/ (versioned + latest JSON & CSV)
  2. data/evaluation/deepeval/ (Prometheus & Grafana Section G telemetry — preserves existing archives)
  3. MLflow experiment RVCE_DeepEval_Evaluations (local or remote HTTP tracking URI — preserves existing runs)
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from deep_eval.run_ollama_deepeval import (
    RESULTS_DIR,
    aggregate_results,
    log_report_to_mlflow,
    sync_to_prometheus_telemetry,
    write_outputs,
)
from src.evaluation.deepeval_config import DeepEvalConfig


def main() -> int:
    p = argparse.ArgumentParser(description="Publish genuine DeepEval checkpoint/report to Telemetry & MLflow")
    p.add_argument("--checkpoint", type=Path, required=True, help="Path to JSONL checkpoint file")
    p.add_argument("--prefix", default="full_40q", help="Output filename prefix")
    p.add_argument("--source", default="benchmark_40_ollama_gemma3_1b", help="evaluation_source label")
    p.add_argument("--model", default="gemma3:1b", help="Ollama model tag")
    p.add_argument("--mlflow-uri", default=None, help="Optional MLflow tracking URI (defaults to local ./mlruns)")
    p.add_argument("--no-mlflow", action="store_true")
    p.add_argument("--no-telemetry", action="store_true")
    args = p.parse_args()

    if not args.checkpoint.exists():
        raise FileNotFoundError(f"Checkpoint not found: {args.checkpoint}")

    records = []
    seen = set()
    for line in args.checkpoint.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        cid = rec.get("case_id")
        if cid not in seen:
            seen.add(cid)
            records.append(rec)

    if not records:
        raise RuntimeError("Checkpoint has 0 completed test cases — refusing to publish empty run.")

    cfg = DeepEvalConfig(
        judge_provider="ollama",
        judge_model_name=args.model,
        output_dir=RESULTS_DIR,
        enable_mlflow_logging=not args.no_mlflow,
        mlflow_experiment_name="RVCE_DeepEval_Evaluations",
        allow_mock_fallback=False,
        min_sufficient_cases=8,
    )
    total_elapsed = sum(float(r.get("duration_seconds") or 0.0) for r in records)
    stub_judge = SimpleNamespace(
        get_model_name=lambda: f"ollama:{args.model}",
        call_count=len(records) * 10,
        retry_count=0,
    )
    report = aggregate_results(records, cfg, stub_judge, args.source, total_elapsed)
    artifacts = write_outputs(report, RESULTS_DIR, args.prefix)

    if not args.no_mlflow:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        run_id = log_report_to_mlflow(
            report=report,
            artifacts=artifacts,
            experiment_name=cfg.mlflow_experiment_name,
            run_name=f"deepeval_ollama_{args.model.replace(':', '_')}_{len(records)}q_{ts}",
            tracking_uri=args.mlflow_uri,
        )
        report["mlflow_experiment"] = cfg.mlflow_experiment_name
        report["mlflow_run_id"] = run_id
        for k in ("json", "latest_json"):
            artifacts[k].write_text(json.dumps(report, indent=2), encoding="utf-8")

    archived = None
    if not args.no_telemetry:
        archived = sync_to_prometheus_telemetry(report, artifacts["csv"])

    print(
        json.dumps(
            {
                "cases": report["total_cases_evaluated"],
                "overall_mean_score": report["overall_mean_score"],
                "cases_passed": report["cases_passed"],
                "cases_failed": report["cases_failed"],
                "total_duration_seconds": report["total_duration_seconds"],
                "mlflow_run_id": report.get("mlflow_run_id"),
                "archived_telemetry": str(archived) if archived else None,
                "aggregates": {k: v["mean_score"] for k, v in report["aggregates"].items()},
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
