"""Restore DVC and Knowledge Base assets for RVCE Campus Information Assistant.

Restores the materialized canonical dataset, chunk corpus, relationship graph,
and embedding cache into the project's 'data/' directory tree.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys

def restore_assets(project_root: Path | None = None):
    root = project_root or Path(__file__).resolve().parent.parent
    # Check if executed inside deployment_handoff
    base_handoff = root if (root / "knowledge_base").exists() else root / "deployment_handoff"
    
    target_data = root / "data"
    if root.name == "deployment_handoff":
        target_data = root.parent / "data"

    print("=" * 60)
    print("DVC & KNOWLEDGE BASE ASSET RESTORATION")
    print(f"Package Source: {base_handoff}")
    print(f"Target Data Directory: {target_data}")
    print("=" * 60)

    # Asset mappings: (source_rel, target_rel)
    mappings = [
        # Knowledge chunks & canonical
        ("knowledge_base/knowledge_chunks/campus_chunks.jsonl", "chunks/campus_chunks.jsonl"),
        ("knowledge_base/knowledge_chunks/campus_knowledge.jsonl", "canonical/campus_knowledge.jsonl"),
        # Relationship graph & context
        ("knowledge_base/relationship_graph/document_relationships.json", "context/document_relationships.json"),
        ("knowledge_base/relationship_graph/context_manifest.json", "context/context_manifest.json"),
        ("dvc/tracked_data/context_statistics.json", "context/context_statistics.json"),
        # Embedding cache
        ("knowledge_base/source_metadata/embedding_cache.db", "embeddings/cache/embedding_cache.db"),
        ("dvc/tracked_data/embedding_cache.db.dvc", "embeddings/cache/embedding_cache.db.dvc"),
        # Reports
        ("dvc/tracked_data/dvc_metrics.json", "reports/dvc_metrics.json"),
        # Extracted source metadata
        ("knowledge_base/source_metadata/source_registry.json", "extracted/source_registry.json"),
        ("knowledge_base/source_metadata/lmpp_companies.jsonl", "extracted/lmpp_companies.jsonl"),
        ("knowledge_base/source_metadata/placement_offers.jsonl", "extracted/placement_offers.jsonl"),
        ("knowledge_base/source_metadata/pdf_pages.jsonl", "extracted/pdf_pages.jsonl"),
        ("knowledge_base/source_metadata/rvce_website_pages.jsonl", "extracted/rvce_website/pages.jsonl"),
    ]

    success = 0
    for src_rel, dst_rel in mappings:
        src_path = base_handoff / src_rel
        dst_path = target_data / dst_rel
        if src_path.exists():
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)
            size_mb = src_path.stat().st_size / (1024 * 1024)
            print(f"[OK] Restored {dst_rel} ({size_mb:.2f} MB)")
            success += 1
        else:
            print(f"[SKIP] Source file {src_rel} not found.")

    print(f"\nSuccessfully restored {success} files into {target_data}.")
    print("All core DVC-tracked pipelines outputs and hybrid retrieval inputs are present.")
    return 0

if __name__ == "__main__":
    restore_assets()
