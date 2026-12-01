"""CLI runner for the Controlled 3-Phase River Online Drift Detection Pipeline.

Usage:
  python scripts/run_drift_pipeline.py --all-phases
  python scripts/run_drift_pipeline.py --phase baseline
  python scripts/run_drift_pipeline.py --phase normal_replay
  python scripts/run_drift_pipeline.py --phase drift_simulation
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.benchmark.drift_pipeline import run_drift_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the 3-phase River online drift pipeline through live FastAPI hybrid retrieval."
    )
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="FastAPI backend base URL (default: http://127.0.0.1:8000)",
    )
    parser.add_argument(
        "--phase",
        choices=["baseline", "normal_replay", "drift_simulation", "all"],
        default="all",
        help="Phase to execute (default: all)",
    )
    parser.add_argument(
        "--all-phases",
        action="store_true",
        help="Execute all 3 phases sequentially: baseline -> normal_replay -> drift_simulation",
    )
    parser.add_argument("--top-k", type=int, default=5, help="Hybrid retrieval top_k (default: 5)")
    parser.add_argument(
        "--experiment-id",
        default=None,
        help="Optional unique experiment run ID (default: auto-generated UTC batch_<timestamp>)",
    )
    args = parser.parse_args()

    phases = (
        ["baseline", "normal_replay", "drift_simulation"]
        if args.all_phases or args.phase == "all"
        else [args.phase]
    )

    summary = run_drift_pipeline(
        api_url=args.api_url,
        phases=phases,
        top_k=args.top_k,
        reset_isolated_state=(args.all_phases or args.phase in ("all", "baseline")),
        experiment_id=args.experiment_id,
    )

    print(f"[OK] Drift pipeline completed: {summary['drift_batch_id']}")
    print(f"     Total queries processed: {summary['total_queries_processed']}")
    print(f"     Total drift events:      {summary['total_drift_events']}")
    for pname, pstats in summary["phases"].items():
        print(
            f"     - {pname:16s}: queries={pstats['queries_processed']}, "
            f"events={pstats['drift_events_detected']}, "
            f"mean_words={pstats['mean_query_word_len']:.1f}, "
            f"mean_latency={pstats['mean_retrieval_latency_seconds']:.4f}s"
        )
    print("     Outputs saved to results/drift/ (and archived under results/drift/" + summary["drift_batch_id"] + ")")


if __name__ == "__main__":
    main()
