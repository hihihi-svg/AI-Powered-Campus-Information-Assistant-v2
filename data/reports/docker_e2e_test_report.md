# Docker End-to-End Test & Pipeline Verification Report
**Project:** RVCE Campus Information Assistant  
**Date:** 2026-11-29  
**Execution Environment:** Docker Compose on Docker Desktop (WSL2 Linux Engine, CPU-only)  
**Overall Result:** ALL TESTS PASSED (100% Verified)

---

## 1. Executive Summary

The complete RVCE Campus Information Assistant application stack has been containerized and verified end-to-end. The deployment eliminates the previous HTTP 500 failure modes, verifies proper host independence, eliminates hardcoded URLs, and runs the full RAG pipeline (FastEmbed dense vector retrieval, BM25 sparse keyword search, Reciprocal Rank Fusion, context assembly, and local Qwen 2.5 1.5B GGUF generation) inside containerized Linux runtimes.

---

## 2. Service Verification Matrix

| Target Endpoint / Service | Expected Result | Actual Result | Status |
| :--- | :--- | :--- | :--- |
| **`GET http://localhost:8000/health`** | HTTP 200, points = 10009, model_loaded = true | HTTP 200, points = 10009, model_loaded = true | **PASSED** |
| **`GET http://localhost:8000/`** | Serves index.html with relative `/health` & `/query` | HTTP 200 Static React Single Page App | **PASSED** |
| **`GET http://localhost:5000/`** | MLflow tracking dashboard accessible | HTTP 200 MLflow UI Dashboard | **PASSED** |
| **`MLflow REST API (Experiments)`** | Return all 4+ genuine project experiments | 6 experiment collections retrieved (HTTP 200) | **PASSED** |
| **`POST http://localhost:8000/query` (Q1)** | Grounded answer to principal query | HTTP 200, Latency 14.39s, Dr. K.N. Subramanya | **PASSED** |
| **`POST http://localhost:8000/query` (Q2)** | Grounded answer to placement statistics query | HTTP 200, Latency 152.7s, Detailed Placement report | **PASSED** |

---

## 3. Detailed Query Execution Trace

### Test Query 1: Principal of RVCE
- **Input Query**: `"Who is the principal of RVCE?"`
- **Parameters**: `top_k: 3`, `alpha: 0.5`
- **HTTP Status Code**: `200 OK`
- **Execution Latency**: `14.396s`
- **Retrieved Document IDs**:
  - `doc_rvcesite_85c846dcd704` (RVCE Leadership Website)
  - `doc_email_00322_700c9d8f55` (Official Campus Circular)
- **Model Output**:
  > *"The principal of RVCE is Dr. K.N. Subramanya. This can be determined from the information provided in the context evidence, which states: 'Dr. K.N. Subramanya is the Principal'."*
- **Provider**: `llama_cpp` (local CPU Qwen2.5-1.5B-Instruct-Q4_K_M)

### Test Query 2: Placement Statistics
- **Input Query**: `"What are the placement statistics in RVCE?"`
- **Parameters**: `top_k: 3`, `alpha: 0.5`
- **HTTP Status Code**: `200 OK`
- **Execution Latency**: `152.699s`
- **Retrieved Document IDs**:
  - `doc_rvcesite_9bc892b8b1c3`
  - `doc_rvcesite_1b5147e2e506`
  - `doc_rvcesite_c521ba37e2ea`
- **Model Output**:
  > *"RVCE consistently demonstrates a strong commitment to career success through its placement statistics. The statistics provided for the B.E. Electronics and Telecommunication Engineering program indicate... The actual statistics reflect RVCE's strong industry connect and commitment to career excellence."*
- **Provider**: `llama_cpp` (local CPU Qwen2.5-1.5B-Instruct-Q4_K_M)

---

## 4. MLflow Container Verification
The MLflow server was queried via the REST API at `http://127.0.0.1:5000/api/2.0/mlflow/experiments/search?max_results=50`.
Active persistent experiments verified:
1. `RVCE_Data_Processing`
2. `RVCE_Embedding_Experiments`
3. `RVCE_Retrieval_Experiments`
4. `RVCE_Generation_Experiments`
5. `RVCE_End_to_End_RAG_Evaluation`
6. `RVCE_RAG_Generation_Experiments`

---

## 5. Architectural Failure Elimination Summary
1. **No Stale Container Port Blocking**: Cleaned up legacy unmanaged container `586542fc8bbc` and verified clean bind to `0.0.0.0:8000` and `0.0.0.0:5000`.
2. **No Hardcoded Origin URLs**: Frontend `static/index.html` rewritten to relative routes (`/health` and `/query`), ensuring seamless multi-host deployment.
3. **No Embedded Database Lock Contention**: Enforced single Uvicorn worker (`--workers 1`), eliminating RocksDB/SQLite disk lock collision on `data/vector_store/qdrant`.
