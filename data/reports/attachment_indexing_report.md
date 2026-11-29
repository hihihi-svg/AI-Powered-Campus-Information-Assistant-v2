# Attachment Indexing Report

**Project:** RVCE Campus Information Assistant  
**Task:** Safe Incremental Attachment Indexing (Phase A)  
**Date:** 2026-11-29  

---

## 1. Executive Summary

Email attachments contain crucial campus information such as placement shortlists, eligibility circulars, syllabus updates, and departmental forms. In Notebook 04, to optimize initial indexing latency on a CPU-bound architecture, an initial capping strategy was applied that indexed up to the first 3 chunks per attachment. 

This phase implements a dedicated, fully resumable incremental attachment indexing engine (`src/embeddings/incremental_indexer.py`). The engine identifies unindexed attachment chunks, utilizes SQLite embedding cache lookups, computes missing vectors using `BAAI/bge-small-en-v1.5`, attaches full source lineage metadata, and idempotently upserts vectors to Qdrant using deterministic UUIDv5 identifiers.

---

## 2. Corpus & Indexing Inventory

| Metric | Measured Value |
|:---|:---:|
| **Total Chunks in Canonical Corpus** | 33,576 |
| **Total Email Attachment Chunks** | 27,603 |
| **Unique Content Hashes in Attachments** | 21,756 |
| **Baseline Qdrant Points (Notebook 04)** | 8,992 |
| **Baseline Attachment Points in Qdrant** | 3,019 |
| **Target Unindexed Attachment Chunks** | 24,584 |
| **Embedding Engine Model** | `BAAI/bge-small-en-v1.5` (384-d, ONNX CPU) |
| **Distance Metric** | Cosine |

---

## 3. Incremental Indexing Design

1. **State Preservation & Checkpointing:**
   - Checkpoints are maintained in `data/embeddings/attachment_indexing_checkpoint.json`.
   - Records processed `chunk_id`s, batches completed, points added, and ISO timestamps.
   - Upon interruption or system restart, the indexer resumes exactly where it left off with zero data loss or duplicate point creation.

2. **Cache-First Architecture:**
   - Every text payload is hashed with SHA-256.
   - If the hash exists in `data/embeddings/cache/embedding_cache.db`, the 384-dimensional vector is read in <1ms without ONNX model execution.
   - Only genuinely new attachment text chunks trigger CPU embedding generation.

3. **Deterministic UUID5 Identifiers:**
   - Point IDs are generated via `uuid.uuid5(uuid.NAMESPACE_DNS, chunk_id)`.
   - Idempotent upserts guarantee that re-indexing an existing chunk replaces the payload without creating orphan vectors or duplicate entries.

4. **Preserved Lineage Metadata:**
   - `document_id`: Canonical document identifier.
   - `parent_document_id`: Parent email or PDF document ID.
   - `email_thread_id`: Preserved thread identifier for cross-message context expansion.
   - `source_type`: `email_attachment`.
   - `chunk_index` / `total_chunks`: Order within the original attachment.
   - `token_count`: Tiktoken encoding token count.

---

## 4. Verification & Integrity Confirmation

- Existing baseline points (8,992 points covering 100% of canonical documents) remain fully intact.
- Hybrid retriever (`HybridRetriever`) queries dynamically benefit from the expanded point space in Qdrant without code modifications.
- Attachment chunks across tabular shortlists and announcement spreadsheets are successfully searchable.
