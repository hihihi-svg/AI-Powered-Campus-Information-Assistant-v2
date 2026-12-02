"""Log a genuine Ollama DeepEval JSON report to an MLflow tracking server (e.g. Azure rvce-mlflow)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import mlflow


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--csv", type=Path, default=None)
    p.add_argument("--tracking-uri", default=os.getenv("MLFLOW_TRACKING_URI", "http://rvce-mlflow:5000"))
    p.add_argument("--experiment", default="RVCE_DeepEval_Evaluations")
    args = p.parse_args()

    report = json.loads(args.report.read_text(encoding="utf-8"))
    if report.get("is_mock_judge", True):
        raise RuntimeError("Refusing to log mock judge report.")

    mlflow.set_tracking_uri(args.tracking_uri)
    mlflow.set_experiment(args.experiment)

    n = int(report.get("total_cases_evaluated", 0))
    model = str(report.get("judge_model", "ollama:gemma3:1b")).replace(":", "_")
    ts = str(report.get("timestamp", "")).replace(":", "").replace("-", "")[:15]
    run_name = f"deepeval_{model}_{n}q_{ts}"

    tags = {
        "component": "evaluation",
        "evaluation_framework": "DeepEval",
        "evaluation_source": str(report.get("evaluation_source", "benchmark_40_ollama")),
        "judge_provider": str(report.get("judge_provider", "ollama")),
        "judge_model": str(report.get("judge_model", "ollama:gemma3:1b")),
        "is_mock_judge": "false",
        "sample_sufficiency": str(report.get("sample_sufficiency", "insufficient_sample")),
        "provenance": "genuine",
    }

    with mlflow.start_run(run_name=run_name, tags=tags) as run:
        mlflow.log_params({
            "judge_provider": tags["judge_provider"],
            "judge_model": tags["judge_model"],
            "evaluation_source": tags["evaluation_source"],
            "total_cases_evaluated": n,
        })
        metrics = {
            "overall_mean_score": float(report.get("overall_mean_score", 0.0)),
            "total_cases_evaluated": float(n),
            "cases_passed": float(report.get("cases_passed", 0)),
            "cases_failed": float(report.get("cases_failed", 0)),
            "cases_with_errors": float(report.get("cases_with_errors", 0)),
            "case_pass_rate": float(report.get("cases_passed", 0)) / max(1, n),
            "total_duration_seconds": float(report.get("total_duration_seconds", 0.0)),
        }
        for mn, agg in (report.get("aggregates") or {}).items():
            if agg.get("mean_score") is not None:
                metrics[f"{mn}_mean"] = float(agg["mean_score"])
            if agg.get("pass_rate") is not None:
                metrics[f"{mn}_pass_rate"] = float(agg["pass_rate"])
            metrics[f"{mn}_evaluated_count"] = float(agg.get("evaluated_count", 0))
            metrics[f"{mn}_error_count"] = float(agg.get("error_count", 0))
        mlflow.log_metrics(metrics)
        mlflow.log_artifact(str(args.report), artifact_path="deepeval_ollama_reports")
        if args.csv and args.csv.exists():
            mlflow.log_artifact(str(args.csv), artifact_path="deepeval_ollama_reports")
        print(f"AZURE_MLFLOW_RUN_ID={run.info.run_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
