# DPDP PRIVACY & GOVERNANCE IMPLEMENTATION
## Digital Personal Data Protection Act, 2023 — RVCE Campus Information Assistant

**Document Type:** Comprehensive Technical & Governance Implementation Report  
**Institution:** RV College of Engineering (RVCE), Bengaluru  
**System:** AI-Powered Campus Information Assistant (FastAPI + Qdrant + Local Qwen2.5 GGUF + MLOps Stack)  
**Statutory Framework Referenced:** Digital Personal Data Protection Act, 2023 (Act No. 22 of 2023) & DPDP Rules, 2025 (MeitY)  
**Date:** December 1, 2026  

> **Academic Scope & Non-Certification Notice:** This report documents an academic engineering implementation demonstrating technical privacy, data-principal rights, role-based access control, immutable auditability, and aggregate observability aligned with key principles of India's Digital Personal Data Protection Act, 2023 and its phased Rules. Provisions of the Act and Rules commence in staggered phases as notified by the Ministry of Electronics and Information Technology (MeitY). This academic prototype does **not** claim formal legal certification or complete statutory compliance for production institutional deployment.

---

## Table of Contents

1. **Chapter 1:** Executive Summary
2. **Chapter 2:** DPDP Act, 2023 and DPDP Rules, 2025 Overview
3. **Chapter 3:** System Architecture
4. **Chapter 4:** Frontend Integration
5. **Chapter 5:** Detailed Explanation of All Ten Governance Modules (A–J)
6. **Chapter 6:** Database Architecture
7. **Chapter 7:** API Documentation
8. **Chapter 8:** Role-Based Access Control (RBAC)
9. **Chapter 9:** Monitoring and Grafana Integration
10. **Chapter 10:** DPDP Compliance Mapping
11. **Chapter 11:** Testing and Validation
12. **Chapter 12:** Practical Demonstration Guide
13. **Chapter 13:** Faculty Viva Preparation (24 Q&As)
14. **Chapter 14:** Limitations and Future Improvements
15. **Chapter 15:** Conclusion and References

---

## Chapter 1: Executive Summary

### 1.1 Overview of the RVCE Campus Information Assistant

The **RVCE Campus Information Assistant** is a production-oriented, locally hosted Retrieval-Augmented Generation (RAG) system built for RV College of Engineering, Bengaluru. It answers campus queries spanning admissions, academic circulars, faculty directories, departmental facilities, examination guidelines, and placement statistics without relying on cloud LLM APIs. The core technical stack comprises:

- **Backend Serving:** FastAPI (`src/api/app.py`) running on single-worker Uvicorn inside Docker (`rvce-backend`, port `8000`).
- **Hybrid Retrieval Pipeline:** Embedded Qdrant vector store (`rvce_campus_knowledge`, **10,009 indexed chunks**), FastEmbed (`BAAI/bge-small-en-v1.5`, 384-d dense vectors with SQLite embedding cache), BM25 sparse search, exact entity matching, and Reciprocal Rank Fusion (RRF).
- **Local LLM Inference:** Quantized `Qwen2.5-1.5B-Instruct` (`Q4_K_M` GGUF, ~1.12 GB) executed purely on CPU via `llama-cpp-python` (`n_threads=4`, `n_batch=256`) with citation verification and a concurrency semaphore to prevent CPU thrashing.
- **MLOps Observability & Evaluation:** MLflow experiment tracking (7 active experiments, 20 tracked runs), DVC data/pipeline versioning, DeepEval RAG evaluation, LangSmith PII-sanitized tracing, River online statistical drift detection (ADWIN & KSWIN), Prometheus metrics scraping, and a 90-panel Grafana monitoring dashboard.

### 1.2 Why Data Governance Is Necessary in an AI-Powered Campus Assistant

Higher-education AI assistants sit at a sensitive boundary between **shared institutional reference data** (public circulars, faculty profiles, course structures, placement records) and **personal user interactions** (student identities, preferences, queries that may incidentally include names, USNs, emails, or academic concerns). Without structured governance, an AI assistant risks:

1. **Silent Data Accumulation:** Persisting raw user prompts or PII inside server logs, drift detectors, or metric labels.
2. **Opaque Processing:** Collecting optional user preferences or feedback without presenting a clear privacy notice or capturing verifiable affirmative consent.
3. **Destructive or Broken Erasure:** Either failing to erase a user's personal profile upon request or mistakenly deleting shared institutional knowledge chunks needed by other students.
4. **Lack of Accountability:** Inability to prove who accessed, updated, erased, or was denied access to personal records.

### 1.3 Why India's DPDP Act, 2023 Was Selected

Because RV College of Engineering operates in Bengaluru, India, **India's Digital Personal Data Protection Act, 2023 (Act No. 22 of 2023)**—together with the **DPDP Rules, 2025** notified by the Ministry of Electronics and Information Technology (MeitY)—is the directly applicable national statutory framework governing digital personal data. Its core architecture (Notice before Consent, Clear Affirmative Consent, Legitimate Uses, Data Principal Rights of Access/Correction/Erasure/Grievance, Under-18 Children's Safeguards, Reasonable Security Safeguards, Breach Intimation, and Accountability) maps directly to the lifecycle of an institutional AI assistant.

### 1.4 Summary of What Was Implemented

A complete, integrated **DPDP Privacy & Governance Centre** was engineered directly inside the existing application—without building a standalone portal or modifying the existing RAG retrieval/generation pipeline:

- **Frontend Integration:** A shield-badged **"DPDP Privacy & Governance"** button inside the original chatbot header (`static/index.html`) opens the full **DPDP Privacy & Governance Centre** (`static/dpdp_governance.js`) with **Back to Chat** navigation that preserves the active chat session, messages, scroll position, and draft input.
- **Ten Governance Modules (A–J):** Privacy Notice, Consent Management, Actual Data Inventory, Data Principal Rights (Access, Correction, Scoped Erasure), Children's Data Protection, Data Security Posture, Data Retention & Erasure, Simulated Breach Management, Grievance Redressal, and Immutable Audit & Accountability.
- **Persistent SQLite Governance Store:** Dedicated WAL-mode database (`data/governance/dpdp_governance.db`) with **10 normalized tables**, PBKDF2-HMAC-SHA256 authentication, 4-role RBAC, SHA-256 hash-chained `audit_logs`, and SQLite `BEFORE UPDATE` / `BEFORE DELETE` immutability triggers.
- **Zero-PII Monitoring & Grafana Section L:** Eight aggregate `dpdp_*` Prometheus metric families exposed via `/metrics` and visualized in Grafana Section **L. DPDP Privacy & Governance Monitoring (DPDP Act, 2023)**.
- **Verified Testing:** All **16/16 automated pytest cases** (`tests/test_dpdp_governance.py` + `tests/test_river_drift.py`) and a live **10-step production container walkthrough** passed with 0 failures while preserving all **10,009 Qdrant chunks**.

---

## Chapter 2: DPDP Act, 2023 and DPDP Rules, 2025 Overview

### 2.1 Statutory Background and Official Phased Commencement

The **Digital Personal Data Protection Act, 2023 (Act No. 22 of 2023)** received Presidential assent and was published in the *Gazette of India* on **August 11, 2023**. Under **Section 1(2)** of the Act, the Central Government (via MeitY) brings provisions into force in staggered phases alongside the **DPDP Rules, 2025** notified under Section 40:

| Commencement Phase | Effective Date | Statutory Provisions Brought into Force | Practical Scope |
| :--- | :--- | :--- | :--- |
| **Phase 1 (Immediate)** | **November 13, 2025** | Sections 1, 2 (Definitions), 18–26 (Data Protection Board of India), 35, 38–43, 44(1) & 44(3) | Formal establishment and operational governance of the Data Protection Board of India (DPBI). |
| **Phase 2 (12 Months)** | **November 13, 2026** | Sections 6(9) and 27(1)(d) | Registration, technical interoperability, and compliance framework for Consent Managers. |
| **Phase 3 (18 Months)** | **May 12, 2027** | Sections 3–5, 6(1)–(8)&(10), 7–10, 11–17, 27 (except (d)), 28–34, 36, 37 | Full legal enforcement of core Data Fiduciary duties, Data Principal rights, children's safeguards, breach reporting, and penalties. |

Because Phase 3 operational enforcement extends to **May 12, 2027** and certain institutional processes (such as registered Consent Managers and DPBI portal connectors) depend on external government ecosystems, this academic implementation intentionally models the technical controls ahead of enforcement while **explicitly refraining from claiming legal certification or full statutory compliance**.

### 2.2 Key Statutory Concepts and Project Engineering Interpretation

