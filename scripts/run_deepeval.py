"""
CLI runner for DeepEval RAG evaluations on RVCE Campus Information Assistant.
Usage:
  python scripts/run_deepeval.py --smoke-test
  python scripts/run_deepeval.py --query "Who is the principal of RVCE?" --judge-provider openai
  python scripts/run_deepeval.py --offline --smoke-test
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.evaluation.custom_judge import get_judge_model
from src.evaluation.deepeval_config import get_evaluation_config
from src.evaluation.rag_evaluator import RAGEvaluator
from src.evaluation.rag_test_case import create_rag_test_case

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("run_deepeval")

# Standard RVCE smoke test cases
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
    parser.add_argument("--query", type=str, help="Single query to evaluate against live system")
    parser.add_argument("--ground-truth", type=str, help="Ground truth reference answer for single query")
    parser.add_argument("--smoke-test", action="store_true", help="Run 2-question smoke test to verify evaluation pipeline")
    parser.add_argument("--offline", action="store_true", help="Run offline simulation using pre-configured contexts (no live API calls)")
    parser.add_argument("--judge-provider", type=str, choices=["openai", "local_qwen", "mock"], default=None, help="LLM judge provider")
    parser.add_argument("--judge-model", type=str, default=None, help="Judge model identifier (e.g., gpt-4o-mini)")
    parser.add_argument("--api-url", type=str, default="http://127.0.0.1:8000", help="FastAPI backend URL")
    parser.add_argument("--output-dir", type=str, default="data/evaluation/deepeval", help="Evaluation output directory")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    # Load configuration
    cfg = get_evaluation_config(
        judge_provider=args.judge_provider,
        judge_model_name=args.judge_model,
        output_dir=Path(args.output_dir),
    )

    logger.info("Initializing DeepEval judge with provider: %s (model: %s)", cfg.judge_provider, cfg.judge_model_name)
    judge = get_judge_model(
        provider=cfg.judge_provider,
        model_name=cfg.judge_model_name,
        local_model_path=cfg.local_model_path,
    )

    evaluator = RAGEvaluator(
        config=cfg,
        judge_model=judge,
        api_base_url=args.api_url,
    )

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
            print("-" * 60)
            for m_name, m_res in res["metrics"].items():
                status = "SKIPPED" if m_res["skipped"] else ("PASS" if m_res["success"] else "FAIL")
                score_str = f"{m_res['score']:.3f}" if m_res["score"] is not None else "N/A"
                print(f"{m_name.upper():<25} | Status: {status:<8} | Score: {score_str:<6} | Threshold: {m_res['threshold']}")
                if m_res.get("reason"):
                    print(f"  Reason: {m_res['reason'][:120]}")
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
                tc = create_rag_test_case(
                    query=case["query"],
                    actual_output=case["offline_answer"],
                    retrieval_context=case["offline_context"],
                    expected_output=case["ground_truth"],
                    name=case["id"],
                )
                test_items.append(tc)
            else:
                test_items.append({
                    "case_id": case["id"],
                    "query": case["query"],
                    "expected_output": case["ground_truth"],
                })

        report = evaluator.evaluate_batch(test_items, export_reports=True)

        print("\n" + "=" * 70)
        print("DEEPEVAL SMOKE TEST SUMMARY")
        print("=" * 70)
        print(f"Total Cases: {report['total_cases_evaluated']} | Total Duration: {report['total_duration_seconds']}s")
        print(f"Judge Model: {report['judge_model']}")
        print(f"Overall Mean Score: {report['overall_mean_score']}")
        print("-" * 70)
        for m_name, agg in report["aggregates"].items():
            mean_str = f"{agg['mean_score']:.3f}" if agg["mean_score"] is not None else "N/A"
            pass_rate = f"{agg['pass_rate']*100:.1f}%" if agg["pass_rate"] is not None else "N/A"
            print(
                f"{m_name.upper():<24} | Evaluated: {agg['evaluated_count']} | Skipped: {agg['skipped_count']} | "
                f"Mean: {mean_str:<6} | Pass Rate: {pass_rate}"
            )
        print("=" * 70)
        print(f"Artifacts saved to: {cfg.output_dir.absolute()}\n")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
