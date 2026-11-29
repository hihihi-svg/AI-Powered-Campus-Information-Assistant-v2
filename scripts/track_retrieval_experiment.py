"""Executes fair, side-by-side comparative retrieval benchmarks across:
1. Dense Retrieval Only (Qdrant + FastEmbed)
2. BM25 Retrieval Only (Rank-BM25 over chunk tokens)
3. Hybrid RRF Retrieval (Reciprocal Rank Fusion over Dense + BM25 + Entity)

Under identical queries, ground-truth evidence chunk IDs, and top_k=5.
Logs genuine runs into RVCE_Retrieval_Experiments with provenance=genuine.
"""

from __future__ import annotations

import sys
import time
import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.mlops.mlflow_tracker import get_tracker, EXP_RETRIEVAL
from src.retrieval.hybrid import HybridRetriever

GROUND_TRUTH_FILE = ROOT / "data" / "evaluation" / "mlflow" / "retrieval_ground_truth.json"


def load_ground_truth():
    with open(GROUND_TRUTH_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def evaluate_retrieval_mode(retriever: HybridRetriever, mode: str, queries_data: dict, top_k: int = 5):
    """Evaluates a specific retrieval mode (dense_only, bm25_only, or hybrid_rrf)."""
    print(f"\n--- Evaluating Retrieval Mode: {mode} (top_k={top_k}) ---", flush=True)

    latencies_ms = []
    r_at_1 = 0
    r_at_3 = 0
    r_at_5 = 0
    precisions_at_5 = []
    reciprocal_ranks = []
    unique_sources = set()
    total_retrieved_ids = []
    failed_queries = 0
    query_eval_results = []

    for qid, qinfo in queries_data.items():
        q_text = qinfo["query"]
        expected_ids = set(qinfo.get("expected_chunk_ids", []))
        keywords = [kw.lower() for kw in qinfo.get("keywords", [])]

        t0 = time.time()
        retrieved_items = []

        if mode == "dense_only":
            q_vec = retriever.embedder.embed_text(q_text)
            q_hits = retriever.vector_store.search(query_vector=q_vec, limit=top_k)
            for hit in q_hits:
                cid = hit["payload"]["chunk_id"]
                retrieved_items.append({
                    "chunk_id": cid,
                    "score": hit["score"],
                    "chunk": retriever.chunk_by_id.get(cid, hit["payload"]),
                })
        elif mode == "bm25_only":
            retrieved_items = retriever.bm25.query(q_text, top_k=top_k)
        elif mode == "hybrid_rrf":
            retrieved_items = retriever.retrieve(q_text, top_k=top_k)
        else:
            raise ValueError(f"Unknown mode: {mode}")

        elapsed_ms = (time.time() - t0) * 1000
        latencies_ms.append(elapsed_ms)

        if not retrieved_items:
            failed_queries += 1
            reciprocal_ranks.append(0.0)
            precisions_at_5.append(0.0)
            continue

        cids = [item.get("chunk_id") for item in retrieved_items]
        total_retrieved_ids.extend(cids)

        # Evaluate relevance
        # A chunk is relevant if its ID matches expected_ids OR it contains all keywords
        first_rel_rank = None
        rel_count = 0

        for rank, item in enumerate(retrieved_items, start=1):
            cid = item.get("chunk_id")
            chunk_data = item.get("chunk") or {}
            src = chunk_data.get("source_type") or item.get("source_type") or "unknown"
            unique_sources.add(src)

            txt = (chunk_data.get("content") or chunk_data.get("text") or "").lower()
            title = (chunk_data.get("title") or "").lower()
            full = f"{title} {txt}"

            is_relevant = (cid in expected_ids) or all(kw in full for kw in keywords)
            if is_relevant:
                rel_count += 1
                if first_rel_rank is None:
                    first_rel_rank = rank

        # Compute MRR & Recalls
        if first_rel_rank is not None:
            reciprocal_ranks.append(1.0 / first_rel_rank)
            if first_rel_rank == 1:
                r_at_1 += 1
            if first_rel_rank <= 3:
                r_at_3 += 1
            if first_rel_rank <= 5:
                r_at_5 += 1
        else:
            reciprocal_ranks.append(0.0)

        p_at_5 = rel_count / top_k
        precisions_at_5.append(p_at_5)

        query_eval_results.append({
            "query_id": qid,
            "query": q_text,
            "expected_ids": list(expected_ids),
            "retrieved_chunk_ids": cids,
            "first_relevant_rank": first_rel_rank,
            "relevant_count_in_top5": rel_count,
            "latency_ms": round(elapsed_ms, 2),
        })

    num_queries = len(queries_data)
    unique_ids_count = len(set(total_retrieved_ids))
    duplicate_rate = 1.0 - (unique_ids_count / len(total_retrieved_ids)) if total_retrieved_ids else 0.0

    metrics = {
        "recall_at_1": round(r_at_1 / num_queries, 3),
        "recall_at_3": round(r_at_3 / num_queries, 3),
        "recall_at_5": round(r_at_5 / num_queries, 3),
        "precision_at_5": round(sum(precisions_at_5) / num_queries, 3),
        "mean_reciprocal_rank": round(sum(reciprocal_ranks) / num_queries, 3),
        "avg_retrieval_latency_ms": round(sum(latencies_ms) / len(latencies_ms), 2),
        "source_diversity_count": len(unique_sources),
        "duplicate_retrieval_rate": round(duplicate_rate, 3),
        "failed_query_count": failed_queries,
    }

    config = {
        "retrieval_mode": mode,
        "top_k": top_k,
        "dense_weight": 1.0 if mode in ("dense_only", "hybrid_rrf") else 0.0,
        "bm25_weight": 1.0 if mode in ("bm25_only", "hybrid_rrf") else 0.0,
        "rrf_k": 60 if mode == "hybrid_rrf" else 0,
        "queries_count": num_queries,
        "evaluation_dataset": "retrieval_ground_truth.json",
    }

    print(f"Results for {mode}:", flush=True)
    print(f"  Recall@1: {metrics['recall_at_1']} | Recall@5: {metrics['recall_at_5']} | Precision@5: {metrics['precision_at_5']} | MRR: {metrics['mean_reciprocal_rank']} | Latency: {metrics['avg_retrieval_latency_ms']} ms", flush=True)

    return metrics, config, query_eval_results


def main():
    tracker = get_tracker()
    retriever = HybridRetriever()
    ground_truth = load_ground_truth()

    modes = ["dense_only", "bm25_only", "hybrid_rrf"]
    run_ids = {}

    for mode in modes:
        metrics, config, eval_results = evaluate_retrieval_mode(retriever, mode, ground_truth, top_k=5)
        
        artifacts = {
            "configuration": config,
            "metrics_summary": metrics,
            "evaluation_results": eval_results,
        }

        run_id = tracker.log_retrieval_experiment(
            retriever_type=mode,
            top_k=5,
            dense_weight=config["dense_weight"],
            sparse_weight=config["bm25_weight"],
            rrf_k=config["rrf_k"],
            metrics=metrics,
            evaluation_results=eval_results,
            artifacts=artifacts,
            provenance="genuine",
            run_name=f"retrieval_{mode}_baseline",
            tags={
                "benchmark_suite": "retrieval_ground_truth_v1",
                "evaluation_framework": "genuine_side_by_side",
            },
        )
        run_ids[mode] = run_id
        print(f"Logged Genuine Retrieval Run [{mode}] ID: {run_id}", flush=True)

    print("\nAll 3 genuine retrieval experiments completed successfully!", flush=True)


if __name__ == "__main__":
    main()