| DPDP Concept | Statutory Definition (DPDP Act, 2023) | Engineering Interpretation in RVCE Campus Assistant |
| :--- | :--- | :--- |
| **Personal Data** (Sec. 2(t)) | Any data about an individual who is identifiable by or in relation to such data. | Demo principal profile fields (display name, department, semester, demo contact), consent/rights records, and transient chat prompts. Excludes shared RVCE public circulars and aggregate numeric metrics. |
| **Data Principal** (Sec. 2(j)) | The individual to whom the personal data relates; for a child (<18), includes parents or lawful guardian. | Represented by the `data_principal` role (`student_demo`) and `parent_guardian` role (`guardian_demo`) in the Governance Centre. |
| **Data Fiduciary** (Sec. 2(i)) | Any person who alone or in conjunction with others determines the purpose and means of processing personal data. | The RVCE Campus Information Assistant project/institution (Academic Demo), administered operationally via `dpo` and `security_admin` roles. |
| **Processing** (Sec. 2(x)) | Wholly or partly automated operation performed on digital personal data (collection, storage, retrieval, use, disclosure, erasure). | Encompasses real-time in-memory RAG query handling, SQLite governance persistence, scoped profile erasure, and PII-sanitized observability. |
| **Notice** (Sec. 5; Rule 3) | Plain-language itemized disclosure presented before or at consent collection detailing personal data, purpose, rights, withdrawal, and grievance contact. | Publicly accessible `GET /governance/privacy-notice` (`v1.0.0`) rendered in Module A and mandatorily acknowledged prior to recording consent. |
| **Consent** (Sec. 6; Rule 3/4) | Free, specific, informed, unconditional, unambiguous indication of wishes via clear affirmative action; withdrawal must be as easy as giving consent. | Enforced in Module B via explicit two-step checkboxes (Notice acknowledgement + Affirmative action), stored with UTC timestamp and notice version, with one-click withdrawal. |
| **Certain Legitimate Uses** (Sec. 7) | Specific non-consent grounds (voluntary provision for specified purpose, compliance with law/judgment, employment, etc.). | Distinguishes optional consent-based features from non-consent activities (anonymous institutional Q&A and statutory rights/grievance processing). |
| **Data Principal Rights** (Secs. 11–13; Rule 14) | Right to Access (Sec. 11), Correction & Erasure (Sec. 12), Grievance Redressal (Sec. 13), and Nomination (Sec. 14). | Implemented in Modules D, G, and I with tracked request IDs (`REQ-ACC-*`, `REQ-COR-*`, `REQ-ERA-*`, `GRV-*`). Nomination (Sec. 14) is documented as future work. |
| **Children's Data** (Sec. 2(f), Sec. 9; Rule 10) | Child = under 18 years; requires verifiable parental consent; bans tracking, behavioral monitoring, and targeted ads. | Documented & demonstrated in Module E using strictly synthetic prospective-applicant placeholders (zero real child data collected). |
| **Reasonable Security Safeguards** (Sec. 8(5); Rule 6) | Technical and organizational measures (encryption, access controls, monitoring, backups, audit logs) preventing personal data breach. | PBKDF2-HMAC-SHA256 hashing, SHA-256 Bearer tokens, 4-role RBAC, SQLite immutability triggers, SHA-256 audit hash chaining, and PII-redacted tracing. Local HTTP TLS gap is honestly disclosed. |
| **Personal Data Breach** (Sec. 2(u), Sec. 8(6); Rule 7) | Unauthorized processing, accidental disclosure, alteration, loss, or destruction; requires prompt intimation to DPBI (detailed report within 72 hours) and affected principals. | Demonstrated in Module H using strictly `[SIMULATED]` security drill records with severity, containment, and Board/Principal notification workflow tracking. |
| **Grievance Redressal** (Sec. 13) | Accessible mechanism provided by the Data Fiduciary that must be exhausted prior to approaching the DPBI. | Module I provides grievance submission, `GRV-*` tracking, DPO resolution notes, and Grievance Officer contact details. |

### 2.3 Legal Requirements vs. Academic Engineering Choices

To maintain academic honesty during faculty evaluation, this project draws a strict boundary between **what the statute mandates** and **what this prototype engineers**:

- **Engineering Controls Implemented:** Versioned privacy notice delivery, legal-basis enforcement on consent, persistent SQLite rights/grievance ledgers, scoped personal erasure preserving shared Qdrant chunks, PBKDF2 + RBAC access controls, SQLite-enforced immutable hash-chained audit logs, and zero-PII Prometheus/Grafana governance telemetry.
- **External / Legal Production Dependencies (Not Claimed Complete):** Official Eighth Schedule multi-language notice translation, certified Consent Manager integration, government-notified DigiLocker verifiable parental identity APIs, TLS/HTTPS reverse-proxy deployment with encrypted-at-rest volumes, formal DPBI 72-hour portal connectors, and institutional legal sign-off.

---

## Chapter 3: System Architecture

### 3.1 Layered Architecture Overview

The DPDP Privacy & Governance Centre operates as a cleanly decoupled subsystem inside the existing FastAPI backend (`rvce-backend`) and React SPA (`static/index.html`). All governance routes live under `/governance/*` so that existing `/query`, `/health`, `/metrics`, and `/drift/*` endpoints remain untouched.

<!-- DIAGRAM:SYSTEM_ARCHITECTURE -->

### 3.2 Component Roles and Data Flows

1. **Chatbot Frontend (`static/index.html`):** Hosts the original RVCE Campus Assistant React 18 SPA. Maintains `activeView` (`"chat"` vs `"governance"`). Toggles the chat container via CSS `hidden` rather than unmounting React state so chat messages, scroll position, and draft query text persist seamlessly.
2. **DPDP Governance Centre UI (`static/dpdp_governance.js`):** Loaded alongside `index.html` via `<script type="text/babel" src="/static/dpdp_governance.js"></script>`. Renders the institutional header, 8-card Governance Overview KPI strip, 10-step Demo Walkthrough, Role Switcher, and all 10 interactive modules (A–J). Stores the active Bearer session token in browser `sessionStorage`.
3. **FastAPI Governance Router (`src/governance/router.py`):** Exposes 27 REST endpoints under `/governance/*` with strict Pydantic v2 request schemas (`min_length`, `max_length`, boolean confirmations, type checks). Mounted onto `app` in `src/api/app.py`.
4. **Authentication & RBAC Layer (`src/governance/auth.py`):** Validates `Authorization: Bearer <token>` headers against SHA-256 hashes in `governance_sessions`, checks 12-hour TTL expiry and revocation flags, and enforces `require_roles(...)` guards. Every `401` and `403` denial automatically writes a sanitized `unauthorized_access_denied` entry to `audit_logs` and increments `dpdp_governance_api_failures_total`.
5. **Governance Service Layer (`src/governance/service.py`):** Implements all business rules: notice lookup, legal-basis validation on consent, live architecture data inventory, Section 11 data export compilation, Section 12 profile correction, **scoped erasure** (anonymizing personal profile records while leaving Qdrant `rvce_campus_knowledge` untouched), simulated incident tracking, grievance lifecycle, and live overview aggregation.
6. **Persistent SQLite Governance Database (`src/governance/database.py` -> `data/governance/dpdp_governance.db`):** Bind-mounted into `rvce-backend` via `./data/governance:/app/data/governance`. Configured with `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`. Protects `audit_logs` via `prevent_audit_update` and `prevent_audit_delete` SQLite triggers plus a sequential SHA-256 hash chain.
7. **Qdrant Scoped Erasure Boundary (`data/vector_store/qdrant`):** Houses the **10,009 shared institutional campus chunks**. Deliberately isolated from personal data tables so individual erasure requests anonymize user profiles without corrupting shared institutional knowledge.
8. **Prometheus & Grafana Telemetry Pipeline (`src/monitoring/metrics.py` & `src/monitoring/mlops_telemetry.py`):** Every `/metrics` scrape refreshes lightweight (`<1 ms`) aggregate SQLite counts into 8 `dpdp_*` Prometheus metric families (strictly zero PII labels), scraped every 10 seconds by `rvce-prometheus` and rendered in Grafana **Section L**.

---

## Chapter 4: Frontend Integration

### 4.1 Seamless Integration into the Original Chatbot

In [`static/index.html`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/static/index.html), the **DPDP Privacy & Governance** entry point is placed prominently in the top header toolbar directly beside **New Chat** and **Clear** (with an additional footer link *"DPDP Privacy Notice & Data Rights"*). Styling uses the exact RVCE institutional emerald (`#059669` / `bg-emerald-50`, `border-emerald-200`) and slate (`#0f172a`) palette established by the original chatbot.

<!-- FIGURE:01 -->

### 4.2 Opening the Governance Centre & Preserving Chat State

Clicking `#dpdp-governance-btn` sets `activeView` to `"governance"`, rendering `window.DPDPGovernanceCentre` in a wide institutional dashboard container (`max-w-7xl mx-auto`) while applying Tailwind's `hidden` class to the chat container. Because the chat component is never unmounted:
- All prior user questions, grounded assistant answers, citations, and latency badges remain intact.
- Any unsent draft text in the chat textarea is preserved.
- Clicking **Back to Chat** immediately restores the exact pre-navigation chat state.

### 4.3 Governance Overview KPI Strip, Navigation & Demo Controls

At the top of the Governance Centre sits an **8-card Governance Overview KPI strip** hydrated directly from `GET /governance/status`. The helper `fmtMetric(val)` renders `"Unavailable"` if a metric is `null`/`undefined` and renders exact integer `0` only when the live database query returns zero—preventing fabricated or ambiguous counts.

Key UI affordances include:
- **Role Switcher & Authentication Modal:** Displays the signed-in principal name and role badge (`DATA PRINCIPAL`, `DPO`, `SECURITY ADMIN`, `PARENT GUARDIAN`), one-click synthetic demo role buttons, manual credential login modal, and Sign Out (which revokes the Bearer token server-side).
- **Collapsible 10-Step Guided Demo Walkthrough:** Interactive 10-card strip allowing evaluators or presenters to jump directly to each module in demonstration order.
- **Responsive Navigation:** A 3-column vertical sidebar (`A` through `J`) on desktop (`lg:col-span-3`) that automatically collapses into a clean horizontal scrollable pill bar on tablets and mobile viewports.
- **Loading, Empty, Toast & Error States:** Every module implements loading indicators, dashed empty-state cards, dismissible success toasts, and inline error banners.

<!-- FIGURE:02 -->

---

## Chapter 5: Detailed Explanation of All Ten Governance Modules (A–J)

Every module below has been verified against both its backend logic (`src/governance/service.py`, `router.py`) and live frontend rendering (`static/dpdp_governance.js`).

### 5.1 Module A: Privacy Notice (`GET /governance/privacy-notice`)

