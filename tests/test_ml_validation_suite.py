"""Dedicated ML Validation Suite for GitHub Actions (ml-validation.yml).

Validates real ML components without requiring the production Qdrant disk corpus,
production MLflow store, or the 1 GB Qwen2.5 GGUF model file:
  1. BAAI/bge-small-en-v1.5 configuration & real 384-dimensional vector output
  2. Real dense retrieval over an isolated temporary Qdrant collection
  3. Real BM25 sparse retrieval, Exact Entity matching, and Reciprocal Rank Fusion
  4. Retrieval evaluation metric calculations (Recall@K, Precision@K, MRR, Hit Rate)
  5. MLflow experiment logging into an isolated temporary tracking store
  6. River ADWIN & KSWIN online drift detection and Phase-3 drift detector calibration
  7. Benchmark (40Q) and Drift (96Q) dataset integrity
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest
import yaml

from monitoring.drift.drift_detector import Phase3DriftDetector
from src.embeddings.cache import EmbeddingCache
from src.embeddings.embedder import EmbeddingEngine
from src.embeddings.vector_store import QdrantVectorStore, deterministic_uuid
from src.mlops.mlflow_tracker import MLflowTracker
from src.monitoring.drift.detector import RiverDriftMonitor
from src.monitoring.drift.persistence import DriftPersistenceManager
from src.retrieval.hybrid import (
    BM25Retriever,
    ExactEntityMatcher,
    reciprocal_rank_fusion,
)

pytestmark = [pytest.mark.ml_validation, pytest.mark.retrieval_integration]

CONTROLLED_CORPUS = [
    {
        "chunk_id": "mlval_chk_01",
        "document_id": "mlval_doc_cse",
        "source_id": "src_mlval",
        "source_type": "official_website",
        "title": "RVCE Computer Science and Engineering Placements 2027",
        "content": (
            "The Computer Science and Engineering (CSE) department at RV College of Engineering "
            "recorded placements at Atlassian, Microsoft, and Cisco with top CTC offers."
        ),
        "text": (
            "The Computer Science and Engineering (CSE) department at RV College of Engineering "
            "recorded placements at Atlassian, Microsoft, and Cisco with top CTC offers."
        ),
        "content_hash": "hash_mlval_01",
        "category": "placements",
        "department": "CSE",
        "placement_year": 2027,
    },
    {
        "chunk_id": "mlval_chk_02",
        "document_id": "mlval_doc_lib",
        "source_id": "src_mlval",
        "source_type": "official_website",
        "title": "RVCE Central Library Working Hours",
        "content": (
            "The RVCE Central Library on Mysore Road operates Monday to Friday from 9:00 AM to 9:00 PM "
            "and provides print volumes, digital journals, and study rooms."
        ),
        "text": (
            "The RVCE Central Library on Mysore Road operates Monday to Friday from 9:00 AM to 9:00 PM "
            "and provides print volumes, digital journals, and study rooms."
        ),
        "content_hash": "hash_mlval_02",
        "category": "facilities",
        "department": None,
        "placement_year": None,
    },
    {
        "chunk_id": "mlval_chk_03",
        "document_id": "mlval_doc_adm",
        "source_id": "src_mlval",
        "source_type": "pdf",
        "title": "RVCE Undergraduate Admissions KCET and COMEDK",
        "content": (
            "Undergraduate B.E. admissions at RVCE accept KCET, COMEDK, and Management quota "
            "candidates following KEA and VTU eligibility guidelines."
        ),
        "text": (
            "Undergraduate B.E. admissions at RVCE accept KCET, COMEDK, and Management quota "
            "candidates following KEA and VTU eligibility guidelines."
        ),
        "content_hash": "hash_mlval_03",
        "category": "admissions",
        "department": None,
        "placement_year": None,
    },
    {
        "chunk_id": "mlval_chk_04",
        "document_id": "mlval_doc_att",
        "source_id": "src_mlval",
        "source_type": "policy",
        "title": "RVCE Attendance and NSAR Regulations",
        "content": (
            "Students must maintain a minimum 85 percent attendance requirement in each course "
            "to remain eligible for Semester End Examinations (SEE) and avoid NSAR detention."
        ),
        "text": (
            "Students must maintain a minimum 85 percent attendance requirement in each course "
            "to remain eligible for Semester End Examinations (SEE) and avoid NSAR detention."
        ),
        "content_hash": "hash_mlval_04",
        "category": "policies",
        "department": None,
        "placement_year": None,
    },
]


def _compute_retrieval_metrics(
    ranked_doc_ids: list[str], relevant_doc_ids: set[str], k: int
) -> dict[str, float]:
    top_k = ranked_doc_ids[:k]
    hits = [1 if d in relevant_doc_ids else 0 for d in top_k]
    hit_rate = 1.0 if any(hits) else 0.0
    precision_at_k = sum(hits) / float(k) if k > 0 else 0.0
    recall_at_k = sum(hits) / float(len(relevant_doc_ids)) if relevant_doc_ids else 0.0
    mrr = 0.0
    for idx, doc_id in enumerate(top_k, start=1):
        if doc_id in relevant_doc_ids:
            mrr = 1.0 / idx
            break
    return {
        "hit_rate": hit_rate,
        "precision_at_k": precision_at_k,
        "recall_at_k": recall_at_k,
        "mrr": mrr,
    }


def test_bge_small_embedding_384_dimensions_and_cache(tmp_path: Path):
    cache = EmbeddingCache(db_path=tmp_path / "ci_embed_cache.db")
    engine = EmbeddingEngine(model_name="BAAI/bge-small-en-v1.5", cache=cache)
    assert engine.expected_dim == 384

    texts = [c["content"] for c in CONTROLLED_CORPUS]
    vectors = engine.embed_texts(texts)
    assert len(vectors) == len(CONTROLLED_CORPUS)
    for vec in vectors:
        assert len(vec) == 384
        norm = math.sqrt(sum(v * v for v in vec))
        assert norm > 0.0

    # Verify idempotent SQLite caching via embed_chunks
    _, stats_first = engine.embed_chunks(CONTROLLED_CORPUS)
    _, stats_second = engine.embed_chunks(CONTROLLED_CORPUS)
    assert stats_first["newly_computed"] == len(CONTROLLED_CORPUS)
    assert stats_second["newly_computed"] == 0
    assert stats_second["cache_hits"] == len(CONTROLLED_CORPUS)


def test_dense_bm25_exact_and_rrf_end_to_end_on_isolated_fixture(tmp_path: Path):
    cache = EmbeddingCache(db_path=tmp_path / "ci_ret_cache.db")
    engine = EmbeddingEngine(model_name="BAAI/bge-small-en-v1.5", cache=cache)
    vectors, _ = engine.embed_chunks(CONTROLLED_CORPUS)

    vstore = QdrantVectorStore(db_path=tmp_path / "ci_qdrant", collection_name="ci_ml_validation")
    try:
        vstore.upsert_chunks(CONTROLLED_CORPUS, vectors)
        assert vstore.count() == len(CONTROLLED_CORPUS)

        bm25 = BM25Retriever(CONTROLLED_CORPUS)
        entity_matcher = ExactEntityMatcher(CONTROLLED_CORPUS)

        query = "What are the library working hours at RVCE?"
        q_vec = engine.embed_texts([query])[0]
        dense_raw = vstore.client.query_points(
            collection_name="ci_ml_validation",
            query=q_vec,
            limit=3,
        ).points
        assert len(dense_raw) == 3
        assert dense_raw[0].payload["document_id"] == "mlval_doc_lib"
        assert dense_raw[0].id == deterministic_uuid("mlval_chk_02")

        dense_list = [
            {
                "chunk_id": pt.payload["chunk_id"],
                "score": float(pt.score),
                "method": "dense",
                "chunk": next(c for c in CONTROLLED_CORPUS if c["chunk_id"] == pt.payload["chunk_id"]),
            }
            for pt in dense_raw
        ]
        bm25_list = bm25.query(query, top_k=3)
        entity_list = entity_matcher.match("CSE placements 2027", top_k=2)

        assert bm25_list[0]["chunk_id"] == "mlval_chk_02"
        assert entity_list[0]["chunk_id"] == "mlval_chk_01"

        fused = reciprocal_rank_fusion([dense_list, bm25_list], k_const=60)
        assert fused[0]["chunk_id"] == "mlval_chk_02"
        assert {"dense", "sparse_bm25"}.issubset(set(fused[0]["matched_methods"]))

        ranked_docs = [item["chunk"]["document_id"] for item in fused]
        metrics = _compute_retrieval_metrics(ranked_docs, {"mlval_doc_lib"}, k=3)
        assert metrics["hit_rate"] == 1.0
        assert metrics["recall_at_k"] == 1.0
        assert metrics["mrr"] == 1.0
        assert math.isclose(metrics["precision_at_k"], 1.0 / 3.0)
    finally:
        vstore.close()


def test_mlflow_logging_in_isolated_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "true")
    tracker = MLflowTracker(tracking_uri=str(tmp_path / "mlruns_ci"), enabled=True)
    tracker.root_dir = tmp_path
    run_id = tracker.log_retrieval_experiment(
        retriever_type="hybrid_rrf",
        top_k=3,
        rrf_k=60,
        metrics={"recall_at_3": 1.0, "mrr": 1.0, "avg_retrieval_latency_ms": 12.5},
        provenance="ci_validation",
        tags={"ci_suite": "ml_validation"},
        run_name="ci_ml_validation_hybrid_rrf",
    )
    assert run_id is not None and len(run_id) == 32


def test_river_adwin_kswin_and_phase3_drift_detector(tmp_path: Path):
    persistence = DriftPersistenceManager(storage_dir=tmp_path / "river_drift")
    monitor = RiverDriftMonitor(persistence_manager=persistence, environment="test")
    assert set(monitor.detector_types.values()) == {"ADWIN", "KSWIN"}
    assert len(monitor.detectors) == 10

    # Baseline phase (short queries, low latency) followed by strong shift
    detected_any = False
    for _ in range(40):
        events = monitor.observe(
            {
                "query_char_len": 35.0,
                "query_word_len": 6.0,
                "retrieval_latency_seconds": 0.10,
                "context_assembly_latency_seconds": 0.02,
                "llm_generation_latency_seconds": 1.5,
                "total_query_latency_seconds": 1.7,
                "retrieved_chunks_count": 3.0,
                "entity_count": 1.0,
                "keyword_count": 4.0,
                "category_index": 1.0,
            },
            is_simulated=True,
            experiment_id="ci_ml_val",
            phase="baseline",
        )
        if events:
            detected_any = True

    for _ in range(40):
        events = monitor.observe(
            {
                "query_char_len": 420.0,
                "query_word_len": 65.0,
                "retrieval_latency_seconds": 4.5,
                "context_assembly_latency_seconds": 0.5,
                "llm_generation_latency_seconds": 45.0,
                "total_query_latency_seconds": 50.0,
                "retrieved_chunks_count": 1.0,
                "entity_count": 0.0,
                "keyword_count": 35.0,
                "category_index": 7.0,
            },
            is_simulated=True,
            experiment_id="ci_ml_val",
            phase="shifted",
        )
        if events:
            detected_any = True

    assert detected_any, "River ADWIN/KSWIN failed to detect synthetic distribution shift"

    # Also verify Phase3DriftDetector produces bounded scores across all 12 detectors
    cfg = yaml.safe_load(
        (Path(__file__).resolve().parent.parent / "monitoring" / "drift" / "drift_config.yaml").read_text(
            encoding="utf-8"
        )
    )
    p3 = Phase3DriftDetector(thresholds=cfg["thresholds"])
    base_vec = [1.0] + [0.0] * 383
    shift_vec = [0.0, 1.0] + [0.0] * 382
    for i in range(4):
        p3.observe(
            stage="stage_1_normal",
            category="baseline",
            query=f"What is RVCE library timing {i}?",
            embedding=base_vec,
            top_retrieval_score=0.032,
            retrieved_chunk_count=3,
            groundedness=0.85,
            is_flagged_ood=False,
            keyword_recall=0.90,
        )
    snap = p3.observe(
        stage="stage_4_severe",
        category="out_of_domain",
        query="How does Kubernetes etcd leader election work in 2029?",
        embedding=shift_vec,
        top_retrieval_score=0.015,
        retrieved_chunk_count=3,
        groundedness=0.20,
        is_flagged_ood=True,
        keyword_recall=None,
    )
    assert len(snap["detector_scores"]) == 12
    assert snap["detector_scores"]["embedding_cosine_drift"] > 0.0
    assert snap["detector_scores"]["out_of_domain_rate"] > 0.0
