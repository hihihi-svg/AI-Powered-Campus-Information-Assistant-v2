"""Executes a genuine, bounded embedding benchmark using FastEmbed BAAI/bge-small-en-v1.5.

Measures:
- Real embedding generation time (seconds)
- Real throughput (chunks/sec) and latency (ms/doc)
- Embedding matrix shape (N, 384) and SHA-256 checksum
- Exact SQLite embedding cache hits and misses for the sample
- Logs genuine runs to RVCE_Embedding_Experiments with provenance=genuine
"""

from __future__ import annotations

import sys
import time
import json
import sqlite3
import hashlib
import numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.mlops.mlflow_tracker import get_tracker, EXP_EMBEDDING
from src.common import read_jsonl, settings
from fastembed import TextEmbedding

SAMPLE_SIZE = 64
MODEL_NAME = "BAAI/bge-small-en-v1.5"


def inspect_sqlite_cache(texts: list[str]) -> tuple[int, int, int]:
    """Inspects SQLite cache for hashes of given texts, returning (total_in_db, hits, misses)."""
    cache_path = ROOT / "data" / "embeddings" / "cache" / "embedding_cache.db"
    if not cache_path.exists():
        return 0, 0, len(texts)
    
    hits = 0
    misses = 0
    total_in_db = 0
    try:
        with sqlite3.connect(str(cache_path)) as conn:
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM chunk_embeddings")
            total_in_db = cur.fetchone()[0]

            for t in texts:
                chash = hashlib.sha256(t.encode("utf-8")).hexdigest()
                cur.execute("SELECT 1 FROM chunk_embeddings WHERE content_hash = ?", (chash,))
                if cur.fetchone():
                    hits += 1
                else:
                    misses += 1
    except Exception as e:
        print(f"Warning reading SQLite cache: {e}", flush=True)
        misses = len(texts)

    return total_in_db, hits, misses


def run_embedding_benchmark(batch_size: int, texts: list[str], tracker, run_name: str):
    """Executes FastEmbed benchmark on sample texts and logs genuine metrics."""
    print(f"\n--- Running Embedding Benchmark (batch_size={batch_size}, N={len(texts)}) ---", flush=True)
    
    total_db, cache_hits, cache_misses = inspect_sqlite_cache(texts)
    
    embedder = TextEmbedding(model_name=MODEL_NAME)
    
    # Measure genuine generation time
    t0 = time.time()
    embeddings_gen = list(embedder.embed(texts, batch_size=batch_size))
    elapsed = time.time() - t0

    matrix = np.array(embeddings_gen, dtype=np.float32)
    matrix_shape = matrix.shape  # (64, 384)
    matrix_checksum = hashlib.sha256(matrix.tobytes()).hexdigest()[:16]

    dim = matrix_shape[1]
    throughput = len(texts) / elapsed if elapsed > 0 else 0.0
    latency_ms = (elapsed / len(texts)) * 1000 if texts else 0.0

    metrics = {
        "embedding_generation_time_sec": round(elapsed, 4),
        "embedding_throughput_docs_sec": round(throughput, 2),
        "avg_latency_ms_per_chunk": round(latency_ms, 2),
        "embedding_dimension": dim,
        "sample_chunks_count": len(texts),
        "sqlite_cache_total_vectors": total_db,
        "sample_cache_hits": cache_hits,
        "sample_cache_misses": cache_misses,
        "cache_hit_rate": round(cache_hits / len(texts), 4) if texts else 0.0,
        "failed_embeddings_count": 0,
    }

    config = {
        "model_name": MODEL_NAME,
        "dimensions": dim,
        "batch_size": batch_size,
        "device": "cpu",
        "sample_size": len(texts),
        "matrix_shape": list(matrix_shape),
        "matrix_checksum": matrix_checksum,
    }

    artifacts = {
        "configuration": config,
        "metrics_summary": metrics,
    }

    run_id = tracker.log_embedding_experiment(
        model_name=MODEL_NAME,
        dimensions=dim,
        batch_size=batch_size,
        device="cpu",
        cache_enabled=True,
        chunks_processed=len(texts),
        matrix_shape=matrix_shape,
        matrix_checksum=matrix_checksum,
        metrics=metrics,
        extra_params={
            "sample_scope": f"bounded_sample_{len(texts)}_chunks",
            "eval_corpus": "campus_chunks.jsonl",
        },
        artifacts=artifacts,
        provenance="genuine",
        run_name=run_name,
        tags={
            "benchmark_type": "bounded_sample_inference",
            "device": "cpu",
        },
    )
    print(f"Logged Genuine Embedding Run ID: {run_id} | Throughput: {throughput:.1f} docs/s | Shape: {matrix_shape}", flush=True)
    return run_id


def main():
    tracker = get_tracker()
    chunks_path = ROOT / "data" / "chunks" / "campus_chunks.jsonl"
    if not chunks_path.exists():
        raise FileNotFoundError(f"Missing {chunks_path}")

    print(f"Reading sample of {SAMPLE_SIZE} chunks from {chunks_path}...", flush=True)
    sample_texts = []
    for item in read_jsonl(chunks_path):
        txt = (item.get("content") or item.get("text") or "").strip()
        if len(txt) > 50:
            sample_texts.append(txt)
            if len(sample_texts) >= SAMPLE_SIZE:
                break

    print(f"Loaded {len(sample_texts)} real chunk texts. Executing genuine benchmarks...", flush=True)

    # Run 1: Batch size 32
    run_embedding_benchmark(
        batch_size=32,
        texts=sample_texts,
        tracker=tracker,
        run_name=f"embedding_bge_small_sample{SAMPLE_SIZE}_b32",
    )

    # Run 2: Batch size 64
    run_embedding_benchmark(
        batch_size=64,
        texts=sample_texts,
        tracker=tracker,
        run_name=f"embedding_bge_small_sample{SAMPLE_SIZE}_b64",
    )

    print("\nGenuine embedding experiments completed successfully!", flush=True)


if __name__ == "__main__":
    main()
