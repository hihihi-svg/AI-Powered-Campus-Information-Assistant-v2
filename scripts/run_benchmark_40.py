"""CLI runner for the Unified 40-Question RVCE RAG Benchmark.

Usage:
  python scripts/run_benchmark_40.py
  python scripts/run_benchmark_40.py --api-url http://127.0.0.1:8000 --top-k 5
  python scripts/run_benchmark_40.py --limit 5 --skip-mlflow
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.benchmark.runner import run_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Execute the unified 40-question RAG benchmark through live FastAPI /query."
    )
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="FastAPI backend base URL (default: http://127.0.0.1:8000)",
    )
    parser.add_argument(
        "--dataset",
        default="data/benchmark/benchmark_40.csv",
        help="Path to 40-question benchmark CSV",
    )
    parser.add_argument("--top-k", type=int, default=3, help="Hybrid retrieval top_k (default: 3)")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional limit on number of questions (default: all 40)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=360.0,
        help="Per-question HTTP request timeout in seconds (default: 360)",
    )
    parser.add_argument(
        "--git-commit",
        default=None,
        help="Optional Git commit hash override (useful inside containers without .git mounted)",
    )
    parser.add_argument(
        "--enable-deepeval-judge",
        action="store_true",
        help="Enable external OpenAI DeepEval LLM-as-judge if OPENAI_API_KEY is configured",
    )
    parser.add_argument(
        "--skip-mlflow",
        action="store_true",
        help="Skip logging run to MLflow tracking server",
    )
    parser.add_argument(
        "--mlflow-uri",
        default=None,
        help="Override MLFLOW_TRACKING_URI (default: env MLFLOW_TRACKING_URI or http://localhost:5000)",
    )
    parser.add_argument(
        "--resume-from",
        default=None,
        help="Optional path to an existing benchmark_results.csv to preserve completed rows and resume remaining questions",
    )
    args = parser.parse_args()

    summary = run_benchmark(
        api_url=args.api_url,
        dataset_path=Path(args.dataset),
        top_k=args.top_k,
        limit=args.limit,
        timeout=args.timeout,
        enable_deepeval_judge=args.enable_deepeval_judge,
        log_mlflow=not args.skip_mlflow,
        mlflow_tracking_uri=args.mlflow_uri,
        git_commit_override=args.git_commit,
        resume_from=Path(args.resume_from) if args.resume_from else None,
    )

    print("\n" + "=" * 72)
    print(f"[OK] Benchmark Run Completed: {summary['benchmark_run_id']}")
    print(f"     Completed / Total : {summary['completed_questions']} / {summary['total_questions']} (Failed: {summary['failed_questions']})")
    print(f"     Retrieval Hit Rate: {summary['retrieval_hit_rate']:.2%} (Chunk Hit: {summary['chunk_hit_rate']:.2%})")
    print(f"     Avg Correctness   : {summary['average_correctness']:.2%} (Keyword Recall: {summary['average_keyword_recall']:.2%})")
    print(f"     Avg Faithfulness  : {summary['average_faithfulness']:.2%} (Grounded Rate: {summary['grounded_answer_rate']:.2%})")
    print(f"     Avg Latency       : ret={summary['average_retrieval_latency_seconds']:.4f}s | gen={summary['average_generation_latency_seconds']:.2f}s | total={summary['average_total_latency_seconds']:.2f}s")
    print(f"     MLflow Run ID     : {summary.get('mlflow_run_id') or 'not_logged'}")
    print(f"     Results Folder    : results/benchmark/{summary['benchmark_run_id']}/")
    print("=" * 72)


if __name__ == "__main__":
    main()
