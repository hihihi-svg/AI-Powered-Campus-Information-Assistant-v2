# RVCE Website Extraction Report

**Extraction Date:** 2026-11-29  
**Source Directory:** `website pages`  
**Pipeline Module:** `src/extraction/mhtml_reader.py` & `src/extraction/rvce_site_extract.py`  

---

## 1. Inventory of Discovered Files

The input directory `website pages` contains **215 total files** with an aggregate size of **1,028.3 MB**:
- **MHTML Webpage Snapshots (`.mhtml`):** 213 files
- **PDF Documents (`.pdf`):** 2 files (`Anti-Ragging-RVCE2.pdf`, `Science-fourm1.pdf`)
- **Other Extensions:** 0

All 213 MHTML snapshots were captured via Chromium/Blink and preserve the original web provenance in the MIME header `Snapshot-Content-Location`.

---

## 2. Extraction & Parsing Results

- **Total MHTML Files Processed:** 213
- **Pages Successfully Extracted:** 213 (100% extraction success rate, 0 unreadable/corrupted files)
- **Extraction Failures:** 0
- **Empty / Discarded Pages:** 0
- **Tables Extracted:** 17 structured Markdown tables (e.g. detailed admissions quota document requirements, seat eligibility matrices)
- **Total Text Volume Extracted:** 432,185 characters across all unique pages

### PDF Extraction
- `Anti-Ragging-RVCE2.pdf` (312,377 bytes): 2 pages extracted successfully. Original source URL mapped via website footer reference (`https://rvce.edu.in/wp-content/uploads/2026/10/Anti-Ragging-RVCE2.pdf`).
- `Science-fourm1.pdf` (1,198,847 bytes): 15 pages extracted (text + tables) using PyMuPDF and pdfplumber.

---

## 3. Deduplication & Content Filtering

- **Unique URLs in Download:** 163 distinct URLs across 213 MHTML files.
- **Exact File Duplicates:** 50 files had identical SHA-256 content or identical URL & text hashes (e.g., duplicated browser saves like `About department - ece.mhtml` and duplicate civil engineering pages).
- **Duplicate Handling:** Exact duplicate copies were linked in metadata (`metadata.duplicate_files`) without generating redundant canonical records.
- **Dynamic Counter Quality Flag:** 11 departmental placement pages had dynamic counters rendered as `0` in the saved snapshot. These were prepended with an explicit extraction note:
  > `[Extraction note: the numeric counters on this saved page (e.g. number of offers, average/maximum salary) appear as 0 because dynamic counters were not populated in the saved snapshot. These zeros are NOT real statistics.]`

---

## 4. Category & Department Breakdown

### By Category
- **Departments:** 41
- **Facilities:** 23
- **Academics:** 20
- **Faculty:** 18
- **Research & Consulting:** 18
- **Placements & Training:** 16
- **Institutional & Governance:** 13
- **Student Life / Campus Diaries:** 10
- **Admissions:** 3
- **Student Services / Alumni:** 1

### By Department (8 pages per engineering department covering Home, About, Academics, Faculty, Facilities, Research, Placement, Campus Diaries)
- Computer Science and Engineering: 8
- Information Science and Engineering: 8
- Electronics and Communication Engineering: 8
- Electrical and Electronics Engineering: 8
- Mechanical Engineering: 8
- Civil Engineering: 8
- Biotechnology: 8
- Chemical Engineering: 8
- Aerospace Engineering: 8
- Artificial Intelligence and Machine Learning: 8
- Electronics and Telecommunication Engineering: 8
- Electronics and Instrumentation Engineering: 8
- Industrial Engineering and Management: 8
- Master of Computer Applications: 8
- Chemistry: 7
- Mathematics: 6
- Physics: 6
- Institutional / Main Campus: 32
