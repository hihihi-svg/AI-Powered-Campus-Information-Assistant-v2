# DVC Implementation & Pipeline Audit Report

**Project:** RVCE Campus Information Assistant  
**Date:** 2026-11-29  
**Engineer:** MLOps Engineering Team  
**Status:** Complete & Validated  

---

## 1. Executive Summary

A reproducible, verifiable, and secure Data Version Control (DVC) workflow has been successfully implemented and audited in the RVCE Campus Information Assistant repository.

The pipeline integrates with the existing hybrid RAG architecture (Qdrant + FastEmbed + BM25 + Qwen 2.5 1.5B GGUF) without modifying model weights, regenerating embeddings unnecessarily, or exposing confidential student email records.

---

## 2. Key Artifacts Implemented

1. **DVC Infrastructure:**
   - `.dvc/` configuration initialized with anonymous usage analytics disabled.
   - `.dvcignore` isolating python caches, `.env`, models, and raw MBOX archives.
   - `.gitignore` updated to track `.dvc` pointer files while ignoring untracked bulk datasets.
   - `run_python.bat` cross-platform virtualenv runner ensuring seamless PowerShell/CMD stage invocation.

2. **DVC Pipeline (`dvc.yaml` & `dvc.lock`):**
   - Stage `normalize`: Consolidates extracted placements, companies, website pages, and email records into `data/canonical/campus_knowledge.jsonl`.
   - Stage `chunk`: Executes structure-aware chunking yielding `data/chunks/campus_chunks.jsonl` and context graph metadata in `data/context/`.
   - Stage `evaluate_retrieval`: Runs 5 standardized campus benchmark queries against Qdrant (10,009 points) and BM25, writing quantitative metrics to `data/reports/dvc_metrics.json`.

3. **Hyperparameters (`params.yaml`):**
   - Normalization thresholds (`min_text_length`).
   - Chunking boundaries (`target_chunk_size: 800`, `chunk_overlap: 100`).
   - Embedding configuration (`dimensions: 384`, `model: BAAI/bge-small-en-v1.5`).
   - Hybrid retrieval weights (`top_k: 5`, `dense_weight: 0.5`, `sparse_weight: 0.5`, `rrf_k: 60`).

4. **Tracked Artifacts:**
   - `data/embeddings/cache/embedding_cache.db.dvc`: Hash-tracks the 7,890 precomputed embedding cache database (16.72 MB).
   - `dvc.lock`: Hash-tracks all intermediate datasets, stage dependencies, and metrics.

5. **Documentation & Strategy Guides:**
   - `docs/MLOPS/DVC_DATA_VERSIONING_STRATEGY.md`
   - `docs/MLOPS/DVC_WORKFLOW_GUIDE.md`
   - `data/reports/dvc_initial_audit.md`
   - `data/reports/dvc_metrics.json`

---

## 3. Pipeline DAG

```
    +-----------+      
    | normalize |      
    +-----------+      
           *           
           *           
           *           
      +-------+        
      | chunk |        
      +-------+        
           *           
           *           
           *           
+--------------------+ 
| evaluate_retrieval | 
+--------------------+ 
```

---

## 4. Quantitative Metrics (`dvc metrics show`)

```json
{
  "pipeline": {
    "canonical_documents": 6557,
    "total_chunks": 21196,
    "qdrant_points": 10009,
    "embedding_dimensions": 384,
    "embedding_model": "BAAI/bge-small-en-v1.5"
  },
  "retrieval": {
    "benchmark_queries": 5,
    "top_k": 5,
    "hit_rate_at_k": 1.0,
    "average_latency_seconds": 0.261
  }
}
```

---

## 5. Privacy & Storage Audit

- **MBOX Archive (`All mail Including Spam and Trash-002.mbox`):** 2.83 GB private student mail remains strictly local; ignored by Git and `.dvcignore`.
- **Extracted Emails (`emails.jsonl`, `email_attachments.jsonl`):** Excluded from Git. Processed locally into canonical records.
- **Model Binaries (`models/qwen2.5-1.5b-instruct-q4_k_m.gguf`):** 1.06 GB model weights preserved untouched and ignored by Git/DVC.
- **Qdrant DB (`data/vector_store/qdrant/`):** 10,009 vectors intact. Live query test returned HTTP 200 with grounded response.
- **Remote Configuration:** Zero remote storages configured. No data uploaded anywhere.

---

## 6. End-to-End System Verification

1. **DVC Status:**
   - `dvc status` reports: `Data and pipelines are up to date.`
2. **FastAPI Health:**
   - `GET /health` -> `HTTP 200` (`status: healthy`, `model_loaded: true`, `qdrant_points: 10009`).
3. **POST /query Live Test:**
   - Query: `"Who is the principal of RVCE?"`
   - Status: `HTTP 200`
   - Answer: `"The principal of RVCE is Dr. K.N. Subramanya..."`
   - Latency: ~0.26s retrieval.
