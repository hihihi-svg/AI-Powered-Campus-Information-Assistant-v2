"""Reproducible DVC Pipeline Stage: Chunking & Context Construction

Chunks canonical documents and generates relationship graphs and context statistics.
Reads parameters from params.yaml.
"""

import sys
import json
import yaml
from pathlib import Path
from collections import defaultdict, Counter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.common import read_jsonl, write_jsonl, write_json, settings
from src.chunking.structure_chunker import StructureAwareChunker


def load_params():
    params_file = ROOT / "params.yaml"
    if params_file.exists():
        with open(params_file, "r", encoding="utf-8") as f:
            return yaml.safe_load(f).get("chunking", {})
    return {}


def run_chunking():
    params = load_params()
    target_size = params.get("target_chunk_size", 800)
    overlap = params.get("chunk_overlap", 100)

    cfg = settings()
    canon_file = ROOT / cfg["paths"]["canonical"] / "campus_knowledge.jsonl"
    chunks_dir = ROOT / cfg["paths"]["chunks"]
    chunks_dir.mkdir(parents=True, exist_ok=True)
    chunks_file = chunks_dir / "campus_chunks.jsonl"

    context_dir = ROOT / cfg["paths"]["context"]
    context_dir.mkdir(parents=True, exist_ok=True)

    if not canon_file.exists():
        raise FileNotFoundError(f"Canonical file missing: {canon_file}")

    print(f"[DVC chunk] Loading canonical records from {canon_file}...")
    canonical_docs = list(read_jsonl(canon_file))

    chunker = StructureAwareChunker(
        target_chunk_tokens=target_size,
        overlap_tokens=overlap,
    )

    all_chunks = []
    doc_chunk_map = defaultdict(list)
    thread_map = defaultdict(list)

    for doc in canonical_docs:
        chunks = chunker.chunk_document(doc)
        all_chunks.extend(chunks)
        for c in chunks:
            doc_chunk_map[doc["document_id"]].append(c["chunk_id"])
            thread_id = doc.get("metadata", {}).get("email_thread_id") or doc.get("email_thread_id")
            if thread_id:
                thread_map[thread_id].append(c["chunk_id"])

    print(f"[DVC chunk] Generated {len(all_chunks)} chunks from {len(canonical_docs)} documents.")

    # Write chunks
    write_jsonl(chunks_file, all_chunks)
    print(f"[DVC chunk] Saved chunks to {chunks_file} ({chunks_file.stat().st_size / (1024*1024):.2f} MB)")

    # Write context relationships
    rel_file = context_dir / "document_relationships.json"
    write_json(rel_file, {
        "document_to_chunks": doc_chunk_map,
        "threads": thread_map,
    })

    # Write statistics
    stat_file = context_dir / "context_statistics.json"
    source_counts = Counter(c.get("source_type", "unknown") for c in all_chunks)
    write_json(stat_file, {
        "total_documents": len(canonical_docs),
        "total_chunks": len(all_chunks),
        "chunks_by_source": dict(source_counts),
        "target_chunk_size": target_size,
        "chunk_overlap": overlap,
    })
    print(f"[DVC chunk] Updated context graphs in {context_dir}")


if __name__ == "__main__":
    run_chunking()
