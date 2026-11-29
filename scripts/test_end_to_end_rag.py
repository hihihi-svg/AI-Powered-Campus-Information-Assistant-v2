#!/usr/bin/env python3
"""End-to-End RAG + Local GGUF LLM Integration Test.

Executes real campus queries against:
1. HybridRetriever (Qdrant dense vector search + BM25 sparse search + RRF fusion)
2. LLMAnswerGenerator with LlamaCppProvider (local Qwen 2.5 1.5B Q4_K_M GGUF model)
3. Strict citation validation against retrieved chunk and document IDs.

No mocked retrievals, no synthetic chunks, no external APIs.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

# Ensure workspace root is in sys.path
WORKSPACE_DIR = Path(__file__).resolve().parent.parent
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

from src.retrieval.hybrid import HybridRetriever
from src.generation.generator import LLMAnswerGenerator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("test_e2e_rag")


QUERIES = [
    {
        "id": "q1_calendar",
        "category": "Academic Calendar",
        "query": "When did the fast track semester examinations commence in the 2024 academic calendar?",
        "expected_domain": "Academic calendar dates / fast track examinations",
    },
    {
        "id": "q2_examination",
        "category": "Examination Circulars",
        "query": "What are the passing standards or SEE grade criteria for autonomous undergraduate programs?",
        "expected_domain": "Examination regulations / grading standards",
    },
    {
        "id": "q3_placement",
        "category": "Placement Statistics",
        "query": "What are the job role, CTC package, and hiring department for Microsoft 2027 placement offers?",
        "expected_domain": "Placement offers / Microsoft / CTC packages",
    },
    {
        "id": "q4_company_role",
        "category": "Company / Interview Specific",
        "query": "What technical topics, domains, or interview preparation guidelines are specified for Cisco?",
        "expected_domain": "Company profiles / placement preparation / Cisco",
    },
    {
        "id": "q5_insufficient_evidence",
        "category": "Refusal / Insufficient Evidence",
        "query": "What was the exact refund amount for the 2005 hostel mess deposit following student withdrawal?",
        "expected_domain": "Unrecorded policy / Expects grounded refusal or disclaimer",
    },
]


def run_e2e_pipeline() -> dict[str, Any]:
    print("=" * 80)
    print("RVCE CAMPUS INTELLIGENCE: END-TO-END RAG & LOCAL LLM TEST")
    print("=" * 80)

    # 1. Initialize Hybrid Retriever
    print("\n[1/3] Initializing Hybrid Retriever (Qdrant + BM25)...")
    t0 = time.time()
    retriever = HybridRetriever()
    points_count = retriever.vector_store.count()
    print(f"Hybrid Retriever ready in {time.time() - t0:.2f}s.")
    print(f"Qdrant indexed points: {points_count}")
    print(f"BM25 chunk corpus size: {len(retriever.chunks)}")

    # 2. Initialize Local LLM Generator (llama_cpp provider)
    print("\n[2/3] Initializing LLMAnswerGenerator with LlamaCppProvider...")
    t1 = time.time()
    generator = LLMAnswerGenerator(
        provider="llama_cpp",
        model_path="models/qwen2.5-1.5b-instruct-q4_k_m.gguf",
        context_length=4096,
        temperature=0.1,
        max_tokens=512,
        allow_fallback=False,  # Strictly enforce no silent fallback
    )
    print(f"LLMAnswerGenerator ready in {time.time() - t1:.2f}s.")
    print(f"Effective Provider: {generator.effective_provider}")
    print(f"Model Path: {generator.model_path}")

    # 3. Execute Queries
    print("\n[3/3] Executing 5 Real Campus Queries through RAG Pipeline...")
    results = []

    for idx, q_item in enumerate(QUERIES, 1):
        q_id = q_item["id"]
        category = q_item["category"]
        query_text = q_item["query"]

        print(f"\n--- Query {idx}/5: [{category}] ---")
        print(f"Question: {query_text}")

        # Step A: Hybrid Retrieval
        r_start = time.time()
        retrieved_chunks = retriever.retrieve(query=query_text, top_k=5)
        retrieval_latency = time.time() - r_start

        retrieved_summary = []
        for c in retrieved_chunks:
            chunk_data = c.get("chunk", {})
            retrieved_summary.append({
                "chunk_id": c.get("chunk_id", chunk_data.get("chunk_id")),
                "document_id": chunk_data.get("document_id"),
                "source_type": chunk_data.get("source_type"),
                "score": round(c.get("score", 0.0), 5),
                "matched_methods": c.get("matched_methods", []),
                "preview": (chunk_data.get("text", "") or chunk_data.get("content", "") or "")[:120].replace("\n", " "),
            })

        print(f"Retrieved {len(retrieved_chunks)} chunks in {retrieval_latency:.3f}s:")
        for r in retrieved_summary:
            print(f"  - [{r['chunk_id']}] (Doc: {r['document_id']}, Score: {r['score']}, Methods: {r['matched_methods']}) {r['preview'][:60]}...")

        # Step B: LLM Generation
        g_start = time.time()
        gen_res = generator.generate_answer(
            query=query_text,
            retrieved_chunks=retrieved_chunks,
        )
        generation_latency = time.time() - g_start

        gen_meta = gen_res.get("generation_metadata", {})
        val_meta = gen_res.get("citation_validation", {})
        answer_text = gen_res.get("answer", "")
        is_grounded = gen_res.get("is_grounded", False)
        citations = gen_res.get("citations", [])
        verified_citations = val_meta.get("verified_citations", [])
        unverified_citations = val_meta.get("unverified_citations", [])
        precision = val_meta.get("precision", 1.0)

        print(f"Generated Answer in {generation_latency:.2f}s:")
        print(f"  Model: {gen_meta.get('model')} (Provider: {gen_meta.get('provider')})")
        print(f"  Grounded: {is_grounded} | Precision: {precision:.1%}")
        print(f"  Citations: {citations}")
        print(f"  Verified: {verified_citations}")
        print(f"  Unverified: {unverified_citations}")
        print(f"Answer snippet:\n  {answer_text[:240]}...\n")

        query_result = {
            "query_id": q_id,
            "category": category,
            "query": query_text,
            "retrieval": {
                "latency_seconds": round(retrieval_latency, 3),
                "chunk_count": len(retrieved_chunks),
                "chunks": retrieved_summary,
            },
            "generation": {
                "latency_seconds": round(generation_latency, 3),
                "answer": answer_text,
                "is_grounded": is_grounded,
                "citation_precision": round(precision, 3),
                "citations": citations,
                "verified_citations": verified_citations,
                "unverified_citations": unverified_citations,
                "model": gen_meta.get("model"),
                "provider": gen_meta.get("provider"),
                "fallback_used": gen_meta.get("fallback_used", False),
            },
            "total_latency_seconds": round(retrieval_latency + generation_latency, 3),
        }
        results.append(query_result)

    summary = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "model_path": "models/qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "provider": "llama_cpp",
        "qdrant_collection": "rvce_campus_knowledge",
        "qdrant_points": points_count,
        "bm25_chunks": len(retriever.chunks),
        "total_queries": len(results),
        "all_queries_grounded": all(r["generation"]["is_grounded"] for r in results),
        "zero_fallback_verified": all(not r["generation"]["fallback_used"] for r in results),
        "results": results,
    }

    out_json = WORKSPACE_DIR / "data" / "reports" / "end_to_end_rag_results.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"\nExecution complete! Results saved to {out_json}")
    return summary


if __name__ == "__main__":
    run_e2e_pipeline()
