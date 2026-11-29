# RVCE Website Chunking & Vector Indexing Report

**Execution Date:** 2026-11-29  
**Chunk Corpus File:** `data/chunks/campus_chunks.jsonl`  
**Embedding Cache:** `data/embeddings/cache/embedding_cache.db` (SQLite)  
**Qdrant Vector Database:** `data/vector_store/qdrant` (Collection: `rvce_campus_knowledge`)  

---

## 1. Chunking Metrics

The existing structure-aware chunker (`src/chunking/structure_chunker.py`) was extended with a dedicated Markdown- and table-aware method `_chunk_website()`:
- Table context is preserved; table rows are never split across chunks without repeating headers.
- Hierarchical section paths (`stack: list[tuple[int, str]]`) are tracked and attached to chunk metadata (`metadata.section_headings`).

| Metric | Before Run | Added | After Run |
|---|---|---|---|
| **Total Chunks** | **33,576** | **+319** | **33,895** |
| - From website pages (`rvce_website`) | 0 | +300 | 300 |
| - From website PDFs (`pdf`) | 0 | +19 | 19 |

### Token Statistics (Tokenizer: `tiktoken` `cl100k_base`)
- **Target chunk size:** 450 tokens
- **Max chunk size budget:** 600 tokens
- **Mean token count:** 347.5 tokens
- **Min tokens:** 3 tokens (isolated graphical separator lines in raw PDF pages)
- **Max tokens:** 636 tokens (multi-row table block)
- **Chunks under 40 tokens:** 4
- **Chunks over 600 tokens:** 2

---

## 2. Embedding Cache & Qdrant Vector Indexing

Embeddings were generated locally using **FastEmbed** with model `BAAI/bge-small-en-v1.5` (384 dimensions, Cosine distance).

| Metric | Measured Value |
|---|---|
| **Candidate Chunks Submitted** | 319 |
| **New Embeddings Computed** | 318 |
| **Duplicate Content Hash Hits** | 1 |
| **SQLite Cache Entries Before** | 7,890 |
| **SQLite Cache Entries After** | 8,208 (+318) |
| **Qdrant Total Points Before** | **9,690** |
| **Qdrant Total Points After** | **10,009** |
| **New Points Upserted** | **+319** |
| **Failed Points / Mismatches** | **0** |

---

## 3. Retrievability & Integrity Verification

Every newly upserted website chunk was independently audited after insertion:
- **Direct Point Retrieval:** 319 / 319 points successfully retrieved by UUIDv5 (`verify_fetchable = 319`).
- **Vector Dimension & Validity:** All 319 vectors match 384 dimensions with 0 NaN or infinite values.
- **Payload Completeness:** 100% of points contain `document_id`, `chunk_id`, `source_type`, `source_url`, and `title`.
- **Top-1 Self-Retrieval Score:** 318 / 319 points retrieved themselves as Rank 1 when queried with their own vector embedding (`verify_self_hit_top1 = 318`).
