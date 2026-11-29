# Comprehensive Docker System Audit & Containerization Architecture
**Project:** RVCE Campus Information Assistant  
**Date:** 2026-11-29  
**Auditor:** Senior Docker & MLOps Infrastructure Engineer  
**Status:** Audit Complete — Ready for Production Containerization

---

## 1. Executive Summary & Root Cause of Previous Failure

During previous deployments, the container exhibited an issue where the `/health` endpoint succeeded, but real inference queries (`POST /query`) failed or returned HTTP 500 Internal Server Error.

Our audit identified three primary root causes:

1. **Stale Port Collision & Process Shadowing**: A two-week-old detached container (`campus-information-assistant`, ID `586542fc8bbc`) was running in the background on `0.0.0.0:8000`. It was responding to `/health` with a static or uninitialized state while blocking subsequent container instances or host processes from binding port 8000 properly.
2. **Hardcoded Frontend URLs**: The chatbot frontend (`static/index.html`) hardcoded `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/query`. When deployed in isolated networks or mapped to external ports, client browsers failed to connect.
3. **Embedded Vector Database Concurrency & File Lock**: Qdrant runs in local embedded mode (`qdrant-client` path-based persistence) at `data/vector_store/qdrant`. This mode uses SQLite/RocksDB/portalocker-based disk locks. Running multiple Uvicorn workers (`--workers > 1`) causes instant lock contention and HTTP 500 crashes during concurrent retriever initialization. Single-worker execution is mandatory for embedded Qdrant.

---

## 2. Full Component Inventory & Architecture

| Component | Host Path / Source | In-Container Path | State / Persistence | Role |
| :--- | :--- | :--- | :--- | :--- |
| **FastAPI Backend** | `src/api/app.py` | `/app/src/api/app.py` | Stateless code | REST API for RAG query and health checks |
| **Chatbot Frontend** | `static/index.html` | `/app/static/index.html` | Static assets | ChatGPT-style Web SPA mounted at `/` and `/static` |
| **Qdrant Vector DB** | `data/vector_store/qdrant/` | `/app/data/vector_store/qdrant/` | Persistent (10,009 vectors) | Embedded Cosine 384-dim HNSW vector store |
| **FastEmbed ONNX** | `BAAI/bge-small-en-v1.5` | `/root/.cache/fastembed/` or host mount | Cached ONNX weights (67 MB) | CPU-optimized dense semantic embedding |
| **Embedding Cache** | `data/embeddings/cache/` | `/app/data/embeddings/cache/` | Persistent (7,890 SQLite entries) | Avoids duplicate embeddings during queries |
| **BM25 Lexical Index** | `data/chunks/campus_chunks.jsonl` | `/app/data/chunks/campus_chunks.jsonl` | In-memory from JSONL | Sparse keyword search over 10,009 chunks |
| **Document Graph** | `data/context/document_relationships.json` | `/app/data/context/document_relationships.json` | Persistent JSON | Graph expansion for email threads and circulars |
| **GGUF Model** | `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` | `/app/models/qwen2.5-1.5b-instruct-q4_k_m.gguf` | Persistent GGUF (1.06 GB) | Local CPU LLM generation via `llama-cpp-python` |
| **MLflow Store** | `./mlruns/` | `/app/mlruns/` | Persistent (4 experiments) | Experiment tracking store and artifact repository |
| **MLflow UI** | MLflow CLI | `/app/mlruns` | Persistent UI service | Web UI on port 5000 |

---

## 3. Host Dependencies & Linux Containerization Strategy

### 3.1 Base Image & System Dependencies
- **Base Image**: `python:3.11-slim-bookworm` (Provides modern glibc, robust toolchains, and minimal overhead).
- **System Packages**:
  - `build-essential`, `cmake`: Required to build `llama-cpp-python` native C++ extensions for CPU.
  - `libopenblas-dev`: Provides high-performance BLAS acceleration for vector math and GGUF quantization.
  - `curl`: Used by Docker native `HEALTHCHECK` directives.

### 3.2 CPU Optimization for `llama-cpp-python`
Host environment possesses ~16 GB RAM with no dedicated GPU. Therefore, `llama-cpp-python` must be compiled strictly with CPU optimizations:
```dockerfile
ENV CMAKE_ARGS="-DGGML_BLAS=OFF"
RUN pip install --no-cache-dir llama-cpp-python>=0.3.19
```

### 3.3 FastEmbed Pre-Warming
To prevent runtime download failures or cold-start timeouts during the first `/query` request, FastEmbed's `BAAI/bge-small-en-v1.5` ONNX model is pre-downloaded during Docker build or cached in a persisted volume.

---

## 4. Storage & Volume Mount Topology

To guarantee zero data loss and total reproducibility, the following bind-mount configuration is enforced:

```yaml
volumes:
  - ./data/vector_store/qdrant:/app/data/vector_store/qdrant
  - ./data/embeddings/cache:/app/data/embeddings/cache
  - ./data/chunks:/app/data/chunks
  - ./data/canonical:/app/data/canonical
  - ./data/context:/app/data/context
  - ./models:/app/models
  - ./mlruns:/app/mlruns
  - ./data/reports:/app/data/reports
  - ./config:/app/config
```

---

## 5. Network & Port Allocation

- **Port 8000**: FastAPI Backend & Chatbot Frontend.
  - URL: `http://localhost:8000`
  - Health check: `GET http://localhost:8000/health`
  - RAG endpoint: `POST http://localhost:8000/query`
  - Web UI: `GET http://localhost:8000/`
- **Port 5000**: MLflow Tracking Server.
  - URL: `http://localhost:5000`
  - Serves tracking UI directly pointing to `/app/mlruns`.

---

## 6. Execution Plan & Next Steps
1. Create unified `Dockerfile` and dedicated `Dockerfile.mlflow`.
2. Create production `docker-compose.yml` defining `backend` and `mlflow` services.
3. Configure `.dockerignore` to prevent copying virtual environments, Git history, or cache files into the build context.
4. Execute `docker compose build` and `docker compose up -d`.
5. Execute end-to-end automated validation tests on both containers.
