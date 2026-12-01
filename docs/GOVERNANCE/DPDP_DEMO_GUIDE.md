# DPDP Privacy & Governance Centre — Demonstration Guide
## RVCE Campus Information Assistant

This guide provides a reproducible **10-step demonstration sequence** using clearly labelled synthetic academic demo accounts and drill records.

---

## 1. Pre-Seeded Synthetic Demo Accounts

All accounts are synthetic academic placeholders stored in `data/governance/dpdp_governance.db` with salted PBKDF2-HMAC-SHA256 password hashes (zero real student data):

| Role | Username | Demo Password | Permitted Actions |
| :--- | :--- | :--- | :--- |
| **Data Principal (Student)** | `student_demo` | `DemoStudent@2026` | View Notice/Inventory/Security; manage own consents; submit Access, Correction, Erasure, and Grievance requests; view own audit events. **Blocked (403)** from admin/DPO actions and other principals' records. |
| **Data Protection Officer** | `dpo_demo` | `DemoDPO@2026` | Review/resolve all rights requests & grievances; view full immutable audit trail; manage parental consent and simulated incident drills. |
| **Security Admin** | `secadmin_demo` | `DemoSecAdmin@2026` | Log and update `[SIMULATED]` security incident drills; inspect security posture & full immutable audit trail. |
| **Parent / Guardian** | `guardian_demo` | `DemoGuardian@2026` | Demonstrate Verifiable Parental Consent workflow on strictly synthetic under-18 prospective applicant references. |

> **Convenience:** Inside the DPDP Governance Centre header, you can sign in with one click via the **Demo Role Switcher** or authenticate manually via **Switch Role / Login**.

---

## 2. Reliable 10-Step Demonstration Sequence

1. **Open the Original Chatbot:**
   - Navigate to `http://localhost:8000/`.
   - Confirm the chatbot header shows **Connected** and the **DPDP Privacy & Governance** shield button.
   - *(Optional)* Ask a campus question (e.g., *"Who is the principal of RVCE?"*) so you can demonstrate session preservation later.

2. **Open the DPDP Privacy & Governance Centre:**
   - Click **DPDP Privacy & Governance** in the top header (or the footer link).
   - Observe the **Governance Overview KPI Strip** at the top displaying live aggregate counts from SQLite.
   - Click **Demo Student Login** in the top-right header to authenticate as `student_demo` (`data_principal`).

3. **Inspect Module A — Privacy Notice:**
   - Review Notice `v1.0.0`, including what personal data is collected, why (legal basis table distinguishing consent vs. institutional Q&A vs. statutory rights), local processing/storage details, retention rules, and DPO contact details.

4. **Record Affirmative Consent (Module B — Consent Management):**
   - Navigate to **B. Consent Management**.
   - Select *"Optional Student Profile & Department Preferences (DPDP Sec. 6)"*.
   - Check both **Step 1 (Privacy Notice v1.0.0 acknowledgement)** and **Step 2 (Clear Affirmative Action)**.
   - Click **Record Affirmative Consent**.
   - Verify the new `CNS-*` entry appears immediately in the **Consent History Ledger** with UTC timestamp, version `v1.0.0`, and a **Withdraw** button.

5. **View Module C — Data Inventory:**
   - Navigate to **C. Data Inventory**.
   - Show the 8 actual system categories (Qdrant `rvce_campus_knowledge` 10,009 chunks, SQLite embedding cache, ephemeral RAM chat, DPDP SQLite ledger, River drift, Prometheus/Grafana/MLflow/LangSmith) and point out which categories contain personal data vs. shared institutional knowledge.

6. **Submit an Access Request (Module D — Data Principal Rights):**
   - Navigate to **D. Data Principal Rights**.
   - Click **Submit Access Request**.
   - Observe the generated `REQ-ACC-*` identifier, `completed` status, and the dark JSON viewer displaying the compiled DPDP Section 11 personal data export.

7. **Submit a Correction Request (Module D — Data Principal Rights):**
   - In the **2. Correction Request** card, update **Department** (e.g., `AI & Machine Learning (Honors)`) or **Semester** (`7th Semester`).
   - Click **Submit Correction Request**.
   - Verify `REQ-COR-*` is persisted in the tracker table with resolution notes confirming the profile update.

8. **Submit a Scoped Erasure Request (Module D — Data Principal Rights):**
   - In the **3. Scoped Erasure** card, check the confirmation box and click **Submit Erasure Request**.
   - Verify `REQ-ERA-*` displays `SCOPED_ERASURE_COMPLETED` — confirming the personal profile was anonymized and active optional consents were auto-withdrawn while **preserving all 10,009 shared RVCE campus chunks in Qdrant** and immutable audit logs.

9. **Verify Retention, Grievances, Children's Safeguards & RBAC (Modules E, F, G, H, I):**
   - Check **G. Data Retention & Erasure** to confirm the retention matrix reflects the completed erasure status.
   - Open **I. Grievance Redressal**, submit a test grievance (`GRV-*`), then switch role to **dpo** in the top banner and click **Resolve** to demonstrate officer workflow.
   - Switch to **parent guardian** in **E. Children's Data Protection** or **security admin** in **H. Breach Management** to demonstrate RBAC and clearly labelled `[SIMULATED]` drills.

10. **Inspect the Immutable Audit Trail & Return to Chat (Module J + Grafana):**
    - Navigate to **J. Audit & Accountability**.
    - Verify **Hash Chain Verified Intact** and **Triggers Active** badges alongside every logged login, consent, access, correction, erasure, grievance, and denial event with its actor, timestamp, result, and SHA-256 hash prefix.
    - Click **Back to Chat** in the top-left header — confirm your original chatbot conversation is **100% preserved**!
    - Open Grafana at `http://localhost:3000/d/rvce-mlops-rag-monitor/` and scroll to **L. DPDP Privacy & Governance Monitoring (DPDP Act, 2023)** to confirm real aggregate metrics updated live with zero PII.
