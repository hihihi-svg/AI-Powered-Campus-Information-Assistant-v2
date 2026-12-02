"""
CLI runner for DeepEval RAG evaluations on RVCE Campus Information Assistant.

Usage:
  # Evaluate real 40-question benchmark outputs with local Qwen judge (preserves results/benchmark/)
  python scripts/run_deepeval.py --benchmark-40 --judge-provider local_qwen --limit 8 --stratified

  # Evaluate all 40 benchmark cases with OpenAI gpt-4o-mini
  python scripts/run_deepeval.py --benchmark-40 --judge-provider openai

  # Evaluate single live query via FastAPI backend (/query)
  python scripts/run_deepeval.py --query "Who is the principal of RVCE?" --judge-provider local_qwen

  # Offline deterministic mock smoke test (explicitly flagged is_mock_judge=true)
  python scripts/run_deepeval.py --offline --smoke-test --judge-provider mock
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.evaluation.custom_judge import get_judge_model
from src.evaluation.deepeval_config import get_evaluation_config
from src.evaluation.rag_evaluator import RAGEvaluator, load_benchmark_40_test_cases
from src.evaluation.rag_test_case import create_rag_test_case

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("run_deepeval")

SMOKE_TEST_CASES = [
    {
        "id": "smoke_q1_principal",
        "query": "Who is the principal of RVCE?",
        "ground_truth": "Dr. K. N. Subramanya is the Principal of RV College of Engineering (RVCE), Bengaluru.",
        "offline_context": [
            "Dr. K. N. Subramanya is the Principal of RV College of Engineering (RVCE), Bengaluru. He has been leading the institution in academic excellence and research.",
            "Contact RV College of Engineering | Key Executives: Principal - Dr. K. N. Subramanya, Vice Principal - Dr. K. S. Geetha.",
        ],
        "offline_answer": (
            "Direct Answer:\n"
            "Dr. K. N. Subramanya is the Principal of RV College of Engineering (RVCE), Bengaluru [Document ID: rvce_executives | Chunk ID: c_001].\n\n"
            "Detailed Explanation:\n"
            "Dr. K. N. Subramanya heads the institution as Principal, supported by Vice Principal Dr. K. S. Geetha.\n\n"
            "Source References:\n"
            "- Document ID: rvce_executives | Chunk ID: c_001"
        ),
    },
    {
        "id": "smoke_q2_cse_placement",
        "query": "What are the placement statistics for the Computer Science department in RVCE?",
        "ground_truth": "The Computer Science and Engineering department at RVCE records top placement statistics with over 90% placement rates and high salary packages from premier companies.",
        "offline_context": [
            "The Department of Computer Science and Engineering at RVCE consistently achieves over 90% placement rates with top recruiters like Google, Microsoft, and Amazon offering high compensation packages.",
            "RVCE Placements: CSE department students secured numerous offers with an average salary exceeding 15 LPA.",
        ],
        "offline_answer": (
            "Direct Answer:\n"
            "The Computer Science and Engineering (CSE) department at RVCE consistently records exceptional placement statistics with over 90% placement rates [Document ID: cse_placements | Chunk ID: c_002].\n\n"
            "Detailed Explanation:\n"
            "Students receive offers from tier-1 technology firms including Microsoft and Amazon, maintaining an average package above 15 LPA.\n\n"
            "Source References:\n"
            "- Document ID: cse_placements | Chunk ID: c_002"
        ),
    },
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="DeepEval RAG Evaluation Runner")
    parser.add_argument("--benchmark-40", action="store_true", help="Evaluate saved 40Q benchmark outputs via DeepEval")
    parser.add_argument("--limit", type=int, default=None, help="Max cases to evaluate from benchmark-40 (default: all 40)")
    parser.add_argument("--stratified", action="store_true", help="Balance --limit across all 8 benchmark categories")
    parser.add_argument("--live", action="store_true", help="With --benchmark-40, query live /query API instead of saved outputs")
    parser.add_argument("--query", type=str, help="Single query to evaluate against live system")
    parser.add_argument("--ground-truth", type=str, help="Ground truth reference answer for single query")
    parser.add_argument("--smoke-test", action="store_true", help="Run 2-question smoke test")
    parser.add_argument("--offline", action="store_true", help="Offline smoke test (no live backend calls)")
    parser.add_argument("--judge-provider", type=str, choices=["openai", "local_qwen", "mock"], default=None)
    parser.add_argument("--judge-model", type=str, default=None)
    parser.add_argument("--api-url", type=str, default="http://127.0.0.1:8000")
    parser.add_argument("--mlflow-uri", type=str, default=None, help="Optional MLflow tracking URI override")
    parser.add_argument("--no-mlflow", action="store_true", help="Disable MLflow logging for this run")
    parser.add_argument("--output-dir", type=str, default="data/evaluation/deepeval")
    return parser.parse_args()


def _print_batch_summary(report: dict, output_dir: Path) -> None:
    print("\n" + "=" * 78)
    print("DEEPEVAL EVALUATION SUMMARY")
    print("=" * 78)
    print(
        f"Source: {report['evaluation_source']} | Judge: {report['judge_model']} "
        f"(is_mock={report['is_mock_judge']})"
    )
    print(
        f"Cases: {report['total_cases_evaluated']} "
        f"(Passed: {report['cases_passed']}, Failed: {report['cases_failed']}, "
        f"Errors: {report['cases_with_errors']}) | Sufficiency: {report['sample_sufficiency']}"
    )
    print(
        f"Overall Mean Score: {report['overall_mean_score']} | "
        f"Duration: {report['total_duration_seconds']}s | "
        f"MLflow Run: {report.get('mlflow_run_id') or 'disabled'}"
    )
    print("-" * 78)
    for m_name, agg in report["aggregates"].items():
        mean_str = f"{agg['mean_score']:.4f}" if agg["mean_score"] is not None else "N/A"
        pass_rate = f"{agg['pass_rate']*100:.1f}%" if agg["pass_rate"] is not None else "N/A"
        print(
            f"{m_name.upper():<22} | Eval: {agg['evaluated_count']:<2} | Err: {agg['error_count']:<2} | "
            f"Mean: {mean_str:<6} | Thr: {agg['threshold']:.2f} | Pass: {pass_rate}"
        )
    print("=" * 78)
    print(f"Artifacts saved to: {output_dir.resolve()}\n")


def main() -> int:
    args = parse_args()

    cfg = get_evaluation_config(
        judge_provider=args.judge_provider,
        judge_model_name=args.judge_model,
        output_dir=Path(args.output_dir),
        enable_mlflow_logging=not args.no_mlflow,
    )

    logger.info(
        "Initializing DeepEval judge: provider=%s model=%s allow_mock_fallback=%s",
        cfg.judge_provider,
        cfg.judge_model_name,
        cfg.allow_mock_fallback,
    )
    judge = get_judge_model(
        provider=cfg.judge_provider,
        model_name=cfg.judge_model_name,
        local_model_path=cfg.local_model_path,
        allow_mock_fallback=cfg.allow_mock_fallback,
    )

    evaluator = RAGEvaluator(
        config=cfg,
        judge_model=judge,
        api_base_url=args.api_url,
        mlflow_tracking_uri=args.mlflow_uri,
    )

    if args.benchmark_40:
        cases = load_benchmark_40_test_cases(limit=args.limit, stratified=args.stratified)
        if args.live:
            items = [
                {"case_id": (tc.metadata or {}).get("question_id"), "query": tc.input, "expected_output": tc.expected_output}
                for tc in cases
            ]
            source = "benchmark_40_live"
        else:
            items = cases
            source = "benchmark_40_saved"

        logger.info("Running DeepEval on %d benchmark-40 cases (source=%s)...", len(items), source)
        report = evaluator.evaluate_batch(
            items,
            export_reports=True,
            evaluation_source=source,
            log_to_mlflow=not args.no_mlflow,
        )
        _print_batch_summary(report, cfg.output_dir)
        return 0

    if args.query:
        logger.info("Running single query evaluation: '%s'", args.query)
        try:
            if args.offline:
                tc = create_rag_test_case(
                    query=args.query,
                    actual_output=f"Simulated response to: {args.query}",
                    retrieval_context=["Sample campus reference evidence."],
                    expected_output=args.ground_truth,
                )
                res = evaluator.evaluate_test_case(tc)
            else:
                res = evaluator.query_and_evaluate(
                    query=args.query,
                    expected_output=args.ground_truth,
                )

            print("\n" + "=" * 60)
            print("DEEPEVAL EVALUATION RESULT")
            print("=" * 60)
            print(f"Query: {res['input']}")
            print(f"Overall Passed: {res['all_passed']} (Average Score: {res['average_score']})")
            if res.get("langsmith_trace_id"):
                print(f"LangSmith Trace ID: {res['langsmith_trace_id']}")
            print("-" * 60)
            for m_name, m_res in res["metrics"].items():
                status = "SKIPPED" if m_res["skipped"] else ("PASS" if m_res["success"] else "FAIL")
                score_str = f"{m_res['score']:.3f}" if m_res["score"] is not None else "N/A"
                print(f"{m_name.upper():<25} | Status: {status:<8} | Score: {score_str:<6} | Threshold: {m_res['threshold']}")
            print("=" * 60 + "\n")
            return 0
        except Exception as e:
            logger.error("Query evaluation failed: %s", e, exc_info=True)
            return 1

    if args.smoke_test or not sys.argv[1:]:
        logger.info("Starting DeepEval smoke test (offline=%s, provider=%s)...", args.offline, cfg.judge_provider)
        test_items = []
        for case in SMOKE_TEST_CASES:
            if args.offline:
                test_items.append(
                    create_rag_test_case(
                        query=case["query"],
                        actual_output=case["offline_answer"],
                        retrieval_context=case["offline_context"],
                        expected_output=case["ground_truth"],
                        name=case["id"],
                    )
                )
            else:
                test_items.append({
                    "case_id": case["id"],
                    "query": case["query"],
                    "expected_output": case["ground_truth"],
                })

        report = evaluator.evaluate_batch(
            test_items,
            export_reports=True,
            evaluation_source="offline_smoke" if args.offline else "live_smoke",
            log_to_mlflow=not args.no_mlflow,
        )
        _print_batch_summary(report, cfg.output_dir)
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
