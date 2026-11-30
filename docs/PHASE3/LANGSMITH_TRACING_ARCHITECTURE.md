# Phase 3: LangSmith Tracing Architecture
## AI-Powered Campus Information Assistant

**Document:** `docs/PHASE3/LANGSMITH_TRACING_ARCHITECTURE.md`  
**Purpose:** Technical specification of span contexts, payload structures, lifecycle timing, and concurrency isolation.

---

## 1. Trace Hierarchy Design

The trace hierarchy mirrors the genuine Python execution lifecycle in `src/retrieval/hybrid.py`, `src/generation/generator.py`, and `src/api/app.py`.

```
RAG Query (Root Chain Span)
├── 1. Embedding (Embedding Span)
├── 2. Dense Retrieval (Retriever Span)
├── 3. BM25 Retrieval (Retriever Span)
├── 4. Exact Entity Matching (Tool Span)
├── 5. RRF Fusion (Tool Span)
├── 6. Context Assembly (Tool Span)
├── 7. LLM Generation (LLM Span)
└── 8. Citation Verification (Tool Span)
```

---

## 2. Span Specifications & Captured Metadata

### Root Trace: `RAG Query`
- **Type**: `chain`
- **Inputs**:
  - `query_id`: Unique UUID4 assigned at request arrival.
  - `query_category`: Detected category (if classified).
  - `retrieval_config`: Dict with `top_k`, `alpha`, filters.
- **Outputs**:
  - `query_id`: UUID4.
  - `status_code`: HTTP status (200, 429, 500).
  - `total_execution_seconds`: Elapsed wall-clock time from request ingress to response egress.
  - `retrieved_chunk_count`: Number of chunks returned to context.
  - `is_grounded`: Boolean flag indicating citation and evidence alignment.
  - `status`: `"success"` or `"error"`.
- **Metadata**:
  - `system`: `"rvce_campus_assistant"`.
  - `mlflow_run_id`: Active MLflow run ID if present.
  - `timestamp`: Epoch start timestamp.

### Child Span 1: `Embedding`
- **Type**: `embedding`
- **Trigger**: `HybridRetriever.retrieve()` -> `EmbeddingEngine.embed_text()`
- **Inputs**: `model_name` (`"BAAI/bge-small-en-v1.5"`).
- **Outputs**:
  - `embedding_dimensions`: 384.
  - `cache_hit`: Boolean (`True` if SQLite embedding cache was hit).
  - `duration_seconds`: Embedding calculation latency.
  - `success`: Boolean.

### Child Span 2: `Dense Retrieval`
- **Type**: `retriever`
- **Trigger**: `HybridRetriever.retrieve()` -> `QdrantVectorStore.search()`
- **Inputs**: `collection_name` (`"rvce_campus_knowledge"`), `top_k` (typically 10).
- **Outputs**:
  - `duration_seconds`: Vector search duration.
  - `retrieved_chunk_count`: Number of candidates retrieved from Qdrant.
  - `score_range`: Min and max cosine similarity scores of retrieved candidates.
  - `success`: Boolean.

### Child Span 3: `BM25 Retrieval`
- **Type**: `retriever`
- **Trigger**: `HybridRetriever.retrieve()` -> `BM25Retriever.query()`
- **Inputs**: `top_k`.
- **Outputs**:
  - `duration_seconds`: Inverted index query latency (~19ms).
  - `candidate_count`: Number of lexical matches found.
  - `success`: Boolean.

### Child Span 4: `Exact Entity Matching`
- **Type**: `tool`
- **Trigger**: `HybridRetriever.retrieve()` -> `ExactEntityMatcher.match()`
- **Inputs**: `detected_types` (`["department", "year", "company", "course"]`).
- **Outputs**:
  - `duration_seconds`: Scan duration over precomputed strings.
  - `matched_entities_count`: Count of matched entity occurrences.
  - `success`: Boolean.

### Child Span 5: `RRF Fusion`
- **Type**: `tool`
- **Trigger**: `HybridRetriever.retrieve()` -> `reciprocal_rank_fusion()`
- **Inputs**: `k_const` (60), `weights` (`[1.0, 1.0, 0.5]`).
- **Outputs**:
  - `duration_seconds`: Fusion calculation latency.
  - `candidates_before_fusion`: Total sum of candidates from dense, sparse, and entity lists.
  - `results_after_fusion`: Number of unique candidates after ranking merge.
  - `success`: Boolean.

### Child Span 6: `Context Assembly`
- **Type**: `tool`
- **Trigger**: `LLMAnswerGenerator.generate_answer()`
- **Inputs**: `doc_count`: Number of unique documents in context.
- **Outputs**:
  - `documents_selected`: Count of distinct source documents.
  - `chunks_selected`: Chunks kept in context.
  - `estimated_context_tokens`: Token estimate (~4 chars per word).
  - `duplicate_passages_removed`: Chunks dropped during deduplication.
  - `duration_seconds`: Assembly latency.
  - `success`: Boolean.

### Child Span 7: `LLM Generation`
- **Type**: `llm`
- **Trigger**: `LLMAnswerGenerator._call_llm()`
- **Inputs**: `model_id` (`"qwen2.5-1.5b-instruct-q4_k_m.gguf"`), `provider` (`"llama_cpp"`), `temperature` (0.1), `max_tokens` (512).
- **Outputs**:
  - `duration_seconds`: Generation latency.
  - `generated_token_count`: Estimated output tokens.
  - `stop_reason`: Model completion reason.
  - `fallback_used`: Boolean.
  - `success`: Boolean.

### Child Span 8: `Citation Verification`
- **Type**: `tool`
- **Trigger**: `LLMAnswerGenerator.verify_citations()`
- **Inputs**: `total_citations`: Total brackets detected.
- **Outputs**:
  - `total_citations`: Count of cited sources.
  - `valid_citations`: Citations confirmed in context.
  - `invalid_citations`: Hallucinated citation IDs.
  - `citation_precision`: Valid / Total.
  - `is_grounded`: Boolean evaluation outcome.
  - `duration_seconds`: Verification latency.
  - `success`: Boolean.

---

## 3. Concurrency & Context Isolation

- **Independent Object Instances**: Each request allocates an isolated `RAGTracer` instance with its own `query_id` UUID4. No global shared mutable state is used for span management.
- **Async & Thread Safety**: Spans are passed explicitly into synchronous pipeline methods (`retriever.retrieve(..., tracer=tracer)` and `generator.generate_answer(..., tracer=tracer)`), guaranteeing complete thread isolation even if multiple async tasks run concurrently.
