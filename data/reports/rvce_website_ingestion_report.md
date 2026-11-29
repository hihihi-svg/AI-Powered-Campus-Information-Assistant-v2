# RVCE Website Ingestion & Canonical Normalization Report

**Ingestion Date:** 2026-11-29  
**Canonical File:** `data/canonical/campus_knowledge.jsonl`  
**Pre-Ingestion Backup:** `data/canonical/backups/campus_knowledge.pre_rvce_website.jsonl`  

---

## 1. Canonical Dataset Growth

| Metric | Before Ingestion | Added / New | After Ingestion |
|---|---|---|---|
| **Total Canonical Records** | **6,675** | **+180** | **6,855** |
| - Email messages (`email`) | 3,696 | 0 | 3,696 |
| - Email attachments (`email_attachment`) | 2,059 | 0 | 2,059 |
| - Placement offers (`placement_offers`) | 467 | 0 | 467 |
| - LMPP company profiles (`website_third_party`) | 392 | 0 | 392 |
| - PDF documents / pages (`pdf`) | 61 | +17 | 78 |
| - RVCE Official Website pages (`rvce_website`) | 0 | **+163** | **163** |

---

## 2. Provenance & Schema Adherence

All 180 new records strictly comply with the canonical 23-field schema (`REQUIRED_FIELDS` in `src/normalization/canonical.py`):
- `document_id`: Deterministic hash ID `doc_rvcesite_<sha256[:12]>` for webpages and `doc_pdf_<record_id>` for website PDFs.
- `source_id`: `src_rvce_web`
- `source_type`: `rvce_website` (webpages) / `pdf` (downloaded PDFs)
- `source_name`: `RVCE Official Website (saved pages)`
- `source_url`: Real canonical URL derived from `Snapshot-Content-Location` header (e.g. `https://rvce.edu.in/admissions/`)
- `source_authority`: `official`
- `content_hash`: Deterministic SHA-256 of cleaned content.
- `metadata`: Contains full breadcrumb headings, table counts, original file paths, crawl timestamps, and outbound PDF links.

---

## 3. Preservation & Idempotence

1. **Non-destructive Ingestion:** No existing canonical record from MBOX Takeout, email attachments, placement offers, or initial PDFs was modified, reordered, or deleted.
2. **Deterministic Re-run Safety:** Re-running ingestion inspects existing `document_id` entries and skips already-indexed records (`already_present_skipped = 180`), avoiding duplicate canonical entries.
