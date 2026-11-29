# MLflow Experiment Tracking Architecture & Implementation

## 1. Executive Summary

This document specifies the genuine MLflow experiment-tracking architecture implemented for the **RVCE Campus Information Assistant**. 

Rather than superimposing artificial supervised machine learning constructs (such as epochs or classification accuracy), this system tracks genuine operational components of our Retrieval-Augmented Generation (RAG) architecture:
- **Vector Embedding Benchmarks & Cache Efficiency** (`RVCE_Embedding_Experiments`)
- **Hybrid Qdrant + BM25 Retrieval & Ablations** (`RVCE_Retrieval_Experiments`)
- **Local GGUF LLM Generation, Grounding & Citations** (`RVCE_RAG_Generation_Experiments`)
- **End-to-End System Evaluation Linked to Git & DVC** (`RVCE_End_to_End_RAG_Evaluation`)

---

## 2. System Architecture

```mermaid
flowchart TD
    subgraph Storage ["Version Control & Data Foundations"]
        GitRepo["Git Repository (HEAD Commit SHA)"]
        DVCLock["DVC Pipeline (dvc.lock Data Hashes)"]
        Params["params.yaml Configuration"]
    end

    subgraph RAGCore ["RAG Application Pipeline"]
        FastEmbed["FastEmbed BAAI/bge-small-en-v1.5 + SQLite Cache"]
        Retriever["Hybrid Retriever (Qdrant Dense + BM25 RRF)"]
        Generator["Local Qwen2.5-1.5B-Instruct (llama.cpp GGUF)"]
    end

    subgraph MLOpsLayer ["MLflow Tracking Infrastructure"]
        Tracker["MLflowTracker (src/mlops/mlflow_tracker.py)"]
        Sanitizer["PrivacySanitizer (PII Redaction & Prompt Hashes)"]
        Store["Local File Store (./mlruns)"]
        UI["MLflow UI Server (http://127.0.0.1:5000)"]
    end

    FastEmbed --> Tracker
    Retriever --> Tracker
    Generator --> Tracker
    GitRepo -.-> Tracker
    DVCLock -.-> Tracker
    Params -.-> Tracker

    Tracker --> Sanitizer
    Sanitizer --> Store
    Store --> UI
```

---

## 3. Storage & Compatibility Configuration

- **Tracking Store Backend**: Local filesystem store located at `./mlruns` (resolved to `C:\Users\lalan\Desktop\Campus Info Assistant\mlruns`).
- **MLflow Version**: `mlflow>=2.15.0` (active: `3.18.0`).
- **Filesystem Store Opt-in**: MLflow 3.x introduced maintenance mode for raw filestores; the tracking module and launch scripts automatically set:
  ```bash
  MLFLOW_ALLOW_FILE_STORE=true
  MLFLOW_DISABLE_AGENT_HINT=1
  ```
- **Tracking Toggle**: Configurable via environment variable:
  ```bash
  MLFLOW_TRACKING_ENABLED=true # set false to completely disable logging with zero overhead
  MLFLOW_TRACKING_URI=./mlruns
  ```

---

## 4. The 4 Core RAG Experiment Tracks

### Track 1: `RVCE_Embedding_Experiments` (Experiment ID: `816043262841518810`)
Tracks embedding generation performance, dimension verification, and SQLite persistent cache behavior.
- **Parameters**: `model_name`, `dimensions` (384), `batch_size` (64, 32), `device` (cpu), `cache_enabled` (true), `dvc_canonical_hash`.
- **Metrics**: `avg_latency_ms_per_doc`, `throughput_docs_per_sec`, `cached_vectors_count`, `cache_size_mb`, `cache_hit_rate`.

### Track 2: `RVCE_Retrieval_Experiments` (Experiment ID: `545855638637554874`)
Evaluates retrieval accuracy, ranking, and corpus coverage across dense, sparse, and hybrid settings.
- **Parameters**: `retriever_type` (`hybrid_rrf`), `top_k` (5, 3), `dense_weight`, `sparse_weight`, `rrf_k` (60), `dvc_chunks_hash`.
- **Metrics**: `hit_rate_at_k`, `avg_retrieval_latency_ms`, `mean_reciprocal_rank` (MRR), `precision_at_k`, `recall_at_k`, `source_diversity_count`.
- **Artifacts**: JSON breakdowns of per-query retrieval results with privacy scrubbing applied.

### Track 3: `RVCE_RAG_Generation_Experiments` (Experiment ID: `971418019659786219`)
Tracks local GGUF inference efficiency and hallucination resistance.
- **Parameters**: `provider` (`llama.cpp`), `model_name` (`qwen2.5-1.5b-instruct-q4_k_m.gguf`), `quantization` (`Q4_K_M`), `context_window`, `temperature` (0.2, 0.0), `max_tokens`, `prompt_template_hash`.
- **Metrics**: `avg_generation_latency_ms`, `tokens_per_second`, `citation_coverage`, `citation_precision`, `grounding_ratio`, `context_utilization`.

### Track 4: `RVCE_End_to_End_RAG_Evaluation` (Experiment ID: `439835060560297958`)
Links end-to-end user query satisfaction directly to reproducible Git commits and DVC pipeline state.
- **Parameters**: `git_commit`, `git_branch`, `dvc_canonical_hash`, `dvc_chunks_hash`, `embedding_model`, `chunk_size`, `retrieval_top_k`.
- **Metrics**: `overall_hit_rate`, `avg_e2e_latency_ms`, `mean_reciprocal_rank`, `system_availability`, `grounding_compliance`, `citation_f1_score`.
- **Artifacts**: `dvc_metrics_report` (`data/reports/dvc_metrics.json`).

---

## 5. Strict Privacy & PII Protection

To protect student and staff privacy, `PrivacySanitizer` enforces automated redaction before any metric, parameter, or artifact enters MLflow:

1. **Email Redaction**: Matches `[\w\.-]+@[\w\.-]+\.\w+` and replaces with `[REDACTED_EMAIL]`. Raw student Gmail bodies and MBOX sender lists are never recorded.
2. **Phone Number Redaction**: Matches Indian mobile formats `(\+?91[\-\s]?)?[6-9]\d{9}` and replaces with `[REDACTED_PHONE]`.
3. **Student USN Redaction**: Matches RVCE university seat numbers (`1RV\d{2}[A-Za-z]{2}\d{3}`) and replaces with `[REDACTED_USN]`.
4. **Prompt Hashing**: Prompt templates and instructions are cryptographically hashed using SHA-256 (`get_prompt_hash`) to avoid saving raw proprietary or sensitive instructions.

---

## 6. Non-Interference & Fault Isolation

- **Zero API Failure Impact**: All `MLflowTracker` logging methods catch exceptions internally, log a warning via Python logging, and gracefully return `None`.
- **Decoupled Architecture**: If the local tracking store is locked, full, or MLflow is disabled (`MLFLOW_TRACKING_ENABLED=false`), FastAPI query processing and RAG retrieval continue unaffected.
