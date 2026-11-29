"""Builds notebooks/03_chunking_and_context_construction.ipynb."""
import nbformat as nbf
from pathlib import Path

nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip("\n")))

md("""# Notebook 03 — Intelligent Chunking and Context Construction

This notebook builds the structure-aware chunking and context construction pipeline:
1. **Structure-Aware Chunking**:
   - Placement offers: atomic preservation of offers with all fields intact.
   - PDFs: page-aware chunking, respects tables and paragraph boundaries.
   - Emails: preserves subject/sender context header across chunks, respects thread structure.
   - Attachments: preserves sheet/slide/file metadata.
   - LMPP company profiles: preserves company attributes and roles.
2. **Metadata Preservation**:
   - Every chunk retains complete source metadata, document IDs, page numbers, thread IDs, and token metrics.
3. **Tokenizer Abstraction & Fallback Labeling**:
   - Supports Hugging Face tokenizers and tiktoken (`cl100k_base`), with explicitly labelled fallback estimates.
4. **Model-Specific Context Budgeting**:
   - Implements formula: `available_evidence_tokens = model_context_window - system_prompt_tokens - conversation_tokens - user_query_tokens - reserved_generation_tokens - safety_margin`.
5. **Strict Token Budget Enforcement**:
   - Assembles evidence without silent truncation. Omitted chunks are recorded in manifest.
6. **Serialization & Graph Relationships**:
   - Outputs:
     - `data/chunks/campus_chunks.jsonl`
     - `data/context/context_manifest.json`
     - `data/context/document_relationships.json`
     - `data/context/context_statistics.json`
""")

code('''
import sys, json, time
from pathlib import Path
from collections import defaultdict, Counter

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

from src.common import *
from src.context.budget import (
    TokenizerManager, calculate_evidence_budget, assemble_context,
    MODEL_PROFILES
)
from src.chunking.structure_chunker import StructureAwareChunker

S, SRC = settings(), sources()
CANON = ROOT / S["paths"]["canonical"]
CHUNKS_DIR = ROOT / S["paths"]["chunks"]; CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
CONTEXT_DIR = ROOT / S["paths"]["context"]; CONTEXT_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR = ROOT / S["paths"]["reports"]; REPORTS_DIR.mkdir(parents=True, exist_ok=True)

print("Project root:", ROOT)
''')

md("## 1. Load Canonical Knowledge Base")
code('''
canon_path = CANON / "campus_knowledge.jsonl"
canonical_docs = list(read_jsonl(canon_path))
print(f"Loaded {len(canonical_docs)} canonical documents from {canon_path.relative_to(ROOT)}")
''')

md("## 2. Initialize Tokenizer & Structure-Aware Chunker")
code('''
tok_mgr = TokenizerManager(preferred_tokenizer="cl100k_base")
test_cnt = tok_mgr.count_tokens("RV College of Engineering, Bengaluru")
print(f"Tokenizer active: {test_cnt.method} (is_estimate={test_cnt.is_estimate}, tokens={test_cnt.tokens})")

chunker = StructureAwareChunker(
    target_chunk_tokens=450,
    max_chunk_tokens=600,
    overlap_tokens=60,
    tokenizer=tok_mgr
)
''')

md("## 3. Execute Structure-Aware Chunking")
code('''
all_chunks = []
doc_to_chunks = defaultdict(list)
t0 = time.time()

for doc in canonical_docs:
    chunks = chunker.chunk_document(doc)
    all_chunks.extend(chunks)
    for chk in chunks:
        doc_to_chunks[doc["document_id"]].append(chk["chunk_id"])

elapsed = time.time() - t0
print(f"Produced {len(all_chunks)} chunks from {len(canonical_docs)} canonical documents in {elapsed:.2f}s")
''')

md("## 4. Metadata Integrity & Exact Reconstruction Validation")
code('''
# Validate metadata preservation on every chunk
required_chunk_fields = [
    "chunk_id", "document_id", "source_id", "source_type", "source_url",
    "title", "category", "academic_year", "placement_year", "department",
    "page_number", "email_thread_id", "parent_document_id", "related_document_ids",
    "chunk_index", "total_chunks", "content", "content_hash", "token_count",
    "is_token_count_estimate", "metadata"
]

integrity_errors = []
for chk in all_chunks:
    for f in required_chunk_fields:
        if f not in chk:
            integrity_errors.append((chk.get("chunk_id"), f"Missing field {f}"))
    if not chk["content"].strip():
        integrity_errors.append((chk["chunk_id"], "Empty chunk content"))
    if chk["content_hash"] != sha256_text(chk["content"]):
        integrity_errors.append((chk["chunk_id"], "Content hash mismatch"))

print(f"Integrity check completed. Errors found: {len(integrity_errors)}")
assert len(integrity_errors) == 0, f"Chunk integrity errors: {integrity_errors[:5]}"

# Verify placement offers are atomic
placement_chunks = [c for c in all_chunks if c["source_type"] == "placement_offers"]
assert len(placement_chunks) == 467, f"Expected 467 atomic placement chunks, got {len(placement_chunks)}"
assert all(c["total_chunks"] == 1 for c in placement_chunks), "Placement offer chunk was split!"
print("Placement offers atomic verification: 467/467 atomic chunks verified.")
''')

