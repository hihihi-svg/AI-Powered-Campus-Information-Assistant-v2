"""Reproducible DVC Pipeline Stage: Retrieval Evaluation & Metrics Collection

Executes standardized benchmark retrieval queries against the hybrid Qdrant + BM25 index
and updates data/reports/dvc_metrics.json.
"""

import sys
import json
import time
import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.retrieval.hybrid import HybridRetriever
from src.common import read_jsonl, settings


def load_params():
    params_file = ROOT / "params.yaml"
    if params_file.exists():
        with open(params_file, "r", encoding="utf-8") as f:
            return yaml.safe_load(f).get("retrieval", {})
    return {}


BENCHMARK_QUERIES = [
    {
        "query": "Who is the principal of RVCE?",
        "expected_terms": ["Subramanya", "Principal"],
        "category": "leadership",
    },
    {
        "query": "What are the placement statistics in RVCE?",
        "expected_terms": ["placement", "package", "offers"],
        "category": "placements",
    },
    {
        "query": "List the associate professors of AIML",
        "expected_terms": ["AIML", "Associate Professor"],
        "category": "faculty",
    },
    {
        "query": "What are the eligibility criteria for B.E. admission?",
        "expected_terms": ["eligibility", "admission", "marks", "KEA", "COMEDK"],
        "category": "admissions",
    },
    {
        "query": "Fee payment extension circular for higher semester",
        "expected_terms": ["fee", "circular", "extension", "semester"],
        "category": "circulars",
    },
]


def run_evaluation():
    params = load_params()
    top_k = params.get("top_k", 5)

    print("[DVC evaluate_retrieval] Initializing HybridRetriever...")
    t0 = time.time()
    retriever = HybridRetriever()
    init_time = round(time.time() - t0, 2)
    qdrant_count = retriever.vector_store.count()
    print(f"[DVC evaluate_retrieval] Connected to Qdrant collection ({qdrant_count} vectors) in {init_time}s.")

    query_results = []
    hits = 0
    total_latency = 0.0

    for item in BENCHMARK_QUERIES:
        q = item["query"]
        terms = item["expected_terms"]
        t_start = time.time()
        chunks = retriever.retrieve(query=q, top_k=top_k)
        lat = round(time.time() - t_start, 3)
        total_latency += lat

        # Check term recall in retrieved chunks (field is 'content')
        combined_text = " ".join(c.get("chunk", {}).get("content", c.get("text", "")) for c in chunks).lower()
        matched = sum(1 for term in terms if term.lower() in combined_text)
        recall_ratio = round(matched / len(terms), 2) if terms else 1.0
        if matched > 0:
            hits += 1

        query_results.append({
            "query": q,
            "category": item["category"],
            "retrieved_count": len(chunks),
            "matched_terms": matched,
            "total_terms": len(terms),
            "term_recall": recall_ratio,
            "latency_seconds": lat,
        })
        print(f"  Q: '{q}' -> {len(chunks)} chunks, term recall: {recall_ratio} in {lat}s")

    avg_latency = round(total_latency / len(BENCHMARK_QUERIES), 3)
    hit_rate = round(hits / len(BENCHMARK_QUERIES), 2)

    # Load dataset counts
    canon_file = ROOT / "data" / "canonical" / "campus_knowledge.jsonl"
    chunks_file = ROOT / "data" / "chunks" / "campus_chunks.jsonl"
    canon_count = sum(1 for _ in read_jsonl(canon_file)) if canon_file.exists() else 0
    chunks_count = sum(1 for _ in read_jsonl(chunks_file)) if chunks_file.exists() else 0

    metrics = {
        "pipeline": {
            "canonical_documents": canon_count,
            "total_chunks": chunks_count,
            "qdrant_points": qdrant_count,
            "embedding_dimensions": 384,
            "embedding_model": "BAAI/bge-small-en-v1.5",
        },
        "retrieval": {
            "benchmark_queries": len(BENCHMARK_QUERIES),
            "top_k": top_k,
            "hit_rate_at_k": hit_rate,
            "average_latency_seconds": avg_latency,
        },
        "query_details": query_results,
    }

    metrics_file = ROOT / "data" / "reports" / "dvc_metrics.json"
    metrics_file.parent.mkdir(parents=True, exist_ok=True)
    with open(metrics_file, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    print(f"\n[DVC evaluate_retrieval] Successfully updated metrics at {metrics_file}")
    print(f"  Summary: Docs={canon_count} | Chunks={chunks_count} | Points={qdrant_count} | HitRate@{top_k}={hit_rate} | AvgLatency={avg_latency}s")


if __name__ == "__main__":
    run_evaluation()
