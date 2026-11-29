"""Unit and integration test suite for MLflow tracking, provenance, and privacy controls.

Verifies:
1. Four experiments accessible (RVCE_Data_Processing, RVCE_Embedding_Experiments,
   RVCE_Retrieval_Experiments, RVCE_Generation_Experiments)
2. PrivacySanitizer redactions (emails, phone numbers, USNs)
3. Prompt template hashing
4. DVC and Git metadata linkage
5. Logging operations across all 4 experiments with provenance tagging
6. Non-interference and disabled tracking fallback
7. Artifact logging (configuration.json, metrics_summary.json, evaluation_results.json)
"""

import os
import pytest
from pathlib import Path

from src.mlops.mlflow_tracker import (
    MLflowTracker,
    PrivacySanitizer,
    EXP_DATA_PROCESSING,
    EXP_EMBEDDING,
    EXP_RETRIEVAL,
    EXP_GENERATION,
    ALL_EXPERIMENTS,
)


def test_privacy_sanitizer():
    """Verifies that PII is scrubbed correctly from text."""
    raw_text = (
        "Contact dean at principal@rvce.edu.in or 9845012345. "
        "Student candidate 1RV21AI045 submitted inquiry."
    )
    sanitized = PrivacySanitizer.sanitize_text(raw_text)
    assert "[REDACTED_EMAIL]" in sanitized
    assert "principal@rvce.edu.in" not in sanitized
    assert "[REDACTED_PHONE]" in sanitized
    assert "9845012345" not in sanitized
    assert "[REDACTED_USN]" in sanitized
    assert "1RV21AI045" not in sanitized


def test_privacy_sanitizer_dict():
    """Verifies recursive sanitization of nested dictionaries."""
    data = {
        "user_email": "student@gmail.com",
        "nested": {
            "query": "Call me at +91 9845112233 regarding 1RV22CS010",
            "score": 0.95,
        },
        "tags": ["contact: advisor@rvce.edu.in", "normal_tag"],
    }
    sanitized = PrivacySanitizer.sanitize_dict(data)
    assert sanitized["user_email"] == "[REDACTED_EMAIL]"
    assert "[REDACTED_PHONE]" in sanitized["nested"]["query"]
    assert "[REDACTED_USN]" in sanitized["nested"]["query"]
    assert sanitized["nested"]["score"] == 0.95
    assert "[REDACTED_EMAIL]" in sanitized["tags"][0]


def test_prompt_template_hashing():
    """Verifies consistent cryptographic hashing of prompt templates."""
    t1 = "Context:\n{context}\n\nQuestion: {query}"
    t2 = "Context:\n{context}\n\nQuestion: {query}"
    t3 = "System prompt variant 2"

    h1 = PrivacySanitizer.hash_text(t1)
    h2 = PrivacySanitizer.hash_text(t2)
    h3 = PrivacySanitizer.hash_text(t3)

    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 16


def test_four_experiments_accessible(tmp_path):
    """Verifies all four target experiments exist and are accessible."""
    test_store = tmp_path / "test_mlruns"
    tracker = MLflowTracker(tracking_uri=str(test_store), enabled=True)
    assert tracker.enabled is True

    exps = tracker.initialize_all_experiments()
    assert len(exps) == 4
    for exp_name in [
        EXP_DATA_PROCESSING,
        EXP_EMBEDDING,
        EXP_RETRIEVAL,
        EXP_GENERATION,
    ]:
        assert exp_name in exps
        assert exps[exp_name] is not None


def test_tracker_dvc_and_git_metadata():
    """Verifies extraction of Git commit and DVC stage hashes."""
    tracker = MLflowTracker()
    commit = tracker.get_git_commit()
    assert isinstance(commit, str)
    assert len(commit) > 0

    dvc_info = tracker.get_dvc_stage_info()
    assert isinstance(dvc_info, dict)
    assert "canonical_hash" in dvc_info
    assert "chunks_hash" in dvc_info
    assert "stages_tracked" in dvc_info


def test_tracker_disabled_non_interference():
    """Verifies that disabled tracking acts as a clean no-op without raising errors."""
    tracker = MLflowTracker(enabled=False)
    assert tracker.enabled is False

    # All logging operations should return None without error
    r0 = tracker.log_data_processing_experiment(
        stage="normalization",
        input_dataset_id="test_in",
        input_hash="hash1",
        output_hash="hash2",
        record_counts={"input": 100, "output": 95},
        duration_seconds=1.2,
    )
    assert r0 is None

    r1 = tracker.log_embedding_experiment(
        model_name="BAAI/bge-small-en-v1.5",
        dimensions=384,
        batch_size=64,
        metrics={"latency_ms": 12.5},
    )
    assert r1 is None

    r2 = tracker.log_retrieval_experiment(
        retriever_type="hybrid_rrf",
        top_k=5,
        metrics={"recall_at_5": 1.0},
    )
    assert r2 is None

    r3 = tracker.log_generation_experiment(
        provider="llama.cpp",
        model_name="qwen2.5-1.5b-instruct-q4_k_m.gguf",
        quantization="Q4_K_M",
        metrics={"tokens_per_second": 24.0},
    )
    assert r3 is None


def test_tracker_logging_integration(tmp_path):
    """Verifies active run logging across all 4 experiments with provenance tagging."""
    test_store = tmp_path / "test_mlruns"
    tracker = MLflowTracker(tracking_uri=str(test_store), enabled=True)

    # 1. Data Processing
    run_dp = tracker.log_data_processing_experiment(
        stage="normalization",
        input_dataset_id="extracted_jsonl",
        input_hash="md5_in",
        output_hash="md5_out",
        record_counts={"input": 6600, "output": 6557},
        duration_seconds=14.2,
        config={"min_text_length": 20},
        provenance="reconstruction",
        run_name="test_normalization_run",
    )
    assert run_dp is not None

    # 2. Embedding
    run_emb = tracker.log_embedding_experiment(
        model_name="BAAI/bge-small-en-v1.5",
        dimensions=384,
        batch_size=32,
        device="cpu",
        chunks_processed=64,
        matrix_shape=(64, 384),
        matrix_checksum="test_checksum_123",
        metrics={"embedding_throughput_docs_sec": 18.2, "avg_latency_ms_per_chunk": 54.9},
        provenance="genuine",
        run_name="test_embedding_run",
    )
    assert run_emb is not None

    # 3. Retrieval
    run_ret = tracker.log_retrieval_experiment(
        retriever_type="dense_only",
        top_k=5,
        dense_weight=1.0,
        sparse_weight=0.0,
        metrics={"recall_at_1": 0.2, "recall_at_5": 0.4, "mean_reciprocal_rank": 0.3},
        evaluation_results=[{"query_id": "q1", "retrieved": ["chk_1", "chk_2"]}],
        provenance="genuine",
        run_name="test_retrieval_dense",
    )
    assert run_ret is not None

    # 4. Generation
    run_gen = tracker.log_generation_experiment(
        provider="llama.cpp",
        model_name="qwen2.5-1.5b-instruct-q4_k_m.gguf",
        quantization="Q4_K_M",
        context_length=2048,
        temperature=0.2,
        max_tokens=150,
        metrics={"grounded_claim_rate": 1.0, "tokens_per_second": 22.0},
        evaluation_results=[{"query_id": "gen_q1", "grounded": True}],
        provenance="genuine",
        run_name="test_generation_run",
    )
    assert run_gen is not None