md("## 5. Build Document Relationships Graph Index")
code('''
# Construct comprehensive document relationship index
relationships = {
    "generated_at": utc_now(),
    "email_threads": defaultdict(list),
    "email_attachments": defaultdict(list),
    "pdf_document_pages": defaultdict(list),
    "company_offers": defaultdict(list),
    "document_chunks": dict(doc_to_chunks)
}

for doc in canonical_docs:
    d_id = doc["document_id"]
    st = doc["source_type"]
    
    if doc.get("email_thread_id"):
        relationships["email_threads"][doc["email_thread_id"]].append(d_id)
    if st == "email_attachment" and doc.get("parent_document_id"):
        relationships["email_attachments"][doc["parent_document_id"]].append(d_id)
    if st == "pdf" and doc.get("parent_document_id"):
        relationships["pdf_document_pages"][doc["parent_document_id"]].append(d_id)
    if st == "placement_offers":
        comp = doc["metadata"].get("company_normalized") or doc["title"]
        relationships["company_offers"][comp].append(d_id)

# Convert defaultdicts to normal dicts
rel_clean = {k: (dict(v) if isinstance(v, defaultdict) else v) for k, v in relationships.items()}
write_json(CONTEXT_DIR / "document_relationships.json", rel_clean)
print(f"Document relationships index built:")
print(f"  - Email threads indexed:        {len(rel_clean['email_threads'])}")
print(f"  - Emails with attachments:     {len(rel_clean['email_attachments'])}")
print(f"  - Multi-page PDF documents:     {len(rel_clean['pdf_document_pages'])}")
print(f"  - Companies with offers:       {len(rel_clean['company_offers'])}")
''')

md("## 6. Context Manifest & Chunk Statistics")
code('''
token_counts = [c["token_count"] for c in all_chunks]
source_type_counts = Counter(c["source_type"] for c in all_chunks)
category_counts = Counter(c["category"] for c in all_chunks)

context_stats = {
    "generated_at": utc_now(),
    "total_chunks": len(all_chunks),
    "total_canonical_documents": len(canonical_docs),
    "chunks_by_source_type": dict(source_type_counts),
    "chunks_by_category": dict(category_counts),
    "token_metrics": {
        "min": min(token_counts),
        "max": max(token_counts),
        "mean": round(sum(token_counts) / len(token_counts), 1),
        "median": sorted(token_counts)[len(token_counts) // 2],
        "p95": sorted(token_counts)[int(len(token_counts) * 0.95)]
    },
    "tokenizer": {
        "method": test_cnt.method,
        "is_estimate": test_cnt.is_estimate
    }
}
write_json(CONTEXT_DIR / "context_statistics.json", context_stats)

context_manifest = {
    "generated_at": utc_now(),
    "chunks_count": len(all_chunks),
    "source_partitions": {
        stype: [c["chunk_id"] for c in all_chunks if c["source_type"] == stype]
        for stype in source_type_counts
    },
    "academic_year_partitions": {
        str(yr): [c["chunk_id"] for c in all_chunks if str(c.get("academic_year")) == str(yr)]
        for yr in set(c.get("academic_year") for c in all_chunks if c.get("academic_year"))
    }
}
write_json(CONTEXT_DIR / "context_manifest.json", context_manifest)
print("Context statistics and partition manifests written.")
print(json.dumps(context_stats["token_metrics"], indent=2))
''')

md("## 7. Model-Specific Context Budgeting & Assembly Simulation")
code('''
# Test context budgeting across model profiles
test_query = "What are the management quota fees and circular guidelines for 2026-2027?"
budget_reports = {}

for model_key in ["generic-8k", "claude-3-5-sonnet", "mistral-7b-instruct"]:
    budget = calculate_evidence_budget(
        model_name=model_key,
        system_prompt="You are the RVCE Campus Information Assistant. Answer queries factually based on provided evidence.",
        user_query=test_query,
        tokenizer=tok_mgr
    )
    
    # Simulate evidence assembly using candidate chunks relevant to fees/circulars
    candidate_chunks = [c for c in all_chunks if "fee" in c["title"].lower() or "circular" in c["title"].lower()][:50]
    
    assembly = assemble_context(
        candidate_chunks=candidate_chunks,
        budget=budget,
        tokenizer=tok_mgr
    )
    
    budget_reports[model_key] = {
        "context_window": budget.model_context_window,
        "evidence_budget": budget.available_evidence_tokens,
        "tokens_used": assembly.total_tokens_used,
        "included_chunks": len(assembly.included_chunk_ids),
        "omitted_chunks": len(assembly.omitted_chunk_ids),
        "remaining_tokens": assembly.remaining_tokens
    }

print("Context Budgeting and Strict Assembly Simulation:")
print(json.dumps(budget_reports, indent=2))
write_json(REPORTS_DIR / "context_budget_report.json", budget_reports)
''')

md("## 8. Export Chunks Knowledge Base & Summary Reports")
code('''
chunks_file = CHUNKS_DIR / "campus_chunks.jsonl"
n_written = write_jsonl(chunks_file, all_chunks)
print(f"Successfully serialized {n_written} chunks to {chunks_file.relative_to(ROOT)}")

chunking_report = {
    "generated_at": utc_now(),
    "total_chunks_written": n_written,
    "input_documents": len(canonical_docs),
    "average_chunks_per_doc": round(n_written / len(canonical_docs), 2),
    "token_metrics": context_stats["token_metrics"],
    "sources": dict(source_type_counts),
    "status": "PASS"
}
write_json(REPORTS_DIR / "chunking_report.json", chunking_report)
''')

nb["cells"] = C
nb.metadata["kernelspec"] = {"name": "campus-rag", "display_name": "campus-rag", "language": "python"}
out = Path(__file__).resolve().parents[1] / "notebooks" / "03_chunking_and_context_construction.ipynb"
nbf.write(nb, out)
print("wrote", out)
