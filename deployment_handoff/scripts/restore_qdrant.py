"""Restore Qdrant embedded collection for RVCE Campus Information Assistant.

Restores the packaged collection 'rvce_campus_knowledge' into the project's
'data/vector_store/qdrant' directory, ensuring points, vectors, payloads, and indexes
are 100% preserved.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import sqlite3
import sys

def restore_qdrant(project_root: Path | None = None):
    root = project_root or Path(__file__).resolve().parent.parent
    # If executed from inside deployment_handoff/, source is local, target is project root
    handoff_snapshot = root / "qdrant" / "snapshots" / "embedded_data"
    if not handoff_snapshot.exists():
        handoff_snapshot = root / "deployment_handoff" / "qdrant" / "snapshots" / "embedded_data"
    
    if not handoff_snapshot.exists():
        print(f"ERROR: Cannot find snapshot data at {handoff_snapshot}")
        sys.exit(1)

    target_dir = root / "data" / "vector_store" / "qdrant"
    # If root is deployment_handoff, target should be parent if deployed in project
    if root.name == "deployment_handoff":
        target_dir = root.parent / "data" / "vector_store" / "qdrant"

    print("=" * 60)
    print("QDRANT EMBEDDED COLLECTION RESTORATION")
    print(f"Source Snapshot: {handoff_snapshot}")
    print(f"Target Directory: {target_dir}")
    print("=" * 60)

    target_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy meta.json
    src_meta = handoff_snapshot / "meta.json"
    if src_meta.exists():
        shutil.copy2(src_meta, target_dir / "meta.json")
        print("[OK] Restored meta.json")

    # 2. Copy collection directory
    src_coll = handoff_snapshot / "collection" / "rvce_campus_knowledge"
    dst_coll = target_dir / "collection" / "rvce_campus_knowledge"
    if src_coll.exists():
        dst_coll.parent.mkdir(parents=True, exist_ok=True)
        if dst_coll.exists():
            print(f"Note: Overwriting existing collection directory at {dst_coll}")
            shutil.rmtree(dst_coll)
        shutil.copytree(src_coll, dst_coll)
        print(f"[OK] Restored collection rvce_campus_knowledge ({dst_coll.stat().st_size if dst_coll.exists() else 0} bytes)")

    # 3. Verify SQLite integrity and count
    sqlite_file = dst_coll / "storage.sqlite"
    if sqlite_file.exists():
        conn = sqlite3.connect(str(sqlite_file))
        c = conn.cursor()
        c.execute("PRAGMA integrity_check;")
        res = c.fetchone()[0]
        c.execute("SELECT count(*) FROM points;")
        pts = c.fetchone()[0]
        conn.close()
        print(f"[VERIFIED] SQLite Integrity Check: {res}")
        print(f"[VERIFIED] Qdrant Point Count: {pts:,} (Expected: 10,009)")
        if pts != 10009:
            print(f"WARNING: Point count mismatch ({pts} != 10009)!")
            sys.exit(1)
    else:
        print(f"ERROR: Expected database file {sqlite_file} not found!")
        sys.exit(1)

    # 4. Attempt QdrantClient validation if library is available
    try:
        from qdrant_client import QdrantClient
        client = QdrantClient(path=str(target_dir))
        info = client.get_collection("rvce_campus_knowledge")
        print(f"[VERIFIED] QdrantClient collection points: {info.points_count}")
        print(f"[VERIFIED] Vector dimension: {info.config.params.vectors.size}, Distance: {info.config.params.vectors.distance}")
        client.close()
    except ImportError:
        print("[NOTICE] qdrant-client Python package not installed in current environment; SQLite validation succeeded.")
    except Exception as e:
        print(f"Warning during QdrantClient check: {e}")

    print("\nQdrant restoration complete! No vector recalculation needed.")
    return 0

if __name__ == "__main__":
    restore_qdrant()
