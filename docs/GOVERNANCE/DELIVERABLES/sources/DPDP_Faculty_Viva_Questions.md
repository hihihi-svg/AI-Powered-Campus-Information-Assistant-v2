# DPDP PRIVACY & GOVERNANCE — FACULTY VIVA PREPARATION
## 24 Oral Examination Questions & Implementation-Grounded Answers
**Project:** RVCE Campus Information Assistant | **Framework:** Digital Personal Data Protection Act, 2023 & DPDP Rules, 2025

> **Preparation Tip:** Every answer below maps directly to verified files, functions, database tables, and automated test results in the running repository so you can cite exact engineering evidence during evaluation.

---

## Part 1: DPDP Act, 2023 Concepts & Legal Scope

### Q1. Why did you select India's DPDP Act, 2023 for this project?
**Answer:** RV College of Engineering operates in Bengaluru, India, making the **Digital Personal Data Protection Act, 2023 (Act No. 22 of 2023)** and the **DPDP Rules, 2025** the directly applicable national privacy law. Its core obligations—Notice before Consent, Clear Affirmative Consent, Legitimate Uses, Data Principal Rights, Under-18 Safeguards, Security Safeguards, Breach Intimation, and Grievance Redressal—align directly with an institutional AI campus assistant.  
*Evidence:* `docs/GOVERNANCE/DPDP_COMPLIANCE_MATRIX.md`, Module A Privacy Notice.

### Q2. What is a Data Fiduciary?
**Answer:** Under **Section 2(i)** of the DPDP Act, 2023, a Data Fiduciary is any entity that determines the purpose and means of processing personal data. In this academic prototype, the RVCE Campus Information Assistant project represents the Data Fiduciary, operationally managed through the `dpo` and `security_admin` governance roles.  
*Evidence:* `src/governance/database.py` (`_build_default_privacy_notice`), `src/governance/auth.py`.

### Q3. What is a Data Principal?
**Answer:** Under **Section 2(j)**, a Data Principal is the individual to whom personal data relates (and for an individual under 18, includes their parent or lawful guardian). Our system models this with the `data_principal` (`student_demo`) and `parent_guardian` (`guardian_demo`) synthetic demo accounts.  
*Evidence:* `DEMO_ACCOUNTS_SPEC` in `src/governance/database.py`.

### Q4. What is the difference between Privacy Notice and Consent?
**Answer:** **Notice (Section 5, Rule 3)** is an itemized transparency disclosure provided *before* or *at* collection detailing what personal data is collected, why, retention rules, rights, and grievance contact. **Consent (Section 6)** is the Data Principal's free, specific, informed, unconditional, unambiguous affirmative authorization. In `src/governance/service.py`, `record_consent()` rejects consent with `HTTP 400` unless `notice_acknowledged=True` for an active notice version (`v1.0.0`).  
*Evidence:* `GET /governance/privacy-notice`, `POST /governance/consent`, `test_consent_lifecycle_and_legal_basis_guard`.

### Q5. Why is consent not the only possible legal basis for processing?
**Answer:** **Section 7** recognizes *Certain Legitimate Uses* (e.g., voluntary provision for specified purposes or compliance with law), and non-personal institutional data does not require personal consent. In our implementation, anonymous Q&A over public RVCE circulars (`campus_qa_institutional`) and mandatory rights/grievance processing (`grievance_rights_processing`) are explicitly tagged `consent_required=False`. Submitting consent for those purposes is rejected with `HTTP 400`.  
*Evidence:* `PROCESSING_PURPOSES` in `src/governance/service.py`.

### Q6. Are you claiming full DPDP statutory compliance or legal certification?
**Answer:** **No.** The DPDP Act and Rules follow MeitY's 3-phase commencement schedule (**Phase 1:** Nov 13, 2025; **Phase 2:** Nov 13, 2026; **Phase 3:** May 12, 2027). Our system is an academic engineering demonstration of core technical controls. Full statutory compliance additionally requires legal counsel review, regional language notices, TLS/KMS encryption, certified DigiLocker parental verification, Consent Manager interoperability, and formal DPBI reporting integration.  
*Evidence:* Academic banner in `static/dpdp_governance.js`, Chapter 10 Compliance Matrix.

---

## Part 2: Consent, Rights & Scoped Erasure in RAG Systems

### Q7. What happens technically when a Data Principal withdraws consent?
**Answer:** `POST /governance/consent/withdraw` verifies that the authenticated user owns the consent record (or holds the `dpo` role), updates `consent_records` to `status='withdrawn'` with a UTC `withdrawn_at` timestamp and reason, appends a `consent_withdrawn` audit record, and updates the live `dpdp_consent_records_total` Prometheus gauge.  
*Evidence:* `withdraw_consent()` in `src/governance/service.py`.

