# Initial Repository and Data Audit for DVC Integration

**Project:** RVCE Campus Information Assistant  
**Date:** 2026-11-29  
**Auditor:** Senior MLOps Engineer  
**Git Repository:** Local Git repository initialized on branch `main`  
**Git Remote:** `origin` -> `https://github.com/hihihi-svg/AI-Powered-Campus-Information-Assistant-v2.git`

---

## 1. Executive Summary

The RVCE Campus Information Assistant is an operational hybrid RAG system combining fast local ONNX embeddings (`BAAI/bge-small-en-v1.5`), Qdrant vector database (10,009 indexed points), BM25 sparse search over 33,895 chunks, and local Qwen 2.5 1.5B GGUF model execution.

Prior to this task:
- DVC was **not installed** in `.venv` and **not initialized** in the repository.
- No `dvc.yaml`, `dvc.lock`, or `.dvc/` configuration existed.
- Git was recently initialized and tracked code, notebooks, test suites, reports, and small manifest/config files (216 files).
- Private raw data (MBOX 2.83 GB, extracted emails 54 MB, raw attachments 30 MB) and bulky crawled assets (`website pages/` 1.0 GB) were excluded via `.gitignore`.
- However, intermediate canonical datasets, chunk corpora, embedding caches, and vector stores were sitting untracked by any version control system.

---

## 2. Inventory of Datasets & Artifacts

| Category | Artifact Path | Size (MB) | Records / Count | Git Status | Privacy Classification | Proposed Tracking |
|---|---|---|---|---|---|---|
| **Raw MBOX** | `All mail Including Spam and Trash-002.mbox` | 2,898.60 MB | 1 MBOX archive | Untracked / Ignored | **Confidential / Private** | Local only (Never push to remote) |
| **Raw Web Scrapes** | `website pages/` (*.mhtml) | 1,028.34 MB | 215 MHTML files | Untracked / Ignored | Public | Local / DVC local remote |
| **Raw PDFs** | `pdfs/` & `data/raw/pdfs/` | 11.20 MB | 15 circulars | Tracked in Git | Public Campus Notice | Git / DVC |
| **Raw LMPP** | `data/raw/web/lmpp/` | 0.85 MB | 7 JSON/HTML files | Tracked in Git | Public | Git |
| **Raw Placements** | `data/raw/web/placements2027/` | 0.40 MB | 5 files | Tracked in Git | Public | Git |
| **Extracted Website**| `data/extracted/rvce_website/` | 1.34 MB | 163 pages, 17 pdf recs | Tracked in Git | Public | DVC / Git |
| **Extracted LMPP** | `data/extracted/lmpp_companies.jsonl` | 1.03 MB | 392 companies | Tracked in Git | Public | DVC |
| **Extracted Offers** | `data/extracted/placement_offers.jsonl` | 0.33 MB | 467 offers | Tracked in Git | Public | DVC |
| **Extracted PDFs** | `data/extracted/pdf_documents.jsonl` | 0.01 MB | 15 docs | Tracked in Git | Public | DVC |
| **Extracted Emails** | `data/extracted/emails.jsonl` | 54.31 MB | 3,696 emails | Untracked / Ignored | **Confidential / Private** | DVC (Local storage only) |
| **Extracted Atts** | `data/extracted/email_attachments.jsonl`| 30.83 MB | 2,059 attachments | Untracked / Ignored | **Confidential / Private** | DVC (Local storage only) |
| **Canonical Dataset**| `data/canonical/campus_knowledge.jsonl` | 50.07 MB | 6,855 records | Untracked / Ignored | Semi-private (emails+web) | DVC |
| **Chunk Corpus** | `data/chunks/campus_chunks.jsonl` | 86.34 MB | 33,895 chunks | Untracked / Ignored | Semi-private | DVC |
| **Context Graph** | `data/context/` | 4.67 MB | 3 JSON files | Untracked / Ignored | Non-sensitive metadata | DVC |
| **Embedding Cache** | `data/embeddings/cache/embedding_cache.db`| 16.72 MB | SQLite (7,890 hashes) | Untracked / Ignored | Embeddings only | DVC |
| **Qdrant DB** | `data/vector_store/qdrant/` | 54.76 MB | 10,009 vectors | Untracked / Ignored | Reconstructible from chunks | DVC snapshot / Regenerate |
| **LLM Model GGUF** | `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` | 1,065.56 MB | 1 model binary | Untracked / Ignored | Public Open Weights | External download / SHA256 pin |

