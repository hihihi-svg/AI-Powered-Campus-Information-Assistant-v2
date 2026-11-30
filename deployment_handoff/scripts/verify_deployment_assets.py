"""Verification script for RVCE Campus Assistant deployment assets.

Run this script on the target machine after extracting the handoff package to verify that all datasets, vector store files, configurations, and models are intact and ready for deployment.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys

def sha256_file(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()

def verify_assets(target_root: Path):
    print("=" * 60)
    print("RVCE CAMPUS ASSISTANT — DEPLOYMENT ASSETS VERIFICATION")
    print(f"Target Root Directory: {target_root.resolve()}")
    print("=" * 60)

    issues = []

    # 1. Check Knowledge Base Chunks
    chunks_path = target_root / "data" / "chunks" / "campus_chunks.jsonl"
    if not chunks_path.exists():
        # Check if in handoff directory
        chunks_handoff = target_root / "knowledge_base" / "knowledge_chunks" / "campus_chunks.jsonl"
        if chunks_handoff.exists():
            chunks_path = chunks_handoff
        else:
            issues.append("MISSING: data/chunks/campus_chunks.jsonl")
            chunks_path = None

    if chunks_path and chunks_path.exists():
        line_count = 0
        with open(chunks_path, "r", encoding="utf-8") as f:
            for _ in f:
                line_count += 1
        print(f"[OK] Knowledge Chunks File: {chunks_path.name} ({line_count:,} chunks present)")
        if line_count < 10009:
            issues.append(f"INCOMPLETE: campus_chunks.jsonl has only {line_count} chunks (expected >= 10,009)")
    
    # 2. Check Relationship Graph
    rel_path = target_root / "data" / "context" / "document_relationships.json"
    if not rel_path.exists():
        rel_handoff = target_root / "knowledge_base" / "relationship_graph" / "document_relationships.json"
        if rel_handoff.exists():
            rel_path = rel_handoff
    if rel_path and rel_path.exists():
        print(f"[OK] Relationship Graph: {rel_path.name} ({rel_path.stat().st_size:,} bytes)")
    else:
        issues.append("MISSING: data/context/document_relationships.json")

    # 3. Check Qdrant Vector Database
    qdrant_db = target_root / "data" / "vector_store" / "qdrant" / "collection" / "rvce_campus_knowledge" / "storage.sqlite"
    if not qdrant_db.exists():
        qdrant_handoff = target_root / "qdrant" / "snapshots" / "embedded_data" / "collection" / "rvce_campus_knowledge" / "storage.sqlite"
        if qdrant_handoff.exists():
            qdrant_db = qdrant_handoff
    
    if qdrant_db and qdrant_db.exists():
        try:
            conn = sqlite3.connect(str(qdrant_db))
            c = conn.cursor()
            c.execute("PRAGMA integrity_check;")
            res = c.fetchone()[0]
            c.execute("SELECT count(*) FROM points;")
            points = c.fetchone()[0]
            conn.close()
            if res == "ok" and points == 10009:
                print(f"[OK] Qdrant Embedded Database: {points:,} vector points verified (Integrity: OK)")
            else:
                issues.append(f"CORRUPT/MISMATCH: Qdrant points={points} (expected 10009), integrity={res}")
        except Exception as e:
            issues.append(f"ERROR reading Qdrant sqlite database: {e}")
    else:
        issues.append("MISSING: Qdrant collection storage.sqlite (run python scripts/restore_qdrant.py)")

    # 4. Check Qwen Model
    model_path = target_root / "models" / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
    expected_hash = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
    if model_path.exists():
        print(f"[OK] Model Binary Found: {model_path.name} ({model_path.stat().st_size:,} bytes)")
        print("     Verifying SHA-256 hash (this may take 10-15 seconds)...")
        actual_hash = sha256_file(model_path)
        if actual_hash.lower() == expected_hash.lower():
            print(f"[OK] Model SHA-256 matches: {actual_hash[:16]}...")
        else:
            issues.append(f"HASH MISMATCH for model: got {actual_hash}, expected {expected_hash}")
    else:
        print("[NOTICE] Qwen model binary not found at models/qwen2.5-1.5b-instruct-q4_k_m.gguf")
        print("         Follow instructions in model/MODEL_SETUP.md or model/download_instructions.txt")

    # 5. Check Configurations
    for req_cfg in ["docker-compose.yml", "requirements.txt", ".env.example"]:
        cfg_file = target_root / req_cfg
        if not cfg_file.exists():
            cfg_file = target_root / "config" / req_cfg
        if cfg_file.exists():
            print(f"[OK] Configuration File: {req_cfg}")
        else:
            issues.append(f"MISSING configuration: {req_cfg}")

    print("-" * 60)
    if not issues:
        print("ALL VERIFICATION CHECKS PASSED!")
        print("The environment is ready for container startup (`docker compose up -d`).")
        return 0
    else:
        print(f"VERIFICATION COMPLETED WITH {len(issues)} ISSUE(S):")
        for iss in issues:
            print(f"  - {iss}")
        return 1

if __name__ == "__main__":
    root_dir = Path(__file__).resolve().parent.parent
    sys.exit(verify_assets(root_dir))
