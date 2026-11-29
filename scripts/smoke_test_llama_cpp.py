"""Run dual live queries (factual with citation + missing info refusal) through local GGUF."""

import json
import logging
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import llama_cpp
import psutil
from src.generation.generator import LLMAnswerGenerator
from src.retrieval.hybrid import HybridRetriever

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("dual_live_smoke_test")


def main():
    model_path = Path("models/qwen2.5-1.5b-instruct-q4_k_m.gguf").resolve()
    model_size_bytes = model_path.stat().st_size
    model_size_mb = round(model_size_bytes / (1024 * 1024), 2)

    threads = min(6, os.cpu_count() or 4)
    context_length = 2048

    generator = LLMAnswerGenerator(
        provider="llama_cpp",
        model_path=model_path,
        context_length=context_length,
        temperature=0.2,
        max_tokens=256,
        threads=threads,
    )

    # Query 1: Direct factual query with exact citation evidence
    q1 = "When do RVCE even semester end examinations commence according to autonomous circulars?"
    chunk1 = [{
        "chunk_id": "chk_doc_circ_2026_01",
        "document_id": "doc_circ_2026",
        "source_type": "official_circular",
        "content": (
            "RV College of Engineering Autonomous Examinations 2026:\n"
            "The Even Semester End Examinations (SEE) for B.E. programs commence on December 15, 2026. "
            "Students must maintain minimum 75% attendance in all theory and laboratory courses [doc_circ_2026]."
        )
    }]
    logger.info("Running Query 1 (factual with citation)...")
    res1 = generator.generate_answer(q1, chunk1)

    # Query 2: Missing information refusal query
    q2 = "What salary packages and roles are offered by Microsoft during RVCE campus placements?"
    # Load previously retrieved chunks or retrieval
    retriever = HybridRetriever()
    items = retriever.retrieve(q2, top_k=2)
    chunks2 = [it["chunk"] for it in items]
    logger.info("Running Query 2 (missing info refusal check)...")
    res2 = generator.generate_answer(q2, chunks2)

    process = psutil.Process(os.getpid())
    current_ram_mb = round(process.memory_info().rss / (1024 * 1024), 2)

    data = {
        "execution_mode": "LIVE_INFERENCE",
        "model_name": "Qwen2.5-1.5B-Instruct-GGUF",
        "quantization": "Q4_K_M",
        "model_path": str(model_path),
        "model_file_size_bytes": model_size_bytes,
        "model_file_size_mb": model_size_mb,
        "runtime": f"llama-cpp-python {llama_cpp.__version__}",
        "cpu_thread_count": threads,
        "context_length": context_length,
        "ram_usage_mb": current_ram_mb,
        "queries_tested": [
            {
                "query_type": "factual_with_citation",
                "query": q1,
                "response": res1["answer"],
                "citations": res1["citations"],
                "citation_validation": res1["citation_validation"],
                "is_grounded": res1["is_grounded"],
                "has_insufficient_evidence": res1["has_insufficient_evidence"],
                "metrics": res1.get("generation_metadata", {})
            },
            {
                "query_type": "missing_info_refusal",
                "query": q2,
                "response": res2["answer"],
                "citations": res2["citations"],
                "citation_validation": res2["citation_validation"],
                "is_grounded": res2["is_grounded"],
                "has_insufficient_evidence": res2["has_insufficient_evidence"],
                "metrics": res2.get("generation_metadata", {})
            }
        ]
    }

    out_file = Path("data/reports/llama_cpp_smoke_test.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    logger.info("Saved multi-query live inference results to %s", out_file)


if __name__ == "__main__":
    main()
