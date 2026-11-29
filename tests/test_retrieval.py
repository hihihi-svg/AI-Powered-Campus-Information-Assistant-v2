"""Tests for hybrid retrieval engine (Dense + Sparse BM25 + Exact Entity + Thread Expansion)."""
import pytest
from src.retrieval.hybrid import (
    BM25Retriever,
    ExactEntityMatcher,
    HybridRetriever,
    reciprocal_rank_fusion,
    tokenize_for_bm25,
)

SAMPLE_CHUNKS = [
    {
        "chunk_id": "chk_001",
        "document_id": "doc_001",
        "title": "RVCE CSE Placement Statistics 2027",
        "text": "Computer Science and Engineering (CSE) highest package offered was 50 LPA by Atlassian in 2027.",
        "source_type": "placement_offers",
        "department": "CSE",
        "placement_year": 2027,
    },
    {
        "chunk_id": "chk_002",
        "document_id": "doc_002",
        "title": "RVCE ECE Placements 2027",
        "text": "Electronics and Communication Engineering (ECE) students placed at Qualcomm and Texas Instruments.",
        "source_type": "placement_offers",
        "department": "ECE",
        "placement_year": 2027,
    },
    {
        "chunk_id": "chk_003",
        "document_id": "doc_003",
        "title": "RVCE Admission Fee Circular",
        "text": "Annual tuition fees for first year BE programs under government and management quota.",
        "source_type": "pdf_document",
        "department": None,
        "placement_year": None,
    },
    {
        "chunk_id": "chk_004",
        "document_id": "doc_004",
        "title": "Campus Placement Guidelines",
        "text": "Eligibility criteria for 2027 batch campus placement registration and aptitude test rounds.",
        "source_type": "website_third_party",
        "department": None,
        "placement_year": 2027,
    },
]

def test_tokenize_for_bm25():
    tokens = tokenize_for_bm25("Hello, RVCE 2027 placement--statistics!")
    assert "rvce" in tokens
    assert "2027" in tokens
    assert "placement" in tokens
    assert "statistics" in tokens

def test_bm25_retriever():
    bm25 = BM25Retriever(SAMPLE_CHUNKS)
    results = bm25.query("tuition fees admission", top_k=2)
    assert len(results) > 0
    assert results[0]["chunk_id"] == "chk_003"

def test_exact_entity_matcher():
    matcher = ExactEntityMatcher(SAMPLE_CHUNKS)
    results = matcher.match("What companies hired CSE in 2027?", top_k=2)
    assert len(results) > 0
    assert results[0]["chunk_id"] == "chk_001"

def test_reciprocal_rank_fusion():
    list1 = [{"chunk_id": "chk_001", "score": 0.9, "method": "dense", "chunk": SAMPLE_CHUNKS[0]}]
    list2 = [{"chunk_id": "chk_001", "score": 5.0, "method": "sparse", "chunk": SAMPLE_CHUNKS[0]},
             {"chunk_id": "chk_002", "score": 3.0, "method": "sparse", "chunk": SAMPLE_CHUNKS[1]}]
    fused = reciprocal_rank_fusion([list1, list2])
    assert len(fused) == 2
    assert fused[0]["chunk_id"] == "chk_001"
    assert "dense" in fused[0]["matched_methods"]
    assert "sparse" in fused[0]["matched_methods"]

def test_hybrid_retriever_pipeline():
    retriever = HybridRetriever()
    assert len(retriever.chunks) > 0
    res = retriever.retrieve("PhonePe eligibility package", top_k=5)
    assert isinstance(res, list)