### Q8. How do you implement the Right to Access and Right to Correction?
**Answer:** **Access (Section 11):** `POST /governance/rights/access` compiles a structured JSON bundle from SQLite containing the user's profile, consent ledger, and grievances, persists a `REQ-ACC-*` record, and displays it in the UI. **Correction (Section 12):** `POST /governance/rights/correction` validates and updates `display_name`, `department`, `semester`, or `preferred_contact` on the user's own profile and logs `REQ-COR-*`.  
*Evidence:* `submit_access_request()`, `submit_correction_request()`, `test_rights_access_correction_and_scoped_erasure`.

### Q9. How do you implement the Right to Erasure?
**Answer:** `POST /governance/rights/erasure` requires explicit confirmation (`confirm_scoped_erasure=True`), anonymizes personal fields in `data_principal_profiles` (`profile_status='erased_anonymized'`), auto-withdraws active optional consents in `consent_records`, persists `REQ-ERA-*` with `erasure_scope_result`, and records an immutable audit event.  
*Evidence:* `submit_erasure_request()` in `src/governance/service.py`.

### Q10. How do you avoid deleting shared campus knowledge during an erasure request?
**Answer:** By strict **storage isolation**. Shared institutional documents reside in Qdrant (`rvce_campus_knowledge`, **10,009 chunks**), while user-scoped personal demo profiles reside in SQLite (`data/governance/dpdp_governance.db`). The erasure workflow touches only personal SQLite rows and never deletes from Qdrant. Post-erasure `GET /health` verification confirmed all `10,009` Qdrant points intact.  
*Evidence:* Module G Retention Matrix, `erasure_scope_result`, `GET /health`.

### Q11. How do you verify that an erasure request actually succeeded?
**Answer:** Through four checks: (1) `GET /governance/auth/me` shows `profile_status='erased_anonymized'` and redacted fields; (2) `GET /governance/consent/history` confirms active optional consents became `withdrawn`; (3) `GET /governance/audit` logs `rights_erasure_completed`; and (4) `GET /health` confirms Qdrant retains all `10,009` shared chunks.  
*Evidence:* `test_rights_access_correction_and_scoped_erasure`, `DPDP_TEST_REPORT.md`.

### Q12. How are children's data protected in your system?
**Answer:** Under **Section 2(f)** and **Section 9** (Rule 10), anyone under 18 is a child (including 16–17-year-old prospective B.E. applicants). Our system enforces zero behavioral monitoring, zero profiling, zero targeted ads, collects **zero real children's data**, and restricts simulated Verifiable Parental Consent (`VPC-SIM-*`) to `parent_guardian` / `dpo` roles with mandatory synthetic-only confirmation.  
*Evidence:* Module E (`get_children_protection_info`, `submit_parental_consent`).

---

## Part 3: Security, Cryptography, RBAC & Immutable Auditability

### Q13. What is RBAC, and how did you enforce it?
**Answer:** Role-Based Access Control enforces permissions server-side based on authenticated role rather than UI hiding. `src/governance/auth.py` implements `get_current_user` and `require_roles(...)` across 4 roles (`data_principal`, `dpo`, `security_admin`, `parent_guardian`), combined with self-only data scoping for `data_principal`. Unauthorized calls return `401`/`403` and are audited.  
*Evidence:* `src/governance/auth.py`, `test_authentication_and_rbac_enforcement`.

### Q14. Why did you choose PBKDF2-HMAC-SHA256 for password hashing?
**Answer:** Fast cryptographic hashes allow rapid offline brute-force attacks. `hash_password()` uses PBKDF2-HMAC-SHA256 with **120,000 iterations**, a unique 16-byte random salt per account, and constant-time verification (`hmac.compare_digest`), providing strong key stretching using Python's built-in `hashlib` with zero extra dependencies.  
*Evidence:* `hash_password()` and `verify_password()` in `src/governance/database.py`.

### Q15. How are Bearer session tokens secured in SQLite?
**Answer:** Tokens are generated with `secrets.token_urlsafe(32)`, returned to the authenticated client once, and stored in `governance_sessions` **exclusively as SHA-256 hashes** (`token_hash`) with a 12-hour `expires_at` and `revoked` column. Logout sets `revoked=1` immediately.  
*Evidence:* `authenticate_user()`, `_resolve_token_user()`, `revoke_session()` in `src/governance/auth.py`.

### Q16. What is SHA-256 hash chaining in the audit trail?
**Answer:** Each new row in `audit_logs` computes a SHA-256 digest over its own sanitized fields plus the prior row's `record_hash`, anchored at `GENESIS_DPDP_RVCE_2023`. `verify_audit_chain()` re-hashes the entire chain sequentially; any offline alteration breaks the chain and flips `dpdp_audit_chain_intact` from `1` to `0`.  
*Evidence:* `append_audit_log()` and `verify_audit_chain()` in `src/governance/database.py`.

