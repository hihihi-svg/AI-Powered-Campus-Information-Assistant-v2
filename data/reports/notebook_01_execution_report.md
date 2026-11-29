# Notebook 01 — Execution Report

- Executed top-to-bottom in a fresh `campus-rag` kernel (`scripts/run_notebook.py`), outputs saved in `notebooks/01_data_ingestion.ipynb`. No exceptions.
- Independent tests (`pytest`, `tests/test_ingestion.py`): **15 passed, 0 skipped, 0 failed**.

| Source | Status | Result |
|---|---|---|
| RVCE website | **BLOCKED** | `robots.txt` returned HTTP 403. Crawl not performed, no evasion. 0 pages. |
| Last Minute Placement Prep | Extracted (partial) | 392 company records from the public API. Interview experiences and per-company detail are login-gated (HTTP 401) and not accessed. |
| RVCE Placements 2027 | Extracted | 467 offers, equal to the site's own `site_state` total, each row preserved individually. |
| PDFs | Extracted | 15 documents, 61 pages, all pages have a status; 0 flagged for review. |
| MBOX | Extracted | 3,696 messages, 2,059 attachments, 3,058 threads. MBOX SHA-256 unchanged. |

## Open items
1. RVCE website: needs your decision (see the summary message).
2. MBOX has 3,696 messages vs ~3,056 expected. The independent separator scan also finds 3,696, so this is a real count (the "All mail incl. Spam and Trash" export), not a parser error.
3. OCR was attempted on all 61 PDF pages; native text is also kept, and the best source is recorded per page in `text_source`.
4. The MBOX was read in place from the project root (a hard link into `data/raw/email/` was denied). It was not copied or modified.
