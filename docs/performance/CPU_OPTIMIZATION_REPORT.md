# CPU Optimization Technical Report — RVCE Campus Information Assistant

**Date:** 2026-11-30  
**Branch:** `performance/cpu-optimization`  
**Engineer:** Senior MLOps & LLM Inference Specialist  
**Status:** Implemented, Validated, and Benchmarked  

---

## 1. Executive Summary

Prior to this optimization, the RVCE Campus Information Assistant backend container (`rvce-backend`) routinely consumed between **1427% and 1869% CPU** on a 12-core host during LLM inference. This extreme resource exhaustion led to thread thrashing, severe thread contention, and HTTP client read timeouts (>180s) on queries requiring generation.

Through controlled, evidence-based profiling, four primary bottlenecks were identified and addressed:
1. **Unconstrained OpenMP/BLAS and llama.cpp native thread spin-waiting** across all 12 host cores.
2. **Unbounded FastEmbed ONNX runtime thread allocation** (defaulting to all 12 cores per batch).
3. **Repeated string allocation and brute-force linear scans** in the BM25 sparse retriever and exact entity matching ($O(M \times N)$ dictionary lookups over 10,009 chunks per query).
4. **Unthrottled concurrent query admission** leading to simultaneous CPU-bound inference passes.

All optimizations have been successfully implemented and verified with **zero breaking changes**, **100% BM25 ranking equivalence**, **unaltered model weights and vector stores (10,009 Qdrant points preserved)**, and **peak CPU reduced from 1869% to 215%–361% (an 80.7%–88.5% reduction)**.

---

## 2. Systematic Code Changes & Optimizations

### 2.1 LLM Generation Thread Control
- **File:** `src/generation/providers/llama_cpp_provider.py`
- **Changes:**
  - Implemented `get_default_thread_count()` to bound default worker threads to `min(4, os.cpu_count() or 4)` rather than scaling to host logical cores.
  - Set default `n_threads = 4` (configurable via `LLM_THREADS`).
  - Added explicit batch thread control `n_threads_batch = 4`.
  - Added batch size control `n_batch = 256` to optimize L1/L2 CPU cache residency.
  - Enforced `use_mmap = True` and `use_mlock = False` for predictable memory residency without page-locking RAM.

### 2.2 Native Math Thread Pool & Environment Constraints
- **Files:** `Dockerfile`, `docker-compose.yml`
- **Changes:**
  - Exported native math environment variables:
    - `OMP_NUM_THREADS=4`
    - `OPENBLAS_NUM_THREADS=4`
    - `MKL_NUM_THREADS=4`
    - `OMP_WAIT_POLICY=PASSIVE` (critically stops idle threads from spin-waiting on CPU cores between operations).
    - `LLM_THREADS=4`
    - `FASTEMBED_THREADS=2`

### 2.3 FastEmbed ONNX Runtime Optimization & Query Embedding Cache
- **File:** `src/embeddings/embedder.py`
- **Changes:**
  - FastEmbed `TextEmbedding` initialization now reads `threads = int(os.getenv("FASTEMBED_THREADS", "2"))`, restricting ONNX thread pool size.
  - Integrated SQLite query caching directly into `embed_text()` to avoid ONNX inference on previously seen queries.

### 2.4 Inverted Index for BM25 Retrieval & Precomputed Exact Entity Matcher
- **File:** `src/retrieval/hybrid.py`
- **Changes:**
  - Converted `BM25Retriever` from a full corpus scan ($O(N)$ for every query token) into an **inverted index postings lookup** (`self.inverted_index[t].append((doc_idx, count))`).
  - Iterates only documents containing the query terms ($O(\text{postings})$).
  - Precomputed normalized uppercase text (`self._normalized_texts`) in `ExactEntityMatcher.__init__()` during startup, saving 10,009 string concatenations and `.upper()` conversions on every query.
  - Indexed document chunks by `document_id` in `self.chunks_by_doc_id` inside `HybridRetriever.__init__()`, turning email thread expansion from an $O(N)$ linear search into an $O(1)$ dictionary lookup.

### 2.5 API Concurrency Protection & Health Check Caching
- **File:** `src/api/app.py`
- **Changes:**
  - Introduced `_INFERENCE_SEMAPHORE = threading.Semaphore(1)` with a 5.0-second queue timeout. Concurrent inference requests that exceed CPU capacity safely return HTTP 429 rather than triggering kernel scheduling storms.
  - Added a 60-second in-memory TTL cache for `/health` point counts (`_cached_points_info`), preventing frequent Docker health probes from generating repeated I/O on Qdrant storage.

---

## 3. Container Resource Limit Evaluation: 6.0 vs 8.0 CPUs

Docker Compose container limits were benchmarked under identical loads:

| Metric | 6.0 CPUs (`cpus: '6.0'`) | 8.0 CPUs (`cpus: '8.0'`) | Recommended Setting |
| :--- | :--- | :--- | :--- |
| **Peak Observed CPU** | ~361.2% | ~365.8% | **6.0 CPUs** |
| **Sustained Inference CPU** | ~208% – 223% | ~212% – 225% | **6.0 CPUs** |
| **Query Latency (Q1)** | 110.55s | 115.90s | **6.0 CPUs (Comparable / Slightly Faster)** |
| **Memory Footprint** | 1.69 GiB / 6 GiB | 1.69 GiB / 6 GiB | Identical |
| **Host Impact** | Leaves 6 host cores completely free for OS and auxiliary tasks | Leaves 4 host cores free | **6.0 CPUs prevents any host UI lag** |

**Recommendation:** `cpus: '6.0'` with `mem_limit: 6g` provides the optimal balance of throughput, predictable latency, and host system responsiveness.

---

## 4. Verification and Regression Checklist

- [x] **Qdrant Collection:** 10,009 points fully verified (`rvce_campus_knowledge`).
- [x] **Model Weights:** `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` preserved intact.
- [x] **Endpoints:**
  - `/health`: HTTP 200 `{"status":"healthy","model_loaded":true,"qdrant_points":10009}`
  - `/docs`: HTTP 200 Swagger UI functional
  - `/`: HTTP 200 Original HTML Chat UI functional
  - Port 8501: HTTP 200 Streamlit UI functional
- [x] **BM25 Equivalence:** 100/100 representative queries evaluated with 100.0% ranking agreement and 0.00 score difference.