### Q17. How do SQLite triggers protect audit records from unauthorized modification?
**Answer:** Two database-level triggers—`prevent_audit_update` (`BEFORE UPDATE ON audit_logs`) and `prevent_audit_delete` (`BEFORE DELETE ON audit_logs`)—execute `SELECT RAISE(ABORT, ...)`. Even direct SQL `UPDATE`/`DELETE` attempts fail with `sqlite3.IntegrityError`, verified in our automated test suite.  
*Evidence:* `SCHEMA_SQL` in `src/governance/database.py`, `test_audit_immutability_triggers_and_hash_chain`.

### Q18. How do you handle a personal data breach in this project?
**Answer:** Module H (`security_incidents`) tracks incident ID, category, detection timestamp, severity, investigation status (`detected` → `investigating` → `contained` → `resolved`), response actions, and both DPBI (72-hour detailed report per Rule 7) and Principal notification statuses. All entries are strictly labelled `[SIMULATED]` drills—never invented real breaches—and write access is restricted to `security_admin` / `dpo`.  
*Evidence:* `create_simulated_incident()`, `update_incident_status()`, Module H UI.

---

## Part 4: Frontend Integration & Zero-PII Observability

### Q19. How did you integrate DPDP governance without breaking the original chatbot or losing chat state?
**Answer:** In `static/index.html`, we added a header button (`#dpdp-governance-btn`) and toggled `activeView` between `"chat"` and `"governance"`. The chat container stays mounted using Tailwind's `hidden` class instead of unmounting, so all messages, citations, and draft input remain intact when clicking **Back to Chat**.  
*Evidence:* `static/index.html`, `static/dpdp_governance.js`.

### Q20. How does Prometheus monitor governance without exposing personal data?
**Answer:** `src/monitoring/mlops_telemetry.py` queries aggregate SQLite `COUNT(*)` totals grouped solely by non-personal enum labels (`request_type`, `status`, `severity`, `result`, `status_code`). No usernames, emails, display names, or request texts ever appear in `/metrics`—verified programmatically in pytest.  
*Evidence:* `_collect_dpdp_governance_metrics()`, `test_prometheus_dpdp_metrics_zero_pii_and_frontend_integration`.

### Q21. What does Grafana Section L demonstrate?
**Answer:** **Row 1200 (`L. DPDP Privacy & Governance Monitoring (DPDP Act, 2023)`, Panels 69–78)** provides live operational visibility into rights requests by type/status, active vs. withdrawn consents, completed erasures, grievances, simulated security incidents by severity, immutable audit event trends, `dpdp_audit_chain_intact` status, and governance API `4xx`/`5xx` failure counts.  
*Evidence:* `monitoring/grafana/dashboards/rvce_mlops_monitoring.json` (Version 6, 90 panels).

### Q22. How do River drift detection and LangSmith tracing align with DPDP privacy-by-design?
**Answer:** River online drift (`src/monitoring/drift/`) processes only 10 numeric metrics (query character/word length, entity/chunk counts, latencies) with zero raw query text persisted. LangSmith tracing (`src/monitoring/langsmith_tracer.py`) enforces `LANGSMITH_SANITIZE_TRACES=true` regex redaction for emails, phone numbers, and IDs before span export.  
*Evidence:* `src/monitoring/drift/features.py`, `src/monitoring/langsmith_tracer.py`, Module F Security Posture.

---

## Part 5: Honest Limitations & Production Readiness

### Q23. What is the limitation of serving the application over local HTTP?
**Answer:** Serving plain HTTP (`http://localhost:8000`) provides no transport-layer encryption (TLS), leaving Bearer tokens and payloads exposed if deployed beyond localhost on an untrusted network. We explicitly mark *Encryption & Transport Security* as **Partially Implemented** and specify an HTTPS/TLS 1.3 reverse proxy (Nginx/Caddy) for production.  
*Evidence:* Module F (`get_security_posture`), Chapter 10 Compliance Matrix.

### Q24. What improvements would you prioritize before deploying this in a real university environment?
**Answer:** (1) HTTPS/TLS termination + at-rest SQLCipher/disk encryption + KMS secrets; (2) institutional SSO (OIDC/SAML2) + MFA while disabling `/auth/demo-login`; (3) certified DigiLocker / virtual-token Verifiable Parental Consent; (4) Eighth Schedule regional language Privacy Notices (e.g., Kannada, Hindi); (5) automated retention TTL purge jobs and backup/DR; and (6) independent VAPT penetration test and legal counsel review.  
*Evidence:* Chapter 14 Limitations & Future Improvements.
