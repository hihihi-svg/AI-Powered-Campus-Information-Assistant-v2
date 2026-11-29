# Ingestion Report

Generated: 2026-11-28T16:23:08+00:00

## Totals

| Metric | Value |
|---|---|
| pages_discovered | 10 |
| pages_extracted | 0 |
| documents_extracted | 4570 |
| pdf_pages_processed | 61 |
| emails_processed | 3696 |
| attachments_extracted | 2059 |
| placement_offers | 467 |
| lmpp_company_records | 392 |
| failed_records | 0 |
| warnings | 2 |
| limitations | 5 |

## Per-source status

| Source | Status | Key counts |
|---|---|---|
| website | BLOCKED | pages_discovered=0, pages_extracted=0, documents_linked=0 |
| lmpp | EXTRACTED | pages_discovered=7, records_extracted=392 |
| placements | EXTRACTED | pages_discovered=3, records_extracted=467, source_reported_total=467 |
| pdfs | EXTRACTED | documents_extracted=15, pages_processed=61, ocr_pages=61, pages_needing_review=0 |
| email | EXTRACTED | records_extracted=3696, attachments_extracted=2059, threads=3058 |

## Limitations (recorded, not bypassed)

- **website** — robots_or_access_block: robots.txt returned HTTP 403. Treated as an access restriction; crawl not performed and no block-evasion attempted. 
- **website** — no_website_content: No RVCE website content was obtainable. Supply browser-saved pages in data/raw/web/rvce_manual or re-run when access is permitted. 
- **lmpp** — login_required: Interview experiences / per-company detail require a signed-in account; not accessed. /api/experiences
- **lmpp** — login_required: Interview experiences / per-company detail require a signed-in account; not accessed. /api/leaderboard
- **lmpp** — login_required: Per-company detail (interview rounds, questions) requires sign-in; only the public company listing was extracted. /api/companies/{id}

## Failed records

- none

## Warnings

- **lmpp**: robots.txt Content-Signal: search=yes,ai-train=no,use=reference -> ai-train=no respected (no training); content used for retrieval reference only.
- **email**: parsed 3696 messages; user-stated expectation was ~3056
