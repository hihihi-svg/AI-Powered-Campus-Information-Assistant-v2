# Dataset Provenance & Source Verification — Unified 40-Question RVCE Benchmark

**Project:** AI-Powered Campus Information Assistant (RV College of Engineering, Bengaluru)  
**Dataset Version:** `1.0.0`  
**Canonical Artifacts:**
- `data/benchmark/benchmark_40.csv`
- `data/benchmark/benchmark_40.json`
- `data/drift/baseline_queries.csv`
- `data/drift/normal_replay_queries.csv`
- `data/drift/shifted_queries.csv`
- Builder & programmatic verifier: `scripts/build_benchmark_40.py`

---

## 1. Ground-Truth Corpus Lineage

All 40 benchmark questions and their verified reference answers are constructed **exclusively** from the authoritative local campus corpus already indexed by the existing RAG pipeline:

- **Chunk Store:** `data/chunks/campus_chunks.jsonl` (21,196 structure-aware chunks across official RVCE website pages, institutional PDF circulars, placement records, and notices).
- **Vector Database:** Local Qdrant collection `rvce_campus_knowledge` (10,009 indexed points).
- **Embedding Model:** `BAAI/bge-small-en-v1.5` via FastEmbed with SQLite embedding cache (`data/embeddings/cache/embedding_cache.db`).
- **Source Selection Policy:** To guarantee zero personal-email PII exposure and maximum institutional authority, every benchmark question is anchored strictly to **official public RVCE web pages** (`source_type: rvce_website`) and **official RVCE institutional PDFs** (`source_type: pdf`, including admission fee circulars, academic fee circulars, and the official Anti-Ragging Policy PDF).

---

## 2. Category Balance & Structural Schema

The dataset contains **exactly 40 unique questions** (`Q001`–`Q040`) balanced evenly with **5 questions across each of 8 campus domains**:

| Category Key | Description | Count | Question IDs |
|---|---|---:|---|
| `campus_general` | Leadership, official address, working hours, transport access, research highlights | 5 | Q001–Q005 |
| `academic_departments` | CSE, AI/ML, ISE, MCA, and ECE founding years, programmes, intakes, accreditations | 5 | Q006–Q010 |
| `admissions_eligibility` | 4-year B.E. GM/SC-ST/OBC eligibility, JEE/entrance FAQ, DCET lateral entry, MQ fees, KEA verification | 5 | Q011–Q015 |
| `examinations_procedures` | CoE/Deputy CoE contacts, CIE/SEE circulars, SAP portal & late fees, fee-extension exam rules, Ph.D. structure | 5 | Q016–Q020 |
| `campus_facilities` | 1963 Library, Cafe Mingos food court, Sports & Gymnatorium, Hostel rules, Placement Office rooms | 5 | Q021–Q025 |
| `student_services_activities` | IEEE RVCE, NCC (6 Karnataka Battalion), NSS motto & objectives, CAT clubs & Kannada Sangha, Soft Skill Training & Scholarships | 5 | Q026–Q030 |
| `policies_rules_regulations` | Anti-Ragging online undertakings, legal & institutional penalties, NAAC/UGC/VTU approvals, Statutory Committees, Policies & Documents | 5 | Q031–Q035 |
| `multi_document_reasoning` | Cross-document questions combining 2–3 authoritative chunks (Placement contacts + rooms, KEA vs COMED-K fees, Hostel + Bus logistics, CSE vs Aerospace + HODs, DD beneficiaries + Dean-Academics) | 5 | Q036–Q040 |

### Required Schema (12 Fields)

| Column | Description |
|---|---|
| `question_id` | Stable identifier (`Q001`–`Q040`) |
| `category` | One of the 8 balanced domain keys above |
| `question` | Clear, self-contained natural-language campus question |
| `reference_answer` | Ground-truth answer verified directly against the cited source chunks |
| `expected_keywords` | Key factual entities/values checked during deterministic correctness scoring (semicolon-separated in CSV, array in JSON) |
| `source_document` | Official RVCE webpage title/URL or institutional PDF filename |
| `source_chunk_ids` | Exact `chunk_id`(s) from `data/chunks/campus_chunks.jsonl` |
| `source_excerpt` | Short verbatim substring extracted programmatically from the referenced chunk(s) |
| `difficulty` | `easy`, `medium`, or `hard` |
| `answer_type` | `factual`, `procedural`, `eligibility`, `list`, or `multi_hop` |
| `verification_status` | `verified` (asserted programmatically during build and pytest) |
| `dataset_version` | Semantic dataset version (`1.0.0`) |

---

## 3. Programmatic Source Verification & Provenance Controls

During dataset construction (`scripts/build_benchmark_40.py`) and automated testing (`tests/test_benchmark_and_drift.py`):

1. **Zero Fabrication Enforcement:** Every `source_chunk_id` is looked up in `data/chunks/campus_chunks.jsonl`; any missing chunk raises an immediate `ValueError`.
2. **Verbatim Excerpt Extraction:** Every `source_excerpt` is extracted directly from the referenced chunk's text around a verified anchor phrase and re-checked in pytest (`test_04_source_references_map_to_real_corpus_chunks`).
3. **Deduplication Check:** Exact normalized uniqueness is enforced across all 40 `question_id` values and all 40 question texts.
4. **CSV / JSON Parity:** `benchmark_40.csv` and `benchmark_40.json` are emitted from the same verified in-memory records and cross-checked field-by-field in `test_05_csv_and_json_datasets_are_consistent`.

---

## 4. Synthetic Shifted Query Provenance (`data/drift/shifted_queries.csv`)

For Phase C of the controlled River drift pipeline, 40 synthetic shifted queries (`SQ001`–`SQ040`) were authored **strictly inside the same RVCE campus knowledge domain** using facts present in the indexed corpus, with explicit provenance metadata:

- `traffic_type = "drift_simulation"`
- `is_synthetic = "true"`
- `source_question_id = "SYNTHETIC_DOMAIN_SHIFT"`
- `shift_type` describing the structural shift (e.g., `long_multi_part_fee_comparison`, `long_multi_department_comparison`, `long_multi_part_statutory_compliance`)

This guarantees clean separation between verified benchmark queries (`is_synthetic = false`) and controlled drift simulation inputs (`is_synthetic = true`) across all CSV files, logs, and reports.