Accessible publicly prior to login or consent (fulfilling DPDP Section 5's pre-collection disclosure principle). Served from the versioned `privacy_notices` SQLite table (`version = "1.0.0"`, `effective_date = "2026-12-01"`).

- **Contents Rendered:** Academic phased-commencement disclaimer, 3 cards detailing what personal data is collected (Demo Account & Principal Profile, Consent/Rights/Grievance Records, Ephemeral Chat Processing), a 4-row legal-basis disclosure table explicitly separating consent-based vs. non-consent activities, local processing & storage architecture (local Qwen2.5 GGUF, Qdrant 10,009 chunks, SQLite governance DB, zero-PII observability), retention summary, and Grievance Officer contact (`dpo-demo@rvce-assistant.local`, 24h acknowledgement / 7–30 day target SLA).

<!-- FIGURE:03 -->

### 5.2 Module B: Consent Management (`POST /governance/consent`, `GET /governance/consent/history`, `POST /governance/consent/withdraw`)

Implements DPDP Section 6 affirmative consent while respecting Section 7 (not all processing requires consent):

| Purpose Code | Processing Purpose | Legal Basis | Consent Required? | Withdrawable? |
| :--- | :--- | :--- | :---: | :---: |
| `campus_qa_institutional` | Institutional Campus Information Retrieval & Q&A | Non-personal institutional knowledge / Legitimate Use | No (rejected if submitted as consent) | N/A |
| `personalized_profile_context` | Optional Student Profile & Department Preferences | Affirmative Consent (DPDP Sec. 6) | **Yes** | **Yes** |
| `quality_feedback_logging` | Optional RAG Response Quality Feedback & Evaluation | Affirmative Consent (DPDP Sec. 6) | **Yes** | **Yes** |
| `grievance_rights_processing` | Data Principal Rights, Grievance Redressal & Audit | Statutory Obligation (DPDP Secs. 8, 11–13) | No | No |

**Technical Safeguards Enforced:**
1. Submitting consent for a non-consent purpose (`campus_qa_institutional`) is rejected with `HTTP 400`.
2. Submitting consent with `notice_acknowledged=false` or `affirmative_consent=false` is rejected with `HTTP 400`.
3. Valid consent records a unique `CNS-YYYYMMDD-XXXXXX` ID, UTC `granted_at`, `notice_version`, and writes a `consent_granted` audit entry.
4. One-click withdrawal updates `status='withdrawn'`, stores `withdrawn_at` and `withdrawal_reason`, blocks cross-principal withdrawals (`HTTP 403`), and logs `consent_withdrawn`.

<!-- FIGURE:04 -->

### 5.3 Module C: Data Inventory (`GET /governance/data-inventory`)

Maps all **8 actual data categories** in the running RVCE Campus Information Assistant (dynamically reading the Qdrant point count `10,009` from `data/reports/dvc_metrics.json`):

| # | Data Category | Storage Location | Classification | Personal Data? | Retention Policy | Access Permissions |
| :-: | :--- | :--- | :--- | :---: | :--- | :--- |
| 1 | Institutional Campus Knowledge Base | Qdrant `data/vector_store/qdrant` (`rvce_campus_knowledge`, 10,009 chunks) | Institutional / Public Reference | No | DVC-versioned; excluded from personal erasure | Read-only by HybridRetriever; Admin ingestion |
| 2 | Precomputed Dense Embedding Cache | SQLite `data/embeddings/cache/embedding_cache.db` | Derived Vector Artifacts | No | Retained across indexing cycles | `rvce-backend` process only |
| 3 | Ephemeral User Chat Prompts & Answers | Volatile Container RAM (React client state) | Transient User Input | Yes | **0 seconds** server-side persistence | Single in-memory request scope |
| 4 | Demo Principal Profiles & Consent Ledger | SQLite `data/governance/dpdp_governance.db` (`data_principal_profiles`, `consent_records`) | Personal Data (Synthetic Demo) | Yes | Profile until erasure; consent proofs for accountability | Principal (self), DPO (review) |
| 5 | Data Principal Rights & Grievance Records | SQLite `data/governance/dpdp_governance.db` (`rights_requests`, `grievances`) | Personal & Statutory Accountability | Yes | Minimum 1 year post-resolution | Principal (self), DPO (resolve) |
| 6 | Immutable Governance Audit Trail | SQLite `data/governance/dpdp_governance.db` (`audit_logs`) | Security & Compliance Log (Sanitized) | No | Append-only immutable (SQLite triggers) | Principal (self-read), DPO/SecAdmin (full read) |
| 7 | Online Drift Telemetry (River ADWIN/KSWIN) | Local JSON/JSONL `data/monitoring/drift/` | Anonymized Numeric Telemetry | No | Rolling window + aggregate timestamps | Backend drift engine & Prometheus |
| 8 | Observability & Metrics (Prometheus, Grafana, MLflow, LangSmith) | Docker volumes (`prometheus-data`, `grafana-data`), `./mlruns`, sanitized LangSmith | Aggregate Operational & Eval Metrics | No | Prometheus 7-day TSDB; MLflow lifecycle | Local `rvce-network`; PII sanitizer ON |

<!-- FIGURE:05 -->

### 5.4 Module D: Data Principal Rights (`POST /governance/rights/{access|correction|erasure}`, `GET /governance/rights/requests`)

Provides authenticated, role-isolated workflows for DPDP Sections 11 & 12:

- **Access Request (`REQ-ACC-*`):** Compiles a live JSON bundle of the principal's profile, consent history, and grievances, persists the completed request, logs `rights_access_requested`, and renders the compiled JSON export directly in the UI.
- **Correction Request (`REQ-COR-*`):** Validates and persists updates to `display_name`, `department`, `semester`, and `preferred_contact` on the principal's own synthetic record in `data_principal_profiles` (and `governance_users`), logging `rights_correction_completed`.
- **Scoped Erasure Request (`REQ-ERA-*`):** Requires explicit `confirm_scoped_erasure=true`. Executes a precision two-boundary workflow:
  1. **Erased / Anonymized:** Overwrites personal fields in `data_principal_profiles` (`display_name='Erased Demo Principal'`, `department='Redacted'`, `semester='Redacted'`, `preferred_contact='redacted@erased.local'`, `preferences_json='{}'`, `profile_status='erased_anonymized'`) and auto-withdraws all active optional `consent_records` for that principal.
  2. **Protected / Preserved:** Explicitly leaves **all 10,009 shared institutional campus chunks** in Qdrant (`rvce_campus_knowledge`) and **all immutable statutory `audit_logs`** untouched, recording the exact `erasure_scope_result` string.

<!-- FIGURE:06 -->

### 5.5 Module E: Children's Data Protection (`GET /governance/children-protection`, `POST /governance/children-protection/parental-consent`)

Addresses **DPDP Section 2(f)** (defining any individual below **18 years of age** as a child—relevant to prospective 16–17-year-old B.E. applicants) and **Section 9** (verifiable parental consent + prohibition on tracking, behavioral monitoring, and targeted advertising):

- Displays a prominent **STRICT NO-REAL-CHILD-DATA POLICY** academic guardrail banner.
- Details four safeguards: Age-Gating & Verifiable Parental Consent (Synthetic Workflow), Prohibition on Tracking & Behavioral Monitoring (Implemented—zero profiling/cookies), Prohibition on Targeted Advertising (Implemented—zero ad SDKs), and No Detrimental Processing (Implemented—grounded local Qwen2.5 FAQs).
- Enforces RBAC so only `parent_guardian` or `dpo` can submit a simulated `VPC-SIM-*` record, requiring `confirm_synthetic_only=true` and auto-prefixing `SYNTHETIC-` to ensure zero real child identifiers enter the store.

<!-- FIGURE:07 -->

### 5.6 Module F: Data Security (`GET /governance/security`)

Dynamically evaluates **6 actual runtime security controls** without ever outputting credentials, API keys, or password hashes:

| Control | Status | Actual Implementation Verified in Codebase |
| :--- | :---: | :--- |
| **Authentication** | Implemented | PBKDF2-HMAC-SHA256 password hashing (120,000 iterations, 16-byte random salt) + SHA-256 hashed Bearer session tokens (`dpdp_*`, 12-hour TTL). |
| **Role-Based Access Control (RBAC)** | Implemented | 4 roles (`data_principal`, `dpo`, `security_admin`, `parent_guardian`), FastAPI `require_roles` dependency guards, cross-principal isolation, automatic `401`/`403` audit logging. |
| **Encryption & Transport Security** | **Partially Implemented** | Docker bridge isolation (`rvce-network`), SQLite WAL local persistence, cryptographic password/token hashing. **Honest Limitation:** Local deployment serves plain **HTTP** on `localhost:8000`; production requires HTTPS/TLS reverse proxy (Nginx/Caddy) and disk/SQLCipher encryption at rest. |
| **Secure API Access & Input Validation** | Implemented | Strict Pydantic v2 field validation, bounded LLM inference concurrency semaphore (`_INFERENCE_SEMAPHORE`), CORS middleware, 100% parameterized SQLite queries. |
| **Secrets Management** | Implemented | API keys loaded solely via local `.env` excluded in `.gitignore`; zero secrets baked into `rvce-assistant:latest` image or exposed in API/Prometheus/logs. |
| **Privacy-Preserving Observability & Audit** | Implemented | SQLite `BEFORE UPDATE`/`BEFORE DELETE` abort triggers, live SHA-256 hash chain verification, `LANGSMITH_SANITIZE_TRACES=true`, zero-PII Prometheus & River drift telemetry. |

<!-- FIGURE:08 -->

### 5.7 Module G: Data Retention & Erasure (`GET /governance/retention`)

Displays a 5-category retention matrix pairing each data class with its retention rule, live retention status, deletion request status, and latest scoped erasure workflow result—providing faculty clear visual proof that personal profiles transition to `completed` erasure while **Shared RVCE Campus Knowledge Base (Qdrant — 10,009 chunks)** remains `Protected — Excluded from Individual Erasure`.

<!-- FIGURE:09 -->

### 5.8 Module H: Breach Management (`GET/POST /governance/incidents`, `PATCH /governance/incidents/{id}`)

Models **DPDP Section 8(6)** & **Rule 7** personal data breach readiness using **strictly synthetic drills** clearly prefixed `[SIMULATED]` (`is_simulated=1`). Pre-seeded with two drills (`INC-SIM-2026-001`: simulated unauthorized `/governance/audit` probe; `INC-SIM-2026-002`: simulated PII trace redaction verification). Only `security_admin` and `dpo` can log new drills or advance `investigation_status` (`detected` → `investigating` → `contained` → `resolved`) alongside Data Protection Board of India and Data Principal notification workflow statuses. No real data breach is claimed or invented.

<!-- FIGURE:10 -->

### 5.9 Module I: Grievance Redressal (`POST/GET /governance/grievances`, `POST /governance/grievances/{ref}/resolve`)

Implements **DPDP Section 13** grievance redressal:
- Any authenticated Data Principal can submit a categorized grievance receiving a unique `GRV-YYYYMMDD-XXXXXX` reference number and initial `open` status.
- Displays Grievance Officer contact (`dpo-demo@rvce-assistant.local`) and the statutory Section 13 note explaining exhaustion of fiduciary redressal before approaching the DPBI.
- Officers (`dpo`, `security_admin`) see all grievances and can transition them to `under_review` or `resolved` with timestamped resolution notes.

<!-- FIGURE:11 -->

### 5.10 Module J: Audit & Accountability (`GET /governance/audit`)

Implements tamper-evident accountability via **two defense-in-depth layers**:

1. **Database-Level Immutability Triggers:** SQLite `prevent_audit_update` (`BEFORE UPDATE ON audit_logs`) and `prevent_audit_delete` (`BEFORE DELETE ON audit_logs`) execute `RAISE(ABORT, ...)` so even direct SQL mutation attempts fail with `sqlite3.IntegrityError`.
2. **Cryptographic SHA-256 Hash Chaining:** Every new audit row computes:
   `record_hash = SHA256(prev_hash | audit_id | actor_id | actor_role | action | target_record_ref | timestamp | result | related_request_id | details_sanitized)`
   starting from genesis constant `GENESIS_DPDP_RVCE_2023`. `verify_audit_chain()` recomputes every link sequentially on each `/governance/audit`, `/governance/security`, `/governance/status`, and `/metrics` call.

<!-- DIAGRAM:AUDIT_HASH_CHAIN -->

<!-- FIGURE:12 -->

---

## Chapter 6: Database Architecture

### 6.1 Storage Location, Configuration & Docker Persistence

- **Host Path:** `C:\Users\lalan\Desktop\Campus Info Assistant\data\governance\dpdp_governance.db`
- **Container Path:** `/app/data/governance/dpdp_governance.db` (persisted across container restarts via bind mount `./data/governance:/app/data/governance` in `docker-compose.yml`; excluded from Git via `.gitignore`).
- **SQLite Runtime Configuration:** `PRAGMA journal_mode=WAL` (concurrent read/write stability), `PRAGMA foreign_keys=ON` (referential integrity), `timeout=15.0`, serialized critical writes guarded by `threading.RLock()` (`_DB_LOCK`).

### 6.2 Actual 10-Table Schema (Verified Against Live SQLite Inspection)

| # | Table Name | Primary Key | Foreign Keys | Key Columns | Live Rows (Verified) |
| :-: | :--- | :--- | :--- | :--- | :-: |
| 1 | `governance_users` | `user_id` | None | `username` (UNIQUE), `display_name`, `email`, `role` (CHECK 4 roles), `age_group`, `password_hash`, `is_demo`, `created_at` | 4 |
| 2 | `governance_sessions` | `token_hash` | `user_id` → `governance_users(user_id)` | `user_id`, `role`, `created_at`, `expires_at`, `revoked` | 5 |
| 3 | `privacy_notices` | `version` | None | `title`, `effective_date`, `content_json`, `is_active`, `created_at` | 1 |
| 4 | `data_principal_profiles` | `principal_id` | `principal_id` → `governance_users(user_id)` | `display_name`, `department`, `semester`, `preferred_contact`, `preferences_json`, `profile_status` (`active` / `erased_anonymized`), `is_simulated`, `updated_at` | 4 |
| 5 | `consent_records` | `consent_id` | `principal_id` → `governance_users(user_id)` | `purpose_code`, `purpose_label`, `legal_basis`, `notice_version`, `status` (`granted`/`withdrawn`), `affirmative_action`, `granted_at`, `withdrawn_at`, `withdrawal_reason`, `is_simulated` | 2 |
| 6 | `rights_requests` | `request_id` | `principal_id` → `governance_users(user_id)` | `request_type` (`access`/`correction`/`erasure`), `status` (`submitted`/`in_review`/`completed`/`rejected`), `summary`, `payload_json`, `resolution_notes`, `erasure_scope_result`, `created_at`, `updated_at`, `resolved_by` | 3 |
| 7 | `parental_consents` | `record_id` | `guardian_user_id` → `governance_users(user_id)` | `synthetic_minor_ref`, `age_band`, `verification_method`, `purpose_scope`, `notice_version`, `status`, `safeguards_json`, `created_at`, `verified_at`, `is_simulated` | 1 |
| 8 | `grievances` | `grievance_ref` | `principal_id` → `governance_users(user_id)` | `category`, `subject`, `description`, `status` (`open`/`under_review`/`resolved`), `resolution_notes`, `assigned_officer`, `created_at`, `updated_at` | 1 |
| 9 | `security_incidents` | `incident_id` | None | `category`, `title`, `detected_at`, `severity` (`low`/`medium`/`high`/`critical`), `investigation_status`, `response_actions`, `board_notification_status`, `principal_notification_status`, `reported_by`, `is_simulated` | 2 |
| 10 | `audit_logs` | `seq_id` (AUTOINCREMENT) | None (immutable independent ledger) | `audit_id` (UNIQUE), `actor_id`, `actor_role`, `action`, `target_record_ref`, `timestamp`, `result` (`success`/`denied`/`error`), `related_request_id`, `details_sanitized`, `prev_hash`, `record_hash` | 17 |

### 6.3 Database Triggers and Indexes

- **Triggers (`2`):** `prevent_audit_update` (`BEFORE UPDATE ON audit_logs`) and `prevent_audit_delete` (`BEFORE DELETE ON audit_logs`), both enforcing `SELECT RAISE(ABORT, ...)`.
- **Indexes (`11` SQLite autoindexes):** Backing all `PRIMARY KEY` and `UNIQUE` constraints across the 10 tables (`governance_users` has two autoindexes for `user_id` PK and `username` UNIQUE; all other 9 tables have PK/UNIQUE autoindexes). No custom secondary indexes are required at academic demonstration scale.

### 6.4 Entity-Relationship (ER) Diagram

<!-- DIAGRAM:DATABASE_ER -->

---

## Chapter 7: API Documentation

All **27 actual endpoints** implemented in [`src/governance/router.py`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/src/governance/router.py) under `/governance`:

| # | Method | Path | Auth | Allowed Roles | Request Fields / Query | Success Response (200) | Error Codes |
| :-: | :---: | :--- | :---: | :--- | :--- | :--- | :--- |
| 1 | `GET` | `/governance/auth/demo-accounts` | No | Public | None | `{accounts: [{username, display_name, role, department, is_demo}]}` | 500 |
| 2 | `POST` | `/governance/auth/login` | No | Public | `username`, `password` | `{access_token, token_type, expires_at, user}` | 401, 422 |
| 3 | `POST` | `/governance/auth/demo-login` | No | Public | `username` | `{access_token, token_type, expires_at, user}` | 404, 422 |
| 4 | `GET` | `/governance/auth/me` | Yes | Any | Bearer header | `{user, profile}` | 401 |
| 5 | `POST` | `/governance/auth/logout` | Yes | Any | Bearer header | `{message}` | 401 |
| 6 | `GET` | `/governance/status` | No | Public (agg.) | None | Aggregate counts (`total_rights_requests`, `pending_requests`, `completed_requests`, `consent_records`, `erasure_requests`, `grievances`, `security_incidents`, `audit_events`, `audit_chain_intact`, `controls_*`) | 500 |
| 7 | `GET` | `/governance/privacy-notice` | No | Public | None | Active Privacy Notice JSON (`version`, `personal_data_collected`, `processing_purposes`, `retention_summary`, `data_fiduciary`) | 404 |
| 8 | `GET` | `/governance/data-inventory` | No | Public | None | `{architecture_summary, total_categories, personal_data_categories, items[]}` | 500 |
| 9 | `GET` | `/governance/security` | No | Public | None | `{audit_chain_verification, pii_sanitization_enabled, controls_implemented, controls_partial, controls_total, controls[]}` | 500 |
| 10 | `GET` | `/governance/children-protection` | No | Public | None | `{statutory_reference, under_18_definition, academic_demo_guardrail, age_appropriate_safeguards[], parental_consent_records[]}` | 500 |
| 11 | `POST` | `/governance/consent` | Yes | Any | `purpose_code`, `notice_version`, `notice_acknowledged`, `affirmative_consent` | Created `consent_records` object (`consent_id`, `status="granted"`, `granted_at`) | 400, 401, 422 |
| 12 | `GET` | `/governance/consent/history` | Yes | Self / DPO / SecAdmin | Bearer header | `{scope, purposes_catalog[], records[]}` | 401 |
| 13 | `POST` | `/governance/consent/withdraw` | Yes | Self / DPO | `consent_id`, `reason?` | Updated `consent_records` object (`status="withdrawn"`, `withdrawn_at`) | 400, 401, 403, 404 |
| 14 | `POST` | `/governance/rights/access` | Yes | Any | `details?` | Completed `REQ-ACC-*` record + `data_export` bundle | 401, 422 |
| 15 | `POST` | `/governance/rights/correction` | Yes | Any | `display_name?`, `department?`, `semester?`, `preferred_contact?`, `reason?` | Completed `REQ-COR-*` record with updated fields | 400, 401, 404, 422 |
| 16 | `POST` | `/governance/rights/erasure` | Yes | Any | `reason?`, `confirm_scoped_erasure` | Completed `REQ-ERA-*` record + `erasure_scope_result` | 400, 401, 422 |
| 17 | `GET` | `/governance/rights/requests` | Yes | Self / DPO / SecAdmin | Bearer header | `{scope, requests[]}` | 401 |
| 18 | `POST` | `/governance/rights/{request_id}/resolve` | Yes | `dpo`, `security_admin` | `status`, `resolution_notes` | Updated `rights_requests` object | 400, 401, 403, 404 |
| 19 | `GET` | `/governance/retention` | Yes | Self / DPO / SecAdmin | Bearer header | `{retention_matrix[], erasure_requests[]}` | 401 |
| 20 | `POST` | `/governance/children-protection/parental-consent` | Yes | `parent_guardian`, `dpo` | `synthetic_minor_ref`, `age_band`, `verification_method`, `purpose_scope`, `confirm_synthetic_only` | Created `VPC-SIM-*` record (`status="verified"`) | 400, 401, 403, 422 |
| 21 | `GET` | `/governance/incidents` | Yes | Any | Bearer header | `{simulation_notice, incidents[]}` | 401 |
| 22 | `POST` | `/governance/incidents` | Yes | `security_admin`, `dpo` | `category`, `title`, `severity`, `response_actions`, `board_notification_status`, `principal_notification_status` | Created `INC-SIM-*` record (auto-prefixed `[SIMULATED]`) | 400, 401, 403, 422 |
| 23 | `PATCH` | `/governance/incidents/{incident_id}` | Yes | `security_admin`, `dpo` | `investigation_status`, `response_actions?`, `board_notification_status?`, `principal_notification_status?` | Updated `INC-SIM-*` record | 400, 401, 403, 404 |
| 24 | `POST` | `/governance/grievances` | Yes | Any | `category`, `subject`, `description` | Created `GRV-*` record (`status="open"`) | 401, 422 |
| 25 | `GET` | `/governance/grievances` | Yes | Self / DPO / SecAdmin | Bearer header | `{scope, grievance_contact, grievances[]}` | 401 |
| 26 | `POST` | `/governance/grievances/{grievance_ref}/resolve` | Yes | `dpo`, `security_admin` | `status`, `resolution_notes` | Updated `GRV-*` record | 400, 401, 403, 404 |
| 27 | `GET` | `/governance/audit` | Yes | Self / DPO / SecAdmin | Query `limit` (1–500) | `{scope, chain_verification, events[]}` | 401, 422 |

### 7.1 Representative Sanitized API Examples

**Example 1 — Recording Affirmative Consent (`POST /governance/consent`):**
```json
// Request (Authorization: Bearer <redacted_token>)
{
  "purpose_code": "personalized_profile_context",
  "notice_version": "1.0.0",
  "notice_acknowledged": true,
  "affirmative_consent": true
}

// Response (HTTP 200 OK)
{
  "consent_id": "CNS-20261201-6AA80E",
  "principal_id": "usr_student_demo",
  "purpose_code": "personalized_profile_context",
  "purpose_label": "Optional Student Profile & Department Preferences",
  "legal_basis": "Affirmative Consent (DPDP Act, 2023 — Section 6)",
  "notice_version": "1.0.0",
  "status": "granted",
  "affirmative_action": 1,
  "granted_at": "2026-12-01T03:34:43Z",
  "is_simulated": 1
}
```

**Example 2 — Scoped Erasure Execution (`POST /governance/rights/erasure`):**
```json
// Response (HTTP 200 OK)
{
  "request_id": "REQ-ERA-20261201-106A81",
  "request_type": "erasure",
  "status": "completed",
  "erasure_scope_result": "SCOPED_ERASURE_COMPLETED: Anonymized principal profile fields and withdrew 1 active optional consent(s). PROTECTED_EXCLUDED: Shared RVCE institutional campus knowledge chunks (Qdrant: 10,009 points) and immutable DPDP audit logs were preserved."
}
```

---

## Chapter 8: Role-Based Access Control (RBAC)

### 8.1 Four Synthetic Academic Demo Roles

| Role Identifier | Demo Username | Display Persona | Governance Purpose |
| :--- | :--- | :--- | :--- |
| `data_principal` | `student_demo` | Aarav Sharma (Demo Student) | Exercises individual DPDP rights (consent, access, correction, erasure, grievance) with strict self-scope isolation. |
| `dpo` | `dpo_demo` | Dr. Meera Nair (Demo DPO) | Reviews & resolves rights requests and grievances across all principals; audits full immutable log; oversees parental consent & simulated drills. |
| `security_admin` | `secadmin_demo` | Rohan Kulkarni (Demo Security Admin) | Manages simulated breach/incident response drills, reviews security posture, and inspects full immutable audit log. |
| `parent_guardian` | `guardian_demo` | Priya Deshmukh (Demo Parent/Guardian) | Demonstrates Section 9 verifiable parental consent workflow on strictly synthetic prospective under-18 records. |

### 8.2 Authorization Matrix (Verified from `auth.py`, `router.py`, `service.py`)

| Operation / Endpoint Group | Anonymous | `data_principal` | `parent_guardian` | `dpo` | `security_admin` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| View Privacy Notice, Data Inventory, Security Posture, Overview Status | Allow | Allow | Allow | Allow | Allow |
| Grant Affirmative Consent (own account) | 401 | Allow | Allow | Allow | Allow |
| View Consent History / Rights Requests / Grievances / Retention | 401 | **Self Only** | **Self Only** | **All Principals** | **All Principals** |
| Withdraw Consent | 401 | **Self Only** (403 others) | **Self Only** (403 others) | Allow | **Self Only** (403 others) |
| Submit Access / Correction / Erasure / Grievance | 401 | Allow (Self) | Allow (Self) | Allow (Self) | Allow (Self) |
| Resolve Rights Requests or Grievances | 401 | 403 Denied | 403 Denied | **Allow** | **Allow** |
| Record Synthetic Verifiable Parental Consent | 401 | 403 Denied | **Allow** | **Allow** | 403 Denied |
| View Simulated Security Incidents | 401 | Read-Only | Read-Only | Allow | Allow |
| Create / Update Simulated Security Incidents | 401 | 403 Denied | 403 Denied | **Allow** | **Allow** |
| Inspect Immutable Audit Trail (`/governance/audit`) | 401 | **Self Activity Only** | **Self Activity Only** | **Full Audit Log** | **Full Audit Log** |

Every `401` (missing/expired Bearer token) and `403` (insufficient role or cross-principal attempt) is logged into `audit_logs` with `result='denied'` and counted in `dpdp_governance_api_failures_total`.

---

## Chapter 9: Monitoring and Grafana Integration

### 9.1 Zero-PII Aggregate Telemetry Design

To prevent privacy violations inside observability tooling itself, **zero personal identifiers** (no usernames, emails, display names, request descriptions, or raw query text) are ever placed in Prometheus labels or Grafana panels. On every scrape of `GET /metrics`, `src/monitoring/mlops_telemetry.py` executes sub-millisecond SQLite `GROUP BY` queries (`_collect_dpdp_governance_metrics`) and updates eight aggregate metric families:

| Prometheus Metric | Type | Labels (Zero PII) | Description |
| :--- | :---: | :--- | :--- |
| `dpdp_rights_requests_total` | Gauge | `request_type`, `status` | Aggregate count of Access/Correction/Erasure requests by status. |
| `dpdp_consent_records_total` | Gauge | `status` | Aggregate count of `granted` vs. `withdrawn` consent records. |
| `dpdp_erasure_workflows_total` | Gauge | `status` | Aggregate count of scoped erasure workflows by status. |
| `dpdp_grievances_total` | Gauge | `status` | Aggregate count of `open`, `under_review`, and `resolved` grievances. |
| `dpdp_security_incidents_total` | Gauge | `severity` | Aggregate count of simulated security incidents by severity (`low`–`critical`). |
| `dpdp_audit_events_total` | Gauge | `result` | Aggregate count of immutable audit events (`success`, `denied`, `error`). |
| `dpdp_audit_chain_intact` | Gauge | *(none)* | Cryptographic SHA-256 hash-chain status (`1.0 = INTACT`, `0.0 = CHECK FAILED`). |
| `dpdp_governance_api_failures_total` | Counter | `status_code` | Cumulative HTTP `4xx`/`5xx` failures on `/governance/*` endpoints. |

### 9.2 Grafana Section L (Panels 69–78)

Appended as Row `1200` (**`L. DPDP Privacy & Governance Monitoring (DPDP Act, 2023)`**) to the unified 12-section, 90-panel dashboard (`monitoring/grafana/dashboards/rvce_mlops_monitoring.json`):
- **6 Stat KPI Panels (IDs 69–74):** Total Data-Rights Requests, Consent Records (Active), Erasure Workflows Completed, Grievances Logged, Audit Chain Integrity, Governance API Failures (4xx/5xx).
- **3 Bar Gauge Panels (IDs 75–77):** DPDP Rights Requests by Type & Status, Consent Records & Grievances by Status, Security Incidents (Simulated Drills) by Severity.
- **1 Time-Series Panel (ID 78):** Immutable Audit Events & Governance API Failures Over Time.

<!-- FIGURE:13 -->

---

## Chapter 10: DPDP Compliance Mapping

### 10.1 Detailed Statutory Control Matrix

| DPDP Act Section / Rule | Statutory Requirement | Project Implementation | Concrete Evidence | Status |
| :--- | :--- | :--- | :--- | :---: |
| **Sec. 5; Rule 3** (Notice) | Clear itemized notice before/at consent stating data collected, purpose, rights, withdrawal, grievance contact; English + Eighth Schedule languages. | Public `GET /governance/privacy-notice` (`v1.0.0`) rendered in Module A; mandatory notice acknowledgement prior to consent. | `src/governance/database.py`, `service.py`, `test_public_notice_inventory_security_and_status` (PASS). | **Partially Implemented** *(English only; regional languages pending)* |
| **Sec. 6(1)–(4); Rule 3/4** (Consent & Withdrawal) | Free, specific, informed, unconditional, unambiguous affirmative consent; easy withdrawal. | Explicit two-checkbox consent form, UTC timestamp, version binding, non-consent purpose rejection, one-click withdrawal. | `record_consent()`, `withdraw_consent()`, `test_consent_lifecycle_and_legal_basis_guard` (PASS). | **Implemented** *(Technical Control)* |
| **Sec. 6(9); Rule 4** (Consent Managers) | Interoperability with registered DPBI Consent Managers (Phase 2: Nov 13, 2026). | Not integrated with external registered Consent Manager platforms. | Documented gap in Chapter 14. | **Not Implemented** *(Future Work)* |
| **Sec. 7** (Certain Legitimate Uses) | Recognize non-consent processing grounds where permitted. | Processing catalog separates public campus Q&A and statutory rights/grievance processing from consent-based features. | `PROCESSING_PURPOSES` in `service.py`, Module A & B UI. | **Implemented** *(Technical Control)* |
| **Sec. 8(1)–(4)** (Fiduciary Accountability) | Accountability, accuracy, completeness, and technical/organizational governance measures. | Actual 8-category Data Inventory, 4-role RBAC, immutable SHA-256 hash-chained audit trail, live KPI overview. | `get_data_inventory()`, `audit_logs` + triggers, Grafana Section L. | **Implemented** *(Academic Scope)* |
| **Sec. 8(5); Rule 6** (Reasonable Security Safeguards) | Encryption in transit/rest, access controls, anomaly monitoring, backups, tamper-evident logging. | PBKDF2-SHA256 hashing, SHA-256 Bearer tokens, RBAC, parameterized SQLite, `.env` secrets hygiene, PII-sanitized tracing, immutable audit logs. Local HTTP (no TLS) & no disk encryption. | `auth.py`, `get_security_posture()`, `test_authentication_and_rbac_enforcement` (PASS). | **Partially Implemented** *(Local HTTP dev; TLS/KMS needed for prod)* |
| **Sec. 8(6); Rule 7** (Breach Intimation) | Notify DPBI (detailed report within 72h) and affected principals without undue delay. | Incident ledger with severity, containment, response actions, and Board/Principal notification tracking using strictly `[SIMULATED]` drills. | `security_incidents` table, Module H UI, `test_grievance_parental_consent_and_simulated_incident_workflows` (PASS). | **Partially Implemented** *(Simulated Workflow)* |
| **Sec. 8(7)–(8); Rule 8** (Retention & Erasure) | Erase personal data when purpose is served; prevent indefinite storage. | Retention matrix + immediate scoped erasure anonymizing user profiles while preserving shared Qdrant campus chunks (10,009). No automated scheduled TTL cron yet. | `submit_erasure_request()`, `get_retention_overview()`, live `GET /health` Qdrant check. | **Partially Implemented** *(Manual/User-triggered; auto-TTL pending)* |
| **Sec. 2(f), Sec. 9; Rule 10** (Children's Data) | Under-18 definition; verifiable parental consent; ban on tracking, behavioral monitoring, and targeted ads. | Zero behavioral tracking/ads enforced; strict no-real-child-data guardrail; synthetic parental consent workflow restricted to `parent_guardian`/`dpo`. | `get_children_protection_info()`, `parental_consents` table, Module E UI. | **Partially Implemented** *(Synthetic VPC; DigiLocker integration pending)* |
| **Sec. 11; Rule 14** (Right to Access) | Summary of personal data processed and processing activities. | Authenticated `POST /governance/rights/access` compiles & persists structured profile/consent/grievance export (`REQ-ACC-*`). | `submit_access_request()`, `test_rights_access_correction_and_scoped_erasure` (PASS). | **Implemented** *(Technical Control)* |
| **Sec. 12; Rule 14** (Correction & Erasure) | Right to correct/update inaccurate data and erase personal data. | Authenticated `POST /governance/rights/correction` (`REQ-COR-*`) and scoped `POST /governance/rights/erasure` (`REQ-ERA-*`). | `submit_correction_request()`, `submit_erasure_request()`, live walkthrough PASS. | **Implemented** *(Technical Control)* |
| **Sec. 13; Rule 14** (Grievance Redressal) | Accessible grievance mechanism exhausted prior to DPBI escalation. | Grievance submission (`GRV-*`), status tracking, Grievance Officer details, DPO resolution workflow. | `submit_grievance()`, `resolve_grievance()`, Module I UI. | **Implemented** *(Technical Control)* |
| **Sec. 14; Rule 14** (Right to Nominate) | Designate a nominee in event of death or incapacity. | Not yet implemented in this academic prototype. | Documented in Chapter 14. | **Not Implemented** *(Future Work)* |
| **Sec. 10** (Significant Data Fiduciary) | Additional obligations (DPIA, periodic external audit) if notified as SDF by Central Government. | Academic campus assistant prototype is not a government-notified Significant Data Fiduciary. | Not applicable unless formally notified under Sec. 10. | **Not Applicable** *(Academic Prototype)* |

### 10.2 Phased Commencement & Legal Disclaimer

Full statutory enforcement of core Data Fiduciary duties and Data Principal rights arrives in **Phase 3 (May 12, 2027)** under MeitY's phased commencement schedule. Technical controls alone do not constitute legal compliance; institutional deployment requires legal counsel review, finalized organizational policies, notified DPBI operational connectors, and independent security audits.

---

## Chapter 11: Testing and Validation

### 11.1 Automated Pytest Suite Verification (`16/16 Passed in 22.63s`)

Executed inside the live production backend container (`docker exec rvce-backend pytest tests/test_dpdp_governance.py tests/test_river_drift.py -v`):

| # | Test Case | Input / Action | Expected Result | Actual Verified Result | Status |
| :-: | :--- | :--- | :--- | :--- | :---: |
| 1 | `test_public_notice_inventory_security_and_status` | `GET` public notice, inventory, security, status | HTTP 200, v1.0.0 notice, 8+ categories, zero leaked API key prefixes, intact chain | All assertions succeeded | **PASS** |
| 2 | `test_authentication_and_rbac_enforcement` | Unauthenticated `GET` on 5 protected routes; `student_demo` `POST /incidents` & `/parental-consent` | `401` on all unauth routes; `403` on officer/guardian routes | Exact `401` & `403` responses returned | **PASS** |
| 3 | `test_consent_lifecycle_and_legal_basis_guard` | Consent on non-consent purpose; missing notice ack; valid grant; cross-principal withdraw; self withdraw | `400` on invalid basis & unacknowledged notice; `200` grant; `403` cross-principal; `200` self withdraw | All lifecycle guards verified | **PASS** |
| 4 | `test_rights_access_correction_and_scoped_erasure` | Submit Access, Correction (CSE, 7th Sem), Scoped Erasure | `REQ-ACC-*` export; profile updated; `REQ-ERA-*` anonymizes profile & preserves Qdrant 10,009 | Profile set `erased_anonymized`; 3 requests tracked; Qdrant preserved | **PASS** |
| 5 | `test_grievance_parental_consent_and_simulated_incident_workflows` | Student grievance + DPO resolve; Guardian VPC; SecAdmin incident create & resolve | `GRV-*` resolved; `VPC-SIM-*` verified; `[SIMULATED]` prefix enforced & resolved | All multi-role workflows passed | **PASS** |
| 6 | `test_audit_immutability_triggers_and_hash_chain` | Verify chain via API; attempt raw SQLite `UPDATE` & `DELETE` on `audit_logs` | `intact=True`, `triggers=True`; SQLite raises `IntegrityError` matching `"immutable"` | Both `UPDATE` & `DELETE` aborted by SQLite triggers | **PASS** |
| 7 | `test_prometheus_dpdp_metrics_zero_pii_and_frontend_integration` | Scrape `/metrics`, `GET /`, `GET /static/dpdp_governance.js` | All `dpdp_*` metrics present; zero PII (`student.demo`, `Aarav Sharma`, `usr_student_demo`); UI button & JS served | Zero PII confirmed; UI & JS verified HTTP 200 | **PASS** |
| 8–16 | `tests/test_river_drift.py` (9 regression tests) | Run full River ADWIN/KSWIN drift, persistence, concurrency, isolation, and endpoint suite | 9/9 pass without regression | **9 passed** | **PASS** |

### 11.2 Live Production Container Walkthrough Verification

Executed directly against `http://localhost:8000` (backend), `http://localhost:9090` (Prometheus), and `http://localhost:3000` (Grafana):

- **Frontend Serving:** `GET /` and `GET /static/dpdp_governance.js` returned HTTP `200 OK` (verified visually in Figures 2–12).
- **Access Denial Logging:** Unauthenticated `GET /governance/audit` returned `401`, incremented `dpdp_audit_events_total{result="denied"}` to `1.0`, and incremented `dpdp_governance_api_failures_total{status_code="401"}` to `1.0`.
- **End-to-End Persistence:** Recorded `CNS-20261201-6AA80E`, `REQ-ACC-20261201-1E22B7`, `REQ-COR-20261201-45E347`, `REQ-ERA-20261201-106A81`, and `GRV-20261201-3CFE99`.
- **Qdrant Preservation Check:** `GET /health` immediately after scoped erasure confirmed `{"status":"healthy","model_loaded":true,"qdrant_points":10009,"collection_name":"rvce_campus_knowledge"}`.
- **Grafana Section L Verification:** Grafana API reported **Version 6**, **12 sections (A–L)**, **90 total panels**, and live scraped values matching the SQLite database (Figure 13).

---

## Chapter 12: Practical Demonstration Guide (14-Step Faculty Walkthrough)

Use the built-in **synthetic academic demo role buttons** (zero manual credential typing needed; passwords are never displayed on screen).

| Step | Action / What to Click | What Appears On Screen | What to Explain to Faculty |
| :-: | :--- | :--- | :--- |
| **1** | Open `http://localhost:8000/` | Original RVCE Campus Assistant showing **Connected** badge and green shield **DPDP Privacy & Governance** button (Figure 2). | Show that DPDP governance is natively integrated into the existing RAG chatbot, not a detached demo site. Optionally type a draft question in the box to prove session preservation later. |
| **2** | Click **DPDP Privacy & Governance** | Opens **DPDP Privacy & Governance Centre** with 8 real KPI cards at the top and sidebar modules A–J (Figure 3). | Point out the academic disclaimer banner, Back to Chat button, and real SQLite-backed KPI strip (distinguishing `0` from `Unavailable`). |
| **3** | Review **Module A: Privacy Notice** | Displays Notice `v1.0.0`, data collected, legal-basis table, local storage, retention, and Grievance Officer contact (Figure 4). | Explain DPDP Section 5: Notice is publicly accessible *before* authentication or consent, and clearly separates consent-based vs. non-consent activities. |
| **4** | Click **Demo Student Login** (top-right) | Authenticates `student_demo` (Aarav Sharma — `DATA PRINCIPAL`), issuing a SHA-256 hashed Bearer token. | Highlight PBKDF2-SHA256 authentication and immediate logging of `auth_login_success` into the audit trail. |
| **5** | Open **B. Consent Management**, check both boxes, click **Record Affirmative Consent** | Generates `CNS-*` entry with UTC timestamp, `v1.0.0`, `granted` badge, and **Withdraw** button (Figure 5). | Explain DPDP Section 6: Notice acknowledgement + clear affirmative action are mandatory; public campus Q&A is intentionally excluded from consent. |
| **6** | Open **C. Data Inventory** | Displays all 8 actual project categories including Qdrant (`10,009` chunks), SQLite cache, volatile RAM chat, and DPDP SQLite DB (Figure 6). | Emphasize that the inventory reflects the real Docker/Qdrant/River/MLflow architecture—not generic placeholders. |
| **7** | Open **D. Data Principal Rights** → click **Submit Access Request** | Creates `REQ-ACC-*` (`completed`) and opens the JSON viewer showing compiled personal data export (Figure 7). | Demonstrate DPDP Section 11 right to access personal data summary with strict self-scope isolation. |
| **8** | Update Semester/Department in **2. Correction Request** → click **Submit Correction Request** | Creates `REQ-COR-*` (`completed`) and updates the persisted SQLite profile. | Demonstrate DPDP Section 12 correction without touching institutional documents. |
| **9** | Check confirmation box in **3. Scoped Erasure** → click **Submit Erasure Request** | Creates `REQ-ERA-*` displaying `SCOPED_ERASURE_COMPLETED` and `PROTECTED_EXCLUDED: Shared RVCE institutional campus knowledge chunks (Qdrant: 10,009 points)` (Figure 7 & 10). | Highlight the key RAG engineering insight: anonymizing personal profile data while strictly protecting shared campus knowledge and statutory audit logs. |
| **10** | Click **dpo** in the top **Switch Demo Role** bar | Switches identity to Dr. Meera Nair (`DPO`), unlocking officer review controls & full audit scope. | Explain 4-role RBAC (`data_principal`, `dpo`, `security_admin`, `parent_guardian`) enforced server-side via FastAPI dependencies. |
| **11** | Open **I. Grievance Redressal** → submit or click **Resolve** on a `GRV-*` record | Transitions grievance status to `resolved` with officer resolution notes (Figure 12). | Explain DPDP Section 13 grievance redressal and pre-DPBI escalation workflow. |
| **12** | Open **J. Audit & Accountability** | Displays full sequential audit log with **Hash Chain Verified Intact** and **Triggers Active** badges (Figure 13). | Explain how SQLite triggers abort `UPDATE`/`DELETE` and how SHA-256 chaining detects any tampering. |
| **13** | Open **H. Breach Management** → log or resolve a `[SIMULATED]` drill | Shows synthetic drills (`INC-SIM-*`) with severity, containment, and Board/Principal notification statuses (Figure 11). | Stress that drills are clearly labelled `[SIMULATED]`—no real breach is invented—and that Student role receives `403` if attempting creation. |
| **14** | Click **Back to Chat**, then open `http://localhost:3000/d/rvce-mlops-rag-monitor/` → **Section L** | Chat session & draft text are restored; Grafana **Section L** displays live aggregate DPDP counts with zero PII (Figure 14). | Conclude by connecting live governance database events directly to zero-PII Prometheus/Grafana observability. |

---

## Chapter 13: Faculty Viva Preparation (24 Questions & Model Answers)

**Q1. Why did you select India's DPDP Act, 2023 instead of GDPR or CCPA?**  
*Answer:* RV College of Engineering operates in Bengaluru, India, making India's Digital Personal Data Protection Act, 2023 (Act No. 22 of 2023) and DPDP Rules, 2025 the directly relevant national statutory framework. Its emphasis on itemized notice, clear affirmative consent, legitimate uses, under-18 safeguards, breach intimation, and grievance redressal fits an Indian higher-education AI assistant directly.

**Q2. What is a Data Fiduciary under the DPDP Act, 2023?**  
*Answer:* Under Section 2(i), a Data Fiduciary is any person who alone or with others determines the purpose and means of processing personal data. In this academic demonstration, the RVCE Campus Information Assistant project represents the Data Fiduciary, operationally managed through the `dpo` and `security_admin` roles.

**Q3. What is a Data Principal?**  
*Answer:* Under Section 2(j), a Data Principal is the individual to whom personal data relates—and in the case of a child (under 18), includes their parents or lawful guardian. In our implementation, this is represented by the `data_principal` (`student_demo`) and `parent_guardian` (`guardian_demo`) roles.

**Q4. What is the difference between Privacy Notice and Consent?**  
*Answer:* Notice (Section 5, Rule 3) is an informative disclosure presented *before* or *at* data collection telling the user what data is collected, why, how to exercise rights, and whom to contact. Consent (Section 6) is the user's free, specific, informed, unambiguous affirmative authorization. In `service.py`, `record_consent()` rejects consent with HTTP 400 unless `notice_acknowledged=True` for an active notice version (`v1.0.0`).

**Q5. Why is consent not the only possible legal basis for processing?**  
*Answer:* Section 7 of the DPDP Act defines "Certain Legitimate Uses" where processing does not rely on consent (e.g., voluntary provision, compliance with law), and non-personal institutional reference data falls outside personal consent requirements. In our system, anonymous campus Q&A over public RVCE circulars (`campus_qa_institutional`) and mandatory rights/grievance processing (`grievance_rights_processing`) do not require consent; `POST /governance/consent` explicitly rejects attempts to record consent on non-consent purposes.

**Q6. What happens technically when consent is withdrawn?**  
*Answer:* `POST /governance/consent/withdraw` verifies ownership (blocking cross-principal withdrawal with HTTP 403), updates the record in `consent_records` to `status='withdrawn'` with a UTC `withdrawn_at` timestamp and reason, appends a `consent_withdrawn` event to the immutable `audit_logs`, and updates the live `dpdp_consent_records_total` Prometheus gauge.

**Q7. How do you implement the Right to Erasure?**  
*Answer:* `POST /governance/rights/erasure` executes a scoped erasure transaction in `src/governance/service.py`: it anonymizes the principal's personal fields in `data_principal_profiles` (`profile_status='erased_anonymized'`), auto-withdraws all active optional consents in `consent_records`, records a `REQ-ERA-*` request with an explicit `erasure_scope_result`, and appends an immutable audit event.

**Q8. How do you avoid deleting shared campus knowledge during an erasure request?**  
*Answer:* We enforce strict architectural storage separation: shared institutional campus knowledge lives in embedded Qdrant (`rvce_campus_knowledge`, 10,009 chunks), whereas user-scoped personal demo profiles and preferences live in SQLite (`data/governance/dpdp_governance.db`). The erasure handler operates exclusively on `data_principal_profiles` and `consent_records` and never issues delete calls to Qdrant. We verified `qdrant_points: 10009` via `/health` immediately after live erasure.

**Q9. What is RBAC, and how is it implemented in your backend?**  
*Answer:* Role-Based Access Control restricts API operations based on verified user roles rather than trusting client-side UI visibility. In `src/governance/auth.py`, FastAPI dependencies `get_current_user` and `require_roles(*roles)` enforce 4 roles (`data_principal`, `dpo`, `security_admin`, `parent_guardian`), plus service-level cross-principal ownership checks. Denials return `401`/`403` and are automatically audited.

**Q10. Why did you use PBKDF2-HMAC-SHA256 for password storage?**  
*Answer:* Standard fast hashes like plain SHA-256 are vulnerable to GPU brute-force attacks. `hash_password()` in `database.py` uses `hashlib.pbkdf2_hmac('sha256', ..., 120_000)` with a unique 16-byte random salt per user and constant-time comparison (`hmac.compare_digest`), adding computational stretching while remaining zero-dependency in Python's standard library.

**Q11. How are Bearer session tokens protected?**  
*Answer:* Login generates 256-bit random tokens (`secrets.token_urlsafe(32)`), returns the raw token once to the client, and stores **only its SHA-256 digest** (`token_hash`) in `governance_sessions` with a 12-hour `expires_at` and `revoked` flag. Even if the SQLite file were inspected, active Bearer tokens cannot be recovered.

**Q12. What is hash chaining in your audit log, and how does verification work?**  
*Answer:* Each row inserted into `audit_logs` hashes its own canonical fields concatenated with the previous row's `record_hash` (starting from `GENESIS_DPDP_RVCE_2023`). `verify_audit_chain()` iterates over all rows in `seq_id` order and recomputes every SHA-256 digest. If any historical row were altered offline, every subsequent hash link breaks and `dpdp_audit_chain_intact` drops to `0`.

**Q13. How do SQLite triggers protect audit records?**  
*Answer:* Two database-level triggers—`prevent_audit_update` (`BEFORE UPDATE ON audit_logs`) and `prevent_audit_delete` (`BEFORE DELETE ON audit_logs`)—call `SELECT RAISE(ABORT, ...)`. Any SQL `UPDATE` or `DELETE` attempt raises `sqlite3.IntegrityError`, verified directly in `test_audit_immutability_triggers_and_hash_chain`.

**Q14. How are children's data protected in this system?**  
*Answer:* Under Section 2(f) and Section 9, individuals below 18 are children. Our assistant collects zero real children's data in academic demo mode, enforces zero behavioral tracking and zero targeted advertising, and demonstrates verifiable parental consent (Module E) strictly on `SYNTHETIC-*` prospective-applicant placeholders restricted to `parent_guardian`/`dpo` roles.

**Q15. How do you handle a personal data breach?**  
*Answer:* Module H (`security_incidents`) implements a structured incident lifecycle (`detected` → `investigating` → `contained` → `resolved`) tracking severity, containment actions, and both Data Protection Board of India (72-hour detailed report under Rule 7) and Data Principal notification statuses. All demonstration entries are strictly labelled `[SIMULATED]`; no real breaches are fabricated.

**Q16. How does Prometheus monitor governance without leaking PII?**  
*Answer:* `src/monitoring/mlops_telemetry.py` runs aggregate SQL `GROUP BY` queries and exposes only counts and categorical status/severity/type labels (`dpdp_rights_requests_total`, `dpdp_consent_records_total`, etc.). It never includes usernames, emails, display names, or request descriptions—verified by negative string assertions in `test_prometheus_dpdp_metrics_zero_pii_and_frontend_integration`.

**Q17. What does Grafana Section L demonstrate?**  
*Answer:* Section **L. DPDP Privacy & Governance Monitoring (DPDP Act, 2023)** (Row 1200, Panels 69–78) demonstrates real-time operational accountability: total rights requests, active consents, completed erasures, grievances, cryptographic audit chain integrity (`INTACT`), 4xx/5xx governance API failures, simulated incident severity breakdown, and audit event trends over time.

**Q18. How do you verify that an erasure request actually worked?**  
*Answer:* Three independent verifications: (1) `GET /governance/auth/me` shows `profile_status='erased_anonymized'` and redacted fields; (2) `GET /governance/consent/history` shows previously active optional consents transitioned to `withdrawn`; (3) `GET /health` confirms Qdrant still holds all `10,009` shared campus chunks, while `GET /governance/audit` logs `rights_erasure_completed`.

**Q19. What is the limitation of serving the application over local HTTP?**  
*Answer:* Local HTTP (`http://localhost:8000`) lacks transport-layer encryption (TLS/HTTPS), meaning Bearer tokens or payloads on a shared untrusted network could be intercepted. We honestly classify *Encryption & Transport Security* as **Partially Implemented** in Module F and the Compliance Matrix, specifying an HTTPS reverse proxy (Nginx/Caddy) for production.

**Q20. Are you claiming full DPDP statutory compliance or legal certification?**  
*Answer:* No. Both the UI banner, Privacy Notice, and Compliance Matrix explicitly state that this is an academic engineering demonstration accounting for MeitY's phased commencement schedule (Phase 1 Nov 2025 → Phase 2 Nov 2026 → Phase 3 May 2027). Legal compliance additionally requires institutional policies, legal counsel review, regional language notices, TLS/KMS encryption, certified VPC providers, and DPBI operational integrations.

**Q21. How does switching to the Governance Centre preserve the user's chat session?**  
*Answer:* In `static/index.html`, `App()` keeps the chat DOM mounted and toggles visibility via Tailwind's `hidden` class when `activeView === "governance"`. React never unmounts the chat messages array or textarea state, so clicking **Back to Chat** restores the exact conversation.

**Q22. How does the DPDP Governance Centre interact with River drift detection and LangSmith tracing?**  
*Answer:* They reinforce privacy-by-design together: River (`src/monitoring/drift/`) extracts only 10 numeric features (character/word length, counts, latencies) with zero raw text; LangSmith (`src/monitoring/langsmith_tracer.py`) enforces `LANGSMITH_SANITIZE_TRACES=true` regex redaction of emails/phones/IDs; and Module F surfaces the live sanitizer state.

**Q23. What happens if an unauthorized user tries to access another student's consent or audit records?**  
*Answer:* Server-side scoping in `service.py` filters `GET /consent/history`, `GET /rights/requests`, `GET /grievances`, and `GET /audit` to `principal_id == user['user_id']` for `data_principal` users. Direct cross-principal mutations (e.g., withdrawing another user's `consent_id`) return `HTTP 403 Forbidden` and write a `denied` audit log entry.

**Q24. What are the top improvements required before deploying this system in a live university environment?**  
*Answer:* (1) HTTPS/TLS termination and encryption at rest (SQLCipher/encrypted disk + KMS); (2) university SSO/OAuth2 + MFA replacing local demo passwords; (3) DigiLocker / notified virtual-token Verifiable Parental Consent; (4) Eighth Schedule regional language Privacy Notices; (5) automated retention TTL purge jobs and backup/DR; and (6) independent VAPT security audit and legal counsel sign-off.

---

## Chapter 14: Limitations and Future Improvements

Based on direct codebase and runtime inspection, the following real gaps exist between this academic prototype and full institutional production readiness:

1. **Transport & At-Rest Encryption (HTTPS / Disk Encryption):** Currently serves plain HTTP on `localhost:8000` and stores SQLite unencrypted on local disk. Production requires TLS 1.3 via Nginx/Caddy reverse proxy and SQLCipher or volume-level AES-256 encryption.
2. **Production Identity & SSO:** Demo accounts use local PBKDF2 accounts and a convenience one-click `/auth/demo-login` endpoint. Production must disable `/auth/demo-login` and integrate institutional SSO (OIDC/SAML2) with MFA.
3. **Formal Verifiable Parental Consent (DPDP Rule 10):** Current workflow uses synthetic placeholders. Production requires integration with MeitY-authorized age/identity verification tokens (e.g., DigiLocker Virtual Tokens).
4. **Multi-Language Privacy Notice (DPDP Section 5(3)):** Notice `v1.0.0` is currently English-only; production must support Kannada and other Eighth Schedule Indian languages.
5. **Right to Nominate (DPDP Section 14) & Consent Managers (Section 6(9)):** Not yet implemented; require dedicated nomination schema and external Consent Manager API conformance once Phase 2/3 specs finalize.
6. **External Breach & Grievance Integrations:** Simulated breach drills need SIEM integration, automated 72-hour DPBI portal submission connectors, and outbound email/SMS notifications to affected principals.
7. **Automated Retention Purge & Backup/DR:** Retention enforcement is currently triggered via user erasure requests; production needs scheduled TTL expiry workers, encrypted backups, and tested disaster-recovery runbooks.
8. **Independent Security Assessment & Legal Review:** Requires third-party VAPT penetration testing and formal review by institutional data protection counsel prior to live student rollout.

---

## Chapter 15: Conclusion and References

### 15.1 Conclusion

The **DPDP Privacy & Governance Centre** successfully integrates end-to-end privacy engineering directly into the existing **RVCE Campus Information Assistant** without disrupting its hybrid Qdrant + BM25 + local Qwen2.5 GGUF RAG pipeline. Across **10 interactive frontend modules**, **27 validated FastAPI endpoints**, a **10-table WAL SQLite database** with trigger-enforced SHA-256 hash-chained audit logs, **4-role RBAC**, **zero-PII Prometheus/Grafana Section L observability**, and **16/16 verified automated tests**, the system demonstrates how statutory privacy principles—especially **scoped erasure that protects shared institutional knowledge**—can be engineered cleanly into modern AI applications.

### 15.2 Official & Technical References

1. **Government of India, Ministry of Law and Justice:** *The Digital Personal Data Protection Act, 2023 (No. 22 of 2023)*, The Gazette of India, Extraordinary, Part II, Section 1, August 11, 2023. (`https://www.meity.gov.in`)
2. **Ministry of Electronics and Information Technology (MeitY):** *Digital Personal Data Protection Rules, 2025* and Official Gazette Commencement Notifications (Phased Rollout: November 13, 2025; November 13, 2026; May 12, 2027).
3. **Project Source Code & Governance Artifacts:**
   - Frontend: `static/index.html`, `static/dpdp_governance.js`
   - Backend: `src/governance/database.py`, `auth.py`, `service.py`, `router.py`, `src/api/app.py`
   - Telemetry & Dashboards: `src/monitoring/metrics.py`, `src/monitoring/mlops_telemetry.py`, `monitoring/grafana/dashboards/rvce_mlops_monitoring.json`
   - Automated Validation: `tests/test_dpdp_governance.py`, `tests/test_river_drift.py`, `docs/GOVERNANCE/DPDP_TEST_REPORT.md`
