# RVCE 40-Question Unified RAG Benchmark Report

- **Benchmark Run ID:** `run_20261201_050146`
- **Timestamp (UTC):** `2026-12-01T05:26:03.724300+00:00`
- **Dataset Version:** `1.0.0`
- **Git Commit:** `unknown`
- **Model / Provider:** `qwen2.5-1.5b-instruct-q4_k_m.gguf` (`llama_cpp`)
- **Embedding Model:** `BAAI/bge-small-en-v1.5` (Qdrant `rvce_campus_knowledge` + BM25 + Exact Entity + RRF)
- **DeepEval Judge Status:** `disabled_deterministic_mode`
- **MLflow Run ID:** `087e501c800c426ebe815d15adde1dac`

## Overall Aggregate Results

| Metric | Value |
|---|---:|
| Questions Total | 40 |
| Questions Completed | 5 |
| Evaluation / Inference Failures | 35 |
| Retrieval Hit Rate (Doc or Chunk) | 100.00% |
| Exact Chunk Hit Rate | 100.00% |
| Average Keyword Recall | 96.67% |
| Average Answer Correctness | 82.28% |
| Average Faithfulness / Grounding | 88.22% |
| Grounded Answer Rate (`is_grounded`) | 0.00% |
| Average Citation Precision | 0.00% |
| Avg Retrieval Latency (s) | 4.3574s |
| Avg Generation Latency (s) | 146.25s |
| Avg Total End-to-End Latency (s) | 150.64s |

## Per-Category Performance

| Category | Questions | Retrieval Hit Rate | Avg Correctness | Avg Faithfulness | Avg Latency (s) |
|---|---:|---:|---:|---:|---:|
| `academic_departments` | 5 | 0.00% | 0.00% | 0.00% | 0.00s |
| `admissions_eligibility` | 5 | 0.00% | 0.00% | 0.00% | 0.00s |
| `campus_facilities` | 5 | 100.00% | 81.81% | 87.83% | 158.79s |
| `campus_general` | 5 | 0.00% | 0.00% | 0.00% | 0.00s |
| `examinations_procedures` | 5 | 0.00% | 0.00% | 0.00% | 0.00s |
| `multi_document_reasoning` | 5 | 0.00% | 0.00% | 0.00% | 0.00s |
| `policies_rules_regulations` | 5 | 0.00% | 0.00% | 0.00% | 0.00s |
| `student_services_activities` | 5 | 100.00% | 82.99% | 88.81% | 138.41s |

## Question-Level Traceability Sample (All 40 Questions)

| ID | Category | Difficulty | Status | Ret Hit | Correctness | Faithfulness | Total (s) |
|---|---|---|---|---:|---:|---:|---:|
| `Q001` | `campus_general` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q002` | `campus_general` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q003` | `campus_general` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q004` | `campus_general` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q005` | `campus_general` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q006` | `academic_departments` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q007` | `academic_departments` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q008` | `academic_departments` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q009` | `academic_departments` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q010` | `academic_departments` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q011` | `admissions_eligibility` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q012` | `admissions_eligibility` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q013` | `admissions_eligibility` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q014` | `admissions_eligibility` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q015` | `admissions_eligibility` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q016` | `examinations_procedures` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q017` | `examinations_procedures` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q018` | `examinations_procedures` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q019` | `examinations_procedures` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q020` | `examinations_procedures` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q021` | `campus_facilities` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q022` | `campus_facilities` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q023` | `campus_facilities` | `easy` | `completed` | YES | 0.87 | 0.90 | 238.75 |
| `Q024` | `campus_facilities` | `medium` | `completed` | YES | 0.91 | 1.00 | 127.68 |
| `Q025` | `campus_facilities` | `medium` | `completed` | YES | 0.68 | 0.73 | 109.95 |
| `Q026` | `student_services_activities` | `easy` | `completed` | YES | 0.80 | 0.92 | 122.49 |
| `Q027` | `student_services_activities` | `medium` | `completed` | YES | 0.86 | 0.85 | 154.33 |
| `Q028` | `student_services_activities` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q029` | `student_services_activities` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q030` | `student_services_activities` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q031` | `policies_rules_regulations` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q032` | `policies_rules_regulations` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q033` | `policies_rules_regulations` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q034` | `policies_rules_regulations` | `easy` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q035` | `policies_rules_regulations` | `medium` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q036` | `multi_document_reasoning` | `hard` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q037` | `multi_document_reasoning` | `hard` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q038` | `multi_document_reasoning` | `hard` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q039` | `multi_document_reasoning` | `hard` | `failed` | NO | 0.00 | 0.00 | 0.00 |
| `Q040` | `multi_document_reasoning` | `hard` | `failed` | NO | 0.00 | 0.00 | 0.00 |
