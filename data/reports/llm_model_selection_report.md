# LLM Model Selection Report for RVCE Campus Information Assistant

**Project:** RVCE Campus Intelligence  
**Component:** Generative QA Layer (Notebook 06)  
**Date:** 2026-11-29  

---

## 1. Executive Summary

The RVCE Campus Information Assistant requires a grounded, instruction-following large language model to synthesize facts from retrieved context documents across five core sources:
1. Official RVCE website pages & circulars
2. Canonical student placement records (2027 offers)
3. Placement preparation guides (Last Minute Placement Prep)
4. Institutional policy PDFs
5. Gmail placement cell announcements & attachments

Because the local development environment operates on CPU without dedicated GPU acceleration, running a 7B+ local open-weight model directly inside local memory would yield excessive latency (>45–90 seconds per query). Therefore, the generative layer adopts a **hosted inference API architecture** with strict client abstraction and local deterministic testing via a mock harness.

---

## 2. Evaluation Criteria

| Criterion | Importance | Requirement |
|:---|:---|:---|
| **Instruction Adherence & Groundedness** | Critical | Must strictly follow instructions not to extrapolate, hallucinate, or fill in unstated dates/numbers. |
| **Citation Precision** | Critical | Must reliably emit explicit bracketed citations `[document_id]` or `[chunk_id]` without syntax drift. |
| **Prompt Injection Resistance** | High | Must treat retrieved context text as passive data and ignore embedded adversarial instructions. |
| **Context Window Size** | High | >= 8k tokens to support multiple dense chunks and structured metadata. |
| **Inference Latency & Cost** | High | Sub-second or low-second response times with affordable serverless pricing or free tier. |
| **Local/Offline Reproducibility** | Critical | Unit and integration test suites must pass 100% offline without mandatory API key credentials. |

---

## 3. Candidate Model Comparison

| Model | Context Window | Groundedness / RAG Benchmark | Citation Fidelity | Latency (Hosted API) | Cost Tier | Assessment |
|:---|:---:|:---:|:---:|:---:|:---:|:---|
| **Meta Llama 3.1 8B Instruct** | 128k | High | Excellent | ~0.8s | Free (HF Serverless) / Very Low | **Recommended Primary Open Model** |
| **Qwen 2.5 7B Instruct** | 32k | High | Excellent | ~0.7s | Very Low | Strong Alternative |
| **GPT-4o-mini** | 128k | Very High | Excellent | ~0.5s | Very Low ($0.15/M tok) | **Recommended Hosted Commercial Model** |
| **Gemini 1.5 Flash** | 1M | Very High | Very Good | ~0.6s | Free Tier / Low | Highly Capable Alternative |
| **Mistral 7B Instruct v0.3** | 32k | Moderate | Good | ~0.9s | Very Low | Prone to occasional ungrounded extrapolations |

---

## 4. Architectural Selection & Integration Strategy

### 4.1 Hybrid Multi-Provider Client
`src/generation/generator.py` implements `LLMAnswerGenerator`, which dynamically routes to:
1. **OpenAI-compatible endpoints** (including OpenAI GPT-4o-mini, Together AI, Groq, or local vLLM/Ollama servers) via standard REST API.
2. **Hugging Face Inference API** (for `meta-llama/Llama-3.1-8B-Instruct`).
3. **MockLLMClient**: A fully deterministic, zero-dependency offline double used during automated CI/CD and pytest execution.

### 4.2 Citation Validation Engine
A post-processing verification step compares extracted citations against the list of actually retrieved `document_id` and `chunk_id` values. If an LLM cites an ID not present in the evidence set, the citation is flagged as unverified and `is_grounded` is marked `False`.

### 4.3 Prompt Injection Guardrails
System prompts enforce passive evaluation of context text. User input and evidence documents are strictly quarantined in separate prompt delimiters to prevent prompt injection escapes.
