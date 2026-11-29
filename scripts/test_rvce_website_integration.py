#!/usr/bin/env python3
"""Dedicated test script for RVCE website integration into the Campus Information Assistant.

Executes 8 curated campus queries representing different categories available in the downloaded
RVCE website pages:
1. Leadership / Institutional: Who is the principal of RVCE?
2. Departments: What engineering departments are available at RVCE?
3. Admissions: What are the admission eligibility requirements for B.E. programmes?
4. Academics: What academic circulars or planning resources are available?
5. Examinations: What examination and evaluation information is published?
6. Placements: What placement-related information is published on the RVCE website?
7. Contact Details: What are the contact details for RVCE and its placement department?
8. Statutory / Policies: What anti-ragging measures or statutory committees are established?

Runs through the full pipeline:
  User Query -> Hybrid Retrieval -> Context Assembly -> Local Qwen GGUF -> Citation Verification -> Answer
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

WORKSPACE_DIR = Path(__file__).resolve().parent.parent
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))

from src.retrieval.hybrid import HybridRetriever
from src.generation.generator import LLMAnswerGenerator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("test_rvce_web")

TEST_QUERIES = [
    {
        "id": "q1_principal",
        "category": "Leadership / Institutional",
        "query": "Who is the principal of RVCE?",
        "expected_domain": "Key executives / Principal Dr. K.N. Subramanya / Contact page",
    },
    {
        "id": "q2_departments",
        "category": "Academic Departments",
        "query": "What engineering departments are available at RVCE?",
        "expected_domain": "Department offerings (CSE, ISE, ECE, ME, Civil, Biotechnology, AIML, etc.)",
    },
    {
        "id": "q3_admissions",
        "category": "Admissions",
        "query": "What are the eligibility requirements for admission into undergraduate B.E. programmes at RVCE?",
        "expected_domain": "Admissions page (General Merit, SC/ST, KEA, COMEDK, NRI/PIO quotas)",
    },
    {
        "id": "q4_academics",
        "category": "Academic Circulars & Planning",
        "query": "What academic circulars or course planning details are published for undergraduate students?",
        "expected_domain": "Academic circulars, B.E. first year circulars, semester schemes",
    },
    {
        "id": "q5_examinations",
        "category": "Examinations",
        "query": "What examination-related information and guidelines are published on the RVCE website?",
        "expected_domain": "Academics and examinations page, CIE / SEE notices",
    },
    {
        "id": "q6_placements",
        "category": "Placement & Training",
        "query": "What placement-related information and training facilities are published on the RVCE website?",
        "expected_domain": "Department of Placement & Training page, Dean Dr. D. Ranganath, recruiters",
    },
    {
        "id": "q7_contact",
        "category": "Contact Details",
        "query": "What are the contact details of the principal and the placement department at RVCE?",
        "expected_domain": "Contact page phone/email (principal@rvce.edu.in, placement@rvce.edu.in)",
    },
    {
        "id": "q8_antiragging",
        "category": "Statutory Approvals & Policies",
        "query": "What statutory approvals, anti-ragging measures, or committees are established at RVCE?",
        "expected_domain": "Statutory committees, anti-ragging notices, UGC/AICTE approvals",
    },
]


def run_website_evaluation(save_reports: bool = True) -> dict[str, Any]:
    print("=" * 80)
    print("RVCE CAMPUS INTELLIGENCE: WEBSITE INTEGRATION EVALUATION")
    print("=" * 80)

    # 1. Initialize Hybrid Retriever
    print("\n[1/3] Initializing Hybrid Retriever over updated corpus...")
    t0 = time.time()
    retriever = HybridRetriever()
    print(f"Hybrid Retriever ready in {time.time() - t0:.2f}s.")
    print(f"Total Qdrant points: {retriever.vector_store.count()}")
    print(f"Total BM25 corpus chunks: {len(retriever.chunks)}")

    # 2. Initialize Local LLM Generator (llama_cpp provider)
    print("\n[2/3] Initializing LLMAnswerGenerator with LlamaCppProvider...")
    t1 = time.time()
    generator = LLMAnswerGenerator(
        provider="llama_cpp",
        model_path="models/qwen2.5-1.5b-instruct-q4_k_m.gguf",
        context_length=4096,
        temperature=0.1,
        max_tokens=512,
        allow_fallback=False,  # Enforce local GGUF model execution
    )
    print(f"LLMAnswerGenerator ready in {time.time() - t1:.2f}s.")

    # 3. Execute queries
    print("\n[3/3] Executing 8 Curated Website Test Queries...")
    results = []

    for idx, item in enumerate(TEST_QUERIES, 1):
        q_id = item["id"]
        cat = item["category"]
        query_text = item["query"]

        print(f"\n--- Query {idx}/8: [{cat}] ---")
        print(f"Question: {query_text}")

        r_start = time.time()
        retrieved_chunks = retriever.retrieve(query=query_text, top_k=5)
        retrieval_latency = time.time() - r_start

        retrieved_summary = []
        website_hits = 0
        for c in retrieved_chunks:
            cd = c.get("chunk", {})
            stype = cd.get("source_type")
            if stype == "rvce_website":
                website_hits += 1
            retrieved_summary.append({
                "chunk_id": c.get("chunk_id", cd.get("chunk_id")),
                "document_id": cd.get("document_id"),
                "source_type": stype,
                "source_url": cd.get("source_url"),
                "title": cd.get("title"),
                "score": round(c.get("score", 0.0), 5),
                "matched_methods": c.get("matched_methods", []),
                "excerpt": (cd.get("content") or cd.get("text") or "")[:180].replace("\n", " "),
            })

        print(f"Retrieved {len(retrieved_chunks)} chunks in {retrieval_latency:.3f}s (Website chunks: {website_hits}/{len(retrieved_chunks)}):")
        for r in retrieved_summary:
            print(f"  - [{r['source_type']}] (Score: {r['score']}) {r['title']}")
            print(f"    URL: {r['source_url']}")
            print(f"    Excerpt: {r['excerpt'][:100]}...")

        g_start = time.time()
        gen_res = generator.generate_answer(
            query=query_text,
            retrieved_chunks=retrieved_chunks,
        )
        generation_latency = time.time() - g_start

        answer_text = gen_res.get("answer", "")
        citations = gen_res.get("citations", [])
        val_meta = gen_res.get("citation_validation", {})
        is_grounded = gen_res.get("is_grounded", False)
        g_status = gen_res.get("grounding_status", "unknown")
        support = gen_res.get("evidence_support", {})

        print(f"Generated Answer in {generation_latency:.2f}s:")
        print(f"  Grounded: {is_grounded} (Status: {g_status})")
        print(f"  Citations: {citations} (Verified: {val_meta.get('verified_citations')})")
        print(f"Answer:\n  {answer_text[:280]}...\n")

        results.append({
            "query_id": q_id,
            "category": cat,
            "query": query_text,
            "expected_domain": item["expected_domain"],
            "retrieval": {
                "latency_seconds": round(retrieval_latency, 3),
                "total_chunks": len(retrieved_chunks),
                "website_chunks_count": website_hits,
                "chunks": retrieved_summary,
            },
            "generation": {
                "latency_seconds": round(generation_latency, 3),
                "answer": answer_text,
                "citations": citations,
                "verified_citations": val_meta.get("verified_citations", []),
                "unverified_citations": val_meta.get("unverified_citations", []),
                "citation_precision": val_meta.get("precision"),
                "is_grounded": is_grounded,
                "grounding_status": g_status,
                "evidence_support": support,
            },
            "total_latency_seconds": round(retrieval_latency + generation_latency, 3),
        })

    points_total = retriever.vector_store.count()
    retriever.vector_store.close()

    summary = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "total_queries": len(results),
        "total_qdrant_points": points_total,
        "total_bm25_chunks": len(retriever.chunks),
        "queries_with_website_chunks": sum(1 for r in results if r["retrieval"]["website_chunks_count"] > 0),
        "all_queries_grounded": all(r["generation"]["is_grounded"] for r in results),
        "results": results,
    }

    if save_reports:
        out_path = WORKSPACE_DIR / "data" / "reports" / "rvce_website_retrieval_evaluation.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        print(f"\nSaved evaluation results to {out_path}")

    return summary


if __name__ == "__main__":
    run_website_evaluation()
