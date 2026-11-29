"""Independent validation tests for Notebook 03: Intelligent Chunking and Context Construction."""
from pathlib import Path
import pytest
from src.common import ROOT, read_jsonl, read_json, sha256_text
from src.context.budget import (
    TokenizerManager, calculate_evidence_budget, assemble_context,
    MODEL_PROFILES
)

CANON = ROOT / "data" / "canonical" / "campus_knowledge.jsonl"
CHUNKS = ROOT / "data" / "chunks" / "campus_chunks.jsonl"
CONTEXT = ROOT / "data" / "context"
REPORTS = ROOT / "data" / "reports"

def need_chunks():
    if not CHUNKS.exists():
        pytest.skip("campus_chunks.jsonl does not exist yet")

def test_chunks_file_exists_and_non_empty():
    need_chunks()
    assert CHUNKS.exists()
    assert CHUNKS.stat().st_size > 0

def test_every_canonical_document_has_chunks():
    need_chunks()
    canon_docs = {d["document_id"]: d for d in read_jsonl(CANON)}
    chunk_docs = set()
    for c in read_jsonl(CHUNKS):
        chunk_docs.add(c["document_id"])
    assert chunk_docs == set(canon_docs.keys()), "Not all canonical documents were represented in chunks"

def test_chunk_metadata_integrity():
    need_chunks()
    required = [
        "chunk_id", "document_id", "source_id", "source_type", "source_url",
        "title", "category", "academic_year", "placement_year", "department",
        "page_number", "email_thread_id", "parent_document_id", "related_document_ids",
        "chunk_index", "total_chunks", "content", "content_hash", "token_count",
        "is_token_count_estimate", "metadata"
    ]
    for chk in read_jsonl(CHUNKS):
        for f in required:
            assert f in chk, f"Chunk {chk.get('chunk_id')} missing field {f}"
        assert chk["token_count"] > 0
        assert chk["chunk_index"] >= 1
        assert chk["chunk_index"] <= chk["total_chunks"]
        assert chk["content_hash"] == sha256_text(chk["content"])

def test_placement_offers_are_atomic():
    need_chunks()
    placement_chunks = [c for c in read_jsonl(CHUNKS) if c["source_type"] == "placement_offers"]
    assert len(placement_chunks) == 467
    for c in placement_chunks:
        assert c["total_chunks"] == 1, f"Placement offer {c['chunk_id']} was split"
        assert c["metadata"]["is_atomic"] is True
        assert "Placement Offer Record" in c["content"]

def test_pdf_page_references_preserved():
    need_chunks()
    pdf_chunks = [c for c in read_jsonl(CHUNKS) if c["source_type"] == "pdf"]
    assert len(pdf_chunks) >= 61
    for c in pdf_chunks:
        assert c["page_number"] is not None
        assert c["page_number"] >= 1

def test_email_threads_and_context_headers_preserved():
    need_chunks()
    email_chunks = [c for c in read_jsonl(CHUNKS) if c["source_type"] == "email"]
    assert len(email_chunks) >= 3696
    for c in email_chunks:
        assert c["email_thread_id"] is not None
        assert "Subject:" in c["content"]
        assert "From:" in c["content"]

def test_document_relationships_graph():
    rel_path = CONTEXT / "document_relationships.json"
    assert rel_path.exists()
    rel = read_json(rel_path)
    assert len(rel["email_threads"]) > 0
    assert len(rel["company_offers"]) > 0
    assert len(rel["pdf_document_pages"]) > 0
    assert len(rel["document_chunks"]) == 6675

def test_context_budget_calculation():
    tok = TokenizerManager()
    budget = calculate_evidence_budget(
        model_name="generic-8k",
        system_prompt="System instructions",
        user_query="How much is the fee?",
        reserved_generation_tokens=1000,
        safety_margin=200,
        tokenizer=tok
    )
    # Check formula: 8192 - (sys + query + 1000 + 200)
    expected = 8192 - (budget.system_prompt_tokens + budget.conversation_tokens + budget.user_query_tokens + 1000 + 200)
    assert budget.available_evidence_tokens == expected

def test_strict_context_assembly_no_silent_truncation():
    need_chunks()
    chunks = list(read_jsonl(CHUNKS))[:20]
    tok = TokenizerManager()
    # Artificial small budget of 600 tokens
    budget = calculate_evidence_budget(
        model_name="generic-8k",
        reserved_generation_tokens=7000, # Leaves < 1000 tokens for evidence
        safety_margin=200,
        tokenizer=tok
    )
    res = assemble_context(chunks, budget, tokenizer=tok)
    assert res.total_tokens_used <= budget.available_evidence_tokens
    assert len(res.included_chunk_ids) + len(res.omitted_chunk_ids) == len(chunks)
    assert len(res.omitted_chunk_ids) > 0, "Omitted chunks should be recorded when budget exhausted"
    # Ensure no partial chunk text is inside assembled_text
    for inc_id in res.included_chunk_ids:
        assert inc_id in res.assembled_text
    for om_id in res.omitted_chunk_ids:
        assert om_id not in res.assembled_text
