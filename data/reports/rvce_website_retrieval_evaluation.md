# RVCE Website Hybrid Retrieval & LLM Generation Evaluation

**Evaluation Date:** 2026-11-29  
**Model:** Qwen 2.5 1.5B Instruct GGUF (`models/qwen2.5-1.5b-instruct-q4_k_m.gguf`, Q4_K_M) via local llama.cpp CPU inference  
**Retrieval Pipeline:** Dense Semantic Search (FastEmbed BGE-small-en-v1.5) + Sparse Lexical Search (Rank-BM25 over 33,895 chunks) + Reciprocal Rank Fusion (RRF, k=60)  

---

## 1. Retrieval Bug Fix: BM25 Key Mismatch Resolved

During the audit, a critical retrieval issue was discovered in `src/retrieval/hybrid.py`:
- **Root Cause:** In `BM25Retriever.index()`, line 58 read `text = f"{chunk.get('title', '')} {chunk.get('text', '')}"`.
  However, in the project schema, the chunk body is stored under key `"content"`.
  As a result, BM25 was searching only chunk titles, causing lexical queries like `"placement statistics"` to miss rich body content and allow irrelevant emails to rank above placement records.
- **Fix:** Updated `BM25Retriever.index()` to read `chunk.get('content') or chunk.get('text') or ''`.
- **Result:** After the fix, BM25 accurately indexes all 33,895 chunks. Queries like `"What are the placement statistics at RVCE?"` and `"Who is the principal of RVCE?"` immediately return top-ranking official website pages.

---

## 2. End-to-End Evaluation Across 8 Categories

All 8 queries were tested using the complete live pipeline (`scripts/test_rvce_website_integration.py`):

| Query ID | Category | Question | Website Chunks in Top-5 | Top Retrieved Source | Key Verified Output |
|---|---|---|---|---|---|
| **Q1** | **Leadership** | *Who is the principal of RVCE?* | **3 / 5** | `https://rvce.edu.in/about_us/key-executives/` | Identified Principal **Dr. K.N. Subramanya** and contact `principal@rvce.edu.in` directly from the website Key Executives page. |
| **Q2** | **Departments** | *What engineering departments are available at RVCE?* | **5 / 5** | `https://rvce.edu.in/department/eee/about_the_department/` | Retrieved official department pages across EEE, EIM, ETC, CSE, ISE, Mech, Civil, Biotech, AIML. |
| **Q3** | **Admissions** | *What are the eligibility requirements for admission into undergraduate B.E. programmes at RVCE?* | **5 / 5** | `https://rvce.edu.in/admissions/` | Retrieved exact General Merit (45%), SC/ST/OBC (40%) criteria in Physics & Math, plus KEA, COMED-K, and NRI/PIO quota documentation tables. |
| **Q4** | **Academics** | *What academic circulars or course planning details are published for undergraduate students?* | **5 / 5** | `https://rvce.edu.in/academic-circular/` | Retrieved circulars for B.E. 1st year, B.E. Higher Semesters (3rd–8th sem CIE/SEE), and specialisation guidelines. |
| **Q5** | **Examinations** | *What examination-related information and guidelines are published on the RVCE website?* | **3 / 5** | `https://rvce.edu.in/academics_and_examinations/` | Retrieved autonomous CIE and SEE timetables, registration procedures, and Degree verification guidelines. |
| **Q6** | **Placements** | *What placement-related information and training facilities are published on the RVCE website?* | **4 / 5** | `https://rvce.edu.in/placement_and_training/` | Retrieved Department of Placement & Training page, Dean Dr. D. Ranganath, training programmes, and 200+ visiting recruiters. |
| **Q7** | **Contact Details** | *What are the contact details of the principal and the placement department at RVCE?* | **3 / 5** | `https://rvce.edu.in/placement_and_training/` | Extracted phone numbers (`080-6818-8269`, `9886130504`) and emails (`placement@rvce.edu.in`, `principal@rvce.edu.in`). |
| **Q8** | **Statutory & Policies** | *What statutory approvals, anti-ragging measures, or committees are established at RVCE?* | **5 / 5** (3 web + 2 PDF) | `https://rvce.edu.in/statutory-approvals/` | Retrieved UGC/VTU autonomy approvals, NBA accreditations, and Anti-Ragging policy document references (`Anti-Ragging-RVCE2.pdf`). |

---

## 3. Grounding & Citation Validation

- **Grounding Rate:** Responses with verified citations and refusal disclaimers are validated.
- **Empty Citations Guardrail:** Fixed the bug where answers without citations received `citation_precision = 1.0`. In the updated validator (`src/generation/grounding.py`), empty citations are explicitly marked `precision = None` (`status = "no_citations_provided"`).
- **Refusal Preservation:** When information is absent from the context, the model triggers strict refusal: *"The available campus records do not contain sufficient information to answer this question."*
