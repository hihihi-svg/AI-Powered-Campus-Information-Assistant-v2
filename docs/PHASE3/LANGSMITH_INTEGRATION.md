# Phase 3: LangSmith Observability & Tracing Integration Guide
## AI-Powered Campus Information Assistant

**System:** RVCE Campus Information Assistant  
**Author:** Senior MLOps Engineer & RAG Observability Architect  
**Status:** Completed & Validated  
**Component:** Observability Layer (`src/monitoring/langsmith_tracer.py`)  

---

## 1. Overview & Architectural Principles

LangSmith observability has been integrated into the RVCE Campus Information Assistant to provide complete trace visibility across the entire multi-stage Retrieval-Augmented Generation (RAG) lifecycle.

### Core Architectural Decisions:
1. **Preserve Existing Architecture**: FastEmbed (`BAAI/bge-small-en-v1.5`), Qdrant embedded collection (`rvce_campus_knowledge`), BM25 sparse index, Exact Entity Matcher, Reciprocal Rank Fusion (RRF), Context Assembly, and local Qwen 2.5 1.5B GGUF via `llama.cpp` remain completely intact.
2. **Zero LangChain Migration**: Integration is achieved through the official lightweight `langsmith` Python SDK using custom instrumentation (`RunTree`), avoiding unnecessary LangChain abstractions or framework lock-in.
3. **Decoupled & Resilient**: Tracing is optional and controlled strictly by environment variables. If disabled (`LANGSMITH_TRACING=false`), or if network/API errors occur, the tracer silently no-ops with zero performance degradation or request failures.
4. **Strict Privacy by Default**: Campus documents include sensitive data (internal emails, student names, USNs). LangSmith never receives raw emails, query texts, phone numbers, passwords, assembled contexts, or raw answers. Only execution metadata, timing, counts, dimensions, and scores are logged.

---

## 2. Trace Hierarchy & Child Spans

Every user query generates a single root trace with 8 structured child spans:

```mermaid
flowchart TD
    Root["Root: RAG Query (Chain)<br/>[query_id, status_code, total_latency, is_grounded]"]
    
    S1["Child 1: Embedding (embedding)<br/>[model_name, dimensions, cache_hit, duration]"]
    S2["Child 2: Dense Retrieval (retriever)<br/>[collection, top_k, chunk_count, score_range]"]
    S3["Child 3: BM25 Retrieval (retriever)<br/>[top_k, candidate_count, duration]"]
    S4["Child 4: Exact Entity Matching (tool)<br/>[entity_types, matched_count, duration]"]
    S5["Child 5: RRF Fusion (tool)<br/>[k_const, candidates_before, results_after, weights]"]
    S6["Child 6: Context Assembly (tool)<br/>[docs_selected, chunks_selected, token_est, dropped_dups]"]
    S7["Child 7: LLM Generation (llm)<br/>[model_id, provider, temp, max_tokens, token_count]"]
    S8["Child 8: Citation Verification (tool)<br/>[citations_count, valid, invalid, precision, grounded]"]

    Root --> S1
    Root --> S2
    Root --> S3
    Root --> S4
    Root --> S5
    Root --> S6
    Root --> S7
    Root --> S8
```

---

## 3. Environment Configuration & Setup

### Environment Variables
Configure the following variables in `.env` (or via Docker Compose):

```bash
# --- LangSmith Observability ---
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_pt_xxxxxxxxxxxxxxxxxxxx
LANGSMITH_PROJECT=rvce-campus-assistant
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

### Fallback Behavior:
- When `LANGSMITH_TRACING=false` or `LANGSMITH_API_KEY` is omitted, tracing is deactivated automatically.
- No HTTP requests are made to LangSmith.
- Local inference latency is unaffected.

---

## 4. Viewing Traces in the LangSmith Dashboard

1. Log into your LangSmith account at [https://smith.langchain.com/](https://smith.langchain.com/).
2. Navigate to **Projects** in the left sidebar and select `rvce-campus-assistant`.
3. Select any run under **Runs** to view the hierarchical trace:
   - Click the root **RAG Query** run to view total latency and grounding status.
   - Expand the tree to view granular durations for **Embedding**, **Dense Retrieval**, **BM25 Retrieval**, **Context Assembly**, and **LLM Generation**.
   - Inspect the metadata panel for cache hit rates, candidate counts, and citation verification precision.

---

## 5. MLflow vs. LangSmith Division of Responsibilities

| Dimension | LangSmith | MLflow (Existing) |
| :--- | :--- | :--- |
| **Granularity** | Per-request execution traces & child spans | Batch/experiment-level runs and evaluations |
| **Focus** | Step-by-step latency, bottleneck diagnosis, RAG observability | Metric comparisons, parameter tracking, model artifacts |
| **Payloads** | Sanitized metadata per span (no PII) | Aggregated evaluation metrics, validation reports |
| **Storage** | LangSmith SaaS Cloud / Self-hosted instance | Local MLflow server (`http://localhost:5000`) |
| **Linkage** | Root trace metadata includes `mlflow_run_id` | Log LangSmith trace URLs in MLflow tags when relevant |
