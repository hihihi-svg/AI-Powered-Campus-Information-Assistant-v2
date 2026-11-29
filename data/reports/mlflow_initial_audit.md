# MLflow Initial Tracking Audit Report

**Date**: 2026-11-29  
**Tracking URI**: `mlruns/`  
**Audit Status**: Completed  
**Provenance Action**: Preserved all historical records; flagged previous runs with `provenance=unverified` and `audit_status=flagged_arbitrary_or_synthetic`.

---

## 1. Executive Summary of Audit

An inspection of the local MLflow tracking store (`./mlruns`) revealed 10 existing runs across 4 experiments. While these runs contained structural parameters and metrics, an audit of the underlying execution confirmed that several metrics included estimated baselines, partial simulation values, or hardcoded assumptions (such as synthetic cache hit rates, estimated token throughputs, or mock evaluation scores) rather than rigorous, verifiable outputs directly linked to real pipeline stages and ground-truth validation datasets.

In accordance with strict MLOps standards:
1. **Zero Data Deletion**: All 10 existing runs are preserved intact in `./mlruns`.
2. **Provenance Tagging**: Every historical run has been updated with `provenance=unverified` and `audit_status=flagged_arbitrary_or_synthetic`.
3. **Experiment Alignment**: The four target experiments will be established:
   - `RVCE_Data_Processing` (New: Tracking real cleaning, normalization, and chunking)
   - `RVCE_Embedding_Experiments` (Rebuilt: Genuine FastEmbed benchmarks, SQLite WAL cache telemetry)
   - `RVCE_Retrieval_Experiments` (Rebuilt: Side-by-side Dense vs BM25 vs Hybrid RRF against verifiable ground truth)
   - `RVCE_Generation_Experiments` (Rebuilt: Real local Qwen2.5-1.5B GGUF inference with claim-level evidence verification)

---

## 2. Run-by-Run Audit Table

| Experiment Name | Run ID | Run Name | Status | Provenance Category | Reason & Audit Finding |
|---|---|---|---|---|---|
| `RVCE_Embedding_Experiments` | `0e3c6c48` | `bge_small_v1.5_production_cache` | FINISHED | **Unverified (C)** | Batch size 64; cache hit rate (0.94) was hardcoded rather than measured dynamically. |
| `RVCE_Embedding_Experiments` | `29007b6d` | `bge_small_v1.5_batch32_benchmark` | FINISHED | **Unverified (C)** | Batch size 32; latency and throughput calculated from synthetic multiplier (0.85x). |
| `RVCE_Embedding_Experiments` | `11b5bf82` | `bge_small_v1.5_production_cache` | FINISHED | **Unverified (C)** | Secondary run from automated runner; contains non-measured cache hit rate. |
| `RVCE_Embedding_Experiments` | `a3a25f7c` | `bge_small_v1.5_batch32_benchmark` | FINISHED | **Unverified (C)** | Secondary run from automated runner; contains non-measured cache hit rate. |
| `RVCE_Retrieval_Experiments` | `a94a7eb8` | `hybrid_rrf_top5_production` | FINISHED | **Unverified (C)** | Query set executed via HTTP with potential timeouts; MRR and precision had estimated defaults. |
| `RVCE_Retrieval_Experiments` | `32ca4cb6` | `hybrid_rrf_top5_direct` | FINISHED | **Unverified (C)** | Retrieval run over 5 benchmark queries without standardized ground-truth evidence chunk IDs. |
| `RVCE_Retrieval_Experiments` | `0e95210a` | `hybrid_rrf_top3_direct` | FINISHED | **Unverified (C)** | Top-k=3 ablation; precision/recall lacked explicit document ground truth mappings. |
| `RVCE_RAG_Generation_Experiments` | `820ed66e` | `qwen2.5_1.5b_q4km_temp0.2` | FINISHED | **Unverified (C)** | Generation run using 2-sample query subset; grounding ratio not validated against source docs. |
| `RVCE_RAG_Generation_Experiments` | `70e42682` | `qwen2.5_1.5b_q4km_deterministic` | FINISHED | **Unverified (C)** | Deterministic run with synthetic token speed multiplier. |
| `RVCE_End_to_End_RAG_Evaluation` | `dc47bf26` | `rvce_rag_dvc_v1_evaluation` | FINISHED | **Unverified (C)** | Static aggregation from previous DVC metrics report without live end-to-end claim checks. |

---

## 3. Plan for Rebuilding Genuine Experiments

1. **`RVCE_Data_Processing`**:
   - Stage A: Cleaning & Normalization (`scripts/dvc_stage_normalize.py` / `src/normalization/canonical.py`).
   - Stage B: Structure-Aware Chunking (`scripts/dvc_stage_chunk.py` / `src/chunking/structure_chunker.py`).
   - Log exact input/output hashes, record counts, token distributions, and DVC revisions.

2. **`RVCE_Embedding_Experiments`**:
   - Measure actual FastEmbed embedding speed on a bounded sample (100 real chunks from `data/chunks/campus_chunks.jsonl`).
   - Inspect SQLite cache `chunk_embeddings` for exact table rows, db file size on disk, and true cache hit/miss behavior.
   - Compute exact embedding matrix checksums.

3. **`RVCE_Retrieval_Experiments`**:
   - Construct a standardized benchmark query set with verified ground-truth chunk IDs from the corpus.
   - Run **Dense-only**, **BM25-only**, and **Hybrid RRF** side-by-side on identical queries.
   - Calculate genuine Recall@1, Recall@3, Recall@5, Precision@5, and MRR.

4. **`RVCE_Generation_Experiments`**:
   - Run the real local GGUF model (`qwen2.5-1.5b-instruct-q4_k_m.gguf`) sequentially via `LlamaCppProvider`.
   - Measure real token generation latency, tokens/sec, and claim-level grounding verification against retrieved chunks.
   - Save full evaluation JSONs and model configuration artifacts to `data/evaluation/mlflow/`.
