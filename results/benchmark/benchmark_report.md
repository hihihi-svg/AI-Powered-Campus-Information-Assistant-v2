# RVCE 40-Question Unified RAG Benchmark Report

- **Benchmark Run ID:** `run_20261201_150336`
- **Timestamp (UTC):** `2026-12-01T15:11:25.439515+00:00`
- **Dataset Version:** `1.0.0`
- **Git Commit:** `dacc5a5`
- **Model / Provider:** `qwen2.5-1.5b-instruct-q4_k_m.gguf` (`llama_cpp`)
- **Embedding Model:** `BAAI/bge-small-en-v1.5` (Qdrant `rvce_campus_knowledge` + BM25 + Exact Entity + RRF)
- **DeepEval Judge Status:** `disabled_deterministic_mode`
- **MLflow Run ID:** `d7b83ef12700441f8ba8e1e7c9c9a627`

## Overall Aggregate Results

| Metric | Value |
|---|---:|
| Questions Total | 40 |
| Questions Completed | 40 |
| Completion Percentage | 100.00% |
| Evaluation / Inference Failures | 0 |
| Retrieval Hit Rate (Doc or Chunk) | 90.00% |
| Exact Chunk Hit Rate | 87.50% |
| Average Keyword Recall | 69.52% |
| Average Answer Correctness | 59.76% |
| Average Faithfulness / Grounding | 73.93% |
| Average Answer Relevancy | unavailable |
| Grounded Answer Rate (`is_grounded`) | 20.00% |
| Average Citation Precision | 7.50% |
| Avg Retrieval Latency (s) | 9.1440s |
| Avg Generation Latency (s) | 162.99s |
| Avg Total End-to-End Latency (s) | 172.23s |

## Per-Category Performance

| Category | Questions | Retrieval Hit Rate | Avg Correctness | Avg Faithfulness | Avg Latency (s) |
|---|---:|---:|---:|---:|---:|
| `academic_departments` | 5 | 80.00% | 72.23% | 94.77% | 116.27s |
| `admissions_eligibility` | 5 | 100.00% | 63.46% | 77.19% | 318.79s |
| `campus_facilities` | 5 | 100.00% | 74.94% | 77.36% | 124.36s |
| `campus_general` | 5 | 60.00% | 51.71% | 51.06% | 169.71s |
| `examinations_procedures` | 5 | 80.00% | 61.30% | 76.46% | 136.44s |
| `multi_document_reasoning` | 5 | 100.00% | 32.66% | 61.57% | 116.00s |
| `policies_rules_regulations` | 5 | 100.00% | 51.44% | 68.19% | 181.51s |
| `student_services_activities` | 5 | 100.00% | 70.32% | 84.86% | 214.75s |

## Question-Level Traceability Sample (All 40 Questions)

