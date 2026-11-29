"""Generator script for Notebook 05: Hybrid Retrieval and RAG Pipeline."""
import nbformat as nbf
from pathlib import Path

def create_notebook():
    nb = nbf.v4.new_notebook()
    nb.metadata = {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3"
        },
        "language_info": {
            "name": "python",
            "version": "3.11.9"
        }
    }

    cells = []

    # Title & Markdown
    cells.append(nbf.v4.new_markdown_cell("""# Notebook 05: Hybrid Retrieval and Context Assembly Pipeline
### RV College of Engineering (RVCE) Campus Intelligence Assistant

This notebook implements the complete retrieval and context assembly layer:
1. **Dense Vector Search**: Qdrant embedded vector store queried with FastEmbed (`BAAI/bge-small-en-v1.5`, 384 dims).
2. **Sparse Lexical Retrieval**: BM25 keyword matching with lucene-style IDF scoring over corpus tokens.
3. **Exact Entity Matcher**: Fast exact lookup for RVCE academic departments, course codes, placement years, and circular dates.
4. **Relationship & Email Thread Expansion**: Bi-directional relationship tracking to pull related conversation threads and multi-chunk circular attachments.
5. **Multi-Signal Score Fusion**: Reciprocal Rank Fusion (RRF) with configurable signal weights.
6. **Strict Context Budget Enforcement**: Dynamic context construction using `src/context/budget.py` adhering to strict LLM context token windows without silent truncation.
"""))

    # Imports
    cells.append(nbf.v4.new_code_cell("""import sys, json, time
from pathlib import Path
from collections import Counter

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

from src.common import ROOT, read_json, read_jsonl, utc_now
from src.embeddings.embedder import EmbeddingEngine
from src.embeddings.vector_store import QdrantVectorStore
from src.retrieval.hybrid import HybridRetriever, BM25Retriever, ExactEntityMatcher, reciprocal_rank_fusion
from src.context.budget import calculate_evidence_budget, assemble_context, TokenizerManager

print(f"Project ROOT: {ROOT}")
"""))

    # Load components
    cells.append(nbf.v4.new_markdown_cell("""## 1. Initialize Hybrid Retrieval Components
Load the Qdrant vector store, FastEmbed embedder, BM25 lexical index, and exact entity matcher.
"""))

    cells.append(nbf.v4.new_code_cell("""t0 = time.time()
print("Initializing HybridRetriever...")
retriever = HybridRetriever()
print(f"HybridRetriever initialized in {time.time() - t0:.2f}s:")
print(f"  - Indexed chunks in memory: {len(retriever.chunks)}")
print(f"  - Vector store points:       {retriever.vector_store.count()}")
print(f"  - Document relationships:    {len(retriever.relationships)}")
"""))

    # Test Queries
    cells.append(nbf.v4.new_markdown_cell("""## 2. Benchmark Multi-Stage Retrieval Queries
Run realistic campus queries across all source categories:
- Admission & fees circulars
- Placement offers (2027 batch)
- LMPP company technical interview patterns
- Student email notifications and attachments
"""))

    cells.append(nbf.v4.new_code_cell("""benchmark_queries = [
    {
        "query": "What are the first year admission fees and tuition details for BE programs?",
        "filters": None,
        "description": "General institutional & academic query"
    },
    {
        "query": "Which companies hired CSE students with packages above 20 LPA in 2027?",
        "filters": {"placement_year": 2027},
        "description": "Placement statistics with exact year filter"
    },
    {
        "query": "PhonePe software engineer technical interview rounds and coding problems",
        "filters": {"source_type": "website_third_party"},
        "description": "Placement preparation interview experiences"
    },
    {
        "query": "RVCE fastrack examinations and registration circular timetable",
        "filters": None,
        "description": "Examination circulars and schedules"
    },
    {
        "query": "Google Classroom assignment deadlines and announcement submissions",
        "filters": {"source_type": "email"},
        "description": "Student email message tracking"
    }
]

retrieval_benchmarks = []
for item in benchmark_queries:
    q = item["query"]
    filts = item["filters"]
    t_start = time.time()
    results = retriever.retrieve(query=q, top_k=5, filters=filts, expand_threads=True)
    latency_ms = (time.time() - t_start) * 1000
    
    print(f"\\nQuery: '{q}' ({item['description']})")
    print(f"  Latency: {latency_ms:.1f}ms | Results retrieved: {len(results)}")
    for rank, res in enumerate(results, start=1):
        c = res.get("chunk", {})
        title = c.get("title") or "Untitled"
        stype = c.get("source_type") or "unknown"
        score = res.get("score", 0.0)
        methods = "+".join(res.get("matched_methods", []))
        print(f"    [{rank}] Score: {score:.5f} | Methods: {methods:<25} | Source: {stype:<16} | Title: {title[:50]}")
    
    retrieval_benchmarks.append({
        "query": q,
        "latency_ms": round(latency_ms, 2),
        "results_count": len(results),
        "top_match_title": results[0]["chunk"].get("title") if results else None,
        "top_match_score": results[0]["score"] if results else None,
        "top_match_methods": results[0].get("matched_methods") if results else []
    })
"""))

    # Context Assembly
    cells.append(nbf.v4.new_markdown_cell("""## 3. Strict Context Assembly and Token Budget Enforcement
Assemble retrieved evidence into structured prompt contexts for target LLM models:
- Enforce strict token limits (e.g. 2,048 tokens or 4,096 tokens).
- Maintain source citations, document IDs, and exact chunk references.
- Zero silent truncation.
"""))

    cells.append(nbf.v4.new_code_cell("""test_retrieval_results = retriever.retrieve(
    query="What is the PhonePe interview pattern and CTC package?",
    top_k=8
)

budget = calculate_evidence_budget(
    model_name="generic-8k",
    system_prompt="You are an expert RVCE Campus Information Assistant. Answer using only the verified evidence below.",
    user_query="What is the PhonePe interview pattern and CTC package?"
)

assembled = assemble_context(
    candidate_chunks=[r["chunk"] for r in test_retrieval_results],
    budget=budget
)

print(f"Target Model: {budget.model_name}")
print(f"Context Window: {budget.model_context_window}")
print(f"Available Evidence Budget: {budget.available_evidence_tokens}")
print(f"Tokens Used: {assembled.total_tokens_used} / {assembled.budget_tokens}")
print(f"Chunks Included: {len(assembled.included_chunk_ids)}")
print(f"Chunks Dropped due to Budget: {len(assembled.omitted_chunk_ids)}")
print("\\n--- Assembled Context Prompt Preview ---")
print(assembled.assembled_text[:800] + "\\n... [truncated preview] ...")
"""))

    # Generate Evaluation Report
    cells.append(nbf.v4.new_markdown_cell("""## 4. Generate Retrieval and RAG Evaluation Report
Save comprehensive metrics on retrieval accuracy, multi-signal coverage, and context utilization.
"""))

    cells.append(nbf.v4.new_code_cell("""retrieval_report = {
    "generated_at": utc_now(),
    "retrieval_architecture": {
        "dense_model": "BAAI/bge-small-en-v1.5",
        "vector_store": "Qdrant (local embedded)",
        "sparse_retrieval": "BM25 (Lucene-style IDF)",
        "entity_matcher": "RVCE Department & Academic Year matcher",
        "fusion_method": "Reciprocal Rank Fusion (RRF, k=60)",
        "relationship_expansion": "Email thread & attachment co-occurrence"
    },
    "corpus_metrics": {
        "indexed_chunks": len(retriever.chunks),
        "vector_points": retriever.vector_store.count(),
        "relationships_tracked": len(retriever.relationships)
    },
    "benchmark_results": retrieval_benchmarks,
    "context_assembly_validation": {
        "model_name": budget.model_name,
        "token_budget": assembled.budget_tokens,
        "used_tokens": assembled.total_tokens_used,
        "remaining_tokens": assembled.remaining_tokens,
        "chunks_included": len(assembled.included_chunk_ids),
        "chunks_dropped": len(assembled.omitted_chunk_ids)
    }
}

report_path = ROOT / "data" / "reports" / "retrieval_report.md"
with open(report_path, "w", encoding="utf-8") as f:
    f.write("# RVCE Campus Intelligence — Retrieval & RAG Pipeline Report\\n\\n")
    f.write(f"**Generated:** {retrieval_report['generated_at']}\\n\\n")
    f.write("## 1. Architecture Overview\\n\\n")
    f.write(f"- **Dense Vector Search:** {retrieval_report['retrieval_architecture']['dense_model']} via Qdrant\\n")
    f.write(f"- **Sparse Keyword Search:** {retrieval_report['retrieval_architecture']['sparse_retrieval']}\\n")
    f.write(f"- **Exact Matcher:** {retrieval_report['retrieval_architecture']['entity_matcher']}\\n")
    f.write(f"- **Score Fusion:** {retrieval_report['retrieval_architecture']['fusion_method']}\\n")
    f.write(f"- **Thread Expansion:** {retrieval_report['retrieval_architecture']['relationship_expansion']}\\n\\n")
    f.write("## 2. Benchmark Queries\\n\\n")
    f.write("| Query | Latency (ms) | Results | Top Match | Fusion Methods |\\n")
    f.write("| :--- | :---: | :---: | :--- | :--- |\\n")
    for b in retrieval_benchmarks:
        methods = "+".join(b["top_match_methods"])
        f.write(f"| {b['query']} | {b['latency_ms']} | {b['results_count']} | {b['top_match_title']} | {methods} |\\n")
    f.write("\\n## 3. Context Assembly Validation\\n\\n")
    f.write(f"- **Target Model:** {budget.model_name}\\n")
    f.write(f"- **Evidence Token Budget:** {assembled.budget_tokens}\\n")
    f.write(f"- **Used Tokens:** {assembled.total_tokens_used}\\n")
    f.write(f"- **Remaining Tokens:** {assembled.remaining_tokens}\\n")
    f.write(f"- **Included Chunks:** {len(assembled.included_chunk_ids)}\\n")
    f.write(f"- **Budget Dropped Chunks:** {len(assembled.omitted_chunk_ids)}\\n")

print(f"Retrieval report saved to: {report_path.relative_to(ROOT)}")
"""))

    nb.cells = cells
    out_path = Path("notebooks/05_hybrid_retrieval_and_rag.ipynb")
    nbf.write(nb, out_path)
    print(f"wrote {out_path.resolve()}")

if __name__ == "__main__":
    create_notebook()
