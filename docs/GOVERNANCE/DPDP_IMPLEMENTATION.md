# DPDP Privacy & Governance Centre — Implementation Guide
## AI-Powered Campus Information Assistant (RVCE, Bengaluru)

> **Important Legal & Academic Scope Disclaimer:**  
> This implementation is an **academic engineering demonstration** designed to model technical controls aligned with India's **Digital Personal Data Protection Act, 2023 (DPDP Act, 2023)** and its phased Rules. Provisions of the DPDP Act and associated Rules commence in phases as notified by the Central Government. This system does **not** claim formal legal certification or complete statutory compliance for production institutional deployment without legal counsel review and full infrastructure hardening (e.g., TLS termination, institutional SSO, and certified parental identity verification providers).

---

## 1. Architectural Integration Overview

Rather than building a standalone portal, the **DPDP Privacy & Governance Centre** is natively integrated into the existing **RVCE Campus Information Assistant** FastAPI + React application:

```
┌────────────────────────────────────────────────────────────────────────────┐
│  Original Chat Interface (http://localhost:8000 — static/index.html)       │
│  [RVCE Campus Assistant]  ──  [🛡 DPDP Privacy & Governance]  [New Chat]   │
│         │                                   │                              │
│         │ (Preserved in-memory session)     ▼                              │
│         │                     DPDP Privacy & Governance Centre             │
│         │                     (static/dpdp_governance.js)                  │
│         │                     • Governance Overview KPI Strip (8 metrics)  │
│         │                     • 10 Modules (A–J) + Back to Chat            │
│         │                     • 10-Step Guided Demo Walkthrough            │
└─────────┼───────────────────────────────────┼──────────────────────────────┘
          │ POST /query                       │ /governance/* (Bearer + RBAC)
          ▼                                   ▼
┌────────────────────────────────────────────────────────────────────────────┐
│  FastAPI Backend (rvce-backend:8000 — src/api/app.py)                      │
│  • Hybrid RAG (Qdrant 10,009 chunks + BM25 + Exact Entity + RRF)           │
│  • Local Qwen2.5-1.5B-Instruct GGUF (llama.cpp, CPU-only)                  │
│  • DPDP Router (src/governance/router.py, service.py, auth.py)             │
└─────────┬───────────────────────────────────┬──────────────────────────────┘
          │                                   │
          ▼                                   ▼
┌──────────────────────────────┐  ┌──────────────────────────────────────────┐
│ Shared Institutional Corpus  │  │ Persistent DPDP Governance Store         │
│ • Qdrant rvce_campus_knowledge│ │ • data/governance/dpdp_governance.db     │
│ • Protected from personal    │  │ • SQLite WAL + Foreign Keys              │
│   erasure workflows          │  │ • Immutable audit_logs (UPDATE/DELETE    │
└──────────────────────────────┘  │   abort triggers + SHA-256 hash chain)   │
                                  └───────────────────┬──────────────────────┘
                                                      │ Aggregate metrics ONLY
                                                      │ (Zero PII labels)
                                                      ▼
                                  ┌──────────────────────────────────────────┐
                                  │ Prometheus (/metrics) -> Grafana Sec. L  │
                                  └──────────────────────────────────────────┘
```

---

## 2. Backend Components Implemented

| Component | Path | Responsibility |
| :--- | :--- | :--- |
| **Database & Immutability Layer** | [`src/governance/database.py`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/src/governance/database.py) | Manages 10 normalized SQLite tables (`data/governance/dpdp_governance.db`), WAL mode, `prevent_audit_update` & `prevent_audit_delete` SQLite triggers, SHA-256 hash-chained `audit_logs`, and idempotent synthetic demo seeding. |
| **Authentication & RBAC** | [`src/governance/auth.py`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/src/governance/auth.py) | PBKDF2-HMAC-SHA256 salted password hashing (120,000 iterations), SHA-256 hashed Bearer tokens (12h TTL), 4-role RBAC (`data_principal`, `dpo`, `security_admin`, `parent_guardian`), and automatic audit logging of `401`/`403` denials. |
| **Governance Business Logic** | [`src/governance/service.py`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/src/governance/service.py) | Implements Modules A–J: Privacy Notice, Legal-Basis-Aware Consent Management, Live Data Inventory, Access/Correction/Scoped-Erasure Workflows, Children's Safeguards, Live Security Posture, Retention Matrix, Simulated Breach Drills, Grievances, Audit Verification, and Real Overview Status. |
| **FastAPI REST Router** | [`src/governance/router.py`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/src/governance/router.py) | Pydantic-validated REST API mounted at `/governance/*` on [`src/api/app.py`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/src/api/app.py). |
| **Aggregate Telemetry** | [`src/monitoring/metrics.py`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/src/monitoring/metrics.py), [`src/monitoring/mlops_telemetry.py`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/src/monitoring/mlops_telemetry.py) | Exposes strictly aggregate `dpdp_*` Prometheus metrics with zero personal identifiers in metric labels. |

