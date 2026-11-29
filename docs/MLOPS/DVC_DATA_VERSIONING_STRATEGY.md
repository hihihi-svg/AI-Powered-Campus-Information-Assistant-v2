# DVC Data Versioning Strategy

**Project:** RVCE Campus Information Assistant  
**Version:** 1.0.0  
**Date:** 2026-11-29  
**Status:** Approved  
**Author:** MLOps Engineering Team  

---

## 1. Overview & Objectives

The RVCE Campus Information Assistant relies on heterogeneous information streams:
1. Public institutional website dumps (`rvce.edu.in`)
2. Structured placement spreadsheets and scraped portals (`lastminuteplacementprep.in`, `rvce-placements-2027.pages.dev`)
3. Official campus circulars and academic PDFs
4. Student email threads and circular attachments from Gmail (`.mbox`)

Because knowledge updates continuously (new placement records, revised fee circulars, faculty updates) and models are retrained/reevaluated, establishing strict dataset versioning and pipeline reproducibility is essential.

This strategy establishes:
- Strict segregation between **Git** (code, configuration, prompts, schemas, small manifests, reports) and **DVC** (large data files, chunk corpora, embedding matrices/caches, vector indices).
- Rigorous **privacy controls** ensuring private student correspondence from Gmail never leaves the local developer machine.
- A multi-stage reproducible pipeline (`dvc.yaml`) parameterized via `params.yaml`.

---

## 2. Artifact Classification Matrix

| Artifact / Path | Current Location | Storage & Versioning | Rationale | Upstream Dependencies | Privacy & Security Classification |
|---|---|---|---|---|---|
| **Raw MBOX Archive** | `All mail Including Spam and Trash-002.mbox` | **Local Storage Only** (Ignored by Git & DVC) | Contains 2.83 GB of personal Gmail communications. Must never be versioned to a public Git or remote bucket. | User Google Takeout Export | **Confidential / Strict Privacy** |
| **Raw Scraped Web MHTML** | `website pages/*.mhtml` | **Local Storage Only** (Ignored by Git & DVC) | 1.02 GB of browser-scraped archive files; raw source for extraction. | Web Downloader | Public |
| **Raw Academic PDFs** | `data/raw/pdfs/` | **Git** | 15 official college circulars (11.2 MB total). Lightweight and essential for repo self-containment. | College circulars | Public |
| **Raw Portal Scrapes (LMPP/Placements)** | `data/raw/web/` | **Git** | Lightweight JSON/HTML portal dumps (<2 MB). | Portal responses | Public |
| **Extracted Website Records** | `data/extracted/rvce_website/` | **Git & DVC** | Parsed text records (163 pages, 17 PDF records, 1.34 MB). | `website pages/` | Public |
| **Extracted Placement Records** | `data/extracted/placement_offers.jsonl` | **DVC** | Extracted offer records (467 offers, 0.33 MB). | `data/raw/web/placements2027/` | Public |
| **Extracted Company Records** | `data/extracted/lmpp_companies.jsonl` | **DVC** | Extracted company placement records (392 companies, 1.03 MB). | `data/raw/web/lmpp/` | Public |
| **Extracted PDF Documents** | `data/extracted/pdf_documents.jsonl` | **DVC** | Clean parsed text from academic circulars (15 docs, 0.01 MB). | `data/raw/pdfs/` | Public |
| **Extracted Emails & Attachments** | `data/extracted/emails.jsonl`, `email_attachments.jsonl` | **DVC (Local Cache Only)** | 54 MB email records, 30 MB attachments. Tracked by DVC pointer hashes locally. | MBOX Archive | **Confidential / Strict Privacy** |
| **Canonical Knowledge Base** | `data/canonical/campus_knowledge.jsonl` | **DVC** | 6,855 unified canonical records (50 MB). Single source of truth for chunking. | Extracted records | Semi-private (Web + Emails) |
| **Chunk Corpus** | `data/chunks/campus_chunks.jsonl` | **DVC** | 33,895 structure-aware chunks (86 MB). | Canonical dataset | Semi-private |
| **Context Graph** | `data/context/` | **DVC** | Document relationship and thread expansion graphs (4.6 MB). | Chunk corpus | Internal metadata |
| **Embedding Cache** | `data/embeddings/cache/embedding_cache.db` | **DVC** | SQLite cache mapping text hashes to 384-d float vectors (16.7 MB). | Chunks + BGE Model | Internal numerical weights |
| **Vector Database** | `data/vector_store/qdrant/` | **Regenerate / Local Snapshot** | Embedded local Qdrant HNSW vector index (54 MB). Contains OS locks and binary segments. Rebuilt from chunks + embedding cache in ~10 seconds. | Embedding cache + Chunks | Local search index |
| **GGUF Model Weights** | `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` | **External Model Card** (Ignored by Git/DVC) | 1.06 GB binary model weights. Kept external; documented via Hugging Face model card and SHA256 checksum. | Qwen Team / Hugging Face | Public weights |
| **Evaluation Reports & Metrics** | `data/reports/` | **Git** | Markdown and JSON evaluation benchmarks and audit logs. | Pipeline runs | Internal benchmarks |

---

## 3. Vector Database & Model Handling Strategy

### 3.1 Qdrant Vector Store
- **Nature:** Qdrant embedded mode stores SQLite metadata (`meta.json`), a directory lock (`.lock`), and memory-mapped HNSW segment trees (`collection/rvce_campus_knowledge`).
- **Reproducibility Guarantee:** Because `src/embeddings/cache.py` permanently caches every computed 384-dimensional embedding in SQLite (`data/embeddings/cache/embedding_cache.db`), the entire Qdrant vector database can be indexed from scratch in under 15 seconds without calling the embedding inference model.
- **Decision:** Track the SQLite embedding cache and chunk corpus in DVC. Do not track transient `.lock` files or binary segment fragments in DVC. Provide a lightweight rebuild utility `scripts/rebuild_vector_store.py`.

### 3.2 GGUF Model Management
- **Model:** `Qwen2.5-1.5B-Instruct-Q4_K_M.gguf`
- **File Size:** 1,117,356,800 bytes (~1.06 GB)
- **Source:** Official Qwen Hugging Face repository (`Qwen/Qwen2.5-1.5B-Instruct-GGUF`)
- **Management:** Managed as an external binary artifact via download script (`scripts/download_model.py`) with explicit SHA256 integrity verification.

---

## 4. Privacy & Compliance

1. **Zero Cloud Upload for Student Data:**
   - Under no circumstances shall `All mail Including Spam and Trash-002.mbox`, `emails.jsonl`, `email_attachments.jsonl`, or raw student circulars be pushed to a public or remote cloud bucket.
   - Any remote configured for DVC (e.g. S3, GCS, Azure, SSH) must be an authorized, encrypted private bucket or local file share.
2. **Local Anonymization:**
   - Data cleaning rules in `src/cleaning/text.py` sanitize personal contact numbers and email signatures before generating public reports.
