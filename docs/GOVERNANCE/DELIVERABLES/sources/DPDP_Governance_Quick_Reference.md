# DPDP PRIVACY & GOVERNANCE — QUICK REFERENCE
## Digital Personal Data Protection Act, 2023 | RVCE Campus Information Assistant

> **Academic Demonstration Note:** Summarizes the integrated DPDP Privacy & Governance Centre in the RVCE Campus Information Assistant. Reflects phased commencement of the DPDP Act, 2023 (Nov 2025 → Nov 2026 → May 2027) and does not claim formal legal certification.

---

## 1. Architecture at a Glance

The DPDP Privacy & Governance Centre is natively embedded inside the existing **RVCE Campus Information Assistant** (`http://localhost:8000`)—preserving 100% of its hybrid Qdrant (`10,009` chunks) + BM25 + local `Qwen2.5-1.5B-Instruct` GGUF RAG pipeline while adding isolated SQLite governance persistence and zero-PII Prometheus/Grafana observability.

<!-- DIAGRAM:SYSTEM_ARCHITECTURE -->

**Key Integration Properties:**
- **Chat Entry Point:** Green shield **"DPDP Privacy & Governance"** button in `static/index.html` opens `static/dpdp_governance.js`.
- **Session Preservation:** Chat DOM stays mounted (`hidden` CSS toggle), so **Back to Chat** restores exact messages & draft input.
- **Persistent Store:** `data/governance/dpdp_governance.db` (SQLite WAL mode, 10 tables, `./data/governance:/app/data/governance`).
- **Audit Tamper Protection:** SQLite `BEFORE UPDATE` & `BEFORE DELETE` abort triggers + SHA-256 cryptographic hash chaining.
- **Scoped Erasure:** Anonymizes personal profiles & withdraws optional consents while protecting **all 10,009 Qdrant campus chunks**.

---

## 2. The Ten Governance Modules (A–J)

| Module | Title | DPDP Reference | Core Capability Verified |
| :---: | :--- | :--- | :--- |
| **A** | **Privacy Notice** | Sec. 5; Rule 3 | Public Notice `v1.0.0`: data collected, legal basis table, local storage, retention, DPO contact, phased disclaimer. |
| **B** | **Consent Management** | Sec. 6 & 7 | Mandatory notice ack + affirmative consent; rejects consent on non-consent bases; UTC ledger + one-click withdrawal. |
| **C** | **Data Inventory** | Sec. 8(1) | Maps all 8 actual project categories (Qdrant 10,009 chunks, SQLite cache, RAM chat, DPDP DB, River, Prometheus/MLflow). |
| **D** | **Data Principal Rights** | Secs. 11–12; Rule 14 | Access JSON export (`REQ-ACC-*`), profile Correction (`REQ-COR-*`), Scoped Erasure (`REQ-ERA-*`), request tracker. |
| **E** | **Children's Protection** | Sec. 2(f), 9; Rule 10 | Under-18 definition, zero tracking/ads, no-real-child-data guardrail, synthetic Verifiable Parental Consent (`VPC-SIM-*`). |
| **F** | **Data Security** | Sec. 8(5); Rule 6 | PBKDF2-SHA256 (120k iter), SHA-256 Bearer tokens, 4-role RBAC, `.env` hygiene, honest local-HTTP limitation. |
| **G** | **Retention & Erasure** | Sec. 8(7), 12(3); Rule 8 | 5-category retention matrix proving shared Qdrant corpus & audit logs stay protected during personal erasure. |
| **H** | **Breach Management** | Sec. 8(6); Rule 7 | Strictly `[SIMULATED]` drills (`INC-SIM-*`) tracking severity, containment, Board (72h) & Principal notification workflow. |
| **I** | **Grievance Redressal** | Sec. 13; Rule 14 | Grievance submission (`GRV-*`), status tracking, DPO resolution notes, Section 13 pre-DPBI escalation guidance. |
| **J** | **Audit & Accountability** | Sec. 8(1) | Append-only SHA-256 hash-chained log + SQLite immutability triggers; live **Hash Chain Verified Intact** status. |

