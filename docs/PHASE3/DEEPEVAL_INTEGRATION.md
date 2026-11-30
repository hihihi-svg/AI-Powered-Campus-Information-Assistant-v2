# DeepEval Integration — AI-Powered Campus Information Assistant

**Institution:** RV College of Engineering, Bengaluru  
**Phase:** Phase 3 — MLOps Pipeline (Evaluation & Continuous Assessment)  
**Framework:** DeepEval (v4.3.6)  
**Status:** Integrated & Verified  

---

## 1. Executive Summary

As part of Phase 3 MLOps for the RVCE Campus Information Assistant, **DeepEval** has been integrated as the automated RAG evaluation framework. DeepEval provides quantitative, unit-testable evaluation across both retrieval quality and generation accuracy without disrupting the existing production RAG pipeline.

### Core Objectives Achieved:
1. **End-to-End RAG Quality Assessment:** Systematically measures hallucination rates, query alignment, context relevancy, and retrieval ranking.
2. **Zero Resource Duplication:** Built a unified custom judge (`CampusJudgeModel`) subclassing `DeepEvalBaseLLM` that can evaluate using the existing local Qwen2.5-1.5B-Instruct GGUF model via `llama.cpp` or configured OpenAI API (`gpt-4o-mini`), avoiding secondary large model downloads or host memory exhaustion.
3. **Graceful Handling of Ground Truth:** Independent metrics (Faithfulness, Answer Relevancy, Contextual Relevancy) evaluate all queries immediately. Metrics requiring reference answers (Contextual Precision, Contextual Recall) are conditionally executed when ground truth is present and cleanly skipped with explicit audit reasons when reference answers are absent, preventing fabricated scores.
4. **Preserved Pipeline Integrity:** FastAPI endpoints, Qdrant vector database (10,009 chunks), FastEmbed dense retriever, BM25 sparse retriever, Reciprocal Rank Fusion (RRF), SQLite embedding cache, MLflow tracking, and LangSmith tracing remain untouched.

---

## 2. Architecture & File Structure

The evaluation subsystem is located in `src/evaluation/` and integrated into the containerized backend:

```
Campus Info Assistant/
├── src/
│   ├── api/
│   │   └── app.py                     # Updated /query with optional include_context flag
│   ├── evaluation/
│   │   ├── __init__.py                # Evaluation module exports
│   │   ├── deepeval_config.py         # Config dataclass, threshold management, env detection
│   │   ├── custom_judge.py            # CampusJudgeModel (DeepEvalBaseLLM subclass)
│   │   ├── rag_test_case.py           # LLMTestCase builder & QueryResponse converter
│   │   ├── rag_metrics.py             # 5 DeepEval metrics factory & safe execution envelopes
│   │   └── rag_evaluator.py           # Evaluation orchestrator, batch executor, JSON/CSV reports
├── scripts/
│   └── run_deepeval.py                # CLI runner for queries, smoke tests, and batch runs
├── tests/
│   └── evaluation/
│       └── test_deepeval_integration.py # Unit & integration test suite (8 test cases)
├── data/
│   └── evaluation/
│       └── deepeval/                  # Serialized evaluation reports (JSON & CSV summaries)
└── docs/
    └── PHASE3/
        ├── DEEPEVAL_INTEGRATION.md    # This integration guide
        ├── DEEPEVAL_METRICS.md        # Metric definitions & threshold reference
        └── DEEPEVAL_TEST_REPORT.md    # Smoke test results & verification audit
```

---

## 3. Custom Judge Model (`CampusJudgeModel`)

DeepEval v4+ evaluates RAG pipelines using LLM-as-a-judge prompts that require structured JSON outputs. To prevent CPU thrashing or running out of memory on the 16 GB host machine, `CampusJudgeModel` subclasses `deepeval.models.base_model.DeepEvalBaseLLM` with three selectable execution backends:

```mermaid
flowchart TD
    JudgeFactory["get_judge_model()"] --> Judge["CampusJudgeModel (DeepEvalBaseLLM)"]
    Judge --> Mode{"Configured Provider"}
    Mode -->|"openai"| OpenAI["OpenAI API Client (gpt-4o-mini)\nFastest, Zero CPU Load"]
    Mode -->|"local_qwen"| LocalQwen["LlamaCppProvider\nReuses existing GGUF model weights\nmodels/qwen2.5-1.5b-instruct-q4_k_m.gguf"]
    Mode -->|"mock"| Mock["Deterministic Mock Judge\nUnit Tests, Offline CI, Instant Verification"]
```

### Supported Judge Modes:
- **`openai` (Recommended for production evaluations):** Utilizes `gpt-4o-mini` with Pydantic structured outputs or JSON mode. Executes evaluations in 1–2 seconds per metric without loading CPU resources.
- **`local_qwen`:** Direct offline evaluation using the local Qwen2.5-1.5B GGUF model via the existing `LlamaCppProvider`. Reuses the loaded model weights without initializing extra model copies.
- **`mock`:** Fully deterministic schema-compliant evaluator. Used by `pytest` and CI workflows to verify test harnesses, serialization, and pipeline logic instantly with zero external dependencies.

---

## 4. Configuration & Environment Variables

DeepEval settings are configured in `.env` and `docker-compose.yml`:

| Environment Variable | Default Value | Description |
|----------------------|---------------|-------------|
| `DEEPEVAL_JUDGE_PROVIDER` | `openai` (or `local_qwen`) | LLM judge provider: `openai`, `local_qwen`, `mock` |
| `DEEPEVAL_JUDGE_MODEL` | `gpt-4o-mini` | Model identifier for evaluation |
| `OPENAI_API_KEY` | *(Configured)* | OpenAI API key for judge evaluations |
| `DEEPEVAL_FAITHFULNESS_THRESHOLD` | `0.70` | Pass/fail threshold for Faithfulness metric |
| `DEEPEVAL_ANSWER_RELEVANCY_THRESHOLD` | `0.70` | Pass/fail threshold for Answer Relevancy |
| `DEEPEVAL_CONTEXTUAL_RELEVANCY_THRESHOLD` | `0.70` | Pass/fail threshold for Contextual Relevancy |
| `DEEPEVAL_CONTEXTUAL_PRECISION_THRESHOLD` | `0.70` | Pass/fail threshold for Contextual Precision |
| `DEEPEVAL_CONTEXTUAL_RECALL_THRESHOLD` | `0.70` | Pass/fail threshold for Contextual Recall |
| `DEEPEVAL_OUTPUT_DIR` | `data/evaluation/deepeval` | Destination directory for evaluation runs |

---

## 5. Usage & Execution

### Running the Smoke Test:
```bash
# Offline simulation (instant verification of metrics & report serialization)
docker exec -e PYTHONPATH=/app rvce-backend python scripts/run_deepeval.py --smoke-test --offline --judge-provider mock

# Live smoke test against backend with local Qwen
docker exec -e PYTHONPATH=/app rvce-backend python scripts/run_deepeval.py --smoke-test --judge-provider local_qwen

# Live smoke test against backend with OpenAI judge
docker exec -e PYTHONPATH=/app rvce-backend python scripts/run_deepeval.py --smoke-test --judge-provider openai
```

### Running a Single Query Evaluation:
```bash
docker exec -e PYTHONPATH=/app rvce-backend python scripts/run_deepeval.py \
  --query "Who is the principal of RVCE?" \
  --ground-truth "Dr. K. N. Subramanya is the Principal of RVCE." \
  --judge-provider openai
```

### Running Pytest Integration Tests:
```bash
docker exec -e PYTHONPATH=/app rvce-backend pytest tests/evaluation/test_deepeval_integration.py -v
```

---

## 6. Output Artifacts

Every evaluation run automatically generates two artifacts in `data/evaluation/deepeval/`:
1. **JSON Run Report (`eval_run_<timestamp>.json` and `latest_eval_run.json`):**
   - Contains complete configuration, judge model metadata, individual test case inputs/outputs/contexts, metric scores, step-by-step reasoning, and macro aggregates.
2. **CSV Metric Summary (`summary_<timestamp>.csv` and `latest_summary.csv`):**
   - Tabular format with per-case scores and pass/fail/skipped statuses for easy export into analytics pipelines, Excel, or BI tools.