---

## 3. Data Processing Scripts & Notebook Dependencies

The core pipeline is implemented across structured Python modules in `src/` and orchestrated across 6 notebooks / standalone CLI scripts:

1. **Ingestion (`src/ingestion/`):**
   - LMPP crawler (`lmpp.py`) -> `data/extracted/lmpp_companies.jsonl`
   - Placements crawler (`placements.py`) -> `data/extracted/placement_offers.jsonl`
   - PDF extractor (`src/pdf/extract.py`) -> `data/extracted/pdf_documents.jsonl`
   - Website extractor (`src/extraction/rvce_site_extract.py`) -> `data/extracted/rvce_website/`
   - MBOX parser (`src/email/mbox_parser.py`) -> `data/extracted/emails.jsonl`

2. **Normalization & Cleaning (`src/normalization/`, `src/cleaning/`):**
   - Combines web, pdf, placement, and email records into unified canonical schema:
     `data/canonical/campus_knowledge.jsonl` (6,855 canonical documents).

3. **Chunking (`src/chunking/`):**
   - Structure-aware chunking preserving tables, headers, and metadata tags:
     `data/chunks/campus_chunks.jsonl` (33,895 chunks).
   - Generates document relationships and context budget: `data/context/`.

4. **Embeddings & Vector Indexing (`src/embeddings/`):**
   - ONNX CPU fastembed (`BAAI/bge-small-en-v1.5`, 384 dims).
   - Disk-backed SQLite cache: `data/embeddings/cache/embedding_cache.db`.
   - Qdrant embedded collection: `data/vector_store/qdrant/` (10,009 points).

5. **Retrieval & RAG (`src/retrieval/`, `src/generation/`):**
   - Hybrid retriever combining Qdrant dense search, BM25 sparse search, and exact entity matching.
   - Evaluated via `scripts/test_end_to_end_rag.py` and `scripts/test_api_robustness.py`.

---

## 4. Risks & Preservation Mandates

1. **Vector Store Integrity:**
   `data/vector_store/qdrant/` has an active lock file and SQLite/segment directories that must not be corrupted or wiped. It is operational with 10,009 points.
2. **Local Model Preservation:**
   `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` (1.06 GB) is required by the active FastAPI server. It must not be deleted or moved.
3. **Student Data Privacy:**
   `All mail Including Spam and Trash-002.mbox`, `data/extracted/emails.jsonl`, and `data/extracted/email_attachments.jsonl` contain real student communication. No cloud remote may be configured for these files.
4. **Reproducibility Without Unnecessary Recomputation:**
   Embedding 33,895 chunks on CPU requires substantial time and memory. The DVC workflow must track the existing canonical datasets, chunk corpus, and embedding database hash without triggering redundant ONNX re-inference.

---

## 5. Proposed DVC Implementation Strategy

1. **Initialize DVC:**
   - Execute `dvc init --no-scm` or standard `dvc init` inside the Git repository.
   - Configure local DVC cache.
2. **Version Versioned Datasets:**
   - Track canonical data (`data/canonical/campus_knowledge.jsonl.dvc`).
   - Track chunks (`data/chunks/campus_chunks.jsonl.dvc`).
   - Track context graph (`data/context.dvc`).
   - Track embedding cache (`data/embeddings/cache/embedding_cache.db.dvc`).
3. **Reproducible Pipeline (`dvc.yaml`):**
   - Define discrete stages parameterized via `params.yaml`:
     - `normalize`: Ingested records -> canonical dataset
     - `chunk`: Canonical dataset -> chunk corpus + context graphs
     - `evaluate_retrieval`: Retrieval benchmarks -> `data/reports/dvc_metrics.json`
4. **Metrics Tracking:**
   - Expose dataset counts, chunk counts, vector dimensions, and retrieval performance via `data/reports/dvc_metrics.json`.