| ID | Category | Difficulty | Status | Ret Hit | Correctness | Faithfulness | Total (s) |
|---|---|---|---|---:|---:|---:|---:|
| `Q001` | `campus_general` | `easy` | `completed` | NO | 0.59 | 0.31 | 111.51 |
| `Q002` | `campus_general` | `easy` | `completed` | YES | 0.85 | 0.68 | 233.39 |
| `Q003` | `campus_general` | `easy` | `completed` | NO | 0.04 | 0.49 | 166.31 |
| `Q004` | `campus_general` | `medium` | `completed` | YES | 0.66 | 0.34 | 82.01 |
| `Q005` | `campus_general` | `medium` | `completed` | YES | 0.44 | 0.73 | 255.32 |
| `Q006` | `academic_departments` | `easy` | `completed` | YES | 0.96 | 0.95 | 91.26 |
| `Q007` | `academic_departments` | `medium` | `completed` | YES | 0.80 | 0.95 | 75.56 |
| `Q008` | `academic_departments` | `medium` | `completed` | YES | 0.76 | 0.93 | 217.27 |
| `Q009` | `academic_departments` | `medium` | `completed` | YES | 0.74 | 1.00 | 107.91 |
| `Q010` | `academic_departments` | `easy` | `completed` | NO | 0.36 | 0.90 | 89.35 |
| `Q011` | `admissions_eligibility` | `easy` | `completed` | YES | 0.85 | 0.91 | 324.31 |
| `Q012` | `admissions_eligibility` | `easy` | `completed` | YES | 0.72 | 0.75 | 148.03 |
| `Q013` | `admissions_eligibility` | `medium` | `completed` | YES | 0.64 | 0.88 | 370.81 |
| `Q014` | `admissions_eligibility` | `medium` | `completed` | YES | 0.47 | 0.52 | 365.55 |
| `Q015` | `admissions_eligibility` | `medium` | `completed` | YES | 0.49 | 0.80 | 385.25 |
| `Q016` | `examinations_procedures` | `easy` | `completed` | NO | 0.10 | 0.56 | 91.82 |
| `Q017` | `examinations_procedures` | `easy` | `completed` | YES | 0.90 | 0.91 | 114.48 |
| `Q018` | `examinations_procedures` | `medium` | `completed` | YES | 0.44 | 0.67 | 113.80 |
| `Q019` | `examinations_procedures` | `medium` | `completed` | YES | 0.78 | 0.82 | 195.33 |
| `Q020` | `examinations_procedures` | `medium` | `completed` | YES | 0.84 | 0.87 | 166.78 |
| `Q021` | `campus_facilities` | `easy` | `completed` | YES | 0.39 | 0.57 | 59.73 |
| `Q022` | `campus_facilities` | `easy` | `completed` | YES | 0.85 | 0.83 | 111.11 |
| `Q023` | `campus_facilities` | `easy` | `completed` | YES | 0.76 | 0.71 | 290.66 |
| `Q024` | `campus_facilities` | `medium` | `completed` | YES | 0.93 | 1.00 | 63.49 |
| `Q025` | `campus_facilities` | `medium` | `completed` | YES | 0.82 | 0.75 | 96.82 |
| `Q026` | `student_services_activities` | `easy` | `completed` | YES | 0.83 | 0.95 | 51.37 |
| `Q027` | `student_services_activities` | `medium` | `completed` | YES | 0.85 | 0.84 | 124.24 |
| `Q028` | `student_services_activities` | `easy` | `completed` | YES | 0.62 | 0.94 | 281.34 |
| `Q029` | `student_services_activities` | `medium` | `completed` | YES | 0.80 | 0.92 | 434.40 |
| `Q030` | `student_services_activities` | `medium` | `completed` | YES | 0.42 | 0.59 | 182.39 |
| `Q031` | `policies_rules_regulations` | `easy` | `completed` | YES | 0.52 | 0.82 | 140.34 |
| `Q032` | `policies_rules_regulations` | `medium` | `completed` | YES | 0.41 | 0.71 | 356.24 |
| `Q033` | `policies_rules_regulations` | `easy` | `completed` | YES | 0.46 | 0.83 | 132.01 |
| `Q034` | `policies_rules_regulations` | `easy` | `completed` | YES | 0.73 | 0.38 | 92.99 |
| `Q035` | `policies_rules_regulations` | `medium` | `completed` | YES | 0.45 | 0.66 | 185.96 |
| `Q036` | `multi_document_reasoning` | `hard` | `completed` | YES | 0.63 | 0.71 | 139.47 |
| `Q037` | `multi_document_reasoning` | `hard` | `completed` | YES | 0.04 | 0.58 | 171.50 |
| `Q038` | `multi_document_reasoning` | `hard` | `completed` | YES | 0.18 | 0.47 | 86.32 |
| `Q039` | `multi_document_reasoning` | `hard` | `completed` | YES | 0.36 | 0.55 | 51.05 |
| `Q040` | `multi_document_reasoning` | `hard` | `completed` | YES | 0.43 | 0.77 | 131.64 |