---

## 3. Database Schema (10 Tables) & Four-Role RBAC

**SQLite Tables (`data/governance/dpdp_governance.db`, WAL Mode, 2 Triggers, 11 Autoindexes):**  
`governance_users` · `governance_sessions` · `privacy_notices` · `data_principal_profiles` · `consent_records` · `rights_requests` · `parental_consents` · `grievances` · `security_incidents` · `audit_logs`

| Role (`username`) | Scope & Key Permissions | Blocked Operations (HTTP 403) |
| :--- | :--- | :--- |
| **`data_principal`** (`student_demo`) | Manage own consent; submit Access/Correction/Erasure/Grievance; view own audit events. | Cannot resolve requests/grievances, log incidents, submit parental consent, or access other principals' records. |
| **`dpo`** (`dpo_demo`) | View all principals' requests/consents/grievances; resolve requests & grievances; inspect full audit log; oversee VPC & drills. | Standard authentication & immutability triggers still enforced (cannot edit/delete `audit_logs`). |
| **`security_admin`** (`secadmin_demo`) | Create & update `[SIMULATED]` security incidents; verify security posture; inspect full immutable audit log. | Cannot withdraw another principal's consent or submit parental consent. |
| **`parent_guardian`** (`guardian_demo`) | Submit synthetic Verifiable Parental Consent (`VPC-SIM-*`) with mandatory synthetic-only confirmation. | Cannot resolve grievances/rights or manage security incidents. |

---

## 4. Core REST API & Zero-PII Grafana Section L

| Group | Key Endpoints (`/governance/*`) | Auth / Guard |
| :--- | :--- | :--- |
| **Auth** | `GET /auth/demo-accounts`, `POST /auth/login`, `POST /auth/demo-login`, `GET /auth/me`, `POST /auth/logout` | Public login / Bearer token |
| **Transparency** | `GET /status`, `GET /privacy-notice`, `GET /data-inventory`, `GET /security`, `GET /children-protection` | Public (zero secrets/PII) |
| **Consent** | `POST /consent`, `GET /consent/history`, `POST /consent/withdraw` | Bearer + Self/DPO |
| **Rights & Retention** | `POST /rights/access`, `POST /rights/correction`, `POST /rights/erasure`, `GET /rights/requests`, `POST /rights/{id}/resolve`, `GET /retention` | Bearer + Self / Officer resolve |
| **VPC, Breach, Grievance, Audit** | `POST /children-protection/parental-consent`, `GET/POST/PATCH /incidents`, `POST/GET /grievances`, `POST /grievances/{ref}/resolve`, `GET /audit` | Bearer + Role-gated RBAC |

**Grafana Section L (`L. DPDP Privacy & Governance Monitoring`, Panels 69–78 at `http://localhost:3000`):**  
Exposes 8 aggregate-only Prometheus metrics (`dpdp_rights_requests_total`, `dpdp_consent_records_total`, `dpdp_erasure_workflows_total`, `dpdp_grievances_total`, `dpdp_security_incidents_total`, `dpdp_audit_events_total`, `dpdp_audit_chain_intact`, `dpdp_governance_api_failures_total`) with **zero personal identifiers in labels**.

---

## 5. Verification Summary & 10-Step Demo Sequence

- **Automated Pytest (`rvce-backend`):** **16/16 PASSED** in `22.63s` (`7` DPDP governance tests + `9` River drift regression tests).
- **Immutability Verified:** Direct SQLite `UPDATE` and `DELETE` on `audit_logs` aborted by triggers (`sqlite3.IntegrityError`).
- **Corpus Integrity Verified:** `GET /health` confirmed `qdrant_points: 10009` preserved immediately after live scoped erasure.
- **Fast Demo Path:** `http://localhost:8000` → **DPDP Privacy & Governance** → **Privacy Notice** → **Demo Student Login** → **Record Consent** → **Data Inventory** → **Access + Correction + Scoped Erasure** → **Switch to DPO** → **Resolve Grievance & Inspect Audit Trail** → **Back to Chat** → **Grafana Section L** (`http://localhost:3000`).
