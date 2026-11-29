# RVCE Campus Intelligence — Retrieval & RAG Pipeline Report

**Generated:** 2026-11-28T19:13:30+00:00

## 1. Architecture Overview

- **Dense Vector Search:** BAAI/bge-small-en-v1.5 via Qdrant
- **Sparse Keyword Search:** BM25 (Lucene-style IDF)
- **Exact Matcher:** RVCE Department & Academic Year matcher
- **Score Fusion:** Reciprocal Rank Fusion (RRF, k=60)
- **Thread Expansion:** Email thread & attachment co-occurrence

## 2. Benchmark Queries

| Query | Latency (ms) | Results | Top Match | Fusion Methods |
| :--- | :---: | :---: | :--- | :--- |
| What are the first year admission fees and tuition details for BE programs? | 128.46 | 5 | 6-DCET-ADMISSION-PROCESS-FEES-DETAILS-FOR-2ND-YEAR-B.E-2026-27.pdf (Page 1) | sparse_bm25 |
| Which companies hired CSE students with packages above 20 LPA in 2027? | 145.28 | 5 | Placement Offer: Applogic - AIML (Intern + FTE) | exact_entity |
| PhonePe software engineer technical interview rounds and coding problems | 80.99 | 5 | Placement Preparation & Company Profile: PhonePe | sparse_bm25 |
| RVCE fastrack examinations and registration circular timetable | 79.28 | 5 | Tentative Timetable for Theory Makeup Examinations. | sparse_bm25 |
| Google Classroom assignment deadlines and announcement submissions | 378.71 | 5 | FCPS Google Classroom | sparse_bm25 |

## 3. Context Assembly Validation

- **Target Model:** generic-8k
- **Evidence Token Budget:** 6882
- **Used Tokens:** 2791
- **Remaining Tokens:** 4091
- **Included Chunks:** 8
- **Budget Dropped Chunks:** 0
