"""Independent validation tests for Notebook 04: Embeddings and Vector Store."""
from pathlib import Path
import pytest
from src.common import ROOT, read_jsonl, read_json
from src.embeddings.cache import EmbeddingCache
from src.embeddings.vector_store import QdrantVectorStore, deterministic_uuid
from src.embeddings.embedder import EmbeddingEngine

CHUNKS = ROOT / "data" / "chunks" / "campus_chunks.jsonl"
CANON = ROOT / "data" / "canonical" / "campus_knowledge.jsonl"
CACHE_DB = ROOT / "data" / "embeddings" / "cache" / "embedding_cache.db"
VS_DIR = ROOT / "data" / "vector_store" / "qdrant"
REPORTS = ROOT / "data" / "reports"

def need_embeddings():
    if not CACHE_DB.exists() or not VS_DIR.exists():
        pytest.skip("Embeddings cache or vector store not created yet")

def test_embedding_cache_integrity():
    need_embeddings()
    cache = EmbeddingCache()
    cnt = cache.count()
    assert cnt > 0, "Embedding cache is empty"
    # Test retrieving a sample from chunks
    chunks = list(read_jsonl(CHUNKS))[:10]
    hashes = [c["content_hash"] for c in chunks]
    vecs = cache.get_many(hashes)
    assert len(vecs) > 0
    for h, v in vecs.items():
        assert len(v) == 384, f"Vector dimension {len(v)} != 384"

def test_qdrant_collection_exists_and_covers_all_documents():
    need_embeddings()
    vstore = QdrantVectorStore()
    count = vstore.count()
    assert count >= 8892, f"Expected at least 8892 points in Qdrant, found {count}"
    
    # Verify that all 6675 canonical documents are represented
    canon_docs = set(d["document_id"] for d in read_jsonl(CANON))
    res = vstore.client.scroll(
        collection_name=vstore.collection_name,
        limit=10000,
        with_payload=["document_id"]
    )
    points, _ = res
    indexed_docs = set(p.payload["document_id"] for p in points)
    assert canon_docs == indexed_docs, f"Missing documents in vector store: {len(canon_docs - indexed_docs)}"
    vstore.close()

def test_qdrant_point_traceability_and_deterministic_uuid():
    need_embeddings()
    vstore = QdrantVectorStore()
    res = vstore.client.scroll(
        collection_name=vstore.collection_name,
        limit=50,
        with_payload=True,
        with_vectors=True
    )
    points, _ = res
    assert len(points) == 50
    for pt in points:
        pld = pt.payload
        assert pld["chunk_id"] is not None
        assert pld["document_id"] is not None
        assert pld["source_type"] is not None
        assert pt.id == deterministic_uuid(pld["chunk_id"]), "Point ID does not match deterministic UUIDv5"
        assert len(pt.vector) == 384, "Vector dimension mismatch"
    vstore.close()

def test_caching_idempotence():
    need_embeddings()
    embedder = EmbeddingEngine()
    chunks = list(read_jsonl(CHUNKS))[:5]
    _, stats = embedder.embed_chunks(chunks)
    assert stats["newly_computed"] == 0, "Cache miss on previously embedded chunks"
    assert stats["cache_hits"] == len(set(c["content_hash"] for c in chunks))

def test_semantic_query_and_metadata_filtering():
    need_embeddings()
    vstore = QdrantVectorStore()
    embedder = EmbeddingEngine()
    
    q_vec = embedder.embed_texts(["RVCE placement packages in Computer Science"])[0]
    
    # 1. Unfiltered query
    res = vstore.client.query_points(
        collection_name=vstore.collection_name,
        query=q_vec,
        limit=5
    )
    assert len(res.points) == 5
    for pt in res.points:
        assert pt.score > 0
        assert pt.payload["title"] is not None

    # 2. Filtered query by source_type = placement_offers
    from qdrant_client.models import Filter, FieldCondition, MatchValue
    flt = Filter(must=[FieldCondition(key="source_type", match=MatchValue(value="placement_offers"))])
    res_flt = vstore.client.query_points(
        collection_name=vstore.collection_name,
        query=q_vec,
        query_filter=flt,
        limit=5
    )
    assert len(res_flt.points) == 5
    for pt in res_flt.points:
        assert pt.payload["source_type"] == "placement_offers"
        assert pt.payload["placement_year"] == 2027

    vstore.close()

def test_indexing_report_generated():
    rep_file = REPORTS / "indexing_report.json"
    assert rep_file.exists()
    d = read_json(rep_file)
    assert d["status"] == "PASS"
    assert d["vector_dimension"] == 384
    assert d["canonical_documents_coverage_pct"] == 100.0
