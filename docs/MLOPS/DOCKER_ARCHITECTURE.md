# Docker System Architecture & Container Specification
**Project:** RVCE Campus Information Assistant  
**Revision:** 1.0.0  
**Target Environment:** Docker Desktop / Docker Engine (Linux x86_64 Containers, CPU-only)

---

## 1. High-Level Architecture Overview

The RVCE Campus Information Assistant is containerized into a cohesive, production-ready multi-service architecture orchestrated via Docker Compose.

```
                          +------------------------------------------------+
                          |                  Host Browser                  |
                          +-----------------------+------------------------+
                                                  |
                         +------------------------+------------------------+
                         | HTTP (Port 8000)                                | HTTP (Port 5000)
                         v                                                 v
           +-----------------------------+                   +-----------------------------+
           |     rvce-backend            |                   |     rvce-mlflow             |
           |  (FastAPI + Static SPA)     |                   |  (MLflow Tracking Server)   |
           +--------------+--------------+                   +--------------+--------------+
                          |                                                 |
                          | Internal Network (rvce-network)                 |
                          +-----------------------+-------------------------+
                                                  |
           +--------------------------------------+----------------------------------------+
           |                             Persistent Bind Mounts                            |
           +-------------------------------------------------------------------------------+
           |  • ./data/vector_store/qdrant/      <-->  /app/data/vector_store/qdrant/       |
           |  • ./data/embeddings/cache/         <-->  /app/data/embeddings/cache/          |
           |  • ./data/chunks/                   <-->  /app/data/chunks/                    |
           |  • ./data/context/                  <-->  /app/data/context/                   |
           |  • ./models/                        <-->  /app/models/                         |
           |  • ./mlruns/                        <-->  /app/mlruns/                         |
           +-------------------------------------------------------------------------------+
```

---

## 2. Container Services Breakdown

### 2.1 Backend Service (`rvce-backend`)
- **Base Image**: `python:3.11-slim-bookworm`
- **Exposed Port**: `8000:8000`
- **Process Entrypoint**: `uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --workers 1`
- **Key Responsibilities**:
  1. Serves the modern React/Tailwind/Babel Single Page Application (SPA) at `/` and `/static`.
  2. Runs REST API endpoints:
     - `GET /health`: Model presence, vector store point counts, and collection status.
     - `POST /query`: Complete hybrid RAG pipeline execution.
  3. Hybrid Retrieval:
     - Dense semantic search using FastEmbed ONNX runtime (`BAAI/bge-small-en-v1.5`, 384 dimensions).
     - Sparse keyword search using BM25 across 10,009 campus knowledge chunks.
     - Exact entity matching for departments (e.g. `CSE`, `ISE`, `ECE`), academic years, and placement cycles.
     - Reciprocal Rank Fusion (RRF) combining dense, sparse, and entity ranks.
     - Context graph expansion via `document_relationships.json`.
  4. Local CPU Generation:
     - `llama-cpp-python` runtime using GGUF quantization `Qwen2.5-1.5B-Instruct-Q4_K_M.gguf`.
     - 4,096 context window, temperature 0.1, deterministic grounded answering.
  5. Grounding & Citation Validation:
     - Verifies retrieved chunk IDs against generated response citations.
     - Calculates citation precision and grounding flags.

### 2.2 MLflow Tracking Service (`rvce-mlflow`)
- **Base Image**: Reuses `rvce-assistant:latest`
- **Exposed Port**: `5000:5000`
- **Command**: `mlflow ui --host 0.0.0.0 --port 5000 --backend-store-uri /app/mlruns`
- **Key Responsibilities**:
  1. Hosts the MLflow Web UI for tracking experiment runs.
  2. Audits the 4 standard project experiments:
     - `RVCE_Data_Processing`
     - `RVCE_Embedding_Experiments`
     - `RVCE_Retrieval_Experiments`
     - `RVCE_Generation_Experiments`
  3. Ensures all parameter configurations, metric histories, and artifact outputs are visible and auditable.

---

## 3. Concurrency, Locking, and Single-Worker Rationale

Embedded Qdrant operates directly against local disk storage (`data/vector_store/qdrant`) without requiring an external Qdrant server daemon. Under the hood, it uses file-based locking (`portalocker`/SQLite/RocksDB).

**Critical Constraint**:
If Uvicorn is launched with multiple worker processes (e.g., `--workers 4`), each worker process attempts to acquire exclusive write/read locks on the embedded Qdrant storage simultaneously. This results in lock collision, `RuntimeError`, and HTTP 500 crashes.

**Solution**:
The container runs Uvicorn strictly with `--workers 1`. FastAPI's asynchronous event loop and the thread pool handle concurrent HTTP requests safely while maintaining atomic access to the underlying vector store.

---

## 4. Hardware Optimization & Resource Allocation

- **Host Specs**: ~16 GB physical RAM, multi-core CPU, no dedicated NVIDIA GPU.
- **Image Optimization**:
  - `CMAKE_ARGS="-DGGML_BLAS=OFF"`: Ensures `llama-cpp-python` builds native CPU routines without CUDA dependencies.
  - FastEmbed weights (`BAAI/bge-small-en-v1.5`) are pre-baked during Docker image creation to prevent runtime downloads.
  - Image size kept minimal by using Debian `slim-bookworm` and cleaning apt lists.
- **Runtime Footprint**:
  - Model GGUF in RAM: ~1.06 GB
  - FastEmbed ONNX in RAM: ~150 MB
  - Qdrant index + BM25 corpus in RAM: ~800 MB
  - Total backend container memory consumption: ~2.5 to 3.5 GB (well within the 16 GB host envelope).

---

## 5. Storage Persistence Strategy

No state is kept inside ephemeral container layers:
- Vector points, payloads, and HNSW graphs persist in `./data/vector_store/qdrant`.
- Precomputed query embeddings persist in SQLite cache `./data/embeddings/cache/embedding_cache.db`.
- Knowledge base chunks persist in `./data/chunks/campus_chunks.jsonl`.
- MLflow experiment metrics and artifacts persist in `./mlruns`.
- System audit reports persist in `./data/reports/`.
