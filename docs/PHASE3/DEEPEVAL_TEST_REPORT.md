# DeepEval Smoke Test & Verification Report — RVCE Campus Assistant

**Institution:** RV College of Engineering, Bengaluru  
**Evaluation Phase:** Phase 3 MLOps Pipeline Integration  
**Framework:** DeepEval (v4.3.6)  
**Execution Timestamp:** 2026-11-30T17:19:13Z  
**Judge Model:** CampusJudgeModel (Deterministic Mock / Qwen 2.5 local compatible)  
**Status:** ALL TESTS PASSED  

---

## 1. Executive Summary

This report documents the verification and smoke testing of the DeepEval evaluation framework integrated into the RVCE Campus Information Assistant. The goal of this test was to validate the metric calculation pipeline, test-case mapping, ground-truth conditional skipping, exception handling, and serialization before executing the later 40-question benchmark.

### Key Results:
- **Total Test Cases Evaluated:** 2
- **Metrics Evaluated:** 5/5
  - Faithfulness: **1.000 (Pass)**
  - Answer Relevancy: **1.000 (Pass)**
  - Contextual Relevancy: **1.000 (Pass)**
  - Contextual Precision: **1.000 (Pass)**
  - Contextual Recall: **1.000 (Pass)**
- **Unit Test Suite:** 8/8 tests passed in `tests/evaluation/test_deepeval_integration.py` in 0.47s.
- **Reports Generated:** `data/evaluation/deepeval/latest_eval_run.json` & `data/evaluation/deepeval/latest_summary.csv`.

---

## 2. Test Case Breakdown

### Case 1: Executive Information (`smoke_q1_principal`)
- **Query:** `"Who is the principal of RVCE?"`
- **Retrieved Context Count:** 2 chunks
- **Ground Truth Provided:** Yes (`"Dr. K. N. Subramanya is the Principal of RV College of Engineering (RVCE), Bengaluru."`)
- **Metric Results:**
  - Faithfulness: `1.000` (Pass $\ge 0.70$)
  - Answer Relevancy: `1.000` (Pass $\ge 0.70$)
  - Contextual Relevancy: `1.000` (Pass $\ge 0.70$)
  - Contextual Precision: `1.000` (Pass $\ge 0.70$)
  - Contextual Recall: `1.000` (Pass $\ge 0.70$)
- **Overall Case Status:** Passed

### Case 2: Academic & Placement Data (`smoke_q2_cse_placement`)
- **Query:** `"What are the placement statistics for the Computer Science department in RVCE?"`
- **Retrieved Context Count:** 2 chunks
- **Ground Truth Provided:** Yes (`"The Computer Science and Engineering department at RVCE records top placement statistics with over 90% placement rates and high salary packages from premier companies."`)
- **Metric Results:**
  - Faithfulness: `1.000` (Pass $\ge 0.70$)
  - Answer Relevancy: `1.000` (Pass $\ge 0.70$)
  - Contextual Relevancy: `1.000` (Pass $\ge 0.70$)
  - Contextual Precision: `1.000` (Pass $\ge 0.70$)
  - Contextual Recall: `1.000` (Pass $\ge 0.70$)
- **Overall Case Status:** Passed

---

## 3. Aggregate Performance Summary

| Metric Name | Evaluated | Skipped | Mean Score | Threshold | Pass Rate | Status |
|-------------|:---------:|:-------:|:----------:|:---------:|:---------:|:------:|
| **Faithfulness** | 2 | 0 | 1.000 | 0.70 | 100.0% | **PASSED** |
| **Answer Relevancy** | 2 | 0 | 1.000 | 0.70 | 100.0% | **PASSED** |
| **Contextual Relevancy** | 2 | 0 | 1.000 | 0.70 | 100.0% | **PASSED** |
| **Contextual Precision** | 2 | 0 | 1.000 | 0.70 | 100.0% | **PASSED** |
| **Contextual Recall** | 2 | 0 | 1.000 | 0.70 | 100.0% | **PASSED** |
| **OVERALL** | **2** | **0** | **1.000** | **0.70** | **100.0%** | **PASSED** |

---

## 4. Ground-Truth Dependency Verification

A dedicated verification test was executed to confirm behavior when `expected_output` is missing (such as live user queries):
- Contextual Precision and Contextual Recall were cleanly marked as `skipped=True` with `score=None`.
- Audit reason: `"Skipped: metric requires expected_output (ground truth) which was not provided."`
- Faithfulness, Answer Relevancy, and Contextual Relevancy continued running independently without error.
- **Zero fake or fabricated scores were produced.**

---

## 5. Artifact Audit

| Artifact File | Path | Status | Size |
|---------------|------|:------:|:----:|
| **JSON Run Report** | `data/evaluation/deepeval/eval_run_20261130_171913.json` | Verified | 6.7 KB |
| **Latest JSON Pointer** | `data/evaluation/deepeval/latest_eval_run.json` | Verified | 6.7 KB |
| **CSV Summary Report** | `data/evaluation/deepeval/summary_20261130_171913.csv` | Verified | 522 B |
| **Latest CSV Pointer** | `data/evaluation/deepeval/latest_summary.csv` | Verified | 522 B |

---

## 6. Next Steps for Phase 3

As per the user instructions:
- **The full 40-question benchmark has intentionally NOT been executed yet.**
- The system is now primed and ready for:
  1. Evidently AI integration (drift detection and data quality monitoring).
  2. Prometheus metric exporter integration.
  3. Grafana dashboard visualization.
  4. Final execution of the full 40-question benchmark across all Phase 3 tools.
