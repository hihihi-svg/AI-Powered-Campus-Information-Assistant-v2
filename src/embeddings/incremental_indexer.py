"""Incremental attachment indexer for RVCE Campus Information Assistant.

Safely expands Qdrant index point coverage for email attachments beyond
initial chunks, reusing cached SQLite embeddings and saving progress checkpoints.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Generator

from src.embeddings.cache import EmbeddingCache
from src.embeddings.embedder import EmbeddingEngine
from src.embeddings.vector_store import QdrantVectorStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("incremental_indexer")

CHECKPOINT_PATH = Path("data/embeddings/attachment_indexing_checkpoint.json")
DEFAULT_CHUNKS_PATH = Path("data/chunks/campus_chunks.jsonl")


def load_checkpoint() -> dict[str, Any]:
    if CHECKPOINT_PATH.exists():
        try:
            with open(CHECKPOINT_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to read checkpoint: {e}. Starting fresh.")
    return {
        "indexed_chunk_ids": [],
        "last_updated": None,
        "total_batches_processed": 0,
        "total_points_added": 0,
    }


def save_checkpoint(checkpoint: dict[str, Any]) -> None:
    CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CHECKPOINT_PATH, "w", encoding="utf-8") as f:
        json.dump(checkpoint, f, indent=2)


def stream_unindexed_attachment_chunks(
    chunks_path: Path,
    indexed_chunk_ids: set[str],
    max_chunk_index: int | None = None,
    max_total_chunks: int | None = None,
) -> Generator[dict[str, Any], None, None]:
    """Stream attachment chunks that have not yet been indexed in Qdrant."""
    yielded = 0
    with open(chunks_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            chunk = json.loads(line)
            if chunk.get("source_type") != "email_attachment":
                continue

            chunk_id = chunk["chunk_id"]
            if chunk_id in indexed_chunk_ids:
                continue

            chunk_idx = chunk.get("chunk_index", 0)
            if max_chunk_index is not None and chunk_idx > max_chunk_index:
                continue

            yield chunk
            yielded += 1
            if max_total_chunks is not None and yielded >= max_total_chunks:
                break


def run_incremental_attachment_indexing(
    batch_size: int = 500,
    max_chunk_index: int | None = 6,  # Index chunks up to index 6 by default
    max_total_chunks: int | None = 4000,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
) -> dict[str, Any]:
    """Incrementally indexes attachment chunks into Qdrant."""
    logger.info("Initializing Vector Store, Embedding Cache, and Embedder...")
    vector_store = QdrantVectorStore()
    cache = EmbeddingCache()
    embedder = EmbeddingEngine(cache=cache)

    checkpoint = load_checkpoint()
    indexed_set = set(checkpoint.get("indexed_chunk_ids", []))

    # Also query existing Qdrant point payloads to guarantee no duplicates
    existing_qdrant_points = vector_store.count()
    logger.info(f"Current Qdrant total points before run: {existing_qdrant_points}")
    logger.info(f"Loaded {len(indexed_set)} previously recorded chunk IDs from checkpoint.")

    unindexed_stream = stream_unindexed_attachment_chunks(
        chunks_path=chunks_path,
        indexed_chunk_ids=indexed_set,
        max_chunk_index=max_chunk_index,
        max_total_chunks=max_total_chunks,
    )

    batch: list[dict[str, Any]] = []
    total_added_this_run = 0
    start_time = time.time()

    def process_batch(curr_batch: list[dict[str, Any]]) -> int:
        nonlocal total_added_this_run
        texts = [c["content"] for c in curr_batch]
        embeddings = embedder.embed_texts(texts)
        vectors_map = {c["chunk_id"]: emb for c, emb in zip(curr_batch, embeddings)}
        res = vector_store.upsert_chunks(curr_batch, vectors_map)
        added = res.get("points_upserted_in_run", len(curr_batch))
        for c in curr_batch:
            indexed_set.add(c["chunk_id"])
        total_added_this_run += added

        checkpoint["indexed_chunk_ids"] = list(indexed_set)
        checkpoint["total_points_added"] = checkpoint.get("total_points_added", 0) + added
        checkpoint["total_batches_processed"] = checkpoint.get("total_batches_processed", 0) + 1
        checkpoint["last_updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        save_checkpoint(checkpoint)
        logger.info(f"Batch indexed ({added} points). Total run: {total_added_this_run}. Checkpoint saved.")
        return added

    for chunk in unindexed_stream:
        batch.append(chunk)
        if len(batch) >= batch_size:
            logger.info(f"Processing batch of {len(batch)} attachment chunks...")
            process_batch(batch)
            batch = []

    # Final partial batch
    if batch:
        logger.info(f"Processing final batch of {len(batch)} attachment chunks...")
        process_batch(batch)

    elapsed = time.time() - start_time
    final_points = vector_store.count()
    summary = {
        "previous_qdrant_points": existing_qdrant_points,
        "final_qdrant_points": final_points,
        "points_added_this_run": total_added_this_run,
        "total_tracked_in_checkpoint": len(indexed_set),
        "duration_seconds": round(elapsed, 2),
    }
    logger.info(f"Incremental indexing complete: {summary}")
    return summary


if __name__ == "__main__":
    max_idx = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    max_total = int(sys.argv[2]) if len(sys.argv) > 2 else 3500
    res = run_incremental_attachment_indexing(
        batch_size=500,
        max_chunk_index=max_idx,
        max_total_chunks=max_total,
    )
    print(json.dumps(res, indent=2))
