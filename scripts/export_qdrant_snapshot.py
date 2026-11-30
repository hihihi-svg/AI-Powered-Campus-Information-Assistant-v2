"""Export and verify Qdrant embedded collection for RVCE Campus Assistant deployment handoff."""
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

from qdrant_client import QdrantClient

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "vector_store" / "qdrant"
EXPORT_DIR = ROOT / "deployment_handoff" / "qdrant"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)
SNAPSHOT_DIR = EXPORT_DIR / "snapshots"
SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
META_DIR = EXPORT_DIR / "metadata"
META_DIR.mkdir(parents=True, exist_ok=True)

COLLECTION_NAME = "rvce_campus_knowledge"

def main():
    print(f"=== Qdrant Collection Export & Audit: {COLLECTION_NAME} ===")
    print(f"Database path: {DB_PATH}")

    # 1. Check SQLite database integrity directly
    sqlite_file = DB_PATH / "collection" / COLLECTION_NAME / "storage.sqlite"
    if sqlite_file.exists():
        print(f"Checking SQLite integrity: {sqlite_file} (size: {sqlite_file.stat().st_size:,} bytes)...")
        conn = sqlite3.connect(str(sqlite_file))
        cursor = conn.cursor()
        cursor.execute("PRAGMA integrity_check;")
        res = cursor.fetchall()
        print(f"SQLite PRAGMA integrity_check result: {res}")
        cursor.execute("SELECT count(*) FROM points;")
        sqlite_points = cursor.fetchone()[0]
        print(f"Raw SQLite points table count: {sqlite_points}")
        conn.close()
    else:
        print(f"WARNING: SQLite storage file not found at {sqlite_file}")

    # 2. Connect via QdrantClient
    client = QdrantClient(path=str(DB_PATH))
    collections = client.get_collections().collections
    collection_names = [c.name for c in collections]
    print(f"Available collections: {collection_names}")

    if COLLECTION_NAME not in collection_names:
        print(f"ERROR: Collection {COLLECTION_NAME} not found!")
        sys.exit(1)

    info = client.get_collection(COLLECTION_NAME)
    points_count = client.count(COLLECTION_NAME).count
    print(f"Collection Points Count: {points_count}")
    print(f"Vector size: {info.config.params.vectors.size}")
    print(f"Vector distance: {info.config.params.vectors.distance}")

    # 3. Export collection configuration & metadata
    config_dict = {
        "collection_name": COLLECTION_NAME,
        "points_count": points_count,
        "vector_size": info.config.params.vectors.size,
        "vector_distance": str(info.config.params.vectors.distance),
        "payload_schema": {
            k: str(v.data_type) for k, v in (info.payload_schema or {}).items()
        },
        "engine": "qdrant_embedded_local",
        "storage_file": "storage.sqlite"
    }
    with open(EXPORT_DIR / "collection_config.json", "w") as f:
        json.dump(config_dict, f, indent=2)
    print(f"Exported collection config to {EXPORT_DIR / 'collection_config.json'}")

    # 4. Attempt Qdrant snapshot API
    try:
        snap_info = client.create_snapshot(COLLECTION_NAME)
        print(f"Qdrant create_snapshot result: {snap_info}")
    except Exception as e:
        print(f"Note: client.create_snapshot on embedded mode: {e}")

    # 5. Export collection storage files safely into snapshots directory
    # In Qdrant embedded mode, the collection is fully contained in DB_PATH (meta.json + collection/rvce_campus_knowledge)
    target_qdrant_data = SNAPSHOT_DIR / "embedded_data"
    if target_qdrant_data.exists():
        shutil.rmtree(target_qdrant_data)
    
    # Copy meta.json and collection folder, omitting any stale .lock
    target_qdrant_data.mkdir(parents=True, exist_ok=True)
    if (DB_PATH / "meta.json").exists():
        shutil.copy2(DB_PATH / "meta.json", target_qdrant_data / "meta.json")
    
    src_coll = DB_PATH / "collection" / COLLECTION_NAME
    dst_coll = target_qdrant_data / "collection" / COLLECTION_NAME
    shutil.copytree(src_coll, dst_coll)
    print(f"Copied clean embedded Qdrant storage to {target_qdrant_data}")

    # 6. Sample points to verify vector & payload fidelity
    sample_records, _ = client.scroll(
        collection_name=COLLECTION_NAME,
        limit=5,
        with_payload=True,
        with_vectors=True
    )
    print(f"Sampled {len(sample_records)} records for verification.")
    sample_export = []
    for r in sample_records:
        sample_export.append({
            "id": str(r.id),
            "vector_len": len(r.vector) if r.vector else 0,
            "vector_preview": r.vector[:5] if r.vector else [],
            "payload_keys": list(r.payload.keys()) if r.payload else [],
            "payload_title": r.payload.get("title", ""),
            "payload_source_type": r.payload.get("source_type", "")
        })
    with open(META_DIR / "sample_records_audit.json", "w") as f:
        json.dump(sample_export, f, indent=2)
    print(f"Saved sample records audit to {META_DIR / 'sample_records_audit.json'}")

    # Close client
    client.close()
    print("=== Qdrant export completed successfully ===")

if __name__ == "__main__":
    main()
