# DeepEval RAG Metrics Guide — RVCE Campus Information Assistant

**Institution:** RV College of Engineering, Bengaluru  
**Module:** RAG Quality & Alignment Evaluation  
**Framework:** DeepEval (v4.3.6)  

---

## 1. Overview of Evaluated Metrics

The RVCE Campus Information Assistant implements 5 standardized DeepEval metrics to evaluate the end-to-end RAG lifecycle:

```mermaid
flowchart LR
    subgraph Retrieval_Stage ["Retrieval Quality"]
        CR["Contextual Relevancy\n(Are chunks relevant to query?)"]
        CP["Contextual Precision\n(Are top chunks higher quality?)"]
        REC["Contextual Recall\n(Was all needed info retrieved?)"]
    end

    subgraph Generation_Stage ["Generation Quality"]
        F["Faithfulness\n(Is answer grounded in retrieved chunks?)"]
        AR["Answer Relevancy\n(Does answer address user query?)"]
    end
```

---

## 2. Detailed Metric Specifications

### 1. Faithfulness (`FaithfulnessMetric`)
- **Category:** Generation Quality / Hallucination Detection
- **Input Parameters:** `actual_output`, `retrieval_context`
- **Ground-Truth Required:** **No** (Independent)
- **Default Acceptance Threshold:** `0.70` (70%)
- **How It Works:**
  1. Extracts factual statements ("claims") from the generated answer.
  2. Extracts verifiable facts ("truths") from the retrieved context.
  3. Evaluates each claim against truths to determine whether it is strictly supported by evidence or introduces hallucinated information.
- **Formula:**
  $$\text{Faithfulness} = \frac{\text{Number of Supported Claims}}{\text{Total Claims Made}}$$
- **Diagnostic Signal:** A low score indicates the LLM is adding ungrounded information or hallucinating facts not present in the RVCE knowledge base.

---

### 2. Answer Relevancy (`AnswerRelevancyMetric`)
- **Category:** Generation Quality / Query Alignment
- **Input Parameters:** `input` (query), `actual_output` (generated answer)
- **Ground-Truth Required:** **No** (Independent)
- **Default Acceptance Threshold:** `0.70` (70%)
- **How It Works:**
  1. Identifies the core intent and specific informational requests in the user's prompt.
  2. Evaluates whether the generated response directly answers the question or drifts off-topic into boilerplate text or irrelevant campus details.
- **Formula:**
  $$\text{Answer Relevancy} = \frac{\text{Relevant Statements Addressing Query}}{\text{Total Statements in Output}}$$
- **Diagnostic Signal:** A low score indicates evasive answers, excessive conversational filler, or failure to answer the user's question directly.

---

### 3. Contextual Relevancy (`ContextualRelevancyMetric`)
- **Category:** Retrieval Quality / Context Noise
- **Input Parameters:** `input` (query), `retrieval_context` (retrieved chunks)
- **Ground-Truth Required:** **No** (Independent)
- **Default Acceptance Threshold:** `0.70` (70%)
- **How It Works:**
  1. Breaks down retrieved document passages into individual context sentences.
  2. Determines whether each retrieved sentence provides useful evidence for the user query.
- **Formula:**
  $$\text{Contextual Relevancy} = \frac{\text{Relevant Retrieved Sentences}}{\text{Total Retrieved Sentences}}$$
- **Diagnostic Signal:** A low score indicates the hybrid retriever (Dense + BM25 + Exact Matching) is returning noisy or loosely related documents, cluttering the LLM's context window.

---

### 4. Contextual Precision (`ContextualPrecisionMetric`)
- **Category:** Retrieval Ranking Quality
- **Input Parameters:** `input` (query), `retrieval_context`, `expected_output` (ground truth)
- **Ground-Truth Required:** **Yes** (Reference Answer Required)
- **Default Acceptance Threshold:** `0.70` (70%)
- **How It Works:**
  1. Uses the ground-truth answer to determine which retrieved chunks are relevant.
  2. Evaluates the ranking order of the chunks using Mean Average Precision (MAP) concepts, heavily penalizing relevant documents appearing at lower ranks.
- **Formula:**
  $$\text{Contextual Precision} = \frac{\sum_{k=1}^K (\text{Precision}@k \times \text{Relevance}_k)}{\text{Total Relevant Chunks}}$$
- **Diagnostic Signal:** A low score indicates that while relevant documents are retrieved, they are ranked below irrelevant chunks by the RRF fusion algorithm.
- **Handling When Ground-Truth Is Missing:** Automatically marked as `skipped=True` with `score=None` and reason `"Skipped: metric requires expected_output (ground truth)"`. **Zero fake scores are fabricated.**

---

### 5. Contextual Recall (`ContextualRecallMetric`)
- **Category:** Retrieval Completeness
- **Input Parameters:** `input` (query), `retrieval_context`, `expected_output` (ground truth)
- **Ground-Truth Required:** **Yes** (Reference Answer Required)
- **Default Acceptance Threshold:** `0.70` (70%)
- **How It Works:**
  1. Breaks the ground-truth reference answer into necessary factual statements.
  2. Checks whether each fact in the ground-truth answer can be found within the retrieved context chunks.
- **Formula:**
  $$\text{Contextual Recall} = \frac{\text{Ground-Truth Facts Attributable to Retrieved Context}}{\text{Total Ground-Truth Facts}}$$
- **Diagnostic Signal:** A low score indicates retrieval failure: the retriever failed to find critical chunks needed to completely answer the user query.
- **Handling When Ground-Truth Is Missing:** Automatically marked as `skipped=True` with `score=None`.

---

## 3. Metric Dependency & Applicability Matrix

| Metric Name | Evaluates | Ground Truth Needed? | Can Run on Production Queries? |
|-------------|-----------|:--------------------:|:------------------------------:|
| **Faithfulness** | Output vs Retrieved Context | ❌ No | ✅ Yes (Continuous Monitoring) |
| **Answer Relevancy** | Output vs Input Query | ❌ No | ✅ Yes (Continuous Monitoring) |
| **Contextual Relevancy** | Retrieved Context vs Query | ❌ No | ✅ Yes (Continuous Monitoring) |
| **Contextual Precision** | Chunk Ranking Quality | ✅ Yes | ⚠️ Offline Benchmark Only |
| **Contextual Recall** | Retrieval Completeness | ✅ Yes | ⚠️ Offline Benchmark Only |

---

## 4. Remediation Playbook for Failing Metrics

| Failing Metric | Likely Root Cause | Engineering Remediation |
|----------------|-------------------|-------------------------|
| **Faithfulness < 0.70** | Model hallucinating beyond context, speculative claims | Lower LLM temperature (e.g. from 0.2 to 0.05); strengthen `RAG_SYSTEM_PROMPT` grounding directives; reject answers with unverified citations. |
| **Answer Relevancy < 0.70** | Model generating generic refusals or conversational filler | Refine prompt template to demand direct answers in first section; verify question intent parsing in retriever. |
| **Contextual Relevancy < 0.70** | BM25 or Dense search returning irrelevant chunks | Tune RRF weights (adjust `alpha`); increase dense similarity threshold; verify text chunking boundaries (chunk size / overlap). |
| **Contextual Precision < 0.70** | Relevant chunks ranked below irrelevant chunks | Adjust RRF constant $k$ (default 60); increase exact entity match weight in hybrid retriever. |
| **Contextual Recall < 0.70** | Retriever missing key chunks entirely | Increase `top_k` (from 5 to 8 or 10); verify Qdrant embedding indexing; expand document relationship threads. |
