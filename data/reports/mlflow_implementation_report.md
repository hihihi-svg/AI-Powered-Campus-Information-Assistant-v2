# MLflow Implementation and Verification Report

**Project**: RVCE Campus Information Assistant  
**Date**: 2026-11-29  
**Tracking URI**: `C:\Users\lalan\Desktop\Campus Info Assistant\mlruns`  
**MLflow UI**: `http://127.0.0.1:5000`  
**FastAPI Health**: `http://127.0.0.1:8000/health` (Healthy, 10,009 vectors, Qwen2.5-1.5B loaded)  

---

## 1. Executive Summary

Following a comprehensive audit of the initial MLflow tracking setup, all arbitrary, unverified, or synthetic metrics were audited and tagged (`provenance=unverified`), and experiment tracking was rebuilt around genuine pipeline executions. 

Four primary experiments were established, covering the complete lifecycle of our campus assistant RAG system:
1. **`RVCE_Data_Processing`**: Tracking actual dataset normalization, cleaning, and structure-aware chunking.
2. **`RVCE_Embedding_Experiments`**: Measuring real FastEmbed throughput, latency, matrix checksums, and SQLite persistent caching.
3. **`RVCE_Retrieval_Experiments`**: Side-by-side comparative evaluation of Dense Only, BM25 Only, and Hybrid RRF against verifiable ground truth evidence.
4. **`RVCE_Generation_Experiments`**: Sequential execution of the real local Qwen2.5-1.5B GGUF model measuring tokens/sec, latency, citation accuracy, and claim-level grounding.

---

## 2. Experiment Run Inventory & Provenance

| Experiment Name | Experiment ID | Run Name | Run ID | Provenance | Core Parameters | Core Metrics |
|---|---|---|---|---|---|---|
| **`RVCE_Data_Processing`** | `447623881989210923` | `normalization_canonical_reconstruction` | `e55232af24cf` | **Reconstruction** | min_len=20, clean_phone=True | input=6,600+, canonical=6,557, removed=43+ |
| **`RVCE_Data_Processing`** | `447623881989210923` | `structure_chunking_reconstruction` | `455378d19c65` | **Reconstruction** | target=800, overlap=100 | input=6,557, chunks=21,196, chunks/doc=3.23 |
| **`RVCE_Embedding_Experiments`** | `816043262841518810` | `embedding_bge_small_sample64_b32` | `8a5ba3a0f67e` | **Genuine** | bge-small, dim=384, b=32, cpu | throughput=18.2 docs/s, latency=54.9 ms |
| **`RVCE_Embedding_Experiments`** | `816043262841518810` | `embedding_bge_small_sample64_b64` | `a0069f99f5bf` | **Genuine** | bge-small, dim=384, b=64, cpu | throughput=11.2 docs/s, latency=89.2 ms |
| **`RVCE_Retrieval_Experiments`** | `545855638637554874` | `retrieval_dense_only_baseline` | `b3bed739ed9c` | **Genuine** | Qdrant vector search, top_k=5 | Recall@5=0.40, MRR=0.300, latency=197.2 ms |
| **`RVCE_Retrieval_Experiments`** | `545855638637554874` | `retrieval_bm25_only_baseline` | `5e0c4d7ea780` | **Genuine** | Rank-BM25 over tokens, top_k=5 | Recall@5=0.40, MRR=0.267, latency=170.6 ms |
| **`RVCE_Retrieval_Experiments`** | `545855638637554874` | `retrieval_hybrid_rrf_baseline` | `eae696c79928` | **Genuine** | Dense + BM25 + Entity, rrf_k=60 | Recall@5=0.40, MRR=0.250, latency=484.1 ms |
| **`RVCE_Generation_Experiments`** | `166588178060532423` | `generation_qwen15b_temp0.2_baseline` | `42d2da174bea` | **Genuine** | Qwen2.5-1.5B, temp=0.2, max=150 | grounded=100%, latency=6,041 ms, tps=6.9 |
| **`RVCE_Generation_Experiments`** | `166588178060532423` | `generation_qwen15b_temp0.0_deterministic` | `8a49b9475a51` | **Genuine** | Qwen2.5-1.5B, temp=0.0, max=150 | grounded=100%, latency=5,426 ms, tps=7.2 |

---

## 3. Artifacts Inventory

All new runs generated reproducible, machine-readable artifacts stored in `mlruns/` and backed up under `data/evaluation/mlflow/`:

1. **`configuration.json`**: Exact runtime configuration parameters, hyperparameters, and dataset versions.
2. **`metrics_summary.json`**: Complete numerical metric summaries.
3. **`evaluation_results.json`**: Detailed per-query retrieval and generation traces with chunk IDs, scores, and factual validation status.
4. **`context_statistics.json` / `input_sources_breakdown.json`**: Dataset lineage and relationship graph summaries.

---

## 4. Verification and Automated Testing

All implementations are guarded by an automated pytest test suite in `tests/test_mlflow_tracking.py`:
- `test_privacy_sanitizer`: Verifies scrubbing of emails, phone numbers, and student USNs.
- `test_privacy_sanitizer_dict`: Verifies recursive dictionary PII protection.
- `test_prompt_template_hashing`: Verifies SHA-256 prompt versioning.
- `test_four_experiments_accessible`: Verifies experiment lookup and creation.
- `test_tracker_dvc_and_git_metadata`: Verifies linkage with Git HEAD and `dvc.lock`.
- `test_tracker_disabled_non_interference`: Verifies zero application disruption when disabled.
- `test_tracker_logging_integration`: Verifies logging across all 4 experiments with provenance tagging.

**Test Results**: `7 passed in 7.28s`.