---

## 3. REST API Reference (`/governance/*`)

| Endpoint | Method | Access Control | Purpose |
| :--- | :---: | :--- | :--- |
| `/governance/status` | `GET` | Public (aggregate) | Real-time KPI summary counts (no PII) |
| `/governance/privacy-notice` | `GET` | Public | DPDP Section 5 Privacy Notice (v1.0.0) |
| `/governance/data-inventory` | `GET` | Public | Actual project data categories, storage, retention & access |
| `/governance/security` | `GET` | Public (no secrets) | Implemented controls & SHA-256 audit chain status |
| `/governance/children-protection` | `GET` | Public (synthetic) | Section 9 under-18 safeguards & synthetic parental records |
| `/governance/auth/demo-accounts` | `GET` | Public | Non-secret list of synthetic academic demo roles |
| `/governance/auth/login` | `POST` | Public | Password login issuing Bearer session token |
| `/governance/auth/demo-login` | `POST` | Public | One-click academic demo role sign-in |
| `/governance/auth/me` | `GET` | Authenticated | Current user identity and synthetic principal profile |
| `/governance/auth/logout` | `POST` | Authenticated | Revokes active session token |
| `/governance/consent` | `POST` | Authenticated | Records affirmative consent (requires Notice acknowledgement & consent legal basis) |
| `/governance/consent/history` | `GET` | Self / DPO / Admin | Consent ledger with timestamps & notice versions |
| `/governance/consent/withdraw` | `POST` | Self / DPO | Withdraws optional consent with reason |
| `/governance/rights/access` | `POST` | Authenticated | Compiles Section 11 personal data summary export |
| `/governance/rights/correction` | `POST` | Authenticated | Updates principal's synthetic profile fields |
| `/governance/rights/erasure` | `POST` | Authenticated | Scoped personal profile anonymization (preserves Qdrant corpus & audit logs) |
| `/governance/rights/requests` | `GET` | Self / DPO / Admin | Lists rights request IDs, statuses, timestamps, and resolutions |
| `/governance/rights/{id}/resolve` | `POST` | DPO / Admin | Officer review and status update |
| `/governance/retention` | `GET` | Authenticated | Retention matrix & erasure workflow results |
| `/governance/children-protection/parental-consent` | `POST` | Guardian / DPO | Records synthetic verifiable parental consent |
| `/governance/incidents` | `GET` | Authenticated | Lists clearly labelled `[SIMULATED]` security incident drills |
| `/governance/incidents` | `POST` | SecAdmin / DPO | Logs a new synthetic incident drill |
| `/governance/incidents/{id}` | `PATCH` | SecAdmin / DPO | Updates simulated incident investigation & notification status |
| `/governance/grievances` | `POST` / `GET` | Authenticated | Submits / tracks grievances (`GRV-*`) |
| `/governance/grievances/{ref}/resolve` | `POST` | DPO / Admin | Officer grievance resolution |
| `/governance/audit` | `GET` | Self / DPO / Admin | Hash-chained immutable audit trail + chain integrity status |

---

## 4. Scoped Erasure & Shared Institutional Corpus Protection

A critical RAG governance requirement is ensuring **individual erasure requests never corrupt shared campus knowledge**:
- When a Data Principal submits `POST /governance/rights/erasure`:
  1. Only the principal's personal profile fields in `data_principal_profiles` are anonymized (`profile_status = 'erased_anonymized'`).
  2. Active optional consent records in `consent_records` are marked `withdrawn`.
  3. **Shared institutional Qdrant chunks** (`rvce_campus_knowledge`, 10,009 chunks) and **immutable statutory audit logs** (`audit_logs`) are explicitly preserved.
  4. The exact scope result is persisted in `erasure_scope_result` and audited.

---

## 5. Grafana Monitoring Integration (Section L)

Section **L. DPDP Privacy & Governance Monitoring (DPDP Act, 2023)** was appended to [`monitoring/grafana/dashboards/rvce_mlops_monitoring.json`](file:///c:/Users/lalan/Desktop/Campus%20Info%20Assistant/monitoring/grafana/dashboards/rvce_mlops_monitoring.json) (Row `1200`, Panels `69–78`), displaying strictly aggregate, zero-PII metrics:
- `dpdp_rights_requests_total{request_type, status}`
- `dpdp_consent_records_total{status}`
- `dpdp_erasure_workflows_total{status}`
- `dpdp_grievances_total{status}`
- `dpdp_security_incidents_total{severity}`
- `dpdp_audit_events_total{result}`
- `dpdp_audit_chain_intact`
- `dpdp_governance_api_failures_total{status_code}`
