# Qdrant Vector Database Restoration Guide
## RVCE Campus Information Assistant

This guide documents the architecture, collection metadata, and restoration procedure for the embedded Qdrant vector database (`rvce_campus_knowledge`).

---

## 1. Qdrant Architecture & Storage Mode

The RVCE Campus Information Assistant uses **embedded local Qdrant** (`qdrant-client` local disk storage mode):
- **Deployment Mode:** Pure disk-backed SQLite/HNSW engine without requiring a standalone daemon or background server process.
- **Default Database Location:** `data/vector_store/qdrant/`
- **Active Collection:** `rvce_campus_knowledge`
- **Indexed Vectors Count:** **10,009 points** (100% verified via SQLite `SELECT count(*) FROM points` and `client.count()`).
- **Vector Dimensions:** `384`
- **Distance Metric:** `Cosine`
- **Embedding Model:** `BAAI/bge-small-en-v1.5` (FastEmbed ONNX)
- **Primary Storage Binary:** `data/vector_store/qdrant/collection/rvce_campus_knowledge/storage.sqlite` (57.4 MB).

---

## 2. Packaged Snapshot Contents

Inside this handoff archive under `qdrant/`:
```text
qdrant/
├── collection_config.json      # Complete schema, vector dimension, and payload indexes
├── QDRANT_RESTORE.md           # This restoration runbook
├── metadata/
│   └── sample_records_audit.json # Verified sample vectors and payload attributes
└── snapshots/
    └── embedded_data/          # Clean snapshot of the embedded database
        ├── meta.json           # Qdrant collection registry & index definition
        └── collection/
            └── rvce_campus_knowledge/
                └── storage.sqlite # SQLite database holding 10,009 vector records
```

---

## 3. Step-by-Step Restoration

### Option A: Automated Script (Recommended)
Run the bundled restoration script:
```bash
python deployment_handoff/scripts/restore_qdrant.py
```
The script will:
1. Copy `meta.json` and `collection/rvce_campus_knowledge/storage.sqlite` into `data/vector_store/qdrant/`.
2. Run SQLite `PRAGMA integrity_check` to verify database health.
3. Validate that point count equals **10,009**.
4. Test connectivity via `QdrantClient`.

### Option B: Manual Restoration
If restoring manually:
```bash
# 1. Create directory
mkdir -p data/vector_store/qdrant/collection/rvce_campus_knowledge

# 2. Copy meta.json
cp deployment_handoff/qdrant/snapshots/embedded_data/meta.json data/vector_store/qdrant/

# 3. Copy collection database
cp deployment_handoff/qdrant/snapshots/embedded_data/collection/rvce_campus_knowledge/storage.sqlite \
   data/vector_store/qdrant/collection/rvce_campus_knowledge/
```

---

## 4. Verification Check

Run the following one-liner to verify the collection without starting the backend:
```bash
python -c "
import sqlite3
conn = sqlite3.connect('data/vector_store/qdrant/collection/rvce_campus_knowledge/storage.sqlite')
c = conn.cursor()
c.execute('PRAGMA integrity_check;')
print('Integrity:', c.fetchone()[0])
c.execute('SELECT count(*) FROM points;')
print('Points count:', c.fetchone()[0])
conn.close()
"
```
**Expected Output:**
```text
Integrity: ok
Points count: 10009
```

When `rvce-backend` starts up via Docker Compose, it will report:
```text
INFO:rvce_api:Startup complete. Retriever points: 10009
```
All dense semantic search capabilities will be immediately active **without recomputing any embeddings**.
