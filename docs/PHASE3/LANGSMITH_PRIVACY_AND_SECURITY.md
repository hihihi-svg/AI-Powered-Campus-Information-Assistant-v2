# Phase 3: LangSmith Privacy & Security Specifications
## AI-Powered Campus Information Assistant

**Document:** `docs/PHASE3/LANGSMITH_PRIVACY_AND_SECURITY.md`  
**Purpose:** Compliance, PII scrubbing, content exclusion rules, and security controls for third-party telemetry.

---

## 1. Compliance Context & Private Data Assets

The RVCE Campus Information Assistant knowledge base indexes sensitive institutional and personal documents, including:
- **Private Gmail Archives**: Circulars, fee notifications, placement correspondence, and committee discussions.
- **Student Data**: Student names, USNs (e.g. `1RV21CS045`), personal email addresses, and phone numbers.
- **Administrative Records**: Faculty contact information, meeting notes, and internal circulars.

**Under no circumstances may raw text from these documents be transmitted to third-party tracing services (such as LangSmith SaaS).**

---

## 2. Privacy-by-Default Design Principles

1. **No Raw Content Upload**:
   - `RAG Query` root span does not send raw user query text by default.
   - `Embedding` span does not log the text being embedded.
   - `Dense Retrieval` and `BM25 Retrieval` spans never log chunk text or titles.
   - `Context Assembly` span logs document and chunk counts, but never the formatted context prompt.
   - `LLM Generation` span logs model name, token counts, and latency, but never the generated response text or system prompt.
   - `Citation Verification` logs citation counts and precision, but never private source bodies.

2. **Automated PII & Secret Redaction**:
   All input/output dictionaries passed into `RAGTracer.start_span()` or `span.end()` pass through `redact_sensitive_text()`:
   - **Emails**: Any email matching `[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+` is replaced with `[REDACTED_EMAIL]`.
   - **Phones**: Phone numbers matching standard formats are replaced with `[REDACTED_PHONE]`.
   - **USNs**: Student university serial numbers (`1RV...`) are replaced with `[REDACTED_USN]`.
   - **API Keys / Secrets**: Any key containing `api_key`, `token`, `secret`, or `password` is scrubbed with `[REDACTED_SECRET]`.

3. **Opt-In Tracing**:
   Tracing is deactivated by default. It requires explicit activation via `LANGSMITH_TRACING=true` and a valid `LANGSMITH_API_KEY`.

4. **Zero Local Leaks**:
   - `.env` and `.env.local` are strictly ignored by Git in `.gitignore`.
   - An `.env.example` template is provided with empty keys to prevent credential commits.
